# Brief (piste de réflexion) — Découpler l'écriture du séparateur décimal de son rendu

**Auteur de la demande :** come (utilisateur principal)
**Date :** 2026-07-02
**Statut :** ⚠️ **EXPLORATOIRE — non acté, aucune décision prise.** Note de
réflexion. Aucun code écrit. À transformer en `/mathcursor-plan` + ADR si un des
mondes ci-dessous est retenu.
**Couche visée :** moteur PUR — `engine/src/MathCursor.Engine/` (`Lexer.cs`,
`LatexRenderer.cs`, `Node.cs`, `EngineCulture.cs`) + miroir Rust `rust/mc-engine/`.
**Brief historique lié :** [`2026-04-30-dot-as-multiplier.md`](2026-04-30-dot-as-multiplier.md)
(mêmes tensions décimal/séparateur, mais rédigé pour l'archi `core-csharp/Lattice`
**abandonnée** — chemins de fichiers périmés, doctrine réutilisable).

---

## 0. Point de départ (constat)

`ppcm(6,4)` en culture `fr` rend `\operatorname{ppcm}(6{,}4)` : la virgule est
lue comme **séparateur décimal** (le décimal 6,4), pas comme séparateur
d'arguments. Même effet dans les matrices/tuples de nombres collés :

| Saisie (culture) | Rendu moteur (vérité terrain, `mc-engine`) | Lecture |
|------------------|--------------------------------------------|---------|
| `ppcm(4,6)` (fr) | `\operatorname{ppcm}(4{,}6)` | ppcm du **décimal 4,6** |
| `[0,5;1,5]` (fr) | `[0{,}5;1{,}5]` | deux décimaux séparés par `;` |
| `(1,2;3,4)` (fr) | `\begin{pmatrix}1{,}2 \\ 3{,}4\end{pmatrix}` | vecteur colonne de 2 **décimaux** |
| `(1,2;3,4)` (us) | `\begin{bmatrix}1 & 2 \\ 3 & 4\end{bmatrix}` | vraie matrice 2×2 |
| `(1, 2)` (fr, **espace**) | tuple / `\begin{pmatrix}1 & 2\end{pmatrix}` | l'espace casse la fusion décimale → `,` = séparateur |

La même saisie `(1,2;3,4)` donne une matrice 2×2 en `us` et un vecteur de
décimaux en `fr`. C'est le point de collision.

## 1. Ce que la culture pilote AUJOURD'HUI (cartographie)

`EngineCulture` mélange des préoccupations **parse** et **render** :

| Champ | Moment | Rôle | Réf |
|-------|--------|------|-----|
| `DecimalsIn` | **parse** | quels chars fusionnent `d,d` en un atome décimal | `Lexer.cs:262` |
| `DecimalTex` | **render figé au lex** | glyphe `{,}` / `.` **cuit dans l'atome dès le lexer** | `Lexer.cs:265` |
| `IntervalSep` | **parse + render** | reconnaît `[a;b]` (fr) / `[a,b]` (us) et le re-rend | `Parser.cs:233`, `LatexRenderer.cs:40` |
| `MatrixEnv` | render | `pmatrix` (fr) / `bmatrix` (us) | `LatexRenderer.cs:36` |

Valeurs actuelles (`data/engine/cultures.json`) :

```
fr : decimalsIn=[".", ","]  decimalTex="{,}"  intervalSep=";"  matrixEnv=pmatrix
us : decimalsIn=["."]       decimalTex="."     intervalSep=","  matrixEnv=bmatrix
```

Séparateurs de matrice (ranks **fixes**, hors culture) : `Vocabulary.Sep = { ',':0, ';':2 }`
→ `,` = colonnes (rank 0), `;` = lignes (rank 2).

**Fait mécanique central** : `DecimalTex` est appliqué **au lexer** (l'atome porte
déjà `6{,}4` en dur). Le rendu décimal n'est donc PAS différé au `LatexRenderer`.

## 2. L'idée : séparer écriture et rendu

Proposition utilisateur : **écriture** décimale = `.` par défaut ; **rendu** = `,`
ou `.` selon préférence user (défaut hérité de la culture).

Mécaniquement, découpler = deux changements orthogonaux :

