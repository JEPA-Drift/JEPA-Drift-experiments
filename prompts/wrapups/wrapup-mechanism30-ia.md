# Mechanism IA · MI02 reference checkpoint

## Context

MI02 compares the same LR-JS Page bank at nested widths 20 and 8. The 26-dimensional synthetic law uses independent standard normal ticks, known center and scale, and signed shifts of magnitude 0.5 along coordinate 1 from tick 81 through tick 144. The first eligible score is at tick 65 and the horizon is 180. The preferred count tier was selected using an excluded 64-base timing pilot before final draws.

## Validated results

- Independent bases comprised 16,384 CAL, 16,384 HOLD and 1,024 ALT. Both signs were averaged within each ALT base before paired inference. No invalid paths appeared in the primary tables.
- At nominal α = .05, both cuts used ascending rank 15,566 and marginal rank bound 819/16,385. HOLD alarm rates were 5.164% at width 20 and 5.176% at width 8. The paired counts were 213 both, 633 width-20 only, 635 width-8 only and 14,903 neither. The 90% pointwise Tango interval for the risk difference was [−0.370, 0.346] percentage points, within the prespecified ±1-point margin for this fitted contrast.
- The estimated width-20 minus width-8 difference in L64 was 5.312 ticks, with 95% paired interval [4.657, 5.967]. The useful-alarm probability difference was −20.166 percentage points, with 95% paired interval [−22.365, −17.967]. These estimates condition on one calibration draw.
- The 18 focused tests in `tests/test_mechanism30_ia_mi02.py` passed. Source and clock pins are in `results/mechanism30_ia/mi02_reference/DESIGN.json`. The output digest manifest is `results/mechanism30_ia/mi02_reference/SHA256SUMS`.

## Errors and dead ends

The reference bundle contains only the unchanged adaptive-diagonal positive-part JS procedure. No native fit was executed.

## Current state

`experiments/mechanism30_ia_mi02.py` generates the primary and secondary contrasts, complete ALT alarm partitions and descriptive changed-window diagnostics. The remote payload commit is `97a42a3237d6c28242e9ba40f2bed0d86c694079`. The separate READY pointer identifies the payload paths and the incomplete MI02 controls.

## Vigilance points

The rank bound is marginal over calibration. The Tango and loss intervals describe the fixed cuts and this specified path law. The axis-1 reference receives direction privilege and uses a different dimension. The results are exploratory and apply to one signal, horizon and score family.

## Recommendations

Retain the matched risk and loss reporting when adding the specified metric and shrinkage contrasts. An unchanged ALT twin and a radial benchmark are pending.

## MI01 analytical checkpoint

The finite-episode theory fragment derives retained information, the signed Gaussian envelope, radial power under fixed or random retention, and the penalty identity. The signed fixed-sample oracle reaches power .8 at 99 or 25 changed ticks for per-tick information 0.03125 or 0.125. The analogous retained one-dimensional unsigned radial test requires 126 or 32 ticks. The finite-episode bounds use the probability space of the null-risk guarantee. The individual Neyman–Pearson envelopes are unattainable jointly for more than one positive-information look.

The generator `experiments/mechanism30_ia_mi01.py` and 17 focused tests cover the power, crossover and envelope calculations. The derived tables and figure are in `results/mechanism30_ia/mi01/`, with a SHA-256 manifest. The tables consume no observed data.

## MI09 incremental statistics checkpoint

The statistics fragment traces the historical simulation and the separate paired audit to the released aggregates, then reports the fresh reference contrast with the whole-path rank guarantee and the conditional paired equivalence reading. The two comparisons use the same standardized Gaussian law in exact arithmetic and independent calibration draws. The fragment attributes the historical TRAIN provenance to ECB statistics and documents direction privilege, reused retrospective histories and the pending controls. The cross of metric and gain remains the next scientific lot.

The READY pointer identifies the cumulative payload at `28039c2ba9065fc6a94f582a90c934796e89fc0f` and retains the distinct primary MI02 result commit.

## MI02 factorial checkpoint

The eight-arm design crossed width (20 or 8), metric (adaptive diagonal or identity) and gain (positive-part James–Stein or ordinary mean). All arms retained the same Page bank, cap, clock and shifted coordinate. Independent streams used 16,384 CAL, 16,384 HOLD and 1,024 ALT bases, with both signs and one unchanged twin per ALT base. This draw used a distinct seed from the published reference. Twenty-eight focused tests passed.

| Metric and gain | Width 20 minus 8, L64, pointwise 95% interval | Paired HOLD risk difference, 90% interval in percentage points | Equivalence within ±1 point |
| --- | ---: | ---: | --- |
| Adaptive diagonal, James–Stein | +5.85 [5.24, 6.46] | [−1.56, −0.85] | Unestablished |
| Identity, James–Stein | +5.89 [5.28, 6.50] | [−1.51, −0.79] | Unestablished |
| Adaptive diagonal, ordinary mean | +5.34 [4.68, 6.00] | [−0.52, +0.20] | Established |
| Identity, ordinary mean | +5.40 [4.74, 6.06] | [−0.54, +0.18] | Established |

