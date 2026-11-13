# Release — Add-on Anki en alpha, téléchargeable sur le site

**Date :** 2026-11-13
**Kind :** Release
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-11-13-Feat-anki-addon-host](2026-11-13-Feat-anki-addon-host.md),
[2026-11-12-Feat-libreoffice-delivery](2026-11-12-Feat-libreoffice-delivery.md) (même modèle de diffusion que le `.oxt`),
[2026-06-29-Feat-alpha-distribution-vsix-oxt](2026-06-29-Feat-alpha-distribution-vsix-oxt.md)

## Citation acté

> « d'ailleurs le plugin anki est "pret" non ? on peut mettre l'installer alpha sur le site » — utilisateur, 2026-11-13

Plan proposé (test d'installation depuis le fichier, hébergement R2 comme le `.oxt`, onglet Anki en alpha avec bouton, ADR puis déploiement), validé :

> « yes » — utilisateur, 2026-11-13

## Contexte

L'add-on Anki (ADR 2026-11-13-Feat-anki-addon-host) tourne chez l'auteur depuis un lien de développement vers le dépôt. Le site l'annonçait « bientôt » (onglet `install.html#anki`).

Avant la mise à disposition, le paquet `adapter-anki/MathCursor.ankiaddon` a été installé **depuis le fichier** dans une collection Anki neuve (Anki 26.09.4, Windows), comme le ferait un double-clic : Anki l'installe dans `addons21/mathcursor`, et après redémarrage l'éditeur (popup, insertion, Ctrl+Z) et la révision (popup, aperçu à la validation, verso « identique ») fonctionnent.

## Décision

- Le paquet est envoyé sur le bucket R2 `mathcursor-releases` sous un nom non versionné, `MathCursor.ankiaddon`, comme l'extension LibreOffice. Commande : `tools/cloudflare/deploy.sh ankiaddon`.
- Le site le sert par l'alias `/download/latest.ankiaddon` (`docs/functions/_latest.js` : `LATEST_ANKIADDON`, `LATEST_ANKIADDON_VERSION` ; extension `.ankiaddon` autorisée dans `download/[[filename]].js`).
- `install.html#anki` passe de « bientôt » à « alpha » : bouton de téléchargement et trois étapes (installer par double-clic ou *Outils ▸ Extensions ▸ Installer depuis un fichier*, redémarrer Anki, essayer). L'accueil et la FAQ disent « alpha ».
- Pas de signature : le paquet ne contient aucun exécutable (Python, JavaScript, WASM). Version `0.1.0` (`manifest.json`).

### Paquet de cartes d'exemple (ajout du 2026-11-13)

> « et eventuellement on mettrait le jeu d'exemple de carte sur le site ? » puis, sur la ligne « Saisie MathCursor » du verso : « pas besoin de signaler au verso ?? pourquoi on ferait ca ? on veut le resultat final ok » — utilisateur, 2026-11-13

- Le paquet `mpsi-derivees-primitives` (67 cartes, ADR 2026-11-13-Feat-anki-decks-from-steno) est téléchargeable depuis l'onglet Anki : R2 `MathCursor-MPSI-derivees-primitives.apkg` (`deploy.sh deck`), servi par `/download/` (extension `.apkg` autorisée, compté dans les statistiques).
- Verso : le résultat, puis l'écriture MathCursor **minimale** en indication (« et oui en indication l'ecriture minimale mathcursor peut aider (dans la solution) »), sans mention de la lecture de la popup. Les 66 réponses du paquet passent en écriture minimale (`1 /1+x2`, `racine u`, `x^(n+1) /n+1`), chacune vérifiée par le moteur : même LaTeX qu'avant ; une seule demande la 2e lecture (`g'(x)f'(g(x))`).
- L'encart « prévu pour l'extension » des cartes et la description des paquets renvoient vers `install.html#anki`.

## Tradeoff & alternatives écartées

- **Publication sur AnkiWeb** : catalogue officiel et mises à jour automatiques, mais relecture par l'équipe Anki et page à tenir ; prématuré pour une alpha testée sur une seule configuration.
- **Fichier dans le dossier du site (Pages)** : possible (538 Ko), mais les téléchargements ne passeraient pas par la fonction `/download` qui compte les téléchargements. R2 garde le même chemin que les autres alphas.
- **Attendre les tests Mac et Linux** : l'add-on n'embarque rien de natif, le risque est faible ; l'alpha sert justement à recueillir ces retours.

## Conséquences

- **Code** : `tools/cloudflare/deploy.sh` (commande `ankiaddon`), `docs/functions/_latest.js`, `docs/functions/download/[[filename]].js`, `docs/install.html`, `docs/index.html`, `adapter-anki/README.md`.
- **Limites annoncées sur la page** : vérifié sur Windows et Anki 26.09 ; Mac, Linux, versions plus anciennes et nouvel éditeur expérimental d'Anki non vérifiés ; pas de mise à jour automatique (télécharger la nouvelle version et réinstaller).

## Validation post-fix

`https://mathcursor.com/download/latest.ankiaddon` renvoie le paquet (taille identique au fichier local) ; l'onglet `install.html#anki` montre le bouton.
