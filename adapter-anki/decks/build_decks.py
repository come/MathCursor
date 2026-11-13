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

"""Construit les paquets Anki (.apkg) à partir des sources en saisie MathCursor.

    python adapter-anki/decks/build_decks.py            # tous les *.deck.txt
    python adapter-anki/decks/build_decks.py --check    # vérifie sans écrire

Chaque formule est convertie par le MOTEUR (binaire `analyze`) : la réponse
attendue d'une carte est donc exactement le LaTeX que l'élève obtient en tapant
la même saisie dans Anki. Une formule que le moteur ne lit pas, ou une formule à
plusieurs lectures sans choix explicite, fait échouer le build.

Format d'une source (`sources/<nom>.deck.txt`) :

    # commentaire
    @deck MathCursor MPSI::Dérivées usuelles      paquet des cartes qui suivent
    @tags mpsi analyse derivees                   étiquettes des cartes qui suivent
    @description <b>Réviser…</b> Texte…           description du paquet courant (HTML),
                                                  affichée sur son écran d'accueil
    Dérivée de $x^n$ => nx^(n-1)                  question => saisie de la réponse

  - dans la question, `$…$` entoure une saisie MathCursor ;
  - quand le moteur propose plusieurs lectures, `#k` choisit la k-ième (1 = la
    première de la popup) : `1/(1+x^2) #1`, `$x/racine(x^2+1) #1$`.

Prérequis : pip install genanki ; cargo build --release -p mc-engine (binaire analyze).
"""

import argparse
import glob
import hashlib
import html
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SOURCES = os.path.join(HERE, "sources")
OUT = os.path.join(HERE, "out")
ANALYZE = os.path.join(REPO, "rust", "target", "release",
                       "analyze.exe" if sys.platform == "win32" else "analyze")

# Client du moteur partagé avec l'extension LibreOffice (pur Python, sans UNO).
sys.path.insert(0, os.path.join(REPO, "adapter-libreoffice"))
from rust_clients import EngineClient  # noqa: E402

CULTURE = "fr"
MODEL_ID = 1794560001  # identifiants fixes : un ré-import met les cartes à jour
MODEL_NAME = "MathCursor (réponse tapée)"
_CHOICE = re.compile(r"\s*#(\d+)\s*$")
_INLINE = re.compile(r"\$([^$]+)\$")

CSS = """
.card { font-family: "Segoe UI", system-ui, sans-serif; font-size: 22px; text-align: center;
        color: black; background-color: white; }
.nightMode.card, .night_mode .card { color: #e6e6e6; background-color: #2f2f31; }
#typeans { font-size: 20px; text-align: center; margin-top: 18px; max-width: 90%; }
.mc-saisie { margin-top: 22px; font-size: 13px; opacity: 0.6; }
.mc-saisie code { font-family: Consolas, "Cascadia Mono", monospace; }
.mc-need { display: none; margin: 26px auto 0; max-width: 520px; padding: 8px 12px;
           border: 1px solid #c77700; border-radius: 8px; font-size: 13px; text-align: left; }
"""

# Où trouver l'extension : à renseigner quand elle sera publiée (AnkiWeb ou site).
ADDON_URL = "https://mathcursor.com/install.html#anki"
NEEDS = ("Ce paquet est prévu pour l'extension MathCursor pour Anki (ordinateur) : elle "
         "transforme ce que tu tapes en formule et compare ta réponse au verso."
         + (" Extension : %s." % ADDON_URL if ADDON_URL else ""))

# Encart affiché seulement quand l'extension n'est pas là : elle expose
# window.MathCursorReviewer dans la page de révision. Sans elle (ou sur mobile), la
# carte reste lisible, mais la réponse tapée serait comparée au LaTeX brut.
NOTICE = (
    '<div class="mc-need" id="mc-need">%s Sans elle, révise ces cartes sans taper la '
    "réponse.</div>"
    "<script>if (!window.MathCursorReviewer) {"
    ' var n = document.getElementById("mc-need"); if (n) { n.style.display = "block"; } }'
    "</script>") % NEEDS
FRONT = "{{Question}}<br>{{type:Réponse}}" + NOTICE
# Verso : le résultat, puis l'écriture MathCursor minimale en indication (Côme, 13/11 :
# « on veut le resultat final », « en indication l'ecriture minimale mathcursor peut
# aider »). Pas de mention de la lecture de la popup.
BACK = ("{{Question}}<hr id=answer>{{type:Réponse}}"
        '<div class="mc-saisie">En écriture MathCursor : <code>{{Saisie}}</code></div>')


class BuildError(Exception):
    pass


def stable_id(text):
    """Identifiant Anki stable (31 bits) dérivé d'un nom."""
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:8], 16) % (1 << 30) + (1 << 30)


