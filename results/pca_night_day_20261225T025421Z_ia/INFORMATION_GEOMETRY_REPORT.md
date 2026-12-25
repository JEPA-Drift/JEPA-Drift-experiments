# F1 retained information in the F0 linear maps

The full fitted and population-canonical maps conserved Gaussian KL at K97 and K239 to within 9.8 × 10⁻¹⁵ in relative retention. The leading 32 fitted axes retained **32.97%** of clean sparse-residual KL at K97 and **12.14%** at K239, while explaining **76.26%** and **51.33%** of clean canonical variance, respectively.

## What the linear projections retain

The diagnostic used the exact covariance $A D\Sigma D A^\mathsf{T}$ for each fixed map $A$, conditional on the true scale and the F0 target base. It evaluated the same 128 bases per width, target and stratum as F0 with a full map and splits at 1, 8 and 32 axes. Explained variance uses the clean population covariance in FIT-canonical units in every row.

| Width and stratum | Fitted block | Explained variance | Market KL retained | Sparse-residual KL retained |
| --- | --- | ---: | ---: | ---: |
| K97 CLEAN | Leading 1 | 33.51% | 99.98% | <0.001% |
| K239 CLEAN | Leading 1 | 22.65% | 99.99% | <0.001% |
| K97 CLEAN | Leading 32 | 76.26% | 99.99% | 32.97% |
| K239 CLEAN | Leading 32 | 51.33% | >99.99% | 12.14% |
| K97 QUARTER_X2 | Leading 1 | 33.51% | 15.17% | <0.001% |
| K239 QUARTER_X2 | Leading 1 | 22.65% | 13.00% | <0.001% |

Under QUARTER_X2, the K239 fitted leading axis had a mean marginal market KL share of 13.00% and a mean share of 99.08% conditional on the trailing block. The trailing block's marginal share was 0.92%. Those complementary marginal and conditional components sum to the full KL by the chain rule. Their relation explains why adding the two marginal KL shares can greatly understate the joint information in this cell. The matched clean cell had a leading-axis marginal share of 99.99% and a conditional share of 94.76%.

The clean population-canonical map gave the identity covariance at both widths. Under QUARTER_X2 the same map's mean minimum and maximum eigenvalues were 0.217 and 18.48 at K97, and 0.189 and 21.22 at K239. The fixed clean whitening map therefore left dependent, anisotropic coordinates under the scale perturbation.

## Dimension proxy and links to F0

The historical isotropic matched-prior mixture multiplier $M(d,\gamma)$ used the evidence threshold $\gamma=7500$. Its full-map values were 3.9949 at K97 and 5.8626 at K239. The table gives $J/M$ as a descriptive dimension proxy with its original evidence reading.

All 72 F0 operating rows were joined against the previously published aggregate table, with a maximum relative difference in mean full J of 8.0 × 10⁻¹⁵. In the scaled K239 market cell, the balanced bank recorded 256/256 useful hits and 31/512 HOLD alarms at nominal 5%. Its operating point belongs to a calibrated two-block score bank. F1 supplies the marginal and conditional information of fixed projections as context for that operating point and the causal RMS rows.

[Runner](../../experiments/ia_day_information_geometry.py) [Design](f1_information_geometry/DESIGN.json) [Geometry](f1_information_geometry/GEOMETRY.csv) [Covariance](f1_information_geometry/COVARIANCE.csv) [Joined F0 operating points](f1_information_geometry/JOINED.csv) [Original F0 outcomes](f0_dimension/OUTCOMES.csv)
