# F28-L09 kernel reference on frozen views

## Context

The bounded W101 comparison uses the same mapped observations per arm for diagonal Page and C08. Frozen JEPA8, reconstruction8 and PCA8 are evaluated in raw and known-zero odd form. The primary targets are location and shared covariance. The known reflection center is privileged.

## Validated Results

The effective Opus 5.6 delivery passed Pyflakes and 42 focused tests in 14.91 seconds, including the peer C08 fixture. The standalone toy profile produced 12 FIT and 141 DEV rows. DEV CSV SHA-256 `c50ba4afebf836e4c896af43af7230a72c4518d058e73ff2f875a5512b16104c`. The registered design SHA-256 is `e6a909ab31b7aa35adcce11cbfdaed440d0c66a31e7a896113fa89f1b752f568`. Both C08 files are byte-identical to their published sources. The F28-I01 READY file and its eight aggregate output digests match the accepted peer publication.

Production FIT completed in 4.47 seconds. The audit verified the design and both FIT role keys, all 12 table rows and all six C08 state digests. Every C08 arm qualified on its first attempt with 48 reference rows and 15 warm-up rows. FIT file SHA-256 `bbd1b3f435f7dcb1e9bb78b8fa6789890e1b49c8a804d7bcf724f0ea2d6d3e73`.

Production DEV completed in 71.48 seconds and verified the repeated FIT and 279 profiling and witness rows. The three candidate batch sizes had zero DEV score gaps. A 16-base batch is fixed before CAL from the lowest projected total of 883.87 seconds with 22.56 MB peak traced allocation. DEV CSV SHA-256 `9aa51227fc9938cf7437efdf38adb697add65ae2c906fecb4a9a2869ef9f8586`.

The staged outcome delivery from the targeted Opus retry passed Pyflakes and 24 focused tests in 67.78 seconds. The standalone synthetic CAL/HOLD/ALT smoke verified all 24 readings and the independent two-base scoring replay at each stage. The production preflight matched the published design, FIT and DEV records and the fixed 16-base batch before authorizing the 512-base CAL role.

Production CAL completed in 275.89 seconds and verified all 24 composite cutoffs from 512 bases per condition, the full cohort digests and the independent two-base scoring replay. X2 binds all 24 readings. CAL file SHA-256 `870d625aab493f2099d1aeaeb6088066096415153b2e6feaa1d51278606e9be5`.

Production HOLD completed in 554.52 seconds. Verification reconstructed 108 aggregate rows and independently rescored two bases per cell. All 48 risk rows have 1,024 valid bases. HOLD file SHA-256 `6304d3493df7f9c9064ad4c2a48e5273c025489a9160d6e03012b806f2462cc9`.

Production ALT completed in 150.54 seconds. Verification reconstructed all 576 rows, matched cohort digests and rescored two bases per cell. For JEPA under X2, the location loss interaction is +79.99 ticks with a pointwise paired 95% interval of 69.50 to 90.47. ALT file SHA-256 `1f8f6da68c8d84c20cfaf78eb9c53001eb80067b7534635c81144ae6acbdcfa9`.

## Errors and Dead Ends

No C08 FIT arm was refused on the production FIT, and every DEV score cell was complete.

The first outcome-source attempt ended at the provider's five-hour limit. The byte-identical targeted retry delivered under effective Opus 5.6. The focused tests reported the inherited Pandas round-trip parser warning.

## Current State

The design binds fresh W101 role keys, FIT-only bandwidth and reference provenance, separate endpoints and the 126–189 target episode. FIT, DEV, CAL, HOLD and ALT are complete and independently verified.

## Vigilance Points

Keep the fixed same-row fallback after nonpositive variance, any refused arms, and the actual reference budgets. Report the two detectors' attained risk and scoring clocks with their paired contrasts. Choose one production batch size from timing and storage.

## Recommendations

Carry both the favorable raw C08 results and the adverse odd-repair results with their attained risks and reference costs. Keep raw and odd readings separated by detector, target and calibration endpoint.
