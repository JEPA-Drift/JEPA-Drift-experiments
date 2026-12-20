# pca-robust-extension-20261220 — campaign report

Exploratory only. Public FIT geometry from `data/derived/d1_etf4`; sources are the two published draws
`PUBLIC_F1_LIKE_GARCH_T` and `PUBLIC_F2_FIT_BOOTSTRAP`, plus one declared third generator in F14. No
private data, no post-2020 sealed rows, no EEG/HAPT/MHEALTH. Claude Code authored every new module and
its tests; this instance applied, tested, published. L4 code pins `142a9293` (C0) and `6122af0f` (C6)
transferred as code-only primitives, no merge, no cherry-pick.

Common conventions unless a contract says otherwise: cohorts CAL 256 / HOLD 512, `alpha = 0.05`, strict
composite CAL cutoff per arm, onset day 126, loss cap 125 days, `LENGTH` 375, no selection on HOLD.

## Findings

1. **The angular product transfers the correlation drift, and it replicates.** F9, and F14 on a heavier
   declared source, put `ANGULAR_PRODUCT` first at the strong declared mixing coefficient: recall `0.984`
   / `0.562` (F9, GARCH-t / bootstrap) and `0.969` (F14), against `0.875` / `0.516` / `0.896` for the sign
   product and near-zero for the clipped product. Capped loss `57.6`, `96.2` and `61.6` days.
2. **Scale invariance is legible in the calibration, not just in the recall.** The sign product's three
   clean, common-scale and one-axis cutoffs are identical to the last digit (`4.517` on GARCH-t, `7.572`
   on the bootstrap, `4.541` on the third source): it is invariant under any positive per-axis rescaling.
   The angular product is identical under the common scale only. The clipped product pays `3.2x`, `1.8x`
   and `7.1x`.
3. **Offset invariance bought by a temporal contrast does not pay.** F11b: the three contrast arms are
   exactly blind to a constant centre offset — clean and both offset cutoffs coincide, attained risk
   `0.0000` on the offset strata — but they bind on `NUISANCE_VOL_AXIS`, paying `1.79x` and `1.24x`, and
   their statistic does not accumulate, so recall is `0.000` at `J = 0.125` against `0.724` and `0.911`
   for `HUBER_FIXED`.
4. **Offset invariance bought by differencing does not lower any threshold.** F12: differencing moves the
   binding stratum off `CENTER_OFFSET` but costs `1.22x` and `1.19x` on the lag-4 angular arm, and no
   construction dominates across sources and mixing coefficients (`0.958` centred against `0.698` lag 1
   and `0.885` lag 4 on GARCH-t; `0.688` against `0.750` and `0.792` on the bootstrap).
5. **Centre shrinkage closes on a measured variance.** F10A: `V32/(1/32)` is `1.0426` on GARCH-t and
   `0.7398` on the bootstrap, so the independent unit-variance assumption behind the F8 weight was nearly
   right. `shrinkage_verdict = CLOSED`, winner `NONE`, on both sources; F10B is not executed.
6. **The marginal standardization is a wash.** It has no exact instantaneous scale invariance (the
   `u_1 = 1` anchor, the EWMA state, the floor and the cap of `predictable_scale` are not
   scale-equivariant) and empirically it is neutral: `-0.36` and `-0.51` days against the plain angular
   arm on the third source, `+2.3` and `+0.9` on GARCH-t.

Reading. What wins is the contemporaneous angular product on the FIT tail pair under FIT standardization,
with a strict composite calibration. Every construction that buys invariance — temporal contrast,
differencing, marginal standardization — either costs more power than it returns or is neutral. The
mechanism is visible in the cutoffs, not inferred from the recalls: the invariant arms move their binding
stratum and their inflation moves with it.

## Pilots

| id | question | namespace | verdict |
| --- | --- | --- | --- |
| F9 | does the L4 correlation product transfer on both IA sources | 2026122012 | yes for angular and sign, no for clipped |
| F11 | does a temporal contrast remove a centre bias | 2026122014 | withdrawn, degenerate statistic |
| F11b | classical MOSUM and a two-segment scan | 2026122015 | exact offset invariance, no power |
| F12 | are lagged-difference products a better object | 2026122016 | no, thresholds rise |
| F10A | was the F8 shrinkage weight mis-specified | 2026122017 | no, closed |
| F14 | does the F9 ordering survive a third source | 2026122018 | yes |

## Reproduction

Each pilot is `experiments/pca_ia_extension_<id>.py` with `tests/test_pca_ia_extension_<id>.py`, run under
`/home/m53/JEPA-Drift-experiments/.venv/bin/python` with `MPLBACKEND=Agg` and single-threaded BLAS.
Aggregates are the `results/pca_robust_extension_20261220/<id>/*.csv` files, written through
`save_fair_csv`. The withdrawn F11 aggregates are kept outside the tree under
`jepa_extension_8h_20261220/state/out/f11-degenerate-withdrawn` and are not results.
