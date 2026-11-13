# MathCursor pour Anki

Add-on Anki : la popup de choix MathCursor dans l'éditeur de cartes et dans le
champ de réponse tapée en révision. Décision et périmètre :
[ADR 2026-11-13-Feat-anki-addon-host](../docs/dev/decisions/2026-11-13-Feat-anki-addon-host.md).

## Ce que ça fait

- **Éditeur de cartes** : `Ctrl+Espace` convertit la zone math autour du curseur.
  Une lecture sûre s'insère directement, sinon la popup propose les lectures
  (flèches, Entrée ou Tab pour valider, Échap pour fermer). Avec le réglage
  `auto_popup` (activé par défaut), la popup s'ouvre aussi pendant la frappe.
- **Révision** : sur une carte à réponse tapée dont la réponse attendue contient
  une formule, la popup s'ouvre sous le champ pendant la frappe ; Entrée (ou Tab)
  valide une lecture, qui s'affiche en aperçu ; Entrée ensuite montre le verso. Au verso, la réponse et la réponse attendue sont rendues côte à
  côte, avec « identique » ou « à comparer ».
- **Réglages** : bouton « MathCursor » dans la barre de l'éditeur de cartes, ou
  menu Outils > MathCursor… (cases à cocher : physique-chimie, unités, popup
  automatique, Tab, LaTeX). Pris en compte tout de suite dans les fenêtres ouvertes.
- Les formules sont enregistrées en `\( … \)` (MathJax natif d'Anki) : les cartes
  s'affichent partout, mobile compris, sans l'add-on.

La comparaison porte sur le LaTeX normalisé, pas sur le sens mathématique : deux
écritures différentes d'un même résultat restent « à comparer ».

## Architecture

```
addon/
├── __init__.py        hooks Anki : injection des scripts, rendu de la comparaison
├── compare.py         comparaison souple (pur Python)
├── settings.py        fenêtre de réglages (cases à cocher)
├── config.json/.md    réglages (culture, physchem, units, auto_popup, tab_validate, show_latex)
└── web/
    ├── mc_engine.js   client + Web Worker du moteur WASM
    ├── mc_engine.wasm moteur Rust (crate rust/mc-wasm), produit par le build
    ├── mc_popup.js/.css  popup dans la page (rendu KaTeX)
    ├── mc_editor.js   éditeur de cartes
    ├── mc_reviewer.js champ de réponse en révision
    └── katex/         copié de rust/mc-popup/web/katex par le build
```

Le moteur est `rust/mc-engine` compilé en WASM. Il parle le même protocole ligne
que le binaire `analyze` des autres hôtes (`mc_engine::service`).

Contraintes d'Anki à connaître :

- La page de l'éditeur a une politique `script-src` stricte : pas de WASM compilé
  dans la page, pas de script en ligne. Le moteur tourne donc dans un **Web
  Worker** (les fichiers d'add-on sont servis sans politique), et les réglages
  passent dans l'URL du script (`mc_editor.js?culture=fr&…`).
- Anki sert les fichiers d'add-on non JS/CSS avec un cache d'une heure : le worker
  recharge le `.wasm` avec `cache: "no-cache"`.
- En WASM un panic du moteur ne se rattrape pas. Le cas courant (caractère que le
  moteur ne lit pas, par exemple une lettre accentuée dans la phrase autour de la
  formule) passe par `engine::try_analyze`, sans panic.

## Build et installation de développement

```
rustup target add wasm32-unknown-unknown          # une fois
python adapter-anki/build_addon.py                # → MathCursor.ankiaddon
python adapter-anki/build_addon.py --dev-link     # relie addon/ au dossier addons21
```

Anki doit être redémarré pour recharger le Python de l'add-on. Les fichiers de
`web/` sont relus à chaque ouverture de l'éditeur ou de la révision.

Pour inspecter les webviews : lancer Anki avec la variable d'environnement
`QTWEBENGINE_REMOTE_DEBUGGING=127.0.0.1:8087`, puis ouvrir `http://127.0.0.1:8087`
dans un navigateur Chromium.

## Paquets de cartes

Les cartes sont écrites en saisie MathCursor dans `decks/sources/*.deck.txt`
(`Dérivée de $ln(x)$ => 1/x`) et converties par le moteur : le verso est exactement
ce que l'élève obtient en tapant la même saisie.

```
pip install genanki                                  # une fois
python adapter-anki/decks/build_decks.py --check --table   # relire saisie → LaTeX
python adapter-anki/decks/build_decks.py             # → decks/out/*.apkg
```

Le build échoue sur une formule que le moteur ne lit pas, ou qui a plusieurs
lectures sans choix `#k`. Un `.apkg` s'importe par double-clic ; un ré-import met
les cartes à jour.

## Diffusion (alpha)

```
python adapter-anki/build_addon.py          # → adapter-anki/MathCursor.ankiaddon
tools/cloudflare/deploy.sh ankiaddon        # → R2 mathcursor-releases/MathCursor.ankiaddon
tools/cloudflare/deploy.sh site             # après mise à jour de LATEST_ANKIADDON_VERSION
```

Servi par `https://mathcursor.com/download/latest.ankiaddon`, page `install.html#anki`.
Pas de signature (aucun exécutable). Cf. ADR 2026-11-13-Release-anki-addon-alpha-site.

## Tests

```
node adapter-anki/tests/wasm_conformance.mjs      # fixtures.json à travers le .wasm
python adapter-anki/tests/test_compare.py         # comparaison souple
```

## Limites connues

- Pas de détection automatique par le modèle NER : le mode automatique se fie à un
  filtre simple (la zone doit contenir un chiffre ou un opérateur).
- Le nouvel éditeur expérimental d'Anki (Maj au clic) charge l'add-on par un chemin
  de secours qui n'a pas encore été essayé.
- La popup du champ de réponse n'existe que sur ordinateur (les add-ons ne
  tournent pas sur mobile).
