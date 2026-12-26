# I14 calibration under an unknown background

## Context

The K20 pilot fixes one Gaussian FIT and the unchanged full R1 path for the Gaussian and GARCH-t7 families. Seed 2026122614 supplies 128 DEV, 256 CAL, 512 HOLD and 128 signed ALT bases per cell. The known-family reference uses its true family for cutoff selection. The broad rule calibrates one cutoff across all four null cells. The gated rule predicts a family from days 1 to 64 and subtracts the matching frozen DEV offset. Independent CAL then fits the full gated procedure across all four cells.

## Validated Results

Twenty-seven scoped tests passed and the worker exited 0. Reconciliation checked 12 cutoff, 16 gate, 36 HOLD, 36 ALT and 168 paired rows. The prefix classifier correctly classified 417/512 Gaussian HOLD bases and 314/512 GARCH-t7 bases per stratum. The two strata share the prefix. The DEV threshold offsets were 6.83011 and 6.20095 in that family order.

At nominal 5%, HOLD crossings for the broad versus gated rule were 7 versus 8 on Gaussian CLEAN, 16 versus 17 on Gaussian QUARTER_X2, 19 versus 29 on GARCH-t7 CLEAN, and 28 versus 36 on GARCH-t7 QUARTER_X2, all out of 512. The gated QUARTER_X2 GARCH-t7 estimate was 7.03%, with Wilson 95% interval [5.12%, 9.58%]. The gated-minus-broad capped-loss difference there was −3.73 days [−5.67, −1.79]. Its recall difference of +1.56 points [−1.50, 4.63] was unresolved. On the two Gaussian strata, the known-family rule improved capped loss by 3.56 and 3.71 days, with two to three additional HOLD alarms per 512.

| Output | SHA-256 |
|---|---|
| DESIGN.json | `1a553bb03a5b386807eebd38030d22f7cd88d12459da4cc01b076ef3a26f4abb` |
| GATE.csv | `7c7f4a778327fd381550b5d270b416d1146698ed25b7141a660bb15a384cf476` |
| CALIBRATION.csv | `ef933fc5784e2527a15a6361241457e9f642823d42cff88c0c25c6aa2ebbc072` |
| HOLD.csv | `fc8f5e802596727aa048aeeb9595063ca03b821812105336bcc3bb032f6cc881` |
| OUTCOMES.csv | `1ad372cdb9b6bf0a0aabe0c60e556e94d42180f5863325c9e92a68fa38b08a50` |
| PAIRED.csv | `e849b5ee4b31db8470ccc80da227c39ed32d2b93d2040e7e80ce1e7c445cbe17` |

## Errors and Dead Ends

The gated power gains came with increased attained HOLD risk in this calibration. The tested gate does not qualify as a power improvement at no higher risk.

## Current State

The Opus patch SHA-256 is `56c8bd0c433a0b06f5fdca1ebdf07a2c066704aa319383c439fc4d2a82a9de2e`. The output tables map to `experiments/dec26_ia_i14.py` and `results/dec26_ia/i14_unknown_background_k20/`.

## Vigilance Points

The finite-epoch calibration statement averages over CAL under the specified exchangeability. The reported risks condition on the realized FIT, DEV and CAL. Threshold comparisons use a common nominal risk, and their attained risks differ. This pilot covers two declared backgrounds.

## Recommendations

Retain the broad composite as the unknown-family reference for these cohorts.
