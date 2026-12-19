# Public-data PCA pilot

**EXPLORATORY_NOT_CONFIRMATORY**

Inputs are 200 ms acquisition bins. Physical scales and PCA whitening are fitted on FIT. The evaluator starts a new epoch on the sample clock every 10 s per contiguous segment and applies the same first 19-bin burn-in to all arms. It emits one alarm per threshold excursion, retains early alarms, and matches at most one alarm per annotated onset in chronological order. Within each horizon, the delay loss charges the whole horizon for misses. Matched-only median delay, precision, unmatched alarms and denominators are exported separately. Partial tails can yield alarms in EVAL. Each event needs a full follow-up within its feature segment and at least one valid scoring time in its horizon.

`MIXTURE INFO` and `MIXTURE PREFIX` call the repository's `online_masks` and `masked_scan` kernels, with 2 s history, mixture cost parameter 504 and prior variance 0.04. Dimension 0 in the CSV denotes variable cardinality. The broader financial application, fitted preprocessing and hypotheses are specific to those experiments. FIXED uses the first d PCA axes, SPREAD uses evenly spaced ranks, TAIL uses the last d. BANK maximizes the three scores and calibrates the maximum jointly. FULL uses all axes. The two-window baselines compare adjacent 2 s means or means of squared, clipped PCA coordinates (diagonal energy). They share the same fixed maps and clock. Their reading is empirical.

CAL and HOLD quiet episodes lie entirely within one continuous annotated activity, buffered by 1 s from annotation edges. Each arm calibrates the maximum over its entire 10 s CAL block at nominal 5%. Repeated blocks on a person are dependent. Reported subject minima and maxima describe observed heterogeneity. With four HAPT HOLD subjects, differences in quiet risk are descriptive and the empirical calibration has limited precision. Characteristics of the scheduled tasks and recordings constrain generalization to natural drift.

## HAPT at 5 s

| Mixture arm | Quiet HOLD blocks with alarm | Matched / eligible | Total alarms |
|---|---:|---:|---:|
| INFO | 2/87 | 5/89 | 39 |
| PREFIX | 2/87 | 7/89 | 42 |
| FULL | 2/87 | 6/89 | 40 |
| FIXED, d=2 | 0/87 | 0/89 | 2 |
| SPREAD, d=2 | 2/87 | 1/89 | 14 |
| TAIL, d=2 | 5/87 | 5/89 | 37 |
| BANK, d=2 | 2/87 | 4/89 | 23 |

INFO, PREFIX and FULL have similar observed quiet risk. The HAPT cohort yields few matched transitions and many unmatched alarms for all three. TAIL at d=2 operates at a higher observed quiet risk than FIXED and SPREAD. Table sources are [HAPT risk](hapt_risk.csv) and [HAPT event metrics](hapt_events.csv).
