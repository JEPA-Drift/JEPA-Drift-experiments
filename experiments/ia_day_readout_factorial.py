"""IA-day B1: frozen representation x readout factorial at K20 for one location and one covariance-only target.

Clock: days are one-based; a row is observed, available and scored on its own day. Alarms start on day 65, targets on
day 126, and nothing is reset at the onset.
Representations: IDENTITY keeps all axes; PCA and one seeded RANDOM projection keep the same smaller dimension.
Readouts: MEAN scans every retained axis for a mean change; ENERGY runs the same scan on the daily squared norm in FIT
units; DIRECTIONAL is the B0 LR-JS Page score, whose direction is estimated from strictly earlier rows.
Targets: LOC changes the mean only and SHAPE the covariance only, on the same bases and eigenvectors at equal daily KL.
Reading: every cell is reported and none is selected; LOC and SHAPE share noise, so they are dependent, never pooled.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import hashlib
import json
import math
import sys
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from experiments import ia_day_representation_bridge as bridge
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import (
    ALPHAS, K20, MATRIX, RAW_FIXED, clean, describe, generator, make_source, read_only, realize, root_seed)
from experiments.ia_day_precondition_run import TRUTH_ACCESS, spread
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, ONSET, World, base_outcomes, cost_rows, day_counts, prior_variance, timed)
from experiments.pca_info_direction_transfer import SUPPORT, mixture_scan, retained_kl, unit_targets
from experiments.pca_scale_invariant_run import SIZES
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import gaussian_latent
from jepadrift.stats.intervals import wilson

SEED, DIMENSION = 20261231, 8
SOURCE, ACCESS, NULL_CELL = "IA_DAY_B1_SYNTHETIC_K20", "SAME_DAY_CANONICAL_ROWS_AND_FROZEN_FIT", "CLEAN"
TIMING = "OBSERVED, AVAILABLE AND SCORED ON THE SAME ONE-BASED DAY"
CELL = clean(next(cell for cell in MATRIX if (cell.width, cell.target) == (K20, RAW_FIXED)))
MEAN, ENERGY, DIRECTIONAL = "MEAN", "ENERGY", "DIRECTIONAL"
READOUTS = MappingProxyType({
    MEAN: "GAUSSIAN MEAN-CHANGE MIXTURE SCAN OVER ALL RETAINED AXES, STARTS FROM DAY 65",
    ENERGY: "THE SAME SCAN ON ONE AXIS: THE DAILY SQUARED NORM CENTERED AND SCALED BY ITS FIT MEAN AND SD",
    DIRECTIONAL: "B0 RAW_LR_JS: PAGE MAXIMUM OVER WINDOWS, DIRECTION FROM STRICTLY EARLIER ROWS"})
LOC, SHAPE, SIGNS = "LOC", "SHAPE", (1, -1)
TARGETS = MappingProxyType({
    LOC: dict(endpoint="LOCATION_CHANGE", signs="PLUS SHIFT, MINUS SHIFT",
              intervention="MEAN MOVED BY +/- DELTA FROM THE ONSET, COVARIANCE UNCHANGED"),
    SHAPE: dict(endpoint="COVARIANCE_CHANGE", signs="INFLATION, DEFLATION",
                intervention="VARIANCE OF THE SUPPORT EIGENVECTORS MULTIPLIED FROM THE ONSET, MEAN UNCHANGED")})
EDGES = MappingProxyType({
    "REPRESENTATION": (("PCA", "RANDOM"), ("PCA", "IDENTITY"), ("RANDOM", "IDENTITY")),
    "READOUT": ((ENERGY, MEAN), (DIRECTIONAL, MEAN), (DIRECTIONAL, ENERGY))})


@dataclass(frozen=True, eq=False)
class Arm:
    """One frozen representation with one readout and the FIT mean and SD of its daily squared norm."""
    encoder: bridge.Encoder
    readout: str
    center: float
    scale: float

    @property
    def labels(self):
        """Identity and provenance columns."""
        record = self.encoder.record()
        return dict(
            representation=record["kind"], readout=self.readout, input_width=record["input_width"],
            retained_dimension=record["retained_dimension"], fit_variance_share=record["fit_variance_share"],
            projection_seed=record["seed"], upstream=record["upstream"], contract=record["contract"], timing=TIMING)

    def read(self, panel, ledger):
        """Scored panel; the encoder and the FIT moments are the only state and no generator truth is read."""
        cohort, suite = f"{panel.cohort.role}_{panel.cohort.cell}", f"{self.encoder.kind}_{self.readout}"
        with timed(ledger, self.encoder.dimension, cohort, suite, len(panel.values)):
            if self.readout == DIRECTIONAL:
                return bridge.score(self.encoder, panel)
            rows = self.encoder.encode(panel)
            if self.readout == ENERGY:
                rows = (np.sum(rows * rows, axis=-1, keepdims=True) - self.center) / self.scale
            world = World(0, rows.shape[2], None, prior_variance(rows.shape[2]))
            parts = [mixture_scan(world, rows[start:start + BATCH_PATHS])
                     for start in range(0, len(rows), BATCH_PATHS)]
            return bridge.Scored(self.encoder, panel, read_only(np.concatenate(parts)))


def make_platform(seed):
    """(Source, FIT Panel dated before day 1) of the clean Gaussian K20 population."""
    source = make_source(seed, K20)
    days = np.arange(1 - len(source.fit.rows), 1)
    cohort = bridge.Cohort(SOURCE, ACCESS, "FIT", NULL_CELL, ((0, 0),))
    return source, bridge.Panel(cohort, source.fit.rows[None], days, days, days)


def make_arms(fit, seed):
    """{(representation, readout): Arm}; the three readouts of a representation hold the same Encoder object."""
    encoders = (bridge.fit_encoder("IDENTITY", fit), bridge.fit_encoder("PCA", fit, DIMENSION),
                bridge.fit_encoder("RANDOM", fit, DIMENSION, seed))
    arms = {}
    for encoder in encoders:
        rows = ((fit.values - encoder.center) / encoder.scale) @ encoder.matrix
        energy = np.sum(rows * rows, axis=-1)
        for readout in READOUTS:
            arms[encoder.kind, readout] = Arm(encoder, readout, float(energy.mean()), float(energy.std()))
    return arms


def make_panel(role, cell, signs, n, rows):
    """Monitored Panel of n bases per sign with same-day availability and scoring."""
    days = np.arange(1, LENGTH + 1)
    paths = tuple((base, sign) for sign in signs for base in range(n))
    return bridge.Panel(bridge.Cohort(SOURCE, ACCESS, role, cell, paths), rows, days, days, days)


def null_panel(source, role, n):
    """CAL or HOLD Panel of n clean bases from the seed stream of that role."""
    return make_panel(role, NULL_CELL, (0,), n, realize(source, CELL, role, range(n))[0].rows)


def variance_factors(j):
    """(inflation, deflation) v that solve SUPPORT / 2 (v - 1 - log v) = j, the daily KL of after against before."""
    level = 2.0 * j / SUPPORT

    def gap(v):
        return v - 1.0 - math.log(v) - level

    return brentq(gap, 1.0, 2.0 + 2.0 * level, xtol=1e-14), brentq(gap, math.exp(-1.0 - level), 1.0, xtol=1e-14)


def target_truth(source, n):
    """(raw LOC shifts (n, K), eigenvector supports (n, K)) of the ALT bases; both targets act on one support."""
    population, key = source.population, root_seed(source.seed, source.width, "ALT", "TARGET")
    delta = math.sqrt(CELL.j) * unit_targets(key, population, "RESIDUAL", range(n))
    loading = np.abs(delta @ population.vectors / np.sqrt(population.values))
    return delta, loading > 0.5 * loading.max(axis=1, keepdims=True)


def target_panels(source, n):
    """{target: ALT Panel} on one noise draw per base; SHAPE rescales latent rows about their zero mean."""
    support = target_truth(source, n)[1]
    key = source.seed, source.width, "ALT", "NOISE"
    latent = np.stack([gaussian_latent(LENGTH, source.width, generator(*key, base)) for base in range(n)])
    signed = np.concatenate([latent, latent])
    for rows, factor in zip(np.split(signed, 2), variance_factors(CELL.j)):
        rows[:, ONSET - 1:] *= np.where(support, math.sqrt(factor), 1.0)[:, None]
    values = {LOC: realize(source, CELL, "ALT", range(n))[0].rows,
              SHAPE: source.fit.canonical(source.population.returns(signed))}
    return {target: make_panel("ALT", target, SIGNS, n, values[target]) for target in TARGETS}


def covariance_kl(before, after):
    """Exact Gaussian KL of N(0, after) against N(0, before)."""
    ratio = np.linalg.solve(before, after)
    return 0.5 * float(np.trace(ratio) - len(before) - np.linalg.slogdet(ratio)[1])


def cohort_digest(identity):
    """SHA-256 of a Panel identity: source, access, role, cell, ordered paths, input rows and clock."""
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def baseline_rows(source, arms, panels):
    """Offline analytical rows per representation, target and sign: exact retained KL, mean and energy changes.

    Moments are those of the encoded population rows with the FIT center error left out; energy drift is in null SDs.
    """
    population, rows = source.population, []
    delta, support = target_truth(source, len(panels[LOC].cohort.paths) // len(SIGNS))
    for encoder in (arms[kind, MEAN].encoder for kind in bridge.KINDS):
        A = (encoder.matrix / (encoder.scale * source.fit.scale)[:, None]).T
        before, axes = A @ population.sigma @ A.T, (A @ population.vectors) * np.sqrt(population.values)
        outer = np.einsum("bk,ik,jk->bij", support.astype(float), axes, axes)
        shift_square, unit = np.sum((delta @ A.T) ** 2, axis=1), math.sqrt(2.0) * np.linalg.norm(before)
        for sign, factor in zip(SIGNS, variance_factors(CELL.j)):
            change = (factor - 1.0) * outer
            cells = {
                LOC: (retained_kl(A, population.sigma, sign * delta.T), shift_square, shift_square),
                SHAPE: (np.array([covariance_kl(before, before + extra) for extra in change]),
                        np.zeros(len(change)), np.trace(change, axis1=1, axis2=2))}
            for target, (kept, moved, energy) in cells.items():
                rows.append(dict(
                    target=target, **TARGETS[target], sign=sign, representation=encoder.kind,
                    input_width=source.width, retained_dimension=encoder.dimension,
                    fit_variance_share=encoder.variance_share, projection_seed=encoder.seed, n_base=len(kept),
                    variance_factor=factor if target == SHAPE else 1.0, full_j=CELL.j, **spread("retained_j", kept),
                    **spread("retention", kept / CELL.j), **spread("mean_shift_square", moved),
                    **spread("energy_drift_sd", energy / unit), cohort_digest=cohort_digest(panels[target].identity),
                    timing=TIMING, access=TRUTH_ACCESS))
    return rows


def calibration_rows(arms, calibrations):
    """One CAL row per arm and nominal alpha: its own strict cutoff, shared by HOLD and by both targets."""
    rows = []
    for (key, arm), alpha in product(arms.items(), ALPHAS):
        maxima = calibrations[key].maxima[NULL_CELL]
        (cutoff, rank), n = strict_cutoff(maxima, alpha), len(maxima)
        rows.append(dict(
            **arm.labels, nominal_alpha=alpha, cutoff=cutoff, rank_k=rank, n_cal=n, attainable=rank <= n,
            cal_events=quiet_risk(maxima, cutoff)[0],
            cohort_digest=cohort_digest(calibrations[key].identities[NULL_CELL])))
    return rows


def evaluate(arms, calibrations, panel, ledger):
    """{(representation, readout, alpha): bridge Outcome} of one HOLD or ALT Panel, every cell on the same rows."""
    outcomes = {}
    for key, arm in arms.items():
        scored = arm.read(panel, ledger)
        outcomes.update({(*key, alpha): bridge.evaluate(calibrations[key], scored, alpha) for alpha in ALPHAS})
    return outcomes


def cell_labels(arms, key, outcome):
    """Identity, cutoff and cohort columns shared by the HOLD and ALT tables."""
    cutoff = outcome.cutoffs[outcome.binding]
    return dict(**arms[key[:2]].labels, nominal_alpha=outcome.alpha, cutoff=cutoff, attainable=math.isfinite(cutoff),
                cohort_digest=cohort_digest(outcome.identity))


def hold_rows(arms, outcomes):
    """One HOLD row per cell: attained epoch risk over days 65..375 with its Wilson interval."""
    rows = []
    for key, outcome in outcomes.items():
        events, n = int((outcome.days > 0).sum()), len(outcome.days)
        lower, upper = wilson(events, n)
        rows.append(dict(**cell_labels(arms, key, outcome), n_hold=n, events=events, risk=events / n,
                         wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(outcome.days)[0])))
    return rows


def target_rows(arms, outcomes, target, risk):
    """One ALT row per cell of a single target; intervals are over bases after averaging both signs."""
    null = {(row["representation"], row["readout"], row["nominal_alpha"]): row["risk"] for row in risk}
    rows = []
    for key, outcome in outcomes.items():
        days = outcome.days.reshape(len(SIGNS), -1)
        category = endpoint(days)[0]
        useful = (category == "USEFUL").mean(axis=1)
        rows.append(dict(
            target=target, **TARGETS[target], **cell_labels(arms, key, outcome), declared_j=CELL.j,
            hold_risk=null[key], n_base=days.shape[1], n_paths=days.size, **day_counts(category),
            **{f"{name.lower()}_{stat}": value for name, values in base_outcomes(days).items()
               for stat, value in mean_interval(values).items()},
            recall_first_sign=float(useful[0]), recall_second_sign=float(useful[1])))
    return rows


def paired_rows(outcomes):
    """Arm-minus-reference rows on one Panel: one factor changes at a time and unequal dimensions are declared."""
    rows = []
    for alpha, (factor, pairs) in product(ALPHAS, EDGES.items()):
        fixed = READOUTS if factor == "REPRESENTATION" else bridge.KINDS
        for level, pair in product(fixed, pairs):
            keys = [(name, level) if factor == "REPRESENTATION" else (level, name) for name in pair]
            arm, reference = (outcomes[(*key, alpha)] for key in keys)
            row = bridge.pair(arm, reference, same_dimension=factor == "READOUT" or "IDENTITY" not in pair)
            sides = {}
            for side, key in zip(("arm", "reference"), keys):
                record = row.pop(side)
                sides.update({f"{side}_representation": key[0], f"{side}_readout": key[1],
                              f"{side}_dimension": record["retained_dimension"]})
            rows.append(dict(factor=factor, **sides, **row, cohort_digest=cohort_digest(arm.identity)))
    return rows


def run_factorial(seed, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) per table; cutoffs are saved before any HOLD or ALT row is drawn."""
    (source, fit), ledger = make_platform(seed), []
    arms, cal = make_arms(fit, seed), null_panel(source, "CAL", n_cal)
    calibrations = {key: bridge.calibrate([arm.read(cal, ledger)]) for key, arm in arms.items()}
    save("CALIBRATION", calibration_rows(arms, calibrations))
    hold = evaluate(arms, calibrations, null_panel(source, "HOLD", n_hold), ledger)
    risk = hold_rows(arms, hold)
    save("HOLD", risk)
    save("PAIRED_HOLD", paired_rows(hold))
    panels = target_panels(source, n_alt)
    save("BASELINE", baseline_rows(source, arms, panels))
    for target, panel in panels.items():
        outcomes = evaluate(arms, calibrations, panel, ledger)
        save(target, target_rows(arms, outcomes, target, risk))
        save(f"PAIRED_{target}", paired_rows(outcomes))
    save("COST", cost_rows(ledger))


