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

//! Mise en forme Indice/Exposant de l'hôte → marqueurs moteur. Port de
//! `adapter-vsto/.../Host/Detection/ScriptMarkup.cs` (ADR
//! 2026-10-14-Feat-word-subscript-superscript-format).
//!
//! Masque : un octet par unité UTF-16 du texte, `_` indice, `^` exposant, tout
//! autre octet = normal. Les marqueurs n'existent que dans le texte envoyé au
//! moteur, jamais dans les positions de l'hôte.

use crate::lexer::{SUB_CLOSE, SUB_OPEN, SUP_CLOSE, SUP_OPEN};

// Suffixes d'ordinal que l'autocorrection met en exposant (2ᵉ, 1ᵉʳ, 2ⁿᵈ) : du
// texte, pas un exposant mathématique.
const ORDINALS: &[&str] = &[
    "e", "er", "re", "ère", "ème", "eme", "es", "ers", "res", "èmes", "nd", "nde", "nds", "ndes",
    "d", "de", "st", "rd", "th",
];

fn ch(u: u16) -> Option<char> {
    char::from_u32(u as u32)
}

fn without_ordinals(text: &[u16], mask: &[u8]) -> Vec<u8> {
    let mut out = mask.to_vec();
    let mut i = 0;
    while i < text.len() {
        if mask[i] != b'^' || (i > 0 && mask[i - 1] == b'^') {
            i += 1;
            continue;
        }
        let mut end = i;
        while end < text.len() && mask[end] == b'^' {
            end += 1;
        }
        let after_digit = i > 0 && ch(text[i - 1]).is_some_and(|c| c.is_ascii_digit());
        let word_end = end == text.len() || !ch(text[end]).is_some_and(|c| c.is_alphabetic());
        let run = String::from_utf16_lossy(&text[i..end]).to_lowercase();
        if after_digit && word_end && ORDINALS.contains(&run.as_str()) {
            out[i..end].fill(b'.');
        }
        i = end;
    }
    out
}

/// Entoure chaque run indice/exposant de ses marqueurs. Masque de longueur
/// différente du texte → texte inchangé (repli sûr).
pub fn apply(text: &[u16], mask: &[u8]) -> String {
    if text.is_empty() || mask.len() != text.len() {
        return String::from_utf16_lossy(text);
    }
    let mask = without_ordinals(text, mask);
    let mut out: Vec<u16> = Vec::with_capacity(text.len() + 8);
    let close = |out: &mut Vec<u16>, k: u8| match k {
        b'_' => out.push(SUB_CLOSE as u16),
        b'^' => out.push(SUP_CLOSE as u16),
        _ => {}
    };
    let kind = |b: u8| if b == b'_' || b == b'^' { b } else { b'.' };
    let mut current = b'.';
    for (i, &u) in text.iter().enumerate() {
        let k = kind(mask[i]);
        if k != current {
            close(&mut out, current);
            match k {
                b'_' => out.push(SUB_OPEN as u16),
                b'^' => out.push(SUP_OPEN as u16),
                _ => {}
            }
            current = k;
        }
        out.push(u);
    }
    close(&mut out, current);
    String::from_utf16_lossy(&out)
}

#[cfg(test)]
mod tests {
    use super::*;

    // Mêmes cas que ScriptMarkupTests.cs, marqueurs rendus lisibles.
    fn show(text: &str, mask: &str) -> String {
        let t: Vec<u16> = text.encode_utf16().collect();
        apply(&t, mask.as_bytes())
            .replace(SUB_OPEN, "[_")
            .replace(SUB_CLOSE, "_]")
            .replace(SUP_OPEN, "[^")
            .replace(SUP_CLOSE, "^]")
    }

    #[test]
    fn wraps_runs() {
        assert_eq!(show("F2+1=x2 =1", ".___..^..."), "F[_2+1_]=x[^2^] =1");
        assert_eq!(show("x12", "._^"), "x[_1_][^2^]");
        assert_eq!(show("fn+1", ".___"), "f[_n+1_]");
    }

    #[test]
    fn mismatched_mask_is_ignored() {
        assert_eq!(show("x2", "."), "x2");
        assert_eq!(show("", ""), "");
    }

    #[test]
    fn ordinals_stay_text() {
        assert_eq!(show("2e", ".^"), "2e");
        assert_eq!(show("1er rang", ".^^....."), "1er rang");
        assert_eq!(show("x2", ".^"), "x[^2^]");
        // suffixe suivi d'une lettre : vrai exposant
        assert_eq!(show("2ex", ".^."), "2[^e^]x");
    }
}
