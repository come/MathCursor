# MathCursor pour Mac — bêta (Word)

MathCursor transforme ce que vous tapez au clavier (`1/2 + x^2`, `racine de x`,
`= 2(x+1)`…) en vraies équations Word. Sur Mac, il fonctionne dans
**Microsoft Word** (et, plus lentement, dans Pages).

Il faut un **macOS 13** ou plus récent. Les Mac Apple (M1, M2…) et Intel sont
pris en charge.

## Installation (une fois)

1. Ouvrez **`MathCursor-x.y.z.pkg`** et suivez l'installateur (mot de passe du Mac
   demandé).
2. **Ajoutez MathCursor comme source de saisie** : **Réglages Système > Clavier >
   Sources de saisie > Modifier… > « + »**, cherchez **MathCursor**,
   puis **Ajouter**.
3. Dans la barre des menus (icône du clavier en haut à droite), **choisissez
   MathCursor** quand vous travaillez dans Word. Il garde votre disposition de
   clavier habituelle ; hors de Word et Pages, il ne fait rien.
4. **Autorisez l'Accessibilité** : à la première conversion, macOS le demande.
   Allez dans **Réglages Système > Confidentialité et sécurité > Accessibilité**
   et activez **MathCursor**. (Il en a besoin pour coller l'équation dans Word.)
5. **Autorisez le pilotage de Word** : macOS demande « MathCursor souhaite
   contrôler Microsoft Word » → **OK**. (Il en a besoin pour placer les
   équations, les aligner et sortir de l'équation après insertion.)

## Utilisation

- Tapez votre formule dans Word. Après une courte pause, une **suggestion**
  apparaît sous le texte : **Tab** l'insère, **↓/↑** choisit une autre lecture,
  **Échap** la met en pause (jusqu'au prochain Ctrl+Espace).
- **Ctrl+Espace** convertit à la demande.
- **Suites d'égalités** : sur la ligne suivante, tapez `= 2(x+1)` → le bloc
  s'aligne ; la ligne d'après s'ouvre avec `= ` ; **Entrée** sur un `=` seul
  termine la suite. Sur la même ligne, `= …` après une équation la prolonge.
- **Systèmes** : `{ x+y=1 ; x-y=3` (ou Maj+Entrée entre les lignes).
- **Cmd+Z** juste après une conversion rend le texte tapé.
- **Ctrl+Espace juste après une équation** : revenir au texte tapé, l'encadrer,
  ou une autre lecture.

## Si quelque chose ne va pas

- **Rien ne se passe** : vérifiez que MathCursor est bien la source de saisie
  choisie (barre des menus) et qu'il est autorisé dans Accessibilité.
- **L'équation n'est pas alignée ou le curseur reste dedans** : vérifiez
  l'autorisation « contrôler Microsoft Word » (Réglages Système >
  Confidentialité et sécurité > Automatisation > MathCursor > Microsoft Word).
- **Désinstaller** : retirez MathCursor des Sources de saisie, puis supprimez
  `/Library/Input Methods/MathCursor.app`.

MathCursor n'envoie rien sur Internet : tout est calculé sur votre Mac.
