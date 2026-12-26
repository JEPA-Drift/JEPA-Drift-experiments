# L4-RISK common calibration target

At a common nominal 5% calibration target, JEPA had lower capped loss than reconstruction for the strong mean shift in both conditions. For the strong covariance shift under private-scale nuisance, the ordering reversed and JEPA had lower attained HOLD risk. The attained risks also differed sharply on CLEAN. The experiment leaves equal-risk dominance unresolved in this frozen linear world. Against shuffled targets, JEPA had lower capped loss in all four cases, with attained risks reported beside each result.

The four fixed eight-dimensional views use world 101 and initialization 0. JEPA, reconstruction and shuffled JEPA use epoch-40 L13 encoder states and TOKEN_PCA8. PCA8 is fit in input space. The strong mean shift uses MEAN_BANK and the strong covariance shift uses SECOND_MOMENT_BANK. In each bank and view, the deployment cutoff is the maximum of the CLEAN and PRIVATE_SCALE_X2 component cutoffs, computed from the same 2,048 fresh CAL paths at rank level 102/2,049. The NORM reference uses 4,096 independent rows. The cutoff is sealed before the 4,096 HOLD null paths and 256 ALT paths per target are drawn. Each pair uses common base innovations within its role and target.

## Attained risk and first hits

HOLD alarms are out of 4,096. ALT prealarms and useful first hits are out of 256. Capped loss is in ticks, with the full cost of 125 ticks for a prealarm, late alarm or miss.

| Target | Condition | View | HOLD alarms | ALT prealarms | ALT useful | ALT mean loss |
|---|---|---|---:|---:|---:|---:|
| Mean | CLEAN | JEPA | 12 | 0 | 51 | 111.660 |
| Mean | CLEAN | Reconstruction | 0 | 0 | 2 | 124.527 |
| Mean | CLEAN | Shuffled JEPA | 4 | 0 | 19 | 120.074 |
| Mean | CLEAN | PCA8 | 0 | 0 | 0 | 125.000 |
| Mean | PRIVATE_SCALE_X2 | JEPA | 175 | 0 | 148 | 83.652 |
| Mean | PRIVATE_SCALE_X2 | Reconstruction | 193 | 0 | 60 | 110.094 |
| Mean | PRIVATE_SCALE_X2 | Shuffled JEPA | 193 | 0 | 63 | 108.766 |
| Mean | PRIVATE_SCALE_X2 | PCA8 | 217 | 0 | 3 | 124.254 |
| Covariance | CLEAN | JEPA | 198 | 1 | 58 | 111.047 |
| Covariance | CLEAN | Reconstruction | 0 | 0 | 2 | 124.484 |
| Covariance | CLEAN | Shuffled JEPA | 0 | 0 | 0 | 125.000 |
| Covariance | CLEAN | PCA8 | 0 | 0 | 0 | 125.000 |
| Covariance | PRIVATE_SCALE_X2 | JEPA | 83 | 1 | 55 | 110.910 |
| Covariance | PRIVATE_SCALE_X2 | Reconstruction | 210 | 0 | 136 | 90.328 |
| Covariance | PRIVATE_SCALE_X2 | Shuffled JEPA | 191 | 0 | 33 | 118.328 |
| Covariance | PRIVATE_SCALE_X2 | PCA8 | 212 | 0 | 24 | 119.117 |

## Paired capped loss

Differences are JEPA minus control. Pointwise 95% intervals condition on the frozen fits, the selected bank and the realized CAL panel. Conditions and targets share base innovations and are read separately.

| Target | Condition | Versus reconstruction | Versus shuffled JEPA |
|---|---|---:|---:|
| Mean | CLEAN | −12.867 [−16.194, −9.541] | −8.414 [−11.348, −5.480] |
| Mean | PRIVATE_SCALE_X2 | −26.441 [−30.687, −22.196] | −25.113 [−29.656, −20.570] |
| Covariance | CLEAN | −13.438 [−17.092, −9.783] | −13.953 [−17.663, −10.243] |
| Covariance | PRIVATE_SCALE_X2 | +20.582 [+15.262, +25.902] | −7.418 [−11.470, −3.366] |

For PRIVATE_SCALE_X2 mean, the paired HOLD difference versus reconstruction is −0.439 percentage points [−1.322, +0.443]. The loss and risk point estimates favor JEPA under that declared deployment and target. For PRIVATE_SCALE_X2 covariance, the paired HOLD difference is −3.101 percentage points [−3.911, −2.290]. Higher useful recall for reconstruction in that cell occurs with more HOLD alarms. On CLEAN covariance, JEPA has 198 alarms while both controls have zero on these 4,096 paths. Equal nominal alpha and the realized counts leave population risk equivalence unestablished. We retain all operating points and proceed to temporal calibration without adding fits for this heterogeneous result.

The [84-row aggregate](W101_LINEAR.csv) has SHA-256 `eb08b77001b1625b4c6438e0adb9aa0007a3c2ca99fe06d361c38a49127a03b0`. It links the [69,632 synthetic base first hits](W101_LINEAR_BASES.csv), SHA-256 `3a737a543c627b55a67fbac51b2667de1b6b6b0f21c1a6a0edb13088a20d9d4d`. The [producer](../../experiments/dec26_l4_risk.py) and [tests](../../tests/test_dec26_l4_risk.py) were delivered by Claude Code with effective `claude-opus-5-6`.
