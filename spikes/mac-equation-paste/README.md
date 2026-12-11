# Spike : coller une équation dans Word Mac / Pages

Question : un outil global Mac (popup hors logiciel) peut-il insérer une **vraie
équation** dans Word Mac en passant par le presse-papiers ? Si oui, pas besoin
d'add-in Office.js pour Word Mac.

Formule de test : `1/2 + x² + √(x+1)`.

## Résultats Word Mac 16.115 (2026-12-11) : ✅ concluant

Collage piloté par AppleScript (`paste object text object of selection`), puis
document enregistré en .docx et `word/document.xml` inspecté.

| Variante | Résultat |
|----------|----------|
| mathml-text | **vraie équation OMML** : `m:f`, `m:sSup`, `m:rad` corrects |

- Paragraphe vide → `m:oMathPara` (équation en display).
- Dans un paragraphe qui contient du texte → `m:oMath` **inline** dans le même
  `w:p`, à côté des runs de texte.

**Conclusion : un outil hors Word peut insérer une vraie équation dans Word Mac
en mettant du MathML en texte brut dans le presse-papiers puis en collant.**
Les autres variantes n'ont pas été testées : inutile, celle-ci suffit.

### Couverture sur le corpus `fixtures.json` (dossier `coverage/`)

Chaîne : 753 LaTeX distincts (tous les candidats de `fixtures.json`) →
`to_mathml.js` (KaTeX du projet) → `paste_batch.applescript` (collage dans Word,
45 s pour 753) → `analyze_docx.py` (classement) + `structure.py` (élément OMML
attendu par construction LaTeX) + export PDF pour contrôle visuel.

Réglages KaTeX retenus : `displayMode: true` (lim → `limLow`, ∑/∏ → `undOvr`,
∫ → `subSup`, comme `LatexToOmml`), puis retrait de `display="block"` (l'équation
reste inline). En mode inline, `\lim` devenait un simple indice (2/25).

Retouches MathML nécessaires (post-traitement après KaTeX) :
1. Retirer `separator="true"` et marquer `[` `]` non extensibles
   `fence="false"` : sinon Word prend `;` pour un délimiteur et casse les
   intervalles (`]-2;3[` → `-23`). 75 formules touchées, seules les 16
   intervalles/segments changent, à l'identique du LaTeX.
2. `\mathbin{/\!/}` (parallèle) : KaTeX imbrique des `mi` dans un `mo`, Word
   perd un « / ». Remplacer par `<mo>//</mo>` (5 formules).

Résultat après retouches : **753/753 équations**, structure attendue présente
pour 100 % des constructions (exposants 184, indices 161, fractions 129,
n-aires 48, matrices 38, limites 25, accents 24, flèches 19, `\left` 9,
racines 7, binomiaux 3). Contrôle visuel (PDF) : matrices, limites, unités,
chimie, intervalles corrects. Écart mineur connu : ∑ dans une cellule de
matrice a ses bornes à droite (style texte KaTeX dans les cellules).

Reste à valider : collage par Cmd+V synthétique depuis l'outil (autorisation
Accessibilité), et comportement quand le curseur est déjà dans une équation.

## Résultats Word Web (Chrome Mac, 2026-12-11)

Le navigateur ne transmet à la page que `public.html` et `public.utf8-plain-text` :
les variantes RTF, Flat OPC et les types MathML dédiés sont hors jeu sur le web.

| Variante | Résultat |
|----------|----------|
| mathml-text | collé en **texte** (le XML apparaît tel quel) |
| mathml-html | **texte aplati** `12+x2+x+1` en Cambria Math, sans structure |
| omml-html | **texte de repli** `1/2+x²+√(x+1)` : le bloc msEquation est ignoré |
| équation copiée depuis Word Web puis recollée | **rien** (document vide) |

Format de copie de Word Web (`word-web/`) : du HTML de rendu MathJax
(`MathEquationContainer`) avec le MathML dans un attribut `data-mathml`, plus un
texte brut dégradé. Aucun OMML.

**Conclusion : pas de chemin presse-papiers vers une vraie équation dans Word
Web**, Word Web ne sait même pas recoller sa propre équation. Pour Word Web,
seul un add-in Office.js (`insertOoxml`) peut insérer une équation. Word Mac
installé reste à tester (Étapes 1 et 2 ci-dessous) : son collage est natif
(RTF, types Word privés) et peut se comporter tout autrement.

## Étape 1 : capturer le format natif de Word (le plus instructif)

1. Dans Word Mac : Insertion > Équation, taper `x^2`, sélectionner l'équation, Cmd+C.
2. `swift clip.swift dump word-native`
3. `swift clip.swift types` : noter les types présents.
4. Nouveau document, `swift clip.swift replay word-native`, Cmd+V → l'équation
   revient-elle éditable ? (Si oui, on sait rejouer le format natif : il suffira
   de générer le même contenu.)

Refaire la même chose depuis Pages (`dump pages-native`).

## Étape 2 : tester chaque variante

Pour chaque variante (`swift clip.swift list`) :

```
swift clip.swift put <variante>
```

puis Cmd+V dans un paragraphe normal de Word, et noter :

- **équation** : objet équation éditable (clic → onglet Équation)
- **texte** : le XML/MathML apparaît en texte
- **image / rien / autre**

| Variante     | Word Mac (paragraphe) | Word Mac (dans une zone d'équation) | Pages |
|--------------|-----------------------|-------------------------------------|-------|
| mathml-text  |                       |                                     |       |
| mathml-html  |                       |                                     |       |
| mathml-type  |                       |                                     |       |
| omml-html    |                       |                                     |       |
| omml-text    |                       |                                     |       |
| rtf-omml     |                       |                                     |       |
| flatopc      |                       |                                     |       |
| latex-text   |                       |                                     |       |

Pour `latex-text`, tester surtout dans une zone d'équation Word (Alt+= ) avec le
mode LaTeX activé, puis « Professionnel ».

Envoyer aussi le dossier `word-native/` (index.tsv + fichiers) : c'est lui qui
dira quel format générer.
