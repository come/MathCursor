# Feat — Graduations par axe pour l'outil Courbe (standard / π / log / pas personnalisé)

**Date :** 2026-11-09
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :** [2026-10-31-Feat-insert-curves](2026-10-31-Feat-insert-curves.md), [2026-10-31-UX-curve-floating-panel](2026-10-31-UX-curve-floating-panel.md), rapport utilisateur `fe9e7176` (2026-11-03)

## Citation acté

> « je verrais plutot le 2 => standard / pi / logarithmique ... » puis « pas personnalisé, go » — utilisateur, 2026-11-09

## Contexte

Rapport « Signaler une erreur » `fe9e7176` (0.13.2, 2026-11-03), sur un cours
« Trigonométrie, Fonctions sinus et cosinus » :

> « Pouvoir déterminer les graduations (\pi/2 par exemple) sur les axes »

Les graduations sont aujourd'hui calculées par `Sampler.Ticks(min, max)` (pas
1/2/5×10ᵏ) sans aucun réglage. Pour sin/cos sur [0 ; 2π], l'axe est gradué 1…6 :
les zéros et extrema (π/2, π, 3π/2, 2π) tombent entre les graduations, ce qui
rend la figure inutilisable pour un cours de trigo.

## Décision

### Un mode de graduation par axe (x et y, indépendants)

- **Standard** : comportement actuel (1/2/5×10ᵏ). Défaut.
- **π** : multiples de π, pas π/2 ou π/4 (ou π, 2π… si l'intervalle est large)
  choisi selon la largeur ; étiquettes « π/2 », « π », « 3π/2 », « −π »…
- **Logarithmique** : tracé en échelle log sur cet axe ; graduations aux
  puissances de 10, grille secondaire 2…9 ; borne min > 0 obligatoire, sinon
  erreur claire dans le panneau.
- **Pas personnalisé** : l'utilisateur tape le pas (`0.25`, `pi/3`…) ; les
  étiquettes suivent (multiples de π affichés en π si le pas en contient).

Les bornes (min/max) acceptent des expressions constantes (`2pi`, `-pi/2`),
évaluées par le moteur.

### Répartition des couches

- **Moteur (pur, `engine/.../Plot`)** : calcul des graduations par échelle,
  avec leur étiquette (valeur + texte linéaire/LaTeX) ; échantillonnage en x
  régulier en log quand l'axe x est log. Tests xUnit dans `PlotTests`.
- **Adapter (`CurveRenderer`, `CurvePanel`, `CurveSpec`)** : `Mapper` gère la
  transformation log ; étiquettes en texte (« π/2 », « 10⁶ ») dans la police
  du repère, comme les graduations numériques ; deux listes « Graduations »
  + champ de pas dans le panneau.
- **Persistance** : attributs `xscale`/`yscale` (`linear` | `pi` | `log` |
  `step`) et `xstep`/`ystep` dans la part XML `urn:mathcursor:curve:v1`.
  Absents = standard → anciens documents inchangés, pas de bump de namespace.

### Découpage

1. Standard / π / pas personnalisé (répond directement au rapport).
2. Logarithmique (touche l'échantillonnage et la projection).

## Tradeoff & alternatives écartées

- **Détection π automatique sans UI** (piste 1) : couvre la trigo mais pas le
  besoin plus général (log, pas imposé par l'énoncé) ; un comportement implicite
  est aussi moins prévisible pour l'élève qu'un choix explicite.
- **Un seul réglage commun aux deux axes** : faux pour la trigo (x en π, y en
  standard) et pour le semi-log.
- **Calcul des graduations dans l'adapter** : le garder dans le moteur le rend
  testable sans WPF et réutilisable par les autres hôtes.

## Conséquences

- **Code touché** : `engine/src/MathCursor.Engine/Plot/Sampler.cs` (graduations
  par échelle, échantillonnage log), `adapter-vsto/.../Host/Curves/CurveSpec.cs`
  (attributs XML), `CurveRenderer.cs` (projection + étiquettes),
  `adapter-vsto/.../UI/CurvePanel.cs` (listes + pas + bornes en expressions).
- **Tests** : `PlotTests` (graduations π/pas/log, étiquettes) ; `CurveTests`
  (aller-retour XML, rétro-compat d'une spec sans attribut).
- **Rétro-compat** : totale, le défaut reproduit le rendu actuel.

## Réalisation (2026-11-09)

Les deux étapes livrées ensemble.

- Moteur : `engine/src/MathCursor.Engine/Plot/Axis.cs` (nouveau : `AxisScale`,
  `AxisTick`, `Axis.Ticks/Format/PiFraction/TryParseValue/Forward/Inverse`) ;
  `Sampler.Sample(f, w, xs, ys)`, `Sampler.Visual`, `AutoX/AutoY` avec échelles.
- Adapter : `CurveSpec` (attributs), `CurveRenderer` (`Mapper` log, grille
  secondaire, « y » à droite de la flèche si une graduation est tout en haut),
  `CurveController` (zoom molette dans l'espace visuel, arrondi des bornes log
  en chiffres significatifs), `CurvePanel` (liste + pas + message si borne
  ≤ 0 en log), `Strings`.
- Tests : `AxisTests` (38 cas moteur), `CurveTests` (+3 aller-retour XML /
  repli, +4 sondes PNG `scale-*.png`). Gate `scripts/run-tests.ps1` vert.

## Validation post-fix

- Tests xUnit verts (`scripts/run-tests.ps1`).
- Dans Word : sin/cos sur [0 ; 2pi] en mode π → graduations π/2, π, 3π/2, 2π ;
  `exp(x)` avec y log → droite ; rouvrir une courbe existante → rendu inchangé.
