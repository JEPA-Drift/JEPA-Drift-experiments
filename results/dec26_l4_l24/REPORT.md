# L24 frozen synthetic view interface

The local interface exposes four verified world-101/init-0 views as row transforms from a finite float64 matrix of shape `(n, 64)` to `(n, 8)`. The views are JEPA, reconstruction and shuffled JEPA with TOKEN_PCA8, plus direct input PCA8. The neural views use the same L13 states and PRETRAIN projections verified against L05. PCA8 is fit in input space on PRETRAIN.

`load_views(source_csv, directory, device="cuda:0")` returns the four callables indexed by arm. It uses the original L05 aggregate and the authorized local L13 directory. Its output for row `t` is available with the full raw row `t`. A consumer supplies the score and its own calibration. The public CSV supplies the transform contract, view identity, fitting roles, digests and scalar probe results.

On the three fresh DIAG batches, all four views returned identical codes through the cut after replacing future rows, and returned the same current code when all other rows were replaced. Comparing a row encoded alone with its code in the batch gave a maximum scaled difference of 6.19 × 10⁻⁸ across views, against the declared 10⁻⁴ tolerance. Replacing the current row changed the code for every view. These checks cover the deployed transform path on the synthetic fixtures.

The [four-row metadata export](W101_INTERFACE.csv) has SHA-256 `cf6c024e8af737d5be5cb52c32af877b12f04e0729a7938753bb448931559da6`. The [producer](../../experiments/dec26_l4_l24.py) and [tests](../../tests/test_dec26_l4_l24.py) were delivered by Claude Code with effective `claude-opus-5-6`. All 73 targeted L24 and L12 tests passed before export.
