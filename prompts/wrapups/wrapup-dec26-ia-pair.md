# IA-PAIR — finite unused references in two IID laws

## Context

The K20 control uses either independent standard Gaussian coordinates or the same construction with a centered exponential first coordinate. The scores use fixed coefficients `+/-0.25 e1`, the I09 start mixture, the equal mixture of the two complete sign capitals and threshold 25. Each scored day uses the next independent unused null reference. The two ALT signs share the current path's reference innovations within a base. The useful window is day 126 through day 250. Both laws used 2,048 independent HOLD and 256 paired ALT bases.

## Validated Results

For Gaussian covariance `Sigma = I20`, paired differences have covariance `2 Sigma`. The known-direction daily KL at shift magnitude 0.5 is 0.125 nats with the current observation and 0.0625 nats with its difference from a reference. Over the useful window these are 15.625 and 7.8125 nats. The paired arm consumes 311 K20 vectors per epoch. The two final populations consume 1,433,088 distinct vectors over HOLD and ALT, with paired signs sharing each ALT base's references. Including the two DEV roles adds 79,616. The reprofiling gate projected 6.135 seconds, and actual wall time was 7.72 seconds with peak RSS 217,572 KiB.

| IID law | Two-sided arm | HOLD crossings / 2,048 | Plus useful hits / 256 | Minus useful hits / 256 | Capped loss, days | Delay given useful hit, days |
|---|---|---:|---:|---:|---:|---:|
| Gaussian | Known centre | 47 | 255 | 253 | 63.71 | 63.22 |
| Gaussian | Projected centre | 1 | 227 | 229 | 82.63 | 77.42 |
| Gaussian | Unused reference | 64 | 204 | 212 | 83.01 | 73.31 |
| Centered exponential | Known centre, descriptive | 79 | 255 | 252 | 61.34 | 60.71 |
| Centered exponential | Projected centre, descriptive | 7 | 235 | 232 | 81.06 | 76.83 |
| Centered exponential | Unused reference | 50 | 210 | 217 | 80.77 | 71.97 |

ALT prealarms were zero for all primary rows. Relative to the projected centre, the matched reference reduced useful recall by 7.81 points in each law. The paired pointwise 95% intervals were [−11.28, −4.34] for Gaussian and [−10.92, −4.70] for centered exponential. The corresponding capped-loss differences were +0.38 days [−1.12, 1.88] and −0.29 days [−1.96, 1.38]. The comparisons share threshold 25 and carry each arm's observed HOLD risk.

In the centered exponential HOLD control, shifting the references by −0.5 on coordinate one raised the two-sided crossing count from 50 to 2,045 out of 2,048, including 394 prealarms instead of one. The paired risk difference was +97.41 points [96.71, 98.11]. This control changes reference exchangeability and has no ALT endpoint. At threshold 25 the matched-reference factor has a 4% crossing bound under the stated IID exchangeable null. In the asymmetric law the two centre-based arms supply descriptive comparisons. The known-centre minus-capital diagnostic crossed on 135/2,048 in that law.

Aggregates are in `results/dec26_ia/ia_pair_final_k20/`.

| File | SHA-256 |
|---|---|
| `DESIGN.json` | `8394c25e61e93a07894ac31a176635bbfd2e945513651a378d6228b9c686814e` |
| `LAW.csv` | `dc8aa341adaa30b0df7ed9445122f8a1739e0b67478cb0cba92e99800f6dbb08` |
| `DEV_PROFILE.csv` | `fcb68a1154a1127154eb4adfcc8359b4532b77fdc82bf4f8f89be578dd55621d` |
| `PROFILE.csv` | `6ebe686bd51ed19936e29190a3b4f710e2efdeba444c6bd815d3679fa431e5cf` |
| `HOLD.csv` | `9fbe944288c955e852b280397ba308f8e476a6831ea3704f29d6982bb589aa92` |
| `OUTCOMES.csv` | `02b057ee4afb65fbe8d914a2fa9187707643e9c74fc768c503f617fccbb59bc1` |
| `PAIRED.csv` | `c7e6357594c8be889fceea27341347f7eed677e3619366045891537cf4aa4442` |

## Errors and Dead Ends

The final worker completed within budget. The shifted-reference result was the prespecified failure control.

## Current State

The unchanged Claude Code Opus 5.6 implementation and 38 passing focused tests cover matched pair swaps, chronological consumption, depletion, deterministic role separation and the Gaussian law diagnostic.

## Vigilance Points

The matched-reference validity argument uses IID observations and an independent fresh reference with the same null law, unseen when the coefficient is chosen. It spends a reservoir and freezes after depletion. Unknown reference drift or volatility dependence can invalidate the exchangeability argument. The factor-two information diagnostic applies to this Gaussian location comparison.

## Recommendations

Carry the finite reference budget, the loss of recall and the source-mismatch failure control into I24.
