REVIEW Uniform-start mixture detector: stability, martingale scope, calibration, paired gates and disclosure

**Basis.** This is a hand derivation from the supplied text only. Nothing was executed and no results were seen. Nothing below says that any gate passed or that safety was observed.

**Overall conclusion.** The design is internally consistent if its claims stay within the scopes below. I found no error in the displayed recursion. The main risks are over-reading:
- C outside the shared law
- transported empirical cuts
- CAL2 agreement
- "hit" at tick 250
- the strength of the paired gates

## A. Recursion and numerical stability

**A1. The recursion is correct.**
- The code gives S_t = F_t(1 + S_{t-1}) with S_0 = 0, so S_t = Σ_{s≤t} Π_{j=s..t} F_j for each persistent sign.
- Pooling then gives E_t = [(H−t) + (1/16) Σ_a S_{t,a}]/H.
- This is a uniform mixture over starts 1..H, with E_0 = 1 and E_H = pooled S_H/H. Removing the waiting mass at t = H is exact, not an approximation.
- Pooling the signs before updating would be a different statistic. The code does not do that.

**A2. The indexing is correct, conditional on array layout.**
- The five factor arms must be ordered M, C, SM, SC, G, and `scores` must be an ordinary ndarray. The chained assignment then writes through a view.
- Index 4 is the equal mixture of the complete SM and SC processes, as stated.

**A3. Log-domain computation is necessary for C.**
- Each ratio is maximised with x along a. With ||a||² = 0.5, the maximum solves r(r−√0.5) = 5, so r ≈ 2.617 and the ratio is about 1.370.
- The largest one-tick factors are about 5.65 for M and, at v = 0, about 70.2 for C.
- Over 250 ticks, C's log product can approach 1063, above the double-precision linear limit of about 709.8.
- SM and SC factors lie strictly between 0 and 2. G is unbounded.
- The −inf initialisation is handled correctly by `logaddexp`.

**A4. Protected arms carry no information at tick 1.**
- The candidate set is closed under negation, and F_{−a}(y) = F_a(−y) = 2 − F_a(y). The pooled first-tick value is therefore exactly 1.
- Hence E_1 = 1 for SM, SC and P for every observation, up to rounding.
- **Consequence:** these arms detect persistence of sign across ticks. No first-tick alarm above 1 is possible in this statistic.

## B. Martingale scope

**B1. Shared law: M and C are exact likelihood-ratio martingales.**
- The multiplier sqrt(5/χ²_7) gives a density proportional to (5+||y||²)^{−(7+p)/2}. The exponents are 5.5 for p = 4 and 13.5 for p = 20, matching the code.
- Independent days then give E[S_t | past] = 1 + S_{t-1}, which cancels the loss of waiting mass.

**B2. Independent scales: the arms separate cleanly.** I assume one multiplier applies to x and the other to v.
- M, SM and G depend only on x, whose marginal law is unchanged. Their path laws are identical in both worlds. Shared-CAL1 cuts therefore keep their marginal guarantee for these arms, and any cross-world difference is Monte Carlo variation.
- C loses its likelihood-ratio justification. Exact conditional counterexample: at v = 0, C's factor equals M's factor to the power 27/11. M's factor has mean 1 and is not constant, so Jensen's inequality makes C's conditional mean strictly greater than 1. By continuity this holds on a neighbourhood of v = 0 with positive probability.
- I have not established whether C's mean averaged over v exceeds 1. The correct statement is "no guarantee", not "proved invalid overall".
- SC and P keep their martingale property, but their shared empirical cuts are not guaranteed to transfer.

**B3. Protected arms need only conditional sign symmetry.**
- Given the past, y_t and −y_t must have the same law. This holds in both worlds.
- Ville's inequality then gives P(max E ≥ 20) ≤ 0.05 for SM, SC and P individually.
- It does not give 0.05 for the rule "SM or SC crosses". The union bound for that rule is 0.10.

