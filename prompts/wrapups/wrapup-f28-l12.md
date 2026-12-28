# F28-L12 odd codes under predictable dependence

## Context

The locked W101 protocol contrasts a symmetric martingale-difference law with a bounded alternating variance schedule and a Gaussian AR(1) law. Frozen JEPA8, reconstruction8 and PCA8 use privileged known-center odd extraction. The causal filter uses the B12 scalar lag and gain applied about zero. The design matches the raw Gaussian information budget for level and innovation shifts through the useful window and records information outside the window separately.

## Validated Results

The final Opus correction has exact diff SHA-256 `53c6057264fbe7eeae08d07a62af7f132baf39f57e5b9ef92fae4d3e37797772`. Pyflakes and all 17 focused tests passed. The staged smoke completed without changing the registered toy data or detector. It retained three `CAL_DEGENERATE` filtered martingale entries and evaluated the nine eligible entries. Tests verify the predecessor seals, withheld arm and contrast rows, and retained risks and losses reconstructed from first hits. AST review matched 13 mechanism functions and eight fixed protocol assignments against the original delivery. Design file SHA-256 `ab02fdbc533f8be78502bf111e7386cb01be437c299c1494fd85b0d883d3ec74`.

The production FIT replay reproduced all 12 DEV rows byte for byte and matched all nonprofiling seal fields. It verified the B12 filter lineage, scalar lag 0.602013, 12 NORM transforms, causal and parity diagnostics, and four raw information budgets matched at 7.266112 nats through tick 250. The AR observed-level shift carries an additional 0.125518 nats at its offset. FIT JSON SHA-256 `5c25cd8d71efc480a18f57573f61df38faf10fcd2ec8f0e00cef9b9234510c92` and CSV SHA-256 `2b836a6b1400eefeb7f0d163b685d179493dd69bd6e8a31466d1fc4a4da56d0d`.

The CAL audit regenerated both 512-base inputs, checked the sealed maxima and independently reconstructed all 12 calibration rows under the strict rule. Filtered PCA8 is degenerate on the martingale null with 512 zero maxima. Filtered JEPA8 and reconstruction8 remain eligible at zero cutoffs, with 24 and one strictly positive maxima, respectively. CAL file SHA-256 `114af566f89fa2d22fcb1a35baa30161fcda10bfd41561f5f94a4473f765b882`.

## Errors and Dead Ends

The first delivery stopped on the all-zero filtered martingale toy maxima instead of sealing their status. The correction preserves the scores, calibration rule and observed degeneracy. The inherited Pandas round-trip parser emitted a deprecation warning.

## Current State

Production FIT and CAL are verified. The HOLD design retains the unavailable filtered PCA8 martingale row and evaluates the other 11 arms.

## Vigilance Points

The fitted AR lag induces negative dependence when applied to martingale differences. Conditional centering of nonlinear AR codes after filtering is unestablished. Production CAL can return zero cutoffs under the already registered strict rule. Inspect ties and eligibility without changing thresholds or nuisance settings.

## Recommendations

Report all attained HOLD risks and preserve unavailable contrasts before opening ALT.
