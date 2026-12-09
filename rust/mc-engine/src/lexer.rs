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

//! chars → tokens — port de Lexer.cs / lexer.py.
//!
//! Générique : consulte le VOCABULAIRE (data) pour savoir si un lexème est
//! infixe/préfixe/n-aire. Ne nomme aucun opérateur. Indexation par CARACTÈRE
//! (Unicode) : on travaille sur un `&[char]` comme le Python sur `str`.

use crate::culture::Culture;
use crate::node::Token;
use crate::reg;

const SPLIT_CAP: usize = 4; // <= 2^4 flux ; au-delà, on découpe tout (un seul flux)

// Fin d'opérande : ce qui précède un infixe binaire. Un crochet ne l'est que s'il
// FERME (]-2;3[ et [-2;3] : le crochet ouvre, le « - » est un signe).
fn ends_operand(t: &Token) -> bool {
    matches!(t.kind.as_str(), "atom" | "rparen" | "bar" | "postfix") || (t.kind == "bracket" && !t.opens)
}

fn is_alpha(c: char) -> bool {
    ('a'..='z').contains(&c) || ('A'..='Z').contains(&c)
}
fn is_digit(c: char) -> bool {
    ('0'..='9').contains(&c)
}
fn is_upper(c: char) -> bool {
    ('A'..='Z').contains(&c)
}
// autocorrection FR de Word : U+00A0 / U+202F = espaces pour le lexer.
fn is_space(c: char) -> bool {
    c == ' ' || c == '\u{00A0}' || c == '\u{202F}'
}

fn ch(src: &[char], idx: i64) -> char {
    if idx >= 0 && (idx as usize) < src.len() {
        src[idx as usize]
    } else {
        '\0'
    }
}

fn starts_with_at(src: &[char], pat: &str, at: usize) -> bool {
    let mut idx = at;
    for pc in pat.chars() {
        if idx >= src.len() || src[idx] != pc {
            return false;
        }
        idx += 1;
    }
    true
}

struct Join {
    left: &'static [&'static str],
    right: &'static [&'static str],
    roles: &'static [&'static str],
    sticky: bool,
    cross: bool,
    // mode physique-chimie : indice ET puissance, ordre par physchem::ScriptOrder
    physchem_alt: bool,
}

// jonction de tokens collés (JOIN) — premier match gagne.
const JOIN: &[Join] = &[
    Join { left: &["name"], right: &["num"], roles: &["sup"], sticky: true, cross: false, physchem_alt: true },
    Join { left: &["close"], right: &["num"], roles: &["sup"], sticky: true, cross: false, physchem_alt: false },
    Join { left: &["unit"], right: &["num"], roles: &["sup"], sticky: true, cross: false, physchem_alt: true },
    Join { left: &["num"], right: &["unit"], roles: &["unitOp"], sticky: true, cross: true, physchem_alt: false },
    Join {
        left: &["name", "unit", "post"],
        right: &["open"],
        roles: &["apply"],
        sticky: false,
        cross: false,
        physchem_alt: false,
    },
    Join {
        left: &["num", "name", "close", "post"],
        right: &["name", "open", "func"],
        roles: &["implicit"],
        sticky: false,
        cross: false,
        physchem_alt: false,
    },
    // lettre-unité (A, B, m, g…) derrière un postfixe ou une parenthèse fermante :
    // une unité ne s'attache qu'à un nombre, ici c'est une lettre (A'B', f'g, (a+b)m).
    // Pas derrière un nom : « sinus » ne doit pas se lire sin(u)·s.
    // ADR 2026-11-26-Fix-bar-like-cos-and-primed-letters.
    Join {
        left: &["close", "post"],
        right: &["unit"],
        roles: &["implicit"],
        sticky: false,
        cross: false,
        physchem_alt: false,
    },
];

struct Lex<'a> {
    src: &'a [char],
    cu: &'a Culture,
    toks: Vec<Token>,
    saw_space: bool,
    i: usize,
    choices: Option<&'a dyn Fn(usize) -> bool>,
    runs: Option<&'a mut Vec<usize>>,
    // Lectures littérales (ADR 2026-12-09-Feat-literal-readings-scored-not-lexed) : chaque mot du vocabulaire à
    // lecture spécialisée est un point de choix (clé = position de départ du mot) ;
    // `lit_take` dit si ce flux le lit littéralement, `lits` collecte les points rencontrés.
    lit_take: Option<&'a dyn Fn(usize) -> bool>,
    lits: Option<&'a mut Vec<usize>>,
    wstart: usize,
}

impl<'a> Lex<'a> {
    /// Points de choix actifs dans ce lexing (collecte ou sélection en cours).
    fn wstart_ok(&self) -> bool {
        self.lits.is_some() || self.lit_take.is_some()
    }
}

