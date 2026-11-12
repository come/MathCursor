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
from com.sun.star.util import XCloseListener
from com.sun.star.view import XSelectionChangeListener

from . import caret, curves, detect, dialog, layout, preview, runtime, services, settings, writer
from . import paragraph as P
from . import study as T
from . import study_uno
from . import strings as S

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
        self.selection = None
        self.closer = None
        self.paused = False        # Échap : auto-détection en pause jusqu'à Ctrl+Espace
        self.chain = None          # bloc de chaîne en cours {"obj", "lines"}
        self.pending = None        # dernier instantané confié au fil de travail
        self.timer = None
        self.committing = False
        self.flow = None           # marqueur pré-placé sur la ligne suivante d'une chaîne
        self.study_done = None     # case de tableau dont la popup a déjà servi (ou été fermée)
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
_g = {"asynccb": None, "toolkit": None, "topwin": None, "owner": None, "worker": None,
      "update": None}


def _enabled():
    """Détection à la frappe activée ? Réglage partagé avec Word (`auto_detect`)."""
    return bool(settings.get("auto_detect"))


def _culture(doc):
    """Jeton de culture du moteur : réglages utilisateur + modes du document
    (physique-chimie, unités)."""
    return settings.engine_culture(
        physchem=writer.get_mode(doc, writer.MODE_PHYSCHEM),
        units=not writer.get_mode(doc, writer.MODE_UNITS_OFF))


def _font():
    return settings.get("math_font")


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

    def submit(self, session, snap, culture):
        with self._cv:
            self._job = (session, snap, culture)
            self._cv.notify()

    def _run(self):
        while True:
            with self._cv:
                while self._job is None:
                    self._cv.wait()
                session, snap, culture = self._job
                self._job = None
            cand = None
            try:
                cand = detect.auto(snap.para, snap.caret, runtime.engine(), runtime.ner(),
                                   culture)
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


def _on_shell_report():
    _post(_report_owner)


def _report_owner():
    """Lien « Signaler une erreur » de la popup : ce qu'elle lisait part dans la fenêtre."""
    session = _g["owner"]
    if session is None:
        return
    cand, snap = session.cand, session.snap
    source = _source_of(cand, snap)
    proposed = ""
    if cand is not None and cand.labels and not isinstance(cand.labels[0], dict):
        proposed = cand.labels[0]
    context = snap.para.text.replace(P.OBJ, " ") if snap is not None else ""
    _close(session)
    _open_report(session.doc, source, proposed, context)


def _popup():
    return runtime.popup(_on_shell_commit, _on_shell_dismiss, _on_shell_report)


def _source_of(cand, snap):
    """Texte tapé que la popup lit (pied de popup, signalement)."""
    if cand is None:
        return ""
    if snap is not None and cand.end > cand.start:
        return snap.para.text[cand.start:cand.end].replace(P.OBJ, "")
    return (cand.meta or {}).get("steno", "")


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


def _show(session, cand, rng, snap, manual, at=None):
    """Affiche `cand` au caret (ou à la position écran `at`). La position est
    calculée à l'ouverture puis FIGÉE jusqu'à la fermeture (un rafraîchissement
    ne fait pas sauter la popup)."""
    cli = _popup()
    if cli is None:
        return False
    other = _g["owner"]
    if other is not None and other is not session:
        other.reset_popup()
    pos = at or (session.pos if session.open else None)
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
    footer = {"lang": S.lang(), "source": runtime.preview(_source_of(cand, snap)),
              # le rappel n'a de sens que si Échap met vraiment quelque chose en pause
              "hint": cand.kind not in ("edit", "study") and _enabled() and runtime.ner().available,
              "report": cand.kind not in ("edit", "study")}
    rows = [c if isinstance(c, dict) else {"latex": c} for c in cand.labels]
    ok = cli.show(rows, pos[0], pos[1], line_height=0,
                  selected_index=selected, show_latex=runtime.show_latex,
                  collapse_at=runtime.max_visible, more_label=S.t("more"), footer=footer)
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
    _merge_preview(session, cand, rng)
    runtime.log("%s: zone [%d,%d] \"%s\" -> %d candidat(s)" % (
        "ctrl+espace" if manual else "auto", cand.start, cand.end,
        runtime.preview(snap.para.text[cand.start:cand.end]), len(cand.sms)))
    return _show(session, cand, rng, snap, manual)


