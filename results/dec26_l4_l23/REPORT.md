# L23 fixed label availability

With 20 ticks of label latency, useful first hits of the privileged likelihood detector fell from 111 to 89 out of 256. Its paired capped loss increased by 6.992 ticks [5.755, 8.229], with attained HOLD counts of 214 versus 207 out of 4,096. The fitted JEPA8 and RAW64 residuals had five useful first hits each at zero delay and remained near the 125-tick loss cap for all three delays. Their small loss differences occur where useful detection is already sparse.

The linear world-101/init-0 comparison keeps the L06 direction and the conditional KL design target of 0.02. The fitted residuals share one RAW64 logistic null head and use the same event-row features and NORM across delays. The likelihood CUSUM uses true observed-X null and alternative probabilities. Each score and delay uses its own strict threshold from 2,048 independent complete wall-time CAL trajectories, at nominal alpha 0.05 and rank level 102/2,049. The paired final cohorts contain 4,096 HOLD null paths and 256 ALT bases. The ALT twins have identical X and identical labels and scores before the changed labels can arrive.

| Label delay | First eligible wall tick | Labels available by wall tick 375 | Changed labels available by wall tick 250 |
|---:|---:|---:|---:|
| 0 | 65 | 375 | 125 |
| 5 | 70 | 370 | 120 |
| 20 | 85 | 355 | 105 |

A label from event tick `e` joins the score at wall tick `e + delay`, with the features from event `e`. A first alarm may arrive after onset while its latest label predates onset. Such a hit counts as a prealarm. A useful alarm must use a changed-event label and arrive by wall tick 250. Useful delay is measured from the event onset on the wall clock. The table counts only first hits.

| Score | Delay | HOLD alarms out of 4,096 | ALT prealarms out of 256 | Of these, arriving after onset | ALT useful out of 256 | Mean capped loss, ticks |
|---|---:|---:|---:|---:|---:|---:|
| JEPA8, fitted residual | 0 | 173 | 2 | 0 | 5 | 123.906 |
| JEPA8, fitted residual | 5 | 175 | 2 | 0 | 5 | 124.004 |
| JEPA8, fitted residual | 20 | 170 | 3 | 1 | 5 | 124.293 |
| RAW64, fitted residual | 0 | 190 | 5 | 0 | 5 | 124.039 |
| RAW64, fitted residual | 5 | 200 | 5 | 1 | 6 | 123.961 |
| RAW64, fitted residual | 20 | 194 | 5 | 2 | 5 | 124.258 |
| Privileged likelihood | 0 | 207 | 0 | 0 | 111 | 105.504 |
| Privileged likelihood | 5 | 210 | 0 | 0 | 110 | 107.211 |
| Privileged likelihood | 20 | 214 | 0 | 0 | 89 | 112.496 |

At five ticks, privileged likelihood capped loss increased by 1.707 ticks [1.125, 2.289]. Its 20-tick HOLD difference was +0.171 percentage points [−0.096, +0.437]. At a 20-tick delay, 114 likelihood first hits lie inside the event-time window, of which 89 meet the wall-time deadline. The paired loss intervals condition on this world, the fitted inputs and the realized calibration. Each delay changes the available labels and the calibrated procedure.

The [54-row FAIR aggregate](W101_LINEAR.csv) has SHA-256 `e276c6f872461038ff3659df04cbfe69083399f011021929d3f17d33af866a06`. The [producer](../../experiments/dec26_l4_l23.py) and [tests](../../tests/test_dec26_l4_l23.py) were delivered by Claude Code with effective `claude-opus-5-6`.