fn best_splittable_at(s: &str, at: usize) -> String {
    let mut best = String::new();
    let sub = &s[at..];
    for key in &reg().splittable {
        if key.len() > best.len() && sub.starts_with(key.as_str()) {
            best = key.clone();
        }
    }
    best
}

fn decompose(s: &str) -> Vec<String> {
    let chars: Vec<char> = s.chars().collect();
    let n = chars.len();
    let mut out: Vec<String> = Vec::new();
    let mut j = 0;
    while j < n {
        let mut best = best_splittable_at(s, j);
        if best.is_empty() && j == 0 && is_upper(chars[0]) && n >= 2 {
            let mut lowered = String::new();
            lowered.push(chars[0].to_ascii_lowercase());
            lowered.extend(chars[1..].iter());
            best = best_splittable_at(&lowered, 0);
        }
        if !best.is_empty() {
            let bl = best.chars().count();
            out.push(best);
            j += bl;
        } else if is_upper(chars[j]) {
            let st = j;
            while j < n && is_upper(chars[j]) {
                j += 1;
            }
            out.push(chars[st..j].iter().collect());
        } else {
            out.push(chars[j].to_string());
            j += 1;
        }
    }
    out
}

impl<'a> Lex<'a> {
    fn spaced(&self, a: i64, b: i64) -> bool {
        is_space(ch(self.src, a)) || is_space(ch(self.src, b))
    }

    /// Notation scientifique linéaire « 2,5×10-3 » : nombre, multiplication
    /// TAPÉE (l'opérateur qui porte le rôle implicit : * ×), « 10 » collé à
    /// l'opérateur, chiffre collé derrière. Miroir C# SciContext.
    fn sci_context(&self, after: usize) -> bool {
        let n = self.toks.len();
        if n < 3 || self.saw_space || !is_digit(ch(self.src, after as i64)) {
            return false;
        }
        let ten = &self.toks[n - 1];
        ten.num && ten.sym.as_deref() == Some("10") && self.sci_lead(n - 1)
    }

    /// « nombre × » juste avant l'index end des tokens. Miroir C# SciLead.
    fn sci_lead(&self, end: usize) -> bool {
        if end < 2 {
            return false;
        }
        let (mant, times) = (&self.toks[end - 2], &self.toks[end - 1]);
        mant.num
            && times.kind == "infix"
            && !times.implicit
            && times.sym.as_deref().and_then(|s| reg().vocab.get(s)).map(|e| e.implicit).unwrap_or(false)
    }

    /// Indice / exposant EXACT : groupe analysé à part puis émis en UN atome
    /// derrière un _ / ^ sticky (vide = ignoré). Miroir C# EmitScript.
    fn emit_script(&mut self, is_sub: bool, inner: &str) {
        let latex = script_group_latex(inner, self.cu);
        if latex.is_empty() {
            return;
        }
        let role = if is_sub { "sub" } else { "sup" };
        self.push(Token {
            kind: "infix".into(),
            sym: Some(reg().role[role].clone()),
            sticky: true,
            hard: true,
            ..Default::default()
        });
        self.push(Token { kind: "atom".into(), sym: Some(latex), ..Default::default() });
    }

    fn push(&mut self, mut t: Token) {
        t.space_before = self.saw_space;
        self.toks.push(t);
        self.saw_space = false;
    }

