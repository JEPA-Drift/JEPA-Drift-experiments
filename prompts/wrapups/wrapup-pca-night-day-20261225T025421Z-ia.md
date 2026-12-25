# IA night and day campaign

## Context

The campaign started at 02:56:15 UTC on 25 December 2026 from `4c0b65cc2d68632cb5c7848dcf6b390a76090447`. P0 defines the synthetic design and P1 implements the intervention that crosses physical-coordinate past RMS with fitted geometry. Claude Code `claude-opus-5-6` authored all source and tests in read-only snapshots. The local owner integrated the complete diffs and ran the targeted tests.

## Validated Results

P0 declares independent FIT, DEV, NORM, CAL, HOLD and ALT roles, with iteration-order-independent signed bases. The initial strong Gaussian K97 cell doubles a random physical quarter of the coordinates per base. `RAW_FIXED` and `GAUSSIAN_EQUAL_J` are separate alternatives. Calibration uses strict path maxima at nominal 0.01, 0.025 and 0.05. P1 uses G0 and G1 in the same canonical FIT units, with strictly lagged 32-row normalizers. The four crossed arms and the two postprojection controls share the frozen LR-JS bank. The FIT replay reports transformed means without subtracting them.

P2 passed 27 targeted tests over the design, kernel and runner, including positive and negative score controls. The frozen aggregate K97 Gaussian pilot completed at 03:22:08 UTC with 128 CAL and 256 HOLD bases per stratum and 64 coupled ALT bases per scenario. All 18 CAL thresholds matched the maximum of the two-stratum strict ranks and all first-hit classes summed to their declared denominators. At nominal 5% in `RAW_FIXED`, the paired RMS effects were −15.35 days [−23.48, −7.22] at G0 and −13.09 [−20.21, −5.96] at G1. Scaled-stratum HOLD counts fell 19→13 and 19→11 out of 256. CLEAN counts rose 0→7 and 0→5. The static geometry edge was −0.02 days [−0.09, 0.06]. [Pilot report](../../results/pca_night_day_20261225T025421Z_ia/REPORT.md)

| File | SHA-256 |
| --- | --- |
| `experiments/ia_day_design.py` | `017c078e040937c690c4c7fdb80d02d55ef74f9685a735a305ff715a9bad17d2` |
| `tests/test_ia_day_design.py` | `7ba84ec6e3debf233265e0aa2e5c9b486446620259686b438ff2ac896ea03944` |
| `experiments/ia_day_precondition.py` | `87bd27b09871552acfa8294234b8cb30ef0358d46fc80587f145aea2aac227b5` |
| `tests/test_ia_day_precondition.py` | `15e473501d2949b7de973d5bd3f3aec020547c48b845c7f610564b1912183022` |

P2 source hashes are `6c1a6bbd15b80df544f01b0695232c4a45ec758d3b38b450fcec869953a48f4c` for `experiments/ia_day_precondition_run.py` and `741c77c8fdf1196a712fecdfd5796bfc3a2209e94244806e99af298e5412a5ab` for `tests/test_ia_day_precondition_run.py`. The following paths are relative to `results/pca_night_day_20261225T025421Z_ia/p2_gaussian_k97/`.

| Output | SHA-256 |
| --- | --- |
| `CALIBRATION.csv` | `054fa2b0a354d0110ea4801385a15924d116fbe1723f734c18737550d4fd2f4b` |
| `COST.csv` | `b6ec8750870cf0143d96e180223e536ceab8d180e3c1edb6bd8de87352ad6a00` |
| `DESIGN.json` | `9a7e66b640c4a4484387c70657c26d5a33e20d915cdd89f1dd3408a4a3f9ee2a` |
| `HOLD.csv` | `f9be3f8174af983cb07bb5bd84d75f5027c2c00cfbd76dc421dc935f628b5e8a` |
| `MAPS.csv` | `daf3061051c37b70f22cc610e47df5359575e039ca26063e624b390da361e290` |
| `OUTCOMES.csv` | `958af720172c4f15d3052c6edff3eee0eae032b4a59816311c3219d4afd4bc4f` |
| `PAIRED.csv` | `e7b0dca82c7b916ad1a48315c3a712e7bf9e764905274607966c100b4a60afc4` |
| `PAST_RMS.csv` | `a915d5da4a9bbac337d21c682f421259396080da8536407f52a47bcabaa25474` |
| `TARGET.csv` | `5036412c435141fed4930667766a1406d1dd46bdb912e0eaa11954961fd383c1` |

## D0 source qualification

D0 implements Chen, Wang and Samworth's Algorithm 1 with the practical sparse threshold from Section 4.1. Seven tests passed, including hand-computed scores, a tail reset at zero, and equality against an independent suffix-sum reference on short streams. The scorer exports diagonal, dense off-diagonal and sparse off-diagonal components, and requires a fixed family beta. The empirical finite-epoch calibration and timing profile are pending in D1. [Primary source](https://academic.oup.com/jrsssb/article/84/1/234/7056123)

| D0 file | SHA-256 |
| --- | --- |
| `experiments/ia_day_ocd.py` | `0a2354ffb09f3dfffb86b60904c01a3a9444a52b249788aed53f7a763340a10f` |
| `tests/test_ia_day_ocd.py` | `a31068809315075ee70ea261a5e8616945c99291bab9e15a09fa382d386502c8` |

## Errors and Dead Ends

The initial design inherited a nominal grid that omitted 0.01 and lacked the independent NORM role. P0-R1 corrected both without shifting existing seed keys. P0-R2 removed three inline comments with no executable change. The provider refused P2-R1 under the five-hour quota, with reset metadata at 05:00 UTC. The verified P2 runner executed its aggregate pilot. The local first-hit checkpoint and complete transformed FIT mean vectors remain pending for later runs.

## Current State

P0, P1, the P2 aggregate pilot, and the D0 source kernel are complete. The timed idle callback was consumed by the same owner and acknowledged at 02:59:07 UTC. The 05:03 wake was acknowledged at 05:03:56 UTC and Claude accepted D0 under the verified model. The synthetic runtime profile was kept local for budgeting. The runtime is Python 3.12.9 and NumPy 2.4.4 with one BLAS thread per worker. The campaign continues on its dedicated exploratory branch. The morning report at 07:40 UTC and the 07:53 UTC wake remain armed. The admission cutoff is 21:40 UTC and the hard stop is 22:00 UTC on 25 December.

## Vigilance Points

Crossing the normalizer and covariance fit isolates changes in the working score. The exact conditional Gaussian population KL is invariant under the full-rank predictable maps in these arms. Working gain, target attenuation, and observed delay have separate interpretations. The early FIT replay initializes its RMS from the clean FIT panel. CAL and subsequent monitor paths use the same frozen FIT initialization with no future monitoring rows.

## Recommendations

Profile and calibrate the published ocd kernel in D1. Retain the fixed-G0 RMS comparison for P3 with fresh support and timing cohorts. Transport decisions require separate evidence under heavy tails and dependence. Continue to report paired endpoints at attained risks by nuisance stratum.
