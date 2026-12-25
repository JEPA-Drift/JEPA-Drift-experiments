# L4 common-dimension readout: EMA-JEPA against matched controls

This reads published aggregates of campaign `l4-masked-night-20261225T023500Z`. Nothing was refitted or recalibrated. The six encoders have latent width 8; RAW has 64 columns and is a different dimension.

Later result, [CK1](CK1.md): the JEPA and shuffled encoders read here are epoch-4 and epoch-5 checkpoints. At the full budget of 40 epochs JEPA loses its private-scale covariance advantage over reconstruction and is faster than its shuffled control.

Sources: `R0_{LINEAR,NONLINEAR}.csv` (`record=ARM, role=ALT` and `record=CONTRAST, metric=LOSS`; SHA-256 `6181cc8caab765298d63a3df8bee55e0aefec667b15d7c3f4718f85a6f22ea09`, `348e1ebdc2811339c810653cd206059113cb5931947df06e96fd53bbb7ffc02c`) from [`masked_night_monitor_run.py`](../../experiments/masked_night_monitor_run.py), and `I0_{LINEAR,NONLINEAR}.csv` (column `normalized`; `85c97bb5628a50b4ec547f89fb4f67f2e630510f80627368cdcec108d89ddc45`, `7ec54cd14a97c25f74deaa2f6a1f7a49030efb8418219510107657211375972a`) from [`masked_night_information.py`](../../experiments/masked_night_information.py), all under [`masked_night_l4_20261225T023500Z/`](../masked_night_l4_20261225T023500Z/).

Each cell of the next tables is `useful alarms of 64 | HOLD alarms of 256 | capped mean loss in ticks` (125 is the cap: no useful alarm). Each drift is read with its matched bank (mean drift with `MEAN_BANK`, covariance drift with `SECOND_MOMENT_BANK`), at observed Gaussian KL 0.22314.

## Nominal alpha 0.05

| Arm | Cov. clean, lin. | Cov. clean, nonlin. | Cov. private, lin. | Cov. private, nonlin. | Mean clean, lin. | Mean clean, nonlin. | Mean private, lin. | Mean private, nonlin. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| JEPA | 0\|0\|125.0 | 0\|0\|125.0 | 45\|7\|76.9 | 47\|10\|74.4 | 0\|0\|125.0 | 0\|0\|125.0 | 19\|19\|105.1 | 21\|20\|102.9 |
| Shuffled JEPA | 0\|0\|125.0 | 0\|0\|125.0 | 47\|11\|72.0 | 49\|10\|69.1 | 0\|0\|125.0 | 0\|0\|125.0 | 18\|18\|106.3 | 18\|21\|105.8 |
| Reconstruction | 6\|8\|119.5 | 2\|4\|122.8 | 14\|10\|113.2 | 17\|12\|109.2 | 14\|10\|109.2 | 16\|7\|104.4 | 22\|9\|100.2 | 35\|14\|81.6 |
| Frozen random | 0\|0\|125.0 | 0\|0\|125.0 | 4\|4\|120.1 | 3\|5\|121.8 | 0\|0\|125.0 | 0\|0\|125.0 | 7\|16\|117.9 | 4\|10\|121.1 |
| PCA | 0\|0\|125.0 | 0\|0\|125.0 | 1\|3\|124.0 | 2\|9\|122.9 | 0\|0\|125.0 | 0\|0\|125.0 | 1\|9\|123.8 | 1\|6\|123.8 |
| Masked ridge | 19\|0\|110.8 | 20\|6\|106.1 | 28\|11\|100.2 | 33\|15\|99.3 | 6\|4\|117.6 | 7\|5\|116.8 | 6\|6\|117.6 | 6\|5\|117.8 |
| RAW (64) | 4\|0\|120.4 | 5\|0\|119.1 | 40\|6\|91.5 | 45\|8\|82.2 | 14\|3\|108.2 | 14\|4\|107.8 | 16\|12\|105.8 | 17\|9\|104.4 |

## Covariance drift under private scale: the three prespecified levels