    fn word(&mut self, w: &str, sp: bool) {
        let cu = self.cu;
        let r = reg();
        let k0 = cu.canon(w);
        let v0 = r.vocab.get(&k0);
        let wlow = w.to_ascii_lowercase();

        let v0_atom = v0.map(|e| e.shape.as_deref() == Some("atom")).unwrap_or(false);
        let g = if v0_atom { v0 } else { r.vocab.get(&wlow) };
        let g_atom = g.map(|e| e.shape.as_deref() == Some("atom")).unwrap_or(false);

        // repli casse (Word AutoCorrect « Sum » -> sum) : mots-clés non-atomes >= 2.
        let mut k = k0.clone();
        let mut v = v0;
        if v0.is_none() && !g_atom && w.chars().count() >= 2 {
            let k2 = cu.canon(&wlow);
            let v2 = r.vocab.get(&k2);
            let v2_kw = v2
                .map(|e| e.shape.is_some() && e.shape.as_deref() != Some("atom"))
                .unwrap_or(false);
            if k2 != k0 && v2_kw {
                k = k2;
                v = v2;
            }
        }

        let first_upper = w.chars().next().map(is_upper).unwrap_or(false);

        // Lecture spécialisée (mot-clé, mot-unité) = point de choix : le flux « littéral » lit
        // le mot tel quel, le score tranche. ADR 2026-12-09-Feat-literal-readings-scored-not-lexed.
        if self.wstart != usize::MAX {
            let special = v.map(|e| (e.shape.is_some() && e.shape.as_deref() != Some("atom"))
                    || (e.unit_word && self.cu.allows("unit"))).unwrap_or(false);
            if special {
                let key = self.wstart;
                if let Some(l) = self.lits.as_deref_mut() {
                    l.push(key);
                }
                if self.lit_take.map(|f| f(key)).unwrap_or(false) {
                    // mot de plusieurs lettres lu littéralement = étiquette (domaine « label »,
                    // lisible seulement en indice/exposant : p_int, v_max)
                    let doms = if w.chars().count() >= 2 { Some(vec![Some("label".to_string())]) } else { None };
                    self.push(Token { kind: "atom".into(), sym: Some(w.to_string()), doms, ..Default::default() });
                    return;
                }
            }
        }

        if let Some(ge) = g {
            if ge.shape.as_deref() == Some("atom") && ge.alts.is_some() {
                self.push(Token {
                    kind: "atom".into(),
                    syms: ge.alts.clone(),
                    coh: ge.coh.clone(),
                    doms: ge.alt_domains.clone(),
                    ..Default::default()
                });
                return;
            }
            if ge.shape.as_deref() == Some("atom") {
                let sym = if first_upper { ge.upper.clone() } else { ge.lower.clone() };
                self.push(Token { kind: "atom".into(), sym, ..Default::default() });
                return;
            }
        }

        if let Some(ve) = v {
            if ve.shape.as_deref() == Some("infix") {
                let binary = self
                    .toks
                    .last()
                    .map(ends_operand)
                    .unwrap_or(false);
                if binary {
                    self.push(Token { kind: "infix".into(), sym: Some(k), spaced: sp, ..Default::default() });
                } else if ve.unary.is_some() {
                    self.push(Token { kind: "prefix".into(), sym: ve.unary.clone(), spaced: sp, ..Default::default() });
                } else if ve.cut {
                    // relation-MOT sans opérande gauche : reste INFIXE (tête-de-relation
                    // gérée par la couche chaîne / erreur), comme « = ≤ < ».
                    self.push(Token { kind: "infix".into(), sym: Some(k), spaced: sp, ..Default::default() });
                } else {
                    self.push(Token { kind: "atom".into(), sym: Some(w.to_string()), ..Default::default() });
                }
                return;
            }
            if ve.word_space && !is_space(ch(self.src, self.i as i64)) {
                self.push(Token { kind: "atom".into(), sym: Some(w.to_string()), ..Default::default() });
                return;
            }
            if ve.shape.is_some() {
                self.push(Token { kind: ve.shape.clone().unwrap(), sym: Some(k), spaced: sp, ..Default::default() });
                return;
            }
            // unités désactivées : le mot-unité retombe sur l'atome littéral
            if ve.unit_word && self.cu.allows("unit") {
                self.push(Token { kind: "atom".into(), sym: Some(w.to_string()), unit_word: true, doms: Some(vec![Some("unit".to_string())]), ..Default::default() });
                return;
            }
        }
        self.push(Token { kind: "atom".into(), sym: Some(w.to_string()), ..Default::default() });
    }

