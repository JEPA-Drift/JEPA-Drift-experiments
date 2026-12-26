# I07 calibration-conditional replication

## Context

The I07 mode runs the fixed I06 DYNAMIC_G0 score with seed 2026122607. Four independent FIT draws are crossed with six disjoint 1,024-epoch CAL panels. CAL512 is a fixed prefix, and both sizes share 4,096 HOLD and 256 paired ALT bases per stratum from independent roles. The `CONDITIONAL` table summarizes the six panels of each fixed FIT draw.

## Validated Results

Forty-one scoped tests passed and the six I06 default output files were reproduced byte for byte. The worker exited 0. Reconciliation checked 21 rank, 432 calibration, 864 HOLD, 864 ALT, 1,152 paired and 144 within-FIT summary rows.

The observed maximum stratum HOLD risk exceeded nominal in 33/144 standard cells, 1/144 tolerance cells at delta .10 and 0/144 at delta .05. The single tolerance exceedance was 205/4,096 and its pointwise Wilson interval includes the nominal .05. Eleven of 288 standard stratum intervals lay wholly above nominal, versus zero for each tolerance reading. The 288 intervals for delta .05 lay wholly at or below nominal. The cells and intervals depend on common data.

At nominal 1% and delta .05, the median paired useful recall reduction over the 24 crossed cells was 16.21 percentage points on CLEAN and 18.75 on QUARTER_X2 with CAL512. With CAL1024 the medians were 6.64 and 8.98 points. The median capped-loss increases fell from 11.74 to 5.16 days on CLEAN and from 11.25 to 5.31 on QUARTER_X2.

| Output | SHA-256 |
|---|---|
| DESIGN.json | `7b88459c2866fe3d54271802827477a813270f637906379f5fabd000876b5df3` |
| RANKS.csv | `37dd098e4aa1c51c906931adba9c76e0e4eb29c9a94aa2a239a89d3b4259711e` |
| CALIBRATION.csv | `956dceb7333e74448da32a5fe3afd0f60a7c22fe67c359472c266d7cafd52da2` |
| HOLD.csv | `f3b07fbca0716180a58d6585000093774c9ee5a4d1b275558bce04c736e3477c` |
| OUTCOMES.csv | `4c6d93349474cea3a840886f57f1ea8f25b81b2cf9d4e03c9da9bdf853a4c502` |
| PAIRED.csv | `ec82afabdf18099537badfe198d17febab5a29ff7cfb6f09417af19cef28121c` |
| CONDITIONAL.csv | `e91018b4d00494fc5ec4337ca7230c8a9c3437af3cf08a02626a9b3f510ee894` |

## Errors and Dead Ends

Tolerance ranks cost power, especially at the smaller CAL size and the lowest nominal level. The observed one-count tolerance exceedance at nominal 5% remains unresolved by the HOLD interval.

## Current State

The Opus patch SHA-256 is `00882d13ffc2f9be94e43ce0f5525370461fe7e635ff1de063822b2665e0c828`. The output tables map to `experiments/dec26_ia_i06.py --conditional-replication` and `results/dec26_ia/i07_conditional_risk_k20/`.

## Vigilance Points

The six CAL panels share HOLD within each FIT draw, and the crossed FIT draws also share bases. Their observed-risk dispersion includes finite-HOLD error. Pointwise interval categories and across-cell medians describe this replication. The exact continuous single-stratum calibration-tail result is separate.

## Recommendations

Report the attained HOLD risks alongside the associated power costs for each calibration size.
