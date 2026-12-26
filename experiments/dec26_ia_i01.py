"""December 26 IA I01: the original R1 score with one calibration per noise background.

Score: rows, metric C_t, directions and increments are the objects of ia_day_variance_score, imported unchanged.
Change: the cutoff of an arm is the larger of its CLEAN and QUARTER_X2 CAL cutoffs within one background, for Gaussian,
iid t7 and GARCH-t7 separately. R1 took one maximum over Gaussian and GARCH strata together.
Access: the background is assumed known at deployment; the nuisance stratum is never given to a monitor.
Roles: DEV_NULL times the plan and checks causality, NORM and DEV_ALT describe the metric, CAL fits the cutoffs, HOLD
and ALT are read once. Each table is written before the next role is drawn, and nothing is selected on HOLD or ALT.
Reading: a working score with empirical cutoffs; J is a Gaussian reference in the two t7 backgrounds.
Opt-in I02 (--diagonal): a fourth arm scores the same rows under diag(C_t), with C_t and its shrinkage intensity
exactly as in R1, on fresh cohorts of its own root seed. Without the flag the I01 arms and tables are unchanged.
Opt-in I04 (--selected): GARCH-t7 alone at K97, with the identity, diagonal and shrunk-full arms on common paths.
The family and arms follow the K20 runs I01 and I02. The oracle is not scored: generator truth enters the offline
metric error alone.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
import time
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_attenuation import UNMATCHED, interval_columns
from experiments.ia_day_design import K20, K97, ROLES, STRONG_J, describe, root_seed
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, TRUTH_ACCESS, calibrate, declared_cells
from experiments.ia_day_score_risk import BLOCKS, batch_size, block_means, deliver_law
from experiments.ia_day_tail_transport import BACKGROUNDS, CONVENTIONS, GARCH_T7, MEANING, make_worlds
from experiments.ia_day_variance_score import (
    ANCHOR, ARMS, BURN, EDGES, FORMULA, MEMORY, OPERATOR, ORACLE, VARIANCE, conditional_covariance, covariance_path,
    direction, outcomes, past_covariance, score, variance_path, window_means, working_increments)
from experiments.ia_day_variance_score import labels as original_labels
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, DIMENSIONS, LR_FAMILIES, WINDOWS, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits
from experiments.pca_scale_invariant_run import KERNELS
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, TIME_LIMIT, TOLERANCE = 2026122601, 900.0, 1e-12
SIZES = MappingProxyType(dict(n_norm=64, n_dev_alt=32, n_cal=256, n_hold=512, n_alt=128))
DESCRIBED = MappingProxyType({"NORM": "n_norm", "DEV_ALT": "n_dev_alt"})
SCORED = MappingProxyType({"CAL": "n_cal", "HOLD": "n_hold", "ALT": "n_alt"})
STRATA, PREFIX, PROBE = tuple(NULL_CELLS), 150, "DEV_NULL"
BETTER = MappingProxyType({"CAPPED_LOSS": -1.0, "USEFUL_RECALL": 1.0})
GAIN = "GAIN_AT_NO_HIGHER_HOLD_RISK"
DIAGONAL, DIAGONAL_SEED = "DIAGONAL_LR_JS", 2026122602
DIAGONAL_STATE = "DIAGONAL_OF_SHRUNK_SECOND_MOMENT_OF_STRICTLY_EARLIER_ROWS"
DIAGONAL_EDGES = MappingProxyType({
    "DIAGONAL_MINUS_ANCHOR": (DIAGONAL, ANCHOR), "VARIANCE_MINUS_DIAGONAL": (VARIANCE, DIAGONAL)})
DIAGONAL_RULE = (
    "DIAG(C_T) REPLACES C_T IN F_T, THETA_T, A_T AND L(T, W); S_T, H_T AND M_T ARE THOSE OF THE FULL MATRIX")
SELECTED, SELECTED_SEED, SELECTED_LIMIT = GARCH_T7, 2026122604, 1500.0
SELECTED_SIZES = MappingProxyType(dict(SIZES, n_cal=512, n_hold=1024, n_alt=256))
SELECTED_SCOPE = MappingProxyType(dict(diagonal=True, oracle=False, backgrounds=(SELECTED,)))
SELECTED_ARMS = (ANCHOR, VARIANCE, DIAGONAL)


def compared(diagonal, oracle):
    """{edge: (arm, reference)} of one scope; without the oracle arm no edge names it."""
    edges = {**EDGES, **DIAGONAL_EDGES} if diagonal else EDGES
    return {edge: pair for edge, pair in edges.items() if oracle or ORACLE not in pair}


def labels(arm):
    """R1 identity columns of one arm; the diagonal arm reads exactly what the shrunk-full arm reads."""
    if arm != DIAGONAL:
        return original_labels(arm)
    return dict(original_labels(VARIANCE), arm=DIAGONAL, covariance_state=DIAGONAL_STATE)


def diagonal_covariance(rows):
    """((days, K, K) diag(C), (days,) intensities) of one path; C and its intensity come from past_covariance."""
    covariance, intensity = past_covariance(rows)
    return covariance * np.eye(rows.shape[1]), intensity


def deployable_score(operators, raw, role, ledger):
    """The R1 identity and shrunk-full paths with the shrinkage intensities; generator truth is not an argument."""
    Y, _ = operators.transform(OPERATOR, operators.fit.canonical(raw))
    (n, _, K), paths = Y.shape, {}
    with timed(ledger, K, role, ANCHOR, n):
        paths[ANCHOR] = KERNELS["RAW_LR_JS"](Y)
    with timed(ledger, K, role, VARIANCE, n):
        paths[VARIANCE], intensity = variance_path(Y)
    return paths, intensity


def score_arms(operators, raw, law, role, ledger, diagonal=False, oracle=True):
    """The R1 score of every historical arm, or of the deployable ones, then the opt-in diagonal arm."""
    paths, intensity = (score(operators, raw, law, role, ledger) if oracle
                        else deployable_score(operators, raw, role, ledger))
    if diagonal:
        Y, _ = operators.transform(OPERATOR, operators.fit.canonical(raw))
        with timed(ledger, Y.shape[2], role, DIAGONAL, len(Y)):
            paths[DIAGONAL] = covariance_path(Y, (diagonal_covariance(rows)[0] for rows in Y))
    return paths, intensity


def make_inputs(seed, width, backgrounds=BACKGROUNDS):
    """({background: World}, {background: Operators}, {stratum: cell}); only each clean FIT panel is ever fitted."""
    worlds, cells = make_worlds(seed, width), declared_cells(width)
    worlds = {name: worlds[name] for name in backgrounds}
    return (worlds, {name: fit_operators(world.fit) for name, world in worlds.items()},
            {stratum: cells[scenario] for stratum, scenario in NULL_CELLS.items()})


def deliveries(inputs, role, n):
    """Yield ((background, stratum), operators, raw rows, law) per batch; strata of a background share every base."""
    (worlds, operators, cells), size = inputs, batch_size(role)
    for start in range(0, n, size):
        bases = range(start, min(start + size, n))
        for (name, world), (stratum, cell) in product(worlds.items(), cells.items()):
            yield (name, stratum), operators[name], *deliver_law(world, cell, role, bases)


def path_count(role, n, backgrounds=BACKGROUNDS):
    """Paths of n bases over every background and stratum; an ALT base has two signs."""
    return n * (BATCH_PATHS // batch_size(role)) * len(backgrounds) * len(STRATA)


def cohort(inputs, role, n, reduce, ledger, diagonal=False, oracle=True):
    """{(background, stratum, arm): reduce((background, arm), path), bases last}; arms share every row."""
    parts = {}
    for (background, stratum), operators, raw, law in deliveries(inputs, role, n):
        for arm, path in score_arms(operators, raw, law, role, ledger, diagonal, oracle)[0].items():
            parts.setdefault((background, stratum, arm), []).append(reduce((background, arm), path))
    return joined(parts)


def frozen_cuts(cal):
    """Read-only {(background, arm): one record per alpha}: the larger stratum cutoff of that background alone."""
    names, arms = (dict.fromkeys(key[i] for key in cal) for i in (0, 2))
    return MappingProxyType({(background, arm): calibrate({name: cal[background, name, arm] for name in STRATA})
                             for background, arm in product(names, arms)})


def metric_states(operators, raw, law, diagonal=False, oracle=True):
    """{arm: {term: (paths, LENGTH)}} of the metric and its increments; the error and ORACLE read generator truth."""
    Y, divisors = operators.transform(OPERATOR, operators.fit.canonical(raw))
    states = {}
    for path, (rows, means) in enumerate(zip(Y, window_means(Y))):
        truth = conditional_covariance(operators, divisors, law, path)
        size, identity = np.linalg.norm(truth, axis=(1, 2)), np.broadcast_to(np.eye(rows.shape[1]), truth.shape)
        metrics = {ANCHOR: (identity, np.ones(len(truth))), VARIANCE: past_covariance(rows)}
        if oracle:
            metrics[ORACLE] = truth, np.full(len(truth), math.nan)
        if diagonal:
            metrics[DIAGONAL] = diagonal_covariance(rows)
        for arm, (covariance, shrinkage) in metrics.items():
            increments = working_increments(rows[BURN:], *direction(means, covariance))
            terms = dict(
                condition=np.linalg.cond(covariance), shrinkage=shrinkage,
                norm_error=np.linalg.norm(covariance - truth, axis=(1, 2)) / size,
                **{f"increment_w{window}": increments[:, w] for w, window in enumerate(WINDOWS)})
            for name, values in terms.items():
                states.setdefault(arm, {}).setdefault(name, []).append(np.pad(values, (BURN, 0)))
    return {arm: {name: np.stack(values) for name, values in group.items()} for arm, group in states.items()}


def metric_rows(inputs, role, n, diagonal=False, oracle=True):
    """One row per background, stratum, arm and day block; days, then signs, are averaged before the base interval."""
    parts, rows = {}, []
    for cell, operators, raw, law in deliveries(inputs, role, n):
        for arm, terms in metric_states(operators, raw, law, diagonal, oracle).items():
            group = parts.setdefault((*cell, arm), {})
            for name, values in terms.items():
                group.setdefault(name, []).append(block_means(values, role))
    for (background, stratum, arm), group in parts.items():
        means = joined(group)
        rows += [dict(
            role=role, background=background, stratum=stratum, **labels(arm), block=block, first_day=first,
            last_day=last, n_base=n, norm_error_access=TRUTH_ACCESS,
            **interval_columns({name: values[i] for name, values in means.items()}))
            for i, (block, (first, last)) in enumerate(BLOCKS.items())]
    return rows


def causality_rows(inputs, diagonal=False, oracle=True):
    """Largest change of paths and shrinkage before, and of paths after, a shift of every row past day PREFIX."""
    rows = []
    for (background, stratum), operators, raw, law in deliveries(inputs, PROBE, BATCH_PATHS):
        changed = raw.copy()
        changed[:, PREFIX:] += 4.0 * operators.fit.scale
        (own, state), (other, moved) = (
            score_arms(operators, values, law, PROBE, [], diagonal, oracle) for values in (raw, changed))
        state_gap = float(np.abs(moved - state)[:, :PREFIX + 1].max())
        for arm in own:
            gap = np.abs(other[arm] - own[arm])
            past, later = float(gap[:, :PREFIX].max()), float(gap[:, PREFIX:].max())
            rows.append(dict(
                role=PROBE, background=background, stratum=stratum, **labels(arm), first_changed_day=PREFIX + 1,
                n_base=len(raw), past_path_gap=past, past_shrinkage_gap=state_gap, later_path_change=later,
                tolerance=TOLERANCE, past_only=max(past, state_gap) <= TOLERANCE))
    return rows


def calibration_rows(cuts, cal):
    """One CAL row per background, arm and alpha: both stratum cutoffs, their maximum and its CAL exceedances."""
    return [dict(background=background, **labels(arm), **record, **{
        f"cal_events_{name.lower()}": quiet_risk(cal[background, name, arm], record["cutoff"])[0] for name in STRATA})
        for (background, arm), records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per background, arm, alpha and stratum: attained epoch risk, Wilson bounds and hit classes."""
    rows = []
    for (background, arm), records in cuts.items():
        for m, record in enumerate(records):
            group = []
            for stratum in STRATA:
                days = hold[background, stratum, arm][m]
                events, n = int((days > 0).sum()), len(days)
                lower, upper = wilson(events, n)
                group.append(dict(
                    background=background, stratum=stratum, **labels(arm), **{name: record[name] for name in CUT},
                    n_hold=n, events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                    **day_counts(endpoint(days)[0])))
            worst = max(row["risk"] for row in group)
            rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def risk_table(risk):
    """{(background, stratum, arm, alpha): HOLD row}."""
    return {(row["background"], row["stratum"], row["arm"], row["nominal_alpha"]): row for row in risk}


