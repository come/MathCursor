/**
 * Source unique de la dernière version stable publiée.
 *
 * Importée par :
 *   - download/[[filename]].js  (résolution de l'alias latest.exe)
 *   - api/v1/version.js         (endpoint consommé par l'add-in pour la pastille MAJ)
 *
 * Préfixe `_` → fichier NON routé par Cloudflare Pages (juste un module partagé).
 * Bumpé par /deploy-prod à chaque release (cf. ADR 2026-06-18-Feat-ribbon-update-badge).
 */
export const LATEST_VERSION = "0.15.1";

/**
 * Alphas multi-éditeur publiés sur R2 (bucket `mathcursor-releases`), servis par
 * download/[[filename]].js. Indépendants de LATEST_VERSION (add-in Word seul).
 *
 * VSIX VS Code : UNE extension, N VSIX *platform-specific* (cf. ADR 2026-06-25-Feat-
 * vscode-marketplace-publishing-model). On expose une MAP cible → fichier versionné,
 * servie via les alias `latest-<target>.vsix` (+ `latest.vsix` = win32-x64, rétro-compat).
 * Pour publier une nouvelle version : bump les noms ici (cf. ADR 2026-06-29-Feat-vscode-
 * vsix-multiplatform-site-distribution).
 */
export const LATEST_VSCODE_VSIX = {
  "win32-x64": "mathcursor-win32-x64-0.1.0.vsix",
  "linux-x64": "mathcursor-linux-x64-0.1.0.vsix",
  "darwin-arm64": "mathcursor-darwin-arm64-0.1.0.vsix",
};
/** Cible servie par l'alias générique `latest.vsix` (rétro-compat liens existants). */
export const DEFAULT_VSIX_TARGET = "win32-x64";

// Fichier réel dans le bucket R2 = MathCursor.oxt (non versionné). L'alias
// `latest.oxt` doit matcher ce nom, sinon 404 (bug corrigé le 2026-07-02).
export const LATEST_OXT = "MathCursor.oxt";
// Version de l'extension LibreOffice servie par `latest.oxt` : à aligner sur
// `adapter-libreoffice/oxt/description.xml` à chaque publication du .oxt.
// L'extension la lit via /api/v1/version (champ `oxt`) pour signaler une mise à jour.
export const LATEST_OXT_VERSION = "0.2.0";

// Add-on Anki (alpha) : un seul fichier non versionné sur R2, servi par l'alias
// `latest.ankiaddon` (cf. ADR 2026-11-13-Release-anki-addon-alpha-site). Version à
// aligner sur `adapter-anki/addon/manifest.json` à chaque envoi (deploy.sh ankiaddon).
export const LATEST_ANKIADDON = "MathCursor.ankiaddon";
export const LATEST_ANKIADDON_VERSION = "0.1.1";
