# Test — Socle LibreOffice : gate StarMath et corrections du rendu (chantier 0)

**Date :** 2026-11-10
**Kind :** Test
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md) (chantier 0),
[2026-06-25-Feat-libreoffice-rust-core](2026-06-25-Feat-libreoffice-rust-core.md) (justesse StarMath non gardée)

## Citation acté

> « ok go! » — utilisateur, 2026-11-10

En réponse à la proposition : « Le chantier 0 commencerait par le gate StarMath
(invariants et instantanés sur les 637 fixtures) ».

## Contexte

`rust/mc-engine/src/starmath.rs` rend l'AST en StarMath pour LibreOffice. Depuis
le retrait du port Python, rien ne vérifie cette sortie : la conformance ne
compare que le LaTeX. Des formules cassées partent dans Writer (`3*10-5` écrit
le symbole interne `·sci`, la chimie et les groupes indice/exposant sortent en
LaTeX brut). Tant que ce rendu n'est pas gardé, toute la parité repose sur du sable.

## Décision

1. **Gate StarMath** : test d'intégration `rust/mc-engine/tests/starmath_gate.rs`,
   joué par `cargo test -p mc-engine` (déjà bloquant dans `scripts/run-tests.ps1`
   et `rust-ci.yml`). Pour chaque candidat de chaque fixture de `fixtures.json` :
   - **invariants** : aucun `\`, aucun symbole interne `·…`, accolades
     équilibrées, autant de `left` que de `right` ;
   - **instantané** : comparaison à `rust/mc-engine/tests/starmath.snap.json`.
     Une différence fait échouer le test ; `UPDATE_STARMATH_SNAP=1` régénère le
     fichier, et la différence se relit dans `git diff`.
2. **Corrections de `starmath.rs`** jusqu'à ce que les invariants passent sur
   tout le corpus : `·sci`, `partial` n-aire, atomes chimie et groupes
   indice/exposant en LaTeX brut, `exp`, `:`, `mapsto`, exposant d'unité.
3. **Nettoyage de l'adapter** : chemins de dev codés en dur, code mort, README.
4. **`.oxt` reconstruit** avec le moteur courant et le modèle NER embarqué.

L'alignement double des chaînes (comme l'`eqArr` Word) et la republication sur
R2 restent dans le chantier 0 mais sont traités après ce lot.

## Tradeoff & alternatives écartées

- **Champ `starmath` attendu dans `fixtures.json`** : écarté, le fichier est la
  source de vérité partagée par cinq pipelines dont le C#, qui n'a pas de
  StarMath. Un instantané propre au Rust garde le corpus neutre.
- **Validation par LibreOffice en mode headless dans le gate** : écartée du
  gate (lent, dépend d'une installation), gardée comme script de contrôle manuel.
- **Invariants seuls** : insuffisants, ils ne voient pas une régression de
  structure (parenthèses perdues, mauvais groupement).

## Conséquences

- **Code touché** : `rust/mc-engine/tests/` (nouveau), `rust/mc-engine/src/starmath.rs`,
  `chem.rs` / `lexer.rs` si le rendu des atomes l'exige, `adapter-libreoffice/`.
- **Tests** : `cargo test -p mc-engine` passe de 13 tests à 13 + le gate.
- **API publique** : protocole `analyze` inchangé.

## Résultat du premier lot (2026-11-10)

- Gate en place : 637 fixtures, 820 candidats, instantané
  `rust/mc-engine/tests/starmath.snap.json`. Premier passage : 70 sorties
  invalides (LaTeX brut ou symbole interne) ; après corrections : 0.
- **Oracle LibreOffice** : `adapter-libreoffice/tools/starmath_check.py` pose
  chaque formule dans un document Math caché et relit le MathML. Il a montré
  que StarMath **n'échoue pas** sur un mot-clé inconnu : il l'affiche comme un
  nom de variable. Étaient dans ce cas, donc affichés en toutes lettres dans
  Writer : `roman` (toutes les unités), `norm`, `cong`, `mod`, `not exists`,
  `cdots` / `vdots` / `ddots`, et `func Re` / `func Im` (sortaient « re », « im »).
- Remplacements, tous vérifiés par l'oracle : unités et noms de fonction en
  texte entre guillemets ou `nitalic`, `left ldline … right rdline`, `≅`, `↦`,
  `nitalic mod`, `notexists`, `dotsaxis` / `dotsvert` / `dotsdown`.
- Nouveau module `rust/mc-engine/src/latex2sm.rs` : traduit les atomes qui
  portent du LaTeX (fractions Unicode, unités composées, grandeurs indicées,
  chimie, groupes indice/exposant exacts). Commande inconnue recopiée avec son
  `\` pour que le gate la signale.
- `·sci` → `10^{-5}`, `partial` à deux arguments → fraction, `exp(x)` → `e^{x}`.
- Tests : `cargo test -p mc-engine` 17 unitaires + gate verts, conformance 637/637.

Reste du chantier 0 : relecture visuelle dans Writer, alignement double des
chaînes, chemins de dev codés en dur, code mort, README, `.oxt` reconstruit.

## Résultat du second lot (2026-11-11)

- **Chaînes et systèmes** : signe collé comme en ligne (`RelativeMatrixColumnSpacing = 0`
  sur le bloc aligné), contrôlé par rendu Writer. Détail dans l'ADR
  [2026-11-10-Refactor-starmath-from-latex](2026-11-10-Refactor-starmath-from-latex.md).
- **Chemins de dev** : plus aucun chemin de poste dans `mathcursor.py`. Le mode dev
  passe par la variable d'environnement `MATHCURSOR_DEV` (racine du dépôt).
- **Code mort retiré** : positionnement par accessibilité (`_caret_pos_accessibility`,
  `_find_focused_text`), `_autopopup_move`, `_pos_err_shown`. En-têtes de
  `mathcursor.py` et `build_oxt.py` réécrits (ils décrivaient le moteur Python retiré).
- **`.oxt` reconstruit** : moteur courant + modèle NER embarqué (`models/latest`),
  41 fichiers, 35 Mo. `--no-model` garde un build léger.
- **Essai d'installation** : `adapter-libreoffice/tools/oxt_smoke.py` installe le
  `.oxt` dans un profil vierge, sans le dépôt, et vérifie deux conversions. Vert.
- README de l'adapter réécrit.

Reste du chantier 0 : essai à la main dans Writer (auto-détection à la frappe avec
le modèle embarqué, popup), puis republication sur R2 (chantier 9, première passe).

## Validation post-fix

`scripts/run-tests.ps1` vert ; relecture de l'instantané ; essai visuel dans
Writer des cas corrigés.
