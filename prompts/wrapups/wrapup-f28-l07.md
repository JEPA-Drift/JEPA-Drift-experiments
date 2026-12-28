# F28-L07 conditional direction banks

## Context

The bounded W101 pilot compares frozen JEPA8, reconstruction8, PCA8 and a fixed RAW projection using equal 9- or 17-direction banks. One independent prechange probability head is shared across fitted-p0 arms. True p0 and true h are labeled separately. The Page and finite start-mixture endpoints use the published IA C03 module.

## Validated Results

The effective Opus 5.6 delivery passed Pyflakes and 86 focused and upstream C03 tests in 5.96 seconds. Its standalone synthetic smoke produced 55 DEV rows, CSV SHA-256 `80aa3d55de2549d263ea06e424f037333b3e27677f5912825aefd8a0007cf2c3`. The design content SHA-256 is `a44998ec4d45521652eaab85a89012b07483c687b907379a0873e3bdb4687e28`. The C03 file is byte-identical to `78122b3bc195c9cbeea57d2ce7b7426ff0d258ef`, SHA-256 `bce2489721b8d53fb77c7233b86666c35b0e1ea1894edf4fe67276b273bd264a`.

Production FIT completed in 4.32 seconds. The audit verified the pinned W101 representation lineage, the B04 conditional direction digest, the two prechange roles with 8,192 training and 2,048 development labels, the four basis digests and the private seal. FIT file SHA-256 `38cbccf2b017c489e6ccd771f6abff764b99dd0d13c0294d9eb472e5f0c4a6cb`.

The production DEV replay took 11.12 seconds and reproduced all 55 rows byte for byte, including 37 witnesses covering the X-only and pre-onset twin checks. DEV CSV SHA-256 `2bb36b3f3596063ec7fa82a23aa80d015c7d2bf2bea715be4c2cac1101b0cfb8`. The two receipts matched apart from the runtime profile. DEV cutoffs were discarded.

The staged outcome delivery from effective Opus 5.6 passed Pyflakes and 31 focused tests in 14.68 seconds. The standalone synthetic smoke verified all 37 cells at each CAL/HOLD/ALT stage, plus 124 HOLD and 298 ALT rows. HOLD CSV SHA-256 `31e29314e744ce3b57cafbbfb69d01a523a4a8a6dc8ed9797efec3e92d93b0b8` and ALT CSV SHA-256 `9872f6aa0e0cfd9c3cdf5b9cbdc8ccd8c83ddfe3318d4e3bd4d55fd8d0fbdb1d`. A separate production preflight bound the published records and the private head and bases to the registered CAL start and denominator.

Production CAL completed in 34.46 seconds and verified all 37 strict path-maximum cutoffs at 512 bases, including the independent four-base scoring replay. CAL file SHA-256 `70ffcc5bade2cf5a56e59f213f73542a764929e7432efc53931d7bf9aceaef5a`.

Production HOLD completed in 57.96 seconds. Verification reconstructed 124 aggregate rows from sealed first hits and rescored the first four bases across all 37 cells. The primary Page arms attained 74, 27, 80 and 53 alarms among 1,024 valid bases for JEPA, reconstruction, PCA and RAW projection. HOLD file SHA-256 `88341c0fe85243ccb2aea22db7c25d312c43ec09121b62eecec2b7e75b560b5d`.

Production ALT completed in 22.51 seconds, with all twin checks valid across 128 bases. Verification reconstructed 298 rows and independently rescored the first four paths. Unknown-direction arms record 1 to 7 useful hits and true-direction controls record 48 to 59. ALT file SHA-256 `c48443a4cf46ded585a23bc6c20227556c2ca7a12b8e7b727c1bc62023487a1c`.

## Errors and Dead Ends

The smoke test emitted one Pandas warning for the inherited round-trip parser option.

## Current State

The registered FIT and DEV source retains its exact digests. CAL, HOLD and ALT are complete and independently verified. Synthetic witness thresholds were discarded.

## Vigilance Points

Record basis and label access, the fixed tilt grid, the joint search and each scoring clock. Keep generator-assisted null-drift and direction-span diagnostics separate from the operational arms. Interpret the fitted-p0 scores with empirical calibration.

## Recommendations

Preserve the direction-access gap and all three primary paired contrasts at their attained risks. Close the tested finite-bank route under the registered stop rule.
