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
"""Tableau de signe / de variation dans Writer (UNO, fil UI) : insertion du
gabarit, lecture des rôles, actions de la popup de case, mise en forme.

Un vrai tableau Writer : chaque case reste une case où l'on tape (et où
MathCursor convertit). Les rôles sont des styles de paragraphe (`study.py`) :
ils voyagent avec le copier-coller et l'enregistrement.

Écarts assumés avec Word (ADR 2026-11-12-Feat-libreoffice-study-tables) : la
valeur interdite est un caractère « ‖ » et non une double ligne sur toute la
hauteur ; pas de filet vertical sous un 0 ; pas de réduction automatique de la
police ; une valeur écrite dans un intervalle de la ligne x ne crée pas de
colonne (passer par Ctrl+Espace dans une valeur de x).
"""
import uno

from . import study as T

_FRAME = 26      # 0,75 pt : cadre extérieur
_RULE = 18       # 0,5 pt : séparateurs
_PT = 35.28      # 1 pt en 1/100 mm


def _line(width=0, color=0):
    from com.sun.star.table import BorderLine2
    b = BorderLine2()
    if width:
        b.OuterLineWidth = width
        b.LineWidth = width
        b.Color = color
    return b


# ── styles ───────────────────────────────────────────────────────────────────
def ensure_styles(doc):
    """Crée dans le document les styles de paragraphe qui portent les rôles."""
    styles = doc.getStyleFamilies().getByName("ParagraphStyles")
    center = uno.Enum("com.sun.star.style.ParagraphAdjust", "CENTER")
    for name in T.ALL_STYLES:
        if styles.hasByName(name):
            continue
        st = doc.createInstance("com.sun.star.style.ParagraphStyle")
        styles.insertByName(name, st)
        st.setPropertyValue("ParaAdjust", center)
        st.setPropertyValue("CharHeight", T.BODY_FONT_PT)
        if name == T.ARROW_STYLE:
            st.setPropertyValue("CharHeight", T.ARROW_FONT_PT)
            st.setPropertyValue("CharColor", T.ARROW_COLOR)
        elif name == T.FORBIDDEN_STYLE:
            st.setPropertyValue("CharHeight", 16.0)
            st.setPropertyValue("CharColor", T.ARROW_COLOR)
        elif name in (T.LABEL_X_STYLE, T.LABEL_SIGN_STYLE, T.LABEL_VARIATION_STYLE,
                      T.HEADER_FRONTIER_STYLE, T.HEADER_INTERVAL_STYLE):
            st.setPropertyValue("CharWeight", 150.0)
            st.setPropertyValue("CharColor", T.HEADER_TEXT)


# ── cases ────────────────────────────────────────────────────────────────────
def _cell(table, row, col):
    return table.getCellByPosition(col, row)


def _style_of(cell):
    try:
        return cell.createEnumeration().nextElement().ParaStyleName
    except Exception:
        return ""


def _set_style(cell, name):
    cur = cell.createTextCursor()
    cur.gotoStart(False)
    cur.gotoEnd(True)
    cur.setPropertyValue("ParaStyleName", name)


def _set_text(cell, text, style=None):
    style = style or _style_of(cell)
    cell.setString(text)
    if style:
        _set_style(cell, style)


def _name(row, col):
    """(ligne 2, colonne 1) -> « B3 »."""
    letters = ""
    n = col + 1
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(ord("A") + rem) + letters
    return "%s%d" % (letters, row + 1)


def _block(table, row0, col0, row1, col1):
    """Curseur de tableau couvrant le bloc de cases. Fond et bordures se posent
    par LUI : les poser sur une case (`cell.BackColor`, `cell.RightBorder`)
    fait tomber LibreOffice à la fermeture du document (constaté le 2026-11-12,
    LibreOffice 24/25, tableau nu compris)."""
    cur = table.createCursorByCellName(_name(row0, col0))
    if (row1, col1) != (row0, col0):
        cur.gotoCellByName(_name(row1, col1), True)
    return cur


def _position(name):
    """« B3 » -> (ligne 2, colonne 1)."""
    letters = "".join(c for c in name if c.isalpha())
    digits = "".join(c for c in name if c.isdigit())
    col = 0
    for c in letters:
        col = col * 26 + (ord(c.upper()) - ord("A") + 1)
    return int(digits) - 1, col - 1


class Structure(object):
    """Rôles lus dans le tableau : genre de chaque ligne et de chaque colonne,
    colonnes de valeur interdite."""

    def __init__(self, rows, columns, forbidden):
        self.rows = rows
        self.columns = columns
        self.forbidden = forbidden


