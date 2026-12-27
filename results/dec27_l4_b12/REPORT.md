# B12 temporal bridge DEV qualification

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
