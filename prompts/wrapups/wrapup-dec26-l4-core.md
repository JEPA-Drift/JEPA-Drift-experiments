# L4 prospective primary core

## Context

L05 extends the L03 pilot to three worlds, two initializations and both shared transformations under the same fixed epoch-40 recipe. Claude Code Opus 5.6 authored the synthesis and figure implementation. The L03 pilot contributes two cells and the additional campaign runs contribute ten.

## Validated Results

All 12 cells have 823 complete rows. The synthesis covers 32 scenario keys, 4,032 usable points, 3,744 usable contrasts and 864 summary rows. Independently recomputed LOSS, USEFUL and PREALARM contrasts match the published equal-world summaries. Fourteen focused tests passed. The [report](../../results/dec26_l4_core/REPORT.md) records the nominal 5% outcomes and attained risks. The [manifest](../../results/dec26_l4_core/metadata.json) lists all input and table digests.

| Table | SHA-256 |
|---|---|
| Operating points | `947c44edbb8f1e9472d05fe65f52c4fee6be7e5e2b8ceee838ecb019b82841f9` |
| Paired contrasts | `3875e1d46775383cf7d951df54b18cff1da38d044e8dce2614ae282240f1bb8b` |
| Equal-world synthesis | `684ace7a19a5f2f613f5a369f45c070dfbbd98b7e9cb48fd842457d5bd2e61cb` |

## Errors and Dead Ends

One new-file hunk in the delivery required a Git hunk count recalculation. Integration preserved the source lines. The historical CK1 gate remains failed.

## Current State

Both fixed contrasts and the attained-risk figures are included in this primary core. Plot metadata binds each figure to the operating-point table and records the selected scenarios and image hashes.

## Vigilance Points

Scenario counts share data and represent descriptive comparisons. Attained risks vary by arm. The strongest comparison is with shuffled JEPA on the nonlinear transformation. Reconstruction outcomes vary by scenario and world.

## Recommendations

Proceed with the frozen epoch-40 conditional pilot. Preserve the paired X-only negative control and use the privileged oracle gate before any expansion.