def read(table):
    """Structure du tableau, ou None si ce n'est pas un tableau MathCursor."""
    try:
        nrows = table.getRows().getCount()
        ncols = table.getColumns().getCount()
        if T.row_kind_from_label_style(_style_of(_cell(table, 0, 0))) != T.X:
            return None
        rows = [T.row_kind_from_label_style(_style_of(_cell(table, r, 0))) for r in range(nrows)]
        columns = [T.column_kind_from_x_row_style(_style_of(_cell(table, 0, c))) for c in range(ncols)]
        if None in rows or None in columns:
            return None
        forbidden = set()
        for c in range(1, ncols):
            if columns[c] == T.FRONTIER and any(
                    _style_of(_cell(table, r, c)) == T.FORBIDDEN_STYLE for r in range(1, nrows)):
                forbidden.add(c)
        return Structure(rows, columns, forbidden)
    except Exception:
        return None


def locate(doc, text_range=None):
    """(tableau, structure, ligne, colonne) de la case qui contient le caret
    (ou `text_range`), ou None hors d'un tableau MathCursor."""
    try:
        rng = text_range if text_range is not None else doc.getCurrentController().getViewCursor()
        table = rng.TextTable
        cell = rng.Cell
        if table is None or cell is None:
            return None
        s = read(table)
        if s is None:
            return None
        row, col = _position(cell.CellName)
        if row >= len(s.rows) or col >= len(s.columns):
            return None
        return table, s, row, col
    except Exception:
        return None


def role_at(s, row, col):
    return T.role_for(s.rows[row], s.columns[col], col in s.forbidden)


def choices(s, row, col, explicit=False):
    role = role_at(s, row, col)
    frontiers = sum(1 for k in s.columns if k == T.FRONTIER)
    return T.choices_for(role, s.rows[row], frontiers > 2, len(s.rows) > 2, explicit)


# ── mise en forme ────────────────────────────────────────────────────────────
def reapply(table):
    """Repose largeurs, bordures, fonds, hauteurs et alignements d'après les rôles."""
    from com.sun.star.table import TableBorder2
    s = read(table)
    if s is None:
        return
    nrows, ncols = len(s.rows), len(s.columns)

    # largeurs
    try:
        total = table.TableColumnRelativeSum
        widths = T.column_widths(s.columns)
        seps = list(table.TableColumnSeparators)
        acc = 0.0
        for i in range(min(len(seps), ncols - 1)):
            acc += widths[i]
            seps[i].Position = int(round(total * acc / 100.0))
        table.TableColumnSeparators = tuple(seps)
    except Exception:
        pass

    # cadre + séparateurs horizontaux ; pas de filet entre les colonnes de valeurs
    border = TableBorder2()
    for name in ("TopLine", "BottomLine", "LeftLine", "RightLine"):
        setattr(border, name, _line(_FRAME))
        setattr(border, "Is%sValid" % name, True)
    border.HorizontalLine = _line(_RULE)
    border.IsHorizontalLineValid = True
    border.VerticalLine = _line()
    border.IsVerticalLineValid = True
    table.setPropertyValue("TableBorder2", border)

    center = uno.getConstantByName("com.sun.star.text.VertOrientation.CENTER")
    top = uno.getConstantByName("com.sun.star.text.VertOrientation.TOP")
    bottom = uno.getConstantByName("com.sun.star.text.VertOrientation.BOTTOM")
    rows = table.getRows()
    for r in range(nrows):
        row = rows.getByIndex(r)
        if s.rows[r] == T.VARIATION:
            row.IsAutoHeight = False
            row.Height = int(T.VARIATION_ROW_HEIGHT_PT * _PT)
        else:
            row.IsAutoHeight = True
        for c in range(ncols):
            cell = _cell(table, r, c)
            align = center
            if s.rows[r] == T.VARIATION and s.columns[c] == T.FRONTIER and c not in s.forbidden:
                left = _cell(table, r, c - 1).getString() if c - 1 >= 1 else None
                right = _cell(table, r, c + 1).getString() if c + 1 < ncols else None
                how = T.extremum_align(left, right)
                align = top if how == "top" else bottom if how == "bottom" else center
            cell.VertOrient = align

    # fonds : ligne x et colonne d'étiquettes teintées, le reste sans fond (la
    # teinte sépare la colonne d'étiquettes ; `RightBorder` par ce curseur
    # borderait les paragraphes, pas les cases)
    if nrows > 1 and ncols > 1:
        _block(table, 1, 1, nrows - 1, ncols - 1).setPropertyValue("BackColor", -1)
    _block(table, 0, 0, 0, ncols - 1).setPropertyValue("BackColor", T.HEADER_BACKGROUND)
    _block(table, 0, 0, nrows - 1, 0).setPropertyValue("BackColor", T.HEADER_BACKGROUND)


def _restyle(table):
    """Chaque case reprend le style de son rôle (après ajout de ligne ou de colonne)."""
    s = read(table)
    if s is None:
        return
    for r in range(len(s.rows)):
        for c in range(len(s.columns)):
            role = T.role_for(s.rows[r], s.columns[c], c in s.forbidden)
            _set_style(_cell(table, r, c), T.style_for(role, s.rows[r]))


