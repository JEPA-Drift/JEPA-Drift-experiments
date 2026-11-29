# Stream 32 · Full Student-t7 P1+P4 receipt

29 November 2026 UTC · Gate 3C · `COMPLETE` · 19/19 binary integrity criteria PASS

The Full published one descriptive, fit-conditional realization for `FITTED_LW_T7`, N = 239, `RESIDUAL`, fit 0. Both independent audits passed. The four protected publications match their baseline bytes and inventories. The researcher accepted Gate 3A and waived the scientific Pilot in writing. [FULL_GO and Pilot waiver](GO-stream-32-t7-p1-p4-full-20261128.md) · [Gate 3A receipt](RECEIPT-stream-32-t7-p1-p4-runtime-3A-20261128.md) · [Scientific report and F2 decision](AUDIT-stream-32-t7-p1-p4-full-20261129.md)

## Authority and final identity

| Field | SHA-256 or identity |
| --- | --- |
| Design ID | `f80be9468647530d3875c2cf0cd76db4f8db6c7f500906d9ec7c0520fae44c8e` |
| Realization ID | `67209899bffeed67b55fcf2f799ab9cc77d38f3fb623c79b27b0803d5d403265` |
| [Full descriptor](../logs/stream-32-t7-p1-p4/a2/r12-describe-full.json) | `24b17841e9340047f73a263993707846fd62bc953fd643aad536069827135f96` |
| [Raw Full YAML](../configs/pca_info_online_t7_p1_p4_full.yaml), `authorization: null` | `511f13cdbd2a82bb44bb14bb9dbf293a85481260f730f2eb5edd061fcc59a97e` |
| [Freeze](../logs/stream-32-t7-p1-p4/a2/r12-frozen-qualification.sha256), 31 entries | `117f1ac1ca5865b00e4fedf09bb27ae75a8aba1e16ab5313a6db745761126da8` |
| Seed plan, Convention B, root 323201 | `a358077a5cb8637e28670db4bfaf66d6540126d53c1a93df70507adad1a0da83` |
| [Producer](../experiments/pca_info_online.py) | `09a88d3c8946ab68d6612735ba93c0c8dd10a80f2c101d07f40f11a4406bc20f` |
| [Auditor](../tools/ops/audit_stream32_t7_p1_p4.py) | `ecd8da9530e27be7b0ee6875196aeafb1f0d1dd0edb56c1e99839d531c4a0373` |
| [Machine FULL_GO](GO-stream-32-t7-p1-p4-full-20261128.json) | `0ffa5d2a52209b460139296cf681ec1bfe0707a247a4076e574bf06341002b42` |
| [Intent and ledger binding](INTENT-stream-32-t7-p1-p4-full-20261128.json) | `6770cb722d03f05db761a1d1d76e91164446a845915f0081adcd50414d4b6e5a` |
| [Written RESUME_GO](RESUME_GO-stream-32-t7-p1-p4-full-b97e7514-20261129.json) | `8f0bd0fb267761e60da967950571dd9e52dde8236a145d306eda64bb7356233e` |
| [Manifest](../results/pca_info_online/t7-p1-p4-full/manifest.json) | `22919e2be3d157b09f749dc56e20e10a797468d2ad94d9b6c125fecbfc907ee8` |
| [FINAL](../logs/stream-32-t7-p1-p4/runs/full/staging/f80be9468647530d/phases/FINAL.json) | `795567661531957db199cfb69173c35f91199663532724e678a7c97c9ad684dd` |

SETUP, DEV, CAL, NULL_PLAN, HOLD and ALT sealed 2, 9, 2, 1, 20 and 4 partitions, respectively. The manifest is `COMPLETE` and `FINAL.json` is `PUBLISHED`. The manifest binds the phase digests, 38 local NPZ partitions and eight published CSVs. All 46 payload hashes and every file of the final native inventory matched. The ledger's terminal inventory contains 86 staging files and 11 publication files. The 38 NPZ files total 243,202,032 bytes. The largest is 40,000,256 bytes. The publication totals 255,641 bytes and its largest file is 92,862 bytes. Every individual file is strictly below 50 MiB. [Delivery verification transcript](../logs/stream-32-t7-p1-p4/a2/3c-full-delivery-verification.log)

