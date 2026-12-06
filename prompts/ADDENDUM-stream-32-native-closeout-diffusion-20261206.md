- stage: `GIT_CLOSEOUT_SERVER_PATH_DIFFUSION_AUTH`
- decision: `GRANTED`
- state: `SIGNED`
- stream: `32-native`
- worktree: `/home/m53/JEPA-stream-32-native`
- branch: `stream-32-native`
- base_git: `059a571d416f4f5f2780767e8f7b4da5ca30dc16`
- design_id: `1774bb08cb0a7b927b9238a4816c95f93d966ff4d42e6c84988030b11f970579`
- realization_id: `1e109b90bf84c00f2c337d2e10d4bc353c2bb9c17fa4d09a26e14aac5077970f`
- **Autorisation explicite de diffusion sans expurgation des octets épinglés :**
  1. J'autorise explicitement la diffusion dans les commits poussés des chemins de serveur (`/home/m53/...` déjà utilisés pour le worktree, le dépôt principal, le préfixe R ou les références de contrat/lancement, sans donnée personnelle nominative, institution, secret ni EUROFIDAI) figurant dans les **six fichiers techniques épinglés** (`tests/r/native_reference_qp_parity.R:2`, `tools/ops/qualify_stream32_native_vi2.py:31,460`, `tools/ops/run_stream32_native.sh:207,240,241,273`, `tools/ops/run_stream32_native_production.py:19,20,49,169`, `tools/ops/run_stream32_native_vi2_qualified.sh:207,240,241,273`, `tools/ops/stream32_native_production_ops.py:35,558`), ainsi que dans les actes signés, `SPEC`, `plan`, `DEVIATIONS.md`, `MAPPING.md`, `docs/sections/pca_info_online_native.md` et `wrapup-32-native.md` de la liste de staging proposée (plus les actes/avenants de clôture archivés sous `prompts/`).
  2. Les octets des 27 fichiers techniques de l'annexe et de `EXECUTOR.sha256` (`e5a224c7f27f609f515c3c14a6466fcb7f1a9d7808fdcb6ed0b71c5dc86dd4d8`) restent **strictement inchangés**.
  3. **Exclusions maintenues strictes :** aucun fichier sous `logs/`, aucun `paths.npz` / état FIT ou R, aucune donnée brute `D2`/`D3`/`D4`, zéro EUROFIDAI, aucun fork GPL privé, aucun PDF bibliographique, aucun brouillon non signé ni kit externe.
- **Finalisation de la clôture Git :**
  1. J'accepte la relance locale `--diff` de réindexation (`6658d477...`). Mets à jour `prompts/wrapups/wrapup-32-native.md` (et `docs/MAPPING.md`/`docs/DEVIATIONS.md` uniquement si un nouvel identifiant de preuve s'ajoute) pour consigner le succès `make check — périmètre borné : PASS` (`26 + 225` tests, `34/34` `make prompts-check`), cet avenant de diffusion et les statuts ouverts `LOCAL_MAIN_SYNCHRONIZATION=PENDING` et `PENDING_POST_FAST_FORWARD` (pour le Temps 2 sur `main` et la dette `T7`).
  2. Vérifie `make prompts-check` (`34/34`) et le contrôle de confidentialité/taille/hooks sur la liste explicite des chemins indexés, commite en Conventional Commits anonymisé (`JEPA-Drift Authors <jepa.drift@gmail.com>`, sans trailer ni watermark), vérifie `origin/main` à `059a571d...`, puis pousse en fast-forward `git push origin stream-32-native:main` (sans force et sans toucher aux 3 fichiers étrangers du checkout `main` local).
  3. **Zéro appel `claude -p`**, zéro édition de code ou de test, zéro nouveau calcul scientifique.
- researcher_signature: `JEPA-Drift Lead Researcher`
- signed_at_utc: `2026-12-06T15:01Z`
