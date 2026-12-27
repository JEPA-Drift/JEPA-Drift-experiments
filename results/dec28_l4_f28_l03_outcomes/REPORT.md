# F28-L03 — Production short-episode evaluation

## Calibration

Production uses nine fixed representation–detector tracks, two endpoint readings and a 375-tick horizon. The rank calculation uses 512 independent bases per regime. The first fixed score tick is 65, with no reset at an episode boundary. The primary positive orientation uses only its prespecified sign. The historical base-any endpoint uses the larger of the two reflected signs on each base. A strict exceedance of the 25th highest base maximum sets the conditionwise boundary. The composite boundary is the larger of the CLEAN and PRIVATE_SCALE_X2 boundaries for the corresponding track and endpoint.

The audit reproduced all 18 composite cutoffs and all 36 constituent cutoffs, seven fixed NORM transforms, both raw CAL trajectories and all eight finite code-array digests. The paired regimes had bit-identical raw and encoded prefixes. PRIVATE_SCALE_X2 alone fixes 16 composite thresholds. Both regimes bind the two RAW_PCA4 Page thresholds. The 48.54-second calibration and its independent replay were completed before opening HOLD or ALT.

The [calibration seal](CAL.json) has file SHA-256 `6d720ec18f50bb121144472a5618c1c599cc53c3be9da84abfa865df85d88a5c`. It links the [published contract](../dec28_l4_f28_l03/CONTRACT.json) and [DEV qualification](../dec28_l4_f28_l03/DEV.json) to the [runner](../../experiments/dec28_l4_f28_l03_outcomes.py) at `6d372290c7ca91fafeb0da73d6fb15cc9dbeb614`. Attained risk is evaluated subsequently on independent HOLD bases. Per-path arrays remain local.
