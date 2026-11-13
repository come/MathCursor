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

// Gate de conformité du moteur WASM : rejoue engine/tests/.../fixtures.json à
// travers le .wasm et le chargeur de l'add-on (même contrat que le runner Rust
// `conformance` : décision + candidats LaTeX + note), puis vérifie le verbe
// TRIGGER et la reprise après un panic du moteur.
//
//   node adapter-anki/tests/wasm_conformance.mjs [chemin/vers/mc_wasm.wasm]

import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, "..", "..");
const wasmPath = process.argv[2]
  || resolve(repo, "rust/target/wasm32-unknown-unknown/release/mc_wasm.wasm");
const engine = createRequire(import.meta.url)(resolve(here, "../addon/web/mc_engine.js"));

await engine.load(readFileSync(wasmPath));

const fixtures = JSON.parse(readFileSync(
  resolve(repo, "engine/tests/MathCursor.Engine.Tests/fixtures.json"), "utf8"));

function cultureToken(f) {
  let token = f.culture === "us" ? "us" : "fr";
  if (f.physchem === true) { token += "+physchem"; }
  if (f.units === false) { token += "+nounits"; }
  return token;
}

const fails = [];
for (const f of fixtures) {
  const r = await engine.request(cultureToken(f) + "\t" + f.in);
  const got = r.ranked.map((c) => c.latex);
  const note = f.note === true;
  if (r.decision !== f.decision || r.hasNote !== note
      || JSON.stringify(got) !== JSON.stringify(f.cands)) {
    fails.push(`  IN ${JSON.stringify(f.in)} [${cultureToken(f)}]\n`
      + `     attendu ${f.decision} ${JSON.stringify(f.cands)} note=${note}\n`
      + `     obtenu  ${r.decision} ${JSON.stringify(got)} note=${r.hasNote}`);
  }
}
console.log(`fixtures : ${fixtures.length - fails.length}/${fixtures.length} OK`);
fails.slice(0, 25).forEach((x) => console.log(x));

// Verbe de zone : Ctrl+Espace autour du caret (offsets UTF-16).
const checks = [];
function check(name, ok, detail) {
  checks.push(ok);
  console.log(`${ok ? "OK  " : "FAIL"} ${name}${ok ? "" : " : " + detail}`);
}
const text = "soit f(x)=1/x alors";
const trig = await engine.request("TRIGGER\tfr\t" + JSON.stringify({ text, caret: 13 }));
check("TRIGGER zone", trig.start === 5 && trig.end === 13
  && trig.ranked[0].latex === "f(x)=\\frac{1}{x}", JSON.stringify(trig));

// Texte libre autour de la formule : une lettre accentuée (que le moteur ne lit
// pas) ne doit pas empêcher de trouver la zone. En natif le moteur rattrape le
// panic du lexer zone par zone ; en WASM un panic est un trap, d'où try_analyze.
const accent = "Dériver f(x)=1/x";
const trig2 = await engine.request("TRIGGER\tfr\t" + JSON.stringify({ text: accent, caret: accent.length }));
check("TRIGGER après un accent", trig2.start === 8 && trig2.end === 16
  && trig2.ranked[0].latex === "f(x)=\\frac{1}{x}", JSON.stringify(trig2));

// Caractère inattendu dans la zone elle-même : « erreur », et le moteur continue.
const bad = await engine.request("fr\t§§");
check("caractère inattendu → erreur", bad.decision === "erreur", JSON.stringify(bad));
const after = await engine.request("fr\t1/x");
check("requête suivante servie", after !== null && after.ranked.length > 0
  && after.ranked[0].latex === "\\frac{1}{x}", JSON.stringify(after));

process.exit(fails.length === 0 && checks.every(Boolean) ? 0 : 1);
