# P1 power and oracle diagnostics

`JEPA_COND_DEV_20261218` · `EXPLORATORY_NOT_CONFIRMATORY` · `FINAL_GO_ABSENT`

The registered rule found **zero informative development cells** in the 12 tested generator/support/intensity combinations at `J ∈ {.008,.02,.05}`. P1 retains `.002` and `.008` as stress tests and reports all five intensities, including `.125`. The independent replay verified all 558 event rows and 2,062 contrasts from four hashed first-hit archives. [Gate audit](p1_gate_audit.csv) · [Replay checks](p1_replay_audit.json)

## Attained risk and the P1 gate

The single prespecified `RANDOM_WHITE_q` draw was the primary comparator. Each arm used 1,024 CAL trajectory maxima to set one strict boundary. The attained-risk screen required both absolute deviations from 5% and the pairwise FPR gap to be at most 2 percentage points on 2,048 independent HOLD paths. Rank calibration controls the marginal finite-horizon false-alarm probability under exchangeability conditional on the fitted objects and donor bank. The realized CAL threshold and finite HOLD sample can lead to different attained rates.

| Generator | Panel | Fixed-map HOLD risk through day 375 | Fixed-map HOLD incidence in [126,251) |
| --- | ---: | ---: | ---: |
| F1_SYNTH_PARAM | 0 | 5.3223% | 1.8066% |
| F1_SYNTH_PARAM | 1 | 7.5684% | 2.8320% |
| F2_SBOOT_SYNTH | 0 | 4.3457% | 1.4160% |
| F2_SBOOT_SYNTH | 1 | 5.5664% | 2.0020% |

F1's panel 1 reference exceeded the 7% upper DEV tolerance. Its risk status made every fixed-reference comparison ineligible for the two-panel gate. Both F2 panels admitted six deployable baselines, with each baseline below the required 10% two-panel recall at every gate intensity.

| F2 support | Best eligible recall at .008 | At .02 | At .05 |
| --- | ---: | ---: | ---: |
| DIFFUSE | 2.8320% | 2.6367% | 4.7363% |
| TAIL | 2.0996% | 4.1504% | 8.3496% |

The gate therefore reached no comparable headroom test between an eligible intermediate-power baseline and a diagnostic. The exploratory curves retain every arm and panel, including comparisons with risk alerts. [Complete event, loss and risk curves](p1_curves.csv) · [Per-contrast paired risk, recall and loss](p1_paired.csv)

## Oracle information and event estimands

| Arm | Information at the score |
| --- | --- |
| PCA, fixed map, full input, STATIC, EWMA, FACTOR_GARCH | Frozen TRAIN objects, observed past and the current return for scoring. Conditional covariance and null mean use only the observed past. |
| KNOWN_DIRECTION | Raw shift span supplied by the evaluator with onset unknown. Both signs use the same one-dimensional score. |
| KNOWN_ONSET | Raw shift span and actual onset supplied to the evaluator. The scanner can start only at that onset. |
| ORACLE_STATE | Null simulator states, including F1 unshifted latent volatility history and F2 donor-index state. The working moments use this privileged state. |
| STATIC_MULTISCALE | Same STATIC score and information with a single equal-weight mixture at variance ratios 1/4, 1 and 4, before maximization across origins and calibration. |

The Gaussian quadratic is a working score for F1 Student blocks and the F2 empirical-bootstrap law. The oracle curves measure performance with the stated extra access. They carry neither an exact likelihood/KL reading nor an optimality claim. F2's TRAIN-only ridge VAR(1) selected ridge 1 on both panels. All four GJR forecasts fit. [Fit and seed metadata](p1_fits.json)

Each location comparison uses 512 independent base paths and retains the two signed paths within each base. A prealarm, in-window first hit, late hit or no alarm contributes to one disjoint category. Loss is zero-based lag inside `[126,251)` and 125 days otherwise. Matched HOLD incidence uses the same interval and first-hit definition. VOL rows use the separate 1.5 variance multiplier and report nuisance incidence. For example, on F1 panel 0 the fixed map and EWMA had nuisance incidences of 13.2813% and 0.9766%, with respective full HOLD risks of 5.3223% and 4.4922%. These are diagnostic results with the associated null risks shown.

[Panel 0 curves, PDF](../../../figures/jepa_cond/P1_power_loss_panel0.pdf) · [Panel 1 curves, PDF](../../../figures/jepa_cond/P1_power_loss_panel1.pdf) · [Hashed local per-path references](p1_first_hit_references.json) · [Independent replay and plotting script](../../../experiments/jepa_cond/p1_report.py)
