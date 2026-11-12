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
from . import source

STARMATH_CLSID = "078B7ABA-54FC-457F-8551-6147E776A997"

# Portions qui occupent UNE position de curseur sans texte lisible.
_ONE_POSITION = ("TextField", "Footnote", "Annotation", "LineBreak")


def _as_character():
    return uno.Enum("com.sun.star.text.TextContentAnchorType", "AS_CHARACTER")


def _portions(cursor, objects=None):
    """Portions du paragraphe couvert par `cursor` (limité à sa sélection), au
    format de `paragraph.build`. `objects` (liste) reçoit, dans l'ordre, l'objet
    UNO de chaque position d'objet (None pour un champ ou une note)."""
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
            found = []
            try:
                contents = portion.createContentEnumeration("com.sun.star.text.TextContent")
                while contents.hasMoreElements():
                    content = contents.nextElement()
                    if content.AnchorType == as_char:
                        found.append(content)
            except Exception:
                found = [None]
            if found:
                out.append((P.OBJECT, len(found), [get_source(c) for c in found]))
                if objects is not None:
                    objects.extend(found)
        elif kind in _ONE_POSITION:
            out.append((P.OBJECT, 1))
            if objects is not None:
                objects.append(None)
    return out


def set_source(obj, kind, lines):
    """Range dans l'objet ce que l'utilisateur a tapé (cf. source.py)."""
    try:
        obj.Title, obj.Description = source.encode(kind, lines)
    except Exception:
        pass


def get_source(obj):
    """(genre, lignes) si `obj` est une formule MathCursor, sinon None."""
    if obj is None:
        return None
    try:
        return source.decode(obj.Title, obj.Description)
    except Exception:
        return None


class Snapshot(object):
    """Paragraphe au caret : `para` (texte, masque, objets), `caret` (offset en
    points de code), `start` (curseur replié au début du paragraphe)."""

    __slots__ = ("para", "caret", "start", "objects")

    def __init__(self, para, caret, start, objects=None):
        self.para = para
        self.caret = caret
        self.start = start
        self.objects = objects or []  # objet UNO de chaque région de `para.omath`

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
    objects = []
    para = P.build(_portions(full, objects))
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
    return Snapshot(para, caret, start, objects)


def zone_range(snap, zstart, zend):
    """Curseur couvrant [zstart, zend) du paragraphe. None si le texte couvert
    n'est pas celui attendu (offsets désalignés)."""
    text = snap.start.getText()
    cur = text.createTextCursorByRange(snap.start.getStart())
    if zstart:
        cur.goRight(zstart, False)
    cur.goRight(zend - zstart, True)
    expected = snap.para.raw[zstart:zend].replace(P.OBJ, "")
    if cur.getString() != expected:
        return None
    return cur


# Propriétés par document, aux mêmes noms que les variables de l'add-in Word.
MODE_PHYSCHEM = "MathCursor.PhysChem"   # "1" = mode physique-chimie
MODE_UNITS_OFF = "MathCursor.UnitsOff"  # "1" = unités non reconnues


def get_mode(doc, name):
    """Vrai si la propriété de document `name` vaut "1"."""
    try:
        props = doc.getDocumentProperties().getUserDefinedProperties()
        return props.getPropertySetInfo().hasPropertyByName(name) and \
            str(props.getPropertyValue(name)) == "1"
    except Exception:
        return False


def set_mode(doc, name, on):
    """Pose ou retire la propriété de document `name` (enregistrée avec lui)."""
    props = doc.getDocumentProperties().getUserDefinedProperties()
    has = props.getPropertySetInfo().hasPropertyByName(name)
    if on and not has:
        props.addProperty(name, uno.getConstantByName("com.sun.star.beans.PropertyAttribute.REMOVEABLE"), "1")
    elif on:
        props.setPropertyValue(name, "1")
    elif has:
        props.removeProperty(name)
    try:
        doc.setModified(True)
    except Exception:
        pass


_FONT_PROPS = ("FontNameVariables", "FontNameFunctions", "FontNameNumbers", "FontNameText")


def _set_font(model, font):
    """Pose la police des formules. Changer un nom de police dans LibreOffice
    Math remet l'italique à faux et réduit la formule à une taille minuscule
    tant que la taille de base n'est pas reposée (constaté le 2026-11-12) : on
    garde donc italique et taille, et on les repose après."""
    kept = {}
    for name in _FONT_PROPS:
        flag = name.replace("FontName", "Font") + "IsItalic"
        try:
            kept[flag] = model.getPropertyValue(flag)
        except Exception:
            pass
    try:
        base = model.getPropertyValue("BaseFontHeight")
    except Exception:
        base = None
    for name in _FONT_PROPS:
        try:
            model.setPropertyValue(name, font)
        except Exception:
            pass
    for flag, value in kept.items():
        try:
            model.setPropertyValue(flag, value)
        except Exception:
            pass
    if base:
        try:
            model.setPropertyValue("BaseFontHeight", base)
        except Exception:
            pass


def insert_formula(doc, text_range, starmath, font=None):
    """Remplace `text_range` par une formule Math, à sa taille naturelle. `font` :
    police des formules choisie dans les Paramètres (None = celle de LibreOffice)."""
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
    if font:
        _set_font(model, font)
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


