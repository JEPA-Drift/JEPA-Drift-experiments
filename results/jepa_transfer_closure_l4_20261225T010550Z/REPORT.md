# L4 parity transfer and masked tabular prediction

This exploratory campaign starts from the published commit `84be658dc0f9889cfbef4fbdbd11bb995fdbdd40`. T2 uses the two published T1 worlds as mechanism diagnostics. The parent results remain the references for single-task readouts, objective sensitivity, the four-index family and the historical neural transfer screen. [Parent report](../jepa_predictive_signal_l4_20261224T235326Z/REPORT.md)

Structured auxiliary forecasts transfer on the four tested parity worlds. The larger neural diagnostic recovers useful auxiliary prediction for JEPA and retains a paired target monitoring deficit against equal-start DIRECT and fixed MSE. The masked-column objective remains open because the authorized BAF FIT source was unavailable. [Decision table](NEXT.md)

The campaign reuses the read-only L4 environment with Python 3.12.9, NumPy 2.4.4 and Torch 2.6.0+cu124. This is an exploratory runtime exception. Code authorship requires an effective `claude-opus-5-6` receipt and a code-only snapshot restricted to Read, Grep and Glob. [Execution status](STATUS.md)

## T2 transfer controls

In each auxiliary task, the conditional mean of the observed product is \(\rho s_i s_j\). Rotating to the hidden orthonormal basis, independence and sign symmetry retain only the two cross terms with expectation \(E|G_i|E|G_j|=2/\pi\). Thus \(H_{ij}=E[Y_{i1}Y_{i2}(CC^\top-I)]=(2\rho/\pi)(a_i a_j^\top+a_j a_i^\top)\). The sum of \(H_{ij}H_{ij}^\top\) weights the four axes by degrees \((3,3,2,2)\), identifying their plane in the population. The marginal law of \(C\) is the same for every orientation. The graph identity \(h_{34}=h_{13}h_{14}=h_{23}h_{24}\) gives a form-known comparator based on predicted auxiliary correlations.

Auxiliary QML gain is measured against a zero correlation forecast, using independent auxiliary test pairs. The population oracle gain per pair at the declared strength is 0.0528875 nats. The conditional KL for the on-path correlation flip is 0.2231435513142 nats. For target monitoring, the common clock has 375 days, first scoring day 65, onset day 126 and useful first hits on days 126–250 inclusive. Early, late and absent first hits cost 125 days. Thresholds use CAL. HOLD shows attained risk and ALT supplies paired first-hit loss. The common nominal level leaves population risk comparisons unresolved.

T2A fits a quadratic head per edge in the pooled moment plane and a two-index matched head per edge. Each matched head is fitted in the pooled plane and in the full context on PRETRAIN. AUX_DEV selects its space by QML and selects the pooled quadratic penalty. The independent AUX_TEST has 4,096 contexts. The zero-target-label graph arm divides the mean of the two product paths by an amplitude fitted from auxiliary PRETRAIN outcomes. Its matched reference with label access fits one no-intercept scale on target TRAIN. Both arms use target CAL for the monitoring cutoff. The replay of the four T1 anchor representations supplies paired base contrasts directly. All 96 corresponding nominal 0.05 policies matched the published risk, recall, loss and cutoff exactly across worlds 0 and 1.

At 8,192 auxiliary contexts, matched edges gained 0.03691 and 0.03911 nats on AUX_TEST in worlds 0 and 1. Their minimum edge gains were 0.03068 and 0.03542, with effective forecast ranks 4.98 and 4.79. The pooled quadratic heads gained 0.01472 and 0.01354 on average. The table gives nominal 0.05 flip policies at target TRAIN 2,048, except for the zero-label and oracle rows. [World 0 aggregate](T2A_P32_WORLD0_A8192.csv) · [World 1 aggregate](T2A_P32_WORLD1_A8192.csv)

