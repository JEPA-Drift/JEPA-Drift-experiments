# F28-I08 | Odd projection and sequential validity

The input reflection center, PRETRAIN normalization and latent detector NORM center are separate parameters. The reflection considered here acts on raw input. Write \(\phi\) for the frozen input-to-code map, including its fixed preprocessing, and let \(X=c+U\) with \(U\) centrally symmetric. Reflection about \(c\) defines an odd component \(O_c(x)=[\phi(x)-\phi(2c-x)]/2\) and an even component \(E_c(x)=[\phi(x)+\phi(2c-x)]/2\).

## Assumptions and exact conclusions

| Claim | Conditions | Scope |
|---|---|---|
| Parity orthogonality | Symmetry about \(c\) and finite second moments of the two code components. If stated conditionally, the map and center are known in the conditioning information. | \(E[O_c(X)]=0\), \(\operatorname{Cov}(O_c,E_c)=0\), and \(\operatorname{Cov}(\phi)=\operatorname{Cov}(O_c)+\operatorname{Cov}(E_c)\). |
| Local location response | Fixed reflection center, differentiable location family \(X+h v\), and an integrable envelope allowing differentiation under the expectation. | At \(h=0\), \(E[E_c(X+hv)]\) has derivative zero. The first derivative of \(E[O_c(X+hv)]\) equals that of \(E[\phi(X+hv)]\). |
| Linear efficacy | Common local mean derivative \(b\), covariance quadratic forms, and the zero-variance conventions below. | The best local linear derivative-to-variance ratio after odd projection is at least the ratio before projection. |
| Input-center perturbation | The center error \(e\) is fixed in the conditioning information. Derivatives of \(\phi\) have an integrable uniform Hessian bound over the local segment reached by the translation \(2e\). | \(E[O_{c+e}(X)]=-E[J_\phi(X)]e+O(\|e\|^2)\). |
| Mean-one bounded factor | Actual conditional central symmetry around the used center, predictable direction and stake, and a stake with absolute value at most one. | \(1+\lambda_t\tanh(a_t^\top Y_t)\) is a nonnegative conditional mean-one factor. Fixed complete-capital mixtures preserve the resulting test martingale. |
| Working score | Predictable parameters and, for epoch rank calibration, exchangeable base-level maxima at the stated horizon and endpoint. | Gaussian working increments and their Page maxima have empirical epoch operating points under the rank assumptions. |

## Proofs and degeneracies

Reflection negates \(O_c\) and preserves \(E_c\). Averaging the odd cross-product \(O_c(E_c-E[E_c])^\top\) with its reflection gives zero. For the location family, the function \(h\mapsto E[E_c(X+hv)]\) is even by symmetry of \(U\), so its derivative at zero vanishes. The two components sum to \(\phi\), which gives the common derivative \(b\).

Let \(C_\phi=C_O+C_E\). For any direction with positive odd covariance denominator, \(a^\top C_Oa\le a^\top C_\phi a\), so its standardized local squared derivative \( (a^\top b)^2/(a^\top C_O a)\) is at least as large. A zero denominator with zero derivative contributes zero. A zero denominator with a nonzero derivative is a noiseless first-order response and gives an infinite formal ratio. The supremum over all directions with those conventions is therefore monotone, including the case \(C_O=0\). When \(b\) lies in the range of the covariance matrix \(C\), the supremum equals \(b^\top C^+b\), where \(C^+\) is the pseudoinverse. In a regular dominated family with a square-integrable score \(s_v\), \(b=\operatorname{Cov}(Z,s_v)\) for any code \(Z\) under consideration. Cauchy–Schwarz gives zero derivative on every zero-variance direction. In this regular case the supremum is the variance of the projection of \(s_v\) onto the centered linear span of the code. The exact Fisher information in the whole code is the variance of the conditional score \(E[s_v\mid Z]\) under the same regularity. These are different access classes. Finite-change KL additionally compares the entire induced laws at the two separated parameters.

For the center expansion, conditional symmetry gives \(2(c+e)-X\stackrel d=X+2e\). Taylor's formula with an integrable bound \(H(X)\) on the Hessian norm gives
\[
E[O_{c+e}(X)]=-\tfrac12 E[\phi(X+2e)-\phi(X)]
=-E[J_\phi(X)]e+r,
\qquad \|r\|\le E[H(X)]\,\|e\|^2.
\]
Without differentiability, an \(L\)-Lipschitz map gives the bound \(\|E[O_{c+e}(X)]\|\le L\|e\|\). A covariance change can change the expected Jacobian at fixed \(e\). Gaussian covariance sensitivity may also be expressed componentwise through Price's theorem under its covariance-path and regularity conditions. [Voigtlaender, generalized Price theorem](https://arxiv.org/abs/1710.03576)

## Analytic witnesses

- **A fixed center error can transmit a covariance nuisance.** Let \(X\sim N(0,\sigma^2)\) and \(\phi(x)=x+x^3/3\). Then \(E[\phi(X+2e)]=2e(1+\sigma^2)+8e^3/3\), giving \(E[O_e(X)]=-e(1+\sigma^2)-4e^3/3\). At \(e=0\) the odd mean is zero for every \(\sigma\). At fixed \(e\ne0\) the mean difference between two variances is \(-e(\sigma_1^2-\sigma_0^2)\). A latent centering constant subtracts the same quantity in both regimes.
- **Marginal symmetry can coexist with a false e-factor.** Let \(X_1\) be a fair sign and \(X_2=X_1\). Both marginals are symmetric. With the predictable direction \(a_2=X_1\), stake one and no first-day wager, \(F_2=1+\tanh(1)\) almost surely. The conditional law of \(X_2\) after \(X_1\) is revealed is a point mass. With IID fair signs, the same failure occurs if a same-day direction is set to \(a_t=X_t\).
- **Conditional mean drift and conditional exponential mean are different.** Under an IID symmetric null \(Y_t=\pm2\), the working increment with \(\theta=V=1\) is \(\ell_t=Y_t-1/2\). It has conditional mean \(-1/2\), yet \(E[e^{\ell_t}\mid\mathcal F_{t-1}]=e^{-1/2}\cosh(2)>1\). A zero-mean input supplies no Gaussian exponential calibration for this working increment.
- **An odd projection can remove a finite-change signal.** For scalar \(\phi(x)=x^2\), reflection about zero gives \(O_0=0\). The laws of \(\phi(X)\) under \(N(0,1)\) and \(N(h,1)\), \(h\ne0\), differ because their means differ by \(h^2\). They have positive KL, while the constant odd output has zero KL. The common first-order location mean derivative is zero.

A latent normalizer computed from previous observations is predictable, while correct conditional centering requires a separate assumption. When symmetry holds about the used center, odd cancellation makes \(E[F_t\mid\mathcal F_{t-1}]=1\). For working Page maxima, calibrate the joint base-level epoch statistic. For complete unit-capital mixtures use the lifetime crossing bound. For SR with fresh deposits use the ARL and finite-horizon statements at their own thresholds. [IA statistical fragment](dec28_ia_f28_i14.md) · [Shin, Ramdas and Rinaldo](https://arxiv.org/abs/2203.03532)

The reflection operator is an established projection onto a symmetry component. The proposed empirical claim concerns when nuisance leakage persists and how a specified repair affects first-hit behavior at attained risk. [Chen, Dobriban and Lee](https://jmlr.org/papers/v21/20-163.html) · [Puny et al.](https://arxiv.org/abs/2110.03336)
