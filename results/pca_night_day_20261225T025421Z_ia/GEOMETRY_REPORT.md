# Weak shifts and fitted support at fixed Gaussian KL

## Geometry and concentration

All six K20 target cells retained exact full Gaussian J = 0.05 in raw, population-PC, FIT-PCA, and FIT symmetric-whitening coordinates. One population residual PC spread across 2.06 effective FIT-PCA axes in the separated factor world and 7.14 in the near-degenerate residual world. A five-axis population-PC target had mean effective FIT-PCA support 6.42 and 7.35, respectively. A physically sparse target under the separated factor spectrum had effective support 5 in raw coordinates, 6.92 in FIT PCA axes and 5.32 under symmetric whitening. These values come from the inverse sum of squared energy shares, and the support is measured in each frame. [Worlds](d2_support_geometry/WORLDS.csv) [Support](d2_support_geometry/SUPPORT.csv)

## Detection at nominal 5%

| World | Target | Raw LR-JS useful /128 | Full mixture useful /128 | ocd PCA axes useful /128 | ocd symmetric axes useful /128 |
| --- | --- | ---: | ---: | ---: | ---: |
| Identity | Physical sparse | 19 | 29 | 12 | 12 |
| Identity | Diffuse | 17 | 25 | 4 | 4 |
| Separated factor | Physical sparse | 20 | 25 | 7 | 4 |
| Separated factor | Population-PC sparse | 20 | 29 | 9 | 2 |
| Near-degenerate residual | Population-PC sparse | 20 | 29 | 5 | 2 |
| Near-degenerate residual | Diffuse | 17 | 24 | 6 | 5 |

The full mixture produced the most useful detections in each reported cell, with 15/256 HOLD alarms in each world. Raw LR-JS had 13, 14 and 14 HOLD alarms in identity, separated and near-degenerate worlds. Every full-mixture minus raw-LR-JS capped-loss interval included zero. In the separated population-PC sparse cell, the full mixture gave 0 early, 29 useful, 72 late and 27 absent alarms, versus 0, 20, 43 and 65 for raw LR-JS. Mean useful-hit delays were 101.07 and 87.75 days. These sample counts expose the recall and delay tradeoff. [Outcomes](d2_support_geometry/OUTCOMES.csv) [HOLD](d2_support_geometry/HOLD.csv) [Paired contrasts](d2_support_geometry/PAIRED.csv)

For the separated population-PC sparse target, changing the ocd whitening axes from PCA to symmetric lowered HOLD alarms from 15 to 6 out of 256 and reduced useful hits from 9 to 2 out of 128. Capped loss rose by 1.58 days [0.28, 2.88]. The axis intervention holds the paths and exact J fixed and recalibrates each complete method. The observed risks differ. The two ocd coordinate systems gave identical endpoints in the identity world for this FIT. [Outcomes](d2_support_geometry/OUTCOMES.csv) [HOLD](d2_support_geometry/HOLD.csv) [Paired contrasts](d2_support_geometry/PAIRED.csv)

## Scope and reproducibility

The design uses one FIT per spectrum, 64 NORM, 128 CAL and 256 HOLD bases per world, and 64 coupled ALT bases per cell. Intervals use one independent base after averaging its two signs, with design effect one at the base level. All thresholds are strict clean-null epoch maxima. ocd receives a fixed family beta equal to the true population-whitened signal norm at this grid point. Its two versions use independent NORM observations relative to CAL and separate weights for their respective axes. INFO, PREFIX, FULL and the three LR-JS bridges use the same observed paths. The resource gate projected 117.79 seconds and the full source and score record was 111.04 seconds. These results cover the weak K20 Gaussian cells without scale nuisance. [Design](d2_support_geometry/DESIGN.json) [Runner](../../experiments/ia_day_support_comparison.py) [Timing](d2_support_geometry/COST.csv)
