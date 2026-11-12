# Feat — LibreOffice : outil Courbe (chantier 8)

**Date :** 2026-11-12
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** — (lève la réserve « sans parité Rust en v1 » de
[2026-10-31-Feat-insert-curves](2026-10-31-Feat-insert-curves.md))
**Lié à :**
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md) (chantier 8),
[2026-10-31-Feat-insert-curves](2026-10-31-Feat-insert-curves.md),
[2026-11-09-Feat-curve-axis-scales](2026-11-09-Feat-curve-axis-scales.md)

## Citation acté

> « fais toutes les etapes et on verifiera à la fin » — utilisateur, 2026-11-11

## Décision

1. **Port Rust du moteur de tracé** : `rust/mc-engine/src/plot.rs` reprend
   `FunctionCompiler.cs` (saisie → fonction numérique, mêmes refus motivés),
   `Sampler.cs` (polylignes coupées aux asymptotes et aux trous du domaine,
   fenêtres automatiques) et `Axis.cs` (échelles standard, π, logarithmique, pas
   choisi ; bornes tapées comme `2pi`). Les 29 cas d'évaluation de
   `PlotTests.cs` sont rejoués à l'identique.
2. **Rendu SVG dans le moteur Rust** (`plot::figure`) : quadrillage, axes par
   l'origine quand elle est dans le cadre, graduations, courbes aux couleurs de
   la palette de Word, légende dès deux courbes. Le même SVG sert à l'aperçu
   et à l'image insérée (vectorielle).
3. **Verbe `PLOT`** du binaire `analyze` : réglages JSON → `{svg, curves,
   window}` ; chaque saisie porte son résultat (LaTeX ou raison du refus).
4. **Panneau « Courbes »** : page `curve.html` dans la coquille (mode
   `--window`), une ligne par fonction, repère, échelles, quadrillage, aperçu en
   direct (chaque modification repasse par le moteur), Entrée = Insérer.
5. **Image modifiable**, comme dans Word : titre `MathCursor.Curve:<id>`,
   description lisible, réglages dans une propriété du document
   `MathCursor.Curve.<id>`. Image sélectionnée : menu « Modifier la courbe… »
   (ou l'entrée Courbe du menu) rouvre le panneau, Insérer remplace l'image.
   Équation MathCursor sélectionnée : le panneau s'ouvre pré-rempli.

## Tradeoff & alternatives écartées

- **Rendu dans la page (JavaScript)** : écarté, il aurait fallu un second
  rendu pour l'image insérée ; un SVG produit par le moteur sert aux deux.
- **Image PNG** comme dans Word : écartée, Writer accepte le SVG et l'image
  reste nette à l'impression.
- **Style « main levée »** : non repris ; le réglage `curve_style` de Word est
  conservé dans le fichier de réglages, sans effet ici.
- **Choix d'une lecture alternative par fonction** (`Picks` de Word) : non
  repris, la première lecture traçable est retenue.
- **Réglages dans la description de l'image** : écartés, elle sert au texte de
  remplacement. Conséquence, comme dans Word : copiée dans un autre document,
  l'image reste mais n'est plus modifiable.

## Conséquences

- **Code touché** : `rust/mc-engine` (`plot.rs`, `bin/analyze.rs`, `lib.rs`),
  `rust/mc-popup/web/curve.html`, `adapter-libreoffice/` (`mc_lo/curves.py`
  nouveau, `app.py`, `strings.py`, `rust_clients.py`, `mathcursor.py`, menu),
  tests.
- **VSCode** peut désormais tracer par le même verbe.
- **Parité C# ↔ Rust du tracé** : assurée par les cas repris à la main, pas par
  une fixture partagée. À faire si le moteur de tracé évolue.

## Résultat (2026-11-12)

39 tests unitaires Rust (dont 9 pour le tracé), 30 scénarios d'intégration
verts (insertion, réglages gardés, saisie non traçable ignorée, modification
qui remplace l'image). Figure et panneau contrôlés sur image.

## Validation post-fix

`cargo test -p mc-engine` vert ; `lo_integration.py` vert ; recette manuelle.
