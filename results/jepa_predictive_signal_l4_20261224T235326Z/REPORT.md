# L4 predictive signal, readout, and transfer

This exploratory synthetic campaign starts from `444ff902a50e4432da835b004c68652e07ea682f`. The parent two-index matched estimator approached its oracle. Its quadratic JEPA trailed DIRECT and reached 125 capped days on the strong four-index screen at nominal 0.05 for the reported dimensions. [Parent report](../jepa_conditional_neural_l4_20261224T212444Z/REPORT.md)

Claude Code reported `claude-opus-5-6` for all nine source missions. Numerical work uses the isolated historical runtime with Python 3.12.9, NumPy 2.4.4, Torch 2.6.0+cu124, CUDA 12.4, and an NVIDIA L4. This is the campaign-specific exploratory runtime exception.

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

## N2 scalar predictive objectives

The scalar objective screen uses two fresh strong p8 worlds, dimensions 1 and 2, and N1 initialization streams 0 and 1 with shared order key 0. Each neural fit sees 8,192 TRAIN pairs and takes 480 updates. DEV selects the deployed forecast checkpoint. The common network uses 418 or 483 fitted parameters, with the learned target and decoder adding 163 for the JEPA arm. The bounded target uses the a-priori transformation `tanh(0.3 P)`, followed by a TRAIN-only product calibration. The learned target uses a stopped scalar prediction, product reconstruction and a target variance hinge. Context variance and covariance regularization are explicit in the arm names and definitions.

The L4 run took 52 seconds and produced 52 forecasts, 416 policies and 576 paired summaries. The monitoring banks use the same sizes as N1. At nominal 0.05 the table averages eight neural cells per arm and two worlds per reference. [Forecasts, policies, fit records and paired base contrasts](N2_STRONG_P8_T8192.csv)

| Arm | DEV QML gain | HOLD QML gain | Flip HOLD risk | Flip useful recall | Flip capped days |
| --- | ---: | ---: | ---: | ---: | ---: |
| Oracle | 0.05005 | 0.05308 | 6.74% | 98.44% | 27.37 |
| Matched two-index product | 0.04636 | 0.05021 | 4.88% | 99.22% | 28.80 |
| Direct QML | 0.02683 | 0.02763 | 6.35% | 94.92% | 49.30 |
| Direct product MSE | 0.02791 | 0.02886 | 5.91% | 96.19% | 47.18 |
| Fixed product, context penalty off | 0.02312 | 0.02365 | 5.20% | 92.29% | 58.58 |
| Fixed product, context penalty on | 0.00755 | 0.00731 | 5.52% | 39.45% | 98.08 |
| Fixed bounded product | 0.00794 | 0.00767 | 4.79% | 38.48% | 99.20 |
| Predictable JEPA | 0.01114 | 0.01111 | 5.57% | 63.77% | 85.41 |

Turning on the context variance and covariance penalties increased the fixed-product mean flip loss by 39.49 days across these matched fits. The learned scalar improved on the regularized fixed-product arm by 12.67 capped days in the paired ALT contrast and trailed Direct QML by 36.11 days. Each contrast uses 128 common ALT bases per cell and each QML contrast uses 512 common HOLD bases. The residual monitor yields 89.00 days for the learned scalar, 54.86 for unregularized fixed product and 52.94 for Direct QML, at observed HOLD risks 4.22%, 5.69%, and 5.98%. The learned scalar reconstructs the DEV product at mean R² 0.99898 and has mean DEV latent prediction R² 0.02146. The single-task scalar screen closes here and the transfer experiment retains equally informed direct and fixed-target controls.

## N3 four-index structured comparator

The CPU screen fits the same four-factor product form in the leading four-plane of the TRAIN product-weighted fourth Hermite tensor and from one random full-context start. A privileged reference fits within the true four-plane using four starts, with neither axis identities nor true amplitude supplied. The tensor fit also uses four starts. Each start fits on TRAIN and DEV selects the lowest QML start. The generic MLP, degree-four Hermite ridge and causal oracle provide references. One fresh p8 world and the parent C2C world use TRAIN 8,192 and 32,768 and the N1-sized evaluation banks. CPU runner time was 264 seconds. All 36 structured starts reached the optimizer's convergence criterion. [Fresh world](N3_STRONG_P8_FRESH0.csv), [historical diagnostic](N3_STRONG_P8_HISTORICAL0.csv)

