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
"""Essai d'installation du .oxt dans un profil LibreOffice vierge (manuel).

Vérifie que l'extension construite est AUTONOME : installée par `unopkg` dans un
profil temporaire, sans MATHCURSOR_DEV, elle doit convertir une sténo
sélectionnée en formule. Contrôle rapide après un build ; les scénarios complets
(frappe, popup, chaînes) sont dans `lo_integration.py`.

  "C:\\Program Files\\LibreOffice\\program\\python.exe" oxt_smoke.py [chemin/MathCursor.oxt]

Code de sortie 0 si chaque sténo donne la formule attendue.
"""
import sys

import lo_harness as H

# (sténo, StarMath attendu) : décision « auto » du moteur, pas de popup.
_CASES = [
    ("1/2", "{{1} over {2}}"),
    ("(x+1)2", "{( x + 1 )}^{2}"),
]


def main():
    failures = 0
    with H.Office(sys.argv[1] if len(sys.argv) > 1 else None, port=2098) as lo:
        for steno, expected in _CASES:
            doc = lo.new_doc()
            text = doc.getText()
            text.setString(steno)
            cur = text.createTextCursor()
            cur.gotoStart(False)
            cur.gotoEnd(True)
            doc.getCurrentController().select(cur)
            lo.invoke(doc, "trigger")
            got = lo.formulas(doc)
            ok = got == [expected]
            failures += 0 if ok else 1
            print("%s  %-10s -> %r%s" % ("OK " if ok else "KO ", steno, got,
                                         "" if ok else "   (attendu %r)" % expected))
            doc.close(True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
