# Article C | Information, calibration and detection

Initial IA fragment for F28-I14. The evidence below is pinned to the audited IA baseline and previously published L4 aggregates. New F28 results enter the main evidence manifest only after review. L4 owns manuscript integration.

## Accessible information and the alarm mechanism

Conditional on frozen training and the same available side information, a causal representation and score path satisfy the data-processing inequality. If \(X_{1:H}\) is the input and \(Z_{1:H}\) is the representation, \(D(P_1^Z\|P_0^Z)\leq D(P_1^X\|P_0^X)\). A finite bank can still detect earlier when the representation makes more of the retained change accessible to that bank. The deployment comparison holds the score family, access, endpoint and calibration scope explicit. At a fixed horizon, equal terminal KL permits different KL accrual and different first-hit behavior.

An input reflection at \(c\) gives the odd projection \(o_c(x)=[g(x)-g(2c-x)]/2\). Conditional symmetry around the true center \(\mu_t\), together with a predictable \(g_t\), implies \(E_0[o_{\mu_t}(X_t)\mid\mathcal F_{t-1}]=0\) whenever the expectations exist. If \(g_t\) is \(L_t\)-Lipschitz, then
\[
\|E_0[o_{c_t}(X_t)\mid\mathcal F_{t-1}]\|
\le L_t\|c_t-\mu_t\|.
\]
To see this, write \(X_t=\mu_t+Y_t\). Conditional symmetry equates the laws of \(2c_t-X_t\) and \(X_t+2(c_t-\mu_t)\). Lipschitz continuity bounds the expected difference of the two evaluations, and the factor \(1/2\) gives the stated bound. An empirical estimate of \(c_t\) alone supplies neither a bound on center error nor conditional symmetry. Gaussian covariance sensitivity of a nonlinear feature expectation is a mechanism under the hypotheses of Price's theorem. [Voigtlaender, generalized Price theorem](https://arxiv.org/abs/1710.03576)

## Assumptions and error guarantees

Let \(M_i=\max_{t\le H} S_{it}\) be the complete-path maximum for a frozen rule over one base epoch. With \(n\) CAL epochs, set \(k=\lceil(n+1)(1-\alpha)\rceil\) and use strict crossing of \(M_{(k)}\), with an infinite threshold when \(k>n\).

| Reading | Assumption | Quantity controlled or estimated |
|---|---|---|
| Epoch rank calibration | Conditional on frozen design and FIT, the CAL and new null maxima are exchangeable at the same horizon, stratum and base-level endpoint. | \(P_0(M_{\rm new}>M_{(k)}\mid{\rm FIT})\le (n+1-k)/(n+1)\), averaging over CAL. |
| Conditional risk after CAL | For a fixed realized CAL threshold, independent HOLD bases follow the chosen null. IID continuous maxima conditional on FIT are additionally required for the exact calibration-realization law. | HOLD estimates \(q=P_0(M_{\rm new}>M_{(k)}\mid{\rm FIT,CAL})\). Under the continuous IID condition, \(q\sim{\rm Beta}(n+1-k,k)\) across CAL when \(1\le k\le n\). |
| Page working score | Choose the score, fixed or predictable allowance, and channel reduction in advance. Use separate complete-path null maxima for strict CAL. | The Page recurrence \(W_t=\max(0,W_{t-1}+s_t-d_t)\) supplies a score path. Its rank-calibrated result inherits the epoch scope above. |
| Bounded factor | Let \(B_t\in[-1,1]\) be conditionally odd about the true center, or let predictable \(a_t\ge0\) upper-bound \(E_0[B_t\mid\mathcal F_{t-1}]\). | \(F_t=(1+B_t)/(1+a_t)\) is nonnegative with conditional mean at most one. For an independent FIT coverage event of failure probability at most \(\delta\), prescribe the factor bound for every FIT in that event and budget any remaining crossing error separately. |
| Complete capital mixture | Each component starts from one and is a nonnegative test supermartingale under the same filtration and null. Fix nonnegative weights of total mass at most one and retain unallocated and unopened capital. | The mixed capital \(C_t\) starts from one and satisfies \(P_0(\sup_t C_t\ge1/\alpha)\le\alpha\). Linear expectation permits dependent components. |
| Shiryaev–Roberts | Under the same conditional factor bound, \(R_t=(1+R_{t-1})F_t\) with \(R_0=0\) starts one unit per tick. | For \(T=\inf\{t:R_t\ge\gamma\}\), \(P_0(T\le H)\le H/\gamma\) and \(E_0T\ge\gamma\) on an uncapped run. Censored follow-up estimates restricted run length. |

