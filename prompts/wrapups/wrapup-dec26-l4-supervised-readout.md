# L4 L13 wrap-up

## Context

The linear world-101/init-0 pilot compares a label-informed eight-dimensional projection to TOKEN_PCA on the four L05 neural states. It uses task 0 from each of the L11 shared-latent and private-column families.

## Validated Results

Ten focused tests passed. The bounded CPU smoke produced 40 complete rows with SHA-256 `eee37be179f9ad1ee5941059b92e29c2945e82e3a58bafab064949112988fddf`. The [CUDA aggregate](../../results/dec26_l4_supervised_readout/W101_LINEAR.csv) contains four FIT, three BAYES_RISK, one PAIRED_REGRET, sixteen HEAD and sixteen CONTRAST rows, all complete. SHA-256 is `23962f344f0a8ef0108124b390f6bc847e14108799afec47eb94359cc54caa44`. The audit matched L11 role, label, benchmark and unsupervised risks and verified the paired risk changes and intervals. Supervised projection lowered private-column expected log loss for all four arms. The JEPA paired change was −0.012591 nats and the frozen-random change was −0.128899 nats. The [report](../../results/dec26_l4_supervised_readout/REPORT.md) gives all eight comparisons.

## Errors and Dead Ends

The scoped source, smoke and CUDA jobs completed. The standalone audit uses the recorded PRE_DEV size of 2,048 and matches L11 projection digests from its FIT rows.

## Current State

The exact two-file Opus delivery and aggregate are ready for publication on the exploratory branch. Four retained local states match their file and deserialized state digests, the L05 encoder lineage and the L04 normalizer digests.

## Vigilance Points

The comparison conditions on one initialization, one world and one task per family. The intervals measure variation over DIAG rows. The supervised direction uses task labels shared with the logistic head within the fixed label budget.

## Recommendations

Use the four verified private states for the linear L12 compression comparison with frozen encoders. Keep the saved states local.