def _chain_for(session, zr):
    """Bloc que la ligne `zr` étendra : la chaîne en cours si elle est juste
    au-dessus, sinon celle relue dans la formule du paragraphe du dessus."""
    chain = session.chain
    if chain is not None and writer.block_is_just_above(chain.get("obj"), zr):
        return chain
    return writer.chain_above(zr)


def _merge_preview(session, cand, rng):
    """Ligne de chaîne qui rejoindra le bloc du dessus : chaque candidat est
    montré DANS ce bloc (ligne du dessus grisée, « ⋯ » s'il y en a d'autres)."""
    if cand.kind != "rel":
        return
    chain = _chain_for(session, rng)
    if chain is None or not chain.get("lines"):
        return
    lines = chain["lines"]
    steno = (cand.meta or {}).get("steno", "")
    labels = []
    for idx in range(len(cand.labels)):
        comp = runtime.engine().compose([lines[-1], (steno, idx)], _culture(session.doc))
        shown = preview.chain_preview(comp.get("latex", ""), len(lines) > 1) if comp else None
        if shown is None:
            return  # forme inattendue : on garde les candidats seuls
        labels.append(shown)
    cand.labels = labels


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
    if not _enabled() or session.paused or session.committing:
        return
    if session.uid not in _sessions or not runtime.ner().available:
        return
    if session.open and session.cand is not None and session.cand.kind in ("edit", "study"):
        return  # menu d'une formule sélectionnée ou d'une case de tableau
    if writer.object_selected(session.doc):
        return  # formule ou image sélectionnée : pas de caret texte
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
    _worker().submit(session, snap, _culture(session.doc))


def _tick_done(session, snap, cand):
    """Fil UI : résultat du fil de travail."""
    if session.pending is not snap or session.uid not in _sessions:
        return  # dépassé par une frappe plus récente
    session.pending = None
    runtime.debug("détection: %s" % ("rien" if cand is None else cand.kind))
    if session.paused or not _enabled() or session.committing:
        return
    if session.open and session.cand is not None and session.cand.kind in ("edit", "study"):
        return  # un menu s'est ouvert pendant la détection : on n'y touche pas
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
    _close(session)
    if cand is not None and cand.kind == "edit":
        _edit_action(session, cand, idx)
        return
    if cand is not None and cand.kind == "study":
        _study_action(session, cand, idx)
        return
    if cand is None or zr is None:
        return
    chain = _chain_for(session, zr) if cand.kind == "rel" else None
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
                obj = writer.insert_formula(doc, zr, chosen, _font())
                writer.set_source(obj, "system", [(steno, 0)])
            session.chain = None  # un système ne s'étend pas après validation
        elif cand.kind == "rel":
            if chain is not None:
                lines = list(chain["lines"]) + [(steno, idx)]
                comp = engine.compose(lines, _culture(doc))
                if comp and comp.get("starmath"):
                    obj = writer.merge_block_with_line(doc, chain["obj"], zr, comp["starmath"], _font())
                    if obj is not None:
                        writer.set_source(obj, "chain", lines)
                        session.chain = {"obj": obj, "lines": lines}
                        _open_next_line(session, obj, meta["rel"][0])
                        return
            # repli autonome : bloc d'UNE ligne (marqueur rendu + reste).
            comp = engine.compose([(steno, idx)], _culture(doc))
            sm_one = comp.get("starmath") if comp else None
            obj = writer.insert_formula(doc, zr, sm_one or (chosen or ""), _font())
            writer.set_source(obj, "chain", [(steno, idx)])
            session.chain = {"obj": obj, "lines": [(steno, idx)]}
            _open_next_line(session, obj, meta["rel"][0])
        else:
            if chosen is None:
                session.chain = None
                return
            obj = writer.insert_formula(doc, zr, chosen, _font())
            writer.set_source(obj, "eq", [(steno, idx)])
            session.chain = {"obj": obj, "lines": [(steno, idx)]}
        runtime.log("validation: \"%s\" candidat %d" % (runtime.preview(steno), idx))
        services.count_formula(settings.get("send_usage_stats"))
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