def outcome_rows(cuts, hits, risk):
    """One ALT row per background, stratum, arm and alpha beside its HOLD risk; intervals are over bases."""
    null, rows = risk_table(risk), []
    for (background, stratum, arm), blocks in hits.items():
        for record, days in zip(cuts[background, arm], blocks):
            held = null[background, stratum, arm, record["nominal_alpha"]]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                background=background, stratum=stratum, **labels(arm), declared_j=STRONG_J,
                j_meaning=MEANING[background], **{name: record[name] for name in CUT}, hold_risk=held["risk"],
                hold_wilson_lower=held["wilson_lower"], hold_wilson_upper=held["wilson_upper"],
                max_stratum_hold_risk=held["max_stratum_risk"], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category),
                **interval_columns({name.lower(): values for name, values in outcomes(days).items()}),
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def reading(outcome, interval, own_risk, reference_risk):
    """Descriptive label of one paired interval; a gain at a higher attained HOLD risk is kept apart."""
    if outcome not in BETTER:
        return "DESCRIPTIVE"
    low, high = sorted(BETTER[outcome] * interval[name] for name in ("lower", "upper"))
    if low > 0.0:
        return GAIN if own_risk <= reference_risk else "GAIN_AT_HIGHER_HOLD_RISK"
    return "LOSS" if high < 0.0 else "NOT_RESOLVED"


