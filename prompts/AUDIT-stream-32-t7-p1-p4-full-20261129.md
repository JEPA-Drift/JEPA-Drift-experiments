# Stream 32 · Full Student-t7 P1+P4 scientific report

29 November 2026 UTC · Gate 3C · `DESCRIPTIVE_NOMINAL` · `FIT_CONDITIONAL`

## F2 decision point

On `F2_STRUCTURED_RESIDUAL` with the DEV-selected prior, INFO took **79.7065 days** and FULL_K **75.6690 days**. The directly paired contrast `D = RMST_INFO_S2_DEV − RMST_FULL_K_S2_DEV` is **+4.0375 days**, with nominal 95% CI **[3.415975, 4.6675125]**. The interval lies entirely above zero. FULL_K is faster by 4.0375 days, or 5.065% relative to INFO. Both policies detected 2,000 of 2,000 paths.

HOLD FPR was 5.575% for INFO and 4.780% for FULL_K. Both cells are `NULL_VALIDATED` by the individual Clopper–Pearson rule. The paired FPR difference is **+0.795 percentage points**, with a nominal TOST 90% interval of **[+0.501893, +1.089469] pp** and a historical-parity interval of **[+0.415813, +1.176463] pp**. Both upper limits exceed the +1 pp margin. The result describes a shorter RMST for FULL_K at the attained FPRs. Observed FPR equivalence is unestablished.

At COMMON, the direct F2 INFO-minus-FULL_K contrast is −1.6470 days, CI [−2.1535, −1.1620], with observed FPR equivalence under both readings. With the DEV prior, the F2 RMST ordering reverses. The historical Gaussian DEV results were 66.441 days for INFO and 63.893 days for FULL_K, giving an earlier point difference of about +2.548 days. The campaigns have separate fits and cohorts. The Gaussian point difference provides historical context. The choice between D6 with both priors and advancing Priority 3 remains with the researcher. [Current paired exports](../results/pca_info_online/t7-p1-p4-full/aggregates.csv) · [Historical Gaussian ALT outcomes](../results/pca_info_online/full-gaussian/trials_summary.csv)

## Design, sizes and uncertainty

Study subject `FITTED_LW_T7`, `N=239`, `RESIDUAL`, `fit_id=0`. The frozen design uses H = 250, K = 20, T_fit = 1,000, I_star = 0.25, alpha = 0.05, gamma_M = 504, the window 128, a ±1 pp FPR equivalence margin, eps_v = 0.01 and a 10% HEAD margin. INFO abbreviates `ONLINE_INFO_MIX_W128`, PREFIX abbreviates `ONLINE_PREFIX_MIX_W128`. F0, F1, F2 and HEAD denote `F0_ISOTROPIC_RESIDUAL`, `F1_TAIL_RESIDUAL`, `F2_STRUCTURED_RESIDUAL` and `F_HEAD_RESIDUAL`, respectively.

DEV used 1,000 null paths and 200 paths per ALT family for evaluation, with 100 DEV_LIB paths per family. The independent CAL cohort has 10,000 paths per effective cell, with the policy groups COMMON and S2_DEV. NULL_PLAN used 2,000 paths with m = 3, eta = 0.10, beta = 0.20 and a [2,000, 20,000] HOLD range. It froze 20,000 HOLD paths with `PLAN_CAPPED_EXPECT_INCONCLUSIVE`. All six realized HOLD cells meet the individual CP rule and are `NULL_VALIDATED`. There are zero realized `NULL_INCONCLUSIVE` and zero `NULL_FAILED` in this publication. A contrast touching a failed cell would carry `NULL_FAILED — NOT_CLAIMABLE`. The plan-level flag records sizing and is preserved in `issues.csv`. HOLD pairs share 20,000 path identities. Each family uses 2,000 ALT paths shared by all six cells.

