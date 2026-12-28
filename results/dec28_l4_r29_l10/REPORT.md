# R29-L10 local mechanism on W101

The diagnostic uses 32 fresh W101 I0 DIAG bases. It holds the encoders, FIT1024 center, target and positive 64-tick mean episode fixed. CLEAN and X2 use the same underlying bases, paired with and without the shift. The runner reproduced all 11 accepted R29-L02 NORM transform digests before drawing DIAG. The odd and tangent PCA8 arms extend the same normalization rule to the affine control. No cutoff or detection outcome was calculated for these paths.

## Code remainder and finite response

The code moments use each arm's registered center and its view's odd NORM scales. The relative RMS is the odd–tangent gap divided by odd RMS during ticks 126–189 of the unshifted path. Response norms and covariance changes compare the paired shifted and unshifted versions over the same ticks. Triples follow raw / odd / tangent. Covariance changes use the Frobenius norm.

| Condition | View | Relative odd–tangent RMS | Mean response norm | Covariance change |
|---|---|---:|---:|---:|
| CLEAN | JEPA8 | 1.168 | 1.207 / 0.796 / 1.768 | 13.491 / 0.466 / <10⁻¹⁴ |
| X2 | JEPA8 | 1.200 | 1.124 / 0.872 / 1.768 | 10.887 / 0.476 / <10⁻¹⁴ |
| CLEAN | Reconstruction8 | 0.439 | 1.334 / 0.655 / 0.777 | 9.075 / 0.119 / <10⁻¹⁴ |
| X2 | Reconstruction8 | 0.432 | 1.179 / 0.661 / 0.777 | 7.118 / 0.157 / <10⁻¹⁴ |
| CLEAN | PCA8 | 2.80 × 10⁻¹⁶ | 0.668 / 0.668 / 0.668 | All <10⁻¹⁴ |
| X2 | PCA8 | 2.33 × 10⁻¹⁶ | 0.668 / 0.668 / 0.668 | All <10⁻¹⁴ |

Raw-to-odd centered RMS gaps for JEPA8 are 3.164 in CLEAN and 2.886 in X2. The corresponding reconstruction gaps are 2.698 and 2.487. For PCA8 the centered gaps are below 6 × 10⁻¹⁶. The odd–tangent PCA8 gap also falls at numerical precision, consistent with an affine map. The larger odd–tangent JEPA8 remainder coexists with a larger tangent mean response. The generator-assisted directional columns are explicitly labeled privileged.

## Page scores and interpretation

In the episode, the paired mean-shift effect on Page score drift per tick is 0.103 / 0.191 / 0.375 for CLEAN JEPA8 and 0.182 / 0.220 / 0.373 for X2 JEPA8. The corresponding reconstruction triples are 0.115 / 0.118 / 0.140 and 0.191 / 0.105 / 0.123. Each score is in its own arm's NORM scale. The table retains paired intervals, score levels and post-offset behavior. The diagnostic score drift does not provide an ordering at equal risk or explain the published power differences.

The historical F28-L09 detector interaction is +79.99 ticks [69.50, 90.47] for the difference between odd-minus-raw effects under C08 and diagonal Page. It uses a known-zero center and the base-any calibration policy. The R29-L04 combination uses an estimated FIT1024 center and positive orientation. In its W101 X2 JEPA8 screen, the joint maximum and alpha-allocation union each detect 104 location episodes, with 7 and 8 covariance detections out of 128 and 54 and 58 HOLD alarms out of 1,024. The two comparisons retain their own roles, endpoints and attained risks. [F28-L09 report](../dec28_l4_f28_l09/REPORT.md) and [R29-L04 report](../dec28_l4_r29_l04/REPORT.md).

The audit reproduced the code moments and score intervals from saved synthetic paths, checked all 153 code rows and 213 score rows, and matched the NORM digests and frozen tangent lineage. This is one fitted world. The diagnostics estimate neither encoded KL nor a causal contribution to useful detection. Originality remains pending the IA theory review.

The job took 11.18 seconds wall time and reached 1,095,052 KiB peak process RSS. Source commit `1e60780712ed90e81c6ea1d3d74c5fd048156c51`. [Lock](LOCK.json), [code diagnostics](CODES.csv), [score diagnostics](SCORES.csv) and [run receipt](RUN.json).
