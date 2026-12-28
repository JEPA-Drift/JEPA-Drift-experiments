# R29-L06 locked operating-point frontier

## Context

R29-L06 follows the prespecified JEPA8 odd-versus-tangent question and a matched reconstruction8 comparison. Selection uses the R29-L01 DEV geometry and F28's exploratory controls. The fixed screen reuses the W101 I0 mean episode and frozen fits. The primary nominal level is 0.05, with 0.025 secondary and 0.01 and 0.10 descriptive. One fresh CAL pass supplies all levels.

## Validated Results

Claude Code used effective `claude-opus-5-6` for the experiment and tests. The scoped suite passed 18 tests in 11.50 seconds. The tests cover the two contrasts and four arms, disjoint role keys, one CAL pass, cut verification before HOLD and ALT, paired outcomes and preservation of adverse contrasts. Experiment SHA-256 `a0439ab5f87c2f3d152d9d8846eb9680d1cc492c188842fd1aac4ef7fe23912b`. Test SHA-256 `4bce9169ec02a7dfab9de9c9e54a7e2071536225eaac8992b4d0110886cef23d`.

## Errors and Dead Ends

The focused suite emitted two Pandas deprecation warnings for explicit `float_precision="round_trip"`. The parser setting follows the project ingestion contract.

## Current State

The source is ready for the fixed W101 DEV profile. The final CAL, HOLD and ALT roles remain closed. The frozen R29-L01 tangent arrays stay local to L4.

## Vigilance Points

The final plan uses 2,048 CAL, 4,096 HOLD and 256 ALT bases per condition, subject to the bounded DEV profile. Report attained CLEAN and X2 risk and their maximum. No final-cohort threshold adjustment or level selection is admissible. Historical F28-L02 promotion decisions remain in their original scope. Financial transfer remains blocked.

## Recommendations

Audit the fixed CAL ranks and score-clock witnesses on DEV, then verify resource use before final evaluation. Interpret paired loss and recall at the observed operating points.
