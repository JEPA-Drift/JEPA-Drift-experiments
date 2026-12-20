"""F10A: F8 centre shrinkage with a measured 32-day prefix-mean variance on the F5 last FIT axis.

F8 subtracted SHRINK_WEIGHT = n b^2 / (1 + n b^2) times the 32-session prefix mean (n = PREFIX, b = OFFSET_SIZE),
the minimax linear weight only if Var(prefix mean) = 1/n. F10A measures that variance directly: V32 is the
population variance, over paths and every sliding 32-day window, of the 32-day means of the FIT-whitened last-axis
coordinate on a disjoint DEV draw of the same source and namespace. V32 already is the variance of the mean and is
never divided by n again; the measured weight is w = b^2 / (b^2 + V32). V32 and w are frozen in a read-only
mapping before the first CAL path is drawn and are written to the contract with the ratio V32 / (1/32).

DEV role: portable_draw draws only CAL, HOLD, ALT and NORM, so F10A substitutes NORM and declares it in the
contract (dev_role, dev_role_substituted). NORM has its own spawn key, disjoint from the CAL, HOLD and ALT paths.

FIXED (weight 0, the F5 score), SHRUNK_F8 (SHRINK_WEIGHT imported from F8) and SHRUNK_MEASURED (w) share paths,
prefix support, the day-33 freeze and the Huber initialisation; prefix_coordinates is reused unchanged and the
weights come from an explicit mapping. Six arms, one strict composite cutoff per arm over the five F8 strata, the
F8 cohorts and ALT backgrounds, a fresh namespace. F8 is not re-run and nothing is swept.

Decision rule, fixed in CRITERION and written to the contract before any reading: a policy beats FIXED iff, for
every source and score, its worst calibrated-stratum HOLD alarm rate is at most FIXED's and its ALT capped loss
paired against HUBER_FULL_FIXED, averaged over ALT backgrounds, is strictly below FIXED's. shrinkage_verdict is
"CLOSED" when no policy beats FIXED, otherwise "OPEN" with shrinkage_winner named. The verdict is descriptive, not
a selection on HOLD; it had not been read when this docstring was written and is carried by f10a_contract.csv.

Stress (HOLD only, not calibrated, outside the criterion): OFF_AXIS_OFFSET_PLUS adds a constant +b offset from day 1
on FIT axis -2. Every policy still corrects only the last axis; no direction is given to the model.

Known limitations:
- V32 is one plug-in per source from N_DEV DEV paths; its sampling error is not propagated.
- b^2 / (b^2 + V32) is minimax for the squared centre error over constant |mu| <= b given Var(prefix mean) = V32;
  it is not optimal for the delay criterion and carries no risk or loss guarantee.
- Each arm has its own strict CAL cutoff, so recall and loss are read at each arm's attained HOLD risk. No intervals.
"""
import argparse
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.pca_ia_angular_financial import null_reading, stratified_cutoff
from experiments.pca_ia_financial_risk import DRAW_ROLES, SOURCES, portable_draw
from experiments.pca_ia_l4_location_transfer import BURN, COHORTS, OFFSET_SIZE, location_scores
from experiments.pca_ia_l4_prefix_centering import (
    AXIS, BACKGROUNDS, J_PROXY, OFFSETS, PREFIX, SCORES, SHRINK_BOUND, SHRINK_WEIGHT, STRATA, SUPPORT,
    prefix_coordinates,
)
from experiments.pca_ia_matched_transfer import (
    ALPHA, LENGTH, ONSET, _checked_adapter, _first, _public_d1_inputs, paired_paths,
)
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_financial import CAP
from jepadrift.pipelines import save_fair_csv

NAMESPACE, N_DEV = 2026122017, 512
DEV_ROLE = "DEV" if "DEV" in DRAW_ROLES else "NORM"
POLICIES = ("FIXED", "SHRUNK_F8", "SHRUNK_MEASURED")
ARMS = {f"{score}_{policy}": (score, policy) for score in SCORES for policy in POLICIES}
REFERENCE = "HUBER_FULL_FIXED"
STRESS = {"OFF_AXIS_OFFSET_PLUS": (-2, OFFSET_SIZE)}
CRITERION = ("BEATS_FIXED_IFF_EVERY_SOURCE_AND_SCORE_WORST_CALIBRATED_HOLD_ALARM_RATE_LE_FIXED_AND_"
             "MEAN_OVER_ALT_BACKGROUNDS_CAPPED_LOSS_PAIRED_VS_HUBER_FULL_FIXED_LT_FIXED")


def window_variance(z, n=PREFIX):
    """Population variance, over paths and every sliding n-day window, of the n-day means of z (base, time)."""
    z = np.asarray(z, dtype=float)
    if z.ndim != 2 or z.shape[1] < n or not np.isfinite(z).all():
        raise ValueError("window variance needs finite (base, time >= n) coordinates")
    return float(np.lib.stride_tricks.sliding_window_view(z, n, axis=1).mean(axis=-1).var())


