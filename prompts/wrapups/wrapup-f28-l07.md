# F28-L07 conditional direction banks

## Context

The bounded W101 pilot compares frozen JEPA8, reconstruction8, PCA8 and a fixed RAW projection using equal 9- or 17-direction banks. One independent prechange probability head is shared across fitted-p0 arms. True p0 and true h are labeled separately. The Page and finite start-mixture endpoints use the published IA C03 module.

## Validated Results

The effective Opus 5.6 delivery passed Pyflakes and 86 focused and upstream C03 tests in 5.96 seconds. Its standalone synthetic smoke produced 55 DEV rows, CSV SHA-256 `80aa3d55de2549d263ea06e424f037333b3e27677f5912825aefd8a0007cf2c3`. The design content SHA-256 is `a44998ec4d45521652eaab85a89012b07483c687b907379a0873e3bdb4687e28`. The C03 file is byte-identical to `78122b3bc195c9cbeea57d2ce7b7426ff0d258ef`, SHA-256 `bce2489721b8d53fb77c7233b86666c35b0e1ea1894edf4fe67276b273bd264a`.

Production FIT completed in 4.32 seconds. The audit verified the pinned W101 representation lineage, the B04 conditional direction digest, the two prechange roles with 8,192 training and 2,048 development labels, the four basis digests and the private seal. FIT file SHA-256 `38cbccf2b017c489e6ccd771f6abff764b99dd0d13c0294d9eb472e5f0c4a6cb`.

The production DEV replay took 11.12 seconds and reproduced all 55 rows byte for byte, including 37 witnesses covering the X-only and pre-onset twin checks. DEV CSV SHA-256 `2bb36b3f3596063ec7fa82a23aa80d015c7d2bf2bea715be4c2cac1101b0cfb8`. The two receipts matched apart from the runtime profile. DEV cutoffs were discarded.

## Errors and Dead Ends

The smoke test emitted one Pandas warning for the inherited round-trip parser option.

## Current State

The registered source exposes FIT and DEV with predeclared role keys, basis and tilt budgets. The CAL, HOLD and ALT roles are reserved for later staged execution. Synthetic smoke cutoffs serve as path witnesses.

## Vigilance Points

Record basis and label access, the fixed tilt grid, the joint search and each scoring clock. Keep generator-assisted null-drift and direction-span diagnostics separate from the operational arms. Interpret the fitted-p0 scores with empirical calibration.

## Recommendations

Use the approved FIT and DEV records for the staged outcome delivery. Retain the negative controls and preserve all registered cells.
