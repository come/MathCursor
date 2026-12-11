# Spike : insérer une équation dans Pages (2026-12-11, Pages 16 / « Creator Studio »)

- **MathML collé en texte brut** : reste du texte (contrairement à Word Mac).
- **Presse-papiers d'une équation copiée dans Pages** : format iWork propriétaire
  (`com.apple.iWork.TSPNativeData`, IWA = protobuf + snappy) qui ne contient que
  styles et référence (`TSWPEquationInfo`, cf. `TSPDescription`), plus un PDF du
  rendu (`TSPData.27`) ; ni MathML ni LaTeX. Pas de collage synthétique possible
  sans rétro-ingénierie fragile.
- **Fenêtre Insertion > Équation** (Option+Cmd+E) : accepte le LaTeX collé,
  Entrée insère. Retenu, avec délais fixes (≈ 1 s).
- **Pilotage par l'API d'accessibilité** (`PagesEquation.swift`) : échec,
  `AXFocusedUIElement` de Pages introuvable depuis la méthode de saisie
  (« Pages AX: pas de focus »). Piste non creusée : `AXEnhancedUserInterface`,
  ou interroger la fenêtre clé plutôt que le focus.
