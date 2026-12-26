# L4 masked-feature continuation: evidence matrix

Continuation of the [earlier campaign](../masked_night_l4_20261225T023500Z/REPORT.md) on the same synthetic MTAB world 0: paired linear and nonlinear cells, one fit per arm, the same role-separated cohorts. It qualifies several rows of the earlier matrix that concern JEPA. Nothing here uses BAF or financial data, and no encoder, head or threshold is fitted on HOLD or ALT.

## The finding that changes the earlier reading

The checkpoint rule, smallest raw PRE_DEV MSE, is not comparable across epochs for latent-target fits, because their target variance changes by factors from 16 to about 2,000. It selected epoch 4 for JEPA and epoch 5 for its shuffled control. Every earlier JEPA number was measured on those early checkpoints ([A2](A2.md)). The epoch-40 encoders monitor differently ([CK1](CK1.md), post hoc).

## Operating points at alpha 0.05

`useful alarms of 64 | HOLD alarms of 256 | capped mean loss in ticks` (125 is the cap), observed Gaussian KL 0.22314, matched bank. All encoders are 8-dimensional except RAW (64). Source: [CK1 tables](CK1.md).

| Cell | Drift | JEPA, epoch 4 | JEPA, epoch 40 | Shuffled, epoch 40 | Reconstruction | Masked ridge | RAW |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Linear | Cov. clean | 0\|0\|125.0 | 15\|16\|108.4 | 0\|0\|125.0 | 6\|8\|119.5 | 19\|0\|110.8 | 4\|0\|120.4 |
| Linear | Cov. private | 45\|7\|76.9 | 18\|5\|104.3 | 2\|5\|122.0 | 14\|10\|113.2 | 28\|11\|100.2 | 40\|6\|91.5 |
| Linear | Mean clean | 0\|0\|125.0 | 14\|9\|107.4 | 1\|0\|123.9 | 14\|10\|109.2 | 6\|4\|117.6 | 14\|3\|108.2 |
| Linear | Mean private | 19\|19\|105.1 | 23\|7\|98.1 | 3\|10\|122.3 | 22\|9\|100.2 | 6\|6\|117.6 | 16\|12\|105.8 |
| Nonlinear | Cov. clean | 0\|0\|125.0 | 17\|18\|105.7 | 0\|0\|125.0 | 2\|4\|122.8 | 20\|6\|106.1 | 5\|0\|119.1 |
| Nonlinear | Cov. private | 47\|10\|74.4 | 16\|6\|106.9 | 1\|10\|123.6 | 17\|12\|109.2 | 33\|15\|99.3 | 45\|8\|82.2 |
| Nonlinear | Mean clean | 0\|0\|125.0 | 16\|6\|105.3 | 1\|2\|123.8 | 16\|7\|104.4 | 7\|5\|116.8 | 14\|4\|107.8 |
| Nonlinear | Mean private | 21\|20\|102.9 | 18\|2\|103.6 | 4\|9\|121.0 | 35\|14\|81.6 | 6\|5\|117.8 | 17\|9\|104.4 |

No paired interval was computed between the epoch-40 JEPA and the masked ridge or RAW. Those columns are unpaired operating points at different attained HOLD counts.

## Claims, evidence and limits

| Claim | Evidence | Status on world 0 |
| --- | --- | --- |
| EMA-JEPA monitoring uses cross-column structure learned on PRETRAIN | Selected checkpoints: the shuffled control matches or beats JEPA under private-scale covariance ([common dimension](COMMON_DIMENSION.md), [A1](A1.md)). Epoch 40: JEPA is faster than its shuffled control under all four drifts at 0.05 in both cells, by 17 to 24 ticks ([CK1](CK1.md)). | Depends on the checkpoint. The epoch-40 result is post hoc and not confirmed on an unused world. |
| EMA-JEPA beats matched reconstruction under private-scale covariance | Selected: faster by 36 and 35 ticks. Epoch 40: not distinguished at 0.05 ([CK1](CK1.md)). | Holds only for the early checkpoint, which the shuffled control matches. |
| The early checkpoint handicapped JEPA | Private-scale covariance: the epoch-40 encoder is slower by 20 to 34 ticks. Clean strata: it is faster by 17 to 20 ticks at 0.05, with more HOLD alarms ([CK1](CK1.md)). | Not supported for private-scale covariance. A trade on clean strata. |
| The trained JEPA beats simple baselines | Operating points above: the linear masked ridge raises more useful alarms on both covariance drifts, RAW on private-scale covariance; JEPA raises more than the ridge on both mean drifts. | Not established. |
| Observed-group masks help JEPA more than random columns | [A1](A1.md), selected checkpoints only. | Not supported. |
| An identity-biased predictor helps | [A2](A2.md), selected checkpoints only: no consistent gain, lower effective rank. | Not supported. |
| PRE_DEV latent skill or effective rank orders encoders for monitoring | [A2](A2.md), [CK1](CK1.md): higher skill and rank at epoch 40 go with slower private-scale covariance detection. | Not supported. |
| Conditional drift at fixed X, private endpoint, local-score information | Earlier matrix, Y2, S0 and I0: selected checkpoints only. | Not measured at epoch 40. |

The closed parity family is unchanged; see the earlier matrix.

## Assumptions

- Cohorts are finite (64 ALT, 256 HOLD paths) and calibration is composite over the two strata. Attained HOLD counts differ between arms at equal nominal level, in particular on clean strata.
- Intervals are conditional on the fitted encoders and CAL boundaries, are not adjusted for the number of rows, and do not cover refitting or other worlds.
- The two cells transform the same source draws; agreement between them is not replication.

## Not run

- No unused-world run. The rule fixed for CK1 was not met. That epoch-40 JEPA beats its shuffled control is a new hypothesis, which needs its own rule fixed before an unused world is drawn.
- A checkpoint rule comparable across epochs has not been defined or tested.
- A3, S1, T0 and F0 of the original queue.
- CK2, the local-score information of the epoch-40 encoders. Its Opus mission delivered no code.

## Closure

Admission ended at 2026-12-25 21:40 UTC and the independent hard stop ran at 22:00:00 UTC; no scoped job was running then. The CK2 mission, admitted at 20:12:06 UTC, was refused by the provider's five-hour limit at 20:13:21 UTC after read-only calls and produced no diff. The turn meant to consume its receipt was refused too, with a reset at 23:30 UTC. Because that reset fell after the deadline, the transport scheduled no retry, so no turn consumed the CK2, cutoff or hard-stop events. The same owner session closed the scope administratively at 2026-12-26 00:23:02 UTC under a new researcher authorization. Operation status is `CLOSED`; scientific status is `PARTIAL`. CK2 passes to a new continuation branch.
