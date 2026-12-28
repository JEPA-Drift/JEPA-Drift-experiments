# F28-L14 calibration-realization sensitivity

## Context

The design locks known-center odd JEPA8 and reconstruction8 Page on W121. It keeps their fitted weights, normalization, positive-orientation clock and privileged center. Two independent 512-base CAL panels will each produce a distinct composite operating point. Each arm's scores on common fresh HOLD and ALT paths will be evaluated at both cutoffs.

## Validated Results

The effective Opus 5.6 delivery passed Pyflakes and nine focused tests, including private replay, rank changes, withholding and the predecessor gates. The production design file SHA-256 is `9d8e8f92abee73e73cb5110bb19f07643588da267f9f33a675de11f40d6198f1`. Its prior W121 location useful-loss contrast is reproduced from the pinned F28-L04 table. The registered role-key region was checked against the live queue.

The W121 smoke verified both calibration seals and replayed all 12 HOLD and 24 ALT rows at separate smoke keys. Production CAL_A drew 512 bases per regime with paired prefixes, and the audit regenerated the input digests, checked the four code array digests and reproduced the two composite thresholds. JEPA8 binds on CLEAN at 9.07878240575374 and reconstruction8 binds on PRIVATE_SCALE_X2 at 7.398392216805905. CAL_A file SHA-256 `dba136afc98b12f83a2100bd2b733aca3359c523612e0c2dd1db4790e8f603d0`.

The CAL_B replay matched both raw cohort digests and both composite thresholds on a disjoint panel of 512 bases per regime. JEPA8 binds on CLEAN at 8.43965372287384 and reconstruction8 binds on PRIVATE_SCALE_X2 at 7.529759563847123. CAL_B file SHA-256 `4beaee1656e958a9ca3b36edeb2d55c18f183ce8388374aa6c911f7446d78eb8`. The two-panel replay reproduced all four thresholds.

## Errors and Dead Ends

The focused tests emitted the inherited Pandas round-trip parser warning.

## Current State

Both production calibration seals are verified on the pinned W121 states and normalization. HOLD uses both seals on one shared set of fresh paths.

## Vigilance Points

HOLD and ALT are shared between the two panel cutoffs. The contrast estimates keep their separate attained risk, and the shared outcomes provide no independent between-panel replication. Preserve a reversal or tie under either calibration.

## Recommendations

Verify both panels' HOLD risk rows and the common first-hit cohort before opening ALT.
