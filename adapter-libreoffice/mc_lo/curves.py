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
"""Outil Courbe dans Writer (UNO, fil UI) : image vectorielle insérée dans le
texte, et modifiable.

Comme dans Word (ADR 2026-10-31-Feat-insert-curves) : l'image porte le titre
`MathCursor.Curve:<id>` et une description lisible ; ses réglages (fonctions,
repère) sont rangés dans une propriété du document, `MathCursor.Curve.<id>`.
Copiée dans un autre document, l'image reste mais n'est plus modifiable.
"""
import json
import os
import tempfile
import uuid

import uno

TITLE_PREFIX = "MathCursor.Curve:"
PROPERTY_PREFIX = "MathCursor.Curve."
WIDTH_CM = 10.0
_RATIO = 340.0 / 500.0  # hauteur / largeur de la figure rendue par le moteur

SPEC_KEYS = ("functions", "xmin", "xmax", "ymin", "ymax", "xscale", "yscale", "xstep", "ystep", "grid")


def clean_spec(spec):
    """Ne garde que les champs connus, saisies vides retirées."""
    spec = spec or {}
    out = {k: spec[k] for k in SPEC_KEYS if k in spec and spec[k] not in (None, "")}
    out["functions"] = [f for f in (spec.get("functions") or []) if isinstance(f, str) and f.strip()]
    return out


def describe(figure, lang):
    """Description lisible de l'image (texte de remplacement)."""
    done = [c["source"].strip() for c in figure.get("curves", []) if c.get("ok")]
    head = ("Courbe : " if len(done) < 2 else "Courbes : ") if lang == "fr" else \
           ("Curve: " if len(done) < 2 else "Curves: ")
    return head + " ; ".join(done)


def _props(doc):
    return doc.getDocumentProperties().getUserDefinedProperties()


def _store(doc, curve_id, spec):
    props = _props(doc)
    name = PROPERTY_PREFIX + curve_id
    value = json.dumps(spec, ensure_ascii=False, separators=(",", ":"))
    if props.getPropertySetInfo().hasPropertyByName(name):
        props.setPropertyValue(name, value)
    else:
        props.addProperty(
            name, uno.getConstantByName("com.sun.star.beans.PropertyAttribute.REMOVEABLE"), value)


def spec_of(doc, graphic_object):
    """Réglages d'une image de courbe MathCursor, ou None."""
    try:
        title = graphic_object.Title or ""
        if not title.startswith(TITLE_PREFIX):
            return None
        props = _props(doc)
        name = PROPERTY_PREFIX + title[len(TITLE_PREFIX):]
        if not props.getPropertySetInfo().hasPropertyByName(name):
            return None
        return json.loads(props.getPropertyValue(name))
    except Exception:
        return None


def selected_curve(doc):
    """(image, réglages) si la sélection est une courbe MathCursor modifiable."""
    try:
        sel = doc.getCurrentController().getSelection()
        if sel is None or not sel.supportsService("com.sun.star.text.TextGraphicObject"):
            return None
        spec = spec_of(doc, sel)
        return (sel, spec) if spec is not None else None
    except Exception:
        return None


def _graphic(svg):
    """Charge le SVG comme image vectorielle (elle sera embarquée dans le document)."""
    from com.sun.star.beans import PropertyValue
    ctx = uno.getComponentContext()
    provider = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.graphic.GraphicProvider", ctx)
    fd, path = tempfile.mkstemp(prefix="mathcursor-courbe-", suffix=".svg")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(svg)
        arg = PropertyValue()
        arg.Name = "URL"
        arg.Value = uno.systemPathToFileUrl(path)
        return provider.queryGraphic((arg,))
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def insert(doc, spec, figure, lang, target=None):
    """Pose la figure au caret (ou remplace l'image `target`). Renvoie l'image,
    ou None si rien n'a pu être tracé."""
    if not figure or not figure.get("svg") or not any(c.get("ok") for c in figure.get("curves", [])):
        return None
    graphic = _graphic(figure["svg"])
    if graphic is None:
        return None
    spec = clean_spec(spec)
    if target is not None:
        curve_id = (target.Title or "")[len(TITLE_PREFIX):] or uuid.uuid4().hex[:12]
        target.Graphic = graphic
        obj = target
    else:
        curve_id = uuid.uuid4().hex[:12]
        obj = doc.createInstance("com.sun.star.text.TextGraphicObject")
        obj.Graphic = graphic
        obj.AnchorType = uno.Enum("com.sun.star.text.TextContentAnchorType", "AS_CHARACTER")
        obj.Width = int(WIDTH_CM * 1000)
        obj.Height = int(WIDTH_CM * 1000 * _RATIO)
        vc = doc.getCurrentController().getViewCursor()
        vc.getText().insertTextContent(vc, obj, False)
    obj.Title = TITLE_PREFIX + curve_id
    obj.Description = describe(figure, lang)
    _store(doc, curve_id, spec)
    return obj