# ── formule sélectionnée : encadrer, revenir à la saisie ─────────────────────
def _on_selection(session):
    """Fil UI, à chaque changement de sélection : une formule MathCursor
    sélectionnée ouvre son menu, une case de tableau de signe / variation ses
    actions ; toute autre sélection referme ces menus."""
    if session.committing or session.uid not in _sessions:
        return
    doc = session.doc
    kind = session.cand.kind if session.open and session.cand is not None else None
    picked = curves.selected_curve(doc)
    if picked is not None:
        _show_curve_menu(session, picked)
        return
    found = writer.selected_formula(doc)
    if found is not None:
        # formule d'une étiquette de ligne : les actions de ligne, pas le menu d'édition
        where = study_uno.locate(doc, found[0].getAnchor())
        if where is not None and study_uno.role_at(where[1], where[2], where[3]) == T.R_LABEL:
            _show_study(session, where, False)
            return
        _show_edit(session, found)
        return
    if kind == "edit":
        _close(session)
        kind = None
    where = None
    if not writer.object_selected(doc):
        try:
            if doc.getCurrentController().getViewCursor().isCollapsed():
                where = study_uno.locate(doc)
        except Exception:
            where = None
    if where is None:
        session.study_done = None
        if kind == "study":
            _close(session)
        return
    if kind in (None, "study"):
        _show_study(session, where, False)


_STUDY_LABELS = {
    T.A_UP: T.ARROW_UP, T.A_DOWN: T.ARROW_DOWN, T.A_RIGHT: T.ARROW_RIGHT, T.A_ZERO: "0",
}


def _show_study(session, where, explicit):
    """Actions de la case de tableau où se trouve le caret. `explicit` =
    Ctrl+Espace : rouvre même une popup déjà fermée et montre les actions de la
    ligne x. Renvoie True si une popup est affichée."""
    table, s, row, col = where
    key = (table.getName(), row, col)
    actions = study_uno.choices(s, row, col, explicit)
    if not actions or (not explicit and session.study_done == key):
        if session.open and session.cand is not None and session.cand.kind == "study" \
                and session.cand.meta.get("key") != key:
            _close(session)
        return False
    labels = [{"text": _STUDY_LABELS.get(a) or S.t("study_" + a)} for a in actions]
    sig = ("study", key, tuple(actions))
    if session.open and session.cand is not None and session.cand.sig == sig:
        return True
    runtime.debug("tableau: popup de la case %r (%s)" % (key, ", ".join(actions)))
    cand = detect.Candidate("study", 0, 0, [], labels,
                            {"table": table, "row": row, "col": col, "actions": actions,
                             "key": key, "steno": ""}, sig)
    at = None
    if writer.object_selected(session.doc):
        at = writer.mouse_position()
        if at is not None:
            at = (at[0] + 4, at[1] + 18)
    return _show(session, cand, None, None, False, at=at)


def _study_action(session, cand, idx):
    meta = cand.meta
    session.study_done = meta["key"]
    if idx < 0 or idx >= len(meta["actions"]):
        return
    runtime.log("tableau: %s en ligne %d, colonne %d" % (meta["actions"][idx], meta["row"], meta["col"]))
    session.committing = True
    try:
        _undoable(session.doc, study_uno.apply, session.doc, meta["table"], meta["row"],
                  meta["col"], meta["actions"][idx])
    except Exception:
        runtime.log("tableau: erreur " + traceback.format_exc())
    finally:
        session.committing = False


