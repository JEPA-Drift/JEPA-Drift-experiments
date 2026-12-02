J'accepte le reçu au sceau `ALT_NULL` (`prompts/RECEIPT-stream-32-d6-run-reduced-alt-null-1600cfb3-20261202.md`, reçu runtime `bd9939d02aa61af24ace0789d1072fedbf4235e2c1729bfcf5ac62031135810d`, journal à 119 entrées `4b7c8301439f129cca1df200f2f6c7898386ebc3d8052f8cacb32fe048fe0504`, `HOLD/PHASE.json` `813b64fbd2e208ac2c4bf0f66c20ccd890b6767a419228132e55cbdfbf0cf7f8`, `ALT_NULL/PHASE.json` `98058a4e810e900049eacfcdb46571f5f638eebf409555b0a771ffd7e22bae3f`).

Je prends acte que les six contrôles nuls `HOLD` et `ALT_NULL` sont `NULL_FAILED` (FPR 9,150 % à 89,900 % sur `HOLD` et 38,050 % à 70,425 % sur `ALT_NULL`), ce qui exclut toute revendication de gain de délai tout en maintenant autorisée la collecte descriptive `[ALT]` et `[FINAL]` aux FPR atteintes après audit d'intégrité `PRE_ALT PASS` (seuils, cellules et tailles strictement inchangés).

## 1. RESUME_GO SIGNÉ — `[ALT]` (avec audit `PRE_ALT` en garde pré-tirage dans le worker)

Archive verbatim sous `prompts/GO-stream-32-d6-resume-reduced-alt-4094c18c-20261202.md` et soumets `[ALT]` (vérifie le SHA-256 réel du reçu `ALT_NULL` et de `prompts/DRAFT-RESUME_GO-stream-32-d6-reduced-alt-20261202.md`) :

- schema_version: `pca_info_online/d6/authority/1`
- stage: `RESUME_GO`
- decision: `GRANTED`
- state: `SIGNED`
- stream: `32-d6`
- worktree: `/home/m53/JEPA-stream-32-D6`
- base_git: `519eaf5f3e229e0ca02e951955e58c804571f10d`
- scope: `D6_CAMPAIGN`
- profile: `D6_REDUCED_DESCRIPTIVE`
- design_id: `04e606a47c780a00bf4c6beaade2a1d94bb9d0486c95f251f8dee7e1cff8c86e`
- seed_plan_sha256: `2c99f2dc30f1da34e2e8fda6c8ca27da068e5315d8e0a0d55000cbfd8979172e`
- envelope_sha256: `0f2abfa137462b1b569d9ac0d87e79ac3b9036c60b8b265e416063a2ffef16ee`
- input_sha256: `627fa2d743c6ac49ff11b102ca0d51db929ccb3ab766f401614e642222afb322`
- phases: `[ALT]`
- pre_alt_gate:
  - mode: `IN_WORKER_BEFORE_FIRST_ALT_DRAW`
  - request_sha256: `c811f13b3e684f2a0622291df524fbe571713f1df3edf4fdcf71438e4dbeb309`
  - alt_null_prefix_sha256: `9a48983301d25aa49f2dc6f9daf8e66bf19a7ca05f9ea163bdf3443a413b968c`
  - rule: `Le worker [ALT] doit exécuter l'audit indépendant PRE_ALT, sceller le verdict PASS et vérifier ce sceau avant le premier tirage ou la première partition ALT ; arrêt immédiat si PRE_ALT != PASS.`
- resume:
  - token_precedent: `1600cfb3-0ff8-4c90-8292-797b147842f3`
  - receipt_sha256: `bd9939d02aa61af24ace0789d1072fedbf4235e2c1729bfcf5ac62031135810d`
  - debit_us: `161839780`
  - remaining_us: `21221634835`
  - journal_sha256: `4b7c8301439f129cca1df200f2f6c7898386ebc3d8052f8cacb32fe048fe0504`
  - journal_entries: `119`
- token: `4094c18c-7cc9-49d3-8758-b5da9da7c711`
- researcher_signature: `JEPA-Drift Lead Researcher`
- signed_at_utc: `2026-12-02T13:54Z`

## Empreintes relevées avant soumission

- `prompts/RECEIPT-stream-32-d6-run-reduced-alt-null-1600cfb3-20261202.md` · SHA-256 `d23264acca9e6215fbb4f8cd4f9a68ce47e1fbcdf6b45b3e06c5a36372050599`
- `prompts/DRAFT-RESUME_GO-stream-32-d6-reduced-alt-20261202.md` · SHA-256 `822fe72997d2d9c64879ca3497020998c08bcec98368e488430ff2d615c17e36`
