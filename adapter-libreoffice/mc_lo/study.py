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
"""Tableau de signe / de variation : règles pures (sans UNO). Port de
`adapter-vsto/.../Host/StudyTableTemplate.cs`, mêmes noms de styles pour qu'un
tableau garde ses rôles d'un traitement de texte à l'autre.

Structure : une colonne d'étiquettes, puis des colonnes qui alternent
FRONTIÈRE (une valeur de x : étroite) et INTERVALLE (entre deux valeurs :
large). La ligne x en tête ; dessous, des lignes de signe ou de variation. Le
rôle de chaque case est porté par le style de son paragraphe.
"""

ARROW_UP = "↗"     # ↗
ARROW_DOWN = "↘"   # ↘
ARROW_RIGHT = "→"  # →
MINUS = "−"
PRIME = "′"
FORBIDDEN_BAR = "‖"  # ‖ : valeur interdite

# genres de ligne et de colonne
X, SIGN, VARIATION = "x", "sign", "variation"
LABEL, FRONTIER, INTERVAL = "label", "frontier", "interval"
# rôles de case
R_LABEL, R_FRONTIER, R_FORBIDDEN, R_INTERVAL, R_ARROW = "label", "frontier", "forbidden", "interval", "arrow"

LABEL_X_STYLE = "MathCursor Ligne x"
LABEL_SIGN_STYLE = "MathCursor Ligne signe"
LABEL_VARIATION_STYLE = "MathCursor Ligne variation"
FRONTIER_STYLE = "MathCursor Frontière"
FORBIDDEN_STYLE = "MathCursor Valeur interdite"
INTERVAL_STYLE = "MathCursor Intervalle"
HEADER_FRONTIER_STYLE = "MathCursor En-tête valeur"
HEADER_INTERVAL_STYLE = "MathCursor En-tête intervalle"
ARROW_STYLE = "MathCursor Flèche"
ALL_STYLES = (LABEL_X_STYLE, LABEL_SIGN_STYLE, LABEL_VARIATION_STYLE, FRONTIER_STYLE,
              FORBIDDEN_STYLE, INTERVAL_STYLE, HEADER_FRONTIER_STYLE, HEADER_INTERVAL_STYLE,
              ARROW_STYLE)

BODY_FONT_PT = 11.0
ARROW_FONT_PT = 26.0
ARROW_COLOR = 0x404040
HEADER_BACKGROUND = 0xEEF2F8
HEADER_TEXT = 0x1F3A5F
VARIATION_ROW_HEIGHT_PT = 54.0
LABEL_COLUMN_PCT = 16.0
MAX_FRONTIER_PCT = 10.0
_FRONTIER_SHARE = 0.45
VALUE_COLUMN_COUNT = 5

# actions de la popup de case
A_UP, A_DOWN, A_RIGHT = "arrow_up", "arrow_down", "arrow_right"
A_ZERO, A_FORBIDDEN = "zero", "toggle_forbidden"
A_VALUE_LEFT, A_VALUE_RIGHT, A_DELETE_VALUE = "add_value_left", "add_value_right", "delete_value"
A_SIGN_ROW, A_VARIATION_ROW, A_DELETE_ROW = "add_sign_row", "add_variation_row", "delete_row"


class Cell(object):
    __slots__ = ("text", "italic", "math")

    def __init__(self, text="", italic=False, math=False):
        self.text = text
        self.italic = italic
        self.math = math


def build(kind):
    """Gabarit de départ : `kind` = SIGN (ligne x + une ligne de signe) ou
    VARIATION (ligne x, f′(x), f(x)). Renvoie (genres de ligne, lignes de Cell)."""
    x_row = [Cell("x", italic=True), Cell(MINUS + "∞"), Cell(), Cell("0"), Cell(),
             Cell("+∞")]
    signs = [Cell(), Cell("+"), Cell("0"), Cell(MINUS), Cell()]
    if kind == SIGN:
        return [X, SIGN], [x_row, [Cell("f(x)", math=True)] + signs]
    return ([X, SIGN, VARIATION],
            [x_row,
             [Cell("f" + PRIME + "(x)", math=True)] + signs,
             [Cell("f(x)", math=True), Cell(), Cell(ARROW_UP), Cell(), Cell(ARROW_DOWN), Cell()]])


def template_column_kind(column):
    return LABEL if column == 0 else FRONTIER if column % 2 == 1 else INTERVAL


def role_for(row, column, forbidden=False):
    if row is None or column is None:
        return None
    if column == LABEL:
        return R_LABEL
    if column == FRONTIER:
        return R_FORBIDDEN if forbidden and row != X else R_FRONTIER
    return R_ARROW if row == VARIATION else R_INTERVAL


