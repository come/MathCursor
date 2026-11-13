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

//! Outil Courbe : saisie MathCursor → fonction numérique → polylignes → SVG.
//!
//! Port de `engine/src/MathCursor.Engine/Plot/` (`FunctionCompiler.cs`,
//! `Sampler.cs`, `Axis.cs`) pour les hôtes non-Word, plus un rendu SVG (côté
//! Word, le rendu est fait en WPF par l'adapter). PUR. Une expression non prise
//! en charge échoue avec une raison, jamais une courbe fausse.
//! ADR 2026-10-31-Feat-insert-curves, 2026-11-09-Feat-curve-axis-scales,
//! 2026-11-12-Feat-libreoffice-curves.

use crate::culture::Culture;
use crate::engine::try_analyze;
use crate::node::{NType, Node};
use crate::reg;
use crate::render::render;
use std::collections::BTreeSet;
use std::f64::consts::{E, PI};
use std::panic::{catch_unwind, AssertUnwindSafe};

type F = Box<dyn Fn(f64) -> f64>;

/// Fonction numérique d'une variable. `eval` renvoie NaN hors du domaine.
pub struct Compiled {
    f: F,
    pub variable: String,
    /// LaTeX de l'expression tracée (membre droit d'un « f(x) = … »).
    pub latex: String,
    /// Nom de la fonction si la saisie la nomme (« f » dans f(x) = …).
    pub name: Option<String>,
}

impl Compiled {
    pub fn eval(&self, x: f64) -> f64 {
        let y = (self.f)(x);
        if y.is_infinite() {
            f64::NAN
        } else {
            y
        }
    }
}

// ── compilation : arbre de la forêt → fonction ───────────────────────────────

fn canon(sym: Option<&str>) -> Option<String> {
    let mut s = sym?.to_string();
    for _ in 0..8 {
        match reg().sameas.get(&s) {
            Some(next) => s = next.clone(),
            None => break,
        }
    }
    Some(s)
}

fn unary(sym: &str) -> Option<fn(f64) -> f64> {
    Some(match sym {
        "neg" => |v| -v,
        "pos" => |v| v,
        "sin" => f64::sin,
        "cos" => f64::cos,
        "tan" => f64::tan,
        "arcsin" => f64::asin,
        "arccos" => f64::acos,
        "arctan" => f64::atan,
        "sinh" => f64::sinh,
        "cosh" => f64::cosh,
        "tanh" => f64::tanh,
        "ln" => |v| if v > 0.0 { v.ln() } else { f64::NAN },
        "log" => |v| if v > 0.0 { v.log10() } else { f64::NAN },
        "exp" => f64::exp,
        "sqrt" => |v| if v >= 0.0 { v.sqrt() } else { f64::NAN },
        "abs" => f64::abs,
        "floor" => f64::floor,
        "ceil" => f64::ceil,
        _ => return None,
    })
}

fn sym(n: &Node) -> &str {
    n.sym.as_deref().unwrap_or("")
}
fn parts(n: &Node) -> &[Node] {
    n.parts.as_deref().unwrap_or(&[])
}
fn is_letter(s: &str) -> bool {
    let mut it = s.chars();
    matches!((it.next(), it.next()), (Some(c), None) if c.is_alphabetic()) && s != "e"
}
fn is_word(s: &str) -> bool {
    !s.is_empty() && s.chars().all(|c| c.is_ascii_alphabetic())
}
fn atom(s: &str) -> Node {
    Node { ntype: NType::Atom, sym: Some(s.to_string()), ..Default::default() }
}

/// « f(x) = … », « y = … » → membre droit. Les autres relations échouent.
fn strip_lhs(root: &Node) -> Result<(&Node, Option<String>, Option<String>), String> {
    let mut n = root;
    while n.ntype == NType::Paren && !parts(n).is_empty() {
        n = &parts(n)[0];
    }
    if n.ntype != NType::Infix || canon(n.sym.as_deref()).as_deref() != Some("=") {
        return Ok((n, None, None));
    }
    let ps = parts(n);
    if ps.len() != 2 {
        return Err("chaîne d'égalités".into());
    }
    let (lhs, rhs) = (&ps[0], &ps[1]);
    if lhs.ntype == NType::Atom && sym(lhs) == "y" {
        return Ok((rhs, None, None));
    }
    if lhs.ntype == NType::Infix && sym(lhs) == "·apply" && parts(lhs).len() == 2 && parts(lhs)[0].ntype == NType::Atom {
        let mut arg = &parts(lhs)[1];
        while arg.ntype == NType::Paren && !parts(arg).is_empty() {
            arg = &parts(arg)[0];
        }
        if arg.ntype == NType::Atom && is_letter(sym(arg)) {
            return Ok((rhs, Some(sym(&parts(lhs)[0]).to_string()), Some(sym(arg).to_string())));
        }
    }
    Err("équation, pas une fonction".into())
}

fn collect_letters(n: &Node, acc: &mut BTreeSet<String>) {
    if n.ntype == NType::Atom {
        // « xe » (xe^x) : un atome de plusieurs lettres est un produit de lettres
        if is_word(sym(n)) {
            for c in sym(n).chars().filter(|c| *c != 'e') {
                acc.insert(c.to_string());
            }
        }
        return;
    }
    // tête d'application (g dans g(x)) : pas une variable, `product` tranchera
    if n.ntype == NType::Infix && sym(n) == "·apply" && parts(n).len() == 2 && parts(n)[0].ntype == NType::Atom {
        collect_letters(&parts(n)[1], acc);
        return;
    }
    for c in n.effective_parts() {
        collect_letters(c, acc);
    }
}

