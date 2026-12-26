# C01 | Correct the historical IA-SCHUR timing

## Context

The final bridge mandate distinguishes START from the prospective simultaneous-step C05 comparison.

## Validated Results

The frozen design sets nuisance dates 1, 96 and 158 for START, BEFORE and AFTER, and sets the mean onset to day 126. The corrected scope retains the historical START contrast of +25.00 recall points and 4.33 fewer capped days for the fixed joint bank at nominal 5%. Its HOLD comparison is 220 versus 221 events out of 4,096.

## Errors and Dead Ends

I24 prose and the interactive summary described START as a covariance step at onset.

## Current State

The synthesis is corrected and the change is recorded in the [erratum](../../docs/sections/dec27_ia_schur_erratum.md). The design and all existing numerical artifacts retain their bytes. This is a prose correction.

## Vigilance Points

The CLEAN day-126 field has factor one and empty support. A nontrivial simultaneous step has its own schedule and forthcoming result.

## Recommendations

Use the explicit `SYNCHRONOUS126` label for the prospective simultaneous-step comparison.
