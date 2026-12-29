# Finite-episode Gaussian calculations (MI01)

Every number here is derived from the stated model; nothing is fitted or measured. `python experiments/mechanism30_ia_mi01.py` writes the power table `mi01_power.csv`, the figure `mi01_power.{png,pdf}` drawn from that table, and the bounds `mi01_envelope.csv`. Settings: $D=26$, $d\in\{1,4,8,20,26\}$, $I\in\{0.03125,0.125\}$ per tick, $h\in\{32,64\}$, $\alpha=0.05$.

## Assumptions

Rows are independent, $N(\mu,\Sigma)$ before the change and $N(\mu+\delta,\Sigma)$ on changed ticks, with a common known positive-definite $\Sigma$, known $\mu$ and exact whitening. The power calculation takes $n$ known changed rows and one look. The episode bound allows any stopping rule with null risk $P_0(T\le H)\le\alpha$ and an episode inside the record, $\nu+h-1\le H$. The Beta law also needs a whitened shift direction that is uniform on the sphere and independent of the retained subspace. None of these results transfers to ECB history or dependent W data without a separate proof.

## Information and retention

The per-tick information is $I=\delta^\top\Sigma^{-1}\delta/2$. For $A$ of full column rank $d$, $I_A=\delta^\top A(A^\top\Sigma A)^{-1}A^\top\delta/2$. Put $\theta=\Sigma^{-1/2}\delta$ and $B=\Sigma^{1/2}A$. Then $I=\|\theta\|^2/2$ and $I_A=\|P_B\theta\|^2/2$, with $P_B$ the orthogonal projector on the column space of $B$. So $I_A\le I$, with equality iff $\delta$ is in the column space of $\Sigma A$, and $r=I_A/I\in[0,1]$ for $I>0$. At $I=0$ both vanish and $r$ is undefined. For any fixed measurable representation the data-processing inequality says that path KL divergence cannot increase.

## Fixed-sample power

**Signed oracle.** With $\delta$ known, the most powerful test uses the one-dimensional sum $\theta^\top\sum_t\Sigma^{-1/2}(X_t-\mu)$ and has power $\Phi(\Phi^{-1}(\alpha)+\sqrt{2nI})$. **Radial benchmark.** With only the subspace known, let $Y_t=(A^\top\Sigma A)^{-1/2}A^\top(X_t-\mu)$. Then $n\|\bar Y\|^2$ is $\chi^2_d$ under the null and $\chi^2_d(2nI_A)$ under the alternative, and power is the noncentral survival function at the central $1-\alpha$ quantile. At $d=1$ this is the two-sided $z$ test, so it stays below the signed oracle even at $r=1$: that gap is the price of an unknown sign.

**Beta mixture.** Write the uniform direction as $g/\|g\|$ with $g\sim N(0,I_D)$. The retained part $\|Pg\|^2\sim\chi^2_d$ and the rest $\sim\chi^2_{D-d}$ are independent, so $r\sim\mathrm{Beta}(d/2,(D-d)/2)$ for $d<D$, and $r=1$ at $d=D$. The table averages power over this law. The row $r=d/D$ is power at $E[r]$, shown only as an illustration. The two differ because power is a nonlinear function of $r$: it is convex near zero for every listed $d$ (where $\chi^2_{d,0.95}>d+2$) and must flatten as it saturates, so the sign of the gap depends on $nI$.

**Why the radius.** Let $S=\sum_tY_t$ and let the retained direction $u$ be uniform with $\|\eta\|^2=2I_A$. The averaged likelihood ratio is $e^{-nI_A}E_u\exp(\|\eta\|\langle u,S\rangle)$. Pairing $u$ with $-u$ turns the exponential into $\cosh(\|\eta\|\langle u,S\rangle)$, so the ratio is a strictly increasing function of $\|S\|$ for $I_A>0$. A mixture over radii keeps this monotonicity. By Neyman–Pearson the radial test therefore has the largest direction-averaged power among level-$\alpha$ tests of the projection.

## Minimum n and crossover

All inversions are done on the real noncentrality $\lambda=2nI$; $n$ is rounded up only at the end. The signed oracle at power 0.8 needs $\lambda=(z_{0.95}+z_{0.8})^2\approx6.183$, hence $n\approx98.92$ and $24.73$, so 99 and 25 ticks at the two values of $I$. The two-sided $d=1$, $r=1$ test needs $\lambda\approx7.849$, so 126 and 32 ticks. The other cases are in `n80_real` and `n80_min`. These are sample sizes for one look at known changed rows, not detection delays.

**The crossover is in the retention $r$.** It is the $r^*$ at which the $d$-dimensional radius has the same power as the full $D$-dimensional radius at the same $n$ and $I$. For $d<D$ and $nI>0$ it exists, is unique and lies in $(0,1)$. Power increases strictly in $r$. At $r=0$ it is $\alpha$, below the full radius. At $r=1$ the $d$-radius is the most powerful test on average over directions in the retained subspace, while the full radius is another level-$\alpha$ test with constant power over those directions, so the $d$-radius is strictly better. Column `r_cross_at_n` gives $r^*$ at $n=h$. Column `r_cross_at_power80` gives $\lambda_d(0.8)/\lambda_D(0.8)$, which does not depend on $I$.