Within-width metric and gain contrasts met the risk-equivalence criterion. Adaptive diagonal minus identity raised mean loss by 0.12 to 0.20 ticks. James–Stein minus ordinary mean lowered mean loss by 0.47 to 0.99 ticks. All six L64 interaction intervals included zero. These paired estimates are conditional on this calibration draw and support no additive attribution. In the adaptive-diagonal James–Stein arms, changed minus unchanged twin loss was −5.12 ticks at width 20 and −10.61 at width 8. The aggregate bundle also records all pre-Page increment terms, observed increments and complete alarm partitions. The radial sequential benchmark and estimated-covariance extension are pending.

The cumulative READY pointer identifies factorial payload `8208c7b88be1e1a92e8b3a989b6b019bfaaf90fc` and preserves the earlier reference result commit.

## MI06 local linear access checkpoint

The variational argument covers singular covariance and shows when true-center reflection improves local linear access to an odd location score. At the true center the cubic has location access 0.6 despite its zero point derivative. For the quadratic log-scale code, reflection reduces access from 2 to 0. With a frozen center error of 0.3 standard deviations, the cubic has bias −1.008, location access 0.622 and log-scale access 0.161. An intercept removes constant bias on the reference law and leaves the even component. The independent FIT/HOLD probe reports conditional uncertainty on the variational value. The analytic note and 24-row synthetic table are in `results/mechanism30_ia/mi06/`. All 34 focused tests passed.

The cumulative READY pointer also identifies MI06 payload `fb7def983415458e823fe5a6e95b0bffa97a18b1`. Its conditional linear-access quantities are separate from the sequential MI02 findings.

## MI03 synthetic transport checkpoint

The 26-dimensional synthetic test used 4,096 FIT rows, 256 shared CAL bases, a separate 256-base CAL redraw, 256 HOLD bases and 128 ALT bases. The map, transported center and metric, orthogonal rotation after whitening and projected Gaussian information met their numerical tolerances. The covariant score variants differed by at most 2.14 × 10⁻¹³. With shared CAL, full isotropic whitening, the full adaptive whitened metric and the transported PCA8 projection gave the same alarm classifications and first ticks on the tested paths.

At nominal α = .05, replacing shared CAL with a separate CAL draw changed the transported PCA8 cutoff from 4.2010 to 3.8746 and changed five HOLD alarm classifications. Under shared CAL, fitting a new PCA8 plane changed nine of 256 HOLD classifications and lowered retained information share from 0.3348 to 0.2917. Extracting the diagonal after rotation changed scores and cutoffs, with no HOLD classification change in this sample at α = .05. Shrinking before whitening changed 17 HOLD alarm classifications at the same α. These are diagnostic counts from one synthetic configuration.

The generator is `experiments/mechanism30_ia_mi03.py`. All 15 focused tests and the numerical transport checks passed. The seven tables and their hash manifest are in `results/mechanism30_ia/mi03/`.

The cumulative READY pointer identifies MI03 diagnostics at `5601e27dd51f28eca6be290f9642e1cb0661d4c0`.

## MI05 nuisance calibration checkpoint

The width-8 LR-JS score stayed fixed across all three policies. A multiplier of 1.5 acted on ticks 81–144 before adding the same raw shift. Calibration used 16,384 bases, with 8,127 nuisance selections in the independently labeled mixture. HOLD used 16,384 paired bases; ALT used 1,024 paired bases, both signs and unchanged twins. The nominal changed-tick information for the raw shift is 0.125 nats in clean paths and 0.05556 in nuisance paths. The scale-adjusted comparison is secondary.

| Policy | Cutoff | Clean HOLD | Nuisance HOLD | Equal-weight HOLD | Equal-weight raw-shift L64 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clean only | 4.1483 | 4.71% | 29.34% | 17.02% | 47.82 |
| 50/50 mixture | 6.1103 | 0.57% | 9.58% | 5.08% | 56.91 |
| Maximum of stratum cuts | 7.1708 | 0.16% | 5.06% | 2.61% | 59.51 |

The nuisance cut binds the composite rule. At nominal α = .05, the rank guarantee is marginal over CAL draws under the clean law for the clean-only cut, under the mixture law for the mixture cut, and under each specified stratum for the composite cut. Observed HOLD and ALT summaries condition on the realized cuts. The mixture-minus-composite equal-weight raw-shift loss contrast is −2.60 ticks, with 95% paired interval [−2.85, −2.35], across policies with different risk targets. Under the composite cut within nuisance paths, the raw-shift loss relative to its unchanged twin is −4.70 ticks [−5.27, −4.13].

The generator is `experiments/mechanism30_ia_mi05.py`. The 30 focused and reference tests passed. Twelve aggregate outputs and their digest manifest are in `results/mechanism30_ia/mi05/`. Past-only RMS and context-oracle variants remain pending.

The cumulative READY pointer identifies MI05 calibration payload `7e330baa30cc9471999adeeb74ec188f3d2270bf`.
