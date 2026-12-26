# L4 known-mask paired interactions

## Context

L08 evaluates two preselected static masks on the paired L04 pilot cells. Four frozen neural arms and both readouts are screened at the fixed strong mean drift with fresh CAL, HOLD and ALT cohorts. Claude Code Opus 5.6 authored the runner and tests.

## Validated Results

Both aggregates contain 2,436 complete records. The eight complete-condition FIT identities in each cell match L04. The independent audit reproduced all 4,608 base interactions, all 72 summaries, first-hit classifications, headroom and the four attained HOLD risks per contrast. Twelve L08/S1 tests and both CPU smokes passed. The [report](../../results/dec26_l4_known_mask/REPORT.md) records the table digests and every comparison at nominal alpha 0.05.

## Errors and Dead Ends

The reduced CPU smokes had zero full-condition headroom and exercised explicit loss-cap accounting. The production comparisons have nonzero headroom, with as few as two bases in some cells.

## Current State

The two static-mask pilot aggregates, full and masked first hits and losses, attained risks and Opus source are published on the exploratory branch.

## Vigilance Points

Interactions change direction by transformation, readout, reference and mask. All contrasts share one world and initialization. Conditions have distinct attained risks even at the same nominal level.

## Recommendations

Evaluate unexpected missingness on a new paired bank with inherited and composite thresholds applied to the same causal score stream.