class Reader:
    """Convertit une saisie en LaTeX par le moteur, en gardant la trace pour relecture."""

    def __init__(self):
        self.engine = EngineClient(ANALYZE)
        if not self.engine.available:
            raise BuildError("binaire moteur introuvable : %s\n"
                             "  → cargo build --release -p mc-engine (dans rust/)" % ANALYZE)
        self.log = []  # (où, saisie, choix, nombre de lectures, latex)

    def latex(self, steno, where):
        choice = None
        m = _CHOICE.search(steno)
        if m:
            choice = int(m.group(1))
            steno = steno[:m.start()]
        steno = steno.strip()
        r = self.engine.analyze(steno, CULTURE)
        ranked = (r or {}).get("ranked") or []
        if not ranked or r.get("decision") == "erreur":
            raise BuildError("%s : le moteur ne lit pas « %s »" % (where, steno))
        if any("\\square" in c["latex"] for c in ranked[:1]):
            raise BuildError("%s : lecture incomplète de « %s » → %s" % (where, steno, ranked[0]["latex"]))
        if len(ranked) > 1 and choice is None:
            raise BuildError("%s : « %s » a %d lectures, ajouter #k :\n%s" % (
                where, steno, len(ranked),
                "\n".join("      #%d  %s" % (i + 1, c["latex"]) for i, c in enumerate(ranked))))
        index = (choice or 1) - 1
        if index >= len(ranked):
            raise BuildError("%s : « %s » n'a que %d lecture(s), #%d impossible"
                             % (where, steno, len(ranked), choice))
        latex = ranked[index]["latex"].strip()
        self.log.append((where, steno, index + 1, len(ranked), latex))
        return steno, index + 1, latex


DESCRIPTIONS = {}  # paquet → description (@description), sinon NEEDS


def parse(path, reader):
    """→ liste de (deck, tags, question_html, réponse_html, saisie)."""
    cards, deck, tags, errors = [], None, [], []
    name = os.path.basename(path)
    with open(path, encoding="utf-8") as f:
        for n, raw in enumerate(f, 1):
            line = raw.strip()
            where = "%s:%d" % (name, n)
            if not line or line.startswith("#"):
                continue
            if line.startswith("@deck "):
                deck = line[6:].strip()
                continue
            if line.startswith("@description "):
                if deck is None:
                    errors.append("%s : @description avant tout @deck" % where)
                else:
                    DESCRIPTIONS[deck] = line[len("@description "):].strip()
                continue
            if line.startswith("@tags "):
                tags = line[6:].split()
                continue
            if "=>" not in line:
                raise BuildError("%s : « => » manquant entre la question et la réponse" % where)
            if deck is None:
                raise BuildError("%s : carte avant tout @deck" % where)
            question, answer = (part.strip() for part in line.split("=>", 1))
            try:
                cards.append(card(reader, where, deck, tags, question, answer))
            except BuildError as e:  # on continue : toutes les erreurs en une passe
                errors.append(str(e))
    if errors:
        raise BuildError("\n".join(errors))
    return cards


def card(reader, where, deck, tags, question, answer):
    # Le texte de la question est échappé morceau par morceau : les formules restent intactes.
    parts, last = [], 0
    for m in _INLINE.finditer(question):
        parts.append(html.escape(question[last:m.start()], quote=False))
        parts.append("\\(%s\\)" % html.escape(reader.latex(m.group(1), where)[2], quote=False))
        last = m.end()
    parts.append(html.escape(question[last:], quote=False))
    steno, pick, latex = reader.latex(answer, where)
    saisie = steno
    return (deck, list(tags), "".join(parts),
            "\\(%s\\)" % html.escape(latex, quote=False), saisie)


def write_apkg(name, cards, out_dir=None):
    import genanki

    model = genanki.Model(
        MODEL_ID, MODEL_NAME,
        fields=[{"name": "Question"}, {"name": "Réponse"}, {"name": "Saisie"}],
        templates=[{"name": "Carte", "qfmt": FRONT, "afmt": BACK}],
        css=CSS)
    decks = {}
    for deck_name, tags, question, answer, saisie in cards:
        # La description s'affiche sur l'écran du paquet, avant de commencer à réviser.
        deck = decks.setdefault(deck_name, genanki.Deck(
            stable_id(deck_name), deck_name, description=DESCRIPTIONS.get(deck_name, NEEDS)))
        deck.add_note(genanki.Note(
            model=model, fields=[question, answer, html.escape(saisie)], tags=tags,
            guid=genanki.guid_for(deck_name, question)))
    out_dir = out_dir or OUT
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name + ".apkg")
    genanki.Package(list(decks.values())).write_to_file(out)
    return out, {d: len(deck.notes) for d, deck in decks.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="vérifie les sources sans écrire de paquet")
    parser.add_argument("--table", action="store_true", help="affiche chaque saisie et son LaTeX (relecture)")
    parser.add_argument("--source", action="append", metavar="FICHIER",
                        help="source à construire (répétable) au lieu de sources/*.deck.txt")
    parser.add_argument("--out", metavar="DOSSIER", help="dossier de sortie (défaut : decks/out)")
    args = parser.parse_args()

    sources = args.source or sorted(glob.glob(os.path.join(SOURCES, "*.deck.txt")))
    if not sources:
        raise BuildError("aucune source dans %s" % SOURCES)
    reader = Reader()
    try:
        for path in sources:
            name = os.path.basename(path)[:-len(".deck.txt")]
            start = len(reader.log)
            cards = parse(path, reader)
            if args.table:
                for where, steno, pick, total, latex in reader.log[start:]:
                    mark = "" if total == 1 else " [#%d/%d]" % (pick, total)
                    print("  %-38s %s%s" % (steno, latex, mark))
            if args.check:
                print("%s : %d cartes vérifiées" % (name, len(cards)))
                continue
            out, counts = write_apkg(name, cards, args.out)
            print("%s (%d Ko)" % (out, os.path.getsize(out) // 1024))
            for deck, count in counts.items():
                print("    %-48s %d cartes" % (deck, count))
    finally:
        reader.engine.quit()


if __name__ == "__main__":
    try:
        main()
    except BuildError as e:
        print("ERREUR " + str(e), file=sys.stderr)
        sys.exit(1)
