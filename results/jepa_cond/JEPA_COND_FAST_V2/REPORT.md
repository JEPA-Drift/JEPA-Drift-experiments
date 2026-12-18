# JEPA-Cond FAST V2

`JEPA_COND_FAST_V2` · `EXPLORATORY_NOT_CONFIRMATORY` · `FINAL_GO_ABSENT`

## Findings and proposed decision

- **F2 location detection.** At equal updates, the JEPA-minus-TEMP capped loss for TAIL at J = 0.125 ranged from −1.04 to +0.21 days. One of four conditional intervals fell entirely below zero. At approximately equal L4 time, the range was −1.29 to +0.09 days, with three intervals below zero. The result varied by panel, seed and schedule. The DIFFUSE and lower-intensity TAIL intervals against TEMP all included zero at equal updates.
- **Normal covariance prediction.** On F2 HOLD, JEPA QML was 0.46–0.53 lower than TEMP at equal updates and 0.70–0.79 lower than time-matched TEMP. STATIC QML was 0.44–0.47 lower than JEPA. F1 showed the same ordering. Across the two generators, time-matched TEMP used 2,126–2,201 QML updates and 95–106% of JEPA's observed phase time. This comparison retains a difference in the number of QML updates.
- **F1 and volatility.** On F1 TAIL, JEPA reduced capped loss by 0.67–2.22 days against the equal-update TEMP and by 1.68–3.17 days against time-matched TEMP. The four F1 comparisons with STATIC all had intervals covering zero. On F2 under VOL, JEPA's first-alarm incidence within the scoring window was 5.27–7.23%, compared with 1.51–2.00% on normal HOLD and 6.05–8.20% for TEMP under VOL.
- **Privileged F2 covariance.** With the deployable mean held fixed, the oracle covariance reduced capped loss by 49.91 and 28.19 days against STATIC and produced recalls of 98.83% and 87.11%. The oracle mean with fixed covariance produced recalls of 95.51% and 16.41%. With the deployable mean, the covariance ablation reproduced most of the full oracle's loss reduction on both panels. It uses the original bootstrap state, which is privileged in all oracle arms.
- **F2 TAIL geometry.** The TRAIN-fitted `PCA_BOTTOM8` basis raised STATIC TAIL recall from 25.49% to 58.79% and from 8.50% to 69.14%. Both neural arms also gained recall on both panels. For DIFFUSE, recall fell on panel 0 and rose on panel 1 for all three arms. This control uses the TAIL geometry and independently calibrated thresholds.

Keep STATIC as the common covariance reference. Treat the lower F2 TAIL loss against the clock-matched TEMP schedule as exploratory evidence about the fitted schedules. The contribution of the pretraining objective alone remains unresolved. Across the campaign, 375-day HOLD FPR ranged from 3.66% to 6.69%, and every evaluated pair met the DEV risk filter. The two seeds share evaluation paths within a panel, so the four panel–seed contrasts are descriptive and their intervals are conditional on the fitted objects, calibration and donor bank.

## Comparison

Two fresh synthetic outer panels per evaluated generator use namespace 2026121822. Two-sided location trials retain the two signs within each base. The QML endpoint is a per-path mean over days 33–375 on the independent normal HOLD cohort. F2 HOLD uses an evaluation donor distinct from its TRAIN donor.

The STATIC anchor, conditional mean, causal temporal encoder, covariance head and normal training paths are common to TEMP_QML and JEPA_PRETRAIN_QML. TEMP_QML uses 1,600 QML updates. JEPA_PRETRAIN_QML uses 800 temporal JEPA updates followed by 800 QML updates. Both use batch size 128. FULL_INPUT and RANDOM_WHITE_q share the full STATIC covariance for QML and apply their own monitoring maps.

Each scanner calibrates its strict boundary on 2,048 independent CAL maxima. The rank bound is finite-horizon and marginal across CAL draws under exchangeability conditional on fitted objects and the donor bank. HOLD has 2,048 paths. Each ALT scenario uses 512 independent bases. A location first hit counts inside [126,251). Lag is zero on day 126, and capped loss charges 125 days to all paths without a first hit in the window. VOL uses the separate 1.5 variance multiplier.