RMST is mean first-alarm day capped at H. Candidate minus reference and 100 × (candidate / reference − 1) give the absolute and relative changes, so negative values mean fewer days. ALT intervals are nominal 95% paired percentile bootstrap intervals with B = 10,000 and deff = 1 for independent paths conditional on the fit. Individual HOLD intervals are 95% Clopper–Pearson. Tango intervals are paired score approximations with three readings. The equivalence readings are TOST 90% and historical parity with tail 0.05/3. These are descriptions at fit 0 with no simultaneous coverage across the reported contrasts. Information, geometry and cost use the Gaussian proxy. Selection dynamics are empirical. The campaign supplies no martingale or e-process guarantee for Student-t7. [Frozen descriptor](../logs/stream-32-t7-p1-p4/a2/r12-describe-full.json) · [NULL_PLAN](../results/pca_info_online/t7-p1-p4-full/null_plan_summary.csv) · [Pre-ALT audit](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.pre-alt.json) · [ALT audit](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.alt.json)

## DEV prior and calibrated cells

`s2_common = 0.0034068772765664954`. DEV selected multiplier **4** and `s2_dev = 0.013627509106265982`. The retained identification is `S2_DEV_DISTINCT`. The score J is mean DEV RMST over the three policies and four families at the common nominal DEV alpha. Each policy/candidate used its own DEV threshold with rank and strict exceedance count 49. The DEV fixed-d choice was 20.

| Multiplier | s² | DEV J (days) |
| --- | --- | --- |
| 1 | 0.0034068772765664954 | 93.18208333333332 |
| 4 | 0.013627509106265982 | 76.63875 |
| 16 | 0.054510036425063926 | 82.83 |
| 64 | 0.2180401457002557 | 166.32583333333335 |

| Prior | Policy | policy_id | calibration_id | CAL threshold h | HOLD hits / n | FPR % | 95% CP % | HOLD class |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| COMMON | INFO | `801093c8449e7534` | `c6020f9440d195ad` | 2.783670219 | 1038 / 20000 | 5.190 | [4.9343, 5.4554] | `NULL_VALIDATED` |
| COMMON | PREFIX | `55d680a6436852df` | `2eb68a6577079752` | 4.678118475 | 970 / 20000 | 4.850 | [4.6025, 5.1073] | `NULL_VALIDATED` |
| COMMON | FULL_K | `95597b3bd2b07578` | `daf839f890abb664` | 5.252380622 | 933 / 20000 | 4.665 | [4.4221, 4.9177] | `NULL_VALIDATED` |
| S2_DEV | INFO | `cd3dbec3b4c0df51` | `7025918684d4b259` | 5.019801060 | 1115 / 20000 | 5.575 | [5.3104, 5.8492] | `NULL_VALIDATED` |
| S2_DEV | PREFIX | `a1000ff4df46d785` | `e4a5aec013bed007` | 7.216111364 | 931 / 20000 | 4.655 | [4.4124, 4.9075] | `NULL_VALIDATED` |
| S2_DEV | FULL_K | `93dffefcae809f2d` | `d73a1b11ee6a1787` | 7.702217228 | 956 / 20000 | 4.780 | [4.5342, 5.0355] | `NULL_VALIDATED` |

[DEV grid and family-level scores](../results/pca_info_online/t7-p1-p4-full/dev_summary.csv) · [CAL](../results/pca_info_online/t7-p1-p4-full/calibration.csv) · [HOLD and ALT](../results/pca_info_online/t7-p1-p4-full/trials_summary.csv)

## Cell outcomes on ALT

