# L21 matched SIGReg objective control

On the fixed linear cell, SIGReg reduced the projected discrepancy to a standard Gaussian and increased the effective rank of pooled context embeddings. Its paired capped loss versus original JEPA decreased in CLEAN and increased in PRIVATE_SCALE_X2. The attained HOLD risks differ across arms. This comparison is conditional on one synthetic world and initialization.

## Fit and calibration

The new fit uses world 101, initialization 0, the L05 masks and starting encoder, 8,192 PRETRAIN rows, and 40 epochs with 1,280 updates. The loss is `0.98 × masked EMA-teacher MSE + 0.02 × SIGReg` on pooled masked-context rows. The penalty uses 256 unit projections and 17 quadrature knots on [0, 3], with separate projection streams for training and diagnostics. The EMA teacher and register remain in the matched architecture. Original JEPA and reconstruction use the verified epoch-40 L13 states. Their frozen eight-dimensional token-PCA readouts and the new readout each use PRETRAIN. [SIGReg paper](https://arxiv.org/html/2511.08544v3) · [Pinned reference implementation](https://github.com/galilai-group/lejepa/blob/c293d291ca87cd4fddee9d3fffe4e914c7272052/MINIMAL.md)

Each fixed mean bank has its own strict composite cutoff at nominal 0.05, the larger of its CLEAN and PRIVATE_SCALE_X2 component cutoffs at rank level 102/2,049. The design uses 4,096 NORM bases, 2,048 CAL_NULL bases per stratum, 4,096 HOLD_FINAL bases per condition, and 256 paired ALT_FINAL bases per condition. The fixed mean alternative uses the generator KL setting of 0.22314 nats. The first-hit outcomes retain prealarms, useful hits, late hits and misses over 375 ticks, with the useful window at ticks 126–250 and a 125-tick loss cap.

## PRE_DEV geometry and fit diagnostics

| Fit | Masked-context effective rank | Mean covariance eigenvalue | Minimum eigenvalue | Projected discrepancy | Token effective rank |
|---|---:|---:|---:|---:|---:|
| SIGReg JEPA | 4.121 | 0.906 | 0.000579 | 11.324 | 18.634 |
| Original JEPA | 2.907 | 0.522 | 0.008462 | 50.943 | 6.433 |
| Reconstruction | — | — | — | — | 8.642 |

Both JEPA masked-context ranks reach eight, and the smallest eigenvalue is lower with SIGReg. The geometry is still anisotropic. The two JEPA teacher MSE values are 2.44131 and 0.14806 against respective target variances 4.24846 and 0.61617. Each MSE belongs to its own checkpoint's teacher scale. Reconstruction has its own observed-column error and no masked-context diagnostic in this run.

## First hits and capped loss

| Condition | Fit | HOLD alarms / 4,096 | ALT prealarm | ALT useful | ALT late | ALT miss | Mean loss, ticks |
|---|---|---:|---:|---:|---:|---:|---:|
| CLEAN | SIGReg JEPA | 81 | 1 | 52 | 3 | 200 | 110.906 |
| CLEAN | Original JEPA | 7 | 0 | 35 | 4 | 217 | 115.766 |
| CLEAN | Reconstruction | 0 | 0 | 0 | 0 | 256 | 125.000 |
| PRIVATE_SCALE_X2 | SIGReg JEPA | 210 | 1 | 128 | 0 | 127 | 87.203 |
| PRIVATE_SCALE_X2 | Original JEPA | 186 | 0 | 148 | 0 | 108 | 83.277 |
| PRIVATE_SCALE_X2 | Reconstruction | 239 | 0 | 58 | 5 | 193 | 110.711 |

| Condition | Reference | SIGReg minus reference loss, ticks [95% interval] | SIGReg minus reference HOLD risk, pp [95% interval] |
|---|---|---:|---:|
| CLEAN | Original JEPA | −4.859 [−8.473, −1.245] | +1.807 [+1.388, +2.226] |
| PRIVATE_SCALE_X2 | Original JEPA | +3.926 [−0.052, +7.903] | +0.586 [−0.237, +1.409] |
| CLEAN | Reconstruction | −14.094 [−17.710, −10.477] | +1.978 [+1.551, +2.404] |
| PRIVATE_SCALE_X2 | Reconstruction | −23.508 [−28.080, −18.936] | −0.708 [−1.690, +0.274] |

Intervals are paired on independent base paths and conditional on the fitted states, calibration and bank. The CLEAN loss improvement over original JEPA comes with a higher attained risk. The nuisance-condition interval includes zero and its point estimate favors original JEPA. SIGReg has lower capped loss than reconstruction in both conditions at the reported operating points. Equal-risk dominance and cross-world generalization remain open.

All 77 rows are complete. The [aggregate](W101_LINEAR.csv) has SHA-256 `74e584e284e4809f016720d4cd2f2a8715561925d1c9c1cc77b76e9b0365f1f6`. The [producer](../../experiments/dec26_l4_l21.py), training hook and targeted tests were delivered by Claude Code with effective `claude-opus-5-6`. The run sealed CAL before scoring HOLD or ALT and took 281.9 seconds. No alternative paths or checkpoints are included in the published files.
