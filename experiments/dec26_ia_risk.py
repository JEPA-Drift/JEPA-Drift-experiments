"""December 26 IA-RISK: fresh epoch risk and power of three frozen R1 arms on Gaussian and GARCH-t7 rows at K20."""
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

from experiments.dec26_ia_i01 import (
    DIAGONAL_RULE, STRATA, calibration_rows, compared, deliveries, frozen_cuts, hold_rows, labels, make_inputs,
    outcome_rows, paired_rows, path_count, risk_table, score_arms)
from experiments.dec26_ia_i01 import SELECTED_ARMS as ARMS
from experiments.ia_day_design import K20, RAW_FIXED, STREAMS, STRONG_J, describe, root_seed
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition_run import NULL_CELLS, declared_cells
from experiments.ia_day_score_risk import batch_size
from experiments.ia_day_tail_transport import CONVENTIONS, COVARIANCE, GARCH_T7, GAUSSIAN, MEANING
from experiments.ia_day_variance_score import FORMULA
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, path_maxima
from experiments.pca_info_direction_transfer import FIT_DAYS, SUPPORT, first_hits
from jepadrift.pipelines import save_fair_csv

SEED, PROBE, PROBE_BATCHES, SOURCES = 2026122620, "DEV_NULL", 4, (GAUSSIAN, GARCH_T7)
SIZES = MappingProxyType(dict(n_cal=2048, n_hold=4096, n_alt=256))
COHORTS = MappingProxyType({
    "CAL": ("CAL_NULL", "n_cal"), "HOLD": ("HOLD_FINAL", "n_hold"), "ALT": ("ALT_FINAL", "n_alt")})
LEVELS = MappingProxyType({0.05: "PRIMARY", 0.025: "SECONDARY"})
KEY_ROLES = ("FRAME", "FIT", PROBE, *COHORTS)
TARGET = f"STRONG_SPARSE_{RAW_FIXED}"
SOURCE_ACCESS = "KNOWN_SOURCE_FAMILY_SELECTS_THE_CUTOFF"
STRATUM_ACCESS = "NUISANCE_STRATUM_NEVER_GIVEN_TO_AN_ARM"
NO_CEILING, WITHIN, OVER = "NO_CEILING", "WITHIN_CEILING", "OVER_CEILING"


def arm_paths(operators, raw, role):
    """{arm: (paths, LENGTH) path} of the three frozen arms from raw rows and FIT operators; no law is passed."""
    return score_arms(operators, raw, None, role, [], diagonal=True, oracle=False)[0]


def cohort(inputs, role, n, reduce):
    """{(source, stratum, arm): reduce((source, arm), path), bases last} over bounded batches; no path is kept."""
    parts = {}
    for (source, stratum), operators, raw, _ in deliveries(inputs, role, n):
        for arm, path in arm_paths(operators, raw, role).items():
            parts.setdefault((source, stratum, arm), []).append(reduce((source, arm), path))
    return joined(parts)


def maxima(key, path):
    """(paths,) maxima over the scored days of one path block."""
    return path_maxima(path)


def study_cuts(cal):
    """The I01 cut records of every (source, arm) at the two declared levels; the 1% record is dropped here."""
    return MappingProxyType({
        key: tuple(record for record in records if record["nominal_alpha"] in LEVELS)
        for key, records in frozen_cuts(cal).items()})


def target_columns(source, role):
    """Shift columns of one row; J is set under Sigma without the nuisance scale and is a reference under t7."""
    if role != "ALT":
        return dict(target="NO_SHIFT", declared_j=0.0, j_meaning="NO_SHIFT", j_covariance="NO_SHIFT")
    return dict(
        target=TARGET, declared_j=STRONG_J, j_meaning=MEANING[source], j_covariance=COVARIANCE[RAW_FIXED])


def paired_report(cuts, hold, hits, risk, power):
    """The three paired arm contrasts with the target, HOLD Wilson bounds and early counts of both arms."""
    null, rows = risk_table(risk), []
    counted = dict(HOLD=null, ALT=risk_table(power))
    for row in paired_rows(cuts, hold, hits, risk, compared(diagonal=True, oracle=False)):
        sides = {}
        for side, arm in (("arm", row["arm"]), ("reference", row["reference_arm"])):
            key = row["background"], row["stratum"], arm, row["nominal_alpha"]
            sides.update({
                f"{side}_hold_wilson_lower": null[key]["wilson_lower"],
                f"{side}_hold_wilson_upper": null[key]["wilson_upper"],
                f"{side}_count_early": counted[row["role"]][key]["count_early"]})
        rows.append({**row, **target_columns(row["background"], row["role"]), **sides})
    return rows


def tagged(rows, sizes, role=None):
    """Rows with their cohort, alpha role, planned and actual base counts and both access labels."""
    table = []
    for row in rows:
        name, size = COHORTS[row.get("role", role)]
        table.append(dict(
            cohort=name, **row, alpha_role=LEVELS[row["nominal_alpha"]], planned_bases=sizes[size],
            actual_bases=row["n_base"] if "n_base" in row else row[size], source_access=SOURCE_ACCESS,
            stratum_access=STRATUM_ACCESS))
    return table


