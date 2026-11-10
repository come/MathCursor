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

//! LaTeX du moteur → StarMath (format formule de LibreOffice Math).
//!
//! Frère de `serialization/…/LatexToOmml.cs` : Word convertit le LaTeX du moteur
//! en OMML, LibreOffice le convertit en StarMath. Le StarMath n'a donc PAS de
//! rendu propre : parenthèses, groupement et nouveaux symboles suivent le LaTeX
//! (ADR 2026-11-10-Refactor-starmath-from-latex).
//!
//! Couvre le dialecte que le moteur émet (gabarits de `symbols.json`, hooks de
//! `vocab.rs`, chimie, unités). Une commande inconnue est recopiée telle quelle,
//! avec son `\` : le gate `tests/starmath_gate.rs` la signale.
//!
//! Pièges StarMath traités ici :
//!   - un mot-clé inconnu ne fait PAS d'erreur, il s'affiche comme une variable
//!     → mots-clés vérifiés par `adapter-libreoffice/tools/starmath_check.py` ;
//!   - deux lettres collées forment UN identifiant qui peut être un mot-clé
//!     (`in`, `or`) → une lettre = un terme ;
//!   - les crochets doivent être appariés → paires cherchées, sinon texte ;
//!   - un opérateur binaire veut ses deux opérandes → charge en exposant et
//!     relation en tête de formule traitées à part.

const GREEK: &[&str] = &[
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta", "vartheta",
    "iota", "kappa", "lambda", "mu", "nu", "xi", "omicron", "pi", "varpi", "rho", "varrho", "sigma",
    "varsigma", "tau", "upsilon", "phi", "varphi", "chi", "psi", "omega",
];

/// Relations StarMath : en tête de formule, il leur faut un opérande gauche.
const RELATIONS: &[&str] = &[
    "=", "<", ">", "<=", ">=", "<>", "approx", "sim", "equiv", "≅", "prop", "in", "notin", "subset",
    "subseteq", "supset", "supseteq", "nsubset", "drarrow", "dlrarrow", "rightarrow", "↦",
];

/// Commande sans argument → StarMath (None = inconnue).
fn simple(name: &str) -> Option<String> {
    let lower = name.to_ascii_lowercase();
    if GREEK.contains(&lower.as_str()) {
        let upper = name.chars().next().map(|c| c.is_ascii_uppercase()).unwrap_or(false);
        return Some(format!("%{}", if upper { name.to_ascii_uppercase() } else { name.to_string() }));
    }
    let s = match name {
        "cdot" => "cdot", "times" => "times", "div" => "div", "ast" => "*",
        "pm" => "+-", "mp" => "-+",
        "leq" | "le" => "<=", "geq" | "ge" => ">=", "neq" | "ne" => "<>",
        "approx" => "approx", "sim" => "sim", "equiv" => "equiv", "cong" => "≅", "propto" => "prop",
        "in" => "in", "notin" => "notin",
        "subset" => "subset", "subseteq" => "subseteq", "supset" => "supset", "supseteq" => "supseteq",
        "cup" => "union", "cap" => "intersection", "setminus" => "setminus",
        "emptyset" | "varnothing" => "emptyset", "infty" => "infinity",
        "to" | "rightarrow" => "rightarrow", "mapsto" => "↦",
        "Rightarrow" | "implies" => "drarrow", "Leftrightarrow" | "iff" => "dlrarrow",
        "forall" => "forall", "exists" => "exists", "nexists" => "notexists",
        "neg" | "lnot" => "neg", "wedge" | "land" => "and", "vee" | "lor" => "or",
        "partial" => "partial", "nabla" => "nabla",
        "ldots" | "dots" => "dotslow", "cdots" => "dotsaxis", "vdots" => "dotsvert", "ddots" => "dotsdown",
        "circ" => "circ", "perp" => "ortho", "parallel" => "parallel", "mid" => "divides",
        "colon" => ":", "bmod" => "nitalic mod",
        "langle" => "langle", "rangle" => "rangle",
        "lfloor" => "lfloor", "rfloor" => "rfloor", "lceil" => "lceil", "rceil" => "rceil",
        "sum" => "sum", "prod" => "prod", "int" => "int", "iint" => "iint", "iiint" => "iiint", "lim" => "lim",
        "sin" => "sin", "cos" => "cos", "tan" => "tan",
        "arcsin" => "arcsin", "arccos" => "arccos", "arctan" => "arctan",
        "sinh" => "sinh", "cosh" => "cosh", "tanh" => "tanh", "coth" => "coth",
        "ln" => "ln", "log" => "log", "exp" => "exp",
        // noms de fonction sans mot-clé StarMath fiable (`func Re` sortirait « re »).
        "arg" => "\"arg\"", "det" => "\"det\"", "dim" => "\"dim\"",
        "square" => "<?>",
        "quad" | "qquad" => "~",
        _ => return None,
    };
    Some(s.to_string())
}

