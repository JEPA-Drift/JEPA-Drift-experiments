# IA I02 diagonal covariance comparator at K20

## Context

The diagonal arm uses the diagonal of R1's shrunk second moment, with the original full-matrix shrinkage intensity. All four arms score the same paths and use identity, diagonal, shrunk-full or privileged true covariance in their directions and increments. The fresh root seed is `2026122602`. The per-background composite uses CAL256, HOLD512 and ALT128 paired bases in each of CLEAN and QUARTER_X2. The shift is the strong RAW_FIXED condition.

## Validated Results

HOLD false alarms at nominal 5%, out of 512 bases per cell.

| Background | Stratum | Identity | Diagonal | Shrunk full | True covariance |
| --- | --- | ---: | ---: | ---: | ---: |
| Gaussian | CLEAN | 7 | 8 | 14 | 18 |
| Gaussian | QUARTER_X2 | 16 | 16 | 19 | 20 |
| IID t7 | CLEAN | 13 | 15 | 13 | 20 |
| IID t7 | QUARTER_X2 | 23 | 23 | 18 | 23 |
| GARCH-t7 | CLEAN | 7 | 12 | 9 | 24 |
| GARCH-t7 | QUARTER_X2 | 8 | 13 | 9 | 26 |

Observed risk stayed at or below nominal in all 54 deployable HOLD cells. Five of the 18 privileged oracle cells exceeded nominal by less than one observed event out of 512. The 36 CAL cutoffs use the declared ranks and within-family maxima, and the 24 causal perturbation cells have zero score and shrinkage prefix differences. The 72 ALT cells each retain 256 signed first-hit classifications, with 128 bases per paired contrast.

At nominal 5% on GARCH-t7 QUARTER_X2, shrunk full increased useful recall by 8.20 percentage points relative to diagonal (pointwise 95% interval [4.02, 12.38]) and had 9 false alarms compared with 13 on HOLD. The capped-loss difference was −1.11 days ([−3.19, 0.97]). On GARCH-t7 CLEAN, the full-minus-diagonal capped-loss difference was 0.45 days ([−1.21, 2.10]). Both covariance arms improved on identity in both GARCH-t7 strata while having more HOLD false alarms than identity. On iid t7 QUARTER_X2, shrunk full increased capped loss by 3.14 days relative to diagonal ([1.57, 4.70]), with 18 versus 23 HOLD false alarms. On Gaussian CLEAN, the full-minus-diagonal capped-loss difference was −2.68 days ([−3.70, −1.65]) and HOLD false alarms rose from 8 to 14.

These are paired contrasts at common nominal levels. The intervals are pointwise over paired bases, conditional on one synthetic world and one calibration per background. The t7 increments remain working scores.

## Errors and Dead Ends

The scoped Opus source delivery and compute job both exited 0. The supplied unified diff uses standard two-file headers and applied unchanged with `git apply`. The 28 targeted tests include default I01 equivalence, positive diagonal values, explicit R1 path equivalence and causal prefixes.

## Current State

The exploratory artifacts are under `results/dec26_ia/i02_diagonal_k20/`. The source and test are `experiments/dec26_ia_i01.py` and `tests/test_dec26_ia_i01.py`. Effective implementation model was `claude-opus-5-6`. The unmodified diff SHA-256 is `342e90fdeff55866230fd813305a7cc3668994a6fbf915fda1b45b244149febc`. The historical R1 implementation remains unchanged.

| Artifact | SHA-256 |
| --- | --- |
| DESIGN.json | `b8d4e710b6d75d9617becd95c00eabffa5459de35ee5d6afcadb60b3b5eed4cf` |
| PROFILE.csv | `0c819ded590b49672f59d4e89613b77bc5a43da88a1521cd02ba31b52310e930` |
| CAUSALITY.csv | `371ddcb63ca983e55bb05286c0439bafd54e44d11d263bc9e9de0a13988c3c2e` |
| CALIBRATION.csv | `5e97ae178a87a569065974a3a147ba57736d2914bc6f3c2f163de109b31e72c9` |
| HOLD.csv | `2f1d1090a5da85ea414dc43a29208cd12f57064482250083dd77f4348506cb2c` |
| METRIC.csv | `9adb51be972798c9c06247b5812e11b4594cbf06f816f371861ba59d249592bb` |
| OUTCOMES.csv | `ee9cb518eb8ce16734ba3cdf38c13958b7a049d373afa17b088b3e068b37da5c` |
| PAIRED.csv | `b2040191e92ee970ac8d4ca880e1b1e76d45334b5024fd1f75bc89e699ffc5e7` |
| COST.csv | `6c8a412022530ddbb8e9c2b675c79b923dfe49e8b08b7e483a0e8ef19ce64530` |

## Vigilance Points

Risk differences can account for part of the observed power differences. In GARCH-t7 QUARTER_X2 the useful-recall contrast favors the full arm at lower observed risk, while the paired capped-loss interval spans zero. The weak, equal-J, unknown-family and multi-world conditions remain open.

## Recommendations

Use I03 to isolate the quadratic penalty from the predictable linear coefficient and the shrinkage and cap rules. Profile K97 before extending selected deployable arms in I04.
