# When representation rankings change in finite-episode monitoring

*Anonymous working draft. Secondary analyses of existing experiments. Pending author checks and conference typesetting.*

## Abstract

A detector must alarm before a transient change disappears. Its apparent advantage may depend on the penalty assigned to a missed episode, the calibration sample and the structure of the tested directions. We compare linear projections, predictive joint embeddings, masked reconstruction and reflected representations. In a Gaussian control, two nested projections retain the same information about a mean shift. The wider procedure incurs 2.22 more sessions of capped loss at a higher observed false-alarm rate. In a synthetic panel, the sample ordering of predictive and reconstruction codes reverses when a missed episode costs 125 instead of 64 ticks, with both paired intervals including zero. On two retrospective foreign-exchange backgrounds, all 24 useful hits of a raw predictive code under a secondary calibration policy coincide with useful alarms of unchanged controls. We distinguish loss, useful-hit counts and the incremental response to an intervention. The evidence supports conditional comparisons of monitoring procedures. It leaves the general contribution of predictive pretraining unresolved.

## 1. Question and prior work

Consider an unlabelled stream of vectors. A change in the distribution of those vectors is the target of the monitor. Our interventions shift a mean for a finite episode. The empirical comparison makes no claim about a changing conditional label mechanism. Compression can leave model information intact while changing the estimation problem faced by a detector with limited memory. Decisions also depend on how much the user values earlier detection relative to missing the episode.

