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
"""Ressources partagées par tous les documents : chemins, clients du cœur Rust,
coquille de la popup, journal.

Ce module est importé normalement (un seul exemplaire dans le process), alors
que le script `mathcursor.py` peut être chargé une fois par document : tout ce
qui coûte (moteur, modèle NER, coquille) vit donc ICI, une seule fois.
"""
import json
import os
import sys
import threading
import time

from rust_clients import EngineClient, NerClient

try:
    import popup_client
except ImportError:  # coquille absente : pas de popup
    popup_client = None

_lock = threading.Lock()
_state = {"root": None, "dev": None, "engine": None, "ner": None, "popup": None}

# Ligne LaTeX sous la formule dans la popup.
show_latex = False
# Candidats affichés avant la ligne « voir plus ».
max_visible = 3


def configure(root, dev_root):
    """Racine de l'extension installée et/ou racine du dépôt (mode dev). Le
    premier appel gagne : les clients ne sont créés qu'une fois."""
    with _lock:
        if _state["root"] is None and _state["dev"] is None:
            _state["root"] = root
            _state["dev"] = dev_root
            from . import services
            services.set_version(
                os.path.join(root, "description.xml") if root
                else os.path.join(dev_root or "", "adapter-libreoffice", "oxt", "description.xml"))


def tutorial_path(lang):
    """Tutoriel `.odt` dans la langue demandée (repli sur le français), ou None."""
    root, dev = _state["root"], _state["dev"]
    for base in (root, os.path.join(dev, "adapter-libreoffice") if dev else None):
        if not base:
            continue
        for code in (lang, "fr"):
            p = os.path.join(base, "tutorial", "MathCursor-tutoriel.%s.odt" % code)
            if os.path.isfile(p):
                return p
    return None


def platform_tag():
    import platform
    m = platform.machine().lower()
    if sys.platform.startswith("win"):
        return "win_amd64"
    if sys.platform == "darwin":
        return "mac_arm64" if m in ("arm64", "aarch64") else "mac_x86_64"
    return "linux_x86_64"


def _bin(name):
    """Binaire du cœur Rust : installé (bin/<tag>/) sinon dev (rust/target/release).
    Chaîne vide si introuvable (le client se déclare alors indisponible)."""
    exe = name + (".exe" if sys.platform.startswith("win") else "")
    root, dev = _state["root"], _state["dev"]
    for base in ((os.path.join(root, "bin", platform_tag()) if root else None),
                 (os.path.join(dev, "rust", "target", "release") if dev else None)):
        if base and os.path.isfile(os.path.join(base, exe)):
            return os.path.join(base, exe)
    return ""


def _model_dir():
    root, dev = _state["root"], _state["dev"]
    for c in ((os.path.join(root, "models", "latest") if root else None),
              os.environ.get("MATHCURSOR_MODEL"),
              (os.path.join(dev, "models", "latest") if dev else None)):
        if c and os.path.isdir(c):
            return c
    return None


def engine():
    """Moteur (analyze) : sténo -> candidats. Indispensable."""
    with _lock:
        if _state["engine"] is None:
            _state["engine"] = EngineClient(_bin("analyze"))
        return _state["engine"]


def ner():
    """Détection de zone (mc-ner + modèle) : optionnelle, Ctrl+Espace marche sans."""
    with _lock:
        if _state["ner"] is None:
            _state["ner"] = NerClient(_bin("mc-ner"), _model_dir())
        return _state["ner"]


def _shell_exe_html():
    tag = platform_tag()
    exe_name = "mc_popup_shell.exe" if sys.platform.startswith("win") else "mc_popup_shell"
    dev = _state["dev"]
    for b in (_state["root"], os.path.join(dev, "adapter-libreoffice") if dev else None):
        if not b:
            continue
        exe = os.path.join(b, "shell", tag, exe_name)
        html = os.path.join(b, "assets", "popup", "index.html")
        if os.path.isfile(exe) and os.path.isfile(html):
            return exe, html
    return None, None


