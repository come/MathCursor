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

//! Domaines des lectures (ADR 2026-11-26-Feat-reading-domain-tags). Miroir C# `Domains`.
//! Les étiquettes vivent sur les lectures (symbols.json `domain` / `altDomains`, sources du
//! lexer) ; ce module ne nomme aucun domaine : liste et mélanges interdits viennent de
//! `data/engine/domains.json`.

use crate::culture::Culture;
use crate::node::{NType, Node};
use crate::reg;
use std::collections::HashSet;
use std::sync::OnceLock;

const DOMAINS_JSON: &str = include_str!("../../../data/engine/domains.json");

struct Data {
    known: HashSet<String>,
    forbidden_under: HashSet<(String, String)>,
    script_only: HashSet<String>,
}

static DATA: OnceLock<Data> = OnceLock::new();

fn data() -> &'static Data {
    DATA.get_or_init(|| {
        let j: serde_json::Value = serde_json::from_str(DOMAINS_JSON).expect("domains.json");
        let known: HashSet<String> = j["domains"]
            .as_array()
            .expect("domains")
            .iter()
            .map(|v| v.as_str().unwrap().to_string())
            .collect();
        let chk = |s: &str| -> String {
            assert!(known.contains(s), "domaine inconnu : {s}");
            s.to_string()
        };
        let forbidden_under = j["forbiddenUnder"]
            .as_array()
            .expect("forbiddenUnder")
            .iter()
            .map(|p| (chk(p[0].as_str().unwrap()), chk(p[1].as_str().unwrap())))
            .collect();
        let script_only = j
            .get("scriptOnly")
            .and_then(|v| v.as_array())
            .map(|a| a.iter().map(|v| chk(v.as_str().unwrap())).collect())
            .unwrap_or_default();
        Data { known, forbidden_under, script_only }
    })
}

/// Un nom de domaine inconnu est une faute de données : panique au chargement. Miroir C# Check.
pub fn check(d: &str) -> String {
    assert!(data().known.contains(d), "domaine inconnu : {d}");
    d.to_string()
}

/// Domaine d'un nœud : celui de sa lecture (atome), sinon celui de son opérateur.
pub fn of(n: &Node) -> Option<&str> {
    if n.ntype == NType::Atom {
        return n.dom.as_deref();
    }
    if let Some(d) = n.dom.as_deref() {
        return Some(d);
    }
    n.sym.as_deref().and_then(|s| reg().vocab.get(s)).and_then(|v| v.domain.as_deref())
}

/// Lecture recevable sous ces options : tous ses domaines actifs, aucun mélange interdit.
pub fn accepts(root: &Node, cu: &Culture) -> bool {
    fn walk(x: &Node, cu: &Culture, carriers: &mut Vec<String>, in_script: bool) -> bool {
        let d = of(x).map(|s| s.to_string());
        if let Some(d) = &d {
            if !cu.allows(d) {
                return false;
            }
            if !in_script && data().script_only.contains(d) {
                return false;
            }
            let fu = &data().forbidden_under;
            if carriers.iter().any(|c| fu.contains(&(c.clone(), d.clone()))) {
                return false;
            }
            carriers.push(d.clone());
        }
        // opérande droit d'un indice / exposant = position d'étiquette
        let script = x.ntype == NType::Infix
            && x.sym.as_deref().and_then(|s| reg().vocab.get(s)).map_or(false, |v| v.sub || v.sup);
        let ok = x
            .effective_parts()
            .iter()
            .enumerate()
            .all(|(k, c)| walk(c, cu, carriers, in_script || (script && k == 1)));
        if d.is_some() {
            carriers.pop();
        }
        ok
    }
    walk(root, cu, &mut Vec::new(), false)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn atom(sym: &str, dom: Option<&str>) -> Node {
        Node { ntype: NType::Atom, sym: Some(sym.into()), dom: dom.map(|d| d.into()), ..Default::default() }
    }
    fn prefix(sym: &str, arg: Node) -> Node {
        Node { ntype: NType::Prefix, sym: Some(sym.into()), parts: Some(vec![arg]), ..Default::default() }
    }

    #[test]
    fn allows_maps_options_to_domains() {
        let fr = reg().fr.clone();
        assert!(!fr.allows("chem") && !fr.allows("phys") && fr.allows("unit") && fr.allows("vector"));
        assert!(!fr.with_units(false).allows("unit"));
        let pc = fr.with_physchem(true).with_units(false);
        assert!(pc.allows("chem") && pc.allows("phys") && !pc.allows("unit")); // case Unités indépendante (ADR 2026-12-09)
    }

    #[test]
    fn accepts_rejects_chemistry_under_decoration_and_inactive_domains() {
        let pc = reg().fr.with_physchem(true);
        assert!(!accepts(&prefix("vec", atom(r"\mathrm{B}\mathrm{C}", Some("chem"))), &pc));
        assert!(!accepts(&prefix("bar", atom(r"\mathrm{B}\mathrm{C}", Some("chem"))), &pc));
        assert!(accepts(&prefix("vec", atom("BC", None)), &pc));
        assert!(accepts(&atom(r"\mathrm{B}\mathrm{C}", Some("chem")), &pc));
        assert!(!accepts(&atom(r"\mathrm{H}_{2}\mathrm{O}", Some("chem")), &reg().fr));
        assert_eq!(of(&prefix("vec", atom("u", None))), Some("vector"));
    }
}
