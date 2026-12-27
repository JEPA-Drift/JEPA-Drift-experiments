# F28-L03 — Production short-episode evaluation

## Calibration

Production uses nine fixed representation–detector tracks, two endpoint readings and a 375-tick horizon. The rank calculation uses 512 independent bases per regime. The first fixed score tick is 65, with no reset at an episode boundary. The primary positive orientation uses only its prespecified sign. The historical base-any endpoint uses the larger of the two reflected signs on each base. A strict exceedance of the 25th highest base maximum sets the conditionwise boundary. The composite boundary is the larger of the CLEAN and PRIVATE_SCALE_X2 boundaries for the corresponding track and endpoint.

The audit reproduced all 18 composite cutoffs and all 36 constituent cutoffs, seven fixed NORM transforms, both raw CAL trajectories and all eight finite code-array digests. The paired regimes had bit-identical raw and encoded prefixes. PRIVATE_SCALE_X2 alone fixes 16 composite thresholds. Both regimes bind the two RAW_PCA4 Page thresholds. The 48.54-second calibration and its independent replay were completed before opening HOLD or ALT.

The [calibration seal](CAL.json) has file SHA-256 `6d720ec18f50bb121144472a5618c1c599cc53c3be9da84abfa865df85d88a5c`. It links the [published contract](../dec28_l4_f28_l03/CONTRACT.json) and [DEV qualification](../dec28_l4_f28_l03/DEV.json) to the [runner](../../experiments/dec28_l4_f28_l03_outcomes.py) at `6d372290c7ca91fafeb0da73d6fb15cc9dbeb614`. Attained risk is evaluated subsequently on independent HOLD bases. Per-path arrays remain local.

## Attained HOLD risk

The audit reproduced the two independent-role HOLD cohorts, eight code-array digests and complete paired raw and encoded prefixes, then rescored all 73,728 stored signed first-hit entries and reproduced the 36 attained-risk rows. Each condition has 1,024 independent bases. Signs, conditions, tracks and endpoint readings share bases. All risk rows are valid. ALT remained closed through this audit.

| Track | Positive CLEAN | Positive X2 | Base-any CLEAN | Base-any X2 |
|---|---:|---:|---:|---:|
| Raw JEPA8, diagonal Page | 0 | 52 | 0 | 34 |
| Odd JEPA8, diagonal Page | 57 | 67 | 57 | 67 |
| Raw reconstruction8, diagonal Page | 0 | 40 | 0 | 53 |
| Odd reconstruction8, diagonal Page | 6 | 43 | 6 | 43 |
| Odd shuffled JEPA8, diagonal Page | 12 | 40 | 12 | 40 |
| Raw PCA4, diagonal Page | 40 | 40 | 40 | 40 |
| Raw PCA8, diagonal Page | 5 | 38 | 5 | 38 |
| Raw JEPA8, adjacent windows | 3 | 35 | 2 | 31 |
| Odd JEPA8, adjacent windows | 37 | 81 | 37 | 81 |

Counts are alarms per 1,024 HOLD bases. Odd JEPA8 exhibits a higher attained risk on both detectors and both regimes at the primary positive orientation. These counts must accompany any before-offset improvement. The independently calibrated endpoints report different events and can have different attained counts. The 91.87-second HOLD run supplies no alternative detection result.

The [HOLD receipt](HOLD.json) has file SHA-256 `7a212b0839930065d4354e99839ec490f12549c7ac984bc734c9eca99a91aaa3` and the [HOLD aggregate](HOLD.csv) has file SHA-256 `c8a5b87bd30a569a39343b667972fe31bebf93e9feb747a8f9674a3187f11b3b`. The receipt binds the approved CAL seal and the private first-hit array digest.

## Before-offset detection

Odd JEPA8 with diagonal Page improves first-hit detection before the end of each of the four primary short episodes under PRIVATE_SCALE_X2. The table compares its prespecified positive orientation with raw JEPA8 on the same 128 bases. Their attained HOLD counts are 67 and 52 per 1,024 bases, respectively. Loss charges the full 125-tick cap when there is no useful first hit. The intervals are pointwise, paired and conditional on W101, NORM and realized CAL.

| Onset | Duration | Raw useful hits | Odd useful hits | Odd minus raw mean useful loss [95% interval] |
|---:|---:|---:|---:|---:|
| 126 | 32 | 0 | 34 | −26.61 [−34.32, −18.90] |
| 126 | 64 | 0 | 102 | −67.45 [−73.75, −61.15] |
| 189 | 32 | 0 | 37 | −29.34 [−37.36, −21.32] |
| 189 | 64 | 0 | 93 | −62.85 [−69.90, −55.80] |

At onset 126 the historical base-any threshold gives 0 versus 68 and 0 versus 204 useful signed first hits for raw and odd Page JEPA8 across the 32- and 64-tick episodes. The 256 signed paths belong to 128 paired bases. Their corresponding base-any risks are 34 and 67 alarms per 1,024 HOLD bases. The 125-tick primary-orientation diagnostic gives raw and odd hits of 6 and 125 at onset 126, and 57 and 125 at onset 189.

The short-episode gain is shared across encoders at their observed operating points. Odd reconstruction8 Page reaches 12, 39, 5 and 32 useful hits in table order, with 43 HOLD alarms versus 40 for raw reconstruction8. The dimension-unmatched PCA4 reference reaches 39, 103, 38 and 105 useful hits with 40 HOLD alarms. The JEPA8 adjacent-window contrast varies with onset and duration. At onset 126 and duration 64, odd projection loses 27 useful hits and adds 12.76 ticks of useful loss [5.18, 20.33], with 81 versus 35 HOLD alarms. CLEAN Page JEPA8 gains useful recall as HOLD alarms rise from zero to 57. The experiment uses a known-zero synthetic reflection center. Its attained risks and conditional intervals support statements about these operating points.

The [ALT receipt](ALT.json) has file SHA-256 `c0b0991d2bdd6e6312a775cb4283bac9d25804a8ec360d6ee5ef82c193e1e35a`. The [ALT table](ALT.csv) has file SHA-256 `8e6ddd830eec6be88df4eb01439622ad04a87f98213286d9bd73454c73ffd5a1`. Independent replay reproduced 14 episode and null-twin identities, all causal score prefixes, 55,296 signed first-hit entries, 216 arm rows and 672 paired contrasts with their intervals. The complete file retains the attained risks, prealarms, late alarms, misses and conditional delays for both readings and all cases. Per-base values stay local.
