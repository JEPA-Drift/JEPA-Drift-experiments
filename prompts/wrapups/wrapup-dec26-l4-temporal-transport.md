# L4 L18 wrap-up

## Context

L18 applies the fixed historical L05 thresholds to IID, autoregressive and predictable-volatility paths on six frozen views in linear world 101/init 0.

## Validated Results

All 45 focused L18/L17 tests passed, including a bounded CPU CLI smoke. The [CUDA aggregate](../../results/dec26_l4_temporal_transport/W101_LINEAR.csv) contains six FIT, 108 ARM and 144 CONTRAST rows, all complete. SHA-256 is `6a1734d4ce80a20b1073dcd5a48f6f8e2d2840f8bee3af9af4214552140c2714`. An independent audit reproduced the frozen lineage and old threshold seal, exact cohort and shift digests, recurrences, alarms, losses and paired SEMs. At nominal alpha 0.05, both dependent backgrounds increased HOLD alarms across all six views. The [report](../../results/dec26_l4_temporal_transport/REPORT.md) pairs these outcomes with useful hits and prealarms.

## Errors and Dead Ends

The scoped CPU and CUDA runs completed. Pandas emitted round-trip parser deprecation warnings during the focused test suite.

## Current State

The exact two-file Opus delivery and aggregate are ready for publication on the exploratory branch. The analysis uses the original L05 calibration with a matched mean shift.

## Vigilance Points

The IID KL label is a design reference for dependent paths. The old thresholds were applied without a new CAL fit, so actual HOLD risks govern interpretation of the apparent ALT changes.

## Recommendations

Read each dependent-condition contrast alongside its attained HOLD risk and prealarm count. L19 separately examines pretraining budgets.
