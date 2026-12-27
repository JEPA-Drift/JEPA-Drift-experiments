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
