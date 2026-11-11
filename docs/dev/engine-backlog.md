# Backlog moteur (`engine/` — portage `forest`)

Idées d'évolution du moteur de reconnaissance, hors périmètre du portage fidèle
en cours (cf. [`../../PLAN.md`](../../PLAN.md) §3). Non priorisé. À transformer en
ADR + plan (`/mathcursor-plan`) au moment de l'implémentation.

---

## TODO

- [x] **[moteur] « 6h » lu comme 6 heures en mode maths** — ✅ réglé 2026-11-02 par le bouton « Unités » (ADR 2026-11-02-Feat-units-toggle) (constaté le 02/11/2026, exercice
  nombre dérivé) : `(9 + 6h + h2 - 9)/h` → `\frac{9+6\mathrm{h}+h^{2}-9}{h}`, même
  `6 h`. `h` est dans `units.json` (temps) et l'emporte alors que `h` est une variable
  ailleurs dans la même formule (`h2`, `/h`) et que le mode Physique-chimie est désactivé.
  Cas élève réel : taux d'accroissement en 1re. Piste : en mode maths, ne pas lire une
  lettre seule comme unité si la même lettre apparaît comme variable dans la formule
  (ou pas d'unité d'une lettre hors mode physique-chimie). Plan + ADR, fixtures, parité
  Rust. Contournement : `6*h` (6 × h).

- [x] **[moteur] Unité après une puissance de 10** — ✅ fait 2026-10-14 (ADR
  `2026-10-14-Feat-scientific-notation-linear-minus`, extension 1) :
  `3*10^8 m/s` → `3\times 10^{8}\,\mathrm{m/s}`, `3*10-3 ms` →
  `3\times 10^{-3}\,\mathrm{ms}` en 1er choix, `x2 m` → `x^{2}\,\mathrm{m}`.

- [ ] **[adapter VSTO — mineur] Revert d'une équation tapée avec Indice/Exposant
  Word** — la sténo stockée est le texte brut : un revert de `f` + indice `2+1`
  rend `f2+1` sans mise en forme (reconverti → `f^{2}+1`). Piste : stocker la
  sténo avec les marqueurs `ScriptMarkers`, et au revert retaper le texte puis
  reposer `Font.Subscript/Superscript` sur les plages (curseur remis en format
  normal). Touche l'API Word au revert → POC ruban d'abord. Cf. ADR
  `2026-10-14-Feat-word-subscript-superscript-format` (limites).

- [x] **[adapter VSTO / sérialisation — idée] Option « unités droites »** ✅ Fait 2026-11-06 : liste « Style math » (ADR `2026-11-06-Feat-upright-keywords-style`). à côté de « Police
  math » dans le ruban (28/10) : `\mathrm`, `\operatorname`, `	ext` sont aujourd'hui rendus
  en italique dans Word (pas de `m:sty p` dans `LatexToOmml`, l'aperçu WpfMath les montre
  droits). L'utilisateur trouve l'italique acceptable ; option à cadrer (ADR) si demandée.

- [ ] **[moteur — piste] Découpler écriture/rendu du séparateur décimal** — la
  virgule collée `d,d` est lue comme décimal en fr (`ppcm(6,4)` → `ppcm(6{,}4)`,
  `(1,2;3,4)` → vecteur de décimaux au lieu d'une matrice 2×2). Idée : écriture `.`
  + rendu `,`/`.` selon préférence. Brief exploratoire (non acté, 3 mondes A/B/C +
  tradeoffs) : [`briefs/2026-07-02-decimal-separator-input-vs-render.md`](briefs/2026-07-02-decimal-separator-input-vs-render.md).

- [x] **[adapter VSTO] Clignotement popup matrice partielle** — ✅ fait 2026-06-30
  (ADR `2026-06-29-Fix-auto-detect-anchor-unclosed-bracket`) : le NER fragmente
  parfois une matrice partielle et ne renvoie que la queue au caret (`c d`),
  imparsable seule → `HideAuto`. Fix = attempt prioritaire `SpanComputer` (ancrage
  sur `(`/`[` non fermée) dans `AutoDetectController.RunDetection`. PAS le moteur (forest
  C# == Rust), PAS l'espace insécable. 4 tests purs (`AutoDetectAnchorTests`).

- [ ] **[NER — plus tard] Robustesse : invariance au contenu des cellules** — le NER
  ne devrait PAS être sensible au contenu (`(a b` vs `(a n` change la fragmentation)
  ni fragmenter sur les états transitoires. **Cas concret (sweep 2026-06-29)** : il
  renvoie **AUCUNE zone** sur les matrices à **cellules-fonctions denses** sur 2 lignes
  (`(f(x) g(x); h(x) k(x))`, `(cos(x) sin(x); …)`) → pas de popup. Frontière : OK dès
  qu'une cellule est nue ou une seule ligne. Piste corpus v12 (matrices de cellules-
  fonctions + invariance structure/contenu). Le fix adapter ci-dessus masque le
  symptôme clignotement sans dépendre d'un réentraînement.

- [x] **[moteur — chantier 3] Nombre signé comme cellule non-initiale de matrice**
  — ✅ fait 2026-06-30 (ADR `2026-06-30-Fix-matrix-signed-cell-unary-graft`) : greffe
  unaire au montage de cellule (`Parser.cs::CellForest` + miroir `parser.rs`),
  déclenchée par séparateur explicite `;`/`,` OU frontière de frappe (`b == _end`).
  `(1 -2; 3 4)` → matrice, `(a -2 ;` → matrice partielle à carrés, `(a -2` → popup
  avec matrice ; `(a +b)/2` reste `\frac{a+b}{2}`. 9 fixtures, gate **465/465** C# et
  Rust. Limite : `(1 - 2; 3 4)` (espaces des 2 côtés) hors périmètre.

- [x] **`**` pour la puissance** — accepter `**` comme opérateur d'exposant
  (ex. `x**2` → `x^2`), en plus de `^`. Convention répandue (Python, etc.),
  naturelle au clavier sans `AltGr`. ✅ Fait 2026-06-18 (`sameAs` dans
  `symbols.json`, +3 fixtures) — ADR `2026-06-18-Feat-power-double-star`.

- [x] **Mots-clés partiels par préfixe** — taper un préfixe d'un mot-clé l'étend.
  ✅ Fait 2026-06-19 : **alias auto-générés** (`Vocabulary.AddPrefixAliases`) —
  pour chaque mot-clé/alias, tout préfixe **≥ 4 lettres** non ambigu devient un
  alias vers la cible, fusionné dans les maps d'alias. Réutilise `Canon` (zéro
  machinerie). Ambigus (`arc`, `sub`) → non générés (taper 1 lettre de plus).
  ≥4 (pas 3) pour éviter `for`/`per`/`uni`. ADR
  `2026-06-18-Feat-prefix-keyword-expansion`. (1ʳᵉ implé « popup multi-candidats »
  jugée usine à gaz par l'utilisateur → revertée au profit des alias auto.
  `app`→approx impossible — exact alias `appartient` ; `der`→dérivée sans cible.)

