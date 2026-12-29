# ECB reserve analyses | 2026-12-29

## Third initialization

The preregistered reserve used initialization 2, the same TRAIN recipe and the same frozen ECB roles as the primary comparison. The four width-eight states completed on the 769 canonical TRAIN returns. The three trained states each took 120 updates over 40 epochs. The frozen-random state kept its initial weights. The eight raw or odd arms used the strict maximum of three CAL epoch maxima. Those cutoffs were sealed before HOLD and SENSITIVITY scoring. Source: ECB statistics. All detector measures are derived calculations. [Reserve aggregate](../../results/ecb29_l4/l07/RESERVE.json).

Every arm recorded zero alarms in the two historical HOLD epochs, at 116 scored sessions each. The two SENSITIVITY backgrounds each have 48 registered settings per arm, eight per target. The last column reports the mean episode-capped loss of an injected run minus its unchanged twin across the 48 settings on each background. Negative differences indicate lower loss in the injected run.

| Arm | Useful PC1 hits B1 / B2 | Useful hits across targets B1 / B2 | Unchanged backgrounds with an alarm | Mean paired loss difference B1 / B2 |
|---|---:|---:|---|---:|
| Odd JEPA | 3 / 7 | 3 / 7 | None | −0.98 / −3.94 |
| Raw JEPA | 0 / 4 | 0 / 7 | B2 | 0.00 / −0.63 |
| Odd reconstruction | 3 / 7 | 3 / 9 | None | −1.56 / −4.81 |
| Raw reconstruction | 0 / 0 | 0 / 0 | B2 | 0.00 / 0.00 |
| Odd column-shuffled JEPA | 3 / 4 | 3 / 4 | None | −1.38 / −2.48 |
| Raw column-shuffled JEPA | 0 / 0 | 0 / 0 | B2 | 0.00 / 0.00 |
| Odd frozen random | 2 / 3 | 2 / 3 | None | −0.79 / −1.65 |
| Raw frozen random | 0 / 4 | 0 / 22 | B2 | 0.00 / −0.52 |

Odd JEPA and odd reconstruction tied on PC1 at this initialization. Odd reconstruction also detected two PC12 settings on B2. The odd JEPA PC1 counts fell within the range of its two primary initializations on each background. Raw frozen random recorded 22 useful hits on B2, all at duration 64 and all with a useful alarm on the matched unchanged twin. Its mean paired episode-capped loss difference across the 48 settings on B2 was −0.52 sessions. These conditional outcomes reflect the fitted arms and the attained thresholds on reused market histories. The contribution of predictive pretraining and the prospective native false-alarm risk remain unresolved. [Primary endpoints and unchanged twins](../../results/ecb29_l4/l04/SENSITIVITY.json).

## Common volatility multiplier

The preregistered I06 treatment multiplied deviations from the frozen canonical TRAIN center by 1.5 on ticks 81–144. The five arms reused the initialization-0 JEPA and reconstruction states with raw and odd mappings, and canonical PCA8. The score transforms stayed fixed on TRAIN. The treated maximum-of-three CAL cutoffs were sealed before the two treated HOLD epochs and two treated SENSITIVITY backgrounds were opened. The same 96 registered shifts were added after the nuisance. Each shifted path and its unchanged twin retained the same 64-session nuisance, including for 32-session shifts. [I06 operator](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/0285ef08d1a4f8f04103a56041d1501ea4b80a4c/results/ecb29_ia/i06/ECB_NUISANCE_READY.json) and [L08 aggregate](../../results/ecb29_l4/l08/NUISANCE.json).

The table gives the identity reading followed by the treated reading from each procedure's own CAL fit. HOLD counts are out of two epochs of 116 scored sessions each. Useful counts are out of 48 settings per background. Source: ECB statistics. All detector measures are derived calculations. [Identity HOLD](../../results/ecb29_l4/l03/HOLD_REPLAY.json) and [identity sensitivity](../../results/ecb29_l4/l04/SENSITIVITY.json).

| Arm | HOLD alarms | Useful hits B1 | Useful hits B2 | Treated backgrounds with an alarm without a shift |
|---|---:|---:|---:|---|
| Odd JEPA | 0 → 0 | 5 → 4 | 8 → 10 | None |
| Raw JEPA | 0 → 0 | 0 → 0 | 0 → 0 | B2 |
| Odd reconstruction | 1 → 1 | 7 → 7 | 9 → 37 | B2 |
| Raw reconstruction | 0 → 0 | 0 → 0 | 0 → 0 | None |
| PCA8 | 0 → 0 | 3 → 2 | 8 → 3 | None |

For odd reconstruction, all 37 treated useful hits on B2 had a useful alarm on their matched unchanged twin. Its mean paired episode-capped loss on B2 moved from −5.88 to +5.83 sessions. Odd JEPA's mean paired loss on B2 moved from −5.25 to −6.15 sessions, with zero alarms on the unchanged treated B2. The rank-eight codes showed smaller mean displacement for odd than raw on both backgrounds in each arm's own frozen TRAIN units. For JEPA, the B1 and B2 values were 0.031 and 0.031 for odd, and 0.173 and 0.108 for raw. For reconstruction, they were 0.022 and 0.031 for odd, and 0.199 and 0.129 for raw. Raw covariance trace rose by a factor of 2.25 in every treated window. The geometry and alarm patterns describe these fitted procedures on reused market histories. Transformed null status and prospective false-alarm risk remain unresolved. [Paired loss, unchanged twins and geometry](../../results/ecb29_l4/l08/NUISANCE.json).

## IA numeraire diagnostic

IA re-expressed the same 26 return series in USD coordinates with an invertible map and refitted PCA on transformed TRAIN only. The predeclared PC1 and PC8 shifts were transported from their original EUR coordinates. Full-coordinate Gaussian information remained 0.125 nats per changed session for each target in each frame. At PCA8, retained PC1 and PC8 information moved from 0.125 nats each in EUR to 0.10915 and 0.12077 nats in USD. The EUR replay reproduced the archived I02 endpoints. Source: ECB statistics. [IA reserve READY record](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/82834f09d51143b8ce90a84e723c73493bd06cbd/results/ecb29_ia/i07/ECB_NUMERAIRE_READY.json).

The EUR and USD arms used the strict maximum of three CAL epoch maxima on their respective score scales. PCA8 obtained 4/4 useful PC1 variants in both frames and 2/4 useful PC8 variants in EUR versus 4/4 in USD. The two additional PC8 hits arise on B1, where the mean paired loss moves from 0 to −38.5 sessions. The B2 contrast changes from −34.5 to −35.0 sessions. The additional hits coincide with lower retained PC8 information and a refitted score and cutoff. PCA20 recorded 0/4 useful variants for both targets in each frame. Each of the four frame-by-width arms recorded zero alarms on the same two HOLD epochs. The signs are paired within the same two historical backgrounds. The reserve describes coordinate dependence at the attained thresholds. EUR remains the primary analysis. [IA paired loss, retained information and policy details](https://github.com/JEPA-Drift/JEPA-Drift-experiments/blob/82834f09d51143b8ce90a84e723c73493bd06cbd/docs/sections/dec29_ia_ecb_reserve_20261229.md).
