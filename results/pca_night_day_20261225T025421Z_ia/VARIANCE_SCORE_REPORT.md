# R1: predictable variance-aware directional score (synthetic K20)

Exploratory, synthetic only, seed 2026122532; CAL 1024, HOLD 1024 and ALT 512 bases. Tables and `DESIGN.json`: `r1_variance_score_k20/`. Source: `experiments/ia_day_variance_score.py`; tests: `tests/test_ia_day_variance_score.py`.

## Arms
- `RMS_LR_JS`: the anchor (causal RMS, G0, LR-JS).
- `VARIANCE_LR_JS`: the same directions and score in the metric of the second moment of the last 64 strictly past rows about the FIT centre, shrunk toward the identity.
- `ORACLE_COVARIANCE_LR_JS`: true conditional covariance given the past; privileged, not deployable.

## A design flaw limits the Gaussian comparison
Each arm has one composite cutoff over `CLEAN`, `QUARTER_X2` and a GARCH-t7 cell. At nominal 5 % the GARCH cell sets the anchor's cutoff (10.77, against 6.00 and 6.82 in the Gaussian strata), while `QUARTER_X2` sets it for the other two arms. The arms therefore attain very different HOLD risks:

| Arm | CLEAN | QUARTER_X2 | GARCH-t7 |
|---|---|---|---|
| anchor | 0.3 % | 0.7 % | 6.2 % |
| variance-aware | 3.7 % | 5.0 % | 4.7 % |
| oracle covariance | 4.9 % | 4.8 % | 4.2 % |

In the two Gaussian strata, variance-aware minus anchor (capped loss -26.8 and -23.7 days, useful recall +0.25 and +0.34) compares unmatched risks and must **not** be read as a gain.

## What can be read
95 % intervals over ALT bases, nominal 5 %.

- GARCH-t7 cell, variance-aware minus anchor: capped loss -13.2 [-14.9, -11.5] days, useful recall +0.18 [0.15, 0.21]. The anchor has the higher attained risk in this cell (6.2 % against 4.7 %), so the unmatched risk favours the anchor.
- Variance-aware minus oracle, where attained risks differ less (at most 1.2 points): capped loss +6.0 [4.7, 7.3] (CLEAN) and +5.7 [4.1, 7.3] days (QUARTER_X2); in the GARCH cell +22.7 [20.8, 24.5] days.

## Limits
Conditional on one frame, one FIT per background and the CAL cutoffs; no multiplicity correction. The covariance is a second moment about the FIT centre, so a lasting shift inflates its own variance estimate and attenuates its own score. This is a working score for a location shift: no likelihood, e-process, ARL or covariance-drift statement. Not run: other memory lengths, other targets, weak or equal J, the G1 map, K97, per-background calibration, native data.
