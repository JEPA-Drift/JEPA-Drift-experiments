# Physical RMS and fitted geometry in the K97 Gaussian pilot

## Decision

Physical-coordinate RMS reduced capped loss at either fixed geometry in the declared RAW_FIXED scale world. At nominal 5%, the paired difference was −15.35 monitored days at G0 and −13.09 at G1. Scaled-stratum HOLD alarm counts fell from 19 to 13 and from 19 to 11 out of 256, respectively. In CLEAN, alarm counts rose from zero to seven and from zero to five. Changing the fitted geometry at fixed normalization produced smaller, mixed effects. The fixed-G0 comparison warrants study under other nuisance supports and timings. [HOLD](p2_gaussian_k97/HOLD.csv) [Paired contrasts](p2_gaussian_k97/PAIRED.csv)

## Frozen design

The synthetic K97 Gaussian source uses 128 CAL and 256 HOLD bases per stratum, and 64 ALT bases per scenario with two coupled signs. A quarter of the physical coordinates is randomly selected for each base and doubles in scale on day 126. CLEAN, RAW_FIXED, and GAUSSIAN_EQUAL_J share base ordering. RAW_FIXED keeps the additive shift fixed under noise scaling. The equal-J alternative uses generator covariance to adjust its shift before monitoring. Each arm uses the maximum of its two stratum-specific CAL path-max cutoffs. The strict comparison starts on day 65, with target onset 126, useful alarm window 126–250, and epoch length 375. State is carried through onset. [Design](p2_gaussian_k97/DESIGN.json) [Calibration](p2_gaussian_k97/CALIBRATION.csv)

G0 whitens the static canonical FIT data. G1 whitens the same FIT data after causal relative RMS. The dynamic arm applies the 32-day physical-coordinate RMS before projection. Two controls apply coordinatewise or global RMS after G0. All six arms share the frozen LR-JS bank. The RMS padding comes from FIT and the transformed FIT means are reported as scalar diagnostics. [Runner](../../experiments/ia_day_precondition_run.py) [FIT maps](p2_gaussian_k97/MAPS.csv)

## RAW_FIXED at nominal 5%

| Arm | HOLD CLEAN /256 | HOLD scaled /256 | ALT early / useful / late / absent | Conditional useful delay | Capped loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| Static G0 | 0 | 19 | 0 / 12 / 13 / 103 | 79.33 | 120.72 |
| Static G1 | 0 | 19 | 0 / 11 / 13 / 104 | 75.00 | 120.70 |
| Dynamic G0 | 7 | 13 | 0 / 45 / 68 / 15 | 69.16 | 105.37 |
| Dynamic G1 | 5 | 11 | 0 / 43 / 67 / 18 | 73.26 | 107.62 |
| Postprojection coordinate RMS | 0 | 24 | 0 / 22 / 14 / 92 | 62.50 | 114.26 |
| Postprojection global RMS | 0 | 16 | 0 / 13 / 12 / 103 | 64.15 | 118.82 |

Counts describe 128 signed paths per alternative. Intervals use 64 independent bases after averaging their two signs, with design effect one at the base level. Conditional useful delay depends on which paths alarm inside the useful window. The two HOLD strata share bases. Percentages and contrasts describe empirical operating points at common nominal alpha. [Outcomes](p2_gaussian_k97/OUTCOMES.csv) [HOLD](p2_gaussian_k97/HOLD.csv)

| Nominal alpha | RMS added at G0, days [95% interval] | RMS added at G1, days [95% interval] |
| --- | ---: | ---: |
| 1% | −5.41 [−9.02, −1.81] | −5.35 [−8.46, −2.25] |
| 2.5% | −8.81 [−13.73, −3.90] | −7.39 [−11.95, −2.83] |
| 5% | −15.35 [−23.48, −7.22] | −13.09 [−20.21, −5.96] |

At 5%, replacing G0 with G1 changed capped loss by −0.02 [−0.09, 0.06] days with static inputs and by +2.25 [−0.25, 4.75] days with dynamic inputs. The refit lowered the scaled-stratum HOLD count from 13 to 11 within the dynamic arms. In the equal-J alternative, adding RMS at G0 reduced capped loss by 20.16 [12.24, 28.09] days. These intervals are pointwise and conditional on one FIT and the fitted cutoffs. [Paired contrasts](p2_gaussian_k97/PAIRED.csv)

## Mechanistic diagnostic and scope

Across the 16 diagnostic bases, mean exact Gaussian J was 0.18709 under RAW_FIXED and 0.22314 in the equal-J and CLEAN scenarios. All six full-rank arms preserved the conditional Gaussian J. In dynamic G0 under RAW_FIXED, mean past RMS on scaled coordinates moved from 0.992 at onset to 1.984 at day 250. The corresponding unscaled divisor moved from 0.976 to 0.993. Working J for the same arm moved from 0.2453 to 0.2032. The diagnostic uses generator truth and stays outside the detector. [Target diagnostics](p2_gaussian_k97/TARGET.csv) [Past RMS](p2_gaussian_k97/PAST_RMS.csv)

This pilot covers one Gaussian factor geometry, one FIT, and one nuisance magnitude and onset. Transport requires fresh cohorts under different supports, scales and times. P2-R1 was quota-rejected before authoring a patch. This run retains aggregate first-hit classes and FIT mean summaries. The private per-trajectory checkpoint and complete FIT mean vectors are deferred. [Deviations](../../docs/DEVIATIONS.md)

## Generation 2 (25 December): later K20 results

Orchestration moved from Codex to a Claude Code session; implementation code was written by Claude Code Opus 5.6 only. The four items below are exploratory, synthetic, at width 20, and do not extend the K97 reading above. Each report states its own design and limits.

| Item | Reading | Report |
| --- | --- | --- |
| C0, crossed FIT and CAL | With the composite CLEAN and QUARTER_X2 cutoff, the share of cells whose largest HOLD risk exceeds nominal 5% is 0.16 (static) and 0.41 (dynamic). The CAL panel is the larger component of cutoff variance in this design. No delay measurement. | [C0](CALIBRATION_VARIATION_REPORT.md) |
| P7, FIT centre before or after RMS | No measured change in capped loss in any of four cells. | [P7](CENTER_EFFECT_REPORT.md) |
| R0, moments of the working increment | The fitted working score is not a supermartingale under the null. Under the scaled null the null correction is much larger with the static map than after causal RMS. No detection result. | [R0](SCORE_RISK_REPORT.md) |
| R1, variance-aware metric | In the GARCH-t7 cell, capped loss falls by 13.2 [11.5, 14.9] days against the RMS anchor at a lower attained risk. The Gaussian strata are not at matched risk. A gap to the privileged oracle remains. | [R1](VARIANCE_SCORE_REPORT.md) |
| E0, restart and mixture evidence | With a known zero centre, the 1/alpha readings stay below nominal on HOLD. Against the fixed-start product, the mixture of starts gains recall and does not reduce capped loss. | [E0](EVIDENCE_REPORT.md) |

E1, Z2 and the remaining queue items have not been run.
The operation closed on 25 December with partial science; see the [closure summary](../../prompts/wrapups/wrapup-pca-night-day-20261225T025421Z-ia.md).
