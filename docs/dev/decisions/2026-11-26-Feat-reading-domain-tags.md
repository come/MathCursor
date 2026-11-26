# Feat — Étiquettes de domaine sur les lectures du moteur

**Date :** 2026-11-26
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-10-16-Feat-physics-chemistry-mode](2026-10-16-Feat-physics-chemistry-mode.md),
[2026-11-02-Feat-units-toggle](2026-11-02-Feat-units-toggle.md),
[2026-11-26-Fix-bar-like-cos-and-primed-letters](2026-11-26-Fix-bar-like-cos-and-primed-letters.md)

## Citation acté

> « ptetre qu'on peut flager certaines lectures maths / vecteur / geometrie et quand on est en option chimie on les retire tu vois le genre ? » — utilisateur, 2026-11-26

> « on tag aussi chimie, par exemple d'ailleurs ! vector / complex / units / chimie / physiques / etc et les options viennent affiner si on veut les flags ou pas ? » — utilisateur, 2026-11-26

Réponses aux questions de cadrage puis plan approuvé en plan mode le 2026-11-26 :

> « Garder 2 boutons » (interrupteurs visibles) ; « Oui, avec ce 1er cas » (mélanges interdits, sous vec/bar/hat jamais de formule chimique) — utilisateur, 2026-11-26

## Contexte

En mode physique-chimie, `vec BC` proposait `\overrightarrow{BC}` et
`\overrightarrow{\mathrm{B}\mathrm{C}}` (BC lu comme formule bore + carbone). Les deux options
existantes (physique-chimie, unités) n'agissent que dans le lexer, par des tests en dur ; aucune
lecture ne sait de quel domaine elle relève.

## Décision

- **Domaines** : `set`, `vector`, `complex`, `geometry`, `unit`, `chem`, `phys`. Pas
  d'étiquette = maths générales, toujours actives.
- **Étiquettes dans les données** : champ `domain` des entrées de `symbols.json` (vec → vector ;
  bar, Re, Im, arg → complex ; hat → geometry ; in, subset, union, inter → set ; ·unit → unit),
  `altDomains` parallèle à `alts` (R/N/Z/Q/C : `[null, "set"]`). Les lectures produites par code
  sont étiquetées à la source : formule chimique → chem, particule et grandeur → phys, mot-unité
  et unité composée → unit.
- **Transport** : `Token.Doms` (parallèle à `Syms`) → `Node.Dom` sur les atomes ; domaine
  effectif d'un nœud = `Dom` ou, à défaut, celui de son entrée de vocabulaire.
- **Options → domaines** en un point unique, `EngineCulture.Allows(domain)` : chem et phys ←
  physique-chimie ; unit ← unités ; le reste toujours actif. Les tests du lexer passent par
  `Allows`. Filet final : une lecture contenant un nœud d'un domaine inactif est écartée.
- **Mélanges interdits** : `data/engine/domains.json` (`forbiddenUnder`) liste des couples
  (domaine porteur, domaine interdit dans son opérande). Premier jeu : vector, complex,
  geometry au-dessus de chem. Appliqué comme **filtre**, pas comme coût.
- **Interface inchangée** : mêmes deux boutons, même grammaire de culture (`+physchem`,
  `+nounits`), même stockage dans les hôtes. Un futur bouton = une ligne dans `Allows`.
- Port Rust en parité (`fixtures.json` 100 %).

## Alternatives écartées

- Un bouton par domaine (Vecteurs, Complexes, Ensembles…) : trop de réglages pour un lycéen,
  reportable sans toucher au moteur.
- Profils prédéfinis (Maths / Physique-chimie / Tout) : moins fin.
- Mélange interdit sous forme de coût : une formule chimique sous un vecteur n'est jamais
  l'intention, inutile de la garder en fin de popup.

## Limites connues

- En mode physique-chimie, `vec CO2` n'a plus aucune lecture : `CO2` n'y est lu que comme
  formule (pas de lecture maths alternative), et une formule sous un vecteur est écartée.
- Le filtre agit sur les lectures finales (`ForestEngine.Finish`) : les fenêtres
  intermédiaires de recombinaison ne le voient pas. Sans effet sur le corpus actuel.

- `bar` sert aussi pour la moyenne (x̄) et le segment ; l'étiquette `complex` est un nom de
  famille, sans effet tant qu'aucune option ne retire `complex`.
