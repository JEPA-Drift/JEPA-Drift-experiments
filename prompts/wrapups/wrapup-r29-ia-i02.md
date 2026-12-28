# R29-I02 wrapup

## Context

Supply a frozen TRAIN empirical-CDF marginal normal-score baseline for the nonlinear-source study. The NumPy interface uses the installed SciPy normal quantile.

## Validated Results

All 10 focused synthetic tests passed after the repair. They cover the fixed fixture, ties, affine and asinh order preservation, finite extremes, immutable fitting state, batch consistency, empty queries and invalid inputs. The fixture has lower clipping counts `[1, 1, 1]` and upper counts `[0, 1, 1]`. On a synthetic 4,096 × 20 TRAIN and 2,048 × 20 query workload, median fit and transform times were 2.31 and 8.70 ms. Twenty-five of 40,960 query entries clipped. The READY SHA-256 is `404c5f04308653511286a12939e31b979b55b30e8025107cf4c2d3531e68d9d0`. [READY contract](../../results/r29_ia/i02/NORMAL_SCORE_READY.json)

## Errors and Dead Ends

The first Opus result stored a read-only owning ndarray whose write flag could be restored. The scoped Opus repair backs the sorted TRAIN state with immutable bytes. A wider test invocation included 13 legacy cases that attempted to open absent D2/D3 inputs. Their missing-file failures did not involve reading native observations. The verification was repeated with the focused synthetic suite only.

## Current State

The two-file Opus implementation and repair, source and test hashes, small fixture and measurement are recorded in the READY contract. The module SHA-256 is `7e7d65681d5f84653f269028c3f20d2cdf6fddff4d6a325016d4841aac93ee76`. [Module](../../jepadrift/representations/normal_scores.py) [Focused tests](../../tests/test_r29_ia_i02.py)

## Vigilance Points

The transform assumes matching column order and binary64 inputs for rank fidelity. The tail bounds lose extrapolation magnitude. The comparator must retain its TRAIN-only fit in downstream work. `FINANCE_TRANSFER_BLOCKED` remains effective.

## Recommendations

Use the typed READY fixture to verify the L4 adapter and report clipping at its realized operating point. Proceed to R29-I03 under the existing campaign deadlines.
