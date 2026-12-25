# F0 bounded K97 and K239 extension

The NORM-balanced raw joint bank retained high Gaussian market recall at K239. At nominal 5%, it detected 256/256 useful market paths in both strata. On the scaled sparse residual target, fixed-G0 RMS improved capped loss by 10.21 days relative to full raw LR-JS at K97 and by 0.12 days at K239, where the pointwise interval included zero. Scaled HOLD counts remained lower for RMS than for raw at both widths.

## Frozen design and resources

The two Q0 finalists and full raw LR-JS ran on fresh Gaussian market and sparse residual targets at K97 and K239. The first 97 eigenvalues were identical and the market eigenvalue was 30 at both widths. The cohorts, frames and FIT panels were drawn separately. The sparse shift loaded eight population residual axes at both widths, so its support fraction fell from 8.33% to 3.36%. FIT days per axis fell from 42.23 to 17.14. The market share of total variance fell from 33.21% to 22.57%. The number of perturbed physical coordinates rose from 24 to 59.

Every clean target retained full Gaussian J = 0.22314. With the raw-fixed shift and QUARTER_X2, the realized Gaussian J was 0.94524 and 1.10280 for market and 0.18659 and 0.18514 for residual at K97 and K239 respectively. Cross-width differences include the changes in population, nuisance support and FIT geometry.

Each width used 128 NORM, 256 CAL and 512 HOLD bases per stratum, and 128 sign-paired ALT bases per target and stratum. Both widths passed the resource profile. The evaluation recorded 88.94 seconds and 364.82 MiB peak process RSS under the 2 GiB cgroup limit.

## Nominal 5% operating points

Each triplet lists full raw / balanced joint / physical RMS. HOLD risk is specific to width, arm and stratum and is shared by the two targets within that cell.

| Width and stratum | HOLD alarms /512 | Market useful /256 | Sparse residual useful /256 |
| --- | --- | --- | --- |
| K97 CLEAN | 0 / 0 / 3 | 0 / 255 / 9 | 0 / 0 / 90 |
| K97 QUARTER_X2 | 26 / 20 / 13 | 10 / 255 / 256 | 13 / 5 / 68 |
| K239 CLEAN | 0 / 1 / 7 | 0 / 256 / 3 | 0 / 0 / 30 |
| K239 QUARTER_X2 | 40 / 31 / 12 | 17 / 256 / 252 | 16 / 16 / 22 |

| Finalist and target | Stratum | K97 paired loss change, days | K239 paired loss change, days | K239 minus K97, days [95% interval] |
| --- | --- | ---: | ---: | --- |
| Balanced joint, market | CLEAN | −72.92 | −74.72 | −1.80 [−3.03, −0.57] |
| Balanced joint, market | QUARTER_X2 | −71.97 | −71.86 | +0.11 [−2.75, +2.97] |
| Physical RMS, sparse residual | CLEAN | −11.52 | −4.41 | +7.11 [+3.35, +10.87] |
| Physical RMS, sparse residual | QUARTER_X2 | −10.21 | −0.12 | +10.10 [+5.62, +14.57] |

Loss changes are finalist minus full raw LR-JS on the 125-day capped outcome. At K239, the scaled residual RMS interval was [−2.41, +2.18] days. The clean residual RMS interval was [−6.77, −2.04]. Signs were averaged within each independent base, giving design effect one at the base level. Cross-width intervals combine the independent base variances, conditional on one frame and FIT per width. The comparisons use common nominal levels and preserve the attained risks. In particular, scaled HOLD rates at K239 were 7.81% for raw, 6.05% for the balanced joint and 2.34% for RMS.

[Runner](../../experiments/ia_day_large_dimension.py) [Design](f0_dimension/DESIGN.json) [Profile](f0_dimension/PROFILE.csv) [Cost](f0_dimension/COST.csv) [Geometry](f0_dimension/DIMENSIONS.csv) [Target information](f0_dimension/TARGETS.csv) [Calibration](f0_dimension/CALIBRATION.csv) [HOLD](f0_dimension/HOLD.csv) [ALT](f0_dimension/OUTCOMES.csv) [Paired loss](f0_dimension/PAIRED.csv) [Width contrast](f0_dimension/DIMENSION_CONTRAST.csv)