## Primary F2 TAIL result at J = 0.125, seed 101

| Panel | Method | HOLD QML | FPR, 375 days | Matched null incidence | Recall | Capped loss |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 0 | EWMA | 14.646 | 4.69% | 1.32% | 6.15% | 123.142 |
| 0 | FACTOR_GARCH | 8.011 | 5.86% | 2.39% | 3.42% | 122.979 |
| 0 | FULL_INPUT | 6.394 | 4.35% | 1.03% | 27.54% | 118.370 |
| 0 | JEPA_PRETRAIN_QML | 6.840 | 5.08% | 2.00% | 24.12% | 117.265 |
| 0 | RANDOM_WHITE_q | 6.394 | 5.18% | 2.69% | 19.92% | 118.801 |
| 0 | STATIC | 6.394 | 5.13% | 1.66% | 25.49% | 116.419 |
| 0 | TEMP_QML | 7.303 | 4.39% | 1.61% | 21.88% | 117.523 |
| 1 | EWMA | 14.331 | 4.79% | 1.22% | 2.05% | 124.171 |
| 1 | FACTOR_GARCH | 7.800 | 5.22% | 1.71% | 2.44% | 123.897 |
| 1 | FULL_INPUT | 6.217 | 4.35% | 0.78% | 32.03% | 117.416 |
| 1 | JEPA_PRETRAIN_QML | 6.668 | 4.54% | 1.51% | 7.32% | 122.795 |
| 1 | RANDOM_WHITE_q | 6.217 | 3.96% | 1.32% | 23.73% | 117.715 |
| 1 | STATIC | 6.217 | 4.59% | 1.42% | 8.50% | 122.236 |
| 1 | TEMP_QML | 7.201 | 5.18% | 2.05% | 8.11% | 122.590 |

## Paired neural comparisons

Differences are JEPA minus the indicated TEMP arm. The risk flag applies to the actual paired comparison. Alert-rate differences require both marginal rates within [3%,7%] and a gap of at most two percentage points. The CSV keeps the paired intervals and one row per reported contrast.

