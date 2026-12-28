# R29-I04 | Direction learning closed at the DEV gate

In the true-null-probability DEV reading, the learner recorded 8 useful first hits out of 128 positive-orientation bases and the frozen 17-direction bank recorded 2. The paired recall gain was **4.6875 percentage points**, with a pointwise 95% interval of [0.42, 8.96] points. The preregistered minimum was 5 points, which requires at least seven additional hits at this denominator. The run closed at the gate. [Decision and digests](../../results/r29_ia/i04/dev/READY.json) [Paired contrasts](../../results/r29_ia/i04/dev/PAIRED.csv)

## Design and attained risk

The synthetic eight-input stand-in used the 375-tick clock, onset 126, the same thirteen starts for every arm, and the 17-column basis of a constant, eight inputs, and their eight squares. NORM fixed all direction scales and matched the generator KL to 0.02 nat per shifted tick for each sign. The learner used only past labels to update its eight-coordinate predictor. The fixed bank and the true-direction reference used the same six signed tilts and start grid. The true-direction arm had privileged generator access. Each arm used its own strict rank-245 cutoff from 256 DEV CAL maxima at a nominal 5% level. HOLD was independent, and reflected ALT orientations used common uniforms within each of 128 bases. [Design](../../results/r29_ia/i04/dev/DESIGN.json) [Cutoffs](../../results/r29_ia/i04/dev/CUTS.csv)

| Arm | Useful hits through day 250 / 128 | Useful hits through day 189 / 128 | Mean 125-tick capped loss | HOLD crossings / 256 |
|---|---:|---:|---:|---:|
| Fixed 17-direction bank | 2 | 0 | 124.828 | 14 |
| Prequential learner | 8 | 1 | 123.695 | 6 |
| True-direction reference | 38 | 3 | 114.758 | 17 |

The table gives the prespecified positive orientation at the observed operating points. Neither operational arm prealarmed in this orientation. The learner-minus-bank 125-tick loss contrast was −1.133 day [−2.538, +0.273]. The results condition on this stand-in, one frozen NORM basis and realized DEV cutoffs. The W101 direction-access result retains its own scope. [HOLD](../../results/r29_ia/i04/dev/RISK.csv) [First hits and losses](../../results/r29_ia/i04/dev/OUTCOMES.csv)

The audit matched eight output and seven source hashes, checked the cutoff-before-HOLD-before-ALT ledger and reconciled the signed partitions and paired base means. An explicit recomputation of the bank capital matched six sampled signed score paths. The verified DEV run evaluated true p0 only and used no final roles or delay variants. It took 5.19 seconds and 226.90 MiB peak RSS. [Role ledger](../../results/r29_ia/i04/dev/ORDER.csv) [Measured profile](../../results/r29_ia/i04/dev/PROFILE.csv) [Runner](../../experiments/r29_ia_i04.py)
