# R29-L07 fixed tangent comparison on two new worlds

## Context

The W151 and W152 reservations each use one I0 fixed-recipe linear fit. The sole primary comparison is tangent minus odd JEPA8 useful loss under X2 at nominal 0.05, with CLEAN as its companion. The comparison uses the positive mean episode at ticks 126–189 and the FIT1024 operational center. Each world's negative controls and observed risks stay with that world's estimate.

## Validated Results

Claude Code used effective `claude-opus-5-6` for the experiment and tests. The 10 focused tests passed in 573.19 seconds and the four dependency suites passed 64 tests in 276.41 seconds. They cover the toy fit and lineage, the pre-fit lock, role ordering, signed useful-loss contrasts, resource gates and independently calibrated risks. The experiment SHA-256 is `3e85255ecd6f4f5459249bc80095a7ee2e377bdea656b83b9db7c33935e01968`. The test SHA-256 is `b2597f4293026e0e62ff43a02aa1119c47669e1b2215131dacee3f33bd1dbc5f`.

The canonical lock digest is `218231d811fbf9d9cc1dcf9388f91d9f90759ec78b277f4d1dded63458da368d`. The file SHA-256 is `e2c98ced3f67d8092c72099d6a97f7a05d688156e2bd984f35e913d1198d14c4`. The independent audit matched 38 source pins, six evidence pins, the two world reservations, final role sizes and 13,394 disjoint replicate IDs across the locked plans.

The final audit matched 12 CAL ranks, 24 HOLD cells, 24 ALT partitions, 48 first-hit replays and both paired loss contrasts in each world. The primary tangent-minus-odd useful-loss contrast is +26.50 ticks [21.98, 31.02] in W151 and −13.04 [−16.86, −9.23] in W152. The X2 HOLD counts are 183/187 and 195/227 out of 4,096. The W151 ALT and HOLD SHA-256 values are `ad57294eccb0c9befb54f63887b8488e4c8112d4eb21885e12c6005b2764eda1` and `b19aca27019bbd2fe3269b453d6c905efd619a455581ccb462ace6c5f59bd712`. The W152 values are `4f056e8aed5bc174d1925b2e7354a78f51aea76d11f024f8f248f811eb7f5000` and `1219ea408b1846be6d3b6cb03cc531e4b0d0a31ab4d90920a491ac3cc1debe4b`.

## Errors and Dead Ends

The initial Opus attempt reached the provider's five-hour limit. The successful retry used the identical source snapshot and brief. The grouped test command reached its 600-second cap. The separate targeted and dependency runs both finished. Their 28 warnings concern the retained round-trip CSV option.

## Current State

Both worlds qualified and passed independent DEV resource checks. W151 final ran at `0cca896a854f6801aa41da4554ac721aac8dd6f4` in 554.45 seconds. W152 final ran at `745c0b20cd0aae481a4485807db7af7c345b50d6` in 555.61 seconds after the independent L10 publication. All 38 locked source hashes agree. The two sets of small aggregates and the paired report are in `results/dec28_l4_r29_l07/`. Checkpoints and score paths stay private.

## Vigilance Points

The lock fixes one nominal operating point, one signed primary contrast and disjoint CAL2048, HOLD4096 and ALT256 cohorts per condition and world. The time limit is 3,600 seconds per stage, with ceilings of 8 GiB process RSS and 4 GiB allocated CUDA memory. The frozen-random checkpoint is epoch 0. Keep fit weights and paths local. Financial transfer remains blocked.

## Recommendations

The effect reverses across the two reserved worlds in both conditions. Preserve both estimates and their own CLEAN, X2 and maximum attained risks. The paired intervals condition on each fit and CAL, and the two worlds do not define a world-level interval.