fn compile(n: &Node, v: &str) -> Result<F, String> {
    match n.ntype {
        NType::Atom => compile_atom(n, v),
        NType::Paren if !parts(n).is_empty() => compile(&parts(n)[0], v),
        NType::Prefix => {
            let op = canon(n.sym.as_deref())
                .and_then(|s| unary(&s))
                .ok_or_else(|| format!("fonction non prise en charge : {}", sym(n)))?;
            let a = compile(parts(n).first().ok_or("expression incomplète")?, v)?;
            Ok(Box::new(move |x| op(a(x))))
        }
        NType::Postfix => {
            let a = compile(parts(n).first().ok_or("expression incomplète")?, v)?;
            if canon(n.sym.as_deref()).as_deref() == Some("%") {
                return Ok(Box::new(move |x| a(x) / 100.0));
            }
            Err(format!("opération non prise en charge : {}", sym(n)))
        }
        NType::Nary => {
            if canon(n.sym.as_deref()).as_deref() == Some("root") && parts(n).len() == 2 {
                let k = compile(&parts(n)[0], v)?;
                let a = compile(&parts(n)[1], v)?;
                return Ok(Box::new(move |x| root(a(x), k(x))));
            }
            Err(format!("non traçable : {}", sym(n)))
        }
        NType::Infix => compile_infix(n, v),
        _ => Err(format!("non traçable : {}", n.ntype.name())),
    }
}

fn compile_infix(n: &Node, v: &str) -> Result<F, String> {
    let ps = parts(n);
    if ps.is_empty() {
        return Err("expression incomplète".into());
    }
    let s = canon(n.sym.as_deref()).unwrap_or_default();
    if s == "·apply" {
        return product(ps, v);
    }
    // « xe^x » : l'exposant ne coiffe que la dernière lettre (rendu xe^{x} = x·eˣ)
    if s == "^" && ps.len() >= 2 && ps[0].ntype == NType::Atom && !ps[0].grouped && is_word(sym(&ps[0])) && sym(&ps[0]).len() > 1 {
        let w = sym(&ps[0]);
        let rest = compile_atom(&atom(&w[..w.len() - 1]), v)?;
        let last = compile_atom(&atom(&w[w.len() - 1..]), v)?;
        let ex = compile(&ps[1], v)?;
        return Ok(Box::new(move |x| rest(x) * pow(last(x), ex(x))));
    }
    match s.as_str() {
        "+" | "-" => chain(n, v, &["+", "-"]),
        "*" | "." | "·div" => chain(n, v, &["*", ".", "·div"]),
        "/" => {
            let fs: Vec<F> = ps.iter().map(|p| compile(p, v)).collect::<Result<_, _>>()?;
            Ok(Box::new(move |x| fs[1..].iter().fold(fs[0](x), |acc, f| acc / f(x))))
        }
        "^" | "·sci" => {
            if ps.len() < 2 {
                return Err("expression incomplète".into());
            }
            let a = compile(&ps[0], v)?;
            let b = compile(&ps[1], v)?;
            if s == "^" {
                Ok(Box::new(move |x| pow(a(x), b(x))))
            } else {
                Ok(Box::new(move |x| a(x) * 10f64.powf(-b(x))))
            }
        }
        _ => Err(format!("opération non prise en charge : {}", sym(n))),
    }
}

/// Chaîne de même niveau (a − b + c, a × b ÷ c) évaluée dans l'ORDRE AFFICHÉ, de
/// gauche à droite : l'arbre peut grouper a − (b + c) sans parenthèses visibles.
fn chain(n: &Node, v: &str, ops: &[&str]) -> Result<F, String> {
    fn lin<'a>(m: &'a Node, op: String, ops: &[&str], seq: &mut Vec<(String, &'a Node)>) {
        let s = canon(m.sym.as_deref());
        match s {
            Some(s) if m.ntype == NType::Infix && !m.grouped && ops.contains(&s.as_str()) && parts(m).len() >= 2 => {
                lin(&parts(m)[0], op, ops, seq);
                for p in &parts(m)[1..] {
                    lin(p, s.clone(), ops, seq);
                }
            }
            _ => seq.push((op, m)),
        }
    }
    let mut seq: Vec<(String, &Node)> = Vec::new();
    let own = canon(n.sym.as_deref()).unwrap_or_default();
    // la racine se déplie toujours, même groupée : ses parenthèses l'entourent
    // sans couper la chaîne
    lin(&parts(n)[0], "+".into(), ops, &mut seq);
    for p in &parts(n)[1..] {
        lin(p, own.clone(), ops, &mut seq);
    }
    let mut fs: Vec<(String, F)> = Vec::with_capacity(seq.len());
    for (op, term) in seq {
        fs.push((op, compile(term, v)?));
    }
    Ok(Box::new(move |x| {
        let mut acc = fs[0].1(x);
        for (op, f) in &fs[1..] {
            let y = f(x);
            acc = match op.as_str() {
                "+" => acc + y,
                "-" => acc - y,
                "·div" => acc / y,
                _ => acc * y,
            };
        }
        acc
    }))
}

/// Application f(x) dans le corps : une lettre devant une parenthèse est un
/// produit (x(x+1)), une fonction inconnue (g(x)) n'est pas traçable.
fn product(ps: &[Node], v: &str) -> Result<F, String> {
    if ps.len() < 2 {
        return Err("expression incomplète".into());
    }
    let head = &ps[0];
    if head.ntype == NType::Atom && is_letter(sym(head)) && sym(head) != v {
        return Err(format!("fonction inconnue : {}", sym(head)));
    }
    let a = compile(head, v)?;
    let b = compile(&ps[1], v)?;
    Ok(Box::new(move |x| a(x) * b(x)))
}

fn compile_atom(n: &Node, v: &str) -> Result<F, String> {
    if n.hole {
        return Err("expression incomplète".into());
    }
    let s = sym(n).trim().to_string();
    if s == v {
        return Ok(Box::new(|x| x));
    }
    if s == "\\pi" || s == "π" {
        return Ok(Box::new(|_| PI));
    }
    if s == "e" {
        return Ok(Box::new(|_| E));
    }
    let num = s.replace("{,}", ".").replace(',', ".").replace("\\,", "").replace(' ', "");
    if let Ok(c) = num.parse::<f64>() {
        if !num.is_empty() && num.chars().all(|c| c.is_ascii_digit() || matches!(c, '.' | '-' | '+' | 'e' | 'E')) {
            return Ok(Box::new(move |_| c));
        }
    }
    if is_word(&s) && s.len() > 1 && s.chars().all(|c| c.to_string() == v || c == 'e') {
        let k = s.chars().filter(|c| c.to_string() == v).count() as i32;
        let ne = s.len() as i32 - k;
        return Ok(Box::new(move |x| x.powi(k) * E.powi(ne)));
    }
    Err(format!("symbole non pris en charge : {s}"))
}

