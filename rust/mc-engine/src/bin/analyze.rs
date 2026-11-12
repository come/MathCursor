//! Service moteur PERSISTANT piloté par l'extension VSCode (remplace le sidecar
//! WASM .NET). Le registre (vocab/cultures) est bâti une fois au démarrage, puis
//! chaque requête répond en ~µs. Protocole stdio (parité ner-helper) :
//!
//!   stdin  : <culture>\t<src>          |  QUIT
//!            (<culture> = fr | us, suffixe « +physchem » = mode physique-chimie : fr+physchem)
//!            COMPOSE\t<culture>\t<json>  (chaîne multiligne ; json = [{"steno":..,"index":N}])
//!            COMPOSE_SYSTEM\t<culture>\t<rest>  (système { ; rest = contenu après le `{`, lignes par `;`)
//!   stdout : READY  puis 1 ligne JSON par requête :
//!            {"decision":"auto|popup|erreur","ranked":[{"latex":..,"cost":..}],"hasNote":bool}
//!            (COMPOSE → {"latex":..,"starmath":..})
//!
//!   Verbes de zone (charge utile JSON, offsets en unités UTF-16) :
//!     TRIGGER\t<culture>\t{"text","caret","omath":[[s,e]],"scripts":"masque"}
//!         zone de Ctrl+Espace autour du caret (plus longue zone lisible)
//!     AUTO\t<culture>\t{"text","caret","zone":[s,e],"omath","scripts","exact":bool}
//!         lecture d'une zone NER (repli d'ancrage sur l'ouvrante non fermée ;
//!         "exact":true = la zone telle quelle)
//!     EXTEND\t<culture>\t{"text","start","end","omath"}   extension d'un cran à gauche
//!   Réponse TRIGGER/AUTO : {"start","end","decision","ranked","hasNote"} (start = -1
//!   si rien) ; EXTEND : {"start"} (-1 si rien).
//!
//! Un caractère inattendu (entrée libre) fait paniquer le lexer comme le C# lève
//! une exception : on le rattrape (catch_unwind) → "erreur", le process survit.

use mc_engine::starmath::render_starmath;
use mc_engine::{analyze, chain, reg, span};
use serde_json::json;
use std::io::{self, BufRead, Write};
use std::panic::{catch_unwind, AssertUnwindSafe};

