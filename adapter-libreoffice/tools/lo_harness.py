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
"""Banc d'essai LibreOffice pour les scripts de `tools/` : extension installée
dans un profil temporaire, LibreOffice sans fenêtre piloté par le pont UNO,
frappe simulée. À lancer avec le Python de LibreOffice (qui fournit `uno`).

Ne touche ni au profil de l'utilisateur ni à une session ouverte.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

import uno
from com.sun.star.awt import KeyEvent
from com.sun.star.beans import PropertyValue

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OXT = os.path.normpath(os.path.join(HERE, "..", "MathCursor.oxt"))
SCRIPT = ("vnd.sun.star.script:MathCursor.oxt|Scripts|python|mathcursor.py$%s"
          "?language=Python&location=user:uno_packages")

K_SPACE, K_RETURN, K_ESCAPE, K_TAB, K_DOWN, K_UP = 1284, 1280, 1281, 1282, 1024, 1025
MOD_SHIFT, MOD_CTRL = 1, 2


def prop(name, value):
    p = PropertyValue()
    p.Name = name
    p.Value = value
    return p


class FakeSite(object):
    """Faux site MathCursor sur 127.0.0.1 : reçoit le compteur d'usage et les
    signalements, répond à /version. Les tests ne touchent JAMAIS le vrai site."""

    def __init__(self, oxt_version="99.0.0"):
        self.requests = []  # (méthode, chemin, corps JSON ou None)
        site = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _reply(self, payload):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                site.requests.append(("GET", self.path, None))
                self._reply({"latest": "0.15.0", "oxt": oxt_version})

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                try:
                    data = json.loads(raw.decode("utf-8"))
                except Exception:
                    data = None
                site.requests.append(("POST", self.path, data))
                self._reply({"ok": True})

        self._server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d/api/v1/report" % self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def posts(self, suffix):
        return [d for m, p, d in self.requests if m == "POST" and p.endswith(suffix)]

    def wait_post(self, suffix, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            found = self.posts(suffix)
            if found:
                return found[-1]
            time.sleep(0.1)
        return None

    def stop(self):
        self._server.shutdown()


class Office(object):
    """`with Office(oxt) as lo:` installe l'extension, lance LibreOffice et se
    connecte. `popup_log` : commandes envoyées à la popup (une liste de dicts)."""

    def __init__(self, oxt=None, port=2097, headless=True, install=True):
        self.install = install  # False : LibreOffice nu, sans l'extension
        self.oxt = os.path.abspath(oxt or DEFAULT_OXT)
        self.port = port
        self.headless = headless
        self.work = tempfile.mkdtemp(prefix="mc-lo-")
        self.popup_path = os.path.join(self.work, "popup.jsonl")
        self.log_path = os.path.join(self.work, "mathcursor.log")
        self.settings_path = os.path.join(self.work, "settings.json")
        self.dialog_path = os.path.join(self.work, "dialogs.jsonl")
        self.site = FakeSite()
        self._popup_read = 0
        self.process = None

    def __enter__(self):
        program = os.path.dirname(sys.executable)
        profile = "-env:UserInstallation=" + uno.systemPathToFileUrl(os.path.join(self.work, "profile"))
        env = dict(os.environ)
        env.pop("MATHCURSOR_DEV", None)  # l'extension doit se suffire
        env["MATHCURSOR_POPUP_LOG"] = self.popup_path
        env["MATHCURSOR_LOG"] = self.log_path
        env["MATHCURSOR_SETTINGS"] = self.settings_path  # jamais les réglages de l'utilisateur
        env["MATHCURSOR_DIALOG_LOG"] = self.dialog_path      # fenêtres riches : enregistrées, pas ouvertes
        env["MATHCURSOR_FEEDBACK_URL"] = self.site.url       # faux site local : rien ne part en ligne
        env["MATHCURSOR_DATA"] = os.path.join(self.work, "data")  # compteur et identifiant de test
        env["MATHCURSOR_DEBUG"] = "1"
        if self.install:
            r = subprocess.run([os.path.join(program, "unopkg.com"), "add", "--suppress-license",
                                self.oxt, profile], env=env, capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError("unopkg add a échoué :\n%s%s" % (r.stdout, r.stderr))
        args = [os.path.join(program, "soffice.exe"), "--norestore", "--nologo",
                "--nofirststartwizard", profile,
                "--accept=socket,host=localhost,port=%d;urp;" % self.port]
        if self.headless:
            args.insert(1, "--headless")
        self.process = subprocess.Popen(args, env=env)
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext(
            "com.sun.star.bridge.UnoUrlResolver", local)
        last = None
        for _ in range(120):
            try:
                self.ctx = resolver.resolve(
                    "uno:socket,host=localhost,port=%d;urp;StarOffice.ComponentContext" % self.port)
                break
            except Exception as e:  # pas encore prêt
                last = e
                time.sleep(0.5)
        else:
            raise RuntimeError("LibreOffice ne répond pas : %s" % last)
        self.smgr = self.ctx.ServiceManager
        self.desktop = self.smgr.createInstanceWithContext("com.sun.star.frame.Desktop", self.ctx)
        self.toolkit = self.smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        return self

    def __exit__(self, *exc):
        try:
            self.desktop.terminate()
        except Exception:
            pass
        try:
            self.process.wait(timeout=20)
        except Exception:
            self.process.kill()
        self.site.stop()
        return False

    def settings(self, **values):
        """Écrit le fichier de réglages du banc (relu par l'extension au vol)."""
        data = {"v": 1, "culture": "fr"}
        data.update(values)
        with open(self.settings_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        time.sleep(0.05)

    def read_settings(self):
        with open(self.settings_path, encoding="utf-8") as f:
            return json.load(f)

    def dialogs(self):
        """Fenêtres riches que l'extension a voulu ouvrir (une liste de dicts)."""
        if not os.path.exists(self.dialog_path):
            return []
        with open(self.dialog_path, encoding="utf-8") as f:
            return [json.loads(l) for l in f.read().splitlines() if l.strip()]

    def dialog_reply(self, data):
        """Réponse que rendra la prochaine fenêtre riche (None = fermée sans réponse)."""
        reply = self.dialog_path + ".reply"
        if data is None:
            if os.path.exists(reply):
                os.remove(reply)
            return
        with open(reply, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def select_all(self, doc, text):
        """Remplace le contenu du document par `text` et le sélectionne."""
        t = doc.getText()
        t.setString(text)
        cur = t.createTextCursor()
        cur.gotoStart(False)
        cur.gotoEnd(True)
        doc.getCurrentController().select(cur)

    def close(self, doc):
        """En a fini avec `doc`. Un document sans tableau est fermé. Un document
        AVEC tableau est laissé ouvert jusqu'à la fin du banc : sans fenêtre,
        LibreOffice tombe quand on ferme un document dont le caret est passé
        dans un tableau, même un tableau ordinaire inséré par Writer et sans
        l'extension (constaté le 2026-11-12, `poc` : InsertTable puis Ctrl+W).
        Même prudence pour un document qui porte une image (courbe), fermée
        alors qu'elle était sélectionnée."""
        try:
            if doc.getTextTables().getCount() == 0 and doc.getGraphicObjects().getCount() == 0:
                doc.close(True)
                return
            doc.setModified(False)
        except Exception:
            pass

    def accept(self, doc):
        """Valide le premier candidat : ↓ puis Entrée (réglage par défaut)."""
        self.key(doc, K_DOWN)
        self.key(doc, K_RETURN)

    # ── documents ────────────────────────────────────────────────────────────
    def new_doc(self):
        doc = self.desktop.loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
        self.focus(doc)
        return doc

    def focus(self, doc):
        """Sans fenêtre, aucun document n'est « courant » : on active le cadre."""
        frame = doc.getCurrentController().getFrame()
        frame.activate()
        self.desktop.setActiveFrame(frame)
        try:
            frame.getComponentWindow().setFocus()
        except Exception:
            pass

    def invoke(self, doc, name):
        self.focus(doc)
        doc.getScriptProvider().getScript(SCRIPT % name).invoke((), (), ())

    # ── clavier ──────────────────────────────────────────────────────────────
    def _key(self, doc, code, mods, char):
        ev = KeyEvent()
        ev.Source = doc.getCurrentController().getFrame().getComponentWindow()
        ev.KeyCode = code
        ev.Modifiers = mods
        ev.KeyChar = uno.Char(char)
        self.toolkit.keyPress(ev)
        self.toolkit.keyRelease(ev)

    def key(self, doc, code, mods=0):
        """Touche de commande (Entrée, Échap, Tab, flèches, Ctrl+Espace)."""
        self.focus(doc)
        self._key(doc, code, mods, " " if code == K_SPACE else "\r" if code == K_RETURN else "\x1b")
        time.sleep(0.2)  # la validation passe par un rappel asynchrone du fil UI

    def type(self, doc, text):
        """Frappe : le texte est inséré au caret, puis une touche neutre signale
        la frappe à l'extension (comme le relâchement de la dernière touche)."""
        self.focus(doc)
        vc = doc.getCurrentController().getViewCursor()
        vc.getText().insertString(vc, text, False)
        self._key(doc, 0, 0, text[-1] if text.strip() else "a")

    def new_paragraph(self, doc):
        vc = doc.getCurrentController().getViewCursor()
        vc.getText().insertControlCharacter(vc, 0, False)  # PARAGRAPH_BREAK

    # ── observation ──────────────────────────────────────────────────────────
    def popup(self):
        """Nouvelles commandes de popup depuis le dernier appel."""
        if not os.path.exists(self.popup_path):
            return []
        with open(self.popup_path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        new = [json.loads(l) for l in lines[self._popup_read:] if l.strip()]
        self._popup_read = len(lines)
        return new

    def wait_popup(self, cmd="show", timeout=20.0):
        """Attend une commande `cmd` ; renvoie la DERNIÈRE reçue, ou None."""
        end = time.time() + timeout
        found = None
        while time.time() < end:
            for entry in self.popup():
                if entry.get("cmd") == cmd:
                    found = entry
            if found is not None:
                time.sleep(0.3)  # laisse passer un éventuel rafraîchissement
                for entry in self.popup():
                    if entry.get("cmd") == cmd:
                        found = entry
                return found
            time.sleep(0.1)
        return None

    def quiet(self, seconds=1.5):
        """Laisse passer `seconds` ; renvoie les commandes de popup reçues."""
        time.sleep(seconds)
        return self.popup()

    def formulas(self, doc):
        out = []
        objs = doc.getEmbeddedObjects()
        for i in range(objs.getCount()):
            try:
                out.append(objs.getByIndex(i).Component.Formula)
            except Exception:
                pass
        return out

    def text(self, doc):
        cur = doc.getText().createTextCursor()
        cur.gotoStart(False)
        cur.gotoEnd(True)
        return cur.getString()

    def log(self):
        if not os.path.exists(self.log_path):
            return ""
        with open(self.log_path, encoding="utf-8") as f:
            return f.read()