fn is_bigop(item: &str) -> bool {
    matches!(item, "sum" | "prod" | "int" | "iint" | "iiint" | "lim")
}

/// Contenu « haut » : la parenthèse qui l'entoure s'étire (`left ( … right )`),
/// comme la règle Word (ADR 2026-11-06-Feat-stretchy-parens-around-tall-content).
fn is_tall(body: &str) -> bool {
    body.contains(" over ")
        || body.contains("matrix{")
        || body
            .split(|c: char| !c.is_ascii_alphabetic())
            .any(|w| matches!(w, "sqrt" | "nroot" | "sum" | "prod" | "int" | "iint" | "iiint" | "lim" | "binom"))
}

#[derive(Clone, Copy, PartialEq)]
enum Stop {
    End,
    /// jusqu'au `\right` apparié (consommé, délimiteur laissé à l'appelant).
    Right,
    /// jusqu'à la `)` appariée (consommée).
    Paren,
}

struct P {
    c: Vec<char>,
    i: usize,
}

impl P {
    fn new(src: &str) -> P {
        P { c: src.replace("{,}", ",").chars().collect(), i: 0 }
    }

    fn peek(&self) -> Option<char> {
        self.c.get(self.i).copied()
    }

    fn skip_ws(&mut self) {
        while self.peek().map(|c| c.is_whitespace()).unwrap_or(false) {
            self.i += 1;
        }
    }

    /// Nom de commande après un `\` déjà consommé : lettres, ou UN symbole.
    fn command(&mut self) -> String {
        let start = self.i;
        while self.peek().map(|c| c.is_ascii_alphabetic()).unwrap_or(false) {
            self.i += 1;
        }
        if self.i == start && self.i < self.c.len() {
            self.i += 1;
        }
        self.c[start..self.i].iter().collect()
    }

    /// Texte BRUT du prochain argument : `{…}` (sans les accolades), `\cmd`, ou un
    /// caractère.
    fn raw_arg(&mut self) -> String {
        self.skip_ws();
        match self.peek() {
            Some('{') => {
                self.i += 1;
                let start = self.i;
                let mut depth = 1;
                while self.i < self.c.len() {
                    match self.c[self.i] {
                        '\\' => self.i += 1, // \{ \} ne comptent pas
                        '{' => depth += 1,
                        '}' => {
                            depth -= 1;
                            if depth == 0 {
                                break;
                            }
                        }
                        _ => {}
                    }
                    self.i += 1;
                }
                let end = self.i.min(self.c.len());
                let inner: String = self.c[start..end].iter().collect();
                self.i = (end + 1).min(self.c.len());
                inner
            }
            Some('\\') => {
                self.i += 1;
                format!("\\{}", self.command())
            }
            Some(ch) => {
                self.i += 1;
                ch.to_string()
            }
            None => String::new(),
        }
    }

    fn arg(&mut self) -> String {
        let raw = self.raw_arg();
        convert(&raw)
    }

