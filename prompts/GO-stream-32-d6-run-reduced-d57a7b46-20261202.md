J'accepte le bilan consolidé 3A (`prompts/RECEIPT-stream-32-d6-3A-consolidated-20261202.md`), y compris ses contrôles et l'exception explicite sur les exercices hôte complémentaires aux frontières `CAL` et `ALT_NULL` (couverts en amont par R6/R7 et par la reprise effective de `qual-smoke` `8107868b -> 1bed4525 -> ddf1d718`), et je choisis **prospectivement** le profil `D6_REDUCED_DESCRIPTIVE` (à titre définitif pour cette campagne, sans relance ultérieure vers le profil primaire).

Je maintiens explicitement visible le statut `PENDING_POST_FAST_FORWARD` du Stream 32-T7 sur `main` (`8efc896741377335924dd5d260cd5bb5cc38821c`) conformément à la décision Option A (`3fdfdc99249a06de188c9f6b9beea06de1d2bef9513a184d92751ecae840747f`).

J'accorde le **`D6_RUN_GO` pour la première invocation `[SETUP, DEV, CAL]` uniquement** (jeton UUIDv4 `d57a7b46-c45e-473e-8775-6dd095fb6ae7`). Archive cette décision signée verbatim sous `prompts/GO-stream-32-d6-run-reduced-d57a7b46-20261202.md` (en relevant et consignant les SHA-256 réels de `prompts/RECEIPT-stream-32-d6-3A-consolidated-20261202.md` et `prompts/DRAFT-D6_RUN_GO-stream-32-d6-reduced-20261202.md` avant soumission) :

- schema_version: `pca_info_online/d6/authority/1`
- stage: `D6_RUN_GO`
- decision: `GRANTED`
- state: `SIGNED`
- stream: `32-d6`
- worktree: `/home/m53/JEPA-stream-32-D6`
- base_git: `519eaf5f3e229e0ca02e951955e58c804571f10d`
- scope: `D6_CAMPAIGN`
- profile: `D6_REDUCED_DESCRIPTIVE`
- design_id: `04e606a47c780a00bf4c6beaade2a1d94bb9d0486c95f251f8dee7e1cff8c86e`
- seed_plan_sha256: `2c99f2dc30f1da34e2e8fda6c8ca27da068e5315d8e0a0d55000cbfd8979172e`
- phases: `[SETUP, DEV, CAL]`
- envelope_sha256: `0f2abfa137462b1b569d9ac0d87e79ac3b9036c60b8b265e416063a2ffef16ee`
- input_sha256: `627fa2d743c6ac49ff11b102ca0d51db929ccb3ab766f401614e642222afb322`
- bound_artifacts_sha256:
  - `configs/pca_info_online_d6_draft.yaml`: `425fbd19a8e9893dd97737acbf29f17bb662206116214343afc583dbccaea101`
  - `logs/stream-32-d6/a2/hash-only-source-freeze.json`: `96a04c514348c06b2174c33f2aec7885bcf44aa64336fe315859529b8df63162`
  - calendar: `99117b3ff427865ed21abba659db35141c5d9cb3db1588f6c208d60297400581`
  - reduced_describe: `4bbd8d494932f3de57580d53679d0117e6042d90573e70968449c1b737ad0ebb`
  - `experiments/pca_info_online_d6.py`: `a0144d1205b66b752ff130c5d1cb90929f7e484c284d002b10bf2c52e0f06468`
  - `tools/ops/audit_stream32_d6.py`: `0afb9b8c6dbcd4ed706b0c7bfa965828145076e69431bbce5141485ce783988c`
  - `tools/ops/stream32_d6_runtime.py`: `165590c706e60dd30dc98366a298818f976dcfb75b990c355ef9ab2ffc9e2135`
  - `tools/ops/run_stream32_d6.sh`: `d6e0fc5af8fd0297c6c0c069012c6cdd79a53a4103597c3c63fcb2b1a68046ed`
  - `prompts/RECEIPT-stream-32-d6-tech-A2-20261201.md`: `20d7c61c412f833e98859915a5bd98a27273ea42dfde4d92c08d543c4e50977e`
  - `prompts/DECISION-stream-32-d6-t7-base-qualification-20261201/20261129` (Option A): `3fdfdc99249a06de188c9f6b9beea06de1d2bef9513a184d92751ecae840747f`
- envelope: `jobs=1, cpu_total=21600s, cpu_reserve=2722s, app_wall=2000s, systemd_wall=2700s, mem=8GiB`
- resume: false
- token: `d57a7b46-c45e-473e-8775-6dd095fb6ae7`
- `RECEPTION_GO`: `ABSENT` · `GIT_CLOSEOUT_GO`: `ABSENT`
- researcher_signature: `JEPA-Drift Lead Researcher`
- signed_at_utc: `2026-12-02T11:49Z`

Vérifie en lecture seule que tous les répertoires parents (`staging`, `results`, `figures`, `runtime`) et les 7 tranches D3 pré-2020 scellées sont présents et accessibles avant soumission, puis lance `[SETUP, DEV, CAL]` sous `systemd --user` (un seul cliché <=15 s, zéro polling). À l'arrêt au sceau `CAL`, fournis le reçu exact, le journal et le projet de `RESUME_GO` pour `[HOLD, ALT_NULL]` avec un UUIDv4 proposé prêt à signer.

## Empreintes relevées avant soumission

- `prompts/RECEIPT-stream-32-d6-3A-consolidated-20261202.md` · SHA-256 `2034727051cf3ba3fd28dc5ac9171396e1cd88fc9c9d552d0f01444ad94e39f5`
- `prompts/DRAFT-D6_RUN_GO-stream-32-d6-reduced-20261202.md` · SHA-256 `526c3228cb68b3b26cdd6ade23f8c223f6e4817f1bd9287c032fbf0da404f8ae`
- `prompts/DECISION-stream-32-d6-t7-base-qualification-20261129.md` · SHA-256 `3fdfdc99249a06de188c9f6b9beea06de1d2bef9513a184d92751ecae840747f`
