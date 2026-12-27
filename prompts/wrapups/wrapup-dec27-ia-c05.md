# C05 | Genuinely simultaneous market and covariance step

## Context

C05 adds SYNCHRONOUS126 to the four historical Schur schedules and compares two composite CAL scopes on shared HOLD and ALT paths. Source SHA-256 `fa89236002ae998f46eec9d2618a44238e34cf3645d8e5bd6ac8f957bf8a3da9` and test-only correction SHA-256 `c43f37139a2869af96eaa4784a7e603636deabcc467192bf73a7a823d23b60b0` identify the unchanged diffs from effective Claude Code `claude-opus-5-6`.

## Validated Results

The DEV-only run projected 74.700 seconds. The pilot recorded a 74.670-second gate projection and completed in 74.27 seconds of process wall time with peak RSS 229,236 KiB. Verification checked 12 CAL records, 60 HOLD rows, 315 information records, 180 signed-and-pooled outcome rows and 900 paired contrasts. All 300 within-bank scope contrasts are zero because START sets every cutoff in both scopes. The independent replicate is the base. ALT holds both signs. The [scientific report](../../docs/sections/dec27_ia_c05.md) states the market, sparse and mixed readings and exact timing.

| Aggregate | SHA-256 |
|---|---|
| DESIGN | `e4bdafa1e443624fe8fd8da97c3511be67018d80094c3b624342090f053683e8` |
| CALIBRATION | `60ac3f28cb86aa7ef16f9663e931a622bbe1464da4a6739e71ea8e4864cd2960` |
| HOLD | `52ad031780223e5e77e3737686a8b9a83c14d05cef3594229559e5a8571fb89a` |
| INFORMATION | `1f7ad8d253e821627100c682ac1f03a206ccd55e1823520d1a9aa7929d511f46` |
| OUTCOMES | `7de6ad9da7384389d25b7cd929973187d92a18af7b627c507d5a91a70c891c42` |
| PAIRED | `8cd7b117e90c4de0a7d25f84e904fd9c734cc3378e8f8f3470289ec05876a085` |

## Errors and Dead Ends

The initial test incorrectly required every path's estimated beta to change when row 126 entered the next window. One path retained an all-zero beta. The Opus correction checks the direct covariances and their Schur coefficients on the exact windows, allowing equality in valid cases. The final focused and historical suites passed 30 tests.

## Current State

The [pilot aggregates](../../results/dec27_ia/c05_synchronous_pilot/) retain the full design, both calibration policies, independent denominators, prefix timing, prealarms and sign-resolved first hits.

## Vigilance Points

The comparison conditions on one frozen synthetic world and one calibration realization. Keep the attained risks with the nominal level and the signed denominators. The generator-side path information diagnostics describe deployed directions without entering their detector decisions.

## Recommendations

Quote the synchronous and day-one nuisance findings under their explicit schedule names. Use the fixed and rolling results as the frozen controls for any separate adaptation and contamination comparison.