| Arm at 32,768 TRAIN | Fresh HOLD QML gain | Fresh flip days and risk | Parent HOLD QML gain | Parent flip days and risk |
| --- | ---: | ---: | ---: | ---: |
| Oracle | 0.05169 | 26.74 / 4.30% | 0.05243 | 26.35 / 4.30% |
| Random full-context product | 0.04975 | 26.92 / 4.10% | 0.05029 | 27.48 / 5.08% |
| True-plane product | 0.04953 | 27.53 / 4.10% | 0.05040 | 28.13 / 4.30% |
| Estimated tensor-plane product | 0.03066 | 44.93 / 6.64% | 0.02816 | 42.61 / 5.27% |
| Degree-four Hermite ridge | 0.00227 | 117.67 / 3.52% | 0.00209 | 118.46 / 4.49% |
| Direct MLP | −0.00043 | 125.00 / 5.27% | 0.00551 | 108.84 / 3.32% |

These are nominal 0.05 flip policies. At TRAIN 32,768 the random-start arm achieves 100% useful flip recall in both worlds and the estimated-plane arm achieves 98.44%. The latter's largest offline principal angles to the true plane are 12.79° and 14.01°. At TRAIN 8,192 those angles rise to 32.72° and 38.94°. The true-plane arm still reaches 27.85 and 27.75 capped days at 3.32% and 4.49% observed risk, while the two estimated-plane fits take 86.05 and 110.16 days at 6.84% and 4.49%. This comparison implicates finite-sample plane estimation. With one full-context start at 8,192, loss is 28.27 days in the fresh world and 119.87 days in the parent world at 4.30% and 3.91% observed risk. That variation leaves the small-sample optimization question open. At 32,768 the structural prior closes most of the gap in both tested worlds.

## T1 held-out pair transfer

The p32 pilot draws four orthonormal hidden directions. Auxiliary PRETRAIN and AUX_DEV see the five sign-pair tasks other than `(3,4)`, with independent Gaussian pair innovations conditional on context. The held-out task uses its own TRAIN, DEV, CAL, HOLD and ALT/TWIN cohorts. Only its correlation flips on ALT starting at day 126, with conditional KL 0.2231435513142. The analytic moment plane uses 8,192 auxiliary contexts with five observed outcomes per context. Every target probe uses the same nested target TRAIN prefixes. The analytic pilot ran for 46 seconds on CPU and completed 25 forecasts, 200 policies and 594 paired contrasts. [Analytical pilot](T1A_P32_WORLD0_A8192.csv)

| Target TRAIN pairs | Pooled quadratic HOLD QML gain | Pooled flip risk / recall / loss | Raw quadratic HOLD QML gain | Raw flip risk / recall / loss |
| ---: | ---: | ---: | ---: | ---: |
| 128 | −0.02513 | 5.86% / 2.34% / 124.10 d | −0.03147 | 4.30% / 0.00% / 125.00 d |
| 512 | 0.00222 | 5.08% / 24.22% / 116.32 d | −0.00055 | 4.49% / 0.00% / 125.00 d |
| 2,048 | 0.01330 | 5.86% / 76.56% / 84.82 d | 0.00186 | 4.10% / 10.16% / 120.40 d |

These are nominal 0.05 flip policies. At 2,048 pairs the paired loss contrast is −35.58 days across 128 ALT bases, with mean HOLD risk higher by 1.76 percentage points across 512 HOLD bases. Under the residual monitor at that size, pooled and raw quadratic probes take 77.44 and 122.30 days, at 3.32% and 3.52% observed risk. The pooled plane has offline largest principal-angle sine 0.327 and minimum held-out-axis reconstruction R² 0.904. PCA, random projections, and the pooled linear probe have zero useful flip recall at 2,048 pairs. The pooled quadratic probe uses 15 coefficients including its intercept. The raw quadratic probe uses 561. This pilot establishes an analytical comparison for the neural transfer arms.

### Neural transfer on two fresh worlds

The four pretrained arms share the same 8,192 auxiliary contexts, five pairs per context, four-dimensional encoder, initialization within world, batch order and 3,200 updates each. The model seeds are 1973020784 in world 0 and 1246251255 in world 1. Auxiliary DEV selects pretraining epochs by deployed auxiliary QML. Target probe fitting begins after the representations are frozen and uses only the declared target TRAIN prefix and target DEV selection. The target-only MLP takes 200, 800 and 3,200 updates at the three budgets with its own target DEV checkpoint. The two full runs took 160 seconds and completed 104 forecasts, 832 policies and 5,940 paired comparisons. World 0 analytical and oracle forecast and policy metrics match the T1A pilot. [World 0](T1B_P32_WORLD0_A8192.csv), [world 1](T1B_P32_WORLD1_A8192.csv), [pilot figure PDF](T1_TRANSFER_P32_WORLD0.pdf), [PNG](T1_TRANSFER_P32_WORLD0.png)

