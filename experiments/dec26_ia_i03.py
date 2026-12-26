"""December 26 IA I03: the R1 penalty separated from the predictable linear coefficient.

Score: L(t, w) = a_t'Y_t - a_t'P_t a_t / 2 on the rows, windows, memory and Page bank of ia_day_variance_score.
Factorial: a_t is a_I, the capped identity LR-JS coefficient, or a_C = C_t^-1 theta_C of the R1 direction routine;
P_t is I or the full R1 C_t. The corners (a_I, I) and (a_C, C_t) are the two deployable arms of R1.
Staged diagnostic: a_S = C_t^-1 theta_I under C_t keeps the shrink and cap of the identity metric. It is a scalar
multiple of a_C on each day and window, so a_S against a_C at fixed C_t moves the scalar rule only.
Fixed a is not fixed theta: a penalty contrast keeps a_t and so a_t'Y_t; a_S keeps theta_I = a_I and changes a_t.
Roles: DEV_NULL times the plan and checks causality and identities, CAL fits the cutoffs, HOLD and ALT are read once,
each after the previous table is written. NORM and DEV_ALT keep their own roots and stay undrawn.
Reading: a working score with empirical cutoffs, not a likelihood; J is a Gaussian reference under GARCH-t7.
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
from experiments.dec26_ia_i01 import (
    GAIN, PREFIX, PROBE, SCORED, STRATA, TIME_LIMIT, TOLERANCE, deliveries, reading, risk_table)
from experiments.ia_day_attenuation import UNMATCHED, interval_columns
from experiments.ia_day_design import K20, ROLES, STRONG_J, describe, root_seed
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, calibrate, declared_cells
from experiments.ia_day_score_risk import batch_size
from experiments.ia_day_tail_transport import CONVENTIONS, GARCH_T7, MEANING, make_worlds
from experiments.ia_day_variance_score import (
    ANCHOR, BURN, FORMULA, MEMORY, OPERATOR, VARIANCE, direction, outcomes, past_covariance, variance_path,
    window_means, working_increments)
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START, page_path
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LR_FAMILIES, WINDOWS, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits
from experiments.pca_scale_invariant_run import KERNELS
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, IDENTITY_TOLERANCE, SUITE = 2026122603, 1e-8, "FACTORIAL_BANK"
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=128))
A_I, A_C, A_STAGED, P_I, P_C = "A_I", "A_C", "A_STAGED", "I", "C_T"
IDENTITY_CORNER, FULL_CORNER, STAGED = "A_I_PENALTY_I", "A_C_PENALTY_C", "A_STAGED_PENALTY_C"
ARMS = MappingProxyType({
    IDENTITY_CORNER: (A_I, P_I), "A_I_PENALTY_C": (A_I, P_C), "A_C_PENALTY_I": (A_C, P_I), FULL_CORNER: (A_C, P_C),
    STAGED: (A_STAGED, P_C)})
HISTORICAL = MappingProxyType({IDENTITY_CORNER: ANCHOR, FULL_CORNER: VARIANCE})
COEFFICIENTS = MappingProxyType({
    A_I: "THETA_I, THE JS SHRINK AND UNIT CAP OF M_T IN THE IDENTITY METRIC",
    A_C: "C_T^-1 THETA_C, THE JS SHRINK AND UNIT CAP OF M_T IN THE METRIC C_T^-1",
    A_STAGED: "C_T^-1 THETA_I, THE IDENTITY SHRINK AND CAP KEPT WHEN PRECONDITIONING"})
EDGES = MappingProxyType({
    "PENALTY_AT_A_I": ("A_I_PENALTY_C", IDENTITY_CORNER), "PENALTY_AT_A_C": (FULL_CORNER, "A_C_PENALTY_I"),
    "COEFFICIENT_AT_I": ("A_C_PENALTY_I", IDENTITY_CORNER), "COEFFICIENT_AT_C": (FULL_CORNER, "A_I_PENALTY_C"),
    "STAGED_SCALAR_AT_C": (STAGED, FULL_CORNER)})
PENALTY_EDGES, INTERACTION = ("PENALTY_AT_A_C", "PENALTY_AT_A_I"), "INTERACTION"
HELD = MappingProxyType({
    "PENALTY_AT_A_I": "COEFFICIENT A_I AND ITS LINEAR TERM", "PENALTY_AT_A_C": "COEFFICIENT A_C AND ITS LINEAR TERM",
    "COEFFICIENT_AT_I": "PENALTY MATRIX I", "COEFFICIENT_AT_C": "PENALTY MATRIX C_T",
    "STAGED_SCALAR_AT_C": "PENALTY MATRIX C_T AND THE RAY C_T^-1 M_T; ONLY THE SHRINK AND CAP SCALAR MOVES",
    INTERACTION: "NONE; THE PENALTY CONTRAST AT A_C MINUS THE PENALTY CONTRAST AT A_I"})


def labels(arm):
    """Identity columns of one arm; every arm reads observed rows and the frozen FIT only."""
    coefficient, penalty = ARMS[arm]
    return dict(arm=arm, coefficient=coefficient, penalty=penalty, historical_arm=HISTORICAL.get(arm, "NEW_CELL"),
                access="OBSERVED_ROWS_AND_FIT", deployable=True)


def strata_cells():
    """{stratum: cell} at K20 and strong J: the clean control and the raw-fixed quarter x2 step."""
    cells = declared_cells(K20)
    return {stratum: cells[scenario] for stratum, scenario in NULL_CELLS.items()}


def make_inputs(seed):
    """The I01 inputs restricted to GARCH-t7: ({background: World}, {background: Operators}, {stratum: cell})."""
    world = make_worlds(seed, K20)[GARCH_T7]
    return {GARCH_T7: world}, {GARCH_T7: fit_operators(world.fit)}, strata_cells()


def arm_states(rows, means):
    """{arm: (a_t, P_t a_t)}, each (days, WINDOWS, K), of one path; day t reads strictly earlier rows only."""
    covariance, _ = past_covariance(rows)
    identity = np.broadcast_to(np.eye(rows.shape[1]), covariance.shape)
    theta, capped = direction(means, identity)
    _, full = direction(means, covariance)
    staged = np.linalg.solve(covariance, theta.transpose(0, 2, 1)).transpose(0, 2, 1)
    coefficients, penalties = {A_I: capped, A_C: full, A_STAGED: staged}, {P_I: identity, P_C: covariance}
    return {arm: (coefficients[a], coefficients[a] @ penalties[P]) for arm, (a, P) in ARMS.items()}


def linear_term(rows, coefficient, image):
    """(days, WINDOWS) linear part a'Y recovered from a scored increment by adding its penalty a'P a / 2 back."""
    penalty = 0.5 * np.sum(coefficient * image, axis=-1)
    return working_increments(rows[BURN:], image, coefficient) + penalty


def score_arms(operators, raw, role, ledger):
    """({arm: (paths, LENGTH) path}, one arm_states per path) of raw rows and frozen FIT quantities alone."""
    Y, _ = operators.transform(OPERATOR, operators.fit.canonical(raw))
    with timed(ledger, Y.shape[2], role, SUITE, len(Y)):
        states, paths = [arm_states(rows, means) for rows, means in zip(Y, window_means(Y))], {}
        for arm in ARMS:
            scores = np.stack([working_increments(rows[BURN:], image, a)
                               for rows, (a, image) in zip(Y, (state[arm] for state in states))])
            members = np.pad(scores.transpose(0, 2, 1), ((0, 0), (0, 0), (BURN, 0)))
            paths[arm] = page_path(members.reshape(-1, members.shape[-1])).reshape(members.shape).max(axis=1)
    return paths, states


def cohort(inputs, role, n, reduce, ledger):
    """{(stratum, arm): reduce(arm, path), bases last}; arms and strata share every base."""
    parts = {}
    for (_, stratum), operators, raw, _ in deliveries(inputs, role, n):
        for arm, path in score_arms(operators, raw, role, ledger)[0].items():
            parts.setdefault((stratum, arm), []).append(reduce(arm, path))
    return joined(parts)


def causality_rows(inputs):
    """Largest change of paths through day PREFIX and of a_t, P_t a_t through the next day when later rows move."""
    rows, following = [], PREFIX - BURN + 1
    for (_, stratum), operators, raw, _ in deliveries(inputs, PROBE, BATCH_PATHS):
        changed = raw.copy()
        changed[:, PREFIX:] += 4.0 * operators.fit.scale
        (own, before), (other, after) = (score_arms(operators, values, PROBE, []) for values in (raw, changed))
        for arm in ARMS:
            gap = np.abs(other[arm] - own[arm])
            past, later = float(gap[:, :PREFIX].max()), float(gap[:, PREFIX:].max())
            state = max(float(np.abs(new - old)[:following].max()) for one, two in zip(before, after)
                        for old, new in zip(one[arm], two[arm]))
            rows.append(dict(
                role=PROBE, background=GARCH_T7, stratum=stratum, **labels(arm), first_changed_day=PREFIX + 1,
                n_base=len(raw), past_path_gap=past, past_state_gap=state, later_path_change=later,
                tolerance=TOLERANCE, past_only=max(past, state) <= TOLERANCE))
    return rows


def identity_rows(inputs):
    """Largest gaps of the two corners from the historical paths and between the linear terms of each fixed a_t."""
    rows = []
    for (_, stratum), operators, raw, _ in deliveries(inputs, PROBE, BATCH_PATHS):
        Y, _ = operators.transform(OPERATOR, operators.fit.canonical(raw))
        paths, states = score_arms(operators, raw, PROBE, [])
        history = {IDENTITY_CORNER: KERNELS["RAW_LR_JS"](Y), FULL_CORNER: variance_path(Y)[0]}
        gaps = {f"{arm}_IS_{HISTORICAL[arm]}": np.abs(paths[arm] - path).max() for arm, path in history.items()}
        for edge in PENALTY_EDGES:
            gaps[f"SAME_LINEAR_TERM_{edge}"] = max(
                np.abs(np.subtract(*(linear_term(day_rows, *state[arm]) for arm in EDGES[edge]))).max()
                for day_rows, state in zip(Y, states))
        rows += [dict(
            role=PROBE, background=GARCH_T7, stratum=stratum, identity=name, n_base=len(raw), max_abs_gap=float(gap),
            tolerance=IDENTITY_TOLERANCE, holds=bool(gap <= IDENTITY_TOLERANCE)) for name, gap in gaps.items()]
    return rows


def calibration_rows(cuts, cal):
    """One CAL row per arm and alpha: both stratum cutoffs, their maximum and its CAL exceedances."""
    return [dict(background=GARCH_T7, **labels(arm), **record, **{
        f"cal_events_{name.lower()}": quiet_risk(cal[name, arm], record["cutoff"])[0] for name in STRATA})
        for arm, records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per arm, alpha and stratum: attained epoch risk, pointwise Wilson bounds and hit classes."""
    rows = []
    for arm, (m, record) in ((arm, item) for arm, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in STRATA:
            days = hold[stratum, arm][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                background=GARCH_T7, stratum=stratum, **labels(arm), **{name: record[name] for name in CUT}, n_hold=n,
                events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def outcome_rows(cuts, hits, risk):
    """One ALT row per stratum, arm and alpha beside its HOLD risk; intervals are over sign-averaged bases."""
    null, rows = risk_table(risk), []
    for (stratum, arm), blocks in hits.items():
        for record, days in zip(cuts[arm], blocks):
            held = null[GARCH_T7, stratum, arm, record["nominal_alpha"]]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                background=GARCH_T7, stratum=stratum, **labels(arm), declared_j=STRONG_J, j_meaning=MEANING[GARCH_T7],
                **{name: record[name] for name in CUT}, hold_risk=held["risk"],
                hold_wilson_lower=held["wilson_lower"], hold_wilson_upper=held["wilson_upper"],
                max_stratum_hold_risk=held["max_stratum_risk"], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category),
                **interval_columns({name.lower(): values for name, values in outcomes(days).items()}),
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hold, hits, risk):
    """Per-base contrasts at one nominal alpha with every non-gain flagged; the interaction names its two edges."""
    null, rows = risk_table(risk), []
    for stratum, (m, record) in product(STRATA, enumerate(cuts[IDENTITY_CORNER])):
        alpha = record["nominal_alpha"]
        risks = {arm: null[GARCH_T7, stratum, arm, alpha]["risk"] for arm in ARMS}
        groups = dict(
            HOLD={arm: dict(EPOCH_ALARM=(hold[stratum, arm][m] > 0).astype(float)) for arm in ARMS},
            ALT={arm: outcomes(hits[stratum, arm][m]) for arm in ARMS})
        for role, values in groups.items():
            for outcome in values[IDENTITY_CORNER]:
                gaps = {edge: values[own][outcome] - values[other][outcome] for edge, (own, other) in EDGES.items()}
                gaps[INTERACTION] = gaps[PENALTY_EDGES[0]] - gaps[PENALTY_EDGES[1]]
                for edge, gap in gaps.items():
                    own, other = EDGES.get(edge, PENALTY_EDGES)
                    interval, pair = mean_interval(gap), [risks.get(name, math.nan) for name in (own, other)]
                    label = "DESCRIPTIVE" if edge == INTERACTION else reading(outcome, interval, *pair)
                    rows.append(dict(
                        role=role, background=GARCH_T7, stratum=stratum, nominal_alpha=alpha,
                        attainable=record["attainable"], edge=edge, arm=own, reference_arm=other,
                        held_fixed=HELD[edge], outcome=outcome, n_base=len(gap), **interval, arm_hold_risk=pair[0],
                        reference_hold_risk=pair[1], comparison=UNMATCHED, reading=label,
                        non_gain=label not in (GAIN, "DESCRIPTIVE"), status="EXPLORATORY"))
    return rows


