# REPORT — JEPA task extension, campaign 20261220

Exploratory only. Contrasts are descriptive; no equivalence of risk, ARL or anytime-validity is claimed.

## Why this campaign exists

C8 measured pair detection with a bank whose support was fixed before any target existed, but the
published sparse target `pairs[len(pairs)//2]` of the historical C8 bank always lies inside that bank.
The 24 pairs cover 24 of the 1176 residual pairs at width 50, so C8 supports a claim about the aligned
support, not about an unknown one. C10 replaces this with banks declared a priori, targets drawn by an
independent stream, and an explicit aligned / unknown decomposition.

## Corrected reading of the previous lot

| claim | published value | source file |
| --- | --- | --- |
| C7 calibration size | cal 512, hold 512 per stratum, 192 ALT bases, namespace 530 | `c7_dense_t3_w50.csv` |
| C8 calibration size | cal 400, hold 600 per stratum, 128 ALT bases | `c8_pair_bank/c8_pair_bank_w50_t3.csv` |
| C7 dense direction cost | 6.595 ms per path (0.848 diagonal, 80.025 low rank, 11.231 diagonal target) | `c7_dense_t3_w50_direction_seconds.csv` |
| C8 sparse unknown, rho .3, GARCH-t | sign 1.56 %, angular 2.34 % | `c8_pair_bank/c8_pair_bank_w50_t3.csv` |
| C8 sparse unknown, rho .3, FIT bootstrap | sign 14.84 %, angular 17.19 % | same |
| C9 endpoints | LOCATION `TRANSFER_FULL_SHRINKAGE`, ANY_CHANGE `FLAT_Q95_JOINT_ORIGINAL` | `c9_transfer_pilot/` |

Namespace 530 is reused across the C7 arms, so its arms are not independent replications of the
width-50 t3 experiment. The low-rank arm rebuilds a dense matrix from `eigh` and solves dense: its
80 ms is a measured cost, not an `O(pr^2)` saving, and its failure is not attributable to rotation
leaving an unmeasured subspace alone.

## C10 design (in flight)

`experiments/task_extension_pair_scan.py`, NumPy + pandas only: FIT geometry with PC1 excluded and
monitored separately, banks C8 / FIT4 / ALL fixed before targets, targets on an independent seed
(1 random, 1 inside C8, 1 outside C8, 4, 8, dense; mixing .3 and .6 declared, not realised),
prefix rolling windows L in {16, 32, 64} on prefix sums, MAX for sparse and L2 for dense with
independent NORM scales, one strict CAL rank boundary per cell and a composite over strata.
Realised marginal ratio and realised correlation are reported next to the declared mixing.
