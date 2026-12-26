# I18 off-design scale schedules

## Context

The paired K20 Gaussian pilot uses one clean FIT and fresh seed 2026122618. Independent CAL, HOLD and ALT roles use 256, 512 and 128 bases per cell. The composite cutoff for each unchanged R1 arm is the larger strict cutoff from CLEAN and the sustained day-126 QUARTER_X2 step. The four off-design schedules use a single-coordinate step, a 64-day quarter ramp, and two 40-day quarter pulses on a common keyed support. The first pulse returns to unit scale on days 110–125 and the second on days 150–165. A factor of two applies to raw standard deviations. Every ALT stratum receives the same raw shift and both signs share one base.

## Validated Results

The sustained quarter step bound all nine composite cutoffs. At 5% nominal, observed HOLD events ranged from 14 to 28 per 512. The late pulse was the only stratum with point estimates above 5%, for the anchor (28/512) and diagonal (26/512). No 5% Wilson lower endpoint exceeded nominal. The full-score late and early pulse counts were 24/512 and 21/512, with seven prealarms in each. For the anchor the corresponding prealarm counts were seven and twelve.

For the full score at the same frozen 5% cutoff, the late-minus-early pulse contrast was +4.97 days of capped loss [1.94, 8.00], −1.95 points of useful recall [−5.78, 1.87], and +0.59 points of HOLD crossing [−1.17, 2.34]. The anchor and diagonal pulse timing intervals for capped loss both included zero. The same raw shift had mean Gaussian path information of 27.89 nats on days 126–250 under CLEAN and the early pulse, 26.68 under the late pulse, 23.91 under the ramp and 23.01 under the sustained quarter step.

At 5% nominal, the full-minus-diagonal capped-loss interval lay above zero in all six strata. The difference was +4.19 days [2.62, 5.77] for the sustained quarter step, +3.65 [2.20, 5.09] for the ramp and +3.34 [1.43, 5.25] for the late pulse. In those three cases full had lower observed HOLD counts than diagonal (22 versus 24, 18 versus 20, and 24 versus 26). At the common full-score cutoff the ramp reduced capped loss by 3.80 days [0.96, 6.65] relative to the sustained step. That comparison also increases path information.

| File | SHA-256 |
| --- | --- |
| `DESIGN.json` | `df4d8b2ac714ddc9dff26853bef4bd64a86b01b83a6d102bebd26c4bba30cd0b` |
| `SCHEDULE.csv` | `30ea7092f1f73bae69449f12e6276f88ba470f1925379f5a29b81fc3631254bb` |
| `CALIBRATION.csv` | `4092a6910141df45f327280f413ecaaff5e14883945d6cbdb2998a6f1da4b060` |
| `HOLD.csv` | `dae396eb303d5977cb293c8d093e3f9870d675240a2973d4f60c39bf83496b30` |
| `INFORMATION.csv` | `5c9bc70b125995fe30c5ed17a14d4d059098942cce1cd3ff1ddd106b58b3bcf0` |
| `OUTCOMES.csv` | `8b2ee0aecec8158c8d17c1cc8df081894b35e6e973d6e8f03bb077460342877b` |
| `PAIRED.csv` | `35d1cbc3f6fd065c93e67b27d1a0953b7670d78c81339742c377f46571b4925d` |

## Errors and Dead Ends

The unchanged Opus patch passed 43 scoped tests of the schedules, frozen calibration and R1 path parity. The K20 worker completed successfully. Six SCHEDULE, nine CAL and 54 HOLD rows were reconciled before the six INFORMATION, 54 ALT and 198 paired rows.

## Current State

Effective `claude-opus-5-6` supplied both source files in patch `2cc01572c01343b9a4bcc711ba7655aa4af5682174c59263bf79809a689385b9`. The K20 run used immutable source manifest `d26a68386658dace02a70280f72fd1810867b10e7703b9b88cbcfd613b1f9c8c`. First-hit categories and paired means reconcile with arm summaries and risk joins.

## Vigilance Points

Alarms inside the useful window may be caused by the scale schedule in the absence of the raw mean shift. HOLD includes those counts. The off-design strata share the nominal calibration references and its frozen cutoffs, with attained risks varying across schedules. The fixed raw shift yields different attained Gaussian path information. Paired intervals condition on this population, FIT and CAL, and are pointwise across dependent strata.

## Recommendations

Keep the diagonal comparison and retain both HOLD phase counts and path information in any broader nuisance study. I19 will compare detection before the end of a mean shift with the historical cap125 endpoint.
