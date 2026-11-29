# Stream 32 Student-t7 P1+P4 Git closeout

## Context

The stream tested a DEV-selected monitoring prior and prospectively sized HOLD in a fitted Student-t7 background. A0/A1 fixed the worktree at `075d62f78811e7729ebf87ead5ca260e9afde7ca`, inventoried 475 protected paths, and set the new schema, authority gates and test plan. The local A0 inventory has SHA-256 `8e9e0673f8a53ee75bd542b39cd3f0fa797b1d9650f0e5ad94eeca4e8893f5f9`. The researcher granted `TECHNICAL_GO` for R1–R12, renewed `RUNTIME_GO` after the R11 affinity correction, accepted Gate 3A, waived the scientific Pilot and issued `FULL_GO`. A written `RESUME_GO` bound the Full continuation to the first native receipt. The researcher accepted Gate 3C and granted `GIT_CLOSEOUT_GO`, including two-stage repository validation if local inputs were missing. [Plan](../plans/plan-32-t7-p1-p4.md) · [Specification](../SPEC-stream-32-t7-p1-p4.md) · [Technical receipt](../RECEIPT-stream-32-t7-p1-p4-tech-A2-20261128.md) · [Runtime GO](../GO-stream-32-t7-p1-p4-runtime-20261128.md) · [Full GO and Pilot waiver](../GO-stream-32-t7-p1-p4-full-20261128.md) · [Resume GO](../RESUME_GO-stream-32-t7-p1-p4-full-b97e7514-20261129.json)

