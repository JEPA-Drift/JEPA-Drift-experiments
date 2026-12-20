# PCA robust next campaign checkpoint

## Context

Resumed the existing exploration from published checkpoint `4f1834b7d94f8259d358b4d2d13cbb706d20a103`. The admission cutoff is 2026-12-20 10:10 UTC and hard close is 10:46 UTC. The public D0 pilot is the scope of this publication.

## Validated Results

Five targeted tests passed. Each source exported 756 risk and detection rows and 64 attribution rows. A separate aggregate audit checked thresholds, cohort accounting, loss bounds, key uniqueness and matched attribution. The [report](../../results/pca_robust_next_8h/REPORT.md) records the scientific results and scope.

| Output | SHA-256 |
| --- | --- |
| d0_contract.csv | `b262aca8f20ec87f768d732826e235a40ade5408e759b7096351632bff6f70ed` |
| d0_public_f1_like_garch_t.csv | `68012ed288300f0ff1a6b18d42bd2c16d76e3f5e7572e15b1fe94a144e8b133b` |
| d0_public_f2_fit_bootstrap.csv | `96ef85e9bf25032b5e70a766a97f3f702c3f2d5c6dbb8e2659d0994a42b5ea83` |
| d0_attribution_public_f1_like_garch_t.csv | `9b2a38b9edee396428033f045bd615a47caf891071bc78c79e84826f54c322f7` |
| d0_attribution_public_f2_fit_bootstrap.csv | `1a1aaa41c7cb1c9f850b38bca809c2d535c06d8ea573666f6871f648ec0a6730` |

## Errors and Dead Ends

The orchestration shell logged `id: unrecognized option '--arg'` after all five D0 exports and exited 1. The source script had been updated while that shell was running. The receipt is preserved. The local worker now replaces its shell with the Python process for scientific runs.

## Current State

The TUI wake probe delivered its receipt. All 72 declared EEG recordings passed verification and the D1 implementation mission is active. Scoring and D2 are pending. The initial incomplete checkpoint remains part of branch history.

## Vigilance Points

The pilot uses public simulated or FIT-resampled paths. Nuisance-calibrated location and clean-calibrated any-change endpoints have different risk interpretations. Preserve subject and run grouping for EEG.

## Recommendations

Use the clipped location arm as the reference for further location comparisons. Carry the independent NORM and CAL roles into any transfer.