    /// `Err(c)` : caractère `c` qu'aucune règle ne lit (entrée libre).
    fn run(mut self) -> Result<Vec<Token>, char> {
        let src = self.src;
        let cu = self.cu;
        let r = reg();
        let n = src.len();
        let mut i = 0usize;
        let mut brk = 0i32;
        let mut brc = 0i32;

        'main: while i < n {
            let c = src[i];
            if is_space(c) {
                self.saw_space = true;
                i += 1;
                continue;
            }
            if c == '\\' && is_alpha(ch(src, i as i64 + 1)) {
                i += 1;
                continue;
            }
            // Indice / exposant EXACTS (marqueurs, mise en forme Word) : groupe
            // analysé à part puis émis en UN atome derrière un _ / ^ sticky.
            // Non fermé = jusqu'à la fin ; orphelin/vide = ignoré. Miroir C#.
            if c == SUB_OPEN || c == SUP_OPEN {
                let is_sub = c == SUB_OPEN;
                let close_ch = if is_sub { SUB_CLOSE } else { SUP_CLOSE };
                let close = (i + 1..n).find(|&k| src[k] == close_ch);
                let stop = close.unwrap_or(n);
                let inner: String = src[i + 1..stop].iter().collect();
                i = close.map(|k| k + 1).unwrap_or(n);
                self.emit_script(is_sub, &inner);
                continue;
            }
            if is_script_marker(c) {
                i += 1;
                continue;
            }
            // Run de caractères exposant/indice Unicode (x², x⁻¹, H₂O) = même groupe exact.
            if let Some((is_sub, _)) = script_char(c) {
                let mut inner = String::new();
                while i < n {
                    match script_char(src[i]) {
                        Some((s2, p)) if s2 == is_sub => {
                            inner.push(p);
                            i += 1;
                        }
                        _ => break,
                    }
                }
                self.emit_script(is_sub, &inner);
                continue;
            }
            // mode physique-chimie : une formule chimique bornée (H2O, Fe2+) = UN atome à lectures
            // multiples ; une particule (e-) = un atome (ADR 2026-10-16-Feat-physics-chemistry-mode)
            // Domaines chem / phys (ADR 2026-11-26-Feat-reading-domain-tags).
            if cu.allows("chem") || cu.allows("phys") {
                let (mut len, mut readings, mut doms) =
                    if cu.allows("chem") { crate::chem::scan(src, i) } else { (0, vec![], vec![]) };
                if len == 0 && cu.allows("phys") {
                    let (pl, particle) = crate::physchem::scan_particle(src, i);
                    if pl > 0 {
                        len = pl;
                        readings = vec![particle];
                        doms = vec![Some("phys".to_string())];
                    }
                }
                // lecture chimique = point de choix (clé distincte des mots)
                let mut literal = false;
                if len > 0 && self.wstart_ok() {
                    let key = i | (1usize << 30);
                    if let Some(l) = self.lits.as_deref_mut() {
                        l.push(key);
                    }
                    literal = self.lit_take.map(|f| f(key)).unwrap_or(false);
                }
                if len > 0 && !literal {
                    let tok = if readings.len() > 1 {
                        Token { kind: "atom".into(), syms: Some(readings), doms: Some(doms), ..Default::default() }
                    } else {
                        Token { kind: "atom".into(), sym: Some(readings.remove(0)), doms: Some(doms), ..Default::default() }
                    };
                    self.push(tok);
                    i += len;
                    continue;
                }
            }

            if c == '(' {
                self.push(Token { kind: "lparen".into(), ..Default::default() });
                i += 1;
                continue;
            }
            if c == ')' {
                self.push(Token { kind: "rparen".into(), ..Default::default() });
                i += 1;
                continue;
            }
            if c == '[' || c == ']' {
                let opens = !self.toks.last().map(ends_operand).unwrap_or(false);
                self.push(Token { kind: "bracket".into(), sym: Some(c.to_string()), opens, ..Default::default() });
                brk += 1;
                i += 1;
                continue;
            }
            if c == '{' {
                self.push(Token { kind: "lbrace".into(), ..Default::default() });
                brc += 1;
                i += 1;
                continue;
            }
            if c == '}' {
                self.push(Token { kind: "rbrace".into(), ..Default::default() });
                brc -= 1;
                i += 1;
                continue;
            }
            if c == '|' {
                let norm = ch(src, i as i64 + 1) == '|';
                self.push(Token {
                    kind: "bar".into(),
                    sym: Some(if norm { "norm".into() } else { "abs".into() }),
                    ..Default::default()
                });
                i += if norm { 2 } else { 1 };
                continue;
            }
            if let Some(&rank) = r.sep.get(&c) {
                self.push(Token { kind: "sep".into(), sym: Some(c.to_string()), rank, ..Default::default() });
                i += 1;
                continue;
            }

            // raccourcis grecs « @ » + lettre(s)
            if c == '@' && is_alpha(ch(src, i as i64 + 1)) {
                let at0 = i as i64;
                i += 1;
                let mut gr = String::new();
                while i < n && is_alpha(src[i]) {
                    gr.push(src[i]);
                    i += 1;
                }
                let gsp = self.spaced(at0 - 1, i as i64);
                if gr.chars().count() == 1 {
                    let g0 = gr.chars().next().unwrap();
                    let up = is_upper(g0);
                    let low = format!("@{}", g0.to_ascii_lowercase());
                    let key = cu.canon(&low);
                    if key != low {
                        let ve = &r.vocab[&key];
                        if ve.alts.is_some() {
                            let alts = if up { ve.alts_upper.clone() } else { ve.alts.clone() };
                            if let Some(a) = alts {
                                self.push(Token { kind: "atom".into(), syms: Some(a), ..Default::default() });
                                continue 'main;
                            }
                        } else if !up || ve.upper != ve.lower {
                            let sym = if up { ve.upper.clone() } else { ve.lower.clone() };
                            self.push(Token { kind: "atom".into(), sym, ..Default::default() });
                            continue 'main;
                        }
                    }
                }
                self.i = i;
                self.wstart = usize::MAX;
                self.word(&gr, gsp);
                continue 'main;
            }

            // unité COMPOSÉE juste après un nombre (5 m/s)
            let prev_num = self.toks.last().map(|t| t.num).unwrap_or(false);
            if prev_num && cu.allows("unit") {
                let mut best = String::new();
                for key in r.units_compound.keys() {
                    if key.chars().count() > best.chars().count() && starts_with_at(src, key, i) {
                        best = key.clone();
                    }
                }
                if !best.is_empty() {
                    let bl = best.chars().count();
                    self.push(Token {
                        kind: "atom".into(),
                        sym: Some(r.units_compound[&best].clone()),
                        unit_word: true,
                        doms: Some(vec![Some("unit".to_string())]),
                        ..Default::default()
                    });
                    i += bl;
                    continue;
                }
            }

            if is_alpha(c) {
                // run de lettres
                let st = i;
                let mut s = String::new();
                while i < n && is_alpha(src[i]) {
                    s.push(src[i]);
                    i += 1;
                }
                let sp = self.spaced(st as i64 - 1, i as i64);
                // mode physique-chimie : grandeur usuelle indicée en lettres (Ec → E_c)
                if cu.allows("phys") {
                    if let Some(q) = crate::physchem::quantity(&s) {
                        self.push(Token { kind: "atom".into(), sym: Some(q.clone()), doms: Some(vec![Some("phys".to_string())]), ..Default::default() });
                        continue;
                    }
                }
                let dots_len = if starts_with_at(src, "...", i) {
                    3
                } else if ch(src, i as i64) == '…' {
                    1
                } else {
                    0
                };
                if dots_len > 0 {
                    let slow = s.to_ascii_lowercase();
                    let dv = r
                        .vocab
                        .get(&cu.canon(&format!("{s}...")))
                        .or_else(|| r.vocab.get(&cu.canon(&format!("{slow}..."))));
                    if let Some(dv) = dv {
                        if dv.shape.as_deref() == Some("atom") {
                            self.push(Token { kind: "atom".into(), sym: dv.lower.clone(), ..Default::default() });
                            i += dots_len;
                            continue;
                        }
                    }
                }
                let slow = s.to_ascii_lowercase();
                // un mot-unité seul ne compte pas comme « connu » quand les unités sont désactivées
                let in_vocab = |key: &str| {
                    r.vocab.get(key).map(|e| cu.allows("unit") || !(e.unit_word && e.shape.is_none())).unwrap_or(false)
                };
                let known = in_vocab(&cu.canon(&s))
                    || r.vocab.get(&slow).map(|e| e.shape.as_deref() == Some("atom")).unwrap_or(false)
                    || (s.chars().count() >= 2 && in_vocab(&cu.canon(&slow)));
                if !known {
                    let pieces = decompose(&s);
                    let any_split = pieces.len() >= 2 && pieces.iter().any(|p| r.splittable.contains(p));
                    if any_split {
                        if let Some(runs) = self.runs.as_deref_mut() {
                            runs.push(st);
                        }
                        let take = match &self.choices {
                            Some(f) => f(st),
                            None => true,
                        };
                        if take {
                            self.i = i;
                            // morceaux d'un découpage du moteur : pas de lecture littérale
                            // (le littéral porte sur ce qui a été TAPÉ, = le flux non découpé)
                            for kk in 0..pieces.len() {
                                let piece = pieces[kk].clone();
                                self.wstart = usize::MAX;
                                self.word(&piece, kk == 0 && sp);
                            }
                            continue 'main;
                        }
                    }
                }
                self.i = i;
                self.wstart = st;
                self.word(&s, sp);
                continue 'main;
            }

            if is_digit(c) {
                // run de chiffres
                let mut s = String::new();
                while i < n && is_digit(src[i]) {
                    s.push(src[i]);
                    i += 1;
                }
                let cn = ch(src, i as i64);
                let mut integer = true;
                if cu.decimals_in.contains(&cn)
                    && !(cn == ',' && brc > 0)
                    && is_digit(ch(src, i as i64 + 1))
                {
                    integer = false;
                    i += 1;
                    s.push_str(&cu.decimal_tex);
                    while i < n && is_digit(src[i]) {
                        s.push(src[i]);
                        i += 1;
                    }
                }
                // « 2,5×103 » : 103 se lit AUSSI 10³ (notation scientifique sans
                // exposant). Le nombre reste la 1re lecture. Miroir C#.
                if s.len() >= 3 && s.starts_with("10") && !s[2..].starts_with('0') && integer && self.sci_lead(self.toks.len()) {
                    let pow = format!("10^{{{}}}", &s[2..]);
                    self.push(Token { kind: "atom".into(), syms: Some(vec![s, pow]), num: true, ..Default::default() });
                } else {
                    self.push(Token { kind: "atom".into(), sym: Some(s), num: true, ..Default::default() });
                }
                continue;
            }

            // opérateur infixe / postfixe / symbole-atome : PLUS-LONG-MATCH (3,2,1)
            let mut matched = false;
            for length in [3usize, 2, 1] {
                if i + length > n {
                    continue;
                }
                let op: String = src[i..i + length].iter().collect();
                let v = match r.vocab.get(&op) {
                    Some(v) => v,
                    None => continue,
                };
                let shape = v.shape.as_deref();
                if !matches!(shape, Some("infix") | Some("postfix") | Some("atom") | Some("prefix")) {
                    continue;
                }
                // symbole-préfixe (« √ ») : comme un mot-préfixe (sqrt).
                if shape == Some("prefix") {
                    let sp = self.spaced(i as i64 - 1, (i + length) as i64);
                    self.push(Token { kind: "prefix".into(), sym: Some(op), spaced: sp, ..Default::default() });
                    i += length;
                    matched = true;
                    break;
                }
                if shape == Some("atom") {
                    self.push(Token { kind: "atom".into(), sym: v.lower.clone(), ..Default::default() });
                    i += length;
                    matched = true;
                    break;
                }
                if shape == Some("postfix") {
                    self.push(Token { kind: "postfix".into(), sym: Some(op), ..Default::default() });
                    i += length;
                    matched = true;
                    break;
                }
                let binary = self
                    .toks
                    .last()
                    .map(ends_operand)
                    .unwrap_or(false);
                let after = ch(src, (i + length) as i64);
                let detached_r = is_space(after) || matches!(after, ')' | ']' | ',' | ';');
                if length == 1 && v.post_sign.is_some() && binary && !self.saw_space && detached_r {
                    self.push(Token {
                        kind: "infix".into(),
                        sym: Some(r.role["sup"].clone()),
                        sticky: true,
                        sign_sup: true,
                        ..Default::default()
                    });
                    self.push(Token { kind: "atom".into(), sym: v.post_sign.clone(), ..Default::default() });
                } else if length == 1 && v.unary.is_some() && !binary {
                    self.push(Token {
                        kind: "prefix".into(),
                        sym: v.unary.clone(),
                        spaced: self.spaced(i as i64 - 1, i as i64 + 1),
                        ..Default::default()
                    });
                } else if v.alts.is_some() {
                    self.push(Token {
                        kind: "infix".into(),
                        syms: v.alts.clone(),
                        spaced: self.spaced(i as i64 - 1, (i + length) as i64),
                        ..Default::default()
                    });
                } else if v.sci_alt.is_some() && self.sci_context(i + length) {
                    self.push(Token {
                        kind: "infix".into(),
                        syms: Some(vec![v.sci_alt.clone().unwrap(), op]),
                        spaced: self.spaced(i as i64 - 1, (i + length) as i64),
                        ..Default::default()
                    });
                } else {
                    self.push(Token {
                        kind: "infix".into(),
                        sym: Some(op),
                        spaced: self.spaced(i as i64 - 1, (i + length) as i64),
                        ..Default::default()
                    });
                }
                i += length;
                matched = true;
                break;
            }
            if matched {
                continue;
            }
            return Err(c);
        }

