# Feat — Add-on Anki : nouvel hôte (éditeur de cartes + réponses en révision)

**Date :** 2026-11-13
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-06-24-Feat-rust-unified-toolkit](2026-06-24-Feat-rust-unified-toolkit.md),
[2026-06-24-Feat-rust-engine-port](2026-06-24-Feat-rust-engine-port.md),
[2026-04-24-Feat-popup-webview-katex](2026-04-24-Feat-popup-webview-katex.md),
[2026-06-25-Feat-popup-enter-passthrough](2026-06-25-Feat-popup-enter-passthrough.md)

## Citation acté

> « j'ai installé ANKI , j'aimerai creer un adon pour anki afin de pouvoir creer des cartes en latex avec le moteur mathcursor , je veux ma popup de choix dans l'editeur de carte ET dans les réponses , et on va creer des jeux de test avec formules etc.. genre dériver f(x) = 1/x (et probablement bcp bcp plus lourd) on cree l'adon deja ? » — utilisateur, 2026-11-13

> « ou utiliser le wasm de la demo web ? » — utilisateur, 2026-11-13

Réponses aux trois questions de cadrage, puis plan approuvé en plan mode le 2026-11-13 :

> « Rust en WASM » (moteur) ; « Les deux, auto réglable » (déclencheur dans l'éditeur) ; « Aperçu rendu + comparaison souple » (réponses en révision) — utilisateur, 2026-11-13

## Contexte

L'utilisateur veut écrire des cartes Anki contenant des formules sans taper de LaTeX, avec la popup de choix MathCursor à deux endroits : l'éditeur de cartes, et le champ de réponse tapée pendant la révision. Des jeux de cartes de test (dérivées, etc.) suivront.

Constats sur l'installation (Anki 26.09.4, Python 3.13, PyQt6 6.11) :

- l'éditeur et la révision sont des webviews Chromium ;
- MathJax 3 est intégré : les formules sont stockées `\(...\)` / `\[...\]` dans les champs et éditées comme éléments `<anki-mathjax>`. Une carte produite par l'add-on s'affiche donc partout, mobile compris, sans l'add-on ;
- la réponse tapée est un simple `<input id=typeans>`, comparée par `col.compare_answer` après le filtre `reviewer_will_compare_answer`, puis rendue après `reviewer_will_render_compared_answer`.

Constats sur le dépôt : `rust/mc-engine` ne dépend que de `serde_json` et embarque ses données par `include_str!` ; le protocole de verbes (`TRIGGER`, analyse simple, cultures) vit dans le binaire `analyze.rs` et non dans la lib ; aucune cible WASM du moteur Rust n'existe.

## Décision

### Moteur : `mc-engine` compilé en WASM

- Le dispatch des verbes de `rust/mc-engine/src/bin/analyze.rs` est déplacé tel quel dans un module de lib `rust/mc-engine/src/service.rs` (`handle_line(&str) -> String`). Le binaire `analyze` ne garde que la boucle stdin/stdout. Comportement inchangé pour LibreOffice et VSCode.
- Nouvelle crate `rust/mc-wasm` (`cdylib`) : exports C `mc_alloc`, `mc_free`, `mc_handle`, sans `wasm-bindgen`. Cible `wasm32-unknown-unknown`.
- Le JS de l'add-on parle donc le même protocole ligne que les autres hôtes. Un panic du moteur devient un trap WASM : le chargeur l'attrape, répond `erreur` et ré-instancie le module.

### Éditeur de cartes

- Ctrl+Espace toujours actif : verbe `TRIGGER` sur le texte continu autour du caret (borné par les formules existantes, images et sauts de ligne). Décision `auto` : insertion directe ; décision `popup` : liste des candidats.
- Mode automatique réglable (`auto_popup`, activé par défaut depuis le retour utilisateur du 2026-11-13 « j'ai pas la popup », d'abord livré désactivé) : même verbe pendant la frappe, popup seulement si la zone se termine au caret et contient un chiffre ou un opérateur. Pas de NER dans cette version.
- La zone validée est remplacée par un élément `<anki-mathjax>`, enregistré par Anki en `\(...\)`.
- Popup dans la page : rendu et styles repris de `rust/mc-popup/web/index.html`, KaTeX vendorisé, règles de touches identiques à LibreOffice.

### Réponses en révision

- Actif seulement si le champ attendu contient une formule.
- Tout le contenu de `#typeans` est la formule : popup et aperçu rendu pendant la frappe ; à Entrée, la valeur devient `\(latex\)` du candidat sélectionné.
- Comparaison souple : les deux côtés sont normalisés (délimiteurs, espaces, entités HTML, `\dfrac`/`\frac`, `\left`/`\right`) dans `reviewer_will_compare_answer`.
- Au verso, le diff caractère par caractère est remplacé par les deux formules rendues côte à côte, avec la mention « identique » ou « à comparer ».

### Emplacement et réglages

- `adapter-anki/` : `addon/` (paquet Anki : Python + `web/`), `build_addon.py`, `tests/`.
- Réglages via la config standard d'Anki : `culture`, `physchem` (mode physique-chimie), `units`, `auto_popup`, `tab_validate`, `show_latex`. Aucune télémétrie dans l'add-on.
- Fenêtre de réglages à cases à cocher (`settings.py`), ouverte par un bouton « MathCursor » dans la barre de l’éditeur, le menu Outils et « Configuration » des extensions ; appliquée tout de suite aux écrans ouverts (retour utilisateur du 2026-11-13 : « on peut pas faire un bouton de configuration plus simple a aller chercher ? »).
- Révision, parcours revu (retour utilisateur du 2026-11-13 : « est ce qu'on pourrait n'avoir que la popup en dessous de l'input, et quand on valide la popup, la preview se maj ») : la popup s'ouvre juste sous le champ, sans aperçu pendant la frappe ; Entrée, Tab ou un clic valide la lecture, qui s'affiche alors en aperçu ; Entrée ensuite montre le verso. Reprendre la frappe efface l'aperçu.
- Son de validation optionnel (`play_sounds`, coupé par défaut) : le même `validate.wav` que l'add-in Word, copié au build (ADR 2026-07-05-Feat-optional-popup-sounds).
- Ctrl+Z juste après une conversion rend le texte tapé : annulation gérée par l'add-on (retour utilisateur du 2026-11-13), celle du navigateur n'étant pas fiable une fois la formule retouchée par Anki.

### Ajustements trouvés à l'essai dans Anki 26.09.4

- **Moteur dans un Web Worker.** La page de l'éditeur est servie avec
  `script-src http://127.0.0.1:<port>/_anki/ …/_addons/` : compiler du WASM dans
  la page est refusé, les scripts en ligne aussi. Un worker suit la politique de
  son propre script, et les fichiers d'add-on sont servis sans politique. Le
  moteur tourne donc dans un worker (aussi en révision, par uniformité) ; les
  appels sont asynchrones, les réponses dépassées par une frappe sont ignorées.
  Les réglages passent dans l'URL du script d'écran.
- **`engine::try_analyze` / `lexer::try_lex_all`.** En natif, `span::trigger`
  essaie plusieurs zones et rattrape (`catch_unwind`) le panic du lexer sur un
  caractère inattendu. En WASM un panic est un trap : une lettre accentuée dans
  la phrase (« Dériver f(x)=1/x ») faisait échouer toute la lecture. Le lexer
  renvoie maintenant un `Result` ; `lex_all` et `analyze` gardent leur panic
  (contrat inchangé, conformance inchangée), `try_analyze` renvoie `None`.
  `span.rs`, `plot.rs` et `service.rs` l'utilisent, `catch_unwind` restant le
  filet des autres panics en natif.
- **Cache.** Anki sert les fichiers d'add-on non JS/CSS avec `max-age=3600` : le
  worker recharge le `.wasm` avec `cache: "no-cache"`.
- **Comparaison.** Le filtre `reviewer_will_compare_answer` n'est pas utilisé :
  `reviewer_will_render_compared_answer` reçoit les valeurs d'origine et suffit à
  produire le rendu côte à côte et le verdict.
- **Insertion.** `execCommand("insertHTML")` d'un `<anki-mathjax>` : Anki
  l'enveloppe et enregistre le champ en `\(…\)`. Le caret est reposé après la
  formule, et après Ctrl+Z la sélection est repliée en fin de texte restauré.

## Tradeoff & alternatives écartées

- **WASM Blazor de la démo web** : 48 Mo publiés, runtime .NET à démarrer dans chaque webview Anki, point d'entrée lié à `DotNet.invokeMethodAsync`. Trop lourd pour une fenêtre d'édition ouverte et fermée en permanence.
- **Binaire natif `analyze.exe` piloté par le Python de l'add-on** (modèle LibreOffice) : garde la possibilité du NER, mais impose un `.exe` signé par plateforme dans un add-on Anki et un aller-retour JS, Python, processus à chaque frappe.
- **Comparaison stricte d'Anki** : affiche du LaTeX brut barré, illisible pour un élève.
- **Équivalence mathématique des réponses** : demanderait un calcul formel, hors de portée de cette version. Deux écritures différentes d'un même résultat restent « à comparer », l'élève se note lui-même.
- **Coût assumé du WASM** : pas de détection NER (modèle ONNX de 45 Mo non embarquable), d'où le déclencheur explicite et le filtre simple du mode automatique.

## Conséquences

- **Code touché** : `rust/mc-engine/src/service.rs` (nouveau), `rust/mc-engine/src/bin/analyze.rs` (réduit à la boucle), `rust/mc-engine/src/lib.rs` (`pub mod service`), `rust/mc-wasm/` (nouveau), `rust/Cargo.toml` (membre), `adapter-anki/` (nouveau), section Structure de `CLAUDE.md`.
- **Tests** : `conformance` (fixtures.json) et `adapter-libreoffice/tests/test_mc_lo.py` doivent rester verts après le déplacement ; nouveau `adapter-anki/tests/wasm_conformance.mjs` (fixtures.json rejouées à travers le `.wasm`) ; tests unitaires Python de la normalisation.
- **API publique** : protocole `analyze` inchangé.
- **Outillage** : cible Rust `wasm32-unknown-unknown` à installer une fois.

## Validation post-fix

Dans Anki : éditeur (taper `1/x+1`, Ctrl+Espace, choisir, champ enregistré en `\(...\)`, Ctrl+Z, phrase en français sans déclenchement en mode automatique) ; révision (carte « dériver f(x) = 1/x » à réponse tapée, `-1/x^2`, aperçu, Entrée, deux formules côte à côte, « identique » ; une carte de vocabulaire à réponse tapée reste inchangée).

## Hors périmètre

Jeux de cartes de test (étape suivante), NER, popup sur mobile, publication sur AnkiWeb, verbes `COMPOSE` / `PLOT`, nouvel éditeur Svelte (`NewEditor`) s'il diverge de l'éditeur par défaut lors de l'essai minimal.
