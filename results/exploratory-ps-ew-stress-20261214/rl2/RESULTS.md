COMPLETE

EXPLORATORY_SEMI_NATIVE_MEAN_SHIFT_ONLY

R08 RL2. 10 of 10 empirical backgrounds completed in chronological order. 160 distinct injected trajectories and 1120 injected cell-trajectory pairs. The 10 controls add 70 usable control cell-trajectories. SPY remains UNAVAILABLE.

Stress design ID: e6ecfae9fa3f2d35ca5844613310a8faa90e8ca84c2492154c8bc4124082a96e. All 70 usable controls matched the parent scores and first alarms.

## Target contrast

TAIL, J = 0.25, PC2_21, H = 125 sessions.
Differences are INFO loss minus comparator loss. Sign means are taken within folds.

| Comparator | Population | Folds | Mean | Median | Min | Max |
|---|---|---:|---:|---:|---:|---:|
| PREFIX | ALL_FOLDS | 10 | -12.35 | -11.75 | -27 | 2 |
| PREFIX | COMMON_RISK | 9 | -13.722222 | -12 | -27 | 2 |
| FULL20 | ALL_FOLDS | 10 | 4.3 | 1 | -11.5 | 22 |
| FULL20 | COMMON_RISK | 9 | 4.7777778 | 1 | -11.5 | 22 |

SCENARIO_RESULTS.csv records both signs, horizons 125 and 60, pretriggers, censoring, detection lag and differences from the no-shift control. SCENARIO_SUMMARY.csv covers every family, intensity, cell and horizon. PAIRED_CONTRASTS.csv contains sign, fold and summary rows for the control and within-PC-set contrasts. Common-risk summaries use only the control first alarms before each pseudo-onset. Each complete fold contains the binary score cube, its index, CAL maxima and seals. LOCAL contains private FIT bases.

The ten native backgrounds are reused and may depend on one another. The intensity J is a FIT Mahalanobis quantity and a Gaussian proxy. Results are descriptive and conditional on the backgrounds and their FITs. They estimate operational loss following a known translation in this stress. They give no native FPR, no supervised concept-drift evidence, no causal gain on real turning points and no official qualification. No p-values or independence-based confidence intervals were calculated.
