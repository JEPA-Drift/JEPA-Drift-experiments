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
