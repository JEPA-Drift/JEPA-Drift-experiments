# Revision 4 IA — Shared Student scale

The primary experiment compares two known-start mixture detectors with the same four-dimensional mean support and the same prior on sixteen persistent sign patterns. The conditional rule uses sixteen additional zero-mean coordinates to infer the shared daily scale. Calibration and evaluation use separate synthetic paths. The primary comparison conditions on the realized calibration.

| Evaluation | Paired sample size | Result, conditional minus marginal |
|---|---:|---|
| Shared scale, changed paths | 4,096 | −1.7302 days in mean capped detection time, paired 95% t interval [−1.9050, −1.5554] |
| Shared scale, held-out null | 32,768 | 1,519 versus 1,563 alarms, difference −0.1343 percentage points, 90% Tango interval [−0.3051, 0.0363]. One-sided exact 95% upper risks 4.8312% and 4.9681%, respectively. The prespecified risk checks passed. |
| Independent scales, recalibrated, changed paths | 2,048 | +2.9072 days, paired 95% t interval [2.5750, 3.2394]. This conditional score is deliberately misspecified under this law. |
| Independent scales, shared cutoffs, held-out null | 16,384 | 1,805 versus 732 alarms, difference +6.5491 percentage points, 90% Tango interval [6.1993, 6.9097] |
| Variance schedule, shared cutoffs, zero mean | 16,384 | 770 versus 794 alarms, difference −0.1465 percentage points, 90% Tango interval [−0.3845, 0.0909]. During days 81–144 the conditional, marginal and Gaussian rules had 1, 6 and 73 first alarms, respectively. |

The historical Student interaction was checked separately using 21 digest-matched synthetic partitions. The ALT mean was 5.6845 days over 2,000 pairs, with a paired t 95% interval [5.1882, 6.1808] and a paired percentile 95% interval [5.1870, 6.1845]. The HOLD interaction was 0.2700 percentage points over 20,000 pairs, with a paired t 95% interval [−0.0618, 0.6018]. These are retrospective estimates. The historical table and manifest are recorded at commit `49ef98eff7201d418b484ef4ba1d16073174495a` under `results/pca_info_online/t7-p1-p4-full/`.

`IA_R4_TABLES.csv` contains 6,046 aggregate rows. The `table` field identifies arm summaries, paired risk contrasts, paired time contrasts, daily alarm counts, cutoffs and archive estimates. Risk differences and risk limits in the CSV are probabilities. The `source` field records the original campaign-relative artifact name. The two threshold bundles preserve each cutoff in hexadecimal and identify the scoring code, registry and environment by digest. The preproduction plan digest is `4820f13387aced965223373dc41fe027ee4079a2de14fd1f939a2e42db3d067b`.

The [score](../../jepadrift/monitors/r4_ia_student.py) and [evaluation driver](../../experiments/r4_ia_student_eval.py) implement the synthetic experiment. The [archive verifier](../../experiments/r4_ia_archive.py) implements the separate historical check with its identified local source. The [English supplement](IA_R4_METHODS.tex) gives the method and limits of inference. The focused verification passed 91 tests and eight subtests. The independent review found no defect in the inspected scope.
