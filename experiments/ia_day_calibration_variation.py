"""IA-day C0: spread of thresholds and conditional null risk over CAL draws at fixed FIT, then over FIT draws.

Cross: every FIT draw meets every CAL panel on one K20 population. A panel is the same block of raw CAL bases for each
FIT, and one HOLD panel serves every cell, so cells are dependent and their events are never pooled.
Arms: STATIC_G0 and DYNAMIC_G0, each on the CLEAN and QUARTER_X2 nulls of the same bases. No ALT path is drawn.
Order: the design record and every cutoff are written before HOLD is drawn; nothing is fitted or chosen on HOLD.
Law: the tail beyond one order statistic is Beta for iid continuous scalar scores in one stratum. That law is reported
for a separate scalar control only; the maximum over strata has another law and is described empirically.
Reading: different draws measure uncertainty; they are not replays of one computation.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
import time
from dataclasses import replace
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd
from scipy.stats import beta, kstest, norm

from experiments.ia_day_attenuation import declared_strata
from experiments.ia_day_design import (
    ALPHAS, K20, NULL_ROLES, CanonicalFit, describe, generator, make_source, read_only, realize)
from experiments.ia_day_nuisance import RETAINED, joined, score
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, calibrate
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, LR_FAMILIES, WINDOWS, cost_rows, path_maxima
from experiments.pca_info_direction_transfer import FIT_DAYS
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import RMS_FLOOR
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import gaussian_latent
from jepadrift.stats.intervals import wilson

SEED, NAMESPACE, TIME_LIMIT = 2026123110, 0x4330, 1200.0
SIZES = MappingProxyType(dict(n_fit=4, n_panel=8, n_cal=512, n_hold=4096, n_control=2000))
KEYS = ("fit_draw", "cal_panel", "arm")
CAL_AXIS, FIT_AXIS = "CAL_AT_FIXED_FIT", "FIT_AT_COMMON_CAL"
POINTWISE = "POINTWISE_PER_STRATUM_AND_CELL_NOT_SIMULTANEOUS"
SINGLE, COMPOSITE = "SINGLE_STRATUM", "COMPOSITE_OF_TWO"
BETA_LAW, NO_LAW = "BETA(N + 1 - K, K)", "NO_ORDER_STATISTIC_BETA_LAW"
STATS = ("mean", "sd", "q05", "q95", "share_above_alpha")


def fit_sources(seed, n_fit):
    """Sources on one population whose clean FIT panels are keyed by draw; draw 0 is the panel of make_source."""
    base, sources = make_source(seed, K20), []
    for draw in range(n_fit):
        panel = base.population.returns(gaussian_latent(FIT_DAYS, K20, generator(seed, K20, "FIT", "NOISE", draw)))
        center, scale = panel.mean(axis=0), panel.std(axis=0)
        fit = CanonicalFit(*map(read_only, ((panel - center) / scale, center, scale)))
        sources.append(replace(base, fit=fit))
    return sources


def null_maxima(sources, operators, cells, role, n, ledger):
    """{(FIT draw, stratum, arm): (n,) epoch maxima}, one value per base; every key shares the same raw bases."""
    if role not in NULL_ROLES:
        raise ValueError(f"{role} is not a null role; signed paths share a base and are not independent")
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        for (draw, source), (stratum, cell) in product(enumerate(sources), cells.items()):
            observed, _ = realize(source, cell, role, bases)
            for arm, path in score(operators[draw], observed, role, ledger).items():
                parts.setdefault((draw, stratum, arm), []).append(path_maxima(path))
    return joined(parts)


def profile_row(sources, operators, cells, sizes, limit):
    """Projected seconds of the CAL and HOLD plan from one DEV_NULL batch, source generation included."""
    start = time.perf_counter()
    null_maxima(sources, operators, cells, "DEV_NULL", BATCH_PATHS, [])
    seconds, planned = time.perf_counter() - start, sizes["n_panel"] * sizes["n_cal"] + sizes["n_hold"]
    projected = seconds * planned / BATCH_PATHS
    return dict(probe_bases=BATCH_PATHS, probe_seconds=seconds, planned_bases=planned, projected_seconds=projected,
                limit_seconds=limit, within_limit=projected <= limit)


def calibration_rows(cal, n_fit, n_panel):
    """One row per FIT draw, CAL panel, arm and alpha; panels are disjoint consecutive blocks of CAL bases."""
    rows = []
    for draw, panel, arm in product(range(n_fit), range(n_panel), RETAINED):
        maxima = {stratum: cal[draw, stratum, arm].reshape(n_panel, -1)[panel] for stratum in NULL_CELLS}
        rows += [dict(
            fit_draw=draw, cal_panel=panel, arm=arm, **record, calibration="EMPIRICAL_COMPOSITE_MAXIMUM",
            **{f"cal_events_{stratum.lower()}": quiet_risk(values, record["cutoff"])[0]
               for stratum, values in maxima.items()}) for record in calibrate(maxima)]
    return rows


def hold_rows(calibration, hold):
    """One row per crossed cell, alpha and stratum: attained risk at the composite and at the stratum's own cutoff.

    Wilson bounds are pointwise and conditional on the cell. The largest stratum risk is a plug-in without interval.
    """
    rows = []
    for record in calibration:
        group = []
        for stratum in NULL_CELLS:
            maxima = hold[record["fit_draw"], stratum, record["arm"]]
            events, n = quiet_risk(maxima, record["cutoff"])
            own = quiet_risk(maxima, record[f"cutoff_{stratum.lower()}"])[0]
            lower, upper = wilson(events, n)
            group.append(dict(
                **{name: record[name] for name in (*KEYS, *CUT, "binding_stratum")}, stratum=stratum, n_hold=n,
                events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper, interval_scope=POINTWISE,
                own_cutoff_events=own, own_cutoff_risk=own / n))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def long_table(calibration, risk):
    """Frame with one value per crossed cell, alpha and quantity: cutoffs, stratum risks and the largest risk."""
    names = ("cutoff", *(f"cutoff_{stratum.lower()}" for stratum in NULL_CELLS))
    values = [(row, name, row[name]) for row in calibration for name in names]
    for row in risk:
        values += [(row, f"{name}_{row['stratum'].lower()}", row[name]) for name in ("risk", "own_cutoff_risk")]
        if row["stratum"] == row["binding_stratum"]:
            values.append((row, "max_stratum_risk", row["max_stratum_risk"]))
    return pd.DataFrame([dict(
        {name: row[name] for name in (*KEYS, "nominal_alpha", "attainable")}, quantity=quantity, value=value)
        for row, quantity, value in values])


def variance_components(table):
    """Two-way summary of a (FIT draws, CAL panels) table with one value per cell.

    The mean variance within FIT equals variance_cal + variance_interaction, and the mean variance across FIT equals
    variance_fit + variance_interaction. Moment estimates are not truncated, so they can be negative.
    """
    n_fit, n_panel = table.shape
    fit, cal = (table.mean(axis=axis) - table.mean() for axis in (1, 0))
    rest = table - table.mean() - fit[:, None] - cal
    noise = np.sum(rest ** 2) / ((n_fit - 1) * (n_panel - 1))
    return dict(
        grand_mean=float(table.mean()), within_fit_sd=float(np.sqrt(table.var(axis=1, ddof=1).mean())),
        across_fit_sd=float(np.sqrt(table.var(axis=0, ddof=1).mean())),
        variance_cal=float(np.sum(cal ** 2) / (n_panel - 1) - noise / n_fit),
        variance_fit=float(np.sum(fit ** 2) / (n_fit - 1) - noise / n_panel), variance_interaction=float(noise))


def variation_rows(calibration, risk):
    """(DISPERSION, COMPONENTS) rows per arm, alpha and quantity; an unattainable rank has no defined dispersion."""
    dispersion, components = [], []
    keys = ["arm", "nominal_alpha", "attainable", "quantity"]
    for names, group in long_table(calibration, risk).groupby(keys, sort=False):
        key = dict(zip(keys, names))
        table = group.pivot(index="fit_draw", columns="cal_panel", values="value").to_numpy(dtype=float)
        if not key["attainable"]:
            table = np.full(table.shape, math.nan)
        for axis, lines in {CAL_AXIS: table, FIT_AXIS: table.T}.items():
            dispersion += [dict(
                **key, contrast=axis, fixed_level=level, n_draws=len(line), mean=float(line.mean()),
                sd=float(line.std(ddof=1)), min=float(line.min()), max=float(line.max()), status="EXPLORATORY")
                for level, line in enumerate(lines)]
        components.append(dict(
            **key, n_fit=table.shape[0], n_panel=table.shape[1], **variance_components(table), status="EXPLORATORY"))
    return dispersion, components


def control_row(rule, alpha, n, rank, tails):
    """Exact conditional tails of one scalar rule; only an attainable single-stratum rank has the Beta columns."""
    attainable, observed, exact, distance = rank <= n, [math.nan] * len(STATS), [math.nan] * len(STATS), math.nan
    if attainable:
        observed = [tails.mean(), tails.std(ddof=1), *np.quantile(tails, (0.05, 0.95)), (tails > alpha).mean()]
    if attainable and rule == SINGLE:
        law = beta(n + 1 - rank, rank)
        exact = [law.mean(), law.std(), law.ppf(0.05), law.ppf(0.95), law.sf(alpha)]
        distance = kstest(tails, law.cdf).statistic
    return dict(
        rule=rule, law=BETA_LAW if rule == SINGLE else NO_LAW, nominal_alpha=alpha, n_panels=len(tails), n_cal=n,
        rank_k=rank, attainable=attainable, **{f"tail_{name}": float(value) for name, value in zip(STATS, observed)},
        **{f"beta_{name}": float(value) for name, value in zip(STATS, exact)}, ks_distance=float(distance))


def control_rows(seed, panels, n):
    """Scalar control on iid N(0, 1) scores in two independent strata, apart from every detector stream.

    With equal margins, the tail of either stratum beyond the composite cutoff is the smaller of the two single tails.
    """
    scores = [np.random.default_rng(np.random.SeedSequence([seed, NAMESPACE], spawn_key=(panel,)))
              .standard_normal((2, n)) for panel in range(panels)]
    rows = []
    for alpha in ALPHAS:
        fitted = [[strict_cutoff(values, alpha) for values in pair] for pair in scores]
        rank, tails = fitted[0][0][1], norm.sf([[cutoff for cutoff, _ in pair] for pair in fitted])
        rows += [control_row(rule, alpha, n, rank, values)
                 for rule, values in {SINGLE: tails[:, 0], COMPOSITE: tails.min(axis=1)}.items()]
    return rows


def run_study(seed, save, sizes, limit=TIME_LIMIT):
    """Call save(name, rows) as tables complete, every cutoff before any HOLD draw; return the status of the run."""
    cells, sources, ledger = declared_strata(), fit_sources(seed, sizes["n_fit"]), []
    operators = [fit_operators(source.fit) for source in sources]
    profile = profile_row(sources, operators, cells, sizes, limit)
    save("PROFILE", [profile])
    if not profile["within_limit"]:
        return "OVER_TIME_LIMIT"
    save("BETA_CONTROL", control_rows(seed, sizes["n_control"], sizes["n_cal"]))
    cal = null_maxima(sources, operators, cells, "CAL", sizes["n_panel"] * sizes["n_cal"], ledger)
    calibration = calibration_rows(cal, sizes["n_fit"], sizes["n_panel"])
    save("CALIBRATION", calibration)
    risk = hold_rows(calibration, null_maxima(sources, operators, cells, "HOLD", sizes["n_hold"], ledger))
    save("HOLD", risk)
    dispersion, components = variation_rows(calibration, risk)
    for name, rows in dict(DISPERSION=dispersion, COMPONENTS=components, COST=cost_rows(ledger)).items():
        save(name, rows)
    return "COMPLETE"


def design_record(seed, sizes, limit):
    """JSON-ready plan of one run, written before any path is drawn."""
    cells = declared_strata()
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_C0_CALIBRATION_VARIATION", status="EXPLORATORY", initial=cells["QUARTER_X2"].name,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", seconds_limit=limit,
        batch_paths=BATCH_PATHS, numpy=np.__version__, arms=RETAINED,
        fit=dict(base["fit"], draws=sizes["n_fit"], key="FIT ROLE, CHILD = FIT DRAW; POPULATION AND FRAME FIXED"),
        cross=dict(
            cells="EVERY FIT DRAW X EVERY CAL PANEL", panel="CAL BASES PANEL * N_CAL .. (PANEL + 1) * N_CAL - 1",
            hold="ONE HOLD PANEL FOR EVERY CELL, ARM AND STRATUM", contrasts=(CAL_AXIS, FIT_AXIS)),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        normalizer=dict(window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS, FIT-PADDED"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        calibration=dict(
            base["calibration"], strata=tuple(NULL_CELLS), label="EMPIRICAL COMPOSITE MAXIMUM, NO BETA LAW CLAIMED",
            unattainable="INFINITE CUTOFF; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL AND ITS DISPERSION IS NAN"),
        uncertainty=dict(
            hold=f"WILSON 95, {POINTWISE}; NO INTERVAL FOR THE LARGEST STRATUM RISK",
            reuse="HOLD ERROR IS SHARED BY CELLS: IT ENTERS RISK LEVELS AND, IN PART, RISK DISPERSION",
            unit="INDEPENDENT KEYED BASE; STRATA, ARMS, FITS AND PANELS NEVER MULTIPLY N",
            components="MOMENT ESTIMATES FROM FEW DRAWS, NOT TRUNCATED AT ZERO, WITHOUT INTERVALS",
            scope="ONE POPULATION AND FRAME, ONE HOLD PANEL; DISPERSION OVER DRAWS, NOT REPRODUCIBILITY"),
        control=dict(
            namespace=NAMESPACE, scores="IID N(0, 1), TWO INDEPENDENT STRATA", law=BETA_LAW, composite=NO_LAW,
            scope="IID CONTINUOUS SCALAR SCORES ONLY; NOT A REFERENCE LAW FOR THE COMPOSITE DETECTOR CUTOFFS"),
        not_run=("ALT", "K97", "GARCH", "OTHER_NUISANCES", "SEVERAL_FRAMES", "SEVERAL_HOLD_PANELS", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day CAL and FIT variability of thresholds and null risk at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-seconds", type=float, default=TIME_LIMIT)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or not args.max_seconds > 0.0 or min(sizes.values()) < 1:
        parser.error("need a new output directory, seed >= 0, a positive limit and positive counts")
    if min(sizes["n_fit"], sizes["n_panel"], sizes["n_control"]) < 2:
        parser.error("a dispersion needs at least two FIT draws, two CAL panels and two control panels")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes, args.max_seconds), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_study(args.seed, save, sizes, args.max_seconds)
    print(status, file=sys.stderr, flush=True)
    return int(status == "OVER_TIME_LIMIT")


if __name__ == "__main__":
    raise SystemExit(main())
