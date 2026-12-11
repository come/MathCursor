# Feat — Hôte macOS : méthode de saisie qui insère de vraies équations dans Word Mac

**Date :** 2026-12-11
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :** spike `spikes/mac-equation-paste/` (README = résultats) ;
[2026-11-13-Feat-anki-addon-host](2026-11-13-Feat-anki-addon-host.md) (moteur
exporté en C ABI par `mc-wasm`, même protocole ligne) ;
[2026-06-24-Feat-libreoffice-popup-webview-shell-rust](2026-06-24-Feat-libreoffice-popup-webview-shell-rust.md)
(popup KaTeX, assets `rust/mc-popup/web`) ; CLAUDE.md « Phase 2 : portage Office.js ».

## Citation acté

> « yes on y va » — utilisateur, 2026-12-11

En réponse au plan « outil de saisie macOS », option A (méthode de saisie IMK),
périmètre v1 et spikes S1-S3 d'abord. Contexte de la demande : « c'est peut
etre un truc plus global pour mac qu'il faudrait faire, une popup en dehors
d'un logiciel » puis « j'ai quand meme l'impression que le "clavier" est le
meilleur truc ».

## Contexte

Word Mac ne fait pas tourner l'add-in VSTO. Le cadrage historique (CLAUDE.md)
prévoyait un add-in Office.js pour Word Web / Mac / iPad. Office.js n'expose
pas la position du caret (popup reléguée dans un volet latéral) ni d'événement
de frappe. L'utilisateur veut plutôt un outil global au Mac, popup au caret,
utilisable hors Word.

Le point dur d'un outil hors Word : il ne peut produire que du texte. Le spike
du 2026-12-11 a tranché :

- **Word Web** : aucun format presse-papiers ne donne une équation (Word Web ne
  recolle même pas sa propre équation : son presse-papiers ne contient que du
  HTML MathJax avec le MathML en attribut).
- **Word Mac 16.115** : **du MathML en texte brut collé devient une vraie
  équation OMML**, inline dans un paragraphe qui contient du texte
  (`m:oMath` dans le `w:p`), en display dans un paragraphe vide.
- **Couverture** : les 753 LaTeX distincts de `fixtures.json` → MathML (KaTeX
  du projet) → collage AppleScript → .docx inspecté : **753/753 équations**,
  élément OMML attendu présent pour 100 % des constructions (exposants 184,
  indices 161, fractions 129, n-aires 48, matrices 38, limites 25, accents 24,
  flèches 19, `\left` 9, racines 7, binomiaux 3), contrôle visuel PDF correct.
  Réglages nécessaires : KaTeX `displayMode: true` puis retrait de
  `display="block"` (sinon `\lim` devient un indice, 2/25 ; avec, bornes
  ∑/∏ `undOvr` et ∫ `subSup` comme `LatexToOmml`) ; retirer
  `separator="true"` et marquer `[` `]` non extensibles `fence="false"`
  (sinon intervalles cassés, `]-2;3[` → `-23`) ; `\mathbin{/\!/}` → `<mo>//</mo>`
  (Word perdait un « / »).

## Décision

### Hôte : méthode de saisie macOS (Input Method Kit)

Nouvel hôte `adapter-macos/` (Swift), installé comme source de saisie dans
`~/Library/Input Methods`.

- **Frappe** : toutes les touches passent à l'application ; l'hôte garde en
  mémoire la fin du texte tapé (il ne relit pas le document).
- **Déclencheur** : raccourci (Ctrl+Espace ou variante si macOS le réserve) →
  verbe `TRIGGER` du moteur sur ce tampon → zone + candidats.
- **Popup** : panneau flottant non activant au caret (position donnée par IMK),
  rendu KaTeX en WKWebView avec les assets de `rust/mc-popup/web`. Flèches,
  Entrée, Échap.
