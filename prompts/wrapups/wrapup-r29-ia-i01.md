# R29-I01 wrapup

## Context

The K20 synthetic pilot tested the unchanged F28-I13 identity, diagonal and full LR-JS scores under a noncommuting covariance stress. Two independent FITs and separate DEV-null, CAL, HOLD and ALT roles were used.

## Validated Results

The off-diagonal change shares after causal RMS were 0.941519 and 0.961077. The principal full-minus-diagonal 125-tick loss contrast for the low-variance direction was −1.566 days [−2.957, −0.175] and −1.949 days [−3.474, −0.425]. Both high-variance pointwise intervals included zero for that endpoint. The final status SHA-256 is `e2da8a434de7510c76467290b12d3d477e95a6561f79386ee4778ebe68b46c5f`. [Report](../../docs/sections/dec28_ia_r29_i01.md) [Artifacts](../../results/r29_ia/i01/)

## Errors and Dead Ends

The initial pilot callback was interrupted before acknowledgement. Its bounded redelivery recovered the same completed output. The original source result needed one Opus test-only correction to use round-trip CSV reading. All 13 focused tests passed after correction.

## Current State

The audit matched 10 artifact hashes and 29 source hashes, checked calibration before HOLD and ALT, reconciled 24 outcome cells and 162 paired rows, and checked 24 sampled score paths across eight bases. The pilot completed in 179.31 seconds with 220.06 MiB peak RSS. The runner SHA-256 is `e5013134e04417002bf82fe1fa7a0b4223648e82f1e92e803fa547fe58d99e1d`. [Runner](../../experiments/r29_ia_i01.py)

## Vigilance Points

The full and diagonal scores attained different HOLD risks in FIT 1. The principal 125-tick endpoint credits some after-offset alarms. Report useful recall and the 64-tick loss alongside it. The comparison is synthetic and positive-orientation only. `FINANCE_TRANSFER_BLOCKED` remains effective.

## Recommendations

Carry the scoped finding into the manuscript with both FITs, the high-variance uncertainty and the attained-risk difference. Proceed to the next authorized ready task under the existing campaign deadlines.
