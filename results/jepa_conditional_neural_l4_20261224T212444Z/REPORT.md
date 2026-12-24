# L4 conditional neural exploration

Status **IN PROGRESS** on `explore/jepa-conditional-neural-20261224T212444Z-l4`, from `e83584b3263cd0ec2d0b51574e395b9a510fe285`.

## Runtime and first training smoke

The campaign reuses the historical interpreter at `~/JEPA-jepa-fast-l4/.venv/bin/python` in read-only mode. It provides Python 3.12.9, Torch 2.6.0+cu124, CUDA 12.4, and NumPy 2.4.4 on an NVIDIA L4. The project Torch prefix was absent. This runtime exception applies to exploratory C2 on L4. The project runtime remains unqualified by this run.

The CUDA smoke produced finite forward and backward values, a maximum absolute parameter update of 0.0030297041, and an exact NPZ round trip. The first end-to-end CUDA training smoke used a separate strong nonlinear world (901), 512 TRAIN pairs, latent dimension 4, width 32, batch size 256, and four epochs. All six neural arms produced finite forecasts and both readouts. All 58 policy rows passed the first-hit count and capped-loss checks. This run checked the pipeline and export. The checked aggregate remains in private campaign state, with SHA-256 `1b1f12eee8d662332611ba06fb8d05c1edf62cc175b3de51f64b53086d2b3775`.

A second training smoke (world 902) used 2,048 TRAIN pairs, dimensions 2 and 4, and an epoch cap of 20. Both cells completed. Paired JEPA and SHUFFLED each ran 20 epochs at dimension 2 and 11 at dimension 4. Each arm restored its own lowest-DEV-QML checkpoint. The frozen ridge probes used original TRAIN pairs at each checkpoint. The private aggregate SHA-256 is `12806b11994899ca2b17a86f179cbce2c12bd6211383e34f662018b4b1ed69a8`.

## Evaluation design

The C1 nonlinear law uses independent context and outcome innovation rows. The context precedes the outcome. The outcome-only trajectory law stays invariant because the context sign product is balanced and independent over days. A flip changes the conditional correlation at day 126. The strong and weak conditional KL values are 0.2231435513142 and 0.0471553397356 nats per day.

The oracle knows the true correlation function and the family of flips. Fitted arms use observed null TRAIN pairs. DEV supports the stated training selection only. CAL path maxima determine strict cutoffs, HOLD measures risk through day 375, and ALT and TWIN share innovations and contexts. Useful first hits occur on days 126–250, including the onset. Misses, prealarms, and late hits receive 125 days of loss. These are exploratory common-nominal comparisons, with empirical HOLD risk reported alongside recall, capped loss, and conditional delay.

The flip CUSUM uses the increment −2r(c)Y1Y2/(1−r(c)²). The likelihood-ratio interpretation is exact for the true correlation under the declared flip. The same working increment is used for fitted correlations. The common weighted residual detector uses one rolling window of 32 days.

`MATCHED_PRODUCT` is the CSV name for `MOMENT_REFINED`. It takes the sum and difference of the extreme eigenvectors of the TRAIN product moment as starting directions. A single bounded L-BFGS-B fit refines the two directions, slopes, and amplitude by TRAIN Gaussian QML. The model knows the two-axis product form. The historical `MOMENT_PRODUCT` arm uses its original split spectral fit. Recovery diagnostics compare the fitted plane with the simulated plane after fitting. [Li, JASA 1992](https://www.tandfonline.com/doi/abs/10.1080/01621459.1992.10476258)

The quadratic JEPA predicts a stopped target embedding of observed moments. The trainable target encoder receives moment reconstruction and variance/covariance regularization. The reconstruction weights are 1.5 for the product and 0.75 each for the two squared terms. A shared ridge probe consumes each frozen context encoder. JEPA and SHUFFLED use equal update and scoring counts, with a shared horizon governed by ten stale DEV epochs for both arms. This design adapts tabular latent prediction and variance/covariance regularization to preceding context. [Thimonier et al., ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/hash/93f01c8d9b355d7bbe3f353b44ccde66-Abstract-Conference.html) · [Bardes et al., ICLR 2022](https://arxiv.org/abs/2105.04906)

## C2A strong nonlinear pilot

World 0 used 8,192 and 32,768 nested TRAIN pairs, independent DEV 4,096, CAL 256, HOLD 512, and ALT 128 with paired TWIN. The L4 job took 43.90 seconds, including 37.00 seconds for the neural fitting and evaluation cells. All six cells and 336 policy rows passed the checks. [FAIR aggregates](C2A_STRONG_P8_WORLD0.csv)

| Arm at 32,768 TRAIN pairs | DEV QML | Flip HOLD risk | Flip useful recall | Flip capped days | Residual HOLD risk | Residual capped days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Oracle | 0.94620 | 5.47% | 97.66% | 30.46 | 3.91% | 33.80 |
| Moment refined | 0.94742 | 4.30% | 99.22% | 30.75 | 3.32% | 34.41 |
| Moment product | 0.96734 | 4.88% | 99.22% | 41.09 | 4.30% | 45.23 |
| Direct MLP, d=2 | 0.97432 | 4.10% | 97.66% | 49.39 | 2.54% | 51.91 |
| RBF ridge | 0.99054 | 7.42% | 83.59% | 80.42 | 3.12% | 63.81 |
| Quadratic JEPA, d=4 | 1.00182 | 6.45% | 6.25% | 121.98 | 4.69% | 123.38 |
| Shuffled, d=4 | 1.00351 | 5.86% | 3.91% | 123.26 | 3.91% | 122.76 |
| Random frozen, d=4 | 1.00257 | 5.47% | 1.56% | 124.20 | 4.30% | 122.86 |
| Fixed moment predictor, d=4 | 1.00349 | 4.69% | 3.12% | 123.69 | 5.47% | 123.80 |

The table uses nominal alpha 0.05. At that setting the refined arm left 0.29 capped day against the flip oracle and 0.62 day with the weighted residual readout. Its flip gap was 3.73 days at alpha 0.025 and 8.35 days at alpha 0.01, with lower attained HOLD risk in both cases. The fitted-plane error, measured by the sine of the largest principal angle, fell from 0.130 for the historical product moment to 0.012 for the refined fit at 32,768 pairs. At alpha 0.05, flip TWIN useful alarm rates were 1.56% for the oracle and 0.78% for the refined arm.

At 32,768 pairs and `d=4`, the JEPA target representation retained the product (DEV target readout R² 0.999), and the context latent participation ratio was 3.92 out of 4. The context forecast gained 0.00039 QML per HOLD observation against zero correlation, versus 0.02981 for DIRECT at `d=4`. Under the flip CUSUM its conditional delay was 76.63 days among 8 useful hits out of 128. DIRECT at `d=2` averaged 47.58 days among 125 useful hits. The near-cap losses of the frozen controls persisted across both readouts. At 8,192 pairs, JEPA and SHUFFLED both selected epoch 1 in both latent dimensions. At 32,768 pairs and `d=4` both used 22 update epochs, with selected epochs 12 and 1, respectively.