| Target arm | World 0 HOLD risk / recall / loss | World 1 HOLD risk / recall / loss |
| --- | --- | --- |
| Oracle | 5.47% / 99.22% / 27.93 d | 4.10% / 99.22% / 27.64 d |
| Raw context quadratic | 4.10% / 10.16% / 120.40 d | 5.27% / 7.81% / 122.92 d |
| Pooled plane quadratic | 5.86% / 76.56% / 84.82 d | 5.66% / 80.47% / 79.91 d |
| Target-only matched product | 3.13% / 4.69% / 123.30 d | 4.30% / 0.00% / 125.00 d |
| Pooled five-forecast quadratic | 7.42% / 6.25% / 121.42 d | 4.30% / 34.38% / 110.13 d |
| Matched five-forecast quadratic | 3.91% / 96.88% / 50.61 d | 1.76% / 96.88% / 53.18 d |
| Matched graph, one TRAIN scale | 7.23% / 97.66% / 36.46 d | 2.34% / 100% / 39.27 d |
| Matched graph, zero target labels | 7.23% / 97.66% / 36.66 d | 2.15% / 100% / 39.39 d |

At 2,048 labels the quadratic probe on the five matched forecasts reduced paired flip loss against the pooled plane quadratic by 34.21 and 26.73 days over 128 common ALT bases per world. At 128 labels its losses were 121.64 and 66.58 days, compared with 124.10 and 117.11 days for the pooled plane. The low-label gain varied by world. Under the residual monitor at 2,048 labels the matched forecast probe takes 51.11 and 48.77 days, at 5.27% and 3.71% risk. The zero-target-label graph arm takes 40.16 and 40.20 days at 5.47% and 3.13% risk. The auxiliary heads and graph composition use known product structure and edges, respectively.

### Analytical follow-up

The 32,768 auxiliary prefix retains the two historical worlds and every target cohort. Its oracle, raw context, random and target-only matched anchor metrics are identical across prefixes in 64 policies. The 8,192 auxiliary runs on worlds 101 and 102 supply independent realizations of the same law. All four follow-up cells carry the same target budgets and 4,096 independent AUX_TEST contexts. The first-hit entries are for nominal 0.05 flip policies. [World 0 A32768](T2A_P32_WORLD0_A32768.csv) · [World 1 A32768](T2A_P32_WORLD1_A32768.csv) · [World 101 A8192](T2A_P32_WORLD101_A8192.csv) · [World 102 A8192](T2A_P32_WORLD102_A8192.csv)

| World / auxiliary contexts | Matched AUX_TEST gain | Matched forecast quadratic at 2,048 labels, HOLD risk / recall / loss | Matched graph, zero target labels, HOLD risk / recall / loss |
| --- | ---: | --- | --- |
| 0 / 32,768 | 0.05124 | 4.30% / 98.44% / 35.75 d | 5.47% / 100% / 27.19 d |
| 1 / 32,768 | 0.05032 | 3.52% / 98.44% / 30.90 d | 2.93% / 99.22% / 30.76 d |
| 101 / 8,192 | 0.03543 | 4.69% / 96.88% / 47.67 d | 3.13% / 98.44% / 40.08 d |
| 102 / 8,192 | 0.03765 | 2.73% / 96.88% / 48.85 d | 3.13% / 100% / 40.66 d |

Across those four cells, the quadratic probe on matched forecasts reduces paired loss against the pooled plane quadratic by 41.03, 47.75, 39.46 and 44.38 days, respectively. The pooled baseline risks are 4.69%, 4.30%, 3.91% and 3.91%. The larger historical prefix reduces the worst individual matched edge plane error from 0.190 and 0.267 to 0.036 and 0.033. Pooled quadratic auxiliary head gains stay below 0.016 in all six cells. T2A shows that learning the available auxiliary tasks can support transfer under the known two-index form. Graph composition adds a stronger form-known reference, and its risk remains a finite-cohort quantity even where loss approaches the oracle.

## T2B matched neural bottleneck

