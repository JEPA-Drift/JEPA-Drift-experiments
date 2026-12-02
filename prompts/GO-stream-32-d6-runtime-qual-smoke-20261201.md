## 3. RUNTIME_GO SIGNÉ — PROFIL `qual-smoke` UNIQUEMENT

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
  - exclusions_acceptees: `R8 périmètre borné A2 (273 tests via /home/m53/.local/bin/make, 316,023 s > 300 s, substituts synthétiques pour les 4 gardes Torch, pas de reconstruction D3 complète, PENDING_POST_FAST_FORWARD ouvert sur main)`
- profile: `qual-smoke`
- design_id: `f2261a7c4afdf7392cc85936c041620b5bb47cd0bce666667ec73890ff392531`
- seed_plan_sha256: `68a564b7478ebd5ff5e870e8b75bb4462d548457e75007b5bd0d893bb6899ea3`
- phases: `[SETUP, DEV, CAL, HOLD, ALT_NULL, ALT, FINAL]`
- envelope_sha256: `0f2abfa137462b1b569d9ac0d87e79ac3b9036c60b8b265e416063a2ffef16ee`
- input_sha256: `98d0e9cca20da8839fa021c5c33ee4c9dd336c435b0d4ddb3fdc08b6802e923a`
- qual_yaml_sha256: `94f96c85202c1cb89bd33f37f822b7d16ef74fe63ffe31ec0f740973548998e4`
- fixture_capsule_path: `logs/stream-32-d6/a2/claude-r6-controller-700491e7-35b9-4fe0-bba5-a68695b5c846/qualification-source-freeze.json` (et/ou copie attendue `logs/stream-32-d6/qualification/qual-smoke/fixture/source_freeze.json` vérifiée à `72a359261a8dbd3afbd53248e7d4317b0aceac4a7ac4972347b705a61f80b703`)
- frozen_code_and_tools_sha256:
  - `experiments/pca_info_online_d6.py`: `a0144d1205b66b752ff130c5d1cb90929f7e484c284d002b10bf2c52e0f06468`
  - `tools/ops/audit_stream32_d6.py`: `0afb9b8c6dbcd4ed706b0c7bfa965828145076e69431bbce5141485ce783988c`
  - `tools/ops/stream32_d6_runtime.py`: `165590c706e60dd30dc98366a298818f976dcfb75b990c355ef9ab2ffc9e2135`
  - `tools/ops/run_stream32_d6.sh`: `d6e0fc5af8fd0297c6c0c069012c6cdd79a53a4103597c3c63fcb2b1a68046ed`
- resume: false
- token: `d6-3a-qual-smoke-20261201-01`
- `D6_RUN_GO`: `ABSENT` · `RESUME_GO`: `ABSENT` · `RECEPTION_GO`: `ABSENT` · `GIT_CLOSEOUT_GO`: `ABSENT`
- researcher_signature: `JEPA-Drift Lead Researcher`
- signed_at_utc: `2026-12-01T21:40Z`

## Empreintes des pièces sources

- Reçu A2 `prompts/RECEIPT-stream-32-d6-tech-A2-20261201.md` · SHA-256 `20d7c61c412f833e98859915a5bd98a27273ea42dfde4d92c08d543c4e50977e`
- Mandat 03 `prompts/CODEX-stream-32-d6-PROMPT_03-RUNTIME-RUN.md` · SHA-256 `c09abcd415b689f36518caf68e75db95f283b9ca65d2faa879fe180c98e111f6`
