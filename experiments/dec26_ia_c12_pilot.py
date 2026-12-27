"""December 27 IA C12 pilot: the I04 full-over-diagonal question at K239, once, at the profiled selection.

Question: does the useful-recall gain of shrunk-full over diagonal R1 at K97 survive the covariance cost of K239?
Reuse: inputs and scores come from the C12 profiler; batches, cutoffs, first hits, risk and pairing come from I04.
Gate: the command first reads the verified DEV profile and refuses any changed file or design field.
Roles: CAL fits the strict composite cutoffs, HOLD reads the attained risk, then ALT reads the paired outcomes.
Access: the generator law simulates rows and is dropped before any score; there is no oracle arm.
Reading: a working score at common nominal levels beside its attained HOLD risk; J is a Gaussian reference.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from types import MappingProxyType

import pandas as pd

from experiments import dec26_ia_c12 as c12
from experiments import dec26_ia_i01 as run
from experiments.audit_shape_runner import endpoint
from experiments.ia_day_nuisance import joined
from experiments.pca_info_direction_run import cost_rows, day_counts, path_maxima, timed
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.pipelines import save_fair_csv

SIGNS, EXTERNAL_LIMIT = ("PLUS", "MINUS"), 2400
PROFILE_SHA256 = MappingProxyType({
    "CAUSALITY.csv": "99c5773f33c6747d42bf1cfbf67f2c46869f6546f2c39d5047fedb1709c6d19d",
    "COST.csv": "b2570c1d0549e4205c0b5323570549b2a05911cf98209f0714a2613608b793a8",
    "PROFILE.csv": "11bfc81c0bc9e5055a8bdcd0e6464ce48ab507a8c5ffeb3908c25fd78b7a5189",
    "PROJECTION.csv": "ab8c524d310a859eac0bade89007054c55814e6cf7ba42fbaace595b210e0241",
    "SETUP.csv": "8954bf521bc753856d012d69ca6eb45e8ed82c4b44a7d2be6c59b040ba797ee7",
    "SUMMARY.csv": "e075b36e53715b4232bdaf4e0fd35452e83f319527b92d32e422f8ff1e675f45",
    "DESIGN.json": "e88dc872a33fc1a1eb192f8c427aa3778c4fabfed747fd5ee727f1a1d763dfdd"})
SOURCES = (
    "experiments.dec26_ia_c12", "experiments.dec26_ia_i01", "experiments.ia_day_variance_score",
    "experiments.ia_day_precondition", "experiments.ia_day_precondition_run", "experiments.ia_day_design",
    "experiments.ia_day_tail_transport", "experiments.ia_day_score_risk", "experiments.pca_info_direction",
    "experiments.pca_info_direction_run", "experiments.pca_info_direction_transfer",
    "experiments.pca_scale_invariant", "experiments.pca_scale_invariant_run", "experiments.pca_ia_continuous",
    "experiments.audit_shape_runner", "jepadrift.sim")


def sha256(path):
    """Hexadecimal SHA-256 of one file."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_profile(directory):
    """Lineage of the expected DEV profile; a ValueError names every changed file or design field."""
    found = {name: sha256(directory / name) for name in PROFILE_SHA256}
    changed = [name for name, digest in found.items() if digest != PROFILE_SHA256[name]]
    if changed:
        raise ValueError(f"not the verified C12 DEV profile, changed files: {', '.join(changed)}")
    recorded = json.loads((directory / "DESIGN.json").read_text(encoding="utf-8"))
    current = json.loads(json.dumps(c12.design_record(c12.SEED, c12.K239, recorded["batches_per_dev_role"])))
    differing = [name for name in sorted({*recorded, *current}) if recorded.get(name) != current.get(name)]
    if differing:
        raise ValueError(f"the current design differs from the profiled one in: {', '.join(differing)}")
    summary = pd.read_csv(directory / "SUMMARY.csv", float_precision="round_trip").iloc[0]
    return dict(
        directory=directory.resolve().name, stage=recorded["stage"], sha256=found,
        design="EVERY RECORDED FIELD EQUALS THE CURRENT C12 PROFILE DESIGN",
        slowest_projected_seconds=float(summary["slowest_total_projected_seconds"]),
        peak_rss_mib=float(summary["peak_rss_mib"]))


