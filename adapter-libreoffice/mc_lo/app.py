# MathCursor: capturing mathematical intent from linear keyboard input.
# Copyright (C) 2026  Côme de Percin
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Contrôleur de l'extension : déclencheurs, popup, validation.

Une `Session` par document ouvert (écouteur clavier, pause, chaîne en cours).
La popup est unique : elle appartient à la session du document actif.

Fils d'exécution :
  - fil UI (LibreOffice) : tout ce qui touche UNO (lecture du paragraphe,
    affichage, insertion) ;
  - minuterie : attend la pause de frappe, puis poste un tick sur le fil UI ;
  - fil de travail : NER + moteur, hors fil UI ; le dernier état gagne et le
    résultat est jeté si le paragraphe a changé entre-temps.
Seul `AsyncCallback` fait passer du fond vers le fil UI.

ADR 2026-11-11-Feat-libreoffice-triggers.
"""
import threading
import traceback

import uno
import unohelper
from com.sun.star.awt import XCallback, XKeyHandler, XTopWindowListener
from com.sun.star.lang import XEventListener

from . import caret, detect, runtime, writer

# Délai d'inactivité avant détection : elle ne tourne qu'à la PAUSE de frappe.
DEBOUNCE_S = 0.25

try:
    _K_DOWN = uno.getConstantByName("com.sun.star.awt.Key.DOWN")
    _K_UP = uno.getConstantByName("com.sun.star.awt.Key.UP")
    _K_RETURN = uno.getConstantByName("com.sun.star.awt.Key.RETURN")
    _K_ESCAPE = uno.getConstantByName("com.sun.star.awt.Key.ESCAPE")
    _K_TAB = uno.getConstantByName("com.sun.star.awt.Key.TAB")
    _KMOD_SHIFT = uno.getConstantByName("com.sun.star.awt.KeyModifier.SHIFT")
except Exception:
    _K_DOWN, _K_UP, _K_RETURN, _K_ESCAPE, _K_TAB = 1024, 1025, 1280, 1281, 1282
    _KMOD_SHIFT = 1


class Session(object):
    """État d'un document ouvert."""

    def __init__(self, doc, uid):
        self.doc = doc
        self.uid = uid
        self.controller = None
        self.handler = None
        self.closer = None
        self.paused = False        # Échap : auto-détection en pause jusqu'à Ctrl+Espace
        self.chain = None          # bloc de chaîne en cours {"obj", "lines"}
        self.pending = None        # dernier instantané confié au fil de travail
        self.timer = None
        self.committing = False
        self.reset_popup()

    def reset_popup(self):
        self.open = False
        self.cand = None           # detect.Candidate affiché
        self.range = None          # curseur de la zone à remplacer
        self.snap = None           # paragraphe au moment de l'affichage (None = sélection)
        self.pos = None            # position écran figée jusqu'à la fermeture
        self.navigated = False     # Entrée valide-t-elle ?
        self.manual = False        # ouverte par Ctrl+Espace


_sessions = {}
_g = {"asynccb": None, "toolkit": None, "topwin": None, "owner": None,
      "enabled": True, "worker": None}


# ── passage au fil UI ────────────────────────────────────────────────────────
class _Call(unohelper.Base, XCallback):
    def __init__(self, fn, args):
        self._fn = fn
        self._args = args

    def notify(self, data):
        try:
            self._fn(*self._args)
        except Exception:
            runtime.log("erreur: " + traceback.format_exc())


def _post(fn, *args):
    """Exécute `fn(*args)` sur le fil UI (appelable depuis n'importe quel fil)."""
    acb = _g.get("asynccb")
    if acb is not None:
        try:
            acb.addCallback(_Call(fn, args), None)
        except Exception:
            runtime.log("erreur: passage au fil UI " + traceback.format_exc())


# ── fil de travail (NER + moteur) ────────────────────────────────────────────
class _Worker(object):
    """Un seul fil, une seule demande en attente : la plus récente remplace la
    précédente (inutile de détecter un état de frappe déjà dépassé)."""

    def __init__(self):
        self._cv = threading.Condition()
        self._job = None
        t = threading.Thread(target=self._run, name="mathcursor-detect", daemon=True)
        t.start()

    def submit(self, session, snap):
        with self._cv:
            self._job = (session, snap)
            self._cv.notify()

    def _run(self):
        while True:
            with self._cv:
                while self._job is None:
                    self._cv.wait()
                session, snap = self._job
                self._job = None
            cand = None
            try:
                cand = detect.auto(snap.para, snap.caret, runtime.engine(), runtime.ner(),
                                   runtime.culture)
            except Exception:
                runtime.log("auto: erreur " + traceback.format_exc())
            _post(_tick_done, session, snap, cand)


