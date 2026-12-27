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

The asymmetric CLEAN stress and estimated-center sensitivity are separate assays. The primary results use the known-zero odd center justified by the synthetic symmetry.

The [CAL seal](SEAL.json), [112 HOLD rows](HOLD.csv) and [192 ALT rows](ALT.csv) record the exact cuts, attained counts, and paired comparisons. All ALT outcomes were checked against 4,608 local signed first-hit rows.
