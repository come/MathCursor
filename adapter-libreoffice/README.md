# MathCursor : extension LibreOffice Writer

Convertit une sténo math (`1/2`, `x2+1/2`, `lim x 0 g(x)`, `sum k 1 n k2`…) en
**formule LibreOffice Math** native, dans Writer, avec les mêmes outils que
l'add-in Word : popup de lectures, chaînes et systèmes, encadrés, colonnes,
tableaux de signe et de variation, courbes. Windows uniquement pour l'instant.

Feuille de route et décisions :
[parité avec Word](../docs/dev/decisions/2026-11-10-Feat-libreoffice-word-parity-roadmap.md)
(un ADR par chantier, datés 2026-11-10 à 2026-11-12).

## Architecture

| Pièce | Rôle |
|---|---|
| `mathcursor.py` | points d'entrée des macros (délègue à `mc_lo`) |
| `mc_lo/app.py` | contrôleur : une session par document, déclencheurs, popup, menus, validation |
| `mc_lo/writer.py`, `caret.py` | UNO : paragraphe au caret, insertion de la formule, source rangée dans l'objet, position écran |
| `mc_lo/layout.py`, `study_uno.py`, `curves.py` | UNO : encadrés et colonnes, tableaux de signe / variation, image de courbe |
| `mc_lo/detect.py`, `paragraph.py`, `relations.py`, `preview.py`, `source.py`, `study.py`, `settings.py`, `strings.py` | purs, testés sans LibreOffice |
| `mc_lo/services.py` | compteur d'usage, mise à jour, signalement (sans UNO) |
| `mc_lo/dialog.py`, `runtime.py` | fenêtres riches (coquille en mode `--window`), ressources partagées, journal |
| `rust_clients.py`, `popup_client.py` | clients stdio des binaires Rust |
| `bin/<tag>/analyze` | moteur (`rust/mc-engine`) : lectures, chaînes, systèmes, zone de Ctrl+Espace, tracé |
| `bin/<tag>/mc-ner` | détection de la zone math autour du caret (`rust/mc-ner` + `models/latest`) |
| `shell/<tag>/mc_popup_shell` | coquille webview (`rust/mc-popup`) : popup, Paramètres, signalement, Courbes |
| `oxt/` | manifeste, menu et barre (`Addons.xcu`, généré), raccourci (`Accelerators.xcu`), démarrage (`Jobs.xcu`) |
| `tutorial/` | tutoriel `.odt` français et anglais (générés, versionnés) |

`bin/`, `shell/`, `assets/` et `MathCursor.oxt` sont produits par `build_oxt.py`
et ignorés par git. Le StarMath est traduit depuis le LaTeX du moteur
(`rust/mc-engine/src/latex2sm.rs`).

## Construire et installer

```
python adapter-libreoffice/build_oxt.py                    # -> adapter-libreoffice/MathCursor.oxt
python adapter-libreoffice/build_oxt.py --no-model         # build léger, sans auto-détection
python adapter-libreoffice/build_oxt.py --sign <empreinte> # binaires signés (toute version publiée)
```

Le `.oxt` est l'installeur : double-clic, ou `Outils ▸ Gestionnaire des
extensions ▸ Ajouter…`, puis redémarrer LibreOffice. En ligne de commande :

```
"C:\Program Files\LibreOffice\program\unopkg.com" add MathCursor.oxt
```

L'extension installée est autonome (environ 35 Mo). Sa version est celle de
`oxt/description.xml`. Publication : étape 4c de la skill `/deploy-prod`.

## Utiliser

- **À la frappe** : la détection démarre à l'ouverture de chaque document
  Writer, y compris dans un paragraphe qui contient déjà des formules. `↓` puis
  `Entrée` valide ; `Entrée` seule reste un saut de ligne ; `Tab` valide si le
  réglage est activé.
- **`Ctrl+Espace`** (lié d'office) : convertit la sélection, sinon la plus
  longue zone lisible autour du caret ; popup ouverte, étend la zone à gauche.
- **`Échap`** sur la popup : pause de la détection pour ce document, jusqu'au
  prochain `Ctrl+Espace`.
- **Chaînes** : une ligne qui commence par `=`, `<=>`… rejoint l'équation du
  dessus en bloc aligné ; la ligne suivante s'ouvre avec le marqueur. Une
  relation tapée juste derrière une équation fusionne avec elle.
- **Clic sur une formule** : « Encadrer cette formule », « Revenir à la saisie
  initiale ». La saisie est rangée dans la formule (conservée en `.odt`, perdue
  à l'export `.docx`).
- **Menu « MathCursor »** et barre d'outils : détection, physique-chimie et
  unités (par document), encadrés, colonnes, tableau de signe / de variation,
  courbe, Paramètres, tutoriel, signalement, à propos.
- Indice / Exposant de Writer sont lus (`x` suivi d'un `2` en exposant donne x²).

Réglages : `%APPDATA%\MathCursor\settings.json`, **partagé avec l'add-in Word**.
Journal : `%APPDATA%\MathCursor\logs\mathcursor-libreoffice.log`
(`MATHCURSOR_DEBUG=1` pour le détail).

## Contrôles

| Commande | Ce qu'elle vérifie |
|---|---|
| `cargo test -p mc-engine` (dans `rust/`) | moteur Rust : gate StarMath, zone de Ctrl+Espace, tracé (bloquant) |
| `python adapter-libreoffice/tests/test_mc_lo.py` | modules purs de l'extension contre le vrai moteur (dans `scripts/run-tests.ps1`, bloquant) |
| `python.exe tools/starmath_check.py` | oracle : le vrai parseur de LibreOffice relit chaque formule de l'instantané |
| `python.exe tools/oxt_smoke.py` | le `.oxt` construit s'installe dans un profil vierge et convertit, sans le dépôt |
| `python.exe tools/lo_integration.py [-k motif] [-v]` | 30 scénarios dans Writer : frappe simulée, popup et fenêtres enregistrées, document relu |

`python.exe` = celui de LibreOffice (`C:\Program Files\LibreOffice\program\python.exe`).
Ces scripts lancent leur propre instance sans fenêtre, sur un profil temporaire,
avec des réglages, un compteur et un site factices : ils ne touchent ni à une
session ouverte, ni aux réglages de l'utilisateur, ni au vrai site.

Outils de génération : `tools/gen_addons.py` (menu et barre),
`tools/build_tutorial.py` (tutoriels `.odt`).

## Limites connues

- Sans fenêtre, LibreOffice tombe quand on ferme un document dont le caret est
  passé dans un tableau ou dont une image est sélectionnée, même sans
  l'extension : le banc laisse ces documents ouverts. À vérifier à la main dans
  un vrai Writer.
- Bascules du menu sans état coché (le nouvel état s'affiche dans la barre d'état).
- Tableaux : valeur interdite en caractère `‖`, pas de filet sous un `0`.
- Courbe : pas de style « main levée ».

## Dev sans reconstruire le `.oxt`

1. Définir la variable d'environnement `MATHCURSOR_DEV` sur la racine du dépôt.
2. Copier `mathcursor.py` dans `%APPDATA%\LibreOffice\4\user\Scripts\python\`
   (`mc_lo/` est importé depuis le dépôt).
3. Redémarrer LibreOffice (les modules Python restent en mémoire).

Les binaires sont alors pris dans `rust/target/release` et le modèle dans
`models/latest`. `MATHCURSOR_MODEL` permet de pointer un autre modèle.
