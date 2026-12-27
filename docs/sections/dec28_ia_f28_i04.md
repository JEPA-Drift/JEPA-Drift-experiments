# F28-I04 | Joint calibration in empirical null-tail units

The joint tail transform recovered most useful location detections lost by the declared 1:4 score weighting in one synthetic Gaussian K2 design. It also reduced useful shape detections relative to that weighting. Member-wise alpha allocation gave essentially the same observed operating point as the tail bank in this pilot. The experiment provides a reason to avoid arbitrary score units and leaves the relative value of the two calibrated approaches open.

## Frozen design

The null was bivariate Gaussian with unit variances, correlation 0.5 and independent days. The two bilateral Page channels used the known null mean and variance through (x_0) and (x_1^2-1), with allowances 0.125 and 0.25. Both channels started on day 65, with uninterrupted scoring through day 375. No arm had access to the target, sign, onset or offset. LOCATION added ±0.5 to the mean of (x_0). SHAPE multiplied the variance of (x_1) by 2 or 0.5 while retaining the correlation. Each change occupied days 126–189.

The transform maps each causal running maximum (m) to `-log((1 + count(M_fit >= m)) / 1025)`, using 1,024 independent SCORE_FIT null epochs for each channel. Its upper limit is log(1025), with all empirical ties counted conservatively. Independent CAL supplied 512 epochs. The joint tail bank and the fixed-scale bank each used one strict cutoff at nominal α = 0.05 (rank 488). The member union used two strict cutoffs at α/2 = 0.025 (rank 501 each). The tail cutoff was 3.194778, below saturation. Three CAL epochs and one HOLD epoch equaled it, and one CAL epoch and zero HOLD epochs reached saturation. The raw LOCATION/SHAPE cutoffs were 23.557/29.537 for the tail bank, 107.906/26.977 for fixed scaling, and 23.526/29.819 for the member union. The fixed scaling was declared in advance.

## Attained risk and detection

Each signed ALT row had 128 base trajectories. Each pooled row uses 256 paths on those same 128 bases. Useful hits are first alarms on days 126–189, after retaining prealarms as failures. Capped loss is the inclusive delay on useful hits and 64 days otherwise. Each HOLD estimate uses 1,024 independent null trajectories.

| Arm | HOLD crossings | HOLD prealarms | LOCATION + / − useful | LOCATION pooled useful | SHAPE ×2 / ×0.5 useful | SHAPE pooled useful |
|---|---:|---:|---:|---:|---:|---:|
| Joint tail units | 57/1,024 | 2 | 96 / 93 | 189/256 | 107 / 4 | 111/256 |
| Fixed 1:4 scaling | 56/1,024 | 5 | 2 / 2 | 4/256 | 112 / 14 | 126/256 |
| Member union | 56/1,024 | 2 | 96 / 93 | 189/256 | 106 / 3 | 109/256 |

ALT prealarms were zero for all arms in this cohort. The HOLD 95% Wilson intervals were 4.32–7.14% for joint tail units and 4.24–7.04% for each comparator. Joint tail units minus fixed scaling changed mean capped loss by −12.60 days for LOCATION (paired 95% interval −13.56 to −11.64) and +1.99 days for SHAPE (+1.45 to +2.52). Against the member union the differences were +0.047 and −0.133 days, respectively. All comparisons use a common nominal α and preserve the attained risks. Similar counts give limited precision about between-arm differences. Conditional delays, all first-hit classes, and the signed paired contrasts are in the aggregate tables.

The epoch-risk statement is marginal over exchangeable CAL and a fresh null epoch conditional on SCORE_FIT for the joint tail bank. The member union uses a union bound. Both statements allow dependent channels and apply to one monitored epoch. The observed HOLD estimates are conditional on this frozen calibration and do not establish anytime or repeated-epoch control. The weak response to the variance contraction and the small differences from the member union give no basis for enlarging this grid.

[Pure NumPy kernel](../../jepadrift/monitors/epoch_tail_bank.py) · [Runner](../../experiments/dec28_ia_f28_i04.py) · [DEV profile](../../results/dec28_ia/f28_i04_tail_bank_profile/) · [Aggregate evidence](../../results/dec28_ia/f28_i04_tail_bank_pilot/) · [Typed READY](../../results/dec28_ia/f28_i04_tail_bank_pilot/READY.json)
