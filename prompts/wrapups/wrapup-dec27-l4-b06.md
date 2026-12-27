# B06 regime calibration wrap-up

## Context

The B03 amendment sets JEPA8, reconstruction8, shuffled-label JEPA8 and PCA8 as the primary B06 views. The diagnostic applies matched-regime and composite cutoffs to common scores on fresh paired cohorts.

## Validated Results

B06-K and its four-view correction were authored by effective Claude Opus 5.6. Patch SHA-256 digests are `71546c41f4ee684445cf2f1f9bfcf9d28f729674f631e986e10e2c4e109a2d08` and `28b96bd2e8b4d210e664d01253c23b50cebb8c36ee4d7d3221d08542755b5a89`. Pyflakes and 23 focused tests passed on the combined delivery. The prospective seal covers 36 cutoffs across four views, three detectors and three cutoff readings.

## Errors and Dead Ends

The initial three-view delivery required a scoped fourth-view correction before production cohort generation.

## Current State

Source and tests are ready for the first fresh CAL cohort. Outcome tables are pending.

## Vigilance Points

The two CAL strata must share the paired keys and prefix. Publish the CAL seal before HOLD, then publish the attained HOLD risks before ALT.

## Recommendations

Report matched-regime calibration as a diagnostic alongside the composite policy and retain every view and detector cell.
