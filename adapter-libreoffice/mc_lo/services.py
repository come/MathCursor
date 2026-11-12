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
"""Services en ligne de l'extension (sans UNO) : compteur d'usage anonyme,
vérification de mise à jour, envoi d'un signalement. Mêmes points d'accès et
mêmes règles que l'add-in Word.

Ce qui part sur le réseau, et quand :
  - compteur d'usage : `{"count": N, "version": "…"}`, rien d'autre — aucun
    contenu, aucun identifiant. Envoyé quand LibreOffice perd le focus ou
    qu'un document se ferme, seulement si le réglage `send_usage_stats` est
    vrai (ADR 2026-06-18-Feat-usage-counter-telemetry) ;
  - mise à jour : une requête GET sans donnée, une fois par session ;
  - signalement : uniquement sur clic « Envoyer » dans la fenêtre dédiée.

Tout appel réseau tourne dans un fil de fond et n'échoue jamais bruyamment.
`MATHCURSOR_FEEDBACK_URL` (ou `%APPDATA%\\MathCursor\\feedback.url`) redirige
les trois points d'accès, comme côté Word (tests, pré-production).
"""
import json
import os
import platform
import re
import threading
import time
import urllib.request
import uuid

DEFAULT_REPORT_URL = "https://mathcursor.pages.dev/api/v1/report"
DOWNLOAD_PAGE = "https://mathcursor.pages.dev/install.html"
_TIMEOUT = 15

_lock = threading.Lock()
_state = {"flushing": False, "checked": False, "version": None, "session": str(uuid.uuid4())}


def _data_dir():
    explicit = os.environ.get("MATHCURSOR_DATA")
    if explicit:
        return explicit
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "MathCursor")


def _log(message):
    from . import runtime
    runtime.log(message)


# ── points d'accès ───────────────────────────────────────────────────────────
def report_url():
    url = (os.environ.get("MATHCURSOR_FEEDBACK_URL") or "").strip()
    if not url:
        try:
            with open(os.path.join(_data_dir(), "feedback.url"), encoding="utf-8-sig") as f:
                url = f.read().strip()
        except OSError:
            url = ""
    if not re.match(r"^https?://", url):
        return DEFAULT_REPORT_URL
    return url


def _sibling(name):
    base = report_url()
    if not base.endswith("/report"):
        base = DEFAULT_REPORT_URL
    return base[:-len("/report")] + "/" + name


def usage_url():
    return _sibling("usage")


def version_url():
    return _sibling("version")


# ── version de l'extension ───────────────────────────────────────────────────
def set_version(description_xml_path):
    """Lit la version dans le `description.xml` de l'extension."""
    try:
        with open(description_xml_path, encoding="utf-8") as f:
            m = re.search(r'<version\s+value="([^"]+)"', f.read())
        _state["version"] = m.group(1) if m else None
    except OSError:
        _state["version"] = None


def version():
    return _state["version"] or "0.0.0"


def parse_version(text):
    """(majeur, mineur, correctif) ou None."""
    m = re.match(r"^\s*[vV]?(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    return a is not None and b is not None and a > b


# ── compteur d'usage ─────────────────────────────────────────────────────────
# Fichier propre à LibreOffice : Word garde son compteur en mémoire et réécrit
# `usage.json` sans le relire, deux process sur le même fichier se marcheraient
# dessus. Même point d'accès, même format.
def _usage_path():
    return os.path.join(_data_dir(), "usage-libreoffice.json")


def pending():
    try:
        with open(_usage_path(), encoding="utf-8") as f:
            n = int(json.load(f).get("pending", 0))
        return n if n > 0 else 0
    except Exception:
        return 0


def _write_pending(n):
    try:
        os.makedirs(_data_dir(), exist_ok=True)
        with open(_usage_path(), "w", encoding="utf-8") as f:
            json.dump({"pending": max(0, int(n))}, f)
    except Exception:
        pass


def count_formula(enabled):
    """Une formule convertie. `enabled` = réglage `send_usage_stats` : coupé,
    rien n'est compté."""
    if not enabled:
        return
    with _lock:
        _write_pending(pending() + 1)


def _post_json(url, payload):
    req = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "MathCursor-LibreOffice/" + version()})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        return resp.status, resp.read().decode("utf-8", "replace")


def flush_usage(enabled):
    """Envoie le compteur en attente (fil de fond). Sans effet si le réglage est
    coupé, s'il n'y a rien à envoyer ou si un envoi est déjà en cours."""
    if not enabled:
        return None
    with _lock:
        if _state["flushing"]:
            return None
        n = pending()
        if n <= 0:
            return None
        _state["flushing"] = True

    def run():
        try:
            status, _body = _post_json(usage_url(), {"count": n, "version": "lo-" + version()})
            if 200 <= status < 300:
                with _lock:
                    _write_pending(pending() - n)
            else:
                _log("usage: http %d (gardé %d)" % (status, n))
        except Exception as e:
            _log("usage: envoi impossible (%s), gardé %d" % (e, n))
        finally:
            _state["flushing"] = False

    t = threading.Thread(target=run, name="mathcursor-usage", daemon=True)
    t.start()
    return t


# ── mise à jour ──────────────────────────────────────────────────────────────
def check_update(on_newer):
    """Une fois par session, en fond : `on_newer(dernière version)` si le site
    annonce une version de l'extension plus récente (champ `oxt` de /version)."""
    with _lock:
        if _state["checked"]:
            return None
        _state["checked"] = True

    def run():
        try:
            req = urllib.request.Request(
                version_url(), headers={"User-Agent": "MathCursor-LibreOffice/" + version()})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            latest = data.get("oxt") if isinstance(data, dict) else None
            if latest and is_newer(latest, version()):
                _log("mise à jour: %s disponible (installée : %s)" % (latest, version()))
                on_newer(latest)
            else:
                _log("mise à jour: à jour (%s)" % version())
        except Exception as e:
            _log("mise à jour: vérification impossible (%s)" % e)

    t = threading.Thread(target=run, name="mathcursor-update", daemon=True)
    t.start()
    return t


# ── signalement ──────────────────────────────────────────────────────────────
def log_tail(path, max_bytes=16 * 1024):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def build_report(source, proposed, context, comment, email, office_version, log_text):
    """Signalement au format de l'add-in Word (`FeedbackJson.cs`)."""
    return {
        "version": "lo-" + version(),
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "user_id": "",  # pas d'identifiant d'installation (cf. docs/privacy.html)
        "session_id": _state["session"],
        "source_text": source or "",
        "proposed_latex": proposed or "",
        "committed_latex": "",
        "paragraph_context": context or "",
        "user_comment": comment or "",
        "user_email": email or "",
        "log_tail": log_text or "",
        "metadata": {
            "host": "libreoffice",
            "word_version": office_version or "",
            "os_version": platform.platform(),
            "dotnet_version": "python " + platform.python_version(),
        },
    }


def send_report(payload, on_done):
    """Envoie le signalement (fil de fond) ; `on_done(succès, détail)`."""
    def run():
        try:
            status, body = _post_json(report_url(), payload)
            ok = 200 <= status < 300
            if not ok:
                _log("signalement: http %d" % status)
            on_done(ok, body[:200])
        except Exception as e:
            _log("signalement: envoi impossible (%s)" % e)
            on_done(False, str(e))

    t = threading.Thread(target=run, name="mathcursor-report", daemon=True)
    t.start()
    return t
