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

"""Comparaison souple des réponses tapées contenant des formules.

Pur Python, sans dépendance Anki (testé par tests/test_compare.py).

La comparaison porte sur le LaTeX NORMALISÉ, pas sur le sens mathématique :
deux écritures différentes d'un même résultat (`-\\frac{1}{x^2}` et
`\\frac{-1}{x^2}`) restent différentes. Cf. ADR 2026-11-13-Feat-anki-addon-host.
"""

import html
import re

# \( … \) et \[ … \] : les délimiteurs MathJax d'Anki.
_FORMULA = re.compile(r"\\\((.*?)\\\)|\\\[(.*?)\\\]", re.S)
_TAG = re.compile(r"<[^>]*>")
# Commandes d'espacement et de taille, sans effet sur le contenu.
_SPACING = re.compile(r"\\(?:[,;:! ]|quad\b|qquad\b|displaystyle\b|left\b|right\b)")
_FRAC = re.compile(r"\\[dt]frac\b")
# Accolades autour d'un seul caractère après ^ ou _ : x^{2} == x^2.
_SINGLE = re.compile(r"([\^_])\{([A-Za-z0-9])\}")


def plain(text):
    """Texte d'un champ sans balises ni entités HTML."""
    return html.unescape(_TAG.sub("", text or "")).replace("\xa0", " ")


def formulas(text):
    """LaTeX des formules `\\(…\\)` / `\\[…\\]` d'un champ, dans l'ordre."""
    return [a or b for a, b in _FORMULA.findall(plain(text))]


def has_formula(text):
    return bool(_FORMULA.search(plain(text)))


def normalize(latex):
    """Forme de comparaison d'un LaTeX : espaces, espacements, \\left/\\right
    et variantes de \\frac retirés."""
    s = _FRAC.sub(r"\\frac", latex or "")
    s = _SPACING.sub("", s)
    s = re.sub(r"\s+", "", s)
    return _SINGLE.sub(r"\1\2", s)


def key(text):
    """Clé de comparaison d'un champ ou d'une réponse : ses formules normalisées.
    Le texte autour des formules est ignoré. None si le texte n'a pas de formule."""
    found = formulas(text)
    if not found:
        return None
    return "\u2063".join(normalize(f) for f in found)


def same(expected, provided):
    """True si la réponse tapée correspond au champ attendu (formules normalisées)."""
    k = key(expected)
    return k is not None and k == key(provided)
