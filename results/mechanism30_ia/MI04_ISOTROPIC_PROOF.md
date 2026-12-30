# MI04: what isotropy of the ISO mixture scan implies

This note is a derivation. It reports no measurement.

## Setting

A path has rows x_t = z_t + s d 1{81 <= t <= 144}, for t = 1..180. The z_t are independent N(0, I) in 26
dimensions, s is +1 or -1, and |d| = .5. The direction of d is independent of the noise. It is uniform on the
first-eight sphere under one law and on the full sphere under the other.

At tick t, window w uses m = min(w, t) rows, including the current one, with sum S. The scan takes the maximum
over w in {16, 32, 64, 128}. The first alarm T is the first tick t >= 65 whose score is strictly above a cut c,
and infinity if there is none.

## 1. The score depends on S only through its norm

Let v = .25/26 and V = v I. Then det(I + mV) = (1 + mv)^26 and (V^-1 + mI)^-1 = v/(1 + mv) I, so

    log LR = -13 log(1 + mv) + v |S|^2 / (2 (1 + mv)).

For given m this is a function of |S|^2 alone.

## 2. Path transformation equality

Let Q be any orthogonal matrix and replace every row x_t of one path by Q x_t. Each window sum S becomes QS, and
|QS| = |S|. Every window score at every tick is therefore unchanged. So are the maximum over windows, the maximum
over ticks and, for any cut c, the strict first alarm:

    T(Qx) = T(x).

This holds path by path and needs no distributional assumption. The same Q must act on all rows of the path,
noise and shift together.

## 3. Law equality

Condition on the two independent directions, with shifts d8 (first eight) and d26 (full sphere). Both have norm
.5, so there is an orthogonal Q, depending only on the directions, with Q d8 = d26. Then

    Q(z_t + s d8 1{81 <= t <= 144}) = Q z_t + s d26 1{81 <= t <= 144}.

The noise is independent of the directions and isotropic Gaussian, so the whole path (Q z_t) has the same
distribution as (z_t). One Q serves both signs, because Q(-d8) = -d26. With section 2, conditionally on the
directions,

    (T_+(z; d8), T_-(z; d8))  has the same distribution as  (T_+(z; d26), T_-(z; d26)).

Averaging over directions gives the same statement for the two laws. It holds at any cut fixed independently of
the ALT noise and directions, including each published cut. Hence the sign-averaged L64 has the same distribution
under both laws, and the expected ISO law cost (full sphere minus first eight) is exactly zero.

## 4. The finite paired estimate is not identically zero

The study adds both shifts to the same unrotated innovations z. It compares T(z + s d26) with T(z + s d8), not
with T(Qz + s d26). For a window that covers all 64 shifted ticks and has noise sum N,

    |N + 64 s d|^2 = |N|^2 + 128 s N.d + 1024.

The cross term differs between the laws unless N.d8 = N.d26. Scores, and possibly first alarms, therefore differ
on a given base. The paired ISO estimate has expectation zero but is generally nonzero in a finite sample, with
its own standard error.

Three statements must stay separate:

| Statement | Object | Holds |
| --- | --- | --- |
| Path transformation equality | T(Qx) = T(x) | for every path and every orthogonal Q |
| Law equality | distribution of (T_+, T_-) under the two laws | under isotropic Gaussian noise at a fixed cut |
| Finite paired estimate | mean over bases of a same-noise difference | zero in expectation, not in value |

## 5. Consequence and limits

- The weighted prior has unequal variances on the two blocks, so its score is not a function of |S| alone. It is
  invariant under orthogonal maps that act separately on the first eight and last eighteen coordinates, not under
  a general Q. Section 3 does not apply to its law cost.
- At fixed cuts the expected ISO law cost is zero. The expected difference, weighted cost minus ISO cost, thus
  equals the expected weighted law cost. The two finite estimates and their standard errors can still differ.
- Nothing here matches the null risks of the two arms. Equal ALT laws for ISO say nothing about weighted
  against ISO false-alarm risk, and the failed CAL_A equivalence of MI04-R stands.
- The argument uses known centre 0 and covariance I. It does not cover estimated or anisotropic covariance,
  or dependent directions and noise.

## 6. What the replay audit checks

The audit is post hoc. It reuses published ALT bases and published cuts, so it is neither a fresh sample nor a
matched-risk comparison. For the leading paired bases it builds one deterministic rotation per direction pair,

    Q = I - (a + b)(a + b)'/(1 + a.b) + 2 b a',

where a and b are the unit directions of d8 and d26. This gives Qa = b. The audit applies Q to whole signed paths
and requires ISO scores to agree within 1e-9 and first alarms to agree exactly. The tolerance covers
floating-point rounding; the identity itself is exact.

It also records the score gap and the number of changed alarms when the noise is shared but not rotated. That
contrast illustrates section 4 and is not a test of law equality.

CAL_A and CAL_B are two cuts read on the same MI04-R ALT bases. They are not independent samples, and neither is
pooled with MI04.