[Tartakovsky et al. (2021)](https://arxiv.org/abs/2102.01310) and [Sokolov et al. (2022)](https://arxiv.org/abs/2210.17342) study transient targets. Our endpoint is an unconditional first alarm within a fixed episode under a whole-path budget. [Cao et al. (2015)](https://arxiv.org/abs/1505.06770) study sequential detection after sketching. [Chen et al. (2022)](https://doi.org/10.1111/rssb.12447) illustrate the role of high-dimensional structure. [Halme et al. (2025)](https://arxiv.org/abs/2404.05486) analyze James–Stein shrinkage for Gaussian mean changes. Their theoretical guarantees depend on the specified detection procedure.

A joint-embedding predictive architecture (JEPA) learns a representation by predicting latent targets from observed context. [Thimonier et al. (2025)](https://arxiv.org/abs/2410.05016) study masked feature prediction on tabular data. [Mahns et al. (2026)](https://proceedings.mlr.press/v306/mahns26a.html) report stronger associations with second moments than with market direction in a temporal equity model. Our question concerns a frozen representation followed by a first-alarm rule. The input, masking task and downstream endpoint differ from theirs.

## 2. Information, risk and utility

Let $X_t$ denote observation $t$, $T$ the first scored threshold crossing, $H$ the horizon and $p_H=P_0(T\le H)$ the null risk. Set $T=\infty$ in the absence of a crossing. An episode starts at $\nu$ and lasts $h$ ticks. A useful alarm satisfies $\nu\le T<\nu+h$. Write $p$ for its probability under the alternative. Define $L_c$ as $T-\nu+1$ on that event and $c\ge h$ otherwise. Prealarms consume the opportunity to detect. At $c=h$, the last useful hit and a miss have equal loss.

For methods A and B let $\Delta(c)=E[L_c^A-L_c^B]$. Since only non-useful outcomes change cost,

$$
\Delta(c)=\Delta(h)-(c-h)(p_A-p_B).
$$

This identity gives an empirical sensitivity analysis from paired first alarms alone. We report the inherited endpoint and the episode-capped one together. A paired intervention additionally uses $L_c^{\rm shifted}-L_c^{\rm unchanged}$ on a common background. This contrast can change when the useful indicator stays constant. A procedure with poor control performance can have a large apparent response to an injection. We therefore retain the two marginal losses, joint useful indicators and observed null risk.

Suppose independent Gaussian observations have covariance $\Sigma\succ0$ and mean shift $\delta$. For full-column-rank $A$, the information per changed tick in $A^\top X_t$ equals

$$
I_A=\tfrac12\delta^\top A(A^\top\Sigma A)^{-1}A^\top\delta
\le I=\tfrac12\delta^\top\Sigma^{-1}\delta.
$$

Whitening expresses this as a squared projection length divided by two. With known pre-change mean and metric, the squared norm of the standardized sum over a known changed window of length $n$ has a noncentral chi-square distribution with $d$ degrees of freedom and noncentrality $2n I_A$, where $d$ is the projected dimension. For $n=64$, $I_A=0.125$ and level .05, power is .8294 in eight and .6483 in twenty dimensions. If the direction is instead uniform in 26 whitened coordinates and independent of the subspace, the retained fraction follows a Beta distribution with parameters $d/2,(26-d)/2$ for $d<26$. Integrating the power at $I=0.125$ gives .2945 and .5005 respectively. The full radial test has power .5854. Alignment determines which comparison is relevant. The unrestricted full observation can always compute the projected rule.

For each $j\le h$, the event $\nu\le T<\nu+j$ uses at most $j$ changed observations. Its null probability is at most $\alpha$ whenever $p_H\le\alpha$ and the episode ends by $H$. For a fixed signed shift the most powerful level-$\alpha$ test uses the standardized sum in that direction. Its power bounds this event by $\Phi(\Phi^{-1}(\alpha)+\sqrt{2jI})$, with $\Phi$ the standard normal distribution function. Summing the bounds for $j<h$ and subtracting from $h$ gives a lower bound on $E[L_h]$. Each individual test has privileged access to the episode. No simultaneous attainability follows.

## 3. Representation and scoring

With a fixed center $m$ and encoder $\phi$, the odd code is $O(x)=[\phi(x)-\phi(2m-x)]/2$. Its local tangent is $D\phi(m)(x-m)$. The even component uses the corresponding sum. Under central symmetry about $m$ and an odd location score $s$, the even component is uncorrelated with both $O$ and $s$. For a square-integrable code with covariance $C$ and cross-moment $b=\operatorname{Cov}(\phi,s)$, $b^\top C^+b$ is the squared projection norm of $s$ onto the centered linear code span, with $C^+$ the Moore–Penrose inverse. The best squared linear signal-to-variance ratio cannot decrease under the odd transformation because each linear numerator stays fixed and its variance weakly decreases. This argument concerns linear access under symmetry. A scale change, center error or finite displacement can give different results. Related moment bounds are given by [Stein et al. (2013)](https://arxiv.org/abs/1306.2607).

The working detector uses strictly past means over 16, 32, 64 and 128 ticks, truncating to the available past. At each tick from 65 it computes a diagonal precision from a regularized second moment over 64 previous rows. It shrinks each mean toward zero by a positive-part James–Stein factor and caps the resulting metric norm at one. With $M$ the working precision, $\theta$ the capped estimate and $x$ the current normalized code, the increment is $\theta^\top M(x-\theta/2)$. A Page recursion adds the increment to the previous statistic and truncates below at zero. The first crossing uses the maximum over windows. Calibration uses one joint maximum per path.

For $n_{\rm cal}$ exchangeable null calibration maxima and a further jointly exchangeable maximum conditional on the frozen fit, a strict cutoff at the $k$th largest calibration maximum bounds marginal risk by $k/(n_{\rm cal}+1)$. This follows by ranking the new maximum, with ties conservative. Risk at a particular fitted threshold varies. We use held-out null paths to estimate that risk at the realized cutoff. [Tango (1998)](https://pubmed.ncbi.nlm.nih.gov/9595618/) supplies an asymptotic paired score comparison.

## 4. Controlled comparisons

### Equal retained information in a fitted Gaussian law

A 26-dimensional fitted Gaussian model uses a leading principal-axis displacement of half a training standard deviation over ticks 81–144 of 180. The first 64 observations initialize the detector. We compare principal component analysis (PCA) at widths eight and twenty with a privileged procedure receiving the leading axis alone. The direction sign is withheld. All three retain 0.125 nats per changed tick. Each uses its own strict rank-488 threshold on 512 calibration epochs. Signs share each of 128 alternative bases.

| Procedure | Null alarms / 1,024 | Useful hits / 256 signed settings | Mean $L_{64}$ |
|---|---:|---:|---:|
| Leading axis supplied | 32 | 217 | 39.61 |
| PCA8 | 32 | 99 | 56.11 |
| PCA20 | 54 | 68 | 58.34 |

The paired PCA20 minus PCA8 loss difference is 2.223 sessions with standard error 0.900. The matched difference after subtracting unchanged losses is 3.129 with standard error 0.804. Each estimate conditions on one fit and calibration. The wider procedure has more zero-gain updates in every window. The single-axis reference changes the estimation problem and the shrinkage dimension simultaneously.

In a secondary numerical audit the Gaussian synthesis and standardized PCA maps cancel algebraically, leaving prefixes of a common standard-normal vector. The standardized reconstruction reproduces the reported cutoffs to within $10^{-10}$ and the marginal alarm counts. It yields 43 null alarms exclusive to PCA20 and 21 exclusive to PCA8. The 90% paired score interval for the risk difference spans 0.88 to 3.49 percentage points. The comparison does not meet a one-point equivalence margin.

### Miss cost and fitted worlds

Two previously fixed synthetic panels have 64 coordinates with shared and private factors. The private scale doubles at tick 126 on both null and changed paths. A positive shared mean episode lasts through tick 189. Scoring runs through 375. Each world has one fitted encoder and one initialization. A common per-arm cutoff takes the larger of the clean and doubled-scale thresholds calibrated on 2,048 bases per condition. There are 256 alternative and 4,096 held-out null bases per world and condition.

| Panel | Representation | Useful hits | Null alarms | $L_{64}$ | $L_{125}$ |
|---|---|---:|---:|---:|---:|
| A | Odd JEPA | 178 | 187 | 49.79 | 68.38 |
| A | Odd reconstruction | 168 | 225 | 48.21 | 69.18 |
| A | JEPA tangent | 97 | 183 | 56.99 | 94.88 |
| B | Odd JEPA | 185 | 227 | 46.74 | 63.66 |
| B | Odd reconstruction | 123 | 194 | 53.63 | 85.32 |
| B | JEPA tangent | 218 | 195 | 41.56 | 50.61 |

![Odd JEPA minus odd reconstruction at miss costs 64 through 125](miss_cost.png)

*Figure 1. Negative differences favor odd JEPA. Shading gives pointwise 95% paired Wald intervals conditional on fit, calibration and score bank. Axes differ between panels. Both use the private-scale intervention.*

On panel A the empirical predictive-minus-reconstruction difference changes sign at $c=104.4$ ticks. The paired intervals are [−0.39, 3.55] at 64 and [−5.69, 4.08] at 125. Let $a$ be the estimated difference at 64 and $b$ the estimated difference in useful-hit rates. The three reported paired variances of $a$, $b$ and $a-61b$ determine their covariance by expansion. Inverting the pointwise Wald tests for $a-(c-64)b=0$ leaves every $c\ge64$ compatible with indifference. The sample crossing does not locate a population transition. On panel B the corresponding intervals exclude zero at both endpoints, with more observed null alarms for JEPA. The tangent-minus-odd contrast changes sign between panels under both penalties. At cost 125 the paired differences are 26.50 [21.98, 31.02] and −13.04 [−16.86, −9.23] ticks, with pointwise 95% intervals conditional on fit and calibration. World, training and calibration vary together. Width-four PCA, a dimension-unmatched reference, records 219 and 221 useful hits with 168 and 212 null alarms.

## 5. Retrospective exchange-rate case

Source: ECB statistics. All detector measures are derived calculations on indicative reference rates from a historical archive that can include revisions. The 2008–2019 study uses 26 currencies selected on 769 training returns. Neural models share width eight, 40 epochs and 120 updates. Counting matrix and attention products gives about 1.40 times more training work for JEPA than reconstruction. The historical permutation control independently shuffles training columns and thus changes visible dependence. An affine predictor of frozen teacher outputs reduces development mean squared error by 41.6% and 40.2% relative to the original predictor at the two initializations. The targets differ across initializations.

Each of 20 arms has a strict cutoff at the maximum of three calibration epochs. A 25% marginal upper bound would require exchangeability with a further null epoch. The dated epochs have unknown null status. Only one odd reconstruction arm alarms once on two common evaluation epochs of 116 scored sessions each. Two separate backgrounds host all injected changes. Six targets, two sizes, two durations and two signs give 48 settings per background. These settings are dependent.

For the leading training axis, PCA4, PCA8 and PCA20 record 12, 8 and 0 useful hits out of 16 at their respective cutoffs despite preserving the same fitted Gaussian proxy. Removing the most influential calibration epoch in a fixed diagnostic changes PCA20 from zero to four useful alarms out of four, with an alarm on one of two unchanged controls. The original cutoff remains primary.

Odd reconstruction matches or exceeds odd JEPA in leading-axis counts in each primary comparison. At initialization zero on the second background both detect seven of eight settings, while mean episode-capped losses are 19.75 and 18.75 respectively. Under a secondary block-resampled calibration, raw JEPA has 24 useful hits on the second background, all shared with useful unchanged alarms. Average losses are 40.25 versus 41.00. Under a separately recalibrated volatility intervention, odd reconstruction records 37 useful hits against 48 useful unchanged settings. The mean paired difference is +5.83 sessions. Odd JEPA gains ten useful settings and loses none relative to its own unchanged control, with a paired difference of −6.15 sessions. These volatility contrasts reuse one background and method-specific thresholds.

## 6. Limitations and implications

Information retention, a useful-hit count and a chosen loss answer different questions. Our comparisons rely on a specified score bank and few fits. The omission of a clean pairing-only control in the historical training comparison limits predictive attribution. Historical exposure cannot establish prospective false-alarm probabilities. A wider range of independent worlds, matched training interventions and better-resolved operating points would be needed for general claims. The present results concern distributional monitoring and provide no trading or deployment recommendation.

## Impact Statement

A detector that reacts to nuisance changes may consume incident-response capacity or trigger premature actions. Reporting unchanged-background alarms and score-dependent uncertainty can reduce overinterpretation of retrospective demonstrations. Application-specific costs and prospective validation remain necessary.

## AI Disclosure Statement

Generative AI tools contributed to research planning, implementation proposals, analytical checks, numerical reanalysis and manuscript drafting. The experimental workflow used Codex for orchestration and Claude Code for scientific implementation and review. ChatGPT assisted with this draft and the secondary audit. Human authors must verify the final claims, proof details, code, references and data-use terms before submission. This working statement requires updating to describe checks actually completed.

## References

The linked author–year citations in the working text identify the sources. The typeset version requires a checked bibliography and complete experimental appendix.
