# Location monitoring under scale nuisance

Status `EXPLORATORY_NOT_CONFIRMATORY`. The target is a change in the mean of the monitored observations, a change in P(X). The campaign completed the Gaussian controls, scale-stress transfers, joint channels and one multiscale benchmark. The historical dependence comparisons retain direct Kendall as their reference. The experiments use independent synthetic cohorts for calibration and evaluation, with pairing within each alternative base. [Previous location-monitoring report](../pca_info_direction_20261224T212253Z_ia/REPORT.md)

## Gaussian information and scale

Let ε have covariance Σ and let the clean Gaussian shift δ have daily information J = δ′Σ⁻¹δ/2. Under RAW_FIXED the raw shift stays δ while noise becomes 2ε. The variance becomes 4Σ and J falls by a factor of four. Under SNR_FIXED both δ and ε double, preserving J. Both alternatives use the same calibration and HOLD nulls. The SNR_FIXED contrast measures performance when the shift changes along with the noise scale.

At exact size α under the corresponding simple Gaussian null, the fixed-horizon Neyman–Pearson power with known onset, signed shift and covariance is Φ(√(2·125·J) − Φ⁻¹(1−α)). At α = .05 it is approximately .971 for J = .05 and .549 for J = .0125. This also bounds the probability of a useful first hit by day 250 for any rule whose probability of that event under the simple null is at most α. The null likelihood ratio is constant in the pre-onset data. An empirical HOLD risk has sampling error. The bound concerns event probability in the simple Gaussian model and gives no Page delay or stress-generator bound.

## S1 · K=20 Gaussian controls

At nominal .05, the factor FIT-center raw LR-JS bank alarmed in 16/256 clean null epochs and 256/256 scaled null epochs under its clean-only cutoff. Including both CAL strata multiplied the cutoff by 4.74 and changed these counts to 0/256 and 18/256. On the scaled null, 9/256 had a first hit by day 250 and none had a pre-onset first hit. The epoch risk estimate was 7.03%, with a pointwise Wilson interval [4.49%, 10.84%]. The identity setup gave 12/256 and 256/256 under the clean-only cutoff, and 0/256 and 18/256 under the composite cutoff, with inflation of 4.54. The strong contrast between clean and scaled nulls motivates interpreting the power results at their measured operating points. [K=20 CAL](s1_k20/CALIBRATION.csv), [K=20 HOLD](s1_k20/HOLD.csv)

| Factor K=20, nominal .05, composite cutoff | Nominal J | CLEAN hits / 128 | RAW_FIXED hits / 128 | SNR_FIXED hits / 128 | Capped loss, CLEAN / RAW_FIXED / SNR_FIXED |
|---|---:|---:|---:|---:|---:|
| FIT-center raw LR-JS | .05 | 0 | 9 | 27 | 125.00 / 121.80 / 115.69 |
| FIT-center raw LR-JS | .22314 | 3 | 30 | 127 | 124.53 / 114.93 / 57.09 |
| Known-direction and known-scale Page bank | .05 | 82 | 12 | 82 | 91.06 / 120.08 / 91.06 |
| Known-direction and known-scale Page bank | .22314 | 128 | 92 | 128 | 31.13 / 85.33 / 31.13 |

The two scaled alternatives share the same noise, cutoffs and null risks. The weak known-scale bank loses 70 useful hits when post-change J falls from .05 to .0125. Its clean and SNR_FIXED paths agree after dividing by the known scale. The raw bank still loses substantial weak-shift recall relative to the privileged bank at equal J on the scaled paths, with different HOLD risks and access. The composite cutoff gives the raw bank very little clean recall even at the stronger shift. [First-hit outcomes](s1_k20/OUTCOMES.csv), [theoretical NP reference](s1_k20/NP_REFERENCE.csv)