The four A8192 cells use worlds 0 and 1, two initialization keys and one shared batch-order key. The 32-to-4 linear bottleneck and common quadratic-feature GELU head train for 40 epochs, 1,280 updates per fit. Auxiliary DEV selects one checkpoint before the independent test and target cohorts open. DIRECT and fixed MSE train 773 parameters with a trainable plane and 645 with a frozen plane. JEPA adds a stopped-target reconstruction branch and decoder, giving 1,160 or 1,032 trainable parameters and 803 deployed forecast parameters. Context regularization is off. Linear and quadratic target probes fit 5 and 15 parameters on z4 and 6 and 21 on the five bounded forecasts. Counts match within each probe input. The 36 fits completed without failure in 151.48 seconds of aggregate runner time. [World 0 init 0](T2B_P32_WORLD0_INIT0_A8192.csv) · [World 0 init 1](T2B_P32_WORLD0_INIT1_A8192.csv) · [World 1 init 0](T2B_P32_WORLD1_INIT0_A8192.csv) · [World 1 init 1](T2B_P32_WORLD1_INIT1_A8192.csv)

The table gives mean independent auxiliary gain and target flip policies across the four world–initialization cells at target TRAIN 2,048 and nominal 0.05. Every frozen-plane z4 policy equals the pooled plane anchor on the evaluated metrics.

| Auxiliary start and objective | AUX_TEST QML gain | z4 quadratic, risk / recall / loss | Forecast quadratic, risk / recall / loss |
| --- | ---: | --- | --- |
| Random, DIRECT QML | 0.01499 | 4.30% / 45.90% / 99.91 d | 5.03% / 22.85% / 114.02 d |
| Random, fixed MSE | 0.00589 | 5.03% / 55.86% / 96.24 d | 5.22% / 27.54% / 112.37 d |
| Random, JEPA | −0.00035 | 4.88% / 29.30% / 112.18 d | 5.62% / 16.41% / 118.80 d |
| Pooled, DIRECT QML | 0.02365 | 5.62% / 85.55% / 75.53 d | 4.10% / 61.33% / 94.77 d |
| Pooled, fixed MSE | 0.00648 | 5.76% / 83.98% / 78.26 d | 4.98% / 51.17% / 100.07 d |
| Pooled, JEPA | 0.00294 | 5.66% / 80.27% / 80.38 d | 5.76% / 49.02% / 100.14 d |
| Pooled frozen, DIRECT QML | 0.02095 | 5.76% / 78.52% / 82.37 d | 5.13% / 49.80% / 101.70 d |
| Pooled frozen, fixed MSE | 0.00677 | 5.76% / 78.52% / 82.37 d | 5.71% / 37.11% / 107.97 d |
| Pooled frozen, JEPA | 0.00680 | 5.76% / 78.52% / 82.37 d | 5.03% / 42.38% / 105.30 d |
| Untouched random | — | 4.54% / 0.59% / 124.84 d | — |

Warm-start DIRECT gains are 0.02295–0.02435 on AUX_TEST. Its z4 probe lowers paired flip loss against the pooled plane by 5.35–7.98 days in all four fits, with pooled risk 5.86% and 5.66% in the two worlds and mean DIRECT risks 6.05% and 5.18%. It also takes 4.85 fewer days on average than equal-start JEPA with the same z4 probe. The warm-start DIRECT forecast probe takes 94.77 days, trailing the matched auxiliary forecast probe at 50.61 and 53.18 days. Warm-start JEPA independent gain stays below 0.009 in all four trainable-plane fits. The persistent DIRECT auxiliary gain and its z4 transfer justify one fixed A32768 diagnostic at world 0 and initialization 0, on the four predetermined warm/frozen arms and with the epoch schedule fixed.

### A32768 diagnostic and neural decision

The single larger cell uses 5,120 updates per fit over the same 40 epochs. It completes in 49.06 seconds with no fit failures, and holds the target cohorts and auxiliary test fixed. The pooled anchor agrees exactly with its T2A counterpart. The following policies use target TRAIN 2,048 and nominal 0.05. [World 0 init 0 A32768](T2B_P32_WORLD0_INIT0_A32768.csv)

