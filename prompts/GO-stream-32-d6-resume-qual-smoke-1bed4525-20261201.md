J'accepte le reçu d'arrêt `prompts/RECEIPT-stream-32-d6-3A-qual-smoke-20261201.md` (reçu runtime `logs/stream-32-d6/qualification/qual-smoke/runtime/qual-smoke-f2261a7c4afdf739/receipts/8107868b-0ac6-4082-8651-93aa287d3d08.json`, SHA-256 `a780041d2ca06f4a58392ec7c9f6eadce92dd6722c9ba48aa6596ff2788d3178`) et j'accorde exclusivement le **`RESUME_GO` pour `qual-smoke`**. **`qual-cal10k` et `D6_RUN_GO` restent ABSENTS.**

- schema_version: `pca_info_online/d6/authority/1`
- stage: `RESUME_GO`
- decision: `GRANTED`
- state: `SIGNED`
- stream: `32-d6`
- worktree: `/home/m53/JEPA-stream-32-D6`
- base_git: `519eaf5f3e229e0ca02e951955e58c804571f10d`
- scope: `SYNTHETIC_QUALIFICATION`
- profile: `qual-smoke`
- design_id: `f2261a7c4afdf7392cc85936c041620b5bb47cd0bce666667ec73890ff392531`
- seed_plan_sha256: `68a564b7478ebd5ff5e870e8b75bb4462d548457e75007b5bd0d893bb6899ea3`
- envelope_sha256: `0f2abfa137462b1b569d9ac0d87e79ac3b9036c60b8b265e416063a2ffef16ee`
- input_sha256: `98d0e9cca20da8839fa021c5c33ee4c9dd336c435b0d4ddb3fdc08b6802e923a`
- fixture_capsule_sha256: `72a359261a8dbd3afbd53248e7d4317b0aceac4a7ac4972347b705a61f80b703`
- expected_fixture_manifest_sha256: `1235566f9b95c0f576f6d46ba7cff8f6ccd08d09c6928056e515abe32afad965`
- expected_calendar_sha256: `326b85d47039cf2cfc0d23c7efb5e8be80c334ec34cab482a706fbee80475e55`
- resume: true
- prior_token: `8107868b-0ac6-4082-8651-93aa287d3d08`
- prior_receipt_sha256: `a780041d2ca06f4a58392ec7c9f6eadce92dd6722c9ba48aa6596ff2788d3178`
- journal_entries: `0`
- journal_head_sha256: `f2261a7c4afdf7392cc85936c041620b5bb47cd0bce666667ec73890ff392531`
- debit_us: `1234118`
- remaining_us: `21598765882`
- phases_remaining: `[SETUP, DEV, CAL, HOLD, ALT_NULL, ALT, FINAL]`
- token: `1bed4525-b576-43a3-83ec-293837aeb03e`
- researcher_signature: `JEPA-Drift Lead Researcher`
- signed_at_utc: `2026-12-01T23:16Z`

Conditions strictes avant soumission à `systemd` :
1. Matérialise l'arborescence synthétique complète via le générateur de fixture du producteur à un chemin privé neuf, vérifie que la capsule générée, le manifeste (`1235566f...`), le calendrier (`326b85d4...`) et les blocs (`98d0e9cc...`) correspondent exactement aux empreintes signées, puis réconcilie cette arborescence exclusivement au chemin privé attendu par `qual-smoke` (sans jamais toucher au `data/derived/` réel du dépôt).
2. Préserve le journal et le ledger existants (`debit_us=1234118`, `remaining_us=21598765882`).
3. Vérifie en lecture seule que le lecteur de source du producteur ouvre bien la fixture réconciliée avant de lancer `tools/ops/run_stream32_d6.sh run`.
4. Lance `qual-smoke` détaché, prends au plus un cliché <=15 s et termine ton tour. À l'achèvement de `qual-smoke` (et des essais de reprise prévus si couverts par des autorités dédiées), **ARRÊT** pour me soumettre le reçu complet avant toute signature de `qual-cal10k`.
