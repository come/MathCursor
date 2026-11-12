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
"""Texte d'un paragraphe Writer, tel que le voit le curseur (pur, sans UNO).

Writer compte une position de curseur par caractère ET par objet ancré comme
caractère (formule, champ, note), mais le texte lu ne contient pas ces objets.
On reconstruit donc le texte depuis les portions du paragraphe, un objet
devenant `OBJ` : offsets et positions de curseur coïncident, et les objets
donnent les régions de formule. ADR 2026-11-11-Feat-libreoffice-triggers.

Les offsets Python sont en points de code (comme le curseur Writer) ; le cœur
Rust compte en unités UTF-16 : `u16_index` / `cp_index` convertissent.
"""

OBJ = "￼"

# Portions : ("text", chaîne, échappement) ou ("obj", nombre de positions,
# sources) ; `sources` (optionnel) = une entrée par objet : None, ou
# (genre, lignes) pour une formule MathCursor (cf. source.py).
TEXT = "text"
OBJECT = "obj"


# Ce que la correction automatique de Writer met à la place de ce qu'on tape
# (« - » entre deux espaces devient « – », l'apostrophe devient « ’ »…) et que
# le moteur ne connaît pas. Remplacement caractère pour caractère : les offsets
# ne bougent pas. Port de `AutocorrectNormalizer.cs`, sans le repli des accents
# (le texte normalisé sert aussi au retour à la saisie).
_AUTOCORRECT = {
    "–": "-", "—": "-", "−": "-",                    # – — −
    "‘": "'", "’": "'", "‚": "'", "′": "'",     # ‘ ’ ‚ ′
    "“": '"', "”": '"', "„": '"', "″": '"',     # “ ” „ ″
    " ": " ", " ": " ",                                   # espaces insécables
}
_AUTOCORRECT_TABLE = {ord(k): v for k, v in _AUTOCORRECT.items()}


def normalize(s):
    """Texte tel que le moteur doit le lire (même longueur que `s`)."""
    return (s or "").translate(_AUTOCORRECT_TABLE)


class Paragraph(object):
    """`text` : texte avec `OBJ` ; `mask` : un caractère par position, `_`
    indice, `^` exposant, `.` normal ; `omath` : régions [début, fin) des objets ;
    `sources` : pour chaque région, None ou (genre, lignes) d'une formule MathCursor.
    `text` est NORMALISÉ (`normalize`) ; `raw` garde le texte exact du document,
    de même longueur."""

    __slots__ = ("text", "raw", "mask", "omath", "sources")

    def __init__(self, text, mask, omath, sources=None):
        self.raw = text
        self.text = normalize(text)
        self.mask = mask
        self.omath = omath
        self.sources = sources if sources is not None else [None] * len(omath)

    @property
    def has_scripts(self):
        return "_" in self.mask or "^" in self.mask


def build(portions):
    """Assemble les portions d'un paragraphe (dans l'ordre du document)."""
    text, mask, omath, sources = [], [], [], []
    pos = 0
    for p in portions:
        if p[0] == TEXT:
            s = p[1] or ""
            esc = p[2] if len(p) > 2 else 0
            kind = "^" if esc and esc > 0 else ("_" if esc and esc < 0 else ".")
            text.append(s)
            mask.append(kind * len(s))
            pos += len(s)
        elif p[0] == OBJECT:
            n = int(p[1])
            srcs = list(p[2]) if len(p) > 2 and p[2] else []
            for k in range(n):
                text.append(OBJ)
                mask.append(".")
                omath.append((pos, pos + 1))
                sources.append(srcs[k] if k < len(srcs) else None)
                pos += 1
    return Paragraph("".join(text), "".join(mask), omath, sources)


def u16_index(text, cp):
    """Offset en points de code -> offset en unités UTF-16."""
    cp = max(0, min(cp, len(text)))
    return cp + sum(1 for c in text[:cp] if ord(c) > 0xFFFF)


def cp_index(text, u16):
    """Offset en unités UTF-16 -> offset en points de code."""
    n = 0
    for i, c in enumerate(text):
        if n >= u16:
            return i
        n += 2 if ord(c) > 0xFFFF else 1
    return len(text)


def u16_mask(text, mask):
    """Masque par point de code -> masque par unité UTF-16."""
    if not any(ord(c) > 0xFFFF for c in text):
        return mask
    return "".join(m * (2 if ord(c) > 0xFFFF else 1) for c, m in zip(text, mask))


def exit_signal(text, caret):
    """Tabulation ou double espace juste avant le caret : « pas maintenant »."""
    if caret <= 0 or caret > len(text):
        return False
    if text[caret - 1] == "\t":
        return True
    return caret >= 2 and text[caret - 1] == " " and text[caret - 2] == " "


def inside_object(omath, caret):
    """Le caret est-il STRICTEMENT dans une région d'objet ? (jamais avec des
    régions d'une position, gardé pour des régions plus larges)."""
    return any(s < caret < e for s, e in omath)


def ner_window(text, omath, caret):
    """Fenêtre de texte donnée au NER : entre l'objet qui précède le caret et
    celui qui le suit (le NER ne doit pas voir `OBJ`). Renvoie (entrée, coupe
    gauche) : un offset dans l'entrée + la coupe = un offset dans le paragraphe."""
    left, right = 0, len(text)
    for s, e in omath:
        if e <= caret:
            left = max(left, e)
        elif s >= caret:
            right = min(right, s)
    return text[left:right], left