        // saisie en cours : fermer VIRTUELLEMENT les ( non fermées
        let mut depth = 0i32;
        for t in &self.toks {
            depth += match t.kind.as_str() {
                "lparen" => 1,
                "rparen" => -1,
                _ => 0,
            };
        }
        while depth > 0 {
            self.toks.push(Token { kind: "rparen".into(), virtual_: true, ..Default::default() });
            depth -= 1;
        }
        if brk % 2 == 1 {
            self.toks
                .push(Token { kind: "bracket".into(), sym: Some("]".into()), virtual_: true, ..Default::default() });
        }

        Ok(juxtapose(self.toks, self.cu.allows("phys")))
    }
}

/// Contrat d'entrée « indice / exposant exacts » (ADR 2026-10-14-Feat-word-
/// subscript-superscript-format) : marqueurs d'usage privé posés par un hôte
/// qui connaît la mise en forme. Miroir de `ScriptMarkers` (C#).
pub const SUB_OPEN: char = '\u{E000}';
pub const SUB_CLOSE: char = '\u{E001}';
pub const SUP_OPEN: char = '\u{E002}';
pub const SUP_CLOSE: char = '\u{E003}';

pub fn is_script_marker(c: char) -> bool {
    (SUB_OPEN..=SUP_CLOSE).contains(&c)
}

