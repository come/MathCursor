# Fix — Compteur d'usage de l'admin : lire le compte dans les métadonnées R2

**Date :** 2026-11-06
**Kind :** Fix
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :** [compteur d'usage anonyme](2026-06-18-Feat-usage-counter-telemetry.md), incident 429 du 2026-08-16 (dette « agrégation »)

## Citation acté

> « https://mathcursor.com/admin/stats sur ca, la stat des compteur met masse de temps
> à arriver.. petit soucis d'optimisation non ? » — utilisateur, 2026-11-06.

> « ok ! » — utilisateur, 2026-11-06, sur la proposition : compte en `customMetadata`,
> listing des 30 jours en parallèle, plus de plafond à 800.

## Contexte

`/api/v1/usage` écrit un petit JSON R2 par envoi de l'add-in
(`usage/<date>/<id>.json`). `/admin/api/usage` recalculait le total (cache 5 min) en
listant les 30 préfixes **l'un après l'autre**, puis en **ouvrant chaque objet** pour
lire `count`, jusqu'à 800 lectures. Lent, et au-delà de 800 envois sur 30 jours le
total était plafonné, donc sous-estimé (`truncated`).

## Décision

- **Écriture** (`/api/v1/usage`) : `count` et `version` sont aussi posés en
  `customMetadata` de l'objet R2.
- **Lecture** (`/admin/api/usage`) : `list({ prefix, include: ['customMetadata'] })`
  sur les 30 jours **en parallèle** ; le compte se lit dans la liste, sans `get`.
- **Transition** : un objet sans `customMetadata.count` (écrit avant ce correctif) est
  encore lu par `get`. Ces objets sortent de la fenêtre en 30 jours.
- **Plus de plafond global à 800** : le plafond ne porte plus que sur les lectures de
  repli (anciens objets), pour rester sous la limite de sous-requêtes du worker.
- Le cache edge de 5 min est conservé.

## Alternatives écartées

- **Migration vers Analytics Engine** : bonne cible à terme (dette notée), mais
  nouvelle source de données et requêtes à réécrire ; trop lourd pour ce problème.
- **Totaux journaliers pré-calculés** (un objet par jour clos) : utile seulement à
  très gros volume ; le listing avec métadonnées suffit.
