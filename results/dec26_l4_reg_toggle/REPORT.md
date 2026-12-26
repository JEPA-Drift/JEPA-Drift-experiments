# L20 REG token control

Both epoch-40 models passed the PRE_DEV viability check and produced rank-8 TOKEN_PCA readouts. In this fixed linear world, removing REG neither triggered collapse nor yielded a clear monitoring improvement at nominal alpha 0.05. REG-off minus REG-on mean capped loss was +1.625 ticks, with a paired conditional 95% interval of [−7.288, +10.538].

| REG | PRE_DEV MSE | Target variance | Prediction variance | Pooled rank | Pooled effective rank | Token effective rank |
|---|---:|---:|---:|---:|---:|---:|
| On | 0.148059 | 0.616168 | 0.441884 | 8 | 2.8773 | 6.4333 |
| Off | 0.148748 | 0.625604 | 0.467970 | 8 | 2.6586 | 5.9538 |

| REG | HOLD alarms out of 256 | ALT prealarms out of 64 | ALT useful hits out of 64 | ALT mean capped loss |
|---|---:|---:|---:|---:|
| On | 13 | 0 | 25 | 94.109 |
| Off | 14 | 1 | 28 | 95.734 |

The second table uses the nominal 0.05 cutoff, with attainable CAL rank level 6/129 in both arms. Attained HOLD risks were 5.08% and 5.47%. Their paired difference was +0.39 percentage points [−2.58, +3.36]. Useful-hit recall was 39.06% and 43.75%, a paired difference of +4.69 percentage points [−6.38, +15.76]. At nominal 0.01, both arms had the same HOLD alarm indicators on these paths, and REG-off had +4.063 ticks of capped loss [+0.493, +7.632]. These are conditional, pointwise intervals on one world, initialization and calibration draw. The same bases contribute to multiple alpha readings.

The fixed recipe used linear world 101, init 0, 8,192 PRETRAIN rows, 2,048 PRE_DEV rows and 1,280 updates. REG-on reused the verified L13 checkpoint. REG-off used one new trajectory and shared all 82 common initial state tensors, the training schedule and the fixed PRE_DEV masks. Both readouts were fit on PRETRAIN. Each model used the fresh 4,096-row NORM replicate 8 and its own threshold calibrated before evaluation on shared bases. The CAL, HOLD and strong MEAN ALT sets use disjoint roles and start at counter 86000. An ALT first hit before onset receives the full 125-tick loss.

Thimonier et al. describe a masked context, full-row target encoding before target selection, an EMA teacher, and a REG token omitted from the prediction input and target. Their Jannis ablation and downstream evaluation use validation probes and task-adapted projections. The local producer uses the same context and target order with an EMA teacher and discards the REG output before prediction and pooling. It uses a shared numeric tokenizer, one mask pair per batch, a compact predictor with online column identities, an eight-dimensional per-token projection, and a fixed-epoch unsupervised TOKEN_PCA readout. The mechanism comparison therefore applies to this compact encoder and monitor. [T-JEPA paper, §§3, 4.1, 5.2 and Appendix H](https://arxiv.org/html/2410.05016v2), [pinned implementation](https://github.com/jose-melo/t-jepa/tree/98dda991dd5e5d12266b3557aa80a33c4e0a6606/src).

The [72-row aggregate](W101_LINEAR.csv) holds both fits, the 40 logged REG-off PRE_DEV epochs, all three nominal alpha levels and paired contrasts. Its SHA-256 is `5b2b438656121e6e2bc6296d82ee67eac5fe97f5de514fc1fdbf65f6a1f8c8f8`. The [producer](../../experiments/dec26_l4_l20.py) and [tests](../../tests/test_dec26_l4_l20.py) were delivered by Claude Code with effective `claude-opus-5-6`.
