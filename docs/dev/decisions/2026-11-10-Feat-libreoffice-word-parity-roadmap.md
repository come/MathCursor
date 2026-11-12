# Feat — Feuille de route : parité LibreOffice ↔ Word (Windows)

**Date :** 2026-11-10
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-06-16-Feat-libreoffice-uno-python-extension](2026-06-16-Feat-libreoffice-uno-python-extension.md),
[2026-06-24-Feat-libreoffice-popup-webview-shell-rust](2026-06-24-Feat-libreoffice-popup-webview-shell-rust.md),
[2026-06-25-Feat-libreoffice-rust-core](2026-06-25-Feat-libreoffice-rust-core.md),
[2026-06-25-Feat-chaining-port-libreoffice-vscode](2026-06-25-Feat-chaining-port-libreoffice-vscode.md),
[2026-06-26-Feat-systems-matrix-model-libreoffice-vscode](2026-06-26-Feat-systems-matrix-model-libreoffice-vscode.md),
[2026-06-29-Feat-alpha-distribution-vsix-oxt](2026-06-29-Feat-alpha-distribution-vsix-oxt.md),
[2026-10-31-Feat-insert-curves](2026-10-31-Feat-insert-curves.md)

## Citation acté

> « peux tu faire un plan pour essayer de rendre iso la version open office avec celle de Word ? ca va etre vaste comme theme ! » — utilisateur, 2026-11-10

Cadrage (réponses de l'utilisateur, 2026-11-10) : plateformes = « Windows seulement » ;
périmètre = « Tout, coeur d'abord ». Plan approuvé en mode plan le 2026-11-10.

## Contexte

L'add-in Word est en 0.15.0. L'extension LibreOffice est une alpha 0.1.0 figée
depuis fin juin 2026 : conversion sur sélection, popup KaTeX, chaînes et
systèmes. Elle n'a ni réglages, ni ré-édition, ni source stockée, ni mise à
jour, ni signalement, ni outils (Courbe, tableaux, encadrés).

Constats de l'état des lieux du 2026-11-10 :

- Le `.oxt` publié embarque un `analyze.exe` du 26/06 : 4 mois de retard sur le
  moteur (fixtures 456 → 637).
- La sortie StarMath (`rust/mc-engine/src/starmath.rs`) n'est gardée par aucun
  test (la conformance ne compare que le LaTeX). Défauts avérés : `·sci` écrit
  tel quel (`3*10-5`), `partial` n-aire, atomes chimie et groupes
  indice/exposant recopiés en LaTeX brut, `exp`, `:`, `mapsto`, exposant d'unité.
- L'auto-détection est inactive dans le `.oxt` distribué (modèle NER absent),
  et l'inférence tourne sur le fil UI, pour un seul document à la fois.
- Aucun raccourci enregistré (Ctrl+Espace à lier à la main), `_CULTURE="fr"`
  codé en dur, chemins de dev `D:\Software\...` codés en dur.
- Aucun test automatisé côté LibreOffice.

## Décision

Amener LibreOffice Writer au niveau fonctionnel de Word, **sur Windows
uniquement**, en couvrant **toute la surface Word, cœur d'abord**. Cet ADR est
le chapeau : chaque chantier reçoit son propre ADR au moment de l'attaquer.

### Principes d'architecture

1. **Logique pure en Rust** (`rust/`), exposée par commandes stdio du binaire
   `analyze`, pour que VSCode en profite. Chaque port est verrouillé par une
   fixture de parité partagée avec le C#.
2. **Python = colle UNO seulement** ; `adapter-libreoffice/mathcursor.py`
   (1325 lignes) est à découper en modules.
3. **Interface riche = pages web dans la coquille `rust/mc-popup`** (mode
   `--active`) : Paramètres, Signaler une erreur, panneau Courbe, popup d'édition.
4. **POC avant prod** pour chaque API UNO nouvelle, comme la règle Word.
5. **Un ADR par chantier.**
6. **Réglages et compteur partagés avec Word** sur la même machine
   (`%APPDATA%\MathCursor\settings.json`, `usage.json`, `user.id`).

### Chantiers

| # | Chantier | Contenu |
|---|---|---|
| 0 | Socle | Gate StarMath (invariants + instantanés sur les 637 fixtures, bloquant), corrections de `starmath.rs`, double alignement des chaînes, retrait des chemins codés en dur et du code mort, `.oxt` reconstruit avec le modèle NER |
| 1 | Déclencheurs | Ctrl+Espace lié d'office et sans sélection (port Rust de `SpanComputer`, commande `SPAN`), extension de zone, auto-détection hors fil UI et multi-documents, pause Échap, marqueurs indice/exposant |
| 2 | Popup | Badges, aperçu de fusion de bloc, pied (source, rappel, signalement), Tab optionnel, flux M4 des chaînes, FR/EN |
| 3 | Source et édition | Source stockée dans `Title`/`Description` de l'objet formule, mode édition sur sélection, retour à la saisie, encadrer, état de chaîne relu depuis l'objet |
| 4 | Barre et réglages | Barre d'outils reprenant le ruban, fenêtre Paramètres, culture, physique-chimie et unités par document, police et style math |
| 5 | Services | Signalement, compteur d'usage, mise à jour, logs, i18n, tutoriel `.odt` ; `docs/privacy.html` à jour |
| 6 | Encadrés et colonnes | Styles de paragraphe et tableau 1×N en UNO |
| 7 | Tableaux de signe / variation | Port Rust de `StudyTableTemplate`, colle UNO, popup de choix |
| 8 | Courbe | Port Rust de `Plot`, rendu SVG, panneau dans la coquille |
| 9 | Livraison | `.oxt` versionné et signé Certum, intégration aux skills de build et de déploiement |

Ordre : 0 → 1 → 2 → 3 forment le cœur (jalon « bêta LibreOffice »). 4 et 5
peuvent se chevaucher ; 6, 7, 8 sont indépendants entre eux. 9 se fait une
première fois à la fin du chantier 0, puis à chaque jalon.

Rien à faire côté LibreOffice : suppression atomique d'une formule (objet ancré
comme caractère), neutralisation de l'autocorrection math.