| Generator | Panel | Seed | Basis or schedule | Scenario | Δ recall | Δ capped loss, days | DEV risk |
| --- | ---: | ---: | --- | --- | ---: | ---: | --- |
| F1_SYNTH_PARAM | 0 | 101 | main | TAIL_125 | +4.79 pp | -1.790 | Comparable |
| F1_SYNTH_PARAM | 0 | 101 | time | TAIL_125 | +7.03 pp | -3.172 | Comparable |
| F1_SYNTH_PARAM | 0 | 102 | main | TAIL_125 | +3.91 pp | -2.089 | Comparable |
| F1_SYNTH_PARAM | 0 | 102 | time | TAIL_125 | +7.13 pp | -3.141 | Comparable |
| F1_SYNTH_PARAM | 1 | 101 | main | TAIL_125 | +5.37 pp | -2.222 | Comparable |
| F1_SYNTH_PARAM | 1 | 101 | time | TAIL_125 | +5.47 pp | -2.271 | Comparable |
| F1_SYNTH_PARAM | 1 | 102 | main | TAIL_125 | +3.12 pp | -0.674 | Comparable |
| F1_SYNTH_PARAM | 1 | 102 | time | TAIL_125 | +6.05 pp | -1.676 | Comparable |
| F2_SBOOT_SYNTH | 0 | 101 | bottom | DIFFUSE_125 | +0.00 pp | -0.202 | Comparable |
| F2_SBOOT_SYNTH | 0 | 101 | bottom | TAIL_125 | -0.10 pp | +1.127 | Comparable |
| F2_SBOOT_SYNTH | 0 | 101 | main | DIFFUSE_125 | +1.56 pp | -0.572 | Comparable |
| F2_SBOOT_SYNTH | 0 | 101 | main | TAIL_050 | +0.98 pp | -0.527 | Comparable |
| F2_SBOOT_SYNTH | 0 | 101 | main | TAIL_125 | +2.25 pp | -0.259 | Comparable |
| F2_SBOOT_SYNTH | 0 | 101 | time | TAIL_125 | +3.12 pp | -0.787 | Comparable |
| F2_SBOOT_SYNTH | 0 | 102 | main | DIFFUSE_125 | -2.44 pp | +0.750 | Comparable |
| F2_SBOOT_SYNTH | 0 | 102 | main | TAIL_050 | +0.29 pp | -0.306 | Comparable |
| F2_SBOOT_SYNTH | 0 | 102 | main | TAIL_125 | -0.49 pp | -0.404 | Comparable |
| F2_SBOOT_SYNTH | 0 | 102 | time | TAIL_125 | +1.66 pp | -1.034 | Comparable |
| F2_SBOOT_SYNTH | 1 | 101 | bottom | DIFFUSE_125 | +0.78 pp | +0.169 | Comparable |
| F2_SBOOT_SYNTH | 1 | 101 | bottom | TAIL_125 | +4.00 pp | -1.813 | Comparable |
| F2_SBOOT_SYNTH | 1 | 101 | main | DIFFUSE_125 | -0.49 pp | +0.392 | Comparable |
| F2_SBOOT_SYNTH | 1 | 101 | main | TAIL_050 | -0.78 pp | +0.389 | Comparable |
| F2_SBOOT_SYNTH | 1 | 101 | main | TAIL_125 | -0.78 pp | +0.205 | Comparable |
| F2_SBOOT_SYNTH | 1 | 101 | time | TAIL_125 | -0.10 pp | +0.094 | Comparable |
| F2_SBOOT_SYNTH | 1 | 102 | main | DIFFUSE_125 | +0.98 pp | -0.227 | Comparable |
| F2_SBOOT_SYNTH | 1 | 102 | main | TAIL_050 | +1.27 pp | -0.390 | Comparable |
| F2_SBOOT_SYNTH | 1 | 102 | main | TAIL_125 | +3.03 pp | -1.044 | Comparable |
| F2_SBOOT_SYNTH | 1 | 102 | time | TAIL_125 | +4.10 pp | -1.289 | Comparable |

For the primary F2 TAIL contrast, the paired loss intervals below are conditional on each fit, donor and realized CAL threshold.

- Panel 0, reference `TEMP_QML`. Paired loss difference -0.259 days [-0.925, +0.408]. Risk comparable.
- Panel 1, reference `TEMP_QML`. Paired loss difference +0.205 days [-0.313, +0.724]. Risk comparable.
- Panel 0, reference `TEMP_QML_TIME_MATCHED`. Paired loss difference -0.787 days [-1.540, -0.034]. Risk comparable.
- Panel 1, reference `TEMP_QML_TIME_MATCHED`. Paired loss difference +0.094 days [-0.468, +0.656]. Risk comparable.

## Conditional intervals and time matching

Capped loss combines recall and delay, so a lower value does not show earlier alarms among detected paths. Seeds within a panel share evaluation paths. Rows from one panel are therefore dependent and every tally describes rows only. F1 is a control and informs no arm choice.

TAIL_125 capped loss, JEPA minus the reference, with 95% intervals conditional on each fit, donor and realized CAL threshold. A detection contrast that fails risk comparability is labelled and stays descriptive.

