# Teacher target detector diagnostic

One synthetic cell (world 151, seed 19099152) compares odd JEPA detectors from TARGET_ONLY and FULL_ROW teacher training. PRIVATE_SCALE_X2 (X2) is primary and CLEAN is the companion.

Scoring starts at tick 65, the change spans ticks 126–189, and paths end at tick 375. Only the first alarm counts, without reset at onset. Alarms require scores strictly above one composite cut per arm, the larger of its two condition cuts (2,048 CAL paths each). X2 sets both cuts: 7.7026 for TARGET_ONLY and 7.7477 for FULL_ROW. The marginal calibration bound, 0.0498 per condition, is not the realized risk of these cuts. HOLD risks below are observed on 4,096 paths per condition.

| TARGET_ONLY versus FULL_ROW | CLEAN | X2 |
|---|---:|---:|
| HOLD risks | 0.0393, 0.0334 | 0.0486, 0.0476 |
| Risk difference [Tango 90%] | 0.0059 [−0.0004, 0.0122] | 0.0010 [−0.0063, 0.0082] |
| L125 difference [95%] | −11.34 [−15.67, −7.01] | −17.72 [−22.58, −12.86] |
| L64 difference [95%] | −3.48 [−4.89, −2.07] | −6.28 [−7.92, −4.64] |
| Useful alarms of 256 | 146, 113 | 157, 109 |

X2 equivalence is pointwise supported at ±0.01. CLEAN equivalence is unestablished, so the declared two-condition criterion is unestablished. This cell supports no matched-risk ordering, despite the negative loss differences.

L_c is T−125 for a useful alarm at tick T and c otherwise. It is neither conditional delay nor average run length. L64 ties a last-tick useful alarm with a miss.

Counts are changed path / unchanged same-innovation twin:

| Condition, arm | Prealarm | Useful window | Late | Miss |
|---|---:|---:|---:|---:|
| CLEAN, TARGET_ONLY | 3/3 | 146/1 | 16/9 | 91/243 |
| CLEAN, FULL_ROW | 1/1 | 113/2 | 18/5 | 124/248 |
| X2, TARGET_ONLY | 3/3 | 157/2 | 16/8 | 80/243 |
| X2, FULL_ROW | 1/1 | 109/3 | 21/9 | 125/243 |

No paths were invalid. FULL_ROW alone was useful on 11 paths in each condition, and TARGET_ONLY alone on 44 (CLEAN) and 59 (X2).

Intervals are pointwise and conditional on this cell, its fits and cuts. The separate prediction contrast has an interval including zero. Prior ML01-P tested matched pairing, a different intervention. ML02 remains blocked before calibration.
