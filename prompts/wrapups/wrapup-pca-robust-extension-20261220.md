# Wrapup — pca-robust-extension-20261220

## Context

New exploratory campaign opened in the worktree `~/JEPA-pca-robust-extension-20261220` (branch
`explore/pca-robust-extension-20261220`, base `d6519f6`) under an eight-hour mandate starting
2026-12-20T10:43Z. Claude Code is the sole author of the new scientific modules (read-only missions,
`Read/Grep/Glob`, diff returned to this instance, which applies, tests and publishes). The L4 code pins
`142a92936c1df4deff34928c82aa478c57d91a66` (C0) and `6122af0f5a3b5bba300dc2b48d9f6dd31ca4f4be` (C6) were
extracted code-only with `git show` into `jepa_extension_8h_20261220/snapshots`; no merge, no cherry-pick.

## Validated results

F11b, namespace `2026122015`, cohorts CAL 256 / HOLD 512 / ALT 96, `LENGTH` 375, unscored support days
1..64, first scored day 65, onset 126, loss cap 125, strict composite CAL cutoff over `CLEAN`,
`CENTER_OFFSET_PLUS`, `CENTER_OFFSET_MINUS`, `NUISANCE_VOL_COMMON`, `NUISANCE_VOL_AXIS`, `alpha = 0.05`
(pilot run at `0.05` only). Aggregates under `results/pca_robust_extension_20261220/f11/`.

Composite cutoffs and their binding stratum:

| source | arm | threshold | binding stratum |
| --- | --- | --- | --- |
| GARCH-t | MOSUM_16 | 8.420 | NUISANCE_VOL_AXIS |
| GARCH-t | MOSUM_32 | 7.260 | NUISANCE_VOL_AXIS |
| GARCH-t | CUSUM_SPLIT | 8.518 | NUISANCE_VOL_AXIS |
| GARCH-t | HUBER_FIXED | 6.589 | CENTER_OFFSET_MINUS |
| bootstrap | MOSUM_16 | 8.011 | NUISANCE_VOL_AXIS |
| bootstrap | MOSUM_32 | 7.084 | NUISANCE_VOL_AXIS |
| bootstrap | CUSUM_SPLIT | 8.326 | NUISANCE_VOL_AXIS |
| bootstrap | HUBER_FIXED | 5.185 | CENTER_OFFSET_MINUS |

1. Exact translation invariance is attained and visible in the calibration: for every contrast arm the
   clean and the two offset cutoffs are identical, `4.698` on GARCH-t and `6.439` on the bootstrap for
   `MOSUM_16`, with attained HOLD risk `0.0000` on both offset strata.
2. The level control pays the centre tax the design predicted: its composite cutoff rises from `4.059`
   to `5.918` on GARCH-t and from `2.677` to `4.746` on the bootstrap, a `1.46x` and `1.77x` inflation
   binding on `CENTER_OFFSET_MINUS`.
3. The contrast arms pay a different and larger tax: their cutoff rises from `4.698` to `8.420` and from
   `6.439` to `8.011`, binding on `NUISANCE_VOL_AXIS`, with attained HOLD risk `0.0312` to `0.0508` on
   that stratum and `0.0000` elsewhere.
4. No contrast arm detects the strong location target. At `J = 0.125` recall is `0.005` for
   `CUSUM_SPLIT` and `0.000` for both MOSUM arms on GARCH-t, `0.000` for all three on the bootstrap,
   against `0.724` and `0.911` for `HUBER_FIXED`; capped loss stays at the `125`-day cap for the contrast
   arms against `98.0` and `83.1` days for the control. At `J = 0.05` the control keeps `0.172` and
   `0.323`, the contrast arms stay at `0.000`.
5. Reading: offset invariance is exact but does not pay at equal composite calibration. The contrast
   statistic saturates at the window-mean difference, while the level control accumulates over the whole
   horizon; the five-stratum composite then costs the contrast arms a factor `1.79` and `1.24` and leaves
   them no power at the strengths tested. `SLOW_DRIFT` and `OFFSET_CHANGE_MIDCOURSE` detect nothing for
   any arm, including the control, consistent with their declared ambiguity.

F9 is applied and passes `5` focused tests in `1.6 s`; its aggregates are not published in this commit
(scorer in flight).

## Validated results — F12, added after the F11b block

Namespace `2026122016`, cohorts `(256, 512, 96)`, the same five CAL strata, `alpha = 0.05`, lag 0
reference and lags 1 and 4 on paired causal differences. Aggregates under
`results/pca_robust_extension_20261220/f12/`.

