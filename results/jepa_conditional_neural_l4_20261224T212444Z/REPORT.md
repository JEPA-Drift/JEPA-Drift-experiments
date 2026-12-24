# L4 conditional neural exploration

Status **COMPLETE** on `explore/jepa-conditional-neural-20261224T212444Z-l4`, from `e83584b3263cd0ec2d0b51574e395b9a510fe285`.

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

## C2B sample efficiency at p=8

The world 0 cohorts are shared with C2A. TRAIN prefixes of 512, 2,048, 8,192 and 32,768 complete the learning curves for dimensions 2, 4 and 8 across the three CSVs. The two new jobs took 10.67 and 29.80 seconds. Repeated oracle policies and repeated fitted comparator policies matched exactly. [Small TRAIN prefixes](C2B_STRONG_P8_SMALL_WORLD0.csv) · [Large TRAIN prefixes, d=8](C2B_STRONG_P8_D8_WORLD0.csv)

The entries show capped days and observed HOLD risk for the flip CUSUM at nominal 0.05. Neural rows use `d=8`.

| TRAIN pairs | Moment refined | Moment product | Direct MLP | Quadratic JEPA | Shuffled |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 512 | 87.82 / 4.69% | 113.34 / 7.62% | 125.00 / 5.08% | 124.45 / 3.12% | 124.48 / 2.93% |
| 2,048 | 34.91 / 5.27% | 63.11 / 5.66% | 107.15 / 3.71% | 121.95 / 4.30% | 121.78 / 4.49% |
| 8,192 | 30.77 / 5.27% | 47.21 / 5.86% | 63.33 / 4.10% | 119.94 / 5.86% | 122.31 / 6.45% |
| 32,768 | 30.75 / 4.30% | 41.09 / 4.88% | 51.16 / 2.73% | 115.76 / 3.32% | 122.89 / 3.32% |

The refined fit reached 34.91 capped days and 98.44% useful recall with 2,048 pairs. Its fitted-plane error was 0.067, versus 0.392 at spectral initialization. With 512 pairs, its DEV QML was 1.01939 and its HOLD QML gain was −0.01438, despite 70.31% useful flip recall. At 32,768 pairs, `d=8` JEPA improved on SHUFFLED by 7.13 capped days at the same observed HOLD hit count, with recalls of 20.31% and 3.91%. Its HOLD QML gain was 0.00266 per observation, compared with 0.03109 for DIRECT. Context participation was 7.93 and target product readout R² was 0.9998. The `d=8` random frozen control reached 120.69 days and 10.94% recall at 4.10% HOLD risk. Those contrasts describe this one world and these common nominal thresholds.

## C2A weak nonlinear pilot

The weak law used J = 0.0471553397356, a fresh world and cohorts, and the same counts, architecture and four calibration levels as the strong pilot. All six cells completed in 45.86 seconds. With 32,768 TRAIN pairs and nominal 0.05, flip capped loss was 66.46 days for the oracle, 73.95 for the refined product, 81.53 for the historical product moment, and 98.62 for DIRECT at `d=2`. Their HOLD risks were respectively 5.86%, 5.47%, 7.81%, and 6.45%. The refined arm and oracle had nearly identical weighted-residual capped loss, 85.70 and 85.71 days, at 4.88% and 3.52% HOLD risk. For the quadratic JEPA, useful flip recall at `d=2` and `d=4` was 1.56% and 0% at 4.30% and 1.56% risk. The attained risks differ across arms and the weak and strong worlds have independent draws. [FAIR aggregates](C2A_WEAK_P8_WORLD0.csv)

## C2B sample efficiency with 24 nuisance coordinates

The paired p=32 cell retained the signal coordinates and outcome draws of strong world 0 and added 24 independent Gaussian coordinates. The fitted arms had access to all 32 coordinates. The historical ridge bank applies to p=8. The 16 cells at p=32 took 60.97 seconds, with all 696 policy rows checked. Oracle, static, and marginal-only policies agreed exactly across widths on the repeated cells. [FAIR aggregates](C2B_STRONG_P32_WORLD0.csv)

