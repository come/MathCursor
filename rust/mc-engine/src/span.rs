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

//! Zone autour du caret pour le déclencheur manuel (Ctrl+Espace) — port de
//! `adapter-vsto/.../Host/SpanComputer.cs`, plus la boucle de
//! `ConversionController.Trigger` (plus longue zone lisible d'abord).
//!
//! Tout est en UNITÉS UTF-16, comme le C#, le JS et `mc-ner` : l'hôte convertit
//! à la frontière. Parité verrouillée par `spancomputer-fixtures.txt` (partagé
//! avec le C# et le JS) et les cas de `SpanComputerTests.cs`.
//! ADR 2026-11-11-Feat-libreoffice-triggers.

use crate::culture::Culture;
use crate::engine::{try_analyze, AnalyzeResult};
use crate::scripts;
use std::panic::{catch_unwind, AssertUnwindSafe};

/// Région d'une formule déjà insérée, [start, end) dans le texte du paragraphe.
pub type Region = (usize, usize);

const STOPWORDS: &[&str] = &[
    "soit", "soient", "et", "ou", "donc", "alors", "avec", "si", "on", "car", "mais", "ainsi",
    "puis", "comme", "tout", "un", "une", "le", "la", "les", "des", "du", "de", "pour", "par",
    "sur", "dans", "au", "aux",
];

/// Débuts de zone essayés au plus par Ctrl+Espace (les plus proches du caret).
const MAX_ZONE_STARTS: usize = 12;

fn ch(u: u16) -> Option<char> {
    char::from_u32(u as u32)
}
fn is_ws(u: u16) -> bool {
    ch(u).is_some_and(|c| c.is_whitespace())
}
fn is_letter(u: u16) -> bool {
    ch(u).is_some_and(|c| c.is_alphabetic())
}
fn is_word_char(u: u16) -> bool {
    is_letter(u) || u == b'\'' as u16 || u == b'-' as u16
}
fn eq(u: u16, c: char) -> bool {
    u == c as u16
}
// '!' volontairement absent : postfixe (factorielle), pas une fin de phrase.
fn is_delim(u: u16) -> bool {
    matches!(ch(u), Some('.' | ';' | '?' | '=' | '<' | '>' | '\n' | '\r'))
}
fn is_stopword(word: &[u16]) -> bool {
    let w = String::from_utf16_lossy(word).to_lowercase();
    STOPWORDS.contains(&w.as_str())
}

/// Ouvrante `(` ou `[` non fermée qui englobe le caret, sans traverser un saut de ligne.
fn enclosing_open_bracket(t: &[u16], caret: usize) -> Option<usize> {
    let mut depth = 0;
    for k in (0..caret.min(t.len())).rev() {
        let c = t[k];
        if eq(c, '\n') || eq(c, '\r') {
            return None;
        }
        if eq(c, ')') || eq(c, ']') {
            depth += 1;
        } else if eq(c, '(') || eq(c, '[') {
            if depth > 0 {
                depth -= 1;
            } else {
                return Some(k);
            }
        }
    }
    None
}

/// Ouvrantes non fermées avant le caret (remises à zéro à chaque saut de ligne).
fn open_depth_behind(t: &[u16], caret: usize) -> (i32, i32) {
    let (mut paren, mut bracket) = (0i32, 0i32);
    for &c in &t[..caret.min(t.len())] {
        if eq(c, '\n') || eq(c, '\r') {
            paren = 0;
            bracket = 0;
        } else if eq(c, '(') {
            paren += 1;
        } else if eq(c, ')') {
            paren = (paren - 1).max(0);
        } else if eq(c, '[') {
            bracket += 1;
        } else if eq(c, ']') {
            bracket = (bracket - 1).max(0);
        }
    }
    (paren, bracket)
}