def chain_above(zr):
    """Bloc que la ligne `zr` peut étendre : le paragraphe juste au-dessus se
    termine par une équation ou une chaîne MathCursor. Renvoie {"obj", "lines"}
    (lu dans l'objet : survit à la fermeture du document) ou None."""
    try:
        text = zr.getText()
        zc = text.createTextCursorByRange(zr.getStart())
        zc.gotoStartOfParagraph(False)
        above = text.createTextCursorByRange(zc.getStart())
        if not above.goLeft(1, False):
            return None
        above.gotoStartOfParagraph(False)
        above.gotoEndOfParagraph(True)
        if above.isCollapsed():
            return None
        objects = []
        portions = _portions(above, objects)
        while portions and portions[-1][0] == P.TEXT and not portions[-1][1].strip():
            portions.pop()
        if not portions or portions[-1][0] != P.OBJECT or not objects:
            return None
        src = get_source(objects[-1])
        if src is None or src[0] not in ("eq", "chain"):
            return None
        return {"obj": objects[-1], "lines": list(src[1])}
    except Exception:
        return None


def selected_formula(doc):
    """(objet, genre, lignes) si la sélection est une formule MathCursor, sinon None."""
    try:
        sel = doc.getCurrentController().getSelection()
        if sel is None or not sel.supportsService("com.sun.star.text.TextEmbeddedObject"):
            return None
        src = get_source(sel)
        return (sel, src[0], src[1]) if src else None
    except Exception:
        return None


def object_selected(doc):
    """Un objet (formule, image, cadre) est sélectionné : pas de caret texte."""
    try:
        sel = doc.getCurrentController().getSelection()
        return sel is not None and not sel.supportsService("com.sun.star.text.TextRanges")
    except Exception:
        return False


_SIDES = ("TopBorder", "BottomBorder", "LeftBorder", "RightBorder")


def is_boxed(obj):
    try:
        return obj.TopBorder.LineWidth > 0
    except Exception:
        return False


def toggle_box(obj):
    """Encadre la formule (bordure de l'objet), ou retire le cadre."""
    from com.sun.star.table import BorderLine2
    line = BorderLine2()
    if not is_boxed(obj):
        line.OuterLineWidth = 26   # 0,75 pt
        line.LineWidth = 26
        line.Color = 0
    for side in _SIDES:
        obj.setPropertyValue(side, line)
    obj.setPropertyValue("BorderDistance", 80 if line.LineWidth else 0)


def revert(doc, obj, kind, lines):
    """Remplace la formule par ce qui avait été tapé (une ligne de chaîne par
    paragraphe) et place le caret à la fin."""
    text = obj.getAnchor().getText()
    cur = text.createTextCursorByRange(obj.getAnchor().getStart())
    text.removeTextContent(obj)
    brk = uno.getConstantByName("com.sun.star.text.ControlCharacter.PARAGRAPH_BREAK")
    for k, para in enumerate(source.text_of(kind, lines)):
        if k:
            text.insertControlCharacter(cur, brk, False)
        text.insertString(cur, para, False)
    cur.collapseToEnd()
    try:
        doc.getCurrentController().select(cur)
    except Exception:
        pass


def mouse_position():
    """Position écran de la souris (pixels physiques), ou None hors Windows."""
    try:
        import ctypes

        class _Point(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        pt = _Point()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return pt.x, pt.y
    except Exception:
        pass
    return None


def merge_block_with_line(doc, obj, zr, starmath, font=None):
    """Remplace [bloc `obj` … fin de la ligne `zr`] par UN objet aligné (supprime
    l'objet, le saut de paragraphe et la sténo, puis insère)."""
    text = zr.getText()
    cur = text.createTextCursorByRange(obj.getAnchor().getStart())
    cur.gotoRange(zr.getEnd(), True)
    return insert_formula(doc, cur, starmath, font)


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


def office_version():
    """« LibreOffice 24.8.x » (pour un signalement), "" si inconnu."""
    try:
        from com.sun.star.beans import PropertyValue
        ctx = uno.getComponentContext()
        provider = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.configuration.ConfigurationProvider", ctx)
        node = PropertyValue()
        node.Name = "nodepath"
        node.Value = "/org.openoffice.Setup/Product"
        access = provider.createInstanceWithArguments(
            "com.sun.star.configuration.ConfigurationAccess", (node,))
        return "%s %s" % (access.getByName("ooName"), access.getByName("ooSetupVersionAboutBox"))
    except Exception:
        return ""


def open_template(path):
    """Ouvre `path` comme modèle : un nouveau document sans nom, l'original intact."""
    from com.sun.star.beans import PropertyValue
    ctx = uno.getComponentContext()
    desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
    arg = PropertyValue()
    arg.Name = "AsTemplate"
    arg.Value = True
    return desktop.loadComponentFromURL(uno.systemPathToFileUrl(path), "_blank", 0, (arg,))


def open_url(url):
    """Ouvre `url` dans le navigateur par défaut."""
    try:
        ctx = uno.getComponentContext()
        shell = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.system.SystemShellExecute", ctx)
        shell.execute(url, "", 0)
    except Exception:
        pass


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
