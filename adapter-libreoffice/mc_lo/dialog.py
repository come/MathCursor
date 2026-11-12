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
"""Fenêtres riches de l'extension (Paramètres, Signaler une erreur, Courbe) :
une page web dans la coquille `mc-popup --window`, un process par fenêtre.

Sans UNO : la fenêtre vit dans son process, LibreOffice n'est jamais bloqué.
Les rappels (`on_result`, `on_event`, `on_closed`) sont appelés sur un fil de
lecture : l'appelant les reposte sur le fil UI avant de toucher UNO.

`MATHCURSOR_DIALOG_LOG` (tests) : aucune fenêtre ; chaque ouverture est écrite
dans ce fichier et la réponse est lue dans `<fichier>.reply` s'il existe.
"""
import json
import os
import subprocess
import sys
import threading

_CREATE_NO_WINDOW = 0x08000000

_open = {}   # nom de fenêtre -> process (une seule fenêtre de chaque sorte)
_lock = threading.Lock()


class Dialog(object):
    def __init__(self, proc):
        self._proc = proc

    def push(self, data):
        """Envoie des données à la page ouverte (`window.mcPush`)."""
        try:
            self._proc.stdin.write(json.dumps({"cmd": "push", "data": data}) + "\n")
            self._proc.stdin.flush()
            return True
        except Exception:
            return False

    def close(self):
        try:
            self._proc.stdin.write('{"cmd":"quit"}\n')
            self._proc.stdin.flush()
        except Exception:
            pass


def _pump(name, proc, on_result, on_event, on_closed):
    done = False
    try:
        for line in proc.stdout:
            try:
                ev = json.loads(line)
            except Exception:
                continue
            kind = ev.get("evt")
            if kind == "event" and on_event:
                on_event(ev.get("data"))
            elif kind == "result":
                done = True
                if on_result:
                    on_result(ev.get("data"))
    finally:
        with _lock:
            if _open.get(name) is proc:
                del _open[name]
        if not done and on_closed:
            on_closed()


def show(name, exe, page, title, size, data, on_result=None, on_event=None, on_closed=None):
    """Ouvre la fenêtre `name` (si elle ne l'est pas déjà). Renvoie un `Dialog`,
    ou None si la coquille ou la page manque, ou si la fenêtre est déjà ouverte."""
    record = os.environ.get("MATHCURSOR_DIALOG_LOG")
    if record:
        with open(record, "a", encoding="utf-8") as f:
            f.write(json.dumps({"name": name, "page": os.path.basename(page), "data": data},
                               ensure_ascii=False) + "\n")
        reply = record + ".reply"
        if os.path.exists(reply) and on_result:
            with open(reply, encoding="utf-8") as f:
                on_result(json.load(f))
        elif on_closed:
            on_closed()
        return None
    if not exe or not os.path.isfile(exe) or not os.path.isfile(page):
        return None
    with _lock:
        if name in _open and _open[name].poll() is None:
            return None
        kw = {}
        if sys.platform.startswith("win"):
            kw["creationflags"] = _CREATE_NO_WINDOW
        proc = subprocess.Popen(
            [exe, page, "--window", "--title", title, "--size", "%dx%d" % size],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
            bufsize=1, **kw)
        _open[name] = proc
    proc.stdin.write(json.dumps(data) + "\n")
    proc.stdin.flush()
    threading.Thread(target=_pump, args=(name, proc, on_result, on_event, on_closed),
                     daemon=True).start()
    return Dialog(proc)