- **Commit** : effacer la sténo (retours arrière, l'hôte connaît la longueur)
  puis insérer selon l'application cible :
  - Word (`com.microsoft.Word`) : MathML en texte brut dans le presse-papiers,
    Cmd+V simulé, presse-papiers d'origine restauré ;
  - autres apps : LaTeX en texte (règles par app plus tard).

### Moteur et conversion

- **Moteur** : `rust/mc-engine` inchangé, exposé par une nouvelle crate
  `rust/mc-ffi` (staticlib, C ABI sur `service::handle_line`, arm64 + x86_64).
  Même protocole ligne que `analyze`, `mc-wasm`. Pas de nouveau verbe.
- **LaTeX → MathML** : KaTeX (déjà embarqué) + retouches sur l'**arbre DOM**
  du MathML (pas de regex, règle MC0001), selon les réglages du spike. Pas de
  port de `LatexToOmml` : Word fait lui-même MathML → OMML.

### Office.js

Reste la voie pour **Word Web et iPad** (seul chemin vers une équation là-bas,
cf. spike), chantier séparé. Word Mac passe par la méthode de saisie.

### Périmètre v1

**Élargi le 2026-12-11** : la détection NER pendant la frappe entre en v1
(« ok », après le plan : popup « suggestion » sans ligne surlignée, Tab valide
le 1er candidat, Entrée reste un saut de ligne, Échap = pause jusqu'au prochain
Ctrl+Espace ; `mc-ner` en processus séparé, modèle `models/latest` embarqué
dans l'app, pause de frappe 0,25 s comme LibreOffice).

Hors v1 : réédition d'une équation, chaînes
multilignes et systèmes `{` (absents du corpus de couverture), règles
d'insertion pour Pages / autres apps.

## Tradeoff & alternatives écartées

- **App d'arrière-plan avec capture globale du clavier (CGEventTap) +
  accessibilité** : exige « Surveillance de l'entrée » (profil d'enregistreur
  de frappe, mauvais signal pour un public lycéen et des établissements) ;
  position du caret et lecture du texte par l'accessibilité aléatoires selon
  l'app, Word Mac en tête. IMK est l'API officielle pour proposer des
  candidats au caret dans toutes les apps.
- **Add-in Office.js pour Word Mac** : pas de popup au caret, pas
  d'événement de frappe, Word seulement. Gardé pour Word Web / iPad.
- **Collage d'OMML (HTML msEquation, RTF `\mmath`, Flat OPC)** : inutile, le
  MathML suffit et KaTeX le produit déjà ; évite de porter les 832 lignes de
  `LatexToOmml` en Rust.
- **Trade-off accepté** : MathCursor doit être la source de saisie active ; ce
  qui a été tapé avant son activation n'est pas vu. Le Cmd+V simulé demande
  l'autorisation Accessibilité.

## Conséquences

- **Code touché** : nouveaux `rust/mc-ffi/`, `adapter-macos/`,
  `tools/word-mac-coverage/` (porte de couverture issue de
  `spikes/mac-equation-paste/coverage/`). Moteur, sérialisation C#, adapters
  existants inchangés.
- **Tests** : `cargo test` + porte `conformance` (inchangée) ; test du module
  LaTeX → MathML contre le MathML validé par le spike (753 formules) ; porte de
  couverture Word lancée à la main (nécessite Word Mac), attendu 753/753.
- **Règles MC** : MC0001 respectée par construction (retouches MathML sur DOM).
- **Distribution** : signature Developer ID + notarisation Apple (compte Apple
  Developer requis).
- **CLAUDE.md** : la ligne « Phase 2 : portage Office.js pour Word Web / Mac /
  iPad » devient Office.js pour Web / iPad, méthode de saisie pour Mac.

## Validation post-fix

Taper une sténo dans Word Mac avec MathCursor actif, Ctrl+Espace, choisir un
candidat : la sténo disparaît, une équation éditable apparaît inline, le
presse-papiers d'origine est restauré. Porte de couverture Word : 753/753.

## Plan en cours — état d'avancement

- [x] Spike collage Word Mac / Word Web + couverture corpus (2026-12-11)
- [x] S1 : IMK minimal (`spikes/mac-ime/`) — frappes transmises (AZERTY
      respecté), position du caret fournie dans Word. **Ctrl+Espace n'arrive
      jamais à la méthode de saisie dans Word** (raccourcis Ctrl traités avant) :
      raccourci global `RegisterEventHotKey`, reçu partout sans autorisation.
- [x] S2 : Cmd+V simulé depuis l'IMK (autorisation Accessibilité) → équation
      dans Word ; presse-papiers d'origine restauré.
- [ ] S3 : comportement quand le caret est déjà dans une équation Word
- [x] `rust/mc-ffi` (C ABI `mc_handle_line` / `mc_free_string`, 3 tests ;
      conformance 675/675 sur macOS). Universal arm64 + x86_64 : à faire au packaging.
- [x] `adapter-macos/` : IMK + déclencheur `TRIGGER`. **Le texte avant le caret
      est lu dans l'application** (`attributedSubstring` / `selectedRange` de
      l'IMK, fonctionne dans Word) plutôt que reconstitué depuis les frappes :
      touches mortes (`^`), correction automatique, déplacements à la souris
      gérés ; tampon de frappe gardé en repli. Lecture sûre insérée directement.
- [x] Popup KaTeX au caret : page partagée `rust/mc-popup/web/index.html`
      telle quelle (shim `ipc` + `mcCommit`), flèches / Entrée / Tab / Échap.
- [x] Module LaTeX → MathML `web/mc_mathml.js` (KaTeX + retouches sur l'arbre,
      analyse **XML** : le parseur HTML mettait le contenu des `mi`/`mo` en
      XHTML). Porte `tools/mathml-gate.sh` : 753/753 identiques au MathML
      validé dans Word (`tests/mathml-reference.json`).
- [x] Insertion par application (Word : MathML collé ; ailleurs : LaTeX en texte).
- [x] Popup au design de la popup Word (`web/mac-word.css` injectée par l'hôte ;
      libellé « + N autres » par gabarit dans la page partagée)
- [x] Signature de dev stable (certificat local « MathCursor Dev ») : l'autorisation
      Accessibilité survit aux reconstructions
- [x] Parité Windows après conversion (AppleScript Word, autorisation
      « contrôler Microsoft Word ») : caret en fin d'OMath + → (sortie de la
      zone math), équation seule sur sa ligne calée à gauche
- [x] Popup : opacité 0,5 / 0,9 en navigation (fondu 150 ms), ↑/↓ en
      raccourcis système pendant la popup (Word ne les passe pas à l'IME)
- [x] Autodétection à la frappe : `src/Ner.swift` (mc-ner, protocole `DETECT`)
      + verbe `AUTO` ; modèle extrait du VSIX darwin-arm64 publié (2026-06-29)
      Validé dans Word : lecture sûre et popup.
- [ ] `tools/word-mac-coverage/` (porte Word à la main, depuis le spike)
- [ ] Nom de la source de saisie dans Réglages (vide malgré `InfoPlist.strings`)
- [ ] Installation : .pkg + assistant de premier lancement (ajout de la source,
      Accessibilité). Constaté en dev : Réglages garde la liste en cache, une
      reconnexion de session a été nécessaire après plusieurs réinstallations ;
      macOS refuse `TISEnableInputSource` pour une méthode tierce.
- [ ] MathCursor comme source unique (sans « Français ») : AZERTY conservé ?
- [ ] Signature + notarisation
