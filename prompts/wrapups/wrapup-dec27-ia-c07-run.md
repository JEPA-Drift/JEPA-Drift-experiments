# C07 finite-prior pilot

## Context

The final-bridge pilot paired dictionary size, onset access and whitening at equal exact raw information on synthetic K20 data. Claude Code Opus 5.6 delivered the runner and tests in patch SHA-256 `05df2e86eb6d3c2e96dae1b753fbd9e12dbd2c394d3e2894bd71db5a1f44119a`.

## Validated Results

76 focused tests passed. The independent DEV profile projected 8.681 seconds for the pilot roles. The in-run projection was 8.721 seconds against a 180-second ceiling. The pilot completed in 9.86 seconds with 227,888 KiB peak RSS. DESIGN, PROFILE, GATE, GEOMETRY, CUTOFFS and HOLD were checked first. Review then reconciled 512 signed selections, 96 outcome rows, 64 estimates and 96 paired contrasts. At nominal 5%, the online D64 versus D16 held-out comparison had 164 versus 101 useful detections out of 256 and 52 versus 77 HOLD crossings out of 1,024. The dataset hashes are in `results/dec27_ia/c07_finite_prior_pilot/SHA256SUMS`. The source manifest SHA-256 is `0cf9d7bb078a060725630085d382f8e9124d7d8ad27f2e9297cbc3be34561d55`.

## Errors and Dead Ends

The held-out D64 online whitening contrast has a useful-recall interval spanning zero. The ALT and HOLD prealarm counts are retained in the aggregates.

## Current State

The terminal success receipt for `07ca1ed5-a4b2-42f3-a3a7-1a68eb1eb403` is reconciled and acknowledged. The implementation and tests match the verified Opus patch.

## Vigilance Points

The fixed-start comparison receives the true onset. The online alternative uses empirical cutoffs. The paired intervals condition on the realized calibration and geometry.

## Recommendations

Use the calibrated arms as the finite-prior anchors for C13. The existing result resolves the K20 pilot contrasts.
