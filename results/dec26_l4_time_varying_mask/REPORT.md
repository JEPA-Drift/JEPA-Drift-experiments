# L4 time-varying mask pilot

Both transformations share world 101 and initialization 0. The four frozen MEAN encoders and their mask variants match L08. Both L08 masks are applied at fixed tick 126 or at a concealed tick drawn independently for each base from the integers 97–155. The visibility change holds through the last tick. Before it, the paired full and masked paths give identical representations. From the first missing tick the encoder receives visible columns only. The detector uses a continuous score with the same complete NORM reference. NORM uses replicate 5, and CAL, HOLD and ALT use base indices starting at 40,000.

The inherited threshold uses the complete CAL path maxima. Composite calibration uses the largest of the five CAL cutoffs, from the complete condition and the two masks crossed with the two schedules. Both thresholds are applied to the same score stream. Every risk below comes from 256 independent HOLD paths per condition, and useful recall and capped loss use 64 ALT bases. The drift is the fixed strong mean shift with target KL 0.22314. The fixed mask switch coincides with ALT onset.

## Nominal 5% attained risks and outcomes

Each range covers the four mask and schedule conditions for the indicated arm. The order in each column is inherited → composite.

| Transformation | Arm | Attained HOLD risk, % | ALT useful recall, % | Capped loss, ticks |
|---|---|---|---|---|
| Linear | JEPA | 4.69–6.25 → 2.34–4.30 | 1.56–4.69 → 0–1.56 | 120.31–124.20 → 123.50–125.00 |
| Linear | Reconstruction | 99.61–100 → 0–5.86 | 71.88–100 → 0 | 11.81–49.69 → 125.00 |
| Linear | Frozen random | 100 → 0–7.03 | 56.25–100 → 0–51.56 | 5.56–65.05 → 93.19–125.00 |
| Linear | Shuffled JEPA | 14.84–26.95 → 3.91–7.03 | 10.94–50.00 → 0–20.31 | 86.22–115.39 → 108.34–125.00 |
| Nonlinear | JEPA | 5.47–7.42 → 3.91–4.30 | 1.56–3.13 → 0–1.56 | 121.69–123.20 → 123.20–125.00 |
| Nonlinear | Reconstruction | 97.66–100 → 0–4.30 | 71.88–98.44 → 0–21.88 | 14.16–49.98 → 111.27–125.00 |
| Nonlinear | Frozen random | 100 → 0–7.81 | 56.25–100 → 0–53.13 | 5.47–64.95 → 92.16–125.00 |
| Nonlinear | Shuffled JEPA | 18.36–28.52 → 4.30–7.42 | 15.63–48.44 → 3.13–17.19 | 86.63–113.97 → 110.13–123.28 |

Composite calibration reduces attained HOLD risk in all 32 masked comparisons and useful recall in 30. The inherited threshold alarms on every HOLD path in 13 comparisons. In those 13 comparisons, 253–256 of the 256 first alarms are at or after the switch. Under composite calibration the largest attained risk is 7.03% in the linear cell and 7.81% in the nonlinear cell. The timing of the inherited alarms and their high incidence under HOLD limit interpretation of the apparent ALT recall. The comparisons share paths and one world and initialization.

## JEPA alarm phase

HOLD first hits are counts before / from the first missing tick. Useful ALT hits are counts from the switch. In each column the order is inherited → composite. JEPA has no useful ALT hits before the switch across these comparisons.

| Transformation | Mask | Clock | HOLD first hits before / from switch | Useful ALT hits from switch |
|---|---|---|---|---:|
| Linear | PATTERN_0 | Fixed | 1 / 15 → 1 / 9 | 1 → 1 |
| Linear | PATTERN_0 | Hidden | 1 / 15 → 1 / 10 | 3 → 1 |
| Linear | PATTERN_1 | Fixed | 1 / 11 → 1 / 8 | 1 → 0 |
| Linear | PATTERN_1 | Hidden | 1 / 12 → 1 / 5 | 2 → 0 |
| Nonlinear | PATTERN_0 | Fixed | 1 / 13 → 1 / 9 | 2 → 1 |
| Nonlinear | PATTERN_0 | Hidden | 1 / 15 → 1 / 9 | 2 → 1 |
| Nonlinear | PATTERN_1 | Fixed | 1 / 16 → 1 / 10 | 1 → 1 |
| Nonlinear | PATTERN_1 | Hidden | 1 / 18 → 1 / 9 | 1 → 0 |

## Traceability

The [producer](../../experiments/dec26_l4_l09.py) writes 19,560 rows per cell, including 19,200 paired HOLD and ALT first-hit records. `CAL_STRATUM` records the cutoffs and binding strata. `ARM` rows contain attained risk and phase counts. `LOSS_CHANGE` and `INTERACTION` give within-arm and cross-arm paired capped-loss changes, with headroom. All three nominal alpha levels and complete-path controls are retained in the aggregates. Sixteen focused tests and both CPU smokes passed.

| Aggregate | SHA-256 |
|---|---|
| [Linear](W101_I0_LINEAR.csv) | `094ecad904e3fa47415d15fd773321c8ad5ad6ee88a04c431f19e79a06317258` |
| [Nonlinear](W101_I0_NONLINEAR.csv) | `5828571645a08096b2e9d76fb133efcbd3b931b42870a1faa0aca37358d5e715` |
