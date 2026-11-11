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
"""Lignes de chaîne et systèmes : détection côté adapter (pur, sans UNO).

Port de `rust/mc-engine/src/chain.rs` (lui-même port de RelationMarkers.cs).
Sert à reconnaître une LIGNE de chaîne (`= …`, `<=> …`) et à n'envoyer que le
reste au moteur, qui renvoie « erreur » sur une relation en tête.
"""

# (forme tapée, LaTeX d'affichage, connecteur ?, marqueur-mot ?). Ordre =
# longueur décroissante (plus-long-match).
CHAIN_MARKERS = [
    ("approx", "\\approx ", False, True),
    ("environ", "\\approx ", False, True),
    ("env", "\\approx ", False, True),
    ("<=>", "\\Leftrightarrow ", True, False),
    ("=>", "\\Rightarrow ", True, False),
    ("<=", "\\leq ", False, False),
    (">=", "\\geq ", False, False),
    ("!=", "\\neq ", False, False),
    ("⟺", "\\Leftrightarrow ", True, False),  # ⟺
    ("⇔", "\\Leftrightarrow ", True, False),  # ⇔
    ("⟹", "\\Rightarrow ", True, False),      # ⟹
    ("⇒", "\\Rightarrow ", True, False),      # ⇒
    ("≤", "\\leq ", False, False),            # ≤
    ("≥", "\\geq ", False, False),            # ≥
    ("≠", "\\neq ", False, False),            # ≠
    ("≈", "\\approx ", False, False),         # ≈
    ("=", "=", False, False),
    ("<", "<", False, False),
    (">", ">", False, False),
]


def find_open_brace(text):
    """Position d'une accolade `{` NON fermée (la plus externe), ou -1 : ouvreur
    de système, n'importe où dans la ligne (`f(x) = {…`)."""
    depth = 0
    pos = -1
    for i, c in enumerate(text):
        if c == "{":
            if depth == 0:
                pos = i
            depth += 1
        elif c == "}" and depth > 0:
            depth -= 1
            if depth == 0:
                pos = -1
    return pos if depth > 0 else -1


def detect_relation_line(line):
    """(forme tapée, LaTeX du marqueur, connecteur ?, reste) si la ligne commence
    par un marqueur de chaîne, sinon None."""
    s = line.lstrip()
    if not s:
        return None
    for typed, latex, is_conn, is_word in CHAIN_MARKERS:
        head = s[:len(typed)]
        if is_word:
            if head.lower() != typed.lower():
                continue
            nxt = s[len(typed):len(typed) + 1]
            if nxt and nxt.isalpha():
                continue  # « approximation » ne matche pas « approx »
        elif head != typed:
            continue
        rest = s[len(typed):].lstrip(" ").rstrip("\r\n")
        return (typed, latex, is_conn, rest)
    return None
