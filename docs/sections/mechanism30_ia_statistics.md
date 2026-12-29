# Statistical methods and reference evidence

This fragment covers a historical synthetic comparison and one fresh synthetic reference contrast. It reports no native market outcome. All contrasts are first arm minus second arm, so a positive loss difference is unfavorable to the first arm. The [MI09 addendum](../../results/mechanism30_ia/MI09_ADDENDUM.md) summarizes the subsequent controls.

## Endpoints

Each path has one first alarm T, the first eligible tick whose score is strictly above a frozen cutoff, or infinity if there is none. The detector is not reset at target onset. For a target starting at one-based tick ν and lasting h ticks on a path ending at H, the partition is: prealarm (T < ν), useful (ν ≤ T < ν + h), late (ν + h ≤ T ≤ H), miss (no alarm), and invalid. Invalid paths are counted separately and never treated as misses.

The loss L_c equals T − ν + 1 for a useful alarm and c otherwise, with c ≥ h fixed in advance. L_h ties a useful alarm on the last target tick with a miss, so useful-alarm probability is reported separately. L_c is not a restricted mean stopping time, a conditional delay, a Lorden delay or an average run length. Transient-change detection has its own optimality criteria, such as the local maximin criterion of Tartakovsky et al. (2021); no such optimality is claimed here.

For fixed scoring output, Δ(c) = Δ(h) − (c − h)(p_A − p_B), where p is the useful-alarm probability. If the probabilities differ, the sign changes at c* = h + Δ(h)/(p_A − p_B); if they are equal, the difference is constant in c. This is a sensitivity reading, not a way to choose the endpoint afterwards.

## Score

The score is the maximum of four Page recursions, not a fixed-window norm. For windows w of 16, 32, 64 and 128 ticks, the past mean a uses m = min(w, t − 1) ticks, and scoring starts at tick 65. The reference metric M comes from the diagonal of a shrunk, uncentered second moment of the preceding 64 normalized rows. In dimension d > 2, the positive-part James–Stein gain is g = [1 − (d − 2)/(m aᵀMa)]₊, set to zero at zero energy; for d ≤ 2, g = 1. The tilt θ is ga capped at unit metric norm, and each recursion adds θᵀM(x_t − θ/2) and is truncated at zero.

When positive, the gain changes only the amplitude of the tilt for a given M, while M itself can rotate a. The supplied-axis arm is told which axis shifts, and at d = 1 it also has no James–Stein shrinkage. Its advantage therefore combines privileged information, dimension and estimator, and is not a pure angle cost.

## Calibration and risk

The controlled quantity is the null probability of any alarm by H for a fixed detector under a specified whole-path law. Each arm's cutoff comes from path maxima over all eligible ticks and windows on n independent calibration (CAL) paths. With k = floor(α(n + 1)) and α = 0.05, the cutoff has ascending rank n + 1 − k and is infinite if k = 0. Under exchangeability, the risk bound k/(n + 1) is marginal over CAL and applies to each arm separately. For continuous independent maxima, the realized risk over redrawn CAL sets follows Beta(k, n + 1 − k). At n = 16,384 its central 95% range is about 4.67–5.34%; this is not a confidence interval for one fixed cutoff.

Paired null alarms are compared on separate HOLD paths with the score interval of Tango (1998). Equivalence requires the 90% interval, corresponding to two one-sided 5% tests, to lie strictly inside ±1 percentage point. The reading is asymptotic, pointwise and conditional on the fixed cutoffs. An interval that touches or crosses a margin leaves equivalence unestablished, and one wholly beyond a margin is a mismatch. Paired losses are averaged over the two shift signs within each base before a paired t interval is formed.

Where two null strata share one policy, the composite rule takes the larger of the two stratum cutoffs for each arm and names the binding stratum. Each stratum keeps its marginal bound, but the single-stratum Beta law does not describe the composite cutoff. No composite result is reported here.

## Historical comparison

The published historical comparison was simulated from a Gaussian generator based on TRAIN data (Source: ECB statistics). False alarms were counted on 1,024 HOLD bases. Loss used 128 independent changed (ALT) bases.

| Arm | False alarms on HOLD | Mean L64 on ALT |
| --- | ---: | ---: |
| PCA8 | 32/1,024 (3.1%) | 56.11 |
| PCA20 | 54/1,024 (5.3%) | 58.34 |
| Supplied axis | 32/1,024 (3.1%) | 39.61 |

The paired L64 difference, PCA20 minus PCA8, was +2.22 ticks (SE 0.90; indicative 95% interval 0.44 to 4.00). The arms had unequal observed null risk, so this is not a risk-matched dimension effect.