/// Début STRUCTUREL : max(début, ouvrante non fermée, après le dernier
/// délimiteur hors parenthèses, fin de la dernière formule avant le caret).
/// `relations_bound = false` : `= < >` ne bornent pas.
pub fn structural_span_start(t: &[u16], caret: usize, omath: &[Region], relations_bound: bool) -> usize {
    let caret = caret.min(t.len());
    let mut start = 0usize;
    if let Some(open) = enclosing_open_bracket(t, caret) {
        start = open;
    } else {
        let (mut bracket, mut paren) = (0i32, 0i32);
        for k in (0..caret).rev() {
            let c = t[k];
            if eq(c, ']') {
                bracket += 1;
                continue;
            }
            if eq(c, '[') {
                bracket = (bracket - 1).max(0);
                continue;
            }
            if eq(c, ')') {
                paren += 1;
                continue;
            }
            if eq(c, '(') {
                paren = (paren - 1).max(0);
                continue;
            }
            if !is_delim(c) {
                continue;
            }
            if !relations_bound && (eq(c, '=') || eq(c, '<') || eq(c, '>')) {
                continue;
            }
            if (eq(c, ';') || eq(c, ',')) && (bracket > 0 || paren > 0) {
                continue;
            }
            start = start.max(k + 1);
            break;
        }
    }
    for &(_, e) in omath {
        if e <= caret {
            start = start.max(e);
        }
    }
    start
}

/// Début avec mots-outils : le début structurel, puis après le dernier
/// mot-outil (mot entier) avant le caret.
pub fn span_start(t: &[u16], caret: usize, omath: &[Region]) -> usize {
    let caret = caret.min(t.len());
    let mut start = structural_span_start(t, caret, omath, true);
    let s = start as isize;
    let mut i = caret as isize - 1;
    while i >= s {
        while i >= s && is_ws(t[i as usize]) {
            i -= 1;
        }
        if i < s {
            break;
        }
        let word_end = i + 1;
        while i >= s && is_word_char(t[i as usize]) {
            i -= 1;
        }
        let word_start = i + 1;
        if word_end <= word_start {
            i -= 1;
            continue;
        }
        if is_stopword(&t[word_start as usize..word_end as usize]) {
            start = word_end as usize;
            break;
        }
    }
    start
}

/// Fin : min(fin du paragraphe, premier délimiteur hors parenthèses après le
/// caret, début de la première formule après le caret, premier mot-outil).
pub fn span_end(t: &[u16], caret: usize, omath: &[Region]) -> usize {
    let caret = caret.min(t.len());
    let mut end = t.len();
    while end > caret && (eq(t[end - 1], '\r') || eq(t[end - 1], '\n')) {
        end -= 1;
    }
    let (mut paren, mut bracket) = open_depth_behind(t, caret);
    for k in caret..end {
        let c = t[k];
        if eq(c, '[') {
            bracket += 1;
            continue;
        }
        if eq(c, ']') {
            bracket = (bracket - 1).max(0);
            continue;
        }
        if eq(c, '(') {
            paren += 1;
            continue;
        }
        if eq(c, ')') {
            paren = (paren - 1).max(0);
            continue;
        }
        if !is_delim(c) {
            continue;
        }
        if (eq(c, ';') || eq(c, ',')) && (bracket > 0 || paren > 0) {
            continue;
        }
        end = k;
        break;
    }
    for &(s, _) in omath {
        if s >= caret && s < end {
            end = s;
        }
    }
    let mut i = caret;
    while i < end {
        while i < end && is_ws(t[i]) {
            i += 1;
        }
        if i >= end {
            break;
        }
        let word_start = i;
        while i < end && is_word_char(t[i]) {
            i += 1;
        }
        if i <= word_start {
            i += 1;
            continue;
        }
        if is_stopword(&t[word_start..i]) {
            end = word_start;
            break;
        }
    }
    end
}

/// Zone brute (avec mots-outils) autour du caret, blancs retirés aux deux bouts :
/// l'équivalent du `computeZone` JS et du helper `Span()` des tests C#.
pub fn compute_zone(t: &[u16], caret: usize, omath: &[Region]) -> (usize, usize) {
    let mut s = span_start(t, caret, omath);
    let mut e = span_end(t, caret, omath);
    while s < e && is_ws(t[s]) {
        s += 1;
    }
    while e > s && is_ws(t[e - 1]) {
        e -= 1;
    }
    (s, e.max(s))
}

