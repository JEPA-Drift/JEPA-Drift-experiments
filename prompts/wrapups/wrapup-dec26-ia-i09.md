# I09 conservative centre correction

## Context

The K20 pilot uses unit-variance spherical Gaussian FIT and monitoring observations, a raw coefficient of 0.25 on coordinate one, and independent FIT means drawn from the exact law for 1,024 FIT observations per base. The correction divides each bounded raw-tanh factor by 1.04788 at the chosen coefficient and radius. With alpha .05 and delta .01, the corrected threshold is 25. The bound is .04 conditional on any covered FIT and .05 unconditionally. The known-centre and uncorrected fitted-centre arms use numeric threshold 20. The uncorrected fitted-centre arm carries no theoretical crossing guarantee.

## Validated Results

Twenty-five scoped tests passed and the worker exited 0. Five of 1,024 HOLD FIT means fell outside the ball (0.49%, Wilson 95% interval 0.21% to 1.14%). The corrected product and start mixture each crossed on 0/1,024 HOLD bases (upper endpoint 0.37%) and 0/1,019 covered HOLD bases. The uncorrected product and mixture crossed 48/1,024 and 41/1,024, compared with 44/1,024 and 35/1,024 at known zero.

For the positive shift, useful recall fell from 488/512 to 136/512 for the product and from 510/512 to 319/512 for the start mixture. The negative shift produced no useful detections in either arm. Averaged over the two signs within each base, corrected minus uncorrected capped loss was +28.65 days (95% interval [27.43, 29.87]) for the product and +24.13 ([23.27, 25.00]) for the mixture. Both contrasts pair independent bases at the arms' attained HOLD risks.

| Output | SHA-256 |
|---|---|
| DESIGN.json | `e00138915b8b26a405384ac641ddbfdbd49ec4ccda2899446e147c5ab19a7699` |
| HOLD.csv | `cdc577f2c673ba3aee9adae49d07452f216b46c0402c95ac1557c67f9c285f77` |
| OUTCOMES.csv | `70d2c3a2a786de860887fa35aaaa37146a6eae57d6c77d197a4bf7ca704a04f8` |
| PAIRED.csv | `4ad42074ab4d53607ababb4064a0a4a3564434f023366de1bd8d94d2031c122d` |

## Errors and Dead Ends

The corrected factors lost substantial useful recall in this pilot. The one-sided coefficient had no useful detections on the opposing shift.

## Current State

The accepted Opus 5.6 patch has SHA-256 `ea41bbdf32e39cbe61708e8094a381325400de5e57058390937350f40a60710d`. The tables map to `experiments/dec26_ia_i09.py` and the design in `results/dec26_ia/i09_centre_ball_k20/`.

## Vigilance Points

The confidence-ball calculation assumes independent Gaussian FIT with known spherical scale. The factor argument uses raw coordinates and conditional central symmetry about a fixed centre. The pilot uses one fixed one-sided coefficient. The intervals are pointwise.

## Recommendations

Carry the observed risk and power cost forward together when comparing centre corrections.