| Family | Prior | Policy | RMST days | Detected / n (%) | Censored / n (%) |
| --- | --- | --- | --- | --- | --- |
| F0 | COMMON | INFO | 94.4815 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F0 | COMMON | PREFIX | 93.7430 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F0 | COMMON | FULL_K | 91.2490 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F0 | S2_DEV | INFO | 82.3625 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F0 | S2_DEV | PREFIX | 77.5920 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F0 | S2_DEV | FULL_K | 73.6940 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F1 | COMMON | INFO | 88.8100 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F1 | COMMON | PREFIX | 101.3345 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F1 | COMMON | FULL_K | 98.9380 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F1 | S2_DEV | INFO | 76.3320 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F1 | S2_DEV | PREFIX | 86.4300 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F1 | S2_DEV | FULL_K | 80.9755 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F2 | COMMON | INFO | 92.0040 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F2 | COMMON | PREFIX | 97.5705 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F2 | COMMON | FULL_K | 93.6510 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F2 | S2_DEV | INFO | 79.7065 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F2 | S2_DEV | PREFIX | 81.7755 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| F2 | S2_DEV | FULL_K | 75.6690 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| HEAD | COMMON | INFO | 77.3845 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| HEAD | COMMON | PREFIX | 86.9990 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| HEAD | COMMON | FULL_K | 87.6525 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| HEAD | S2_DEV | INFO | 64.9835 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| HEAD | S2_DEV | PREFIX | 67.7445 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |
| HEAD | S2_DEV | FULL_K | 69.3700 | 2000 / 2000 (100.00) | 0 / 2000 (0.00) |

[ALT trials](../results/pca_info_online/t7-p1-p4-full/trials_summary.csv)

## A · Historical Gaussian Full versus allocated Student-t7 at COMMON

The historical comparison uses fit 0, N = 239 and RESIDUAL. Cohorts and fitted models are separate across campaigns, so each cross-campaign change is descriptive. Paired ALT intervals and paired Tango readings belong to each campaign's own contrast. A cross-campaign paired interval or FPR equivalence conclusion is unavailable.

The setups are Gaussian `56cf383b01e70dee`, historical T7 `2c0071747a35050c` and allocated T7 `58c34e887d2af9de`. The three COMMON policy IDs match those in the calibrated-cell table. Effective CAL/HOLD counts are 10,000/20,000 for Gaussian and allocated T7 and 2,000/2,000 for historical T7. Each of the 36 ALT cells detects 2,000/2,000 paths with zero censors. RMST and absolute changes are in days.

| Family | Policy | Gaussian G | Historical T7 | Allocated T7 N | N − G | Relative N − G % |
| --- | --- | --- | --- | --- | --- | --- |
| F0 | INFO | 92.2810 | 86.9390 | 94.4815 | +2.2005 | +2.385 |
| F0 | PREFIX | 89.1110 | 84.9885 | 93.7430 | +4.6320 | +5.198 |
| F0 | FULL_K | 86.8755 | 82.8355 | 91.2490 | +4.3735 | +5.034 |
| F1 | INFO | 80.5375 | 75.7465 | 88.8100 | +8.2725 | +10.272 |
| F1 | PREFIX | 90.8960 | 88.3565 | 101.3345 | +10.4385 | +11.484 |
| F1 | FULL_K | 88.6045 | 87.1100 | 98.9380 | +10.3335 | +11.663 |
| F2 | INFO | 86.5700 | 84.4465 | 92.0040 | +5.4340 | +6.277 |
| F2 | PREFIX | 91.2490 | 89.9620 | 97.5705 | +6.3215 | +6.928 |
| F2 | FULL_K | 87.5790 | 86.8735 | 93.6510 | +6.0720 | +6.933 |
| HEAD | INFO | 78.3530 | 73.6460 | 77.3845 | -0.9685 | -1.236 |
| HEAD | PREFIX | 83.6700 | 77.8405 | 86.9990 | +3.3290 | +3.979 |
| HEAD | FULL_K | 85.0860 | 79.3050 | 87.6525 | +2.5665 | +3.016 |

Within-campaign paired RMST differences have the same sign for Gaussian and allocated T7 across the eight COMMON pairs. The historical T7 also has the same point directions. The intervals below are nominal 95% and use INFO minus comparator. The allocated T7 intervals are listed in comparison C.

