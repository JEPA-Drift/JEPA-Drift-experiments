# ECB29-I02 dimension versus injected support

## Context

The bounded comparison uses the ECB29-I01 contract at commit `4a909c7b1c913ce758253aee6edfd2834b9e84ed`. Source: ECB statistics. All detector measures are derived calculations on the admitted December 2026 archive.

## Validated Results

PCA4, PCA8 and PCA20 used the same raw intervention for all 96 registered variants per width. The pilot condition ceiling of 10,000 excluded FULL26, whose TRAIN covariance condition ratio was approximately 94.4 million. Each arm used strict exceedance of its own maximum of three disjoint CAL epoch maxima. The PCA8 and PCA20 maxima differed from the published pilot cutoffs by at most 1.28 × 10⁻¹³. The pilot published one maximum per width. The CAL receipt preceded HOLD and SENSITIVITY and all stage files matched the sealed calibration digest. Each available width recorded zero alarms and zero above-cutoff sessions over two HOLD epochs and 232 scored sessions.

Across the 16 settings of each target, PCA4 produced 12 useful PC1 hits. PCA8 produced eight PC1 and three PC8 useful hits, with the PC8 hits confined to one background. PCA20 recorded zero useful hits for all six targets. The PC12 and PC20 shifts had negligible fitted information in PCA4 and PCA8 and essentially complete fitted information in PCA20. No arm recorded a useful hit for either shift. The raw-coordinate and dense probes also recorded zero useful hits. The two market backgrounds are the units for paired summaries.

For PC1 at 0.125 nats over 64 sessions, all three arms retained essentially all fitted Gaussian information. The mean signed alignment cosine for the 16-session window was 0.825, 0.739 and 0.578 in width order. The zero-gain shares on that window were 4.3%, 9.0% and 14.5%. The diagnostic output keeps these quantities, metric conditioning and the attained thresholds separate. Their individual causal contributions remain unresolved.

- `results/ecb29_ia/i02/ECB_DIMENSION_READY.json` SHA-256 `e72379333322ff60cf9a3507d643be8c65e2e4379ce8c1d35d43e69b714bb678`.
- `experiments/r29_ia_ecb_dimension.py` SHA-256 `882f1137d2ae12571a4bce2997d98c06039873bb4476e1b33f278052888bade4`.
- `tests/test_r29_ia_ecb_dimension.py` SHA-256 `3e7959160458c2d87ae20e6f4b69d77b300b0a7be2d9229932b81f5434ad4a84`.
- `CALIBRATION.json` SHA-256 `ec6442d3c63c39e195cef69a7b34e8bca8843d40c7e7d1888ba6e389b98b505f`. The READY record pins all six aggregate files.

## Errors and Dead Ends

FULL26 was unavailable under the inherited TRAIN condition rule. It has no empirical outcome. No threshold or data selection changed after calibration.

## Current State

Claude Code with effective `claude-opus-5-6` authored the runner and tests. The dimension, contract, pilot and bridge score suites passed 93 focused tests. The local offline run exported aggregate stage, alarm, sensitivity and diagnostic records.

## Vigilance Points

`FINANCE_TRANSFER_BLOCKED` remains in effect. L4 must independently admit and reconcile its receiving copy. The sensitivity comparison is retrospective and conditional on two backgrounds. The three historical CAL maxima do not establish equal population risk across widths. No native KL or global winning width is inferred.

## Recommendations

Use the preregistered CAL-only sensitivity in ECB29-I03 to examine the effect of the historical threshold policy while keeping the primary cutoff and final roles fixed.
