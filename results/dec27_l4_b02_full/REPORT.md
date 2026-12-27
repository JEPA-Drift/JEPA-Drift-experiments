# B02 | Full whitening under diagonal Page

The fixed two-view follow-up uses raw JEPA8 and PCA8 on the same fresh parity cohorts. It applies the historical diagonal transformation and the existing B02 symmetric whitener, each fitted on fresh NORM. Both geometries use the same diagonal LR-JS Page kernel and fixed clock. Both report matched-regime and composite policies at nominal 5%. The historical B03 summaries remain the primary published preprocessing record.

## Sealed calibration

The base-any cutoff ranks 512 independent maxima in each CAL stratum, one maximum across both reflected signs per base. All four transforms retain eight active coordinates. The FULL whiteners use fixed 0.05 shrinkage, an eigenvalue floor of `1e-8` and an identity discrepancy below `3e-15` for the whitened shrunk correlation. Neither transform reaches the floor.

| View | Geometry | CLEAN cutoff | Composite cutoff | Composite-to-CLEAN multiplier |
|---|---|---:|---:|---:|
| JEPA8 | Diagonal | 5.582 | 55.881 | 10.01 |
| JEPA8 | Full | 5.533 | 57.173 | 10.33 |
| PCA8 | Diagonal | 5.361 | 8.375 | 1.56 |
| PCA8 | Full | 5.425 | 8.405 | 1.55 |

The DIAGONAL cutoffs reproduce the published parity base-any controls. FULL whitening leaves the high JEPA nuisance inflation present on this calibration panel. The separate HOLD and ALT phases determine the attained risks and detection outcomes.

[CAL seal](SEAL.json) body SHA-256 `e17b398954f07156672795ab9fb9a916b14d6afb4c9669465d5b008bfbd5647b`. File SHA-256 `852c2caff33a5f8497482031a00d1920ab178c357d2e3c603999a832acf255f6`. Source in `experiments/dec27_l4_b02_full.py`.
