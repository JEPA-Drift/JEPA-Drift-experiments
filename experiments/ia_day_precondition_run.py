"""IA-day P2 pilot: physical RMS x geometry arms with per-arm CAL cutoffs, HOLD risk and paired ALT losses.

Clock: days are one-based; days 1..64 feed divisors and directions only, alarms start on day 65 without onset reset.
Order: the design record and then the CAL cutoffs are written before any HOLD or ALT path is drawn.
Nulls: strata share bases; the raw-fixed and equal-J cells have the same null rows, which are scored once.
Access: arms read canonical rows and the frozen FIT; TARGET and PAST_RMS use generator truth and stay offline.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import (
    ALPHAS, EQUAL_J, INITIAL, K97, MATRIX, RAW_FIXED, SEED, STRONG_J, apply_method, clean, describe, make_source,
    realize)
from experiments.ia_day_precondition import ARMS, DYNAMIC, STATIC, fit_operators, fit_table, target_rows
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    ANCHORS, BATCH_PATHS, LR_FAMILIES, WINDOWS, base_outcomes, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits, retained_kl
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import RMS_FLOOR, SIZES
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

CONTROL = "CLEAN_CONTROL"
SCENARIOS = MappingProxyType({CONTROL: "CLEAN", RAW_FIXED: "QUARTER_X2", EQUAL_J: "QUARTER_X2"})
NULL_CELLS = MappingProxyType({"CLEAN": CONTROL, "QUARTER_X2": RAW_FIXED})
EDGES = MappingProxyType({
    "NORMALIZER_AT_G0": ("DYNAMIC_G0", "STATIC_G0"), "NORMALIZER_AT_G1": ("DYNAMIC_G1", "STATIC_G1"),
    "GEOMETRY_AT_STATIC": ("STATIC_G1", "STATIC_G0"), "GEOMETRY_AT_DYNAMIC": ("DYNAMIC_G1", "DYNAMIC_G0")})
CUT, DIAGNOSTIC_BASES = ("nominal_alpha", "cutoff", "attainable"), 16
TRUTH_ACCESS = "GENERATOR_TRUTH_OFFLINE"


def declared_cells(width=K97):
    """{scenario: cell} at strong J and the random-quarter x2 step: clean control, raw-fixed and equal-J targets."""
    raw, equal = (cell for target in (RAW_FIXED, EQUAL_J) for cell in MATRIX
                  if (cell.width, cell.j, cell.target, cell.nuisance) == (width, STRONG_J, target, INITIAL.nuisance))
    return MappingProxyType({CONTROL: clean(raw), RAW_FIXED: raw, EQUAL_J: equal})


def labels(arm):
    """Identity columns of one arm; the projected RMS controls lie outside the factorial."""
    geometry, normalizer = ARMS[arm]
    role = "FACTORIAL" if normalizer in (STATIC, DYNAMIC) else "POST_PROJECTION_CONTROL"
    return dict(arm=arm, geometry=geometry, normalizer=normalizer, role=role)


def score(operators, observed, role, ledger):
    """{arm: (paths, LENGTH) path} of every declared arm on the same observed rows."""
    paths = {}
    for arm in ARMS:
        with timed(ledger, observed.rows.shape[2], role, arm, len(observed.rows)):
            paths[arm] = apply_method(partial(operators.path, arm), observed)
    return paths


def null_cohort(source, operators, cells, role, n, reduce, ledger):
    """{(stratum, arm): reduce(arm, path), bases last} over bounded batches; both strata share every base."""
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        for stratum, scenario in NULL_CELLS.items():
            observed, _ = realize(source, cells[scenario], role, bases)
            for arm, path in score(operators, observed, role, ledger).items():
                parts.setdefault((stratum, arm), []).append(reduce(arm, path))
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def alt_cohort(source, operators, cells, n, cuts, ledger):
    """{(scenario, arm): hit days (alphas, 2 signs, n)}; every scenario shares noise, supports and base order."""
    hits = {}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        for scenario, cell in cells.items():
            observed, _ = realize(source, cell, "ALT", bases)
            for arm, path in score(operators, observed, "ALT", ledger).items():
                days = first_hits(path, cuts[arm]).reshape(-1, 2, len(bases))
                hits.setdefault((scenario, arm), []).append(days)
    return {key: np.concatenate(values, axis=-1) for key, values in hits.items()}


def calibrate(maxima):
    """Read-only cut records of one arm, one per alpha: the largest strict cutoff over {stratum: CAL maxima}."""
    records = []
    for alpha in ALPHAS:
        fitted = {stratum: strict_cutoff(values, alpha) for stratum, values in maxima.items()}
        binding = max(fitted, key=lambda stratum: fitted[stratum][0])
        (cutoff, rank), n = fitted[binding], len(maxima[binding])
        records.append(MappingProxyType(dict(
            nominal_alpha=alpha, cutoff=cutoff, binding_stratum=binding, n_cal=n, rank_k=rank, attainable=rank <= n,
            **{f"cutoff_{stratum.lower()}": value for stratum, (value, _) in fitted.items()})))
    return tuple(records)


def calibration_rows(cuts, cal):
    """One CAL row per arm and alpha with its stratum cutoffs and the CAL exceedances of the binding cutoff."""
    rows = []
    for arm, record in ((arm, record) for arm, records in cuts.items() for record in records):
        events = {f"cal_events_{stratum.lower()}": quiet_risk(cal[stratum, arm], record["cutoff"])[0]
                  for stratum in NULL_CELLS}
        rows.append(dict(**labels(arm), **record, **events))
    return rows


def hold_rows(cuts, hold):
    """One HOLD row per arm, alpha and stratum: attained epoch risk, Wilson bounds and first-hit class counts."""
    rows = []
    for arm, (m, record) in ((arm, item) for arm, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in NULL_CELLS:
            days = hold[stratum, arm][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                **labels(arm), stratum=stratum, **{name: record[name] for name in CUT}, n_hold=n, events=events,
                risk=events / n, wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def outcome_rows(cells, cuts, hits, risk):
    """One ALT row per scenario, arm and alpha; intervals are over bases after averaging both signs."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row for row in risk}, []
    for (scenario, arm), cell in hits.items():
        for record, days in zip(cuts[arm], cell):
            matched = null[arm, record["nominal_alpha"], SCENARIOS[scenario]]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(arm), scenario=scenario, declared_j=cells[scenario].j, null_stratum=SCENARIOS[scenario],
                **{name: record[name] for name in CUT}, hold_risk=matched["risk"],
                max_stratum_hold_risk=matched["max_stratum_risk"], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(days).items()
                   for name, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hits, risk):
    """Per-base arm-minus-reference differences of the four factorial edges, signs averaged first."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row["risk"] for row in risk}, []
    for (scenario, stratum), (edge, pair) in product(SCENARIOS.items(), EDGES.items()):
        for m, record in enumerate(cuts[pair[0]]):
            alpha = record["nominal_alpha"]
            values, reference = (base_outcomes(hits[scenario, arm][m]) for arm in pair)
            rows += [dict(
                scenario=scenario, null_stratum=stratum, edge=edge, arm=pair[0], reference=pair[1],
                nominal_alpha=alpha, attainable=record["attainable"], outcome=outcome, n_base=len(values[outcome]),
                **mean_interval(values[outcome] - reference[outcome]), arm_hold_risk=null[pair[0], alpha, stratum],
                reference_hold_risk=null[pair[1], alpha, stratum], comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK",
                status="EXPLORATORY") for outcome in values]
    return rows


def map_rows(source, operators):
    """One FIT row per arm: covariance conditions and the unsubtracted output mean; only the last column reads truth."""
    error = retained_kl(np.eye(source.width), source.population.sigma, source.fit.center[:, None])[0]
    rows = []
    for row in fit_table(operators):
        mean = np.array(row.pop("transformed_fit_mean"))
        rows.append(dict(
            **row, transformed_fit_mean_norm=float(np.linalg.norm(mean)),
            transformed_fit_mean_max_abs=float(np.abs(mean).max()), working_center_j=float(0.5 * mean @ mean),
            generator_center_error_j=float(error)))
    return rows


def spread(name, values):
    """Mean, minimum and maximum columns of one diagnostic."""
    return {f"{name}_{stat}": float(getattr(values, stat)()) for stat in ("mean", "min", "max")}


def diagnostic_rows(source, operators, cells, n):
    """(TARGET, PAST_RMS) offline rows per scenario, arm and anchor day on the first n ALT bases, both signs pooled."""
    target, past = [], []
    for scenario, cell in cells.items():
        observed, truth = realize(source, cell, "ALT", range(n))
        support = np.tile(truth.nuisance_support, (2, 1))
        for arm in ARMS:
            divisors = operators.transform(arm, observed.rows)[1]
            for day in ANCHORS:
                key = dict(**labels(arm), scenario=scenario, day=day, n_base=n, n_paths=2 * n, access=TRUTH_ACCESS)
                table = pd.DataFrame(target_rows(operators, arm, observed, truth, source.population.sigma, day))
                target.append(dict(
                    **key, generator_j_mean=float(truth.daily_j[:, day - 1].mean()),
                    **{column: value for name, values in table.drop(columns=["arm", "day"]).items()
                       for column, value in spread(name, values).items()}))
                state = divisors[:, day - 1]
                regions = {"scaled": support, "unscaled": ~support} if ARMS[arm][1] == DYNAMIC else {}
                past.append(dict(
                    **key, **spread("divisor", state),
                    **{f"divisor_mean_{region}": float(state[mask].mean())
                       for region, mask in regions.items() if mask.any()}))
    return target, past


def run_pilot(source, cells, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) as each table completes; CALIBRATION is saved before any HOLD or ALT path is drawn."""
    operators, ledger = fit_operators(source.fit), []
    save("MAPS", map_rows(source, operators))
    cal = null_cohort(source, operators, cells, "CAL", n_cal, lambda arm, path: path_maxima(path), ledger)
    cuts = MappingProxyType({arm: calibrate({name: cal[name, arm] for name in NULL_CELLS}) for arm in ARMS})
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = null_cohort(source, operators, cells, "HOLD", n_hold,
                       lambda arm, path: first_hits(path, cuts[arm]), ledger)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits = alt_cohort(source, operators, cells, n_alt, cuts, ledger)
    save("OUTCOMES", outcome_rows(cells, cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hits, risk))
    target, past = diagnostic_rows(source, operators, cells, min(n_alt, DIAGNOSTIC_BASES))
    for name, rows in dict(TARGET=target, PAST_RMS=past, COST=cost_rows(ledger)).items():
        save(name, rows)