def _show_edit(session, found):
    obj, kind, lines = found
    labels = [{"text": S.t("edit_unbox" if writer.is_boxed(obj) else "edit_box")},
              {"text": S.t("edit_revert")}]
    sig = ("edit", lines[0][0], labels[0]["text"])
    if session.open and session.cand is not None and session.cand.sig == sig:
        return
    cand = detect.Candidate("edit", 0, 0, [], labels,
                            {"obj": obj, "kind": kind, "lines": lines, "steno": lines[0][0]}, sig)
    at = writer.mouse_position()
    if at is not None:
        at = (at[0] + 4, at[1] + 18)
    _show(session, cand, None, None, False, at=at)


def _show_curve_menu(session, picked):
    """Courbe MathCursor sélectionnée : une ligne « Modifier la courbe »."""
    obj, spec = picked
    sig = ("edit", "curve", obj.Title)
    if session.open and session.cand is not None and session.cand.sig == sig:
        return
    cand = detect.Candidate("edit", 0, 0, [], [{"text": S.t("curve_edit")}],
                            {"curve": obj, "spec": spec, "steno": ""}, sig)
    at = writer.mouse_position()
    if at is not None:
        at = (at[0] + 4, at[1] + 18)
    _show(session, cand, None, None, False, at=at)


def _edit_action(session, cand, idx):
    """0 : encadrer / retirer le cadre ; 1 : revenir à la saisie. Sur une
    courbe : rouvrir le panneau."""
    meta = cand.meta
    doc = session.doc
    if "curve" in meta:
        _open_curve_panel(doc, meta["spec"], meta["curve"])
        return
    undo = None
    session.committing = True
    try:
        undo = doc.getUndoManager()
        undo.enterUndoContext("MathCursor")
    except Exception:
        undo = None
    try:
        if idx == 1:
            writer.revert(doc, meta["obj"], meta["kind"], meta["lines"])
            session.chain = None
            runtime.log("retour à la saisie: \"%s\"" % runtime.preview(meta["steno"]))
        else:
            writer.toggle_box(meta["obj"])
    except Exception:
        runtime.log("édition: erreur " + traceback.format_exc())
    finally:
        session.committing = False
        if undo is not None:
            try:
                undo.leaveUndoContext()
            except Exception:
                pass


def _open_next_line(session, obj, marker):
    """Après une ligne de chaîne : ouvre la ligne suivante avec le marqueur déjà
    posé (`= `, `<=> `…), dans le même pas d'annulation. Seulement si le bloc
    termine son paragraphe. Entrée sur cette ligne laissée vide la referme
    (`_exit_flow`). ADR 2026-06-10 (A4, flux « M4 »)."""
    try:
        if not writer.open_line_after(session.doc, obj, marker + " "):
            return
        session.flow = marker
    except Exception:
        runtime.log("chaîne: ligne suivante impossible " + traceback.format_exc())


def _exit_flow(session):
    """Entrée sur la ligne pré-ouverte restée au marqueur seul : on l'efface et
    on consomme la frappe (sortie de la chaîne). True si traité."""
    marker, session.flow = session.flow, None
    try:
        return writer.clear_marker_line(session.doc, marker)
    except Exception:
        return False


