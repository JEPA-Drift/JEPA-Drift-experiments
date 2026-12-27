# B-PARITY-2 | Controlled detector comparison

The four original frozen encoders each supply raw and odd width-eight codes. Raw PCA4 uses the first four directions of the frozen PCA8 basis. Fresh NORM contains 32 bases. Each of the two CAL regimes contains the same 512 independently generated bases, with reflected signs paired within base. The odd normalization uses exact zero centering, justified by the synthetic symmetry and odd construction. The accepted diagonal Page score and its timing are fixed.

## Sealed calibration

The base-any cutoff ranks the maximum over both signs within a base. The positive-orientation cutoff independently ranks the score of the predesignated positive sign. Known-regime cutoffs use the declared condition. The composite cutoff is the larger of the two known-regime cutoffs within the same arm and endpoint.

At nominal 5%, the composite-to-CLEAN multipliers are:

| View | Raw base-any | Odd base-any | Raw positive orientation | Odd positive orientation |
|---|---:|---:|---:|---:|
| JEPA8 | 10.01 | 1.07 | 10.03 | 1.07 |
| Reconstruction8 | 6.58 | 1.48 | 6.91 | 1.48 |
| Shuffled-label JEPA8 | 4.11 | 1.21 | 4.04 | 1.21 |
| PCA8 | 1.56 | 1.56 | 1.56 | 1.56 |
| PCA4 | 1.00 | — | 1.00 | — |

Both reflected Page score paths were identical across all scored ticks of each odd arm on CAL. Their separately estimated cutoffs agree. The CAL multipliers describe the chosen thresholds. Attained risks and detection outcomes require the independent HOLD and ALT roles.

The [CAL seal](SEAL.json) contains all 54 entries and their calibration identities. Body SHA-256 `c4e317b08171d8be77e87a384432c290ab5fa8e67b1f3d627b86004b8730744f`. File SHA-256 `9316bd44e4873893a5c2a9f986a29f58e230a541adf314004e186a7bc116aa61`. Source in `experiments/dec27_l4_parity_control.py`.

## HOLD risks

The fresh HOLD regimes share 1,024 independent paired bases. The counts below are alarms out of 1,024 at the sealed composite cutoff for each endpoint.

| Arm | Base-any CLEAN | Base-any PRIVATE_SCALE_X2 | Positive orientation CLEAN | Positive orientation PRIVATE_SCALE_X2 |
|---|---:|---:|---:|---:|
| Raw JEPA8 | 0 | 54 | 0 | 65 |
| Odd JEPA8 | 52 | 61 | 52 | 61 |
| Raw reconstruction8 | 0 | 57 | 0 | 52 |
| Odd reconstruction8 | 11 | 48 | 11 | 48 |
| Raw shuffled-label JEPA8 | 0 | 39 | 0 | 35 |
| Odd shuffled-label JEPA8 | 18 | 51 | 18 | 51 |
| Raw PCA8 | 5 | 52 | 5 | 52 |
| Odd PCA8 | 5 | 52 | 5 | 52 |
| Raw PCA4 | 70 | 70 | 70 | 70 |

Odd-arm paired and positive-orientation counts agree in both regimes. For raw JEPA, the attained nuisance counts differ between endpoints even though both nominal levels are 5%. The paired raw-to-odd comparison in CLEAN changes the operating point for all three nonlinear views. Report these attained risks alongside the associated detection outcomes.

[HOLD.csv](HOLD.csv) includes both policies, 72 arm risks and all 40 paired contrasts. Its SHA-256 is `b5a76f5f4a127147cf58a7358382b3a48a2b2bbf69c2e3a2755517a01ba32174`. Source in `experiments/dec27_l4_parity_outcomes.py`.

## ALT detection and inference cost

The fresh persistent-MEAN ALT uses 128 matched bases per regime. Base-any ALT summaries average both signs within base at the base-any cutoff. Positive-orientation summaries use the predesignated positive sign alone. The table shows positive orientation under PRIVATE_SCALE_X2 at the composite policy.

| Arm | HOLD alarms out of 1,024 | Useful ALT hits out of 128 | Capped loss |
|---|---:|---:|---:|
| Raw JEPA8 | 65 | 15 | 123.58 |
| Odd JEPA8 | 61 | 126 | 49.09 |
| Raw reconstruction8 | 52 | 60 | 115.50 |
| Odd reconstruction8 | 48 | 114 | 80.82 |
| Raw shuffled-label JEPA8 | 35 | 67 | 110.01 |
| Odd shuffled-label JEPA8 | 51 | 128 | 57.79 |
| Raw PCA8 | 52 | 121 | 72.45 |
| Odd PCA8 | 52 | 121 | 72.45 |
| Raw PCA4 | 70 | 126 | 41.25 |

Odd JEPA's paired loss change is −74.48 ticks, pointwise 95% interval [−78.64, −70.33], at 61 versus 65 observed HOLD events. Odd reconstruction and shuffled-label JEPA also lower capped loss under nuisance. CLEAN with regime knowledge gives adverse odd-minus-raw changes of +5.88 ticks for JEPA and +10.62 ticks for reconstruction. Raw PCA4 supplies a faster point with a higher attained risk. The contrasts condition on the world, frozen fits and CAL and leave equal-population-risk dominance unestablished.

For online positive-orientation evaluation, raw uses one frozen encoder call and odd uses two. On the NVIDIA L4 timing probe, the JEPA median was 11.19 ms for 1,024 raw rows and 22.35 ms for the rows and their reflections, including host transfer and synchronized view calls. The four measured two-pass/one-pass ratios were 1.97–2.01. The [cost receipt](COST.json) records the fixed NORM context and repeat count.

[ALT.csv](ALT.csv) contains all 72 arms, 120 paired contrasts and both published HOLD readings. SHA-256 `5bbcd23dbcaed2ab97b91345b2de8d6909dfcbf5db7e9494c79cf13518b23a10`. The cost receipt SHA-256 is `ac249d3acb57bd5f5ed54d1935e68327ebc58df0b7cf1863f8f795cb9f7f823b`. Per-sign first hits remain in the private campaign aggregate directory.