/// Débuts candidats dans [start, end) : le premier non-blanc, puis chaque début
/// de jeton qui suit un blanc HORS parenthèses/crochets. Ordre croissant.
pub fn word_boundary_starts(t: &[u16], start: usize, end: usize) -> Vec<usize> {
    let mut starts = Vec::new();
    let end = end.min(t.len());
    let mut p = start;
    while p < end && is_ws(t[p]) {
        p += 1;
    }
    if p >= end {
        return starts;
    }
    starts.push(p);
    let mut depth = 0i32;
    for k in p..end {
        let c = t[k];
        if eq(c, '(') || eq(c, '[') {
            depth += 1;
        } else if (eq(c, ')') || eq(c, ']')) && depth > 0 {
            depth -= 1;
        } else if depth == 0 && is_ws(c) && k + 1 < end && !is_ws(t[k + 1]) {
            starts.push(k + 1);
        }
    }
    starts
}

/// Signature de prose : un mot de la saisie (3 lettres ou plus, ne touchant pas
/// un chiffre) ressort tel quel dans la lecture, hors commandes et texte droit.
pub fn latex_looks_like_prose(latex: &str, source: &str) -> bool {
    if latex.is_empty() || source.is_empty() {
        return false;
    }
    let src: Vec<char> = source.chars().collect();
    let mut words: Vec<String> = Vec::new();
    let mut p = 0;
    while p < src.len() {
        if !src[p].is_alphabetic() {
            p += 1;
            continue;
        }
        let mut q = p;
        while q < src.len() && src[q].is_alphabetic() {
            q += 1;
        }
        let digit_before = p > 0 && src[p - 1].is_ascii_digit();
        let digit_after = q < src.len() && src[q].is_ascii_digit();
        if q - p >= 3 && !digit_before && !digit_after {
            words.push(src[p..q].iter().collect());
        }
        p = q;
    }
    if words.is_empty() {
        return false;
    }
    let lx: Vec<char> = latex.chars().collect();
    let mut flat = String::with_capacity(latex.len());
    let mut i = 0;
    while i < lx.len() {
        // indice / exposant = position d'étiquette (p_{ext}), jamais de la prose : sauté
        if (lx[i] == '_' || lx[i] == '^') && i + 1 < lx.len() && lx[i + 1] == '{' {
            let mut depth = 0;
            i += 1;
            while i < lx.len() {
                if lx[i] == '{' {
                    depth += 1;
                } else if lx[i] == '}' {
                    depth -= 1;
                    if depth == 0 {
                        i += 1;
                        break;
                    }
                }
                i += 1;
            }
            flat.push(' ');
            continue;
        }
        if lx[i] != '\\' {
            flat.push(lx[i]);
            i += 1;
            continue;
        }
        let mut j = i + 1;
        while j < lx.len() && lx[j].is_alphabetic() {
            j += 1;
        }
        let cmd: String = lx[i + 1..j].iter().collect();
        i = if j > i + 1 { j } else { i + 2 };
        flat.push(' ');
        if matches!(cmd.as_str(), "mathrm" | "text" | "operatorname" | "mathit") && i < lx.len() && lx[i] == '{' {
            let mut depth = 0;
            while i < lx.len() {
                if lx[i] == '{' {
                    depth += 1;
                } else if lx[i] == '}' {
                    depth -= 1;
                    if depth == 0 {
                        i += 1;
                        break;
                    }
                }
                i += 1;
            }
        }
    }
    let fl: Vec<char> = flat.chars().collect();
    let mut k = 0;
    while k < fl.len() {
        if !fl[k].is_alphabetic() {
            k += 1;
            continue;
        }
        let mut e = k;
        while e < fl.len() && fl[e].is_alphabetic() {
            e += 1;
        }
        let run: String = fl[k..e].iter().collect();
        if words.iter().any(|w| run.contains(w.as_str())) {
            return true;
        }
        k = e;
    }
    false
}