# ── clavier ──────────────────────────────────────────────────────────────────
class _KeyHandler(unohelper.Base, XKeyHandler):
    def __init__(self, session):
        self._s = session

    def keyPressed(self, ev):
        s = self._s
        code = ev.KeyCode
        runtime.debug("touche enfoncée (code %d, popup %s)" % (
            code, s.cand.kind if s.open and s.cand is not None else "fermée"))
        if not s.open or _g["owner"] is not s:
            if s.flow is not None and code == _K_RETURN and not ev.Modifiers:
                return _exit_flow(s)
            return False
        cli = _popup()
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
            if not settings.get("tab_validate"):
                return False  # réglage par défaut : Tab reste une tabulation
            if cli is not None:
                cli.activate(True)  # valide le premier candidat, même sans navigation
            return True
        if code == _K_ESCAPE:
            kind = s.cand.kind if s.cand is not None else None
            if kind == "study":
                s.study_done = s.cand.meta.get("key")  # ne se rouvre pas dans cette case
            _close(s)
            if kind in ("edit", "study"):
                return True
            if _enabled() and runtime.ner().available and not s.paused:
                s.paused = True  # jusqu'au prochain Ctrl+Espace (ADR 2026-10-14)
                runtime.log("auto: en pause pour ce document (Échap)")
                _status(s.doc, S.t("paused"))
            return True
        if s.cand is not None and s.cand.kind == "study":
            # dans une case de tableau, la popup s'efface à la première touche :
            # on écrit directement
            s.study_done = s.cand.meta.get("key")
            _close(s)
            return False
        # toute autre touche : l'utilisateur continue de taper. La popup reste et
        # sera rafraîchie ou fermée par le tick après la pause (pas de clignotement).
        return False

    def keyReleased(self, ev):
        runtime.debug("touche relâchée (code %d)" % ev.KeyCode)
        if not self._s.paused and _enabled():
            _arm(self._s)
        return False

    def disposing(self, ev):
        pass


class _SelectionListener(unohelper.Base, XSelectionChangeListener):
    def __init__(self, session):
        self._s = session

    def selectionChanged(self, ev):
        try:
            _on_selection(self._s)
        except Exception:
            runtime.log("erreur: " + traceback.format_exc())

    def disposing(self, ev):
        pass


class _DocCloser(unohelper.Base, XCloseListener):
    """Fermeture du document : sa session disparaît."""

    def __init__(self, session):
        self._s = session

    def queryClosing(self, ev, gets_ownership):
        pass

    def disposing(self, ev):
        pass

    def notifyClosing(self, ev):
        s = self._s
        runtime.debug("session: document fermé")
        try:
            if s.timer is not None:
                s.timer.cancel()
            _close(s)
        except Exception:
            pass
        _sessions.pop(s.uid, None)
        services.flush_usage(settings.get("send_usage_stats"))


class _DeactivateListener(unohelper.Base, XTopWindowListener):
    """Ferme la popup quand une fenêtre de l'office est désactivée (Alt+Tab) :
    la popup, toujours au premier plan, resterait devant l'autre application. La
    coquille ne prend pas le focus, donc l'ouvrir ne désactive pas Writer."""

    def windowDeactivated(self, ev):
        # perte de focus : bon moment pour envoyer le compteur d'usage (fil de fond)
        services.flush_usage(settings.get("send_usage_stats"))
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
        S.set_lang(writer.ui_locale())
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
    # documents fermés sans que la fermeture nous soit signalée : on les oublie
    for key, other in list(_sessions.items()):
        try:
            alive = other.doc.getCurrentController() is not None
        except Exception:
            alive = False
        if not alive:
            if _g["owner"] is other:
                _g["owner"] = None
            _sessions.pop(key, None)
    uid = _uid(doc)
    s = _sessions.get(uid)
    if s is None:
        s = Session(doc, uid)
        _sessions[uid] = s
        try:
            s.closer = _DocCloser(s)
            doc.addCloseListener(s.closer)
        except Exception:
            runtime.log("session: écoute de fermeture impossible " + traceback.format_exc())
    ctrl = doc.getCurrentController()
    if s.handler is None or s.controller != ctrl:
        if s.handler is not None and s.controller is not None:
            try:
                s.controller.removeKeyHandler(s.handler)
                s.controller.removeSelectionChangeListener(s.selection)
            except Exception:
                pass
        s.handler = _KeyHandler(s)
        ctrl.addKeyHandler(s.handler)
        s.selection = _SelectionListener(s)
        ctrl.addSelectionChangeListener(s.selection)
        s.controller = ctrl
        runtime.log("session: document branché (%d ouvert(s), NER %s)" % (
            len(_sessions), "disponible" if runtime.ner().available else "absent"))
    if first:
        threading.Thread(target=_warm_up, name="mathcursor-warmup", daemon=True).start()
        services.check_update(lambda latest: _post(_update_found, latest))
    return s


