# T0 K20 AR dependence and causal residualization

At nominal 5% and AR coefficient 0.3, the residualized LR-JS arm reduced capped loss by 11.36 days for Gaussian innovation shifts. In the corresponding GARCH-t7 world, loss increased by 5.30 days relative to its own unresidualized arm. HOLD alarms fell from 14 to 11/256 in the Gaussian world and from 13 to 9/256 in the GARCH-t7 world. The loss effect changed sign across innovation processes at these achieved risks.

## Frozen design

The six synthetic K20 worlds crossed Gaussian or GARCH-t7 innovations with a common AR coefficient of 0, 0.1 or 0.3. All coefficients shared innovations and target directions within each background, while FIT, CAL, HOLD and ALT used separate keys. Each world had a separate clean-FIT estimate in whitened units and distinct per-arm strict CAL epoch thresholds from its own shift-free null. The residualized treatment applies the lag-one filter and a whitener fitted to the resulting clean FIT residuals. The unresidualized arm uses its own clean-FIT whitener. Both arms use the same LR-JS window bank.

The innovation target injects the drift before AR propagation, with scaling that keeps per-day Gaussian path J at 0.22314. The observed target injects a level shift after propagation. At coefficient 0.3 it has Gaussian path J of 0.24521 on onset and 0.12015 per later day. At zero AR the two targets give identical aggregate outputs at every nominal point. Under GARCH-t7 the J columns give Gaussian references. The experiment used 128 CAL and 256 HOLD bases per world and 64 sign-paired ALT bases per world and target.

## Nominal 5% operating points

Arrows compare unresidualized to residualized. Negative loss change favors residualization. Intervals are pointwise 95% normal intervals over independent bases, after averaging the two signs within each base, with design effect one at the base level.

| Innovations | AR coefficient | HOLD alarms /256 | Innovation target useful /128 | Innovation target loss change, days | Observed target useful /128 | Observed target loss change, days |
| --- | ---: | --- | --- | --- | --- | --- |
| Gaussian | 0 | 11 → 11 | 118 → 118 | −0.10 [−0.29, +0.08] | 118 → 118 | −0.10 [−0.29, +0.08] |
| Gaussian | 0.1 | 12 → 11 | 118 → 118 | +0.84 [−1.03, +2.70] | 108 → 107 | +0.02 [−2.64, +2.69] |
| Gaussian | 0.3 | 14 → 11 | 111 → 118 | −11.36 [−16.08, −6.64] | 53 → 68 | −9.71 [−13.43, −5.99] |
| GARCH-t7 | 0 | 9 → 9 | 61 → 61 | 0.00 [0.00, 0.00] | 61 → 61 | 0.00 [0.00, 0.00] |
| GARCH-t7 | 0.1 | 8 → 9 | 70 → 61 | +3.29 [+1.51, +5.07] | 46 → 37 | +2.23 [+0.81, +3.64] |
| GARCH-t7 | 0.3 | 13 → 9 | 77 → 61 | +5.30 [+2.36, +8.23] | 22 → 12 | +1.27 [−0.06, +2.61] |

With true coefficient 0.3, pooled FIT estimates were 0.29806 and 0.29908 for the Gaussian and GARCH-t7 worlds. The corresponding residualized FIT lag-one coefficients were 0.00104 and 0.00092. Comparisons are conditional on one FIT per world and apply to the observed operating points. Comparing observed-level targets across coefficients also changes the path information.

[Runner](../../experiments/ia_day_dependence.py) [Design](t0_dependence_k20/DESIGN.json) [FIT](t0_dependence_k20/FITS.csv) [Calibration](t0_dependence_k20/CALIBRATION.csv) [HOLD](t0_dependence_k20/HOLD.csv) [ALT](t0_dependence_k20/OUTCOMES.csv) [Paired loss and recall](t0_dependence_k20/PAIRED.csv) [Zero-AR contrasts](t0_dependence_k20/DEPENDENCE.csv)