/// Puissance réelle : base négative et exposant rationnel à dénominateur impair (x^(1/3)).
fn pow(b: f64, e: f64) -> f64 {
    if b >= 0.0 || e == e.floor() {
        return b.powf(e);
    }
    let mut q = 3.0;
    while q <= 15.0 {
        let p = e * q;
        if (p - p.round()).abs() < 1e-9 {
            let sign = if (p.round() as i64) % 2 == 0 { 1.0 } else { -1.0 };
            return sign * (-b).powf(e);
        }
        q += 2.0;
    }
    f64::NAN
}

fn root(a: f64, k: f64) -> f64 {
    if k == k.floor() && k > 0.0 && (k as i64) % 2 == 1 {
        return a.signum() * a.abs().powf(1.0 / k);
    }
    if a >= 0.0 {
        a.powf(1.0 / k)
    } else {
        f64::NAN
    }
}

fn try_compile(root: &Node, latex: &str, cu: &Culture) -> Result<Compiled, String> {
    let (body, name, declared) = strip_lhs(root)?;
    let mut free = BTreeSet::new();
    collect_letters(body, &mut free);
    if let Some(d) = &declared {
        free.insert(d.clone());
    }
    if free.len() > 1 {
        return Err(format!("plusieurs variables : {}", free.iter().cloned().collect::<Vec<_>>().join(", ")));
    }
    let v = free.iter().next().cloned().or(declared).unwrap_or_else(|| "x".into());
    let f = compile(body, &v)?;
    let lx = if std::ptr::eq(body, root) { latex.to_string() } else { render(body, cu) };
    Ok(Compiled { f, variable: v, latex: lx, name })
}

/// Compile la saisie `src` en fonction : la première lecture de la popup qui se
/// trace. Échec (avec la raison de la meilleure lecture) sinon.
pub fn compile_function(src: &str, cu: &Culture) -> Result<Compiled, String> {
    if src.trim().is_empty() {
        return Err("aucune lecture".into());
    }
    let res = catch_unwind(AssertUnwindSafe(|| try_analyze(src, Some(cu))))
        .ok()
        .flatten()
        .ok_or_else(|| "aucune lecture".to_string())?;
    if res.decision == "erreur" || res.ranked.is_empty() {
        return Err("aucune lecture".into());
    }
    let mut first_error = None;
    for c in &res.ranked {
        match try_compile(&c.node, &c.latex, cu) {
            Ok(f) => return Ok(f),
            Err(e) => {
                first_error.get_or_insert(e);
            }
        }
    }
    Err(first_error.unwrap_or_else(|| "aucune lecture".into()))
}

// ── axes ─────────────────────────────────────────────────────────────────────

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Scale {
    Linear,
    Pi,
    Log,
    Step,
}

impl Scale {
    pub fn parse(s: &str) -> Scale {
        match s {
            "pi" => Scale::Pi,
            "log" => Scale::Log,
            "step" => Scale::Step,
            _ => Scale::Linear,
        }
    }
}

pub struct Tick {
    pub value: f64,
    /// Graduation principale = étiquetée.
    pub label: Option<String>,
}

/// Coordonnée « visuelle » : log₁₀ en échelle log (NaN si ≤ 0), identité sinon.
pub fn forward(s: Scale, v: f64) -> f64 {
    if s == Scale::Log {
        if v > 0.0 {
            v.log10()
        } else {
            f64::NAN
        }
    } else {
        v
    }
}
pub fn inverse(s: Scale, u: f64) -> f64 {
    if s == Scale::Log {
        10f64.powf(u)
    } else {
        u
    }
}

/// Graduations « rondes » (pas 1, 2 ou 5 × 10ⁿ) dans [min ; max].
pub fn round_ticks(min: f64, max: f64, max_ticks: usize) -> Vec<f64> {
    let span = max - min;
    if !(span > 0.0) || max_ticks < 2 {
        return vec![];
    }
    let raw = span / max_ticks as f64;
    let mag = 10f64.powf(raw.log10().floor());
    let step = [1.0, 2.0, 5.0, 10.0].iter().map(|k| k * mag).find(|s| *s >= raw).unwrap_or(10.0 * mag);
    let mut out = vec![];
    let mut t = (min / step).ceil() * step;
    while t <= max + 1e-9 * span {
        out.push(if t.abs() < 1e-9 * span { 0.0 } else { (t / step).round() * step });
        t += step;
    }
    out
}

/// Nombre à la française (virgule décimale, signe moins typographique).
pub fn format(v: f64) -> String {
    let mut s = format!("{:.6}", (v * 1e6).round() / 1e6);
    if s.contains('.') {
        s = s.trim_end_matches('0').trim_end_matches('.').to_string();
    }
    if s == "-0" {
        s = "0".into();
    }
    let s = s.replace('.', ",");
    match s.strip_prefix('-') {
        Some(rest) => format!("−{rest}"),
        None => s,
    }
}

/// « π/2 », « −3π/4 », « 2π », « 0 » si `v` est un multiple de π à petit dénominateur.
pub fn pi_fraction(v: f64) -> Option<String> {
    if v == 0.0 {
        return Some("0".into());
    }
    let r = v / PI;
    for q in 1..=12 {
        let pq = r * q as f64;
        let p = pq.round();
        if p == 0.0 || (pq - p).abs() > 1e-6 * pq.abs().max(1.0) {
            continue;
        }
        let n = p.abs() as i64;
        return Some(format!(
            "{}{}π{}",
            if p < 0.0 { "−" } else { "" },
            if n == 1 { String::new() } else { n.to_string() },
            if q == 1 { String::new() } else { format!("/{q}") }
        ));
    }
    None
}