| arm | cutoff GARCH-t | binding | cutoff bootstrap | binding |
| --- | --- | --- | --- | --- |
| ANGULAR_CENTRED | 5.045 | CENTER_OFFSET_MINUS | 8.785 | CENTER_OFFSET_PLUS |
| ANGULAR_DIFF_1 | 7.230 | NUISANCE_VOL_COMMON | 7.469 | NUISANCE_VOL_COMMON |
| ANGULAR_DIFF_4 | 6.172 | CLEAN | 10.446 | NUISANCE_VOL_COMMON |
| SIGN_CENTRED | 4.693 | CENTER_OFFSET_MINUS | 8.485 | CLEAN |
| SIGN_DIFF_1 | 6.612 | CLEAN | 8.015 | NUISANCE_VOL_AXIS |

Recall and capped loss at the strong mixing coefficient, GARCH-t then bootstrap: `ANGULAR_CENTRED`
`0.958` in `64.1` days and `0.688` in `88.0`; `ANGULAR_DIFF_1` `0.698` / `94.4` and `0.750` / `83.7`;
`ANGULAR_DIFF_4` `0.885` / `72.4` and `0.792` / `86.6`; `SIGN_CENTRED` `0.906` / `71.8` and `0.573` /
`100.5`; `SIGN_DIFF_1` `0.573` / `101.2` and `0.469` / `105.3`. At the weak coefficient the ranking
changes again: `0.115` centred against `0.271` for the lag-4 angular arm on GARCH-t, and `0.177`
against `0.208` for the lag-1 arm on the bootstrap.

`CORRELATION_STRONG_PLUS_OFFSET` reproduces the strong rows to within `0.02` recall on every arm, and
`OFFSET_AT_ONSET` stays at or below `0.052` recall everywhere, as declared for a one-day spike.

Reading. Differencing does move the binding stratum off the constant offset, but it does not lower the
cutoff: the lag-4 angular arm costs `1.22x` on GARCH-t and `1.19x` on the bootstrap against the centred
reference, and the lag-1 arm costs more still. No construction dominates: lag 1 loses power on GARCH-t and
gains it on the bootstrap, lag 4 trades the same way at weaker amplitude and wins at the weak mixing
coefficient on GARCH-t. The contemporaneous angular product is therefore not offset-fragile in this
design, so the differencing trade is real but not a route to a better detector. Interpretation stays
empirical; no martingale, no anytime-valid claim.

## Validated results — F10A, added after the F12 block

Namespace `2026122017`, cohorts of F8, the five F8 strata, `alpha = 0.05`, three policies on identical
paths: `FIXED`, `SHRUNK_F8` (weight `0.315444` read from the F8 module) and `SHRUNK_MEASURED`
(`b^2/(b^2+V32)`). The `DEV` role does not exist in `portable_draw`, so the variance was measured on the
`NORM` role under a fresh namespace; the substitution is recorded in the contract
(`dev_role_substituted = True`) and the same draw is used for both sources.

| source | V32 | V32 / (1/32) | weight measured | centre-error SD F8 / measured | cutoff FIXED / F8 / measured |
| --- | --- | --- | --- | --- | --- |
| GARCH-t | 0.032582 | 1.0426 | 0.306503 | 0.05625 / 0.05466 | 6.630 / 6.478 / 6.432 |
| bootstrap | 0.023117 | 0.7398 | 0.383821 | 0.04493 / 0.05467 | 5.740 / 5.299 / 5.952 |

`shrinkage_verdict = CLOSED`, `shrinkage_winner = NONE` on both sources, under the criterion declared
before the reading: `BEATS_FIXED_IFF` every source and score has a worst calibrated HOLD risk at most the
`FIXED` one and a mean paired capped loss strictly below it. The verdict is consistent with the measured
ratio: a `V32` within `+4%` and `-26%` of `1/32` means the independent unit-variance assumption behind the
F8 weight was nearly right, so re-weighting the prefix mean cannot move the delay materially. The
measured weight lowers the centre-error SD by `3%` on GARCH-t and raises it by `22%` on the bootstrap,
which is the correct behaviour of a larger weight on a source whose 32-day mean is less variable.

F10B is therefore not executed: its premise, that the F8 refusal confounded prefix length with Huber
initialisation, is moot once the weighting itself is closed.

## Errors and dead ends

1. `f9-correlation-transfer-claude` returned a diff whose scorer called `pca_scores` on a
   one-dimensional stream; `cost_vectors(504, 1)` raises because `affine_ols` needs
   `min(d_max, K) >= 2`. Repaired by substituting the `masked_scan` kernel with
   `s2 = 2 ln(LENGTH/ALPHA)/LENGTH`, leaving `pca_scores` untouched.
2. `f9-kernel-fix-claude` never ran: HTTP 429 `usage_limit_reached`, five-hour session limit,
   `resetsAt 2026-12-20T14:20:00Z`, `num_turns=1`, zero tokens. Recorded, not bypassed; one reminder
   armed at `14:21:00Z`.
