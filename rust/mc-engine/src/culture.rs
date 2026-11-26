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

//! Culture moteur — port d'EngineCulture.cs / culture.py (réglages + alias).
//!
//! Construite depuis data/engine/cultures.json. La validation « chaque cible
//! d'alias est une clé canonique de Vocab » est faite au build du registre.

use std::collections::HashMap;

#[derive(Clone, Debug)]
pub struct Culture {
    pub decimals_in: Vec<char>,
    pub decimal_tex: String,
    pub interval_sep: String,
    pub matrix_env: String,
    pub aliases: HashMap<String, String>,
    /// Mode physique-chimie (ADR 2026-10-16-Feat-physics-chemistry-mode) : formules et grandeurs indicées.
    pub physchem: bool,
    /// Reconnaissance des unités, activée par défaut ; désactivée, un mot-unité redevient
    /// un nom (« 6h » = 6·h). Forcée par le mode physique-chimie (ADR 2026-11-02-Feat-units-toggle).
    pub units: bool,
}

impl Culture {
    /// Clone avec le mode physique-chimie activé ou non.
    pub fn with_physchem(&self, physchem: bool) -> Culture {
        Culture { physchem, ..self.clone() }
    }

    /// Clone avec la reconnaissance des unités activée ou non.
    pub fn with_units(&self, units: bool) -> Culture {
        Culture { units, ..self.clone() }
    }

    /// Unités effectivement reconnues : réglage `units`, ou mode physique-chimie.
    pub fn units_active(&self) -> bool {
        self.units || self.physchem
    }

    /// Domaine de lecture actif sous ces options — point UNIQUE options → domaines
    /// (miroir C# EngineCulture.Allows, ADR 2026-11-26-Feat-reading-domain-tags).
    pub fn allows(&self, domain: &str) -> bool {
        match domain {
            "chem" | "phys" => self.physchem,
            "unit" => self.units_active(),
            _ => true,
        }
    }

    pub fn canon(&self, w: &str) -> String {
        self.aliases
            .get(w)
            .cloned()
            .unwrap_or_else(|| w.to_string())
    }
}