| Arm | Lin. 0.01 | Lin. 0.025 | Lin. 0.05 | Nonlin. 0.01 | Nonlin. 0.025 | Nonlin. 0.05 |
| --- | --- | --- | --- | --- | --- | --- |
| JEPA | 30\|3\|92.1 | 37\|3\|85.9 | 45\|7\|76.9 | 24\|2\|98.0 | 43\|6\|77.5 | 47\|10\|74.4 |
| Shuffled JEPA | 34\|4\|87.9 | 43\|4\|78.4 | 47\|11\|72.0 | 30\|2\|91.5 | 42\|5\|77.6 | 49\|10\|69.1 |
| Reconstruction | 6\|3\|120.7 | 10\|7\|117.0 | 14\|10\|113.2 | 0\|0\|125.0 | 10\|5\|115.9 | 17\|12\|109.2 |
| Masked ridge | 20\|6\|109.7 | 23\|8\|107.7 | 28\|11\|100.2 | 15\|6\|110.9 | 19\|8\|107.0 | 33\|15\|99.3 |
| RAW (64) | 23\|1\|105.5 | 40\|6\|91.8 | 40\|6\|91.5 | 19\|0\|109.1 | 44\|6\|85.5 | 45\|8\|82.2 |

## Paired capped-loss contrasts, alpha 0.05

JEPA minus reference, in ticks, with the producer's 95 % interval over 64 paired paths, `deff=1`. Positive means JEPA is slower.

| Drift, stratum | Reference | Linear | Nonlinear |
| --- | --- | --- | --- |
| Covariance, private | Reconstruction | -36.27 [-47.07, -25.47] | -34.80 [-44.75, -24.85] |
| Covariance, private | Shuffled JEPA | +4.95 [2.28, 7.62] | +5.25 [2.32, 8.18] |
| Covariance, clean | Reconstruction | +5.45 [0.91, 10.00] | +2.19 [-1.00, 5.37] |
| Mean, clean | Reconstruction | +15.77 [8.20, 23.33] | +20.61 [11.60, 29.62] |
| Mean, private | Reconstruction | +4.86 [-4.35, 14.07] | +21.27 [11.35, 31.18] |
| Mean, private | Shuffled JEPA | -1.22 [-3.16, 0.73] | -2.95 [-5.95, 0.05] |

In both clean strata JEPA and shuffled JEPA are both at the cap, so their contrast is zero with no interval.

## Local-score proxy (conditional Bernoulli task)

Signed held-out explained score divided by full Fisher information, a lower bound within one fixed quadratic ridge class, not a KL estimate. Outcome-only limit: 0.111 linear, 0.107 nonlinear.

| Cell | JEPA | Shuffled | Frozen random | Reconstruction | PCA | Masked ridge | RAW (64) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Linear | 0.190 | 0.197 | 0.198 | 0.592 | 0.569 | 0.593 | 0.730 |
| Nonlinear | 0.185 | 0.195 | 0.177 | 0.532 | 0.549 | 0.577 | 0.817 |

## Reading

- The large JEPA advantage over same-architecture reconstruction under private scale is matched or exceeded by the shuffled control, which is trained without cross-column correspondence. On this world it cannot be attributed to predictive structure. This is a negative result for the predictive-representation claim.
- On clean strata JEPA and its shuffled control give no useful alarm at any of the three levels, while reconstruction, masked ridge and RAW give some.
- On the local-score proxy JEPA sits with the shuffled and random encoders, far below reconstruction, PCA and ridge.

## Limits

The shuffled control is the same objective and budget fitted on PRETRAIN with each column permuted independently (marginals kept, dependence between columns removed), and its checkpoint is still selected on unshuffled PRE_DEV. One synthetic world; the linear and nonlinear cells are paired transforms of the same draws, not independent replications. Intervals are conditional on the fitted encoders and CAL boundaries. Thresholds are composite (the stricter of the two strata), and arms are compared at equal nominal level with different attained HOLD counts. The stronger KL 0.05 targets are mostly at the cap and are left in the source tables.
