# ECB29-I05 fitted-Gaussian dimension control

## Context

The runner reconciled the sealed ECB29-I01 TRAIN contract at `4a909c7b1c913ce758253aee6edfd2834b9e84ed`. It fit one Gaussian model from 769 eligible TRAIN returns across 26 columns inside the offline IA sandbox. The experiment is conditional on that fit. Source: ECB statistics.

## Validated Results

The fixed PC1 shift retains 0.125 nats per changed session in the raw model, PCA8, PCA20 and the privileged PC1 reference. Independent FIT, CAL, HOLD and ALT streams used 128, 512, 1,024 and 128 bases. CAL rank 488 of 512 was sealed before HOLD and ALT. Crossing requires a score strictly above the cutoff.

| Arm | CAL cutoff | HOLD alarms out of 1,024 | Sign-paired mean capped loss, sessions |
| --- | ---: | ---: | ---: |
| PCA8 | 4.52118 | 32 | 56.11328 |
| PCA20 | 4.01931 | 54 | 58.33594 |
| Privileged PC1 axis | 4.19051 | 32 | 39.60547 |

PCA20 minus PCA8 increased sign-paired loss by 2.22266 sessions and the matched-twin contrast by 3.12891 sessions over 128 independent ALT bases. The errors of those means are 0.89990 and 0.80444 sessions with design effect one. Pairing averages the two signs within each base. The privileged comparator receives the signed TRAIN axis while the scorer receives no target sign, onset or amplitude. Across the four accepted windows, the James–Stein zero-gain share ranges from 13.6% to 19.0% at width eight and 21.7% to 26.2% at width twenty.

All 49 focused synthetic checks passed. The [READY record](../../results/ecb29_ia/i05/ECB_GAUSSIAN_READY.json) binds the two Opus diffs, the combined patch, the runner, the tests, the eight aggregate hashes and the CAL seal.

## Errors and Dead Ends

The initial Claude attempt encountered the five-hour quota limit and used its single authorized reset retry. The successful candidate required one focused Opus correction to express the design effect in the HOLD and ALT errors. The accepted scoring bank has no matched ordinary-mean operational comparator at widths eight and twenty. Norm, angle and zero-gain diagnostics cover the available estimator comparison.

## Current State

The fitted-synthetic output has its own calibration and risk tables. The historical ECB policy and published evidence remain frozen. The source-specific IA admission and independent L4 receiving requirement remain in force.

## Vigilance Points

The attained HOLD risks differ across arms. The loss contrast at those cutoffs leaves the individual effects of direction estimation, scoring and calibration unresolved. It describes the fitted model and gives no native market false-alarm rate.

## Recommendations

Read `ESTIMATION.json`, `CALIBRATION.json`, `HOLD.json` and `ALT.json` together when interpreting the fitted-synthetic comparison.