| Generator | Panel | Seed | Reference | Δ capped loss, days | Risk |
| --- | ---: | ---: | --- | --- | --- |
| F2_SBOOT_SYNTH | 0 | 101 | TEMP_QML | -0.259 [-0.925, +0.408] | Comparable |
| F2_SBOOT_SYNTH | 1 | 101 | TEMP_QML | +0.205 [-0.313, +0.724] | Comparable |
| F2_SBOOT_SYNTH | 0 | 102 | TEMP_QML | -0.404 [-1.002, +0.194] | Comparable |
| F2_SBOOT_SYNTH | 1 | 102 | TEMP_QML | -1.044 [-1.533, -0.554] | Comparable |
| F2_SBOOT_SYNTH | 0 | 101 | TEMP_QML_TIME_MATCHED | -0.787 [-1.540, -0.034] | Comparable |
| F2_SBOOT_SYNTH | 1 | 101 | TEMP_QML_TIME_MATCHED | +0.094 [-0.468, +0.656] | Comparable |
| F2_SBOOT_SYNTH | 0 | 102 | TEMP_QML_TIME_MATCHED | -1.034 [-1.712, -0.356] | Comparable |
| F2_SBOOT_SYNTH | 1 | 102 | TEMP_QML_TIME_MATCHED | -1.289 [-1.858, -0.720] | Comparable |
| F1_SYNTH_PARAM (control) | 0 | 101 | TEMP_QML | -1.790 [-2.585, -0.995] | Comparable |
| F1_SYNTH_PARAM (control) | 1 | 101 | TEMP_QML | -2.222 [-2.974, -1.469] | Comparable |
| F1_SYNTH_PARAM (control) | 0 | 102 | TEMP_QML | -2.089 [-2.839, -1.339] | Comparable |
| F1_SYNTH_PARAM (control) | 1 | 102 | TEMP_QML | -0.674 [-1.321, -0.026] | Comparable |
| F1_SYNTH_PARAM (control) | 0 | 101 | TEMP_QML_TIME_MATCHED | -3.172 [-3.948, -2.395] | Comparable |
| F1_SYNTH_PARAM (control) | 1 | 101 | TEMP_QML_TIME_MATCHED | -2.271 [-3.277, -1.266] | Comparable |
| F1_SYNTH_PARAM (control) | 0 | 102 | TEMP_QML_TIME_MATCHED | -3.141 [-3.967, -2.314] | Comparable |
| F1_SYNTH_PARAM (control) | 1 | 102 | TEMP_QML_TIME_MATCHED | -1.676 [-2.361, -0.991] | Comparable |

- F2_SBOOT_SYNTH, reference `STATIC`. 4 rows with 1 negative differences, 0 intervals below zero and 3 above zero. 0 rows fail risk comparability.
- F2_SBOOT_SYNTH, reference `TEMP_QML`. 4 rows with 3 negative differences, 1 intervals below zero and 0 above zero. 0 rows fail risk comparability.
- F2_SBOOT_SYNTH, reference `TEMP_QML_TIME_MATCHED`. 4 rows with 3 negative differences, 3 intervals below zero and 0 above zero. 0 rows fail risk comparability.
- F1_SYNTH_PARAM (control), reference `STATIC`. 4 rows with 0 negative differences, 0 intervals below zero and 0 above zero. 0 rows fail risk comparability.
- F1_SYNTH_PARAM (control), reference `TEMP_QML`. 4 rows with 4 negative differences, 4 intervals below zero and 0 above zero. 0 rows fail risk comparability.
- F1_SYNTH_PARAM (control), reference `TEMP_QML_TIME_MATCHED`. 4 rows with 4 negative differences, 4 intervals below zero and 0 above zero. 0 rows fail risk comparability.

The time-matched rows above show the effect of matching training time. The realised L4 seconds below carry no assumption of strict equality.

| Generator | Panel | Seed | JEPA L4 seconds | Time-matched L4 seconds | Ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| F2_SBOOT_SYNTH | 0 | 101 | 10.21 | 10.38 | 1.017 |
| F2_SBOOT_SYNTH | 1 | 101 | 9.36 | 9.89 | 1.057 |
| F2_SBOOT_SYNTH | 0 | 102 | 10.15 | 10.01 | 0.986 |
| F2_SBOOT_SYNTH | 1 | 102 | 9.49 | 9.71 | 1.023 |
| F1_SYNTH_PARAM | 0 | 101 | 10.08 | 10.02 | 0.994 |
| F1_SYNTH_PARAM | 1 | 101 | 9.46 | 9.72 | 1.027 |
| F1_SYNTH_PARAM | 0 | 102 | 9.60 | 10.02 | 1.044 |
| F1_SYNTH_PARAM | 1 | 102 | 10.14 | 9.65 | 0.951 |

