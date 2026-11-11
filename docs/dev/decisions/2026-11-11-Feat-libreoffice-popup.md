# Feat — LibreOffice : popup (chantier 2)

**Date :** 2026-11-11
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md) (chantier 2),
[2026-11-11-Feat-libreoffice-triggers](2026-11-11-Feat-libreoffice-triggers.md),
[2026-06-10-Feat-multiline-chain-eqarr-architecture](2026-06-10-Feat-multiline-chain-eqarr-architecture.md) (A4 flux de chaîne, A5 aperçu de fusion),
[2026-06-10-UX-tab-validate-toggle](2026-06-10-UX-tab-validate-toggle.md),
[2026-06-24-Feat-libreoffice-popup-webview-shell-rust](2026-06-24-Feat-libreoffice-popup-webview-shell-rust.md)

## Citation acté

> « fais toutes les etapes et on verifiera à la fin » — utilisateur, 2026-11-11

## Contexte

La popup LibreOffice ne montrait que les candidats. Celle de Word porte des
étiquettes (matrice / colonne / matrice ligne), l'aperçu de la fusion d'une
ligne de chaîne dans son bloc, un pied (source lue, rappel de pause,
signalement), suit le réglage « Tab valide » et la langue de l'interface, et
ouvre la ligne suivante d'une chaîne avec le marqueur déjà posé.

## Décision

1. **Page de la coquille** (`rust/mc-popup/web/index.html`) : septième argument
   `footer` de `mcRender`, objet `{lang, source, hint, report}`. Présent, il
   active les étiquettes (port JS de `CandidateHints.cs`) et le pied ; absent,
   la page est inchangée (VSCode n'envoie rien). Libellés FR / EN dans la page.
   Le lien « Signaler une erreur » émet l'événement `report`.
2. **Aperçu de fusion** (`mc_lo/preview.py`, pur) : pour une ligne de chaîne
   qui rejoindra le bloc du dessus, chaque candidat est composé avec la ligne
   du dessus, grisée, précédée de « ⋯ » s'il y en a d'autres.
3. **Réglages partagés avec Word** (`mc_lo/settings.py`, pur) : même fichier
   `%APPDATA%\MathCursor\settings.json`, mêmes clés, clés inconnues conservées,
   relu quand il change. Utilisés ici : `auto_detect`, `tab_validate`,
   `culture`. La fenêtre Paramètres reste au chantier 4.
4. **Tab** : ne valide que si `tab_validate` est vrai (défaut faux, comme
   Word). Geste par défaut : ↓ puis Entrée.
5. **Flux de chaîne** : après la validation d'une ligne à marqueur, un
   paragraphe s'ouvre avec le marqueur posé ; Entrée sur cette ligne restée
   vide l'efface et consomme la frappe.
6. **Langue** : français si l'interface de LibreOffice est en français, anglais
   sinon (`mc_lo/strings.py`).

## Tradeoff & alternatives écartées

- **Étiquettes calculées par l'hôte** : écartées, la règle ne dépend que du
  LaTeX affiché et VSCode pourra l'activer en envoyant un pied.
- **Aperçu = bloc complet recomposé** : écarté, la popup grandirait avec la
  chaîne ; Word ne montre que la ligne du dessus.
- **Réglages propres à LibreOffice** : écartés (principe 6 de la feuille de
  route). Conséquence assumée : couper la détection ici la coupe aussi dans Word.
- **Fusion sur la même ligne** (`f(x)` puis `=2`) : reportée au chantier 3,
  elle demande la source stockée dans la formule.

## Conséquences

- **Code touché** : `rust/mc-popup` (`main.rs`, `web/index.html`),
  `adapter-libreoffice/popup_client.py`, `mc_lo/` (`app.py`, `writer.py`,
  `runtime.py`, nouveaux `settings.py`, `strings.py`, `preview.py`), tests.
- **Comportement** : Tab ne valide plus par défaut dans LibreOffice.
- Le lien de signalement n'apparaît que lorsque le chantier 5 branche
  `app.report_handler`.

## Résultat (2026-11-11)

- 23 tests unitaires Python, 14 scénarios d'intégration verts (dont chaîne avec
  aperçu, « ⋯ », ligne suivante pré-ouverte et sortie par Entrée ; Tab avec et
  sans réglage ; pied ; détection coupée par réglage).
- Contrôle visuel de la vraie coquille par capture d'écran : étiquettes,
  pied FR et EN, aperçu de fusion grisé.

## Validation post-fix

`scripts/run-tests.ps1` vert ; `lo_integration.py` vert ; recette manuelle à la fin.