3. F11 first production run is a dead end: `clip(standardized contrast, +-HUBER)` followed by
   `maximum.accumulate` bounds the score at `2.5`, the strict CAL cutoff equals `2.5` and no arm can
   alarm. All MOSUM rates were `0.0000`. The aggregates were withdrawn before publication; replaced by
   the classical unclipped MOSUM and by `CUSUM_SPLIT`.
4. An accumulated CUSUM of the clipped contrast with `k = 1.0`, justified by `E|N(0,1)| = 0.798`, was
   rejected before running: that identity does not justify sequential behaviour on overlapping windows
   under GARCH-t or the stationary bootstrap.
5. `f9b-kernel-fix-claude` returned a diff with one wrong hunk count (`-42,6 +46,9` declaring nine new
   lines for ten served). `git apply --recount --check` accepts it; the harvest path now recounts by
   default.
6. `conda activate Trading` aborts under `set -u` because `libblas_mkl_activate.sh` reads an unset
   `MKL_INTERFACE_LAYER`. Workers call absolute interpreters and never activate; not repaired, shared
   environment.

## Validated results — F14, added after the F10A block

Namespace `2026122018`, third declared generator `DECLARED_GARCH_T4_STRONG` (`alpha = 0.12`,
`beta = 0.86`, `nu = 4`) built on `jepadrift.sim.garch_panel` in whitened coordinates and embedded into
the FIT geometry, embedding verified by re-whitening to `1e-12`. Same clock, strata, cohorts and mixing
coefficients as F9; `SOURCES` was not edited.

| arm | cutoff | binding | recall mixing 0.60 | capped loss | recall mixing 0.30 |
| --- | --- | --- | --- | --- | --- |
| ANGULAR_PRODUCT | 4.641 | CLEAN | 0.9688 | 61.6 | 0.1771 |
| ANGULAR_PRODUCT_MARGINAL | 4.573 | NUISANCE_VOL_COMMON | 0.9688 | 61.1 | 0.1875 |
| SIGN_PRODUCT | 4.541 | CLEAN | 0.8958 | 71.8 | 0.1562 |
| CLIPPED_PRODUCT | 32.951 | NUISANCE_VOL_AXIS | 0.0521 | 122.6 | 0.0208 |

The F9 ordering replicates on a heavier, more persistent source: angular, then sign at `-7.3` recall
points and `+10.2` capped days, then clipped at `-91.7` points with a cutoff `7.1x` the angular one. The
clipped arm does not rise, so the scale-invariance reading of F9 survives and the result is not an
artefact of the two published generators. The marginal standardization remains a wash: `-0.36` and
`-0.51` paired days here against `+2.3` and `+0.9` on GARCH-t.

## Current State

`experiments/pca_ia_extension_f11.py` and `tests/test_pca_ia_extension_f11.py` are published with the
F11b aggregates. `experiments/pca_ia_extension_f9.py` and its tests are published at 5 passed, without
aggregates. `results/pca_robust_extension_20261220/f11/` holds the five F11b CSVs.
`jepa_extension_8h_20261220/state` holds the ledger, the job receipts, the three returned patches and
the withdrawn degenerate aggregates under `out/f11-degenerate-withdrawn`.

## Vigilance Points

1. The `J = 0.05` filter is the only intensity run in F11b; the `0.125` rows in this commit come from
   the same pass and must not be read as a second calibration.
2. Attained HOLD risk is `0.0000` on every stratum but the binding one by construction of the composite
   rule; that is not evidence of robustness outside the binding stratum.
3. The contrast arms are not scale-free. `NUISANCE_VOL_AXIS` is a declared reading, not a bound, and the
   ratio `1.79` is what a one-axis scale change costs them.
4. `ANGULAR_PRODUCT_MARGINAL` in F9 has no exact instantaneous scale invariance: the `u_1 = 1` anchor,
   the EWMA state, the floor and the cap of `predictable_scale` are not scale-equivariant.
5. The mixing coefficient of F9 is exported as `mixing_rho_*`; the realized correlation equals it only
   under standardized unit marginal variances and vanishing initial tail correlation.

## Recommendations

1. Read F9 before any further contrast work: if the product sensors also fail at `J = 0.125` under the
   same composite rule, the campaign has two negative results about invariance-versus-power and should
   move to F10A rather than to a third contrast family.
2. If a contrast detector is retried, it needs accumulation over the horizon, not a window maximum, and
   a scale-free coordinate transform; otherwise the composite threshold will absorb its power again.
3. Keep the `--recount` harvest path: two of three returned patches from Claude Code needed it.
