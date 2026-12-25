# Prior concentration and mismatch at K97

The synthetic K97 pilot fixed directional Gaussian KL at 0.22314 nats per day. The uniform 64-atom bank nests inside the uniform 256-atom bank. The concentrated bank assigns 90% of its mass to those same 64 atoms and 10% to the other 192. A separately drawn 64-direction law has no shared atom up to sign. Its mean best signed cosine rises from 0.260 to 0.309 as the bank grows. The maximum absolute cosine is 0.500 in both banks. The primary known-onset look uses 33 post-change observations, the first declared horizon with directional information above log 256. Cutoffs use 256 independent CAL paths, with 512 HOLD and 256 ALT paths per declared cell. [Design](i2_prior_mismatch_k97/DESIGN.json) [Prior diagnostics](i2_prior_mismatch_k97/PRIORS.csv)

## Information after 33 observations

The known-direction KL is 7.364 nats. The following mixture and index terms are Monte Carlo estimates. The held-out mean is the log likelihood ratio of the bank against the null, averaged under the held-out law.

| Bank | Entropy, nats | Matched mixture KL | Matched index information | Held-out working gain, nats (pointwise 95% interval) |
| --- | ---: | ---: | ---: | ---: |
| Uniform 64 | 4.159 | 3.583 | 3.883 | −1.081 [−1.301, −0.861] |
| Uniform 256 | 5.545 | 2.524 | 4.805 | −0.359 [−0.552, −0.165] |
| Concentrated 256 | 4.594 | 3.592 | 4.128 | −0.736 [−0.943, −0.528] |

The matched 256-minus-64 mixture KL difference is −1.060 nats [−1.637, −0.482]. This contrast changes both the true law and the monitor. At the same 256 atoms, the matched concentrated-minus-uniform difference is +1.068 nats [0.487, 1.649] and changes the weights in both the law and the monitor. Holding the concentrated truth fixed, using uniform weights costs 0.777 nats [0.665, 0.888]. That mean shortfall estimates the KL from the concentrated mixture to the uniform mixture. [Matched evidence](i2_prior_mismatch_k97/MATCHED_EVIDENCE.csv) [Mismatched evidence](i2_prior_mismatch_k97/MISMATCHED_EVIDENCE.csv) [Paired contrasts](i2_prior_mismatch_k97/CONTRASTS.csv)

## Detection at nominal 5%

The known-onset day-33 look and the causal scan use separate CAL cutoffs. The scan scores days 65–375 and counts a useful first alarm on days 126–250. HOLD risk covers the full exposure of each arm. The two oracles use the held-out dictionary and the realized shift, respectively, in addition to the known onset.

| Exposure and monitor | Matched detections / 256 | Held-out detections / 256 | HOLD alarms / 512 |
| --- | ---: | ---: | ---: |
| One look, uniform 64 | 187 | 36 | 22 |
| One look, uniform 256 | 164 | 42 | 19 |
| One look, concentrated 256 | 194 | 44 | 23 |
| One look, energy | — | 76 | 25 |
| One look, held-out dictionary oracle | — | 197 | 19 |
| One look, known-direction oracle | — | 254 | 30 |
| Causal scan, uniform 64 | 255 | 28 | 24 |
| Causal scan, uniform 256 | 252 | 44 | 29 |

On the held-out paths, the energy control's one-look detection rate exceeds the bank rates by 12.5 to 15.6 percentage points, with 25 HOLD alarms versus 19 to 23. The 256-atom scan lowers paired capped loss by 2.70 days [−5.25, −0.16] relative to the 64-atom scan on held-out directions, with the higher observed HOLD risk. On their own laws, the larger scan adds 5.08 days [1.70, 8.45]. The results cover one held-out draw from the declared generator. Intervals are pointwise and conditional on the fixed laws and the realized CAL cutoffs. [One-look outcomes](i2_prior_mismatch_k97/KNOWN_ONSET.csv) [Scan outcomes](i2_prior_mismatch_k97/SCANNED.csv) [Oracles](i2_prior_mismatch_k97/ORACLES.csv) [Calibration](i2_prior_mismatch_k97/CALIBRATION.csv)