// Caractères exposant / indice Unicode (², ⁻¹, ₂) : même sens qu'une mise en
// forme Word → même chemin que les marqueurs. Miroir C# ScriptMarkers.TryScriptChar.
const SUP_CHARS: &str = "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ";
const SUB_CHARS: &str = "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₙ";
const PLAIN_CHARS: &str = "0123456789+-=()n";

/// Caractère exposant/indice Unicode → (indice ?, caractère simple).
pub fn script_char(c: char) -> Option<(bool, char)> {
    let plain = |k: usize| PLAIN_CHARS.chars().nth(k).unwrap();
    if let Some(k) = SUP_CHARS.chars().position(|x| x == c) {
        return Some((false, plain(k)));
    }
    SUB_CHARS.chars().position(|x| x == c).map(|k| (true, plain(k)))
}

/// Contenu d'un groupe exact → meilleure lecture du moteur (marqueurs internes
/// retirés) ; illisible → texte brut, vide → "".
fn script_group_latex(inner: &str, cu: &Culture) -> String {
    let text: String = inner.chars().filter(|c| !is_script_marker(*c)).collect();
    let text = text.trim().to_string();
    if text.is_empty() {
        return text;
    }
    let r = crate::engine::analyze(&text, Some(cu));
    if r.decision != "erreur" {
        if let Some(c) = r.ranked.first() {
            return c.latex.clone();
        }
    }
    text
}