| TRAIN pairs | Refined flip capped days | Refined HOLD risk | Refined plane error | DIRECT d=8 capped days | JEPA d=8 capped days |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 512 | 124.84 | 4.88% | 1.000 | 124.52 | 125.00 |
| 2,048 | 95.09 | 6.64% | 0.591 | 124.98 | 124.20 |
| 8,192 | 36.19 | 5.08% | 0.094 | 111.37 | 124.66 |
| 32,768 | 32.61 | 4.30% | 0.028 | 61.64 | 123.98 |

At nominal 0.05 and 32,768 pairs, the refined arm came within 2.15 capped days of the flip oracle and within 3.61 days using the weighted residual. Its DEV sign agreement with the known generating function was 98.32%. DIRECT at `d=8` attained 78.93% sign agreement, 95.31% useful flip recall, and 4.88% HOLD risk. JEPA at `d=8` attained 52.03% sign agreement and 3.12% useful recall at 4.88% risk. On the weighted residual readout, JEPA and SHUFFLED each reached 3.91% recall at 3.12% HOLD risk. The refined optimizer returned a finite unconverged iterate at 512 pairs, where its fitted plane had maximal error and its HOLD QML gain was −0.26248. It converged at the three larger sizes. The same strong world underlies both widths.

The sample-efficiency figure shows the two widths at the four nested TRAIN sizes, with capped loss and observed HOLD risk on separate axes. [PNG](C2B_SAMPLE_EFFICIENCY.png) · [PDF](C2B_SAMPLE_EFFICIENCY.pdf)

## C2A additional strong nonlinear worlds

World 1 kept the strong two-axis law and drew new axes, cohorts and the corresponding world-keyed training seed. The run covered 32,768 TRAIN pairs at `d=2/4/8` and completed in 50.63 seconds. At nominal 0.05 the oracle and refined arm both had 2.34% HOLD risk and 100% useful flip recall, with capped losses of 28.24 and 28.09 days. DIRECT at `d=8` reached 43.88 capped days, 100% recall, and 1.95% risk. JEPA at `d=2` reached 64.86 days, 92.97% recall, and 3.71% risk, while SHUFFLED at the same dimension had 123.25 days, 4.69% recall, and 8.01% risk. The corresponding JEPA at `d=2` in strong world 0 reached 124.42 capped days and 1.56% recall. This spread indicates sensitivity to the joint draw of axes, cohorts, and initialization. [FAIR aggregates](C2A_STRONG_P8_WORLD1.csv)

World 2 used the same design with fresh streams and completed in 60.23 seconds. At nominal 0.05, refined and oracle flip losses were 26.45 and 26.43 days at identical 5.47% HOLD risk. DIRECT at `d=4` reached 43.39 days and 98.44% recall at 3.52% risk. JEPA at `d=8` reached 66.95 days and 90.63% recall at 5.86% risk, while the paired SHUFFLED arm reached 116.14 days and 20.31% recall at 3.71% risk. JEPA at `d=2` reached 89.09 days and 70.31% recall at 3.91% risk. Latent dimension therefore changed the result across worlds. [FAIR aggregates](C2A_STRONG_P8_WORLD2.csv)

## C2C four-axis sign product

The new p=8 strong world used four orthonormal hidden projections with the same conditional KL as C2A. Rotating Gaussian context to these directions gives four independent signs. Every moment through degree two with the sign product vanishes because at least two signs remain unpaired. The balanced product and independent rows preserve the outcome-only trajectory law through the flip. The degree-four comparator fits ridge regression on 330 normalized Hermite products, without hidden axes. The degree-four projection contains about 16.4% of the population variance of the sign product.

Across two TRAIN counts and `d=4/8`, all six cells and 336 policies passed. The run took 143.20 seconds, including 108.67 seconds for the comparator cells and 34.33 seconds for the neural cells. At 32,768 TRAIN pairs, the degree-four ridge fit took 1.89 seconds. [FAIR aggregates](C2C_STRONG_P8_WORLD0.csv)

