# L4 L19 wrap-up

## Context

L19 compares nested PRETRAIN sizes at fixed 1,280 updates and fixed 40 epochs in linear world 101/init 0. Each new size uses one full trajectory per trained objective and two frozen controls.

## Validated Results

All 47 focused L19/reconstruction/L14 tests passed. The [8,192](../../results/dec26_l4_pretrain_size/W101_N8192_LINEAR.csv), [32,768](../../results/dec26_l4_pretrain_size/W101_N32768_LINEAR.csv) and [65,536](../../results/dec26_l4_pretrain_size/W101_N65536_LINEAR.csv) aggregates contain 134, 135 and 136 complete rows. Their SHA-256 digests are `b45ef6bfaf18f5897b85f2d462005dd360bd2736fb3c8e9a420b2cade14b7ef5`, `da554ccf59bc3b2e4a0332ffcd3cd399c77d80273d958ecf7096c3aa057de36e` and `10b0061c71230204e9f2788569f913d630ccaddd485515051607dd14f5d4b92c`. Audits verified nested prefixes and common cohorts, budget/state identities, first-hit partitions and paired margins. The anchor thresholds and first hits were independently reproduced. Extension checks covered the available aggregates and did not retrain the encoders. See the [report](../../results/dec26_l4_pretrain_size/REPORT.md) for all budget comparisons.

## Errors and Dead Ends

The scoped CPU and production CUDA jobs completed. The focused tests emitted Pandas round-trip parser deprecation warnings. At the two larger sizes, the paired loss and interval arithmetic were checked from the aggregates.

## Current State

The exact three-file Opus patch and all three aggregates are ready for publication on the exploratory branch. The verified anchor states remain local.

## Vigilance Points

Across sizes, equal epochs change the number of updates and equal updates change the number of epochs. Attained HOLD risks vary despite shared CAL bases and nominal settings. This is a one-world, fixed-target comparison.

## Recommendations

Keep the two budget curves and attained risks visible when interpreting the sample-size response.
