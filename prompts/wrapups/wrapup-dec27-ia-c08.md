# C08 online kernel score

## Context

C08 adds the SongWei-GT online kernel CUSUM statistic to the NumPy monitor library. The source pin is `8883604962821fde7b8af1da7de2585ef1c1dcfc`. Claude Code Opus 5.6 delivered the module, tests and original MIT notice under patch SHA-256 `7263339277bd2692a7bc4cf7826b1beadc66665fef3cc6b323093a806bcb594e`.

## Validated Results

The unchanged patch applied with strict whitespace checks. The MIT notice matched the upstream bytes. 145 focused tests passed, including analytic binary and independent direct-form fixtures, FIT reference boundaries, variance refusal and future-row invariance.

## Errors and Dead Ends

The author moment estimator can produce nonpositive variance on finite FIT panels. The port refuses those panels and the tests retain a negative example.

## Current State

The Opus receipt is reconciled and acknowledged. The implementation supplies the time-aligned scan and fixed-size output and carries the FIT bandwidth provenance.

## Vigilance Points

The median bandwidth uses all FIT pairs. Workload sizing must account for its quadratic storage. The deliverable contains no empirical calibration or comparative power estimate.

## Recommendations

When the score enters a comparison, lock the FIT size, block sizes and bandwidth policy in DEV before calibrating trajectories on independent null paths.