def paired_rows(cuts, hold, hits, risk, edges=EDGES):
    """Per-base arm-minus-reference differences inside one background at one nominal alpha, non-gains flagged."""
    null, rows = risk_table(risk), []
    for background, stratum, (edge, pair) in product(dict.fromkeys(name for name, _ in cuts), STRATA, edges.items()):
        for m, record in enumerate(cuts[background, pair[0]]):
            alpha = record["nominal_alpha"]
            risks = [null[background, stratum, arm, alpha]["risk"] for arm in pair]
            groups = dict(
                HOLD=[dict(EPOCH_ALARM=(hold[background, stratum, arm][m] > 0).astype(float)) for arm in pair],
                ALT=[outcomes(hits[background, stratum, arm][m]) for arm in pair])
            for role, (own, reference) in groups.items():
                for outcome, values in own.items():
                    interval = mean_interval(values - reference[outcome])
                    label = reading(outcome, interval, *risks)
                    rows.append(dict(
                        role=role, background=background, stratum=stratum, nominal_alpha=alpha,
                        attainable=record["attainable"], edge=edge, arm=pair[0], reference_arm=pair[1],
                        privileged=ORACLE in pair, outcome=outcome, n_base=len(values), **interval,
                        arm_hold_risk=risks[0], reference_hold_risk=risks[1], comparison=UNMATCHED, reading=label,
                        non_gain=label not in (GAIN, "DESCRIPTIVE"), status="EXPLORATORY"))
    return rows