def design_record(seed, cells, sizes):
    """JSON-ready plan of one run, written before CAL: the P0 record plus arms, edges, clock and reading limits."""
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_P2_RMS_GEOMETRY_PILOT", status="EXPLORATORY_PILOT", sizes=dict(sizes),
        size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS, numpy=np.__version__,
        scenarios=dict(SCENARIOS), arms={arm: labels(arm) for arm in ARMS},
        edges={edge: " MINUS ".join(pair) for edge, pair in EDGES.items()},
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        normalizer=dict(
            window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS, FIT-PADDED",
            center="FROZEN FIT MEAN, NEVER UPDATED; THE TRANSFORMED FIT MEAN IS REPORTED, NOT SUBTRACTED"),
        clock=dict(
            base["clock"], alarm_start=SCORE_START, ignored_prefix="DAYS 1..64 ARE HISTORY AND NEVER ALARM",
            hit="FIRST_STRICT_GT", useful_loss="DAY - 125", onset_reset=False),
        calibration=dict(
            base["calibration"], strata=dict(NULL_CELLS), pairing="STRATA SHARE BASES, SO THEIR RISKS ARE DEPENDENT",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        uncertainty=dict(
            hold="WILSON 95 PER STRATUM", alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS",
            paired="ARM MINUS REFERENCE PER BASE AT A COMMON NOMINAL ALPHA; CONDITIONAL ON ONE FIT AND THE CUTOFFS"),
        diagnostics=dict(
            bases=min(sizes["n_alt"], DIAGNOSTIC_BASES), days=ANCHORS, subset="FIRST ALT BASES, BOTH SIGNS",
            exact_j="GAUSSIAN KL UNDER THE TRUE D SIGMA D, COMMON TO ALL ARMS",
            working_j="HALF THE SQUARED TRANSFORMED SHIFT, NOT A KL",
            past_rms="DIVISORS FROM ROWS BEFORE THE DAY; THE SCALED SPLIT READS THE TRUE SUPPORT"),
        blas_threads="ONE, REQUESTED BY ENVIRONMENT BEFORE NUMPY LOADS",
        not_run=("K20", "WEAK_J", "OTHER_NUISANCES", "CENTER_CORRECTION_CONTRAST"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day physical RMS x geometry pilot at K97.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    cells = declared_cells()
    metadata = json.dumps(design_record(args.seed, cells, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_pilot(make_source(args.seed, K97), cells, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