def _update_found(latest):
    """Fil UI : le site annonce une version plus récente de l'extension."""
    _g["update"] = latest
    for s in list(_sessions.values()):
        _status(s.doc, S.t("update_available") % latest)
        break


def _status(doc, text):
    """Message bref dans la barre d'état du document."""
    try:
        ind = doc.getCurrentController().getFrame().createStatusIndicator()
        ind.start(text, 0)

        def end():
            try:
                ind.end()
            except Exception:
                pass  # document fermé entre-temps

        t = threading.Timer(3.0, _post, args=(end,))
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
        writer.message(doc, S.t("engine_missing"))
        return
    found = writer.selected_formula(doc)
    if found is not None:
        _show_edit(s, found)  # formule sélectionnée : son menu
        return
    if writer.object_selected(doc):
        return
    vc = doc.getCurrentController().getViewCursor()
    if not vc.isCollapsed():
        _convert_selection(s, engine)
        return
    if s.open and s.snap is not None and s.cand is not None and s.cand.kind == "zone":
        cand = detect.extended(s.snap.para, s.cand.start, s.cand.end, engine, _culture(doc))
        if cand is not None:
            _propose(s, s.snap, cand, manual=True)
        return
    snap = writer.snapshot(doc)
    if snap is None:
        return
    # valeur de x d'un tableau, vide ou simple nombre : rien à convertir, on
    # propose d'ajouter ou de supprimer une valeur
    where = study_uno.locate(doc)
    if where is not None and where[1].rows[where[2]] == T.X \
            and where[1].columns[where[3]] == T.FRONTIER \
            and T.is_plain_value(snap.para.text) and _show_study(s, where, True):
        return
    cand = detect.manual(snap.para, snap.caret, engine, _culture(doc))
    if cand is None:
        # case de tableau de signe / variation sans rien à convertir : ses actions
        where = study_uno.locate(doc)
        if where is not None and _show_study(s, where, True):
            return
        runtime.log("ctrl+espace: rien de lisible au caret")
        if s.open:
            _close(s)
        _status(doc, S.t("nothing_here"))
        return
    _propose(s, snap, cand, manual=True)


def _convert_selection(s, engine):
    doc = s.doc
    sel = doc.getCurrentController().getSelection()
    if sel is None or not hasattr(sel, "getCount") or sel.getCount() == 0:
        return
    rng = sel.getByIndex(0)
    src = P.normalize(rng.getString()).strip()
    if not src:
        return
    res = engine.analyze(src, _culture(doc))
    # rien reconnu (prose, erreur) : on ne touche PAS au document.
    if not res or res["decision"] == "erreur" or not res["ranked"]:
        _status(doc, S.t("nothing_selection"))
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
    if not verbose:
        return  # ouverture d'un document : on le branche, le réglage décide du reste
    if not runtime.ner().available:
        writer.message(doc, S.t("auto_unavailable"))
        return
    settings.update({"auto_detect": True})
    s.paused = False
    writer.message(doc, S.t("auto_on"))


def autodetect_stop(doc):
    """Désactive l'auto-détection (Ctrl+Espace reste utilisable)."""
    settings.update({"auto_detect": False})
    for s in list(_sessions.values()):
        if s.timer is not None:
            try:
                s.timer.cancel()
            except Exception:
                pass
        if s.open:
            _close(s)
    writer.message(doc, S.t("auto_off"))


