# Feat — LibreOffice : source stockée et édition (chantier 3)

**Date :** 2026-11-11
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md) (chantier 3),
[2026-04-27-Feat-edit-mode-revert-source](2026-04-27-Feat-edit-mode-revert-source.md),
[2026-10-14-Feat-chain-same-line-merge](2026-10-14-Feat-chain-same-line-merge.md),
[2026-06-22-Refactor-boxed-post-hoc-only-out-of-engine](2026-06-22-Refactor-boxed-post-hoc-only-out-of-engine.md)

## Citation acté

> « fais toutes les etapes et on verifiera à la fin » — utilisateur, 2026-11-11

## Contexte

Une formule insérée par l'extension ne gardait pas ce qui avait été tapé : pas
de retour à la saisie, et une chaîne ne pouvait s'étendre que dans la foulée
(l'état vivait en mémoire). Word garde la source et offre, sur une équation,
« Encadrer cette formule » et « Revenir à la saisie initiale ».

## Décision

1. **Source dans l'objet formule** (`mc_lo/source.py`, pur) :
   - `Description` = les lignes tapées, une par ligne (c'est aussi le texte de
     remplacement des lecteurs d'écran : la saisie est lisible) ;
   - `Title` = `mc:<genre>:<i,j,…>`, genre `eq` / `chain` / `system` et candidat
     choisi par ligne.
2. **Chaîne relue depuis l'objet** : une ligne à marqueur étend la formule
   `eq` ou `chain` qui termine le paragraphe du dessus, même après fermeture
   et réouverture du document.
3. **Fusion sur la même ligne** : une relation tapée juste derrière une
   équation `eq` donne une seule formule, relue depuis la saisie réunie.
4. **Menu d'une formule sélectionnée** (clic sur la formule, ou Ctrl+Espace
   formule sélectionnée) : « Encadrer cette formule » / « Retirer le cadre »
   et « Revenir à la saisie initiale ». Même coquille, lignes en texte
   (`{"text": …}`), affichée près de la souris.
5. **Encadrer** = bordure de l'objet Writer (0,75 pt, marge 0,8 mm), pas une
   construction dans la formule : StarMath n'a pas de cadre, et Word encadre
   lui aussi après coup, hors moteur.
6. **Revenir à la saisie** : l'objet est remplacé par son texte, une ligne de
   chaîne par paragraphe, en un pas d'annulation.

## Tradeoff & alternatives écartées

- **Table hash → source dans le document** (comme Word) : écartée par la
  feuille de route, les propriétés de l'objet voyagent au copier-coller.
- **JSON dans la description** : écarté, il serait lu tel quel par un lecteur
  d'écran.
- **Menu au caret** : impossible, Writer n'a pas de caret texte quand un objet
  est sélectionné (POC) ; la souris vient de cliquer la formule.
- **Réouverture de la formule dans la popup pour la modifier** : non retenue
  ici ; le retour à la saisie puis une nouvelle conversion couvre le besoin.

## Conséquences

- **Code touché** : `mc_lo/` (`source.py` nouveau, `writer.py`, `detect.py`,
  `paragraph.py`, `app.py`, `strings.py`), `rust/mc-popup/web/index.html`
  (lignes en texte), tests.
- **Limite** : l'export `.docx` convertit la formule et perd titre et
  description (POC) ; la formule reste, sans retour à la saisie ni extension
  de chaîne. `.odt` : conservé.
- Les formules insérées avant ce chantier n'ont pas de source.

## Résultat (2026-11-11)

- POC : titre et description conservés en `.odt`, perdus en `.docx` ;
  l'écouteur de sélection voit l'objet ; bordures et remplacement par du texte
  fonctionnent ; pas de curseur de vue quand un objet est sélectionné.
- 28 tests unitaires Python, 18 scénarios d'intégration verts (source dans
  l'objet, fusion sur la même ligne, chaîne poursuivie après réouverture,
  menu : encadrer puis revenir à la saisie).

## Validation post-fix

`scripts/run-tests.ps1` vert ; `lo_integration.py` vert ; recette manuelle à
la fin (position du menu près de la souris à juger à l'œil).
