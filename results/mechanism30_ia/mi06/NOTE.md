# MI06: local linear access and reflection

Every number below is derived in closed form for synthetic Gaussian X. Estimates are written to `local_access.csv` by `python -m experiments.mechanism30_ia_mi06`; none is quoted here. Nothing here supports a symmetry claim about empirical data.

## 1. Projection, including singular C

Let φ(X) in R^p be a fixed square-integrable code and s a square-integrable score with E s = 0. Assume an L² likelihood-ratio derivative, so that d/dθ E_θ φ = Cov(φ, s) = b at θ = 0. Let C = Cov(φ), positive semidefinite and possibly singular.

**Range.** If Cv = 0 then Var(vᵀφ) = 0, so vᵀ(φ − Eφ) = 0 almost surely and vᵀb = 0. Hence b is orthogonal to ker C, that is, b lies in range(C).

**Variational form.** For g_v = vᵀ(φ − Eφ), the functional V(g) = 2E[gs] − E[g²] equals E s² − E(s − g)², and V(g_v) = 2vᵀb − vᵀCv. Since b is in range(C), completing the square gives V(g_v) = bᵀC⁺b − (v − C⁺b)ᵀC(v − C⁺b). Therefore

J(φ) = sup_v {2vᵀb − vᵀCv} = bᵀC⁺b ≤ E s².

The maximizer C⁺b is unique up to ker C, which does not change g_v. J is the squared norm of the orthogonal projection of s on the centered linear code functions. Equivalently, J = max (vᵀb)² / vᵀCv over vᵀCv > 0, and J = 0 if C = 0.

## 2. Reflection at the true center

Let X be symmetric about c and s odd about c. Write φ = O + E with O(x) = [φ(x) − φ(2c − x)]/2 and E(x) = [φ(x) + φ(2c − x)]/2. Then E[O] = 0, and the integrands O Eᵀ and (E − E[E])s are odd, so Cov(O, E) = 0 and Cov(E, s) = 0. Hence O has the same b as φ, and C = C_O + C_E. For every v,

2vᵀb − vᵀCv ≤ 2vᵀb − vᵀC_O v,

and taking suprema gives **J(φ) ≤ J(O)**. The Rayleigh form agrees: the numerator is unchanged and the denominator cannot grow. Directions with vᵀC_O v = 0 have vᵀb = 0 by the range argument applied to O.

The singular case needs this argument, because C_O ⪯ C does not imply C_O⁺ ⪰ C⁺. For φ = (Z, Z² − 1), C_O⁺ = diag(1, 0) and C⁺ = diag(1, 1/2) are not ordered that way. The result holds because b is in range(C_O). For the duplicated code (g, 2g) with g = Z + a(Z² − 1), both covariances have rank one, with J(φ) = 1/(1 + 2a²) and J(O) = 1.

## 3. Gaussian examples at the true center (c = 0)

- **Even nuisance.** φ = Z + a(Z² − 1), s = Z: b = 1 and C = 1 + 2a², so J_raw = 1/(1 + 2a²). O = Z, so J_odd = 1.
- **Cubic.** φ = Z³, s = Z: φ′(0) = 0 is the derivative of the code at one point. The derivative that enters J is that of the mean: E(Z + θ)³ = 3θ + θ³ has slope 3 = E[φ′(Z)] = E[Z⁴] at θ = 0. With Var(Z³) = 15, J = 9/15 = 0.6. The code is already odd, so J_raw = J_odd. A vanishing point tangent does not mean vanishing access.
- **Scale score (counterexample to a general ordering).** For Gaussian log-scale, s = Z² − 1 and E s² = 2. The code φ = Z² − 1 has J_raw = 2, all the information. O = 0, so C_O = 0 and J_odd = 0. More generally, an even score has Cov(O, s) = 0 for every code.

## 4. Frozen center error

Let O_e(x) = [φ(x) − φ(2(c + e) − x)]/2 with e fixed independently of X. Suppose the second derivative of φ on the segment from 2c − X to 2c + 2e − X is bounded by an integrable L(X). Taylor's theorem gives φ(2c + 2e − X) = φ(2c − X) + 2Dφ(2c − X)e + R with ‖R‖ ≤ 2L(X)‖e‖². Since 2c − X has the law of X, the zeroth-order terms cancel in expectation, and

