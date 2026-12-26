# L19 pretraining sample-size curve

At 1,280 updates, JEPA's mean capped loss rose from 95.375 at 8,192 rows to 109.688 at 32,768 and 111.031 at 65,536. Reconstruction's loss declined from 112.016 to 108.578 and 103.078. Their attained HOLD risks also changed. At 65,536 rows and 40 epochs, both arms had 12 HOLD alarms out of 256. The paired JEPA-minus-reconstruction loss change was −0.313 ticks with a conditional 95% interval of [−9.936, +9.311].

The pilot uses nested PRETRAIN prefixes in linear world 101, initialization 0, and fixed eight-dimensional readouts. Each new trained arm follows one trajectory at its size. The equal-update and equal-epoch rules take predeclared states from that trajectory. The 8,192-row checkpoints are the verified L05/L13 states, which serve both rules. Frozen random and raw-input PCA are size-matched controls shared across the two budget labels. NORM, CAL, HOLD and ALT cohorts are common across sizes, with a separate CAL threshold for each fitted view and budget.

| PRETRAIN rows | Checkpoint rule | Epoch | Updates | JEPA HOLD / 256 | JEPA useful / 64 | JEPA loss | Recon. HOLD / 256 | Recon. useful / 64 | Recon. loss |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 8,192 | Both rules | 40 | 1,280 | 19 | 24 | 95.375 | 6 | 12 | 112.016 |
| 32,768 | Equal updates | 10 | 1,280 | 9 | 13 | 109.688 | 8 | 14 | 108.578 |
| 32,768 | Equal epochs | 40 | 5,120 | 6 | 8 | 114.969 | 12 | 17 | 106.766 |
| 65,536 | Equal updates | 5 | 1,280 | 8 | 12 | 111.031 | 8 | 19 | 103.078 |
| 65,536 | Equal epochs | 40 | 10,240 | 12 | 19 | 101.906 | 12 | 20 | 102.219 |

The table gives nominal alpha 0.05 on the fixed strong clean mean alternative. At 65,536 and equal updates, JEPA had 8/256 HOLD alarms and 12/64 useful hits, versus 8/256 and 19/64 for reconstruction. The paired loss change was +7.953 ticks with a conditional 95% interval of [+0.377, +15.529]. At 8,192 the JEPA loss advantage accompanies a higher attained HOLD risk. The intervals condition on the fits, CAL and one fixed world and target.

The [8,192](W101_N8192_LINEAR.csv), [32,768](W101_N32768_LINEAR.csv) and [65,536](W101_N65536_LINEAR.csv) aggregates retain all nominal alpha levels, both fixed contrasts, cohort and model digests, and first-hit partitions with prealarms. The [producer](../../experiments/dec26_l4_l19.py) records fit and checkpoint budgets separately and seals thresholds before monitoring draws.
