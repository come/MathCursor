# Feat — Paquets de cartes Anki générés depuis la saisie MathCursor

**Date :** 2026-11-13
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :** [2026-11-13-Feat-anki-addon-host](2026-11-13-Feat-anki-addon-host.md)

## Citation acté

> « aurais tu moyen de me generer des paquets de questions reponses en francais pour un niveau prépa MPSI par exemple ? dans l'esprit Anki et utilisant les format mathcursor » — utilisateur, 2026-11-13

Réponses de cadrage : « Fichier .apkg » (format), « Dérivées et primitives » (thème du premier lot) — utilisateur, 2026-11-13.

## Contexte

L'add-on Anki compare la réponse tapée au verso par LaTeX normalisé. Une carte n'est donc utilisable que si son verso est exactement le LaTeX que le moteur produit pour la saisie de l'élève. Écrire les versos à la main en LaTeX casserait cette garantie.

## Décision

- Les cartes sont écrites en **saisie MathCursor** dans `adapter-anki/decks/sources/*.deck.txt` (`question => saisie`, `$…$` pour une formule dans la question).
- `adapter-anki/decks/build_decks.py` convertit chaque formule par le moteur (binaire `analyze`, client `adapter-libreoffice/rust_clients.py`) et écrit un `.apkg` par source avec `genanki`.
- Le build échoue si le moteur ne lit pas une formule, si la lecture est incomplète (`\square`), ou si une formule a plusieurs lectures sans choix explicite `#k`. L'auteur choisit donc chaque lecture en connaissance de cause ; `--table` affiche saisie et LaTeX pour relecture.
- Type de note propre, « MathCursor (réponse tapée) » : champs Question, Réponse, Saisie (la saisie est rappelée au verso). Identifiants de modèle, de paquets et de notes stables : un ré-import met à jour au lieu de dupliquer.
- Premier lot : `mpsi-derivees-primitives` (67 cartes : dérivées usuelles, primitives usuelles, intégrales à calculer).

## Tradeoff & alternatives écartées

- **Fichier texte à importer** : sans dépendance, mais lié au type de note « Basique (saisissez la réponse) » dont le nom dépend de la langue d'Anki, et import en plusieurs clics.
- **Versos écrits en LaTeX** : pas de garantie que l'élève puisse retrouver la même écriture en tapant.
- **Coût** : dépendance de développement `genanki` (hors add-on) ; les `.apkg` sont des artefacts de build, non versionnés.

## Conséquences

- **Code** : `adapter-anki/decks/build_decks.py`, `adapter-anki/decks/sources/`, `adapter-anki/.gitignore` (`decks/out/`).
- **Limites de contenu constatées** : `ch`/`sh` ne sont pas rendus en fonctions (écartés du lot) ; `e^(ax)` garde ses parenthèses en exposant (exemples numériques à la place) ; `nu` est lu comme la lettre grecque.

## Validation post-fix

`python adapter-anki/decks/build_decks.py --check --table` : 67 cartes, chaque LaTeX relu. Le `.apkg` contient 67 notes dans trois sous-paquets. Import dans Anki à faire par l'utilisateur.