fn pi_step(span: f64, max_ticks: usize) -> f64 {
    let limit = max_ticks.saturating_sub(2).max(2) as f64;
    if span / (PI / 4.0) <= limit - 2.0 {
        return PI / 4.0;
    }
    if span / (PI / 2.0) <= limit {
        return PI / 2.0;
    }
    let mut mag = 1.0;
    loop {
        for k in [1.0, 2.0, 5.0] {
            if span / (k * mag * PI) <= limit {
                return k * mag * PI;
            }
        }
        mag *= 10.0;
    }
}

fn multiples(min: f64, max: f64, step: f64, pi: bool) -> Vec<Tick> {
    let eps = 1e-9 * (max - min);
    let mut out = vec![];
    let mut k = ((min - eps) / step).ceil() as i64;
    while k as f64 * step <= max + eps {
        let t = if k == 0 { 0.0 } else { k as f64 * step };
        let label = if pi { pi_fraction(t).unwrap_or_else(|| format(t)) } else { format(t) };
        out.push(Tick { value: t, label: Some(label) });
        k += 1;
    }
    out
}

fn log_label(v: f64) -> String {
    let k = v.log10().round() as i32;
    if (v - 10f64.powi(k)).abs() > 1e-9 * v || k.abs() <= 4 {
        return format(v);
    }
    const SUP: [char; 10] = ['⁰', '¹', '²', '³', '⁴', '⁵', '⁶', '⁷', '⁸', '⁹'];
    let digits: String = k.abs().to_string().chars().map(|c| SUP[c.to_digit(10).unwrap() as usize]).collect();
    format!("10{}{}", if k < 0 { "⁻" } else { "" }, digits)
}

fn log_ticks(min: f64, max: f64, max_ticks: usize) -> Vec<Tick> {
    if !(min > 0.0) {
        return vec![];
    }
    let eps = 1e-9;
    let a = (min.log10() + eps).floor() as i32;
    let b = (max.log10() - eps).ceil() as i32;
    let every = (((b - a) as f64) / (max_ticks.saturating_sub(1).max(1) as f64)).ceil().max(1.0) as i32;
    let inside = |v: f64| v >= min * (1.0 - eps) && v <= max * (1.0 + eps);
    let mut ticks: Vec<(f64, bool)> = vec![];
    for k in a..=b {
        let p = 10f64.powi(k);
        if inside(p) {
            ticks.push((p, k % every == 0));
        }
        if every == 1 && k < b {
            for m in 2..=9 {
                if inside(m as f64 * p) {
                    ticks.push((m as f64 * p, false));
                }
            }
        }
    }
    let label_all = ticks.iter().filter(|t| t.1).count() < 2;
    ticks.sort_by(|x, y| x.0.partial_cmp(&y.0).unwrap());
    ticks
        .into_iter()
        .map(|(v, major)| Tick { value: v, label: (major || label_all).then(|| log_label(v)) })
        .collect()
}

/// Graduations dans [min ; max]. `step` ne sert qu'en `Scale::Step`.
pub fn ticks(scale: Scale, min: f64, max: f64, step: Option<f64>, max_ticks: usize) -> Vec<Tick> {
    if !(max > min) {
        return vec![];
    }
    match (scale, step) {
        (Scale::Pi, _) => multiples(min, max, pi_step(max - min, max_ticks), true),
        (Scale::Step, Some(s)) if s > 0.0 && (max - min) / s <= 100.0 => multiples(min, max, s, pi_fraction(s).is_some()),
        (Scale::Log, _) => log_ticks(min, max, max_ticks),
        _ => round_ticks(min, max, max_ticks).into_iter().map(|t| Tick { value: t, label: Some(format(t)) }).collect(),
    }
}

/// Borne ou pas tapé : « −2,5 », « 1e3 », « 2pi », « -pi/2 », « 3π/4 », « 1/3 ».
pub fn parse_value(text: &str) -> Option<f64> {
    let s: String = text.trim().replace('−', "-").replace(',', ".").replace(' ', "").replace('π', "pi").to_lowercase();
    if s.is_empty() {
        return None;
    }
    if let Ok(v) = s.parse::<f64>() {
        return v.is_finite().then_some(v);
    }
    // [signe][coefficient][*][pi][/dénominateur]
    let (neg, rest) = match s.strip_prefix('-') {
        Some(r) => (true, r),
        None => (false, s.strip_prefix('+').unwrap_or(&s)),
    };
    let (num, den) = match rest.split_once('/') {
        Some((n, d)) => (n, Some(d)),
        None => (rest, None),
    };
    let (coef, has_pi) = match num.strip_suffix("pi") {
        Some(c) => (c.strip_suffix('*').unwrap_or(c), true),
        None => (num, false),
    };
    let plain = |t: &str| !t.is_empty() && t.chars().all(|c| c.is_ascii_digit() || c == '.');
    if (!coef.is_empty() && !plain(coef)) || (coef.is_empty() && !has_pi) {
        return None;
    }
    let mut v = if coef.is_empty() { 1.0 } else { coef.parse::<f64>().ok()? };
    if has_pi {
        v *= PI;
    }
    if let Some(d) = den {
        if !plain(d) {
            return None;
        }
        let d = d.parse::<f64>().ok()?;
        if d == 0.0 {
            return None;
        }
        v /= d;
    }
    Some(if neg { -v } else { v })
}

// ── échantillonnage ──────────────────────────────────────────────────────────

#[derive(Clone, Copy, Debug)]
pub struct Window {
    pub x_min: f64,
    pub x_max: f64,
    pub y_min: f64,
    pub y_max: f64,
}

const BASE_SAMPLES: usize = 400;
const MAX_DEPTH: u32 = 6;

fn ok(y: f64) -> bool {
    y.is_finite()
}

struct Tracer {
    lines: Vec<Vec<(f64, f64)>>,
    cur: Vec<(f64, f64)>,
    lo: f64,
    hi: f64,
}

