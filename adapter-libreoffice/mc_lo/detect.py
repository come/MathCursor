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
"""Du paragraphe au candidat : quoi proposer au caret (sans UNO).

Tourne dans le fil de travail (auto-détection) ou sur le fil UI (Ctrl+Espace).
Ne touche que du texte et les clients stdio du cœur Rust. Les offsets rendus
sont en points de code, dans le texte du paragraphe (`paragraph.Paragraph`).
"""
from . import paragraph as P
from . import relations as R


class Candidate(object):
    """Proposition au caret : zone [start, end) du paragraphe, une lecture
    StarMath et un LaTeX d'affichage par candidat. `kind` : "zone" (équation),
    "rel" (ligne de chaîne), "system" (système d'équations)."""

    __slots__ = ("kind", "start", "end", "sms", "labels", "meta", "sig")

    def __init__(self, kind, start, end, sms, labels, meta, sig):
        self.kind = kind
        self.start = start
        self.end = end
        self.sms = sms
        self.labels = labels
        self.meta = meta
        self.sig = sig


def _ok(res):
    return bool(res) and res.get("decision") != "erreur" and bool(res.get("ranked"))


def _trimmed(text):
    lead = len(text) - len(text.lstrip())
    end = len(text.rstrip())
    return lead, end


def _same_line(para, caret, engine, culture):
    """Relation tapée juste derrière une équation MathCursor, sur la même ligne
    (`f(x)` validé, puis `=2`) : UNE formule, relue depuis la saisie réunie
    (ADR 2026-10-14-Feat-chain-same-line-merge). Renvoie (traité ?, candidat)."""
    text = para.text
    last = None
    for k, (_s, e) in enumerate(para.omath):
        if e <= caret:
            last = k
    if last is None:
        return False, None
    s, e = para.omath[last]
    tail = text[e:]
    src = para.sources[last] if last < len(para.sources) else None
    if P.OBJ in tail or not src or src[0] != "eq":
        return False, None
    rel = R.detect_relation_line(tail)
    if rel is None:
        return False, None
    if not rel[3]:
        return True, None  # marqueur seul : attendre la suite
    steno = src[1][0][0] + " " + tail.strip()
    res = engine.analyze(steno, culture)
    if not _ok(res):
        return False, None
    ranked = res["ranked"]
    labels = [c["latex"] for c in ranked]
    end = len(text.rstrip())
    return True, Candidate("zone", s, end, [c["starmath"] for c in ranked], labels,
                           {"rel": None, "steno": steno, "sameline": True},
                           (s, end, tuple(labels), "sameline"))


def _block(para, caret, engine, culture):
    """Fusion sur la même ligne, système ou ligne de chaîne : hors moteur.
    Renvoie (traité ?, candidat ou None)."""
    text = para.text
    if P.OBJ in text:
        return _same_line(para, caret, engine, culture)
    if R.find_open_brace(text) >= 0:
        lead, end = _trimmed(text)
        payload = text[lead:end].replace("\n", ";")  # Maj+Entrée = ligne du système
        comp = engine.compose_system(payload, culture)
        if not comp or not comp.get("starmath"):
            return True, None
        return True, Candidate("system", lead, end, [comp["starmath"]], [comp["latex"]],
                               {"system": True, "steno": text[lead:end]},
                               (lead, end, ("system", payload)))
    rel = R.detect_relation_line(text)
    if rel is not None:
        _typed, mlatex, _is_conn, rest = rel
        if not rest:
            return True, None  # marqueur seul (« = » en cours de frappe)
        res = engine.analyze(rest, culture)
        if not _ok(res):
            return True, None
        ranked = res["ranked"]
        labels = [mlatex + c["latex"] for c in ranked]  # affichage : marqueur préfixé
        lead, end = _trimmed(text)
        return True, Candidate("rel", lead, end, [c["starmath"] for c in ranked], labels,
                               {"rel": rel, "steno": text[lead:end]},
                               (lead, end, tuple(labels), "rel"))
    return False, None


def _payload(para, caret):
    t = para.text
    d = {"text": t, "caret": P.u16_index(t, caret),
         "omath": [[P.u16_index(t, s), P.u16_index(t, e)] for s, e in para.omath]}
    if para.has_scripts:
        d["scripts"] = P.u16_mask(t, para.mask)
    return d


def _zone(para, res):
    if not _ok(res) or res.get("start", -1) < 0:
        return None
    t = para.text
    s, e = P.cp_index(t, res["start"]), P.cp_index(t, res["end"])
    if e <= s:
        return None
    ranked = res["ranked"]
    labels = [c["latex"] for c in ranked]
    return Candidate("zone", s, e, [c["starmath"] for c in ranked], labels,
                     {"rel": None, "steno": t[s:e]}, (s, e, tuple(labels)))


def auto(para, caret, engine, ner, culture):
    """Auto-détection à la frappe : bloc, sinon zone NER lue par le moteur."""
    text = para.text
    if not text or caret <= 0 or P.exit_signal(text, caret):
        return None
    handled, cand = _block(para, caret, engine, culture)
    if handled:
        return cand
    window, cut = P.ner_window(text, para.omath, caret)
    if not window.strip():
        return None
    z = ner.detect(window, P.u16_index(window, caret - cut))
    if z is None:
        return None
    s = cut + P.cp_index(window, z[0])
    e = cut + P.cp_index(window, z[1])
    if caret < s or caret > e:
        return None
    payload = _payload(para, caret)
    payload["zone"] = [P.u16_index(text, s), P.u16_index(text, e)]
    return _zone(para, engine.zone("AUTO", payload, culture))


def manual(para, caret, engine, culture):
    """Ctrl+Espace sans sélection : bloc, sinon plus longue zone lisible au caret."""
    if not para.text.strip():
        return None
    handled, cand = _block(para, caret, engine, culture)
    if handled:
        return cand
    return _zone(para, engine.zone("TRIGGER", _payload(para, caret), culture))


def extended(para, start, end, engine, culture):
    """Ctrl+Espace popup ouverte : la zone [start, end) étendue d'un cran à gauche."""
    t = para.text
    payload = _payload(para, end)
    payload["start"] = P.u16_index(t, start)
    payload["end"] = P.u16_index(t, end)
    res = engine.zone("EXTEND", payload, culture)
    if not res or res.get("start", -1) < 0:
        return None
    payload["zone"] = [res["start"], payload["end"]]
    payload["exact"] = True
    return _zone(para, engine.zone("AUTO", payload, culture))
