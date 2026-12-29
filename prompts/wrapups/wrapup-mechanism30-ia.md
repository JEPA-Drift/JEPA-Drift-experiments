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