/// Zone retenue + lecture du moteur.
pub struct Zone {
    pub start: usize,
    pub end: usize,
    pub result: AnalyzeResult,
}

/// Texte moteur de [start, end) : marqueurs indice/exposant (si `mask`), plus UN
/// espace si le paragraphe en porte un juste après la zone (signal « détaché »,
/// `R* ` ≠ `R*`).
pub fn engine_input(t: &[u16], start: usize, end: usize, mask: Option<&[u8]>) -> String {
    let zone = &t[start..end];
    let mut s = match mask {
        Some(m) if m.len() == t.len() => scripts::apply(zone, &m[start..end]),
        _ => String::from_utf16_lossy(zone),
    };
    if end < t.len() && is_ws(t[end]) {
        s.push(' ');
    }
    s
}

/// Analyse qui ne panique jamais (caractère inattendu → None).
fn read(input: &str, cu: &Culture) -> Option<AnalyzeResult> {
    if input.trim().is_empty() {
        return None;
    }
    // try_analyze : le caractère inattendu (cas courant ici, on essaie des zones
    // de texte libre) ne panique pas, ce qui vaut aussi en WASM où un panic ne se
    // rattrape pas. catch_unwind reste le filet des autres panics, en natif.
    let r = catch_unwind(AssertUnwindSafe(|| try_analyze(input, Some(cu)))).ok()??;
    if r.decision == "erreur" || r.ranked.is_empty() {
        None
    } else {
        Some(r)
    }
}

fn trim(t: &[u16], mut s: usize, mut e: usize) -> Option<(usize, usize)> {
    while s < e && is_ws(t[s]) {
        s += 1;
    }
    while e > s && is_ws(t[e - 1]) {
        e -= 1;
    }
    (e > s).then_some((s, e))
}

/// Ctrl+Espace : borne structurelle, puis la plus longue zone que le moteur lit.
/// Une zone de plusieurs mots est écartée si sa lecture a l'air de prose.
pub fn trigger(t: &[u16], caret: usize, omath: &[Region], mask: Option<&[u8]>, cu: &Culture) -> Option<Zone> {
    let mut caret = caret.min(t.len());
    while caret > 0 && (eq(t[caret - 1], '\r') || eq(t[caret - 1], '\n')) {
        caret -= 1;
    }
    let span_s = structural_span_start(t, caret, omath, false);
    let mut span_e = span_end(t, caret, omath);
    while span_e > span_s && is_ws(t[span_e - 1]) {
        span_e -= 1;
    }
    if span_e <= span_s {
        return None;
    }
    let all = word_boundary_starts(t, span_s, span_e);
    let starts: Vec<usize> = all.iter().enumerate().filter(|(k, s)| *k == 0 || **s < caret).map(|(_, s)| *s).collect();
    let skip = starts.len().saturating_sub(MAX_ZONE_STARTS);
    for &s in &starts[skip..] {
        let input = engine_input(t, s, span_e, mask);
        let Some(result) = read(&input, cu) else { continue };
        let multi_word = t[s..span_e].iter().any(|&u| is_ws(u));
        if multi_word && latex_looks_like_prose(&result.ranked[0].latex, &input) {
            continue;
        }
        return Some(Zone { start: s, end: span_e, result });
    }
    None
}

/// Auto-détection : lecture de la zone donnée par le NER. Si la zone de
/// Ctrl+Espace (avec mots-outils) démarre AVANT, le NER a lâché la tête d'un
/// groupe ouvert (matrice en cours de frappe) : on l'essaie d'abord.
pub fn auto(t: &[u16], caret: usize, zone: Region, omath: &[Region], mask: Option<&[u8]>, cu: &Culture) -> Option<Zone> {
    let caret = caret.min(t.len());
    let mut attempts: Vec<Region> = Vec::new();
    let a_start = span_start(t, caret, omath);
    let a_end = span_end(t, caret, omath);
    if a_start < zone.0 && a_end > a_start {
        attempts.push((a_start, a_end));
    }
    attempts.push(zone);
    for (s, e) in attempts {
        let Some((s, e)) = trim(t, s, e.min(t.len())) else { continue };
        // jamais à cheval sur une formule déjà insérée
        if omath.iter().any(|&(os, oe)| os < e && oe > s) {
            continue;
        }
        if let Some(result) = read(&engine_input(t, s, e, mask), cu) {
            return Some(Zone { start: s, end: e, result });
        }
    }
    None
}

