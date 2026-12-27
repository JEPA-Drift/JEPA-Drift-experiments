# C13 information-access diagnostic

The six score arms share the same 16 held-out C07 K20 DEV_ALT bases, with two signed shifts per base and the existing independent C07 FIT. The day 126–250 window is used only for evaluation. The true onset and signed shift are supplied only to the separately labelled privileged controls. The D64 and working score arms use the common ten-start grid, which contains day 126. The working arms use the same FIT-whitened observations and the past-only 64-row mean member, with identity or shrunk rolling covariance.

| Arm | Mean log-capital change, nats |
|---|---:|
| Known signed shift and onset | 27.89 |
| Known signed shift, start mixture | 25.95 |
| D64, true null geometry | 3.43 |
| D64, FIT whitening | 3.80 |
| Working identity covariance | 10.87 |
| Working shrunk rolling covariance | 10.50 |

The known-shift, known-onset expectation is 125 times 0.22314 nats. The realized base average equals it because the two signed paths share and cancel the noise. At the closing tick, the true-start weight gives a 2.30-nat bound on the loss from mixing starts. Over the stated window, the measured onset-access difference was 1.94 nats [1.80, 2.08]. Known shift versus the finite held-out direction prior differed by 22.53 nats [20.81, 24.25] on the same grid. True versus FIT whitening on D64 differed by −0.37 nats [−1.06, 0.31]. Working rolling minus identity was −0.37 nats [−0.58, −0.16] for the log-capital change and −0.37 nats [−0.58, −0.17] for the sum of the working increments. Intervals are pointwise across 16 bases after averaging their signs.

This diagnostic measures log capital and additive increments on existing DEV paths. It provides no calibrated risk or delay comparison. The working covariance comparison holds the whitening fixed and uses one R1 window member. [Runner](../../experiments/dec27_ia_c13_dev.py) [Aggregates and hashes](../../results/dec27_ia/c13_dev_access_ladder/)
