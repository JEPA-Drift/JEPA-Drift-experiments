"""IA-day R1: one prespecified previsible variance-aware LR-JS score against its normalization-only anchor.

Rows: Y_t = G0 ((x_t - m0) / (d0 R_t)) of DYNAMIC_G0, with the causal RMS R_t and every FIT quantity frozen.
Score: the anchor bank with I replaced by C_t, the second moment of the MEMORY strictly earlier rows Y shrunk toward
I; the intensity comes from those same rows, and C_t = I gives the anchor back.
Center: rows and C_t are taken about the frozen FIT center and no running mean is removed, so a lasting shift is
never erased; it does enter C_t, as it enters R_t, and attenuates its own score.
Oracle: the same bank under the true covariance of Y_t given the past; privileged and never deployable.
Reading: a working score with empirical cutoffs; the alternative is a location shift, not a covariance change.
Order: the design, the CAL cutoffs and the HOLD risk are each written before the next role is drawn.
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
from experiments.ia_day_design import K20, describe
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import CUT, TRUTH_ACCESS, calibrate
from experiments.ia_day_score_risk import BLOCKS, LAWS, batch_size, block_means, declared_laws, deliver_law
from experiments.ia_day_tail_transport import CONVENTIONS, GARCH_T7, GAUSSIAN, MEANING, make_worlds
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START, page_path, predictable_direction
from experiments.pca_info_direction_run import (
    BATCH_PATHS, DIMENSIONS, LR_FAMILIES, WINDOWS, base_outcomes, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import KERNELS, RMS_FLOOR
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, TIME_LIMIT = 2026122532, 900.0
SIZES = MappingProxyType(dict(n_cal=1024, n_hold=1024, n_alt=512))
ROLE_SIZES = MappingProxyType({"CAL": "n_cal", "HOLD": "n_hold", "ALT": "n_alt"})
OPERATOR, GEOMETRY, BURN = "DYNAMIC_G0", "G0", SCORE_START - 1
MEMORY, CAP = BURN, LR_FAMILIES["LR_JS"]["cap"]
ANCHOR, VARIANCE, ORACLE = "RMS_LR_JS", "VARIANCE_LR_JS", "ORACLE_COVARIANCE_LR_JS"
ARMS = MappingProxyType({
    ANCHOR: ("IDENTITY", "OBSERVED_ROWS_AND_FIT"),
    VARIANCE: ("SHRUNK_SECOND_MOMENT_OF_STRICTLY_EARLIER_ROWS", "OBSERVED_ROWS_AND_FIT"),
    ORACLE: ("TRUE_COVARIANCE_GIVEN_THE_PAST", "READS_GENERATOR_COVARIANCE_SCALES_AND_VOLATILITY")})
EDGES = MappingProxyType({
    "VARIANCE_MINUS_ANCHOR": (VARIANCE, ANCHOR), "VARIANCE_MINUS_ORACLE": (VARIANCE, ORACLE),
    "ORACLE_MINUS_ANCHOR": (ORACLE, ANCHOR)})
STRATA = MappingProxyType({
    "CLEAN": (GAUSSIAN, "CLEAN"), "QUARTER_X2": (GAUSSIAN, "QUARTER_X2"), "GARCH_T7_CLEAN": (GARCH_T7, "CLEAN")})
SHARES = MappingProxyType({"EARLY_SHARE": "PRE_ONSET", "LATE_SHARE": "LATE", "MISSED_SHARE": "NONE"})
FORMULA = MappingProxyType(dict(
    rows="Y_T = G0 ((X_T - M0) / (D0 R_T)), R_T THE COORDINATE RMS OF THE 32 STRICTLY EARLIER ROWS, FIT-PADDED",
    second_moment="S_T = MEAN OF Y_S Y_S' OVER S = T - 64 .. T - 1, ABOUT THE FIXED FIT CENTER, NO MEAN REMOVED",
    intensity="H_T = MIN(B_T, D_T) / D_T, AT LEAST 1 / 64, AND 1 IF D_T = 0",
    intensity_terms="B_T = (MEAN |Y_S|^4 - ||S_T||_F^2) / 64 AND D_T = ||S_T - I||_F^2, OVER THE SAME 64 ROWS",
    covariance="C_T = H_T I + (1 - H_T) S_T",
    mean="M_T = MEAN OF THE N = MIN(W, T - 1) STRICTLY EARLIER ROWS Y, FOR EACH W IN 16, 32, 64, 128",
    shrinkage="F_T = 1 - (K - 2) / MAX(N M_T' C_T^-1 M_T, K - 2)",
    direction="THETA_T = F_T M_T / MAX(1, F_T SQRT(M_T' C_T^-1 M_T)), A_T = C_T^-1 THETA_T",
    increment="L(T, W) = A_T' Y_T - THETA_T' C_T^-1 THETA_T / 2",
    path="P(T, W) = MAX(0, P(T - 1, W) + L(T, W)) FROM DAY 65; SCORE = MAXIMUM OVER W",
    anchor="C_T = I",
    oracle="C_T = COV(Y_T | PAST) FROM THE GENERATOR, WITH THE SAME M_T, F_T RULE AND BANK"))


def make_inputs(seed, width):
    """({background: World}, {background: Operators}); only the clean FIT panel of each world is ever fitted."""
    worlds = {name: world for name, world in make_worlds(seed, width).items() if name in LAWS}
    return worlds, {name: fit_operators(world.fit) for name, world in worlds.items()}


def window_means(Y):
    """(B, days, WINDOWS, K) means of the strictly earlier rows on days SCORE_START and later."""
    return np.stack([predictable_direction(Y, window, "MEAN")[:, BURN:] for window in WINDOWS], axis=2)


def past_covariance(rows):
    """((days, K, K) covariances C, (days,) intensities) of one path (H, K) on days SCORE_START and later.

    Day t reads the MEMORY rows before t only; the second moment is about zero, the frozen FIT center of the rows.
    """
    windows = np.lib.stride_tricks.sliding_window_view
    past, identity = windows(rows[:-1], MEMORY, axis=0), np.eye(rows.shape[1])
    second = past @ past.transpose(0, 2, 1) / MEMORY
    energy = np.sum(rows[:-1] * rows[:-1], axis=1)
    fourth = windows(energy * energy, MEMORY).mean(axis=-1)
    noise = (fourth - np.sum(second * second, axis=(1, 2))) / MEMORY
    distance = np.sum((second - identity) ** 2, axis=(1, 2))
    share = np.divide(np.minimum(noise, distance), distance, out=np.ones_like(distance), where=distance > 0.0)
    intensity = np.maximum(share, 1.0 / MEMORY)
    weight = intensity[:, None, None]
    return weight * identity + (1.0 - weight) * second, intensity


def direction(means, covariance):
    """(theta, C^-1 theta), each (days, WINDOWS, K): the capped LR-JS direction of past means in the metric C^-1."""
    K = means.shape[-1]
    counts = np.minimum(BURN + np.arange(len(means))[:, None], WINDOWS)[:, :, None]
    tilt = np.ascontiguousarray(np.linalg.solve(covariance, means.transpose(0, 2, 1)).transpose(0, 2, 1))
    energy = counts * np.sum(means * tilt, axis=-1, keepdims=True)
    gain = 1.0 - (K - 2.0) / np.maximum(energy, K - 2.0)
    theta, tilt = means * gain, tilt * gain
    radius = np.sqrt(np.sum(theta * tilt, axis=-1, keepdims=True))
    factor = CAP / np.maximum(radius, CAP)
    return theta * factor, tilt * factor


def working_increments(rows, theta, tilt):
    """(days, WINDOWS) working increments theta' C^-1 (y - theta / 2) of rows (days, K), zero if theta = 0."""
    return np.sum(tilt * (rows[:, None] - 0.5 * theta), axis=-1)


