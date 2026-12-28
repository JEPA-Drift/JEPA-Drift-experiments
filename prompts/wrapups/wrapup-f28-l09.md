# F28-L09 kernel reference on frozen views

## Context

The bounded W101 comparison uses the same mapped observations per arm for diagonal Page and C08. Frozen JEPA8, reconstruction8 and PCA8 are evaluated in raw and known-zero odd form. The primary targets are location and shared covariance. The known reflection center is privileged.

## Validated Results

The effective Opus 5.6 delivery passed Pyflakes and 42 focused tests in 14.91 seconds, including the peer C08 fixture. The standalone toy profile produced 12 FIT and 141 DEV rows. DEV CSV SHA-256 `c50ba4afebf836e4c896af43af7230a72c4518d058e73ff2f875a5512b16104c`. The registered design SHA-256 is `e6a909ab31b7aa35adcce11cbfdaed440d0c66a31e7a896113fa89f1b752f568`. Both C08 files are byte-identical to their published sources. The F28-I01 READY file and its eight aggregate output digests match the accepted peer publication.

Production FIT completed in 4.47 seconds. The audit verified the design and both FIT role keys, all 12 table rows and all six C08 state digests. Every C08 arm qualified on its first attempt with 48 reference rows and 15 warm-up rows. FIT file SHA-256 `bbd1b3f435f7dcb1e9bb78b8fa6789890e1b49c8a804d7bcf724f0ea2d6d3e73`.

## Errors and Dead Ends

Production DEV remains pending.

## Current State

The design binds fresh W101 role keys, FIT-only bandwidth and reference provenance, separate endpoints and the 126–189 target episode. The staged code opens only FIT and DEV.

## Vigilance Points

Keep the fixed same-row fallback after nonpositive variance, any refused arms, and the actual reference budgets. Report the two detectors' attained risk and scoring clocks with their paired contrasts. Choose one production batch size from timing and storage.

## Recommendations

Repeat the production FIT seal in DEV and profile all candidate batch sizes before admitting any final cohort.