## Ledger and bounded continuation

| Native token / receipt | Disposition after cgroup drain | CPU measured and debited (s) | CPU remaining (s) | Receipt SHA-256 |
| --- | --- | ---: | ---: | --- |
| [b97e7514ad734fdbb52ebb663cbd7d84](../logs/stream-32-t7-p1-p4/runs/full/invocations/receipts/b97e7514ad734fdbb52ebb663cbd7d84.json) | `STOPPED`, application resource boundary during HOLD | 2,022.865840 | 19,577.134160 | `32944ccee8586160583b58ee0787f87dd94c4b2d0505113e4b80b9fdf53d1f58` |
| [6eefd57d08c740c19441fa081344ec9d](../logs/stream-32-t7-p1-p4/runs/full/invocations/receipts/6eefd57d08c740c19441fa081344ec9d.json) | `COMPLETE`, FINAL sealed | 742.791007 | 18,834.343153 | `d5dcbd940a875a21a30c1f19bfba8cc2ed1315ce4ee2cc76659212376d7dc60b` |

The [ledger](../logs/stream-32-t7-p1-p4/runs/full/invocations/ledger.json), SHA-256 `9fedd18a930eb7a859b04ade3fa0472a4f3f210073bb9a048e0e865a472d567e`, records **2,765.656847 CPU-s** charged against 21,600 CPU-s. Both receipts are drained and require no reconciliation. Pending is null. The first invocation committed SETUP, DEV, both CAL groups, NULL_PLAN and the first 18 HOLD blocks, with 32 partition/sidecar pairs and zero published files. The authorized continuation retained the hashes, inodes and nanosecond mtimes of all 68 immutable scientific prefix files. It added HOLD offsets 18,000 and 19,000 and the four ALT families. [First prefix](../logs/stream-32-t7-p1-p4/a2/3c-full-b97e7514ad734fdbb52ebb663cbd7d84.prefix.json) · [Reentry verification](../logs/stream-32-t7-p1-p4/a2/3c-full-reentry-verification.json)

The frozen launcher uses one worker, singleton CPU affinity with single-thread BLAS, 8 GiB `MemoryMax`, systemd wall cap 2,700 s and application deadline 2,000 s per invocation. Both CAL group admission reserves are 900 CPU-s and 1,000 wall-s. The two invocations entered the native producer through the mandatory cgroup, affinity, CPU-accounting and `memory.max` checks. The limit check applies to the compute unit. Both Full receipts have `memory_peak=null` and `memory_events=null`. The retained Full publication gives 1,045,458,944 bytes of parent RSS and 744.331360288 s of application wall time for the second invocation. Actual Full cgroup memory peaks and event counts, exact Full first-invocation wall time and per-phase CPU times were unavailable. The measured CAL10K cgroup evidence belongs to Gate 3A. [Frozen launcher](../logs/stream-32-t7-p1-p4/t7-p1-p4-supervisor.py) · [Full telemetry](../results/pca_info_online/t7-p1-p4-full/telemetry.json) · [Measured CAL10K evidence](RECEIPT-stream-32-t7-p1-p4-runtime-3A-20261128.md)

## Independent audits under the shared lock

| Pass | Verdict | Seal time UTC | Input hashes | Wall (s) | CPU (s) | Max RSS (KiB) | SHA-256 |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| [Pre-ALT](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.pre-alt.json) | PASS | 2026-11-29 00:39:05.231135 | 90 | 235.15 | 234.31 | 324,880 | `043057c352052fc3a71e52d89611e3fb0e4482be9ff8847d276b000187a79e6f` |
| [ALT](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.alt.json) | PASS | 2026-11-29 00:44:26.595796 | 113 | 260.91 | 259.98 | 598,204 | `1e74ec10e92bc0038bfbeb07802a42ca63143c61e9676ccbec6a391117220cc9` |