def covariance_path(Y, covariances):
    """(B, H) joint Page maximum over WINDOWS; covariances yields one (days, K, K) array per path."""
    scores = np.stack([working_increments(rows[BURN:], *direction(means, covariance))
                       for rows, means, covariance in zip(Y, window_means(Y), covariances)])
    members = np.pad(scores.transpose(0, 2, 1), ((0, 0), (0, 0), (BURN, 0)))
    return page_path(members.reshape(-1, members.shape[-1])).reshape(members.shape).max(axis=1)


def variance_path(Y):
    """((B, H) path, (B, H) shrinkage intensities) of the deployable variance-aware arm; intensity 1 before day 65."""
    intensities = []

    def states():
        for rows in Y:
            covariance, intensity = past_covariance(rows)
            intensities.append(intensity)
            yield covariance

    path = covariance_path(Y, states())
    return path, np.pad(np.stack(intensities), ((0, 0), (BURN, 0)), constant_values=1.0)


def conditional_covariance(operators, divisors, law, path):
    """PRIVILEGED (days, K, K) covariance of Y_t given the past of one path, from the generator state."""
    load = operators.fitted[GEOMETRY].whitener / (divisors[path, BURN:, None] * operators.fit.scale)
    spread = np.sqrt(law.population.values) * law.volatility[path, BURN:, None]
    root = (load * law.scale[path, BURN:, None]) @ law.population.vectors * spread
    return root @ root.transpose(0, 2, 1)


