# Refactor — StarMath dérivé du LaTeX du moteur (LatexToStarMath)

**Date :** 2026-11-10
**Kind :** Refactor
**Température :** forte
**Statut :** acté
**Supersedes :** — (amende le point « rendu StarMath depuis l'AST » de
[2026-06-25-Feat-libreoffice-rust-core](2026-06-25-Feat-libreoffice-rust-core.md), le reste de cet ADR tient)
**Lié à :**
[2026-11-10-Test-starmath-gate-libreoffice-socle](2026-11-10-Test-starmath-gate-libreoffice-socle.md),
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md)

## Citation acté

> « Traduire le LaTeX (Recommended) » — utilisateur, 2026-11-10

Réponse à la question : « Le rendu StarMath de LibreOffice perd des parenthèses
((x+1)2 s'affiche « x+1² ») parce qu'il est écrit à la main en parallèle du
rendu LaTeX. Comment le corriger ? »

## Contexte

Le rendu LaTeX est piloté par les données (`symbols.json` : gabarits, hooks,
règles de parenthésage de `render.rs::child`). Le rendu StarMath
(`starmath.rs`) était un second rendu écrit à la main depuis l'AST, symbole par
symbole, qui ne reprenait pas ces règles. Constaté en exportant les formules en
PDF depuis LibreOffice :

- `(x+1)2` → « x+1² », `-(x+1)` → « −x+1 », `(1/x+1)×(1/x+2)` sans parenthèses ;
- `cos x` → « cos x » là où Word affiche cos(x) ;
- environ 110 candidats sur 820 n'avaient pas le même nombre de parenthèses
  que le LaTeX.

Le gate et l'oracle du lot précédent ne voient pas ce défaut (syntaxe valide).
Deux rendus parallèles dérivent à chaque évolution du moteur.

## Décision

Le StarMath n'est plus rendu depuis l'AST : il est **traduit depuis le LaTeX
final du moteur**, comme Word le fait avec `LatexToOmml`.

- `rust/mc-engine/src/latex2sm.rs` devient le traducteur complet du dialecte
  LaTeX du moteur (frère de `serialization/.../LatexToOmml.cs`).
- `starmath::render_starmath(node, cu)` garde sa signature et se réduit à
  `latex2sm(render(node, cu))` : le protocole `analyze` ne change pas.
- `chain.rs` scinde le LaTeX (déjà fait pour VSCode) et traduit chaque membre.
- Une commande LaTeX non traduite est recopiée avec son `\` : le gate échoue.
- Parenthèses : paires `( … )` appariées ; `left ( … right )` (extensibles)
  autour d'un contenu haut, comme la règle Word de l'ADR 2026-11-06.
- Nouvel invariant du gate : même nombre de parenthèses visibles que le LaTeX.

## Tradeoff & alternatives écartées

- **Recopier à la main les règles de parenthésage dans le rendu AST** : écarté,
  deux rendus à maintenir, la dérive revient à chaque symbole ajouté.
- **Rejouer `render.rs` avec des gabarits StarMath dans `symbols.json`** :
  écarté, double la donnée pour chaque symbole et charge le C# d'un champ qu'il
  n'utilise pas.

Contrepartie assumée : StarMath exige des crochets appariés et des opérandes
des deux côtés d'un opérateur ; le traducteur traite ces cas (intervalles
français, charge en exposant, relation en tête de ligne) et ils se vérifient
par rendu PDF.

## Conséquences

- **Code touché** : `rust/mc-engine/src/latex2sm.rs` (étendu),
  `starmath.rs` (réduit à l'appel), `chain.rs`, `tests/starmath_gate.rs`,
  `tests/starmath.snap.json` (régénéré, à relire).
- **Tests** : gate + invariant parenthèses ; oracle LibreOffice.
- **API publique** : inchangée.

## Résultat (2026-11-10)

- `latex2sm.rs` couvre tout le corpus : 820 candidats, aucune commande non
  traduite, même nombre de parenthèses que le LaTeX partout (invariant ajouté
  au gate), aucun mot-clé inconnu pour LibreOffice.
- Contrôle par rendu PDF : `(x+1)²`, `−(x+1)`, `(1/x+1)×(1/x+2)` avec
  parenthèses extensibles, `cos(x)`, `‖AB‖`, `]0;1[`, `Ca(OH)₂`, `SO₄²⁻`,
  `2 m·s⁻¹`, `2,5×10⁻³`, intégrales à trous.
- Une lettre = un terme StarMath : deux lettres collées formaient un seul
  identifiant, parfois un mot-clé (`in`, `or`).
- Chaînes : 3 colonnes [connecteur | lhs | signe+rhs] dès qu'une ligne porte
  ⟺/⟹, 2 colonnes sinon, comme l'`eqArr` de Word.
- `starmath.rs` : 330 lignes de rendu à la main remplacées par un appel.
- Tests : 20 unitaires + gate verts, conformance 637/637.

Reste : l'espacement des colonnes de `matrix` autour du signe dans les chaînes
(propriété `RelativeMatrixColumnSpacing` du modèle formule, à poser par
l'adapter), puis l'essai dans Writer.

**Fait le 2026-11-11** : `_insert_formula` pose `RelativeMatrixColumnSpacing = 0`
sur un bloc aligné (chaîne ou système) qui ne contient pas de vraie matrice ;
`chain.rs` ajoute un blanc `~` après le connecteur. Contrôle par rendu Writer
(export PNG, resserré contre défaut LibreOffice) : le signe est collé comme en
ligne sur chaîne `=`, chaîne `⟺`, chaîne `⟹` avec fraction et système.

## Validation post-fix

`cargo test -p mc-engine` vert, conformance 637/637, oracle sans mot-clé
inconnu, relecture PDF d'un échantillon, essai dans Writer.
