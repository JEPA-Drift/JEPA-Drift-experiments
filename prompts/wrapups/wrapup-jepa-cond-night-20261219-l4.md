2026-12-19T05:47:26Z

# JEPA-Cond NIGHT wrap-up

## 1. Context

NIGHT extends the synthetic covariance experiment from `b769d545dfbc4b91c308929ac2d272509f4c2aa9` on `explore/jepa-cond-night-20261219-l4`. The campaign completed the retrospective N1A, fresh N1B, nested N1C, static and neural N2, conditional N3, MOMENT N4A and latent-regime N4B designs. Each official cell kept the declared cohort sizes. Every result carries `EXPLORATORY_NOT_CONFIRMATORY` and `FINAL_GO_ABSENT`.

## 2. Validated results

The 78 new fits included 48 in the fresh F1/F2 grid, six nested fits, 12 retrospective fits and 12 F3 fits. At matched descriptive risk, fixed aligned JEPA reduced fresh TAIL capped loss against STATIC by 0.06–3.34 days across the eight panel–seed readings. Its contrasts against shuffled and MOMENT changed sign. Grouped EWMA had lower HOLD QML across all eight readings and lower TAIL capped loss on both F1 panels at both seeds. Restricting neural optimization to 16×256 observations worsened all six nested contrasts for both QML and TAIL loss at the shared TRAIN anchor.

BANK3 had lower loss than FULL_INPUT on HEAD and TAIL in the four STATIC panels. FULL_INPUT led on isotropic residual directions on all four panels. The F3 filter with known parameters and observed history reduced TAIL capped loss by 11.32 and 25.09 days relative to STATIC. The additional results cover retrospective TAIL, the random bank and PC1 controls, the F1 observed-history filter, and the F2 fixed-covariance mean ablation.

The accounting comprises 9,058 metric rows, 138 privileged diagnostic rows, 32,964 paired contrasts, 390 training rows and 454 geometry rows. The last targeted run passed 65 tests and Pyflakes. Export checks covered unique keys, role sizes, sign aggregation, rank bounds, the matched-risk rule and reuse of the nested paths and unshrunk forecasts. The runner's report command was redirected to the ignored run directory and checked against the public report and the complete paired export.

## 3. Errors and dead ends

STATIC had the best retrospective QML on all four panels. The retrospective aligned fit had higher TAIL loss than shuffled in three readings with conditional intervals above zero. The first scientific review covered the seed-101 results and identified an attribution limit on F3 because the temporal forecast head applies capped marginal adjustments and five fixed correction axes. The review follow-up ended before returning a written assessment. The local callback probe received queue acknowledgment. Its delivery to the active thread remained unobserved, so job completion was tracked through local supervisors.

## 4. Current state

The numerical jobs ended at 05:31 UTC on 19 December 2026 after 4.402 allocated L4-hours and 5.199 measured CPU core-hours. The L4 is idle. [Report, tables and operating curves](../../results/jepa_cond/JEPA_COND_NIGHT_20261219/) accompany the runner, focused study modules and tests. The ignored NIGHT run directory retains checkpoints, calibration maxima, first-hit arrays and mission logs.

## 5. Vigilance points

Paired intervals condition on the fit, realized calibration and panel, with the F2 donor held fixed. Seeds share evaluation paths within a panel. The recorded risk rule is descriptive. F3 uses stationary marginal Mahalanobis intensity as a Gaussian proxy and the known-parameter filter consumes each shifted observation only after that day's prediction. The result remains specific to the synthetic designs and declared scenarios.

## 6. Recommendations

Run the grouped EWMA state through the existing forecast head and compare its calibrated detection and QML to full grouped EWMA before changing the encoder. Track the fresh clock-matched TEMP replay and cross-product MOMENT extension as separate contrasts if a follow-up is authorized.