def profile_rows(inputs, sizes, setup, ceiling):
    """One row per source: DEV_NULL seconds per batch and the projected seconds of the requested plan."""
    (worlds, operators, cells), rows = inputs, []
    plan = {name: -(-sizes[size] // batch_size(role)) for role, (name, size) in COHORTS.items()}
    for source, world in worlds.items():
        one, marks = ({source: world}, operators, cells), [time.perf_counter()]
        for batches in (1, PROBE_BATCHES):
            cohort(one, PROBE, batches * BATCH_PATHS, maxima)
            marks.append(time.perf_counter())
        per_batch = (marks[2] - marks[1]) / PROBE_BATCHES
        rows.append(dict(
            background=source, strata="+".join(STRATA), arms="+".join(ARMS), probe_role=PROBE,
            probe_batches=PROBE_BATCHES, probe_bases=PROBE_BATCHES * BATCH_PATHS, warmup_seconds=marks[1] - marks[0],
            probe_seconds=marks[2] - marks[1], seconds_per_batch=per_batch,
            **{f"planned_batches_{name.lower()}": count for name, count in plan.items()},
            planned_batches=sum(plan.values()),
            planned_paths=sum(path_count(role, sizes[size], (source,)) for role, (_, size) in COHORTS.items()),
            source_projected_seconds=marks[2] - marks[0] + per_batch * sum(plan.values())))
    projected = setup + sum(row["source_projected_seconds"] for row in rows)
    gate = NO_CEILING if ceiling is None else WITHIN if projected <= ceiling else OVER
    common = dict(setup_seconds=setup, projected_seconds=projected, max_seconds=ceiling, gate=gate)
    return [dict(row, **common) for row in rows]


def run_study(seed, save, sizes, ceiling=None, profile_only=False):
    """Call save(name, rows) as tables complete: gate, cutoffs, HOLD risk, then ALT; return the final status."""
    if ceiling is None and not profile_only:
        raise ValueError("a full study needs an explicit ceiling in seconds")
    start = time.perf_counter()
    inputs = make_inputs(seed, K20, SOURCES)
    profile = profile_rows(inputs, sizes, time.perf_counter() - start, ceiling)
    save("PROFILE", profile)
    if profile[0]["gate"] == OVER:
        return OVER
    if profile_only:
        return "PROFILE_ONLY"
    cal = cohort(inputs, "CAL", sizes["n_cal"], maxima)
    cuts = study_cuts(cal)
    save("CALIBRATION", tagged(calibration_rows(cuts, cal), sizes, "CAL"))
    hold = cohort(inputs, "HOLD", sizes["n_hold"], lambda key, path: first_hits(path, cuts[key]))
    risk = hold_rows(cuts, hold)
    save("HOLD", tagged(risk, sizes, "HOLD"))
    hits = cohort(
        inputs, "ALT", sizes["n_alt"], lambda key, path: first_hits(path, cuts[key]).reshape(len(cuts[key]), 2, -1))
    power = [{**row, **target_columns(row["background"], "ALT")} for row in outcome_rows(cuts, hits, risk)]
    save("OUTCOMES", tagged(power, sizes, "ALT"))
    save("PAIRED", tagged(paired_report(cuts, hold, hits, risk, power), sizes))
    return "COMPLETE"


def key_record(seed):
    """Text roots of every used role and stream with their distinctness, which separates cohorts at any base."""
    roots = {role: {stream: str(root_seed(seed, K20, role, stream)) for stream in STREAMS} for role in KEY_ROLES}
    values = [roots[role][stream] for role, stream in product(KEY_ROLES, STREAMS)]
    return dict(roots=roots, all_roots_distinct=len(set(values)) == len(values))


def design_record(seed, sizes, ceiling, profile_only):
    """JSON-ready plan of one run, written before any path is drawn; only invocation may differ between its modes."""
    declared = declared_cells(K20)
    cells = {stratum: declared[scenario] for stratum, scenario in NULL_CELLS.items()}
    base = describe(seed, tuple(cells.values()))
    default = seed == SEED and dict(sizes) == dict(SIZES)
    return dict(
        stage="IA_DEC26_RISK_THREE_FROZEN_ARMS", seed=seed, width=K20, sizes=dict(sizes),
        design_profile="PRESPECIFIED" if default else "CUSTOM", batch_paths=BATCH_PATHS, numpy=np.__version__,
        invocation=dict(mode="PROFILE_ONLY" if profile_only else "FULL", max_seconds=ceiling),
        sources=dict(
            origin="SYNTHETIC_ONLY", families={name: CONVENTIONS[name] for name in SOURCES}, access=SOURCE_ACCESS,
            population=base["data"]["population"],
            coupling="ONE FACTOR FRAME AND COMMON KEYED STREAMS; SOURCES ARE READ APART AND NEVER CONTRASTED"),
        cohorts={name: dict(key_role=role, planned_bases=sizes[size], signs=BATCH_PATHS // batch_size(role),
                            scope="PER SOURCE AND STRATUM") for role, (name, size) in COHORTS.items()},
        keys=dict(
            key_record(seed), rule=base["key"], namespace=base["namespace"], codes=base["codes"],
            pairing="ARM, STRATUM AND SIGN ARE ABSENT FROM EVERY KEY; BOTH ALT SIGNS ARE ONE BASE"),
        fit=dict(days=FIT_DAYS, draws="ONE CLEAN FIT PER SOURCE, INDEPENDENT OF EVERY MONITORED BASE, NEVER UPDATED"),
        arms={arm: labels(arm) for arm in ARMS},
        edges={edge: " MINUS ".join(pair) for edge, pair in compared(diagonal=True, oracle=False).items()},
        formula=dict({name: rule for name, rule in FORMULA.items() if name != "oracle"}, diagonal=DIAGONAL_RULE),
        score="dec26_ia_i01.score_arms WITH DIAGONAL ON, ORACLE OFF AND NO LAW; RAW ROWS AND FROZEN FIT ONLY",
        strata=dict(cells=dict(zip(cells, base["cells"])), access=STRATUM_ACCESS),
        target=dict(
            name=TARGET, support=SUPPORT, first_shift_day=ONSET, last_shift_day=LENGTH, declared_j=STRONG_J,
            j_covariance=COVARIANCE[RAW_FIXED], j_meaning={name: MEANING[name] for name in SOURCES},
            nuisance="THE SHIFT IS NOT RESCALED UNDER QUARTER_X2, SO ITS J THERE IS NOT THE DECLARED J"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        loss=f"DAY - {ONSET - 1} ON DAYS {ONSET}..{USEFUL_LAST}, ELSE {LOSS_CAP}",
        calibration=dict(
            levels={str(alpha): name for alpha, name in LEVELS.items()}, cohort="CAL_NULL", n_cal=sizes["n_cal"],
            rule="K = CEIL((N + 1)(1 - ALPHA)), K-TH SMALLEST CAL EPOCH MAXIMUM, ALARM IF SCORE > CUTOFF",
            scope="PER SOURCE, ARM AND ALPHA: THE LARGER OF THE CLEAN AND QUARTER_X2 CUTOFFS, SAME N AND RULE",
            omitted="THE 1% RECORD OF THE SHARED HELPER IS DROPPED BEFORE HOLD",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        profile=dict(
            role=PROBE, probe_batches=PROBE_BATCHES, warmup_batches=1, table="PROFILE.csv",
            projection="SETUP, WARM-UP AND PROBE PLUS SECONDS PER DEV BATCH TIMES PLANNED BATCHES OF EVERY SOURCE",
            gate="FULL RUNS STOP BEFORE CAL IF THE PROJECTION EXCEEDS MAX_SECONDS; A STARTED STUDY IS NOT CUT"),
        order="DESIGN, PROFILE, CAL_NULL, CALIBRATION, HOLD_FINAL, HOLD, ALT_FINAL, OUTCOMES, PAIRED",
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS", hold="WILSON 95, POINTWISE", paired="NORMAL 95 OVER BASES",
            alt="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT PER SOURCE AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        reading="BOTH NOMINAL LEVELS ARE REPORTED AS THEY FALL; EQUAL ALPHA IS NOT EQUAL ATTAINED RISK",
        selection="NONE; ONLY CAL_NULL SETS CUTOFFS, AND HOLD_FINAL AND ALT_FINAL SET NOTHING",
        not_run=("ORACLE_ARM", "FAMILY_CLASSIFIER", "IID_T7", "K97", "EPISODES", "RISK_MATCHING", "WEAK_J"))


def main(argv=None):
    """Command-line entry point: write the plan and the profile, then the four study tables if the gate passes."""
    parser = argparse.ArgumentParser(description="IA-RISK fresh epoch risk and power of three frozen R1 arms.")
    parser.add_argument("--out-root", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    parser.add_argument("--profile-only", action="store_true", help="time DEV_NULL and stop before CAL_NULL")
    parser.add_argument("--max-seconds", type=float, help="ceiling of the projection; required by a full run")
    args = parser.parse_args(argv)
    sizes, root, ceiling = {name: getattr(args, name) for name in SIZES}, args.out_root, args.max_seconds
    if args.seed < 0 or min(sizes.values()) < 2:
        parser.error("need seed >= 0 and at least two bases per cohort")
    if ceiling is None and not args.profile_only:
        parser.error("a full run needs an explicit --max-seconds")
    if ceiling is not None and not (math.isfinite(ceiling) and ceiling > 0.0):
        parser.error("--max-seconds must be finite and positive")
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        parser.error("--out-root must be a new or empty directory")
    root.mkdir(parents=True, exist_ok=True)
    record = design_record(args.seed, sizes, ceiling, args.profile_only)
    (root / "DESIGN.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), root / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_study(args.seed, save, sizes, ceiling, args.profile_only)
    print(status, file=sys.stderr, flush=True)
    return int(status == OVER)


if __name__ == "__main__":
    raise SystemExit(main())
