# C06 | Lagged Schur adaptation

## Context

C06 compares a predeclared lag-16 rolling Schur policy with the historical banks in a new Gaussian K20 world. Effective Claude Code `claude-opus-5-6` delivered the two-file patch `52aff010d2415749593808e99b41111f34cb835c5c97a353677f9efef8f887d4`. Its body was applied unchanged.

## Validated Results

C06 and C05 passed 33 scoped tests. The standalone DEV projection was 49.807 seconds. The pilot gate projected 49.207 seconds and completed in 49.19 seconds at 226,436 KiB peak RSS. Verification reconciled eight CAL rows and 24 HOLD risk rows before checking 216 offline information rows, 48 ALT outcome rows and 252 paired contrasts with prealarms and sign denominators. [Scientific report](../../docs/sections/dec27_ia_c06.md)

| Aggregate | SHA-256 |
|---|---|
| DESIGN | `e67d29420b7ecb2f85184492f3bc039f49a207e3e28147f37631eec9e0bf6325` |
| CAL | `4e729c761728a62a3453fd773822a5537e6b176d434d29723831c1e906cd0f93` |
| HOLD | `08ad8cfd8e4078301624e147e43d8be4cbb4563cdf522c55498700db7f365d9e` |
| INFORMATION | `3bb27fea3f77ee1f090582486c4730217df0000ee86bb6baf109e7b9b777a8fc` |
| OUTCOMES | `70ad014acf98175067d13b11cafc1ed714a131521de4e6617fdcc6ab8af88264` |
| PAIRED | `a841bf5fcecc282057abe41b176dbd0243f95d1147af8605364d7402e28a82a4` |

## Errors and Dead Ends

The worker's broad Glob attempt was denied. Successful reads remained in the immutable snapshot.

## Current State

The [pilot aggregates](../../results/dec27_ia/c06_lagged_pilot/) retain the paired score and truth-diagnostic results and the exact clocks. The lag-16 contrasts leave the detection difference unresolved in this pilot.

## Vigilance Points

Clean-history twins and true covariance are available only in the information diagnostic. All reported intervals are pointwise over bases in one synthetic world.

## Recommendations

Retain the timing and risk of both rolling banks when using the contamination result.
