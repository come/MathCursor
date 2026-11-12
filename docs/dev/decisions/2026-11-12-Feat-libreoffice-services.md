# Feat — LibreOffice : services (chantier 5)

**Date :** 2026-11-12
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md) (chantier 5),
[2026-06-18-Feat-usage-counter-telemetry](2026-06-18-Feat-usage-counter-telemetry.md),
[2026-06-18-Feat-ribbon-update-badge](2026-06-18-Feat-ribbon-update-badge.md),
[2026-06-10-Feat-tutorial-fixtures-driven](2026-06-10-Feat-tutorial-fixtures-driven.md)

## Citation acté

> « fais toutes les etapes et on verifiera à la fin » — utilisateur, 2026-11-11
>
> « ne publie rien, reste bien en local » — utilisateur, 2026-11-11

Tout est codé et testé contre un faux site local ; rien n'est déployé.

## Décision

1. **Compteur d'usage anonyme** (`mc_lo/services.py`) : même point d'accès et
   même format que Word, `{"count": N, "version": "lo-x.y.z"}`. Compté à chaque
   formule validée, envoyé en fond quand LibreOffice perd le focus ou qu'un
   document se ferme, seulement si `send_usage_stats` est vrai (réglage commun
   à Word). Fichier d'attente distinct, `usage-libreoffice.json` : Word garde
   son compteur en mémoire et réécrit `usage.json` sans le relire, deux process
   sur le même fichier se marcheraient dessus.
2. **Mise à jour** : une fois par session, lecture de `/api/v1/version`, champ
   `oxt` (ajouté à la fonction du site, constante `LATEST_OXT_VERSION`). Plus
   récent que la version installée : message dans la barre d'état et dans
   « À propos », avec l'adresse de la page d'installation.
3. **Signalement** : fenêtre `report.html` (coquille, mode `--window`), ouverte
   par le lien de la popup ou le menu. Envoi sur clic uniquement, au format de
   `FeedbackJson.cs`. Paragraphe courant et fin du journal en cases à cocher
   (journal décoché par défaut, comme Word). Pas de capture d'écran, pas
   d'identifiant d'installation.
4. **Tutoriel** : `tools/build_tutorial.py` produit les `.odt` français et
   anglais depuis la spécification du tutoriel Word (déjà vérifiée contre le
   moteur), résultats rendus en vraies formules. Section « popup » réécrite :
   dans Writer rien n'est présélectionné à la frappe. Ouvert en copie sans nom.
5. **Journal** : `%APPDATA%\MathCursor\logs\mathcursor-libreoffice.log`.
6. **Menu généré** : `tools/gen_addons.py` écrit `Addons.xcu`.
7. `docs/privacy.html` : section « Extension LibreOffice ».

## Tradeoff & alternatives écartées

- **Même `usage.json` que Word** : écarté (écrasement mutuel), voir point 1.
- **Mise à jour par le mécanisme natif des extensions** (`update-information`
  dans `description.xml`) : à voir au chantier 9, il demande un flux XML hébergé.
- **Identifiant `user.id` dans le signalement** : écarté pour LibreOffice. À
  noter : l'add-in Word l'envoie alors que la page de confidentialité annonce
  « aucun identifiant utilisateur » ; à trancher côté Word, hors de ce chantier.

## Conséquences

- **Code touché** : `mc_lo/services.py` (nouveau), `app.py`, `writer.py`,
  `runtime.py`, `strings.py`, `mathcursor.py`, `rust/mc-popup/web/report.html`,
  `tools/` (`gen_addons.py`, `build_tutorial.py`, banc avec faux site),
  `tutorial/*.odt`, `docs/privacy.html`, `docs/functions/_latest.js`,
  `docs/functions/api/v1/version.js`, `oxt/description.xml` (0.2.0).
- **À faire au déploiement** : publier le site (champ `oxt`), aligner
  `LATEST_OXT_VERSION` sur la version du `.oxt` publié.
- Les tests ne joignent jamais le vrai site (`MATHCURSOR_FEEDBACK_URL` local).

## Résultat (2026-11-12)

33 tests unitaires Python, 25 scénarios d'intégration verts (compteur envoyé à
la fermeture et coupé par le réglage, signalement, mise à jour vue, tutoriel
ouvert en copie). Correction au passage : l'écoute de fermeture d'un document
n'était jamais posée (mauvaise interface UNO), d'où des sessions orphelines.

## Validation post-fix

`scripts/run-tests.ps1` vert ; `lo_integration.py` vert ; recette manuelle à la fin.
