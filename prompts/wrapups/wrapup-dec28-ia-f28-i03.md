# F28-I03 | Fresh-frame RMS and Schur pilot

## Context

Effective Claude Code `claude-opus-5-6` authored the two-file runner and tests. The exact accepted diff has SHA-256 `d03958210c9bff2b0862773600d1c515dd483f89cb42bdb50b98d85f6a47f938`. The scorer remains byte-identical to C15 at `6e9b2eeb2a26944fabde50d96cf448a5c6705580`. The 32 F28-I03 and C15 scoped tests and pyflakes checks passed.

## Validated Results

The independent DEV projection was 49.991 seconds. The pilot ran for 51.07 seconds with peak RSS of 218,852 KiB. Frame, FIT, map and shift fingerprints reproduced and bound both pilot frames to DEV. The review reconciled 80 HOLD rows, 100 paired HOLD contrasts, 40 HOLD scope contrasts, 96 signed and pooled ALT outcome rows, 360 ALT arm contrasts, 144 ALT scope contrasts, 48 duration contrasts and 24 signal rows.

| Evidence | SHA-256 |
|---|---|
| `CALIBRATION.csv` | `e58f647147b95efbcd166d0d34223c4178966f1d0e8b74ecf403ccd257d3b6a4` |
| `HOLD.csv` | `3d3c66f599987d832bbfb231bccc160bd78b5c2483f1a320d89c1624337b5628` |
| `OUTCOMES.csv` | `ffdce2e6d29d93de6edaf4916b0f54c50bf5d3d71b13c61e0cd8ae9df80882a8` |
| `ALT_CONTRASTS.csv` | `fa451e429f71c143ad6365dcb314ec6d75c902e76ae8fa0984b8f3106be50d15` |
| `SIGNAL.csv` | `c4385422449912cf30cdd7329afb74b987b18f6cb52d0f2155e0176f907f0625` |

## Errors and Dead Ends

RMS did not recover substantial recall under START at the chosen amplitude. Schur increments were small and their nonzero recall intervals included zero. Broader calibration reduced RMS-off START crossings in HOLD but left the observed useful ALT counts unchanged.

## Current State

The aggregate pilot and DEV profile are ready for manuscript use. The report keeps the two frames separate and distinguishes retained shift norm from Gaussian KL. [Scientific report](../../docs/sections/dec28_ia_f28_i03.md)

## Vigilance Points

Both signs share the same base. Common nominal α leaves attained risks unequal, especially in CLEAN. The results are conditional on two chosen Gaussian frames and do not support anytime control or transfer to a different null law.

## Recommendations

Retain the negative Schur result and the duration dependence. No expansion is selected.
