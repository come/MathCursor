// MathCursor: capturing mathematical intent from linear keyboard input.
// Copyright (C) 2026  Côme de Percin
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

//! AST → StarMath (format formule natif de LibreOffice Math).
//!
//! Pas de rendu propre : le StarMath est la TRADUCTION du LaTeX du moteur
//! (`render` puis `latex2sm`), comme l'OMML de Word (ADR
//! 2026-11-10-Refactor-starmath-from-latex). L'ancien rendu écrit à la main depuis
//! l'AST dérivait du LaTeX (parenthèses perdues : `(x+1)2` → « x+1² »).
//! Gardé par `tests/starmath_gate.rs`.

use crate::culture::Culture;
use crate::node::Node;

/// AST → StarMath (entrée publique).
pub fn render_starmath(node: &Node, cu: &Culture) -> String {
    crate::latex2sm::latex_to_starmath(&crate::render::render(node, cu))
}

#[cfg(test)]
mod tests {
    use crate::{analyze, reg};

    fn sm_of(src: &str) -> String {
        let cu = &reg().fr;
        let r = analyze(src, Some(cu));
        super::render_starmath(&r.ranked[0].node, cu)
    }

    #[test]
    fn visible_parens_survive() {
        // régressions de l'ancien rendu AST : parenthèses perdues.
        assert_eq!(sm_of("f(x+1)"), "f ( x + 1 )");
        assert_eq!(sm_of("(x+1)2"), "{( x + 1 )}^{2}");
        assert_eq!(sm_of("-(x+1)"), "- ( x + 1 )");
        assert_eq!(sm_of("2x"), "2 x");
    }
}
