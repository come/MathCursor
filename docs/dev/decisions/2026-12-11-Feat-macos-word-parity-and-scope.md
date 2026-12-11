# Feat — Hôte macOS : limité à Word et Pages, puis portage des parades Word de Windows

**Date :** 2026-12-11
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :** [2026-12-11-Feat-macos-input-method-host](2026-12-11-Feat-macos-input-method-host.md) ;
[2026-10-14-Feat-chain-same-line-merge](2026-10-14-Feat-chain-same-line-merge.md) ;
[2026-06-11-Feat-hash-source-map-no-cc](2026-06-11-Feat-hash-source-map-no-cc.md) ;
[2026-05-11-Fix-commit-grouped-in-single-undo-record](2026-05-11-Fix-commit-grouped-in-single-undo-record.md) ;
[2026-06-10-Feat-multiline-chain-eqarr-architecture](2026-06-10-Feat-multiline-chain-eqarr-architecture.md).

## Citation acté

> « tu peux tenter spike pages en speed et apres on fait tout » — utilisateur, 2026-12-11

En réponse au plan ordonné ci-dessous (après « il va falloir importer tout le
travail qu'on avait fait pour word windows pour eviter les merdouilles word »,
« pourrait t'on conscrire le clavier a word ? », « dans Pages on ferait une
insertion simple de latex ? »). Précision utilisateur sur « coller des
équations » : « je converti, je continue ma formule, je converti, il ne doit
y'avoir qu'une equation a la fin ».

## Contexte

La méthode de saisie convertit dans Word Mac (collage de MathML). Les pièges que
l'add-in Windows a appris à éviter (fusion, chaînes, listes, Ctrl+Z, corrections
automatiques…) ne sont pas encore traités. Hors de Word, MathCursor capte
Ctrl+Espace et ↑/↓ alors qu'il n'y fait rien d'utile (insertion du LaTeX en texte).

## Décision

### 1. Portée : Word et Pages seulement

Hors de Word et Pages, MathCursor est transparent : pas d'autodétection, pas de
popup, Ctrl+Espace et les flèches rendus aux autres applications (raccourcis
système activés seulement quand Word ou Pages est au premier plan). La frappe
reste celle de la disposition (AZERTY). MathCursor peut donc être la seule
source de saisie.

### 2. Pages : fenêtre Insertion > Équation

Spike du 2026-12-11 (Pages 16) : le MathML collé reste du texte brut ; la fenêtre
d'équation (Option+Cmd+E) accepte le LaTeX collé et insère une vraie équation
(validé à la main). Commit Pages = effacer la zone, Option+Cmd+E, coller le
LaTeX, valider. Le dictionnaire AppleScript de Pages n'expose pas les équations :
pas de réglages après coup.

### 3. Ordre de portage des parades Word (modèle : add-in LibreOffice, même moteur Rust)

1. Portée Word/Pages (ci-dessus).
2. Spike Word : forme d'une équation existante dans le texte vu par l'IME ;
   nombre de Cmd+Z pour défaire une conversion.
3. **Fusion sur la même ligne** : la source de chaque conversion est gardée dans
   les variables du document (`variables` du dictionnaire AppleScript Word),
   clé = empreinte du texte de l'équation (comme K1 du source-map Windows) ;
   conversion suivante collée à une de nos équations → lecture de « source +
   suite », l'ancienne équation est remplacée.
4. Listes (équation en ligne dans une puce, sortie de zone), Ctrl+Z en un temps
   (Cmd+Z juste après une conversion : MathCursor fait défaire le bon nombre
   d'étapes par Word et replace le caret), normalisation des corrections
   automatiques (portage d'`AutocorrectNormalizer`).
5. Chaînes d'égalités et systèmes `{` (`COMPOSE` / `COMPOSE_SYSTEM`, bloc du
   dessus remplacé par le bloc recomposé).
6. Réédition d'une équation : Ctrl+Espace juste après elle (l'IME ne reçoit pas
   les déplacements du caret, pas d'équivalent à `WindowSelectionChange`).

Hors périmètre Mac pour l'instant : tableaux de signes/variations, encadrés,
courbes, lecture des indices/exposants mis en forme par Word.

## Tradeoff & alternatives écartées

- **Changer de source de saisie automatiquement en entrant/sortant de Word** :
  fragile (risque de rester sur la mauvaise source) ; la transparence hors
  Word donne le même résultat.
- **Pages : LaTeX inséré en texte** : du code, pas une équation lisible, inutile
  pour des notes de cours.
- **Source des équations hors du document** (fichier local) : ne suit pas le
  document copié sur un autre Mac ; les variables du document le suivent.

## Conséquences

- Nouvelle autorisation à prévoir dans l'assistant d'installation : « contrôler
  Microsoft Word » (Apple Events), en plus d'Accessibilité.
- Le comportement Pages dépend de la fenêtre d'équation (raccourci, touche de
  validation) : à revalider à chaque version majeure de Pages.

## Plan en cours — état d'avancement

- [x] Spike Pages (MathML collé : texte brut ; fenêtre d'équation : OK)
- [x] Portée Word/Pages + commit Pages (fenêtre d'équation, délais fixes ≈ 1 s ;
      pilotage par accessibilité en échec, cf. `spikes/mac-pages-equation/`)
- [x] Spike Word : l'IME ne voit que le texte APRÈS la dernière équation du
      paragraphe → Word interrogé en AppleScript (`WordBridge`) ; MathML `aligned`
      collé → `eqArr` (chaînes), `\left\{ … \right.` → `d` + `eqArr` (systèmes)
- [x] Fusion sur la même ligne (source JSON dans les variables du document),
      proposée aussi par l'autodétection (blocs détectés avant le NER, comme `_block`)
- [x] Listes (équation forcée en ligne + → répétés), Ctrl+Z en un temps (Cmd+Z pris
      juste après une conversion, sinon annulation native), normalisation
      `AutocorrectNormalizer`, options Word coupées (fractions ½, autocorrection math
      hors équations), garde d'effacement
- [x] Chaînes (au-dessus : bloc recomposé par le verbe hôte `ALIGN` à partir du LaTeX
      choisi par ligne, comme `ChainComposer`), flux M4 (marqueur pré-posé, Entrée sur
      marqueur seul = sortie), systèmes `{`
- [x] Réédition par Ctrl+Espace juste après une équation (revenir à la saisie,
      encadrer, autres lectures)
- [x] Insertion Word par collage AppleScript (`paste object`), plus de retours
      arrière + Cmd+V simulés : Word fait passer chaque frappe par la méthode de
      saisie, et un appel AppleScript à Word pendant ce temps bloque les deux (60 s,
      puis presse-papiers rendu avant le collage → ancien contenu collé). Règle : jamais
      d'appel à Word pendant `handle`, appels bornés à 2 s. Validé par l'utilisateur
      (« ok ca marche bien maintenant »)
- [ ] Validation utilisateur des chaînes, systèmes, listes, Ctrl+Z, réédition
