# Feat — Lectures du vocabulaire : le lexer propose, le score tranche

**Date :** 2026-12-09
**Kind :** Feat
**Température :** forte
**Statut :** acté
**Supersedes :** — (amende [2026-11-02-Feat-units-toggle](2026-11-02-Feat-units-toggle.md) : Physique-chimie ne force plus les unités)
**Lié à :** [2026-11-26-Feat-reading-domain-tags](2026-11-26-Feat-reading-domain-tags.md), [2026-11-03-Feat-semicolon-points-and-sets](2026-11-03-Feat-semicolon-points-and-sets.md), [2026-10-16-Feat-physics-chemistry-mode](2026-10-16-Feat-physics-chemistry-mode.md), retours d'une élève de 1re (chat du site, 10/11 → 09/12)

## Citation acté

> « _int : un indice int sans rien derrière se lit comme du texte. cette regle a l'air completement nulle, pas du tout générique dans notre moteur ! essaie de voir dans ce que tu propose ce qui est generique et generalisable. n'empile pas les if ou les cas à la marge. Si il faut ecarter les unités dans une case à cocher specifiques pour ca , il n'y apas de soucis » — utilisateur, 2026-12-09

> « oui test » (essai Rust des principes 1 et 3), « oui ! » (principe 2 dans l'essai), « oui » (ADR + portage C#) — utilisateur, 2026-12-09

## Contexte

Retours d'une élève de 1re (physique, dysgraphie) : `C(0;1)` ne se lit qu'en vecteur
colonne, `p_int` devient une intégrale, `p_interieure` n'est pas proposé. Un balayage
« mêmes modèles d'écriture × toutes les lettres » (≈ 30 modèles, 26 à 52 lettres) montre
que le moteur n'est pas robuste au **renommage d'une lettre**, par familles :

| Famille | Lettres | Symptôme (avant) |
|---|---|---|
| ensembles | C N Q R Z | `C(0;1)` → C·(0 sur 1) ; plus aucune lecture point |
| unités après un chiffre | g h m o s t A B F H J K L S T W, U | `2t+1` → 2 tonnes, **lecture unique** ; `2U+1` → 2 ∪ + 1 |
| ∀ (culture fr) | V | `V in (AB)` → ∀□ ∈ (AB) |
| éléments (physique-chimie) | C O N H S… | `C_1` → carbone, plus de lecture « concentration » |
| mot-clé en indice | — | `p_int` → p_{∫□ d□} ; `p_int + p_ext` → formule incohérente |

Cause commune : le **lexer tranche le sens** d'un mot du vocabulaire (mot-clé, unité,
formule chimique) et la lecture littérale disparaît avant que le score la voie. Le
score sait pourtant juger (trous `HOLE_COST`, cohérence de mode, domaines). Le bug
C(0;1) en est un effet de bord : la règle « point » testait le jeton
(`syms.is_none()`), pas la lettre tapée.

Côté Ctrl+Espace, `donc p_ext = 2` ne prenait que `[2]` : le filtre
`latex_looks_like_prose` voyait le mot d'indice « ext » comme de la prose.

## Décision

Trois principes, plus un réglage. Aucune règle propre à une lettre ou à un mot.

### 1. Le lexer propose, le score tranche

- Tout mot du vocabulaire à lecture spécialisée (mot-clé non atome, mot-unité, formule
  chimique / particule) est un **point de choix** : lecture spécialisée ou lecture
  littérale (le mot tel quel). Extension du multiplexage existant des découpes
  (`try_lex_all`, `SPLIT_CAP`) : flux de lexing × points de choix, plafond `LIT_CAP = 3`
  points par flux (au-delà, seul le flux spécialisé).
- La lecture littérale porte sur **ce qui a été tapé** : pas de point de choix sur les
  morceaux d'un découpage du moteur (`sinus` ≠ `sin` + `us` littéral).
- Coût d'un littéral = `POPUP_GAP` (2,0) : il ne sort que si la lecture spécialisée a
  un défaut (trou, incohérence) ; à égalité il reste hors popup.