    /// Délimiteur après \left / \right.
    fn delimiter(&mut self, left: bool) -> String {
        self.skip_ws();
        let raw = match self.peek() {
            Some('\\') => {
                self.i += 1;
                format!("\\{}", self.command())
            }
            Some(ch) => {
                self.i += 1;
                ch.to_string()
            }
            None => String::new(),
        };
        match raw.as_str() {
            "\\{" => "lbrace".into(),
            "\\}" => "rbrace".into(),
            "\\|" => if left { "ldline".into() } else { "rdline".into() },
            "|" => if left { "lline".into() } else { "rline".into() },
            "." => "none".into(),
            "\\langle" | "\\rangle" | "\\lfloor" | "\\rfloor" | "\\lceil" | "\\rceil" => raw[1..].to_string(),
            _ => raw,
        }
    }

    /// Une `)` ferme-t-elle la `(` en `self.i` ? (parenthèses nues seulement).
    fn paren_closes(&self) -> bool {
        let mut depth = 0;
        let mut k = self.i;
        while k < self.c.len() {
            match self.c[k] {
                '\\' => k += 1,
                '(' => depth += 1,
                ')' => {
                    depth -= 1;
                    if depth == 0 {
                        return true;
                    }
                }
                _ => {}
            }
            k += 1;
        }
        false
    }

    /// Crochet partenaire du crochet en `self.i` (intervalle : `[a;b]`, `]a;b[`…) :
    /// prochain `[`/`]` au même niveau d'accolades et de parenthèses.
    fn bracket_partner(&self) -> Option<usize> {
        let mut depth = 0;
        let mut k = self.i + 1;
        while k < self.c.len() {
            match self.c[k] {
                '\\' => k += 1,
                '{' | '(' => depth += 1,
                '}' | ')' => {
                    depth -= 1;
                    if depth < 0 {
                        return None;
                    }
                }
                '[' | ']' if depth == 0 => return Some(k),
                _ => {}
            }
            k += 1;
        }
        None
    }

    /// `\begin{env} … \end{env}` (le `\begin` est déjà consommé).
    fn environment(&mut self) -> String {
        let env = self.raw_arg();
        let close: Vec<char> = format!("\\end{{{env}}}").chars().collect();
        let start = self.i;
        let mut end = self.c.len();
        let mut k = start;
        while k + close.len() <= self.c.len() {
            if self.c[k..k + close.len()] == close[..] {
                end = k;
                break;
            }
            k += 1;
        }
        let body: Vec<char> = self.c[start..end].to_vec();
        self.i = (end + close.len()).min(self.c.len());

        let (open, shut) = match env.as_str() {
            "pmatrix" => ("left ( ", " right )"),
            "bmatrix" => ("left [ ", " right ]"),
            "vmatrix" => ("left lline ", " right rline"),
            "matrix" => ("", ""),
            "cases" => ("left lbrace ", " right none"),
            _ => return format!("\\begin{{{env}}}"),
        };
        // lignes au `\\`, cellules au `&`, hors accolades.
        let mut rows: Vec<Vec<String>> = vec![vec![String::new()]];
        let mut depth = 0;
        let mut k = 0;
        while k < body.len() {
            let ch = body[k];
            if ch == '\\' && k + 1 < body.len() {
                if body[k + 1] == '\\' && depth == 0 {
                    rows.push(vec![String::new()]);
                } else {
                    let cell = rows.last_mut().unwrap().last_mut().unwrap();
                    cell.push(ch);
                    cell.push(body[k + 1]);
                }
                k += 2;
                continue;
            }
            match ch {
                '{' => depth += 1,
                '}' => depth -= 1,
                _ => {}
            }
            if ch == '&' && depth == 0 {
                rows.last_mut().unwrap().push(String::new());
            } else {
                rows.last_mut().unwrap().last_mut().unwrap().push(ch);
            }
            k += 1;
        }
        let align = if env == "cases" { "alignl " } else { "" };
        let body_sm = rows
            .iter()
            .map(|row| {
                row.iter()
                    .map(|cell| {
                        let s = latex_to_starmath(cell);
                        if s.is_empty() { format!("{align}{{}}") } else { format!("{align}{{{s}}}") }
                    })
                    .collect::<Vec<_>>()
                    .join(" # ")
            })
            .collect::<Vec<_>>()
            .join(" ## ");
        format!("{open}matrix{{ {body_sm} }}{shut}")
    }

