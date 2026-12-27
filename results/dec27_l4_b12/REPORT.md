# B12 temporal bridge on a Gaussian AR source

The W101 Gaussian AR(1) fixture qualified the unfiltered, fitted raw-prefiltered and fitted latent-postfiltered forms of frozen JEPA8, reconstruction8 and PCA8. All nine arms retained eight active dimensions. On the null and each of the three alternative fixtures, the first row aligned, the scores were finite, the score clock began at tick 65 and changing rows after the 125-tick prefix left earlier codes and scores unchanged. All six zero-lag identities were bitwise exact. The shared fitted raw lag is 0.602013 against the generator's 0.6.

| Construction | Shift amplitude relative to the original | Conditional raw path KL over 125 changed ticks |
|---|---:|---:|
| Observed-level step | 1 | 7.266112 |
| Original standardized innovation shift | 1 | 27.892944 |
| Matched standardized innovation shift | 0.510392 | 7.266112 |

The conditional match leaves the level trajectories different and makes no claim about encoded KL. The fixture used 32 FILTER_FIT paths, 16 separate NORM paths and eight DEV bases, with the three alternatives sharing each DEV innovation draw. The declared lag is one and the initial row is retained. The nine monitors use the historical B03 diagonal Page score and 16/32/64/128 bank.

The real GPU check finished in 8.68 seconds. The [45-row DEV aggregate](DEV.csv) records the source identities, target lock, filter and NORM provenance, and check outcomes. File SHA-256 `cbbf22dd7669d97eb752d87e484b5acf73ddd2def1dc37ce30ff5954aad332a9`. This is a feasibility check ahead of trajectory calibration and final first-hit outcomes. [Producer](../../experiments/dec27_l4_b12.py), [focused tests](../../tests/test_dec27_l4_b12.py).

## AR trajectory calibration

The nine fixed arms were separately calibrated on 512 new null W101 AR(1) paths at nominal 0.05. Every fixed strict cutoff uses rank 25, with level 25/513. The replay matched the frozen DEV fits, the CAL input digests and every boundary. The [CAL seal](SEAL.json) records the frozen target lock, geometry and thresholds. [Staged outcome runner](../../experiments/dec27_l4_b12_outcomes.py).

## Attained HOLD risks

Counts are alarms per 1,024 new AR null trajectories at the sealed cutoffs.

| Frozen view | Unfiltered | Fitted raw prefilter | Fitted latent postfilter |
|---|---:|---:|---:|
| JEPA8 | 48 | 54 | 46 |
| Reconstruction8 | 60 | 64 | 77 |
| PCA8 | 52 | 38 | 39 |

The six paired filtered-minus-unfiltered risk intervals include zero. All 9,216 first-hit traces were valid. The [HOLD aggregate](HOLD.csv) records both risks for every contrast and links to the private first-hit digest. [Stage manifest](HOLD.json).

## Paired alternative outcomes

The three alternatives share 128 new AR innovation bases. The historical innovation shift reduced mean capped loss by 10.12–65.93 ticks relative to the observed step across the nine fixed arms. Its conditional raw KL was 27.89 nats versus 7.27 nats for the observed step. At the matched 7.27 nats, the corresponding differences were −0.77 to −0.01 tick at each arm's unchanged HOLD operating point. Eight of nine matched conditional loss intervals include zero. For unfiltered JEPA8, the matched difference was −0.45 ticks [−0.89, −0.02].

Each cell gives useful first hits out of 128 and mean capped loss in ticks. The attained HOLD counts are in the preceding table.

| View | Filter | Observed-level step | Original innovation shift | Matched raw-KL innovation shift |
|---|---|---:|---:|---:|
| JEPA8 | Unfiltered | 24 / 118.93 | 126 / 61.63 | 28 / 118.48 |
| JEPA8 | Raw prefilter | 27 / 116.91 | 122 / 59.01 | 29 / 116.14 |
| JEPA8 | Latent postfilter | 36 / 109.84 | 126 / 43.91 | 36 / 109.26 |
| Reconstruction8 | Unfiltered | 8 / 123.43 | 117 / 82.83 | 10 / 123.23 |
| Reconstruction8 | Raw prefilter | 28 / 115.45 | 125 / 57.76 | 29 / 115.20 |
| Reconstruction8 | Latent postfilter | 24 / 116.41 | 124 / 56.27 | 24 / 116.31 |
| PCA8 | Unfiltered | 5 / 124.45 | 59 / 114.34 | 6 / 124.45 |
| PCA8 | Raw prefilter | 26 / 114.93 | 124 / 58.38 | 26 / 114.84 |
| PCA8 | Latent postfilter | 22 / 116.70 | 123 / 60.88 | 23 / 116.39 |

For the observed step, latent filtering changed JEPA8's paired loss by −9.09 ticks [−12.90, −5.27] and attained HOLD alarms from 48 to 46. The matched innovation result was −9.22 ticks [−13.12, −5.32] at those same risks. Raw-filtered PCA8 changed loss by −9.52 ticks [−13.44, −5.61] on the observed step and −9.60 [−13.53, −5.67] on the matched innovation, with 38 versus 52 HOLD alarms. Both JEPA raw-prefilter contrasts in this matched raw-information pair have intervals that include zero.

The evidence concerns one synthetic AR world, one frozen initialization and separately calibrated finite-horizon risks. The historical window-bank filtering non-gains and the present diagonal Page results are distinct operating points. Equal-population-risk superiority and exact encoded KL remain unestablished. [Historical L4-INNOV results](../dec26_l4_innov/REPORT.md), [135 ALT rows](ALT.csv), [ALT manifest](ALT.json).
