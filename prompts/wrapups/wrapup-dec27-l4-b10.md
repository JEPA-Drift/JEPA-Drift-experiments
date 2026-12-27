# B10 new-world replication wrap-up

## Context

Before any new-world fit or outcome, the two reserved worlds and primary comparisons were locked in `results/dec27_l4_b10/DESIGN.md`. B10-K reuses the fixed epoch-40 production recipe, one initialization per world, and the same three learned TOKEN_PCA8 views and direct PCA8 control.

## Validated Results

The effective Opus 5.6 delivery has SHA-256 `f35a9734c3d11b29ddada4b4c0071bd357147564fa761f34997234dd21d9e65e`. Pyflakes and 63 focused B10-K, L24 and L13 tests passed in 176.98 seconds. Thirty-two warnings concern the Pandas round-trip option. Tests cover frozen save/reload identity, separate DEV rows, current-row causality and refusal of mismatched states or manifests.

W111 completed in 91.96 seconds. Four width-eight views completed fit and passed the current-row DEV probes after frozen reload. The three learned arms each used 40 epochs and 1,280 updates with 8,192 PRETRAIN and 2,048 PRE_DEV rows. Independent checks matched all three private checkpoint digests, the manifest and both public tables. W111 SHA-256 values are `b324c128dc7b242f5947276c7803dc2566099b46bc7e4dd19d859d349a35b90f` for the stage, `75297df083053fd233d6272b71e0411c123b6e25af866e33553699673dbed7d4` for fit and `8c7db4f26b20fa421b72e05410b70d0bb5b9de170b76229524b15d8890c1b7a4` for DEV.

W112 completed in 91.86 seconds with the same four qualified views and fixed training budget. The recipe digest matches W111. PRETRAIN, PRE_DEV and each learned state have distinct digests. The stage SHA-256 is `653da927e1ef0d8e794f44708ab1160cdf192bb0c8f0a7be0c26ed385553c6be`. The two table hashes and three private checkpoint hashes passed independent verification.

The effective Opus 5.6 B10-R1 patch has SHA-256 `d399e814cee847176887b4bfc437aae2ed823ee2bcb01d0a9f467b78f3d82f72`. Pyflakes and 76 focused B10-R1, B10-K and B03 tests passed. Sixty-eight warnings concern the Pandas round-trip option. Tests cover closed final roles, foreign worlds and publications, paired rank calculations and real reduced-fit cache loading.

W111 and W112 each used 32 NORM bases and 512 CAL bases paired across CLEAN and PRIVATE_SCALE_X2. The 24 cutoffs per world passed the strict-rank and fit lineage audit. The nominal level is 0.05, with rank 25 in each regime. The internal seal digests are `36dc36cefb99df567fe54ddbed1cc5516bc96d0343597ae557ed9ca817e61ec0` for W111 and `dde073690de3acdf3280d8ac2f438171d95c9a7781271edd7551d4f175f1722e` for W112. The corresponding file SHA-256 values are `e31a8657239bf3c7f6616b14193089696cf183504a369f4286f64a4e934c3451` and `d25eea721bff70f504415506f2054abc5ff1f793a4b4e3f862ba0876511ff57a`.

The effective Opus 5.6 B10-R2 patch SHA-256 is `53770ed1af95c44c7eb9ab0e3c2a793fe788320a74016533bfe5059b3961d9cb`. Pyflakes and 79 focused R2, R1 and B07 tests passed with 306 Pandas round-trip warnings. The suite checks the exact published HOLD gate, wrong worlds and roles, both signed paths per base, and all four attained risks in each interaction.

The W990001 trial produced 32 HOLD and 68 ALT rows through the exact HOLD digest gate. Each production HOLD table has 32 rows. An independent tally matched the base-any counts and both signs across 65,536 private first hits per world. W111 and W112 HOLD file SHA-256 values are `1ba9311f7649aad836891f4da066a7276154d0da313947dbe8ba7d57e3f49902` and `7196a875ebe3300824391d2868ef4b9dda25ced3baf2376027cef6af862dcc03`. At the composite PRIVATE_SCALE_X2 diagonal Page cutoff, W111 JEPA and PCA had 45 and 58 alarms per 1,024 HOLD bases. W112 JEPA and PCA had 53 and 56.

The 68 ALT rows per world were checked against 8,192 local signed first hits. All capped losses, useful recall, prealarm rates, paired differences, pointwise intervals and four-arm HOLD risk links matched. The W111 and W112 ALT file SHA-256 values are `8b49643e1984a4cb9fc8baf3ee7ce0b0b0a33dd551d14c893b77945a325a4535` and `a0c9bfabdcb81f3f8318066b8a5fc8f643e1dff398016c089c023c6a9a4b1b43`. The two PCA capped-loss interactions were +59.90 and +63.89 ticks. The corresponding reconstruction interactions were +1.05 and −18.04 ticks.

## Errors and Dead Ends

Both worlds completed the fit and DEV stages with exit status 0. The delivered R1 test hunk header claimed 337 lines for 326 additions. Git applied the original content with hunk recounting.

The first W990001 R2 command requested CPU for a CUDA fit and stopped at device verification. The retry produced the complete HOLD table. The first ALT invocation passed short cohort labels and stopped before caching. The corrected command reused the qualified HOLD table and completed the reduced ALT trial.

## Current State

Both production worlds completed the locked comparison. The exact CAL seals and HOLD tables precede the corresponding ALT outcomes. The report retains the two complete result grids separately and records the four distinct attained risks for each primary interaction.

## Vigilance Points

Preserve independent world-specific checkpoints, training recipes, common matched rows, fresh detector roles and both fixed detectors. Keep all private data and state tensors local.

## Recommendations

Qualify the fixed fits and DEV costs before any CAL stage, then seal CAL and publish attained risks in order.