def measure_v32(paths, basis, variance):
    """V32 = Var(mean of PREFIX consecutive days) of the FIT-whitened last axis; it is not divided by n again."""
    paths = np.asarray(paths, dtype=float)
    if paths.ndim != 3 or paths.shape[2] != len(variance):
        raise ValueError("V32 needs (base, time, FIT channels) DEV paths")
    v32 = window_variance((paths @ basis[:, -1]) / np.sqrt(variance[-1]))
    if not v32 > 0:
        raise ValueError(f"V32 must be strictly positive, got {v32!r}")
    return v32


def freeze_weights(v32, bound=SHRINK_BOUND):
    """Read-only explicit weights: SHRUNK_F8 is the F8 constant, SHRUNK_MEASURED is b^2 / (b^2 + V32)."""
    if not (np.isfinite(v32) and v32 > 0):
        raise ValueError(f"V32 must be finite and strictly positive, got {v32!r}")
    return MappingProxyType({"FIXED": 0., "SHRUNK_F8": SHRINK_WEIGHT,
                             "SHRUNK_MEASURED": bound * bound / (bound * bound + v32)})


def measured_coordinates(paths, basis, variance, weights):
    """F8 prefix_coordinates (FIXED only, unchanged) gives the frozen estimate; each policy subtracts its weight."""
    fixed_only, estimate = prefix_coordinates(paths, basis, variance, ("FIXED",))
    fixed, out = fixed_only["FIXED"], {}
    for policy in POLICIES:
        if policy == "FIXED":
            out[policy] = fixed
            continue
        centred = fixed.copy()
        centred[..., -1] -= weights[policy] * estimate[:, None]
        out[policy] = centred
    return out, estimate


def measured_scores(paths, basis, variance, weights):
    """Huber and Student-7 scores per policy on the same paths and Huber initialisation, plus the prefix estimate."""
    coordinates, estimate = measured_coordinates(paths, basis, variance, weights)
    eye, one = np.eye(len(variance)), np.ones(len(variance))
    out = {}
    for policy in POLICIES:
        scores = location_scores(coordinates[policy], eye, one, student_transfer=True)
        out.update({f"{score}_{policy}": scores[score] for score in SCORES})
    return out, estimate


def pilot(source, fit, counts=COHORTS, n_dev=N_DEV):
    """Measure V32 on DEV and freeze the weights, then calibrate six arms on CAL and read HOLD and ALT."""
    center, basis, variance = fit_geometry(fit)
    draw = portable_draw(source, fit - center, basis, variance, namespace=NAMESPACE)
    v32 = measure_v32(draw(DEV_ROLE, n_dev), basis, variance)
    weights = freeze_weights(v32)
    measurement = dict(source=source, n_dev=n_dev, v32=v32, v32_iid=1 / PREFIX,
                       misspecification_ratio=v32 / (1 / PREFIX), shrink_weight_f8=weights["SHRUNK_F8"],
                       shrink_weight_measured=weights["SHRUNK_MEASURED"])
    n_cal, n_hold, n_alt = counts
    tail = np.sqrt(variance[-1]) * basis[:, -1]

    def score(paths):
        return measured_scores(paths, basis, variance, weights)[0]

    def reading(paths, stratum):
        if stratum in OFFSETS:
            return paths + OFFSETS[stratum] * tail
        if stratum in STRESS:
            axis, size = STRESS[stratum]
            return paths + size * np.sqrt(variance[axis]) * basis[:, axis]
        return null_reading(paths, basis, variance, stratum)

    cal = draw("CAL", n_cal)
    _checked_adapter(score, cal[:2])
    by_cal = {stratum: score(reading(cal, stratum)) for stratum in STRATA}
    hold, by_hold, errors = draw("HOLD", n_hold), {}, []
    for stratum in (*STRATA, *STRESS):
        by_hold[stratum], estimate = measured_scores(reading(hold, stratum), basis, variance, weights)
        mu = OFFSETS.get(stratum, 0.)
        for policy in POLICIES:
            error = mu - weights[policy] * estimate
            errors.append(dict(source=source, centering=policy, weight=weights[policy], nuisance=stratum,
                               role="HOLD", centre_offset=mu, n_paths=len(error), centre_error_mean=error.mean(),
                               centre_error_sd=error.std(), centre_error_rmse=np.sqrt((error * error).mean())))
    alt, by_alt = draw("ALT", n_alt), {}
    for background in BACKGROUNDS:
        for kind, support, j, _, paths in paired_paths(reading(alt, background), basis, variance):
            if (kind, support, j) == ("MEAN", SUPPORT, J_PROXY):
                by_alt[background] = score(paths.reshape(-1, LENGTH, fit.shape[1]))
    records, thresholds, cutoffs = [], [], {}
    for arm, (name, policy) in ARMS.items():
        maxima = {stratum: scores[arm].max(axis=1) for stratum, scores in by_cal.items()}
        spec = stratified_cutoff(maxima, STRATA, ALPHA)
        cutoffs[arm] = spec["threshold"]
        thresholds.append(dict(source=source, arm=arm, score=name, centering=policy, weight=weights[policy],
                               alpha=ALPHA, n_cal=n_cal, **spec))
    for role, cohorts in (("CAL", by_cal), ("HOLD", by_hold), ("ALT", by_alt)):
        for nuisance, scores in cohorts.items():
            days = {arm: _first(scores[arm], cutoffs[arm], strict=True) for arm in ARMS}
            found = {arm: (day >= ONSET) & (day < ONSET + CAP) for arm, day in days.items()}
            losses = {arm: np.where(found[arm], day - ONSET + 1, CAP) for arm, day in days.items()}
            for arm, day in days.items():
                name, policy = ARMS[arm]
                early, extra = (day > 0) & (day < ONSET), {}
                if role == "ALT":
                    extra = dict(support=SUPPORT, j_proxy=J_PROXY, n_signs=len(day) // n_alt,
                                 n_found=int(found[arm].sum()), recall=found[arm].mean(),
                                 capped_loss_days=losses[arm].mean(),
                                 loss_diff_vs_huber_fixed=(losses[arm] - losses[REFERENCE]).mean(),
                                 loss_diff_vs_fixed=(losses[arm] - losses[f"{name}_FIXED"]).mean())
                records.append(dict(source=source, arm=arm, score=name, centering=policy, weight=weights[policy],
                                    role=role, nuisance=nuisance, calibrated=nuisance in STRATA, alpha=ALPHA,
                                    n_base=n_alt if role == "ALT" else len(day), n_paths=len(day),
                                    n_alarms=int((day > 0).sum()), alarm_rate=(day > 0).mean(),
                                    n_prealarms=int(early.sum()), prealarm_rate=early.mean(), **extra))
    return pd.DataFrame(records), pd.DataFrame(thresholds), pd.DataFrame(errors), measurement


