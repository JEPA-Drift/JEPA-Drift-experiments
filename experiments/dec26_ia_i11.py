"""IA-day I11: Page maximum, start mixture and Shiryaev-Roberts e-detector of one shared E0 factor stream.

Null: the E0 null about the KNOWN zero center, so E[F | past] = 1 on every monitored day in both strata.
Clock: monitoring day t = 1 is calendar day 65 and t = 311 is day 375; there is no onset reset.
Starts: Page and the mixture use the 16 E0 grid starts; SR opens one new unit of capital on every monitored day.
SR: R_t = (1 + R_(t-1)) F_t with R_0 = 0 is not normalized, and R_t - t is a martingale. Stopping at the first
R_t >= gamma gives P(T <= H) <= H / gamma, and E[T] >= gamma when the procedure is continued without a horizon.
Mixture: a test martingale, so Ville's inequality applies at 1 / alpha. Page has an empirical cutoff only.
Empirical: a strict cutoff, the larger of the two null-stratum CAL cutoffs; finite epoch and marginal only.
Order: DESIGN, CAL cutoffs, HOLD risk, then ALT. An observed finite-horizon risk is never read as a formal bound.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import endpoint, first_hit, mean_interval
from experiments.dec26_ia_i08 import sign_columns
from experiments.ia_day_design import ALPHAS, K20, read_only
from experiments.ia_day_joint import null_cohort, strata_cells
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, calibrate, spread
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import LENGTH, base_outcomes, path_maxima
from experiments.pca_info_direction_transfer import fit_map
from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED = 2026122611
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=128))
MONITOR_DAYS = LENGTH - SCORE_START + 1
MIXTURE, PAGE, SR = e0.MIXTURE, e0.PAGE, "SHIRYAEV_ROBERTS"
VILLE, SR_GAMMA, EMPIRICAL = e0.VILLE, "SR_GAMMA_HORIZON_OVER_ALPHA", e0.EMPIRICAL
READINGS = ((MIXTURE, VILLE), (SR, SR_GAMMA), (PAGE, EMPIRICAL), (MIXTURE, EMPIRICAL), (SR, EMPIRICAL))
CONTRASTS = (
    ((SR, EMPIRICAL), (MIXTURE, EMPIRICAL)), ((PAGE, EMPIRICAL), (MIXTURE, EMPIRICAL)),
    ((SR, SR_GAMMA), (MIXTURE, VILLE)))
KINDS = MappingProxyType({
    MIXTURE: "TEST_MARTINGALE", PAGE: "MAXIMUM_OVER_STARTS", SR: "UNNORMALIZED_E_DETECTOR"})
STARTS = MappingProxyType({
    MIXTURE: "GRID_16_STARTS_PREWEIGHTED", PAGE: "GRID_16_STARTS_UNWEIGHTED", SR: "DAILY_UNIT_STARTS"})
GUARANTEES = MappingProxyType({
    VILLE: e0.GUARANTEES[VILLE],
    SR_GAMMA: "P(T <= 311) <= 311 / GAMMA IN MONITORING DAYS; E[T] >= GAMMA ONLY IF CONTINUED WITHOUT A HORIZON",
    EMPIRICAL: "EMPIRICAL " + e0.GUARANTEES[EMPIRICAL]})
BOUNDS = ("linear_threshold", "finite_h_bound", "arl_lower_bound_days")


def log_shiryaev_roberts(increments, start=SCORE_START):
    """(B, H) log R_t of R_t = (1 + R_(t-1)) F_t from the one-based start day; -inf (R = 0) before it.

    Each monitored day opens one unit of capital; the sum is never divided by a number of starts.
    """
    increments = np.asarray(increments, dtype=float)
    if increments.ndim != 2 or not 1 <= start <= increments.shape[1]:
        raise ValueError("need (paths, days) log factors and a one-based start day inside them")
    if np.isnan(increments).any() or (increments == np.inf).any():
        raise ValueError("log factors must be finite, or -inf for a zero factor")
    path, log_r = np.full(increments.shape, -np.inf), np.full(len(increments), -np.inf)
    for t in range(start - 1, increments.shape[1]):
        log_r = np.logaddexp(0.0, log_r) + increments[:, t]
        path[:, t] = log_r
    return path


def aggregate(increments):
    """{statistic: (B, LENGTH) log path} of the E0 mixture, the E0 Page maximum and SR on the same log factors."""
    if np.ndim(increments) != 2 or np.shape(increments)[1] != LENGTH:
        raise ValueError(f"need (paths, {LENGTH}) log factors")
    paths = e0.statistics(increments)
    return {MIXTURE: paths[MIXTURE], PAGE: paths[PAGE], SR: log_shiryaev_roberts(increments)}


def aggregate_paths(whitener, observed):
    """aggregate of canonical rows under the frozen FIT map; the E0 factor is computed once per path."""
    if observed.fit.center.any():
        raise ValueError("rows must be canonical about the known zero center")
    return aggregate(e0.log_factor(observed.rows @ whitener.T))


def analytic_records(calibration):
    """One record per alpha with the same finite-horizon bound; only SR has an ARL lower endpoint."""
    detector, records = calibration == SR_GAMMA, []
    for alpha in ALPHAS:
        threshold = (MONITOR_DAYS if detector else 1.0) / alpha
        records.append(MappingProxyType(dict(
            nominal_alpha=alpha, cutoff=math.log(threshold), attainable=True, linear_threshold=threshold,
            finite_h_bound=alpha, arl_lower_bound_days=threshold if detector else math.nan)))
    return tuple(records)


def cut_records(cal):
    """{(statistic, calibration): one record per alpha} with natural-log cutoffs; empirical records carry no bound."""
    cuts = {}
    for statistic, calibration in READINGS:
        if calibration == EMPIRICAL:
            fitted = calibrate({stratum: cal[stratum, statistic] for stratum in NULL_CELLS})
            cuts[statistic, calibration] = tuple(
                MappingProxyType(dict(record, **dict.fromkeys(BOUNDS, math.nan))) for record in fitted)
        else:
            cuts[statistic, calibration] = analytic_records(calibration)
    return MappingProxyType(cuts)


def readings(cuts, paths):
    """{(statistic, calibration): (alphas, paths) first days or -1}; >= an analytic threshold, > a CAL cutoff."""
    out = {}
    for (statistic, calibration), records in cuts.items():
        path = paths[statistic]
        if calibration == EMPIRICAL:
            out[statistic, calibration] = np.stack([first_hit(path, record["cutoff"]) for record in records])
        else:
            index = np.stack([first_alarm(path, record["linear_threshold"]) for record in records])
            out[statistic, calibration] = np.where(index < 0, -1, index + 1)
    return out


def labels(statistic, calibration):
    """Identity columns of one reading; an empirical reading never carries an analytic claim."""
    analytic = calibration != EMPIRICAL
    return dict(statistic=statistic, calibration=calibration, kind=KINDS[statistic], starts=STARTS[statistic],
                operator=">=" if analytic else ">", analytic_validity=analytic, guarantee=GUARANTEES[calibration])


def cut_columns(record):
    """Threshold columns shared by the HOLD and OUTCOMES rows of one cut record."""
    return {name: record[name] for name in (*CUT, *BOUNDS)}


def truncated_length(days):
    """(n,) monitoring days min(T, 311) from day 65; a path without a crossing is right-censored at day 375."""
    return np.where(days > 0, days - SCORE_START + 1, MONITOR_DAYS)


def hold_rows(cuts, hold):
    """One row per reading, alpha and stratum: attained risk with Wilson bounds and the truncated null length."""
    rows = []
    for (reading, records), stratum in product(cuts.items(), NULL_CELLS):
        for record, days in zip(records, hold[(stratum, *reading)]):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            length = mean_interval(truncated_length(days))
            rows.append(dict(
                stratum=stratum, **labels(*reading), **cut_columns(record), n_hold=n, events=events, risk=events / n,
                wilson_lower=lower, wilson_upper=upper, **e0.class_counts(days),
                **{f"truncated_null_length_{name}": value for name, value in length.items()},
                truncated_null_length_reading="RIGHT_CENSORED_AT_DAY_375"))
    return rows


def risk_index(risk):
    """{(stratum, statistic, calibration, alpha): attained HOLD risk}."""
    return {(row["stratum"], row["statistic"], row["calibration"], row["nominal_alpha"]): row["risk"] for row in risk}


def outcome_rows(cells, cuts, hits, information, risk):
    """One ALT row per reading, alpha and stratum; intervals are over bases after averaging both signs."""
    null, rows = risk_index(risk), []
    for (stratum, *reading), values in hits.items():
        for record, days in zip(cuts[tuple(reading)], values):
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                stratum=stratum, **labels(*reading), **cut_columns(record), raw_fixed_j=cells[stratum].j,
                **spread("j_under_d_sigma_d", information[stratum]),
                hold_risk=null[(stratum, *reading, record["nominal_alpha"])], n_base=days.shape[1], n_paths=days.size,
                **e0.class_counts(days), **sign_columns(days),
                **{f"{outcome.lower()}_{name}": value for outcome, base in base_outcomes(days).items()
                   for name, value in mean_interval(base).items()},
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hold, hits, risk):
    """Per-base differences of CONTRASTS at a common nominal level: HOLD crossings, then ALT loss and recall."""
    null, rows = risk_index(risk), []
    cohorts = (("HOLD", hold, e0.crossings), ("ALT", hits, base_outcomes))
    for (role, values, outcomes), stratum, (own, other) in product(cohorts, NULL_CELLS, CONTRASTS):
        level = "NOMINAL_ALPHA" if own[1] == EMPIRICAL else "FINITE_H_BOUND"
        for m, alpha in enumerate(ALPHAS):
            left, right = (outcomes(values[(stratum, *reading)][m]) for reading in (own, other))
            rows += [dict(
                role=role, stratum=stratum, statistic=own[0], calibration=own[1], reference_statistic=other[0],
                reference_calibration=other[1], nominal_alpha=alpha,
                attainable=all(cuts[reading][m]["attainable"] for reading in (own, other)), outcome=outcome,
                n_base=len(left[outcome]), **mean_interval(left[outcome] - right[outcome]),
                hold_risk=null[(stratum, *own, alpha)], reference_hold_risk=null[(stratum, *other, alpha)],
                comparison=f"COMMON_{level}_NOT_MATCHED_RISK", status="EXPLORATORY") for outcome in left]
    return rows


def run_study(seed, save, sizes):
    """Save each table as it completes; cutoffs are fixed before HOLD is drawn and HOLD risk before ALT."""
    source, cells = e0.known_center_source(seed), strata_cells(K20)
    whitener = read_only(fit_map(source.fit.rows).whitener)

    def maxima(observed):
        return {(statistic,): path_maxima(path) for statistic, path in aggregate_paths(whitener, observed).items()}

    cuts = cut_records(null_cohort(source, cells, "CAL", sizes["n_cal"], maxima))
    save("CALIBRATION", [dict(**labels(*reading), **record)
                         for reading, records in cuts.items() for record in records])

    def read(observed):
        return readings(cuts, aggregate_paths(whitener, observed))

    hold = null_cohort(source, cells, "HOLD", sizes["n_hold"], read)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits, information = e0.alt_cohort(source, cells, sizes["n_alt"], read)
    save("OUTCOMES", outcome_rows(cells, cuts, hits, information, risk))
    save("PAIRED", paired_rows(cuts, hold, hits, risk))


def design_record(seed, sizes):
    """JSON-ready plan: the E0 record with the three aggregations, their readings and their separate claims."""
    base = e0.design_record(seed, sizes)
    return dict(
        base, stage="IA_DAY_I11_MATCHED_FACTOR_AGGREGATION",
        size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM",
        monitoring=dict(first_day=SCORE_START, last_day=LENGTH, days=MONITOR_DAYS, clock="T = DAY - 64"),
        null=dict(base["null"], conclusion="E[F | PAST] = 1 ON EVERY DAY; MIXTURE AND R_T - T ARE MARTINGALES"),
        starts=dict(
            base["starts"], applies_to=(MIXTURE, PAGE),
            shiryaev_roberts="ONE NEW UNIT OF CAPITAL ON EACH DAY 65..375; NEVER DIVIDED BY A NUMBER OF STARTS"),
        statistics={
            MIXTURE: "WEIGHTED SUM OF THE GRID START PRODUCTS, UNSTARTED CAPITAL AT 1; TEST MARTINGALE",
            PAGE: "UNWEIGHTED MAXIMUM OF THE GRID START PRODUCTS; NOT AN E-PROCESS, EMPIRICAL CUTOFF ONLY",
            SR: "R_T = (1 + R_(T-1)) F_T, R_0 = 0; E-DETECTOR, NOT A TEST MARTINGALE"},
        readings=[labels(*reading) for reading in READINGS],
        calibration=dict(
            base["calibration"], gamma={str(alpha): MONITOR_DAYS / alpha for alpha in ALPHAS},
            **{SR_GAMMA: "FIRST DAY AT OR ABOVE GAMMA = 311 / ALPHA; USES NO CAL PATH"},
            families="ONE STRICT CUTOFF PER STATISTIC AND ALPHA: THE MAXIMUM OF ITS TWO NULL CAL CUTOFFS"),
        risk="HOLD RISK IS THE CROSSING PROBABILITY ON DAYS 65..375, SAVED BEFORE ANY ALT PATH IS DRAWN",
        arl=f"{SR}/{SR_GAMMA} ONLY: E[T] >= GAMMA IN MONITORING DAYS IF CONTINUED; NO ARL IS ESTIMATED",
        delays=dict(
            capped_loss="DAY - 125 FOR A USEFUL FIRST HIT, ELSE 125; ALL PATHS",
            mean_delay_given_useful="DAY - 125 AVERAGED OVER USEFUL FIRST HITS ONLY",
            truncated_null_length="HOLD MEAN OF MIN(T, 311), RIGHT-CENSORED AT DAY 375; NOT AN ARL ESTIMATE"),
        contrasts=[" MINUS ".join("/".join(reading) for reading in pair) for pair in CONTRASTS],
        not_run=("OTHER_GAMMA", "OTHER_STARTS", "FIXED_START_PRODUCT", "ESTIMATED_CENTER", "K97", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then each aggregate table, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day I11 Page, mixture and SR aggregation of one E0 factor.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or sizes["n_cal"] < 1 or min(sizes["n_hold"], sizes["n_alt"]) < 2:
        parser.error("need a new output directory, seed >= 0, a CAL base and at least two HOLD and ALT bases")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(args.seed, save, sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