| Auxiliary objective | Mean AUX_TEST gain at A8192 → A32768 | A32768 z4 quadratic, risk / recall / loss | A32768 forecast quadratic, risk / recall / loss |
| --- | ---: | --- | --- |
| Pooled DIRECT QML | 0.02368 → 0.03719 | 5.27% / 85.16% / 76.38 d | 4.69% / 95.31% / 62.44 d |
| Pooled fixed MSE | 0.00088 → 0.03252 | 6.25% / 85.94% / 74.23 d | 2.93% / 89.06% / 70.66 d |
| Pooled JEPA | 0.00222 → 0.03052 | 5.08% / 85.94% / 76.25 d | 5.66% / 64.84% / 98.40 d |
| Pooled frozen DIRECT QML | 0.02271 → 0.03565 | 4.69% / 84.38% / 76.78 d | 3.13% / 89.06% / 71.90 d |

The larger prefix brings the learned JEPA forecasts above 0.02 nats on AUX_TEST, with positive gain on each edge. Their target quadratic probe still takes 35.96 more capped days than same-start DIRECT and 27.74 more than same-start fixed MSE on the 128 paired ALT bases. The z4 JEPA and DIRECT losses differ by 0.13 days in this cell, and the pooled-only anchor takes 76.78 days. The strongest neural forecast probe takes 62.44 days at 4.69% risk. On the same target cohorts, the matched analytical forecast probe takes 35.75 days at 4.30%, and form-known composition takes 27.19 days at 5.47%. These readings separate useful auxiliary prediction from successful transfer through the tested readout. T2 closes with no JEPA-specific gain over the equally informed controls.

## G3 physical nuisance order

The new Gaussian factor world randomizes the scaled physical coordinate independently of the latent target support, with one coordinate shared across nuisance strata, target families and ALT signs per base. Scale is 1.5× from day 1 or day 126 after factor mixing. RMS uses the preceding 32 observations and a FIT warm-up. The sparse and diffuse targets have identical Gaussian KL of 0.510826 nats in the latent frame. FIT has 600 clean rows, CAL 128 bases and HOLD 256 bases per stratum, and each target family uses 64 ALT bases with two signs. Each arm uses the maximum of the three strict stratum CAL boundaries. The privileged undo arm knows the physical coordinate, multiplier and onset, and uses the same FIT residual score after undo. [Gaussian aggregate](G3_RANDOM_PHYSICAL_NUISANCE.csv)

| Arm, nominal 0.05 | Clean HOLD risk / diffuse recall / loss | Day-1 HOLD risk / diffuse recall / loss | Day-126 HOLD risk / diffuse recall / loss |
| --- | --- | --- | --- |
| FIT residual | 0.00% / 0.00% / 125.00 d | 3.91% / 27.34% / 112.17 d | 1.56% / 25.78% / 114.20 d |
| Physical raw | 8.20% / 17.19% / 116.41 d | 8.20% / 17.19% / 116.41 d | 8.20% / 17.19% / 116.87 d |
| RMS before projection | 7.03% / 50.00% / 99.02 d | 7.03% / 50.00% / 99.02 d | 7.03% / 50.00% / 97.73 d |
| RMS after projection | 0.00% / 0.00% / 125.00 d | 2.73% / 23.44% / 113.45 d | 1.17% / 21.88% / 115.05 d |
| Privileged undo | 5.86% / 60.16% / 94.83 d | 5.86% / 60.16% / 94.83 d | 5.86% / 60.16% / 94.83 d |

