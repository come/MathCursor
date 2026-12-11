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

//! Export C du moteur pour les hôtes natifs (méthode de saisie macOS, ADR
//! 2026-12-11-Feat-macos-input-method-host) : le protocole ligne de
//! `mc_engine::service`, chaînes C terminées par NUL.
//!
//!   char *r = mc_handle_line("TRIGGER\tfr\t{...}");   // réponse JSON (une ligne)
//!   mc_free_string(r);
//!
//! Un panic du moteur est rattrapé : la réponse vaut alors
//! `{"decision":"erreur",...}` (comme le binaire `analyze`).

use std::ffi::{c_char, CStr, CString};
use std::panic::{catch_unwind, AssertUnwindSafe};

const ERROR: &str = r#"{"start":-1,"decision":"erreur","ranked":[],"hasNote":false}"#;

/// # Safety
/// `request` doit être une chaîne C UTF-8 valide terminée par NUL (ou nul).
#[no_mangle]
pub unsafe extern "C" fn mc_handle_line(request: *const c_char) -> *mut c_char {
    let line = if request.is_null() {
        String::new()
    } else {
        CStr::from_ptr(request).to_string_lossy().into_owned()
    };
    let response = catch_unwind(AssertUnwindSafe(|| {
        let req = line.trim_end_matches(['\r', '\n']);
        host_verb(req).unwrap_or_else(|| mc_engine::service::handle_line(req))
    }))
    .unwrap_or_else(|_| ERROR.to_string());
    CString::new(response.replace('\0', ""))
        .unwrap_or_default()
        .into_raw()
}

/// Verbes propres aux hôtes natifs (hors protocole partagé) : les détecteurs de
/// bloc de `mc_engine::chain`, que l'add-in Word Windows a en C#
/// (`RelationLineDetector`) et l'hôte LibreOffice en Python.
///   RELLINE\t<ligne>   → {"typed","latex","connector","rest"} | null
///   BRACE\t<texte>     → {"pos": index UTF-16 du `{` non fermé, -1 sinon}
fn host_verb(req: &str) -> Option<String> {
    let (verb, arg) = req.split_once('\t')?;
    match verb {
        "RELLINE" => Some(match mc_engine::chain::detect_relation_line(arg) {
            Some(m) => serde_json::json!({
                "typed": m.typed, "latex": m.marker_latex,
                "connector": m.is_connector, "rest": m.rest,
            })
            .to_string(),
            None => "null".to_string(),
        }),
        // Bloc chaîne à partir du LaTeX CHOISI par ligne (comme ChainComposer.cs de
        // l'add-in Windows, pas de ré-analyse) : json = [{"steno","latex"}], latex
        // sans le marqueur pour les lignes marquées. → {"latex": "\begin{aligned}…"}
        "ALIGN" => {
            let rows: Vec<serde_json::Value> = serde_json::from_str(arg).ok()?;
            Some(serde_json::json!({ "latex": align_chain(&rows) }).to_string())
        }
        "BRACE" => {
            let pos = mc_engine::chain::find_unclosed_brace(arg)
                .map(|b| arg[..b].encode_utf16().count() as i64)
                .unwrap_or(-1);
            Some(serde_json::json!({ "pos": pos }).to_string())
        }
        _ => None,
    }
}