def toggle_autodetect(doc):
    """Bascule la détection à la frappe (réglage partagé avec Word)."""
    s = _ensure(doc)
    on = not _enabled()
    if on and not runtime.ner().available:
        writer.message(doc, S.t("auto_unavailable"))
        return
    settings.update({"auto_detect": on})
    if on:
        s.paused = False
    else:
        for other in list(_sessions.values()):
            if other.open:
                _close(other)
    _status(doc, S.t("auto_on_status" if on else "auto_off_status"))


def toggle_physchem(doc):
    """Bascule le mode physique-chimie de CE document."""
    _ensure(doc)
    on = not writer.get_mode(doc, writer.MODE_PHYSCHEM)
    writer.set_mode(doc, writer.MODE_PHYSCHEM, on)
    _status(doc, S.t("physchem_on" if on else "physchem_off"))


def toggle_units(doc):
    """Bascule la reconnaissance des unités dans CE document."""
    _ensure(doc)
    off = not writer.get_mode(doc, writer.MODE_UNITS_OFF)
    writer.set_mode(doc, writer.MODE_UNITS_OFF, off)
    _status(doc, S.t("units_off" if off else "units_on"))


def open_settings(doc):
    """Fenêtre Paramètres (page de la coquille). Enregistrer écrit settings.json."""
    _ensure(doc)
    exe, page = runtime.shell_page("settings.html")
    data = {"lang": S.lang(), "values": settings.all_values(), "fonts": settings.MATH_FONTS}

    def saved(result):
        values = (result or {}).get("values") or {}
        if not settings.update(values):
            runtime.log("réglages: écriture impossible")
        runtime.log("réglages: enregistrés")

    dialog.show("settings", exe, page or "settings.html", S.t("settings_title"), (540, 590), data,
                on_result=saved)


def _open_report(doc, source, proposed, context):
    exe, page = runtime.shell_page("report.html")
    data = {"lang": S.lang(), "source": source, "proposed": proposed,
            "context": runtime.preview(context, 400)}
    office = writer.office_version()

    def answered(result):
        result = result or {}
        payload = services.build_report(
            source, proposed, context if result.get("include_context") else "",
            result.get("comment", ""), result.get("email", ""), office,
            services.log_tail(runtime.log_path()) if result.get("include_log") else "")
        services.send_report(payload, lambda ok, _detail: _post(
            _status, doc, S.t("report_sent" if ok else "report_failed")))

    dialog.show("report", exe, page or "report.html", S.t("report_title"), (520, 560), data,
                on_result=answered)


def report(doc):
    """Menu « Signaler une erreur » : part de ce que la popup lisait, sinon du
    paragraphe au caret."""
    s = _ensure(doc)
    if s.open and _g["owner"] is s and s.cand is not None and s.cand.kind != "edit":
        _report_owner()
        return
    context = ""
    try:
        snap = writer.snapshot(doc)
        context = snap.para.text.replace(P.OBJ, " ") if snap is not None else ""
    except Exception:
        pass
    _open_report(doc, "", "", context)


def _undoable(doc, fn, *args):
    """Exécute `fn(*args)` en un seul pas d'annulation."""
    undo = None
    try:
        undo = doc.getUndoManager()
        undo.enterUndoContext("MathCursor")
    except Exception:
        undo = None
    try:
        return fn(*args)
    finally:
        if undo is not None:
            try:
                undo.leaveUndoContext()
            except Exception:
                pass


def callout(doc, key):
    """Encadré (théorème, définition, exemple, propriété) autour de la sélection
    ou du paragraphe courant."""
    s = _ensure(doc)
    if writer.object_selected(doc):
        return
    if s.open:
        _close(s)
    _undoable(doc, layout.insert_callout, doc, key, S.lang())


def columns(doc, count):
    """Mise en colonnes : tableau d'une ligne sans cadre."""
    s = _ensure(doc)
    if writer.object_selected(doc):
        return
    if s.open:
        _close(s)
    _undoable(doc, layout.insert_columns, doc, count)


