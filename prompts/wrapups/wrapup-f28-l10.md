# F28-L10 calibration in channel tail units

## Context

The W101 comparison preserves the historical B11 score families and four frozen views. Each raw/odd comparison shares its raw covariance channel. The three rules compare the four-DEV mean scaling, the F28-I04 empirical tail transform with joint calibration, and separate member thresholds at half alpha. The target-aware members remain privileged controls.

## Validated Results

The effective Opus 5.6 delivery passed Pyflakes and 34 focused tests in 9.17 seconds. The standalone synthetic smoke produced 24 FIT and 271 DEV rows. DEV CSV SHA-256 `84f673ea1bc31e351aa89cf6e19b03f059a252bb741b33c426d143d8557c4108`. The design content SHA-256 is `ca158d9ee64655c6723e105587f4c41287cfa4ebc73caa82a44e9e586e37cb36`. The epoch-tail kernel is byte-identical to the accepted F28-I04 source at `2a796c2786acf6fbbc6f91bb8d6a3d2c93d66b0f`. All four historical B11 scales and raw transforms were reproduced from the pinned production caches.

Production FIT completed in 53.34 seconds. The audit reconstructed all four private map digests, checked 24 aggregate rows and verified 512 separate SCORE_FIT bases in each of CLEAN and X2. FIT file SHA-256 `7325abd9370d99a9964f4495bc8898a32b0fa90aaef4a0b4c08047db664b501f`.

Production DEV completed in 6.75 seconds in the runner. The audit verified all 24 check rows, six cell identities, 31 total rows, FIT lineage and CSV and JSON digests. DEV file SHA-256 `21781f8e69719d5587ceb5fcfd1be17178e0d6b2eadb3e0c250691884ce76c9e`. DEV CSV SHA-256 `5ca5dff2118ac831e683e4f80cfce3c383dd94166a00749ba8789c59e6a9d651`.

The bounded Opus 5.6 recovery delivered the staged CAL, HOLD, ALT and replay module and its tests. The exact diff SHA-256 is `88cc88a9cbd88d619fb05506c06c8ef1304f8374eb7812a4a782f40c2de7299e`. Pyflakes and all 18 focused tests passed with the published fixtures, including an end-to-end toy run, independent replay, invalid-path checks, strict rank ties and predecessor guards. A production binding check verified the exact design, the approved FIT and DEV records and the private maps. It verified the 512-base CAL key and denied opening HOLD and ALT before approval of their prerequisites.

Production CAL completed in 57.04 seconds. The independent audit regenerated both 512-base cohorts and reconstructed all 36 arm-by-view entries and 60 member records from retained maxima. It also replayed the two stored score bases per cell, preserving rank ties and saturation. CAL file SHA-256 `1628ec4749146d13d0024de85b47b1e6e79a6861ddff6360fdb9e8a22a969db8`.

Production HOLD completed in 106.86 seconds. The replay matched the regenerated cohorts, the saved score witnesses and the 224 reconstructed table rows. All 72 risk entries are complete with zero invalid paths. HOLD JSON SHA-256 `6615c2f98354e9086cbfbfeec274009e3240c0924c47d120d63c1ae22240bf39` and CSV SHA-256 `5a87cbc7ae422b22de63ef607eb36b4ef23da9c18c3d9babf812856a4e179917`.

Production ALT completed in 34.34 seconds. Full replay verified 120 target rows, 624 paired contrasts, 48 worst-target rows and 56 worst-target contrasts. Under X2, tail units reduce JEPA8's worst-target loss by 9.56 raw ticks and 7.80 odd ticks against four-DEV mean scaling. The odd location loss rises by 3.25 ticks. Both attained risks and the nearby member-union losses are preserved. ALT JSON SHA-256 `6c7cd19a937bfd78d07e8696d0e12143a76c93ce4e9a29d4971d9fe86452d0e5` and CSV SHA-256 `3734ae57d82c006c43026c991e9f98a0e2dace7a2e0be4037b5303aba88bb7fb`.

## Errors and Dead Ends

No cutoff was computed on production DEV.
The first outcome-source attempt reached its worker limit without a complete diff. The qualified recovery completed under effective Opus 5.6. The review rerun used the published FIT, DEV and peer READY fixtures after the initial isolated checkout omitted them.

## Current State

The registered SCORE_FIT, DEV, CAL, HOLD and ALT stages are complete. All six banks and the privileged single-target controls remain available for both regimes and four frozen views.

## Vigilance Points

The historical scale and the tail map have different FIT budgets and null coverage. Preserve those distinctions, ties, saturation and the label distinguishing the prospective odd-channel scale from the historical raw scale.

## Recommendations

Carry both the improved covariance losses and the adverse odd location contrast into the evidence freeze. Preserve the union's separate risks and the fitting budgets.
