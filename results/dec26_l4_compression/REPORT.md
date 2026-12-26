# L12 compression dimension frontier

Useful recall declined from width 8 to 16 to 32 for all five matched families in this linear pilot at nominal alpha 0.05. JEPA recorded 21, 13 and 3 useful first hits out of 64. Its attained HOLD risks were 15, 10 and 10 alarms out of 256. Reconstruction had lower mean capped loss than JEPA at each matched width, with differing attained HOLD risks.

The pilot uses linear world 101, initialization 0, and a single clean mean shift at 0.2231435513142 nats per changed tick. Each neural family uses the same fixed encoder states and a single unwhitened PRETRAIN token basis with nested 8-, 16- and 32-dimensional prefixes. Standardized raw-input PCA uses a nested PRETRAIN basis at the same widths. The width-8 views reproduce the original L05 fit identities. Each view uses 4,096 fresh NORM rows to fit its reference and 128 CAL paths to set the threshold. HOLD and ALT use 256 and 64 paths respectively. Paths within each role are shared across views.

| View | Width | HOLD alarms / 256 | ALT prealarms / 64 | ALT useful / 64 | Mean capped loss |
|---|---:|---:|---:|---:|---:|
| JEPA | 8 | 15 | 0 | 21 | 104.922 |
| JEPA | 16 | 10 | 1 | 13 | 113.109 |
| JEPA | 32 | 10 | 0 | 3 | 121.047 |
| Shuffled JEPA | 8 | 19 | 2 | 16 | 106.953 |
| Shuffled JEPA | 16 | 12 | 0 | 9 | 114.750 |
| Shuffled JEPA | 32 | 3 | 0 | 2 | 122.250 |
| Reconstruction | 8 | 30 | 2 | 24 | 100.078 |
| Reconstruction | 16 | 8 | 0 | 14 | 110.750 |
| Reconstruction | 32 | 17 | 1 | 9 | 114.953 |
| Frozen random | 8 | 23 | 0 | 15 | 109.922 |
| Frozen random | 16 | 13 | 0 | 11 | 113.750 |
| Frozen random | 32 | 11 | 1 | 5 | 120.469 |
| Raw-input PCA | 8 | 14 | 0 | 13 | 111.016 |
| Raw-input PCA | 16 | 13 | 0 | 9 | 114.453 |
| Raw-input PCA | 32 | 20 | 1 | 4 | 121.625 |
| RAW diagnostic | 64 | 20 | 1 | 18 | 105.438 |
| Full JEPA token diagnostic | 512 | 3 | 0 | 0 | 125.000 |

At nominal alpha 0.05, the JEPA minus reconstruction mean-loss change at width 32 was +6.094 ticks with a paired conditional 95% interval of [+1.603, +10.584]. Their HOLD alarm risks were 10/256 and 17/256 respectively. The other 11 matched loss intervals at this nominal level included zero. Across the 17 views, attained HOLD risk ranged from 0/256 to 6/256 at nominal alpha 0.01, from 1/256 to 17/256 at 0.025, and from 3/256 to 30/256 at 0.05. The comparison conditions on one world, fixed fits, projections and CAL. It provides no basis for a universal dimension choice.

The [aggregate](W101_LINEAR.csv) includes all three nominal levels, first-hit partitions, both attained HOLD risks for each matched contrast and conditional intervals. Prealarms retain the full loss cap of 125 ticks. RAW64 and JEPA512 are dimension-unmatched diagnostics. The [producer](../../experiments/dec26_l4_l12.py) verifies the four retained states and their width-8 token bases against the [L05 source](../dec26_l4_pilot/W101_I0_LINEAR.csv) and L13 fit lineage before drawing the screening cohorts.
