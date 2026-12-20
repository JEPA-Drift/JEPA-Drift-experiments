# PCA robust next campaign checkpoint

## Context

Resumed the existing exploration from published checkpoint `4f1834b7d94f8259d358b4d2d13cbb706d20a103`. The amended admission cutoff is 2026-12-20 11:25 UTC and hard close is 12:00 UTC. This checkpoint includes D0, D1, D2 and the independent D0 extension.

## Validated Results

Five targeted tests passed. Each source exported 756 risk and detection rows and 64 attribution rows. A separate aggregate audit checked thresholds, cohort accounting, loss bounds, key uniqueness and matched attribution. The [report](../../results/pca_robust_next_8h/REPORT.md) records the scientific results and scope.

| Output | SHA-256 |
| --- | --- |
| d0_contract.csv | `b262aca8f20ec87f768d732826e235a40ade5408e759b7096351632bff6f70ed` |
| d0_public_f1_like_garch_t.csv | `68012ed288300f0ff1a6b18d42bd2c16d76e3f5e7572e15b1fe94a144e8b133b` |
| d0_public_f2_fit_bootstrap.csv | `96ef85e9bf25032b5e70a766a97f3f702c3f2d5c6dbb8e2659d0994a42b5ea83` |
| d0_attribution_public_f1_like_garch_t.csv | `9b2a38b9edee396428033f045bd615a47caf891071bc78c79e84826f54c322f7` |
| d0_attribution_public_f2_fit_bootstrap.csv | `1a1aaa41c7cb1c9f850b38bca809c2d535c06d8ea573666f6871f648ec0a6730` |
| eegmmidb_contract.csv | `ae7a17816c0cfc96742e706ab834629c4077eaf6e50d46e1ddcd21c30507b862` |
| eegmmidb_fit.csv | `be165b642342109fe5cf90d1c724989a2493674003842e8c23a6ba676dc45e44` |
| eegmmidb_quiet_risk.csv | `1f806a975053d3d3e5cf7dee94a5c2df3c49278f53d355ae984b70dada7117e5` |
| eegmmidb_events.csv | `b765804e9b50b382352f38312b01be07b3499b0c9b6a88e37798c8fef634df6a` |
| d2_hapt_events.csv | `7debfd857e6ef91a906e3e6256388de196a62fce8b667005659bd4c19b12847d` |
| d2_hapt_quiet.csv | `1646b704245b7f86b9e2955a0b0e566c1ad80dd234e90c94c36133c50da88b25` |
| d2_hai_events.csv | `920dca22b0e551cc7ab5faa640c112611d9a3f22b81bc5e460b263bac32cad66` |
| d2_hai_quiet.csv | `407a061357e50cdc9b1bbcccac49d7b0cf37b89aa0634ead3e6e70590071caaa` |
| d0_expanded/d0_contract.csv | `3718a75b86251f5b3077508d6359f2e0ed53fe1ddcbaedcb13acc24e37fffcd2` |
| d0_expanded/d0_public_f1_like_garch_t.csv | `ee068b3fd2fce1aaad1b7b1cc2074a48347652751a1098118eceffd02b5ac509` |
| d0_expanded/d0_public_f2_fit_bootstrap.csv | `7ad989729831fe0166c2c1f8568a35f1bcf84bb364c7cc2cfb1f4bd34afed240` |
| d0_expanded/d0_attribution_public_f1_like_garch_t.csv | `263905b8c153de9cc67ad18759909840430f62d77c17f96bb5631581990320b3` |
| d0_expanded/d0_attribution_public_f2_fit_bootstrap.csv | `0a40282db949af2ed808f0644937dd735fb5c224f475ebb30d468ae36b6d4670` |

The D1 scientific worker exited 0. The whole fixed EEG cache was processed. Twelve tests covered the EEG and shared continuous contracts. The aggregate audit reconciled subject and pooled counts and checked threshold invariance and exposure.

## Errors and Dead Ends

The orchestration shell logged `id: unrecognized option '--arg'` after all five D0 exports and exited 1. The source script had been updated while that shell was running. The receipt is preserved. The local worker now replaces its shell with the Python process for scientific runs.

## Current State

The TUI wake probe delivered its receipt. All 72 declared EEG runs passed cache verification. The scientific scorer evaluated 36 CAL/HOLD/EVAL runs. The D2 HAPT/HAI worker exited 0 and its aggregate accounting passed audit. The D0 extension exited 0 with 756 event/risk rows and 64 attribution rows per source. E1 independently verified 60 new R03 recordings and remains unscored. The E0 spectral Claude mission is active and the angular finance brief is ready. The initial incomplete checkpoint remains part of branch history.

## Vigilance Points

The pilot uses public simulated or FIT-resampled paths. Nuisance-calibrated location and clean-calibrated any-change endpoints have different risk interpretations. Preserve subject and run grouping for EEG.

## Recommendations

Use the clipped location arm as the reference for further location comparisons. Carry the independent NORM and CAL roles into any transfer.