def profile_row(inputs, sizes, limit, setup, diagonal=False, oracle=True):
    """Projected seconds of the whole plan from one DEV_NULL batch of scores and one of metric states."""
    start = time.perf_counter()
    cohort(inputs, PROBE, BATCH_PATHS, lambda key, path: path_maxima(path), [], diagonal, oracle)
    scored = time.perf_counter() - start
    metric_rows(inputs, PROBE, BATCH_PATHS, diagonal, oracle)
    described = time.perf_counter() - start - scored
    plan = {name: sum(-(-sizes[size] // batch_size(role)) for role, size in group.items())
            for name, group in dict(scored=SCORED, described=DESCRIBED).items()}
    projected = setup + scored * (plan["scored"] + 3) + described * (plan["described"] + 1)
    return dict(
        probe_role=PROBE, probe_bases=BATCH_PATHS, setup_seconds=setup, score_probe_seconds=scored,
        metric_probe_seconds=described, planned_score_batches=plan["scored"],
        planned_metric_batches=plan["described"], projected_seconds=projected, limit_seconds=limit,
        within_limit=projected <= limit)


def run_study(seed, width, save, sizes, limit=TIME_LIMIT, diagonal=False, oracle=True, backgrounds=BACKGROUNDS):
    """Call save(name, rows) as tables complete; return COMPLETE, OVER_TIME_LIMIT or CAUSALITY_VIOLATION."""
    start, ledger = time.perf_counter(), []
    inputs = make_inputs(seed, width, backgrounds)
    profile = profile_row(inputs, sizes, limit, time.perf_counter() - start, diagonal, oracle)
    save("PROFILE", [profile])
    if not profile["within_limit"]:
        return "OVER_TIME_LIMIT"
    causality = causality_rows(inputs, diagonal, oracle)
    save("CAUSALITY", causality)
    if not all(row["past_only"] for row in causality):
        return "CAUSALITY_VIOLATION"
    metric = []
    for role, size in DESCRIBED.items():
        with timed(ledger, width, role, "METRIC_STATES_WALL", path_count(role, sizes[size], backgrounds)):
            metric += metric_rows(inputs, role, sizes[size], diagonal, oracle)
    save("METRIC", metric)

    def scored(role, reduce):
        n = sizes[SCORED[role]]
        with timed(ledger, width, role, "ALL_ARMS_WALL", path_count(role, n, backgrounds)):
            return cohort(inputs, role, n, reduce, ledger, diagonal, oracle)

    cal = scored("CAL", lambda key, path: path_maxima(path))
    cuts = frozen_cuts(cal)
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = scored("HOLD", lambda key, path: first_hits(path, cuts[key]))
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits = scored("ALT", lambda key, path: first_hits(path, cuts[key]).reshape(len(cuts[key]), 2, -1))
    save("OUTCOMES", outcome_rows(cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hold, hits, risk, compared(diagonal, oracle)))
    save("COST", cost_rows(ledger))
    return "COMPLETE"


def design_record(seed, width, sizes, limit):
    """JSON-ready plan of one run, written before any path is drawn."""
    declared = declared_cells(width)
    cells = {stratum: declared[scenario] for stratum, scenario in NULL_CELLS.items()}
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DEC26_I01_R1_PER_BACKGROUND_CALIBRATION", status="EXPLORATORY", width=width, sizes=dict(sizes),
        initial=cells["QUARTER_X2"].name, seconds_limit=limit, batch_paths=BATCH_PATHS, numpy=np.__version__,
        size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", formula=dict(FORMULA),
        formula_source="experiments/ia_day_variance_score.py, IMPORTED UNCHANGED",
        arms={arm: labels(arm) for arm in ARMS},
        edges={edge: " MINUS ".join(pair) for edge, pair in EDGES.items()},
        strata={stratum: cell.name for stratum, cell in cells.items()},
        data=dict(base["data"], noise=dict(CONVENTIONS), j_meaning=dict(MEANING),
                  coupling="ONE FACTOR FRAME; THE T7 BACKGROUNDS SHARE INNOVATIONS; NO CONTRAST BETWEEN BACKGROUNDS"),
        fit=dict(base["fit"], draws="ONE CLEAN FIT PER BACKGROUND, INDEPENDENT OF EVERY MONITORED BASE"),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False,
                   blocks=dict(BLOCKS)),
        calibration=dict(
            base["calibration"], backgrounds=BACKGROUNDS, strata=STRATA,
            scope="ONE CUTOFF PER BACKGROUND, ARM AND ALPHA: THE LARGER OF ITS CLEAN AND QUARTER_X2 CAL CUTOFFS",
            access="BACKGROUND FAMILY ASSUMED KNOWN; NUISANCE STRATUM NEVER GIVEN TO A MONITOR",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        causality=dict(
            role=PROBE, first_changed_day=PREFIX + 1, tolerance=TOLERANCE,
            change="FOUR FIT SD ADDED TO EVERY COORDINATE",
            rule="PATHS THROUGH DAY 150 AND SHRINKAGE THROUGH DAY 151 MUST NOT MOVE; OTHERWISE STOP BEFORE NORM"),
        metric=dict(
            memory=MEMORY, condition="2-NORM CONDITION NUMBER OF C_T", shrinkage="H_T; 1 FOR IDENTITY, NAN FOR ORACLE",
            norm_error="||C_T - COV(Y_T | PAST)||_F / ||COV(Y_T | PAST)||_F, OFFLINE GENERATOR TRUTH",
            increment="L(T, W) OF EACH WINDOW BEFORE THE PAGE MAXIMUM", roles=tuple(DESCRIBED)),
        role_roots={role: str(root_seed(seed, width, role, "NOISE")) for role in ROLES},
        roles=dict(
            probe=PROBE, metric=tuple(DESCRIBED), calibration="CAL", null="HOLD", alternative="ALT",
            norm="THE R1 FORMULA HAS NO NORM SCALE TO FIT; NORM ONLY DESCRIBES THE NULL METRIC",
            choices="NONE; NOTHING IS TUNED OR SELECTED, AND ONLY CAL SETS CUTOFFS"),
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS; ARMS AND STRATA SHARE BASES", hold="WILSON 95, POINTWISE",
            alt="NORMAL 95 OVER BASES", paired="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT PER BACKGROUND AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        reading=dict(
            score="A WORKING SCORE: NO LIKELIHOOD, E-PROCESS OR ARL STATEMENT",
            gain="FAVOURABLE 95 INTERVAL AND ATTAINED HOLD RISK NOT ABOVE THE REFERENCE; NOT A MATCHED-RISK TEST",
            non_gain="LOSS, NOT_RESOLVED OR GAIN_AT_HIGHER_HOLD_RISK; EVERY SUCH ROW IS KEPT",
            oracle="PRIVILEGED REFERENCE FOR C_T ONLY"),
        timing="ARM ROWS TIME KERNELS ONLY; WALL ROWS INCLUDE SIMULATION, RMS AND MAP",
        blas_threads="ONE, REQUESTED BY ENVIRONMENT BEFORE NUMPY LOADS",
        not_run=("DIAGONAL_METRIC", "BROAD_COMPOSITE", "WEAK_J", "EQUAL_J", "TOLERANCE_RANK", "K97", "NATIVE_DATA"))