/// Lecture de la zone donnée, telle quelle (extension de zone : pas d'ancrage).
pub fn exact(t: &[u16], zone: Region, mask: Option<&[u8]>, cu: &Culture) -> Option<Zone> {
    let (s, e) = trim(t, zone.0.min(t.len()), zone.1.min(t.len()))?;
    let result = read(&engine_input(t, s, e, mask), cu)?;
    Some(Zone { start: s, end: e, result })
}

/// Extension d'un cran vers la gauche (Ctrl+Espace popup ouverte) : passe la
/// borne courante. None si rien à étendre ou si la borne est dans une formule.
pub fn extend(t: &[u16], start: usize, end: usize, omath: &[Region]) -> Option<usize> {
    if start == 0 || start > t.len() {
        return None;
    }
    let mut b = start as isize - 1;
    while b >= 0 && is_ws(t[b as usize]) {
        b -= 1;
    }
    if b < 0 {
        return None;
    }
    let boundary = b as usize;
    if omath.iter().any(|&(s, e)| s <= boundary && boundary < e) {
        return None;
    }
    let mut new_start = span_start(t, boundary, omath);
    while new_start < end && is_ws(t[new_start]) {
        new_start += 1;
    }
    (new_start < start).then_some(new_start)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::reg;

    fn u(s: &str) -> Vec<u16> {
        s.encode_utf16().collect()
    }
    fn sub(t: &[u16], s: usize, e: usize) -> String {
        String::from_utf16_lossy(&t[s..e])
    }

    /// Fixture partagée avec le C# (SpanComputerTests) et le JS (spancomputer.test.js).
    #[test]
    fn parity_shared_fixture() {
        let path = concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/../../adapter-vsto/tests/MathCursor.Tests/Host/spancomputer-fixtures.txt"
        );
        let text = std::fs::read_to_string(path).expect("spancomputer-fixtures.txt");
        let mut n = 0;
        for line in text.lines() {
            let line = line.trim_end_matches('\r');
            if line.trim().is_empty() || line.trim_start().starts_with('#') {
                continue;
            }
            let p: Vec<&str> = line.split('|').collect();
            let t = u(p[1]);
            let (s, e) = compute_zone(&t, p[2].parse().unwrap(), &[]);
            assert_eq!(sub(&t, s, e), p[3], "{}", p[0]);
            n += 1;
        }
        assert!(n >= 12);
    }

    #[test]
    fn word_boundary_starts_cases() {
        for (zone, expected) in [
            ("courbe de f", "courbe de f|de f|f"),
            ("point d'abscisse a", "point d'abscisse a|d'abscisse a|a"),
            ("  entre  x", "entre  x|x"),
            ("x", "x"),
            ("(n+1) + 1", "(n+1) + 1|+ 1|1"),
            ("abs(x - 2) <= 3", "abs(x - 2) <= 3|<= 3|3"),
            ("[a ; b] x", "[a ; b] x|x"),
            ("   ", ""),
        ] {
            let t = u(zone);
            let got: Vec<String> = word_boundary_starts(&t, 0, t.len()).iter().map(|&s| sub(&t, s, t.len())).collect();
            assert_eq!(got.join("|"), expected, "{zone}");
        }
        let t = u("est la distance entre x et 2");
        let (s, e) = (7, 23);
        let got: Vec<String> = word_boundary_starts(&t, s, e).iter().map(|&k| sub(&t, k, e)).collect();
        assert_eq!(got, ["distance entre x", "entre x", "x"]);
    }

    #[test]
    fn structural_start_cases() {
        for (text, expected) in [
            ("Déterminer la tangente à la courbe de f", "Déterminer la tangente à la courbe de f"),
            ("Soit f. On remplace a", " On remplace a"),
            ("y = 2x + 1", " 2x + 1"),
            ("la matrice (a b ; c d", "(a b ; c d"),
        ] {
            let t = u(text);
            let s = structural_span_start(&t, t.len(), &[], true);
            assert_eq!(sub(&t, s, t.len()), expected);
        }
        for (text, expected) in [
            ("On sait que P(A) = 0,4", "On sait que P(A) = 0,4"),
            ("Donc P(B) = 0,42", "Donc P(B) = 0,42"),
            ("y = 2x + 1", "y = 2x + 1"),
            ("Soit f. On a f(x) = 2", " On a f(x) = 2"),
            ("a < b ; c >= d", " c >= d"),
            ("Soit y ≤ 2x + 1", "Soit y ≤ 2x + 1"),
        ] {
            let t = u(text);
            let s = structural_span_start(&t, t.len(), &[], false);
            assert_eq!(sub(&t, s, t.len()), expected);
        }
        let t = u("courbe de f");
        assert_eq!(sub(&t, span_start(&t, t.len(), &[]), t.len()).trim(), "f");
    }

    #[test]
    fn prose_guard_cases() {
        for (latex, source, expected) in [
            (r"\lim_{de\to la} suite", "limite de la suite", true),
            (r"\begin{pmatrix}100 & fois\end{pmatrix}", "(100 fois)", true),
            (r"\partial de", "part de", false),
            (r"\forall q\neq 1", "pour q ≠ 1", false),
            (r"ax^{2}+bx+c", "ax2 + bx + c", false),
            (r"4a^{2}x^{2}+4abx+b^{2}", "4a2x2 + 4abx + b2", false),
            (r"\sin(x)+\cos(x)", "sin(x) + cos(x)", false),
            (r"n=2\,\mathrm{mol}", "n = 2 mol", false),
            (r"abc+d", "abc + d", true),
        ] {
            assert_eq!(latex_looks_like_prose(latex, source), expected, "{latex}");
        }
    }

    #[test]
    fn trigger_takes_longest_readable_zone() {
        let cu = &reg().fr;
        let t = u("On sait que P(A) = 0,4");
        let z = trigger(&t, t.len(), &[], None, cu).expect("zone");
        assert_eq!(sub(&t, z.start, z.end), "P(A) = 0,4");
        // après une formule (U+FFFC) : la zone démarre après elle
        let t = u("Soit \u{FFFC} et x2+1");
        let z = trigger(&t, t.len(), &[(5, 6)], None, cu).expect("zone");
        assert_eq!(sub(&t, z.start, z.end), "x2+1");
        // rien de lisible
        assert!(trigger(&u("   "), 3, &[], None, cu).is_none());
    }

    #[test]
    fn auto_anchors_on_unclosed_bracket() {
        let cu = &reg().fr;
        // le NER n'a rendu que la queue « c d » d'une matrice en cours de frappe
        let t = u("(a n ;c d");
        let z = auto(&t, t.len(), (6, 9), &[], None, cu).expect("zone");
        assert_eq!(z.start, 0);
        // zone NER simple : rendue telle quelle
        let t = u("on a x2+1");
        let z = auto(&t, t.len(), (5, 9), &[], None, cu).expect("zone");
        assert_eq!(sub(&t, z.start, z.end), "x2+1");
    }

    #[test]
    fn extend_passes_the_current_bound() {
        let t = u("soit f(x) = 2x");
        // zone courante « 2x » (après le =) → étendue à « f(x) = 2x » (après « soit »)
        let s = extend(&t, 12, t.len(), &[]).expect("extension");
        assert_eq!(sub(&t, s, t.len()), "f(x) = 2x");
        assert!(extend(&t, 0, t.len(), &[]).is_none());
        // borne dans une formule : pas d'extension
        let t = u("\u{FFFC} x");
        assert!(extend(&t, 2, 3, &[(0, 1)]).is_none());
    }
}
