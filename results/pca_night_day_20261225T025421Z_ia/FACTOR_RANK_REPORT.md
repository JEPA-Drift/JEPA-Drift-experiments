# C2 K20 factor rank and eigengap pilot

The FIT-only split recovered the generated ranks in both separated spectra and selected rank 3 in both weak spectra. At nominal 5%, the NORM-balanced raw joint bank incurred 3.70 to 7.63 more capped days on market targets than the same unweighted pair. It reduced residual capped loss in three of the four designs with pointwise paired intervals below zero. This shifts the role of balancing from recovering market sensitivity in C1 to trading market against residual performance in this clean K20 pilot.

## Design and geometry

The four Gaussian populations shared one frame and latent draws, with distinct role seeds for FIT, NORM, CAL, HOLD and ALT. Covariance stayed fixed within each design. The weak designs lowered both factor strength and the spectral gap. The split rank was chosen from candidates 1 and 3 by the larger ratio of consecutive Ledoit–Wolf eigenvalues in canonical FIT units. Population labels were reserved for generation and offline analysis.

Each design used 128 NORM and 128 CAL bases, 256 HOLD bases, and 64 sign-paired ALT bases per target. Full Gaussian J was 0.22314 for each market, sparse residual and mixed target. The mixed target assigned half of J to each of its components. Per-arm strict epoch thresholds were fitted independently by design and nominal level. The NORM and unweighted banks used the same two fitted blocks.

| Generated design | FIT rank | FIT gap at 1 | FIT gap at 3 | Mean leading-block share of market J | Mean leading-block share of residual J |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rank 1 separated | 1 | 9.176 | 1.125 | 99.96% | <0.01% |
| Rank 1 weak | 3 | 1.112 | 1.122 | 94.78% | 10.73% |
| Rank 3 separated | 3 | 1.660 | 4.385 | 99.03% | 0.15% |
| Rank 3 weak | 3 | 1.100 | 1.101 | 79.98% | 2.34% |

These are marginal block KL shares. Their sum differed from one by up to 0.0404 on individual fitted-frame targets. First crossings also reflect the monitor and scale weights. On the weak rank-3 market target, 4 of the 123 useful balanced alarms crossed first on the trailing block, and 119 on the leading block.

## Nominal 5% operating points

Each triplet lists full raw / unweighted raw joint / NORM-balanced raw joint.

| Generated design | HOLD alarms /256 | Market useful /128 | Sparse residual useful /128 | Mixed useful /128 |
| --- | --- | --- | --- | --- |
| Rank 1 separated | 17 / 6 / 6 | 123 / 128 / 128 | 124 / 120 / 123 | 121 / 126 / 125 |
| Rank 1 weak | 18 / 13 / 9 | 121 / 128 / 126 | 122 / 120 / 117 | 120 / 125 / 120 |
| Rank 3 separated | 17 / 8 / 10 | 118 / 128 / 126 | 121 / 115 / 119 | 115 / 104 / 100 |
| Rank 3 weak | 18 / 12 / 8 | 117 / 126 / 123 | 119 / 113 / 115 | 114 / 111 / 104 |

| Generated design | Balanced minus unweighted market loss, days [95% interval] | Balanced minus unweighted residual loss, days [95% interval] | Balanced minus full raw market loss, days [95% interval] |
| --- | --- | --- | --- |
| Rank 1 separated | +3.72 [3.15, 4.29] | −3.63 [−5.14, −2.13] | −27.05 [−31.10, −23.01] |
| Rank 1 weak | +5.78 [3.27, 8.29] | −0.66 [−3.24, 1.91] | −21.20 [−25.32, −17.09] |
| Rank 3 separated | +3.70 [1.20, 6.19] | −8.77 [−11.83, −5.72] | −6.24 [−11.22, −1.26] |
| Rank 3 weak | +7.63 [5.91, 9.35] | −3.21 [−5.53, −0.89] | +2.72 [−1.84, 7.27] |

Loss was capped at 125 days. The intervals average signs within each independent base, with design effect one at the base level, and are pointwise conditional on a single shared frame and latent FIT sample. Pairing across designs showed that the balanced-minus-full market loss increased by 5.85 days at generated rank 1 and 8.96 at rank 3 when moving from separated to weak spectra. Observed HOLD risk differs across designs and arms. The pilot supports retaining both joint banks in comparisons where market and residual targets matter. C1’s scaled K97 comparison and C2’s clean K20 comparison use different designs, so the change in balancing benefit cannot be attributed to dimension alone.

[Runner](../../experiments/ia_day_factor_rank.py) [Design](c2_factor_rank_k20/DESIGN.json) [Rank selection](c2_factor_rank_k20/SELECTION.csv) [Calibration](c2_factor_rank_k20/CALIBRATION.csv) [HOLD](c2_factor_rank_k20/HOLD.csv) [ALT](c2_factor_rank_k20/OUTCOMES.csv) [Paired contrasts](c2_factor_rank_k20/PAIRED.csv) [Interactions](c2_factor_rank_k20/INTERACTION.csv) [Geometry](c2_factor_rank_k20/GEOMETRY.csv) [Crossings](c2_factor_rank_k20/CROSSINGS.csv)
