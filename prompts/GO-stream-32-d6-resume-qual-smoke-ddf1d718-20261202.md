J'accepte le reçu `prompts/RECEIPT-stream-32-d6-3A-qual-smoke-resume-1bed4525-20261201.md` (reçu runtime `f9f5f125957d855af32482d2c049a180f265aa4884c5812775184dab27e3a663`, journal à 24 entrées `6c50fa6cb77dbff5fd8dbee6b6a72d18915d08529eada0a3d9364a079221e6bf`, `PRE_ALT = PASS` `df92ac9a98b9ba82a91d3eacb2665d63380abc83155168eda39c4f6541ca40c5`).

## 1. RESUME_GO SIGNÉ — `qual-smoke` (`[FINAL]` uniquement)

Archive verbatim sous `prompts/GO-stream-32-d6-resume-qual-smoke-ddf1d718-20261202.md` et lie le nouvel `intent.json` à cette décision :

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
- resume: true
- prior_token: `1bed4525-b576-43a3-83ec-293837aeb03e`
- prior_receipt_sha256: `f9f5f125957d855af32482d2c049a180f265aa4884c5812775184dab27e3a663`
- journal_entries: `24`
- journal_head_sha256: `6c50fa6cb77dbff5fd8dbee6b6a72d18915d08529eada0a3d9364a079221e6bf`
- debit_us: `159108302`
- remaining_us: `21439657580`
- phases_remaining: `[FINAL]`
- candidate_sha256: `448892c660b41713bbe28fa076f194fc14607e470d901d2541d57b99b652f0ba`
- candidate_realization_id: `1d0512e5f300d2693e930609f8cf21b4d36734eb2f6012ae46acc8d376dee2f5`
- candidate_manifest_sha256: `47b82d399abf1ed8d9ee4e2e50f7391acb9cd496fdaca1db22844e3939646cbc`
- pre_alt_seal_sha256: `df92ac9a98b9ba82a91d3eacb2665d63380abc83155168eda39c4f6541ca40c5`
- token: `ddf1d718-03c5-4a2b-9dda-17e51439533a`
- researcher_signature: `JEPA-Drift Lead Researcher`
- signed_at_utc: `2026-12-01T23:46Z`

**Checklist obligatoire avant soumission de `ddf1d718` :**
1. Crée et vérifie en lecture/écriture `logs/stream-32-d6/qualification/qual-smoke/results` (même système de fichiers que le staging) et tout parent privé requis.
2. Vérifie que le candidat privé (`448892c6...`), le sceau `PRE_ALT` (`df92ac9a...`), les 6 phases scellées, le journal (24 entrées, `6c50fa6c...`) et le ledger (`remaining_us=21439657580`) sont intacts.
3. Soumets `qual-smoke` `[FINAL]` à `systemd` (cliché <=15 s, zéro polling).
