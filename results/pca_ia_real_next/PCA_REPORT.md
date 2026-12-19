# Public-data PCA pilot

**EXPLORATORY_NOT_CONFIRMATORY**

HAPT and PAMAP2 use 200 ms bins, 10 s clock epochs and a 19-bin burn-in. HAI uses native 1 s inputs, 120 s clock epochs and a 59-row burn-in. The evaluator emits one alarm per threshold excursion in each epoch and matches at most one alarm per annotated onset in chronological order. An excursion spanning a clock reset can generate another alarm after the new burn-in. Within each horizon, the delay loss charges the whole horizon for misses. Unmatched alarms are classified as duplicates inside an eligible onset window, otherwise early in the preceding H seconds, otherwise other. Eligibility requires complete follow-up in the available segment and at least one scored bin in the horizon. Partial tails can yield alarms in EVAL.

`MIXTURE INFO` and `MIXTURE PREFIX` call the repository's `online_masks` and `masked_scan` kernels, with 2 s history for HAPT/PAMAP2 or 30 s for HAI, mixture cost parameter 504 and prior variance 0.04. Their zero dimension code denotes variable cardinality, with observed mean EVAL dimension exported. The public PCA fits scaling and whitening on FIT. FIXED uses the first d PCA axes, SPREAD uses evenly spaced ranks, TAIL uses the last d, and INFO_TOPD uses the same predictable coordinate ranking as INFO at fixed d. BANK maximizes the three static scores and calibrates the maximum jointly. FULL uses all axes. The two-window baselines compare adjacent means or means of squared, clipped PCA coordinates (diagonal energy) using 2 s or 30 s windows. Matched-d Mixture arms isolate axis selection on a shared representation and score. The mean versus energy reading changes the score. All results share their specified time and split contracts. The JEPA bridge permits a representation comparison with a common score and dimension. No representation, forecast or pretext effect has been estimated here.

CAL and HOLD quiet episodes lie entirely within one annotated sustained activity or one HAI normal file, with bin availability buffered by 1 s from the source annotation edges. Each arm calibrates the maximum over its entire CAL block at nominal 5%. Repeated blocks on a person or file are dependent. Group minima and maxima describe observed risk heterogeneity, with files as the HAI grouping unit. Characteristics of the scheduled tasks and recordings constrain generalization to natural drift.

## HAPT at 5 s

| Mixture arm | Quiet HOLD blocks with alarm | Matched / eligible | Total alarms |
|---|---:|---:|---:|
| INFO | 2/87 | 5/108 | 39 |
| PREFIX | 2/87 | 7/108 | 42 |
| FULL | 2/87 | 6/108 | 40 |
| FIXED, d=2 | 0/87 | 0/108 | 2 |
| SPREAD, d=2 | 2/87 | 1/108 | 14 |
| TAIL, d=2 | 5/87 | 5/108 | 37 |
| BANK, d=2 | 2/87 | 4/108 | 23 |
| INFO_TOPD, d=2 | 2/87 | 2/108 | 32 |

INFO, PREFIX and FULL have the same observed count on four HOLD subjects. The FULL mean two-window arm also hits 2/87 quiet blocks, matches 97/108 transitions and leaves 366 of 463 alarms unmatched. FULL energy hits 4/87 quiet blocks, matches 96/108 and leaves 426 of 522 alarms unmatched. The high EVAL alarm frequency matters when interpreting matched-event coverage. Sources are [HAPT risk](hapt_risk.csv) and [HAPT event metrics](hapt_events.csv).

## PAMAP2 at 5 s

Two subjects yield 194 quiet HOLD blocks and two other subjects supply EVAL. Only 1,274 of 4,165 source seconds are scored. Eight of 15 named activity onsets are eligible. INFO matches 2/8, FULL and PREFIX 3/8, and fixed-d INFO at d=4 matches 2/8. All four arms hit 0/194 quiet HOLD blocks. EVAL produces 50, 75, 75, and 61 alarms respectively, with 48, 72, 72, and 59 unmatched. Fixed first four axes hit 43/194 HOLD blocks. The full two-window scores each hit 4/194 quiet blocks and match no eligible onset. Limited group and score-time exposure dominate the reading. [PAMAP2 risk](pamap2_risk.csv) · [PAMAP2 event metrics](pamap2_events.csv).

## HAI at 60 s

The 19 readout adapter yields 719 CAL and 4,136 HOLD quiet epochs, from one and two normal files respectively. Four testbed files contribute 58 eligible controlled-event onsets and 51.00 scored hours. The file split is retrospective since the normal and test files differ in recording order. The testbed and repeated episodes limit independence.

| Arm | HOLD blocks with alarm | Matched / eligible | Total alarms |
|---|---:|---:|---:|
| INFO mixture | 10/4,136 | 4/58 | 13 |
| PREFIX mixture | 3/4,136 | 4/58 | 13 |
| FULL mixture | 4/4,136 | 4/58 | 13 |
| INFO_TOPD mixture, d=4 | 5/4,136 | 4/58 | 13 |
| FULL two-window mean | 150/4,136 | 13/58 | 105 |
| FULL two-window energy | 59/4,136 | 11/58 | 80 |

Mean and energy operate at different observed quiet risks. Their higher coverage accompanies a greater burden of unmatched alarms, and the two normal runs provide limited evidence for risk matching. The known source annotations describe controlled anomalies in a hardware-in-loop process. [HAI risk](hai_risk.csv) · [HAI event metrics](hai_events.csv).

## Financial transfer

HOLD alarm counts for INFO/PREFIX/FULL/FIXED are 3/1/1/3 for F1 and 1/2/2/0 for F2, out of 48 independent generated paths per source. D1 actual backgrounds give 40/43/48/0 out of 48 overlapping HOLD windows. This rules out a comparable-risk D1 performance interpretation for the tested thresholds. The synthetic and real-background results are exploratory bridge outputs, with eight ALT bases and a retained paired lag convention. See [transfer invocation and experimental contract](TRANSFER_JEPA.md) and [financial bridge metrics](financial_metrics.csv).

Public-data summaries are [event metrics](metrics.csv), [quiet-risk metrics](risk.csv) and [risk versus recall plot](risk_recall.pdf). The plot can be regenerated with `.venv/bin/python -m experiments.figures.plot_pca_ia_real_next results/pca_ia_real_next`.
