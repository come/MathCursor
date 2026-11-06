# Feat — Style des mots-clés (italique / droit) à côté de la police math

**Date :** 2026-11-06
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :** [sélecteur de police math](2026-06-22-Feat-math-font-selector.md), [walker OMML→OMath](2026-06-10-Feat-undo-contract-omath-walker.md), mode Physique-chimie

## Citation acté

> « pour moi c'est bon en italique les mots clés.. eventuellement faire une option
> de style => droit / italique mais avec italique par defaut » — utilisateur, 2026-11-06.

> « juste a coté de la police non dans le ruban ? » — utilisateur, 2026-11-06.

> « 1 prochaines conversions » — utilisateur, 2026-11-06 (le choix s'applique aux
> prochaines conversions seulement, pas rétroactivement).

## Contexte

Le moteur rend les mots-clés en LaTeX droit (`\cos`, `\lim`, `\mathrm{Mn}`,
`\mathrm{cm}`, `\operatorname{…}`, `\text{…}`), mais `LatexToOmml` les sérialise
comme des maths ordinaires, sans `<m:sty m:val="p"/>` : Word les affiche en
italique (𝑐𝑜𝑠, 𝑀𝑛𝑂₄⁻). Constaté en tournage le 06/11 (trigo, oxydoréduction ;
déjà vu sur les unités le 28/10). L'utilisateur trouve l'italique acceptable et
veut le garder par défaut, avec une option pour le droit.

L'insertion ne passe pas par `InsertXML` : le walker `OmmlToOMathBuilder` pose
chaque run par `Range.Text`, donc un `m:rPr` émis par la sérialisation serait
perdu. POC du 06/11 (Word, COM) : `Range.Font.Italic = 0` sur un run d'équation
produit exactement `<m:rPr><m:sty m:val="p"/></m:rPr>`.

## Décision

- **Ruban** : une liste « Style math : Italique / Droit » juste sous « Police
  math », dans le même groupe. **Italique par défaut.**
- **Réglage global** dans `settings.json` (`math_style`: absent = italique,
  `"upright"` = droit), comme la police : c'est une préférence typographique de
  l'utilisateur, pas une propriété du document.
- **Prochaines conversions seulement** : changer le style ne retouche pas les
  équations existantes (Word ne sait plus quels runs étaient des mots-clés).
- **Sérialisation** (`LatexToOmml`, pur) : paramètre optionnel
  `uprightKeywords` (défaut `false` = sortie identique à aujourd'hui). À `true`,
  les runs issus de `\mathrm`, `\operatorname`, `\text`, des fonctions (`\sin`,
  `\cos`, `\tan`, `\ln`, `\log`, `\exp`) et des `\lim`/`\max`/`\min`/`\sup`/`\inf`
  portent `<m:rPr><m:sty m:val="p"/></m:rPr>`.
- **Walker** : un run qui porte `m:sty p` reçoit `Range.Font.Italic = 0` après
  sa pose (seul moyen validé par POC de produire le style droit via l'OM).
- Tests xUnit de sérialisation pour les deux modes ; le mode italique reste
  octet pour octet celui d'aujourd'hui.

## Alternatives écartées

- **Bouton par document** (comme « Unités ») : le style est une préférence de
  l'utilisateur, pas du document.
- **Dans la fenêtre Paramètres** : l'utilisateur veut le voir à côté de la police.
- **Rétroactif** (reconvertir chaque équation depuis sa source stockée) : plus
  lourd, inopérant sur les équations tapées sans MathCursor ; pourra venir plus tard.
- **Droit par défaut** : refusé, l'italique convient à l'utilisateur et ne change
  rien pour les documents existants.

## Hors périmètre

- Parenthèses non étirées autour des fractions (`(1/2)^4`, `cos(π/3)`) : chantier
  distinct (délimiteurs `m:d`).
- Renommage des groupes du ruban « Mise en page » / « Outils » : proposé le 06/11,
  pas encore validé.
