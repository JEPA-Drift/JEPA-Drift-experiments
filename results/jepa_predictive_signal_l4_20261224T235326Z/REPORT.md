# L4 predictive signal, readout, and transfer

This exploratory synthetic campaign starts from `444ff902a50e4432da835b004c68652e07ea682f`. The parent two-index matched estimator approached its oracle. Its quadratic JEPA trailed DIRECT and reached 125 capped days on the strong four-index screen at nominal 0.05 for the reported dimensions. [Parent report](../jepa_conditional_neural_l4_20261224T212444Z/REPORT.md)

Claude Code reported `claude-opus-5-6` for the N1 source mission. Numerical work uses the isolated historical runtime with Python 3.12.9, NumPy 2.4.4, Torch 2.6.0+cu124, CUDA 12.4, and an NVIDIA L4. This is the campaign-specific exploratory runtime exception.

## N1 readout intervention

N1 holds each historical strong p8 world fixed and varies the network initialization from 0 to 3 with batch-order and shuffle keys both 0. Context dimension is 8 and latent dimension is 2. TRAIN supplies all fitted parameters, normalizers and probes. DEV selects the historical checkpoint for each arm and separately selects the small nonlinear probe checkpoint. All JEPA readouts within a cell share the historical encoder-ridge-selected checkpoint. CAL sets strict path-max cutoffs. The C1 clock uses 375 days, first scoring day 65, onset 126, and useful first-hit days 126–250. Loss counts days inclusively and charges 125 for early, late, and absent first hits.

At 8,192 TRAIN pairs the screen completed 116 forecast and 928 policy rows in 65 seconds of measured runner time. Each evaluation uses DEV 4,096 rows, CAL 256 paths, HOLD 512 paths and 128 ALT bases paired with their null twins. The table averages the eight world-initialization cells per neural readout and the two worlds per reference. Observed HOLD risk varies at nominal 0.05. [All seeds and readouts at 8,192 pairs](N1_STRONG_P8_T8192.csv)

| Arm and forecast readout | DEV QML gain | HOLD QML gain | Flip HOLD risk | Flip useful recall | Flip capped days |
| --- | ---: | ---: | ---: | ---: | ---: |
| Oracle | 0.05220 | 0.05255 | 3.91% | 98.83% | 29.35 |
| Matched two-index product | 0.05175 | 0.04997 | 4.39% | 99.22% | 29.14 |
| DIRECT trained head | 0.01995 | 0.02066 | 4.47% | 89.45% | 64.25 |
| DIRECT encoder ridge | 0.00449 | 0.00531 | 4.86% | 49.32% | 102.18 |
| JEPA encoder ridge | 0.00023 | ≈0.00000 | 5.13% | 2.25% | 124.31 |
| JEPA predictor latent ridge | 0.00564 | 0.00601 | 4.98% | 38.67% | 105.34 |
| JEPA predictor decoder | −0.00997 | −0.00939 | 4.59% | 38.67% | 105.15 |
| JEPA encoder nonlinear probe | 0.00666 | 0.00724 | 3.81% | 44.34% | 98.43 |
| Random encoder nonlinear probe | −0.00001 | −0.00039 | 4.71% | 7.52% | 122.15 |
| Shuffled encoder nonlinear probe | 0.00023 | −0.00027 | 4.39% | 7.42% | 122.38 |
| Fixed-moment predicted product | −0.01631 | −0.01349 | 4.32% | 13.38% | 117.74 |

Predictor latent ridge and the nonlinear encoder probe recover signal that the historical encoder ridge misses. The predictor latent ridge lowers mean capped loss by 19.0 days and raises useful recall by 36.4 percentage points for flip at nearby observed risk. The residual monitor gives 100.15 capped days for the predictor latent ridge and 123.36 for the encoder ridge, at 4.44% and 4.96% HOLD risk. DIRECT's own head and the matched product remain stronger across these cells.

The JEPA nonlinear probe's HOLD QML gain ranges from −0.00254 to 0.02514. The same checkpoint's predictor decoder reaches −0.10969 in world 1, initialization 0. Across the eight cells the learned target reconstructs the product at mean HOLD R² 0.80032, and its prediction has mean latent HOLD R² −0.01666. Under this law the product's population forecast R² ceiling is about 0.08359. The oracle's empirical HOLD product R² is 0.08282. These diagnostics distinguish target reconstruction, latent prediction and the deployed forecast.

At 32,768 TRAIN pairs, the same intervention completed another 116 forecasts and 928 policies in 220 seconds of runner time. CAL, HOLD, ALT and TWIN stayed fixed and the oracle's policy rows matched exactly. The table uses the same nominal 0.05 flip policies and averaging as above. [All seeds and readouts at 32,768 pairs](N1_STRONG_P8_T32768.csv)

| Arm and forecast readout | DEV QML gain | HOLD QML gain | Flip HOLD risk | Flip useful recall | Flip capped days |
| --- | ---: | ---: | ---: | ---: | ---: |
| Matched two-index product | 0.05192 | 0.05143 | 3.32% | 99.61% | 29.42 |
| DIRECT trained head | 0.02980 | 0.02962 | 3.81% | 98.05% | 47.93 |
| JEPA encoder ridge | 0.00336 | 0.00297 | 4.15% | 15.04% | 116.65 |
| JEPA predictor latent ridge | 0.01936 | 0.01923 | 3.37% | 61.82% | 78.62 |
| JEPA predictor decoder | 0.01859 | 0.01818 | 3.20% | 59.77% | 79.43 |
| JEPA encoder nonlinear probe | 0.01887 | 0.01949 | 3.44% | 67.77% | 75.40 |
| Random encoder nonlinear probe | 0.00125 | 0.00101 | 4.81% | 10.55% | 120.92 |
| Shuffled encoder nonlinear probe | 0.00072 | 0.00026 | 5.05% | 5.76% | 123.09 |

Predictor latent ridge improves all eight cells' HOLD QML relative to their encoder ridge. Its flip capped loss ranges from 36.08 to 121.20 days. On the residual monitor the two ridge readouts each have mean HOLD risk 3.81%, with capped losses 80.96 and 114.62 days. The risk means describe these cohorts. Mean JEPA product reconstruction R² rises to 0.93435. Mean latent prediction R² is 0.01407. The same-checkpoint comparisons use common cohorts and the published N1 rows contain cell-level means.

## Decisions

[Mission status and decisions](NEXT.md)
