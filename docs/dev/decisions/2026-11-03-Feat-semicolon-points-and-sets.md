# Feat — Point-virgule français : coordonnées de point et ensembles

**Date :** 2026-11-03
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :** ADR 2026-06-12 (tuples à virgules, listes nues, repère), séparateur
d'intervalle de la culture (`EngineCulture.IntervalSep`)

## Citation acté

> « tu peux traiter le cas S = {1 ; 3} et B(1;2) il me semblait que ca marchait avant
> quand meme :) » puis « ok pour le plan » — utilisateur, 2026-11-03.

## Contexte

Cas réels (exercices de 1re) : `B(1;18)` donnait `B` suivi d'un vecteur colonne, et
`S = {1 ; 3}` ne donnait aucune lecture. Seules les virgules marchaient
(`A(1, 2)` en popup, `{1,2,3}`), alors qu'en français la virgule est décimale et le
séparateur écrit est le point-virgule. L'historique montre que ces deux écritures
n'ont jamais marché dans le moteur forest : `(1; 2)` → vecteur colonne est une
fixture depuis le portage.

## Décision

Uniquement quand le séparateur de la culture n'est pas la virgule (FR : `;`) :

- **Ensemble** : `{a ; b ; …}` fermé, découpé au point-virgule de profondeur 0, donne
  l'ensemble `\{a;b\}` (séparateur conservé, comme pour les intervalles).
- **Point** : une lettre MAJUSCULE seule collée à `(a ; b)` ou `(a ; b ; c)` donne
  `B(1;18)` en lecture unique : les lectures matrices se taisent (même mécanisme que le
  repère). `(1;2)` sans lettre devant reste un vecteur colonne (fixture inchangée).
- Nœuds `tuple`/`set` : champ `Sep` (défaut `,`), rendu LaTeX et StarMath. Même
  changement dans `rust/mc-engine` (parité), fixtures ajoutées.

## Écartés

- **Toute parenthèse `(a;b)` lue comme un couple** : casserait les vecteurs colonnes,
  que les élèves tapent ainsi.
- **Garder la matrice en 2e lecture après une majuscule** : une popup de plus pour un
  cas quasi inexistant en lycée (une matrice notée collée à une lettre).
