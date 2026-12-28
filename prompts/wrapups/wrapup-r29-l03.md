# R29-L03 frozen normal-score baseline

## Context

R29-L03 compares raw and TRAIN-only normal-score PCA4/8 with matched neural controls and a privileged inverse-map reference in paired W101 linear and NONLINEAR_SHARED cells. The primary comparisons use one mean target and one shared-covariance target at a 64-tick duration.

## Validated Results

Claude Code used effective `claude-opus-5-6` for the experiment, tests and correction. The corrected focused suite passed 28 tests in 99.91 seconds. It covers disjoint roles, the fixed calibration policy, matched contrasts, saturation denominators, fit lineage and ordinary, degenerate and invalid paired intervals. The experiment SHA-256 is `e6e2634e86fc52762fa0c4a7b3de78a5f574297604a9225d7cc06a41eda825ce`. The test SHA-256 is `07538c3cb8ed8a10ed5497ce8b3ff84b1dc074765cb540e9a3eda1b7a4523f0d`. The normal-score helper, its tests and READY match IA commit `9642de4c55a547148a09eff5caaff22dc06dd2ee` byte for byte.

## Errors and Dead Ends

The initial implementation treated a missing interval bound as evidence and assigned a finding when the residual interval included zero. The correction retains the paired results and interval states for interpretation beside attained HOLD risks. Three warnings concern the project's explicit round-trip CSV parser option.

## Current State

The scoped tests used synthetic fixtures. The W101 linear epoch-40 archive is available for lineage verification. The original matching nonlinear pilot retained its aggregate CSV. The search of the retained campaign manifests found no matching nonlinear W101 I0 checkpoint.

## Vigilance Points

The nonlinear pilot table SHA-256 is `2e2bd5f6613fcb6aed086c3fe64e44de0d637601324cd8f071ebcd6a04b95938`. One fixed epoch-40 fit is admissible if the matching states are absent. Admit the DEV and final roles only after verifying the stored states against the pilot lineage. Keep weights and score paths local. Financial transfer remains blocked.

## Recommendations

Compare the raw gap, residual against normal-score PCA and baseline change beside both attained risks. Preserve the uncertainty of each contrast and keep the conclusion within this paired world.
