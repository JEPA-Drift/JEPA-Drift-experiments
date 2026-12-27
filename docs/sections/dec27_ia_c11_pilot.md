# C11 | Fresh, reused and correlated references

The pilot applied the unchanged PAIR score to fresh, reused and stationary AR(0.5) Gaussian references. Each scheme used matched observation keys and paired mean shifts of ±0.5 from day 126. The three empirical cutoffs target nominal 5% over days 65–375. The separate fresh-reference analytic cutoff is capital 25 and uses the 4% Ville bound under the stated conditional exchangeability. [Design](../../results/dec27_ia/c11_reference_dependence_pilot/DESIGN.json) [Calibration](../../results/dec27_ia/c11_reference_dependence_pilot/CALIBRATION.csv)

| Two-sided reading | HOLD crossings / 1,024 | HOLD prealarms | Useful positive sign / 128 | Useful negative sign / 128 | ALT prealarms / 256 | Mean capped loss, days |
|---|---:|---:|---:|---:|---:|---:|
| Fresh, empirical | 59 | 3 | 107 | 110 | 2 | 79.39 |
| Reused, empirical | 45 | 0 | 0 | 0 | 0 | 125.00 |
| Correlated, empirical | 51 | 0 | 61 | 79 | 0 | 103.42 |
| Fresh, analytic | 45 | 1 | 104 | 106 | 2 | 84.02 |

Empirical two-sided capital cutoffs were 17.35 for fresh references, 2.63 × 10⁴⁷ for reuse and 561.87 for correlated references. The fresh analytic reading and empirical reuse had equal observed HOLD counts in this sample. Their useful-hit totals were 210 and 0 out of 256. At the empirical cutoffs, reuse minus fresh increased capped loss by 45.61 days, with pointwise interval [43.29, 47.94]. Correlated minus fresh increased capped loss by 24.03 days, with interval [20.79, 27.27]. The intervals average both signs within each base and condition on the realized cutoffs. The single observed risk comparison preserves the finite-sample HOLD counts for each pipeline. [HOLD](../../results/dec27_ia/c11_reference_dependence_pilot/HOLD.csv) [Signed and pooled ALT](../../results/dec27_ia/c11_reference_dependence_pilot/OUTCOMES.csv) [Paired contrasts](../../results/dec27_ia/c11_reference_dependence_pilot/PAIRED.csv)

Fresh and correlated schemes draw 311 reference vectors per base. Reuse draws one. All three read a reference on each of 311 scored days, including after any alarm for the full-path cost record. Both ALT signs share the reference vectors of their base. The exact two-day capital and Gaussian trajectory KL results are separate diagnostics of the law. This pilot gives empirical results for one Gaussian design. [Costs](../../results/dec27_ia/c11_reference_dependence_pilot/COST.csv) [Exact expectations](../../results/dec27_ia/c11_reference_dependence_pilot/EXACT.csv) [Gaussian KL](../../results/dec27_ia/c11_reference_dependence_pilot/INFORMATION.csv)