def style_for(role, row):
    if role == R_LABEL:
        return LABEL_X_STYLE if row == X else LABEL_VARIATION_STYLE if row == VARIATION else LABEL_SIGN_STYLE
    if role == R_FRONTIER:
        return HEADER_FRONTIER_STYLE if row == X else FRONTIER_STYLE
    if role == R_FORBIDDEN:
        return FORBIDDEN_STYLE
    if role == R_INTERVAL:
        return HEADER_INTERVAL_STYLE if row == X else INTERVAL_STYLE
    if role == R_ARROW:
        return ARROW_STYLE
    return None


def row_kind_from_label_style(name):
    return {LABEL_X_STYLE: X, LABEL_SIGN_STYLE: SIGN, LABEL_VARIATION_STYLE: VARIATION}.get(name)


def column_kind_from_x_row_style(name):
    return {LABEL_X_STYLE: LABEL, HEADER_FRONTIER_STYLE: FRONTIER, FRONTIER_STYLE: FRONTIER,
            HEADER_INTERVAL_STYLE: INTERVAL, INTERVAL_STYLE: INTERVAL}.get(name)


def choices_for(role, row, can_delete_value, can_delete_row, explicit=False):
    """Actions proposées dans une case. `explicit` (Ctrl+Espace dans la case) :
    la ligne x propose en plus d'ajouter ou de supprimer une valeur, qu'elle ne
    propose jamais d'elle-même (on y écrit)."""
    if role == R_LABEL:
        out = [A_SIGN_ROW, A_VARIATION_ROW]
        if can_delete_row and row != X:
            out.append(A_DELETE_ROW)
        return out
    if role == R_FRONTIER and row == X:
        if not explicit:
            return []
        out = [A_VALUE_LEFT, A_VALUE_RIGHT]
        if can_delete_value:
            out.append(A_DELETE_VALUE)
        return out
    if role == R_FRONTIER:
        return [A_ZERO, A_FORBIDDEN]
    if role == R_FORBIDDEN:
        return [A_FORBIDDEN]
    if role == R_ARROW:
        return [A_UP, A_DOWN, A_RIGHT]
    return []


def arrow_text(action):
    return {A_UP: ARROW_UP, A_DOWN: ARROW_DOWN, A_RIGHT: ARROW_RIGHT}.get(action)


def column_widths(columns):
    """Largeurs en pourcentage : étiquettes fixes, frontières étroites,
    intervalles qui se partagent le reste."""
    frontiers = sum(1 for k in columns if k == FRONTIER)
    intervals = sum(1 for k in columns if k == INTERVAL)
    rest = 100.0 - LABEL_COLUMN_PCT
    frontier = 0.0 if not frontiers else min(MAX_FRONTIER_PCT, rest * _FRONTIER_SHARE / frontiers)
    interval = 0.0 if not intervals else max(1.0, (rest - frontier * frontiers) / intervals)
    return [LABEL_COLUMN_PCT if k == LABEL else frontier if k == FRONTIER else interval
            for k in columns]


def plan_add_value(frontier, right, column_count):
    """Nouvelle valeur de x à côté de la frontière d'index `frontier` : (index
    d'insertion, genre de la 1re nouvelle colonne, genre de la 2e)."""
    if frontier < 1 or frontier >= column_count:
        raise IndexError(frontier)
    return (frontier + 1, INTERVAL, FRONTIER) if right else (frontier, FRONTIER, INTERVAL)


def plan_delete_value(columns, frontier):
    """Colonnes à supprimer (index décroissants) pour retirer une valeur de x et
    un intervalle voisin. None s'il ne resterait pas deux valeurs."""
    if frontier < 0 or frontier >= len(columns) or columns[frontier] != FRONTIER:
        return None
    if sum(1 for k in columns if k == FRONTIER) <= 2:
        return None
    neighbor = frontier + 1 if frontier + 1 < len(columns) and columns[frontier + 1] == INTERVAL \
        else frontier - 1
    if neighbor < 0 or columns[neighbor] != INTERVAL:
        return None
    return [max(frontier, neighbor), min(frontier, neighbor)]


def is_plain_value(text):
    """Valeur de x sans rien à convertir : vide, nombre, ±∞."""
    t = (text or "").strip()
    return all(c.isdigit() or c in "+-" + MINUS + ",.∞ " for c in t)


def _slope(arrow):
    a = (arrow or "").strip()
    return 1 if a == ARROW_UP else -1 if a == ARROW_DOWN else 0


def extremum_align(left_arrow, right_arrow):
    """Alignement vertical d'une valeur dans une ligne de variation, selon les
    flèches voisines : "top" (maximum), "bottom" (minimum) ou "center"."""
    l, r = _slope(left_arrow), _slope(right_arrow)
    has_left, has_right = left_arrow is not None, right_arrow is not None
    if has_left and has_right:
        if l > 0 and r < 0:
            return "top"
        if l < 0 and r > 0:
            return "bottom"
        return "center"
    if has_right:  # début de tableau : on part d'en bas si ça monte
        return "bottom" if r > 0 else "top" if r < 0 else "center"
    if has_left:   # fin de tableau : on arrive en haut si ça monte
        return "top" if l > 0 else "bottom" if l < 0 else "center"
    return "center"