fn main() {
    let _ = reg(); // bâtit le registre maintenant (warm-up déterministe)
    let stdin = io::stdin();
    let mut reader = stdin.lock(); // verrou unique (buffer conservé entre requêtes)
    let mut out = io::stdout();
    let _ = writeln!(out, "READY");
    let _ = out.flush();

    let mut line = String::new();
    loop {
        line.clear();
        match reader.read_line(&mut line) {
            Ok(0) => break, // EOF
            Ok(_) => {}
            Err(_) => break,
        }
        let trimmed = line.trim_end_matches(['\r', '\n']);
        if trimmed == "QUIT" {
            break;
        }
        // Verbe COMPOSE : chaîne multiligne → bloc aligné (latex + starmath).
        if let Some(rest) = trimmed.strip_prefix("COMPOSE\t") {
            let mut cit = rest.splitn(2, '\t');
            let culture = cit.next().unwrap_or("fr");
            let payload = cit.next().unwrap_or("[]");
            let cu = &culture_of(culture);
            // [{"steno":..,"index":N}, …] (le JSON échappe tabs/newlines → pas de
            // collision avec le split sur \t).
            let parsed: Vec<(String, usize)> = serde_json::from_str::<serde_json::Value>(payload)
                .ok()
                .and_then(|v| v.as_array().cloned())
                .map(|arr| {
                    arr.iter()
                        .map(|e| {
                            (
                                e.get("steno").and_then(|s| s.as_str()).unwrap_or("").to_string(),
                                e.get("index").and_then(|n| n.as_u64()).unwrap_or(0) as usize,
                            )
                        })
                        .collect()
                })
                .unwrap_or_default();
            let lines: Vec<chain::ChainLine> = parsed
                .iter()
                .map(|(s, i)| chain::ChainLine { steno: s, index: *i })
                .collect();
            let json_line = match catch_unwind(AssertUnwindSafe(|| chain::compose_chain(&lines, cu))) {
                Ok(r) => json!({ "latex": r.latex, "starmath": r.starmath }),
                Err(_) => json!({ "latex": "", "starmath": "" }),
            };
            let _ = writeln!(out, "{json_line}");
            let _ = out.flush();
            continue;
        }
        // Verbe COMPOSE_SYSTEM : système d'équations { … (rest = contenu après le `{`,
        // découpé par `;`) → bloc accolade gauche aligné (latex + starmath).
        if let Some(rest) = trimmed.strip_prefix("COMPOSE_SYSTEM\t") {
            let mut sit = rest.splitn(2, '\t');
            let culture = sit.next().unwrap_or("fr");
            let body = sit.next().unwrap_or("");
            let cu = &culture_of(culture);
            let json_line = match catch_unwind(AssertUnwindSafe(|| chain::compose_system(body, cu))) {
                Ok(r) => json!({ "latex": r.latex, "starmath": r.starmath }),
                Err(_) => json!({ "latex": "", "starmath": "" }),
            };
            let _ = writeln!(out, "{json_line}");
            let _ = out.flush();
            continue;
        }
        // Verbe PLOT : outil Courbe (fonctions + repère → figure SVG).
        if let Some(rest) = trimmed.strip_prefix("PLOT\t") {
            let mut pit = rest.splitn(2, '\t');
            let culture = pit.next().unwrap_or("fr");
            let payload = pit.next().unwrap_or("{}");
            let cu = &culture_of(culture);
            let json_line = catch_unwind(AssertUnwindSafe(|| plot_verb(payload, cu)))
                .unwrap_or_else(|_| json!({ "svg": "", "curves": [], "error": "tracé impossible" }));
            let _ = writeln!(out, "{json_line}");
            let _ = out.flush();
            continue;
        }
        // Verbes de zone (TRIGGER / AUTO / EXTEND) : charge utile JSON, offsets UTF-16.
        if let Some((verb, rest)) = ["TRIGGER", "AUTO", "EXTEND"]
            .iter()
            .find_map(|v| trimmed.strip_prefix(v).and_then(|r| r.strip_prefix('\t')).map(|r| (*v, r)))
        {
            let mut zit = rest.splitn(2, '\t');
            let culture = zit.next().unwrap_or("fr");
            let payload = zit.next().unwrap_or("{}");
            let cu = &culture_of(culture);
            let json_line = catch_unwind(AssertUnwindSafe(|| zone_verb(verb, payload, cu)))
                .unwrap_or_else(|_| json!({ "start": -1, "decision": "erreur", "ranked": [], "hasNote": false }));
            let _ = writeln!(out, "{json_line}");
            let _ = out.flush();
            continue;
        }
        let mut it = trimmed.splitn(2, '\t');
        let culture = it.next().unwrap_or("fr");
        let src = it.next().unwrap_or("");
        let cu = &culture_of(culture);

        let json_line = match catch_unwind(AssertUnwindSafe(|| analyze(src, Some(cu)))) {
            Ok(r) => result_json(&r, cu),
            Err(_) => json!({ "decision": "erreur", "ranked": [], "hasNote": false }),
        };
        let _ = writeln!(out, "{json_line}");
        let _ = out.flush();
    }
}

fn result_json(r: &mc_engine::AnalyzeResult, cu: &mc_engine::Culture) -> serde_json::Value {
    let ranked: Vec<_> = r
        .ranked
        .iter()
        .map(|c| json!({
            "latex": c.latex,
            "starmath": render_starmath(&c.node, cu),
            "cost": c.cost,
        }))
        .collect();
    json!({ "decision": r.decision, "ranked": ranked, "hasNote": r.has_note })
}

