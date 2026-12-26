# L14 scale-normalized checkpoint selection

The normalized rule selected the same epoch-40 state as the fixed rule in world 104. In world 105 it selected epoch 38 and increased the independent assessment skill from 0.695964 to 0.768310. This outcome concerns prediction of each checkpoint's own teacher targets. The two world-105 states differ in target variance and covariance spectrum.

Each linear world uses one initialization and one training trajectory of 40 epochs and 1,280 updates on 8,192 PRETRAIN rows. The normalized rule selects the earliest viable maximum of `1 − MSE / target variance` on 2,048 PRE_DEV rows at replicate 1. The fixed rule takes the final state. The runner seals both state digests, then scores them on 2,048 independent PRE_DEV rows at replicate 2 using the same fixed mask set.

| World | Rule | Epoch | Assessment skill | Assessment MSE | Teacher variance | Teacher participation ratio | Top eigenvalue share |
|---|---|---:|---:|---:|---:|---:|---:|
| 104 | Fixed | 40 | 0.844180 | 0.099351 | 0.637603 | 5.123287 | 0.309083 |
| 104 | Normalized | 40 | 0.844180 | 0.099351 | 0.637603 | 5.123287 | 0.309083 |
| 105 | Fixed | 40 | 0.695964 | 0.145680 | 0.479154 | 4.652924 | 0.313681 |
| 105 | Normalized | 38 | 0.768310 | 0.098836 | 0.426584 | 4.557076 | 0.322677 |

The minimum viable selection MSE was at epoch 4 in each world, where target variances were 0.046701 and 0.037026 and normalized skills were −0.109545 and −0.145030. Common scalar changes to the predictions and targets cancel in the normalized score within the viable range. Changes in how variance is distributed or what the teacher predicts can still change epoch rankings. The comparison covers two worlds and one initialization each, with evaluation confined to PRE_DEV prediction and teacher diagnostics.

The [world 104 aggregate](W104_LINEAR.csv) and [world 105 aggregate](W105_LINEAR.csv) each include all 40 selection epochs, both rules on both splits, checkpoint digests and the teacher eigenspectra. The [producer](../../experiments/dec26_l4_l14.py) uses one optional score observer in the [existing trainer](../../experiments/masked_night_train.py).
