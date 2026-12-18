# JEPA-Cond development handover

## Context

`JEPA_COND_DEV_20261218` ran from `09bbcfb0ad24bb2c8adb54767673c3206d63d1da` under the signed development authorization. All results are `EXPLORATORY_NOT_CONFIRMATORY`. **`FINAL_GO_ABSENT`**. The DGPs were the two authorized fully synthetic financial families, with fresh TRAIN, DEV, CAL, HOLD and ALT keys. [Frozen design and provenance](../../../results/jepa_cond/JEPA_COND_DEV_20261218/design.json)

## Validated results

- **P0.** Replayed 30 archives, 576 Gaussian rows, 5,784 financial rows and 18,156 paired rows. Verified 58 checkpoint identities. The sampled historical CPU and L4 scan agreement had maximum absolute score error `2.66e-15`. The audit JSON identifies hashed local archives and records unreplayed items. [P0 report](P0_LOCAL_REPLAY.md)
- **P1.** Completed the full bounded grid and independently reproduced 558 event rows and 2,062 paired contrasts. The four generator-panel combinations gave zero informative cells under the registered gate. F1's fixed map reached 7.5684% HOLD risk on panel 1. F2's highest eligible intermediate-intensity recall was 8.3496%. [P1 report](../../../results/jepa_cond/JEPA_COND_DEV_20261218/P1_POWER_ORACLES.md) · [SHA-256 and independent audit](../../../results/jepa_cond/JEPA_COND_DEV_20261218/p1_replay_audit.json)
- **P2.** All 48 fits completed and both seeds were retained. All 16 repair/seed/stratum comparisons failed at least one DEV criterion. The greatest relative common-target MSE gain was 1.304%, below the 2% requirement. [P2 report and hashes](../../../results/jepa_cond/JEPA_COND_DEV_20261218/P2_MASK_REPAIR.md)
- **P3.** The causal model, calibration interfaces, training driver and evaluation path are implemented and covered by deterministic tests. The executable gate rejected P3 before any training or compute profiling. Prediction QML, nuisance alerts and paired neural location outcomes are `NOT_RUN_P1_GATE`. [P3 report](../../../results/jepa_cond/JEPA_COND_DEV_20261218/P3_CONDITIONAL_DEV.md)

## Errors and dead ends

Two initial Claude Code launches failed on an expired first-party OAuth session. After reauthentication, C2 completed and C1's last authorized attempt stopped on a process-wide file-size limit. The launcher now caps its captured streams separately. P0 initially treated an attention teacher anchor as an eight-coordinate latent. The corrected audit reads the pinned target-token width. P0 also resolved a transcription discrepancy between the independent Gaussian F1 arithmetic and the review narrative. All failed attempts remain accounted for.

## Current state

One L4 job ran at a time. P1 used 1,062.18 elapsed seconds on the L4. P2 used 101.37 CPU seconds with one worker. Including replay, profiles, targeted tests and audit, the campaign used about 0.35 CPU core-hours and was charged about 0.31 L4 hours. The private resource ledger contains exact commands, environment, attempt status and local task receipts. [Local resource ledger](../../../logs/jepa_cond/resource_ledger.json)

The final targeted suite passed 36 tests. Static lint and diff checks cover the proposed worktree change. The old worktree and baseline ref remain intact. The Git index is empty for this change and publication remains outside the granted development scope. Proposed anonymized commit subject is `feat(jepa-cond): record bounded development diagnostics`.

## Vigilance points

- P0 array order is supported by source and numerical replay. Full historical financial score streams and serialized path IDs were unavailable.
- The P1 score uses Gaussian working moments for Student and finite donor data. Privileged covariance, shift direction and onset each have an explicit access label. Rank calibration addresses a finite horizon. The P2 sensitivity proxy and P1 intensity carry no true-KL interpretation for these generators.
- P3 matched attribution requires measured work and paired DEV results for the same head and fit objects. Equal update counts alone did not establish that condition in this campaign. The current gate prevents those runs.

## Recommendations

Record the three review dispositions under the current design. A reconsideration of the fixed-map risk rule, registered intensity grid or neural schedule would require a new scientific decision. [R0](R0/DECISION_PACKET.md) · [R1](R1/DECISION_PACKET.md) · [R2](R2/DECISION_PACKET.md)
