# C10d-R — angular accumulation and support search

Both pilots completed. In the fitted weak single-pair cell the angular LR CUSUM yielded zero useful first hits in each source. The raw support oracle recalled 73.05% under Gaussian innovations and 74.22% under coordinate-wise GARCH. The identity-geometry diagnostic showed greater recall for LR accumulation at the stronger alternative. The prespecified Gaussian DEV gate did not authorize a fresh reevaluation.

## Gaussian pilot

The primary fitted comparison, angular LR CUSUM minus rolling angular, changed capped loss by **+0.43 days** (95% interval 0.00 to 1.28) and recall by **−0.39 percentage points** (95% interval −1.17 to 0.00). The paired HOLD risk differences were −2.34 points on CLEAN (90% interval −3.52 to −1.37) and −3.32 points after rescaling (−5.47 to −1.37). These readings are at common nominal risk. The rolling arm exceeded the 7% risk alert under rescaling.

The table gives CLEAN alternative outcomes for the fitted single-pair cell at correlation magnitude 0.3. Recall and loss intervals are 95%. Delay is conditional on a useful first hit. The rolling bank had one such hit among 256 signed paths. Zero-event intervals from the empirical bootstrap are degenerate.

| Arm | Recall % [95% interval] | Delay, days | Capped loss, days [95% interval] |
|---|---:|---:|---:|
| Angular rolling 32 | 0.39 [0.00, 1.17] | 16.00 | 124.57 [123.72, 125.00] |
| Angular Gaussian CUSUM | 0.00 [0.00, 0.00] | — | 125.00 [125.00, 125.00] |
| Angular LR CUSUM | 0.00 [0.00, 0.00] | — | 125.00 [125.00, 125.00] |
| Sign LR CUSUM | 0.00 [0.00, 0.00] | — | 125.00 [125.00, 125.00] |
| Angular support oracle | 50.78 [46.88, 54.30] | 85.63 | 105.01 [102.22, 107.62] |
| Raw Gaussian support oracle | 73.05 [68.75, 77.34] | 73.25 | 87.20 [84.06, 90.31] |

| Arm | CLEAN HOLD risk % | Rescaled HOLD risk % |
|---|---:|---:|
| Angular rolling 32 | 2.34 | 7.23 |
| Angular Gaussian CUSUM | 0.00 | 5.27 |
| Angular LR CUSUM | 0.00 | 3.91 |
| Sign LR CUSUM | 0.00 | 4.30 |
| Angular support oracle, negative sign | 3.71 | 3.71 |
| Angular support oracle, positive sign | 5.08 | 5.08 |
| Raw Gaussian support oracle, negative sign | 3.71 | 4.69 |
| Raw Gaussian support oracle, positive sign | 2.15 | 2.93 |

Paired loss headroom over the fitted LR bank was **19.99 days** for the angular oracle (95% interval 17.34 to 22.66) and **37.80 days** for the raw oracle (34.77 to 40.98). Those diagnostics include privileged geometry and unequal attained risk. The identity-geometry bank reduced capped loss by 1.43 days (95% interval for LR minus rolling −3.93 to +0.48) and raised recall by 4.30 points (0.78 to 8.20) at magnitude 0.3. At magnitude 0.6 its LR recall reached 84.38% and its rolling recall reached 22.66%. The fitted LR bank recorded zero useful hits in that strong CLEAN cell. The contrast between geometry readings matters when interpreting the role of accumulation.

Across pilot cells there were three deployed and six signed-oracle risk alerts. The 128 risk rows, 96 outcome rows and 208 paired rows cover both geometries, both strata and all four support-amplitude cells. The audit reconstructed their point estimates from 90,112 local first-hit records and verified the strict composite threshold, signed support pairing and declared versus induced joint Gaussian covariance. [Gaussian pilot aggregates](GAUSSIAN_PILOT.csv)

## Coordinate-wise GARCH extension

The fitted angular LR CUSUM minus rolling contrast changed capped loss by **+0.92 days** (95% interval 0.00 to 2.77) and recall by **−0.78 points** (95% interval −2.34 to 0.00) in the weak CLEAN single-pair cell. Paired HOLD risk differences were −0.39 points on CLEAN (90% interval −0.98 to 0.00) and −0.98 points after rescaling (−3.12 to +1.17). The rescaled risk interval exceeds the prespecified band of ±1 point, so the comparison uses common nominal risk.

