# Fix — `bar`/`conj`, `vec`, `hat` lisent comme `cos` (deux lectures) ; lettres primées après une lettre-unité

**Date :** 2026-11-26
**Kind :** Fix
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-06-15-Refactor-abs-norm-bar-via-vocab](2026-06-15-Refactor-abs-norm-bar-via-vocab.md),
[2026-10-28-Fix-indexed-name-application](2026-10-28-Fix-indexed-name-application.md),
[2026-11-02-Feat-units-toggle](2026-11-02-Feat-units-toggle.md)

## Citation acté

> « on me remonte que conj A'B' ne fonctionne pas :) et bar A'B' non plus du coup » — utilisateur, 2026-11-26

> « remarque bar z+1 devrait faire z+1 avec une barre au dessus non ? » — utilisateur, 2026-11-26

> « il faut que ca fasse comme cos du coup ! cos x+1 deux lectures conj x+1 deux lectures » — utilisateur, 2026-11-26

> « vec et hat je pense qu'on doit faire pareil en effet.. y'en a d'autres ? » — utilisateur, 2026-11-26

## Contexte

Deux causes indépendantes, toutes deux hors de `conj` lui-même :

1. **Lettre-unité après un postfixe.** `A` (ampère), `B` (byte), `m`, `g`, `s`… sont des
   mots-unités. La jonction implicite du lexer (`post`/`close` + `name`) ne couvrait pas la
   catégorie `unit` : `A'B'`, `f'g`, `n!m`, `(a+b)m` n'avaient **aucun** opérateur entre les
   deux morceaux → erreur moteur. (`A'C'` passait : `C` n'est pas une unité.)
2. **`bar` serré (`tight`).** L'opérande d'une décoration tight est un seul token : `bar AB`
   passe (AB = un token), `bar A'` (2 tokens) non. Et `bar z+1` ne proposait que `\bar{z}+1`,
   alors que `\overline{z+1}` est une lecture légitime (conj(z+i) ≠ z̄+i).

## Décision

- **`bar` (et son alias `conj`), `vec`, `hat` perdent `tight`** : ils se comportent comme
  `cos`. Collé, `conj x+1` → popup `\bar{x}+1` / `\overline{x+1}` ; espacé, `bar z +1` →
  `\bar{z}+1` en auto. `bar z^2` → popup `\bar{z}^{2}` / `\overline{z^{2}}`. `vec u+v` →
  popup `\vec{u}+v` / `\overrightarrow{u+v}` ; `hat x+1` idem.
- **Décoration large sur un contenu non plat = double imbrication** (+2, l'écart de popup).
  Contenu plat = lettres, nombres, primes, scripts atomiques reliés par des opérateurs
  faibles ou implicites. Une autre décoration, une matrice ou une fraction sous
  `\overline` / `\overrightarrow` n'est jamais l'intention : `vec AB+vec BC`, `bar z+bar w`,
  `vec u.vec v` restent en auto (comme `cos x+cos y`) et `vec u(1 2)` ne propose pas
  `\overrightarrow{u\begin{pmatrix}…\end{pmatrix}}`.
- **Repère** `(O, veci, vecj)` : `IsRepere` reconnaît une décoration (`AtomicLook`) au lieu
  d'exiger `tight`.
- **Le score garde la décoration « visuellement atomique »** : l'exemption de nesting
  (`NestStrong`, `AtomicScript`, `IndexedName`) se lit désormais `Tight || renderHook = deco`
  (`VocabEntry.AtomicLook`), et non plus `Tight` seul. Sans ça `\bar{z}` comptait comme une
  imbrication et cassait `abs z-conjz`, `cos x-conjz`, `P_bar(A)(B)`.
- **Nouvelle jonction lexer** `close`/`post` + `unit` → produit implicite. Une unité ne
  s'attache qu'à un nombre (règle `num`+`unit` prioritaire, inchangée). **Pas** derrière un
  `name` : `sinus` ne doit pas se lire `\sin(u)\,s`.
- `nabla` reste tight : son rendu `\nabla {0}` n'ajoute pas de parenthèses, `\nabla(f+g)` et
  `\nabla f+g` s'afficheraient pareil.

Résultats : `A'B'` auto ; `conj A'B'` / `bar A'B'` → popup `\overline{A'B'}` / `\overline{A'}B'` ;
`bar A'` → `\overline{A'}` ; `vec A'B'` → popup `\overrightarrow{A'B'}` / `\overrightarrow{A'}B'`.

## Alternatives écartées

- Garder `bar` tight et seulement élargir l'opérande aux « mots primés » (A', A'B') : règle
  le bug signalé mais pas `bar z+1`, que l'utilisateur veut à deux lectures.
- `unit` à droite de la jonction implicite pour toutes les catégories : casse `sinus`/`cosinus`.

## Limites connues

- `2A'` reste en erreur (2 ampères puis prime) — hors périmètre.
- `conj 2z`, `vec 2u` : popup à coût égal `\overline{2z}` / `\bar{2}z`.