**B4. G is a reference, not an e-process here.** Under Student tails E[exp(a'x)] is infinite, so G's factor has infinite null mean. Only an empirical cut can support G, and only for the law that generated the cut.

## C. Calibration

**C1. The rank rule is correct.**
- With m = 32768, the rank is floor(32769/20) = 1638.
- Strict crossing gives a marginal false-alarm probability of at most 1638/32769 ≈ 0.04999, per arm and per matching world. Ties are conservative.
- The infinite-cut branch is not reached at this m.

**C2. The guarantee averages over calibration draws.**
- For continuous maxima, the realised rate given the cut is Beta(1638, 31131), with standard deviation about 0.0012. A particular sealed cut may have a true rate slightly above 0.05.
- The guarantee is not simultaneous over arms, worlds or readings.

**C3. CAL1 and CAL2 are not two evaluations.** They are independent calibrations read on the same paths. Agreement shows low sensitivity to calibration noise. It is not replication and must not increase n. CAL1 must remain the sole primary reading.

## D. Loss arithmetic

**D1. Exact identity.** Let U = 1 if onset ≤ T ≤ onset+63.
- If U = 1, both losses equal T−onset+1, which lies in 1..64. If U = 0, they are 64 and 125.
- Therefore **L125 = L64 + 61(1−U)** on every path.
- For paired contrasts, **Δmean L125 = Δmean L64 − 61·Δ(useful-hit rate)**.

**D2. L64 cannot separate a last-tick hit from a miss.** T = onset+63 gives 64, and so does a miss. L125 separates them as 64 and 125.

**D3. The two losses can reverse an ordering.**

| Arm | Base 1 | Base 2 | Mean L64 | Mean L125 |
|---|---|---|---|---|
| A | loss 1 | miss | 32.5 | 63 |
| B | loss 40 | loss 40 | 40 | 40 |

L64 favours A and L125 favours B. The primary conclusion is therefore specific to the 125 penalty.

**D4. "A tick-250 crossing is a hit" needs qualification.**
- It is always an alarm within the horizon. It is useful only if 187 ≤ onset ≤ 250.
- Counterexample: with onset 81, the useful window ends at 144, so T = 250 is an alarm but has loss c.
- **Consequence:** disclose "any alarm by H" and "useful hit" as separate quantities.

**D5. Early alarms are charged as misses.** T < onset gives loss c, so L125 combines delay, missed detection and pre-onset false alarm.

## E. Paired gates

**E1. The conjunction is coherent.** Every component must pass, so an intersection-union argument needs no multiplicity correction for this single primary claim. Secondary arms, worlds, onsets and CAL2 are not covered.

**E2. The components have different inferential status.**
- **Binomial uppers:** exact given the sealed cuts, if HOLD bases are independent of calibration and each other. Passing supports a rate of at most 0.06 for each arm, not 0.05.
- **Tango interval:** the 90% two-sided interval corresponds to two one-sided 5% tests, but it is asymptotic. Passing supports a difference within ±0.01, not equality.
- **Paired t bound:** also approximate. Boundedness of L125 helps at large n but does not make it exact.

**E3. One ambiguity needs fixing in the text.** "Paired 95% t upper endpoint" could mean a one-sided 95% bound or the upper end of a two-sided 95% interval (one-sided 2.5%). State which was frozen.

**E4. The number of bases is not supplied, so gate feasibility cannot be assessed.** With zero discordant pairs, the Tango limits are ±z²/(n+z²) with z² ≈ 2.706, so the equivalence gate cannot pass below n = 268. Realistic discordance requires more.

**E5. What a full pass would mean.**
- It would support a lower mean L125 for C than M, under the shared law, the tested alternative, the CAL1 cuts and this loss.
- It would not show a practically large gain, since no minimum effect is required.
- It would not show superiority at exactly equal false-alarm rates, superiority under L64, or robustness to independent scales.

## F. Independent units

- The independent unit is the base path. The 250 ticks, 16 signs, start times, six arms, multiple onsets on one base and two calibration readings are repeated views of it.
- If a base has several onsets, average within base before the t interval.
- C and M must be paired on the same base and policy reading, as specified.
- Unchanged twins share the ALT background. They support within-base contrasts but cannot be added to HOLD's binomial denominator.

## G. Historical check

**G1. Exact scope.** With fixed histories, a frozen zero-offset linear projection and independent fair daily signs, flipping the raw day flips all of y. SM, SC and P are then exact martingales under the sign randomization, and the threshold of 20 is valid. A nonzero offset would break this.

**G2. M, C and G are not protected by sign flips.** Counterexample for M: take x along a with norm about 2.617. The pooled one-tick value is about 1.243 for both x and −x, so its sign-randomized mean is about 1.243, not 1.

**G3. Transported empirical cuts have no rank guarantee.**
- Counterexample: if the older block projects to zero every day, protected E_t is always 1 and the cut is 1.
- Suppose a later window begins with two days of the same nonzero projection u for which the pooled F_a(u) are not all equal. Matching signs, with probability 1/2, give E_2 > 1.
- The crossing probability is then at least 1/2. The threshold of 20 remains valid.

**G4. Uncertainty is conditional.** Independent window and sign draws quantify Monte Carlo error given these histories. Overlapping windows do not create new market days, and two later blocks give only a descriptive chronological reading.

## H. C3 and day-one diagnostics

**H1. The all-base contrast is the correct primary reading of C3.**
- Identical histories through day 80 make every alarm at or before day 80 identical in both paths.
- For each arm and t > 80, the all-base difference in P(T ≤ t) equals P(T > 80) times the survivor-conditional difference.
- Within an arm, both paths have the same survivor set. Across arms the survivor sets can differ, so conditional probabilities should not be used to rank arms.

**H2. Interpretation.** Raising the scale preserves sign symmetry if the scale path is independent of the current sign. The threshold of 20 then remains valid for protected arms. Likelihood-ratio guarantees and reference-law empirical cuts do not automatically survive.

**H3. Original day-one scores.** They are a different statistic with their own cuts. Keeping them diagnostic is appropriate, and they should not enter the primary decision or be compared through the new cuts.

## I. Disclosures required for consistency

1. State the guarantee for each arm and law. Empirical cuts are marginal and law-specific, Ville at 20 is for protected arms only, and C has no guarantee under independent scales.
2. Report the number of independent bases beside every interval, and label CAL2 as a dependent sensitivity reading.
3. Report L64, L125, useful-hit rate, pre-onset alarms and any alarm by H separately.
4. Specify the sidedness of the t bound, and label Tango and t as approximate.
5. Label historical results as conditional on the fixed histories, with chronological transport descriptive.
6. Report a failed gate as "not established", not as evidence of harm or equivalence. Make no selection or tuning after HOLD.

**Final scope-limited conclusion.** The recursion, protected-arm martingales, calibration rank and loss identity are mathematically sound under the stated assumptions. The primary gates form a coherent conjunctive decision for one shared-law, CAL1, L125 comparison. The mathematics gives no empirical assurance about the outcome, and broader claims about scale robustness, historical generalisation or observed safety would exceed the design.
