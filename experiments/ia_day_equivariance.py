"""IA-day F2: complete K20 pipelines after one fixed diagonal rescaling or one fixed rotation of their coordinates.

Units: u = x / d0 are FIT-scaled returns with mean c = m0 / d0. A frame observes T u about T c, then keeps that unit
(FROZEN_UNIT) or divides by the new FIT standard deviations (REFIT_UNIT), and refits G0 and the RMS start on its FIT.
Draws: every frame reads the same keyed paths, so target, nuisance law and exact J are those of the original frame.
Exact: the LR-JS bank reads its rows only through inner products, and Ledoit-Wolf commutes with rotations but not with
unequal scales. EXACT lists the identities that follow; every other gap is measured and never asserted.
Order: exact identities are checked on DEV_ALT, then CAL cutoffs are written before any HOLD or ALT path is drawn.
Access: arms read the rows and FIT of their frame; J is generator truth and stays offline.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import sys
from dataclasses import dataclass
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import mean_interval
from experiments.ia_day_design import (
    K20, CanonicalFit, Observed, apply_method, clean, describe, make_source, read_only, realize)
from experiments.ia_day_nuisance import (
    ANCHOR, RETAINED, STRATA, attained, declared_cells, hold_rows, joined, outcome_rows)
from experiments.ia_day_precondition import DYNAMIC, Operators, fit_operators, rms_divisors
from experiments.ia_day_precondition_run import DIAGNOSTIC_BASES, TRUTH_ACCESS, calibrate, labels, spread
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LR_FAMILIES, ONSET, WINDOWS, base_outcomes, cost_rows, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits
from experiments.pca_scale_invariant_run import IDENTITY_TOLERANCE, KERNELS, SIZES
from jepadrift.pipelines import save_fair_csv

SEED, ROTATION_SEED, SCALE_RANGE = 20261252, 0x4632, (0.25, 4.0)
(STATIC_ARM, DYNAMIC_ARM), ORIGINAL = RETAINED, "ORIGINAL"
IDENTITY, DIAGONAL, ROTATION = "IDENTITY", "DIAGONAL", "ROTATION"
FRAMES = MappingProxyType({
    ORIGINAL: (IDENTITY, False),
    "DIAGONAL_REFIT_UNIT": (DIAGONAL, True), "DIAGONAL_FROZEN_UNIT": (DIAGONAL, False),
    "ROTATION_REFIT_UNIT": (ROTATION, True), "ROTATION_FROZEN_UNIT": (ROTATION, False)})
PIPELINE, ORDER = "COMPLETE_PIPELINE", "RMS_AFTER_MAP"
MOVED_MAP, PHYSICAL_RMS, HELD_MAP, MOVED_RMS = (
    "TRANSPORTED_MAP", "PHYSICAL_BASIS_RMS_TRANSPORTED_MAP", "MOVED_BASIS_RMS_HELD_MAP",
    "MOVED_BASIS_RMS_TRANSPORTED_MAP")
EXACT = MappingProxyType({
    (PIPELINE, "DIAGONAL_REFIT_UNIT", STATIC_ARM): "THE REFITTED UNIT DIVIDES THE SCALES OUT",
    (PIPELINE, "DIAGONAL_REFIT_UNIT", DYNAMIC_ARM): "THE REFITTED UNIT DIVIDES THE SCALES OUT",
    (PIPELINE, "ROTATION_FROZEN_UNIT", STATIC_ARM): "LEDOIT_WOLF IS ROTATION EQUIVARIANT AND THE LR_JS BANK INVARIANT",
    (MOVED_MAP, DIAGONAL, STATIC_ARM): "W T^-1 T V = W V",
    (MOVED_MAP, ROTATION, STATIC_ARM): "W T^-1 T V = W V",
    (PHYSICAL_RMS, DIAGONAL, DYNAMIC_ARM): "W T^-1 T R^-1 V = W R^-1 V",
    (PHYSICAL_RMS, ROTATION, DYNAMIC_ARM): "W T^-1 T R^-1 V = W R^-1 V",
    (HELD_MAP, DIAGONAL, DYNAMIC_ARM): "COORDINATE RMS REMOVES POSITIVE SCALES WHILE ITS FLOOR IS INACTIVE"})
CHANGED = MappingProxyType({
    ("DIAGONAL_FROZEN_UNIT", STATIC_ARM): "SHRINKAGE_TARGET",
    ("DIAGONAL_FROZEN_UNIT", DYNAMIC_ARM): "MAP_UNIT_AGAINST_UNIT_FREE_ROWS",
    ("ROTATION_REFIT_UNIT", STATIC_ARM): "SHRINKAGE_TARGET",
    ("ROTATION_REFIT_UNIT", DYNAMIC_ARM): "RMS_BASIS_AND_SHRINKAGE_TARGET",
    ("ROTATION_FROZEN_UNIT", DYNAMIC_ARM): "RMS_BASIS_AND_MAP_UNIT"})


def transforms(width):
    """{name: (K, K) matrix} of the predeclared maps; none depends on the run seed, the FIT or an outcome."""
    rng = np.random.default_rng(np.random.SeedSequence([ROTATION_SEED, width]))
    Q, R = np.linalg.qr(rng.standard_normal((width, width)))
    Q = Q * np.sign(np.diag(R))
    Q[:, 0] *= np.sign(np.linalg.det(Q))
    return {IDENTITY: np.eye(width), DIAGONAL: np.diag(np.geomspace(*SCALE_RANGE, width)), ROTATION: Q}


def scaled_returns(fit, rows):
    """FIT-scaled returns u = x / d0 of canonical rows, with their reference mean m0 / d0 restored."""
    return rows + fit.center / fit.scale


@dataclass(frozen=True)
class Frame:
    """One observed coordinate system: its matrix T on FIT-scaled returns, its canonical FIT and its operators."""
    matrix: np.ndarray
    fit: CanonicalFit
    operators: Operators

    def observe(self, observed):
        """The same paths as canonical rows of this frame."""
        returns = scaled_returns(observed.fit, observed.rows)
        return Observed(read_only(self.fit.canonical(returns @ self.matrix.T)), self.fit)


def make_frame(fit, matrix, refit_unit):
    """Frame with the transported reference mean, a frozen or refitted unit and maps refitted on its own FIT rows."""
    panel = scaled_returns(fit, fit.rows) @ matrix.T
    center = matrix @ (fit.center / fit.scale)
    scale = panel.std(axis=0) if refit_unit else np.ones(len(center))
    own = CanonicalFit(*map(read_only, ((panel - center) / scale, center, scale)))
    return Frame(matrix, own, fit_operators(own))


def make_frames(fit):
    """{name: Frame} of every declared frame on one common FIT."""
    matrices = transforms(fit.rows.shape[1])
    return {name: make_frame(fit, matrices[transform], refit) for name, (transform, refit) in FRAMES.items()}


def declared_strata():
    """{stratum: cell} of the strong K20 anchor without and with its random-quarter x2 step."""
    anchor = declared_cells(K20)[ANCHOR]
    return MappingProxyType(dict(zip(STRATA, (clean(anchor), anchor))))


def score(frames, observed, role, ledger):
    """{(frame, arm): (paths, LENGTH) path} of every complete pipeline on the same observed paths."""
    paths = {}
    for name, frame in frames.items():
        own = frame.observe(observed)
        for arm in RETAINED:
            with timed(ledger, own.rows.shape[2], role, f"{name}/{arm}", len(own.rows)):
                paths[name, arm] = apply_method(partial(frame.operators.path, arm), own)
    return paths


def mechanism_paths(frame, rows):
    """{(check, change, arm): path} on original-frame rows with the map transported or held; nothing is refitted."""
    kernel, W, panel = KERNELS["RAW_LR_JS"], frame.operators.fitted["G0"].whitener, frame.fit.rows
    divisors = rms_divisors(rows, frame.operators.initial[DYNAMIC])
    matrices, paths = transforms(len(W)), {(ORDER, "NONE", DYNAMIC_ARM): kernel((rows @ W.T) / divisors)}
    for change in (DIAGONAL, ROTATION):
        T = matrices[change]
        moved, carried = rows @ T.T, W @ np.linalg.inv(T)
        own = moved / rms_divisors(moved, np.mean((panel @ T.T) ** 2, axis=0))
        paths[MOVED_MAP, change, STATIC_ARM] = kernel(moved @ carried.T)
        paths[PHYSICAL_RMS, change, DYNAMIC_ARM] = kernel((rows / divisors) @ T.T @ carried.T)
        paths[HELD_MAP, change, DYNAMIC_ARM] = kernel(own @ W.T)
        paths[MOVED_RMS, change, DYNAMIC_ARM] = kernel(own @ carried.T)
    return paths


def gap_rows(source, frames, cell, n):
    """(exact, empirical) rows of path gaps to the original frame on DEV_ALT bases; only exact rows can fail."""
    observed, _ = realize(source, cell, "DEV_ALT", range(n))
    paths = score(frames, observed, "DEV_ALT", [])
    checks = {(PIPELINE, *key): path for key, path in paths.items() if key[0] != ORIGINAL}
    checks.update(mechanism_paths(frames[ORIGINAL], frames[ORIGINAL].observe(observed).rows))
    exact, empirical = [], []
    for key, path in checks.items():
        reference = paths[ORIGINAL, key[2]]
        gap = np.abs(path - reference)
        row = dict(zip(("check", "change", "arm"), key), reference=f"{ORIGINAL}/{key[2]}", n_base=n, n_paths=len(path),
                   reference_max=float(reference.max()), max_abs_gap=float(gap.max()))
        if key in EXACT:
            exact.append(dict(row, tolerance=IDENTITY_TOLERANCE, holds=bool(gap.max() <= IDENTITY_TOLERANCE),
                              reason=EXACT[key]))
        else:
            empirical.append(dict(row, mean_abs_gap=float(gap.mean()), reading="MEASURED_GAP_NO_IDENTITY_CLAIMED"))
    return exact, empirical


def frame_rows(frames):
    """One FIT row per frame: unit, shrinkage, map condition, transported mean and RMS starting level."""
    rows = []
    for name, frame in frames.items():
        fitted = frame.operators.fitted["G0"]
        rows.append(dict(
            frame=name, transform=FRAMES[name][0], unit_refitted=FRAMES[name][1], lw_shrinkage=float(fitted.shrinkage),
            fitted_condition=float(np.linalg.cond(fitted.whitener) ** 2),
            center_norm=float(np.linalg.norm(frame.fit.center)), **spread("unit", frame.fit.scale),
            **spread("rms_start", np.sqrt(frame.operators.initial[DYNAMIC]))))
    return rows


def null_cohort(source, frames, cells, role, n, reduce, ledger):
    """{(frame, stratum, arm): reduce((frame, arm), path), bases last}; strata and frames share every base."""
    parts = {}
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        for stratum, cell in cells.items():
            observed, _ = realize(source, cell, role, bases)
            for (frame, arm), path in score(frames, observed, role, ledger).items():
                parts.setdefault((frame, stratum, arm), []).append(reduce((frame, arm), path))
    return joined(parts)


def alt_cohort(source, frames, cells, n, cuts, ledger):
    """({(frame, stratum, arm): hit days (alphas, 2 signs, n)}, {stratum: (n,) exact J of every target day})."""
    hits, energy = {}, {}
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        for stratum, cell in cells.items():
            observed, truth = realize(source, cell, "ALT", bases)
            energy.setdefault(stratum, []).append(truth.daily_j[:, ONSET - 1])
            for (frame, arm), path in score(frames, observed, "ALT", ledger).items():
                days = first_hits(path, cuts[frame, arm]).reshape(-1, 2, len(bases))
                hits.setdefault((frame, stratum, arm), []).append(days)
    return joined(hits), joined(energy)


def claim(frame, arm):
    """Whether one complete pipeline must reproduce the original path or is only compared with it."""
    return "EXACT" if (PIPELINE, frame, arm) in EXACT else "EMPIRICAL"


def framed(rows, **columns):
    """Rows of a P3 table whose cell column holds a frame, renamed and extended by constant columns."""
    return [{**{"frame" if name == "cell" else name: value for name, value in row.items()}, **columns} for row in rows]


def calibration_rows(cuts, cal):
    """One CAL row per frame, arm and alpha with both stratum cutoffs and the exceedances of the binding one."""
    return [dict(frame=frame, **labels(arm), **record, **{
        f"cal_events_{stratum.lower()}": quiet_risk(cal[frame, stratum, arm], record["cutoff"])[0]
        for stratum in STRATA}) for (frame, arm), records in cuts.items() for record in records]


def alt_rows(cells, cuts, hits, energy, risk):
    """One ALT row per stratum, frame, arm and alpha with the exact J of that stratum, common to all frames."""
    rows = []
    for stratum, cell in cells.items():
        own = {(frame, arm): hits[frame, stratum, arm] for frame, arm in cuts}
        rows += framed(
            outcome_rows(dict.fromkeys(FRAMES, cell), cuts, own, risk), stratum=stratum,
            generator_j_mean=float(energy[stratum].mean()), generator_j_access=TRUTH_ACCESS)
    return rows


def paired_rows(cuts, hits, risk):
    """Per-base frame-minus-original differences within each arm and stratum, signs averaged first."""
    null, rows = attained(risk), []
    for (frame, arm), stratum in product(cuts, STRATA):
        if frame == ORIGINAL:
            continue
        for m, record in enumerate(cuts[frame, arm]):
            alpha, column = record["nominal_alpha"], f"hold_risk_{stratum.lower()}"
            own, reference = (base_outcomes(hits[name, stratum, arm][m]) for name in (frame, ORIGINAL))
            rows += [dict(
                frame=frame, reference_frame=ORIGINAL, **labels(arm), stratum=stratum, claim=claim(frame, arm),
                changed=CHANGED.get((frame, arm), "NOTHING"), nominal_alpha=alpha, attainable=record["attainable"],
                outcome=outcome, n_base=len(values), **mean_interval(values - reference[outcome]),
                frame_hold_risk=null[frame, arm, alpha][column],
                reference_hold_risk=null[ORIGINAL, arm, alpha][column],
                comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY")
                for outcome, values in own.items()]
    return rows


def run_stress(source, cells, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) per table; a failed exact identity stops the run before any CAL path is drawn."""
    frames, ledger = make_frames(source.fit), []
    save("FRAMES", frame_rows(frames))
    exact, empirical = gap_rows(source, frames, cells["NUISANCE"], min(n_alt, DIAGNOSTIC_BASES))
    save("EXACT_IDENTITIES", exact)
    save("EMPIRICAL_GAPS", empirical)
    if broken := [row for row in exact if not row["holds"]]:
        raise RuntimeError(f"exact identities fail, so this run is an implementation error: {broken}")
    cal = null_cohort(source, frames, cells, "CAL", n_cal, lambda key, path: path_maxima(path), ledger)
    cuts = MappingProxyType({
        (frame, arm): calibrate({stratum: cal[frame, stratum, arm] for stratum in STRATA})
        for frame, arm in product(FRAMES, RETAINED)})
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = null_cohort(
        source, frames, cells, "HOLD", n_hold, lambda key, path: first_hits(path, cuts[key]), ledger)
    risk = hold_rows(cuts, hold)
    save("HOLD", framed(risk))
    hits, energy = alt_cohort(source, frames, cells, n_alt, cuts, ledger)
    save("OUTCOMES", alt_rows(cells, cuts, hits, energy, risk))
    save("PAIRED", paired_rows(cuts, hits, risk))
    save("COST", cost_rows(ledger))