| Family | Gaussian INFO − PREFIX [CI] | Gaussian INFO − FULL_K [CI] |
| --- | --- | --- |
| F0 | +3.1700 [2.584475, 3.7400375] | +5.4055 [4.8744875, 5.9460] |
| F1 | −10.3585 [−10.8365125, −9.8760] | −8.0670 [−8.5135, −7.6164875] |
| F2 | −4.6790 [−5.2105125, −4.1654875] | −1.0090 [−1.4535125, −0.5640] |
| HEAD | −5.3170 [−5.6945, −4.9460] | −6.7330 [−7.1440125, −6.3270] |

| Historical campaign | Policy | calibration_id | HOLD hits / n | FPR % | 95% CP % | HOLD class |
| --- | --- | --- | --- | --- | --- | --- |
| Gaussian | INFO | `850da9c349a89f9f` | 1169 / 20000 | 5.845 | [5.5744, 6.1251] | `NULL_INCONCLUSIVE` |
| Gaussian | PREFIX | `6479cb5c514fdabb` | 1135 / 20000 | 5.675 | [5.4082, 5.9514] | `NULL_VALIDATED` |
| Gaussian | FULL_K | `37037fb9d51e227c` | 1075 / 20000 | 5.375 | [5.1150, 5.6446] | `NULL_VALIDATED` |
| Historical T7 | INFO | `566dbdd95be5e464` | 116 / 2000 | 5.800 | [4.9638, 6.7340] | `NULL_INCONCLUSIVE` |
| Historical T7 | PREFIX | `73ec7911701c6cb7` | 106 / 2000 | 5.300 | [4.5001, 6.1990] | `NULL_INCONCLUSIVE` |
| Historical T7 | FULL_K | `a0b12abc483ae784` | 114 / 2000 | 5.700 | [4.8709, 6.6272] | `NULL_INCONCLUSIVE` |

| Historical campaign | Paired HOLD contrast | Difference (pp) | Tango 95% (pp) |
| --- | --- | --- | --- |
| Gaussian | INFO − PREFIX | +0.170 | [−0.1655, +0.5059] |
| Gaussian | INFO − FULL_K | +0.470 | [+0.1399, +0.8014] |
| Historical T7 | INFO − PREFIX | +0.500 | [−0.6256, +1.6370] |
| Historical T7 | INFO − FULL_K | +0.100 | [−1.0304, +1.2327] |

The Gaussian nominal Tango intervals fit inside ±1 pp despite its individual INFO `NULL_INCONCLUSIVE`. The historical T7 intervals extend outside the margin, and this study keeps all three historical T7 `NULL_INCONCLUSIVE` labels. No selected historical COMMON cell was `NULL_FAILED`. For Gaussian F2 at DEV, the exact archived FULL_K result is 63.8925 days and the point difference is +2.5485. Both historical F2 DEV cells are `NULL_INCONCLUSIVE` on 2,000 HOLD paths. The archived aggregates have no direct paired INFO_DEV-minus-FULL_K_DEV interval for that comparison.

[Gaussian trials](../results/pca_info_online/full-gaussian/trials_summary.csv) · [Gaussian contrasts](../results/pca_info_online/full-gaussian/aggregates.csv) · [Gaussian audit](AUDIT-stream-32-full-gaussian-20261122.md) · [Historical T7 trials](../results/pca_info_online/t7-full/trials_summary.csv) · [Historical T7 contrasts](../results/pca_info_online/t7-full/aggregates.csv) · [Historical T7 audit](AUDIT-stream-32-t7-full-20261124.md)

## B · DEV prior minus COMMON at fixed policy

All twelve nominal intervals lie below zero. Observed FPR equivalence holds for each policy's cross-prior comparison in both Tango equivalence readings. Those three comparisons were evaluated descriptively after the HOLD size had been frozen. The NULL_PLAN sizing inputs were the four within-prior pairs.