Under the written §3 decision, the researcher accepted the deliberate removal of 117 A0 paths by `879daa479d3d744b7e5b2e0a8a9695dde2bfcee3`, still absent at integration base `8efc896741377335924dd5d260cd5bb5cc38821c`. This comprises 86 Stream 32 receipts (five A, 14 B1, 24 B2, 14 B3 and 29 B4) and 31 orchestration or session files. The older text references at `docs/DEVIATIONS.md` lines 860 and 1077 and `docs/MAPPING.md` line 184 remain intact. Their targets are `STOP-stream-13-D8.md`, `REPAIR-stream-29-vibe-audit2.md` and `STOP-stream-19-e4-closeout-accounting-20261114.md`. The investigator retained the byte-identity requirement for the four historical publications, existing configurations, plans, wrapups, audits and positive GO records. Historical §18 remains in force. [Deviations](../../docs/DEVIATIONS.md#c-pca-info-online-t7-p1-p4-allocation--extension-prospective-allouée-2026-11-29)

## Validated Results

### Technical and runtime evidence

The versioned producer schema `pca_info_online/t7_p1_p4/1` binds the CAL groups, DEV choice, independent NULL_PLAN, HOLD allocation, ALT pairings and authority. The producer adds the FAIR diagnostics `dev_summary.csv`, `null_plan_summary.csv` and `selection_dynamics.csv`. The independent auditor verifies pre-ALT and ALT in separate passes. R1–R11 RED/GREEN evidence covers entropy and authority binding, DEV ties and aliases, CAL admission, HOLD inventory and file bounds, descriptive inference, HEAD, selection dynamics, native recovery and tamper refusal. The R11 corrective fixture first reproduced the missing descriptive contrasts on the native Smoke path, then passed through the CLI and both auditor entrypoints. The continuation journal and receipts retain the individual witnesses. [A2 addendum](../ADDENDUM-RECEIPT-stream-32-t7-p1-p4-tech-A2-20261128.md) · [Local continuation journal](../../logs/stream-32-t7-p1-p4/a2/continuation.md)

The initial R12 five-file replay passed 1,632 tests in 599.39 s wall. Corrective R12 passed 1,705 tests in its six-file replay in 640.37 s wall. The R11 affinity qualification passed 85 launcher tests. All four Torch guards and the post-2019 stress guard ran and passed. The repository results below cover the available worktree scope.

| A2 `make check` | Passed / skipped / failed / deselected | Wall | Excess over 300 s | Local log SHA-256 |
| --- | --- | ---: | ---: | --- |
| Initial R12 | 3,073 / 72 / 0 / 0 | 1,219.67 s | 919.67 s | `60fc0036aa9bd4daacc7c4e7f5cd7011899c5cd7e6816f7fe0c18a853d2014f6` |
| Corrective R12 | 3,076 / 72 / 0 / 0 | 1,254.08 s | 954.08 s | `bd4a2acb118c4749dad5858c64d592d3750632f3f341667ae86a1f3df7202730` |
| R11 affinity closeout | 3,091 / 72 / 0 / 0 | 1,348.02 s | 1,048.02 s | `9ec70fb0a7d346388e36f0fabd18897eb0c1f04e164eb53dc773f1b26a76b623` |

The Makefile ignored `external` and split the contract and decoupling files into the first pytest run. The report-only plugin SHA-256 is `106bec11790a7920c19f93626472ceae7e778746e6f3d9b6b1729791ced38625`. The 72 dependency skips were 66 historical launcher nodes listed individually in the logs, `test_chars.py::test_d4_shape`, `test_chars.py::test_load_universe_matches_finite_returns[d4_eurofidai]`, `test_data_eurofidai.py::{test_d4_loader_contract,test_d4_panel_layout,test_d4_splits}` and `test_pca_drift_contracts.py::test_full2000_trials_read_only`. These skips and the A2 elapsed-time overruns were carried into the closeout record. [Initial repository log](../../logs/stream-32-t7-p1-p4/a2/r12-reception.make-check.log) · [Corrective repository log](../../logs/stream-32-t7-p1-p4/a2/r12-corrective.make-check.log) · [Affinity repository log](../../logs/stream-32-t7-p1-p4/a2/r12-affinity.make-check.log)

Gate 3A exercised continuous Smoke, recovery after committed CAL COMMON, publication-gap recovery, a clean reserve stop, and conservative debit and reconciliation after injected CPU measurement loss. The continuous and recovered outputs agreed on their FAIR payloads. The accepted reduced qualification passed 16/16 scope controls. The CAL10K probe passed 10/11 resource controls and measured 694.602425 CPU-s, 3.804340 GiB cgroup peak, zero memory events, 1,302.046977 s of application wall margin and an 11.822 ms sealed-lineage reread. The accepted exception is the missing end-to-end measurement of an interrupted native restart at CAL = 10,000. The researcher waived Pilot and no Pilot campaign was run. [Runtime receipt](../RECEIPT-stream-32-t7-p1-p4-runtime-3A-20261128.md) · [Full GO and waiver](../GO-stream-32-t7-p1-p4-full-20261128.md)

### Full campaign and scientific result

The accepted Full received 19/19 integrity PASS. It published one descriptive `FITTED_LW_T7` realization at N = 239, RESIDUAL, fit 0. Convention B uses root 323201. DEV chose multiplier 4 from {1, 4, 16, 64}. CAL sealed two groups of 10,000. An independent 2,000-path NULL_PLAN froze 20,000 HOLD paths for each of the six effective cells and retained `PLAN_CAPPED_EXPECT_INCONCLUSIVE`. ALT used 2,000 shared paths per family. The outputs retain six `NULL_VALIDATED`, zero `NULL_INCONCLUSIVE` and zero `NULL_FAILED` HOLD cells, 28 paired descriptive contrasts and one descriptive information–RMST row. The H1–H3 confirmatory count is zero. HOLD null qualification, paired FPR equivalence and numerical RMST are distinct readings. Information, cost and HEAD geometry retain their Gaussian-proxy qualification. Empirical selection diagnostics cover all six HOLD cells and 24 ALT cells. The historical Gaussian confirmatory analysis stays tied to its original design and §18 gate. [Full receipt](../RECEIPT-stream-32-t7-p1-p4-full-20261129.md) · [Scientific report](../AUDIT-stream-32-t7-p1-p4-full-20261129.md) · [Mapping](../../docs/MAPPING.md#stream-32-allocated-student-t7-p1p4-full)

For F2 under `s2_dev`, INFO RMST was 79.7065 days and FULL_K was 75.6690 days. The paired difference was +4.0375 days, nominal 95% CI [3.415975, 4.6675125]. HOLD FPR was 5.575% and 4.780%, respectively. The paired 90% Tango TOST interval [0.501893, 1.089469] percentage points extends beyond the +1 pp margin, so FPR equivalence remains unestablished. This is a descriptive advantage for FULL_K at the attained FPRs. Under `s2_common`, the paired difference was −1.6470 days with observed FPR equivalence. The researcher selected a future D6 assessment with both `s2_common` and `s2_dev`. D6 was not opened, prepared or run during this closeout. [F2 decision point](../AUDIT-stream-32-t7-p1-p4-full-20261129.md#f2-decision-point)

The Full envelope allowed one worker with singleton CPU affinity, single-thread BLAS, an 8 GiB cgroup limit, a 2,700 s systemd wall cap, a 2,000 s application deadline and 21,600 CPU-s on the ledger. Both CAL group reserves were 900 CPU-s and 1,000 wall-s. The first invocation stopped during HOLD after 2,022.865840 CPU-s. The approved continuation preserved hashes, inodes and nanosecond mtimes for all 68 immutable prefix files, then sealed the remaining HOLD and ALT blocks. It charged 742.791007 CPU-s, for 2,765.656847 CPU-s total and 18,834.343153 CPU-s remaining. Both receipts were drained, with no pending reservation or Full reconciliation. Full `memory.peak`, `memory.events`, exact first-invocation wall time and per-phase CPU were unavailable. The second invocation recorded 744.331360288 s application wall time and 1,045,458,944 bytes of parent RSS. [Full envelope and ledger](../RECEIPT-stream-32-t7-p1-p4-full-20261129.md#ledger-and-bounded-continuation)

Independent pre-ALT and ALT both passed under the shared lock. Pre-ALT sealed 90 input hashes and 132 replays before the auditor first opened ALT. ALT verified the seal, 113 input hashes, 24 replays and all eight FAIR CSVs. FINAL is `PUBLISHED`. The manifest binds 46 payloads, including 38 local NPZ files. The native terminal inventories contain 86 staging files and 11 publication files. The complete Full publication is 255,641 bytes and its largest file is 92,862 bytes. The 38 NPZ files total 243,202,032 bytes and the largest is 40,000,256 bytes. [Independent audits](../RECEIPT-stream-32-t7-p1-p4-full-20261129.md#independent-audits-under-the-shared-lock)

| Key artifact or identity | SHA-256 or ID |
| --- | --- |
| Full design | `f80be9468647530d3875c2cf0cd76db4f8db6c7f500906d9ec7c0520fae44c8e` |
| Full realization | `67209899bffeed67b55fcf2f799ab9cc77d38f3fb623c79b27b0803d5d403265` |
| Producer | `09a88d3c8946ab68d6612735ba93c0c8dd10a80f2c101d07f40f11a4406bc20f` |
| Independent auditor | `ecd8da9530e27be7b0ee6875196aeafb1f0d1dd0edb56c1e99839d531c4a0373` |
| Qualified 31-entry freeze | `117f1ac1ca5865b00e4fedf09bb27ae75a8aba1e16ab5313a6db745761126da8` |
| Full manifest | `22919e2be3d157b09f749dc56e20e10a797468d2ad94d9b6c125fecbfc907ee8` |
| FINAL | `795567661531957db199cfb69173c35f91199663532724e678a7c97c9ad684dd` |
| Ledger | `9fedd18a930eb7a859b04ade3fa0472a4f3f210073bb9a048e0e865a472d567e` |
| Pre-ALT seal | `043057c352052fc3a71e52d89611e3fb0e4482be9ff8847d276b000187a79e6f` |
| ALT report | `1e74ec10e92bc0038bfbeb07802a42ca63143c61e9676ccbec6a391117220cc9` |
| Scientific report | `4c869dabd67d61c397579d1af93175f150b4744c6360d2e8ee4a555e0d483f9a` |
| Full receipt | `632eb2facdccd6c3fef20663d2050e5fa707ed02de792b6e6534b9032b06e328` |
| Local Full verification transcript | `2e015a2caa664b697c5ca74fe0758fc71c2fee8f7da67c475a3d62700419880f` |
| Local closeout integrity transcript | `76793ecd5725777bc8ad250c4057869f837c5cf1fb4604974c40ab19283f012e` |
| Local inventory of original orchestration documents | `9a93a20fe0e1958fe9b60f1c96524d2df6310dce8d4313772a9e74da7316f030` |
| Local closeout prebase receipt | `1b08da7e8d3fa08db24ecd00cb14be80d4e86c7b517768359a4275ad1b45c662` |
| Local closeout prebase repository-check log | `8b2404b9ee123f4a51536c6267bd7198c7cc89199faa2d59d2322374cb2fd341` |

## Errors and Dead Ends

The initial runtime audit invocation used a Python entrypoint that failed on import. The retained retry used the module invocation with the frozen auditor and input bytes. The first Full application invocation reached its resource boundary in HOLD. The frozen prefix and signed continuation provided the recovery path. R12 kept the dependency skips and the wall-time budget deviations visible. The earlier registry discrepancy at `879daa47` was corrected on `main` by `8efc8967`. [A2 logs](../../logs/stream-32-t7-p1-p4/a2/continuation.md) · [Runtime receipt](../RECEIPT-stream-32-t7-p1-p4-runtime-3A-20261128.md)

## Current State

The four historical publications have eight files each and match the A0 blobs byte for byte. All 204 additional protected A0 configuration, plan, wrapup, audit and GO files match their recorded hashes. The Full scientific receipt is accepted. Prebase AST reindexing and `make prompts-check` passed at A0 with the candidate files applied. The registry count was 34/34. `make check` on the approved worktree scope passed with 3,091 passed, 72 dependency skips, zero failures or deselections, and all five guards exercised. It ran under the shared lock with a fresh external pytest basetemp in 1,254.39 s wall. The skip inventory and input hashes are in the sealed local receipt above. The integration base requires a second reindex and repository check. Full repository validation on `main` is `PENDING_POST_FAST_FORWARD` while its checkout carries independent local edits. The local execution ledger, NPZ staging, qualification publications and audit evidence remain local. Repository copies of six new planning and orchestration documents use checkout placeholders for private absolute paths. Their original bytes are retained in the local source inventory above.

## Vigilance Points

Retain the three archival text references under the §3 decision. Preserve the Full identifiers and the original scientific scope. Record the exact tested commit and distinguish worktree verification from full-data validation on `main`. Keep the repository range free of local journals and EUROFIDAI data.

## Recommendations

Complete repository validation before treating Git integration as final reception. The written Stage 2 decision calls for a separate D6 assessment with both priors after technical closeout.