**Secondary audit, not part of the original result.** A later reconstruction of the paired HOLD outcomes gives 11 alarms in both arms, 43 in PCA20 only, 21 in PCA8 only and 949 in neither. The risk difference is +2.15 points, with an asymptotic 90% interval of 0.88 to 3.49 points. The interval crosses the +1 point margin, so equivalence was unestablished; it does not lie wholly beyond the margin, so it is not labeled a mismatch.

## Fresh reference contrast

The fresh contrast uses new draws: 16,384 CAL, 16,384 HOLD and 1,024 independent ALT bases. Paths have 180 independent standard normal ticks in 26 coordinates, with known center and scale and no fitted projection. The labels PCA8 and PCA20 here mean the first 8 and first 20 coordinates. On ALT, the first coordinate shifts by +0.5 or −0.5 at ticks 81–144. The primary contrast is L64 for PCA20 minus PCA8 at α = 0.05.

| PCA20 minus PCA8 | Difference | SE | Interval |
| --- | ---: | ---: | ---: |
| Null risk, equivalence reading | −0.01 points | — | 90%: −0.37 to +0.35 points |
| Null risk, estimation | −0.01 points | — | 95%: −0.44 to +0.41 points |
| L64 | +5.31 ticks | 0.33 | 95%: +4.66 to +5.97 ticks |
| Useful-alarm probability | −20.2 points | 1.1 | 95%: −22.4 to −18.0 points |

On HOLD, both arms alarmed on 213 paths, PCA20 alone on 633, PCA8 alone on 635 and neither on 14,903, with no invalid paths. Observed risks were 5.16% and 5.18%, slightly above the nominal 5%, which the marginal bound permits for a fixed cutoff. The risk difference meets the ±1 point equivalence criterion. This concerns the average risk only: the arms often alarmed on different null paths.

At these cutoffs, PCA20 had the higher loss and the lower useful-alarm probability. By the penalty identity, the estimated sign change is at c* ≈ 37.7, below the smallest admissible penalty of 64, so the estimated loss difference stays positive for every c ≥ 64. In exact arithmetic the historical standardization cancels the fitted rotation and scale, yielding the same standardized Gaussian law and shift. The experiments use independent CAL draws and different sample sizes. Both estimates favor width 8, with different magnitudes.

## Adverse reading

The claim that extra dimensions impair transient detection is supported only narrowly. By construction, the shift lies entirely in a coordinate that both arms retain, so PCA20 adds 12 coordinates without signal; a shift outside the first eight coordinates was not tested and could reverse the ordering. The equivalence reading is one pointwise result at two fixed cutoffs, not a guarantee under recalibration. The supplied axis is privileged and is not an attainable competitor. Any earlier native exposure involved two reused histories read retrospectively; it is not independent confirmation and must not be pooled with the synthetic bases.

## Not measured

Metric and shrinkage ablations, a radial benchmark and estimated covariance are pending, so the loss difference is not attributed to any one component. The fresh contrast also did not score an unchanged twin of each ALT base. Its useful-alarm probabilities therefore include alarms that would have occurred in the target interval without a shift. The planned twin comparison will report the paired 2×2 table of useful alarms, gains minus losses, and the mean of L_shift − L_twin, including timing changes when both alarms are useful. An unchanged alarm reused across variants adds no independent history. Other onsets, durations and shift sizes remain untested here.

## Sources

- Aggregates: historical [ALT](../../results/ecb29_ia/i05/ALT.json) and [HOLD](../../results/ecb29_ia/i05/HOLD.json); fresh [calibration](../../results/mechanism30_ia/mi02_reference/CALIBRATION.csv), [paired null risks](../../results/mechanism30_ia/mi02_reference/HOLD_CONTRASTS.csv), [paired ALT contrasts](../../results/mechanism30_ia/mi02_reference/ALT_CONTRASTS.csv) and [READY record](../../results/mechanism30_ia/READY.json).
- Tartakovsky, Berenkov, Kolessa and Nikiforov (2021), [arXiv:2102.01310](https://arxiv.org/abs/2102.01310): local maximin criterion for transient changes.
- Tveten (2019), [arXiv:1905.06318](https://arxiv.org/abs/1905.06318): sensitivity studied by Hellinger distance, a precedent for the dimension question but not evidence for the result above.
- Tango (1998), [PubMed 9595618](https://pubmed.ncbi.nlm.nih.gov/9595618/): score interval for a paired risk difference.