def verdict(rows):
    """Apply CRITERION over every source and score; returns the verdict and the winning policies."""
    hold = rows[rows.role.eq("HOLD") & rows.calibrated.astype(bool)]
    worst = hold.groupby(["source", "score", "centering"]).alarm_rate.max()
    loss = rows[rows.role.eq("ALT")].groupby(["source", "score", "centering"]).loss_diff_vs_huber_fixed.mean()
    cells = worst.xs("FIXED", level="centering").index

    def beats(policy, source, score):
        key, base = (source, score, policy), (source, score, "FIXED")
        return worst[key] <= worst[base] and loss[key] < loss[base]

    winners = [policy for policy in POLICIES[1:] if all(beats(policy, *cell) for cell in cells)]
    return ("OPEN" if winners else "CLOSED"), "+".join(winners) or "NONE"


def _contract(measurements, rows):
    """One row per source: frozen V32 and weights, declared criterion, verdict over all sources."""
    shrinkage_verdict, winner = verdict(rows)
    n_cal, n_hold, n_alt = COHORTS
    common = dict(namespace=NAMESPACE, dev_role_requested="DEV", dev_role=DEV_ROLE,
                  dev_role_substituted=DEV_ROLE != "DEV", v32_divided_by_n=False,
                  v32_statistic="POPULATION_VAR_OF_SLIDING_32_DAY_MEANS_OVER_PATHS_AND_WINDOWS_LAST_FIT_PC",
                  shrink_bound=SHRINK_BOUND, shrink_n=PREFIX, shrink_weight_measured_formula="b*b/(b*b+V32)",
                  weights_frozen_before_first_cal_path=True, prefix_sessions=PREFIX, prefix_axis=AXIS,
                  first_scored_day=BURN + 1, scores="+".join(SCORES), centering="+".join(POLICIES),
                  cal_strata="+".join(STRATA), alt_backgrounds="+".join(BACKGROUNDS), alt_support=SUPPORT,
                  j_proxy=J_PROXY, stress_readings="+".join(STRESS), stress_axis="FIT_PC_-2",
                  stress_corrected_by_policy=False, off_axis_direction_given_to_model=False, alpha=ALPHA,
                  length=LENGTH, onset=ONSET, loss_cap_days=CAP, n_cal=n_cal, n_hold=n_hold, n_alt=n_alt,
                  loss_reference=REFERENCE, arm_selection="NONE", shrinkage_criterion=CRITERION)
    return pd.DataFrame([dict(**common, **measurement, shrinkage_verdict=shrinkage_verdict, shrinkage_winner=winner)
                         for measurement in measurements])


def main(argv=None):
    parser = argparse.ArgumentParser(description="F10A fixed versus F8 and measured-variance centre shrinkage.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    args = parser.parse_args(argv)
    _, _, fit = _public_d1_inputs(args.d1)
    args.out.mkdir(parents=True, exist_ok=True)
    measurements, frames = [], []
    for source in SOURCES:
        rows, thresholds, errors, measurement = pilot(source, fit)
        save_fair_csv(rows, args.out / f"f10a_shrinkage_{source.lower()}.csv")
        save_fair_csv(thresholds, args.out / f"f10a_thresholds_{source.lower()}.csv")
        save_fair_csv(errors, args.out / f"f10a_centre_error_{source.lower()}.csv")
        measurements.append(measurement)
        frames.append(rows)
    save_fair_csv(_contract(measurements, pd.concat(frames, ignore_index=True)), args.out / "f10a_contract.csv")


if __name__ == "__main__":
    main()
