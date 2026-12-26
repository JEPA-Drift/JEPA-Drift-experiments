# L4 unexpected mask switches

## Context

L09 reuses both L08 masks and the frozen MEAN arms with a fixed or concealed within-path mask onset. It evaluates inherited and composite CAL thresholds against the same continuous scores. Claude Code Opus 5.6 authored the runner and tests.

## Validated Results

Each production table has 19,560 complete rows. All 12 MEAN fits per cell match L08. Independent audits regenerated the fresh cohort and clock digests and checked the CAL cutoffs, paired prefixes, first hits, attained risks and paired loss outcomes. Sixteen focused tests and both CPU smokes passed. The [report](../../results/dec26_l4_time_varying_mask/REPORT.md) includes the aggregate hashes, all-arm risk and recall ranges, losses and JEPA alarm phases.

## Errors and Dead Ends

The inherited threshold reaches 100% HOLD risk in 13 masked comparisons at nominal alpha 0.05. Composite calibration lowers HOLD risk across all 32 masked comparisons and lowers useful recall in 30.

## Current State

Both production aggregates and the exact implementation are published on the exploratory branch. The aggregates retain the three nominal alpha levels and both thresholds' base first hits.

## Vigilance Points

Both transformations share one world, initialization and the clock rules. The fixed switch coincides with drift onset. The HOLD incidence and first-hit phases are necessary to interpret ALT recall. Attained risks differ across arms and policies.

## Recommendations

Continue with the shared-latent Bayes benchmark. Separate the observed-data conditional probability and the privileged latent risk.
