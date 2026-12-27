# C17 | Private-channel coverage and null search cost

The synthetic K20 fixture gives all arms identical observations and independent, same-day Gaussian reference vectors. The first scored day is 65. Each signed step is 0.75 on one fixed axis during days 126–189. A useful alarm is the first alarm before the episode ends, including day 189. Prealarms, late alarms and absent alarms receive the 64-day loss cap. Each target has 128 independent ALT bases and 256 paired signed paths. Each base uses 311 distinct reference vectors, shared across channels and signs. [Design](../../results/dec27_ia/c17_private_rescue/DESIGN.json) · [Reference costs](../../results/dec27_ia/c17_private_rescue/COST.csv)

| Arm and threshold | HOLD crossings / 1,024 | Shared useful hits / 256 | Private useful hits / 256 | ALT prealarms per target / 256 |
|---|---:|---:|---:|---:|
| Shared only, empirical | 53 | 223 | 2 | 0 |
| Joint maximum, empirical | 58 | 199 | 198 | 2 |
| Half-half capital, empirical | 59 | 200 | 198 | 2 |
| Half-half capital, analytic 20 | 44 | 191 | 186 | 2 |
| Shared only at joint cutoff, diagnostic | 28 | 201 | 2 | 0 |
| Joint maximum at shared cutoff, diagnostic | 109 | 221 | 220 | 2 |

The joint maximum covers the private step at its own cutoff. Relative to shared-only at its own cutoff, the paired gain is 76.56 percentage points [71.96, 81.17] for the private target and the paired change is −9.38 points [−12.94, −5.81] for the shared target. The two-channel empirical maximum and half-half capital agree in private useful-hit counts. On the shared target their difference is −0.39 point [−1.16, 0.37]. These are pointwise intervals over independent paired bases at the attained risks shown above. [HOLD](../../results/dec27_ia/c17_private_rescue/HOLD.csv) · [Signed and pooled ALT](../../results/dec27_ia/c17_private_rescue/OUTCOMES.csv) · [Paired contrasts](../../results/dec27_ia/c17_private_rescue/PAIRED.csv)

The empirical cutoffs use strict crossings at rank 488 of 512, with 24 CAL crossings each. The joint capital cutoff is 2.166 times the shared-only cutoff. Keeping the shared-only threshold for the joint maximum raises HOLD crossings from 53 to 109. Applying the joint cutoff to the shared channel alone yields 28 crossings. These nested diagnostics isolate the extra search and the higher cutoff. [Calibration](../../results/dec27_ia/c17_private_rescue/CALIBRATION.csv) · [Search cost](../../results/dec27_ia/c17_private_rescue/SEARCH_COST.csv) · [Paired HOLD](../../results/dec27_ia/c17_private_rescue/HOLD_PAIRED.csv)

Under conditional exchangeability of each fresh observation/reference pair, the unchanged PAIR factors have conditional mean one. The complete start and sign mixture for each channel preserves initial capital. A fixed half-half average of the two capital processes is a test martingale under the same conditional law. The separate analytic reading uses its own Ville bound of 5% at capital 20. The joint maximum has a single empirical epoch cutoff.

The reviewed DEV projection was 1.476 s. The pilot ran in 2.81 s wall with 223,520 KiB peak RSS. The pipeline fixed CAL cutoffs and emitted all HOLD tables before the ALT draws. [DEV seal and profile](../../results/dec27_ia/c17_private_rescue_profile/) · [Pilot gate](../../results/dec27_ia/c17_private_rescue/GATE.csv)