The producer's ALT and FINAL commit markers predate the independent seal. The pre-ALT pass read the allowed source and staging inputs through HOLD and recorded 132 replays plus a predeclared ALT replay plan. The ALT pass verified the exact pre-ALT seal before its first ALT or publication read. It records 24 ALT replays and binds the realization and eight CSV hashes. The scientific analysis started after the independent ALT pass returned PASS. Both terminal exits were 0, with empty audit and supervisor stderr. The retained verification rechecks the seal, both complete input hash inventories and all 15 launch pins. [Pre-ALT timings](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.pre-alt.time) · [ALT timings](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.alt.time) · [Verification transcript](../logs/stream-32-t7-p1-p4/a2/3c-full-delivery-verification.log)

## FAIR exports

| Published CSV | Data rows | Bytes | SHA-256 |
| --- | ---: | ---: | --- |
| [aggregates.csv](../results/pca_info_online/t7-p1-p4-full/aggregates.csv) | 29 | 92862 | `515398c6389b49848b3692bd37269492ff5ccb0d9f6e69b03d9de03057339152` |
| [calibration.csv](../results/pca_info_online/t7-p1-p4-full/calibration.csv) | 6 | 1625 | `2e47a0624c5d26650e83517985db183fb02da1e3a9a7efdaff4eaac1f7ea0ca5` |
| [dev_summary.csv](../results/pca_info_online/t7-p1-p4-full/dev_summary.csv) | 72 | 60395 | `1f621438d906bec6f9cf3cafcd5e4a1b7f881ccdcf622fee8f3ab08358063cb2` |
| [issues.csv](../results/pca_info_online/t7-p1-p4-full/issues.csv) | 1 | 205 | `25d6d66994c8fbdb2a86cc3bf0f332e5e105ab7bfbd7438e82071044a9f797e6` |
| [null_plan_summary.csv](../results/pca_info_online/t7-p1-p4-full/null_plan_summary.csv) | 10 | 9697 | `2d03f3b385befaecae7d34c85172497d1c2acd36ccb605adfe149d348028f494` |
| [selection_dynamics.csv](../results/pca_info_online/t7-p1-p4-full/selection_dynamics.csv) | 30 | 49445 | `f1a0a5177e929f3954dd12792e5b0a9727501108247a62258be60812c8038c55` |
| [selections.csv](../results/pca_info_online/t7-p1-p4-full/selections.csv) | 24 | 9749 | `921e088687a3204c92b0de49e919506f64a2d36a1d63a4baf79d200387b11053` |
| [trials_summary.csv](../results/pca_info_online/t7-p1-p4-full/trials_summary.csv) | 30 | 17177 | `5422a5c1af905e1f31b73e2fdc1e64f8e82b0587f5507d8cc70b404c2f3889e5` |

