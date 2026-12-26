# L15 offline score-probe capacity

The quadratic rung improved the held-out objective over the linear rung for all six views. On RAW64 it reached 0.707668 of the evaluation full-information estimate, versus 1.006171 for the analytic XY identity on the same evaluation rows. RAW64 provides X to the fitted probe. The remaining gap measures the fitted probe's performance, including its finite training sample and restricted class.

The pilot uses linear world 101, initialization 0, with fixed L05/L13 representation states verified through L12. It uses 8,192 training rows from DIAG replicate 80000 and 8,192 independent evaluation rows from replicate 80001 under the existing null label law. Each fitted probe conditions on the frozen representation and observed label. The label-specific intercept-only, linear ridge and quadratic ridge fits are sealed before evaluation. Both ridge rungs use penalty 0.01 and training-only scaling.

| View | Intercept | Linear | Quadratic | Quadratic minus linear, raw objective ± SEM |
|---|---:|---:|---:|---:|
| JEPA8 | 0.241282 | 0.335989 | 0.634325 | 0.012453 ± 0.000364 |
| Shuffled JEPA8 | 0.241282 | 0.254961 | 0.618083 | 0.015157 ± 0.000398 |
| Reconstruction8 | 0.241282 | 0.332432 | 0.621397 | 0.012062 ± 0.000366 |
| Frozen random8 | 0.241282 | 0.250550 | 0.610412 | 0.015021 ± 0.000396 |
| Raw-input PCA8 | 0.241282 | 0.250811 | 0.589687 | 0.014145 ± 0.000388 |
| RAW64 | 0.241282 | 0.244189 | 0.707668 | 0.019346 ± 0.000533 |

The three rung columns divide the held-out signed objective by the full-information estimate. The analytic label-only plug-in is 0.239746 on that scale. The full-information denominator is 0.041740. The XY identity uses the exact local score and averages its square, so the finite-sample ratio can exceed one. The fitted objective retains both signs. The displayed SEM is for paired raw objective differences on independent evaluation rows, conditional on the fitted probes and fixed generator design, with design effect 1.

The 8-dimensional quadratic fits have 90 coefficients across the two labels, and RAW64 has 4,290. Its in-sample raw objective is 0.038480 and its evaluation raw objective is 0.029538. The comparison covers one world, a single local label path and fixed probe classes. These are offline predictive diagnostics of the local score.

The [aggregate](W101_LINEAR.csv) records both split identities, signed estimates, conditional SEMs and both analytic controls. The [producer](../../experiments/dec26_l4_l15.py) derives the local score from the generator's null law and freezes all probes before drawing evaluation rows.