/// Lignes d'une chaîne → `aligned`. Colonnes comme l'eqArr de ChainComposer.cs :
/// sans connecteur `[lhs & signe+rhs]` ; dès qu'une ligne porte ⟺/⟹,
/// `[pad & conn & lhs & signe+rhs]` (colonne vide en tête : parité droite/gauche).
fn align_chain(rows: &[serde_json::Value]) -> String {
    use mc_engine::chain::{detect_relation_line, split_top_level_latex};
    let cells: Vec<(String, String, String)> = rows
        .iter()
        .map(|r| {
            let steno = r["steno"].as_str().unwrap_or("");
            let latex = r["latex"].as_str().unwrap_or("").to_string();
            match detect_relation_line(steno) {
                None => {
                    let (l, rr) = split_top_level_latex(&latex);
                    (String::new(), l, rr.unwrap_or_default())
                }
                Some(m) if !m.is_connector => (String::new(), String::new(), format!("{}{}", m.marker_latex, latex)),
                Some(m) => {
                    let (l, rr) = split_top_level_latex(&latex);
                    (m.marker_latex.trim_end().to_string(), l, rr.unwrap_or_default())
                }
            }
        })
        .collect();
    let any_conn = cells.iter().any(|c| !c.0.is_empty());
    let lines: Vec<String> = cells
        .iter()
        .map(|(c, l, r)| if any_conn { format!(" & {c} & {l} &{r}") } else { format!("{l} &{r}") })
        .collect();
    format!("\\begin{{aligned}}\n{}\n\\end{{aligned}}", lines.join(" \\\\\n"))
}

/// # Safety
/// `s` doit venir de `mc_handle_line` (ou être nul), et n'être libéré qu'une fois.
#[no_mangle]
pub unsafe extern "C" fn mc_free_string(s: *mut c_char) {
    if !s.is_null() {
        drop(CString::from_raw(s));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn relation_line() {
        let r: serde_json::Value = serde_json::from_str(&call("RELLINE\t = 2x+1")).unwrap();
        assert_eq!(r["typed"], "=");
        assert_eq!(r["rest"], "2x+1");
        let r: serde_json::Value = serde_json::from_str(&call("RELLINE\t<=> x=3")).unwrap();
        assert_eq!(r["connector"], true);
        assert_eq!(call("RELLINE\tf(x)"), "null");
        let r: serde_json::Value = serde_json::from_str(&call(
            "ALIGN\t[{\"steno\":\"f(x)=2x+2\",\"latex\":\"f(x)=2x+2\"},{\"steno\":\"= 2(x+1)\",\"latex\":\"2(x+1)\"}]",
        ))
        .unwrap();
        assert_eq!(r["latex"], "\\begin{aligned}\nf(x) &=2x+2 \\\\\n &=2(x+1)\n\\end{aligned}");
        let r: serde_json::Value = serde_json::from_str(&call(
            "ALIGN\t[{\"steno\":\"x+1=3\",\"latex\":\"x+1=3\"},{\"steno\":\"<=> x=2\",\"latex\":\"x=2\"}]",
        ))
        .unwrap();
        assert!(r["latex"].as_str().unwrap().contains(" & \\Leftrightarrow & x &=2"));
        let r: serde_json::Value = serde_json::from_str(&call("BRACE\tf(x) = {x;1")).unwrap();
        assert_eq!(r["pos"], 7);
    }

    fn call(req: &str) -> String {
        let c = CString::new(req).unwrap();
        unsafe {
            let r = mc_handle_line(c.as_ptr());
            let s = CStr::from_ptr(r).to_string_lossy().into_owned();
            mc_free_string(r);
            s
        }
    }

    #[test]
    fn analyze_through_ffi() {
        let v: serde_json::Value = serde_json::from_str(&call("fr\t1/x +1")).unwrap();
        assert_eq!(v["ranked"][0]["latex"], "\\frac{1}{x}+1");
    }

    #[test]
    fn trigger_through_ffi() {
        let v: serde_json::Value =
            serde_json::from_str(&call(r#"TRIGGER	fr	{"text":"Soit 1/x +1","caret":11,"omath":[]}"#)).unwrap();
        assert_eq!(v["start"], 5);
        assert_eq!(v["end"], 11);
    }

    #[test]
    fn null_request_is_an_error_not_a_crash() {
        let r = unsafe { mc_handle_line(std::ptr::null()) };
        assert!(!r.is_null());
        unsafe { mc_free_string(r) };
    }
}
