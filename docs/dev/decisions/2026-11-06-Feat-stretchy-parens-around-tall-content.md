# Feat — Parenthèses extensibles autour d'un contenu haut (fraction, racine…)

**Date :** 2026-11-06
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :** [insertion OMML](2026-06-02-Feat-omml-insertion.md), [walker OMML→OMath](2026-06-10-Feat-undo-contract-omath-walker.md), [style des mots-clés](2026-11-06-Feat-upright-keywords-style.md)

## Citation acté

> « le cos(Pi/4) les parenthese restent petites , c'est quoi pour qu'elle prennent
> toute la hauteur ? » — utilisateur, 2026-11-06.

> « tentons ! » — utilisateur, 2026-11-06, sur la proposition : corriger dans la
> sérialisation, limité aux paires qui entourent une structure haute.

> « pareil pour ={(-π)/3;π/3} les acolades non ? » — utilisateur, 2026-11-06
> (extension aux accolades d'ensemble).

> « tu peux checker que ca marche aussi pour les () et les [] ? dans les intervalles
> notamment » puis « on se met dans la meme veine que les {} et les parenthèses non ?
> on reinvente pas un truc par dessus si ? » — utilisateur, 2026-11-12 (extension aux
> crochets d'intervalle).

## Contexte

Le moteur rend les parenthèses en caractères nus : `\cos(\frac{\pi}{4})`,
`(\frac{1}{2})^{4}`. `LatexToOmml` en fait du texte ; dans Word elles gardent la
taille du texte et la fraction déborde (vu en tournage le 06/11 : cos(π/3),
(1/2)⁴). Seul `\left( … \right)` donne un délimiteur `<m:d>`, qui s'étire.

## Décision

- **Dans `LatexToOmml`** (pur, aucun changement moteur ni Rust) : une paire
  `( … )` équilibrée dans le même groupe devient `<m:d>` **si son contenu contient
  une structure haute** : fraction (`m:f`), racine (`m:rad`), n-aire (`m:nary`),
  matrice (`m:m`), `lim` (`m:limLow`), délimiteur déjà haut (`m:d`), `m:eqArr`.
- Contenu simple (`f(x)`, `(n + 1)^2`, `B(1;18)`) : inchangé, texte comme
  aujourd'hui, pour ne pas modifier plus d'équations que nécessaire.
- **Accolades d'ensemble** : même règle pour `\{ … \}` (ensemble de
  solutions `S = \{-\frac{\pi}{3};\frac{\pi}{3}\}`) → `<m:d>` `{` `}`.
- **Crochets d'intervalle** (12/11) : même règle pour `[` et `]`. En notation
  française un crochet ouvre ou ferme dans les deux sens (`[a;b[`, `]a;b]`), donc la
  paire va du crochet au **crochet suivant** du même groupe (`FindNextBracket`), puis
  `<m:d>` avec les deux caractères tels quels si le contenu est haut :
  `S = [\frac{1+\ln 3}{2};+\infty[`. `[0;1]`, `]2;+\infty[` et `\sqrt[3]{x}`
  restent inchangés ; dans une réunion, seul l'intervalle haut s'étire.
- Un exposant après la paire s'attache au délimiteur : `(\frac12)^4` →
  `sSup(e = m:d)`.
- Le walker construit déjà les `m:d` (matrices, `\left`) : aucun changement.

## Alternatives écartées

- **Dans le moteur** (`\left( \right)` émis par `LatexRenderer` + port Rust +
  fixtures) : même résultat visuel, coût et risque de parité bien plus grands.
- **Toutes les paires en `<m:d>`** : aucun gain visuel sur un contenu simple, et
  davantage d'équations modifiées (structure Word différente pour `f(x)`).

## Hors périmètre

- Les crochets d'intervalle, d'abord laissés hors périmètre, sont traités depuis le
  12/11 (voir Décision).