def _worker():
    if _g["worker"] is None:
        _g["worker"] = _Worker()
    return _g["worker"]


# ── popup ────────────────────────────────────────────────────────────────────
def _on_shell_commit(idx):
    _post(_commit_owner, int(idx))


def _on_shell_dismiss():
    _post(_dismiss_owner)


def _popup():
    return runtime.popup(_on_shell_commit, _on_shell_dismiss)


def _close(session):
    """Masque la popup si elle appartient à `session`. La chaîne en cours est
    préservée (l'adjacence est revérifiée à la validation)."""
    if _g["owner"] is session:
        cli = _popup()
        if cli is not None:
            try:
                cli.close()
            except Exception:
                pass
        _g["owner"] = None
    session.reset_popup()


def _show(session, cand, rng, snap, manual):
    """Affiche `cand` au caret. La position est calculée à l'ouverture puis
    FIGÉE jusqu'à la fermeture (un rafraîchissement ne fait pas sauter la popup)."""
    cli = _popup()
    if cli is None:
        return False
    other = _g["owner"]
    if other is not None and other is not session:
        other.reset_popup()
    pos = session.pos if session.open else None
    if pos is None:
        try:
            win = session.doc.getCurrentController().getFrame().getContainerWindow()
            x, y = caret.screen_position(session.doc, win)
            pos = (x, y + caret.line_height_px(session.doc))  # sous la ligne de frappe
        except Exception:
            runtime.log("popup: position indisponible " + traceback.format_exc())
            pos = (0, 0)
    # Ctrl+Espace : premier candidat surligné, Entrée valide. À la frappe : rien
    # de surligné (simple suggestion), Entrée reste un saut de ligne.
    selected = 0 if manual else -1
    ok = cli.show([{"latex": s} for s in cand.labels], pos[0], pos[1], line_height=0,
                  selected_index=selected, show_latex=runtime.show_latex,
                  collapse_at=runtime.max_visible)
    if not ok:
        runtime.log("popup: affichage impossible (coquille non prête)")
        return False
    session.open = True
    session.cand = cand
    session.range = rng
    session.snap = snap
    session.pos = pos
    session.navigated = manual
    session.manual = manual
    _g["owner"] = session
    return True


def _propose(session, snap, cand, manual):
    if session.open and session.cand is not None and session.cand.sig == cand.sig \
            and session.manual == manual:
        return True  # inchangé : on garde la popup et la ligne surlignée
    rng = writer.zone_range(snap, cand.start, cand.end)
    if rng is None:
        runtime.log("zone: offsets désalignés, proposition abandonnée")
        return False
    runtime.log("%s: zone [%d,%d] \"%s\" -> %d candidat(s)" % (
        "ctrl+espace" if manual else "auto", cand.start, cand.end,
        runtime.preview(snap.para.text[cand.start:cand.end]), len(cand.sms)))
    return _show(session, cand, rng, snap, manual)


# ── auto-détection ───────────────────────────────────────────────────────────
def _arm(session):
    """(Re)lance la minuterie d'inactivité de `session`."""
    t = session.timer
    if t is not None:
        try:
            t.cancel()
        except Exception:
            pass
    nt = threading.Timer(DEBOUNCE_S, _post, args=(_tick, session))
    nt.daemon = True
    session.timer = nt
    nt.start()


def _tick(session):
    """Fil UI, après la pause de frappe : lit le paragraphe et confie la
    détection au fil de travail."""
    if not _g["enabled"] or session.paused or session.committing:
        return
    if session.uid not in _sessions or not runtime.ner().available:
        return
    try:
        snap = writer.snapshot(session.doc)
    except Exception:
        runtime.debug("tick: lecture du paragraphe impossible " + traceback.format_exc())
        snap = None
    runtime.debug("tick: %s" % ("rien" if snap is None else "caret %d dans \"%s\"" % (
        snap.caret, runtime.preview(snap.para.text))))
    if snap is None or not snap.para.text or snap.caret <= 0:
        session.pending = None
        if session.open:
            _close(session)
        return
    if session.open and session.manual and snap.same_text(session.snap):
        return  # popup de Ctrl+Espace, texte inchangé : on n'y touche pas
    session.pending = snap
    _worker().submit(session, snap)


