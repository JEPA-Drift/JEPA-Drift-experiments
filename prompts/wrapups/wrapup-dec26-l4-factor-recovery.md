# L4 L16 wrap-up

## Context

L16 compares linear and restricted nonlinear probes of generator shared factors and private innovations on six frozen views in linear world 101/init 0.

## Validated Results

All 31 focused L16/L15 tests passed, including a bounded CPU CLI smoke. The [CUDA aggregate](../../results/dec26_l4_factor_recovery/W101_LINEAR.csv) has 264 PROBE, 22 CONTROL and 12 paired CONTRAST rows, all complete. SHA-256 is `3ad0cf7df0ef40bed214d58243c8db5bfc35d80fdf1990ae44a99c88a1fde8da`. An independent audit reproduced both split and target digests, frozen lineage, Gaussian posterior risks, both multioutput fits, row-level family means and paired SEMs. JEPA shared recovery was 0.900218 with linear features and 0.918479 with squares. Private recovery stayed close to zero. See the [report](../../results/dec26_l4_factor_recovery/REPORT.md) for all six views.

## Errors and Dead Ends

The scoped CPU and CUDA runs completed. Pandas emitted two round-trip parser deprecation warnings during the focused test suite.

## Current State

The exact two-file Opus source and aggregate are ready for publication on the exploratory branch. The analysis reused the four private retained checkpoints.

## Vigilance Points

The measures condition on one world and fixed diagnostic fits. Width-8 views and RAW64 have different capacity. Per-family SEM aggregates across target coordinates within each independent row.

## Recommendations

Keep the shared and private target families separate when interpreting recovery. The scale-nuisance transport comparison is separately scoped as L17.