For the rank bound, break ties randomly for the proof. A strict exceedance requires the new rank to exceed \(k\), and the rank is uniform under exchangeability. With continuous independent maxima, transforming the \(k\)-th order statistic by its conditional CDF gives a Beta law for its percentile and hence the stated tail law. For the SR bound, \(R_t-t\) is a supermartingale and bounded stopping gives \(\gamma P_0(T\le H)\le E_0[\min(T,H)]\). The limit yields the ARL bound if the run is almost surely finite. Positive probability of an infinite run gives infinite ARL. [Shin, Ramdas and Rinaldo, e-detectors](https://arxiv.org/abs/2203.03532)

Positive orientation is the primary parity deployment endpoint. Historical base-any outcomes couple both signs and retain their own threshold and base denominator. For an onset \(t_0\) and final useful day \(t_1\) retained in the protocol, count the first alarm in \([t_0,t_1]\) as useful. Report earlier alarms, later or absent alarm counts, capped loss and delay conditional on a useful hit. Compute paired uncertainty over independent bases, reducing reflected signs within each base when pooled. Label data with distinct PRETRAIN/FIT/NORM/DEV/CAL/HOLD/ALT roles.

## Published evidence for risk and detection

| Contrast | HOLD crossings | Useful ALT hits | Interpretation |
|---|---:|---:|---|
| C05, simultaneous MARKET, marginal or fixed versus rolling | 50, 50, 52 / 1,024 | 88, 88, 102 / 256 | The historical START timing had nuisance at day 1 and differs from this day-126 comparison. [C05](dec27_ia_c05.md) |
| C14, GARCH-t7 QUARTER_X2 full score, known-family versus broad CAL | 58, 41 / 1,024 | 189, 165 / 256 | Calibration scope changes the operating point on identical scores. [C14](dec27_ia_c14_pilot.md) |
| C17, private target, shared-only versus joint maximum versus half-half capital | 53, 58, 59 / 1,024 | 2, 198, 198 / 256 | The two-channel results use fixed privileged axes and fresh paired references. Joint max at the shared-only cutoff crosses on 109/1,024 HOLD paths. [C17](dec27_ia_c17.md) |
| C18, empirical start mixture versus SR | 42, 43 / 1,024 | 207, 212 / 256 | SR at capital 252 gives 757/1,024 epoch HOLD crossings and 84/256 ALT prealarms. Epoch risk and ARL remain distinct. [C18](dec27_ia_c18.md) |

## Published evidence that bounds the claims

| Diagnostic | Result | Scope |
|---|---|---|
| C11, fresh, reused and correlated references | 217, 0 and 140 useful hits out of 256, with 59, 45 and 51 HOLD crossings out of 1,024 at their empirical thresholds. | The fresh-pair analytic guarantee requires exchangeability at each revelation. [C11](dec27_ia_c11_pilot.md) |
| C12, exact K239 R1 full-minus-diagonal | Recall point estimates +3.13 and +2.73 percentage points across the two selected GARCH-t7 strata at nominal 5%. Both paired intervals include zero. | The selected K239 design leaves a benefit unresolved. [C12](dec27_ia_c12_pilot.md) |
| C15, RMS crossed with fixed Schur | In simultaneous MARKET, RMS-on arms detect 256/256 compared with 68 and 71/256 with RMS off. All six pointwise recall interaction intervals include zero. | The center and CAL scope matter to comparison with C05. [C15](dec27_ia_c15_pilot.md) |
| C16, raw versus fitted residuals at equal day-375 path KL | 8 and 5 useful hits out of 256, with 45 and 42 HOLD crossings out of 1,024. | Full-path KL matching leaves a different evidence-accrual path. The privileged log likelihoods are a separate measurement. [C16](dec27_ia_c16_pilot.md) |
| B03, PRIVATE_SCALE_X2, JEPA versus reconstruction | 129 versus 31 useful hits out of 256 with MEAN_BANK and 31 versus 60 with RAW_LR_JS. Matching null counts are 44 versus 42 and 47 versus 46 out of 1,024 base-any paths, respectively. | The ordering depends on the accumulator. These are frozen local synthetic features, with each signed BASE pair counted once for null risk. [C19 evidence](dec27_ia_c19.md) |

## Related work and manuscript boundary

T-JEPA provides predictive masked tabular embeddings. LeJEPA studies downstream prediction risk and a Gaussianity regularizer. The recent tabular JEPA recipe reports an objective-survival comparison under a different training design. These source scopes leave the sequential nuisance problem for the present study. [Thimonier et al., 2025, primary abstract](https://arxiv.org/abs/2410.05016) · [Balestriero and LeCun, 2025, primary abstract](https://arxiv.org/abs/2511.08544) · [Jeon, Cho and Suh, 2026, primary abstract only](https://arxiv.org/abs/2609.25541)

Group orbit averaging and frame averaging establish the symmetry operators. James–Stein window-limited CuSum studies independent Gaussian streams with its own observation and shift model. Nuisance-change GLR work similarly distinguishes critical from nuisance changes under explicit likelihood structure. Our empirical comparison concerns the consequences of nuisance leakage for learned or fixed representations and their calibrated detectors. [Chen, Dobriban and Lee, 2020, primary abstract](https://jmlr.org/papers/v21/20-163.html) · [Puny et al., 2022, primary abstract](https://arxiv.org/abs/2110.03336) · [Halme, Veeravalli and Koivunen, 2025, primary abstract](https://arxiv.org/abs/2404.05486) · [Lau and Tay, 2019, primary abstract](https://arxiv.org/abs/1902.03460)

Wei and Xie's kernel scan provides an author-source comparator. Cobb et al. use time-varying calibration for a memoryless false-detection rate. Recent conformity-based change detection treats independent observations with a rank-based filtration, and recent dependent-kernel monitoring provides asymptotic run-length calibration under its own assumptions. Those readings differ from a complete-path empirical epoch threshold on the present synthetic inputs. [Wei and Xie, 2026, publisher abstract and metadata](https://academic.oup.com/jrsssb/article/88/4/1251/8470848) · [Cobb et al., 2022, primary abstract](https://proceedings.mlr.press/v151/cobb22a.html) · [Bhattacharyya and Ramdas, 2026, primary abstract](https://arxiv.org/abs/2609.27179) · [Boniece, Horváth and Trapani, 2026, primary abstract](https://arxiv.org/abs/2608.26422)

The experiments isolate fixed target and nuisance mechanisms on synthetic paths. Cross-host B03/B07 addresses the local frozen-representation bridge. Native financial deployment, broad invariance across nuisance families and universal equal risk remain open. F28-I01's empirical kernel comparison enters this fragment after receipt, DEV and final-cohort review.
