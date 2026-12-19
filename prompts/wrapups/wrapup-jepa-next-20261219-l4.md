# JEPA-NEXT L4 checkpoint

## Context

The resumed exploratory campaign runs on `explore/jepa-next-20261219-130414-l4`, based on NIGHT `c353c2955995efded7272e8c9140a3867d55a10a`. The fixed deadline is 2026-12-20 12:04:14 UTC.

## Validated Results

P0 receipt `78629560-cf54-4753-ba30-f638fcb434e8` exited successfully after 175.38 seconds of evaluation. Under standard F3, ALIGNED trails the full HMM by 9.77–20.92 capped days at comparable observed risk. All three ALIGNED-versus-TEMP pre-QML intervals include zero. [P0 report](../../results/jepa_next_23h/P0_CODEBOOK.md)

| Output in `results/jepa_next_23h/` | SHA-256 |
| --- | --- |
| P0_CODEBOOK_STANDARD.csv | `7badafbe014d9e8d3aae1bd3b17b206e06cf1d41c279bb4043d0a9557caa12d4` |
| P0_CODEBOOK_STANDARD_PAIRED.csv | `404274e487ed262a6a148638dfe26d33541cd0fcf3cd2a7d08ed78bbe49a7792` |
| P0_CODEBOOK_WEAK.csv | `f3d0810650861a1da8d47c53c61721cf8d3360405eb40180a7f1a94fbe30f2d8` |
| P0_CODEBOOK_WEAK_PAIRED.csv | `7c71495b9a5ff155e5586bc02bf7eca77f75656010f9b3bed36fe3e2d27c5acd` |
| P0_CODEBOOK_TRAINING.csv | `ad9b895732f308d68bc2418d736179500bed60b5bde1d28fa6abdb573e8075c8` |
| P1_SELECTOR.csv | `c44f17d679ae811abb2248bcb57af68e4b72f83d693594128da9fe9dc8c68bc5` |
| P1_SELECTOR_PAIRED.csv | `79401f4ddb486e60579ed9304dd1cef1ba009ccad5e26c95c01daea4987cab58` |
| P1_SELECTOR_DIAGNOSTICS.csv | `91793df53937904a175e2da689143ac72fb30498598ea641132776fff7505e6a` |

P1 selector receipt `cb9e80bb-e8b3-409d-bf1b-44939dfbe1e7` exited successfully after 102.27 seconds. On the strong TAIL shift the predictable rank-eight selector improves loss by 6.11 days standalone and 2.08 days with identical guards. FULL leads both three-channel banks on all five alternatives. [P1 selector report](../../results/jepa_next_23h/P1_SELECTOR.md)

## Errors and Dead Ends

The initial source staging listed a nonexistent package initializer. Staging was corrected before the unit was submitted. P0 completed on its first scientific run.

## Current State

The owner transfer and callback probe succeeded. The private state and receipts remain under `logs/jepa_next_23h/`. The campaign timer retains its original calendar target. The current-innovation pilot runs from a separate sealed source snapshot.

## Vigilance Points

Weak F3 has a 1.76 percentage point achieved FPR difference between ALIGNED and TEMP pre-QML. The loss contrast at those operating points is descriptive. No IA adapter branch was visible at the P0 checkpoint.

## Recommendations

Read the matched current-innovation representation results at fixed forecast, dimension and score. Use the complete channel maximum when testing protection of declared drift targets.
