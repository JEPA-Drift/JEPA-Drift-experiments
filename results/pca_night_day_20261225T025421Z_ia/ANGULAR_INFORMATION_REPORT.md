# Finite-shift angular information

For one Gaussian observation with known whitening and a known fixed mean shift, Z1 estimates the KL retained by the direction after dropping the radius. The direction density ratio integrates the radial Gaussian tilt against the null chi distribution. Gauss–Legendre quadrature evaluates the angular KL and the expected conditional radial KL. Their sum recovers the raw Gaussian KL within the reported numerical discrepancy. The ratios describe a single observation under this fixed-shift model. [Design](z1_angular_information/DESIGN.json) [Numerical results](z1_angular_information/ANGULAR_INFORMATION.csv)

| Dimension | Local Fisher ratio | Angular ratio at raw KL 0.05 | Angular ratio at raw KL 0.22314 | Conditional radial KL at raw KL 0.22314, nats |
| ---: | ---: | ---: | ---: | ---: |
| 20 | 97.5320% | 97.3081% | 96.5424% | 0.0077154 |
| 97 | 99.4859% | 99.4355% | 99.2617% | 0.0016474 |

At raw KL 0.0001, the finite-shift ratios are within 0.00045 percentage points of their respective local Fisher limits. At zero shift the retention ratio is undefined. The K20 conditional radial estimate at zero is −2.49 × 10⁻¹⁴ nats due to numerical rounding. The largest of the observed convergence and consistency discrepancies across the eight cells is 5.35 × 10⁻¹⁴ nats. A separate 800 × 800 quadrature evaluation changed the angular estimates by at most 1.24 × 10⁻¹⁴ nats. These are numerical checks with empirical discrepancies. [Numerical results](z1_angular_information/ANGULAR_INFORMATION.csv)

All eight cells pass the first refinement from 200 to 400 nodes in each integral. The separate K97 stress test at raw KL 10,000 uses the bounded second refinement to 800 nodes. It resolves the original coarse angular quadrature failure at the same tolerance and returns 256.851219257 angular nats. The qualification suite checks against low-dimensional closed forms, a density-ratio formula and Monte Carlo estimates. [Qualification tests](../../tests/test_ia_day_angular_information.py)