| Family | Candidate − reference | Δ days | 95% paired CI | Δ relative % |
| --- | --- | --- | --- | --- |
| F0 | S2_DEV − COMMON · INFO | -12.1190 | [-12.5485, -11.6820] | -12.827 |
| F0 | S2_DEV − COMMON · PREFIX | -16.1510 | [-16.6070, -15.7010] | -17.229 |
| F0 | S2_DEV − COMMON · FULL_K | -17.5550 | [-17.9985, -17.1125] | -19.239 |
| F1 | S2_DEV − COMMON · INFO | -12.4780 | [-12.8590, -12.0950] | -14.050 |
| F1 | S2_DEV − COMMON · PREFIX | -14.9045 | [-15.4400, -14.3820] | -14.708 |
| F1 | S2_DEV − COMMON · FULL_K | -17.9625 | [-18.5000, -17.4450] | -18.155 |
| F2 | S2_DEV − COMMON · INFO | -12.2975 | [-12.6955, -11.9065] | -13.366 |
| F2 | S2_DEV − COMMON · PREFIX | -15.7950 | [-16.2795, -15.3290] | -16.188 |
| F2 | S2_DEV − COMMON · FULL_K | -17.9820 | [-18.4645, -17.5220] | -19.201 |
| HEAD | S2_DEV − COMMON · INFO | -12.4010 | [-12.7135, -12.0870] | -16.025 |
| HEAD | S2_DEV − COMMON · PREFIX | -19.2545 | [-19.6365, -18.8755] | -22.132 |
| HEAD | S2_DEV − COMMON · FULL_K | -18.2825 | [-18.7395, -17.8335] | -20.858 |

## C · INFO minus PREFIX and INFO minus FULL_K within prior

At COMMON, both policy contrasts satisfy both observed FPR equivalence readings. INFO is slower on F0 and faster on F1, F2 and HEAD by their nominal intervals. At S2_DEV, both FPR equivalence readings fail to establish comparability for each policy contrast. The RMST intervals at the attained FPRs still indicate INFO is slower on F0, faster on F1 and HEAD, and between PREFIX and FULL_K on F2. No new HOLD cell is `NULL_INCONCLUSIVE` or `NULL_FAILED`.

| Family | Candidate − reference | Δ days | 95% paired CI | Δ relative % |
| --- | --- | --- | --- | --- |
| F0 | COMMON · INFO − PREFIX | +0.7385 | [0.2010, 1.2900] | +0.788 |
| F0 | COMMON · INFO − FULL_K | +3.2325 | [2.7115, 3.7815] | +3.543 |
| F0 | S2_DEV · INFO − PREFIX | +4.7705 | [4.1100, 5.4660] | +6.148 |
| F0 | S2_DEV · INFO − FULL_K | +8.6685 | [8.0135, 9.3415] | +11.763 |
| F1 | COMMON · INFO − PREFIX | -12.5245 | [-13.0690, -11.9979] | -12.360 |
| F1 | COMMON · INFO − FULL_K | -10.1280 | [-10.6375, -9.6300] | -10.237 |
| F1 | S2_DEV · INFO − PREFIX | -10.0980 | [-10.8615, -9.3575] | -11.683 |
| F1 | S2_DEV · INFO − FULL_K | -4.6435 | [-5.3200, -3.9745] | -5.734 |
| F2 | COMMON · INFO − PREFIX | -5.5665 | [-6.1470, -5.0125] | -5.705 |
| F2 | COMMON · INFO − FULL_K | -1.6470 | [-2.1535, -1.1620] | -1.759 |
| F2 | S2_DEV · INFO − PREFIX | -2.0690 | [-2.7486, -1.3965] | -2.530 |
| F2 | S2_DEV · INFO − FULL_K | +4.0375 | [3.4160, 4.6675] | +5.336 |
| HEAD | COMMON · INFO − PREFIX | -9.6145 | [-10.0445, -9.1955] | -11.051 |
| HEAD | COMMON · INFO − FULL_K | -10.2680 | [-10.7240, -9.8060] | -11.714 |
| HEAD | S2_DEV · INFO − PREFIX | -2.7610 | [-3.2100, -2.3325] | -4.076 |
| HEAD | S2_DEV · INFO − FULL_K | -4.3865 | [-4.9295, -3.8295] | -6.323 |