# ── insertion ────────────────────────────────────────────────────────────────
def insert(doc, kind, make_formula):
    """Insère le gabarit à la place du paragraphe vide courant, sinon dessous.
    `make_formula(cellule, curseur, texte)` pose une étiquette en formule.
    Le caret arrive sur la valeur de x du milieu, sélectionnée."""
    ensure_styles(doc)
    row_kinds, rows = T.build(kind)
    ctrl = doc.getCurrentController()
    vc = ctrl.getViewCursor()
    text = vc.getText()
    here = text.createTextCursorByRange(vc.getStart())
    here.gotoStartOfParagraph(False)
    here.gotoEndOfParagraph(True)
    if here.getString().strip():
        here.collapseToEnd()
        text.insertControlCharacter(
            here, uno.getConstantByName("com.sun.star.text.ControlCharacter.PARAGRAPH_BREAK"), False)
    else:
        here.collapseToStart()
    table = doc.createInstance("com.sun.star.text.TextTable")
    table.initialize(len(rows), len(rows[0]))
    text.insertTextContent(here, table, False)
    italic = uno.Enum("com.sun.star.awt.FontSlant", "ITALIC")
    for r, row in enumerate(rows):
        for c, spec in enumerate(row):
            cell = _cell(table, r, c)
            role = T.role_for(row_kinds[r], T.template_column_kind(c))
            style = T.style_for(role, row_kinds[r])
            if spec.math:
                _set_text(cell, "", style)
                try:
                    make_formula(cell, cell.createTextCursor(), spec.text)
                except Exception:
                    _set_text(cell, spec.text, style)
            else:
                _set_text(cell, spec.text, style)
                if spec.italic:
                    cur = cell.createTextCursor()
                    cur.gotoStart(False)
                    cur.gotoEnd(True)
                    cur.setPropertyValue("CharPosture", italic)
    reapply(table)
    middle = _cell(table, 0, 3)
    vc.gotoRange(middle.getStart(), False)
    vc.goRight(len(middle.getString()), True)  # « 0 » sélectionné : taper le remplace
    return table


# ── actions ──────────────────────────────────────────────────────────────────
def apply(doc, table, row, col, action):
    """Exécute une action de la popup de case, puis remet le tableau en forme."""
    s = read(table)
    if s is None:
        return
    vc = doc.getCurrentController().getViewCursor()
    rows, cols = table.getRows(), table.getColumns()

    def goto(r, c):
        vc.gotoRange(_cell(table, r, c).getStart(), False)

    arrow = T.arrow_text(action)
    if arrow is not None:
        cell = _cell(table, row, col)
        _set_text(cell, arrow, T.ARROW_STYLE)
        vc.gotoRange(cell.getEnd(), False)
    elif action == T.A_ZERO:
        cell = _cell(table, row, col)
        _set_text(cell, "0", T.FRONTIER_STYLE)
        vc.gotoRange(cell.getEnd(), False)
    elif action == T.A_FORBIDDEN:
        on = col not in s.forbidden
        for r in range(1, len(s.rows)):
            _set_text(_cell(table, r, col), T.FORBIDDEN_BAR if on else "",
                      T.FORBIDDEN_STYLE if on else T.FRONTIER_STYLE)
        goto(0, col)
    elif action in (T.A_VALUE_LEFT, T.A_VALUE_RIGHT):
        at, first, second = T.plan_add_value(col, action == T.A_VALUE_RIGHT, len(s.columns))
        cols.insertByIndex(at, 2)
        _set_text(_cell(table, 0, at), "", T.style_for(
            T.R_FRONTIER if first == T.FRONTIER else T.R_INTERVAL, T.X))
        _set_text(_cell(table, 0, at + 1), "", T.style_for(
            T.R_FRONTIER if second == T.FRONTIER else T.R_INTERVAL, T.X))
        for r in range(1, len(s.rows)):
            _set_text(_cell(table, r, at), "")
            _set_text(_cell(table, r, at + 1), "")
        _restyle(table)
        goto(0, at if first == T.FRONTIER else at + 1)
    elif action == T.A_DELETE_VALUE:
        plan = T.plan_delete_value(s.columns, col)
        if plan is None:
            return
        for c in plan:  # index décroissants
            cols.removeByIndex(c, 1)
        goto(0, min(plan[1], table.getColumns().getCount() - 1))
    elif action in (T.A_SIGN_ROW, T.A_VARIATION_ROW):
        new = row + 1
        rows.insertByIndex(new, 1)
        kind = T.VARIATION if action == T.A_VARIATION_ROW else T.SIGN
        for c in range(len(s.columns)):
            role = T.role_for(kind, s.columns[c], c in s.forbidden)
            _set_text(_cell(table, new, c), T.FORBIDDEN_BAR if role == T.R_FORBIDDEN else "",
                      T.style_for(role, kind))
        goto(new, 0)
    elif action == T.A_DELETE_ROW:
        if row < 1 or len(s.rows) <= 2:
            return
        rows.removeByIndex(row, 1)
        goto(row - 1, 0)
    reapply(table)