Hors feuille de route : Mac/Linux, Calc/Impress, dépôt officiel d'extensions
LibreOffice, parité VSCode.

## Tradeoff & alternatives écartées

- **Spike Mac/Linux tôt** : écarté par l'utilisateur, Mac/Linux feront l'objet
  d'un plan séparé. Risque assumé : les limites de la popup sous Wayland et
  macOS seront découvertes plus tard.
- **Cœur seulement** et **tout sauf Courbe** : écartés, l'objectif est l'iso complet.
- **Dialogues UNO/XDL** : écartés au profit des pages de la coquille, déjà
  retenue pour la popup (ADR 2026-06-24) : un seul rendu, une seule pile.
- **Logique pure en Python** : écartée, elle dupliquerait le C# sans gate et
  sans profiter à VSCode.
- **Table hash → source comme Word** : écartée au profit des propriétés de
  l'objet formule, qui voyagent avec lui au copier-coller. Sous réserve du POC
  de persistance (.odt et .docx) du chantier 3.

## Conséquences

- **Code touché** : `adapter-libreoffice/` (tout), `rust/mc-engine`
  (`starmath.rs`, `chain.rs`, binaire `analyze`, nouveaux modules span, tables,
  tracé), `rust/mc-popup` (pages et protocole), `scripts/run-tests.ps1`,
  `.github/workflows/rust-ci.yml`, `docs/` (privacy, install, releases).
  L'adapter Word n'est pas modifié ; ses classes pures servent de référence.
- **Tests** : nouveaux gates StarMath et parités C#↔Rust (span, tables, tracé) ;
  test d'intégration UNO à créer à partir de `_spike_shell/lo_driver.py`.
- **Comm publique** : le compteur d'usage côté LibreOffice impose de mettre à
  jour `docs/privacy.html` (chantier 5).

## Validation post-fix

Par chantier : `scripts/run-tests.ps1` vert, test d'intégration UNO, recette
manuelle dans Writer en miroir du tutoriel en 14 sections, comparée à Word.

## Plan en cours — état d'avancement

- [x] 0. Socle (2026-11-11)
- [x] 1. Déclencheurs (2026-11-11, ADR 2026-11-11-Feat-libreoffice-triggers ; recette à l'œil à faire)
- [x] 2. Popup (2026-11-11, ADR 2026-11-11-Feat-libreoffice-popup)
- [x] 3. Source et édition (2026-11-11, ADR 2026-11-11-Feat-libreoffice-source-edit)
- [x] 4. Barre et réglages (2026-11-12, ADR 2026-11-11-Feat-libreoffice-toolbar-settings)
- [x] 5. Services (2026-11-12, ADR 2026-11-12-Feat-libreoffice-services ; rien de déployé)
- [x] 6. Encadrés et colonnes (2026-11-12, ADR 2026-11-12-Feat-libreoffice-callouts-columns)
- [x] 7. Tableaux de signe / variation (2026-11-12, ADR 2026-11-12-Feat-libreoffice-study-tables ; écarts listés)
- [x] 8. Courbe (2026-11-12, ADR 2026-11-12-Feat-libreoffice-curves)
- [x] 9. Livraison (2026-11-12, ADR 2026-11-12-Feat-libreoffice-delivery ; préparée, rien de publié)

Reste après les dix chantiers (2026-11-12) : recette manuelle dans Writer, puis
publication (build signé, envoi R2, déploiement du site) sur décision de
l'utilisateur. Écarts assumés avec Word : listés dans chaque ADR de chantier.
