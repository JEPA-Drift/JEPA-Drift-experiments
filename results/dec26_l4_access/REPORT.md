# L4-ACCESS conditional-score diagnostic

Replacing the fitted observed-X probability with the true probability under the null did not materially reduce capped loss in this world. For the same residual form, the paired true-minus-fitted difference was +0.559 ticks [−0.240, +1.357] with JEPA8 and −0.215 [−0.512, +0.082] with RAW64. The privileged scalar local score recorded eight useful first hits out of 256. All five losses stayed above 122 ticks on a 125-tick cap.

The fixed linear world-101/init-0 experiment reuses the L06 direction and the conditional KL design target of 0.02. The independent generator audit measured 0.019953. The ALT twins share X exactly and share labels and detector-score prefixes before the event. The two fitted arms share a RAW64 logistic head with 8,192 training and 2,048 development labels. The true-probability arms require generator access and fit no head. The scalar also uses the true direction to form `(Y − p0(X)) h(X)`. It uses the same causal mean-bank clock and a separate calibrated cutoff. L06's privileged likelihood statistic uses a different score.

| Arm | HOLD alarms out of 4,096 | ALT prealarms out of 256 | ALT useful out of 256 | Mean capped loss, ticks |
|---|---:|---:|---:|---:|
| JEPA8, fitted probability | 242 | 1 | 11 | 122.207 |
| JEPA8, true probability | 224 | 1 | 8 | 122.766 |
| RAW64, fitted probability | 179 | 1 | 3 | 124.605 |
| RAW64, true probability | 188 | 1 | 5 | 124.391 |
| Privileged scalar local score | 184 | 1 | 8 | 122.758 |

With the same score form, true minus fitted changes the attained HOLD risk by −0.439 percentage points [−0.893, +0.014] for JEPA8 and +0.220 [−0.166, +0.605] for RAW64. Scalar minus true-probability residual changes capped loss by −0.008 ticks [−2.362, +2.346] against JEPA8 and −1.633 [−3.353, +0.088] against RAW64. Intervals condition on one world, fitted inputs and the realized calibration. Each cutoff was sealed at nominal 0.05 from 2,048 independent complete CAL null paths. The final HOLD and ALT paths were drawn afterward and paired across arms. RAW64 also remains near the cap, so the weak sequential outcome cannot be assigned specifically to JEPA.

On separate diagnostic rows, the fixed linear probes had normalized explained-score proxies of 0.3181 for JEPA8 and 0.2384 for RAW64. Evaluating the true score against itself gave 0.9830, with its finite-sample squared score divided by the conditional Fisher-information estimate on the same rows. Each fitted probe uses 8,192 DIAG training and 8,192 assessment rows with true-score access. These offline quantities describe the fixed probe class and have separate fitted inputs from the sequential comparison.

The [37-row FAIR aggregate](W101_LINEAR.csv) has SHA-256 `60abb500abc2c77b538a4bf5b37a96b074d2a32093eab8dfb435662b7cdf1988`. The [producer](../../experiments/dec26_l4_access.py) and [tests](../../tests/test_dec26_l4_access.py) were delivered by Claude Code with effective `claude-opus-5-6`.