/// PLOT : {"functions":["x^2 - 1",…], "xmin","xmax","ymin","ymax" (nombre, ou texte tapé
/// comme « 2pi » ; absent ou illisible = automatique), "xscale","yscale" ("linear" | "pi" |
/// "log" | "step"), "xstep","ystep", "grid":bool}
/// → {"svg", "curves":[{"source","ok","latex" | "error","name","color"}], "window":{…}}.
fn plot_verb(payload: &str, cu: &mc_engine::Culture) -> serde_json::Value {
    use mc_engine::plot::{figure, parse_value, Scale, Spec};
    let v: serde_json::Value = serde_json::from_str(payload).unwrap_or(json!({}));
    let bound = |k: &str| match v.get(k) {
        Some(serde_json::Value::Number(n)) => n.as_f64(),
        Some(serde_json::Value::String(s)) => parse_value(s),
        _ => None,
    };
    let scale = |k: &str| Scale::parse(v.get(k).and_then(|s| s.as_str()).unwrap_or("linear"));
    let spec = Spec {
        functions: v
            .get("functions")
            .and_then(|f| f.as_array())
            .map(|a| a.iter().filter_map(|s| s.as_str().map(String::from)).collect())
            .unwrap_or_default(),
        x_min: bound("xmin"),
        x_max: bound("xmax"),
        y_min: bound("ymin"),
        y_max: bound("ymax"),
        x_scale: scale("xscale"),
        y_scale: scale("yscale"),
        x_step: bound("xstep"),
        y_step: bound("ystep"),
        grid: v.get("grid").and_then(|g| g.as_bool()).unwrap_or(true),
    };
    let fig = figure(&spec, cu);
    let curves: Vec<_> = fig
        .curves
        .iter()
        .map(|c| match &c.result {
            Ok(latex) => json!({ "source": c.source, "ok": true, "latex": latex, "name": c.name, "color": c.color }),
            Err(e) => json!({ "source": c.source, "ok": false, "error": e, "color": c.color }),
        })
        .collect();
    json!({
        "svg": fig.svg,
        "curves": curves,
        "window": { "xmin": fig.window.x_min, "xmax": fig.window.x_max, "ymin": fig.window.y_min, "ymax": fig.window.y_max },
    })
}

/// TRIGGER / AUTO / EXTEND (cf. en-tête). Champs absents ou mal formés → rien.
fn zone_verb(verb: &str, payload: &str, cu: &mc_engine::Culture) -> serde_json::Value {
    let v: serde_json::Value = serde_json::from_str(payload).unwrap_or(json!({}));
    let num = |k: &str| v.get(k).and_then(|n| n.as_u64()).unwrap_or(0) as usize;
    let pair = |p: &serde_json::Value| -> Option<(usize, usize)> {
        let a = p.as_array()?;
        Some((a.first()?.as_u64()? as usize, a.get(1)?.as_u64()? as usize))
    };
    let text: Vec<u16> = v.get("text").and_then(|t| t.as_str()).unwrap_or("").encode_utf16().collect();
    let omath: Vec<(usize, usize)> = v
        .get("omath")
        .and_then(|o| o.as_array())
        .map(|a| a.iter().filter_map(pair).collect())
        .unwrap_or_default();
    let mask = v.get("scripts").and_then(|m| m.as_str()).map(|m| m.as_bytes()).filter(|m| m.len() == text.len());
    let nothing = json!({ "start": -1, "decision": "erreur", "ranked": [], "hasNote": false });
    let zone = match verb {
        "EXTEND" => {
            return match span::extend(&text, num("start"), num("end").min(text.len()), &omath) {
                Some(s) => json!({ "start": s }),
                None => json!({ "start": -1 }),
            };
        }
        "TRIGGER" => span::trigger(&text, num("caret"), &omath, mask, cu),
        _ => match v.get("zone").and_then(pair) {
            Some(z) if v.get("exact").and_then(|b| b.as_bool()) == Some(true) => span::exact(&text, z, mask, cu),
            Some(z) => span::auto(&text, num("caret"), z, &omath, mask, cu),
            None => None,
        },
    };
    match zone {
        Some(z) => {
            let mut j = result_json(&z.result, cu);
            j["start"] = json!(z.start);
            j["end"] = json!(z.end);
            j
        }
        None => nothing,
    }
}

/// Culture du protocole : « fr », « us », suffixe « +physchem » pour le mode physique-chimie
/// (ADR 2026-10-16-Feat-chemistry-mode), « +nounits » pour désactiver les unités
/// (ADR 2026-11-02-Feat-units-toggle). Réglages utilisateur par-dessus la culture, comme
/// `EngineCulture.WithOverrides` : « +sep=; » / « +sep=, » (séparateur d'intervalle) et
/// « +mat=pmatrix » / « +mat=bmatrix » (matrices). Suffixes dans n'importe quel ordre ;
/// base ou suffixe inconnu → ignoré (base inconnue → fr).
fn culture_of(token: &str) -> mc_engine::Culture {
    let mut parts = token.split('+');
    let base = parts.next().unwrap_or("fr");
    let mut cu = if base == "us" { reg().us.clone() } else { reg().fr.clone() };
    for flag in parts {
        match flag {
            "physchem" => cu.physchem = true,
            "nounits" => cu.units = false,
            "sep=;" | "sep=," => cu.interval_sep = flag[4..].to_string(),
            "mat=pmatrix" | "mat=bmatrix" => cu.matrix_env = flag[4..].to_string(),
            _ => {}
        }
    }
    cu
}