**When there is none.** At $d=D$ the tests coincide, and at $nI=0$ every $r$ ties. Under the Beta mixture there is no crossover for any $n$: for a uniform direction in all $D$ dimensions the full radius is the most powerful test on average, and the projected radius is one of its level-$\alpha$ competitors, so the projection is strictly worse for $d<D$ and $nI>0$. A projection beats the full radius only when its retention exceeds $r^*$. This is a comparison of two tests, not a universal dimension tax, because a procedure with full information can compute the projection and emulate it. The H6/H7 fluid approximation is a distinct calculation.

## Endpoint loss and penalty

With one first alarm $T$ (infinite if none), a valid path is a prealarm ($T<\nu$), useful ($\nu\le T<\nu+h$), late ($\nu+h\le T\le H$) or a miss. Invalid paths are counted separately, and expectations below are over valid paths. For $c\ge h$ fixed in advance, $L_c=T-\nu+1$ on useful paths and $c$ otherwise. $L_h$ ties an alarm on the last useful tick with a miss, so the useful probability $p$ is reported next to it. The loss is not a restricted mean of $T$, a conditional delay, a Lorden delay or an average run length.

Since $L_c-L_h=(c-h)\mathbf 1\{\text{not useful}\}$, $E[L_c]=E[L_h]+(c-h)(1-p)$. For arms A minus B, $\Delta(c)=\Delta(h)-(c-h)(p_A-p_B)$. If $p_A\ne p_B$ the zero is $c^*=h+\Delta(h)/(p_A-p_B)$. It is an admissible penalty only if $c^*\ge h$; otherwise the sign is constant over all $c\ge h$. If $p_A=p_B$ the difference is constant in $c$. For $c=64$ the added penalty is $32(1-p)$ at $h=32$ and zero at $h=64$.

## Finite-episode lower bound

Let $A_j=\{\nu\le T\le\nu+j-1\}$ for $j\le h$, and let $\delta$ be fixed and known. $A_j$ is determined by training, calibration, pre-change rows, any independent randomization and at most $j$ changed rows. Everything except the changed rows has the same law under $P_0$ and $P_1$, so the likelihood ratio involves those $j$ rows only. Also $P_0(A_j)\le P_0(T\le H)\le\alpha$. Neyman–Pearson gives $P_1(A_j)\le\beta_j=\Phi(\Phi^{-1}(\alpha)+\sqrt{2jI})$. Because $h-L_h=\sum_{j=1}^{h-1}\mathbf 1_{A_j}$, $E[L_h]=h-\sum_{j=1}^{h-1}P_1(A_j)\ge h-\sum_{j=1}^{h-1}\beta_j$, and for $c\ge h$ the penalty identity adds at least $(c-h)(1-\beta_h)$. The probability space is that of the guarantee: for rank calibration it is marginal over CAL, and the bound is then not a statement for a given CAL draw.

| $I$ | $h$ | $hI$ | signed useful bound $\beta_h$ | KL bound using only $\alpha$, $j=h$ |
|---|---|---|---|---|
| 0.03125 | 32 | 1 | 0.409 | informative |
| 0.03125 | 64 | 2 | 0.639 | informative |
| 0.125 | 32 | 4 | 0.882 | vacuous |
| 0.125 | 64 | 8 | 0.991 | vacuous |

At $h=32$ the $L_{64}$ penalty is thus at least about 18.9 ticks for $I=0.03125$ and 3.8 ticks for $I=0.125$; the summed bounds are in `loss_h_min` and `loss_c_min`. Data processing also gives $\mathrm{kl}(P_1(A_j)\|P_0(A_j))\le jI$. Using only $P_0(A_j)\le\alpha$, this allows $P_1(A_j)=1$ once $jI\ge\log(1/\alpha)\approx2.996$, hence the vacuous rows. Neither bound converts into an average-run-length or anytime statement.

**Nonattainability.** Each $\beta_j$ is attained by its own test, but no single stopping rule attains all of them. Equality at $j$ forces $P_0(A_j)=\alpha$. The $A_j$ are nested, so equality at $j=1,2$ makes $A_1$ and $A_2$ equal up to a null set, giving $P_1(A_2)=\beta_1<\beta_2$, a contradiction for $I>0$. The loss bound is therefore strict for $h\ge3$. It limits every rule; it is not the performance of one, and the size of the gap is not derived here.

**Unknown orientation.** If the retained direction is uniform with fixed retained norm and the rule sees only the projection, the same argument with the averaged likelihood bounds the direction average of $P_1(A_j)$ by the radial power at $2jI_A$. If the direction is uniform in all $D$ dimensions, the bound is the Beta-mixture power. Neither holds direction by direction: an arbitrary rule may favour one direction, where only the signed bound applies.

## Standard results and interpretation

The information identities, data processing, Neyman–Pearson, the central and noncentral $\chi^2$ laws, the Beta law and the spherical averaging argument are textbook results. The loss bound is an elementary sum of Neyman–Pearson bounds. Specific to this project are only the readings: $r^*$ as a break-even retention against the full radius, and $c^*$ as the penalty at which an arm comparison changes sign. The setting, a change of finite duration that must be caught within a window under a false-alarm constraint, is that of transient change detection, which uses related criteria. Tartakovsky et al. (2021) use a local false-alarm constraint and a maximin criterion. [Transient change detection](https://arxiv.org/abs/2102.01310)