def cohort(inputs, role, n, reduce, ledger):
    """{(background, stratum, arm): reduce((background, arm), path), bases last}; no law reaches a score."""
    parts = {}
    for (background, stratum), operators, raw, _ in run.deliveries(inputs, role, n):
        for arm, path in c12.score(operators, raw, role, ledger)[0].items():
            parts.setdefault((background, stratum, arm), []).append(reduce((background, arm), path))
    return joined(parts)


def signed_rows(cuts, hits):
    """One ALT row per stratum, arm, alpha and sign: first-hit counts, pre-alarm and useful shares, capped loss."""
    rows = []
    for (background, stratum, arm), blocks in hits.items():
        for record, block in zip(cuts[background, arm], blocks):
            for sign, days in zip(SIGNS, block):
                category, loss = endpoint(days)
                rows.append(dict(
                    background=background, stratum=stratum, **run.labels(arm),
                    **{name: record[name] for name in run.CUT}, sign=sign, n_base=len(days), **day_counts(category),
                    prealarm_share=float((category == "PRE_ONSET").mean()),
                    useful_share=float((category == "USEFUL").mean()), mean_capped_loss=float(loss.mean())))
    return rows


def require_hold_roster(cuts, risk):
    """Raise a ValueError naming each missing, duplicated or unexpected key of the expected HOLD roster."""
    expected = {(background, stratum, arm, record["nominal_alpha"])
                for (background, arm), records in cuts.items() for record in records for stratum in c12.STRATA}
    found = Counter((row["background"], row["stratum"], row["arm"], row["nominal_alpha"]) for row in risk)
    faults = dict(
        missing=expected - set(found), duplicated={key for key, count in found.items() if count > 1},
        unexpected=set(found) - expected)
    if any(faults.values()):
        named = "; ".join(f"{fault}: {', '.join(map(str, sorted(keys)))}" for fault, keys in faults.items() if keys)
        raise ValueError(f"HOLD risk table is not one row per frozen cut and stratum, no ALT row drawn; {named}")


def run_pilot(seed, width, save, sizes):
    """Call save(name, rows) as tables complete: cutoffs before any HOLD row, a full HOLD table before any ALT row."""
    start, ledger, stages = time.perf_counter(), [], []

    def close(stage):
        stages.append(dict(
            stage=stage, width=width, elapsed_seconds=time.perf_counter() - start, peak_rss_mib=c12.peak_memory()))

    def scored(role, reduce):
        with timed(ledger, width, role, "ALL_ARMS_WALL", run.path_count(role, sizes[role], (c12.BACKGROUND,))):
            values = cohort(inputs, role, sizes[role], reduce, ledger)
        close(role)
        return values

    inputs = c12.make_inputs(seed, width)
    close("SETUP")
    cal = scored("CAL", lambda key, path: path_maxima(path))
    cuts = run.frozen_cuts(cal)
    save("CALIBRATION", run.calibration_rows(cuts, cal))
    hold = scored("HOLD", lambda key, path: first_hits(path, cuts[key]))
    risk = run.hold_rows(cuts, hold)
    save("HOLD", risk)
    require_hold_roster(cuts, risk)
    hits = scored("ALT", lambda key, path: first_hits(path, cuts[key]).reshape(len(cuts[key]), len(SIGNS), -1))
    save("OUTCOMES", run.outcome_rows(cuts, hits, risk))
    save("SIGNED", signed_rows(cuts, hits))
    save("PAIRED", run.paired_rows(cuts, hold, hits, risk, run.compared(diagonal=True, oracle=False)))
    save("COST", cost_rows(ledger))
    save("RESOURCES", stages)