### Shared HOLD comparisons for B and C

Each row applies to all four families. The discordances b and c count candidate-only and reference-only alarms on the same HOLD cohort. CI endpoints and differences are in percentage points.

| Candidate − reference | b / c | Δ in pp | Tango 95% | TOST 90% | Parity 96⅔% | TOST / parity equivalent | In plan |
| --- | --- | --- | --- | --- | --- | --- | --- |
| COMMON · INFO − PREFIX | 548 / 480 | +0.340 | [0.0258, 0.6552] | [0.0764, 0.6043] | [-0.0012, 0.6824] | Yes / Yes | Yes |
| COMMON · INFO − FULL_K | 571 / 466 | +0.525 | [0.2098, 0.8418] | [0.2605, 0.7907] | [0.1827, 0.8692] | Yes / Yes | Yes |
| S2_DEV · INFO − PREFIX | 682 / 498 | +0.920 | [0.5844, 1.2581] | [0.6383, 1.2035] | [0.5556, 1.2873] | No / No | Yes |
| S2_DEV · INFO − FULL_K | 717 / 558 | +0.795 | [0.4458, 1.1462] | [0.5019, 1.0895] | [0.4158, 1.1765] | No / No | Yes |
| S2_DEV − COMMON · INFO | 285 / 208 | +0.385 | [0.1681, 0.6047] | [0.2030, 0.5690] | [0.1494, 0.6238] | Yes / Yes | No |
| S2_DEV − COMMON · PREFIX | 332 / 371 | -0.195 | [-0.4560, 0.0650] | [-0.4138, 0.0231] | [-0.4785, 0.0874] | Yes / Yes | No |
| S2_DEV − COMMON · FULL_K | 400 / 377 | +0.115 | [-0.1585, 0.3890] | [-0.1144, 0.3448] | [-0.1821, 0.4127] | Yes / Yes | No |

[Direct paired RMST, HOLD differences and Tango intervals](../results/pca_info_online/t7-p1-p4-full/aggregates.csv)

## HEAD geometry and selection

HEAD used 16 sign profiles on the frozen support. All Gaussian-proxy I_E values were positive. The min / mean / max of f_E are 0.900910 / 0.954645 / 0.994899 and of f_pop are 0.899336 / 0.951669 / 0.991215. The geometry is `GEOMETRY_ALIGNED` with cutoff 0.8. Both priors have `PREFIX_DETECTABLE` at cutoff 0.8 × H = 200 days. The HEAD diagnostic is D_NI = RMST_INFO − 1.10 × RMST_PREFIX. U_PREFIX and the D_NI upper bound use one-sided paired-bootstrap percentiles.

| Prior | D_NI (days) | Nominal U_PREFIX | Nominal D_NI upper | Historical-parity U_PREFIX | Historical-parity D_NI upper |
| --- | --- | --- | --- | --- | --- |
| COMMON | −18.3144 | 87.654525 | −17.9350475 | 87.840 | −17.83615 |
| S2_DEV | −9.53545 | 68.46105 | −9.1524925 | 68.664 | −9.0430675 |

For each phase, family and policy, the reported selection frequencies, dimension counts, switches and Jaccard summaries coincide exactly across COMMON and S2_DEV. The monitor's prior and threshold still differ. Selection summarizes all H scoring steps per path. The switch rate uses successive steps within a path. Jaccard compares with the ALT Gaussian proxy oracle and is reported for ALT only.