impl Tracer {
    fn cut(&mut self) {
        if self.cur.len() > 1 {
            self.lines.push(std::mem::take(&mut self.cur));
        } else {
            self.cur.clear();
        }
    }
    // un point hors domaine (NaN) termine la polyligne en cours
    fn emit(&mut self, x: f64, y: f64) {
        if ok(y) {
            self.cur.push((x, y.clamp(self.lo, self.hi)));
        } else {
            self.cut();
        }
    }
}

fn in_view(y: f64, w: &Window) -> bool {
    y >= w.y_min && y <= w.y_max
}
fn opposite(a: f64, b: f64, w: &Window) -> bool {
    (a > w.y_max && b < w.y_min) || (a < w.y_min && b > w.y_max)
}

// Subdivise [x0;x1] quand la courbe bouge beaucoup (pente raide, bord de domaine) ;
// coupe la ligne quand elle traverse le cadre d'un bord à l'autre sans valeur
// intermédiaire (asymptote verticale).
#[allow(clippy::too_many_arguments)]
fn refine(f: &dyn Fn(f64) -> f64, x0: f64, y0: f64, x1: f64, y1: f64, w: &Window, depth: u32, t: &mut Tracer) {
    let h = w.y_max - w.y_min;
    let (ok0, ok1) = (ok(y0), ok(y1));
    let steep = ok0 && ok1 && (y1 - y0).abs() > 0.04 * h && (in_view(y0, w) || in_view(y1, w) || opposite(y0, y1, w));
    let edge = ok0 != ok1;
    if !(steep || edge) {
        return;
    }
    let xm = (x0 + x1) / 2.0;
    let ym = f(xm);
    if depth >= MAX_DEPTH {
        let between = ym >= y0.min(y1) && ym <= y0.max(y1);
        if steep && opposite(y0, y1, w) && !(ok(ym) && between && (ym - (y0 + y1) / 2.0).abs() < 0.5 * (y1 - y0).abs()) {
            t.cut();
        }
        return;
    }
    refine(f, x0, y0, xm, ym, w, depth + 1, t);
    t.emit(xm, ym);
    refine(f, xm, ym, x1, y1, w, depth + 1, t);
}

fn sample_core(f: &dyn Fn(f64) -> f64, w: &Window) -> Vec<Vec<(f64, f64)>> {
    let h = w.y_max - w.y_min;
    let mut t = Tracer { lines: vec![], cur: vec![], lo: w.y_min - 3.0 * h, hi: w.y_max + 3.0 * h };
    let dx = (w.x_max - w.x_min) / BASE_SAMPLES as f64;
    let (mut px, mut py) = (w.x_min, f(w.x_min));
    t.emit(px, py);
    for i in 1..=BASE_SAMPLES {
        let x = w.x_min + i as f64 * dx;
        let y = f(x);
        refine(f, px, py, x, y, w, 0, &mut t);
        t.emit(x, y);
        px = x;
        py = y;
    }
    t.cut();
    t.lines
}

/// Fenêtre dans l'espace visuel ; None si une borne d'un axe log est ≤ 0.
pub fn visual(w: &Window, xs: Scale, ys: Scale) -> Option<Window> {
    let v = Window { x_min: forward(xs, w.x_min), x_max: forward(xs, w.x_max), y_min: forward(ys, w.y_min), y_max: forward(ys, w.y_max) };
    (v.x_min.is_finite() && v.x_max.is_finite() && v.y_min.is_finite() && v.y_max.is_finite()).then_some(v)
}

/// Polylignes de `f` dans la fenêtre, en coordonnées VISUELLES (log₁₀ sur un
/// axe log) : une nouvelle polyligne à chaque trou du domaine ou asymptote.
pub fn sample(f: &Compiled, w: &Window, xs: Scale, ys: Scale) -> Vec<Vec<(f64, f64)>> {
    match visual(w, xs, ys) {
        Some(tw) => sample_core(&|u| forward(ys, f.eval(inverse(xs, u))), &tw),
        None => vec![],
    }
}

/// Intervalle en x par défaut : [−5 ; 5], ou [0 ; 10] si aucune fonction n'est
/// définie à gauche de 0 (√x, ln x) ; [0,1 ; 100] en échelle log.
pub fn auto_x(fs: &[&Compiled], xs: Scale) -> (f64, f64) {
    if xs == Scale::Log {
        return (0.1, 100.0);
    }
    let left = fs.is_empty() || fs.iter().any(|f| (1..=50).any(|i| ok(f.eval(-5.0 * i as f64 / 50.0))));
    if left {
        (-5.0, 5.0)
    } else {
        (0.0, 10.0)
    }
}

/// Intervalle en y qui montre l'essentiel des courbes : quantiles 2 %-98 %,
/// marge de 10 %, 0 inclus s'il est proche.
pub fn auto_y(fs: &[&Compiled], x_min: f64, x_max: f64, xs: Scale, ys: Scale) -> (f64, f64) {
    let (u0, u1) = (forward(xs, x_min), forward(xs, x_max));
    let mut vals: Vec<f64> = vec![];
    if u0.is_finite() && u1.is_finite() {
        for f in fs {
            for i in 0..=BASE_SAMPLES {
                let y = forward(ys, f.eval(inverse(xs, u0 + (u1 - u0) * i as f64 / BASE_SAMPLES as f64)));
                if ok(y) {
                    vals.push(y);
                }
            }
        }
    }
    vals.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let q = |vals: &[f64]| {
        let n = (vals.len() - 1) as f64;
        (vals[(0.02 * n) as usize], vals[(0.98 * n).ceil() as usize])
    };
    if ys == Scale::Log {
        if vals.is_empty() {
            return (0.1, 100.0);
        }
        let (lo, hi) = q(&vals);
        let (a, mut b) = (lo.floor(), hi.ceil());
        if b <= a {
            b = a + 1.0;
        }
        return (10f64.powf(a), 10f64.powf(b));
    }
    if vals.is_empty() {
        return (-5.0, 5.0);
    }
    let (mut lo, mut hi) = q(&vals);
    if hi - lo < 1e-9 {
        lo -= 1.0;
        hi += 1.0;
    }
    let span = hi - lo;
    if lo > 0.0 && lo < 0.5 * span {
        lo = 0.0;
    }
    if hi < 0.0 && -hi < 0.5 * span {
        hi = 0.0;
    }
    let m = 0.1 * (hi - lo);
    (if lo == 0.0 { 0.0 } else { lo - m }, if hi == 0.0 { 0.0 } else { hi + m })
}

