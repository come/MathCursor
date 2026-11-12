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
"""Génère `oxt/Addons.xcu` : le menu « MathCursor » et la barre d'outils de
Writer, depuis les deux listes ci-dessous (une entrée = une macro de
`mathcursor.py`). À relancer après avoir ajouté une macro :

  python adapter-libreoffice/tools/gen_addons.py
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "oxt", "Addons.xcu")
URL = ("vnd.sun.star.script:MathCursor.oxt|Scripts|python|mathcursor.py$%s"
       "?language=Python&amp;location=user:uno_packages")

SEP = ("-", None, None)

# (macro, libellé français, libellé anglais) ; une macro None ouvre un sous-menu,
# dont les entrées suivent en quatrième position.
MENU = [
    ("trigger", "Convertir (Ctrl+Espace)", "Convert (Ctrl+Space)"),
    SEP,
    ("toggle_autodetect", "Détection pendant la frappe : activer / désactiver",
     "Suggest while typing: on / off"),
    ("toggle_physchem", "Physique-chimie (ce document) : activer / désactiver",
     "Physics-chemistry (this document): on / off"),
    ("toggle_units", "Unités (ce document) : activer / désactiver",
     "Units (this document): on / off"),
    SEP,
    (None, "Encadré", "Callout", [
        ("callout_theorem", "Théorème", "Theorem"),
        ("callout_definition", "Définition", "Definition"),
        ("callout_property", "Propriété", "Property"),
        ("callout_example", "Exemple", "Example"),
    ]),
    (None, "Colonnes", "Columns", [
        ("columns_1", "1 colonne", "1 column"),
        ("columns_2", "2 colonnes", "2 columns"),
        ("columns_3", "3 colonnes", "3 columns"),
        ("columns_4", "4 colonnes", "4 columns"),
    ]),
    ("sign_table", "Tableau de signe", "Sign table"),
    ("variation_table", "Tableau de variation", "Variation table"),
    ("curve", "Courbe…", "Curve…"),
    SEP,
    ("settings", "Paramètres…", "Settings…"),
    ("tutorial", "Tutoriel", "Tutorial"),
    ("report", "Signaler une erreur…", "Report an error…"),
    ("about", "À propos / licence", "About / license"),
]

TOOLBAR = [
    ("trigger", "Convertir", "Convert"),
    ("toggle_autodetect", "Détection auto", "Auto-detect"),
    ("toggle_physchem", "Physique-chimie", "Phys-chem"),
    ("toggle_units", "Unités", "Units"),
    ("sign_table", "Tableau", "Table"),
    ("curve", "Courbe", "Curve"),
    ("settings", "Paramètres", "Settings"),
]

HEAD = '''<?xml version="1.0" encoding="UTF-8"?>
<!-- Menu « MathCursor » et barre d'outils de Writer : reprennent le ruban de
     l'add-in Word. Chaque entrée appelle une macro de Scripts/python/mathcursor.py.
     Les bascules n'ont pas d'état coché (il faudrait un gestionnaire de
     protocole) : le nouvel état s'affiche dans la barre d'état.
     FICHIER GÉNÉRÉ par tools/gen_addons.py : ne pas le modifier à la main. -->
<oor:component-data xmlns:oor="http://openoffice.org/2001/registry"
                    xmlns:xs="http://www.w3.org/2001/XMLSchema"
                    oor:name="Addons" oor:package="org.openoffice.Office">
  <node oor:name="AddonUI">
    <node oor:name="OfficeMenuBar">
      <node oor:name="fr.mathcursor.libreoffice.menu" oor:op="replace">
        <prop oor:name="Title" oor:type="xs:string">
          <value>MathCursor</value>
        </prop>
        <prop oor:name="Context" oor:type="xs:string"><value>com.sun.star.text.TextDocument</value></prop>
        <node oor:name="Submenu">
'''
MIDDLE = '''        </node>
      </node>
    </node>
    <node oor:name="OfficeToolBar">
      <node oor:name="fr.mathcursor.libreoffice.toolbar" oor:op="replace">
'''
TAIL = '''      </node>
    </node>
  </node>
</oor:component-data>
'''


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def node(name, item, indent):
    fn, fr, en = item[0], item[1], item[2]
    p = " " * indent
    if fn is None:
        inner = "".join(node("%s_%02d" % (name, k + 1), child, indent + 4)
                        for k, child in enumerate(item[3]))
        return ('%s<node oor:name="%s" oor:op="replace">\n'
                '%s  <prop oor:name="Title" oor:type="xs:string">\n'
                '%s    <value xml:lang="fr">%s</value>\n'
                '%s    <value xml:lang="en">%s</value>\n'
                '%s    <value xml:lang="en-US">%s</value>\n'
                '%s  </prop>\n'
                '%s  <prop oor:name="Context" oor:type="xs:string"><value>com.sun.star.text.TextDocument</value></prop>\n'
                '%s  <node oor:name="Submenu">\n%s%s  </node>\n'
                '%s</node>\n') % (p, name, p, p, esc(fr), p, esc(en), p, esc(en), p, p, p, inner, p, p)
    if fn == "-":
        return ('%s<node oor:name="%s" oor:op="replace">\n'
                '%s  <prop oor:name="URL" oor:type="xs:string"><value>private:separator</value></prop>\n'
                '%s</node>\n') % (p, name, p, p)
    return ('%s<node oor:name="%s" oor:op="replace">\n'
            '%s  <prop oor:name="URL" oor:type="xs:string"><value>%s</value></prop>\n'
            '%s  <prop oor:name="Title" oor:type="xs:string">\n'
            '%s    <value xml:lang="fr">%s</value>\n'
            '%s    <value xml:lang="en">%s</value>\n'
            '%s    <value xml:lang="en-US">%s</value>\n'
            '%s  </prop>\n'
            '%s  <prop oor:name="Target" oor:type="xs:string"><value>_self</value></prop>\n'
            '%s  <prop oor:name="Context" oor:type="xs:string"><value>com.sun.star.text.TextDocument</value></prop>\n'
            '%s</node>\n') % (p, name, p, URL % fn, p, p, esc(fr), p, esc(en), p, esc(en), p, p, p, p)


def main():
    out = HEAD
    for i, item in enumerate(MENU):
        out += node("M%02d" % (i + 1), item, 10)
    out += MIDDLE
    for i, item in enumerate(TOOLBAR):
        out += node("T%02d" % (i + 1), item, 8)
    out += TAIL
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(out)
    print("OK -> %s (%d entrées de menu, %d boutons)" % (
        os.path.normpath(OUT), sum(1 for m in MENU if m[0] != "-"), len(TOOLBAR)))


if __name__ == "__main__":
    main()
