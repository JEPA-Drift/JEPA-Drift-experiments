"""December 26 IA C12: DEV-only cost profile of the I04 full-over-diagonal question at K239.

Question: does the useful-recall gain of shrunk-full over diagonal R1 survive when the same estimator runs at K239?
Reuse: generator, RMS, map, covariance, dense solves and scores are the accepted I04 objects, imported unchanged.
Change: the K97 cell templates are copied with another name and width; no historical table or helper is edited.
Roles: DEV_NULL and DEV_ALT alone are drawn. Every other monitored role is refused before any row exists.
Access: scores read raw rows and the frozen clean FIT; the generator law is dropped at delivery.
Reading: wall time and peak memory only. Nothing here is a detection result, a cutoff or a pilot admission.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import dec26_ia_i01 as run
from experiments.ia_day_design import K97, ROLES, STRONG_J, describe, root_seed
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import NULL_CELLS, declared_cells
from experiments.ia_day_score_risk import batch_size
from experiments.ia_day_tail_transport import CONVENTIONS, MEANING, make_worlds
from experiments.ia_day_variance_score import FORMULA
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, cost_rows, path_maxima
from jepadrift.pipelines import save_fair_csv

SEED, K239 = 2026122712, 239
BACKGROUND, STRATA, ARMS = run.SELECTED, run.STRATA, run.SELECTED_ARMS
DEV_ROLES = ("DEV_NULL", "DEV_ALT")
PILOT = MappingProxyType({"CAL": 256, "HOLD": 512, "ALT": 128})
REFERENCE = MappingProxyType({"CAL": "DEV_NULL", "HOLD": "DEV_NULL", "ALT": "DEV_ALT"})
BATCHES, MAX_BATCHES, SHIFT_SD = 2, 4, 4.0


def extended_cells(width):
    """{stratum: Cell} of the two accepted K97 templates at another width; only their name and width change."""
    templates = {stratum: declared_cells(K97)[scenario] for stratum, scenario in NULL_CELLS.items()}
    return {stratum: replace(cell, name=cell.name.replace("K97_", f"K{width}_"), width=width)
            for stratum, cell in templates.items()}


def make_inputs(seed, width):
    """I04 inputs of GARCH-t7 alone at any width: world, operators of its clean FIT and the extended cells."""
    world = make_worlds(seed, width)[BACKGROUND]
    return {BACKGROUND: world}, {BACKGROUND: fit_operators(world.fit)}, extended_cells(width)


def deliveries(inputs, role, n):
    """(stratum, operators, raw rows) per batch of one DEV role; any other role is refused and the law is dropped."""
    if role not in DEV_ROLES:
        raise ValueError(f"the C12 profile draws {DEV_ROLES} only, got {role!r}")
    return ((stratum, operators, raw) for (_, stratum), operators, raw, _ in run.deliveries(inputs, role, n))


def score(operators, raw, role, ledger):
    """({arm: path}, shrinkage intensities) from the non-oracle I04 branch; no generator law is supplied."""
    return run.score_arms(operators, raw, None, role, ledger, diagonal=True, oracle=False)


def peak_memory():
    """Peak resident MiB of this process so far, from the Linux VmHWM counter."""
    status = Path("/proc/self/status").read_text(encoding="utf-8")
    return int(status.split("VmHWM:")[1].split()[0]) / 1024.0


def causality_rows(inputs):
    """One row per DEV role, stratum and arm: path and shrinkage change before a shift of every later row."""
    rows = []
    for role in DEV_ROLES:
        for stratum, operators, raw in deliveries(inputs, role, 1):
            changed = raw.copy()
            changed[:, run.PREFIX:] += SHIFT_SD * operators.fit.scale
            (own, state), (other, moved) = (score(operators, values, role, []) for values in (raw, changed))
            state_gap = float(np.abs(moved - state)[:, :run.PREFIX + 1].max())
            for arm, path in own.items():
                gap = np.abs(other[arm] - path)
                past, later = float(gap[:, :run.PREFIX].max()), float(gap[:, run.PREFIX:].max())
                rows.append(dict(
                    role=role, background=BACKGROUND, stratum=stratum, width=raw.shape[2], **run.labels(arm),
                    n_base=1, n_paths=len(raw), first_changed_day=run.PREFIX + 1, past_path_gap=past,
                    past_shrinkage_gap=state_gap, later_path_change=later, tolerance=run.TOLERANCE,
                    past_only=max(past, state_gap) <= run.TOLERANCE))
    return rows


def profile_rows(inputs, role, batches, ledger):
    """One row per full batch and stratum: delivery, scoring and wall seconds, and the running memory peak."""
    rows, mark = [], time.perf_counter()
    for index, (stratum, operators, raw) in enumerate(deliveries(inputs, role, batches * batch_size(role))):
        delivered = time.perf_counter()
        for path in score(operators, raw, role, ledger)[0].values():
            path_maxima(path)
        done = time.perf_counter()
        rows.append(dict(
            role=role, background=BACKGROUND, stratum=stratum, width=raw.shape[2], batch=index // len(STRATA) + 1,
            n_base=batch_size(role), n_signs=len(raw) // batch_size(role), n_paths=len(raw), n_arms=len(ARMS),
            delivery_seconds=delivered - mark, scoring_seconds=done - delivered, wall_seconds=done - mark,
            peak_rss_mib=peak_memory()))
        mark = time.perf_counter()
    return rows


def projection_rows(profile):
    """One row per planned role and stratum: its workload times the seconds per batch of its DEV reference role."""
    rows = []
    for role, n in PILOT.items():
        size = batch_size(role)
        signs, batches = BATCH_PATHS // size, -(-n // size)
        for stratum in STRATA:
            own = [row for row in profile if (row["role"], row["stratum"]) == (REFERENCE[role], stratum)]
            seconds = [row["wall_seconds"] for row in own]
            rows.append(dict(
                role=role, background=BACKGROUND, stratum=stratum, width=own[0]["width"],
                reference_role=REFERENCE[role], reference_batches=len(own), n_base=n, n_signs=signs,
                n_paths=n * signs, n_arms=len(ARMS), scored_arm_paths=n * signs * len(ARMS), batch_bases=size,
                n_batches=batches, mean_batch_seconds=float(np.mean(seconds)), slowest_batch_seconds=max(seconds),
                projected_seconds=batches * float(np.mean(seconds)), slowest_projected_seconds=batches * max(seconds),
                status="PLANNED_NOT_RUN"))
    return rows


def summary_row(setup, profile, projection):
    """Setup, projected seconds of each planned role over both strata, their total and the measured memory peak."""
    roles = {f"{role.lower()}_projected_seconds": sum(
        row["projected_seconds"] for row in projection if row["role"] == role) for role in PILOT}
    return dict(
        width=profile[0]["width"], setup_seconds=setup, **roles, total_projected_seconds=setup + sum(roles.values()),
        slowest_total_projected_seconds=setup + sum(row["slowest_projected_seconds"] for row in projection),
        planned_stratum_batches=sum(row["n_batches"] for row in projection),
        peak_rss_mib=max(row["peak_rss_mib"] for row in profile), pilot_admission="SEPARATE_DECISION")


def run_profile(seed, width, save, batches):
    """Call save(name, rows) as tables complete; return PROFILED, or CAUSALITY_VIOLATION before any timing."""
    baseline, start, ledger = peak_memory(), time.perf_counter(), []
    inputs = make_inputs(seed, width)
    setup = time.perf_counter() - start
    save("SETUP", [dict(
        background=BACKGROUND, width=width, setup_seconds=setup, import_peak_rss_mib=baseline,
        peak_rss_mib=peak_memory())])
    causality = causality_rows(inputs)
    save("CAUSALITY", causality)
    if not all(row["past_only"] for row in causality):
        return "CAUSALITY_VIOLATION"
    profile = [row for role in DEV_ROLES for row in profile_rows(inputs, role, batches, ledger)]
    projection = projection_rows(profile)
    save("PROFILE", profile)
    save("PROJECTION", projection)
    save("SUMMARY", [summary_row(setup, profile, projection)])
    save("COST", cost_rows(ledger))
    return "PROFILED"


def design_record(seed, width, batches):
    """JSON-ready plan of one profile, written before any path is drawn."""
    cells = extended_cells(width)
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DEC26_C12_K239_DEV_PROFILE", status="DEV_PROFILE_ONLY", width=width,
        initial=cells["QUARTER_X2"].name, numpy=np.__version__, batch_paths=BATCH_PATHS, batches_per_dev_role=batches,
        question="DOES THE I04 FULL-OVER-DIAGONAL USEFUL-RECALL EFFECT EXTEND WITH THE SAME ESTIMATOR AT K239",
        cell_source="K97 TEMPLATES OF ia_day_precondition_run.declared_cells; ONLY NAME AND WIDTH REPLACED",
        strata={stratum: cell.name for stratum, cell in cells.items()},
        formula=dict({name: rule for name, rule in FORMULA.items() if name != "oracle"}, diagonal=run.DIAGONAL_RULE),
        formula_source="experiments/ia_day_variance_score.py, IMPORTED UNCHANGED; DIAGONAL RULE OF I02",
        solver="DENSE NUMPY SOLVE OF EVERY C_T, AS IN R1 AND I04",
        arms={arm: run.labels(arm) for arm in ARMS},
        edges={edge: " MINUS ".join(pair) for edge, pair in run.compared(diagonal=True, oracle=False).items()},
        data=dict(
            base["data"], noise={BACKGROUND: CONVENTIONS[BACKGROUND]}, nominal_j=STRONG_J,
            j_meaning={BACKGROUND: MEANING[BACKGROUND]},
            coupling="STRATA, SIGNS AND ARMS SHARE EVERY BASE; ARMS SCORE IDENTICAL OBSERVED ROWS"),
        fit=dict(base["fit"], draws="ONE CLEAN GARCH-T7 FIT, INDEPENDENT OF EVERY MONITORED BASE"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        calibration=dict(base["calibration"], status="NOT RUN; NO CUTOFF IS FITTED ON DEV"),
        roles=dict(
            drawn=DEV_ROLES, planned=dict(PILOT), planned_unit="INDEPENDENT BASES PER STRATUM; STRATA SHARE THEM",
            reference=dict(REFERENCE), final="REFUSED BY THIS DRIVER; NO FINAL ROLE ROW IS DRAWN"),
        role_roots={role: str(root_seed(seed, width, role, "NOISE")) for role in ROLES},
        causality=dict(
            first_changed_day=run.PREFIX + 1, shift_fit_sd=SHIFT_SD, tolerance=run.TOLERANCE,
            rule="PATHS THROUGH DAY 150 AND SHRINKAGE THROUGH DAY 151 MUST NOT MOVE; OTHERWISE NOTHING IS TIMED"),
        timing=dict(
            wall="SIMULATION, RMS, MAP, THREE SCORES AND EPOCH MAXIMA OF ONE STRATUM BATCH",
            setup="THE GENERATOR DRAWS THE FIT OF ALL THREE BACKGROUNDS; ONLY GARCH-T7 IS FITTED AND SCORED",
            projection="SETUP ONCE PLUS BATCHES TIMES REFERENCE SECONDS; NO CUTOFF, FIRST-HIT OR TABLE TIME"),
        memory="LINUX VMHWM: PROCESS PEAK SO FAR, SO LATER ROWS INCLUDE EARLIER STAGES",
        reading="AN OPERATIONAL COST OBSERVATION; NO OUTCOME IS COMPUTED AND NO PILOT IS ADMITTED HERE",
        blas_threads="ONE, REQUESTED BY ENVIRONMENT BEFORE NUMPY LOADS",
        not_run=("CAL", "HOLD", "ALT", "NORM", "ORACLE_ARM", "OTHER_BACKGROUNDS", "LOW_RANK", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the DEV cost tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA C12 DEV-only cost profile of the I04 arms at K239.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--batches", type=int, default=BATCHES, help=f"full batches per DEV role, 1 to {MAX_BATCHES}")
    args = parser.parse_args(argv)
    if args.output.exists() or not 1 <= args.batches <= MAX_BATCHES:
        parser.error(f"need a new output directory and 1 to {MAX_BATCHES} batches per DEV role")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(SEED, K239, args.batches), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_profile(SEED, K239, save, args.batches)
    print(status, file=sys.stderr, flush=True)
    return int(status != "PROFILED")


if __name__ == "__main__":
    raise SystemExit(main())
