# MI08: exact versus past-only fitted predictable scale

Status: measured for one revealed-state FIT draw and one CAL draw. Fitted-minus-exact HOLD risk met pointwise paired equivalence (90% interval [−0.010, +0.419] percentage points), while L64 rose by 0.574 ticks (95% interval [+0.256, +0.892]).

## Question

MI05 raised a normalization question: with a clean-calibrated score held fixed, HOLD alarms went from 4.706% on
clean paths to 29.340% on nuisance paths (values quoted from the task brief). MI08 asks a narrower question on a
new synthetic law. Does replacing the exact predictable scale by a past-only estimate change paired
finite-horizon risk or L64?

## Law and arms

- A fair binary state A_t, independent over time, is revealed before tick t. Then X_t = s(A_t) e_t with
  s = (1, 1.5) and independent e_t ~ N(0, 1). The centre 0 is known.
- On ALT, ticks 81 to 144 receive a raw mean shift of +0.5 or -0.5, added after scaling. The state law is unchanged.
- EXACT uses s. FITTED uses u, the state-wise root mean square about 0 on one independent FIT sample of 769 rows,
  frozen before CAL. It is not updated during monitoring. This is the only difference between the arms.
- Both arms see the same coordinate and state. Neither receives the sign or the onset.
- For sign v, the increment is (v 0.5 X_t - 0.125) / scale^2. Each sign has a Page statistic started from zero at
  tick 65 with no reset at onset. The joint score is the larger of the two. Ticks 1 to 64 are unused by both arms.

## One-tick conditional means

Let F be the past together with the revealed A_t, write s = s(A_t), and let theta = 0.5.

**Exact likelihood ratio.** L = exp((v theta X - theta^2/2) / s^2). Given F under the null, X ~ N(0, s^2), so the
Gaussian moment generating function gives E[L | F] = exp(theta^2/(2 s^2) - theta^2/(2 s^2)) = 1. The product over
ticks for one fixed sign is a nonnegative null martingale.

**Fitted likelihood ratio.** With u in place of s, conditioning also on FIT,

    E[L_u | F] = exp( theta^2/(2 u^2) * (s^2/u^2 - 1) ).

This is one only when u = s. It exceeds one when u < s and is below one when u > s. The exact-LR argument therefore
does not extend to the fitted arm.

**Bounded odd bet.** Let f be odd with |f| <= 1 and let lambda_t be F-measurable with |lambda_t| <= 1. Then
B = 1 + lambda_t f(X_t) >= 0. If X_t given F is symmetric about 0, then E[f(X_t) | F] = 0 and E[B | F] = 1. The odd
function alone has mean zero, so the leading 1 is essential. A zero mean without symmetry is not enough: for X = 2
with probability 1/3 and X = -1 with probability 2/3, clipping to [-1, 1] and lambda = 1 give E[B] = 2/3. The code
uses clipping and lambda = 1/s as an analytic check. The bet is not a monitored arm.

**Limits.** Page resets and maxima over signs or ticks are not product martingales. Neither arm inherits a
probability guarantee from the identities above. Risk control in both arms comes from CAL ranks.

## What calibration can remove

Suppose u^2 = c s^2 in both states with the same c > 0. Every increment is then divided by c. Since
max(0, a/c + b/c) = max(0, a + b)/c, every score and the CAL cutoff are also divided by c, so the alarms are
identical. After separate calibration, only error in the ratio of the two fitted variances can change decisions.
`FIT.csv` reports it as `between_state_ratio`, equal to 1 when there is no relative error.

Derived planning value: with n_j rows in state j, the standard deviation of the log of this ratio is about
sqrt(2/n_0 + 2/n_1), or 0.10 for an even split of 769 rows. The FIT error is thus small by design.

## Calibration, scoring and uncertainty

- Defaults are 2048 CAL, 4096 HOLD and 256 ALT bases, with separate seed streams by role, base and variable (state
  or innovation). Arms share bases within a role.
- Each arm has its own cutoff from its joint whole-path maxima: k = 102, ascending rank 1947, strict exceedance.
  Given FIT, the bound 102/2049 is marginal over CAL for each arm. It is not a joint guarantee for both arms.
- HOLD reports FITTED minus EXACT with a 90% Tango interval against (-0.01, 0.01) and a separate 95% interval.
  An interval that is not strictly inside the margins leaves equivalence unestablished, or shows a mismatch when it
  is wholly outside. Sparse discordance is flagged, and the interval is asymptotic.
- ALT averages the two signs within each base before the paired 95% t interval. L64 is T-80 for a useful alarm and
  64 otherwise. Useful probability is reported separately.
- Prealarm, useful, late, miss and invalid counts are always reported. Intervals are pointwise with deff = 1,
  because the bases are independent.
- Read the HOLD label before L64. Without established equivalence, an L64 difference is not a comparison at matched
  risk.

## Scope

- HOLD and ALT inference is conditional on one FIT draw and one CAL draw. It does not average over refitting.
- CAL and HOLD follow the same two-state law. MI08 does not test an unseen nuisance and does not repair the MI05
  clean-only failure.
- A close result would support only this fitted table with a revealed state and known centre. It would not
  cover trailing normalizers, hidden states, estimated centres, native records or deployment.
- Any mismatch, wide interval or worse FITTED result is to be reported as found, without extending the sample.

## Reproduction

From the repository root, with an output directory that is new or empty:

    python -m experiments.mechanism30_ia_mi08 --output results/mechanism30_ia/mi08/run

The run writes `DESIGN.json` before any draw, then `FIT`, `ANALYTIC`, `CALIBRATION`, `HOLD_RISK`, `HOLD_CONTRAST`,
`ALT_PARTITION`, `ALT_ESTIMATES` and `ALT_CONTRASTS` as aggregate CSV files.

## Claims and sources

| Claim | Kind | Source |
| --- | --- | --- |
| MI05 alarm rates 4.706% and 29.340% | Observed | [MI05 HOLD risk](../mi05/HOLD_RISK.csv) |
| Clock, shift, signs, strict rank, partition, L64 | Inherited | `experiments/mechanism30_ia_mi02.py` |
| MI05 nuisance multiplier 1.5 on ticks 81 to 144 | Inherited context | `experiments/mechanism30_ia_mi05.py` |
| One-tick means | Derived | Proof above; `analytic_table` checks them by quadrature |
| Common scale error cancels | Derived | Proof above; checked by a focused test |
| Between-state error near 0.10 | Derived approximation | Chi-square variance of the two fitted variances |
| Marginal bound 102/2049 | Derived | Exchangeable CAL ranks, conditional on FIT |
| Two-state law, 769 rows, counts | Specified | Task brief |
| Fair state probability 1/2, zero-centred scale fit | Specified | [Frozen design](DESIGN.json) |

## Observed comparison

The 769-row FIT draw gave scales 0.9481 and 1.5875 for 374 and 395 rows, respectively. On the common 4,096 HOLD bases, fitted and exact risks were 4.224% and 4.028%. Their paired 90% interval was [−0.010, +0.419] percentage points, inside the prespecified equivalence margin. [Scale fit](FIT.csv) · [Paired HOLD contrast](HOLD_CONTRAST.csv)

On 256 sign-paired ALT bases, fitted-minus-exact L64 was +0.574 ticks, with 95% paired interval [+0.256, +0.892]. The useful-alarm probability fell by 1.76 percentage points, with 95% paired interval [−3.13, −0.39]. Both estimates condition on one revealed-state FIT draw and one CAL draw. [Paired ALT contrasts](ALT_CONTRASTS.csv)