def design_record(seed, cells, sizes):
    """JSON-ready plan of one run, written before any path is drawn."""
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_F2_EQUIVARIANCE_STRESS", status="EXPLORATORY", sizes=dict(sizes),
        size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS, numpy=np.__version__,
        initial=cells["NUISANCE"].name, arms={arm: labels(arm) for arm in RETAINED},
        transforms=dict(
            diagonal=dict(rule="GEOMETRIC SCALES IN COORDINATE ORDER", range=SCALE_RANGE),
            rotation=dict(rule="ONE HAAR DRAW WITH DETERMINANT ONE", seed=ROTATION_SEED),
            acts_on="FIT-SCALED RETURNS X / D0 AND THEIR MEAN M0 / D0; PREDECLARED, NOT SELECTED"),
        frames={name: dict(transform=transform, unit_refitted=refit) for name, (transform, refit) in FRAMES.items()},
        exact=[dict(check=check, change=change, arm=arm, reason=reason)
               for (check, change, arm), reason in EXACT.items()],
        empirical={f"{frame}/{arm}": changed for (frame, arm), changed in CHANGED.items()},
        identity_check=dict(role="DEV_ALT", bases=min(sizes["n_alt"], DIAGNOSTIC_BASES), tolerance=IDENTITY_TOLERANCE,
                            failure="IMPLEMENTATION ERROR; THE RUN STOPS BEFORE CAL"),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        calibration=dict(base["calibration"], strata=STRATA, scope="ONE COMPOSITE CUTOFF PER FRAME AND ARM"),
        uncertainty=dict(
            unit="INDEPENDENT KEYED BASE; SIGNS ARE AVERAGED; FRAMES, ARMS AND STRATA SHARE BASES",
            hold="WILSON 95 PER STRATUM", alt="NORMAL 95 OVER BASES", scope="CONDITIONAL ON ONE FIT AND THE CUTOFFS"),
        reading=dict(
            j="INVERTIBLE FRAMES KEEP THE EXACT J; IT DIFFERS BETWEEN STRATA, WHICH ARE NEVER CONTRASTED",
            rotation="THE NUISANCE STAYS DIAGONAL IN THE ORIGINAL COORDINATES, NOT IN THE ROTATED ONES",
            frozen_unit="THE DYNAMIC ARM ALSO DIVIDES OUT UNITS THAT THE MAP ALREADY WHITENS; NOT AN RMS-BASIS EFFECT "
                        "ALONE"),
        not_run=("K97", "WEAK_J", "EQUAL_J", "OTHER_NUISANCES", "G1_ARMS", "CROSSED_FIT"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day order and equivariance stress at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    cells = declared_strata()
    metadata = json.dumps(design_record(args.seed, cells, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_stress(make_source(args.seed, K20), cells, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
