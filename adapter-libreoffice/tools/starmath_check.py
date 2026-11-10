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
"""Contrôle du StarMath par LibreOffice lui-même (hors gate, manuel).

Le gate `rust/mc-engine/tests/starmath_gate.rs` vérifie la forme ; ce script
demande au VRAI parseur de LibreOffice Math ce qu'il comprend. Chaque formule
est posée dans un document Math caché puis exportée en MathML :

  - erreur de syntaxe  -> le MathML contient « ¿ » ou « ? » isolé ;
  - mot-clé inconnu    -> il ressort comme identifiant `<mi>motcle</mi>`
                          (LibreOffice l'affiche tel quel, en italique).

Usage (avec le Python de LibreOffice, qui fournit `uno`) :

  "C:\\Program Files\\LibreOffice\\program\\python.exe" starmath_check.py
      [--snap chemin/starmath.snap.json] [--formula "a over b"]... [--dump]

Sans argument : rejoue tout l'instantané. Code de sortie 1 si une formule est
en erreur de syntaxe. Les identifiants de plusieurs lettres sont listés à part
(à relire : mot-clé inconnu, ou vrai nom comme « ms »).

Lance sa propre instance de LibreOffice (profil temporaire, port local) : ne
touche pas à une session ouverte.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time

import uno
from com.sun.star.beans import PropertyValue

_HERE = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_SNAP = os.path.normpath(
    os.path.join(_HERE, "..", "..", "rust", "mc-engine", "tests", "starmath.snap.json")
)
_PORT = 2098


def _prop(name, value):
    p = PropertyValue()
    p.Name = name
    p.Value = value
    return p


def _start_office(profile_dir):
    soffice = os.path.join(os.path.dirname(sys.executable), "soffice.exe")
    if not os.path.exists(soffice):
        soffice = os.path.join(os.path.dirname(sys.executable), "soffice")
    return subprocess.Popen(
        [
            soffice,
            "--headless",
            "--norestore",
            "--nologo",
            "--nofirststartwizard",
            "-env:UserInstallation=" + uno.systemPathToFileUrl(profile_dir),
            "--accept=socket,host=localhost,port=%d;urp;" % _PORT,
        ]
    )


def _connect():
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local
    )
    last = None
    for _ in range(120):
        try:
            return resolver.resolve(
                "uno:socket,host=localhost,port=%d;urp;StarOffice.ComponentContext" % _PORT
            )
        except Exception as e:  # pas encore prêt
            last = e
            time.sleep(0.5)
    raise RuntimeError("LibreOffice ne répond pas : %s" % last)


def _to_mathml(doc, formula, out_path):
    doc.Formula = formula
    doc.storeToURL(
        uno.systemPathToFileUrl(out_path),
        (_prop("FilterName", "MathML XML (Math)"), _prop("Overwrite", True)),
    )
    with open(out_path, encoding="utf-8") as f:
        return f.read()


# Mot-clé inconnu : LibreOffice le sort en identifiant ITALIQUE explicite. Un nom
# de fonction reconnu (cos, lim) ou un texte en `nitalic` ne porte pas cet attribut.
_MI = re.compile(r'<mi mathvariant="italic">([^<]*)</mi>')
_ANY = re.compile(r"<m(?:i|o|n|text)[^>]*>([^<]*)</m(?:i|o|n|text)>")
_ANNOT = re.compile(r"<annotation.*?</annotation>", re.S)


def _inspect(mathml):
    """(erreur de syntaxe ?, identifiants de plusieurs lettres)."""
    body = _ANNOT.sub("", mathml)
    tokens = [t.strip() for t in _ANY.findall(body)]
    error = "<merror" in body or any(t in ("?", "¿") for t in tokens)
    words = sorted(
        {m.strip() for m in _MI.findall(body) if len(m.strip()) > 1 and m.strip().isascii() and m.strip().isalpha()}
    )
    return error, words


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snap", default=_DEFAULT_SNAP)
    ap.add_argument("--formula", action="append")
    ap.add_argument("--dump", action="store_true", help="affiche le MathML de chaque formule")
    args = ap.parse_args()

    if args.formula:
        cases = [("(ligne de commande)", f) for f in args.formula]
    else:
        with open(args.snap, encoding="utf-8") as f:
            snap = json.load(f)
        cases = [(k, c) for k, cands in snap.items() for c in cands]

    work = tempfile.mkdtemp(prefix="mc-starmath-check-")
    office = _start_office(os.path.join(work, "profile"))
    errors, words_seen = [], {}
    try:
        ctx = _connect()
        desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        doc = desktop.loadComponentFromURL("private:factory/smath", "_blank", 0, (_prop("Hidden", True),))
        out = os.path.join(work, "f.mml")
        for key, formula in cases:
            mathml = _to_mathml(doc, formula, out)
            if args.dump:
                print("== %s\n   %s\n%s\n" % (key, formula, mathml))
            error, words = _inspect(mathml)
            if error:
                errors.append((key, formula))
            for w in words:
                words_seen.setdefault(w, (key, formula))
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

    print("%d formule(s) contrôlée(s), %d en erreur de syntaxe" % (len(cases), len(errors)))
    for key, formula in errors:
        print("  ERREUR  %s\n          %s" % (key, formula))
    if words_seen:
        print("%d identifiant(s) de plusieurs lettres (mot-clé inconnu ou vrai nom) :" % len(words_seen))
        for w in sorted(words_seen):
            key, formula = words_seen[w]
            print("  %-14s ex. %s  ->  %s" % (w, key, formula))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
