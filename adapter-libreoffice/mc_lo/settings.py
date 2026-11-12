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
"""Réglages utilisateur, PARTAGÉS avec l'add-in Word sur la même machine (pur).

Même fichier et mêmes clés que `Host/Settings/SettingsStore.cs` :
`%APPDATA%\\MathCursor\\settings.json`, JSON plat. Les clés inconnues sont
conservées à l'écriture (un réglage propre à Word n'est pas perdu). Le fichier
est relu quand il change sur le disque : un réglage modifié dans Word
s'applique ici sans redémarrage.

`MATHCURSOR_SETTINGS` : autre chemin (tests).
"""
import json
import os
import threading

# clé JSON -> valeur par défaut (les mêmes défauts que AppSettings.cs)
DEFAULTS = {
    "culture": "fr",            # "fr" | "us"
    "interval_sep": None,       # ";" | "," | None = suit la culture
    "matrix_env": None,         # "pmatrix" | "bmatrix" | None = suit la culture
    "auto_detect": True,        # popup spontanée à la frappe
    "tab_validate": False,      # Tab valide le premier candidat (sinon tabulation)
    "send_usage_stats": True,   # compteur d'usage anonyme
    "math_font": None,          # police des formules, None = défaut
    "math_style": None,         # "upright" = mots-clés droits, None = italique
}

# Polices proposées pour les formules (les mêmes que le sélecteur de Word).
MATH_FONTS = ["Cambria Math", "Latin Modern Math", "STIX Two Math", "Lete Sans Math"]

_lock = threading.Lock()
_cache = {"mtime": None, "values": dict(DEFAULTS), "raw": {}}


def path():
    explicit = os.environ.get("MATHCURSOR_SETTINGS")
    if explicit:
        return explicit
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "MathCursor", "settings.json")


def _valid(key, value):
    if key == "culture":
        return value in ("fr", "us")
    if key == "interval_sep":
        return value in (";", ",")
    if key == "matrix_env":
        return value in ("pmatrix", "bmatrix")
    if key in ("auto_detect", "tab_validate", "send_usage_stats"):
        return isinstance(value, bool)
    if key == "math_font":
        return isinstance(value, str) and bool(value)
    if key == "math_style":
        return value == "upright"
    return False


def parse(text):
    """(valeurs, brut). Fichier illisible, version inconnue ou valeur invalide :
    la valeur par défaut s'applique, clé par clé."""
    values = dict(DEFAULTS)
    try:
        raw = json.loads(text)
    except Exception:
        return values, {}
    if not isinstance(raw, dict) or raw.get("v") != 1:
        return values, {}
    for key in DEFAULTS:
        if key in raw and _valid(key, raw[key]):
            values[key] = raw[key]
    return values, raw


def serialize(values, raw=None):
    """JSON plat compact, clés connues d'abord puis clés inconnues conservées.
    Une valeur None (= défaut hérité) n'est pas écrite, comme le fait Word."""
    out = {"v": 1}
    for key in DEFAULTS:
        v = values.get(key, DEFAULTS[key])
        if v is not None:
            out[key] = v
    for key, v in (raw or {}).items():
        if key not in out and key not in DEFAULTS:
            out[key] = v
    return json.dumps(out, ensure_ascii=False, separators=(",", ":"))


def _load():
    p = path()
    try:
        mtime = os.path.getmtime(p)
    except OSError:
        mtime = None
    if mtime == _cache["mtime"]:
        return
    values, raw = dict(DEFAULTS), {}
    if mtime is not None:
        try:
            with open(p, encoding="utf-8-sig") as f:
                values, raw = parse(f.read())
        except Exception:
            pass
    _cache.update(mtime=mtime, values=values, raw=raw)


def get(key):
    """Valeur courante d'un réglage (fichier relu s'il a changé)."""
    with _lock:
        _load()
        return _cache["values"].get(key, DEFAULTS.get(key))


def all_values():
    with _lock:
        _load()
        return dict(_cache["values"])


def update(changes):
    """Modifie des réglages et écrit le fichier. False si l'écriture échoue (les
    valeurs restent appliquées pour la session)."""
    with _lock:
        _load()
        values = _cache["values"]
        for key, v in changes.items():
            if key in DEFAULTS and (v is None or v == DEFAULTS[key] or _valid(key, v)):
                values[key] = v
        p = path()
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(serialize(values, _cache["raw"]))
            _cache["mtime"] = os.path.getmtime(p)
            return True
        except Exception:
            return False


def engine_culture(physchem=False, units=True):
    """Jeton de culture du protocole `analyze` : « fr » / « us », suffixes
    « +sep=… », « +mat=… » (réglages par-dessus la culture), « +physchem », « +nounits »."""
    token = get("culture")
    sep, mat = get("interval_sep"), get("matrix_env")
    if sep:
        token += "+sep=" + sep
    if mat:
        token += "+mat=" + mat
    if physchem:
        token += "+physchem"
    if not units:
        token += "+nounits"
    return token
