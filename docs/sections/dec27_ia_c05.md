# C05 | Simultaneous Schur covariance and mean shift

The K20 Gaussian pilot uses a fresh frame, FIT and independent CAL512, HOLD1024 and ALT128 cohorts. For SYNCHRONOUS126, row 126 is scaled on the nuisance support before the fixed raw mean shift is added. The day-126 rolling fit uses rows 62–125. Row 126 first enters the fit for day 127. The START control has nuisance from day 1 and the same mean-shift onset at day 126. BEFORE and AFTER put the covariance step on days 96 and 158. [Design](../../results/dec27_ia/c05_synchronous_pilot/DESIGN.json) · [Historical timing erratum](dec27_ia_schur_erratum.md)

The two composite calibration policies use the four legacy null schedules or those schedules plus SYNCHRONOUS126. START gives the largest cutoff in every bank at both nominal levels, so all six cutoffs and all 300 within-bank policy contrasts coincide on these shared cohorts. The synchronous stratum's HOLD counts at 2.5% nominal are 33, 33 and 35 out of 1,024 in marginal, fixed and rolling order. The largest observed 5%-nominal HOLD count is 73/1,024 in START for each bank. [Calibration](../../results/dec27_ia/c05_synchronous_pilot/CALIBRATION.csv) · [HOLD](../../results/dec27_ia/c05_synchronous_pilot/HOLD.csv)

| Bank at nominal 5% | Synchronous HOLD crossings / 1,024 | Market useful hits / 256 | Sparse residual useful hits / 256 | Mixed useful hits / 256 | Market capped loss, days |
|---|---:|---:|---:|---:|---:|
| Marginal | 50 | 88 | 49 | 32 | 116.37 |
| Joint fixed | 50 | 88 | 49 | 32 | 116.30 |
| Joint rolling | 52 | 102 | 49 | 36 | 115.48 |

ALT prealarms are zero for the three targets and banks in SYNCHRONOUS126 at nominal 5%. In this schedule, rolling minus marginal for market useful recall is +5.47 percentage points [2.76, 8.18], with 0.89 fewer capped days [0.50, 1.28]. The fixed bank's market recall difference from marginal is zero, with 0.06 fewer capped days [0.02, 0.11]. On START in the same world the fixed bank gains 24.22 points [19.87, 28.56] over marginal and reduces capped loss by 4.55 days [3.54, 5.56]. Each START bank has 73 HOLD crossings and six market ALT prealarms. Paired intervals are pointwise over bases after averaging signs. [Outcomes by sign](../../results/dec27_ia/c05_synchronous_pilot/OUTCOMES.csv) · [Paired contrasts](../../results/dec27_ia/c05_synchronous_pilot/PAIRED.csv)

For SYNCHRONOUS126 market, the generator-side projected path information is 17.69 nats for the fixed direction and 37.07 for the rolling direction with shifted history. Its rolling counterpart with unshifted history is 37.21 nats. The diagnostic uses generator truth and the same days 126–250. Detection comparisons use empirically calibrated banks and their observed risks in one world. [Information diagnostics](../../results/dec27_ia/c05_synchronous_pilot/INFORMATION.csv)
