# R29-L06 locked operating-point frontier

## Context

R29-L06 follows the prespecified JEPA8 odd-versus-tangent question and a matched reconstruction8 comparison. Selection uses the R29-L01 DEV geometry and F28's exploratory controls. The fixed screen reuses the W101 I0 mean episode and frozen fits. The primary nominal level is 0.05, with 0.025 secondary and 0.01 and 0.10 descriptive. One fresh CAL pass supplies all levels.

## Validated Results

Claude Code used effective `claude-opus-5-6` for the experiment and tests. The scoped suite passed 18 tests in 11.50 seconds. The tests cover the two contrasts and four arms, disjoint role keys, one CAL pass, cut verification before HOLD and ALT, paired outcomes and preservation of adverse contrasts. Experiment SHA-256 `a0439ab5f87c2f3d152d9d8846eb9680d1cc492c188842fd1aac4ef7fe23912b`. Test SHA-256 `4bce9169ec02a7dfab9de9c9e54a7e2071536225eaac8992b4d0110886cef23d`.

The final run took 265.24 seconds wall time. The audit matched 16 CAL ranks, 32 HOLD cells, 32 ALT partitions, paired contrasts and both JEPA score samples across the grid. At primary 0.05, odd/tangent JEPA8 HOLD counts were 154/194 CLEAN and 167/190 X2. Paired useful-loss differences were +5.55 ticks [1.05, 10.06] CLEAN and −3.28 [−7.54, 0.98] X2. `HOLD.csv` SHA-256 `67d2ebc8ad55c38eb653bb57585efba20a536b93e0f6421988dd4d8812943dea`. `ALT.csv` SHA-256 `8d23b25eb148a64324d4546f3d729fa1de7e0906c86af48bb19696115efaa23d`.

## Errors and Dead Ends

The focused suite emitted two Pandas deprecation warnings for explicit `float_precision="round_trip"`. The parser setting follows the project ingestion contract.

## Current State

The fixed DEV profile projected 263.0 seconds. The audited final job ran under `cdf55192a02de0aa36eca59d63b5276a0f31388a`. The risk, outcome and cost aggregates are in `results/dec28_l4_r29_l06/`. Private score arrays and frozen R29-L01 tangents stay local to L4.

## Vigilance Points

The final plan uses 2,048 CAL, 4,096 HOLD and 256 ALT bases per condition, subject to the bounded DEV profile. Report attained CLEAN and X2 risk and their maximum. No final-cohort threshold adjustment or level selection is admissible. Historical F28-L02 promotion decisions remain in their original scope. Financial transfer remains blocked.

## Recommendations

Retain the risk reversal relative to R29-L02 and the condition-specific JEPA8 trade-off. Leave equal-population-risk ordering unresolved and keep all four levels in their prespecified roles.