def design_record(lineage):
    """JSON-ready plan of the locked pilot, written before any path is drawn."""
    record = c12.design_record(c12.SEED, c12.K239, c12.BATCHES)
    del record["batches_per_dev_role"]
    return dict(
        record, stage="IA_DEC27_C12_K239_SELECTED_PILOT", status="EXPLORATORY", sizes=dict(c12.PILOT),
        external_limit=dict(seconds=EXTERNAL_LIMIT, enforcement="SYSTEMD UNIT OF THE LAUNCHER, NOT THIS DRIVER"),
        profile=lineage,
        score_pin=dict(
            rule="SHA-256 OF THE SOURCE FILES LOADED BY THIS PROCESS; THE DEV PROFILE RECORDED NONE TO COMPARE",
            driver=sha256(__file__), sources={name: sha256(sys.modules[name].__file__) for name in SOURCES}),
        selection=dict(
            source="GARCH-T7 AND THREE ARMS OF I04 AT K97; WIDTH AND SIZES OF THE C12 DEV PROFILE",
            order="FIXED BEFORE ANY CAL, HOLD OR ALT ROW OF THIS ROOT SEED"),
        calibration=dict(
            alphas=record["calibration"]["alphas"], rule=record["calibration"]["rule"],
            backgrounds=(c12.BACKGROUND,), strata=c12.STRATA,
            scope="ONE CUTOFF PER ARM AND ALPHA: THE LARGER OF ITS CLEAN AND QUARTER_X2 CAL CUTOFFS",
            access="BACKGROUND FAMILY ASSUMED KNOWN; NUISANCE STRATUM NEVER GIVEN TO A MONITOR",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        causality=dict(record["causality"], source="CHECKED IN THE VERIFIED DEV PROFILE; NOT REPEATED HERE"),
        roles=dict(
            order=tuple(c12.PILOT), unit="INDEPENDENT BASES, SHARED BY BOTH STRATA; AN ALT BASE HAS TWO SIGNS",
            calibration="CAL", null="HOLD", alternative="ALT",
            choices="ONLY CAL SETS CUTOFFS; HOLD AND ALT SET NO CUTOFF, WEIGHT, SIZE OR STRUCTURE"),
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS; ARMS AND STRATA SHARE BASES", hold="WILSON 95, POINTWISE",
            alt="NORMAL 95 OVER BASES", paired="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        timing="ARM ROWS TIME KERNELS ONLY; WALL ROWS INCLUDE SIMULATION, RMS, MAP AND MAXIMA OR FIRST HITS",
        memory="LINUX VMHWM AT THE END OF EACH STAGE: PROCESS PEAK SO FAR",
        reading=dict(
            level="ONE COMMON NOMINAL LEVEL BESIDE THE ATTAINED HOLD RISKS; RISKS ARE NOT EQUATED",
            score="A WORKING SCORE: NO T7 LIKELIHOOD, E-PROCESS OR ARL STATEMENT; J IS A GAUSSIAN REFERENCE",
            contrast="VARIANCE_MINUS_DIAGONAL IS REPORTED WHATEVER ITS SIGN OR WIDTH"),
        not_run=("NORM", "ORACLE_ARM", "OTHER_BACKGROUNDS", "LOW_RANK", "OTHER_SIZES", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: verify the DEV profile, write the plan, then the tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA C12 pilot of the three I04 arms at K239, locked to its profile.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True, help="directory of the verified C12 K239 DEV profile")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("need a new output directory")
    try:
        lineage = verify_profile(args.profile)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    metadata = json.dumps(design_record(lineage), indent=2, sort_keys=True)
    args.output.mkdir(parents=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_pilot(c12.SEED, c12.K239, save, dict(c12.PILOT))
    print("COMPLETE", file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
