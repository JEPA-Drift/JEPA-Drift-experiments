# F28-I06 | Bounded odd-feature capital under conditional symmetry

The bounded-factor start/sign mixture retains a level-0.05 lifetime crossing bound under the stated conditional null. In the 375-day pilot its analytic boundary recorded 45 null alarms in 1,024 HOLD epochs and 243 useful alarms in 256 signed ALT paths. Empirical epoch calibration of the same capital produced 42 and 241. Page produced 54 and 247, with a shorter observed delay and the highest observed HOLD risk of the three.

## Conditional law and capital

The two-dimensional Gaussian innovations have correlation 0.5. The null conditional center is the intercept (0.5, −0.25) plus 0.4 times the previous observed row, with a zero initial row. Each coordinate has a positive calendar-dependent innovation scale. Subtracting the true conditional center and dividing by the declared scale yields a conditionally symmetric innovation r. The frozen feature is (r₀, tanh(r₁)) and the direction is (0.6, 0.8). The stake is 0.4 plus 0.4 times exp(−‖r from the previous day‖²/2). Each factor uses the current feature and the previous-day stake.

The NumPy factor interface returns the daily log of 1 + λ tanh(aᵀz) for signed stakes with absolute value at most one. Conditional reflection changes the sign of the bounded tanh term, giving mean zero when the direction and stake are predictable. Each factor is nonnegative and has conditional mean one under those assumptions. The accepted complete capital combines 16 fixed starts and two signs at weight 1/32 each. Each unopened component retains its share of one unit and the active components compound their respective factors. There is no onset reset or reinvestment.

The finite witness enumerates both signs at each two-point innovation support across all pasts. Recomputed predictable factor and complete-capital means equal one. The control that selects the stake using the current feature has mean 1.690909. The interface requires the caller to establish conditional symmetry, true centering, oddness and predictability in the receiving design.

## Operating points

The analytic reading crosses at capital ≥ 20. Both empirical readings use a strict cutoff on the full 375-day epoch maximum at rank 488 of 512 independently generated CAL epochs. The capital epoch cutoff was 3.14748 on the log scale and the Page cutoff was 5.84744 in working-score units. The log-scale analytic boundary is log(20), approximately 2.99573. The rank guarantee concerns one exchangeable null epoch, marginal over calibration and the new epoch. Page uses bilateral Gaussian working increments on the same features and is evaluated only with the epoch reading.

The capital maximum had an atom at its initial value in 7/512 CAL and 13/1,024 HOLD epochs, using a tolerance of 10⁻¹². Page had zero such epochs in both cohorts. The aggregate tables preserve exact ties and the full-epoch maxima diagnostics.

| Procedure | HOLD alarms / 1,024 | HOLD prealarms | ALT useful + / −, each out of 128 | ALT useful / 256 | Mean capped loss, days | Mean delay on useful hits, days |
|---|---:|---:|---:|---:|---:|---:|
| Analytic capital ≥ 20 | 45 | 1 | 121 / 122 | 243 | 62.66 | 59.33 |
| Epoch-calibrated capital | 42 | 1 | 121 / 120 | 241 | 63.99 | 60.19 |
| Epoch-calibrated Page | 54 | 6 | 122 / 125 | 247 | 54.82 | 52.27 |

ALT uses 128 base innovations with reflected shifts of (0.4, 0.4) in scaled innovation coordinates on days 126–250. The two signs share the innovations. All three readouts had zero ALT prealarms. A useful alarm is the first alarm on days 126–250. Capped loss is inclusive detection delay on useful hits and 125 days otherwise.

Changing the boundary on the same capital increased mean capped loss by 1.33 days (paired 95% interval 0.90 to 1.76) and changed recall by −0.78 points (−1.86 to 0.30). Under the epoch rule, Page reduced capped loss by 9.16 days (paired 95% interval 6.66 to 11.67 days lower), with six extra useful alarms out of 256 and twelve extra HOLD alarms out of 1,024. The pointwise intervals average signs within each base and condition on the frozen CAL cutoffs. The result is scoped to the stated conditional law and attained risks.

[NumPy factor kernel](../../jepadrift/monitors/odd_feature_bet.py) · [Proof and boundary witnesses](dec28_ia_f28_i08.md) · [DEV profile](../../results/dec28_ia/f28_i06_odd_factor_profile/) · [Pilot tables](../../results/dec28_ia/f28_i06_odd_factor_pilot/)