Normal HOLD covariance QML, JEPA minus the reference. Negative values mean lower QML. These rows are read independently of the risk filter.

- F2_SBOOT_SYNTH, reference `STATIC`. 4 rows with 0 negative differences, 0 intervals below zero and 4 above zero.
- F2_SBOOT_SYNTH, reference `TEMP_QML`. 4 rows with 4 negative differences, 4 intervals below zero and 0 above zero.
- F2_SBOOT_SYNTH, reference `TEMP_QML_TIME_MATCHED`. 4 rows with 4 negative differences, 4 intervals below zero and 0 above zero.
- F1_SYNTH_PARAM (control), reference `STATIC`. 4 rows with 0 negative differences, 0 intervals below zero and 4 above zero.
- F1_SYNTH_PARAM (control), reference `TEMP_QML`. 4 rows with 4 negative differences, 4 intervals below zero and 0 above zero.
- F1_SYNTH_PARAM (control), reference `TEMP_QML_TIME_MATCHED`. 4 rows with 4 negative differences, 4 intervals below zero and 0 above zero.

## Training cost and normal prediction

| Generator | Panel | Seed | Method | Examples | CPU seconds | L4 seconds | HOLD QML |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| F1_SYNTH_PARAM | 0 | 101 | JEPA_PRETRAIN_QML | 204,800 | 10.09 | 10.08 | 6.629 |
| F1_SYNTH_PARAM | 0 | 101 | TEMP_QML | 204,800 | 8.25 | 7.51 | 7.022 |
| F1_SYNTH_PARAM | 0 | 101 | TEMP_QML_TIME_MATCHED | 272,512 | 10.79 | 10.02 | 7.176 |
| F1_SYNTH_PARAM | 1 | 101 | JEPA_PRETRAIN_QML | 204,800 | 9.44 | 9.46 | 7.355 |
| F1_SYNTH_PARAM | 1 | 101 | TEMP_QML | 204,800 | 7.15 | 7.17 | 7.896 |
| F1_SYNTH_PARAM | 1 | 101 | TEMP_QML_TIME_MATCHED | 272,512 | 9.69 | 9.72 | 8.101 |
| F1_SYNTH_PARAM | 0 | 102 | JEPA_PRETRAIN_QML | 204,800 | 9.61 | 9.60 | 6.721 |
| F1_SYNTH_PARAM | 0 | 102 | TEMP_QML | 204,800 | 8.38 | 7.63 | 7.110 |
| F1_SYNTH_PARAM | 0 | 102 | TEMP_QML_TIME_MATCHED | 272,128 | 10.76 | 10.02 | 7.283 |
| F1_SYNTH_PARAM | 1 | 102 | JEPA_PRETRAIN_QML | 204,800 | 10.12 | 10.14 | 7.367 |
| F1_SYNTH_PARAM | 1 | 102 | TEMP_QML | 204,800 | 7.21 | 7.23 | 7.885 |
| F1_SYNTH_PARAM | 1 | 102 | TEMP_QML_TIME_MATCHED | 272,128 | 9.62 | 9.65 | 8.088 |
| F2_SBOOT_SYNTH | 0 | 101 | JEPA_PRETRAIN_QML | 204,800 | 10.19 | 10.21 | 6.840 |
| F2_SBOOT_SYNTH | 0 | 101 | TEMP_QML | 204,800 | 7.17 | 7.19 | 7.303 |
| F2_SBOOT_SYNTH | 0 | 101 | TEMP_QML_TIME_MATCHED | 281,728 | 11.12 | 10.38 | 7.548 |
| F2_SBOOT_SYNTH | 1 | 101 | JEPA_PRETRAIN_QML | 204,800 | 9.33 | 9.36 | 6.668 |
| F2_SBOOT_SYNTH | 1 | 101 | TEMP_QML | 204,800 | 7.01 | 7.04 | 7.201 |
| F2_SBOOT_SYNTH | 1 | 101 | TEMP_QML_TIME_MATCHED | 281,728 | 9.86 | 9.89 | 7.451 |
| F2_SBOOT_SYNTH | 0 | 102 | JEPA_PRETRAIN_QML | 204,800 | 10.16 | 10.15 | 6.829 |
| F2_SBOOT_SYNTH | 0 | 102 | TEMP_QML | 204,800 | 8.33 | 7.59 | 7.303 |
| F2_SBOOT_SYNTH | 0 | 102 | TEMP_QML_TIME_MATCHED | 273,280 | 10.75 | 10.01 | 7.526 |
| F2_SBOOT_SYNTH | 1 | 102 | JEPA_PRETRAIN_QML | 204,800 | 9.47 | 9.49 | 6.684 |
| F2_SBOOT_SYNTH | 1 | 102 | TEMP_QML | 204,800 | 7.11 | 7.13 | 7.199 |
| F2_SBOOT_SYNTH | 1 | 102 | TEMP_QML_TIME_MATCHED | 273,280 | 9.67 | 9.71 | 7.474 |

