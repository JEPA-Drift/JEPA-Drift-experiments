# L4 primary risk synthesis

The prospective core covers three synthetic worlds (101–103), two initializations per world and both shared transformations. All twelve cells completed. The core uses the fixed epoch-40 and token-PCA protocol. Each estimate first averages the two initializations within its world and then gives each world equal weight. The 32 scenario keys retain the drift, KL level, detector bank and stratum. Each scenario contributes three nominal alarm levels and their attained HOLD risks. ALT useful recall excludes premature alarms, and capped loss retains them.

## First-hit ALT outcomes at nominal 5% risk

Each row covers 16 scenarios. Differences are JEPA minus the reference. The scenario counts describe the fixed grid, which shares cohorts across arms and settings. The loss reduction of five ticks and recall increase of ten percentage points are descriptive magnitudes.

| Shared transformation | Reference | Scenarios with lower / equal / higher loss | Loss down at least 5 ticks | Recall up at least 10 pp | Lower loss in all 3 worlds | Loss difference, ticks | Recall difference, pp | Attained HOLD risk difference, pp |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Linear | Reconstruction | 12 / 1 / 3 | 7 | 4 | 9 | −21.49 to +4.16 | −7.03 to +29.17 | −2.02 to +2.67 |
| Linear | Shuffled JEPA | 13 / 0 / 3 | 5 | 5 | 8 | −19.90 to +0.35 | −1.30 to +26.82 | −2.99 to +2.67 |
| Nonlinear | Reconstruction | 12 / 0 / 4 | 4 | 4 | 3 | −11.64 to +12.10 | −17.19 to +15.62 | +0.07 to +4.43 |
| Nonlinear | Shuffled JEPA | 16 / 0 / 0 | 11 | 7 | 11 | −24.31 to −1.23 | +1.82 to +33.07 | −1.69 to +4.56 |

At these nominal settings, the nonlinear JEPA arm reduces capped loss against its shuffled control in all 16 scenarios and in all three worlds for 11 scenarios. Against reconstruction it has four scenarios with greater loss and its attained HOLD risk is higher in every nonlinear scenario. Across the 16 settings per transformation, JEPA's attained HOLD risk ranges from 0.20% to 5.34% for linear and 1.50% to 5.14% for nonlinear. The corresponding ranges are 0.00% to 3.78% and 0.13% to 4.56% for reconstruction, and 0.00% to 5.79% and 0.00% to 4.82% for shuffled JEPA. This supports a setting-dependent benefit of learning the paired target. Equal-risk claims require matched attained risks, and the historical CK1 gate remains failed.

## Tables and figures

- [4,032 unit operating points](points.csv), [3,744 paired unit contrasts](contrasts.csv), and [864 synthesis rows](synthesis.csv). All summary rows cover three worlds and six world/init pairs. Unit-level risks, intervals and outcomes are retained alongside the world summaries.
- The [manifest](metadata.json) lists the SHA-256 digests of the tables and the twelve 823-row inputs. The world 101/init 0 pilot inputs were published with L03 ([linear](../dec26_l4_pilot/W101_I0_LINEAR.csv), [nonlinear](../dec26_l4_pilot/W101_I0_NONLINEAR.csv)). The other ten inputs are in [inputs](inputs/).
- The fixed strong-KL figures show observed HOLD risk against ALT useful recall and capped loss. Each set covers both transformations and both strata. Individual operating points are shown without interpolation. Mean drift and mean bank ([PNG](../../figures/dec26_l4_core/mean/curves.png), [PDF](../../figures/dec26_l4_core/mean/curves.pdf), [manifest](../../figures/dec26_l4_core/mean/metadata.json)). Covariance drift and second-moment bank ([PNG](../../figures/dec26_l4_core/covariance/curves.png), [PDF](../../figures/dec26_l4_core/covariance/curves.pdf), [manifest](../../figures/dec26_l4_core/covariance/metadata.json)).
