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
"""Aperçu de fusion dans la popup (pur) : une ligne de chaîne qui va rejoindre
le bloc du dessus est montrée DANS ce bloc — la ligne du dessus grisée, « ⋯ »
s'il y en a d'autres avant, puis le candidat. Même idée que l'aperçu Word (ADR
2026-06-10-Feat-multiline-chain-eqarr-architecture, A5).
"""

_BEGIN = "\\begin{aligned}\n"
_END = "\n\\end{aligned}"
_ROW = " \\\\\n"
GRAY = "#999999"


def _gray(cell):
    if not cell.strip():
        return cell
    # {} : garde l'espacement d'une relation en tête de cellule (« =7 »).
    return "{\\color{%s} {}%s}" % (GRAY, cell)


def chain_preview(block_latex, has_more):
    """`block_latex` : bloc aligné de DEUX lignes [ligne du dessus, candidat], tel
    que le compose le moteur. Renvoie le LaTeX d'aperçu, ou None si la forme
    n'est pas celle attendue (l'appelant garde alors le candidat seul)."""
    if not block_latex.startswith(_BEGIN) or not block_latex.endswith(_END):
        return None
    rows = block_latex[len(_BEGIN):-len(_END)].split(_ROW)
    if len(rows) != 2:
        return None
    cols = max(r.count("&") for r in rows)
    out = []
    if has_more:
        out.append("&" * cols + "{\\color{%s} \\cdots}" % GRAY)
    out.append("&".join(_gray(c) for c in rows[0].split("&")))
    out.append(rows[1])
    return _BEGIN + _ROW.join(out) + _END
