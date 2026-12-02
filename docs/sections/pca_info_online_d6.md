# Online PCA selection on a symmetrized D3 panel

Stream 32-D6 compares information-based selection (INFO), selection among prefixes in PCA order (PREFIX) and retention of all 20 residual components (FULL_K). The fitted monitor uses PC2–PC21 with a 250-session evaluation horizon. INFO and PREFIX select axes from up to 128 preceding sessions. The empirical background comprises 239 long-history current S&P 500 constituents, with seven disjoint pre-2020 blocks. REF and FIT use separate centered Ledoit–Wolf covariances. REF defines the injected return-space translations and FIT defines the monitoring coordinates. The results are conditional on this survivor panel, its realized blocks and the fixed fits. [Specification](../../prompts/SPEC-stream-32-d6.md) · [Audit](../../prompts/AUDIT-stream-32-d6-20261202.md)

Each path takes a uniformly sampled contiguous segment with replacement and applies one independent Rademacher sign per session across all assets. This preserves daily amplitudes, instantaneous outer products and the temporal sequence of energies. It alters signed autocorrelation and removes signed leverage. The experiment measures response to injected location changes on this background. Diagnostics in FIT coordinates show covariance traces of 3.033 on CAL, 3.725 on HOLD and 5.007 on ALT_NULL. The selection evidence uses Gaussian heuristics and the projected information diagnostics are Gaussian proxies. [Background and geometry diagnostics](../../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/diagnostics.csv)

## Calibration and calendar transport

DEV selected multiplier 1. `S2_DEV` and `S2_COMMON` therefore share the same fitted cell and threshold for each policy. CAL uses the rank of the pathwise maximum on 4,000 paths per effective cell. Its 5% marginal bound applies to a new path sampled from CAL, integrating the calibration draw. At the realized thresholds, the HOLD and ALT_NULL estimates describe transport across calendar blocks. Each rate uses 4,000 paths. [DEV summary](../../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/dev_summary.csv) · [CAL thresholds](../../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/calibration.csv)

| Policy | CAL exceedances | HOLD FPR | ALT_NULL FPR |
| --- | ---: | ---: | ---: |
| INFO | 199 | 9.150% | 38.050% |
| PREFIX | 199 | 31.300% | 52.550% |
| FULL_K | 34 | 89.900% | 70.425% |

All six lower one-sided 95% Clopper–Pearson bounds exceed the 6% tolerance. All between-policy comparisons fail the paired Tango TOST within the ±1 percentage-point margin in both blocks. The bounds and paired intervals quantify Monte Carlo uncertainty conditional on the realized fit, threshold and block. The published status is `NULL_FAILED_NO_GAIN_CLAIM`. [Null checks](../../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/null_checks.csv) · [Paired nulls](../../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/null_pairs.csv)

## Injected shifts at the attained FPR

F2 restricted mean survival time (RMST) through session 250 is 101.861 for INFO, 134.763 for PREFIX and 131.419 for FULL_K under each prior. The corresponding censoring counts are 30, 133 and 110 of 1,000 injections. An alarm on session 250 counts as a detection. The paired INFO−FULL_K difference is −29.558 sessions, with a nominal 95% paired bootstrap interval of [−34.038, −24.890] under both priors. Their interaction is exactly zero by alias identity. F0, F1 and HEAD are descriptive controls. HEAD reaches a minimum FIT alignment fraction of 0.2165 across its 16 sign profiles, below the 0.8 requirement, while PREFIX meets the detectability bound at 80.502 sessions. HEAD remains `HEAD_DESCRIPTIVE_NOT_ALIGNED`. [ALT metrics](../../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_metrics.csv) · [ALT contrasts](../../results/pca_info_online/d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/alt_contrasts.csv)

Historical Student-t7 P1+P4 is an unpaired reference with multiplier 4 and its own calibration and fitted coordinates. D6 specifies a fixed-panel, fixed-fit descriptive reading with calendar transport across observed periods. [Weekly brief](../../POINT-HEBDO-D6-20261202.md) · [T7 audit](../../prompts/AUDIT-stream-32-t7-p1-p4-full-20261129.md) · [Source mapping](../MAPPING.md#stream-32-d6-reduced-descriptive-campaign)
