# Exploratory native MOSUM dossier — NATIVE-MOSUM-20261214

Unqualified exploratory artefact set: one native application of the multivariate MOSUM mean-change
dater (P02 v2, `MOSUM_RES_MEAN`) to the unmodified D3-239 panel, then a descriptive comparison with the
already sealed PCA alarms, then a traced bitwise reproduction. It is published so that it can be read,
recomputed and criticised. It carries no official gate.

## Status

| Field | Value |
| --- | --- |
| Campaign | NATIVE-MOSUM-20261214 (route DR, amendments 02 and 03) |
| Production status | COMPLETE |
| Reception status | RECEIVED_WITH_LIMITS (17 PASS, 5 UNVERIFIED, 3 NOT_APPLICABLE) |
| Reproduction status | REPRODUCTION_CONFIRMED (5 of 5 checks PASS) |
| Catalogue | REFERENCE_ZERO |
| Scientific status | EXPLORATORY_NATIVE_MOSUM_UNQUALIFIED_REFERENCE |
| Historical qualification | 10 PASS / 2 INCONCLUSIVE, unchanged |
| Official pipeline | BLOCKED_CONTRACT_INCOMPATIBILITY (P21 to P22), unchanged |
| design_id | b70f30aa0ef97f09f97e4cf2feb88397fe52e5a13c78887bef75c366ecae9085 |
| realisation_id | 6f64cba2676ca068b19a5d13316195c8f4ff9a2293a0a97e208cd6020e7231e6 |

## What was executed

One reference basis fitted on the 750 sessions of REF [1256,2006), projected on axes (1,21) of the
Python index space, giving 20 residual axes over the 2,495 CATALOGUE sessions from 2010-02-03 to
2019-12-31. The dater scanned bandwidths 21, 42 and 63 with the dense and sparse statistics, and fixed
its two thresholds from 399 sign surrogates (Rademacher signs constant per block of 10, sealed seed
`SeedSequence(2026120902, spawn_key=(1,2495,0))`, rank 389 of the ascending sort, strict `>`).

No drift was injected. No monitor, threshold, FIT or CAL was recomputed. The seven monitor cells reuse
their historical first alarms; SPY stays UNAVAILABLE.

## Result

Across 14,472 evaluated date-bandwidth-statistic boundaries there is not one strict crossing: no raw
candidate, no retained onset, no admissible event, no capacity to match. Coverage, mean lag and H60 loss
are `NA` because the comparison has no event to hang on; they are not zero.

The zero is not marginal. The largest observed dense score reaches 65 %, 62 % and 47 % of its threshold
for the three bandwidths, the largest sparse score 54 %, 49 % and 35 %; the observed maximum sits at the
21.8th percentile (dense) and the 48.1st (sparse) of the surrogate max distribution, that is below a
typical sign-flipped copy.

## Reproduction under system trace

A second execution of the same code on the same span, under `strace`, reproduces eight artefacts
bitwise with a maximum absolute difference of 0.0: panel span, REF basis, projection, scores, the
399x2 surrogate maxima, both bounds and the catalogue. The trace shows 239 positioned reads of 30,200
bytes plus one 128-byte header on `ret_wide.npy`, two reads on `dates.npy`, and no opened path under the
licensed-data directories. Sealed directories are unchanged.

## What is not established

| Item | Final state |
| --- | --- |
| U1 projection and scores recomputed from returns | closed by the bitwise reproduction |
| U2 generation of the surrogate maxima | closed by the bitwise reproduction |
| U3 calendar-to-ordinal correspondence | vacuous: empty catalogue, no date was ever mapped |
| U4 exhaustiveness of reads | closed for the traced M03 run only; M01 was not retraced |
| U5 historical parent execution | not closable: a past execution leaves no trace unless one was taken |

The threshold's upper tail is not resolved: the 399 surrogate maxima take 160 distinct values (dense)
and 120 (sparse), the threshold sits inside the terminal atom, and nine maxima exceed it by about 1e-12.
The nominal family-wise rate of 2.26 % is therefore a count ratio over a discrete distribution, not a
smooth tail probability. Calibration under autocorrelation stays INCONCLUSIVE.

## Cost

Campaign 01: 11,062,568 us over 180,000,000. Amendments 02 and 03: 14,062,616 us over 180,000,000,
one interrupted call included and not refunded. Documentary balance after: 1,311,975,934 us.
Submissions: 40 of 44, four official slots untouched and unconsumed.

## Publication

67 files published under `results/exploratory-native-mosum-20261214/`, 10 of them rewritten to replace
absolute home paths by tokens (see `EXPORT_MANIFEST.json`). Held back: `production/LOCAL/` (scores at
dated indices, surrogate maxima, support indices), and `reproduction/TRACE_OPEN.txt` (543,733 bytes,
1,859 absolute paths). Both are provided to the researcher in a complement archive; `EXPORT_MANIFEST.json`
lists them with their sizes and reasons.
