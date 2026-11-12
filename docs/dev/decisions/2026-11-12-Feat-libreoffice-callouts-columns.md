# Feat — LibreOffice : encadrés et colonnes (chantier 6)

**Date :** 2026-11-12
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md) (chantier 6),
[2026-06-20-Feat-encadres-callouts-boxed](2026-06-20-Feat-encadres-callouts-boxed.md),
[2026-06-10-Feat-ribbon-columns-settings-culture](2026-06-10-Feat-ribbon-columns-settings-culture.md)

## Citation acté

> « fais toutes les etapes et on verifiera à la fin » — utilisateur, 2026-11-11

## Décision

Port UNO de `CalloutInserter.cs` et `ColumnLayoutInserter.cs` dans
`mc_lo/layout.py`, accessibles par le menu MathCursor (sous-menus « Encadré »
et « Colonnes »).

- **Encadré** (théorème, définition, propriété, exemple) : un paragraphe de
  titre en capitales grasses de la couleur d'accent, inséré avant la sélection
  ou le paragraphe courant ; titre et contenu reçoivent une barre à gauche
  (2,25 pt) et un fond teinté. Mêmes couleurs que Word. Corps vide : le caret
  reste dans l'encadré ; sinon il sort dessous. Un paragraphe non encadré est
  créé sous la boîte si elle termine le texte.
- **Colonnes** (1 à 4) : tableau d'une ligne sans cadre, filet de 0,5 pt entre
  les colonnes. La sélection éventuelle part dans la première colonne ; le
  caret y est placé.
- Un seul pas d'annulation par insertion.

## Tradeoff & alternatives écartées

- **Styles de paragraphe nommés** pour les encadrés : écartés pour l'instant,
  la mise en forme directe reproduit Word à l'identique et ne laisse pas de
  styles orphelins dans le document. À reconsidérer si l'on veut changer
  l'apparence de tous les encadrés d'un coup.
- **Cadre de texte** (frame) pour l'encadré : écarté, le texte y sort du flux
  et les formules s'y convertissent moins naturellement.
- **Sections en colonnes de Writer** : écartées, le texte y coule d'une
  colonne à l'autre, alors que l'usage visé est côte à côte (énoncé / figure).

## Conséquences

- **Code touché** : `mc_lo/layout.py` (nouveau), `app.py`, `mathcursor.py`,
  `tools/gen_addons.py` (sous-menus), `oxt/Addons.xcu`, tests.
- **Constat de test** : fermer par l'API un document dont le curseur de vue est
  dans une cellule de tableau fait tomber LibreOffice, extension installée ou
  non. Le banc sort le caret du tableau avant de fermer. À vérifier à la main
  qu'une fermeture normale ne pose pas de souci.
- La relecture de `ParaBackColor` rend −1 alors que le fond est bien rendu : le
  test ne s'y fie pas, le contrôle est visuel.

## Résultat (2026-11-12)

27 scénarios d'intégration verts (encadré autour d'un paragraphe, encadré
vide, colonnes). Rendu contrôlé sur image : barre, fond, titre, filets.

## Validation post-fix

`lo_integration.py` vert ; recette manuelle à la fin.