1. **Différer le rendu décimal** : l'atome ne stocke plus `6{,}4` mais porte un
   *flag décimal* + les chiffres bruts (`6.4` ou `6∙4` neutre) ; le `LatexRenderer`
   émet le glyphe (`{,}` ou `.`) depuis une préférence de rendu. Touche `Lexer.cs`
   (ne plus cuire `DecimalTex`), `Node.cs` (flag/parts), `LatexRenderer.cs` (émission),
   + miroir Rust. **Peu risqué, propre, réversible.**
2. **Sémantique d'entrée de `,`** : c'est LE nœud (voir §3). Découpler le rendu ne
   règle PAS à lui seul la collision ppcm/matrice.

## 3. Le vrai nœud : que devient `,` en ENTRÉE (fr) ?

`,` ne peut pas être *à la fois* « écriture décimale » et « séparateur propre »
sans heuristique. Trois mondes :

### Monde A — écriture décimale = `.` uniquement (fr ET us)
- `6.4` → décimal, rendu `6{,}4` (préf fr) ou `6.4` (préf us).
- `,` devient **toujours** séparateur → `ppcm(6,4)` = 2 args, `(1,2;3,4)` = matrice 2×2,
  identique dans les deux cultures.
- **Bénéfice archi** : le parsing devient **culture-indépendant** ; la culture ne
  pilote plus que le *rendu* (glyphe décimal + `MatrixEnv` + glyphe d'intervalle).
  `DecimalsIn` et le versant *parse* d'`IntervalSep` disparaissent.
- **Coût** : un lycéen tape spontanément `6,4` pour un décimal (réflexe scolaire
  français). En Monde A, `6,4` devient un tuple/deux atomes. On rééduque le geste
  décimal du **public cible (PAP)**. + Migration **massive** du corpus fr
  (`fixtures.json` : tous les `0,5`, `ppcm(4,6)`, `[0,5;1,5]`…) + re-vérif NER.

### Monde B — statu quo d'entrée + préférence de rendu seule
- `6,4` reste décimal en fr (réflexe préservé) ; séparateurs = `;` / espace (statu quo).
- On n'ajoute que le choix du glyphe rendu (§2.1).
- **La collision ppcm/matrice reste.** Valeur faible (afficher `.` dans un doc fr
  est un besoin rare).

### Monde C — `,` contextuel
- `6,4` seul = décimal ; `,` = séparateur dans `pgcd/ppcm(...)`, tuples, matrices.
- Meilleur confort ergonomique, mais **heuristique fragile** (comment savoir qu'on
  est « dans une matrice » avant d'avoir vu le `;` ?) et moins prévisible — touche
  à l'ergo du moteur (prudence recommandée par CLAUDE.md).

## 4. Recommandation (à valider, non actée)

Deux décisions à **ne pas fusionner** :

1. **Découplage du rendu décimal** (§2.1) — propre et peu risqué, indépendant du reste.
   Faisable même si on garde le Monde B côté entrée.
2. **Sémantique d'entrée de `,`** (§3) — décision **produit** structurante, à trancher
   par l'utilisateur. A = prévisibilité maximale mais rééducation + gros coût corpus ;
   C = confort mais fragilité ; B = ne règle pas la collision.

## 5. Impacts si un monde est retenu (checklist)

- `Lexer.cs` + `parser.rs`/`lexer.rs` (parité Rust — gate `fixtures.json` 465/465).
- `Node.cs` : porter le flag décimal si découplage du rendu.
- `LatexRenderer.cs` : émission du glyphe décimal depuis une préférence.
- `EngineCulture.cs` / `culture.rs` + `data/engine/cultures.json`.
- **Corpus** : `engine/tests/.../fixtures.json` (rejoué par plusieurs pipelines) —
  migration lourde en Monde A.
- **Préférence de rendu** : où vit-elle ? (Registry côté adapter VSTO, passée au
  moteur au render — le moteur reste agnostique Windows, cf. règle dure CLAUDE.md.)
- **NER** : `3.4` / `6,4` changent de tokenisation → vérifier les spans du corpus NER.
- **Parité starmath** (LibreOffice) + **OMML** (Word) à re-vérifier.

## 6. Questions ouvertes

- Monde A/B/C ? (bloquant — décision utilisateur)
- Si découplage du rendu : la préférence est-elle un réglage user global, ou
  strictement dérivée de la culture ? Interaction avec `MatrixEnv` (autre glyphe
  culture-dépendant) ?
- Accepte-t-on encore `.` comme décimal en fr en Monde B (aujourd'hui oui :
  `decimalsIn=[".",","]`) ?
