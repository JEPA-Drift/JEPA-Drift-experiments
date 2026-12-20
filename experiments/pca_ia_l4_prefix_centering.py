import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_angular_financial import null_reading, stratified_cutoff
from experiments.pca_ia_financial_risk import SOURCES, portable_draw
from experiments.pca_ia_l4_location_transfer import (
    BURN, CAL_STRATA, COHORTS, L4_PIN, OFFSET_SIZE, STUDENT_PIN, location_scores,
)
from experiments.pca_ia_l4_student import STUDENT_DELTA, STUDENT_NU
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter, _first, _public_d1_inputs, paired_paths
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_financial import CAP
from jepadrift.pipelines import save_fair_csv

NAMESPACE, ALPHA, J_PROXY, SUPPORT = 2026122010, .05, .05, "TAIL"
PREFIX, AXIS = BURN, "LAST_FIT_PC"
SCORES = ("HUBER_FULL", "L4_STUDENT7")
POLICIES = ("FIXED", "PREFIX")
OFFSETS = {"CENTER_OFFSET_PLUS": OFFSET_SIZE, "CENTER_OFFSET_MINUS": -OFFSET_SIZE}
STRATA = (*CAL_STRATA, *OFFSETS)
BACKGROUNDS = ("CLEAN", *OFFSETS)


def prefix_coordinates(paths, basis, variance):
    """FIXED and PREFIX FIT-whitened coordinates; PREFIX subtracts each path's frozen last-axis prefix mean."""
    paths = np.asarray(paths, dtype=float)
    if paths.ndim != 3 or paths.shape[1] <= PREFIX or paths.shape[2] != len(variance):
        raise ValueError("prefix centering needs (base, time>prefix, FIT channels)")
    fixed = (paths @ basis) / np.sqrt(variance)
    estimate = fixed[:, :PREFIX, -1].mean(axis=1)
    centred = fixed.copy()
    centred[..., -1] -= estimate[:, None]
    return {"FIXED": fixed, "PREFIX": centred}, estimate


def centering_scores(paths, basis, variance):
    """Clipped Huber and Student-7 location scores under both centering policies on the same input paths."""
    coordinates, _ = prefix_coordinates(paths, basis, variance)
    eye, one = np.eye(len(variance)), np.ones(len(variance))
    out = {}
    for policy in POLICIES:
        scores = location_scores(coordinates[policy], eye, one, student_transfer=True)
        out.update({f"{score}_{policy}": scores[score] for score in SCORES})
    return out


def _split(arm):
    return arm.rsplit("_", 1)


def pilot(source, fit, counts=COHORTS):
    """Calibrate each score and policy on the five F5 strata, then read shared HOLD and ALT copies."""
    center, basis, variance = fit_geometry(fit)
    draw = portable_draw(source, fit - center, basis, variance, namespace=NAMESPACE)
    n_cal, n_hold, n_alt = counts
    tail = np.sqrt(variance[-1]) * basis[:, -1]

    def score(paths):
        return centering_scores(paths, basis, variance)

    def reading(paths, stratum):
        if stratum in OFFSETS:
            return paths + OFFSETS[stratum] * tail
        return null_reading(paths, basis, variance, stratum)

    cal, hold = draw("CAL", n_cal), draw("HOLD", n_hold)
    _checked_adapter(score, cal[:2])
    by_cal = {stratum: score(reading(cal, stratum)) for stratum in STRATA}
    by_hold = {stratum: score(reading(hold, stratum)) for stratum in STRATA}
    alt, by_alt = draw("ALT", n_alt), {}
    for background in BACKGROUNDS:
        for kind, support, j, _, paths in paired_paths(reading(alt, background), basis, variance):
            if (kind, support, j) == ("MEAN", SUPPORT, J_PROXY):
                by_alt[background] = score(paths.reshape(-1, LENGTH, fit.shape[1]))
    records, thresholds, cutoffs = [], [], {}
    for arm in by_cal["CLEAN"]:
        maxima = {stratum: scores[arm].max(axis=1) for stratum, scores in by_cal.items()}
        spec = stratified_cutoff(maxima, STRATA, ALPHA)
        cutoffs[arm] = spec["threshold"]
        name, policy = _split(arm)
        thresholds.append(dict(source=source, arm=arm, score=name, centering=policy, alpha=ALPHA, n_cal=n_cal, **spec))
    for role, cohorts in (("CAL", by_cal), ("HOLD", by_hold), ("ALT", by_alt)):
        for nuisance, scores in cohorts.items():
            days = {arm: _first(values, cutoffs[arm], strict=True) for arm, values in scores.items()}
            found = {arm: (day >= ONSET) & (day < ONSET + CAP) for arm, day in days.items()}
            losses = {arm: np.where(found[arm], day - ONSET + 1, CAP) for arm, day in days.items()}
            for arm, day in days.items():
                name, policy = _split(arm)
                early = (day > 0) & (day < ONSET)
                extra = {}
                if role == "ALT":
                    extra = dict(support=SUPPORT, j_proxy=J_PROXY, n_signs=len(day) // n_alt,
                                 n_found=int(found[arm].sum()), recall=found[arm].mean(),
                                 capped_loss_days=losses[arm].mean(),
                                 loss_diff_vs_fixed=(losses[arm] - losses[f"{name}_FIXED"]).mean())
                records.append(dict(source=source, arm=arm, score=name, centering=policy, role=role,
                                    nuisance=nuisance, alpha=ALPHA, n_base=n_alt if role == "ALT" else len(day),
                                    n_paths=len(day), n_alarms=int((day > 0).sum()), alarm_rate=(day > 0).mean(),
                                    n_prealarms=int(early.sum()), prealarm_rate=early.mean(), **extra))
    return pd.DataFrame(records), pd.DataFrame(thresholds)


def main():
    parser = argparse.ArgumentParser(description="F7 fixed FIT versus frozen prefix centering on the F5 last axis.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    args = parser.parse_args()
    _, _, fit = _public_d1_inputs(args.d1)
    args.out.mkdir(parents=True, exist_ok=True)
    for source in SOURCES:
        rows, thresholds = pilot(source, fit)
        save_fair_csv(rows, args.out / f"f7_prefix_{source.lower()}.csv")
        save_fair_csv(thresholds, args.out / f"f7_thresholds_{source.lower()}.csv")
    n_cal, n_hold, n_alt = COHORTS
    contract = dict(l4_pin=L4_PIN, student_pin=STUDENT_PIN, student_nu=STUDENT_NU, student_delta=STUDENT_DELTA,
                    namespace=NAMESPACE, burn_days=BURN, first_scored_day=BURN + 1, prefix_sessions=PREFIX,
                    prefix_axis=AXIS, prefix_axis_source="F5_CENTER_OFFSET_DESIGN",
                    prefix_statistic="MEAN_FIT_WHITENED_COORDINATE", prefix_frozen=True,
                    prefix_state_reuse="HUBER_SCALE_INITIALIZED_ON_CORRECTED_PREFIX",
                    scores="+".join(SCORES), centering="+".join(POLICIES), length=LENGTH, onset=ONSET,
                    loss_cap_days=CAP, n_cal=n_cal, n_hold=n_hold, n_alt=n_alt, alpha=ALPHA,
                    cal_strata="+".join(STRATA), alt_backgrounds="+".join(BACKGROUNDS), alt_support=SUPPORT,
                    j_proxy=J_PROXY, center_offset_size=OFFSET_SIZE, center_offset_axis=AXIS,
                    center_offset_first_day=1)
    save_fair_csv(pd.DataFrame([contract]), args.out / "f7_contract.csv")


if __name__ == "__main__":
    main()
