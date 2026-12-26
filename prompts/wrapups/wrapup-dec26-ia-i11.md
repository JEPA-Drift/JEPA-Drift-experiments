# I11 matched-factor sequential aggregation

## Context

The K20 pilot fixes the known-centre E0 factor on 256 CAL, 512 HOLD and 128 signed ALT bases per stratum, seed 2026122611. Page and the fixed-weight mixture use the 16 predetermined starts. SR opens a new unit start each monitored day and uses the unnormalized sum on the same factors. The theoretical mixture threshold is 1/alpha. The analytical SR threshold is 311/alpha for the 311-day finite horizon, with an ARL lower endpoint of 311/alpha in monitored days if the procedure is continued.

## Validated Results

Twenty-five scoped tests passed and the worker exited 0. Reconciliation checked 15 calibration, 30 HOLD, 30 signed ALT and 54 paired rows. At the common analytical bound of 5%, HOLD crossings on CLEAN and QUARTER_X2 were 8/512 and 17/512 for the mixture, versus 2/512 and 15/512 for SR. The analytical SR ARL lower endpoint was 6,220 monitored days, and the observed truncated lengths were 310.82 and 307.77 days.

Under empirical calibration at nominal 5%, the mixture, Page and SR crossed on 23, 13 and 16 of 512 CLEAN paths and 28, 24 and 22 of 512 QUARTER_X2 paths. Against the mixture, SR added 1.27 days of capped loss on CLEAN (95% interval [0.95, 1.60]) and 1.33 on QUARTER_X2 ([0.30, 2.36]). Useful recall was identical on CLEAN and the QUARTER_X2 difference was unresolved. At the common analytical 5% bound, SR recall on QUARTER_X2 was 6.64 percentage points lower (95% interval [−9.59, −3.69]).

| Output | SHA-256 |
|---|---|
| DESIGN.json | `21cf8af95b9f5dcc02d3d8d6b7800653c32ae4417eb4e890d0b8519623b10874` |
| CALIBRATION.csv | `4dc8e955ec98ed178104ec8a199d7e0d379e821a0a8b427686b2a272b2b9af42` |
| HOLD.csv | `9706139305a9fcd32fa5c891b50d223744c15d6497b8f671b2cb89387650a50b` |
| OUTCOMES.csv | `1bc055f71c9d21c0e5ba2aea296d869da031e66b07d8dd72f0738c7e822e5b74` |
| PAIRED.csv | `23f120b766b7ec27f41833c90107b561ef31e38d948654ba22d276652775cbec` |

## Errors and Dead Ends

SR did not improve capped loss over the mixture at the empirical 5% nominal level. The corresponding attained risks differ.

## Current State

The Opus patch SHA-256 is `105e043e2624fd96618e773694edc6028ff9da984873fc92bffe3f7132b3d6dc`. The output tables map to `experiments/dec26_ia_i11.py` and `results/dec26_ia/i11_sequential_aggregation_k20/`.

## Vigilance Points

Only the analytical SR reading carries the theoretical ARL lower bound under the stated null. The 311-day truncated null length is a different estimand. The mixture and Page use a grid while SR restarts daily. The observed HOLD risks and paired intervals describe the selected design and finite cohorts.

## Recommendations

Keep the fixed capital budget and unstarted start mass explicit in the onset-sensitivity comparison.