def score(operators, raw, law, role, ledger):
    """({arm: (paths, LENGTH) path}, shrinkage intensities) on the same raw rows; the law reaches ORACLE alone."""
    Y, divisors = operators.transform(OPERATOR, operators.fit.canonical(raw))
    (n, _, K), paths = Y.shape, {}
    with timed(ledger, K, role, ANCHOR, n):
        paths[ANCHOR] = KERNELS["RAW_LR_JS"](Y)
    with timed(ledger, K, role, VARIANCE, n):
        paths[VARIANCE], intensity = variance_path(Y)
    with timed(ledger, K, role, ORACLE, n):
        truth = (conditional_covariance(operators, divisors, law, path) for path in range(n))
        paths[ORACLE] = covariance_path(Y, truth)
    return paths, intensity


def cohort(worlds, operators, cells, role, n, reduce, ledger):
    """({(stratum, arm): reduce(arm, path), bases last}, {stratum: {state: (BLOCKS, n)}}); arms share every base."""
    parts, states, size = {}, {}, batch_size(role)
    for start in range(0, n, size):
        bases = range(start, min(start + size, n))
        for stratum, key in STRATA.items():
            raw, law = deliver_law(worlds[key[0]], cells[key], role, bases)
            paths, intensity = score(operators[key[0]], raw, law, role, ledger)
            for arm, path in paths.items():
                parts.setdefault((stratum, arm), []).append(reduce(arm, path))
            group = states.setdefault(stratum, {})
            for name, values in dict(shrinkage_intensity=intensity, reference_j=law.daily_j).items():
                group.setdefault(name, []).append(block_means(values, role))
    return joined(parts), {stratum: joined(group) for stratum, group in states.items()}


def labels(arm):
    """Identity columns of one arm with its covariance state and information access."""
    state, access = ARMS[arm]
    return dict(arm=arm, covariance_state=state, access=access, privileged=arm == ORACLE, deployable=arm != ORACLE)


def cell_labels(stratum):
    """Identity columns of one stratum."""
    return dict(stratum=stratum, background=STRATA[stratum][0])


