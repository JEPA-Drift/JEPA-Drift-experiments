# JEPA-NEXT L4 checkpoint

## Context

The resumed exploratory campaign runs on `explore/jepa-next-20261219-130414-l4`, based on NIGHT `c353c2955995efded7272e8c9140a3867d55a10a`. The fixed deadline is 2026-12-20 12:04:14 UTC.

## Validated Results

P0 receipt `78629560-cf54-4753-ba30-f638fcb434e8` exited successfully after 175.38 seconds of evaluation. Under standard F3, ALIGNED trails the full HMM by 9.77–20.92 capped days at comparable observed risk. All three ALIGNED-versus-TEMP pre-QML intervals include zero. [P0 report](../../results/jepa_next_23h/P0_CODEBOOK.md)

| Output in `results/jepa_next_23h/` | SHA-256 |
| --- | --- |
| P0_CODEBOOK_STANDARD.csv | `7badafbe014d9e8d3aae1bd3b17b206e06cf1d41c279bb4043d0a9557caa12d4` |
| P0_CODEBOOK_STANDARD_PAIRED.csv | `404274e487ed262a6a148638dfe26d33541cd0fcf3cd2a7d08ed78bbe49a7792` |
| P0_CODEBOOK_WEAK.csv | `f3d0810650861a1da8d47c53c61721cf8d3360405eb40180a7f1a94fbe30f2d8` |
| P0_CODEBOOK_WEAK_PAIRED.csv | `7c71495b9a5ff155e5586bc02bf7eca77f75656010f9b3bed36fe3e2d27c5acd` |
| P0_CODEBOOK_TRAINING.csv | `ad9b895732f308d68bc2418d736179500bed60b5bde1d28fa6abdb573e8075c8` |
| P1_SELECTOR.csv | `c44f17d679ae811abb2248bcb57af68e4b72f83d693594128da9fe9dc8c68bc5` |
| P1_SELECTOR_PAIRED.csv | `79401f4ddb486e60579ed9304dd1cef1ba009ccad5e26c95c01daea4987cab58` |
| P1_SELECTOR_DIAGNOSTICS.csv | `91793df53937904a175e2da689143ac72fb30498598ea641132776fff7505e6a` |
| P1_INNOVATION.csv | `ab4842f4e6d427dfb517649e29295596d6f09d9cbc6291dc9b4eed3a6a57acb6` |
| P1_INNOVATION_PAIRED.csv | `819e5421e3c4651b61887df34f63323173ab51444899d9d9e6e2aefecd7fd8ec` |
| P1_INNOVATION_PROXY.csv | `e03fa92e365cc129d6935c6e06b34c5a0889f3e8e05508e35331e2c63cf5d969` |
| P1_DEV_PROJECTION.csv | `284153fe4ca69db0f18284886db9e3a4a3c85e7834f4e7ebcfc8032112c265f1` |
| P1_DEV_PROJECTION_PAIRED.csv | `ecc1e30edcf1fdd57e36a23a92a57d05380cf432ce5c48054e08ca11bf69daa7` |
| P1_DEV_PROJECTION_PROXY.csv | `127df90cf2a02bd4131083ca6a2ee8cf3d7f2236eaf531cbe28412116eda27cc` |
| P2_TARGET_CHANNELS.csv | `9cea42c29df8c77d3eec5282b391319323c11af4901e58478c201d1c42265a23` |
| P2_TARGET_CHANNELS_PAIRED.csv | `20d811f55df4ce4dd25d94c99b9748da7a97271674e67783ed71a86e99cfc589` |
| P2_TARGET_CHANNELS_REPLICATION.csv | `f1fd5d4e05648f09e3a0f197f77d13dae2601bbb69a6d93686411b3bebc85431` |
| P2_TARGET_CHANNELS_REPLICATION_PAIRED.csv | `bfab10564f3f9ef8fde3e55524000691775d32b5084cef96547e232095ebec79` |

P1 selector receipt `cb9e80bb-e8b3-409d-bf1b-44939dfbe1e7` exited successfully after 102.27 seconds. On the strong TAIL shift the predictable rank-eight selector improves loss by 6.11 days standalone and 2.08 days with identical guards. FULL leads both three-channel banks on all five alternatives. [P1 selector report](../../results/jepa_next_23h/P1_SELECTOR.md)

P1 representation receipt `59859536-fe53-492e-b08e-a1b073f9a33d` exited successfully after 9.96 seconds. ALIGNED leads TEMP on HEAD and random residual shifts. SHUFFLED leads ALIGNED on HEAD. The matched PCA head and tail projections lead ALIGNED on their respective strong supports. [P1 representation report](../../results/jepa_next_23h/P1_INNOVATION.md)

P1 DEV projection receipt `e9a90f00-84c6-43b7-85ec-0b5b687d1988` exited successfully after 9.56 seconds. Equal DEV supervision improves ALIGNED relative to its normal-only HEAD result. The analytic DEV prior leads on both TAIL intensities and diffuse. Raw FULL leads supervised ALIGNED on every tested cell. [P1 DEV report](../../results/jepa_next_23h/P1_DEV_PROJECTION.md)

P2 receipt `87af4c35-b235-490d-bf63-7026de2f501b` exited successfully after 26.70 seconds. The hybrid bank improves the three translations against STATIC and the two scale shifts against the all-HMM bank. Its location component alone alarms on 95.31% of correlation reflections. Each CAL bank maximum matches its three normalized components exactly. [P2 report](../../results/jepa_next_23h/P2_TARGET_CHANNELS.md)

The independent P2 panel-1 receipt `8ef0a737-7ae2-43fb-8faa-d0df00567985` exited successfully after 85.78 seconds. The directions of all six hybrid-versus-STATIC translation contrasts and all four hybrid-versus-HMM scale contrasts agree across the two panels. The second-panel location-only HMM alarms on 96.48% of correlation-reflection trajectories. [P2 replication report](../../results/jepa_next_23h/P2_TARGET_CHANNELS_REPLICATION.md)

## Errors and Dead Ends

The initial source staging listed a nonexistent package initializer. Staging was corrected before the unit was submitted. P0 completed on its first scientific run.

## Current State

The owner transfer and callback probe succeeded. P0, the three P1 pilots and both P2 panels have finished. Admissions stopped at 2026-12-19 18:55:03 UTC. STOP is present and the campaign timer is disarmed. The original 2026-12-20 12:04:14 UTC deadline and historical ownership transfer remain in the private state under `logs/jepa_next_23h/`. The campaign consumed 39 successful receipts, including 31 science jobs, six review missions and two probes. The 40 timed scientific phases total 8,025.44 seconds outside the shared lock. Across the six reviews, the CLI reports a nominal model-price estimate of USD 7.758510 and 2,118.014 seconds.

## Vigilance Points

Weak F3 has a 1.76 percentage point achieved FPR difference between ALIGNED and TEMP pre-QML. The loss contrast at those operating points is descriptive. P1 REF scores cover common-direction shifts. The randomized-direction contrast is used for detection. Both P2 panels use standard F3 dynamics. No IA adapter branch was visible at the final checkpoint.

## Recommendations

Use the jointly calibrated hybrid as the simple comparator for transfer. Keep the covariance-only nuisance exposure explicit for a location-only deployment. The non-HMM extension, neural selector and real-data transfer remain deferred.