Command accounting charged 0.603 L4-hours as GPU allocation wall time and 0.608 CPU core-hours. [Detailed measurements](METRICS.csv)

## Volatility-only control

VOL is a separate alternative. The endpoint is the first alarm in [126,251), alongside the matched null incidence in the same window.

| Generator | Panel | Seed | Arm | VOL incidence | Matched null incidence |
| --- | ---: | ---: | --- | ---: | ---: |
| F1_SYNTH_PARAM | 0 | 101 | JEPA_PRETRAIN_QML | 4.69% | 1.71% |
| F1_SYNTH_PARAM | 0 | 101 | STATIC | 10.94% | 2.15% |
| F1_SYNTH_PARAM | 0 | 101 | TEMP_QML | 6.45% | 1.81% |
| F1_SYNTH_PARAM | 1 | 101 | JEPA_PRETRAIN_QML | 8.40% | 1.90% |
| F1_SYNTH_PARAM | 1 | 101 | STATIC | 10.35% | 2.05% |
| F1_SYNTH_PARAM | 1 | 101 | TEMP_QML | 9.38% | 1.56% |
| F1_SYNTH_PARAM | 0 | 102 | JEPA_PRETRAIN_QML | 7.03% | 1.71% |
| F1_SYNTH_PARAM | 0 | 102 | STATIC | 10.94% | 2.15% |
| F1_SYNTH_PARAM | 0 | 102 | TEMP_QML | 8.01% | 1.66% |
| F1_SYNTH_PARAM | 1 | 102 | JEPA_PRETRAIN_QML | 9.57% | 1.95% |
| F1_SYNTH_PARAM | 1 | 102 | STATIC | 10.35% | 2.05% |
| F1_SYNTH_PARAM | 1 | 102 | TEMP_QML | 8.20% | 1.81% |
| F2_SBOOT_SYNTH | 0 | 101 | JEPA_PRETRAIN_QML | 5.27% | 2.00% |
| F2_SBOOT_SYNTH | 0 | 101 | STATIC | 9.18% | 1.66% |
| F2_SBOOT_SYNTH | 0 | 101 | TEMP_QML | 6.05% | 1.61% |
| F2_SBOOT_SYNTH | 1 | 101 | JEPA_PRETRAIN_QML | 5.86% | 1.51% |
| F2_SBOOT_SYNTH | 1 | 101 | STATIC | 7.62% | 1.42% |
| F2_SBOOT_SYNTH | 1 | 101 | TEMP_QML | 8.20% | 2.05% |
| F2_SBOOT_SYNTH | 0 | 102 | JEPA_PRETRAIN_QML | 7.23% | 2.00% |
| F2_SBOOT_SYNTH | 0 | 102 | STATIC | 9.18% | 1.66% |
| F2_SBOOT_SYNTH | 0 | 102 | TEMP_QML | 7.23% | 2.00% |
| F2_SBOOT_SYNTH | 1 | 102 | JEPA_PRETRAIN_QML | 7.03% | 1.51% |
| F2_SBOOT_SYNTH | 1 | 102 | STATIC | 7.62% | 1.42% |
| F2_SBOOT_SYNTH | 1 | 102 | TEMP_QML | 7.62% | 1.07% |

