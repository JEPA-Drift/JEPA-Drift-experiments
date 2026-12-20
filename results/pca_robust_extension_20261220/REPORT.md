# pca-robust-extension-20261220 — running report

Scope: exploratory only. Public IA sources `PUBLIC_F1_LIKE_GARCH_T` and `PUBLIC_F2_FIT_BOOTSTRAP`,
FIT geometry from `data/derived/d1_etf4`, no private data, no post-2020 sealed rows.

## F11b — temporal contrast versus a centre bias (2026-12-20)

Namespace `2026122015`. Cohorts CAL 256 / HOLD 512 / ALT 96. Support days 1..64 unscored, first scored
day 65, onset 126, loss cap 125, `alpha = 0.05`, strict composite cutoff over five CAL strata.
Files: `f11/f11b_contrast_*.csv`, `f11/f11b_thresholds_*.csv`, `f11/f11b_contract.csv`.

| arm | cutoff GARCH-t | binding | cutoff bootstrap | binding | recall J=.125 GARCH / boot |
| --- | --- | --- | --- | --- | --- |
| MOSUM_16 | 8.420 | VOL_AXIS | 8.011 | VOL_AXIS | 0.000 / 0.000 |
| MOSUM_32 | 7.260 | VOL_AXIS | 7.084 | VOL_AXIS | 0.000 / 0.000 |
| CUSUM_SPLIT | 8.518 | VOL_AXIS | 8.326 | VOL_AXIS | 0.005 / 0.000 |
| HUBER_FIXED | 6.589 | OFFSET_MINUS | 5.185 | OFFSET_MINUS | 0.724 / 0.911 |

Reading. A constant centre offset is cancelled exactly: for every contrast arm the clean and both offset
cutoffs coincide (`4.698` on GARCH-t, `6.439` on the bootstrap for `MOSUM_16`) and the attained risk on
the offset strata is `0.0000`, while the level control is bound by the offset stratum and pays `1.46x` and
`1.77x` on its cutoff. That advantage is dominated twice over: the contrast arms are bound by the
one-axis scale nuisance, which costs them `1.79x` and `1.24x`, and their statistic does not accumulate,
so at equal composite calibration they miss the strong location target that the accumulated level scan
detects in 72 to 91 paths out of 100. Capped loss stays at the 125-day cap for all three contrast arms.

`SLOW_DRIFT` and `OFFSET_CHANGE_MIDCOURSE` detect nothing for any arm; they are declared target-like and
are not reported as false positives.

## F9 — correlation transfer (code only)

Product sensors `SIGN_PRODUCT`, `CLIPPED_PRODUCT`, `ANGULAR_PRODUCT`, `ANGULAR_PRODUCT_MARGINAL` on the
FIT tail pair, two declared mixing coefficients `0.30` and `0.60`, three null strata. Module and tests
published; aggregates pending the detached scorer. No arm selected.