**E[O_e] = −E[Dφ(2c − X)]e + O(‖e‖²).**

The sign is negative because the center error enters through the subtracted, reflected term.

**Cubic, exact for every e.** With c = 0, O_e = x³ − 3ex² + 6e²x − 4e³. In Hermite form, O_e = −(3e + 4e³) + (3 + 6e²)x − 3e(x² − 1) + (x³ − 3x). Therefore

- E[O_e] = −3e − 4e³
- Cov(O_e, Z) = 3 + 6e²
- Var(O_e) = 15 + 54e² + 36e⁴
- J_e = (3 + 6e²)² / (15 + 54e² + 36e⁴) for location
- J_e = 36e² / (15 + 54e² + 36e⁴) for log-scale

| e (SD) | mean | variance | J location, intercept | J location, no intercept | J log-scale |
|---|---|---|---|---|---|
| 0 | 0 | 15 | 0.6000 | 0.6000 | 0 |
| 0.1 | −0.3040 | 15.5436 | 0.6024 | 0.5988 | 0.0232 |
| 0.3 | −1.0080 | 20.1516 | 0.6219 | 0.5920 | 0.1608 |

Here a center error slightly *raises* location J, because it adds 6e²x. The cost appears as bias and as log-scale leakage. Center error is thus not a uniform loss of J, and this increase is not a reason to prefer a wrong center.

**Linear plus quadratic.** O_e = (1 + 2ae)(x − e), with mean −e − 2ae². Location J stays 1 unless e = −1/(2a), where O_e = 0 and J = 0. For the pure quadratic, O_e = 2e(x − e), so location J jumps from 0 at e = 0 to 1 at any e ≠ 0. J ignores feature scale and does not measure robustness to added noise.

## 5. What refitting the normalization removes

Refitting the intercept on the same reference law removes the constant E[O_e], up to the sampling error of the fitted mean. Rescaling alone does not remove it. J is defined by covariances and therefore already excludes the constant; the no-intercept column is Cov²/(Var + mean²).

An intercept does not restore oddness. For the cubic, −3e(x² − 1) and the added linear term 6e²x remain. If the scale later changes to σ, the mean after the refit is −3e(σ² − 1), so a pure scale change looks like a mean shift. In general the part of O_e that is even about c is {E(x) − [φ(2c + 2e − x) + φ(x + 2e)]/2}/2, and only its mean is removed. A zero mean does not justify sign-flip symmetry.

## 6. Held-out probe

An intercept and slope are fitted by least squares on FIT and frozen. On HOLD, the mean of 2gs − g² estimates V(g) for that frozen probe. V(g) ≤ J ≤ E s², with exact value V(g) = 2βb − (α + βμ)² − β²C for g = α + βO_e and μ = E[O_e]. The in-sample maximum is instead biased upward: its expectation is at least J, since it is no smaller than the FIT mean at the population-optimal probe.

- FIT (20,000) and HOLD (100,000) draws use `SeedSequence([3006, 0])` and `SeedSequence([3006, 1])`.
- The standard error is SD/√n over independent HOLD bases, conditional on the probe, with deff = 1 by construction. It excludes FIT variability. The interval covers V(g), `v_probe_exact`, and not J itself.
- Negative estimates are possible and are not clipped. All rows share the same draws, so they are not independent replications.
- For the cubic at e = 0 with the optimal probe, the variance of 2gs − g² is 2.832, so the planned standard error is about 0.0053. The exact gain of 0.0024 at e = 0.1 is smaller than that, so its row alone cannot resolve it.

## 7. Limits

- The ordering in section 2 is local and linear. It needs true central symmetry, the true center and an odd score. It does not cover scale scores, finite changes, estimated centers or actual stopping outcomes.
- **Finite changes.** For φ = Z² − 1 under a shift θ, the raw mean moves by θ² while O = 0, although both location J values are 0.
- **No KL ordering.** Under a shift θ ≠ 0, φ = Z² − 1 has positive raw KL and zero reflected KL. For φ = Z + a(Z² − 1) with a ≠ 0, O = Z keeps the full KL θ²/2. The raw code merges x with −1/a − x, where the likelihood ratios differ, and so has strictly smaller KL. Both directions occur.
