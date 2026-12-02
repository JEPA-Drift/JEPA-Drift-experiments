## 2. RUNTIME_GO CONDITIONNEL SIGNÉ — `qual-cal10k` (`cd19c6e4-8c1d-4914-943a-ea214ec550bb`)

**Condition d'activation stricte :** n'exécute ce second GO **QUE SI** le tour de retour de `ddf1d718` confirme `.exit 0`, `ALT audit = PASS`, `FINAL` publié dans `logs/stream-32-d6/qualification/qual-smoke/results`, et aucune perte de compteur cgroup. En cas d'échec ou d'anomalie sur `ddf1d718`, **ARRÊT** sans soumettre `qual-cal10k`.

Si la condition est vérifiée, archive cette décision verbatim sous `prompts/GO-stream-32-d6-runtime-qual-cal10k-cd19c6e4-20261202.md` et soumets `qual-cal10k` :

- schema_version: `pca_info_online/d6/authority/1`
- stage: `RUNTIME_GO`
- decision: `GRANTED`
- state: `SIGNED`
- stream: `32-d6`
- worktree: `/home/m53/JEPA-stream-32-D6`
- base_git: `519eaf5f3e229e0ca02e951955e58c804571f10d`
- scope: `SYNTHETIC_QUALIFICATION`
- acceptance_a2:
  - receipt_path: `prompts/RECEIPT-stream-32-d6-tech-A2-20261201.md`
  - receipt_sha256: `20d7c61c412f833e98859915a5bd98a27273ea42dfde4d92c08d543c4e50977e`
- precondition: `qual-smoke token ddf1d718-03c5-4a2b-9dda-17e51439533a terminal exit 0, ALT audit PASS, FINAL published`
- profile: `qual-cal10k`
- design_id: `8e973ab9ac0deec928af5b5680d5031d518101619a15bb4d6b02b34fc30c258b`
- seed_plan_sha256: `1d0c94af0930d6a014b3cd87fa724f0fdc64830853ae5542ee5344b352e4a80c`
- phases: `[SETUP, DEV, CAL]`
- envelope_sha256: `0f2abfa137462b1b569d9ac0d87e79ac3b9036c60b8b265e416063a2ffef16ee`
- input_sha256: `98d0e9cca20da8839fa021c5c33ee4c9dd336c435b0d4ddb3fdc08b6802e923a`
- qual_yaml_sha256: `94f96c85202c1cb89bd33f37f822b7d16ef74fe63ffe31ec0f740973548998e4`
- fixture_capsule_sha256: `72a359261a8dbd3afbd53248e7d4317b0aceac4a7ac4972347b705a61f80b703`
- frozen_code_and_tools_sha256:
  - `experiments/pca_info_online_d6.py`: `a0144d1205b66b752ff130c5d1cb90929f7e484c284d002b10bf2c52e0f06468`
  - `tools/ops/audit_stream32_d6.py`: `0afb9b8c6dbcd4ed706b0c7bfa965828145076e69431bbce5141485ce783988c`
  - `tools/ops/stream32_d6_runtime.py`: `165590c706e60dd30dc98366a298818f976dcfb75b990c355ef9ab2ffc9e2135`
  - `tools/ops/run_stream32_d6.sh`: `d6e0fc5af8fd0297c6c0c069012c6cdd79a53a4103597c3c63fcb2b1a68046ed`
- resume: false
- token: `cd19c6e4-8c1d-4914-943a-ea214ec550bb`
- `D6_RUN_GO`: `ABSENT` · `RECEPTION_GO`: `ABSENT` · `GIT_CLOSEOUT_GO`: `ABSENT`
- researcher_signature: `JEPA-Drift Lead Researcher`
- signed_at_utc: `2026-12-01T23:46Z`

**Checklist obligatoire avant soumission de `cd19c6e4` :**
1. Matérialise et vérifie les 5 fichiers synthétiques de fixture attendus par `qual-cal10k` (`72a35926...`), crée tous les répertoires parents privés (`staging`, `results`, `runtime`), et vérifie l'ouverture en lecture seule via le lecteur du producteur avant soumission.
2. Vérifie que le solde CPU résiduel du ledger couvre la réserve `2 722 s`.
3. Lance `qual-cal10k` détaché (cliché <=15 s, zéro polling). À l'achèvement de `qual-cal10k`, livre un **bilan consolidé 3A** (mesures CPU, wall, pic RAM, débits, extrapolation `1,30×` pour `D6_PRIMARY_DESCRIPTIVE` vs `D6_REDUCED_DESCRIPTIVE` et projet de `D6_RUN_GO` rempli avec jeton UUIDv4 prêt à signer ; indique aussi explicitement s'il reste nécessaire de lancer des exercices supplémentaires de reprise hôte en plus des preuves `8107868b -> 1bed4525 -> ddf1d718` et des tests R6/R7). **ARRÊT** à ce bilan consolidé.