| Arm | CLEAN HOLD risk % | Rescaled HOLD risk % | CLEAN recall % [95% interval] | CLEAN conditional delay, days | CLEAN capped loss, days [95% interval] |
|---|---:|---:|---:|---:|---:|
| Angular rolling 32 | 0.39 | 4.88 | 0.78 [0.00, 2.34] | 7.00 | 124.08 [122.23, 125.00] |
| Angular Gaussian CUSUM | 0.00 | 6.84 | 0.00 [0.00, 0.00] | — | 125.00 [125.00, 125.00] |
| Angular LR CUSUM | 0.00 | 3.91 | 0.00 [0.00, 0.00] | — | 125.00 [125.00, 125.00] |
| Sign LR CUSUM | 0.00 | 4.69 | 0.00 [0.00, 0.00] | — | 125.00 [125.00, 125.00] |
| Angular support oracle | 3.12 / 5.47 | 2.54 / 5.47 | 51.95 [46.88, 57.03] | 80.45 | 101.86 [98.80, 104.70] |
| Raw Gaussian support oracle | 2.93 / 5.08 | 4.30 / 6.25 | 74.22 [69.14, 78.91] | 72.55 | 86.07 [81.93, 89.86] |

Oracle risk columns give the negative and positive sign risks in that order. The rolling delay uses its two useful first hits. Paired loss headroom over the fitted LR bank was **23.14 days** for the angular oracle (95% interval 20.29 to 26.23) and **38.93 days** for the raw oracle (34.95 to 42.87). Under the identity diagnostic, LR recall at magnitude 0.6 was 83.20% and rolling recall was 35.55%. The oracle scores are working scores under the coordinate-wise GARCH law.

All 128 GARCH risk estimates were below 7%. The audit reconstructed 96 outcomes and 208 paired effects using 90,112 local first-hit records, and checked that the induced Gaussian covariance proxy matches the declared equal-KL target. The two data sources use distinct namespaces and sealed DEV grids. [GARCH pilot aggregates](GARCH_PILOT.csv) · [GARCH DEV seal](GARCH_DEV.json)

## Design and estimands

This synthetic audit compares angular likelihood CUSUM with a 32-day rolling angular bank on a clean Gaussian alternative. The break changes a single uniformly drawn residual pair to correlation magnitude 0.3. The primary reading uses FIT-estimated geometry. The population-identity reading is diagnostic. Secondary cells use magnitude 0.6 or eight disjoint residual pairs with the same joint Gaussian KL as the single-pair target. The coordinate-wise GARCH-t7 extension uses the same observed-path covariance intervention and treats the Gaussian KL and likelihoods as working quantities.

The monitors scan 171 residual pairs at width 20. Axis 0 is reserved in the population frame and each geometry excludes its first axis from its bank. FIT rotates the scorer away from the population coordinates in which the alternative support is drawn. A population-frame oracle therefore has privileged geometry as well as support and signed amplitude. Oracle comparisons against the identity bank isolate the support and amplitude advantage more directly.

Every score and accumulator starts on day 65. The intervention starts on day 126. A useful first hit occurs from day 126 through day 250 inclusive. Conditional delay is its inclusive day count, averaged over useful hits. Capped loss assigns 125 days to early, late and missing first hits. Null risk is the first-alarm probability through day 375. Calibration uses strict order statistics of trajectory maxima. Each procedure uses the larger of its CLEAN and post-onset last-coordinate rescaling thresholds. Oracles calibrate separately by signed amplitude and support family.

FIT, DEV, CAL, HOLD and ALT use distinct seed identities. Both alternative signs and both nuisance strata share a base path within their cohort. Each pilot cell has independent CAL, HOLD and ALT bases. Reported confidence intervals resample base units, with 90% intervals for risk and 95% intervals for recall and capped loss. Conditional delay is descriptive. The post-selection uncertainty reading is conditional on the fitted geometry and calibration sample.

## Fresh evaluation decision

The Gaussian DEV seal recorded zero primary recall difference and zero capped-loss difference across 128 independent alternative bases. The raw support oracle recalled 77.73% and averaged 82.00 capped days. The best fitted bank recalled 0% and averaged 125.00 capped days. This met the five-day oracle-headroom condition and fell outside the specified deployment-recall band of 20% to 80%. The fresh reevaluation was foregone under the material-effect gate. Both pilots consumed frozen DEV grids. C13b training remains deferred. [Gaussian DEV seal](GAUSSIAN_DEV.json)

The support is uniform among 171 candidates and independent of pre-break history. A pre-break bank of size $m$ covers it with probability $m/171$. The observed oracle gap quantifies an attainable advantage with privileged inputs in this experiment. A study of online search or predictable dependence would need its own target and access rules.

## Reproduction and artifact scope

The producer is `experiments.audit_c10dr_run`. For each source, `--phase dev` writes its sealed selection under a DEV namespace and `--phase pilot` consumes it under the corresponding independent pilot namespace. Both phases used FIT replicate 0. DEV used FIT600 and DEV128. The pilots used FIT600, CAL256, HOLD512 and ALT128 per cell. NORM was unnecessary because angular standardization came from FIT. The two aggregate CSVs retain the RISK, OUTCOMES, PAIRED, COST and DESIGN records, including uncertainty by stratum, nuisance and strength. Local first-hit records and terminal receipts remain in campaign state.
