# L4 L14 wrap-up

## Context

L14 compares a predetermined epoch-40 rule and a normalized PRE_DEV rule on one JEPA trajectory per world in two new linear worlds. Selection and assessment use distinct 2,048-row PRE_DEV replicates.

## Validated Results

All 51 focused tests passed. Each CUDA aggregate has 40 complete EPOCH rows and four complete RULE rows. SHA-256 for [world 104](../../results/dec26_l4_normalized_selection/W104_LINEAR.csv) is `6b82d78ea7d2a0039d0ca215c7b0e4f1367c86db008419c67f2f77e5ca5f0af1`, and for [world 105](../../results/dec26_l4_normalized_selection/W105_LINEAR.csv) is `a80a27cff2a6b43bbe6bf69e970aa3ca43110da12396ebb4e6aaa476dd7b81c6`. The audits checked split, recipe and mask digests, complete budgets, the normalized selector, frozen-state identity, replay and teacher eigenspectra. The normalized rule selected epoch 40 in world 104 and epoch 38 in world 105. See the [report](../../results/dec26_l4_normalized_selection/REPORT.md) for scores and covariance diagnostics.

## Errors and Dead Ends

Both scoped CUDA jobs completed. Four Pandas deprecation warnings came from the existing checkpoint-ablation tests. The observed selection MSE replay gaps were at most 3.1e-11.

## Current State

The exact Opus source and both aggregate tables are ready for publication on the exploratory branch. The trainer's default path is covered by score, RNG and state digest regression tests.

## Vigilance Points

Scalar normalization removes joint target and prediction scaling within the viable range. Epochs may still differ in teacher variance, anisotropy and semantics. Assessment measures skill on the checkpoint's own teacher target in one initialization per world.

## Recommendations

Interpret the rule comparison within the two development worlds. The offline probe-capacity comparison is separately scoped as L15.
