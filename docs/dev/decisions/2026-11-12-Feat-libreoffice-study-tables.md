# Feat — LibreOffice : tableaux de signe et de variation (chantier 7)

**Date :** 2026-11-12
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md) (chantier 7),
[2026-10-16-Feat-sign-variation-table-insert](2026-10-16-Feat-sign-variation-table-insert.md),
[2026-10-19-Feat-study-table-cell-roles-contextual-popup](2026-10-19-Feat-study-table-cell-roles-contextual-popup.md),
[2026-10-19-UX-variation-arrow-palette](2026-10-19-UX-variation-arrow-palette.md)

## Citation acté

> « fais toutes les etapes et on verifiera à la fin » — utilisateur, 2026-11-11

## Décision

Un vrai tableau Writer, comme dans Word : chaque case reste une case où l'on
tape et où MathCursor convertit.

1. **Règles pures** (`mc_lo/study.py`) : port de `StudyTableTemplate.cs` —
   gabarits signe et variation, rôles, styles (mêmes noms que Word), choix par
   case, largeurs, plans d'ajout et de suppression d'une valeur de x,
   alignement des extremums. Tests repris de `StudyTableTemplateTests.cs`.
2. **Colle UNO** (`mc_lo/study_uno.py`) : insertion du gabarit (étiquettes
   `f(x)`, `f′(x)` posées en formules MathCursor), lecture des rôles depuis les
   styles de paragraphe, actions, remise en forme (largeurs, cadre, séparateurs
   horizontaux, fonds de la ligne x et de la colonne d'étiquettes, hauteur des
   lignes de variation, extremum en haut ou en bas selon les flèches voisines).
3. **Popup de case**, à l'entrée du caret, dans la même coquille que les autres
   menus :

   | Case | Choix |
   |---|---|
   | Étiquette de ligne (texte ou formule cliquée) | ＋ ligne de signe · ＋ ligne de variation · supprimer la ligne |
   | Frontière d'une ligne de signe ou de variation | `0` · `‖` valeur interdite |
   | Intervalle d'une ligne de variation | `↗` · `↘` · `→` |
   | Valeur de x | rien d'office ; **Ctrl+Espace** sur une valeur vide ou numérique : ＋ valeur à gauche · ＋ valeur à droite · supprimer |

   Elle s'efface à la première touche, ne se rouvre pas dans la même case après
   un choix ou Échap, et cède la place à la popup de conversion.
4. **Menu** : « Tableau de signe » et « Tableau de variation » ; bouton
   « Tableau » dans la barre.

## Écarts assumés avec Word

- **Règles pures en Python, pas en Rust** (la feuille de route disait Rust) :
  aucun autre hôte ne dessine de tableau, et un aller-retour vers un binaire
  pour une grille statique n'apporte rien. À porter si VSCode en a un jour l'usage.
- **Valeur interdite** : caractère `‖` dans chaque case de la colonne, pas une
  double ligne sur toute la hauteur.
- **Pas de filet vertical sous un `0`** ni sous une valeur de x.
- **Pas de réduction automatique de la police** quand une case déborde.
- **Une valeur écrite dans un intervalle de la ligne x ne crée pas de colonne** :
  on passe par Ctrl+Espace sur une valeur de x.
- **Pas de filet après la colonne d'étiquettes** : la teinte la délimite.

## Constats LibreOffice (2026-11-12)

- Poser un fond ou une bordure sur une case par `cell.BackColor` /
  `cell.RightBorder`, ou sur une plage par `getCellRangeByName`, fait tomber
  LibreOffice à la fermeture du document. Le fond passe par un curseur de
  tableau (`createCursorByCellName`), qui ne pose pas ce problème. `RightBorder`
  par ce curseur borde les paragraphes, pas les cases : abandonné.
- **Sans fenêtre, LibreOffice tombe quand on ferme un document dont le caret
  est passé dans un tableau**, y compris un tableau ordinaire inséré par
  `.uno:InsertTable`, sans aucun code MathCursor (reproduit seul). Le banc
  laisse donc ouverts les documents à tableau. **À vérifier à la main dans un
  vrai Writer** : insérer un tableau, y laisser le curseur, fermer le document.

## Conséquences

- **Code touché** : `mc_lo/study.py`, `mc_lo/study_uno.py` (nouveaux),
  `app.py`, `strings.py`, `mathcursor.py`, `tools/gen_addons.py`, tests.
- Corrections au passage : un résultat de détection tardif ne ferme plus un
  menu ouvert entre-temps.

## Résultat (2026-11-12)

40 tests unitaires Python, 29 scénarios d'intégration verts (gabarit de signe,
variation : palette de flèches, valeur interdite sur toute la colonne, ligne
ajoutée depuis une étiquette en formule, valeur de x ajoutée par Ctrl+Espace).
Rendu contrôlé sur image.

## Validation post-fix

`lo_integration.py` vert ; recette manuelle à la fin, dont la fermeture d'un
document avec le curseur dans un tableau.