def calibration_rows(cuts, cal):
    """One CAL row per arm and alpha: stratum cutoffs, their maximum and the exceedances of that maximum."""
    return [dict(**labels(arm), **record, **{
        f"cal_events_{stratum.lower()}": quiet_risk(cal[stratum, arm], record["cutoff"])[0] for stratum in STRATA})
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
                **labels(arm), **cell_labels(stratum), **{name: record[name] for name in CUT}, n_hold=n,
                events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def outcomes(days):
    """{outcome: (n,) per-base value} of ALT hit days (2, n), both signs averaged."""
    category, _ = endpoint(days)
    return {**base_outcomes(days), **{name: (category == code).mean(axis=0) for name, code in SHARES.items()}}


def outcome_rows(cuts, hits, risk):
    """One ALT row per stratum, arm and alpha beside its HOLD risk; intervals are over bases."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row for row in risk}, []
    for (stratum, arm), blocks in hits.items():
        for record, days in zip(cuts[arm], blocks):
            held = null[arm, record["nominal_alpha"], stratum]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(arm), **cell_labels(stratum), **{name: record[name] for name in CUT},
                hold_risk=held["risk"], hold_wilson_lower=held["wilson_lower"],
                hold_wilson_upper=held["wilson_upper"], max_stratum_hold_risk=held["max_stratum_risk"],
                n_base=days.shape[1], n_paths=days.size, **day_counts(category),
                **interval_columns({name.lower(): values for name, values in outcomes(days).items()}),
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hold, hits):
    """Per-base arm-minus-reference differences at one nominal alpha: HOLD alarms, then ALT outcomes of both signs."""
    rows = []
    for stratum, (m, record), (edge, pair) in product(STRATA, enumerate(cuts[ANCHOR]), EDGES.items()):
        groups = dict(
            HOLD=[dict(EPOCH_ALARM=(hold[stratum, arm][m] > 0).astype(float)) for arm in pair],
            ALT=[outcomes(hits[stratum, arm][m]) for arm in pair])
        rows += [dict(
            role=role, **cell_labels(stratum), nominal_alpha=record["nominal_alpha"], attainable=record["attainable"],
            edge=edge, arm=pair[0], reference_arm=pair[1], privileged=ORACLE in pair, outcome=outcome,
            n_base=len(values), **mean_interval(values - reference[outcome]), comparison=UNMATCHED,
            status="EXPLORATORY")
            for role, (own, reference) in groups.items() for outcome, values in own.items()]
    return rows


def state_rows(role, states):
    """One offline row per stratum and day block: shrinkage intensity and the Gaussian reference J of the shift."""
    return [dict(
        role=role, **cell_labels(stratum), block=block, first_day=first, last_day=last,
        n_base=group["reference_j"].shape[1], j_meaning=MEANING[STRATA[stratum][0]], j_access=TRUTH_ACCESS,
        **interval_columns({name: values[i] for name, values in group.items()}))
        for stratum, group in states.items() for i, (block, (first, last)) in enumerate(BLOCKS.items())]


def profile_row(inputs, cells, sizes, limit, setup):
    """Projected seconds of the whole plan from one DEV_NULL batch of every stratum plus the elapsed setup."""
    start = time.perf_counter()
    cohort(*inputs, cells, "DEV_NULL", BATCH_PATHS, lambda arm, path: path_maxima(path), [])
    seconds = time.perf_counter() - start
    planned = sum(-(-sizes[name] // batch_size(role)) for role, name in ROLE_SIZES.items())
    projected = setup + seconds * (planned + 1)
    return dict(probe_bases=BATCH_PATHS, setup_seconds=setup, probe_seconds=seconds, planned_batches=planned,
                projected_seconds=projected, limit_seconds=limit, within_limit=projected <= limit)


def run_study(seed, width, save, sizes, limit=TIME_LIMIT):
    """Call save(name, rows) as tables complete after the time gate, cutoffs before HOLD and HOLD before ALT."""
    start, cells, ledger = time.perf_counter(), declared_laws(width), []
    inputs = make_inputs(seed, width)
    profile = profile_row(inputs, cells, sizes, limit, time.perf_counter() - start)
    save("PROFILE", [profile])
    if not profile["within_limit"]:
        return "OVER_TIME_LIMIT"
    cal, _ = cohort(*inputs, cells, "CAL", sizes["n_cal"], lambda arm, path: path_maxima(path), ledger)
    cuts = MappingProxyType({arm: calibrate({name: cal[name, arm] for name in STRATA}) for arm in ARMS})
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold, quiet = cohort(
        *inputs, cells, "HOLD", sizes["n_hold"], lambda arm, path: first_hits(path, cuts[arm]), ledger)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits, shifted = cohort(
        *inputs, cells, "ALT", sizes["n_alt"],
        lambda arm, path: first_hits(path, cuts[arm]).reshape(len(cuts[arm]), 2, -1), ledger)
    save("OUTCOMES", outcome_rows(cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hold, hits))
    save("STATE", state_rows("HOLD", quiet) + state_rows("ALT", shifted))
    save("COST", cost_rows(ledger))
    return "COMPLETE"


def design_record(seed, width, sizes, limit):
    """JSON-ready plan of one run, written before any path is drawn."""
    cells = declared_laws(width)
    base = describe(seed, tuple(dict.fromkeys(cells.values())))
    return dict(
        base, stage="IA_DAY_R1_VARIANCE_AWARE_SCORE", status="EXPLORATORY", width=width, sizes=dict(sizes),
        initial=cells[STRATA["QUARTER_X2"]].name, seconds_limit=limit, batch_paths=BATCH_PATHS,
        size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", numpy=np.__version__,
        formula=dict(FORMULA), arms={arm: labels(arm) for arm in ARMS},
        edges={edge: " MINUS ".join(pair) for edge, pair in EDGES.items()},
        strata=[dict(**cell_labels(name), cell=cells[key].name, conditional_law=LAWS[key[0]])
                for name, key in STRATA.items()],
        data=dict(base["data"], noise={name: CONVENTIONS[name] for name in LAWS}),
        fit=dict(base["fit"], draws="ONE CLEAN FIT PER BACKGROUND, INDEPENDENT OF EVERY MONITORED BASE"),
        operator=dict(
            arm=OPERATOR, window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS, FIT-PADDED",
            shared="ROWS Y, WINDOW MEANS AND BANK ARE THE SAME IN EVERY ARM; ONLY C_T DIFFERS"),
        covariance=dict(
            memory=MEMORY, why="THE ROWS AVAILABLE BEFORE THE FIRST SCORED DAY, SO NO PADDING IS NEEDED",
            intensity="LEDOIT-WOLF RULE FOR A KNOWN CENTER AND THE TARGET I; IT TREATS PAST ROWS AS INDEPENDENT",
            floor="ONE PSEUDO-ROW OF I, SO C_T IS ALWAYS INVERTIBLE",
            shift="A LASTING SHIFT ENTERS S_T AND ATTENUATES ITS OWN SCORE; IT IS NEVER SUBTRACTED"),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False,
                   blocks=dict(BLOCKS)),
        calibration=dict(
            base["calibration"], strata=tuple(STRATA),
            scope="ONE CUTOFF PER ARM AND ALPHA: THE LARGEST OVER THE THREE STRATA, SAME RULE FOR EVERY ARM",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        roles=dict(
            probe="DEV_NULL", calibration="CAL", null="HOLD", alternative="ALT",
            choices="NONE; NOTHING IS FITTED, TUNED OR SELECTED ON ANY MONITORED ROLE EXCEPT THE CAL CUTOFFS"),
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS; ARMS SHARE BASES, GAUSSIAN STRATA SHARE NOISE",
            hold="WILSON 95, POINTWISE PER STRATUM", alt="NORMAL 95 OVER BASES", paired="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT PER BACKGROUND AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        reading=dict(
            score="A WORKING SCORE: NO LIKELIHOOD, E-PROCESS OR ARL STATEMENT",
            alternative="A LOCATION SHIFT; NOTHING IS SAID ABOUT COVARIANCE DRIFT",
            oracle="PRIVILEGED REFERENCE FOR C_T ONLY; ITS MEAN STATE IS ESTIMATED AS IN THE OTHER ARMS"),
        timing="KERNELS ONLY; SIMULATION, RMS AND MAP EXCLUDED",
        blas_threads="ONE, REQUESTED BY ENVIRONMENT BEFORE NUMPY LOADS",
        not_run=("OTHER_MEMORIES", "OTHER_TARGETS", "WEAK_J", "EQUAL_J", "G1_MAP", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day previsible variance-aware directional score.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--width", type=int, choices=DIMENSIONS, default=K20)
    parser.add_argument("--max-seconds", type=float, default=TIME_LIMIT)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or not args.max_seconds > 0.0 or min(sizes.values()) < 2:
        parser.error("need a new output directory, seed >= 0, a positive limit and at least two bases per role")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, args.width, sizes, args.max_seconds), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_study(args.seed, args.width, save, sizes, args.max_seconds)
    print(status, file=sys.stderr, flush=True)
    return int(status == "OVER_TIME_LIMIT")


if __name__ == "__main__":
    raise SystemExit(main())