- [x] **`approx` / « environ égal » (≈)** — faire fonctionner la saisie de `≈`
  via mot-clé (`approx`, `environegal`/`environ egal`) et/ou Unicode direct `≈`.
  Vérifier `vocabulary` (alias FR) + `render` LaTeX (`\approx`) + couverture
  `LatexToOmml`. ✅ Fait 2026-06-18 (`≈` sameAs approx + alias FR `environ` ;
  forme collée `environegal` retirée — mot artificiel) — ADR
  `2026-06-18-Feat-approx-and-second-derivative`.

- [x] **Dérivée seconde** — vérifier que la dérivée seconde est correctement
  reconnue et rendue (ex. `f''(x)`, `\frac{d^2 f}{dx^2}`…). Ajouter une fixture
  de non-régression si manquante. ✅ Fait 2026-06-18 (`f''(x)`/`u''(t)` OK via
  postfixe `'` ; +fixture `u''(t)`. Notation Leibniz `\frac{d^2 f}{dx^2}` hors
  périmètre, pas de sténo dédiée) — ADR `2026-06-18-Feat-approx-and-second-derivative`.

- [ ] **Démo en mode réel** — refaire une démo qui mime vraiment l'ergo finale :
  grande zone de texte libre (canvas ? `contenteditable` ?) avec **curseur
  minimal** et **Entrée = passage à la ligne**. Pipeline live : détection de
  texte → popup au caret → **rendu KaTeX** de la zone reconnue. Objectif : sentir
  le flow réel (saisie au fil de l'eau, déclenchement, choix dans la popup,
  insertion) plutôt qu'un simple champ « input → output ».

- [x] **Coordonnées d'un point lues comme un vecteur** ✅ Fait 2026-11-03 (avec les ensembles `{1 ; 3}`) — ADR `2026-11-03-Feat-semicolon-points-and-sets`. (cas réel 03/11, exercice
  de 1re) : `B(1;18)` et `A(1 ; 4)` donnent `B\begin{pmatrix}1 \ 18\end{pmatrix}`.
  En notation française, une lettre majuscule collée à `(x ; y)` est un point :
  attendu `B(1\,;\,18)`. Le vecteur colonne reste la lecture de `(1;18)` seul ou
  après une flèche (`vec u(1;18)`).

- [ ] **[moteur] `a(x - 1)(x - 5)` lu d'abord comme a((x − 1)(x − 5))** (09/11, scénario
  forme factorisée d'un trinôme) : une lettre minuscule suivie de deux parenthèses est
  prise pour une fonction appliquée au produit. La lecture attendue a(x − 1)(x − 5)
  n'est qu'en 2e position. Même cas pour `a(2 - 1)(2 - 5)`.

- [ ] **[moteur Rust] Panique sur un caractère inattendu** (09/11) : `?` ou `⟺` dans le texte
  analysé fait paniquer `mc-engine` (`lexer.rs:656`, « caractère inattendu »). Vérifié le
  11/11 : `analyze.exe` rattrape la panique (`catch_unwind`), répond `"decision":"erreur"`
  et reste en vie ; seule la trace part sur stderr. Sans effet pour VSCode et LibreOffice.
  Reste ouvert comme choix de fond : `?` et `⟺` en cours de ligne devraient-ils donner une
  lecture plutôt qu'une erreur ?
