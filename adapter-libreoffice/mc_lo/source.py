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
"""Source d'une formule, portée par l'objet lui-même (pur).

Chaque formule insérée garde ce que l'utilisateur a tapé, dans deux propriétés
de l'objet Writer, qui voyagent avec lui (copier-coller, enregistrement .odt) :

  - Description : les lignes tapées, une par ligne. C'est aussi le texte de
    remplacement lu par les lecteurs d'écran : la saisie est lisible telle quelle.
  - Titre : `mc:<genre>:<i,j,…>`, le genre du bloc et le candidat choisi pour
    chaque ligne.

Genres : `eq` (équation), `chain` (chaîne alignée), `system` (système).
Limite : l'export .docx convertit la formule et perd ces propriétés (POC du
2026-11-11) ; la formule reste, sans retour à la saisie.
ADR 2026-11-11-Feat-libreoffice-source-edit.
"""

PREFIX = "mc:"
KINDS = ("eq", "chain", "system")


def encode(kind, lines):
    """`lines` : liste de (sténo, index du candidat). Renvoie (titre, description)."""
    title = "%s%s:%s" % (PREFIX, kind, ",".join(str(int(i)) for _s, i in lines))
    return title, "\n".join(s for s, _i in lines) if kind != "system" else lines[0][0]


def decode(title, description):
    """(genre, lignes) ou None si l'objet n'est pas une formule MathCursor."""
    if not title or not title.startswith(PREFIX):
        return None
    parts = title.split(":")
    if len(parts) != 3 or parts[1] not in KINDS:
        return None
    kind = parts[1]
    try:
        indices = [int(x) for x in parts[2].split(",")] if parts[2] else []
    except ValueError:
        return None
    description = description or ""
    stenos = [description] if kind == "system" else description.split("\n")
    if not description or len(stenos) != len(indices):
        return None
    return kind, list(zip(stenos, indices))


def text_of(kind, lines):
    """Texte rendu au document par « revenir à la saisie » : une liste de
    paragraphes (un système est UN paragraphe, ses sauts de ligne compris)."""
    return [s for s, _i in lines]
