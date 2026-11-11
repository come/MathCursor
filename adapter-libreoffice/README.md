# MathCursor : extension LibreOffice Writer

Convertit une sténo math (`1/2`, `x2+1/2`, `lim x 0 g(x)`, `sum k 1 n k2`…) en
**formule LibreOffice Math** native, dans Writer. Windows uniquement pour
l'instant (feuille de route :
[parité avec Word](../docs/dev/decisions/2026-11-10-Feat-libreoffice-word-parity-roadmap.md)).

## Architecture

| Pièce | Rôle |
|---|---|
| `mathcursor.py` | colle UNO : lit la sélection ou la frappe, insère l'objet formule |
| `rust_clients.py`, `popup_client.py` | clients stdio des binaires Rust (sans UNO, testables seuls) |
| `bin/<tag>/analyze` | moteur (`rust/mc-engine`) : sténo → candidats LaTeX + StarMath, chaînes, systèmes |
| `bin/<tag>/mc-ner` | détection de la zone math autour du caret (`rust/mc-ner` + `models/latest`) |
| `shell/<tag>/mc_popup_shell` | coquille webview de la popup (`rust/mc-popup`), rendu KaTeX |
| `oxt/` | manifeste, menus (`Addons.xcu`), démarrage auto (`Jobs.xcu`, `jobs.py`) |

`bin/`, `shell/`, `assets/` et `MathCursor.oxt` sont produits par `build_oxt.py`
et ignorés par git. Le StarMath est traduit depuis le LaTeX du moteur
(`rust/mc-engine/src/latex2sm.rs`).

## Construire et installer

```
python adapter-libreoffice/build_oxt.py              # -> adapter-libreoffice/MathCursor.oxt
python adapter-libreoffice/build_oxt.py --no-model   # build léger, sans auto-détection
```

Le `.oxt` est l'installeur : double-clic, ou `Outils ▸ Gestionnaire des
extensions ▸ Ajouter…`, puis redémarrer LibreOffice. En ligne de commande :

```
"C:\Program Files\LibreOffice\program\unopkg.com" add MathCursor.oxt
```

L'extension installée est autonome : binaires, modèle NER et assets sont dans
l'archive (environ 35 Mo).

## Utiliser

- **À la frappe** : l'auto-détection démarre à l'ouverture d'un document Writer.
  La popup propose les lectures ; Entrée valide.
- **Sur sélection** : sélectionner la sténo, puis `Outils ▸ Compléments ▸
  MathCursor : convertir la sélection`. Aucun raccourci n'est lié d'office : pour
  `Ctrl+Espace`, passer par `Outils ▸ Personnaliser ▸ Clavier` et choisir la macro
  `convert_selection`.
- Rien de reconnu (prose) : le document n'est pas modifié.

## Contrôles

| Commande | Ce qu'elle vérifie |
|---|---|
| `cargo test -p mc-engine` (dans `rust/`) | gate StarMath : invariants + instantané sur toutes les fixtures (bloquant) |
| `python.exe tools/starmath_check.py` | oracle : le vrai parseur de LibreOffice relit chaque formule de l'instantané |
| `python.exe tools/oxt_smoke.py` | le `.oxt` construit s'installe dans un profil vierge et convertit, sans le dépôt |

`python.exe` = celui de LibreOffice (`C:\Program Files\LibreOffice\program\python.exe`),
qui fournit `uno`. Les deux scripts lancent leur propre instance, sur un profil
temporaire : ils ne touchent pas à une session ouverte.

## Dev sans reconstruire le `.oxt`

1. Définir la variable d'environnement `MATHCURSOR_DEV` sur la racine du dépôt.
2. Copier `mathcursor.py` dans `%APPDATA%\LibreOffice\4\user\Scripts\python\`.
3. Redémarrer LibreOffice (les modules Python restent en mémoire).

Les binaires sont alors pris dans `rust/target/release` et le modèle dans
`models/latest`. `MATHCURSOR_MODEL` permet de pointer un autre modèle.
