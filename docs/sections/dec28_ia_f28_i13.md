# F28-I13 | Residual covariance after causal RMS

The full-minus-diagonal interaction in mean capped loss was **+0.086 day**, with pointwise 95% interval [−1.178, +1.349]. The full metric had a small capped-loss advantage in each frame at the attained risks. The rotation contrast leaves its effect unresolved.

## Frozen design and geometry

The K20 pilot fixes one 4,096-day Gaussian FIT, one causal RMS policy from F28-I03 and three unchanged LR-JS Page metrics. Four raw coordinate pairs have correlation +0.65. The rotation negates one coordinate in each pair from day 126, changing their correlation to −0.65 while preserving the marginal variances and raw spectrum. The reference keeps +0.65. All arms use the same normalized rows, with a frozen FIT center and no onset reset.

| Geometry stage | Diagonal change norm | Off-diagonal change norm |
|---|---:|---:|
| Raw | 0.000 | 3.677 |
| After the frozen static map | 7.159 | 0.478 |
| After causal RMS and the static map | 7.600 | 1.013 |

The last row averages conditional covariance changes over the same CAL paths and days 126–189. The sign flip permutes the population eigenvalues in a common eigenbasis. The fitted map converts most of the raw change into diagonal variation. This design provides limited evidence about a large residual off-diagonal change after preprocessing. The common raw mean shift has norm 0.668047 in both frames. Raw daily Gaussian KL is 0.267221 in reference and 0.304707 in rotation, with 64-day totals 17.102124 and 19.501219. The scored mean delivered shift is about 0.7311 in frozen FIT units in both frames. [Design](../../results/dec28_ia/f28_i13_residual_covariance_pilot/DESIGN.json) [Geometry](../../results/dec28_ia/f28_i13_residual_covariance_pilot/GEOMETRY.csv) [Information](../../results/dec28_ia/f28_i13_residual_covariance_pilot/INFORMATION.csv) [Delivered shift](../../results/dec28_ia/f28_i13_residual_covariance_pilot/DELIVERED.csv)

## Attained risk and detection

| Frame | Metric | HOLD alarms / 1,024 | HOLD prealarms | ALT useful + / −, each out of 128 | ALT prealarms / 256 | Mean capped loss / mean useful delay, days |
|---|---|---:|---:|---:|---:|---:|
| Reference | Identity | 35 | 4 | 75 / 79 | 0 | 53.35 / 46.29 |
| Reference | Diagonal | 35 | 5 | 75 / 79 | 0 | 53.43 / 46.43 |
| Reference | Full | 37 | 6 | 75 / 77 | 2 | 53.07 / 45.59 |
| Rotation | Identity | 42 | 0 | 8 / 13 | 0 | 63.07 / 52.71 |
| Rotation | Diagonal | 40 | 0 | 41 / 40 | 0 | 55.07 / 35.79 |
| Rotation | Full | 51 | 0 | 35 / 36 | 0 | 54.80 / 30.83 |

Each frame and score has its own strict rank-488 CAL cutoff from 512 null bases. HOLD uses 1,024 fresh bases. Both signed ALT paths share each of 128 bases. Scores begin on day 65, with useful first hits on days 126–189. Prealarms, late alarms and misses incur the 64-day cap. The full-minus-diagonal capped-loss differences are −0.359 days [−0.920, +0.201] in reference and −0.273 days [−1.537, +0.990] in rotation. Under rotation, full improves mean delay conditional on useful hits and records ten fewer useful hits than diagonal. The recall interaction is −3.125 percentage points [−7.300, +1.050]. These pointwise intervals condition on this FIT, direction and calibration. The full and diagonal risks, hold strata and conditional-delay denominators remain separate. [CAL](../../results/dec28_ia/f28_i13_residual_covariance_pilot/CALIBRATION.csv) [HOLD](../../results/dec28_ia/f28_i13_residual_covariance_pilot/HOLD.csv) [Signed outcomes](../../results/dec28_ia/f28_i13_residual_covariance_pilot/OUTCOMES.csv) [Paired contrasts](../../results/dec28_ia/f28_i13_residual_covariance_pilot/PAIRED.csv)

The reviewed profile projected 60.805 seconds. Independent pilot wall time was 62.02 seconds and peak RSS was 327,912 KiB. Calibration and both null panels were sealed before ALT. The review matched all 18 ALT and 81 paired ALT aggregates to their counts, losses and attained risks. The bounded K20 design is complete. [DEV profile](../../results/dec28_ia/f28_i13_residual_covariance_profile/) [Pre-ALT seal](../../results/dec28_ia/f28_i13_residual_covariance_pilot/SEAL.json)