- Les lettres d'ensemble (C N Q R Z) gardent leur jeton à deux lectures (C / ℂ) :
  pas de point de choix en plus.

### 2. Les règles de forme lisent la saisie

- `Token.TypedUpperLetter` : « la lettre tapée est une majuscule seule », vrai aussi
  pour C (lectures [C, ℂ]). Utilisé par la règle point `B(1;18)` et le repère `(O; i; j)`.
- **Étiquette** : un mot de plusieurs lettres lu littéralement porte le domaine `label`,
  recevable **seulement en indice / exposant** (`domains.json` → `scriptOnly`) :
  `p_int`, `v_max`. Hors script (`int` seul, `cos x`), la lecture est écartée.
- Ctrl+Espace : le filtre de prose saute les groupes `_{…}` / `^{…}` comme il saute
  déjà `\mathrm{…}` (même règle : un indice est une étiquette, jamais de la prose).

### 3. Chaque domaine a sa grammaire de bonne formation

- **Homogénéité des grandeurs** (score, `IllFormed`) : dimension d'un nœud =
  nombre pur / grandeur / inconnue (lettre). Une grandeur n'existe que portée par un
  nombre (opérateur `·unit`) : une unité seule est une lettre. Tous les termes d'une
  même chaîne de somme (aplatie, quel que soit le regroupement) et les deux membres
  d'une relation ne mêlent pas grandeur et nombre pur. Classes lues dans le vocabulaire
  (`SUM`, `REL`, `PROD`, `POW`), aucune liste d'unités.
- **Nature des opérandes** (`symbols.json` → `operands`) : un opérateur non arithmétique
  déclare ce qu'il reçoit (`set` pour ∪ ∩ ∖ ⊂ et le membre droit de ∈ ∉, `var` pour
  ∀ ∃ ∄) ; un nombre pur n'y est jamais reçu (`2U + 1` n'est pas « 2 ∪ + 1 ») et
  l'homogénéité ne s'applique pas à ces opérateurs (∪ est de classe SUM).
- **La bonne formation tranche le choix lexical, jamais la structure** : un flux de
  lecture (unité ou lettre, mot-clé ou mot) coûte `HOLE_COST` par défaut seulement si
  **aucun** de ses arbres n'est bien formé ; à l'intérieur d'un flux, le classement reste
  celui de la structure. Appliquée arbre par arbre, la pénalité faisait fuir l'unité dans
  un regroupement invisible ou un exposant (`3+5 m=x` → `(3+5) m`, `10^3*5s+1` →
  `10^{3×5 s}+1`) : la priorité tapée doit rester maîtresse.
- **Chimie** : un indice 1 ne s'écrit jamais (`C_1`, `CO1` ne sont pas des formules).

### 4. Case « Unités » indépendante de Physique-chimie

`UnitsActive = Units` (au lieu de `Units || PhysChem`). Le bouton du ruban n'est plus
grisé ni forcé en physique-chimie. Avec le principe 3 il sert rarement ; il reste le
recours pour les ambiguïtés réelles (`v = 2t`, `2A + I` : lettre de dimension inconnue).

## Tradeoff & alternatives écartées

- **Règles par cas** (`_int` = texte, ℂ seulement après ∈, retirer t et o des unités) :
  ne généralise pas, chaque lettre ou mot reviendrait en bug ; c'est l'empilement que
  l'utilisateur refuse.
- **Supprimer la lecture spécialisée sous condition dans le lexer** : refait l'erreur
  d'origine (décision irréversible avant le score).
- **Pénalité d'incohérence par arbre** (quelle que soit sa valeur) : mise en concurrence
  avec la structure, elle réécrit la priorité tapée (948 regroupements mesurés sur le
  corpus, unité poussée dans un exposant) ; d'où l'application par flux.
- **Ranger les lectures littérales dans le jeton (comme C / ℂ)** : les mots-clés changent
  de nature de jeton (préfixe → atome), un seul jeton ne peut pas porter les deux.
- **Deviner l'unité par la présence de la lettre ailleurs** (écarté par l'ADR du
  2026-11-02) : reste écarté ; l'homogénéité est une règle de physique, pas une devinette.

