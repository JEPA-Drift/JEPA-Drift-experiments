# F28-L12 odd codes under predictable dependence

## Context

The locked W101 protocol contrasts a symmetric martingale-difference law with a bounded alternating variance schedule and a Gaussian AR(1) law. Frozen JEPA8, reconstruction8 and PCA8 use privileged known-center odd extraction. The causal filter uses the B12 scalar lag and gain applied about zero. The design matches the raw Gaussian information budget for level and innovation shifts through the useful window and records information outside the window separately.

## Validated Results

The final Opus correction has exact diff SHA-256 `53c6057264fbe7eeae08d07a62af7f132baf39f57e5b9ef92fae4d3e37797772`. Pyflakes and all 17 focused tests passed. The staged smoke completed without changing the registered toy data or detector. It retained three `CAL_DEGENERATE` filtered martingale entries and evaluated the nine eligible entries. Tests verify the predecessor seals, withheld arm and contrast rows, and retained risks and losses reconstructed from first hits. AST review matched 13 mechanism functions and eight fixed protocol assignments against the original delivery. Design file SHA-256 `ab02fdbc533f8be78502bf111e7386cb01be437c299c1494fd85b0d883d3ec74`.

The production FIT replay reproduced all 12 DEV rows byte for byte and matched all nonprofiling seal fields. It verified the B12 filter lineage, scalar lag 0.602013, 12 NORM transforms, causal and parity diagnostics, and four raw information budgets matched at 7.266112 nats through tick 250. The AR observed-level shift carries an additional 0.125518 nats at its offset. FIT JSON SHA-256 `5c25cd8d71efc480a18f57573f61df38faf10fcd2ec8f0e00cef9b9234510c92` and CSV SHA-256 `2b836a6b1400eefeb7f0d163b685d179493dd69bd6e8a31466d1fc4a4da56d0d`.

The CAL audit regenerated both 512-base inputs, checked the sealed maxima and independently reconstructed all 12 calibration rows under the strict rule. Filtered PCA8 is degenerate on the martingale null with 512 zero maxima. Filtered JEPA8 and reconstruction8 remain eligible at zero cutoffs, with 24 and one strictly positive maxima, respectively. CAL file SHA-256 `114af566f89fa2d22fcb1a35baa30161fcda10bfd41561f5f94a4473f765b882`.

The HOLD audit regenerated both 1,024-base inputs, verified all eligible first-hit arrays and rebuilt the 18 table rows byte for byte. Every eligible arm has zero invalid paths. Unfiltered and filtered odd JEPA8 record 36 and 53 alarms in AR, and 38 and 40 in MDS. The corresponding reconstruction8 counts are 41 and 56, and 43 and 4. PCA8 records 34 and 43 in AR and 29 unfiltered in MDS. Filtered MDS PCA8 and its paired contrast remain unavailable. HOLD JSON SHA-256 `04d864310f9f30925c874a5924a67a88c9aa15d847026d1c6b4e45c4f7d0451c` and CSV SHA-256 `c077938f96d648735413c44b4fcc4e9e86b926498276d8b17006ad890545ba1e`.

The ALT audit regenerated all four inputs, verified every eligible first-hit array and rebuilt 96 rows byte for byte. The grid retains two unavailable arm cells and nine unavailable contrast rows. For the level shift in AR(1), filtered minus unfiltered loss is −10.96, −14.03 and −14.96 ticks for JEPA8, reconstruction8 and PCA8 at their separate attained risks. Under the martingale null, filtered JEPA8 and reconstruction8 have higher losses and the filtered PCA8 comparison is unavailable. ALT JSON SHA-256 `d7f0a6433fb97bdde682dc9979461e7282f8f24fb2a2ab5722305a3299ccf57b` and CSV SHA-256 `d650d5ec114daf3da6bb285c46dde59c4eb69385dbc4ec074d6393adaca99fbd`.

## Errors and Dead Ends

The first delivery stopped on the all-zero filtered martingale toy maxima instead of sealing their status. The correction preserves the scores, calibration rule and observed degeneracy. The inherited Pandas round-trip parser emitted a deprecation warning.

## Current State

Production FIT, CAL, HOLD and ALT are complete. The [report](../../results/dec28_l4_f28_l12/REPORT.md) retains both matched targets and each conditional-law reading.

## Vigilance Points

The fitted AR lag induces negative dependence when applied to martingale differences. Conditional centering of nonlinear AR codes after filtering is unestablished. Production CAL can return zero cutoffs under the already registered strict rule. Inspect ties and eligibility without changing thresholds or nuisance settings.

## Recommendations

Carry both conditional-law readings, attained risks and unavailable comparisons into the evidence freeze.
