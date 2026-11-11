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
sélectionnée en formule. Ne touche ni au profil ni à une session ouverte.

Usage (avec le Python de LibreOffice, qui fournit `uno`) :

  "C:\\Program Files\\LibreOffice\\program\\python.exe" oxt_smoke.py [chemin/MathCursor.oxt]

Code de sortie 0 si chaque sténo donne la formule attendue.
"""
import os
import subprocess
import sys
import tempfile
import time

import uno
from com.sun.star.beans import PropertyValue

_HERE = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_OXT = os.path.normpath(os.path.join(_HERE, "..", "MathCursor.oxt"))
_PORT = 2097
_SCRIPT = ("vnd.sun.star.script:MathCursor.oxt|Scripts|python|mathcursor.py$convert_selection"
           "?language=Python&location=user:uno_packages")

# (sténo, StarMath attendu) : décision « auto » du moteur, pas de popup.
_CASES = [
    ("1/2", "{{1} over {2}}"),
    ("(x+1)2", "{( x + 1 )}^{2}"),
]


def _prop(name, value):
    p = PropertyValue()
    p.Name = name
    p.Value = value
    return p


def _connect():
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local)
    last = None
    for _ in range(120):
        try:
            return resolver.resolve(
                "uno:socket,host=localhost,port=%d;urp;StarOffice.ComponentContext" % _PORT)
        except Exception as e:  # pas encore prêt
            last = e
            time.sleep(0.5)
    raise RuntimeError("LibreOffice ne répond pas : %s" % last)


def _formulas(doc):
    out = []
    objs = doc.getEmbeddedObjects()
    for i in range(objs.getCount()):
        try:
            out.append(objs.getByIndex(i).Component.Formula)
        except Exception:
            pass
    return out


def main():
    oxt = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else _DEFAULT_OXT
    if not os.path.isfile(oxt):
        print("introuvable : %s" % oxt)
        return 2
    program = os.path.dirname(sys.executable)
    work = tempfile.mkdtemp(prefix="mc-oxt-smoke-")
    profile = "-env:UserInstallation=" + uno.systemPathToFileUrl(os.path.join(work, "profile"))
    env = dict(os.environ)
    env.pop("MATHCURSOR_DEV", None)  # l'extension doit se suffire

    r = subprocess.run([os.path.join(program, "unopkg.com"), "add", "--suppress-license", oxt, profile],
                       env=env, capture_output=True, text=True)
    if r.returncode != 0:
        print("unopkg add a échoué :\n%s%s" % (r.stdout, r.stderr))
        return 2

    office = subprocess.Popen(
        [os.path.join(program, "soffice.exe"), "--headless", "--norestore", "--nologo",
         "--nofirststartwizard", profile,
         "--accept=socket,host=localhost,port=%d;urp;" % _PORT], env=env)
    failures = 0
    try:
        ctx = _connect()
        desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        for steno, expected in _CASES:
            doc = desktop.loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
            text = doc.getText()
            text.setString(steno)
            cur = text.createTextCursor()
            cur.gotoStart(False)
            cur.gotoEnd(True)
            # sans fenêtre, aucun document n'est « courant » : la macro lit
            # desktop.getCurrentComponent(), on active donc le cadre à la main.
            frame = doc.getCurrentController().getFrame()
            frame.activate()
            desktop.setActiveFrame(frame)
            doc.getCurrentController().select(cur)
            doc.getScriptProvider().getScript(_SCRIPT).invoke((), (), ())
            got = _formulas(doc)
            ok = got == [expected]
            failures += 0 if ok else 1
            print("%s  %-10s -> %r%s" % ("OK " if ok else "KO ", steno, got,
                                         "" if ok else "   (attendu %r)" % expected))
            doc.close(True)
        try:
            desktop.terminate()
        except Exception:
            pass
    finally:
        try:
            office.wait(timeout=20)
        except Exception:
            office.kill()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
