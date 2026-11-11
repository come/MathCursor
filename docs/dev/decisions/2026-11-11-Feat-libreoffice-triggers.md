# Feat — LibreOffice : déclencheurs (chantier 1)

**Date :** 2026-11-11
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md) (chantier 1),
[2026-10-27-UX-ctrl-space-engine-driven-start](2026-10-27-UX-ctrl-space-engine-driven-start.md),
[2026-10-14-UX-escape-pauses-autodetect](2026-10-14-UX-escape-pauses-autodetect.md),
[2026-10-14-Feat-word-subscript-superscript-format](2026-10-14-Feat-word-subscript-superscript-format.md),
[2026-06-29-Fix-auto-detect-anchor-unclosed-bracket](2026-06-29-Fix-auto-detect-anchor-unclosed-bracket.md)

## Citation acté

> « fais toutes les etapes et on verifiera à la fin » — utilisateur, 2026-11-11

En réponse au point d'étape du chantier 0. Vaut validation des chantiers de la
feuille de route approuvée le 2026-11-10 ; la recette se fait à la fin.

## Contexte

Dans l'extension LibreOffice, Ctrl+Espace n'est lié à rien et la conversion
manuelle exige une sélection. L'auto-détection s'arrête dès qu'une formule
précède le caret dans le paragraphe : une formule occupe une position de
curseur mais aucun caractère dans le texte lu, donc les offsets ne
correspondent plus et le code renonce par sécurité (POC du 2026-11-11). Elle
tourne sur le fil UI, pour un seul document, sans pause, et ignore la mise en
forme Indice/Exposant.

## Décision

1. **Lecture du paragraphe par portions** : le texte est reconstruit depuis
   l'énumération des portions du paragraphe. Chaque objet ancré comme caractère
   devient `U+FFFC` (une position), ce qui réaligne offsets et positions de
   curseur et donne les régions de formule. La mise en forme Indice/Exposant de
   chaque portion donne un masque par caractère. Le contrôle de sécurité
   existant (le curseur retombe sur le caret) reste.
2. **Port Rust de `SpanComputer`** (`rust/mc-engine/src/span.rs`) et de
   `ScriptMarkup` (`scripts.rs`), en unités UTF-16 comme le C#. Parité : le
   fichier `spancomputer-fixtures.txt` déjà partagé par le C# et le JS est rejoué
   par le Rust, plus les cas de `SpanComputerTests.cs` et `ScriptMarkupTests.cs`.
3. **Trois verbes dans `analyze`**, charge utile JSON :
   - `TRIGGER` : zone de Ctrl+Espace autour du caret, plus longue zone lisible
     d'abord, lecture en prose écartée ;
   - `AUTO` : lecture d'une zone donnée par le NER, avec repli d'ancrage sur
     l'ouvrante non fermée ;
   - `EXTEND` : extension d'un cran vers la gauche.
4. **Ctrl+Espace lié d'office** par un `Accelerators.xcu` dans l'extension,
   sur une seule macro `trigger` : sélection non vide → conversion de la
   sélection ; popup ouverte → extension de zone ; sinon zone autour du caret.
5. **Auto-détection hors fil UI** : le fil UI ne fait que lire le paragraphe et
   afficher ; NER et moteur tournent dans un fil de travail, le dernier état
   gagne, le résultat est jeté si le paragraphe a changé entre-temps.
6. **Plusieurs documents** : un écouteur clavier par document ouvert, retiré à
   sa fermeture ; l'état de popup suit le document actif.
7. **Pause Échap** : Échap sur la popup met l'auto-détection en pause pour ce
   document jusqu'au prochain Ctrl+Espace, en mémoire de session.
8. **Test d'intégration** `adapter-libreoffice/tools/lo_integration.py` :
   extension installée dans un profil vierge, frappe simulée
   (`XToolkitRobot`), popup remplacée par un enregistreur
   (`MATHCURSOR_POPUP_LOG`). Manuel, hors gate (demande LibreOffice).
9. Les fonctions pures de l'adapter (lecture de paragraphe, marqueurs de
   chaîne) sortent de `mathcursor.py` vers un paquet `mc_lo/`, testé sans UNO.

## Tradeoff & alternatives écartées

- **Boucle de Ctrl+Espace en Python** : écartée, VSCode devrait la recopier et
  chaque essai coûterait un aller-retour ; un seul verbe Rust fait tout.
- **Offsets en points de code** : écartés ; le C#, le JS et `mc-ner` comptent
  en UTF-16, l'adapter convertit à la frontière.
- **Lier Ctrl+Espace par l'API au premier lancement** : écarté, cela écrit dans
  le profil de l'utilisateur et survit à la désinstallation. Le fichier de
  configuration part avec l'extension.
- **Fil de travail par document** : écarté, un seul fil suffit (un seul caret
  actif) et garde un seul moteur et un seul modèle en mémoire.

## Conséquences

- **Code touché** : `rust/mc-engine` (`span.rs`, `scripts.rs`, `bin/analyze.rs`),
  `adapter-libreoffice/` (`mathcursor.py`, `rust_clients.py`, nouveau `mc_lo/`,
  `oxt/Accelerators.xcu`, manifeste, `build_oxt.py`, `tools/`).
- **Tests** : unitaires Rust (span, scripts), unitaires Python de `mc_lo`
  ajoutés à `scripts/run-tests.ps1`, test d'intégration manuel.
- **Comportement** : Ctrl+Espace remplace le raccourci Writer du même nom
  (champ « exécuter la macro ») tant que l'extension est installée.

## Résultat (2026-11-11)

- POC : une formule occupe une position de curseur et zéro caractère lu ; un
  caractère hors BMP compte pour une position ; `XToolkitRobot` atteint
  l'écouteur clavier sans fenêtre (à condition de donner le focus à la fenêtre
  du document) ; Ctrl+Espace n'avait aucune liaison dans le module Writer.
- Rust : `span.rs`, `scripts.rs`, verbes `TRIGGER` / `AUTO` / `EXTEND` (et
  `"exact":true` pour relire une zone étendue). 30 tests unitaires, dont la
  fixture `spancomputer-fixtures.txt` partagée avec le C# et le JS.
- Python : `mathcursor.py` (1 240 lignes) réduit aux points d'entrée ; logique
  dans `mc_lo/`. Les ressources lourdes vivent dans `mc_lo/runtime.py`, importé
  une seule fois même si LibreOffice charge le script par document.
- Le Job d'ouverture passe le document en argument (le document « courant » du
  bureau peut encore être le précédent).
- `tests/test_mc_lo.py` : 16 tests, ajoutés à `scripts/run-tests.ps1`.
- `tools/lo_integration.py` : 11 scénarios verts (raccourci lié, sélection,
  frappe puis Tab, formule déjà présente dans le paragraphe, Entrée sans
  navigation, flèche puis Entrée, pause Échap et reprise, Ctrl+Espace sans
  sélection, exposant de Writer, chaîne, deux documents).

Limites connues : la sténo d'une première ligne de chaîne est rejouée sans ses
marqueurs Indice/Exposant ; le message « rien à convertir » passe par
l'indicateur de la barre d'état, non vérifié à l'œil.

## Validation post-fix

`scripts/run-tests.ps1` vert ; `lo_integration.py` vert ; recette manuelle dans
Writer à la fin de la feuille de route.
