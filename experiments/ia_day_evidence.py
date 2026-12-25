"""IA-day E0: fixed-start evidence, a mixture of starts and the Page maximum of one bounded factor.

Null: given the past, each raw row is centrally symmetric about a KNOWN zero center. The whitening map is frozen on
FIT and the direction reads strictly earlier rows, so flipping the current row only flips the sign of the projection u.
Factor: F = 2 / (1 + exp(-2u)) lies in [0, 2] and F(u) + F(-u) = 2, hence E[F | past] = 1 exactly, in both strata.
Evidence: the fixed-start product and the weighted mixture of starts are test martingales. Ville's inequality bounds
their probability of ever reaching 1 / alpha by alpha, for any horizon.
Page: the maximum over the same starts is not a test martingale; it only has a cutoff fitted on CAL epoch maxima.
Order: DESIGN, CAL cutoffs, HOLD risk, then ALT. Factor, starts and weights are constants of this file.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import replace
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import ALPHAS, K20, describe, make_source, read_only, realize, root_seed
from experiments.ia_day_joint import null_cohort, strata_cells
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, calibrate, spread
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, ONSET, base_outcomes, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits, fit_map
from experiments.pca_scale_invariant import spatial_window
from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, NAMESPACE = 2026122541, 0x4530
SIZES = MappingProxyType(dict(n_cal=1024, n_hold=4096, n_alt=512))
FACTOR, WINDOW = "SPATIAL_JS_SYM", SCORE_START - 1
N_STARTS, START_STEP = 16, 16
START_DAYS = tuple(range(SCORE_START, SCORE_START + N_STARTS * START_STEP, START_STEP))
START_WEIGHTS = (1.0 / N_STARTS,) * N_STARTS
STATISTICS = FIXED, MIXTURE, PAGE = "FIXED_START_PRODUCT", "START_MIXTURE", "PAGE_MAXIMUM"
E_PROCESSES = (FIXED, MIXTURE)
VILLE, EMPIRICAL = "VILLE_INVERSE_ALPHA", "EMPIRICAL_CAL_MAXIMA"
READINGS = (*product(E_PROCESSES, (VILLE, EMPIRICAL)), (PAGE, EMPIRICAL))
GUARANTEES = MappingProxyType({
    VILLE: "P(SUP M >= 1 / ALPHA) <= ALPHA AT ANY HORIZON UNDER THE STATED NULL",
    EMPIRICAL: "MARGINAL OVER EXCHANGEABLE CAL EPOCHS ON DAYS 65..375 ONLY"})
CONTRASTS = (
    ((MIXTURE, VILLE), (FIXED, VILLE)), ((MIXTURE, EMPIRICAL), (FIXED, EMPIRICAL)),
    ((FIXED, EMPIRICAL), (PAGE, EMPIRICAL)), ((MIXTURE, EMPIRICAL), (PAGE, EMPIRICAL)),
    ((FIXED, VILLE), (FIXED, EMPIRICAL)), ((MIXTURE, VILLE), (MIXTURE, EMPIRICAL)))


def source_seed(seed):
    """128-bit source seed in the E0 namespace; it replaces the seed in the P0 key of every role."""
    words = np.random.SeedSequence([seed, NAMESPACE]).generate_state(4)
    return int.from_bytes(words.astype("<u4").tobytes(), "little")


def known_center_source(seed):
    """K20 source whose canonical rows are X / d0: the true zero center is used and the FIT mean is ignored."""
    source = make_source(source_seed(seed), K20)
    return replace(source, fit=replace(source.fit, center=read_only(np.zeros(K20))))


def log_factor(Y):
    """(B, H) log F of whitened rows; the JS direction of a day reads the at most WINDOW strictly earlier rows."""
    return spatial_window(Y, WINDOW)[1][FACTOR]


def start_products(increments, starts):
    """(starts, B, H) log products of F from each one-based start day on; an unreached start stays at log 1."""
    total, days = np.cumsum(increments, axis=1), np.arange(1, increments.shape[1] + 1)
    return np.stack([np.where(days >= start, total - total[:, [start - 2]], 0.0) for start in starts])


def log_mixture(products, weights):
    """(B, H) log of the weighted sum of start products; mass outside the weights is held at value 1."""
    weights, idle = np.asarray(weights, dtype=float), 1.0 - math.fsum(weights)
    if weights.shape != products.shape[:1] or not (weights > 0.0).all() or idle < 0.0:
        raise ValueError("need one positive weight per start with a sum of at most 1")
    path = np.logaddexp.reduce(products + np.log(weights)[:, None, None], axis=0)
    return np.logaddexp(path, math.log(idle)) if idle > 0.0 else path


def page_maximum(products, starts):
    """(B, H) log maximum over the starts already reached, without weights; zero before the first start."""
    started = np.arange(1, products.shape[2] + 1) >= np.asarray(starts)[:, None]
    path = np.where(started[:, None], products, -np.inf).max(axis=0)
    return np.where(started.any(axis=0), path, 0.0)


def statistics(increments, starts=START_DAYS, weights=START_WEIGHTS):
    """{statistic: (B, H) log path} of three statistics of the same factor; the first start is the fixed one."""
    products = start_products(increments, starts)
    return {FIXED: products[0], MIXTURE: log_mixture(products, weights), PAGE: page_maximum(products, starts)}


def evidence_paths(whitener, observed, role, ledger):
    """{statistic: (paths, LENGTH) log path} from canonical rows and the frozen FIT map only."""
    with timed(ledger, K20, role, "EVIDENCE", len(observed.rows)):
        return statistics(log_factor(observed.rows @ whitener.T))


def cut_records(cal):
    """{(statistic, calibration): one record per alpha} with natural-log cutoffs; PAGE has no 1 / alpha record."""
    ville = tuple(dict(nominal_alpha=alpha, cutoff=math.log(1.0 / alpha), attainable=True) for alpha in ALPHAS)
    return MappingProxyType({
        (statistic, calibration): ville if calibration == VILLE else calibrate(
            {stratum: cal[stratum, statistic] for stratum in NULL_CELLS})
        for statistic, calibration in READINGS})


def readings(cuts, paths):
    """{(statistic, calibration): (alphas, paths) first days or -1}; >= 1 / alpha for Ville, > cutoff for CAL."""
    out = {}
    for (statistic, calibration), records in cuts.items():
        path = paths[statistic]
        if calibration == VILLE:
            index = np.stack([first_alarm(path, 1.0 / record["nominal_alpha"]) for record in records])
            out[statistic, calibration] = np.where(index < 0, -1, index + 1)
        else:
            out[statistic, calibration] = first_hits(path, records)
    return out


def alt_cohort(source, cells, n, read):
    """({(stratum, *reading): hit days (alphas, 2 signs, n)}, {stratum: (n,) J under D Sigma D}) on shared bases."""
    parts, information = {}, {}
    for start, (stratum, cell) in product(range(0, n, BATCH_PATHS // 2), cells.items()):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        observed, truth = realize(source, cell, "ALT", bases)
        information.setdefault(stratum, []).append(truth.daily_j[:, ONSET - 1])
        for key, days in read(observed).items():
            parts.setdefault((stratum, *key), []).append(days.reshape(-1, 2, len(bases)))
    return ({key: np.concatenate(values, axis=-1) for key, values in parts.items()},
            {stratum: np.concatenate(values) for stratum, values in information.items()})


def labels(statistic, calibration):
    """Identity columns of one reading; only the product and the mixture are e-processes."""
    e_process = statistic in E_PROCESSES
    return dict(statistic=statistic, calibration=calibration, e_process=e_process,
                kind="TEST_MARTINGALE" if e_process else "MAXIMUM_OVER_STARTS", guarantee=GUARANTEES[calibration])


def class_counts(days):
    """First-crossing counts: early 65..125, useful 126..250, late 251..375 and missed."""
    counts = day_counts(endpoint(days)[0])
    return {**{f"count_{name}": counts[f"count_{name}"] for name in ("early", "useful", "late")},
            "count_missed": counts["count_absent"]}


def hold_rows(cuts, hold):
    """One row per reading, alpha and stratum: epoch crossing risk with its pointwise Wilson interval and classes."""
    rows = []
    for (reading, records), stratum in product(cuts.items(), NULL_CELLS):
        for record, days in zip(records, hold[(stratum, *reading)]):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            rows.append(dict(
                stratum=stratum, **labels(*reading), **{name: record[name] for name in CUT},
                ville_bound=record["nominal_alpha"] if reading[1] == VILLE else math.nan, n_hold=n, events=events,
                risk=events / n, wilson_lower=lower, wilson_upper=upper, **class_counts(days)))
    return rows


def outcome_rows(cells, cuts, hits, information, risk):
    """One ALT row per reading, alpha and stratum; intervals are over bases after averaging both signs."""
    null = {(row["stratum"], row["statistic"], row["calibration"], row["nominal_alpha"]): row["risk"] for row in risk}
    rows = []
    for (stratum, *reading), values in hits.items():
        for record, days in zip(cuts[tuple(reading)], values):
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                stratum=stratum, **labels(*reading), **{name: record[name] for name in CUT},
                raw_fixed_j=cells[stratum].j, **spread("j_under_d_sigma_d", information[stratum]),
                hold_risk=null[(stratum, *reading, record["nominal_alpha"])], n_base=days.shape[1], n_paths=days.size,
                **class_counts(days),
                **{f"{outcome.lower()}_{name}": value for outcome, base in base_outcomes(days).items()
                   for name, value in mean_interval(base).items()},
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def crossings(days):
    """{outcome: (n,) per-base value} of HOLD crossing days (n,)."""
    return {"CROSSING": (days > 0).astype(float)}


def paired_rows(cuts, hold, hits):
    """Per-base differences of CONTRASTS at a common nominal alpha: HOLD crossings, then ALT loss and recall."""
    cohorts, rows = (("HOLD", hold, crossings), ("ALT", hits, base_outcomes)), []
    for (role, values, outcomes), stratum, (own, other) in product(cohorts, NULL_CELLS, CONTRASTS):
        for m, alpha in enumerate(ALPHAS):
            left, right = (outcomes(values[(stratum, *reading)][m]) for reading in (own, other))
            rows += [dict(
                role=role, stratum=stratum, statistic=own[0], calibration=own[1], reference_statistic=other[0],
                reference_calibration=other[1], nominal_alpha=alpha,
                attainable=all(cuts[reading][m]["attainable"] for reading in (own, other)), outcome=outcome,
                n_base=len(left[outcome]), **mean_interval(left[outcome] - right[outcome]),
                comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY") for outcome in left]
    return rows


def run_study(seed, save, sizes):
    """Save each table as it completes; cutoffs are fixed before HOLD is drawn and HOLD risk before ALT."""
    source, cells, ledger = known_center_source(seed), strata_cells(K20), []
    whitener = read_only(fit_map(source.fit.rows).whitener)

    def maxima(observed):
        paths = evidence_paths(whitener, observed, "CAL", ledger)
        return {(statistic,): path_maxima(path) for statistic, path in paths.items()}

    cuts = cut_records(null_cohort(source, cells, "CAL", sizes["n_cal"], maxima))
    save("CALIBRATION", [dict(**labels(*reading), **record)
                         for reading, records in cuts.items() for record in records])

    def read(role):
        return lambda observed: readings(cuts, evidence_paths(whitener, observed, role, ledger))

    hold = null_cohort(source, cells, "HOLD", sizes["n_hold"], read("HOLD"))
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits, information = alt_cohort(source, cells, sizes["n_alt"], read("ALT"))
    save("OUTCOMES", outcome_rows(cells, cuts, hits, information, risk))
    save("PAIRED", paired_rows(cuts, hold, hits))
    save("COST", cost_rows(ledger))


def design_record(seed, sizes):
    """JSON-ready plan with the exact null assumptions, written before any path is drawn."""
    cells, root = strata_cells(K20), source_seed(seed)
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_E0_EVIDENCE", status="EXPLORATORY", initial=cells["CLEAN"].name, dimension=K20,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        numpy=np.__version__, source_namespace=NAMESPACE,
        role_roots={role: str(root_seed(root, K20, role, "NOISE"))
                    for role in ("FIT", "CAL", "HOLD", "ALT")},
        key="SOURCE SEED = SEEDSEQUENCE([SEED, SOURCE_NAMESPACE]); IT REPLACES SEED IN THE P0 KEY OF EVERY ROLE",
        access=dict(base["access"], methods="ROWS X / D0 ABOUT THE KNOWN ZERO CENTER AND THE FROZEN CLEAN FIT MAP"),
        fit=dict(base["fit"], center="FIT MEAN CENTERS THE FIT PANEL ONLY; MONITORED ROWS USE THE KNOWN ZERO CENTER"),
        roles=dict(base["roles"], choices="NONE; NO DEV OR NORM ROLE IS DRAWN",
                   weights="START WEIGHTS ARE CONSTANTS; NO DATA ROLE SETS THEM"),
        null=dict(
            symmetry="GIVEN THE PAST, THE RAW ROW X AND -X HAVE THE SAME LAW; THE GENERATOR IS IID GAUSSIAN",
            center="KNOWN AND EQUAL TO ZERO; AN ESTIMATED CENTER WOULD BREAK THE EXACT STATEMENT",
            scale="D0 AND THE WHITENING MAP ARE FROZEN ON FIT; THE NOISE SCALE IS FIXED GIVEN THE PAST",
            radius="THE ROW IS DIVIDED BY ITS OWN NORM, AN EVEN FUNCTION OF THE ROW, SO SYMMETRY IS KEPT",
            direction="LR-JS MEAN OF STRICTLY EARLIER SPATIAL ROWS",
            conclusion="E[F | PAST] = 1 ON EVERY DAY, HENCE THE PRODUCT AND THE MIXTURE ARE TEST MARTINGALES",
            strata="EXACT IN BOTH STRATA: A ZERO-MEAN COORDINATE SCALE STEP KEEPS CENTRAL SYMMETRY",
            not_needed="GAUSSIANITY, INDEPENDENCE OR A CORRECT COVARIANCE"),
        factor=dict(
            name=FACTOR, window=WINDOW, bounds=(0, 2), formula="2 / (1 + EXP(-2U)), U = DIRECTION' SQRT(K) Y / ||Y||"),
        starts=dict(
            days=START_DAYS, weights=START_WEIGHTS, weight_sum=math.fsum(START_WEIGHTS),
            inactive="A START NOT YET REACHED AND ANY UNASSIGNED MASS STAY AT VALUE 1",
            choice="EVERY 16 DAYS FROM DAY 65, UNIFORM, FIXED IN CODE; THE ONSET IS NOT A START"),
        statistics={
            FIXED: "PRODUCT OF F FROM DAY 65; TEST MARTINGALE",
            MIXTURE: "WEIGHTED SUM OF THE START PRODUCTS; TEST MARTINGALE",
            PAGE: "UNWEIGHTED MAXIMUM OF THE START PRODUCTS; NOT AN E-PROCESS, EMPIRICAL CUTOFF ONLY"},
        readings=[labels(*reading) for reading in READINGS],
        calibration=dict(
            base["calibration"], strata=tuple(NULL_CELLS), cutoff_unit="NATURAL LOG",
            VILLE_INVERSE_ALPHA="FIRST DAY AT OR ABOVE 1 / ALPHA; USES NO CAL PATH",
            EMPIRICAL_CAL_MAXIMA="FIRST DAY STRICTLY ABOVE THE CAL CUTOFF; A SEPARATE READING WITHOUT A VILLE BOUND"),
        risk="HOLD RISK IS THE CROSSING PROBABILITY ON DAYS 65..375; VILLE BOUNDS IT FOR ANY HORIZON",
        arl="NO ARL STATEMENT IS MADE; AN AVERAGE RUN LENGTH IS NOT A FINITE-EPOCH CROSSING RISK",
        classes="EARLY 65..125, USEFUL 126..250, LATE 251..375, MISSED; ON HOLD THEY ARE CALENDAR WINDOWS ONLY",
        contrasts=[" MINUS ".join("/".join(reading) for reading in pair) for pair in CONTRASTS],
        uncertainty=dict(
            hold="WILSON 95 PER STRATUM, POINTWISE", alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS",
            paired="NORMAL 95 OVER SHARED BASES, NO MULTIPLICITY CORRECTION",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT AND THE CAL CUTOFFS"),
        not_run=("ESTIMATED_CENTER", "K97", "WEAK_J", "HEAVY_TAILS", "OTHER_SCHEDULES", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then each aggregate table, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day fixed-start evidence, mixture of starts and Page maximum.")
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
