## 2. GIT_CLOSEOUT_GO SIGNÉ (MANDAT 04)

- stage: `GIT_CLOSEOUT_GO`
- decision: `GRANTED`
- state: `SIGNED`
- stream: `32-native`
- worktree: `/home/m53/JEPA-stream-32-native`
- branch: `stream-32-native`
- base_git: `059a571d416f4f5f2780767e8f7b4da5ca30dc16`
- design_id: `1774bb08cb0a7b927b9238a4816c95f93d966ff4d42e6c84988030b11f970579`
- realization_id: `1e109b90bf84c00f2c337d2e10d4bc353c2bb9c17fa4d09a26e14aac5077970f`
- git_closeout_spec_sha256: `5d3cfc63227deae988cbf9eaa749caeac01ab17130dcacac2c9b7343cac884b5`
- **Instructions opératoires du mandat 04 :**
  1. Applique strictement toutes les étapes, exclusions, contrôles de confidentialité/anonymisation (`JEPA-Drift Authors <jepa.drift@gmail.com>`, zéro donnée brute/`logs/`/`paths.npz`/EUROFIDAI/fork GPL privé/chemin serveur privé non autorisé) et l'annexe de `prompts/DRAFT-GIT_CLOSEOUT_GO-stream-32-native-20261206.md` (`5d3cfc63...`).
  2. **Zéro appel `claude -p` :** rédige directement les pièces documentaires manquantes (`prompts/wrapups/wrapup-32-native.md`, `docs/sections/pca_info_online_native.md`, ajouts `docs/DEVIATIONS.md` et `docs/MAPPING.md`) dans Codex, afin de préserver 100 % du nouveau quota `Claude Code` pour le prochain stream.
  3. Exécute la réindexation AST/diff (`CLAUDE.md`), `make prompts-check` (attendu `34/34`) et la qualification `make check` avec `--basetemp` externes hors dépôt, sous verrou FD9. Si la recette complète ne peut être exécutée sous les gardes d'accès, **ARRÊT** avec `CLOSEOUT_BLOCKED_WITH_EVIDENCE` et les preuves exactes pour décision écrite.
  4. Si tous les contrôles passent, commite (Conventional Commits sans trailer), vérifie `origin/main` et pousse en fast-forward `git push origin stream-32-native:main` (sans force). Ne touche à aucun des 3 fichiers non suivis étrangers dans le checkout `main` local ; si `main` local reste non synchronisable sans altérer ces fichiers étrangers, consigne `LOCAL_MAIN_SYNCHRONIZATION=PENDING` et maintiens la dette `PENDING_POST_FAST_FORWARD` explicitée.
- interdictions: zéro nouveau calcul `D3`/`D6`/`QP`, zéro refit, zéro édition de code applicatif ou de test, zéro `2020+`, zéro EUROFIDAI, zéro `J4`.
- researcher_signature: `JEPA-Drift Lead Researcher`
- signed_at_utc: `2026-12-06T14:23Z`
