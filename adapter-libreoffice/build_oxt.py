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

"""Construit MathCursor.oxt, l'extension LibreOffice autonome (= son installeur).

Compile le cœur Rust pour l'OS courant puis assemble l'archive. Rien dans
l'extension installée ne dépend du dépôt.

Contenu :
  description.xml, META-INF/manifest.xml, Addons.xcu, Accelerators.xcu, Jobs.xcu, jobs.py
  Scripts/python/mathcursor.py     (points d'entrée des macros)
  mc_lo/**                         (logique de l'extension)
  popup_client.py, rust_clients.py (clients stdio)
  bin/<tag>/analyze, mc-ner        (moteur + détection)
  shell/<tag>/mc_popup_shell       (coquille de la popup)
  assets/popup/**                  (HTML + KaTeX)
  models/latest/**                 (modèle NER : auto-détection à la frappe)
  tutorial/**                      (tutoriel .odt, français et anglais)

`--no-model` : build léger sans le modèle (~46 Mo), auto-détection inactive.
`--sign <empreinte>` : signe les trois binaires embarqués avec le certificat
Certum (session SimplySign ouverte), comme `build.ps1 -SignThumbprint` pour
Word. Une version publiée est TOUJOURS signée.

La version est celle de `oxt/description.xml`.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
OUT = os.path.join(HERE, "MathCursor.oxt")

entries = [
    (os.path.join(HERE, "oxt", "description.xml"), "description.xml"),
    (os.path.join(HERE, "oxt", "META-INF", "manifest.xml"), "META-INF/manifest.xml"),
    (os.path.join(HERE, "oxt", "Addons.xcu"), "Addons.xcu"),
    (os.path.join(HERE, "oxt", "Accelerators.xcu"), "Accelerators.xcu"),
    (os.path.join(HERE, "oxt", "WriterWindowState.xcu"), "WriterWindowState.xcu"),
    (os.path.join(HERE, "oxt", "Jobs.xcu"), "Jobs.xcu"),
    (os.path.join(HERE, "oxt", "jobs.py"), "jobs.py"),
    (os.path.join(HERE, "mathcursor.py"), "Scripts/python/mathcursor.py"),
    # Clients stdio à la racine de l'ext (importés par mathcursor.py via _root).
    (os.path.join(HERE, "popup_client.py"), "popup_client.py"),
    (os.path.join(HERE, "rust_clients.py"), "rust_clients.py"),
]


def add_tree(src_dir, arc_prefix):
    for dp, _dns, fns in os.walk(src_dir):
        parts = dp.replace("\\", "/").split("/")
        if "__pycache__" in parts:
            continue
        # cache de profil WebView2 créé au runtime à côté de l'exe (mc_*.exe.WebView2/)
        if any(seg.endswith(".WebView2") for seg in parts):
            continue
        for fn in fns:
            if fn.endswith(".pyc"):
                continue
            ap = os.path.join(dp, fn)
            rel = os.path.relpath(ap, src_dir).replace(os.sep, "/")
            entries.append((ap, arc_prefix + "/" + rel))


# Cœur RUST (analyze=moteur, mc-ner=détection) : build + stage dans bin/<tag>/.
# Le binaire analyze embarque la data du moteur.
def _stage_core_bins():
    win = sys.platform.startswith("win")
    ext = ".exe" if win else ""
    if win:
        tag = "win_amd64"
    elif sys.platform == "darwin":
        import platform
        tag = "mac_arm64" if platform.machine().lower() in ("arm64", "aarch64") else "mac_x86_64"
    else:
        tag = "linux_x86_64"
    rustdir = os.path.join(ROOT, "rust")
    for crate, binname in (("mc-engine", "analyze"), ("mc-ner", "mc-ner")):
        if subprocess.run(["cargo", "build", "--release", "-p", crate, "--bin", binname],
                          cwd=rustdir).returncode != 0:
            raise SystemExit("cargo build %s a échoué" % binname)
    dest_dir = os.path.join(HERE, "bin", tag)
    os.makedirs(dest_dir, exist_ok=True)
    for binname in ("analyze", "mc-ner"):
        shutil.copy2(os.path.join(rustdir, "target", "release", binname + ext),
                     os.path.join(dest_dir, binname + ext))
    add_tree(os.path.join(HERE, "bin"), "bin")
    print("   cœur Rust -> bin/%s/ (analyze%s, mc-ner%s)" % (tag, ext, ext))


_stage_core_bins()

# Logique de l'extension (paquet Python, à la racine : importé par mathcursor.py).
add_tree(os.path.join(HERE, "mc_lo"), "mc_lo")

# Tutoriel (.odt versionnés, produits par tools/build_tutorial.py).
add_tree(os.path.join(HERE, "tutorial"), "tutorial")

# Popup webview : HTML + KaTeX PARTAGÉS (rust/mc-popup/web, source unique avec
# VSCode) → stagés dans assets/popup/ (dev + bundle), puis bundlés.
def _stage_popup_web():
    web = os.path.join(ROOT, "rust", "mc-popup", "web")
    dest = os.path.join(HERE, "assets", "popup")
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    shutil.copytree(web, dest)
    print("   assets popup (HTML+KaTeX) <- rust/mc-popup/web")


_stage_popup_web()
add_tree(os.path.join(HERE, "assets"), "assets")


# Coquille popup = crate workspace rust/mc-popup (SOURCE UNIQUE, partagée avec
# VSCode ; l'ancien shell/src dupliqué a été retiré). On la build pour l'OS
# courant (mode PASSIF, sans --active = exactement le contrat LibreOffice) et on
# la stage dans shell/<tag>/ sous le nom attendu par popup_client/mathcursor.
def _stage_popup_shell():
    win = sys.platform.startswith("win")
    if win:
        tag, src_name = "win_amd64", "mc-popup.exe"
    elif sys.platform == "darwin":
        import platform
        arm = platform.machine().lower() in ("arm64", "aarch64")
        tag, src_name = ("mac_arm64" if arm else "mac_x86_64"), "mc-popup"
    else:
        tag, src_name = "linux_x86_64", "mc-popup"
    rustdir = os.path.join(ROOT, "rust")
    if subprocess.run(["cargo", "build", "--release", "-p", "mc-popup"], cwd=rustdir).returncode != 0:
        raise SystemExit("cargo build -p mc-popup a échoué")
    built = os.path.join(rustdir, "target", "release", src_name)
    dest_dir = os.path.join(HERE, "shell", tag)
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, "mc_popup_shell.exe" if win else "mc_popup_shell")
    shutil.copy2(built, dest)
    print(f"   coquille mc-popup -> shell/{tag}/{os.path.basename(dest)}")


_stage_popup_shell()
_shell_dir = os.path.join(HERE, "shell")
if os.path.isdir(_shell_dir):
    for _tag in sorted(os.listdir(_shell_dir)):
        if _tag == "src":
            continue
        _td = os.path.join(_shell_dir, _tag)
        if os.path.isdir(_td):
            add_tree(_td, "shell/" + _tag)

# Modèle NER (models/latest, alias stable partagé avec Word et VSCode). Sans lui,
# mc-ner ne démarre pas et l'auto-détection à la frappe reste muette.
_model_dir = os.path.join(ROOT, "models", "latest")
if "--no-model" in sys.argv[1:]:
    print("   modèle NER : non embarqué (--no-model)")
elif not os.path.isfile(os.path.join(_model_dir, "model_quantized.onnx")):
    raise SystemExit("modèle NER introuvable dans %s (ou passer --no-model)" % _model_dir)
else:
    add_tree(_model_dir, "models/latest")
    print("   modèle NER <- models/latest")

# Signature Authenticode des binaires embarqués (mêmes réglages que build.ps1).
def _sign(thumbprint):
    thumbprint = re.sub(r"[^0-9A-Fa-f]", "", thumbprint).upper()
    kits = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                        "Windows Kits", "10", "bin", "*", "x64", "signtool.exe")
    tools = sorted(glob.glob(kits))
    if not tools:
        raise SystemExit("signtool.exe introuvable (installer le Windows SDK)")
    targets = [src for src, _arc in entries if src.lower().endswith(".exe")]
    for exe in targets:
        r = subprocess.run([tools[-1], "sign", "/sha1", thumbprint, "/fd", "sha256",
                            "/tr", "http://time.certum.pl", "/td", "sha256", "/d", "MathCursor", exe])
        if r.returncode != 0:
            raise SystemExit("signature échouée : %s (session SimplySign ouverte ?)" % exe)
    print("   signature : %d binaire(s) signé(s)" % len(targets))


if "--sign" in sys.argv[1:]:
    _i = sys.argv.index("--sign")
    if _i + 1 >= len(sys.argv):
        raise SystemExit("--sign demande l'empreinte du certificat")
    _sign(sys.argv[_i + 1])
else:
    print("   signature : aucune (--sign absent) : build de test, à ne pas publier")

if os.path.exists(OUT):
    os.remove(OUT)
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for src, arc in entries:
        z.write(src, arc)

with open(os.path.join(HERE, "oxt", "description.xml"), encoding="utf-8") as _f:
    _version = re.search(r'<version\s+value="([^"]+)"', _f.read()).group(1)
print(f"OK -> {OUT}")
print(f"   version {_version}, {len(entries)} fichiers, {os.path.getsize(OUT)} octets")
# Le site annonce la version publiée (mise à jour signalée par l'extension).
try:
    with open(os.path.join(ROOT, "docs", "functions", "_latest.js"), encoding="utf-8") as _f:
        _site = re.search(r'LATEST_OXT_VERSION\s*=\s*"([^"]+)"', _f.read()).group(1)
    if _site != _version:
        print(f"   à la publication : LATEST_OXT_VERSION vaut {_site} dans docs/functions/_latest.js")
except Exception:
    pass
