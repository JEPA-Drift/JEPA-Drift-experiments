# F28-I05 | Finite direction banks under estimated null geometry

The 64-direction C07 bank improved useful recall over the 16-direction bank under Ledoit–Wolf whitening in both target panels. With diagonal FIT whitening, the gains were zero for sparse unknown support and 2.34 percentage points for diffuse shifts. The difference is conditional on one synthetic covariance, one FIT, and the realized calibration and HOLD risks.

## Frozen design and access

The null was iid Gaussian K20 with one common factor axis, 19 residual axes and a covariance condition number of 37.69. A clean independent FIT of 512 rows supplied the common frozen center for both estimated maps. The diagonal map used coordinate standard deviations. The Ledoit–Wolf map used a symmetric inverse square root of the shrunk covariance. The working-null covariance errors, in Frobenius norm relative to identity, were 9.16 and 0.91. A separately labeled known-null reference used the true center and covariance.

All banks used the unchanged C07 start mixture and the same nested 16 and 64 fixed directions in working coordinates. The ten starts have equal weights and retain unit capital for unopened components. The start grid includes the true onset of day 126, which favors this design relative to an off-grid onset. Scoring begins on day 65. In each target panel, each arm used a strict rank-488 cutoff calibrated on 512 null bases, then independently evaluated on 1,024 HOLD bases. FIT scores are working scores under estimated geometry. Their use here is empirical epoch calibration.

The sparse alternative used five of 20 raw coordinates chosen independently of the FIT and banks. The diffuse alternative used an isotropic raw direction with 20 nonzero coordinates. Each injected shift had 0.22314 nats/day of raw Gaussian KL from day 126 through day 375. The invertible maps preserved Gaussian KL. They changed the working shift norm and its alignment with the fixed prior. The target-panel tables record both quantities separately. The sign-blind true-direction reference accessed the generating geometry and direction up to sign, with the same unknown-onset clock. Its CAL and HOLD panels used fresh target-law directions on unshifted paths.

## Attained risk and detection

Each sign had 128 ALT paths. The combined reading has 256 paths on 128 paired bases. Useful hits are first alarms on days 126–250. Alarms before day 126 are prealarms, and first alarms after day 250 are late. The capped loss equals inclusive delay on useful hits and 125 days otherwise.

| Target | FIT geometry | D16 useful / 256 | D64 useful / 256 | D16 / D64 HOLD alarms, each out of 1,024 | D64 − D16 recall, percentage points (paired 95% interval) |
|---|---|---:|---:|---:|---:|
| Sparse | Diagonal | 12 | 12 | 60 / 44 | 0.00 [−1.54, 1.54] |
| Sparse | Ledoit–Wolf | 93 | 134 | 47 / 40 | 16.02 [8.89, 23.14] |
| Diffuse | Diagonal | 5 | 11 | 45 / 49 | 2.34 [0.51, 4.18] |
| Diffuse | Ledoit–Wolf | 89 | 140 | 38 / 46 | 19.92 [13.55, 26.29] |

ALT prealarms were zero for all four fitted arms in both panels. Under Ledoit–Wolf, the plus/minus useful counts were 38/55 for D16 and 69/65 for D64 in the sparse panel. In the diffuse panel they were 38/51 and 75/65. Mean capped loss fell from 106.40 to 97.07 days in the sparse panel and from 106.93 to 97.14 days in the diffuse panel. The paired intervals use the 128 independent bases after averaging their two signs. Each comparison retains the observed HOLD risks at common nominal α = 0.05.

| Target | Known-null D16 / D64 useful | Known-null D16 / D64 HOLD alarms | Sign-blind true-direction useful | Sign-blind true-direction HOLD alarms |
|---|---:|---:|---:|---:|
| Sparse | 85 / 155 | 26 / 38 | 252 | 51 |
| Diffuse | 95 / 139 | 43 / 38 | 256 | 47 |

Reference denominators are 256 ALT paths and 1,024 HOLD bases per target. The D16 known-null arm had two ALT prealarms in each panel. The D64 known-null arm had zero in both. The true-direction arm had four in the sparse panel and zero in the diffuse panel. Relative to D64 with known geometry, D64 with Ledoit–Wolf lost 8.20 points of sparse recall (paired 95% interval −13.61 to −2.79) and gained 0.39 points of diffuse recall (−4.88 to 5.66). The true-direction arm is a separate access diagnostic and does not enter the bank contrasts.

The pilot supports a direction-bank gain under the selected shrinkage estimate and records the weak diagonal results. No expansion is selected. The inference is pointwise and conditional on the frozen frame, FIT and thresholds.

[Runner](../../experiments/dec28_ia_f28_i05.py) · [DEV profile](../../results/dec28_ia/f28_i05_finite_prior_profile/) · [Pilot tables](../../results/dec28_ia/f28_i05_finite_prior_pilot/)