The phase digests bind HOLD and ALT to the frozen CAL thresholds and to the prospective HOLD allocation. NULL_PLAN froze 20,000 HOLD paths per cell with `PLAN_CAPPED_EXPECT_INCONCLUSIVE`, plan ID `56a1e8f7071e98daa4b42de5d91033eaf0d12ee86a56526a64ed42208596390e`. Realized HOLD has six `NULL_VALIDATED` cells and zero `NULL_INCONCLUSIVE` or `NULL_FAILED`. The 28 paired contrasts and one information–RMST diagnostic are descriptive. [Mapping](../docs/MAPPING.md#stream-32-allocated-student-t7-p1p4-full)

## Protected publications

The post-run comparison checked each complete on-disk file list against Git baseline `075d62f78811e7729ebf87ead5ca260e9afde7ca`, replayed the byte comparison for all 32 historical files and checked the 20 manifest CSV hashes. [Verification transcript](../logs/stream-32-t7-p1-p4/a2/3c-full-delivery-verification.log)

| Archive | Result | Manifest SHA-256 |
| --- | --- | --- |
| full-gaussian | PASS | `16f5fdcfca5c08a97d8a6ff01a0cdf807b614b0d2321bf17b0abb0d9d86e0cbf` |
| pilot-gaussian | PASS | `325b3f406296fdededd429d3515953a52b18158d9024a923c00049ef2c2648b8` |
| t7-full | PASS | `30afa8dcd5c688fbcead107fc0efe44443892a1bf8aaee9e5137ff3a7345c172` |
| t7-pilot | PASS | `9269b97739f145ee38c2dbfc2b1e5c3a88cae5378ac4d648075fc58b2c310dea` |

## Binary acceptance matrix (§11)

| # | Criterion | Result | Evidence |
| ---: | --- | :---: | --- |
| 1 | Authorized scientific scope | PASS | One `FITTED_LW_T7` setup, N = 239, RESIDUAL, fit 0, four families and three designated policies, gamma_M = 504. Frozen descriptor and audited realization agree. |
| 2 | Roles and seeds | PASS | Convention B and root 323201. The independent reconstruction finds 44,406 distinct physical entropy entries. Separate fit, DEV, CAL, NULL_PLAN, HOLD and ALT roles. Paired inner groups use the same within-role observations. |
| 3 | s2_dev selected using DEV only | PASS | Four candidates scored on DEV. Multiplier 4 is the minimum. The DEV record is sealed upstream of CAL. |
| 4 | CAL 10,000 per effective cell | PASS | Two durable groups of 10,000 observations with three thresholds each. Six frozen calibration IDs. |
| 5 | Independent NULL_PLAN, 2,000 paths | PASS | Its own NULL_PLAN domain and 2,000-row partition. The audit independently rebuilt allocation from the sealed thresholds. |
| 6 | HOLD frozen in advance and at most 20,000 | PASS | NULL_PLAN sets 20,000 upstream of HOLD. Twenty numerically contiguous blocks of 1,000. |
| 7 | Complete HOLD for both priors | PASS | All six calibration IDs occur on all 20,000 paths. The audit independently recounts the six CP statuses. |
| 8 | ALT 2,000 per family | PASS | Four 2,000-row partitions, each with all six frozen cells. |
| 9 | NPZ and publication size limits | PASS | Largest NPZ 40,000,256 bytes and largest publication file 92,862 bytes, both below 52,428,800 bytes. |
| 10 | Direct S2_DEV contrasts | PASS | Each family has both direct INFO-minus-PREFIX and INFO-minus-FULL_K DEV comparisons. The direct F2 contrast is +4.0375 days. |
| 11 | HEAD and selection diagnostics | PASS | Two audited HEAD bootstrap records, 16 geometry profiles, six HOLD and 24 ALT selection rows. |
| 12 | No confirmatory rows | PASS | Only `DESCRIPTIVE_CONTRAST` and `DESCRIPTIVE_V_RMST` in aggregates. No confirmatory verdict or hypothesis row. |
| 13 | Proxy qualifications | PASS | SETUP `GAUSSIAN_PROXY`, selections `ORACLE_DIAGONAL_GAUSSIAN_PROXY` and `ANALYTIC_PROXY`. |
| 14 | Independent pre-ALT audit | PASS | Exit 0 and valid pre-ALT seal with 90 input digests. |
| 15 | Independent ALT audit | PASS | Exit 0, verified pre-ALT seal, 113 input digests and all publication CSV hashes. |
| 16 | Ledger and envelope integrity | PASS | Two drained invocations, ledger binding and receipt hashes agree, no pending reservation, authorized resume and 18,834.343153 CPU-s remaining. Mandatory compute admission checks enforced the bounds. Full terminal cgroup memory samples are unavailable. |
| 17 | Manifest and FINAL concordance | PASS | Matching design, realization and manifest digest. All 46 payload hashes and terminal files match. |
| 18 | Historical publications unchanged | PASS | Four full inventories, 32 files byte for byte and 20 CSV hashes match. |
| 19 | Documentary mapping | PASS | [Deviations](../docs/DEVIATIONS.md#c-pca-info-online-t7-p1-p4-allocation--extension-prospective-allouée-2026-11-29), [mapping](../docs/MAPPING.md#stream-32-allocated-student-t7-p1p4-full) and [scientific report](AUDIT-stream-32-t7-p1-p4-full-20261129.md) give the sources, selectors and limitations. |

The F2 point favors FULL_K at the attained DEV FPRs. The nominal RMST interval excludes zero, while observed FPR equivalence is unestablished. The technical matrix records integrity and does not confer scientific equivalence or authorize follow-on work. Gate 3C ends at this delivery. D6, Priority 3 and Git closeout await the researcher's written decision. [Decision report](AUDIT-stream-32-t7-p1-p4-full-20261129.md#f2-decision-point)