The two populations share latent draws within a width. Each uses one 4,096-day FIT draw, 128 CAL and 256 HOLD epochs, and 64 ALT bases with paired shift signs. FIT and exact-center runs share the same frozen Ledoit–Wolf map. The oracle instead uses population geometry, the known scale path and the true direction up to sign, with a predeclared bank of four amplitudes and both signs. The Page state starts on day 65 and runs through the scale step. [Design](s1_k20/DESIGN.json), [FIT diagnostics](s1_k20/FIT.csv), [kernel timings](s1_k20/COST.csv)

## S1 · K=97 Gaussian controls

At nominal .05, the factor FIT-center raw LR-JS clean-only cutoff gave 11/256 clean null alarms and 256/256 scaled null alarms. The composite cutoff was 4.70 times as large, with 0/256 and 13/256 alarms. Under the scaled null, 4/256 had a first hit by day 250 and none had a pre-onset first hit. The epoch risk estimate was 5.08%, with a pointwise Wilson interval [2.99%, 8.49%]. In the identity setup, the composite cutoff was 5.01 times as large and yielded the same epoch counts, with 6/256 scaled null hits by day 250. [K=97 CAL](s1_k97/CALIBRATION.csv), [K=97 HOLD](s1_k97/HOLD.csv)

| Factor K=97, nominal .05, composite cutoff | Nominal J | CLEAN hits / 128 | RAW_FIXED hits / 128 | SNR_FIXED hits / 128 | Capped loss, CLEAN / RAW_FIXED / SNR_FIXED |
|---|---:|---:|---:|---:|---:|
| FIT-center raw LR-JS | .05 | 0 | 4 | 6 | 125.00 / 123.95 / 123.00 |
| FIT-center raw LR-JS | .22314 | 0 | 7 | 77 | 125.00 / 122.77 / 102.81 |
| Known-direction and known-scale Page bank | .05 | 78 | 16 | 78 | 91.22 / 117.30 / 91.22 |
| Known-direction and known-scale Page bank | .22314 | 128 | 89 | 128 | 29.27 / 86.61 / 29.27 |

The weak factor raw bank had 6/128 useful hits with J preserved under scale at K=97, compared with 27/128 at K=20. The privileged bank had 78/128 and 82/128, respectively. These width comparisons describe the attained risks at each width. The realized FIT center error, measured in the clean population Gaussian KL metric, was .01139 at K=97 and .00352 at K=20. This gives a scale for interpreting imperfect centering in the angular pilot. [K=97 first-hit outcomes](s1_k97/OUTCOMES.csv), [K=97 FIT diagnostics](s1_k97/FIT.csv), [K=97 design](s1_k97/DESIGN.json), [K=97 kernel timings](s1_k97/COST.csv)

## Angular information and predictable evidence

