# Feat — LibreOffice : barre d'outils et réglages (chantier 4)

**Date :** 2026-11-11
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md) (chantier 4),
[2026-06-10-Feat-ribbon-columns-settings-culture](2026-06-10-Feat-ribbon-columns-settings-culture.md),
[2026-10-16-Feat-physics-chemistry-mode](2026-10-16-Feat-physics-chemistry-mode.md),
[2026-11-02-Feat-units-toggle](2026-11-02-Feat-units-toggle.md),
[2026-06-22-Feat-math-font-selector](2026-06-22-Feat-math-font-selector.md)

## Citation acté

> « fais toutes les etapes et on verifiera à la fin » — utilisateur, 2026-11-11

## Contexte

L'extension n'avait que quatre entrées dans le menu Outils, aucune fenêtre de
réglages, une culture codée en dur, pas de mode physique-chimie ni de bascule
des unités, pas de choix de police.

## Décision

1. **Menu « MathCursor » et barre d'outils** dans Writer (`Addons.xcu`,
   `WriterWindowState.xcu` pour le nom et l'ancrage) : Convertir, Détection
   pendant la frappe, Physique-chimie, Unités, Paramètres, À propos. Les
   chantiers suivants y ajoutent leurs outils.
2. **Bascules sans état coché** : chaque entrée est une macro ; le nouvel état
   s'affiche dans la barre d'état. Un état coché demanderait un gestionnaire de
   protocole UNO, reporté.
3. **Modes par document** en propriétés personnalisées du document, aux noms
   des variables Word : `MathCursor.PhysChem`, `MathCursor.UnitsOff`.
4. **Fenêtre Paramètres** = page `settings.html` dans la coquille, nouveau
   mode `--window` de `mc-popup` (fenêtre ordinaire, données d'entrée sur
   stdin, résultat sur stdout, un process par fenêtre). `mc_lo/dialog.py` la
   pilote sans bloquer LibreOffice. Réglages : culture, séparateur
   d'intervalle, matrices, police des formules, détection, Tab, compteur.
5. **Réglages de notation jusqu'au moteur Rust** : le jeton de culture du
   protocole `analyze` accepte `+sep=;` / `+sep=,` et `+mat=pmatrix` /
   `+mat=bmatrix`, équivalent de `EngineCulture.WithOverrides`.
6. **Police des formules** : posée sur les propriétés de police du modèle
   formule (`FontNameVariables`, `Functions`, `Numbers`, `Text`) à l'insertion.

## Tradeoff & alternatives écartées

- **Dialogue UNO/XDL pour les Paramètres** : écarté (principe 3 de la feuille
  de route), une seule pile d'interface.
- **Mode `--active` de la coquille** : il lit le caret et capte le clavier
  pour VSCode ; une fenêtre de réglages a besoin du contraire (focus, titre).
  D'où un mode `--window` distinct.
- **Style math (mots-clés droits)** : non repris. Dans LibreOffice Math les
  fonctions sont déjà droites par défaut et le traducteur StarMath pose le
  texte droit là où le LaTeX le demande ; le réglage `math_style` de Word est
  conservé dans le fichier sans effet ici.
- **Modes par document dans le profil** : écartés, ils doivent voyager avec le
  fichier comme dans Word.

## Conséquences

- **Code touché** : `rust/mc-popup` (`main.rs` mode fenêtre, `web/settings.html`),
  `rust/mc-engine/src/bin/analyze.rs` (jeton de culture), `adapter-libreoffice/`
  (`oxt/Addons.xcu`, `oxt/WriterWindowState.xcu`, manifeste, `mathcursor.py`,
  `mc_lo/app.py`, `writer.py`, `settings.py`, `runtime.py`, `strings.py`,
  nouveau `dialog.py`), tests.
- **Protocole** : jeton de culture étendu, rétrocompatible (`fr`, `us`,
  `+physchem`, `+nounits` inchangés).
- Les sessions de documents fermés sans notification sont purgées à
  l'ouverture suivante.

## Résultat (2026-11-12)

- 29 tests unitaires Python, 22 scénarios d'intégration verts (modes du
  document, réglages de notation et police, fenêtre Paramètres, bascule de la
  détection).
- Captures d'écran : menu « MathCursor », barre ancrée sous les barres de
  Writer, fenêtre Paramètres en français.

## Validation post-fix

`scripts/run-tests.ps1` vert ; `lo_integration.py` vert ; recette manuelle à la fin.
