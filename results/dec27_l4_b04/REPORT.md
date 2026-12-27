# B04 conditional accumulation ladder

On the fixed ACCESS conditional source, accumulation improved the privileged scalar comparison. At nominal 0.05, the true-p0 Page detects 64 of 128 alternatives in the useful window, versus 5 for the two-window score. Capped loss fell by 15.789 ticks, with 58 versus 51 HOLD alarms out of 1,024. The fixed-start likelihood statistic also improved capped loss, with 49 HOLD alarms. The attained risks accompany each loss comparison.

The pilot keeps linear MTAB world 101, target conditional KL 0.02 and contemporaneous labels. All arms use the generator-provided direction h and the same independent CAL, HOLD and ALT paths. CAL has 512 bases, HOLD has 1,024, and ALT uses 128 matched null/alternative twins. All monitors begin scoring at tick 65, with the change first present at tick 126. The useful window ends at tick 250. Early, late and missed first hits receive loss 125. The exact twin gate checked X, labels and scores before onset. The fitted probability is a single RAW64 logistic head on fresh independent training and development labels.

| p0 | Statistic | HOLD alarms / 1,024 | ALT early / useful / late / miss | Mean loss, ticks | Mean useful delay | Paired loss vs two-window [95% interval] |
|---|---|---:|---|---:|---:|---:|
| True | Two-window | 51 | 2 / 5 / 2 / 119 | 122.586 | 63.20 | — |
| True | Fixed-start LR | 49 | 1 / 52 / 42 / 33 | 107.508 | 81.94 | −15.078 [−20.350, −9.807] |
| True | Page LR | 58 | 1 / 64 / 45 / 18 | 106.797 | 88.59 | −15.789 [−20.573, −11.005] |
| True | Joint tilt bank | 60 | 0 / 45 / 57 / 26 | 114.602 | 95.42 | −7.984 [−11.922, −4.047] |
| Fitted | Two-window | 48 | 2 / 4 / 3 / 119 | 123.297 | 70.50 | — |
| Fitted | Fixed-start working score | 51 | 3 / 45 / 40 / 40 | 109.313 | 80.38 | −13.984 [−18.784, −9.185] |
| Fitted | Page working score | 58 | 2 / 66 / 45 / 15 | 106.055 | 88.26 | −17.242 [−21.765, −12.719] |
| Fitted | Joint tilt bank working score | 50 | 0 / 34 / 61 / 33 | 117.664 | 97.38 | −5.633 [−8.898, −2.367] |

The fixed-start and Page comparators have access to the generator shift magnitude. The joint tilt bank fixes its grid in advance and uses a joint empirical cutoff for the maximum over its Page statistics. The Bernoulli normalizer is exact conditional on X for true p0. The fitted-p0 arms are empirical working scores. All intervals condition on this world, CAL, score design and fitted head. Population-risk equality and anytime guarantees remain unestablished. B04 addresses accumulation with privileged conditional information. It supplies no comparison of frozen representation quality.

All 61 rows passed the independent role, digest, strict cutoff, chronology, first-hit and paired-loss audit. Direct Bernoulli probabilities reproduced the two true-p0 likelihood arms at both nominal levels. The [aggregate](W101_LINEAR.csv) has SHA-256 `97d463f2cd2530839acc13668b0eb2032f6e5ad47fd642a84307a0aa86357ab7`. The [producer](../../experiments/dec27_l4_b04.py) and [tests](../../tests/test_dec27_l4_b04.py) were delivered by verified Opus 5.6. Thirty-four targeted tests passed. The pilot ran in 10.94 seconds with 598,008 KiB peak host RSS.
