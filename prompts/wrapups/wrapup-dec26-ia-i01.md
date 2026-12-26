# IA I01 per-background calibration at K20

## Context

The pilot reran the original R1 score and directions with root seed `2026122601` and separate thresholds for each background. For each arm and nominal level, the threshold is the larger of the CLEAN and QUARTER_X2 CAL thresholds in that background. The background family is assumed known. Calibration used 256 bases per stratum, HOLD used 512 and ALT used 128 paired bases. Identity and shrunk-full R1 are deployable under that background assumption. The true covariance arm is a privileged diagnostic.

## Validated Results

Attained HOLD false alarms at nominal 5%, out of 512 bases per cell:

| Background | Stratum | Identity | Shrunk full | True covariance |
| --- | --- | ---: | ---: | ---: |
| Gaussian | CLEAN | 9 | 12 | 14 |
| Gaussian | QUARTER_X2 | 10 | 10 | 14 |
| IID t7 | CLEAN | 8 | 10 | 6 |
| IID t7 | QUARTER_X2 | 12 | 14 | 7 |
| GARCH-t7 | CLEAN | 19 | 9 | 6 |
| GARCH-t7 | QUARTER_X2 | 21 | 12 | 5 |

Across all 54 HOLD cells, the two observed exceedances were the GARCH-t7 shrunk-full strata at nominal 1%, each with 6/512 false alarms. All 27 cutoffs used the declared order-statistic ranks and within-family maxima. The 18 causal perturbation cells had zero score and shrinkage prefix differences. The 54 ALT cells retained all 256 signed first-hit classifications, with 128 bases per paired contrast.

At nominal 5% on GARCH-t7, the shrunk-full arm's capped-loss difference relative to identity was −9.09 days on CLEAN (pointwise 95% interval [−12.08, −6.09]) and −4.91 days on QUARTER_X2 ([−7.54, −2.27]). Useful recall increased by 15.23 and 18.75 percentage points, respectively. On Gaussian QUARTER_X2, capped loss increased by 2.95 days ([1.19, 4.72]) at equal observed HOLD risk. On Gaussian CLEAN and iid t7 CLEAN, lower capped loss accompanied higher observed HOLD risk at nominal 5%.

The results use one fitted synthetic world per background and pointwise intervals over bases. The attained-risk comparison is descriptive. The t7 increments are working scores and the calibration endpoint is first hit within the fixed epoch.

## Errors and Dead Ends

The first Opus launch ended without a receipt. A subsequent launch initially rejected a mispositioned prompt argument. The corrected delivery returned the completed source and tests as `claude-opus-5-6`. Codex checked source identity and ran the targeted I01 and original R1 tests (25 passed). The K20 run completed with exit 0.

## Current State

The aggregate data are under `results/dec26_ia/i01_r1_background_k20/`. The experiment and regression test are `experiments/dec26_ia_i01.py` and `tests/test_dec26_ia_i01.py`. The original `experiments/ia_day_variance_score.py` is unchanged. The Opus-delivered runner SHA-256 is `b142490f5861bcf5d8f7bd2a7cbbbe27e9051c63aae5c8f9ed1c4c75c194e470` and the test SHA-256 is `d43382ccc03f6ac3eec7d4b2b9ec1691e9456dc0e0a4f7892e56d8b31dca4c87`.

| Artifact | SHA-256 |
| --- | --- |
| DESIGN.json | `1ad5a2b3aed6b0a678faad73720870b0e318ff6fcfdd202e212673bd7454e4f0` |
| PROFILE.csv | `17cf86440f2a6b338cf15dc3bde76ae4b452834c75c9740c12f8c4f1be54fe17` |
| CAUSALITY.csv | `6103341d77c732a6da4f6e8edf14cd5c6241add14965efc4a0ffa9b8f57b2664` |
| CALIBRATION.csv | `cf4b045238a3f9a1e0c781b3dac958537c33b3e42fe663d1e001d967127cade5` |
| HOLD.csv | `aa572d887229078d883733fe058c193d21304f0e5f960e1fe1ec4ef921ed9315` |
| METRIC.csv | `d95bcc1d088a8069df7f180731cba79ff48fe32cdba7707baae901a9fbd084cb` |
| OUTCOMES.csv | `3cdeeaa446d133b1ddf8da73f1aa77db1a7f0b993939f88200011050e2f05e34` |
| PAIRED.csv | `2080620e4152dbb4905f51c45b88aa66376b319d39e18e9d1e36aa86e6e7a69d` |
| COST.csv | `aeff66d67abe9139c0796a848083ceebb0a3d0594efa6a0bcc2ef61b864e1f15` |

## Vigilance Points

Within-background calibration assumes the family is known. The weak, equal-J and broad-composite conditions remain open. The pilot has only three metric arms and leaves the contribution of off-diagonal terms unresolved.

## Recommendations

I02 adds the diagonal of the original shrunk covariance on a new K20 cohort with a shared path per base. Compare it to both identity and full R1 before profiling selected arms at K97.