## Targeted diagnostics

The previous F2 oracle receives the unshifted bootstrap path’s previous donor index. Conditional on it, the next null row is the cyclic successor with probability 20/21 and a uniformly drawn donor row with probability 1/21. Its conditional mean and covariance both enter the working score. V2 holds the basis fixed and separates these sources of information. The neural arrays are built solely from observations and TRAIN parameters.

| Panel | Privileged input | Recall | Full HOLD FPR | Capped loss |
| ---: | --- | ---: | ---: | ---: |
| 0 | ORACLE_COV_DEPLOY_MEAN | 98.83% | 6.69% | 66.514 |
| 0 | ORACLE_MEAN_COV | 98.83% | 6.40% | 64.353 |
| 0 | ORACLE_MEAN_STATIC | 95.51% | 5.42% | 87.736 |
| 0 | STATIC | 25.49% | 5.13% | 116.419 |
| 1 | ORACLE_COV_DEPLOY_MEAN | 87.11% | 4.64% | 94.048 |
| 1 | ORACLE_MEAN_COV | 95.90% | 4.39% | 95.050 |
| 1 | ORACLE_MEAN_STATIC | 16.41% | 5.18% | 121.395 |
| 1 | STATIC | 8.50% | 4.59% | 122.236 |

PCA_BOTTOM8 is a TAIL-informed control fitted on TRAIN. STATIC and both fitted temporal arms use the same eight lowest-variance axes and a fresh CAL cohort. Each comparison between the two bases below is descriptive.

| Panel | Scenario | Arm | Spread recall | Bottom-eight recall | Spread FPR | Bottom-eight FPR |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 0 | DIFFUSE_125 | JEPA_PRETRAIN_QML | 19.04% | 13.28% | 5.08% | 4.64% |
| 0 | DIFFUSE_125 | STATIC | 20.31% | 12.79% | 5.13% | 5.18% |
| 0 | DIFFUSE_125 | TEMP_QML | 17.48% | 13.28% | 4.39% | 5.27% |
| 0 | TAIL_125 | JEPA_PRETRAIN_QML | 24.12% | 56.54% | 5.08% | 4.64% |
| 0 | TAIL_125 | STATIC | 25.49% | 58.79% | 5.13% | 5.18% |
| 0 | TAIL_125 | TEMP_QML | 21.88% | 56.64% | 4.39% | 5.27% |
| 1 | DIFFUSE_125 | JEPA_PRETRAIN_QML | 10.25% | 18.46% | 4.54% | 4.79% |
| 1 | DIFFUSE_125 | STATIC | 12.21% | 23.93% | 4.59% | 4.93% |
| 1 | DIFFUSE_125 | TEMP_QML | 10.74% | 17.68% | 5.18% | 4.39% |
| 1 | TAIL_125 | JEPA_PRETRAIN_QML | 7.32% | 64.84% | 4.54% | 4.79% |
| 1 | TAIL_125 | STATIC | 8.50% | 69.14% | 4.59% | 4.93% |
| 1 | TAIL_125 | TEMP_QML | 8.11% | 60.84% | 5.18% | 4.39% |

The oracle diagnostics use Gaussian working moments for the synthetic donor distribution. They do not measure an exact likelihood or true KL. The risk intervals and inference remain conditional on the fitted objects, calibration and donor bank.

[Detailed metrics](METRICS.csv) · [Paired contrasts](PAIRED.csv) · [F2 curves](COURVES.png)