def design_record(seed, sizes):
    """JSON-ready plan of one run, written before CAL."""
    base = describe(seed, (CELL,))
    return dict(
        stage="IA_DAY_B1_READOUT_FACTORIAL", status="EXPLORATORY", seed=seed, sizes=dict(sizes),
        numpy=np.__version__, **{name: base[name] for name in ("key", "data", "fit", "clock", "cells")},
        representations=dict(
            kinds=bridge.KINDS, input_width=K20, retained_dimensions=(K20, DIMENSION, DIMENSION),
            random="ONE PROJECTION SEEDED BY THE RUN SEED; RESULTS ARE CONDITIONAL ON IT AND ON ONE FIT DRAW"),
        readouts=dict(READOUTS),
        readout_limit="MEAN AND ENERGY SHARE ONE SCAN; DIRECTIONAL ALSO CHANGES THE ACCUMULATOR",
        targets=dict(
            TARGETS, daily_j=CELL.j, kl="GAUSSIAN, AFTER THE CHANGE AGAINST BEFORE",
            support=f"{SUPPORT} RANDOM RESIDUAL EIGENVECTORS PER BASE, COMMON TO BOTH TARGETS",
            variance_factors=variance_factors(CELL.j),
            coupling="LOC AND SHAPE SHARE ALT NOISE AND ARE DEPENDENT; SEPARATE TABLES, NEVER POOLED"),
        calibration=dict(
            alphas=ALPHAS, null=NULL_CELL, sharing="THE SAME CUTOFF SERVES HOLD, LOC AND SHAPE",
            rule="STRICT CUTOFF OF CAL EPOCH MAXIMA, ONE PER REPRESENTATION AND READOUT"),
        selection="NONE: NO DEV STAGE, RANKING OR CHOICE; EVERY CELL IS REPORTED",
        provenance=dict(
            source=SOURCE, access=ACCESS, timing=TIMING, upstream=bridge.INPUT, contract=bridge.INPUT_CONTRACT,
            join="COMPARE ONLY ROWS WITH THE SAME COHORT_DIGEST, CAL COHORT AND NOMINAL ALPHA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day representation x readout factorial at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_factorial(args.seed, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