    fn items(&mut self, stop: Stop) -> Vec<String> {
        let mut out: Vec<String> = Vec::new();
        let mut bigop = false;
        // le dernier terme porte déjà un indice/exposant : le suivant s'empile dessus.
        let mut scripted = false;
        while let Some(ch) = self.peek() {
            if ch.is_whitespace() {
                self.i += 1;
                continue;
            }
            if ch == '_' || ch == '^' {
                self.i += 1;
                let raw = self.raw_arg();
                let body = script_body(&raw);
                if bigop {
                    out.push(format!("{} {{{}}}", if ch == '_' { "from" } else { "to" }, body));
                } else {
                    match out.last_mut() {
                        Some(last) => {
                            let grouped = last.starts_with('{') && last.ends_with('}');
                            if !scripted && !grouped && last.contains(' ') {
                                *last = format!("{{{last}}}");
                            }
                            last.push_str(&format!("{ch}{{{body}}}"));
                        }
                        None => out.push(format!("{{}}{ch}{{{body}}}")),
                    }
                    scripted = true;
                }
                continue;
            }
            scripted = false;
            if ch == '{' {
                let raw = self.raw_arg();
                out.push(format!("{{{}}}", convert_bare(&raw)));
                bigop = false;
                continue;
            }
            if ch == '(' {
                if self.paren_closes() {
                    self.i += 1;
                    let inner = self.items(Stop::Paren);
                    let body = if inner.is_empty() { "{}".to_string() } else { inner.join(" ") };
                    out.push(if is_tall(&body) {
                        format!("left ( {body} right )")
                    } else {
                        format!("( {body} )")
                    });
                } else {
                    self.i += 1;
                    out.push("\"(\"".to_string());
                }
                bigop = false;
                continue;
            }
            if ch == ')' {
                self.i += 1;
                if stop == Stop::Paren {
                    return out;
                }
                out.push("\")\"".to_string());
                continue;
            }
            if ch == '[' || ch == ']' {
                match self.bracket_partner() {
                    Some(j) => {
                        let inner: String = self.c[self.i + 1..j].iter().collect();
                        let shut = self.c[j];
                        self.i = j + 1;
                        out.push(format!("left {ch} {} right {shut}", convert_bare(&inner)));
                    }
                    None => {
                        self.i += 1;
                        out.push(format!("\"{ch}\""));
                    }
                }
                bigop = false;
                continue;
            }
            if ch == '\\' {
                self.i += 1;
                let name = self.command();
                let item = match name.as_str() {
                    "right" if stop == Stop::Right => return out,
                    "left" => {
                        let open = self.delimiter(true);
                        let inner = self.items(Stop::Right).join(" ");
                        let shut = self.delimiter(false);
                        format!("left {open} {} right {shut}", if inner.is_empty() { "{}" } else { &inner })
                    }
                    "begin" => self.environment(),
                    "frac" | "dfrac" | "tfrac" => {
                        let (a, b) = (self.arg(), self.arg());
                        format!("{{{{{a}}} over {{{b}}}}}")
                    }
                    "binom" => {
                        let (a, b) = (self.arg(), self.arg());
                        format!("binom {{{a}}} {{{b}}}")
                    }
                    "sqrt" => {
                        self.skip_ws();
                        if self.peek() == Some('[') {
                            self.i += 1;
                            let start = self.i;
                            while self.peek().map(|c| c != ']').unwrap_or(false) {
                                self.i += 1;
                            }
                            let n: String = self.c[start..self.i].iter().collect();
                            self.i = (self.i + 1).min(self.c.len());
                            format!("nroot {{{}}} {{{}}}", convert_bare(&n), self.arg())
                        } else {
                            format!("sqrt {{{}}}", self.arg())
                        }
                    }
                    "mathrm" | "text" | "textrm" | "operatorname" => {
                        let raw = self.raw_arg().replace("\\mu ", "µ");
                        if raw.contains(['\\', '"', '^', '_']) {
                            format!("nitalic {{{}}}", convert_bare(&raw))
                        } else {
                            format!("\"{raw}\"")
                        }
                    }
                    "mathbb" => {
                        let raw = self.raw_arg();
                        if matches!(raw.as_str(), "N" | "Z" | "Q" | "R" | "C") {
                            format!("set{raw}")
                        } else {
                            format!("\\mathbb{{{raw}}}")
                        }
                    }
                    "mathbin" => {
                        let raw = self.raw_arg();
                        let bare: String = raw.replace("\\!", "").split_whitespace().collect();
                        if bare == "//" { "parallel".to_string() } else { convert(&raw) }
                    }
                    "not" => {
                        self.skip_ws();
                        let save = self.i;
                        let next = self.raw_arg();
                        match next.as_str() {
                            "\\subset" => "nsubset".to_string(),
                            "\\subseteq" => "nsubseteq".to_string(),
                            "\\in" => "notin".to_string(),
                            "\\exists" => "notexists".to_string(),
                            "=" => "<>".to_string(),
                            _ => {
                                self.i = save;
                                "\\not".to_string()
                            }
                        }
                    }
                    "vec" => format!("vec {{{}}}", self.arg()),
                    "overrightarrow" => format!("widevec {{{}}}", self.arg()),
                    "overline" | "bar" => format!("overline {{{}}}", self.arg()),
                    "hat" => format!("hat {{{}}}", self.arg()),
                    "widehat" => format!("widehat {{{}}}", self.arg()),
                    "{" => "lbrace".to_string(),
                    "}" => "rbrace".to_string(),
                    "%" => "\"%\"".to_string(),
                    "," | ":" | ";" | " " => "`".to_string(),
                    "!" => String::new(),
                    other => simple(other).unwrap_or_else(|| format!("\\{other}")),
                };
                bigop = is_bigop(&item);
                if !item.is_empty() {
                    out.push(item);
                }
                continue;
            }
            // nombre (chiffres, virgule ou point décimal interne) ; sinon UN caractère :
            // deux lettres collées seraient un seul identifiant StarMath, parfois un
            // mot-clé (`in`, `or`).
            let start = self.i;
            if ch.is_ascii_digit() {
                while self
                    .peek()
                    .map(|c| c.is_ascii_digit() || ((c == ',' || c == '.') && self.digit_after()))
                    .unwrap_or(false)
                {
                    self.i += 1;
                }
            } else {
                self.i += 1;
            }
            let word: String = self.c[start..self.i].iter().collect();
            out.push(if word == "|" { "\"|\"".to_string() } else { word });
            bigop = false;
        }
        out
    }

