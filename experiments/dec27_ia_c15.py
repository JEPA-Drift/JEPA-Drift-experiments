"""December 27 IA-C15: physical RMS crossed with a fixed Schur market channel around scale steps at K20.

Preferred commands, in two separate invocations (the pilot refuses another design, code, size plan or profile file):
  python -m experiments.dec27_ia_c15 profile --output DEV
  python -m experiments.dec27_ia_c15 pilot --output PILOT --reviewed-profile DEV/PROFILE.csv
      --profile-sha256 DIGEST --max-seconds CEILING
Order: x becomes v = (x - m0) / d0 with the frozen FIT mean and SD, then v / R_t if RMS is on, then G0 v.
RMS: R_t is the P1 coordinate RMS of v on the 32 days before t, padded with FIT mean squares. G0 is the static FIT
map in both settings and is never refitted on RMS rows.
Centre: every score is taken about the FIT centre, which is zero in both representations. C05 scored the market about
the mean of days 1..64, so its market rows differ by one constant per path; CENTRE.csv reports the DEV_NULL effect.
Covariance: the C05 Ledoit-Wolf fit of days 1..64 of the arm's representation, frozen before day 65. The estimator
removes the prefix mean internally, so the centre change moves no direction or scale.
Limits: days 1..64 precede every nuisance step, so the fixed channel always carries a clean covariance. Results hold
for one frame, one FIT and the frozen cutoffs, at a common nominal level and not at matched attained risk. RMS also
changes the covariance, the cutoff and the retained shift, so the factorial is operational and not causal. No clean
or day-1 schedule is calibrated here.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import hashlib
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

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec26_ia_i15 import COORDINATES, fit_prefix, market_coordinates
from experiments.dec26_ia_schur import arm_paths as c05_paths
from experiments.dec26_ia_schur import design_record as schur_design
from experiments.dec26_ia_schur import (
    AFTER, BEFORE, COHORTS, EPOCH_ALARM, NO_SHIFT, UNMATCHED, alt_values, cohort_columns, cut_columns, maxima,
    signed_paths)
from experiments.dec27_ia_c05 import (
    DECISION, KEY_ROLES, PROBE_ALT, PROBE_NULL, SIZES, SYNCHRONOUS, signed_columns)
from experiments.dec27_ia_c05 import study_cells as c05_cells
from experiments.dec27_ia_c06 import TARGETS, alt_batches
from experiments.dec27_ia_c07_run import WallCeilingError, WallClock, no_check, write_json
from experiments.dec27_ia_c14_calibration_scope import GateError, file_digest
from experiments.ia_day_design import K20, STREAMS, STRONG_J, make_source, realize, root_seed
from experiments.ia_day_joint import INPUTS, member_paths, null_cohort
from experiments.ia_day_large_dimension import peak_rss_mb
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import calibrate
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, base_outcomes, day_counts, path_maxima
from experiments.pca_info_direction_transfer import first_hits
from experiments.pca_joint_channel_run import pc1_pair
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import RMS_FLOOR
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, ALPHA, MIN_CAL, PROBE_BATCHES = 2026122715, 0.05, 19, 2
SCHEDULES, STAGE = (BEFORE, SYNCHRONOUS, AFTER), "IA_DEC27_C15_RMS_SCHUR_FACTORIAL"
MARGINAL, CONDITIONAL, RESIDUAL = *COORDINATES, "RESIDUAL"
INPUT = MappingProxyType(dict(OFF="RAW", ON="RMS"))
CHANNELS = MappingProxyType(dict(OFF=(MARGINAL, RESIDUAL), ON=(MARGINAL, CONDITIONAL, RESIDUAL)))
ARMS = MappingProxyType({f"RMS_{rms}_SCHUR_{schur}": (rms, schur) for rms, schur in product(INPUT, CHANNELS)})
C05_ARMS = MappingProxyType({"RMS_OFF_SCHUR_OFF": "BANK_MARGINAL", "RMS_OFF_SCHUR_ON": "BANK_JOINT_FIXED"})
INTERACTION = "SCHUR_BY_RMS_INTERACTION"
CONTRASTS = MappingProxyType({
    INTERACTION: (1, -1, -1, 1), "SCHUR_AT_RMS_OFF": (-1, 1, 0, 0), "SCHUR_AT_RMS_ON": (0, 0, -1, 1),
    "RMS_AT_SCHUR_OFF": (-1, 0, 1, 0), "RMS_AT_SCHUR_ON": (0, -1, 0, 1)})
FIT_CENTRE, PREFIX_CENTRE = "FROZEN_FIT_MEAN", "C05_MEAN_OF_DAYS_1_TO_64"
NOTICE = "CONDITIONAL ON ONE FRAME, ONE FIT AND THE FROZEN CAL CUTOFFS; READ THE COUNTS BEFORE ANY ESTIMATE"
READING = "OPERATIONAL FACTORIAL AT A COMMON NOMINAL LEVEL; NOT A CAUSAL SPLIT OF RMS AND GEOMETRY"
CODE = (
    "dec27_ia_c15.py", "dec27_ia_c05.py", "dec27_ia_c06.py", "dec26_ia_schur.py", "dec26_ia_i15.py",
    "ia_day_joint.py", "ia_day_precondition.py", "ia_day_precondition_run.py", "ia_day_design.py")


def study_cells():
    """{schedule: cell} of the quarter x2 steps on days 96, 126 and 158, each cell exactly as C05 declares it."""
    cells = c05_cells()
    return MappingProxyType({name: cells[name] for name in SCHEDULES})


def make_study(seed):
    """(Source, frozen P1 Operators, cells) of one seed; the FIT is clean and never updated."""
    source = make_source(seed, K20)
    return source, fit_operators(source.fit), study_cells()


def frozen_state(rows, centre=FIT_CENTRE):
    """C05 PrefixFit of days 1..64 of (B, H, K) arm rows; the FIT centre, zero here, replaces its mean only."""
    fitted = fit_prefix(rows)
    return fitted if centre == PREFIX_CENTRE else replace(fitted, mean=np.zeros_like(fitted.mean))


def components(operators, observed, role, centre=FIT_CENTRE):
    """{rms: {component: (paths, LENGTH) path}}, each scored once per RMS setting from observed rows and FIT."""
    parts = {}
    for rms, name in INPUT.items():
        rows, member = INPUTS[name](operators, observed.rows), f"RESIDUAL_{name}"
        market = market_coordinates(rows, frozen_state(rows, centre))
        parts[rms] = {coordinate: pc1_pair(values) for coordinate, values in market.items()}
        parts[rms][RESIDUAL] = member_paths(operators, observed, role, [], members=(member,))[member]
    return parts


def arm_paths(operators, observed, role, centre=FIT_CENTRE):
    """{arm: (paths, LENGTH) path}: the C05 bank maximum over the channels of each Schur setting."""
    parts = components(operators, observed, role, centre)
    return {arm: np.maximum.reduce([parts[rms][name] for name in CHANNELS[schur]])
            for arm, (rms, schur) in ARMS.items()}


def null_readings(source, operators, cells, role, n, read, check=no_check):
    """{(schedule, arm): read(arm, path), bases last} of one null role; arms and schedules share every base."""
    def reduce(observed):
        check(role)
        return {(arm,): read(arm, path) for arm, path in arm_paths(operators, observed, role).items()}

    return null_cohort(source, cells, role, n, reduce)


def alt_readings(source, operators, cells, role, n, read, check=no_check):
    """{(target, schedule, arm): read values (2 signs, n)} of one ALT role; generator truth is discarded."""
    parts = {}
    for schedule, rows, _, shifts in alt_batches(source, cells, role, n):
        check(role)
        for target, delta in shifts.items():
            for arm, path in arm_paths(operators, signed_paths(source, rows, delta), role).items():
                parts.setdefault((target, schedule, arm), []).append(read(arm, path).reshape(2, len(rows)))
    return joined(parts)


def freeze_cuts(cal):
    """{arm: the 5% cut record}: the largest strict cutoff of the complete bank maxima over the three schedules."""
    return MappingProxyType({
        arm: next(record for record in calibrate({name: cal[name, arm] for name in SCHEDULES})
                  if record["nominal_alpha"] == ALPHA) for arm in ARMS})


def reader(cuts):
    """read(arm, path): (paths,) first strict hit days of one bank under its own composite cutoff."""
    def read(arm, path):
        return first_hits(path, (cuts[arm],))[0]

    return read


def labels(arm):
    """Identity columns of one arm with the components under its single maximum."""
    rms, schur = ARMS[arm]
    return dict(arm=arm, physical_rms=rms, schur_channel=schur, components="+".join(CHANNELS[schur]))


def calibration_rows(cuts, cal, sizes):
    """One CAL row per arm: events above the composite cutoff per schedule, then all cutoffs and binding schedules."""
    rows = []
    for arm, record in cuts.items():
        binding = [name for name in SCHEDULES if record[f"cutoff_{name.lower()}"] == record["cutoff"]]
        rows.append(dict(
            notice=NOTICE, **cohort_columns("CAL", record["n_cal"], sizes), **labels(arm),
            **{f"cal_events_{name.lower()}": quiet_risk(cal[name, arm], record["cutoff"])[0] for name in SCHEDULES},
            **record, binding_schedules="+".join(binding), decision=DECISION))
    return rows


def hold_rows(cuts, hold, sizes):
    """One risk point per arm and schedule: exact alarm counts and first-hit classes, then risk and Wilson bounds."""
    rows = []
    for arm, schedule in product(ARMS, SCHEDULES):
        days = hold[schedule, arm]
        events, n = int((days > 0).sum()), len(days)
        lower, upper = wilson(events, n)
        rows.append(dict(
            notice=NOTICE, **cohort_columns("HOLD", n, sizes), target=NO_SHIFT, schedule=schedule, **labels(arm),
            events=events, **day_counts(endpoint(days)[0]), **cut_columns(cuts[arm]), risk=events / n,
            wilson_lower=lower, wilson_upper=upper, risk_minus_nominal=events / n - ALPHA))
    return rows


def outcome_rows(cuts, hits, risk, sizes):
    """One ALT row per target, schedule and arm: pooled and signed counts, HOLD risk, then base estimates."""
    held, rows = {(row["schedule"], row["arm"]): row for row in risk}, []
    for (target, schedule, arm), days in hits.items():
        null, (category, loss) = held[schedule, arm], endpoint(days)
        useful = category == "USEFUL"
        rows.append(dict(
            notice=NOTICE, **cohort_columns("ALT", days.shape[1], sizes), target=target, schedule=schedule,
            **labels(arm), n_paths=days.size, **day_counts(category), **signed_columns(days), **cut_columns(cuts[arm]),
            hold_events=null["events"], hold_bases=null["actual_bases"], hold_risk=null["risk"],
            hold_wilson_lower=null["wilson_lower"], hold_wilson_upper=null["wilson_upper"], clean_daily_j=STRONG_J,
            **{f"{outcome.lower()}_{stat}": value for outcome, values in alt_values(days).items()
               for stat, value in mean_interval(values).items()},
            mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan, comparison=UNMATCHED))
    return rows


def contrast_rows(role, cells, risk, sizes):
    """Paired contrasts of {(target, schedule): {outcome: (arms, n) base values}}; each row keeps all arm totals."""
    held, rows = {(row["schedule"], row["arm"]): row["events"] for row in risk}, []
    signs = 1 if role == "HOLD" else 2
    for ((target, schedule), group), (contrast, weights) in product(cells.items(), CONTRASTS.items()):
        for outcome, values in group.items():
            change = np.array(weights) @ values
            rows.append(dict(
                notice=NOTICE, **cohort_columns(role, len(change), sizes), target=target, schedule=schedule,
                contrast=contrast, outcome=outcome, n_paths=signs * len(change),
                **{f"total_{arm.lower()}": int(signs * row.sum()) for arm, row in zip(ARMS, values)},
                **{f"hold_events_{arm.lower()}": held[schedule, arm] for arm in ARMS},
                n_nonzero=int(np.count_nonzero(change)), **mean_interval(change),
                paired_unit="KEYED_BASE" if signs == 1 else "KEYED_BASE_AFTER_SIGN_AVERAGE", comparison=UNMATCHED,
                reading=READING, status="EXPLORATORY"))
    return rows


def hold_contrasts(hold, risk, sizes):
    """HOLD alarm contrasts per schedule, kept apart from every ALT outcome."""
    cells = {(NO_SHIFT, schedule): {EPOCH_ALARM: np.stack([(hold[schedule, arm] > 0).astype(float) for arm in ARMS])}
             for schedule in SCHEDULES}
    return contrast_rows("HOLD", cells, risk, sizes)


def alt_contrasts(hits, risk, sizes):
    """ALT contrasts of useful recall and capped loss per target and schedule, signs averaged within a base first."""
    cells = {}
    for target, schedule in product(TARGETS, SCHEDULES):
        arms = [base_outcomes(hits[target, schedule, arm]) for arm in ARMS]
        cells[target, schedule] = {outcome: np.stack([values[outcome] for values in arms]) for outcome in arms[0]}
    return contrast_rows("ALT", cells, risk, sizes)


def centre_rows(source, operators, cells):
    """DEV_NULL effect of scoring about the FIT centre instead of the C05 prefix mean, and the gap from C05 itself."""
    rows = []
    for schedule, cell in cells.items():
        observed, _ = realize(source, cell, PROBE_NULL, range(BATCH_PATHS))
        own, old = (arm_paths(operators, observed, PROBE_NULL, centre) for centre in (FIT_CENTRE, PREFIX_CENTRE))
        history, offsets = c05_paths(operators, observed, PROBE_NULL, [])[0], {}
        for rms, name in INPUT.items():
            values = INPUTS[name](operators, observed.rows)
            after, before = (market_coordinates(values, frozen_state(values, centre))
                             for centre in (FIT_CENTRE, PREFIX_CENTRE))
            offsets[rms] = {
                f"{key.lower()}_offset_mean_abs": float(np.abs(after[key] - before[key])[:, SCORE_START - 1].mean())
                for key in COORDINATES}
        for arm, (rms, _) in ARMS.items():
            change, reference = path_maxima(own[arm]) - path_maxima(old[arm]), C05_ARMS.get(arm)
            gap = math.nan if reference is None else float(np.abs(old[arm] - history[reference]).max())
            rows.append(dict(
                probe_role=PROBE_NULL, n_base=len(change), schedule=schedule, **labels(arm), **offsets[rms],
                n_maxima_changed=int(np.count_nonzero(change)), mean_maximum_change=float(change.mean()),
                max_abs_maximum_change=float(np.abs(change).max()), c05_arm=reference or "NONE",
                c05_path_gap_at_prefix_centre=gap, use="DOCUMENTS THE CENTRE CHANGE; SELECTS NOTHING"))
    return rows


def workload_rows(study, sizes, setup, begun, digest):
    """CAL, HOLD and ALT projections timed on DEV keys alone, with observed profile seconds and peak memory."""
    rows = []

    def probe(name, cohort, role, bases, copies, read):
        start = time.perf_counter()
        readings = cohort(*study, role, PROBE_BATCHES * bases, read)
        per_batch, planned = (time.perf_counter() - start) / PROBE_BATCHES, sizes[COHORTS[name][1]]
        batches = -(-planned // bases)
        rows.append(dict(
            workload=name, probe_role=role, probe_bases=PROBE_BATCHES * bases, bases_per_batch=bases,
            seconds_per_batch=per_batch, planned_bases=planned, planned_batches=batches,
            planned_scored_paths=planned * copies, workload_projected_seconds=per_batch * batches))
        return readings

    schedules = len(SCHEDULES)
    read = reader(freeze_cuts(probe("CAL", null_readings, PROBE_NULL, BATCH_PATHS, schedules, maxima)))
    probe("HOLD", null_readings, PROBE_NULL, BATCH_PATHS, schedules, read)
    probe("ALT", alt_readings, PROBE_ALT, BATCH_PATHS // 2, 2 * len(TARGETS) * schedules, read)
    projected = setup + sum(row["workload_projected_seconds"] for row in rows)
    common = dict(
        setup_seconds=setup, pilot_projected_seconds=projected, profile_elapsed_seconds=time.perf_counter() - begun,
        peak_rss_mb=peak_rss_mb(), design_hash=digest)
    return [dict(row, **common) for row in rows]


def design(seed, sizes):
    """JSON-ready frozen plan of one seed and size choice, shared by both modes and checked by the gate."""
    base = schur_design(seed, study_cells(), sizes, None, True)
    inherited = ("width", "sizes", "batch_paths", "data", "cohorts", "fit", "schedules", "clock", "loss")
    roots = {role: {stream: str(root_seed(seed, K20, role, stream)) for stream in STREAMS} for role in KEY_ROLES}
    distinct = {root for group in roots.values() for root in group.values()}
    definitions = {target: base["targets"]["definitions"][target] for target in TARGETS}
    return dict(
        {name: base[name] for name in inherited}, stage=STAGE, status="EXPLORATORY_PILOT", seed=seed,
        design_profile="PRESPECIFIED" if seed == SEED and dict(sizes) == dict(SIZES) else "CUSTOM",
        code={name: file_digest(Path(__file__).with_name(name)) for name in CODE},
        keys=dict(base["keys"], roots=roots, all_roots_distinct=len(distinct) == len(KEY_ROLES) * len(STREAMS)),
        targets=dict(base["targets"], definitions=definitions), arms={arm: labels(arm) for arm in ARMS},
        contrasts={name: dict(zip(ARMS, weights)) for name, weights in CONTRASTS.items()},
        representation=dict(
            order="V = (X - M0) / D0 FROM THE FIT, THEN V / R_T IF RMS IS ON, THEN THE STATIC FIT MAP G0",
            rms=f"R_T IS THE COORDINATE RMS OF V ON DAYS T - {RMS_WINDOW}..T - 1, MEAN SQUARE AT LEAST {RMS_FLOOR:g}",
            initialization="DAYS BEFORE DAY 1 TAKE THE FIT MEAN SQUARE OF THEIR COORDINATE",
            geometry="ONE G0 FOR ALL ARMS; IT WHITENS STATIC FIT ROWS, NOT ROWS DIVIDED BY THEIR RMS",
            centre="FIT MEAN IN EVERY SCORE AND RMS; IT IS ZERO IN BOTH REPRESENTATIONS AND NEVER UPDATED",
            centre_change="C05 SCORED THE MARKET ABOUT THE MEAN OF DAYS 1..64; CENTRE.CSV GIVES THE DEV_NULL EFFECT",
            covariance="C05 LEDOIT_WOLF OF DAYS 1..64 OF THE ARM'S ROWS ABOUT THEIR OWN MEAN, FROZEN BEFORE DAY 65",
            residual="LR_JS ON THE AXES AFTER THE FIRST, ABOUT THE FIT CENTRE AS IN C05"),
        calibration=dict(
            alpha=ALPHA, scope=SCHEDULES, decision=DECISION,
            rule="ONE CUTOFF PER ARM: THE LARGEST SCHEDULE CUTOFF OF THE BANK MAXIMA; K = CEIL((N + 1)(1 - ALPHA))"),
        profile=dict(
            roles=(PROBE_NULL, PROBE_ALT), probe_batches=PROBE_BATCHES, warmup="THE CENTRE DIAGNOSTIC",
            cutoffs="DEV_NULL CUTOFFS ONLY EXERCISE THE HIT READER AND ARE DISCARDED",
            gate="THE PILOT NEEDS THIS PLAN'S REVIEWED PROFILE WITHIN ITS CEILING, WHICH IS ALSO CHECKED PER BATCH"),
        uncertainty=base["uncertainty"], notice=NOTICE, reading=READING,
        limits=(
            "COMMON NOMINAL RISK IS NOT MATCHED ATTAINED RISK; READ EACH CONTRAST BESIDE ITS FOUR HOLD COUNTS",
            "RMS ALSO CHANGES THE PREFIX COVARIANCE, THE CUTOFF AND THE RETAINED SHIFT; NO EFFECT IS CAUSAL",
            "DAYS 1..64 PRECEDE EVERY STEP, SO THE FIXED CHANNEL ALWAYS CARRIES A CLEAN COVARIANCE",
            "NO CLEAN OR DAY-1 SCHEDULE IS CALIBRATED OR SCORED; ONE SYNTHETIC GAUSSIAN WORLD AT K20"),
        order="CAL, CALIBRATION, HOLD, HOLD_CONTRASTS, ALT, OUTCOMES, ALT_CONTRASTS")


def design_hash(seed, sizes):
    """SHA-256 of the canonical JSON plan."""
    return hashlib.sha256(json.dumps(design(seed, sizes), sort_keys=True).encode("utf-8")).hexdigest()


def reviewed_projection(path, digest, seed, sizes, ceiling):
    """Projected pilot seconds of a completed, matching PROFILE.csv; GateError on any other file, plan or cost."""
    if not path.is_file() or file_digest(path) != digest:
        raise GateError("the profile is missing or is not the reviewed file")
    table = pd.read_csv(path, float_precision="round_trip")
    if tuple(table.get("workload", ())) != tuple(COHORTS):
        raise GateError("the reviewed profile does not hold the CAL, HOLD and ALT workloads")
    if set(table.get("design_hash", ())) != {design_hash(seed, sizes)}:
        raise GateError("the reviewed profile has another design, code or size plan")
    projected = float(table["pilot_projected_seconds"].iloc[0])
    if not projected <= ceiling:
        raise GateError(f"the projected {projected:.0f} s exceed the ceiling")
    return projected


def run_profile(seed, sizes, save, begun):
    """Draw DEV roles only; PROFILE is saved last, so its presence marks a completed profile."""
    study = make_study(seed)
    setup = time.perf_counter() - begun
    save("CENTRE", centre_rows(*study))
    save("PROFILE", workload_rows(study, sizes, setup, begun, design_hash(seed, sizes)))


def run_pilot(seed, sizes, save, check):
    """Save CALIBRATION before HOLD is drawn and the complete HOLD tables before ALT is drawn."""
    study = make_study(seed)
    cal = null_readings(*study, "CAL", sizes["n_cal"], maxima, check)
    cuts = freeze_cuts(cal)
    save("CALIBRATION", calibration_rows(cuts, cal, sizes))
    read = reader(cuts)
    hold = null_readings(*study, "HOLD", sizes["n_hold"], read, check)
    risk = hold_rows(cuts, hold, sizes)
    save("HOLD", risk)
    save("HOLD_CONTRASTS", hold_contrasts(hold, risk, sizes))
    hits = alt_readings(*study, "ALT", sizes["n_alt"], read, check)
    save("OUTCOMES", outcome_rows(cuts, hits, risk, sizes))
    save("ALT_CONTRASTS", alt_contrasts(hits, risk, sizes))


def main(argv=None):
    """Command-line entry point: a DEV-only profile, or the gated pilot, in a new directory."""
    begun = time.perf_counter()
    parser = argparse.ArgumentParser(description="IA-C15 physical RMS x fixed Schur factorial at K20.")
    modes = parser.add_subparsers(dest="mode", required=True)
    profile = modes.add_parser("profile", help="time DEV roles and project the pilot")
    pilot = modes.add_parser("pilot", help="draw CAL, HOLD and ALT under a reviewed profile")
    for command in (profile, pilot):
        command.add_argument("--output", type=Path, required=True)
        for name, default in SIZES.items():
            command.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    pilot.add_argument("--reviewed-profile", type=Path, required=True, help="PROFILE.csv of the profile mode")
    pilot.add_argument("--profile-sha256", required=True, help="digest of the file that was reviewed")
    pilot.add_argument("--max-seconds", type=float, required=True, help="ceiling on projected and elapsed seconds")
    args = parser.parse_args(argv)
    sizes, invocation, check = {name: getattr(args, name) for name in SIZES}, dict(mode=args.mode), no_check
    if args.output.exists() or min(sizes.values()) < 2 or sizes["n_cal"] < MIN_CAL:
        parser.error(f"need a new output directory, at least {MIN_CAL} CAL bases and two HOLD and ALT bases")
    if args.mode == "pilot":
        if not (math.isfinite(args.max_seconds) and args.max_seconds > 0.0):
            parser.error("--max-seconds must be finite and positive")
        try:
            projected = reviewed_projection(args.reviewed_profile, args.profile_sha256, SEED, sizes, args.max_seconds)
        except GateError as error:
            parser.error(str(error))
        invocation.update(
            profile_sha256=args.profile_sha256, projected_seconds=projected, max_seconds=args.max_seconds)
        check = WallClock(begun, args.max_seconds).check
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", dict(
        design(SEED, sizes), design_hash=design_hash(SEED, sizes), invocation=invocation, numpy=np.__version__))

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = "COMPLETE"
    print(NOTICE, file=sys.stderr, flush=True)
    try:
        if args.mode == "pilot":
            run_pilot(SEED, sizes, save, check)
        else:
            run_profile(SEED, sizes, save, begun)
            print(f"PROFILE sha256 {file_digest(args.output / 'PROFILE.csv')}", file=sys.stderr, flush=True)
    except WallCeilingError as stop:
        status = f"STOPPED_AT_THE_CEILING_BEFORE_A_{stop}_BATCH"
    write_json(args.output / "STATUS.json", dict(
        status=status, elapsed_seconds=time.perf_counter() - begun, peak_rss_mb=peak_rss_mb()))
    print(status, file=sys.stderr, flush=True)
    return int(status != "COMPLETE")


if __name__ == "__main__":
    raise SystemExit(main())