// ── figure : spécification → SVG ─────────────────────────────────────────────

pub const PALETTE: [&str; 5] = ["#1F4E9C", "#C0392B", "#218258", "#7D3C98", "#D35400"];

/// Ce que l'utilisateur a réglé. Bornes absentes = automatiques.
pub struct Spec {
    pub functions: Vec<String>,
    pub x_min: Option<f64>,
    pub x_max: Option<f64>,
    pub y_min: Option<f64>,
    pub y_max: Option<f64>,
    pub x_scale: Scale,
    pub y_scale: Scale,
    pub x_step: Option<f64>,
    pub y_step: Option<f64>,
    pub grid: bool,
}

pub struct Curve {
    pub source: String,
    /// LaTeX de l'expression tracée, ou raison de l'échec.
    pub result: Result<String, String>,
    pub name: Option<String>,
    pub color: &'static str,
}

pub struct Figure {
    pub svg: String,
    pub curves: Vec<Curve>,
    pub window: Window,
}

const W: f64 = 500.0;
const H: f64 = 340.0;
const PAD_L: f64 = 34.0;
const PAD_R: f64 = 16.0;
const PAD_T: f64 = 14.0;
const PAD_B: f64 = 26.0;

fn xml(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;")
}

/// Trace les fonctions de `spec` (saisies vides ignorées). La figure est rendue
/// même si certaines saisies échouent : chaque courbe porte son résultat.
pub fn figure(spec: &Spec, cu: &Culture) -> Figure {
    let mut curves: Vec<Curve> = vec![];
    let mut compiled: Vec<(usize, Compiled)> = vec![];
    for src in spec.functions.iter().filter(|s| !s.trim().is_empty()) {
        let color = PALETTE[curves.len() % PALETTE.len()];
        match compile_function(src, cu) {
            Ok(f) => {
                curves.push(Curve { source: src.clone(), result: Ok(f.latex.clone()), name: f.name.clone(), color });
                compiled.push((curves.len() - 1, f));
            }
            Err(e) => curves.push(Curve { source: src.clone(), result: Err(e), name: None, color }),
        }
    }
    let fs: Vec<&Compiled> = compiled.iter().map(|(_, f)| f).collect();
    let (ax0, ax1) = auto_x(&fs, spec.x_scale);
    let (mut x0, mut x1) = (spec.x_min.unwrap_or(ax0), spec.x_max.unwrap_or(ax1));
    if !(x1 > x0) || (spec.x_scale == Scale::Log && x0 <= 0.0) {
        (x0, x1) = (ax0, ax1);
    }
    let (ay0, ay1) = auto_y(&fs, x0, x1, spec.x_scale, spec.y_scale);
    let (mut y0, mut y1) = (spec.y_min.unwrap_or(ay0), spec.y_max.unwrap_or(ay1));
    if !(y1 > y0) || (spec.y_scale == Scale::Log && y0 <= 0.0) {
        (y0, y1) = (ay0, ay1);
    }
    let window = Window { x_min: x0, x_max: x1, y_min: y0, y_max: y1 };
    let vw = visual(&window, spec.x_scale, spec.y_scale).unwrap_or(window);

    let px = |u: f64| PAD_L + (u - vw.x_min) / (vw.x_max - vw.x_min) * (W - PAD_L - PAD_R);
    let py = |u: f64| H - PAD_B - (u - vw.y_min) / (vw.y_max - vw.y_min) * (H - PAD_T - PAD_B);
    let xt = ticks(spec.x_scale, x0, x1, spec.x_step, 10);
    let yt = ticks(spec.y_scale, y0, y1, spec.y_step, 8);

    let mut s = String::with_capacity(16 * 1024);
    s.push_str(&format!(
        "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 {W} {H}\" width=\"{W}\" height=\"{H}\" \
         font-family=\"Cambria Math, Cambria, 'Times New Roman', serif\" font-size=\"11\">\n\
         <rect width=\"{W}\" height=\"{H}\" fill=\"#ffffff\"/>\n\
         <clipPath id=\"plot\"><rect x=\"{PAD_L}\" y=\"{PAD_T}\" width=\"{}\" height=\"{}\"/></clipPath>\n",
        W - PAD_L - PAD_R,
        H - PAD_T - PAD_B
    ));
    if spec.grid {
        for t in &xt {
            let x = px(forward(spec.x_scale, t.value));
            let (c, w) = if t.label.is_some() { ("#e4e4e4", 0.8) } else { ("#f2f2f2", 0.6) };
            s.push_str(&format!("<line x1=\"{x:.2}\" y1=\"{PAD_T}\" x2=\"{x:.2}\" y2=\"{}\" stroke=\"{c}\" stroke-width=\"{w}\"/>\n", H - PAD_B));
        }
        for t in &yt {
            let y = py(forward(spec.y_scale, t.value));
            let (c, w) = if t.label.is_some() { ("#e4e4e4", 0.8) } else { ("#f2f2f2", 0.6) };
            s.push_str(&format!("<line x1=\"{PAD_L}\" y1=\"{y:.2}\" x2=\"{}\" y2=\"{y:.2}\" stroke=\"{c}\" stroke-width=\"{w}\"/>\n", W - PAD_R));
        }
    }
    // axes : par l'origine si elle est dans le cadre (et l'axe linéaire), sinon au bord
    let axis_y = if spec.y_scale != Scale::Log && y0 <= 0.0 && y1 >= 0.0 { py(0.0) } else { H - PAD_B };
    let axis_x = if spec.x_scale != Scale::Log && x0 <= 0.0 && x1 >= 0.0 { px(0.0) } else { PAD_L };
    let ink = "#282828";
    s.push_str(&format!(
        "<line x1=\"{PAD_L}\" y1=\"{axis_y:.2}\" x2=\"{}\" y2=\"{axis_y:.2}\" stroke=\"{ink}\" stroke-width=\"1.2\"/>\n\
         <line x1=\"{axis_x:.2}\" y1=\"{}\" x2=\"{axis_x:.2}\" y2=\"{PAD_T}\" stroke=\"{ink}\" stroke-width=\"1.2\"/>\n",
        W - PAD_R,
        H - PAD_B
    ));
    for t in &xt {
        let x = px(forward(spec.x_scale, t.value));
        let len = if t.label.is_some() { 3.0 } else { 1.5 };
        s.push_str(&format!("<line x1=\"{x:.2}\" y1=\"{:.2}\" x2=\"{x:.2}\" y2=\"{:.2}\" stroke=\"{ink}\" stroke-width=\"1\"/>\n", axis_y - len, axis_y + len));
        if let Some(label) = &t.label {
            // le 0 de l'axe des x se confond avec celui des y quand les axes se croisent
            if t.value == 0.0 && axis_x > PAD_L {
                continue;
            }
            s.push_str(&format!("<text x=\"{x:.2}\" y=\"{:.2}\" text-anchor=\"middle\" fill=\"#5a5a5a\">{}</text>\n", (axis_y + 14.0).min(H - 4.0), xml(label)));
        }
    }
    for t in &yt {
        let y = py(forward(spec.y_scale, t.value));
        let len = if t.label.is_some() { 3.0 } else { 1.5 };
        s.push_str(&format!("<line x1=\"{:.2}\" y1=\"{y:.2}\" x2=\"{:.2}\" y2=\"{y:.2}\" stroke=\"{ink}\" stroke-width=\"1\"/>\n", axis_x - len, axis_x + len));
        if let Some(label) = &t.label {
            if t.value == 0.0 && axis_y < H - PAD_B {
                s.push_str(&format!("<text x=\"{:.2}\" y=\"{:.2}\" text-anchor=\"end\" fill=\"#5a5a5a\">0</text>\n", axis_x - 5.0, axis_y + 12.0));
                continue;
            }
            s.push_str(&format!("<text x=\"{:.2}\" y=\"{:.2}\" text-anchor=\"end\" fill=\"#5a5a5a\">{}</text>\n", (axis_x - 5.0).max(PAD_L - 5.0), y + 3.5, xml(label)));
        }
    }
    s.push_str("<g clip-path=\"url(#plot)\" fill=\"none\" stroke-width=\"2.2\" stroke-linejoin=\"round\" stroke-linecap=\"round\">\n");
    for (idx, f) in &compiled {
        for line in sample(f, &window, spec.x_scale, spec.y_scale) {
            let pts: Vec<String> = line.iter().map(|(u, v)| format!("{:.2},{:.2}", px(*u), py(*v))).collect();
            s.push_str(&format!("<polyline stroke=\"{}\" points=\"{}\"/>\n", curves[*idx].color, pts.join(" ")));
        }
    }
    s.push_str("</g>\n");
    // légende dès qu'il y a plusieurs courbes : pastille de couleur + saisie
    let drawn: Vec<&Curve> = curves.iter().filter(|c| c.result.is_ok()).collect();
    if drawn.len() > 1 {
        for (k, c) in drawn.iter().enumerate() {
            let y = PAD_T + 12.0 + 15.0 * k as f64;
            // fond blanc sous le texte (rectangle : tous les lecteurs SVG ne savent
            // pas détourer un texte), largeur estimée à 6 px par caractère
            let label = c.source.trim();
            s.push_str(&format!(
                "<rect x=\"{:.1}\" y=\"{:.1}\" width=\"{:.1}\" height=\"14\" fill=\"#ffffff\" fill-opacity=\"0.85\"/>\n",
                PAD_L + 6.0,
                y - 11.0,
                29.0 + 6.0 * label.chars().count() as f64
            ));
            s.push_str(&format!(
                "<line x1=\"{:.1}\" y1=\"{:.1}\" x2=\"{:.1}\" y2=\"{:.1}\" stroke=\"{}\" stroke-width=\"2.2\"/>\
                 <text x=\"{:.1}\" y=\"{:.1}\" fill=\"#282828\">{}</text>\n",
                PAD_L + 10.0,
                y - 3.5,
                PAD_L + 26.0,
                y - 3.5,
                c.color,
                PAD_L + 31.0,
                y,
                xml(label)
            ));
        }
    }
    s.push_str("</svg>\n");
    Figure { svg: s, curves, window }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn f(src: &str) -> Compiled {
        compile_function(src, &reg().fr).unwrap_or_else(|e| panic!("{src} : {e}"))
    }

    // Mêmes cas que PlotTests.cs.
    #[test]
    fn evaluates_like_the_csharp_engine() {
        for (src, x, expected) in [
            ("rac x", 4.0, 2.0),
            ("x/rac x", 9.0, 3.0),
            ("rac x /x", 4.0, 0.5),
            ("1/x", 4.0, 0.25),
            ("x^2 - 1", 3.0, 8.0),
            ("x2", 3.0, 9.0),
            ("2x+1", 3.0, 7.0),
            ("3x^2 - 2x + 1", 2.0, 9.0),
            ("x - 2 + 1", 0.0, -1.0),
            ("x - 1 - 1", 0.0, -2.0),
            ("x - (2 + 1)", 0.0, -3.0),
            ("ln x", 1.0, 0.0),
            ("ln(x)", 1.0, 0.0),
            ("e^x", 0.0, 1.0),
            ("exp(x)", 0.0, 1.0),
            ("xe^x", 1.0, E),
            ("sin x", 0.0, 0.0),
            ("cos(x)", 0.0, 1.0),
            ("abs(x - 2)", 0.0, 2.0),
            ("x(x+1)", 2.0, 6.0),
            ("(x+1)(x-1)", 3.0, 8.0),
            ("1/(x+1)", 1.0, 0.5),
            ("x+1 /x-1", 3.0, 2.0),
            ("f(x) = x^2", 3.0, 9.0),
            ("f(x) = rac x /x", 4.0, 0.5),
            ("y = 2x", 3.0, 6.0),
            ("pi*x", 1.0, PI),
            ("0,5x", 4.0, 2.0),
            ("g(t) = t^2", 2.0, 4.0),
        ] {
            let got = f(src).eval(x);
            assert!((got - expected).abs() < 1e-9, "{src} en {x} : {got} au lieu de {expected}");
        }
    }

    #[test]
    fn outside_the_domain_is_nan() {
        for (src, x) in [("rac x", -1.0), ("ln x", 0.0), ("ln x", -2.0), ("1/x", 0.0)] {
            assert!(f(src).eval(x).is_nan(), "{src} en {x}");
        }
    }

    #[test]
    fn untraceable_inputs_fail_with_a_reason() {
        for src in ["int 0 1 x dx", "x + y", "x = 2", "g(x)", ""] {
            match compile_function(src, &reg().fr) {
                Ok(_) => panic!("{src} ne devrait pas se tracer"),
                Err(e) => assert!(!e.is_empty()),
            }
        }
    }

    #[test]
    fn names_and_variables() {
        let g = f("g(t) = t^2");
        assert_eq!((g.name.as_deref(), g.variable.as_str()), (Some("g"), "t"));
        assert_eq!(f("f(x) = x^2").latex, "x^{2}");
        assert_eq!(f("2x+1").name, None);
    }

    #[test]
    fn sampling_cuts_at_asymptotes_and_domain_holes() {
        let w = Window { x_min: -5.0, x_max: 5.0, y_min: -5.0, y_max: 5.0 };
        assert_eq!(sample(&f("1/x"), &w, Scale::Linear, Scale::Linear).len(), 2);
        let lines = sample(&f("rac x"), &w, Scale::Linear, Scale::Linear);
        assert_eq!(lines.len(), 1);
        assert!(lines[0].iter().all(|(x, _)| *x >= 0.0));
        assert_eq!(sample(&f("x^2"), &w, Scale::Linear, Scale::Linear).len(), 1);
    }

    #[test]
    fn automatic_windows() {
        let (sq, ln) = (f("x^2"), f("ln x"));
        assert_eq!(auto_x(&[&sq], Scale::Linear), (-5.0, 5.0));
        assert_eq!(auto_x(&[&ln], Scale::Linear), (0.0, 10.0));
        assert_eq!(auto_x(&[&sq], Scale::Log), (0.1, 100.0));
        let (lo, hi) = auto_y(&[&sq], -5.0, 5.0, Scale::Linear, Scale::Linear);
        assert!(lo == 0.0 && hi > 20.0 && hi < 30.0, "{lo} {hi}");
    }

    #[test]
    fn ticks_and_labels() {
        assert_eq!(round_ticks(-5.0, 5.0, 10), vec![-5.0, -4.0, -3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0, 4.0, 5.0]);
        assert_eq!(format(-2.5), "−2,5");
        assert_eq!(format(3.0), "3");
        assert_eq!(pi_fraction(PI / 2.0).as_deref(), Some("π/2"));
        assert_eq!(pi_fraction(-3.0 * PI / 4.0).as_deref(), Some("−3π/4"));
        assert_eq!(pi_fraction(2.0 * PI).as_deref(), Some("2π"));
        assert_eq!(pi_fraction(1.0), None);
        let t = ticks(Scale::Pi, -PI, PI, None, 10);
        let labels: Vec<&str> = t.iter().filter_map(|t| t.label.as_deref()).collect();
        assert!(labels.contains(&"−π") && labels.contains(&"π/2") && labels.contains(&"0"), "{labels:?}");
        let log = ticks(Scale::Log, 0.1, 100.0, None, 10);
        assert!(log.iter().any(|t| t.label.as_deref() == Some("10")));
        assert!(log.iter().any(|t| t.label.is_none()), "graduations secondaires attendues");
    }

    #[test]
    fn parses_typed_bounds() {
        let close = |a: Option<f64>, b: f64| a.is_some_and(|a| (a - b).abs() < 1e-12);
        assert!(close(parse_value("−2,5"), -2.5));
        assert!(close(parse_value("1e3"), 1000.0));
        assert!(close(parse_value("2pi"), 2.0 * PI));
        assert!(close(parse_value("-pi/2"), -PI / 2.0));
        assert!(close(parse_value("3π/4"), 3.0 * PI / 4.0));
        assert!(close(parse_value("1/3"), 1.0 / 3.0));
        assert_eq!(parse_value(""), None);
        assert_eq!(parse_value("abc"), None);
        assert_eq!(parse_value("1/0"), None);
    }

    #[test]
    fn figure_renders_what_compiles_and_reports_the_rest() {
        let spec = Spec {
            functions: vec!["x^2 - 1".into(), "x + y".into(), "  ".into(), "1/x".into()],
            x_min: None,
            x_max: None,
            y_min: Some(-4.0),
            y_max: Some(6.0),
            x_scale: Scale::Linear,
            y_scale: Scale::Linear,
            x_step: None,
            y_step: None,
            grid: true,
        };
        let fig = figure(&spec, &reg().fr);
        assert_eq!(fig.curves.len(), 3, "la saisie vide est ignorée");
        assert!(fig.curves[0].result.is_ok() && fig.curves[1].result.is_err() && fig.curves[2].result.is_ok());
        assert!(fig.svg.starts_with("<svg") && fig.svg.trim_end().ends_with("</svg>"));
        assert_eq!(fig.svg.matches("<polyline").count(), 3, "x²−1 d'un trait, 1/x en deux branches");
        assert!(fig.svg.contains(PALETTE[0]) && fig.svg.contains(PALETTE[2]));
        assert_eq!((fig.window.y_min, fig.window.y_max), (-4.0, 6.0));
    }
}
