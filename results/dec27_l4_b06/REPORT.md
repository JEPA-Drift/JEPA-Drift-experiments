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

## Fresh persistent MEAN ALT

The two ALT strata use 256 new independent bases each. The diagonal Page CLEAN comparison below uses the same scored paths in both policies. Useful hits are sign-path counts out of 512, with base pairing retained in all contrasts and intervals.

| View | Known-regime useful hits | Composite useful hits | Known-regime capped loss | Composite capped loss |
|---|---:|---:|---:|---:|
| JEPA8 | 497 | 0 | 56.03 | 125.00 |
| Reconstruction8 | 502 | 0 | 54.49 | 125.00 |
| Shuffled-label JEPA8 | 503 | 44 | 54.82 | 123.85 |
| PCA8 | 508 | 492 | 48.73 | 70.13 |

For JEPA the paired composite-minus-known-regime loss change is +68.97 ticks, pointwise 95% interval [65.79, 72.15]. For PCA it is +21.40 ticks [19.05, 23.75]. The two policies have identical PRIVATE_SCALE_X2 outcomes across all views and scores under the sealed cutoffs. The CLEAN contrasts reflect regime adaptation at very different attained HOLD risks and admit no equal-risk interpretation.

[ALT.csv](ALT.csv) contains 48 arms and 72 paired contrasts and retains the exact corresponding HOLD risks. SHA-256 `e31db2542f03a09682f4a4893e9bdeb7619c52a8a96b72c155194b156a5e3c26`. The results are conditional on this world, frozen representations and CAL panel.
