# B-PARITY-3 | Primary frozen transfer to W113

The nuisance-regime gain from odd encoding transferred to W113 for all three learned W101 encoders. Odd PCA8 and raw PCA8 gave identical outcomes. The fits stayed frozen and W113 supplied independent NORM, CAL, HOLD and ALT cohorts. The two reflected paths stayed in one base, and the predesignated positive orientation had a separate calibration.

## Composite calibration and positive orientation

Each arm used nominal 0.05, with 1,024 HOLD bases per regime and 128 paired persistent-MEAN ALT bases. The loss contrast is odd minus raw in capped ticks. Intervals are pointwise and conditional on the frozen fits and realized calibration.

| Representation | Useful ALT hits, raw → odd | HOLD alarms, raw → odd | Capped loss, raw → odd | Paired change [95% interval] |
|---|---:|---:|---:|---:|
| JEPA8 | 0 → 96 | 57 → 36 | 125.00 → 92.99 | −32.01 [−37.26, −26.76] |
| Reconstruction8 | 6 → 76 | 70 → 63 | 124.49 → 94.97 | −29.52 [−35.79, −23.25] |
| Shuffled JEPA8 | 77 → 105 | 63 → 51 | 106.34 → 74.56 | −31.78 [−36.64, −26.92] |
| PCA8 | 106 → 106 | 43 → 43 | 76.51 → 76.51 | 0.00, constant difference |

These are PRIVATE_SCALE_X2 results at the attained risks. The composite-to-CLEAN cutoff ratio moved from 16.69 to 1.00 for positive-orientation JEPA8. Population risk equivalence remains unestablished. Under the historical base-any endpoint, raw and odd JEPA8 had 60 and 36 HOLD alarms per 1,024 bases.

Under CLEAN known-regime calibration, odd reconstruction increased capped loss by 6.99 ticks with 47 versus 46 HOLD alarms. Odd shuffled JEPA increased it by 0.32 ticks with 54 versus 46 alarms. In the nuisance composite comparison, raw PCA4 reached 117 useful hits per 128 ALT bases and a loss of 65.41 ticks at 46 HOLD alarms per 1,024. The full tables retain both endpoints, both regimes, and the one-pass raw versus two-pass odd inference cost.

The primary results use the known-zero odd center justified by the synthetic symmetry.

The [CAL seal](SEAL.json), [112 HOLD rows](HOLD.csv) and [192 ALT rows](ALT.csv) record the exact cuts, attained counts, and paired comparisons. All ALT outcomes were checked against 4,608 local signed first-hit rows.

## Asymmetric CLEAN null

The stress used 512 separate W113 null bases. The specified quadratic transform preserves the Gaussian marginal mean and variance in four private coordinates while changing skewness and higher moments. The generated orientation was transformed first, then reflected within base. All nine arms used the original symmetric W113 NORM transforms and endpoint cutoffs. The comparison below describes independent cohorts.

| Positive-orientation arm | Cutoff policy | Asymmetric alarms / 512 | Symmetric CLEAN alarms / 1,024 |
|---|---|---:|---:|
| Raw JEPA8 | Known regime | 25 | 51 |
| Odd JEPA8 | Known regime | 18 | 46 |
| Odd JEPA8 | Composite | 18 | 46 |
| Raw shuffled JEPA8 | Known regime | 56 | 46 |
| Odd shuffled JEPA8 | Known regime | 61 | 54 |
| Odd shuffled JEPA8 | Composite | 47 | 33 |

Odd shuffled JEPA8's composite alarm rate increased from 3.22% to 9.18% even though the reflected paths gave identical scores. Score equality within a reflected pair therefore coexists with a change in attained risk under the asymmetric generator. The known-regime cutoff uses privileged CLEAN knowledge. Counts, both endpoints and all other arms remain available in the [36-row stress table](ASYMMETRIC.csv).

## Estimated-center sensitivity

The two odd encoders retained the original W113 NORM scales. Each estimated center used only the predesignated positive orientation of 32 separate CLEAN W113 NORM bases. Their lengths in primary NORM units were 0.01683 for JEPA8 and 0.02668 for PCA8. The two reflected paths yielded different scores once the latent center was estimated. At the nuisance composite base-any thresholds, their first alarm times differed on 15 of 1,024 HOLD bases for JEPA8 and 19 for PCA8.

The loss change compares estimated versus known-zero centering under PRIVATE_SCALE_X2 composite calibration. The intervals condition on the transferred fits, realized center and CAL, with 128 paired ALT bases.

| Arm and endpoint | Estimated HOLD / 1,024 | Known-zero HOLD / 1,024 | Capped-loss change [95% interval] |
|---|---:|---:|---:|
| Odd JEPA8, base-any | 36 | 36 | +0.72 [−0.11, +1.55] |
| Odd JEPA8, positive orientation | 33 | 36 | +1.88 [+0.31, +3.44] |
| Odd PCA8, base-any | 46 | 43 | +1.47 [+0.74, +2.21] |
| Odd PCA8, positive orientation | 49 | 43 | −3.14 [−4.88, −1.40] |

Center estimation changed both the signed scores and attained operating points. For PCA8 the two endpoints gave opposite changes in loss. The data support a sensitivity to centering, with neither a uniform gain nor an equal-population-risk conclusion. The [12-cutoff seal](CENTER_SEAL.json), [48 HOLD rows](CENTER_HOLD.csv) and [80 ALT rows](CENTER_ALT.csv) include both regimes, both calibration policies, and every comparison with the known-zero controls.
