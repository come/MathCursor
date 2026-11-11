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
"""Lecture et écriture du document Writer (UNO) : paragraphe au caret, zone,
insertion de la formule, fusion d'un bloc de chaîne. Fil UI uniquement."""
import uno

from . import paragraph as P

STARMATH_CLSID = "078B7ABA-54FC-457F-8551-6147E776A997"

# Portions qui occupent UNE position de curseur sans texte lisible.
_ONE_POSITION = ("TextField", "Footnote", "Annotation", "LineBreak")


def _as_character():
    return uno.Enum("com.sun.star.text.TextContentAnchorType", "AS_CHARACTER")


def _portions(cursor):
    """Portions du paragraphe couvert par `cursor` (limité à sa sélection), au
    format de `paragraph.build`."""
    out = []
    paras = cursor.createEnumeration()
    if not paras.hasMoreElements():
        return out
    para = paras.nextElement()
    if not hasattr(para, "createEnumeration"):
        return out  # tableau : pas un paragraphe
    it = para.createEnumeration()
    as_char = _as_character()
    while it.hasMoreElements():
        portion = it.nextElement()
        kind = portion.TextPortionType
        if kind == "Text":
            esc = 0
            try:
                esc = int(portion.CharEscapement)
            except Exception:
                pass
            out.append((P.TEXT, portion.getString(), esc))
        elif kind == "Frame":
            n = 0
            try:
                contents = portion.createContentEnumeration("com.sun.star.text.TextContent")
                while contents.hasMoreElements():
                    if contents.nextElement().AnchorType == as_char:
                        n += 1
            except Exception:
                n = 1
            if n:
                out.append((P.OBJECT, n))
        elif kind in _ONE_POSITION:
            out.append((P.OBJECT, 1))
    return out


class Snapshot(object):
    """Paragraphe au caret : `para` (texte, masque, objets), `caret` (offset en
    points de code), `start` (curseur replié au début du paragraphe)."""

    __slots__ = ("para", "caret", "start")

    def __init__(self, para, caret, start):
        self.para = para
        self.caret = caret
        self.start = start

    def same_text(self, other):
        return (other is not None and self.caret == other.caret
                and self.para.text == other.para.text and self.para.mask == other.para.mask)


def snapshot(doc):
    """Paragraphe courant, ou None si rien de sûr (sélection active, structure
    inattendue). Garde-fou : avancer de `caret` positions depuis le début du
    paragraphe doit retomber EXACTEMENT sur le caret ; sinon on renonce plutôt
    que d'insérer au mauvais endroit."""
    vc = doc.getCurrentController().getViewCursor()
    if not vc.isCollapsed():
        return None
    text = vc.getText()
    start = text.createTextCursorByRange(vc.getStart())
    start.gotoStartOfParagraph(False)
    full = text.createTextCursorByRange(start.getStart())
    full.gotoEndOfParagraph(True)
    para = P.build(_portions(full))
    head = text.createTextCursorByRange(start.getStart())
    head.gotoRange(vc.getStart(), True)
    caret = 0 if head.isCollapsed() else len(P.build(_portions(head)).text)
    probe = text.createTextCursorByRange(start.getStart())
    if caret:
        probe.goRight(caret, False)
    try:
        if text.compareRegionStarts(probe.getStart(), vc.getStart()) != 0:
            return None
    except Exception:
        return None
    if caret > len(para.text):
        return None
    return Snapshot(para, caret, start)


def zone_range(snap, zstart, zend):
    """Curseur couvrant [zstart, zend) du paragraphe. None si le texte couvert
    n'est pas celui attendu (offsets désalignés)."""
    text = snap.start.getText()
    cur = text.createTextCursorByRange(snap.start.getStart())
    if zstart:
        cur.goRight(zstart, False)
    cur.goRight(zend - zstart, True)
    expected = snap.para.text[zstart:zend].replace(P.OBJ, "")
    if cur.getString() != expected:
        return None
    return cur


