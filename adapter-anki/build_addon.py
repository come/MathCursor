#!/usr/bin/env python3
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

"""Build de l'add-on Anki MathCursor.

    python adapter-anki/build_addon.py              # stage + MathCursor.ankiaddon
    python adapter-anki/build_addon.py --dev-link   # stage + jonction dans addons21

Étapes :
  1. compile le moteur en WASM (crate rust/mc-wasm) → addon/web/mc_engine.wasm ;
  2. copie KaTeX depuis la popup partagée (rust/mc-popup/web/katex) → addon/web/katex,
     et le son de validation de l'add-in Word → addon/web/sounds ;
  3. zippe addon/ en MathCursor.ankiaddon (installable par double-clic), ou, avec
     --dev-link, relie addon/ au dossier des add-ons d'Anki (jonction Windows,
     lien symbolique ailleurs). Anki doit être redémarré pour recharger l'add-on.

Prérequis : rustup target add wasm32-unknown-unknown
"""

import argparse
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
ADDON = os.path.join(HERE, "addon")
WEB = os.path.join(ADDON, "web")
RUST = os.path.join(REPO, "rust")
WASM = os.path.join(RUST, "target", "wasm32-unknown-unknown", "release", "mc_wasm.wasm")
KATEX = os.path.join(RUST, "mc-popup", "web", "katex")
# Son de validation : le même fichier que l'add-in Word (source unique).
SOUNDS = {"validate.wav": os.path.join(REPO, "adapter-vsto", "src", "MathCursor", "Host", "Sound", "validate.wav")}
OUT = os.path.join(HERE, "MathCursor.ankiaddon")
PACKAGE = "mathcursor"  # nom du dossier dans addons21

# Jamais dans le paquet : réglages locaux écrits par Anki, caches Python.
EXCLUDED = {"meta.json", "__pycache__"}


def build_wasm():
    subprocess.run(
        ["cargo", "build", "--release", "-p", "mc-wasm", "--target", "wasm32-unknown-unknown"],
        cwd=RUST, check=True)
    shutil.copyfile(WASM, os.path.join(WEB, "mc_engine.wasm"))


def stage_katex():
    dest = os.path.join(WEB, "katex")
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    shutil.copytree(KATEX, dest)


def stage_sounds():
    dest = os.path.join(WEB, "sounds")
    os.makedirs(dest, exist_ok=True)
    for name, source in SOUNDS.items():
        shutil.copyfile(source, os.path.join(dest, name))


def package():
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(ADDON):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDED)
            for name in sorted(files):
                if name in EXCLUDED:
                    continue
                path = os.path.join(root, name)
                z.write(path, os.path.relpath(path, ADDON).replace(os.sep, "/"))
    print("paquet : %s (%d Ko)" % (OUT, os.path.getsize(OUT) // 1024))


def addons_dir():
    if sys.platform == "win32":
        return os.path.join(os.environ["APPDATA"], "Anki2", "addons21")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Anki2/addons21")
    return os.path.expanduser("~/.local/share/Anki2/addons21")


def dev_link():
    link = os.path.join(addons_dir(), PACKAGE)
    if os.path.lexists(link):
        print("déjà relié : %s" % link)
        return
    if sys.platform == "win32":
        # Jonction : pas besoin de droits administrateur, contrairement au lien symbolique.
        subprocess.run(["cmd", "/c", "mklink", "/J", link, ADDON], check=True)
    else:
        os.symlink(ADDON, link)
    print("relié : %s -> %s (redémarrer Anki)" % (link, ADDON))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dev-link", action="store_true",
                        help="relie addon/ au dossier des add-ons d'Anki au lieu de zipper")
    parser.add_argument("--no-wasm", action="store_true",
                        help="ne recompile pas le moteur (réutilise le .wasm déjà stagé)")
    args = parser.parse_args()

    if not args.no_wasm:
        build_wasm()
    stage_katex()
    stage_sounds()
    if args.dev_link:
        dev_link()
    else:
        package()


if __name__ == "__main__":
    main()
