# Feat — LibreOffice : livraison (chantier 9)

**Date :** 2026-11-12
**Kind :** Feat
**Température :** molle
**Statut :** acté
**Supersedes :** —
**Lié à :**
[2026-11-10-Feat-libreoffice-word-parity-roadmap](2026-11-10-Feat-libreoffice-word-parity-roadmap.md) (chantier 9),
[2026-06-29-Feat-alpha-distribution-vsix-oxt](2026-06-29-Feat-alpha-distribution-vsix-oxt.md),
[2026-11-02-Feat-code-signing-certum](2026-11-02-Feat-code-signing-certum.md)

## Citation acté

> « fais toutes les etapes et on verifiera à la fin » — utilisateur, 2026-11-11
>
> « ne publie rien, reste bien en local » — utilisateur, 2026-11-11

Ce chantier prépare la publication sans l'exécuter : aucun envoi sur R2, aucun
déploiement du site, aucun `git push`, aucune signature.

## Décision

1. **Version** : `adapter-libreoffice/oxt/description.xml` fait foi (0.2.0).
   `build_oxt.py` l'affiche et signale si `LATEST_OXT_VERSION` du site diffère.
2. **Signature** : `build_oxt.py --sign <empreinte>` signe les trois binaires
   embarqués (`analyze`, `mc-ner`, `mc_popup_shell`) avec `signtool` et le
   certificat Certum, mêmes réglages que `build.ps1` (SHA-256, horodatage
   `time.certum.pl`). Sans `--sign`, le script annonce un build de test.
3. **Envoi** : `tools/cloudflare/deploy.sh oxt` pousse `MathCursor.oxt` sur le
   bucket des releases (un seul fichier, alias `latest.oxt` inchangé).
4. **Skill `/deploy-prod`** : étape 4c conditionnelle (bump de version, build
   signé, `oxt_smoke.py`, `lo_integration.py`, envoi, `LATEST_OXT_VERSION`).
5. **Mise à jour annoncée par le site** : champ `oxt` de `/api/v1/version`
   (chantier 5), lu par l'extension une fois par session.

## Tradeoff & alternatives écartées

- **Signer le `.oxt` lui-même** : LibreOffice ne vérifie pas de signature
  d'extension ; ce sont les exécutables lancés par l'extension qui déclenchent
  SmartScreen et les antivirus. On signe donc les binaires.
- **Fichier versionné sur R2** (`MathCursor-0.2.0.oxt`) : écarté pour
  l'instant, l'alias `latest.oxt` et la page d'installation pointent un nom
  fixe ; la version est dans l'archive et annoncée par le site.
- **Flux de mise à jour natif des extensions** (`update-information`) : reporté,
  il demande un flux XML hébergé ; l'annonce par la barre d'état suffit pour
  la bêta.
- **Skill `/build-oxt` dédiée** : écartée, une seule commande ; l'étape vit dans
  `/deploy-prod`.

## Conséquences

- **Code touché** : `adapter-libreoffice/build_oxt.py`, `tools/cloudflare/deploy.sh`,
  `.claude/skills/deploy-prod/SKILL.md`, `adapter-libreoffice/README.md`.
- **Reste à faire par l'utilisateur, au moment choisi** : recette manuelle dans
  Writer, build signé, envoi R2, `LATEST_OXT_VERSION = "0.2.0"`, déploiement du
  site (avec la section LibreOffice de `privacy.html` et le champ `oxt`).

## Validation post-fix

`build_oxt.py` (non signé) produit un `.oxt` 0.2.0 de 35 Mo ; `oxt_smoke.py` et
`lo_integration.py` verts sur ce build. Signature et envoi non exécutés.
