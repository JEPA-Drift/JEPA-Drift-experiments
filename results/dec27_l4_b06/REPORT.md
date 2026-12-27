# B06 | Matched-regime and composite calibration

The four frozen views share the same trajectories and the same three detector score streams. The known-regime policy uses the condition's cutoff. The composite policy uses the higher cutoff from the two CAL strata and has no access to the true condition. Each CAL stratum contains 2,048 paired bases and each fresh HOLD stratum contains 4,096. A base-any alarm counts either of the two reflected signs once. Both policy cutoffs were fixed before HOLD.

## HOLD risks

At nominal 5%, diagonal Page gives the following base-any alarm counts out of 4,096:

| View | CLEAN known regime | CLEAN composite | PRIVATE_SCALE_X2 known regime | PRIVATE_SCALE_X2 composite |
|---|---:|---:|---:|---:|
| JEPA8 | 190 | 0 | 192 | 192 |
| Reconstruction8 | 204 | 0 | 219 | 219 |
| Shuffled-label JEPA8 | 216 | 0 | 205 | 205 |
| PCA8 | 235 | 10 | 173 | 173 |

PRIVATE_SCALE_X2 binds the diagonal Page composite cutoffs in all four views. In CLEAN, its higher cutoffs substantially reduce attained alarm risk. The attained risks define how to read the subsequent detection comparison. They leave equal-population-risk dominance unestablished.

[HOLD.csv](HOLD.csv) contains all 48 arms and 48 paired risk contrasts, with both base-any and sign-mean conventions. SHA-256 `29d41fff40a9f055fa2f2fcaf8b7e93addbe0a50ef8293ea8a7a9b7a6e6270e9`. The [CAL seal](SEAL.json) has body SHA-256 `3e4ee613d237ca24b22ed1f67781387140e6fb3b3645f5d9722d5f3737857808`. Source in `experiments/dec27_l4_b06_outcomes.py`.