On diffuse ALT, RMS-after minus RMS-before gives 25.98, 14.43 and 17.33 capped days over the 64 paired bases per stratum. RMS-before has higher observed HOLD risk in every stratum. For the sparse target, RMS-before recalls 24.22%, 24.22% and 25.00%, and RMS-after 2.34%, 13.28% and 13.28%. The previous fixed-coordinate Gaussian world had lower nuisance risk with RMS-before than RMS-after. The new randomized-coordinate world preserves the descriptive diffuse loss ordering and reverses the nuisance risk ordering. The comparison supports a setting-dependent tradeoff. [Previous fixed-coordinate G3](../jepa_predictive_signal_l4_20261224T235326Z/REPORT.md#g3-physical-nuisance-timing)

### GARCH-t7 diagnostic

The diagnostic uses the same physical mixing and separate coordinate-wise GARCH(1,1)-t7 draws with parameters 0.05 and 0.90. The covariance map acts on standardized latent innovations from onset, with the underlying scale path held fixed. The 0.510826 nat budget is a Gaussian reference for that map. The privileged state arm removes the known physical nuisance, inverts mixing and divides by the true predictable scales, scoring 19 residual axes with its standardized clean FIT reference. Deployable arms use physical observations. [GARCH-t7 aggregate](G3_RANDOM_PHYSICAL_NUISANCE_GARCH_T7.csv)

| Arm, nominal 0.05 | Clean HOLD risk / diffuse recall / loss | Day-1 HOLD risk / diffuse recall / loss | Day-126 HOLD risk / diffuse recall / loss |
| --- | --- | --- | --- |
| FIT residual | 3.52% / 3.91% / 123.66 d | 8.98% / 11.72% / 121.06 d | 6.25% / 11.72% / 121.08 d |
| Physical raw | 4.30% / 0.00% / 125.00 d | 4.30% / 0.00% / 125.00 d | 4.30% / 0.00% / 125.00 d |
| RMS before projection | 5.47% / 5.47% / 123.00 d | 5.47% / 5.47% / 123.00 d | 5.47% / 5.47% / 123.00 d |
| RMS after projection | 3.52% / 3.13% / 124.17 d | 9.77% / 11.72% / 121.71 d | 6.25% / 11.72% / 121.80 d |
| Privileged state arm | 0.39% / 60.94% / 94.17 d | 0.39% / 60.94% / 94.17 d | 0.39% / 60.94% / 94.17 d |

RMS-after minus RMS-before diffuse loss is +1.17, −1.29 and −1.20 capped days over 64 paired bases per stratum. This background shows a much smaller loss difference between the deployable RMS orders. The state arm is a privileged diagnostic combining nuisance, mixing and volatility access, so its higher recall cannot be attributed to volatility access alone.

## BAF source decision

**B0 and B1 BLOCKED.** The tracked BAF Base Parquet footer reports one row group of 1,000,000 rows with month minimum 0 and maximum 7. Its published preprocessing was fitted on months 0–2, including the proposed internal evaluation month. The scoped local search found no qualified raw or partitioned source bounded to FIT. The metadata check read no BAF data rows. The masked-column pretext and controlled conditional BAF drift remain empirically open. [Repository loader](../../jepadrift/data_loader/baf.py) · [BAF paper](https://arxiv.org/abs/2211.13358)

## Positioning

Tripuraneni et al. motivate a task-diverse shared subspace control, with the linear meta-learning result tied to its linear model. Gaussian multi-index work motivates the Hermite moment and the separation between finding support and learning the link. Results on SGD dynamics depend on the target and training assumptions of the cited work. [Task diversity](https://papers.nips.cc/paper/2020/hash/59587bffec1c7846f3e34230141556ae-Abstract.html) · [Linear representations](https://proceedings.mlr.press/v139/tripuraneni21a.html) · [Leap complexity](https://proceedings.mlr.press/v195/abbe23a.html) · [Gaussian multi-index gradient flow](https://doi.org/10.1002/cpa.70006) · [Generative leap](https://arxiv.org/abs/2506.05500)

T1 and T2 predict noisy auxiliary outcome products. T-JEPA predicts masked feature representations from visible tabular features. VIME motivates a reconstruction control for such masked inputs. Conditional-change detection motivates monitoring the change in the outcome law given fixed covariates, with the sequential operating point measured for each working score. [T-JEPA](https://arxiv.org/abs/2410.05016) · [VIME](https://proceedings.neurips.cc/paper/2020/hash/7d97667a3e056acab9aaf653807b4a03-Abstract.html) · [Conditional distribution changes](https://papers.neurips.cc/paper_files/paper/2022/hash/eb189151ced0ff808abafd16a51fec92-Abstract-Conference.html)

The target intervention in T2 changes the outcome law conditional on context and preserves the context law. G3 changes covariance in a latent generating frame and separately varies an observed physical-scale nuisance. Its Gaussian reference KL describes the declared injection, while QML and first-hit summaries describe fitted working scores. Equal nominal alpha leaves risk comparison conditional on the attained HOLD results. [Traceability](../../docs/MAPPING.md#l4-parity-transfer-closure-and-physical-nuisance)