def _tick_done(session, snap, cand):
    """Fil UI : résultat du fil de travail."""
    if session.pending is not snap or session.uid not in _sessions:
        return  # dépassé par une frappe plus récente
    session.pending = None
    runtime.debug("détection: %s" % ("rien" if cand is None else cand.kind))
    if session.paused or not _g["enabled"] or session.committing:
        return
    try:
        current = writer.snapshot(session.doc)
    except Exception:
        current = None
    if not snap.same_text(current):
        _arm(session)  # le texte a bougé pendant la détection : on recommence
        return
    if cand is None:
        if session.open:
            _close(session)
        return
    _propose(session, current, cand, manual=False)


# ── validation ───────────────────────────────────────────────────────────────
def _commit_owner(idx):
    session = _g["owner"]
    if session is not None:
        _commit(session, idx)


def _dismiss_owner():
    session = _g["owner"]
    if session is not None:
        _close(session)


def _commit(session, idx):
    """Remplace la zone par la formule du candidat `idx`. Une ligne de chaîne
    étend le bloc juste au-dessus ; une équation amorce une nouvelle chaîne."""
    cand, zr = session.cand, session.range
    chain = session.chain
    _close(session)
    if cand is None or zr is None:
        return
    if idx < 0:
        idx = 0
    chosen = cand.sms[idx] if idx < len(cand.sms) else None
    meta = cand.meta or {}
    steno = meta.get("steno", "")
    doc = session.doc
    engine = runtime.engine()
    undo = None
    session.committing = True
    try:
        undo = doc.getUndoManager()
        undo.enterUndoContext("MathCursor")
    except Exception:
        undo = None
    try:
        if cand.kind == "system":
            if chosen is not None:
                writer.insert_formula(doc, zr, chosen)
            session.chain = None  # un système ne s'étend pas après validation
        elif cand.kind == "rel":
            if chain is not None and writer.block_is_just_above(chain.get("obj"), zr):
                lines = list(chain["lines"]) + [(steno, idx)]
                comp = engine.compose(lines, runtime.culture)
                if comp and comp.get("starmath"):
                    obj = writer.merge_block_with_line(doc, chain["obj"], zr, comp["starmath"])
                    if obj is not None:
                        session.chain = {"obj": obj, "lines": lines}
                        return
            # repli autonome : bloc d'UNE ligne (marqueur rendu + reste).
            comp = engine.compose([(steno, idx)], runtime.culture)
            sm_one = comp.get("starmath") if comp else None
            obj = writer.insert_formula(doc, zr, sm_one or (chosen or ""))
            session.chain = {"obj": obj, "lines": [(steno, idx)]}
        else:
            if chosen is None:
                session.chain = None
                return
            obj = writer.insert_formula(doc, zr, chosen)
            session.chain = {"obj": obj, "lines": [(steno, idx)]}
        runtime.log("validation: \"%s\" candidat %d" % (runtime.preview(steno), idx))
    except Exception:
        session.chain = None
        runtime.log("validation: erreur " + traceback.format_exc())
    finally:
        session.committing = False
        if undo is not None:
            try:
                undo.leaveUndoContext()
            except Exception:
                pass


