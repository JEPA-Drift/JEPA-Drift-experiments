# L4 L15 wrap-up

## Context

L15 measures the reachable held-out local-score objective of three fixed label-specific probe classes on six L05/L13 frozen views in linear world 101/init 0.

## Validated Results

All 26 focused L15/I0 tests passed, including a bounded CPU CLI smoke. The [CUDA aggregate](../../results/dec26_l4_probe_capacity/W101_LINEAR.csv) contains 18 PROBE, 12 paired CONTRAST and two CONTROL rows, all complete. SHA-256 is `99261e653badae734249f21096f5ab5de92a1945469ac48698dba0268d6c17d0`. The independent audit regenerated the train and evaluation rows, labels and scores, verified the view identities and independently solved the fixed ridge fits and conditional SEMs. RAW64 reached 0.707668 of the evaluation full-information estimate with a quadratic probe. The analytic XY identity was 1.006171. The [report](../../results/dec26_l4_probe_capacity/REPORT.md) gives all rungs and contrasts.

## Errors and Dead Ends

The scoped CPU and CUDA runs completed. Pandas emitted deprecation warnings for its round-trip parser option in the focused tests.

## Current State

The exact two-file Opus delivery and aggregate are ready for publication on the exploratory branch. Production reused the four local verified checkpoints and the original L05 source.

## Vigilance Points

The objective and SEM condition on the trained probes and fixed generator design. RAW64 and the 8-dimensional views have different coefficient counts. The nonlinear local score can require capacity beyond the declared quadratic class. The generator supplies the score for offline diagnostics.

## Recommendations

Use the analytic XY control when interpreting the fitted RAW64 result and retain the independent evaluation values beside the in-sample objectives.
