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

//! Invariance par renommage (ADR 2026-12-09-Feat-literal-readings-scored-not-lexed).
//!
//! Rejoue `letter_invariance.json` (partagé avec le moteur C#) : dans chaque modèle, X
//! devient chaque lettre de l'alphabet ; la première lecture doit rester la même à la
//! lettre près. Une règle qui dépend d'une lettre précise fait échouer ce test.

use mc_engine::{analyze, reg};
use serde_json::Value;

/// Lecture où la lettre `l` est remplacée par `§`, hors noms de commandes (`\frac`).
fn norm(latex: &str, l: char) -> String {
    let mut out = String::with_capacity(latex.len());
    let mut chars = latex.chars().peekable();
    while let Some(c) = chars.next() {
        if c == '\\' {
            out.push(c);
            while let Some(&n) = chars.peek() {
                if !n.is_ascii_alphabetic() {
                    break;
                }
                out.push(n);
                chars.next();
            }
            continue;
        }
        out.push(if c == l { '§' } else { c });
    }
    out
}

#[test]
fn first_reading_does_not_depend_on_the_letter() {
    let path = concat!(env!("CARGO_MANIFEST_DIR"), "/../../engine/tests/MathCursor.Engine.Tests/letter_invariance.json");
    let data: Value = serde_json::from_str(&std::fs::read_to_string(path).expect("letter_invariance.json")).expect("json");
    let mut fails: Vec<String> = Vec::new();
    for t in data["templates"].as_array().expect("templates") {
        let tpl = t["tpl"].as_str().unwrap();
        let physchem = t.get("physchem").and_then(|v| v.as_bool()).unwrap_or(false);
        let cu = reg().fr.with_physchem(physchem);
        let alphabet: String = match t["letters"].as_str().unwrap() {
            "upper" => ('A'..='Z').collect(),
            "lower" => ('a'..='z').collect(),
            _ => ('a'..='z').chain('A'..='Z').collect(),
        };
        // lettres déjà écrites dans le modèle : le renommage y créerait une collision
        let fixed: Vec<char> = tpl.chars().filter(|c| c.is_ascii_alphabetic() && *c != 'X').collect();
        let mut reference: Option<(char, String)> = None;
        for l in alphabet.chars().filter(|c| !fixed.contains(c)) {
            let src = tpl.replace('X', &l.to_string());
            let r = analyze(&src, Some(&cu));
            let top = r.ranked.first().map(|c| norm(&c.latex, l)).unwrap_or_else(|| "∅".into());
            match &reference {
                None => reference = Some((l, top)),
                Some((rl, rt)) if *rt != top => fails.push(format!(
                    "{tpl}{} : « {src} » → {top}  ≠  lettre {rl} → {rt}",
                    if physchem { " [physchem]" } else { "" }
                )),
                _ => {}
            }
        }
    }
    assert!(fails.is_empty(), "{} écart(s) :\n{}", fails.len(), fails.join("\n"));
}
