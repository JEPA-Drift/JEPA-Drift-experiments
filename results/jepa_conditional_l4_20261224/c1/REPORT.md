# L4-C1 — A flip in observed-context dependence

## First screen

For the nonlinear law, the exact causal oracle reduced capped loss by 49.34 days relative to RBF ridge when both used the flip CUSUM at nominal 0.05. Their observed HOLD risks were 6.25% and 5.86%. The RBF model also left a clean DEV Gaussian quasi-likelihood gap of 0.02798 per observation. These are exploratory `COMMON_NOMINAL_ONLY` contrasts. [Nonlinear aggregates](NONLINEAR.csv)

| Law | Arm | Readout | DEV QML | HOLD risk | Recall | Capped days |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Nonlinear | Causal oracle | Flip CUSUM | 0.96681 | 6.25% | 96.88% | 30.34 |
| Nonlinear | Degree-2 ridge | Flip CUSUM | 1.00549 | 6.25% | 37.50% | 109.41 |
| Nonlinear | RBF ridge | Flip CUSUM | 0.99479 | 5.86% | 76.56% | 79.69 |
| Nonlinear | RBF ridge | Weighted residual rolling | 0.99479 | 2.73% | 78.12% | 69.45 |
| Nonlinear | Context-free bank | Product, angular and sign | | 3.91% | 0.00% | 125.00 |
| Linear | Causal oracle | Flip CUSUM | 0.96681 | 4.30% | 98.44% | 25.58 |
| Linear | Linear ridge | Flip CUSUM | 0.99020 | 7.03% | 98.44% | 46.50 |
| Linear | RBF ridge | Flip CUSUM | 0.98755 | 4.30% | 100.00% | 37.58 |
| Linear | Context-free bank | Product, angular and sign | | 5.47% | 0.00% | 125.00 |

The table uses fitted models with 8,192 null TRAIN rows. The CSVs retain all fitted sizes, both nominal levels, strict cutoffs, delays and paired no-flip ALT diagnostics. Each law uses nested TRAIN counts of 512, 2,048 and 8,192, 4,096 independent DEV observations, 128 CAL bases, 256 HOLD bases and 64 ALT bases. Roles use distinct seed streams. The two law cells share context and innovation draws. The nonlinear and linear runs took 2.93 and 3.11 seconds inside the Python runner. [Nonlinear aggregates](NONLINEAR.csv) · [Linear aggregates](LINEAR.csv)

For nonlinear RBF ridge with the flip CUSUM at nominal 0.05, growing TRAIN from 512 to 2,048 and 8,192 rows reduced DEV QML from 1.01748 to 1.00810 and 0.99479. Useful recall rose from 0% to 46.88% and 76.56% while HOLD risk rose from 2.34% to 4.69% and 5.86%. [Nonlinear aggregates](NONLINEAR.csv)

## Generator and evaluation

The preceding observed context has eight independent standard-normal coordinates. The announced residual pair is drawn from a zero-mean bivariate Gaussian conditional on that context. Its correlation is 0.316817 times a balanced sign in the linear law and a product of two orthogonal projections' signs in the nonlinear law. At day 126 the conditional correlation flips. Each outcome marginal and the unconditional one-day joint distribution of the residual pair are invariant. The joint law of context and outcomes changes. For the nonlinear ALT paths, the empirical mean of the unconditional product was 0.00093 before the break and −0.00843 after it. The empirical product with the null context sign moved from 0.31193 to −0.31379. Both signed conditional Gaussian KL values are 0.223144 nats.

Ridge fits predict the observed product using context only. EWMA uses strictly lagged products. The oracle uses the conditional null mapping and the declared flip family. The fitted flip CUSUM uses the same formula with a bounded estimate of the null correlation. The common weighted residual readout uses the same predictable weights and Gaussian variance formula for every forecast. The weighted and context-free rolling scores can use trailing history before day 65, with their first possible alarms on day 65. The CUSUM starts accumulating on day 65. Thresholds use strict CAL path maxima through day 375. Risk uses independent HOLD through day 375, recall uses the first hit in days 126–250, and loss is capped at 125 days. Lower cutoffs can move a useful hit before onset, so useful recall need not increase monotonically as the cutoff decreases. [Nonlinear aggregates](NONLINEAR.csv) · [Linear aggregates](LINEAR.csv)

## Moment-based control on new cohorts

The first screen motivated a structured predictor fitted using observed TRAIN products. Both laws were given both guides. The first three quarters of TRAIN estimated a linear product-weighted context moment and a product-weighted second moment. The nonlinear guide takes the sign of the difference between squared projections onto the two extreme eigenvectors. The final quarter estimates each guide's signed amplitude. No guide was selected using HOLD or ALT. This follow-up uses fresh seed streams relative to the first screen and matched draws between its two laws. [Nonlinear moment aggregates](MOMENTS_NONLINEAR.csv) · [Linear moment aggregates](MOMENTS_LINEAR.csv)

| Law, 8,192 TRAIN rows | Flip-CUSUM arm | DEV QML | HOLD risk | Recall | Capped days |
| --- | --- | ---: | ---: | ---: | ---: |
| Nonlinear | Causal oracle | 0.95710 | 4.69% | 100.00% | 27.64 |
| Nonlinear | Product moment | 0.97896 | 4.30% | 98.44% | 50.12 |
| Nonlinear | RBF ridge | 0.99342 | 6.25% | 54.69% | 98.53 |
| Linear | Causal oracle | 0.95710 | 7.42% | 93.75% | 33.38 |
| Linear | Linear moment | 0.96753 | 2.34% | 100.00% | 43.72 |
| Linear | RBF ridge | 0.98369 | 7.03% | 98.44% | 45.59 |

The product moment closed much of the nonlinear RBF gap while leaving 22.48 capped days against the oracle at nearby observed risks. The linear result shows an appreciably lower attained risk for the moment arm. It remains a common-nominal reading. The retained estimates use the same cohort counts as the first screen and nominal 0.05. The nonlinear and linear runs took 3.01 and 3.09 seconds inside the runner. [Nonlinear moment aggregates](MOMENTS_NONLINEAR.csv) · [Linear moment aggregates](MOMENTS_LINEAR.csv)

A separate nonlinear sensitivity run used nested 8,192 and 32,768 TRAIN rows and fresh DEV, CAL, HOLD and ALT. Within this run, product-moment DEV QML improved from 0.96667 to 0.95300. At nominal 0.05, capped loss moved from 53.08 to 41.17 days and HOLD risk from 6.25% to 2.34%. The oracle achieved 30.59 days at 1.56% HOLD risk and QML 0.93814. The remaining 10.58-day gap and the predictive gap make the nonlinear law an informative candidate for the conditional neural comparison. The sensitivity run took 3.31 seconds inside the runner. [Training-size sensitivity](MOMENTS_TRAIN_SENSITIVITY.csv)

## Neural environment

The GPU is an NVIDIA L4. The existing historical environment imports Torch `2.6.0+cu124` and sees CUDA 12.4. The project-pinned conda-forge Torch `2.14.1` prefix is absent on this host. C2 stopped at environment qualification. The NumPy screens and training-size sensitivity completed.
