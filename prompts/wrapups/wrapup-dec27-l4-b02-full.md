# B02 FULL whitening follow-up wrap-up

## Context

The bounded comparison uses JEPA8 and PCA8 with the fixed diagonal Page kernel. It changes only the NORM geometry and recalibrates both geometries at the same nominal level under both regime policies. The shared parity caches are read in place.

## Validated Results

The effective Opus 5.6 delivery and CLI completion have patch SHA-256 `2f90f9e186c2ea91661caba64a558b56704d0ded60f5a79172860a2ebe4fa404` and `77b5d548ddb056b09b74e9cb585e277f632c57f1aa7b3ff194b2067a299aed20`. Pyflakes and 87 focused tests passed. Ninety-one warnings concern the Pandas round-trip option.

Separate smoke and primary CAL seals completed in 12.39 seconds with 754,604 KiB peak host RSS. An independent pass reproduced all 12 primary cutoffs and both FULL identity checks. The primary body SHA-256 is `e17b398954f07156672795ab9fb9a916b14d6afb4c9669465d5b008bfbd5647b`.

HOLD completed in 15.96 seconds with 1,013,544 KiB peak host RSS. All 16 arm risks and 16 paired contrasts reproduced by independent scoring and the corresponding historical-geometry parity controls matched exactly. HOLD aggregate SHA-256 `d09fa098beeffa3630029ef0caa890adb1df07fa90e0acf12be6001af40297a9`.

ALT completed in 4.52 seconds with 579,084 KiB peak host RSS. All 16 arm outcomes, 24 paired contrasts and both attained risks reproduced. ALT SHA-256 `a04bf088af2505454bc7741580f5c68dbdfe4d4ee42e4b26ee9349ebf3f4ff84`. Nuisance full-minus-diagonal loss at the composite policy was +0.012 for JEPA and −0.359 for PCA.

## Errors and Dead Ends

The first delivery ended inside the CLI and its last test fixture. The second delivery restored all verified stage paths and the tampering checks. A fractional risk edit in the synthetic fixture uses an explicit float dtype.

## Current State

CAL, HOLD and ALT are complete. The exact prior B02 and parity HOLD publications gated the fresh ALT comparison.

## Vigilance Points

The numerical guard is B02's existing eigenvalue floor and fixed shrinkage. Historical diagonal results remain traceable and should match the corresponding parity base-any cells exactly.

## Recommendations

Read each loss contrast beside both attained risks. Preserve negative results and zero contrasts in the aggregate.
