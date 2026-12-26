# L4 L12 wrap-up

## Context

L12 compares nested widths 8, 16 and 32 from identical frozen tokens with nested raw-input PCA. The linear world-101/init-0 pilot uses one clean mean alternative and three nominal alpha levels.

## Validated Results

All 59 focused L12/L13/L03 tests passed, including a bounded CPU CLI smoke. The [CUDA aggregate](../../results/dec26_l4_compression/W101_LINEAR.csv) contains 17 FIT, 153 ARM and 144 CONTRAST rows, all complete. SHA-256 is `d60b9ca71299c2fd5f44c05632e927df605e56f0698f07fac2136d29f6b69237`. The independent audit regenerated the cohort digests and reproduced the margins, CAL thresholds, HOLD risks, ALT first hits and all paired intervals using a separate vectorized mean-bank calculation. At nominal alpha 0.05, JEPA useful hits were 21, 13 and 3 out of 64 at widths 8, 16 and 32. The [report](../../results/dec26_l4_compression/REPORT.md) records attained risks, prealarms and capped losses.

## Errors and Dead Ends

The exact two-file patch applied with Git hunk recounting. The Pandas round-trip parser emitted deprecation warnings. The CPU and CUDA runs completed.

## Current State

The exact Opus module and targeted tests are ready for publication with the aggregate. The four L13 checkpoints remain local. The runtime verifies state and width-8 projection hashes before screening.

## Vigilance Points

All outcomes come from one mechanistic world, one initialization and one mean alternative. Attained HOLD risks vary across views. RAW64 and JEPA512 are diagnostic views outside the dimension-matched contrasts.

## Recommendations

Carry the attained risks alongside the paired losses when interpreting compression. Continue the separately scoped L14 selection question with its own development splits.