def shell_page(name):
    """(binaire de la coquille, chemin de la page `name`) pour une fenêtre
    riche (`dialog.show`). (None, None) si introuvable."""
    exe, html = _shell_exe_html()
    if exe is None:
        return None, None
    return exe, os.path.join(os.path.dirname(html), name)


class RecorderPopup(object):
    """Remplace la coquille pendant les tests d'intégration (variable
    MATHCURSOR_POPUP_LOG = fichier) : même interface, écrit une ligne JSON par
    commande, et valide comme le fait la page de la popup."""

    def __init__(self, path, on_commit, on_dismiss):
        self._path = path
        self._on_commit = on_commit
        self._on_dismiss = on_dismiss
        self._n = 0
        self._idx = -1

    def _write(self, obj):
        try:
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(obj, ensure_ascii=False) + "\n")
        except Exception:
            pass
        return True

    def ensure(self):
        return True

    def show(self, candidates, x, y, **kw):
        self._n = len(candidates)
        self._idx = int(kw.get("selected_index", -1))
        return self._write({"cmd": "show", "candidates": candidates, "x": int(x), "y": int(y),
                            "selectedIndex": self._idx, "footer": kw.get("footer"),
                            "moreLabel": kw.get("more_label")})

    def nav(self, delta):
        if self._n:
            self._idx = (0 if delta > 0 else self._n - 1) if self._idx < 0 else (self._idx + delta) % self._n
        return self._write({"cmd": "nav", "delta": int(delta), "selectedIndex": self._idx})

    def activate(self, implicit=False):
        self._write({"cmd": "activate", "implicit": bool(implicit)})
        if self._idx >= 0 or implicit:
            self._on_commit(max(self._idx, 0))
        return True

    def close(self):
        return self._write({"cmd": "close"})

    def quit(self):
        return self._write({"cmd": "quit"})


def popup(on_commit, on_dismiss, on_report=None):
    """Client de la popup (créé une fois). None si la coquille est introuvable."""
    with _lock:
        if _state["popup"] is not None:
            return _state["popup"]
        rec = os.environ.get("MATHCURSOR_POPUP_LOG")
        if rec:
            _state["popup"] = RecorderPopup(rec, on_commit, on_dismiss)
            return _state["popup"]
        if popup_client is None:
            log("popup: popup_client non importé")
            return None
        exe, html = _shell_exe_html()
        if exe is None:
            log("popup: coquille introuvable (shell/<tag>/ + assets/popup)")
            return None
        _state["popup"] = popup_client.PopupClient(
            exe, html, on_commit=on_commit, on_dismiss=on_dismiss,
            on_error=lambda m: log("popup: " + str(m)), on_report=on_report)
        return _state["popup"]


def shutdown():
    """Arrête la coquille et les services (désactivation explicite)."""
    with _lock:
        for key in ("popup", "ner", "engine"):
            cli = _state[key]
            _state[key] = None
            if cli is not None:
                try:
                    cli.quit()
                except Exception:
                    pass


# ── journal ──────────────────────────────────────────────────────────────────
_LOG_MAX = 1024 * 1024


def log_path():
    explicit = os.environ.get("MATHCURSOR_LOG")
    if explicit:
        return explicit
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "MathCursor", "logs", "mathcursor-libreoffice.log")


def log(message):
    """Une ligne horodatée dans le journal local. Ne lève jamais."""
    try:
        path = log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > _LOG_MAX:
            os.replace(path, path + ".1")
        with open(path, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), message))
    except Exception:
        pass


def debug(message):
    """Trace détaillée, seulement si MATHCURSOR_DEBUG est défini."""
    if os.environ.get("MATHCURSOR_DEBUG"):
        log("debug: " + str(message))


def preview(s, n=60):
    s = s or ""
    return s if len(s) <= n else s[:n] + "…"