    // virgule/point entre deux chiffres (2,5) : reste dans le nombre.
    fn digit_after(&self) -> bool {
        self.c.get(self.i + 1).map(|c| c.is_ascii_digit()).unwrap_or(false)
    }
}

/// Contenu d'un indice/exposant. Un signe ou une étoile seuls (charge `2-`, `ℝ^*`,
/// `ℝ^+`) ne sont pas une expression : StarMath attendrait un opérande → texte,
/// avec le vrai signe moins.
fn script_body(raw: &str) -> String {
    let star = raw.trim().replace("\\ast", "*");
    let t = star.trim();
    let sign = t.chars().last().map(|c| matches!(c, '+' | '-' | '*')).unwrap_or(false);
    if sign && t[..t.len() - 1].chars().all(|c| c.is_ascii_digit()) {
        return format!("\"{}\"", t.replace('-', "−"));
    }
    let body = convert_bare(raw);
    if body.is_empty() { "{}".to_string() } else { body }
}

/// Fragment → StarMath, termes séparés par des espaces (pas d'accolades autour).
pub fn convert_bare(latex: &str) -> String {
    P::new(latex).items(Stop::End).join(" ")
}

/// Fragment → UN opérande StarMath (entre accolades s'il fait plus d'un terme).
pub fn convert(latex: &str) -> String {
    let items = P::new(latex).items(Stop::End);
    match items.len() {
        0 => "{}".to_string(),
        1 => items.into_iter().next().unwrap(),
        _ => format!("{{{}}}", items.join(" ")),
    }
}