def profile_row(inputs, sizes, limit, setup):
    """Projected seconds of the whole plan from one DEV_NULL batch of both strata plus the elapsed setup."""
    start = time.perf_counter()
    cohort(inputs, PROBE, BATCH_PATHS, lambda arm, path: path_maxima(path), [])
    seconds = time.perf_counter() - start
    planned = sum(-(-sizes[size] // batch_size(role)) for role, size in SCORED.items())
    projected = setup + seconds * (planned + 5)
    return dict(
        probe_role=PROBE, probe_bases=BATCH_PATHS, setup_seconds=setup, probe_seconds=seconds, planned_batches=planned,
        check_batches=4, projected_seconds=projected, limit_seconds=limit, within_limit=projected <= limit)


def run_study(seed, save, sizes, limit=TIME_LIMIT):
    """Call save(name, rows) as tables complete; return COMPLETE, OVER_TIME_LIMIT or the violated check."""
    start, ledger = time.perf_counter(), []
    inputs = make_inputs(seed)
    profile = profile_row(inputs, sizes, limit, time.perf_counter() - start)
    save("PROFILE", [profile])
    if not profile["within_limit"]:
        return "OVER_TIME_LIMIT"
    causality = causality_rows(inputs)
    save("CAUSALITY", causality)
    if not all(row["past_only"] for row in causality):
        return "CAUSALITY_VIOLATION"
    identities = identity_rows(inputs)
    save("IDENTITIES", identities)
    if not all(row["holds"] for row in identities):
        return "IDENTITY_VIOLATION"

    def scored(role, reduce):
        n = sizes[SCORED[role]]
        with timed(ledger, K20, role, "ALL_ARMS_WALL", n * (BATCH_PATHS // batch_size(role)) * len(STRATA)):
            return cohort(inputs, role, n, reduce, ledger)

    cal = scored("CAL", lambda arm, path: path_maxima(path))
    cuts = MappingProxyType({arm: calibrate({name: cal[name, arm] for name in STRATA}) for arm in ARMS})
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = scored("HOLD", lambda arm, path: first_hits(path, cuts[arm]))
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits = scored("ALT", lambda arm, path: first_hits(path, cuts[arm]).reshape(len(cuts[arm]), 2, -1))
    save("OUTCOMES", outcome_rows(cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hold, hits, risk))
    save("COST", cost_rows(ledger))
    return "COMPLETE"


def design_record(seed, sizes, limit):
    """JSON-ready plan of one run, written before any path is drawn."""
    cells = strata_cells()
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DEC26_I03_PENALTY_COEFFICIENT_FACTORIAL", status="EXPLORATORY", width=K20, sizes=dict(sizes),
        initial=cells["QUARTER_X2"].name, seconds_limit=limit, batch_paths=BATCH_PATHS, numpy=np.__version__,
        size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM",
        formula=dict(
            r1=dict(FORMULA), source="experiments/ia_day_variance_score.py, IMPORTED UNCHANGED",
            increment="L(T, W) = A_T' Y_T - A_T' P_T A_T / 2", coefficients=dict(COEFFICIENTS),
            penalties={P_I: "IDENTITY", P_C: "THE FULL R1 C_T WITH ITS OWN MEMORY AND SHRINKAGE"},
            fixed="A PENALTY CONTRAST FIXES A_T, NOT THETA_T; THE STAGED ARM FIXES THETA_I, NOT A_T"),
        arms={arm: labels(arm) for arm in ARMS},
        edges={edge: " MINUS ".join(pair) for edge, pair in {**EDGES, INTERACTION: PENALTY_EDGES}.items()},
        held_fixed=dict(HELD), strata={stratum: cell.name for stratum, cell in cells.items()},
        data=dict(base["data"], noise={GARCH_T7: CONVENTIONS[GARCH_T7]}, j_meaning=MEANING[GARCH_T7]),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, memory=MEMORY, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        calibration=dict(
            base["calibration"], strata=STRATA,
            scope="ONE CUTOFF PER ARM AND ALPHA: THE LARGER OF ITS CLEAN AND QUARTER_X2 CAL CUTOFFS",
            access="THE STRATUM IS NEVER GIVEN TO A MONITOR; GARCH-T7 IS ASSUMED KNOWN",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        checks=dict(
            role=PROBE, first_changed_day=PREFIX + 1, tolerance=TOLERANCE, identity_tolerance=IDENTITY_TOLERANCE,
            rule="PATHS THROUGH DAY 150 AND STATES THROUGH DAY 151 MUST NOT MOVE; CORNERS AND LINEAR TERMS AGREE"),
        role_roots={role: str(root_seed(seed, K20, role, "NOISE")) for role in ROLES},
        roles=dict(
            probe=PROBE, calibration="CAL", null="HOLD", alternative="ALT", undrawn=("NORM", "DEV_ALT"),
            choices="NONE; NOTHING IS TUNED OR SELECTED, AND ONLY CAL SETS CUTOFFS"),
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS; ARMS AND STRATA SHARE BASES", hold="WILSON 95, POINTWISE",
            alt="NORMAL 95 OVER BASES", paired="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        reading=dict(
            score="A WORKING SCORE: NO LIKELIHOOD, E-PROCESS OR ARL STATEMENT",
            gain="FAVOURABLE 95 INTERVAL AND ATTAINED HOLD RISK NOT ABOVE THE REFERENCE; NOT A MATCHED-RISK TEST",
            non_gain="LOSS, NOT_RESOLVED OR GAIN_AT_HIGHER_HOLD_RISK; EVERY SUCH ROW IS KEPT"),
        timing="THE BANK ROW TIMES ALL FIVE ARMS TOGETHER; WALL ROWS INCLUDE SIMULATION, RMS AND MAP",
        blas_threads="ONE, REQUESTED BY ENVIRONMENT BEFORE NUMPY LOADS",
        not_run=("ORACLE", "WEAK_J", "EQUAL_J", "OTHER_BACKGROUNDS", "K97", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA I03 factorial of R1 penalty and predictable coefficient.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-seconds", type=float, default=TIME_LIMIT)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or not args.max_seconds > 0.0 or min(sizes.values()) < 2:
        parser.error("need a new output directory, seed >= 0, a positive limit and at least two bases per role")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes, args.max_seconds), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_study(args.seed, save, sizes, args.max_seconds)
    print(status, file=sys.stderr, flush=True)
    return int(status != "COMPLETE")


if __name__ == "__main__":
    raise SystemExit(main())