## Conséquences

- **Code touché (Rust + C# miroir)** : lexer (points de choix, `TypedUpperLetter`,
  formule chimique, `LexStreams`), moteur (flux × littéraux, coût du littéral, défaut de
  forme par flux), score (`IllFormed`), vocabulaire (`operands`), domaines (`label`,
  `scriptOnly`), chimie (indice 1), span (filtre de prose), culture (`Units` seul).
  Données : `data/engine/domains.json`, `data/engine/symbols.json`. Adapter VSTO :
  bouton Unités (plus de `getEnabled`, infobulle), `DocumentMode`.
- **Déterminisme (bug préexistant corrigé)** : le rôle de jonction (`implicit`, `sup`)
  était porté au hasard par `*` ou par son clone `×` (`^` ou `**`) selon l'ordre de la
  HashMap Rust ; C# prenait toujours le clone. Les clones `sameAs` sont exclus, le rôle
  est porté par la clé canonique dans les deux moteurs. Vérifié : 5 passes du corpus,
  4 modes, 0 écart entre passes ; aucune fixture changée.
- **Mesures** (corpus `engine_diff.py`, 17 767 entrées, mode fr, contre `HEAD`) :
  239 premières lectures changées — les 7 cas visés (`C(0;1)`, `N(1;2)`, `C(5;0;8)`,
  `V in (AB)`, `p_int`, `v_int`, `p_int + p_ext`) et 232 unités collées relues comme
  variables quand aucune structure ne les rend homogènes (`x = 3t + 2`,
  `2,5-10m+1`, `3/10s+1`), l'unité restant en popup. Aucun regroupement changé. Temps
  ≈ +30 %. Parité C#/Rust : 0 écart dans les 4 modes.
- **Fixtures** : 675 (+19 nouvelles : points, étiquettes, homogénéité, physique-chimie).
  Changées, voulues : `(9 + 6h + h2 - 9)/h` → h variable (le cas d'origine de l'ADR
  Unités) ; `v = 3 m/s` en physique-chimie *sans* unités → `v = 3 m/s` en fraction de
  lettres (la case n'est plus forcée). Instantané StarMath régénéré (+ nouvelles
  fixtures).
- **Invariance par renommage** : `letter_invariance.json` (33 modèles × 26 à 52
  lettres), rejoué par `LetterInvarianceTests` (C#) et `tests/letter_invariance.rs`
  (Rust) : même première lecture pour toutes les lettres. Restent des choix en popup
  (ℂ… pour C N Q R Z, unité pour g h m s t).
- **Hors périmètre** : la détection automatique (modèle NER) coupe encore
  `p_interieure` à `p_` → corpus NER à enrichir par renommage ; `O_2` (physique-chimie)
  et `H_2O` (maths) proposent des lectures fausses, déjà avant.

## Validation post-fix

- `conformance` Rust + `FixtureTests` C# verts ; `engine_diff.py` : parité C#/Rust à 0.
- Test d'invariance par renommage (modèles × lettres, exceptions listées) dans les
  deux moteurs.
- Cas de l'élève dans Word : `C(0;1)`, `p_int`, `p_int + p_ext`, Ctrl+Espace sur
  `donc p_ext = 2`, `x = 3t + 2` en physique-chimie, `C_1 = 0,5` en physique-chimie.

## Plan en cours — état d'avancement

- [x] Essai Rust (worktree `spike/lexer-reads`) : principes 1, 2, 3 mesurés
- [x] Portage C# (lexer, moteur, score, domaines, chimie, span, culture)
- [x] Fixtures + instantané StarMath, parité `engine_diff.py` à 0
- [x] Test d'invariance par renommage (Rust + C#)
- [x] Case Unités indépendante : moteurs + ruban VSTO (LibreOffice, Anki, démo : déjà
  indépendants côté hôte)
- [x] Retrait des réglages d'essai (`MC_LIT_COST`, `MC_DIM_MIX`, `MC_DEBUG_STREAMS`)
- [x] Gate local `scripts/run-tests.ps1` vert
- [ ] Vérification dans Word (cas de l'élève ci-dessus)
