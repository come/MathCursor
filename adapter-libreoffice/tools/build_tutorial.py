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
"""Construit le tutoriel Writer (`tutorial/MathCursor-tutoriel.<lang>.odt`)
depuis la MÊME spécification que le tutoriel Word
(`tools/TutorialBuilder/tutorial-spec.<lang>.json`, vérifiée contre le moteur
par `TutorialSpecTests`). Chaque consigne est suivie du résultat attendu, rendu
par le moteur en vraie formule, et d'une case où essayer.

  "C:\\Program Files\\LibreOffice\\program\\python.exe" build_tutorial.py

Demande LibreOffice et `rust/target/release/analyze`. Les `.odt` produits sont
versionnés : `build_oxt.py` les embarque sans dépendre de LibreOffice.
"""
import json
import os
import sys

import uno

import lo_harness as H

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = os.path.dirname(HERE)
REPO = os.path.dirname(EXT)
sys.path.insert(0, EXT)
from rust_clients import EngineClient  # noqa: E402

CLSID = "078B7ABA-54FC-457F-8551-6147E776A997"
MONO = "Consolas"

# Ce qui diffère de Word : la popup de Writer ne présélectionne rien à la frappe.
POPUP = {
    "fr": ("Dès que MathCursor reconnaît une notation, une petite fenêtre apparaît sous la ligne "
           "avec la conversion principale et les alternatives possibles. `Flèche bas` puis `Entrée` "
           "valide la première ; d'autres `Flèche bas` choisissent une alternative. `Entrée` seule "
           "reste un saut de ligne. `Échap` ferme la popup et met la détection automatique en pause "
           "pour ce document : pratique quand tu écris un cours sans maths (histoire, français…). "
           "`Ctrl + Espace` relance la détection et force la popup à apparaître, première ligne "
           "déjà surlignée ; un second `Ctrl + Espace` étend la zone vers la gauche. Un clic sur "
           "une formule déjà convertie propose de l'encadrer ou de revenir à ce que tu avais tapé."),
    "en": ("As soon as MathCursor recognizes a notation, a small window appears under the line with "
           "the main conversion and the possible alternatives. `Down arrow` then `Enter` accepts the "
           "first one; more `Down arrow` presses pick an alternative. `Enter` alone stays a line "
           "break. `Esc` closes the popup and pauses auto-detection for this document: handy when "
           "you write a class without math. `Ctrl + Space` resumes detection and forces the popup, "
           "first line already highlighted; a second `Ctrl + Space` extends the zone to the left. "
           "Clicking a converted formula offers to box it or to go back to what you typed."),
}
RESULT = {"fr": "Résultat : ", "en": "Result: "}


def rich(text, cursor, s, **props):
    """Insère `s` ; les passages entre accents graves passent en police à chasse fixe."""
    for name, value in props.items():
        cursor.setPropertyValue(name, value)
    base = cursor.getPropertyValue("CharFontName")
    for k, part in enumerate(s.split("`")):
        cursor.setPropertyValue("CharFontName", MONO if k % 2 else base)
        if part:
            text.insertString(cursor, part, False)
    cursor.setPropertyValue("CharFontName", base)


def para_break(text, cursor):
    text.insertControlCharacter(
        cursor, uno.getConstantByName("com.sun.star.text.ControlCharacter.PARAGRAPH_BREAK"), False)


def formula(doc, text, cursor, starmath):
    obj = doc.createInstance("com.sun.star.text.TextEmbeddedObject")
    obj.CLSID = CLSID
    obj.AnchorType = uno.Enum("com.sun.star.text.TextContentAnchorType", "AS_CHARACTER")
    text.insertTextContent(cursor, obj, False)
    model = obj.Component
    model.Formula = starmath
    try:
        size = model.getVisualAreaSize(1)
        obj.Width, obj.Height = size.Width, size.Height
    except Exception:
        pass


