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

//! Fragment LaTeX → StarMath, pour les ATOMES qui portent du LaTeX tout fait :
//! données (`½` → `\frac{1}{2}`, unités composées, grandeurs `E_{\mathrm{c}}`),
//! chimie (`\mathrm{H}_{2}\mathrm{O}`), groupes indice/exposant exacts (LaTeX
//! complet du moteur). Le reste du rendu StarMath part de l'AST (starmath.rs).
//!
//! Couvre le dialecte LaTeX que le moteur émet. Une commande inconnue est
//! recopiée telle quelle, avec son `\` : le gate `tests/starmath_gate.rs` la
//! signale au lieu de la laisser passer en silence.
//!
//! Mots-clés vérifiés contre le parseur de LibreOffice
//! (adapter-libreoffice/tools/starmath_check.py).

const GREEK: &[&str] = &[
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta", "vartheta",
    "iota", "kappa", "lambda", "mu", "nu", "xi", "omicron", "pi", "varpi", "rho", "varrho", "sigma",
    "varsigma", "tau", "upsilon", "phi", "varphi", "chi", "psi", "omega",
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
        "arg" => "\"arg\"", "det" => "\"det\"", "dim" => "\"dim\"",
        "quad" | "qquad" => "~",
        _ => return None,
    };
    Some(s.to_string())
}

fn is_bigop(item: &str) -> bool {
    matches!(item, "sum" | "prod" | "int" | "iint" | "iiint" | "lim")
}

struct P {
    c: Vec<char>,
    i: usize,
}

impl P {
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
                let inner: String = self.c[start..self.i.min(self.c.len())].iter().collect();
                self.i = (self.i + 1).min(self.c.len());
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

    fn items(&mut self) -> Vec<String> {
        let mut out: Vec<String> = Vec::new();
        let mut bigop = false;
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
                        Some(last) => last.push_str(&format!("{ch}{{{body}}}")),
                        None => out.push(format!("{{}}{ch}{{{body}}}")),
                    }
                }
                continue;
            }
            if ch == '{' {
                let raw = self.raw_arg();
                out.push(format!("{{{}}}", convert_bare(&raw)));
                bigop = false;
                continue;
            }
            if ch == '\\' {
                self.i += 1;
                let name = self.command();
                let item = match name.as_str() {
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
                            format!("nroot {{{}}} {{{}}}", convert(&n), self.arg())
                        } else {
                            format!("sqrt {{{}}}", self.arg())
                        }
                    }
                    "mathrm" | "text" | "textrm" | "operatorname" => {
                        let raw = self.raw_arg();
                        if raw.contains('\\') || raw.contains('"') {
                            format!("nitalic {{{}}}", convert(&raw))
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
                    "vec" | "overrightarrow" => format!("vec {{{}}}", self.arg()),
                    "overline" | "bar" => format!("overline {{{}}}", self.arg()),
                    "hat" | "widehat" => format!("hat {{{}}}", self.arg()),
                    "left" => format!("left {}", self.delimiter(true)),
                    "right" => format!("right {}", self.delimiter(false)),
                    "{" => "lbrace".to_string(),
                    "}" => "rbrace".to_string(),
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
            // texte courant : un mot (lettres, chiffres, virgule ou point décimal) ou
            // un caractère seul.
            let start = self.i;
            if ch.is_alphanumeric() {
                while self
                    .peek()
                    .map(|c| c.is_alphanumeric() || ((c == ',' || c == '.') && self.digit_after()))
                    .unwrap_or(false)
                {
                    self.i += 1;
                }
            } else {
                self.i += 1;
            }
            out.push(self.c[start..self.i].iter().collect());
            bigop = false;
        }
        out
    }

    // virgule/point collé entre deux chiffres (2,5) : reste dans le nombre.
    fn digit_after(&self) -> bool {
        let prev = self.i > 0 && self.c[self.i - 1].is_ascii_digit();
        let next = self.c.get(self.i + 1).map(|c| c.is_ascii_digit()).unwrap_or(false);
        prev && next
    }
}

/// Contenu d'un indice/exposant. Une charge (`+`, `2-`) n'est pas une expression :
/// StarMath refuserait le signe sans opérande → texte, avec le vrai signe moins.
fn script_body(raw: &str) -> String {
    let t = raw.trim();
    let sign = t.chars().last().map(|c| c == '+' || c == '-').unwrap_or(false);
    if sign && t[..t.len() - 1].chars().all(|c| c.is_ascii_digit()) {
        return format!("\"{}\"", t.replace('-', "−"));
    }
    convert_bare(raw)
}

fn convert_bare(latex: &str) -> String {
    let src = latex.replace("{,}", ",");
    let mut p = P { c: src.chars().collect(), i: 0 };
    p.items().join(" ")
}

/// Fragment LaTeX → StarMath, entre accolades s'il fait plus d'un terme (pour
/// rester UN opérande là où l'atome est posé).
pub fn convert(latex: &str) -> String {
    let src = latex.replace("{,}", ",");
    let mut p = P { c: src.chars().collect(), i: 0 };
    let items = p.items();
    if items.len() == 1 {
        items.into_iter().next().unwrap()
    } else {
        format!("{{{}}}", items.join(" "))
    }
}

#[cfg(test)]
mod tests {
    use super::convert;

    #[test]
    fn data_atoms() {
        assert_eq!(convert("\\frac{1}{2}"), "{{1} over {2}}");
        assert_eq!(convert("E_{\\mathrm{c}}"), "E_{\"c\"}");
        assert_eq!(convert("m\\cdot s^{-1}"), "{m cdot s^{- 1}}");
        assert_eq!(convert("\\mu s"), "{%mu s}");
    }

    #[test]
    fn chemistry() {
        assert_eq!(convert("\\mathrm{H}_{2}\\mathrm{O}"), "{\"H\"_{2} \"O\"}");
        assert_eq!(convert("\\mathrm{Fe}^{2+}"), "\"Fe\"^{\"2+\"}");
        assert_eq!(convert("\\mathrm{Cl}^{-}"), "\"Cl\"^{\"−\"}");
        assert_eq!(convert("\\mathrm{Ca}(\\mathrm{O}\\mathrm{H})_{2}"), "{\"Ca\" ( \"O\" \"H\" )_{2}}");
    }

    #[test]
    fn engine_latex_in_script_group() {
        assert_eq!(convert("n+1"), "{n + 1}");
        assert_eq!(convert("\\sum_{k=1}^{n} k"), "{sum from {k = 1} to {n} k}");
        assert_eq!(convert("2{,}5"), "2,5");
    }

    #[test]
    fn unknown_command_stays_visible() {
        assert!(convert("\\zzz{x}").contains('\\'));
    }
}