| Phase and family | Policy | Paths | Mean dimension | Switch rate | Mean Jaccard |
| --- | --- | --- | --- | --- | --- |
| HOLD H0 | INFO | 20000 | 4.996446 | 0.543955 | — |
| HOLD H0 | PREFIX | 20000 | 15.799921 | 0.169418 | — |
| HOLD H0 | FULL_K | 20000 | 20.000000 | 0.000000 | — |
| ALT F0 | INFO | 2000 | 7.251888 | 0.446823 | 0.483622 |
| ALT F0 | PREFIX | 2000 | 17.247044 | 0.106586 | 0.463310 |
| ALT F0 | FULL_K | 2000 | 20.000000 | 0.000000 | 0.467000 |
| ALT F1 | INFO | 2000 | 4.818614 | 0.345211 | 0.547845 |
| ALT F1 | PREFIX | 2000 | 19.502918 | 0.047078 | 0.166283 |
| ALT F1 | FULL_K | 2000 | 20.000000 | 0.000000 | 0.174875 |
| ALT F2 | INFO | 2000 | 6.212520 | 0.402733 | 0.519966 |
| ALT F2 | PREFIX | 2000 | 18.473934 | 0.078978 | 0.200166 |
| ALT F2 | FULL_K | 2000 | 20.000000 | 0.000000 | 0.212500 |
| ALT HEAD | INFO | 2000 | 4.356994 | 0.316960 | 0.557633 |
| ALT HEAD | PREFIX | 2000 | 5.795866 | 0.107482 | 0.581701 |
| ALT HEAD | FULL_K | 2000 | 20.000000 | 0.000000 | 0.150275 |

<details>
<summary>PC selection frequencies and dimension histograms for both priors</summary>

PC frequency vectors follow PC2 through PC21. Dimension-count vectors follow d = 0 through 20 and sum to n × 250.

~~~text
HOLD H0 INFO
  PC frequency [0.278207,0.2384434,0.2370198,0.2210726,0.2609108,0.228403,0.2786574,0.2273782,0.2368984,0.245815,0.2456674,0.2335566,0.3523942,0.216767,0.241365,0.3148114,0.2500482,0.2450686,0.2102838,0.2336782]
  Dimension count [0,88689,288392,663839,1006967,1081827,877185,551711,277923,112426,37369,10593,2463,479,119,18,0,0,0,0,0]
HOLD H0 PREFIX
  PC frequency [1.0,0.9869452,0.9796384,0.9711738,0.9630592,0.9515452,0.9408734,0.9246288,0.9091694,0.89229,0.8711418,0.8472968,0.8212986,0.7630672,0.7212108,0.6680064,0.5681732,0.4691082,0.344079,0.207216]
  Dimension count [0,65274,36534,42323,40573,57570,53359,81223,77297,84397,105741,119225,129991,291157,209282,266022,499166,495325,625146,684315,1036080]
HOLD H0 FULL_K
  PC frequency [1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0]
  Dimension count [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,5000000]
ALT F0 INFO
  PC frequency [0.365628,0.374066,0.367312,0.35072,0.35879,0.37374,0.364654,0.341874,0.364196,0.362732,0.368796,0.369138,0.39392,0.354448,0.353764,0.376036,0.370582,0.378758,0.352288,0.310446]
  Dimension count [0,3152,4722,14545,31700,54770,77444,87690,81732,64464,42244,22584,10234,3538,897,234,47,3,0,0,0]
ALT F0 PREFIX
  PC frequency [1.0,0.994074,0.991708,0.989038,0.985714,0.982616,0.97779,0.970706,0.963156,0.954032,0.940994,0.926372,0.903426,0.8728,0.838846,0.791966,0.729146,0.638398,0.500016,0.296246]
  Dimension count [0,2963,1183,1335,1662,1549,2413,3542,3775,4562,6519,7311,11473,15313,16977,23440,31410,45374,69191,101885,148123]