/// Formule LaTeX complète → StarMath (entrée publique).
pub fn latex_to_starmath(latex: &str) -> String {
    let items = P::new(latex).items(Stop::End);
    let lead = items.first().map(|f| RELATIONS.contains(&f.as_str())).unwrap_or(false);
    let body = items.join(" ");
    // relation en tête (« = 2x ») : opérande gauche fantôme, sinon glyphe d'erreur.
    if lead { format!("{{}} {body}") } else { body }
}

#[cfg(test)]
mod tests {
    use super::{convert, latex_to_starmath as l2s};

    #[test]
    fn parentheses_follow_latex() {
        assert_eq!(l2s("(x+1)^{2}"), "{( x + 1 )}^{2}");
        assert_eq!(l2s("-(x+1)"), "- ( x + 1 )");
        assert_eq!(l2s("\\cos(x)"), "cos ( x )");
        // contenu haut : la parenthèse s'étire, comme dans Word.
        assert_eq!(l2s("(\\frac{1}{x}+1)"), "left ( {{1} over {x}} + 1 right )");
        // parenthèse orpheline : texte, jamais un crochet StarMath non apparié.
        assert_eq!(l2s("(x"), "\"(\" x");
    }

    #[test]
    fn letters_are_separate_terms() {
        // « in » collé serait le mot-clé StarMath d'appartenance.
        assert_eq!(l2s("2in"), "2 i n");
        assert_eq!(l2s("2{,}5x"), "2,5 x");
    }

    #[test]
    fn intervals_and_sets() {
        assert_eq!(l2s("]0;1["), "left ] 0 ; 1 right [");
        assert_eq!(l2s("[0;1]\\cup[2;3]"), "left [ 0 ; 1 right ] union left [ 2 ; 3 right ]");
        assert_eq!(l2s("\\{1;3\\}"), "lbrace 1 ; 3 rbrace");
    }

    #[test]
    fn matrices() {
        assert_eq!(
            l2s("\\begin{pmatrix}a & b \\\\ c & d\\end{pmatrix}"),
            "left ( matrix{ {a} # {b} ## {c} # {d} } right )"
        );
    }

    #[test]
    fn data_atoms() {
        assert_eq!(convert("\\frac{1}{2}"), "{{1} over {2}}");
        assert_eq!(l2s("E_{\\mathrm{c}}"), "E_{\"c\"}");
        assert_eq!(l2s("2\\,\\mathrm{m\\cdot s^{-1}}"), "2 ` nitalic {m cdot s^{- 1}}");
        assert_eq!(l2s("20\\,\\mathrm{\\mu s}"), "20 ` \"µs\"");
    }

    #[test]
    fn chemistry() {
        assert_eq!(l2s("\\mathrm{H}_{2}\\mathrm{O}"), "\"H\"_{2} \"O\"");
        assert_eq!(l2s("\\mathrm{Fe}^{2+}"), "\"Fe\"^{\"2+\"}");
        assert_eq!(l2s("\\mathrm{Cl}^{-}"), "\"Cl\"^{\"−\"}");
        assert_eq!(l2s("\\mathrm{S}\\mathrm{O}_{4}^{2-}"), "\"S\" \"O\"_{4}^{\"2−\"}");
    }

    #[test]
    fn big_operators_and_relations() {
        assert_eq!(l2s("\\sum_{k=1}^{n} k"), "sum from {k = 1} to {n} k");
        assert_eq!(l2s("=2x"), "{} = 2 x");
        assert_eq!(l2s("\\mathbb{R}^{*}"), "setR^{\"*\"}");
    }

    #[test]
    fn unknown_command_stays_visible() {
        assert!(l2s("\\zzz{x}").contains('\\'));
    }
}
