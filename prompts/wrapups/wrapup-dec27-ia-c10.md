# C10 finite projected-centre bank

## Context

C10 extends the independent Gaussian FIT correction used by IA-CENTER and I09. Both the initial implementation and its incremental repair came from Claude Code Opus 5.6. Their patch SHA-256 values are `a9f67d4fbcb6ec4eab54fe6edfeb69ab49b155781ad94312df2b90c61cc29c92` and `373c9756d805d21212bd8eb7a53972ea9a34a8359bb27cd5f3b6f715d9a1089a`.

## Validated Results

42 focused tests passed. The one-direction result matches the accepted scalar projected and isotropic ellipsoid corrections. Direct products validate complete signed, directional and start capitals. The tests retain future-row invariance, the int64 start boundary and normal and chi-square survival-tail accuracy at small allocations.

## Errors and Dead Ends

The initial patch was withheld after an unsigned start wrapped to a negative day and read future capital. The original upper-tail calculation also lost precision for small allocations. The repair uses an explicit range check and direct survival quantiles. Git file headers were supplied for the returned incremental unified diff and Git recounted the hunks. The Opus source and test body stayed unchanged.

## Current State

Both worker receipts are acknowledged. The implementation and test files are ready for reuse.

## Vigilance Points

The bank and its allocation and priors must be independent of CENTER_FIT. The known-covariance Gaussian FIT law must hold conditional on any direction training. Monitoring requires conditional central symmetry around the same fixed centre.

## Recommendations

Keep the bank and its failure allocation fixed in any future comparison and retain both coverage and crossing denominators for its final roles.