fn cat(t: Option<&Token>) -> Option<&'static str> {
    let t = t?;
    if t.kind == "atom" {
        if t.unit_word {
            return Some("unit");
        }
        let all_digits = t
            .sym
            .as_deref()
            .map(|s| !s.is_empty() && s.chars().all(is_digit))
            .unwrap_or(false);
        return Some(if t.num || all_digits { "num" } else { "name" });
    }
    Some(match t.kind.as_str() {
        "lparen" => "open",
        "rparen" => "close",
        "postfix" => "post",
        "prefix" => "func",
        "nary" => "func",
        _ => "op",
    })
}

fn juxtapose(toks: Vec<Token>, physchem: bool) -> Vec<Token> {
    let r = reg();
    let script_order = if physchem { Some(crate::physchem::ScriptOrder::new(&toks)) } else { None };
    let mut out: Vec<Token> = Vec::new();
    for idx in 0..toks.len() {
        let l = &toks[idx];
        let rr = toks.get(idx + 1);
        out.push(l.clone());
        let rtok = match rr {
            Some(t) => t,
            None => continue,
        };
        let lc = cat(Some(l));
        let rc = cat(Some(rtok));
        let mut rule: Option<&Join> = None;
        for j in JOIN {
            let lm = lc.map(|x| j.left.contains(&x)).unwrap_or(false);
            let rm = rc.map(|x| j.right.contains(&x)).unwrap_or(false);
            if lm && rm {
                rule = Some(j);
                break;
            }
        }
        let rule = match rule {
            Some(r) => r,
            None => continue,
        };
        if rtok.space_before && !rule.cross {
            continue;
        }
        let mut syms: Vec<String> = rule
            .roles
            .iter()
            .filter_map(|role| r.role.get(*role).cloned())
            .collect();
        if syms.is_empty() {
            continue;
        }
        // mode physique-chimie : indice et puissance, ordonnés (v0 → v₀ puis v⁰)
        let ordered = match (&script_order, rule.physchem_alt) {
            (Some(o), true) => o.order(&toks, idx, lc == Some("unit")),
            _ => None,
        };
        let ranked = ordered.is_some();
        if let Some(o) = ordered {
            syms = o;
        }
        let mut t = Token {
            kind: "infix".into(),
            spaced: rule.cross && rtok.space_before,
            ..Default::default()
        };
        if syms.len() > 1 {
            t.syms = Some(syms);
        } else {
            t.sym = Some(syms.into_iter().next().unwrap());
        }
        if rule.roles.contains(&"implicit") || rule.roles.contains(&"apply") {
            t.implicit = true;
        }
        if rule.sticky {
            t.sticky = true;
        }
        t.ranked = ranked;
        out.push(t);
    }
    mark_point_opens(&mut out);
    out
}

/// « ( » collée à une lettre MAJUSCULE seule (via la jonction implicite) : ouvre peut-être
/// des coordonnées de point B(1;18). Marqué ici car la segmentation coupe à la jonction
/// et le parseur ne voit plus la lettre. ADR 2026-11-03-Feat-semicolon-points-and-sets.
fn mark_point_opens(toks: &mut [Token]) {
    for k in 2..toks.len() {
        let hit = {
            let (p, j, a) = (&toks[k], &toks[k - 1], &toks[k - 2]);
            p.kind == "lparen"
                && !p.space_before
                && j.kind == "infix"
                && j.implicit
                && a.typed_upper_letter()
        };
        if hit {
            toks[k].point_open = true;
        }
    }
}

fn lex(
    src: &[char],
    cu: &Culture,
    choices: Option<&dyn Fn(usize) -> bool>,
    runs_out: Option<&mut Vec<usize>>,
) -> Result<Vec<Token>, char> {
    lex_lit(src, cu, choices, runs_out, None, None)
}

