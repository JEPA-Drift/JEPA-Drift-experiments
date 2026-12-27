# C17 | Private rescue-channel comparison

## Context

C17 used a paired synthetic K20 fixture with fixed shared and private axes. Effective Claude Code `claude-opus-5-6` authored the two-file patch at requested high effort. The patch SHA-256 is `21a45749595af83af4e46290db446409eeab59cbdedc3d3678a587fcc750abe9`.

## Validated Results

The 91 focused tests passed. The DEV gate projected 1.476 s. The pilot ran in 2.81 s wall at 223,520 KiB peak RSS. The shared-only, joint maximum and empirical half-half capital detected 2, 198 and 198 private-target paths out of 256, with 53, 58 and 59 HOLD crossings out of 1,024. The joint cutoff was 2.166 times the shared cutoff. HOLD, OUTCOMES and ALT first hits have SHA-256 `3cf469cc97598ddb03e6393ea87066ac59448183ae7401e16c411d5180200e2c`, `ada972c1dd4562a67f2ef52971d299c058b5bb7a9e0e1bb46686b1d04bbf9354` and `8b4ed1f1bb58cacc88d3f0f5b3c7bbc257259319347639710b842a526e78d5b6`, respectively. [Report](../../docs/sections/dec27_ia_c17.md)

## Errors and Dead Ends

The first isolated review test collection lacked the existing C09 test fixture helper. Restoring that helper from the pinned tree resolved collection and left the Opus patch byte-identical.

## Current State

The exact DEV seal, terminal resource receipt and pilot outputs were reconciled using HOLD before signed ALT. The evidence bundle includes first-hit arrays of synthetic day indices, separate from the null and ALT aggregate tables.

## Vigilance Points

The private-channel benefit depends on the matched synthetic axes and the stipulated fresh conditional null. The empirical and analytic thresholds have separate validity scopes.

## Recommendations

Carry the nested cutoff diagnostics and attained HOLD risks with every shared/private recall comparison.