| Arm at 32,768 TRAIN pairs | Flip HOLD risk | Flip useful recall | Flip capped days | Residual HOLD risk | Residual useful recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Oracle | 4.30% | 100.00% | 26.35 | 4.10% | 100.00% |
| Direct MLP, d=4 | 3.32% | 36.72% | 108.84 | 5.08% | 24.22% |
| Degree-four Hermite ridge | 4.49% | 12.50% | 118.46 | 2.34% | 11.72% |
| Moment product | 6.05% | 1.56% | 124.54 | 2.93% | 1.56% |
| Quadratic JEPA, d=4 | 5.27% | 0.00% | 125.00 | 4.88% | 0.00% |
| Quadratic JEPA, d=8 | 4.30% | 0.00% | 125.00 | 5.47% | 0.78% |

These are nominal alpha 0.05 readings. At 8,192 pairs, the Hermite comparator obtained 16.41% flip recall at 6.64% HOLD risk, while both DIRECT dimensions had zero recall. At 32,768 pairs, DIRECT at `d=4` had a HOLD QML gain of 0.00551 and the Hermite arm gained 0.00209. The quadratic JEPA remained near the shuffled and frozen controls. The large oracle gap persisted at the tested sizes.

## G3 physical-scale preconditioning

The new factor screen used a fresh synthetic Gaussian world, 600 FIT rows, 128 CAL bases, 256 HOLD bases, and 64 ALT bases with paired signs. The physical scale on the last coordinate doubled at day 126 after rotation. The sparse and diffuse cells shared 0.510826 nats of joint Gaussian KL. The RMS and MAD arms estimated each physical scale using the preceding 32 rows, used FIT for warm-up and a lower bound, then applied the residual projection fitted on transformed FIT rows. The raw arm scores physical-coordinate correlations. The CPU run took 23.69 seconds. [FAIR aggregates](G3_PRECONDITION.csv)

| Composite CAL at nominal 0.05 | CLEAN HOLD risk | SCALE HOLD risk | Diffuse CLEAN recall | Diffuse SCALE recall |
| --- | ---: | ---: | ---: | ---: |
| FIT residual correlation | 0.00% | 10.16% | 0.00% | 25.00% |
| Physical raw correlation | 2.73% | 2.73% | 6.25% | 6.25% |
| Predictable RMS before projection | 0.78% | 2.34% | 25.78% | 28.12% |
| Predictable MAD before projection | 4.30% | 7.03% | 14.06% | 17.97% |
| Privileged nuisance undo | 5.86% | 5.86% | 67.97% | 67.97% |

At the same nominal level, the CLEAN-only residual cutoff reached 100% risk on SCALE. With composite CAL, the RMS arm lowered SCALE risk to 2.34% and obtained 112.73 capped days on diffuse CLEAN. Sparse CLEAN and SCALE recalls for this arm were 10.16% and 14.06%. The nuisance-undo diagnostic knows the scaled coordinate, magnitude and onset. A fixed positive diagonal scale applied to a whole window about its centring reference preserves its correlations. A within-window scale change can alter them. These results concern the chosen physical frame and nuisance process.

## Closeout and NEXT

The campaign completed the strong and weak two-axis screens, the paired context-width study, the strong four-axis screen, and G3. The four-axis screen stayed at p=8. The wider two-axis screen stopped at p=32. The exploratory comparisons use common nominal calibration and observed HOLD risks. The refined comparator comes close to the oracle in the strong two-axis worlds with 32,768 TRAIN pairs. The quadratic JEPA sometimes learned the two-axis signal, with lower recall or higher capped loss than the tested direct MLPs at the reported operating points. Its learned target retained the product in several cells even when its context forecast was weak.

The focused suite passed 100 tests. Pyflakes passed on the changed Python files. The tests emitted one pandas round-trip precision deprecation warning and two G3 warnings from subtracting pre-start score sentinels. Both figure formats rendered from the public CSVs, and an overwrite attempt preserved their original bytes.

A follow-up can hold axes and all evaluation cohorts fixed while varying model initialization, then vary axes under the same seed schedule. This would separate two sources of the world-to-world JEPA spread. A four-axis follow-up can use a fitted smooth four-index comparator to measure how much of the remaining gap comes from the fixed degree-four approximation.