For Y ∼ N(θ,Iₖ), the score for θ at zero is Y. The directional observation U = Y/‖Y‖ has score E[Y | U] = E[χₖ] U at zero, since direction and radius are independent there. E[UU′] = Iₖ/K, giving the local angular-to-raw KL ratio `(E[χₖ])²/K = 2 Γ((K+1)/2)²/(K Γ(K/2)²)`, approximately .975320 at K=20 and .994859 at K=97. This is a local expansion at zero. A finite Gaussian location shift has its own angular distribution. [Feng and Sun, 2015](https://arxiv.org/abs/1506.08312)

The angular transform commutes with positive common scale at the correct center. Under RAW_FIXED it maps the scaled alternative to the same angular path as a clean half-shift, while under SNR_FIXED it gives the clean full-shift path. When the transform subtracts an estimated center, the fixed centering error remains unscaled, so these path identities generally fail. Distinct coordinate scales also generally change the angle.

Under the known-center isotropic Gaussian null, Z = √K U has even projection moments bounded by the corresponding centered Gaussian moments and vanishing odd moments. For a predictable direction a this gives `E[exp(a′Z − ‖a‖²/2) | past] ≤ 1`. Under conditional central symmetry about the specified center, `1 + tanh(a′Z)` has conditional mean one because the tanh term is odd. Fitting the center, using a skewed conditional null or conditioning on the history of the bootstrap can invalidate the symmetry premise. The Page maximum over starting points uses empirical epoch calibration. A preweighted finite average of fixed-start test martingales has a separate crossing guarantee under its own assumptions. E-detector ARL guarantees concern a different endpoint. [Ramdas et al., 2023](https://doi.org/10.1214/23-STS894), [Shin et al., 2024](https://nejsds.nestat.org/journal/NEJSDS/article/59/text)

In the original raw identity Gaussian score the expected post-change increment is `J − ‖a−θ‖²/2`. Positive-part James–Stein shrinkage multiplies the window mean by a nonnegative scalar. It preserves the cosine whenever the result is nonzero and can reduce amplitude error. The raw Gaussian increment identity applies to that likelihood score. [Halme, Veeravalli and Koivunen, 2025](https://doi.org/10.1109/TIT.2025.3588661)

### S2 kernel checks

The spatial Page paths agree on paired common-scale draws with the exact center, including both the half-shift and equal-information identities. A fixed center error breaks the path identity in the test. The tests also check that the current row leaves the direction and RMS state unchanged through that day, and that zero rows give neutral symmetry and sign factors. [Kernel](../../experiments/pca_scale_invariant.py), [tests](../../tests/test_pca_scale_invariant.py)

A mean-zero skewed two-point distribution in the tests gives expected sign factor 7/6 for one fixed direction. Marginal symmetry also permits serial effects. For a stationary symmetric sign chain that repeats the previous sign with probability p, a predictor aligned with that sign gives conditional mean sign factor `1 + (2p−1)/2`. With projection magnitude a>0, the corresponding conditional mean tanh factor is `1 + (2p−1)tanh(a)`. Both exceed one when p>1/2. [Skewed check](../../tests/test_pca_scale_invariant.py)

### S2 selection on DEV

At nominal .05, the factor FIT-center DEV ranking averaged capped loss equally across 12 cells covering both widths, both J values and all three scenarios. The spatial Gaussian JS bank ranked first at 114.10 days, followed by the spatial sign bank at 114.89 and spatial symmetry bank at 114.96. Raw LR-JS averaged 118.52 days as the unranked anchor. The single top-ranked candidate advances with raw LR-JS to the stress comparison. The coordinate-scale contrast additionally uses the prespecified RMS controls. DEV uses 128 null and 32 alternative bases per width. The selection was frozen before admission of the final Gaussian runs. [DEV inputs](s2_dev/DEV.csv), [ranking](s2_dev/SHORTLIST.csv), [selection receipt](DEV_SELECTION.json)

### S2 Gaussian results

All 320 exact-center comparisons across both widths, both populations, both shift intensities, four spatial arms and their individual windows and bank had zero observed Page-path gap in the common-scale controls. Every corresponding FIT-center row exceeded the numerical tolerance. Each row summarizes the largest gap across its paths and days. The two exact-center identities were CLEAN versus SNR_FIXED and clean half-shift versus RAW_FIXED. [K=20 path checks](s2_k20/CENTER_IDENTITIES.csv), [K=97 path checks](s2_k97/CENTER_IDENTITIES.csv)

| Factor FIT center, nominal .05, composite cutoff | K | Cutoff factor over clean-only | HOLD alarms clean / scaled, each / 256 | Strong-J useful hits CLEAN / RAW_FIXED / SNR_FIXED, each / 128 | Strong-J capped loss in the same order, days |
|---|---:|---:|---:|---:|---:|
| Raw LR-JS | 20 | 4.845 | 0 / 7 | 3 / 20 / 124 | 124.55 / 118.48 / 68.98 |
| Predictable RMS LR-JS | 20 | 1.411 | 3 / 8 | 105 / 8 / 114 | 90.97 / 121.62 / 70.01 |
| Spatial Gaussian JS | 20 | 1.011 | 13 / 11 | 120 / 14 / 120 | 72.70 / 120.45 / 72.87 |
| Raw LR-JS | 97 | 4.975 | 0 / 6 | 0 / 5 / 69 | 125.00 / 124.30 / 104.53 |
| Predictable RMS LR-JS | 97 | 1.561 | 1 / 7 | 29 / 6 / 43 | 119.25 / 120.03 / 108.30 |
| Spatial Gaussian JS | 97 | 1.000 | 8 / 6 | 64 / 1 / 60 | 106.99 / 124.84 / 107.86 |

At strong J, spatial Gaussian JS improved clean recall under composite calibration at both widths. Under SNR_FIXED it preserved approximately its own clean recall. The raw bank matched or exceeded its scaled SNR_FIXED recall at the displayed operating points. At weak K=97 the spatial Gaussian bank returned 3, 0 and 1 useful hits in scenario order. The sign bank returned 11, 3 and 9 with 12/256 clean and 10/256 scaled HOLD alarms. The attained risks differ, and the DEV choice remains frozen. [K=20 HOLD](s2_k20/HOLD.csv), [K=20 outcomes](s2_k20/OUTCOMES.csv), [K=97 HOLD](s2_k97/HOLD.csv), [K=97 outcomes](s2_k97/OUTCOMES.csv), [K=97 calibration](s2_k97/CALIBRATION.csv)

In the strong identity clean cell at K=97 with the exact center and a 64-day window, raw JS and the unshrunk mean had squared cosines .228 and .232 at day 190, corresponding to projected Gaussian J of .0509 and .0518. Their relative norm errors averaged −.504 and +.500. The corresponding sample mean increments over days 190–375 were .0387 and −.1814. Spatial Gaussian JS gave projected Gaussian J .0513 and mean working increment .0385. Here projected J rates a linear direction in the raw Gaussian model. The ideal angular local Fisher ratio at K=97 is .994859 before any direction estimate. [K=20 offline diagnostics](s2_k20/DIAGNOSTICS.csv), [K=97 offline diagnostics](s2_k97/DIAGNOSTICS.csv), [K=97 design](s2_k97/DESIGN.json)

### S2 distinct-coordinate scale

Doubling the noise on the first 24 of 97 physical coordinates after factor mixing reduced the full Gaussian J of the unchanged strong raw shift from .22314 to a mean of .18718 across the 64 sparse supports, with range [.16260, .20928]. J uses the full post-step covariance DΣD. An equal-J diagnostic rescales the raw shift by 1.093 on average, with range [1.033, 1.171]. The physical RMS arm uses the 32 previous rows to estimate each coordinate's scale before whitening, with FIT initialization and a covariance map fitted to similarly normalized FIT rows. The comparison with postprojection global RMS changes both the normalization frame and the fitted map. [Exact population J](s2_coordinate/POPULATION_J.csv), [design](s2_coordinate/DESIGN.json)

| Factor K=97, nominal .05, composite cutoff | Composite cutoff / clean cutoff | HOLD clean / scaled, each / 256 | Useful hits CLEAN / RAW_FIXED / equal J, each / 128 | RAW_FIXED capped loss, days |
|---|---:|---:|---:|---:|
| Raw LR-JS | 6.359 | 0 / 2 | 0 / 2 / 2 | 124.69 |
| Spatial Gaussian JS | 2.726 | 0 / 3 | 3 / 0 / 0 | 125.00 |
| Global RMS after projection | 3.176 | 0 / 7 | 1 / 3 / 3 | 123.73 |
| Coordinate RMS before projection | 1.091 | 8 / 16 | 53 / 46 / 56 | 106.59 |

On the scaled null with clean-only cutoffs, the alarm counts were 256, 122, 167 and 21 out of 256 in table order. Common-scale angular invariance therefore does not extend to this change in coordinate scales. At the composite cutoffs, physical RMS minus raw capped loss was −18.10 days [−24.35, −11.85] in RAW_FIXED, with a higher attained risk. The initial result motivated one independent replication with a fresh FIT and larger CAL, HOLD and ALT cohorts. [Calibration](s2_coordinate/CALIBRATION.csv), [HOLD](s2_coordinate/HOLD.csv), [outcomes](s2_coordinate/OUTCOMES.csv), [paired loss](s2_coordinate/PAIRED.csv)

The replication used 256 CAL and 512 HOLD bases and 128 ALT bases. Mean RAW_FIXED J was .18948, with range [.15726, .21854]. Physical RMS preserved a cutoff factor of 1.147 versus 5.936 for raw. At the composite nominal .05 cutoff, scaled HOLD alarms were 11/512 for physical RMS and 12/512 for raw. Useful RAW_FIXED hits were 76/256 versus 3/256, with a paired capped-loss difference of −11.34 days [−14.98, −7.70]. Postprojection RMS detected 9/256 with 23/512 scaled HOLD alarms. Spatial JS detected 1/256 with 10/512 scaled HOLD alarms. This repeats the direction of the physical RMS effect in one specified Gaussian perturbation across two FIT draws. [Replication design](s2_coordinate_fresh/DESIGN.json), [population J](s2_coordinate_fresh/POPULATION_J.csv), [replication HOLD](s2_coordinate_fresh/HOLD.csv), [replication outcomes](s2_coordinate_fresh/OUTCOMES.csv), [paired loss](s2_coordinate_fresh/PAIRED.csv)

### S2 common-scale stress transfer

The synthetic GARCH-t7 and whole-vector circular bootstrap retain the same design and monitor clock. The bootstrap uses one independently generated centered donor, with 16-day blocks. The GARCH innovations have independent latent coordinate volatility processes. J is a Gaussian reference for both stress generators. [Transfer design](s2_heavy/DESIGN.json), [reference J](s2_heavy/POPULATION_J.csv)

| Factor K=97, nominal .05, composite cutoff | Composite cutoff / clean cutoff | HOLD clean / scaled, each / 256 | Strong useful hits CLEAN / RAW_FIXED / SNR_FIXED, each / 128 |
|---|---:|---:|---:|
| GARCH-t7, raw LR-JS | 3.725 | 0 / 22 | 0 / 9 / 50 |
| GARCH-t7, spatial Gaussian JS | 1.000 | 12 / 12 | 31 / 2 / 28 |
| Whole-vector bootstrap, raw LR-JS | 4.281 | 0 / 17 | 0 / 9 / 47 |
| Whole-vector bootstrap, spatial Gaussian JS | 1.000 | 23 / 22 | 62 / 5 / 55 |

The angular score reduced the separation between clean and scaled null risks and preserved strong clean recall under composite calibration. The bootstrap spatial worst-stratum risk was 23/256, or 8.98%, at nominal .05. At weak reference J and equal SNR, spatial JS had 2/128 useful hits in GARCH-t7 and 5/128 in the bootstrap. On RAW_FIXED the four paired spatial-minus-raw capped-loss intervals included zero. The useful-hit comparisons condition on each experiment's FIT and CAL and, for bootstrap, its donor. [Calibration](s2_heavy/CALIBRATION.csv), [HOLD](s2_heavy/HOLD.csv), [outcomes](s2_heavy/OUTCOMES.csv), [paired loss](s2_heavy/PAIRED.csv)

## S3 · Market and residual channels with joint calibration

Each joint bank scores PC1 and the full residual on every path. CAL fits one strict cutoff to the maximum over channels and days. The angular bank normalizes the full whitened vector before splitting, so its scalar PC1 input keeps its angular magnitude. The raw scalar PC1 member uses a fixed two-sided Page design with amplitude √(2·.05). The angular member estimates its scalar direction from past rows. All four shift families have equal total population Gaussian J at each intensity and scenario. [K=20 design](s3_k20/DESIGN.json), [K=97 design](s3_k97/DESIGN.json)

| Factor K=97, strong clean shift, nominal .05, clean-only cutoff | Full raw JS | Joint raw | Full spatial JS | Joint spatial JS |
|---|---:|---:|---:|---:|
| Market useful hits / 128 | 69 | 128 | 72 | 128 |
| Sparse residual useful hits / 128 | 67 | 60 | 71 | 66 |
| Diffuse residual useful hits / 128 | 71 | 62 | 74 | 63 |
| Mixed useful hits / 128 | 70 | 127 | 73 | 120 |
| Clean HOLD epoch alarms / 256 | 4 | 6 | 4 | 5 |

At K=97, joint raw minus full raw capped loss was −62.78 days on the strong clean market target (paired pointwise 95% interval [−68.45, −57.12]) and −42.10 on the mixed target [−47.43, −36.77]. The differences were +2.29 days for sparse residual [−0.56, 5.14] and +2.62 for diffuse residual [−0.46, 5.71]. At weak J, joint raw and joint angular detected 78 and 57 of the market shifts and 11 and 7 of the sparse residual shifts. These comparisons describe common nominal calibration with different attained risks. On K=20 the strong market paired loss differences were −31.53 days for raw and −29.50 for angular, with 14 and 24 clean HOLD alarms for full and joint raw and 22 and 28 for full and joint angular. [K=97 first hits](s3_k97/OUTCOMES.csv), [K=97 paired comparisons](s3_k97/PAIRED.csv), [K=20 paired comparisons](s3_k20/PAIRED.csv), [K=20 HOLD](s3_k20/HOLD.csv)

The K=97 composite cutoff gave joint angular 5/256 HOLD alarms in each stratum, and joint raw 0/256 clean and 11/256 scaled. At strong market J, joint angular returned 128, 66, 128 useful hits for CLEAN, RAW_FIXED, SNR_FIXED. Joint raw returned 1, 19, 128. For strong sparse residual the corresponding counts were 66, 7, 60 and 0, 12, 76. The joint angular bank retains clean recall under composite calibration, with no uniform advantage across scaled targets. [K=97 HOLD](s3_k97/HOLD.csv), [K=97 first hits](s3_k97/OUTCOMES.csv)

In raw fitted geometry at K=97, PC1 preserves 99.998% of the market shift KL and the residual preserves 99.972% of sparse residual KL. The residual also preserves 2.266% of market KL. The fractions can overlap because the population covariance in the fitted frame is non-diagonal. In the ideal population-whitened geometry the full angular local Fisher ratio is .994859. Its channel shares follow the target's energy in each coordinate block. The tables keep these information quantities and the descriptive mixture-cost proxy I(A)/M(d,γ) separate from the Page outcomes. [K=20 geometry](s3_k20/GEOMETRY.csv), [K=97 geometry](s3_k97/GEOMETRY.csv), [local Fisher table](s3_k97/LOCAL_FISHER.csv)

For strong clean K=97 shifts, PC1 generated all 128 useful joint angular market alarms and 113 of the 120 mixed alarms. The residual generated all 66 useful sparse residual alarms. At K=20 one useful mixed joint angular alarm crossed both channels on the same day. Channel attribution records the triggering scores and has no status as a classification of the underlying shift. [K=20 attribution](s3_k20/ATTRIBUTION.csv), [K=97 attribution](s3_k97/ATTRIBUTION.csv)

## S4 · One sparse and dense multiscale benchmark

`MULTISCALE_WORKING` adds a soft-thresholded residual direction to the joint raw PC1 and residual JS bank. Its 16, 32, 64 and 128-day predictors use only earlier observations. One CAL threshold covers all paths in the bank. Both nominal levels gave the same thresholds as the original joint bank, with identical aggregate HOLD counts and zero paired recall and capped-loss differences in every cell. At nominal .05, both joint banks detected 12/256 weak sparse and 11/256 weak diffuse shifts, with 16/512 HOLD alarms. Full raw JS detected 13/256 and 11/256 at 8/512. At strong J the two joint banks detected 123/256 sparse and 109/256 diffuse shifts. The eight-axis population sparse shift spread to 19.79 effective axes in the fitted residual scores, with 54.19% of its fitted squared mean in the largest eight. The diffuse target gave 38.28 effective axes and 34.62%. This benchmark gives no measured gain from the added soft-threshold member in this design. [Design](s4_k97/DESIGN.json), [HOLD](s4_k97/HOLD.csv), [outcomes](s4_k97/OUTCOMES.csv), [paired comparisons](s4_k97/PAIRED.csv), [fitted sparsity](s4_k97/FITTED_SPARSITY.csv)

## Prior work and scope

Window-limited CUSUM predates these comparisons, including a James–Stein version for Gaussian means. Spatial-sign CUSUM also has direct precedent. Spatial signs with self-normalization have been studied for high-dimensional changepoint inference. Multiscale online procedures already address sparse and dense Gaussian changes. The campaign comparisons concern shared finite-epoch calibration under controlled scale and information, causal angular location scores, and joint availability of a market and residual channel. [Xie, Moustakides and Xie, 2023](https://doi.org/10.1109/TIT.2023.3274646), [Halme, Veeravalli and Koivunen, 2025](https://doi.org/10.1109/TIT.2025.3588661), [Zhang and Li, 2013](https://doi.org/10.1080/10485252.2012.726992), [Jiang, Wang and Shao, 2023](https://doi.org/10.1016/j.jmva.2022.105114), [Chen, Wang and Samworth, 2022](https://doi.org/10.1111/rssb.12447)

| Article question | Evidence to carry forward | Limit |
|---|---|---|
| Dimension and information | Keep total population J, raw fitted channel J, and the ideal angular local Fisher ratio in separate columns. | A projected Gaussian J does not measure a spatial Page statistic's finite-shift information. |
| Estimation and realized loss | Compare norm error, squared cosine and actual mean increments. The Gaussian raw score separates amplitude and direction errors. | Those diagnostics leave weak high-dimensional residual detection difficult and yield no angular likelihood identity. |
| Common and coordinate scale | Use RAW_FIXED and SNR_FIXED to separate physical J loss from threshold inflation. Report the physical RMS replication as one coordinate-step result. | Common-scale invariance requires the correct center. Coordinate RMS evidence covers one perturbation, and its arm also refits the whitening map. |
| Joint channels | Retain PC1 and residual under one calibrated maximum where market and residual shifts are both of interest. | The residual-only arm estimates a restricted target. A joint crossing is an alarm attribution. |
| Non-Gaussian transfer | Report calibration and first-hit outcomes for each synthetic stress source. | Reference J, conditional symmetry and nominal risk have different meanings. There is no empirical native risk estimate in this campaign. |

## Source gate

The VI.2 fixture path was absent at the single metadata check. The authorized fallback uses synthetic sources. Historical results appear only as aggregate comparisons.

## Traceability

| Experiment | Executable | Primary tables |
|---|---|---|
| S1 Gaussian scale and information controls | [Scale runner](../../experiments/pca_scale_invariant_run.py) | [K=20 design](s1_k20/DESIGN.json), [K=97 design](s1_k97/DESIGN.json), [NP reference](s1_k97/NP_REFERENCE.csv) |
| S2 Gaussian angular states and increments | [Angular kernel](../../experiments/pca_scale_invariant.py), [scale runner](../../experiments/pca_scale_invariant_run.py) | [DEV selection](DEV_SELECTION.json), [K=20 diagnostics](s2_k20/DIAGNOSTICS.csv), [K=97 diagnostics](s2_k97/DIAGNOSTICS.csv) |
| S2 common-scale stress and physical RMS | [Stress runner](../../experiments/pca_scale_invariant_stress.py) | [Common-scale design](s2_heavy/DESIGN.json), [coordinate pilot design](s2_coordinate/DESIGN.json), [coordinate replication design](s2_coordinate_fresh/DESIGN.json) |
| S3 joint market and residual decisions | [Joint-channel runner](../../experiments/pca_joint_channel_run.py) | [K=20 outcomes](s3_k20/OUTCOMES.csv), [K=97 outcomes](s3_k97/OUTCOMES.csv), [K=97 attribution](s3_k97/ATTRIBUTION.csv) |
| S4 sparse and dense benchmark | [Multiscale runner](../../experiments/pca_multiscale_run.py) | [Design](s4_k97/DESIGN.json), [outcomes](s4_k97/OUTCOMES.csv), [fitted sparsity](s4_k97/FITTED_SPARSITY.csv) |
