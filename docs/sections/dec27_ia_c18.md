# C18 | Lifetime crossing, epoch risk and run length

C18 uses the exact C03 Bernoulli factors with same-day labels and a public null probability alternating between 0.35 and 0.65 in 25-day blocks. The conditional law and fixed signed tilts are known by design. Both ALT signs share each base's uniforms. The signed logit tilt starts on day 126. Useful first hits are days 126–250. Loss is capped at 125 days, including for prealarms. The 512 CAL epochs, 1,024 HOLD epochs, 128 paired ALT bases and 256 long HOLD paths use separate keys. [Design](../../results/dec27_ia/c18_bernoulli_horizons/DESIGN.json) · [C03 contract](dec27_ia_bernoulli_tilt_ready.md)

| Protocol | HOLD crossings / 1,024 | Useful ALT hits / 256 | ALT prealarms / 256 | Mean capped loss, days |
|---|---:|---:|---:|---:|
| Fixed product, lifetime threshold 20 | 48 | 72 | 6 | 114.00 |
| Complete start mixture, lifetime threshold 20 | 31 | 194 | 0 | 87.28 |
| SR, epoch threshold 7,500 | 29 | 197 | 0 | 86.96 |
| SR, run-length threshold 252 | 757 | 172 | 84 | 67.12 |
| Fixed product, empirical epoch CAL | 62 | 72 | 8 | 113.78 |
| Complete start mixture, empirical epoch CAL | 42 | 207 | 0 | 80.79 |
| SR, empirical epoch CAL | 43 | 212 | 0 | 80.17 |

The fixed product and the complete 12-start mixture are individual test martingales under the stated conditional law. Each has a lifetime Ville bound of 5% at capital 20. The mixture retains the capital of unopened starts. SR averages the two signed recursions and opens one total unit per day. At capital 7,500 it has a day-375 crossing bound of 5% and an uncapped ARL lower bound of 7,500 days. At capital 252 its uncapped ARL lower bound is 252 days and the corresponding day-375 upper bound is trivial. The empirical readings use strict rank 488 of 512, with 24 CAL crossings each. Their exchangeability guarantee pertains to an epoch marginal over CAL. [Capital](../../results/dec27_ia/c18_bernoulli_horizons/CAPITAL.csv) · [Cutoffs](../../results/dec27_ia/c18_bernoulli_horizons/CUTOFFS.csv) · [HOLD](../../results/dec27_ia/c18_bernoulli_horizons/HOLD.csv)

At the empirical epoch points, the paired mixture-minus-fixed contrast was +52.73 percentage points in useful recall, with a pointwise 95% interval [46.65, 58.82]. The SR-minus-mixture contrast was +1.95 points [−0.57, 4.48]. Their attained HOLD counts are 43 and 42, respectively. The ARL-252 reading had 84 prealarms and 757 day-375 HOLD crossings. Its smaller mean capped loss accompanies a different operating point and crossing guarantee. [Signed and pooled ALT](../../results/dec27_ia/c18_bernoulli_horizons/OUTCOMES.csv) · [Paired contrasts](../../results/dec27_ia/c18_bernoulli_horizons/PAIRED.csv)

On independent long HOLD through day 1,500, the lifetime mixture had 12 first events and 244 censored paths, with 368,193 path-days of exposure and restricted mean 1,438.25 days. SR at 252 had 256 first events and 68,621 path-days of exposure, with restricted mean 268.05 days. These restricted means describe observation to day 1,500. [Long HOLD](../../results/dec27_ia/c18_bernoulli_horizons/LONG_HOLD.csv)

DEV projected 0.662 s across CAL, HOLD, long HOLD and ALT. The reviewed pilot took 1.90 s wall with 239,108 KiB peak RSS. The pilot fingerprint binds the reviewed DEV metadata and pinned scorer source. [DEV profile](../../results/dec27_ia/c18_bernoulli_horizons_profile/) · [Pilot RUN](../../results/dec27_ia/c18_bernoulli_horizons/RUN.json)