| Arm and probe at target TRAIN 2,048 | World 0 HOLD QML gain | World 0 flip risk / recall / loss | World 1 HOLD QML gain | World 1 flip risk / recall / loss |
| --- | ---: | ---: | ---: | ---: |
| Pooled plane, quadratic | 0.01330 | 5.86% / 76.56% / 84.82 d | 0.01204 | 5.66% / 80.47% / 79.91 d |
| Raw context, quadratic | 0.00186 | 4.10% / 10.16% / 120.40 d | 0.00189 | 5.27% / 7.81% / 122.92 d |
| Multitask direct QML, quadratic | −0.00045 | 4.30% / 0.00% / 125.00 d | −0.00051 | 6.64% / 0.78% / 124.62 d |
| Fixed multitask product, quadratic | −0.00045 | 4.49% / 0.00% / 125.00 d | −0.00013 | 5.27% / 1.56% / 124.54 d |
| Learned multitask JEPA, quadratic | −0.00046 | 5.27% / 0.00% / 125.00 d | −0.00013 | 7.23% / 1.56% / 124.05 d |
| Shuffled multitask JEPA, quadratic | −0.00044 | 3.91% / 0.00% / 125.00 d | −0.00012 | 5.27% / 1.56% / 124.10 d |
| Target-only MLP | −0.00879 | 3.52% / 2.34% / 123.16 d | −0.00852 | 5.86% / 2.34% / 123.45 d |

These are nominal 0.05 flip policies. The pooled quadratic probe improves on raw-context ridge at 512 and 2,048 pairs in both worlds. At 128 pairs the two worlds differ materially. Under the residual monitor at 2,048 pairs, the pooled quadratic probe takes 77.44 and 82.62 days at 3.32% and 3.91% observed risk. The paired learned-JEPA contrast against the pooled quadratic probe in world 0 is +40.18 capped flip days at 2,048 pairs. Both worlds put the four neural representations near baseline at all three target budgets. At 2,048 pairs all of their linear probes also have negative HOLD QML gain.

Auxiliary DEV forecasting gains for multitask direct QML are 0.00107 and 0.00336. The learned JEPA's gains are −0.00048 and −0.00106, with effective auxiliary forecast ranks of 2.22 and 2.65. The observed pooled-plane benefit supports transfer with a structural prior in these worlds. The tested neural pretraining arms show no transfer gain on these cohorts.

## G3 physical nuisance timing

The final CPU screen uses a fresh 20-coordinate Gaussian factor world and a 1.5× scale on the last physical coordinate after mixing. Three strata share latent bases and use clean data or nuisance onset at day 1 or 126. The covariance target changes at day 126 in the same latent coordinates as in the parent protocol. Sparse and diffuse targets each carry 0.510826 nats of Gaussian KL. FIT uses 600 clean rows. The CAL threshold is the maximum of the three strict stratum boundaries from 128 CAL bases per stratum. HOLD has 256 bases per stratum, and each target family uses 64 ALT bases with two signs per base. The runner took 19.43 seconds and saved 48 risk rows, 96 target policies and 240 paired contrasts. [G3 nuisance aggregates](G3_PHYSICAL_NUISANCE.csv)

| Arm at nominal 0.05 | CLEAN HOLD risk / diffuse recall / loss | Day-1 HOLD risk / diffuse recall / loss | Day-126 HOLD risk / diffuse recall / loss |
| --- | ---: | ---: | ---: |
| Frozen residual reference | 0.00% / 0.00% / 125.00 d | 9.77% / 33.59% / 107.10 d | 7.03% / 35.94% / 106.75 d |
| Physical raw correlation | 3.91% / 5.47% / 122.81 d | 4.30% / 4.69% / 123.32 d | 4.30% / 5.47% / 122.80 d |
| Causal RMS before projection | 3.13% / 54.69% / 98.53 d | 3.13% / 54.69% / 98.52 d | 3.13% / 52.34% / 100.68 d |
| Causal RMS after projection | 0.00% / 2.34% / 124.33 d | 9.77% / 35.16% / 107.41 d | 7.03% / 38.28% / 106.57 d |

RMS-before uses the previous 32 physical rows and fits its projection on transformed FIT. RMS-after uses the frozen residual map and its own residual-coordinate RMS. With diffuse ALT the paired loss for RMS-after minus RMS-before is 25.80 days on CLEAN, 8.89 for nuisance from day 1 and 5.89 from day 126, averaging the two signs within each base. The sparse recall for RMS-before is 26.56%, 25.78% and 26.56%. The risks and loss comparisons describe this single factor world and its three declared strata.

## Verification

The final focused synthetic suite passed 68 tests. Two adjacent parent tests warn when subtracting pre-start score sentinels. Pyflakes passed on the changed Python files. The figure refused an overwrite and retained both original hashes. The campaign completed its admitted numerical cells and obtained all results before a quota wake-up was needed.

## Decisions

[Mission status and decisions](NEXT.md)
