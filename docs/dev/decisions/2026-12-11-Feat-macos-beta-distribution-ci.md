# Feat — Distribution bêta macOS : .pkg signé Developer ID et notarisé, construit par GitHub Actions

**Date :** 2026-12-11
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :** [2026-12-11-Feat-macos-input-method-host](2026-12-11-Feat-macos-input-method-host.md) ;
[2026-12-11-Feat-macos-word-parity-and-scope](2026-12-11-Feat-macos-word-parity-and-scope.md).

## Citation acté

> « ok je veux bien que tu me guides » — utilisateur, 2026-12-11

En réponse au plan : workflow GitHub Actions `macos-ime.yml` (build universel,
signature Developer ID dans un trousseau temporaire, .pkg, notarisation, agrafage),
après « comment on fait pour distribuer deja ca a des beta testeurs? », « j'ai un
compte dev » et « on peut pas build depuis github y'avait pas un truc ? ».

## Contexte

La méthode de saisie est signée par un certificat local (« MathCursor Dev ») que
seul le poste de développement reconnaît : ailleurs Gatekeeper la bloque et
l'autorisation Accessibilité tient à la signature. Le build installé est arm64,
en mode debug (journal).

## Décision

- **`adapter-macos/dist.sh`** : build release (sans journal), **universel**
  arm64 + x86_64 (`lipo` du Rust et du Swift), signature **Developer ID
  Application** en hardened runtime (`mc-ner` compris ; droit
  `com.apple.security.automation.apple-events` pour piloter Word), `.pkg`
  signé **Developer ID Installer** qui installe dans `/Library/Input Methods` et
  enregistre la source de saisie dans la session de l'utilisateur, puis
  **notarisation** (`notarytool`, clé API App Store Connect) et **agrafage**.
  Sans identifiants : s'arrête au `.pkg` non signé (vérification locale).
- **`.github/workflows/macos-ime.yml`** (manuel ou tag `mac-v*`) : appelle
  `dist.sh` sur `macos-latest`, modèle NER tiré de R2 comme `vscode-vsix.yml`,
  certificats importés depuis les secrets dans un trousseau temporaire détruit
  en fin de job ; `.pkg` en artefact (et en Release sur tag).
- **`docs/mac-beta.md`** : installation côté testeur (Sources de saisie,
  Accessibilité, pilotage de Word).

## Alternatives écartées

- **Build et signature locaux** : demandes du trousseau à chaque signature,
  non reproductible.
- **Zip signé ad hoc + script de retrait de quarantaine** : Accessibilité à
  redonner à chaque version, inacceptable pour des profs et élèves.

## Conséquences

- Identifiants Apple gardés par l'utilisateur : certificats `.p12` et clé API en
  secrets GitHub, jamais manipulés par l'agent.
- Pas de mise à jour automatique : chaque version est un nouveau `.pkg`.
- Le code `adapter-macos/` doit être versionné pour que la CI le construise.

## Checklist

- [x] `dist.sh` (release, universel, signature, pkg, notarisation) — vérifié sans identifiants : .pkg universel arm64 + x86_64, 44 Mo
- [x] Workflow `macos-ime.yml` (non encore exécuté)
- [x] `docs/mac-beta.md`
- [ ] Certificats et secrets créés (utilisateur)
- [ ] Premier `.pkg` notarisé installé sur un autre Mac