def expected_starmath(engine, culture, item):
    res = engine.analyze(item["input"], culture) or {}
    ranked = res.get("ranked") or []
    for c in ranked:
        if c["latex"] == item["expectedLatex"]:
            return c["starmath"]
    print("  ! lecture attendue absente pour %r (%s)" % (item["input"], item["expectedLatex"]))
    return ranked[0]["starmath"] if ranked else None


def build(lo, engine, lang, spec_path, out_path):
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    culture = "fr"  # les deux spécifications sont écrites en conventions françaises
    fix = lambda s: (s or "").replace("Word", "Writer")  # noqa: E731
    doc = lo.desktop.loadComponentFromURL("private:factory/swriter", "_blank", 0, (H.prop("Hidden", True),))
    text = doc.getText()
    cur = text.createTextCursor()
    cur.setPropertyValue("ParaStyleName", "Title")
    text.insertString(cur, spec["title"], False)
    para_break(text, cur)
    cur.setPropertyValue("ParaStyleName", "Text body")
    rich(text, cur, fix(spec["intro"]))
    for section in spec["sections"]:
        para_break(text, cur)
        cur.setPropertyValue("ParaStyleName", "Heading 1")
        text.insertString(cur, section["title"], False)
        para_break(text, cur)
        cur.setPropertyValue("ParaStyleName", "Text body")
        rich(text, cur, POPUP[lang] if section["id"] == "popup" else fix(section.get("intro")))
        if section.get("note"):
            para_break(text, cur)
            rich(text, cur, fix(section["note"]), CharPosture=uno.Enum("com.sun.star.awt.FontSlant", "ITALIC"))
            cur.setPropertyValue("CharPosture", uno.Enum("com.sun.star.awt.FontSlant", "NONE"))
        for item in section.get("items", []):
            para_break(text, cur)
            table = doc.createInstance("com.sun.star.text.TextTable")
            table.initialize(1, 2)
            text.insertTextContent(cur, table, False)
            left = table.getCellByName("A1")
            lc = left.createTextCursor()
            rich(left, lc, fix(item["instruction"]))
            if item.get("tip"):
                para_break(left, lc)
                rich(left, lc, fix(item["tip"]), CharHeight=9.0, CharColor=0x666666)
                lc.setPropertyValue("CharHeight", 12.0)
                lc.setPropertyValue("CharColor", -1)
            sm = expected_starmath(engine, culture, item)
            if sm:
                para_break(left, lc)
                lc.setPropertyValue("CharColor", 0x666666)
                left.insertString(lc, RESULT[lang], False)
                lc.setPropertyValue("CharColor", -1)
                formula(doc, left, lc, sm)
            right = table.getCellByName("B1")
            rc = right.createTextCursor()
            para_break(right, rc)
            rc.setPropertyValue("ParaAdjust", uno.Enum("com.sun.star.style.ParagraphAdjust", "CENTER"))
            rc.setPropertyValue("CharHeight", 9.0)
            rc.setPropertyValue("CharColor", 0x999999)
            right.insertString(rc, spec.get("tryHere", ""), False)
            # le curseur du document passe APRÈS le tableau
            cur.gotoEnd(False)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    doc.storeToURL(uno.systemPathToFileUrl(out_path), (H.prop("FilterName", "writer8"),))
    doc.close(True)
    print("OK -> %s" % out_path)


def main():
    exe = ".exe" if sys.platform.startswith("win") else ""
    engine = EngineClient(os.path.join(REPO, "rust", "target", "release", "analyze" + exe))
    if not engine.available:
        print("analyze introuvable : cargo build --release -p mc-engine")
        return 2
    with H.Office(port=2092, install=False) as lo:
        for lang in ("fr", "en"):
            build(lo, engine, lang,
                  os.path.join(REPO, "tools", "TutorialBuilder", "tutorial-spec.%s.json" % lang),
                  os.path.join(EXT, "tutorial", "MathCursor-tutoriel.%s.odt" % lang))
    engine.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
