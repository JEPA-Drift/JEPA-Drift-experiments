# I16 R1 across fresh factor-rank and eigengap worlds

## Context

Three independent K20 Gaussian worlds from seed 2026122616 each pair a separated rank-one, separated rank-three and weak rank-three spectrum on common latent rows. Each spectrum has its own drift-free FIT and its own strict CAL threshold for each of the unchanged R1 identity, diagonal and shrunk-full arms. CAL, HOLD and ALT use distinct roles with 256, 512 and 128 bases per cell. Market, sparse and dense shifts have the same population Gaussian information. Both signs share one ALT base.

## Validated Results

The population boundary ratios were 9.091, 5.455 and 1.050. The FIT criterion chose the generated rank in all six separated cells. It chose rank one in all three weak rank-three cells. The fitted rank is descriptive and never enters a monitor. All CAL ranks were attainable. At 5% nominal, observed HOLD events ranged from 10 to 47 per 512 across 27 arm, spectrum and world cells. All nine cells above 5% came from world 1, with seven pointwise Wilson lower endpoints above 5%. Its realized risks ranged from 35/512 to 47/512. The 1% and 2.5% grids had 6/27 and 10/27 point estimates above nominal, respectively.

At 5% nominal, eight full-minus-diagonal capped-loss intervals lay below zero and two lay above. Five useful-recall intervals lay above zero. Every resolved gain in either endpoint coincided with higher observed risk under the full arm. For the separated rank-three MARKET shift, capped-loss differences by world were −5.22 days [−6.82, −3.63], −1.60 [−2.55, −0.66] and −0.54 [−1.62, 0.54]. The corresponding full and diagonal HOLD counts were 14 versus 10, 42 versus 40 and 25 versus 20. No 5% capped-loss or recall interval for the weak rank-three spectrum excluded zero. At 1% and 2.5%, respectively, four and three resolved capped-loss gains occurred with no higher observed HOLD risk. The corresponding useful-recall counts were four and two. These counts describe the individual comparisons on shared data.

| File | SHA-256 |
| --- | --- |
| `DESIGN.json` | `6115660444d8986a3b6b72ad5c52927bdb916b496c02f5a0c3d0822407de8448` |
| `SPECTRUM.csv` | `439a4d6b91f2476beb01c17053aabd907f74c2130bf0994f8fc6a86c105d9008` |
| `CALIBRATION.csv` | `8d71d7ee3d87344af30510c9990658ae125372b6ccdd0ad3985e19856a66511c` |
| `HOLD.csv` | `bfa2e79b692be086e9ff97518d24f8960bd6e7f0bae35ba8fe7ae5dfbe77c8ab` |
| `OUTCOMES.csv` | `c585bb981df73be4f3a7c3284f670c527cd3848db4b923e0170b858df86b6b27` |
| `PAIRED.csv` | `abca495fdfd8cf12b2458659bb04d328ff702680a5244bf9ddd82f69fcfe12fd` |

## Errors and Dead Ends

The Opus patch applied unchanged, and 42 scoped I16, C2 and R1 tests passed. The bounded K20 run completed with a successful terminal receipt. During admission a capacity query used an unsupported systemctl option. A direct cgroup check immediately after launch showed only the I16 worker in the science slice.

## Current State

Effective `claude-opus-5-6` supplied both source files in patch `6842cb859bf2705a29fa881b260dd632ddbce47b1235e782e07106fed5805065`. The K20 run used immutable source manifest `0c5b4fcf139cfa6812b9bc0001ebc2cfae042fb460ebd6ac6d6640748fb9d186`. Nine SPECTRUM, 81 CAL and 81 HOLD rows were reconciled before the 243 ALT and 162 paired rows. The paired means agree with the corresponding arm summaries and all first-hit categories reconcile.

## Vigilance Points

The weak rank-three spectrum changes factor strength together with the gap. The separated rank contrast also changes the composition of the market target through the prespecified C2 loading rule. Within-world intervals condition on the realized FIT and cutoffs. The tests of differences are pointwise, and cells and nominal levels share bases. Attained HOLD rates are estimates, and equal nominal cutoffs allow different realized risks.

## Recommendations

Carry the diagonal comparison into subsequent R1 studies and preserve world-level risk and power summaries. I17 addresses a distinct question by crossing fitted AR filtering with the variance-aware score on paired paths.