def study_table(doc, kind):
    """Insère un tableau de signe (`T.SIGN`) ou de variation (`T.VARIATION`)."""
    s = _ensure(doc)
    if writer.object_selected(doc):
        return
    if s.open:
        _close(s)
    engine = runtime.engine()

    def make_formula(cell, cursor, text):
        steno = text.replace(T.PRIME, "'")  # le moteur lit l'apostrophe, pas le signe prime
        res = engine.analyze(steno, _culture(doc)) if engine.available else None
        if not res or not res.get("ranked"):
            raise ValueError(text)
        obj = writer.insert_formula(doc, cursor, res["ranked"][0]["starmath"], _font())
        writer.set_source(obj, "eq", [(steno, 0)])

    s.committing = True
    try:
        _undoable(doc, study_uno.insert, doc, kind, make_formula)
    finally:
        s.committing = False


def _open_curve_panel(doc, spec, target):
    """Panneau Courbes. `target` : image à remplacer (modification), ou None."""
    engine = runtime.engine()
    culture = _culture(doc)
    lang = S.lang()
    spec = curves.clean_spec(spec)
    first = engine.plot(spec, culture) if spec["functions"] else None
    exe, page = runtime.shell_page("curve.html")
    holder = []

    def changed(data):
        # fil de lecture de la fenêtre : le moteur trace, la page affiche ; pas d'UNO ici
        figure = engine.plot(curves.clean_spec((data or {}).get("spec")), culture)
        if holder and holder[0] is not None and figure is not None:
            holder[0].push(figure)

    def done(data):
        chosen = curves.clean_spec((data or {}).get("spec"))
        figure = engine.plot(chosen, culture) if chosen["functions"] else None
        _post(_insert_curve, doc, chosen, figure, lang, target)

    holder.append(dialog.show("curve", exe, page or "curve.html", S.t("curve_title"), (540, 620),
                              {"lang": lang, "spec": spec, "figure": first},
                              on_result=done, on_event=changed))


def _insert_curve(doc, spec, figure, lang, target):
    """Fil UI : pose (ou remplace) l'image de la courbe."""
    try:
        obj = _undoable(doc, curves.insert, doc, spec, figure, lang, target)
    except Exception:
        runtime.log("courbe: erreur " + traceback.format_exc())
        obj = None
    if obj is None:
        _status(doc, S.t("curve_nothing"))
        return
    runtime.log("courbe: %d fonction(s) tracée(s)" % len(spec["functions"]))


def curve(doc):
    """Outil Courbe : courbe MathCursor sélectionnée → la modifier ; équation
    MathCursor sélectionnée → panneau pré-rempli ; sinon panneau vide."""
    s = _ensure(doc)
    if s.open:
        _close(s)
    picked = curves.selected_curve(doc)
    if picked is not None:
        _open_curve_panel(doc, picked[1], picked[0])
        return
    spec = {"functions": []}
    found = writer.selected_formula(doc)
    if found is not None and found[1] == "eq":
        spec["functions"] = [found[2][0][0]]
        # la courbe se pose après l'équation, pas à sa place
        try:
            end = found[0].getAnchor().getText().createTextCursorByRange(found[0].getAnchor().getStart())
            end.gotoEndOfParagraph(False)
            doc.getCurrentController().select(end)
        except Exception:
            pass
    elif writer.object_selected(doc):
        return
    _open_curve_panel(doc, spec, None)


def tutorial(doc):
    """Ouvre le tutoriel (copie sans nom : l'original reste intact)."""
    path = runtime.tutorial_path(S.lang())
    if path is None:
        writer.message(doc, S.t("tutorial_missing"))
        return
    writer.open_template(path)


def about(doc):
    """Notice « À propos / licence » (avis interactif recommandé par la GNU GPL v3)."""
    head = "MathCursor %s\n" % services.version()
    if _g["update"]:
        head += S.t("update_available") % _g["update"] + "\n" + services.DOWNLOAD_PAGE + "\n"
    writer.message(doc, head + "\n" + (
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
        "of the GNU GPL v3 or any later version."), S.t("about_title"))