# ── clavier ──────────────────────────────────────────────────────────────────
class _KeyHandler(unohelper.Base, XKeyHandler):
    def __init__(self, session):
        self._s = session

    def keyPressed(self, ev):
        s = self._s
        if not s.open or _g["owner"] is not s:
            return False
        cli = _popup()
        code = ev.KeyCode
        if code == _K_RETURN and (ev.Modifiers & _KMOD_SHIFT):
            # Maj+Entrée = saut de ligne dans le paragraphe : pas consommé, la
            # popup reste (le saut devient une ligne du système au prochain tick).
            return False
        if code == _K_DOWN or code == _K_UP:
            s.navigated = True
            if cli is not None:
                cli.nav(1 if code == _K_DOWN else -1)
            return True
        if code == _K_RETURN:
            if s.navigated:
                if cli is not None:
                    cli.activate(False)  # ligne surlignée → valide (Entrée consommée)
                return True
            # rien de surligné : Writer insère son saut de ligne, la popup se ferme
            # (ADR 2026-06-25-Feat-popup-enter-passthrough).
            _close(s)
            return False
        if code == _K_TAB:
            if cli is not None:
                cli.activate(True)  # valide le premier candidat, même sans navigation
            return True
        if code == _K_ESCAPE:
            _close(s)
            if _g["enabled"] and runtime.ner().available and not s.paused:
                s.paused = True  # jusqu'au prochain Ctrl+Espace (ADR 2026-10-14)
                runtime.log("auto: en pause pour ce document (Échap)")
                _status(s.doc, "MathCursor : détection auto en pause, Ctrl+Espace pour reprendre")
            return True
        # toute autre touche : l'utilisateur continue de taper. La popup reste et
        # sera rafraîchie ou fermée par le tick après la pause (pas de clignotement).
        return False

    def keyReleased(self, ev):
        runtime.debug("touche relâchée (code %d)" % ev.KeyCode)
        if _g["enabled"] and not self._s.paused:
            _arm(self._s)
        return False

    def disposing(self, ev):
        pass


class _DocCloser(unohelper.Base, XEventListener):
    """Fermeture du document : sa session disparaît."""

    def __init__(self, session):
        self._s = session

    def disposing(self, ev):
        s = self._s
        try:
            if s.timer is not None:
                s.timer.cancel()
            _close(s)
        except Exception:
            pass
        _sessions.pop(s.uid, None)


class _DeactivateListener(unohelper.Base, XTopWindowListener):
    """Ferme la popup quand une fenêtre de l'office est désactivée (Alt+Tab) :
    la popup, toujours au premier plan, resterait devant l'autre application. La
    coquille ne prend pas le focus, donc l'ouvrir ne désactive pas Writer."""

    def windowDeactivated(self, ev):
        s = _g["owner"]
        if s is not None:
            try:
                _close(s)
            except Exception:
                pass

    def windowActivated(self, ev):
        pass

    def windowOpened(self, ev):
        pass

    def windowClosing(self, ev):
        pass

    def windowClosed(self, ev):
        pass

    def windowMinimized(self, ev):
        pass

    def windowNormalized(self, ev):
        pass

    def disposing(self, ev):
        pass


def _warm_up():
    """En fond : démarre la coquille (WebView2 ~0,5 s) et charge le modèle NER
    (~1 s), pour que la première popup ne fasse pas attendre le fil UI."""
    try:
        cli = _popup()
        if cli is not None:
            cli.ensure()
    except Exception:
        runtime.log("popup: démarrage impossible " + traceback.format_exc())
    try:
        n = runtime.ner()
        if n.available:
            n.detect("x = 1", 5)
    except Exception:
        pass


def _uid(doc):
    try:
        return doc.RuntimeUID
    except Exception:
        return str(id(doc))


def _ensure(doc):
    """Session du document, créée et branchée au besoin (idempotent). Fil UI."""
    first = _g["asynccb"] is None
    if first:
        ctx = uno.getComponentContext()
        _g["asynccb"] = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.awt.AsyncCallback", ctx)
        try:
            tk = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
            lis = _DeactivateListener()
            tk.addTopWindowListener(lis)
            _g["toolkit"], _g["topwin"] = tk, lis
        except Exception:
            pass
    uid = _uid(doc)
    s = _sessions.get(uid)
    if s is None:
        s = Session(doc, uid)
        _sessions[uid] = s
        try:
            s.closer = _DocCloser(s)
            doc.addEventListener(s.closer)
        except Exception:
            pass
    ctrl = doc.getCurrentController()
    if s.handler is None or s.controller != ctrl:
        if s.handler is not None and s.controller is not None:
            try:
                s.controller.removeKeyHandler(s.handler)
            except Exception:
                pass
        s.handler = _KeyHandler(s)
        ctrl.addKeyHandler(s.handler)
        s.controller = ctrl
        runtime.log("session: document branché (%d ouvert(s), NER %s)" % (
            len(_sessions), "disponible" if runtime.ner().available else "absent"))
    if first:
        threading.Thread(target=_warm_up, name="mathcursor-warmup", daemon=True).start()
    return s


def _status(doc, text):
    """Message bref dans la barre d'état du document."""
    try:
        ind = doc.getCurrentController().getFrame().createStatusIndicator()
        ind.start(text, 0)
        t = threading.Timer(3.0, _post, args=(ind.end,))
        t.daemon = True
        t.start()
    except Exception:
        pass


