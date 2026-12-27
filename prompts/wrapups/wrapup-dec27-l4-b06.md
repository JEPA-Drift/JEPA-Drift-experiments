# B06 regime calibration wrap-up

## Context

The B03 amendment sets JEPA8, reconstruction8, shuffled-label JEPA8 and PCA8 as the primary B06 views. The diagnostic applies matched-regime and composite cutoffs to common scores on fresh paired cohorts.

## Validated Results

B06-K and its four-view correction were authored by effective Claude Opus 5.6. Patch SHA-256 digests are `71546c41f4ee684445cf2f1f9bfcf9d28f729674f631e986e10e2c4e109a2d08` and `28b96bd2e8b4d210e664d01253c23b50cebb8c36ee4d7d3221d08542755b5a89`. Pyflakes and 23 focused tests passed on the combined delivery. Both CAL strata contain 2,048 paired bases and share the raw and per-view code prefixes. The 36-cutoff seal has body SHA-256 `3e4ee613d237ca24b22ed1f67781387140e6fb3b3645f5d9722d5f3737857808` and file SHA-256 `4344ea817517b19ed595a4c3dc326ce6c64ab544a47355be46ae2239bcbea5c2`. Independent sorted-maxima indexing reproduced the diagonal Page cutoffs for JEPA and PCA in both strata.

B06-R was authored by effective Claude Opus 5.6. Patch SHA-256 `5f71d148ccfe9ae823ac7f139d489cab052a52c4377bf4b20875644a658001a8`. Pyflakes and 60 focused tests passed. Tests cover a complete reduced four-view flow, common scores, the sealed 48 policy-specific arms, and the HOLD count and digest gates for ALT. Sixty-five warnings concern the Pandas round-trip option.

## Errors and Dead Ends

The initial three-view delivery required a scoped fourth-view correction before production cohort generation.

## Current State

Paired CAL is complete and sealed. Both 4,096-base HOLD caches are verified. The HOLD outcome computation is active at the published seal.

## Vigilance Points

The two CAL strata must share the paired keys and prefix. Publish the CAL seal before HOLD, then publish the attained HOLD risks before ALT.

## Recommendations

Report matched-regime calibration as a diagnostic alongside the composite policy and retain every view and detector cell.
