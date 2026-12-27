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

## HOLD risks

The base-any counts below are alarms out of 1,024 independent paired bases per regime. Every diagonal arm reproduces the corresponding published parity raw control.

| View | Geometry | CLEAN known regime | CLEAN composite | PRIVATE_SCALE_X2 known regime | PRIVATE_SCALE_X2 composite |
|---|---|---:|---:|---:|---:|
| JEPA8 | Diagonal | 67 | 0 | 54 | 54 |
| JEPA8 | Full | 67 | 0 | 58 | 58 |
| PCA8 | Diagonal | 54 | 5 | 52 | 52 |
| PCA8 | Full | 47 | 4 | 53 | 53 |

[HOLD.csv](HOLD.csv) contains all 16 arms and 16 contrasts, both base-any and sign-mean risks, and the published parity HOLD digest. SHA-256 `d09fa098beeffa3630029ef0caa890adb1df07fa90e0acf12be6001af40297a9`.

## ALT detection

The two persistent-MEAN ALT regimes share 128 independent paired bases. Positive full-minus-diagonal loss means a higher capped loss with FULL.

| View | Regime | Known-regime loss change | Composite loss change |
|---|---|---:|---:|
| JEPA8 | CLEAN | −0.69 | 0.00 |
| JEPA8 | PRIVATE_SCALE_X2 | +0.01 | +0.01 |
| PCA8 | CLEAN | +0.22 | +0.14 |
| PCA8 | PRIVATE_SCALE_X2 | −0.36 | −0.36 |

For nuisance JEPA the composite change is +0.012 ticks with pointwise 95% interval [−0.001, 0.025], at 58 versus 54 HOLD alarms per 1,024 paired bases. The nuisance change for PCA is −0.359 ticks [−0.823, 0.104], at 53 versus 52 alarms. The bounded FULL transformation leaves the large JEPA cutoff inflation and capped nuisance loss materially intact on this panel. The separate parity comparison changes the codes by removing the even component and gives a larger difference on these same cohorts. Both studies remain conditional on their frozen thresholds and attained risks.

[ALT.csv](ALT.csv) contains the 16 arms, 24 paired contrasts and both verified HOLD readings. SHA-256 `a04bf088af2505454bc7741580f5c68dbdfe4d4ee42e4b26ee9349ebf3f4ff84`.
