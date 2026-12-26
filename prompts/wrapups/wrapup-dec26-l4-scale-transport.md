# L4 L17 wrap-up

## Context

L17 compares the exact historical L05 thresholds with a new independent composite across four private-scale conditions, on six fixed views in linear world 101/init 0.

## Validated Results

All 57 focused L17/monitor tests passed, including a bounded CPU CLI smoke. The [CUDA aggregate](../../results/dec26_l4_scale_transport/W101_LINEAR.csv) contains six FIT, 108 CUT, 288 ARM and 288 CONTRAST rows, all complete. SHA-256 is `7d0f2b50e8f92aab344f7dd1a489c202f8159fa043f82ecbeeb46412ef8e4d4c`. At nominal alpha 0.05, the new thresholds lowered HOLD alarms and useful ALT hits and increased capped loss in all 12 transport comparisons. The [report](../../results/dec26_l4_scale_transport/REPORT.md) pairs each comparison with both attained risks.

## Errors and Dead Ends

The focused CPU and production CUDA runs completed. Pandas emitted deprecation warnings for its round-trip parser option.

## Current State

The exact two-file Opus patch and aggregate are ready for publication on the exploratory branch. The analysis retains the original frozen preprocessing and estimates cutoffs on CAL only.

## Vigilance Points

The old thresholds saw CLEAN and all-private ×2. The new calibration includes the two ×3 conditions. The two procedures use identical audit paths, with SEMs conditional on the fixed world and thresholds and paired within condition. RAW64 remains dimension-unmatched.

## Recommendations

Read the alarm counts alongside useful recall and capped loss. L18 separately assesses calibration transport under temporal dependence.
