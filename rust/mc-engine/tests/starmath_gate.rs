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

//! Gate StarMath (ADR 2026-11-10-Test-starmath-gate-libreoffice-socle).
//!
//! Rejoue `fixtures.json` et rend CHAQUE candidat en StarMath (ce que LibreOffice
//! insère). Deux verrous :
//!   1. invariants : la sortie est du StarMath, pas du LaTeX ni un symbole interne ;
//!   2. instantané : `tests/starmath.snap.json`. Toute différence casse le test.
//!
//! Régénérer après un changement VOULU, puis relire `git diff` :
//!   PowerShell : $env:UPDATE_STARMATH_SNAP=1; cargo test -p mc-engine --test starmath_gate
//!   sh         : UPDATE_STARMATH_SNAP=1 cargo test -p mc-engine --test starmath_gate

use mc_engine::starmath::render_starmath;
use mc_engine::{analyze, reg};
use serde_json::{Map, Value};
use std::panic::{catch_unwind, AssertUnwindSafe};

const FIXTURES: &str = concat!(
    env!("CARGO_MANIFEST_DIR"),
    "/../../engine/tests/MathCursor.Engine.Tests/fixtures.json"
);
const SNAPSHOT: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/starmath.snap.json");

/// Retire les littéraux "…" (texte libre StarMath : tout y est permis).
fn strip_quoted(s: &str) -> String {
    let mut out = String::new();
    let mut inside = false;
    for c in s.chars() {
        if c == '"' {
            inside = !inside;
            out.push(' ');
        } else if !inside {
            out.push(c);
        }
    }
    out
}

/// Renvoie la liste des invariants violés par une sortie StarMath (vide = saine).
fn violations(starmath: &str) -> Vec<&'static str> {
    let s = strip_quoted(starmath);
    let mut v = Vec::new();
    if s.contains('\\') {
        v.push("LaTeX brut (\\)");
    }
    if s.contains('·') {
        v.push("symbole interne (·)");
    }
    let mut depth: i32 = 0;
    let mut negative = false;
    for c in s.chars() {
        match c {
            '{' => depth += 1,
            '}' => {
                depth -= 1;
                if depth < 0 {
                    negative = true;
                }
            }
            _ => {}
        }
    }
    if depth != 0 || negative {
        v.push("accolades déséquilibrées");
    }
    let words: Vec<&str> = s.split_whitespace().collect();
    let lefts = words.iter().filter(|w| **w == "left" || w.ends_with("{left")).count();
    let rights = words.iter().filter(|w| **w == "right").count();
    if lefts != rights {
        v.push("left/right non appariés");
    }
    v
}

/// Clé d'instantané : entrée + culture + modes (une même sténo peut exister sous
/// plusieurs cultures).
fn key_of(f: &Value) -> String {
    let mut k = format!(
        "{} [{}",
        f["in"].as_str().unwrap(),
        f.get("culture").and_then(|v| v.as_str()).unwrap_or("fr")
    );
    if f.get("physchem").and_then(|v| v.as_bool()).unwrap_or(false) {
        k.push_str("+physchem");
    }
    if !f.get("units").and_then(|v| v.as_bool()).unwrap_or(true) {
        k.push_str("+nounits");
    }
    k.push(']');
    k
}

#[test]
fn starmath_gate() {
    let text = std::fs::read_to_string(FIXTURES).expect("lecture fixtures.json");
    let fixtures: Vec<Value> = serde_json::from_str(&text).expect("parse fixtures.json");

    let mut got: Map<String, Value> = Map::new();
    let mut broken: Vec<String> = Vec::new();

    for f in &fixtures {
        let input = f["in"].as_str().unwrap();
        let base = if f.get("culture").and_then(|v| v.as_str()) == Some("us") {
            &reg().us
        } else {
            &reg().fr
        };
        let physchem = f.get("physchem").and_then(|v| v.as_bool()).unwrap_or(false);
        let units = f.get("units").and_then(|v| v.as_bool()).unwrap_or(true);
        let cu = &base.with_physchem(physchem).with_units(units);
        let key = key_of(f);

        let rendered = catch_unwind(AssertUnwindSafe(|| {
            analyze(input, Some(cu))
                .ranked
                .iter()
                .map(|c| (c.latex.clone(), render_starmath(&c.node, cu)))
                .collect::<Vec<(String, String)>>()
        }));
        let cands = match rendered {
            Ok(c) => c,
            Err(_) => {
                broken.push(format!("  {key}\n     PANIQUE au rendu StarMath"));
                vec![(String::new(), "<panic>".to_string())]
            }
        };
        for (latex, c) in &cands {
            let mut v = violations(c);
            // Mêmes parenthèses visibles que le LaTeX (une matrice pmatrix en porte une
            // paire côté StarMath) : l'ancien rendu en perdait, `(x+1)2` → « x+1² ».
            let want = latex.matches('(').count() + latex.matches("\\begin{pmatrix}").count();
            if c.matches('(').count() != want {
                v.push("parenthèses ≠ LaTeX");
            }
            if !v.is_empty() {
                broken.push(format!("  {key}\n     {latex}\n     {c}\n     -> {}", v.join(", ")));
            }
        }
        got.insert(key, Value::Array(cands.into_iter().map(|(_, c)| Value::String(c)).collect()));
    }

    let got_text = serde_json::to_string_pretty(&Value::Object(got.clone())).unwrap() + "\n";

    if std::env::var("UPDATE_STARMATH_SNAP").is_ok() {
        std::fs::write(SNAPSHOT, &got_text).expect("écriture starmath.snap.json");
        eprintln!("instantané StarMath régénéré : {} entrées", got.len());
    }

    let mut report = String::new();
    if !broken.is_empty() {
        report.push_str(&format!("{} sortie(s) StarMath invalide(s) :\n", broken.len()));
        for b in broken.iter().take(40) {
            report.push_str(b);
            report.push('\n');
        }
    }

    let snap_text = std::fs::read_to_string(SNAPSHOT).unwrap_or_default();
    let snap: Map<String, Value> = serde_json::from_str(&snap_text).unwrap_or_default();
    let mut diffs: Vec<String> = Vec::new();
    for (k, v) in &got {
        match snap.get(k) {
            Some(old) if old == v => {}
            Some(old) => diffs.push(format!("  {k}\n     instantané {old}\n     obtenu     {v}")),
            None => diffs.push(format!("  {k}\n     absent de l'instantané, obtenu {v}")),
        }
    }
    for k in snap.keys() {
        if !got.contains_key(k) {
            diffs.push(format!("  {k}\n     dans l'instantané mais plus dans fixtures.json"));
        }
    }
    if !diffs.is_empty() {
        report.push_str(&format!(
            "{} écart(s) avec tests/starmath.snap.json (UPDATE_STARMATH_SNAP=1 pour régénérer, puis relire git diff) :\n",
            diffs.len()
        ));
        for d in diffs.iter().take(40) {
            report.push_str(d);
            report.push('\n');
        }
    }

    assert!(report.is_empty(), "\n{report}");
}