def diagonal_record(record):
    """The I01 plan with the I02 stage, arm, edges and formula line; every other rule is inherited."""
    return dict(
        record, stage="IA_DEC26_I02_DIAGONAL_COMPARATOR", formula=dict(record["formula"], diagonal=DIAGONAL_RULE),
        formula_source="experiments/ia_day_variance_score.py, IMPORTED UNCHANGED; DIAGONAL RULE ADDED BY I02",
        arms={**record["arms"], DIAGONAL: labels(DIAGONAL)},
        edges={**record["edges"], **{edge: " MINUS ".join(pair) for edge, pair in DIAGONAL_EDGES.items()}},
        reading=dict(record["reading"], t7="A WORKING SCORE ONLY IN BOTH T7 BACKGROUNDS; J IS A GAUSSIAN REFERENCE"),
        not_run=tuple(name for name in record["not_run"] if name != "DIAGONAL_METRIC"))


def selected_record(record):
    """The I02 plan narrowed to the I04 family and deployable arms; clock, score and cutoff rules are inherited."""
    return dict(
        record, stage="IA_DEC26_I04_SELECTED_GARCH_T7",
        size_profile="DEFAULT" if record["sizes"] == dict(SELECTED_SIZES) else "CUSTOM",
        selection=dict(
            background=SELECTED, source="K20 CONTRASTS OF THE COMPLETED RUNS I01 AND I02",
            order="FIXED BEFORE THE K97 HOLD AND ALT DRAWS OF THIS ROOT SEED",
            reading="AN EXTENSION OF A SELECTED CONTRAST; NOTHING IS SAID ABOUT THE OTHER BACKGROUNDS AT K97"),
        formula={name: rule for name, rule in record["formula"].items() if name != "oracle"},
        solver="DENSE NUMPY SOLVE OF EVERY C_T, AS IN R1",
        arms={arm: record["arms"][arm] for arm in SELECTED_ARMS},
        edges={edge: record["edges"][edge] for edge in compared(diagonal=True, oracle=False)},
        data=dict(
            record["data"], noise={SELECTED: CONVENTIONS[SELECTED]}, j_meaning={SELECTED: MEANING[SELECTED]},
            coupling="STRATA, SIGNS AND ARMS SHARE EVERY BASE; NO OTHER BACKGROUND IS SCORED"),
        fit=dict(record["fit"], draws="ONE CLEAN FIT OF THIS BACKGROUND, INDEPENDENT OF EVERY MONITORED BASE"),
        calibration=dict(record["calibration"], backgrounds=(SELECTED,)),
        metric=dict(record["metric"], shrinkage="H_T; 1 FOR IDENTITY"),
        roles=dict(
            record["roles"], choices="FAMILY AND ARMS FROM K20 ONLY; ONLY CAL SETS CUTOFFS; HOLD AND ALT SET NOTHING"),
        reading=dict(
            {name: rule for name, rule in record["reading"].items() if name != "oracle"},
            t7="A WORKING SCORE ONLY; J IS A GAUSSIAN REFERENCE"),
        not_run=("OTHER_BACKGROUNDS", "ORACLE_ARM", *(name for name in record["not_run"] if name != "K97")))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA I01 per-background calibration of the original R1 score.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--width", type=int, choices=DIMENSIONS, help=f"default {K20}; fixed at {K97} by --selected")
    parser.add_argument("--max-seconds", type=float, help=f"default {TIME_LIMIT}; {SELECTED_LIMIT} with --selected")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--diagonal", action="store_true", help="I02: add the diag(C_t) arm on its own root seed")
    mode.add_argument("--selected", action="store_true", help="I04: the deployable arms on GARCH-t7 at K97")
    parser.add_argument(
        "--seed", type=int,
        help=f"root seed; default {SEED}, {DIAGONAL_SEED} with --diagonal, {SELECTED_SEED} with --selected")
    for name, default in SIZES.items():
        parser.add_argument(
            f"--{name.replace('_', '-')}", type=int, help=f"default {default}; {SELECTED_SIZES[name]} with --selected")
    args = parser.parse_args(argv)
    defaults = dict(SIZES, width=K20, max_seconds=TIME_LIMIT, seed=DIAGONAL_SEED if args.diagonal else SEED)
    if args.selected:
        defaults = dict(SELECTED_SIZES, width=K97, max_seconds=SELECTED_LIMIT, seed=SELECTED_SEED)
    for name, default in defaults.items():
        if getattr(args, name) is None:
            setattr(args, name, default)
    if args.selected and args.width != K97:
        parser.error(f"--selected is declared at width {K97} only")
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or not args.max_seconds > 0.0 or min(sizes.values()) < 2:
        parser.error("need a new output directory, seed >= 0, a positive limit and at least two bases per role")
    args.output.mkdir(parents=True)
    record = design_record(args.seed, args.width, sizes, args.max_seconds)
    if args.diagonal or args.selected:
        record = diagonal_record(record)
    if args.selected:
        record = selected_record(record)
    metadata = json.dumps(record, indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    scope = SELECTED_SCOPE if args.selected else dict(diagonal=args.diagonal)
    status = run_study(args.seed, args.width, save, sizes, args.max_seconds, **scope)
    print(status, file=sys.stderr, flush=True)
    return int(status != "COMPLETE")


if __name__ == "__main__":
    raise SystemExit(main())