ALT F0 FULL_K
  PC frequency [1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0]
  Dimension count [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,500000]
ALT F1 INFO
  PC frequency [0.125078,0.097626,0.0884,0.08567,0.103894,0.08845,0.120078,0.093552,0.105072,0.103678,0.103672,0.102926,0.165666,0.090328,0.131544,0.294298,0.749258,0.742726,0.765814,0.660884]
  Dimension count [0,4761,33476,78807,112135,109286,79071,46920,22071,9312,3150,755,190,50,14,2,0,0,0,0,0]
ALT F1 PREFIX
  PC frequency [1.0,0.995462,0.994988,0.994402,0.993798,0.993276,0.992736,0.992098,0.991384,0.990624,0.989616,0.98864,0.987556,0.986206,0.984796,0.98313,0.980644,0.971988,0.94633,0.745244]
  Dimension count [0,2269,237,293,302,261,270,319,357,380,504,488,542,675,705,833,1243,4328,12829,100543,372622]
ALT F1 FULL_K
  PC frequency [1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0]
  Dimension count [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,500000]
ALT F2 INFO
  PC frequency [0.230882,0.854848,0.270664,0.266272,0.122624,0.145846,0.18932,0.858014,0.132066,0.143288,0.114756,0.10874,0.214864,0.155064,0.153776,0.828754,0.34309,0.161226,0.176404,0.742022]
  Dimension count [0,2985,5284,22931,60230,94065,104535,89975,61175,34311,15640,6202,2032,490,122,19,2,2,0,0,0]
ALT F2 PREFIX
  PC frequency [1.0,0.9954,0.99031,0.987326,0.98474,0.983298,0.982002,0.98068,0.955772,0.948594,0.944088,0.94041,0.936412,0.931778,0.927882,0.92349,0.832156,0.77938,0.743282,0.706934]
  Dimension count [0,2300,2545,1492,1293,721,648,661,12454,3589,2253,1839,1999,2317,1948,2196,45667,26388,18049,18174,353467]
ALT F2 FULL_K
  PC frequency [1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0]
  Dimension count [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,500000]
ALT HEAD INFO
  PC frequency [0.737168,0.666332,0.59097,0.538932,0.273564,0.206072,0.107984,0.072242,0.082878,0.097472,0.097664,0.098118,0.157174,0.087848,0.092992,0.114574,0.08929,0.098652,0.068254,0.078814]
  Dimension count [0,20514,61697,94092,103321,91468,63752,36792,17835,7380,2315,650,163,17,4,0,0,0,0,0,0]
ALT HEAD PREFIX
  PC frequency [1.0,0.988592,0.91696,0.647772,0.446754,0.30424,0.193988,0.164124,0.15263,0.142112,0.13341,0.12506,0.11573,0.10255,0.091994,0.08226,0.069878,0.056598,0.039022,0.022192]
  Dimension count [0,5704,35816,134594,100509,71257,55126,14932,5747,5259,4351,4175,4665,6590,5278,4867,6191,6640,8788,8415,11096]
ALT HEAD FULL_K
  PC frequency [1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0]
  Dimension count [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,500000]
~~~

</details>

[HEAD geometry](../logs/stream-32-t7-p1-p4/a2/3c-full-audit.pre-alt.json) · [HEAD bootstrap](../results/pca_info_online/t7-p1-p4-full/aggregates.csv) · [Selection dynamics](../results/pca_info_online/t7-p1-p4-full/selection_dynamics.csv) · [Proxy selections](../results/pca_info_online/t7-p1-p4-full/selections.csv)

[Gate 3C receipt and binary matrix](RECEIPT-stream-32-t7-p1-p4-full-20261129.md) · [Mapping](../docs/MAPPING.md#stream-32-allocated-student-t7-p1p4-full)
