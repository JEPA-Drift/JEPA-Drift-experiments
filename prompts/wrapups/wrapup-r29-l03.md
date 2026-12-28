# R29-L03 frozen normal-score baseline

## Context

R29-L03 compares raw and TRAIN-only normal-score PCA4/8 with matched neural controls and a privileged inverse-map reference in paired W101 linear and NONLINEAR_SHARED cells. The primary comparisons use one mean target and one shared-covariance target at a 64-tick duration.

## Validated Results

Claude Code used effective `claude-opus-5-6` for the experiment, tests and correction. The corrected focused suite passed 28 tests in 99.91 seconds. It covers disjoint roles, the fixed calibration policy, matched contrasts, saturation denominators, fit lineage and ordinary, degenerate and invalid paired intervals. The experiment SHA-256 is `e6e2634e86fc52762fa0c4a7b3de78a5f574297604a9225d7cc06a41eda825ce`. The test SHA-256 is `07538c3cb8ed8a10ed5497ce8b3ff84b1dc074765cb540e9a3eda1b7a4523f0d`. The normal-score helper, its tests and READY match IA commit `9642de4c55a547148a09eff5caaff22dc06dd2ee` byte for byte.

The final audit matched 18 CAL cuts, 36 HOLD cells, 72 ALT partitions and 144 saved ALT first-hit paths. It recomputed all 12 nonlinear loss contrasts from paired hits and verified 3,456 saturation rows. For the nonlinear mean target, normal-score minus raw PCA8 useful loss is +5.93 ticks [2.73, 9.13] in CLEAN and +5.74 [1.78, 9.71] in X2. The JEPA8 residual against normal-score PCA8 is −15.14 [−21.11, −9.17] and −17.18 [−25.51, −8.85] at 36/1 and 39/47 HOLD alarms out of 1,024. The final ALT CSV SHA-256 is `71a679a1b7b3ec3ab69d8ea531167c2d3f10b6d522136ca2a97018938ee26446`, HOLD CSV SHA-256 is `112ea24d7e5f846e80f13cedd730890415f2f01fc260e7706748019f983c6a3a` and SATURATION CSV SHA-256 is `aca86a64c2f961be5fcc1cb652c2139d498dd78f57c00848f3f3361f24197cbe`.

## Errors and Dead Ends

The initial implementation treated a missing interval bound as evidence and assigned a finding when the residual interval included zero. The correction retains the paired results and interval states for interpretation beside attained HOLD risks. Three warnings concern the project's explicit round-trip CSV parser option.

## Current State

All five W101 linear states and all five states from the single authorized matching nonlinear fit agree with the pilot and lock. The nonlinear training job took 94.13 seconds. The final job ran on source `04a3b76989934f6474ccf0d4b8a76c3eb91a6f7a` and took 342.11 seconds wall time. The small public artifacts are under `results/dec28_l4_r29_l03/`. Weights, fit CSV and score paths remain private. The manuscript also records the R29-L09 financial deployment boundary from the accepted readiness and D3 preparation reports.

## Vigilance Points

The nonlinear pilot table SHA-256 is `2e2bd5f6613fcb6aed086c3fe64e44de0d637601324cd8f071ebcd6a04b95938`. The CLEAN covariance difference between the two PCA8 baselines is degenerate with no interval, and all X2 covariance useful-loss intervals include zero. The shuffled-target and width-unmatched PCA4 controls constrain any interpretation of learned predictive structure. Financial transfer remains blocked.

## Recommendations

Interpret the raw gap, residual against normal-score PCA and baseline change beside both attained risks. Keep the conclusion within this paired world and operating policy.
