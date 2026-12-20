import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_angular_financial import stratified_cutoff
from experiments.pca_ia_financial_risk import SOURCES, portable_draw
from experiments.pca_ia_l4_location_transfer import BURN, COHORTS
from experiments.pca_ia_l4_signed import epoch_log_wealth, predictable_projections, signed_log_factors
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter, _first, _public_d1_inputs
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_financial import CAP
from jepadrift.pipelines import save_fair_csv

L4_PIN = "558bee7fa8a6ee61821f3dde7bee56481740e912"
NAMESPACE, ALPHA, INTENSITY = 2026122009, .05, .05
STRATA = ("CLEAN", "SCALE_SWITCH")
SWITCH = (.5, .5, 1.8, 1.8)
RAW_DIRECTION = "FULL_HALF_PAST_HALF"


def directional_scores(paths):
    """Score the three matched L4 banks on fixed FIT coordinates with a common burn."""
    raw, direction = predictable_projections(paths)
    direction, _ = predictable_projections(direction)
    _, standardized_direction = predictable_projections(raw)
    standardized_direction, _ = predictable_projections(standardized_direction)

    def wealth(projection):
        return epoch_log_wealth(signed_log_factors(projection[:, BURN:], soft=.30))

    full, adaptive, adapted = wealth(raw), wealth(direction), wealth(standardized_direction)
    scores = {
        "RAW_FULL": full,
        RAW_DIRECTION: np.logaddexp(full, adaptive) - np.log(2.),
        "FULL_HALF_STANDARDIZED_PAST_HALF": np.logaddexp(full, adapted) - np.log(2.),
    }
    return {arm: np.pad(value, ((0, 0), (BURN, 0)), constant_values=-np.inf)
            for arm, value in scores.items()}


def scale_readings(paths):
    """Make clean and switched copies on fixed whitened ETF-4 axes."""
    if paths.ndim != 3 or paths.shape[1:] != (LENGTH, len(SWITCH)):
        raise ValueError("the scale switch requires ETF-4 paths on the full epoch")
    switched = paths.copy()
    switched[:, ONSET - 1:] *= SWITCH
    return dict(zip(STRATA, (paths, switched)))


def pilot(source, fit, counts=COHORTS):
    """Calibrate and compare both direction constructions on matched public paths."""
    center, basis, variance = fit_geometry(fit)
    draw = portable_draw(source, fit - center, basis, variance, namespace=NAMESPACE)
    n_cal, n_hold, n_alt = counts

    def draws(role, n):
        return scale_readings((draw(role, n) @ basis) / np.sqrt(variance))

    cal = draws("CAL", n_cal)
    _checked_adapter(directional_scores, cal["CLEAN"][:2])
    by_cal = {key: directional_scores(paths) for key, paths in cal.items()}
    by_hold = {key: directional_scores(paths) for key, paths in draws("HOLD", n_hold).items()}
    delta = np.zeros((LENGTH, len(SWITCH)))
    delta[ONSET - 1:] = np.sqrt(2 * INTENSITY / len(SWITCH))
    by_alt = {key: directional_scores(np.concatenate((paths + delta, paths - delta)))
              for key, paths in draws("ALT", n_alt).items()}
    records, thresholds, cutoffs = [], [], {}
    for arm in by_cal["CLEAN"]:
        maxima = {key: scores[arm].max(axis=1) for key, scores in by_cal.items()}
        spec = stratified_cutoff(maxima, STRATA, ALPHA)
        cutoffs[arm] = spec["threshold"]
        thresholds.append(dict(source=source, arm=arm, alpha=ALPHA, n_cal=n_cal, **spec))

    for role, cohorts in (("CAL", by_cal), ("HOLD", by_hold), ("ALT", by_alt)):
        for stratum, scores in cohorts.items():
            days = {arm: _first(values, cutoffs[arm], strict=True) for arm, values in scores.items()}
            if role == "ALT":
                found = {arm: (day >= ONSET) & (day < ONSET + CAP) for arm, day in days.items()}
                losses = {arm: np.where(found[arm], day - ONSET + 1, CAP) for arm, day in days.items()}
            for arm, day in days.items():
                extra = {}
                if role == "ALT":
                    extra = dict(j_proxy=INTENSITY, n_signs=2, recall=found[arm].mean(),
                                 capped_loss_days=losses[arm].mean(),
                                 loss_diff_vs_raw_direction=(losses[arm] - losses[RAW_DIRECTION]).mean())
                records.append(dict(source=source, arm=arm, role=role, scenario=stratum, alpha=ALPHA,
                                    n_base=n_alt if role == "ALT" else len(day),
                                    alarm_rate=(day > 0).mean(),
                                    prealarm_rate=((day > 0) & (day < ONSET)).mean(), **extra))
    return pd.DataFrame(records), pd.DataFrame(thresholds)


def main():
    parser = argparse.ArgumentParser(description="Matched L4 past-direction transfer under a scale switch.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    args = parser.parse_args()
    _, _, fit = _public_d1_inputs(args.d1)
    args.out.mkdir(parents=True, exist_ok=True)
    for source in SOURCES:
        rows, thresholds = pilot(source, fit)
        save_fair_csv(rows, args.out / f"f6_direction_{source.lower()}.csv")
        save_fair_csv(thresholds, args.out / f"f6_thresholds_{source.lower()}.csv")
    n_cal, n_hold, n_alt = COHORTS
    contract = dict(l4_pin=L4_PIN, namespace=NAMESPACE, burn_days=BURN, length=LENGTH, onset=ONSET,
                    loss_cap_days=CAP, n_cal=n_cal, n_hold=n_hold, n_alt=n_alt, j_proxy=INTENSITY,
                    leading_scale=SWITCH[0], trailing_scale=SWITCH[-1])
    save_fair_csv(pd.DataFrame([contract]), args.out / "f6_contract.csv")


if __name__ == "__main__":
    main()
