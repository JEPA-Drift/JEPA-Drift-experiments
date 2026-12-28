# Article C | Sequential risk and detector comparisons

IA manuscript fragment for R29. The evidence below predates R29 and is pinned at `2369039db9554d1ffeb2cabf58ecdcc87b38b6b8`. L4 owns manuscript integration. [IA evidence and theory](dec28_ia_f28_i14.md)

## Information and detector access

For a fixed causal representation with the same side information, data processing bounds its path KL by the input path KL. A restricted detector can still benefit when the retained change aligns with its score family. A finite-horizon comparison fixes the information available to each arm and reports when evidence arrives relative to the useful window. Equal terminal KL allows different prefix laws and different first-hit behavior.

## Calibration and outcomes

Each arm uses disjoint fitting, development and final roles. A strict order-statistic threshold on complete-path CAL maxima bounds marginal epoch risk under exchangeability of CAL and the next null epoch conditional on the frozen fit. An independent HOLD panel estimates risk at the realized cutoff. Lifetime guarantees for bounded capital require a predictable factor whose conditional mean is at most one under the specified null. A predictable but estimated center alone does not ensure this property.

The primary endpoint is the first alarm in the useful window for the prespecified positive orientation. Report prealarms, later or absent alarms, HOLD crossings, the legacy 125-tick capped loss and an episode-length cap when durations differ. Form paired contrasts over independent bases and retain calibration panels and training initializations as separate sources of variation.

## Claim and evidence matrix

| Claim under examination | Existing evidence | Interpretation |
|---|---|---|
| Full covariance scores detect a delivered off-diagonal shift faster than diagonal scores | F28-I13 estimated a rotation interaction of +0.086 day in capped loss, with a paired interval of [−1.178, +1.349]. HOLD counts in the rotated frame were 51 and 40 of 1,024. | The preprocessing moved most of the raw off-diagonal shift onto the diagonal. R29-I01 addresses delivered geometry before comparing power. [F28-I13](dec28_ia_f28_i13.md) |
| A detector's operating risk can depend on the calibration law | On the same Gaussian AR HOLD paths, the historical IID cutoffs crossed on 1,024 and 306 of 1,024 bases for the C08 kernel and Page bank. AR-matched cutoffs crossed on 30 and 51. | The threshold transport failed on this temporal law. The matched-law mixture pilot yielded 2 and 0 useful hits of 256. [F28-I02](dec28_ia_f28_i02.md) |
| A learned representation improves useful recall across accumulators | B03/B07 private-scale comparisons gave 129 versus 31 useful hits for JEPA and reconstruction with the mean bank, and 31 versus 60 with the working likelihood score. | The ordering depends on the accumulator. These historical comparisons use a separately calibrated base-any endpoint. [F28-I10](dec28_ia_f28_i10.md) |
| True conditional symmetry supports an analytic capital threshold | At capital 20 on F28-I07, raw AR, estimated-center AR and correctly filtered AR gave 418, 83 and 41 HOLD crossings out of 1,024. | The correctly filtered control meets the stated conditional premise. The raw and estimated-center readings at this threshold are descriptive. [F28-I07](dec28_ia_f28_i07.md) |
| Native financial feasibility | D3 bounded reads passed 56 tests on synthetic fixtures. `FINANCE_TRANSFER_BLOCKED` remains effective. | Native source authorization and a reviewed native admission are pending. [D3 preparation](dec28_ia_fin_ready_d3_preparation.md) |

## R29 updates

R29-I01 delivered an off-diagonal share of 94.2% and 96.1% of the post-RMS covariance-change norm in two K20 FITs. At equal generator KL, full minus diagonal LR-JS reduced 125-tick capped loss in both FITs for the low-variance direction, by 1.57 and 1.95 days. Both high-variance intervals included zero for that endpoint. The 64-tick reading and useful recall differ across directions and endpoints. Diagonal and full HOLD counts were 50 and 34 of 1,024 in FIT 1, and 36 each in FIT 2. [R29-I01 report](dec28_ia_r29_i01.md)

R29-I02 supplies a frozen TRAIN marginal normal-score comparator for the nonlinear-source study. A fixed mid-distribution rank and symmetric clipping define the transform. Consistent increasing affine and asinh maps preserved the fixture scores. Values beyond fitted column support saturate, so larger magnitudes in the same tail can become indistinguishable. A synthetic Gaussian cost profile clipped 25 of 40,960 query entries. [R29-I02 READY contract](../../results/r29_ia/i02/NORMAL_SCORE_READY.json)

R29-I03 predicts the alternative probability \(q_t\) from an eight-coordinate context and strictly past revealed labels. With the true reveal-filtration null probability \(p_{0t}\), its factor is \(q_t/p_{0t}\) after a positive label and \((1-q_t)/(1-p_{0t})\) after a negative label. The conditional expectation is \(q_t+1-q_t=1\). Unopened starts retain their initial capital, and fixed weights combine complete started and unopened capital. A 16-path tree covered delayed and absent reveals, a history-dependent true null and three starts. It reproduced unit mean at every tick and across the two regularization paths. Fitted \(p_{0t}\) is typed as an empirical epoch score. [R29-I03 READY contract](../../results/r29_ia/i03/PREQUENTIAL_READY.json)

R29-I04 closed at the prespecified true-p0 DEV gate. In the 125-tick positive-orientation reading, the learner detected 8 of 128 bases and the fixed 17-direction bank detected 2. The increase was 4.6875 percentage points against a 5-point continuation threshold. HOLD crossings were 6 and 14 of 256, respectively. The privileged direction reference detected 38 of 128. These are DEV operating points for a synthetic stand-in. [R29-I04 report](dec28_ia_r29_i04.md)
