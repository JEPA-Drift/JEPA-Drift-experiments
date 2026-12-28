# F28-L14 calibration-realization sensitivity

## Context

The design locks known-center odd JEPA8 and reconstruction8 Page on W121. It keeps their fitted weights, normalization, positive-orientation clock and privileged center. Two independent 512-base CAL panels will each produce a distinct composite operating point. Each arm's scores on common fresh HOLD and ALT paths will be evaluated at both cutoffs.

## Validated Results

The effective Opus 5.6 delivery passed Pyflakes and nine focused tests, including private replay, rank changes, withholding and the predecessor gates. The production design file SHA-256 is `9d8e8f92abee73e73cb5110bb19f07643588da267f9f33a675de11f40d6198f1`. Its prior W121 location useful-loss contrast is reproduced from the pinned F28-L04 table. The registered role-key region was checked against the live queue.

The W121 smoke verified both calibration seals and replayed all 12 HOLD and 24 ALT rows at separate smoke keys. Production CAL_A drew 512 bases per regime with paired prefixes, and the audit regenerated the input digests, checked the four code array digests and reproduced the two composite thresholds. JEPA8 binds on CLEAN at 9.07878240575374 and reconstruction8 binds on PRIVATE_SCALE_X2 at 7.398392216805905. CAL_A file SHA-256 `dba136afc98b12f83a2100bd2b733aca3359c523612e0c2dd1db4790e8f603d0`.

The CAL_B replay matched both raw cohort digests and both composite thresholds on a disjoint panel of 512 bases per regime. JEPA8 binds on CLEAN at 8.43965372287384 and reconstruction8 binds on PRIVATE_SCALE_X2 at 7.529759563847123. CAL_B file SHA-256 `4beaee1656e958a9ca3b36edeb2d55c18f183ce8388374aa6c911f7446d78eb8`. The two-panel replay reproduced all four thresholds.

The HOLD audit regenerated both inputs, replayed the first hits at all four thresholds and rebuilt the 12 table rows. Each condition used 1,024 shared bases with zero invalid paths. JEPA8 and reconstruction8 alarm counts are 40 and 21 in CLEAN and 37 and 46 in X2 for panel A. They are 60 and 21 in CLEAN and 46 and 43 in X2 for panel B. HOLD JSON SHA-256 `aa0bff131bdc60d64f16b5f79f3642dee04c3eec3c207cfaf81568c16128621b` and CSV SHA-256 `43d2c2f59e58954d6c18d2a491befa901f180a80172d40c3d7a34829036e8671`.

The full replay rebuilt both CAL seals, every HOLD and ALT first hit, all 24 ALT rows and the 10 ranking rows. Under X2, the primary JEPA8 minus reconstruction8 useful-loss contrast is +10.70 ticks [4.01, 17.40] with panel A and +5.34 [−1.81, 12.50] with B. X2 HOLD risk and both CLEAN loss point estimates change ordering between panels. ALT JSON SHA-256 `d11e220b9c97c291092565be3094e968dcfe44356016bac1ff2b7d46dcb8cf17`, ALT CSV SHA-256 `1161b978f8e08241e743054dfadbfbbb20cf1be1d0ec66f92e08a1492afcc6a5` and ranking CSV SHA-256 `add5554ecea93a027180cc2987b4f21e6e62d47cdf9438831cf87f1c448911cd`.

## Errors and Dead Ends

The focused tests emitted the inherited Pandas round-trip parser warning.

## Current State

F28-L14 completed both registered panels with the common fresh HOLD and ALT cohorts on the pinned W121 states and normalization.

## Vigilance Points

HOLD and ALT are shared between the two panel cutoffs. The contrast estimates keep their separate attained risk, and the shared outcomes provide no independent between-panel replication. Preserve a reversal or tie under either calibration.

## Recommendations

Carry both panels and their attained risks into the manuscript. The two-panel sensitivity analysis is complete.
