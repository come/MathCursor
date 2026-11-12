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
"""Mise en page de cours (UNO, fil UI) : encadrés (théorème, définition,
exemple, propriété) et colonnes. Ports de `CalloutInserter.cs` et
`ColumnLayoutInserter.cs` ; mêmes couleurs, mêmes règles de curseur.

Un encadré est fait de PARAGRAPHES ordinaires (barre à gauche + fond teinté) :
le texte reste du texte, les formules s'y convertissent comme ailleurs. Les
colonnes sont un tableau d'une ligne sans cadre, séparées par un filet.
"""
import uno

# clé -> (libellé fr, libellé en, couleur d'accent, couleur de fond) ; couleurs
# calquées sur l'add-in Word.
CALLOUTS = {
    "theorem": ("Théorème", "Theorem", 0xB00040, 0xFDF7F9),
    "definition": ("Définition", "Definition", 0x244EA8, 0xF7FAFD),
    "example": ("Exemple", "Example", 0x218258, 0xF6FCF9),
    "property": ("Propriété", "Property", 0xBE2E6E, 0xFEF7FB),
}

_BAR_WIDTH = 79      # 2,25 pt en 1/100 mm
_PADDING = 200       # 2 mm entre la barre et le texte
_RULE_WIDTH = 18     # 0,5 pt : filet entre deux colonnes


def _line(width=0, color=0):
    from com.sun.star.table import BorderLine2
    b = BorderLine2()
    if width:
        b.OuterLineWidth = width
        b.LineWidth = width
        b.Color = color
    return b


def _break():
    return uno.getConstantByName("com.sun.star.text.ControlCharacter.PARAGRAPH_BREAK")


def _frame(cursor, accent, fill):
    """Barre gauche + fond sur les paragraphes couverts par `cursor`."""
    cursor.setPropertyValue("LeftBorder", _line(_BAR_WIDTH, accent))
    for side in ("TopBorder", "BottomBorder", "RightBorder"):
        cursor.setPropertyValue(side, _line())
    cursor.setPropertyValue("LeftBorderDistance", _PADDING)
    cursor.setPropertyValue("ParaBackColor", fill)


def _unframe(cursor):
    for side in ("LeftBorder", "TopBorder", "BottomBorder", "RightBorder"):
        cursor.setPropertyValue(side, _line())
    cursor.setPropertyValue("LeftBorderDistance", 0)
    cursor.setPropertyValue("ParaBackColor", -1)


def insert_callout(doc, key, lang):
    """Encadre les paragraphes de la sélection (ou le paragraphe courant), sous
    un titre. Corps vide : le caret reste dans l'encadré ; sinon il sort dessous."""
    label_fr, label_en, accent, fill = CALLOUTS[key]
    title = (label_fr if lang == "fr" else label_en).upper()
    ctrl = doc.getCurrentController()
    vc = ctrl.getViewCursor()
    text = vc.getText()
    body = text.createTextCursorByRange(vc.getStart())
    body.gotoStartOfParagraph(False)
    end = text.createTextCursorByRange(vc.getEnd())
    end.gotoEndOfParagraph(False)
    body.gotoRange(end.getEnd(), True)
    empty = not body.getString().strip()
    size = body.getPropertyValue("CharHeight") or 12.0

    # 1) titre = nouveau paragraphe AVANT le contenu
    head = text.createTextCursorByRange(body.getStart())
    text.insertControlCharacter(head, _break(), False)
    head.goLeft(1, False)
    head.setPropertyValue("CharWeight", 150.0)          # gras
    head.setPropertyValue("CharColor", accent)
    head.setPropertyValue("CharHeight", max(8.0, float(size) - 2.0))
    head.setPropertyValue("CharKerning", 35)            # capitales légèrement espacées
    text.insertString(head, title, False)

    # 2) bloc entier (titre + contenu) : barre + fond
    block = text.createTextCursorByRange(head.getStart())
    block.gotoStartOfParagraph(False)
    block.gotoRange(end.getEnd(), True)
    _frame(block, accent, fill)
    # le contenu ne garde pas la mise en forme du titre
    content = text.createTextCursorByRange(head.getEnd())
    content.goRight(1, False)
    content.gotoRange(end.getEnd(), True)
    if empty:
        for name, value in (("CharWeight", 100.0), ("CharColor", -1), ("CharHeight", float(size)),
                            ("CharKerning", 0)):
            content.setPropertyValue(name, value)

    # 3) sortie : un paragraphe non encadré sous la boîte si elle finit le texte
    tail = text.createTextCursorByRange(end.getEnd())
    if not tail.goRight(1, False):
        text.insertControlCharacter(tail, _break(), False)
        _unframe(tail)
        for name, value in (("CharWeight", 100.0), ("CharColor", -1), ("CharHeight", float(size)),
                            ("CharKerning", 0)):
            tail.setPropertyValue(name, value)
    if empty:
        inside = text.createTextCursorByRange(head.getEnd())
        inside.goRight(1, False)  # début du corps, juste sous le titre
        vc.gotoRange(inside.getStart(), False)
    else:
        below = text.createTextCursorByRange(end.getEnd())
        below.goRight(1, False)
        vc.gotoRange(below.getStart(), False)


def insert_columns(doc, count):
    """Tableau d'une ligne et `count` colonnes, sans cadre, filet entre les
    colonnes. La sélection éventuelle part dans la première colonne."""
    from com.sun.star.table import TableBorder2
    ctrl = doc.getCurrentController()
    vc = ctrl.getViewCursor()
    text = vc.getText()
    moved = None
    if not vc.isCollapsed():
        try:
            moved = ctrl.getTransferable()
            vc.setString("")
        except Exception:
            moved = None
    here = text.createTextCursorByRange(vc.getStart())
    here.gotoStartOfParagraph(False)
    here.gotoEndOfParagraph(True)
    if here.getString().strip():
        # paragraphe non vide : le tableau vient juste après
        here.collapseToEnd()
        text.insertControlCharacter(here, _break(), False)
    else:
        here.collapseToStart()
    table = doc.createInstance("com.sun.star.text.TextTable")
    table.initialize(1, count)
    text.insertTextContent(here, table, False)

    border = TableBorder2()
    for name in ("TopLine", "BottomLine", "LeftLine", "RightLine", "HorizontalLine"):
        setattr(border, name, _line())
        setattr(border, "Is%sValid" % name, True)
    border.VerticalLine = _line(_RULE_WIDTH if count > 1 else 0, 0x808080)
    border.IsVerticalLineValid = True
    table.setPropertyValue("TableBorder2", border)

    # caret dans la première colonne
    first = table.getCellByName("A1")
    ctrl.getViewCursor().gotoRange(first.getStart(), False)
    if moved is not None:
        try:
            ctrl.insertTransferable(moved)
        except Exception:
            pass
    return table
