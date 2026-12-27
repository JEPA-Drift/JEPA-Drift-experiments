# C06 | Lagged Schur adaptation and signal contamination

A fresh Gaussian K20 world compares the marginal, fixed, rolling and lag-16 joint banks. The lagged fit uses the fixed days 1–64 state on days 65–80, then estimates on rows t−80 through t−17. The simultaneous nuisance and mean change begins on row 126, which first enters the rolling fit on day 127 and the lagged fit on day 143. Each complete bank uses CAL512 and a strict composite cutoff over CLEAN, START and SYNCHRONOUS126. HOLD has 1,024 independent bases per schedule. ALT has 128 independent bases with two signs per target and schedule. [Design](../../results/dec27_ia/c06_lagged_pilot/DESIGN.json) · [Calibration](../../results/dec27_ia/c06_lagged_pilot/CAL.csv)

| Bank at nominal 5% in SYNCHRONOUS126 | HOLD crossings / 1,024 | Market useful hits / 256 | Mixed useful hits / 256 | Market capped loss, days |
|---|---:|---:|---:|---:|
| Marginal | 50 | 89 | 31 | 117.46 |
| Joint fixed | 50 | 91 | 31 | 117.29 |
| Joint rolling | 55 | 100 | 35 | 116.60 |
| Joint lag-16 | 54 | 98 | 35 | 116.77 |

Both targets had zero ALT prealarms in START and SYNCHRONOUS126 at nominal 5%. START had 60 HOLD crossings and four HOLD prealarms per bank. For the simultaneous market shift, lag-16 minus rolling was −0.78 recall points [−1.86, 0.30] and +0.17 capped days [−0.00052, 0.34]. On the mixed target both arms found 35 useful hits and lag-16 minus rolling capped loss was +0.11 days [−0.01, 0.24]. Intervals pair independent bases after averaging their signs. [HOLD](../../results/dec27_ia/c06_lagged_pilot/HOLD.csv) · [Outcomes](../../results/dec27_ia/c06_lagged_pilot/OUTCOMES.csv) · [Paired contrasts](../../results/dec27_ia/c06_lagged_pilot/PAIRED.csv)

For SYNCHRONOUS126 mixed, the generator-side path information over days 126–250 fell from 18.66 to 18.40 nats for rolling and from 17.09 to 16.83 for lag-16 when shifted history replaced the matched unshifted history. The paired attenuation is −0.257 nats for each. The mean daily L2 regression-coefficient error on shifted histories was 0.260 for rolling and 0.280 for lag-16. The delayed window lowered the attained information in this setting while the experiment found no reduction in integrated contamination. The score uses only the deployed state and actual observations. [Information diagnostics](../../results/dec27_ia/c06_lagged_pilot/INFORMATION.csv)
