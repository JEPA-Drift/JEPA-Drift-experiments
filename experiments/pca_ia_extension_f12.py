"""F12 lagged-difference products: the F9 angular and sign products on the FIT tail pair of paired causal differences.

F9 found that ANGULAR_PRODUCT transfers the declared correlation drift on both public sources, that SIGN_PRODUCT
follows closely, and that both are blind to a constant centre offset. A paired causal difference X_t - X_{t-l}
annihilates any constant translation exactly. F12 asks whether the products keep their power when the object is
the dependence of differences rather than of the contemporaneous coordinates.

Construction, in return space first and on the FIT tail pair second, for lag l:
    differenced = paths[:, l:] - paths[:, :-l]
    pair = tail_pair(differenced, basis, variance)
then the F9 ``products`` of that pair, standardized by the mean and sd of the same product on the lag-l
differenced centred FIT rows themselves (consecutive complete FIT rows). The reference is lag 0, the F9
construction on tail_pair(paths, basis, variance); the other arms are lag 1 and lag 4. Five arms, closed set:
ANGULAR_CENTRED (lag 0), ANGULAR_DIFF_1, ANGULAR_DIFF_4, SIGN_CENTRED (lag 0) and SIGN_DIFF_1. No other product,
no other lag, no sweep.

Clock: support days 1..64 are never scored and every arm is scanned from day 65, which absorbs the l <= 4 leading
days on which no lag-l difference exists. Onset 126, loss cap 125, LENGTH unchanged. One strict composite cutoff
per arm over the five F11b CAL strata, constant from day 1 or changed from the onset. ALT targets are read as
recall and capped loss, never as false positives, with a paired capped-loss difference against ANGULAR_CENTRED
on identical base indices.

Known limitations:
- No martingale property, no anytime-valid and no fixed-level guarantee; the scan is a descriptive statistic.
  Overlapping differences are serially dependent: under serially independent rows X_t - X_{t-l} has
  autocorrelation -1/2 at lag l, and the product of a differenced pair inherits positive dependence at lag l
  (1/9 for SIGN_PRODUCT under Gaussian rows). The F9 scan constant is reused and ignores this dependence.
- The product of a differenced pair is not the contemporaneous correlation. It reads the dependence of
  differences, which matches it only for serially uncorrelated stationary coordinates and away from the l days
  after a change, on which a lag-l difference mixes pre- and post-change rows.
- A constant offset present from day 1 cancels exactly in exact arithmetic and up to rounding in floating point.
- OFFSET_AT_ONSET: a differenced stream sees a constant offset appearing at the onset as an l-day pulse, a one-day
  spike on day 126 at lag 1 and days 126..129 at lag 4. This is a declared consequence of differencing, not a
  defect; after the pulse the lag-l arms are blind to the offset by construction.
- CORRELATION_STRONG_PLUS_OFFSET composes the declared 0.60 mixing with a +0.12 last-FIT-PC offset from the onset.
- The F9 ``products`` dictionary is evaluated whole; only SIGN_PRODUCT and ANGULAR_PRODUCT are read.
- Risk, recall and capped loss are empirical readings on one cohort per source, no pooling and no intervals.
  Each arm is read at its own attained HOLD risk; no arm is selected. Kendall concordance on rolling windows is
  out of scope.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_angular_financial import stratified_cutoff
from experiments.pca_ia_extension_f9 import TARGETS as MIXING, correlation_target, products, tail_pair
from experiments.pca_ia_extension_f11 import FIRST_SCORED, INIT_DAYS, STRATA, stratum_reading
from experiments.pca_ia_financial_risk import SOURCES, portable_draw
from experiments.pca_ia_l4_location_transfer import OFFSET_SIZE
from experiments.pca_ia_matched_transfer import ALPHA, LENGTH, ONSET, _checked_adapter, _first, _public_d1_inputs
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_financial import CAP
from experiments.pca_info_online import masked_scan
from jepadrift.pipelines import save_fair_csv

NAMESPACE, COHORTS = 2026122016, (256, 512, 96)
SCAN_S2 = 2 * np.log(LENGTH / ALPHA) / LENGTH
ARMS = ("ANGULAR_CENTRED", "ANGULAR_DIFF_1", "ANGULAR_DIFF_4", "SIGN_CENTRED", "SIGN_DIFF_1")
LAGS = dict(zip(ARMS, (0, 1, 4, 0, 1)))
PRODUCT_OF = dict(zip(ARMS, ("ANGULAR_PRODUCT",) * 3 + ("SIGN_PRODUCT",) * 2))
REFERENCE = "ANGULAR_CENTRED"
DIFFERENCE = {0: "X_t", 1: "X_t-X_{t-1}", 4: "X_t-X_{t-4}"}
CONSTRUCTION = {arm: f"{PRODUCT_OF[arm]}(TAIL_PAIR({DIFFERENCE[LAGS[arm]]}))" for arm in ARMS}
TARGETS = {"CORRELATION_WEAK": (MIXING["CORRELATION_WEAK"], 0.),
           "CORRELATION_STRONG": (MIXING["CORRELATION_STRONG"], 0.),
           "CORRELATION_STRONG_PLUS_OFFSET": (MIXING["CORRELATION_STRONG"], OFFSET_SIZE),
           "OFFSET_AT_ONSET": (0., OFFSET_SIZE)}


def lagged_difference(paths, lag):
    """Paired causal difference paths[:, lag:] - paths[:, :-lag] in return space; lag 0 returns the paths."""
    paths = np.asarray(paths, dtype=float)
    if paths.ndim != 3 or not 0 <= lag <= INIT_DAYS or lag >= paths.shape[1]:
        raise ValueError("a lagged difference needs (base, time > lag, channel) paths and 0 <= lag <= 64")
    return paths if lag == 0 else paths[:, lag:] - paths[:, :-lag]


def raw_streams(paths, basis, variance):
    """Raw F9 product per arm on its lag-l FIT tail pair; index j of a lag-l stream is day j + l + 1."""
    by_lag = {lag: products(tail_pair(lagged_difference(paths, lag), basis, variance))
              for lag in sorted(set(LAGS.values()))}
    return {arm: by_lag[LAGS[arm]][PRODUCT_OF[arm]] for arm in ARMS}


def stream_standardizer(centred_fit, basis, variance):
    """Standardize each arm by the mean and sd of its own product on the lag-differenced centred FIT rows."""
    fitted = raw_streams(np.asarray(centred_fit, dtype=float)[None], basis, variance)
    moments = {}
    for arm, stream in fitted.items():
        mean, sd = stream.mean(), stream.std()
        if not sd > 0 or not np.isclose(((stream - mean) / sd).var(), 1.):
            raise ValueError(f"{arm}: the differenced FIT stream has no unit-variance standardization")
        moments[arm] = mean, sd

    def standardize(paths):
        return {arm: (stream - moments[arm][0]) / moments[arm][1]
                for arm, stream in raw_streams(paths, basis, variance).items()}

    return standardize


def difference_scorer(centred_fit, basis, variance):
    """Scan of every standardized arm from day 65 on the original day clock; days 1..64 are -inf."""
    standardize = stream_standardizer(centred_fit, basis, variance)

    def score(paths):
        paths = np.asarray(paths, dtype=float)
        if paths.ndim != 3 or paths.shape[1] <= INIT_DAYS:
            raise ValueError("difference scores need (base, time > support days, channel) paths")
        out = {}
        for arm, stream in standardize(paths).items():
            scored = stream[:, INIT_DAYS - LAGS[arm]:, None]
            full = masked_scan(scored, np.ones_like(scored, dtype=bool), SCAN_S2)[0]
            out[arm] = np.pad(full, ((0, 0), (INIT_DAYS, 0)), constant_values=-np.inf)
        return out

    return score


def target_reading(base, basis, variance, name):
    """Declared ALT reading of common base paths: F9 mixing m and/or a constant last-FIT-PC offset from the onset."""
    mixing, offset = TARGETS[name]
    changed = correlation_target(base, basis, variance, mixing) if mixing else np.array(base, dtype=float)
    if offset:
        changed[:, ONSET - 1:] += offset * np.sqrt(variance[-1]) * basis[:, -1]
    return changed


def pilot(source, fit, counts=COHORTS, *, namespace=NAMESPACE):
    """Calibrate one strict composite cutoff per arm on the five CAL strata, then read HOLD strata and ALT targets."""
    center, basis, variance = fit_geometry(fit)
    draw = portable_draw(source, fit - center, basis, variance, namespace=namespace)
    score = difference_scorer(fit - center, basis, variance)
    n_cal, n_hold, n_alt = counts
    cal = draw("CAL", n_cal)
    _checked_adapter(score, cal[:2])
    by_cal = {stratum: score(stratum_reading(cal, basis, variance, stratum)) for stratum in STRATA}
    hold = draw("HOLD", n_hold)
    by_hold = {stratum: score(stratum_reading(hold, basis, variance, stratum)) for stratum in STRATA}
    alt = draw("ALT", n_alt)
    by_alt = {target: score(target_reading(alt, basis, variance, target)) for target in TARGETS}
    specs, thresholds = {}, []
    for arm in ARMS:
        maxima = {stratum: scores[arm].max(axis=1) for stratum, scores in by_cal.items()}
        specs[arm] = stratified_cutoff(maxima, STRATA, ALPHA)
        thresholds.append(dict(source=source, arm=arm, lag=LAGS[arm], product=PRODUCT_OF[arm], alpha=ALPHA,
                               n_cal=n_cal, **specs[arm]))
    records = []
    for role, cohort in (("CAL", by_cal), ("HOLD", by_hold), ("ALT", by_alt)):
        for reading, scores in cohort.items():
            days = {arm: _first(scores[arm], specs[arm]["threshold"], strict=True) for arm in ARMS}
            found = {arm: (day >= ONSET) & (day < ONSET + CAP) for arm, day in days.items()}
            losses = {arm: np.where(found[arm], day - ONSET + 1, CAP) for arm, day in days.items()}
            for arm, day in days.items():
                early = (day > 0) & (day < ONSET)
                row = dict(source=source, arm=arm, lag=LAGS[arm], role=role, reading=reading, alpha=ALPHA,
                           threshold=specs[arm]["threshold"], binding_stratum=specs[arm]["binding_stratum"],
                           n_base=len(day), n_paths=len(day), n_alarms=int((day > 0).sum()),
                           alarm_rate=(day > 0).mean(), n_prealarms=int(early.sum()), prealarm_rate=early.mean())
                if role == "ALT":
                    mixing, offset = TARGETS[reading]
                    row.update(mixing_m=mixing, offset_size=offset, n_found=int(found[arm].sum()),
                               recall=found[arm].mean(), capped_loss_days=losses[arm].mean(),
                               loss_diff_vs_angular_centred=(losses[arm] - losses[REFERENCE]).mean(),
                               recall_diff_vs_angular_centred=(found[arm].astype(float) - found[REFERENCE]).mean())
                else:
                    row.update(attained_risk=(day > 0).mean())
                records.append(row)
    return pd.DataFrame(records), pd.DataFrame(thresholds)


def contract():
    """Public aggregate F12 contract: lags, constructions, clock, cohorts, strata, targets and declared claims."""
    n_cal, n_hold, n_alt = COHORTS
    return dict(namespace=NAMESPACE, arms="+".join(ARMS), reference_arm=REFERENCE, reference_lag=LAGS[REFERENCE],
                difference_lags="+".join(str(lag) for lag in sorted(set(LAGS.values())) if lag),
                lags="+".join(f"{arm}={LAGS[arm]}" for arm in ARMS),
                constructions="+".join(f"{arm}={CONSTRUCTION[arm]}" for arm in ARMS),
                difference_rule="X_T_MINUS_X_T_MINUS_L_IN_RETURN_SPACE_THEN_FIT_TAIL_PAIR",
                product_pair="LAST_TWO_FIT_WHITENED", products="F9_PRODUCTS_SIGN_AND_ANGULAR_READ",
                stream_standardization="FIT_MEAN_SD_OF_THE_SAME_LAG_DIFFERENCED_CENTRED_FIT_STREAM",
                support_days=f"1..{INIT_DAYS}", first_scored_day=FIRST_SCORED,
                leading_difference_days="ABSORBED_BY_SUPPORT_DAYS", length=LENGTH, onset=ONSET, loss_cap_days=CAP,
                n_cal=n_cal, n_hold=n_hold, n_alt=n_alt, alpha=ALPHA, cal_strata="+".join(STRATA),
                cutoff_rule="STRICT_MAX_OVER_CAL_STRATA", center_offset_size=OFFSET_SIZE, offset_axis="LAST_FIT_PC",
                alt_targets="+".join(TARGETS), mixing_rho_weak=MIXING["CORRELATION_WEAK"],
                mixing_rho_strong=MIXING["CORRELATION_STRONG"], target_offset_size=OFFSET_SIZE,
                strong_plus_offset="STRONG_MIXING_THEN_CONSTANT_OFFSET_FROM_ONSET",
                offset_at_onset_in_difference="L_DAY_PULSE_FROM_ONSET_DECLARED_NOT_A_DEFECT",
                alt_reading="RECALL_AND_CAPPED_LOSS_NEVER_FALSE_POSITIVES",
                paired_reference="CAPPED_LOSS_DIFF_VS_ANGULAR_CENTRED_ON_IDENTICAL_BASE_INDICES",
                serial_dependence="OVERLAPPING_DIFFERENCES_SERIALLY_DEPENDENT_DECLARED", martingale="NONE",
                guarantee="NONE_DESCRIPTIVE", out_of_scope="KENDALL_ROLLING_CONCORDANCE", arm_selection="NONE",
                independence="PER_SOURCE")


def main(argv=None):
    """Write the F12 per-source difference readings, thresholds and the shared contract."""
    parser = argparse.ArgumentParser(description="F12 lagged-difference products on the FIT tail pair.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    args = parser.parse_args(argv)
    _, _, fit = _public_d1_inputs(args.d1)
    args.out.mkdir(parents=True, exist_ok=True)
    for source in SOURCES:
        rows, thresholds = pilot(source, fit)
        save_fair_csv(rows, args.out / f"f12_difference_{source.lower()}.csv")
        save_fair_csv(thresholds, args.out / f"f12_thresholds_{source.lower()}.csv")
    save_fair_csv(pd.DataFrame([contract()]), args.out / "f12_contract.csv")


if __name__ == "__main__":
    main()
