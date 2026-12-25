# IA night and day campaign

## Context

The campaign started at 02:56:15 UTC on 25 December 2026 from `4c0b65cc2d68632cb5c7848dcf6b390a76090447`. P0 defines the synthetic design and P1 implements the intervention that crosses physical-coordinate past RMS with fitted geometry. Claude Code `claude-opus-5-6` authored all source and tests in read-only snapshots. The local owner integrated the complete diffs and ran the targeted tests.

## Validated Results

P0 declares independent FIT, DEV, NORM, CAL, HOLD and ALT roles, with iteration-order-independent signed bases. The initial strong Gaussian K97 cell doubles a random physical quarter of the coordinates per base. `RAW_FIXED` and `GAUSSIAN_EQUAL_J` are separate alternatives. Calibration uses strict path maxima at nominal 0.01, 0.025 and 0.05. P1 uses G0 and G1 in the same canonical FIT units, with strictly lagged 32-row normalizers. The four crossed arms and the two postprojection controls share the frozen LR-JS bank. The FIT replay reports transformed means without subtracting them. Seventeen targeted tests passed. The pilot has not run.

| File | SHA-256 |
| --- | --- |
| `experiments/ia_day_design.py` | `017c078e040937c690c4c7fdb80d02d55ef74f9685a735a305ff715a9bad17d2` |
| `tests/test_ia_day_design.py` | `7ba84ec6e3debf233265e0aa2e5c9b486446620259686b438ff2ac896ea03944` |
| `experiments/ia_day_precondition.py` | `87bd27b09871552acfa8294234b8cb30ef0358d46fc80587f145aea2aac227b5` |
| `tests/test_ia_day_precondition.py` | `15e473501d2949b7de973d5bd3f3aec020547c48b845c7f610564b1912183022` |

## Errors and Dead Ends

The initial design inherited a nominal grid that omitted 0.01 and lacked the independent NORM role. P0-R1 corrected both without shifting existing seed keys. P0-R2 removed three inline comments with no executable change.

## Current State

P0 and P1 are qualified for P2 integration. The timed idle callback was consumed by the same owner and acknowledged at 02:59:07 UTC. The synthetic runtime profile was kept local for budgeting. The runtime is Python 3.12.9 and NumPy 2.4.4 with one BLAS thread per worker. The campaign continues on its dedicated exploratory branch. The admission cutoff is 21:40 UTC and the hard stop is 22:00 UTC on 25 December.

## Vigilance Points

Crossing the normalizer and covariance fit isolates changes in the working score. The exact conditional Gaussian population KL is invariant under the full-rank predictable maps in these arms. Working gain, target attenuation, and observed delay have separate interpretations. The early FIT replay initializes its RMS from the clean FIT panel. CAL and subsequent monitor paths use the same frozen FIT initialization with no future monitoring rows.

## Recommendations

Run the bounded P2 pilot with independent roles and strict CAL maxima. Report paired endpoints by nuisance stratum and interpret contrasts at their attained risks.