fn lex_lit(
    src: &[char],
    cu: &Culture,
    choices: Option<&dyn Fn(usize) -> bool>,
    runs_out: Option<&mut Vec<usize>>,
    lit_take: Option<&dyn Fn(usize) -> bool>,
    lits: Option<&mut Vec<usize>>,
) -> Result<Vec<Token>, char> {
    let lx = Lex {
        src,
        cu,
        toks: Vec::new(),
        saw_space: false,
        i: 0,
        choices,
        runs: runs_out,
        lit_take,
        lits,
        wstart: usize::MAX,
    };
    lx.run()
}

/// Plafond de points de choix littéraux par flux (2^n flux en plus) ; au-delà, seul le flux
/// spécialisé. Miroir C# LitCap.
const LIT_CAP: usize = 3;

/// Flux de découpe × lectures littérales : (jetons, découpes, littéraux). Miroir C#
/// LexStreams. ADR 2026-12-09-Feat-literal-readings-scored-not-lexed.
pub fn try_lex_streams(src: &str, cu: &Culture) -> Result<Vec<(Vec<Token>, usize, usize)>, char> {
    let chars: Vec<char> = src.chars().collect();
    let mut out = Vec::new();
    for (toks, splits) in try_lex_all(src, cu)? {
        out.push((toks, splits, 0));
    }
    // les flux de découpe sont rejoués avec les choix littéraux
    let mut runs: Vec<usize> = Vec::new();
    let never = |_st: usize| false;
    lex(&chars, cu, Some(&never), Some(&mut runs))?;
    let nrun = runs.len();
    let split_masks: Vec<Option<u32>> = if nrun == 0 {
        vec![None]
    } else if nrun > SPLIT_CAP {
        vec![Some(u32::MAX), None]
    } else {
        (0u32..(1u32 << nrun)).map(Some).collect()
    };
    for sm in split_masks {
        let f = |st: usize| -> bool {
            match sm {
                None => false,
                Some(u32::MAX) => true,
                Some(m) => runs.iter().position(|&x| x == st).map(|b| (m & (1u32 << b)) != 0).unwrap_or(false),
            }
        };
        let splits = match sm {
            None => 0,
            Some(u32::MAX) => nrun,
            Some(m) => m.count_ones() as usize,
        };
        let mut lits: Vec<usize> = Vec::new();
        let no_lit = |_k: usize| false;
        lex_lit(&chars, cu, Some(&f), None, Some(&no_lit), Some(&mut lits))?;
        let mut seen = std::collections::HashSet::new();
        lits.retain(|k| seen.insert(*k));
        let nl = lits.len();
        if nl == 0 || nl > LIT_CAP {
            continue;
        }
        for lm in 1u32..(1u32 << nl) {
            let take = |k: usize| lits.iter().position(|&x| x == k).map(|b| (lm & (1u32 << b)) != 0).unwrap_or(false);
            let toks = lex_lit(&chars, cu, Some(&f), None, Some(&take), None)?;
            out.push((toks, splits, lm.count_ones() as usize));
        }
    }
    Ok(out)
}

/// Tous les flux de découpe (multiplexage des runs splittables). Un caractère
/// inattendu (entrée libre) fait PANIQUER, comme le C# lève une exception : les
/// appelants natifs le rattrapent (catch_unwind). Qui ne peut pas rattraper un
/// panic (WASM : c'est un trap) passe par `try_lex_all` / `engine::try_analyze`.
pub fn lex_all(src: &str, cu: &Culture) -> Vec<(Vec<Token>, usize)> {
    try_lex_all(src, cu).unwrap_or_else(|c| panic!("caractère inattendu: {c}"))
}

/// `lex_all` sans panic : `Err(c)` sur le caractère `c` qu'aucune règle ne lit.
pub fn try_lex_all(src: &str, cu: &Culture) -> Result<Vec<(Vec<Token>, usize)>, char> {
    let chars: Vec<char> = src.chars().collect();
    let mut runs: Vec<usize> = Vec::new();
    let never = |_st: usize| false;
    let whole = lex(&chars, cu, Some(&never), Some(&mut runs))?;
    let nrun = runs.len();
    if nrun == 0 {
        return Ok(vec![(whole, 0)]);
    }
    if nrun > SPLIT_CAP {
        let always = |_st: usize| true;
        return Ok(vec![(lex(&chars, cu, Some(&always), None)?, nrun), (whole, 0)]);
    }
    let mut out: Vec<(Vec<Token>, usize)> = Vec::new();
    for m in 0u32..(1u32 << nrun) {
        let f = |st: usize| -> bool {
            let bit = runs.iter().position(|&x| x == st).unwrap();
            (m & (1u32 << bit)) != 0
        };
        out.push((lex(&chars, cu, Some(&f), None)?, (m.count_ones()) as usize));
    }
    Ok(out)
}