def insert_formula(doc, text_range, starmath):
    """Remplace `text_range` par une formule Math, à sa taille naturelle."""
    text = text_range.getText()
    # 1) supprimer la sténo -> point d'insertion. Avec bAbsorb=True, l'objet
    # héritait de la LARGEUR de la sélection (formule étirée) : on insère à un point.
    text_range.setString("")
    obj = doc.createInstance("com.sun.star.text.TextEmbeddedObject")
    obj.CLSID = STARMATH_CLSID
    # ancrage « comme caractère » : la formule vit dans le flux de texte.
    obj.AnchorType = _as_character()
    text.insertTextContent(text_range, obj, False)
    model = obj.Component
    model.Formula = starmath
    # Bloc aligné (chaîne / système : cellules alignr/alignl) : LibreOffice écarte
    # les colonnes d'un `matrix` de 30 % → trou autour du signe. On resserre, sauf
    # si le bloc contient une vraie matrice (ses colonnes se colleraient).
    if "matrix{ align" in starmath and starmath.count("matrix{") == 1:
        try:
            model.RelativeMatrixColumnSpacing = 0
        except Exception:
            pass
    # 2) resynchroniser la taille de l'objet sur la taille NATURELLE de la
    # formule (1 = com.sun.star.embed.Aspects.MSOLE_CONTENT).
    try:
        size = model.getVisualAreaSize(1)
        obj.Width = size.Width
        obj.Height = size.Height
    except Exception:
        pass
    return obj


def block_is_just_above(obj, zr):
    """L'objet `obj` (bloc en cours) est-il dans le paragraphe juste AU-DESSUS de
    `zr` ? On ne fusionne que des lignes contiguës."""
    if obj is None or zr is None:
        return False
    try:
        text = zr.getText()
        zc = text.createTextCursorByRange(zr.getStart())
        zc.gotoStartOfParagraph(False)
        above = text.createTextCursorByRange(zc.getStart())
        if not above.goLeft(1, False):
            return False  # zr est au premier paragraphe
        above.gotoStartOfParagraph(False)
        oc = text.createTextCursorByRange(obj.getAnchor().getStart())
        oc.gotoStartOfParagraph(False)
        return text.compareRegionStarts(oc.getStart(), above.getStart()) == 0
    except Exception:
        return False


def merge_block_with_line(doc, obj, zr, starmath):
    """Remplace [bloc `obj` … fin de la ligne `zr`] par UN objet aligné (supprime
    l'objet, le saut de paragraphe et la sténo, puis insère)."""
    text = zr.getText()
    cur = text.createTextCursorByRange(obj.getAnchor().getStart())
    cur.gotoRange(zr.getEnd(), True)
    return insert_formula(doc, cur, starmath)


def open_line_after(doc, obj, prefix):
    """Ouvre un paragraphe sous celui de `obj`, y pose `prefix` et y place le
    caret. False (rien n'est fait) si du texte suit l'objet dans son paragraphe."""
    text = obj.getAnchor().getText()
    cur = text.createTextCursorByRange(obj.getAnchor().getStart())
    cur.goRight(1, False)  # juste après l'objet
    cur.gotoEndOfParagraph(True)
    if cur.getString().strip():
        return False
    cur.collapseToEnd()
    text.insertControlCharacter(
        cur, uno.getConstantByName("com.sun.star.text.ControlCharacter.PARAGRAPH_BREAK"), False)
    text.insertString(cur, prefix, False)
    doc.getCurrentController().getViewCursor().gotoRange(cur.getEnd(), False)
    return True


def clear_marker_line(doc, marker):
    """Si le paragraphe du caret ne contient que `marker` (aux blancs près), le
    vide et renvoie True ; sinon ne touche à rien."""
    vc = doc.getCurrentController().getViewCursor()
    if not vc.isCollapsed():
        return False
    text = vc.getText()
    cur = text.createTextCursorByRange(vc.getStart())
    cur.gotoStartOfParagraph(False)
    cur.gotoEndOfParagraph(True)
    if cur.getString().strip() != marker:
        return False
    cur.setString("")
    return True


def ui_locale():
    """Locale de l'interface de LibreOffice (« fr », « en-US »…), "" si inconnue."""
    try:
        from com.sun.star.beans import PropertyValue
        ctx = uno.getComponentContext()
        provider = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.configuration.ConfigurationProvider", ctx)
        node = PropertyValue()
        node.Name = "nodepath"
        node.Value = "/org.openoffice.Setup/L10N"
        access = provider.createInstanceWithArguments(
            "com.sun.star.configuration.ConfigurationAccess", (node,))
        return access.getByName("ooLocale") or ""
    except Exception:
        return ""


def message(doc, text, title="MathCursor"):
    """Boîte d'information."""
    try:
        ctx = uno.getComponentContext()
        win = doc.getCurrentController().getFrame().getContainerWindow()
        tk = ctx.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", ctx)
        box = tk.createMessageBox(win, uno.Enum("com.sun.star.awt.MessageBoxType", "INFOBOX"),
                                  1, title, text)
        box.execute()
    except Exception:
        pass