# ── points d'entrée (appelés par Scripts/python/mathcursor.py) ──────────────
def trigger(doc):
    """Ctrl+Espace. Sélection non vide → convertit la sélection ; popup ouverte →
    étend la zone d'un cran à gauche ; sinon → zone autour du caret."""
    s = _ensure(doc)
    if s.paused:
        s.paused = False
        runtime.log("auto: reprise (Ctrl+Espace)")
    engine = runtime.engine()
    if not engine.available:
        writer.message(doc, "Moteur MathCursor introuvable (binaire analyze).")
        return
    vc = doc.getCurrentController().getViewCursor()
    if not vc.isCollapsed():
        _convert_selection(s, engine)
        return
    if s.open and s.snap is not None and s.cand is not None and s.cand.kind == "zone":
        cand = detect.extended(s.snap.para, s.cand.start, s.cand.end, engine, runtime.culture)
        if cand is not None:
            _propose(s, s.snap, cand, manual=True)
        return
    snap = writer.snapshot(doc)
    if snap is None:
        return
    cand = detect.manual(snap.para, snap.caret, engine, runtime.culture)
    if cand is None:
        runtime.log("ctrl+espace: rien de lisible au caret")
        if s.open:
            _close(s)
        _status(doc, "MathCursor : rien à convertir ici")
        return
    _propose(s, snap, cand, manual=True)


def _convert_selection(s, engine):
    doc = s.doc
    sel = doc.getCurrentController().getSelection()
    if sel is None or not hasattr(sel, "getCount") or sel.getCount() == 0:
        return
    rng = sel.getByIndex(0)
    src = rng.getString().strip()
    if not src:
        return
    res = engine.analyze(src, runtime.culture)
    # rien reconnu (prose, erreur) : on ne touche PAS au document.
    if not res or res["decision"] == "erreur" or not res["ranked"]:
        _status(doc, "MathCursor : rien à convertir dans la sélection")
        return
    ranked = res["ranked"]
    sms = [c["starmath"] for c in ranked]
    labels = [c["latex"] for c in ranked]
    cand = detect.Candidate("zone", 0, 0, sms, labels, {"rel": None, "steno": src},
                            ("selection", src, tuple(labels)))
    if res["decision"] == "popup" and len(ranked) > 1:
        _show(s, cand, rng, None, True)  # plusieurs lectures : choix au clavier
        return
    s.cand, s.range = cand, rng
    _commit(s, 0)


def autodetect_start(doc, verbose):
    """Active l'auto-détection à la frappe. `verbose` : boîte d'information."""
    s = _ensure(doc)
    if not runtime.ner().available:
        if verbose:
            writer.message(doc, "Détection automatique indisponible : modèle introuvable.\n"
                                "Ctrl+Espace reste utilisable.")
        return
    _g["enabled"] = True
    s.paused = False
    if verbose:
        writer.message(doc, "Détection automatique activée.\nTape des maths : la popup apparaît "
                            "(↓/↑ choisir, Entrée valider, Échap mettre en pause).")


def autodetect_stop(doc):
    """Désactive l'auto-détection (Ctrl+Espace reste utilisable)."""
    _g["enabled"] = False
    for s in list(_sessions.values()):
        if s.timer is not None:
            try:
                s.timer.cancel()
            except Exception:
                pass
        if s.open:
            _close(s)
    writer.message(doc, "Détection automatique désactivée.\nCtrl+Espace reste utilisable.")


def about(doc):
    """Notice « À propos / licence » (avis interactif recommandé par la GNU GPL v3)."""
    writer.message(doc, (
        "MathCursor  Copyright (C) 2026  Côme de Percin\n"
        "\n"
        "Ce programme est fourni SANS AUCUNE GARANTIE.\n"
        "C'est un logiciel libre, que vous pouvez redistribuer sous les\n"
        "conditions de la GNU GPL v3 (fichier LICENSE) ou toute version\n"
        "ultérieure.\n"
        "\n"
        "Code source : https://github.com/come/MathCursor\n"
        "Licence complète : voir le fichier LICENSE du dépôt.\n"
        "\n"
        "This program comes with ABSOLUTELY NO WARRANTY. This is free\n"
        "software, and you are welcome to redistribute it under the terms\n"
        "of the GNU GPL v3 or any later version."), "MathCursor : à propos / licence")
