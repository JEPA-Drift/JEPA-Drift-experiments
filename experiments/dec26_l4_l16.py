"""L16 recovery of the generator factors from six frozen views of one linear world.

CLI: python -m experiments.dec26_l4_l16 --checkpoint-dir DIR --source-csv CSV --device cuda:0
     --output CSV
Exit status is 0 for a published table, even when a probe failed, so read the status column. Any
identity, digest or projection mismatch raises before a DIAG row is drawn. No encoder is trained
or selected, nothing is overwritten, and the table holds aggregates and digests only.

Targets: SHARED_0 to SHARED_3 are the latent factors. PRIVATE_0 to PRIVATE_15 are the source
columns 48 to 63 divided by PRIVATE_SD. All 20 are independent with mean 0 and variance 1.

Access: encoders read X, and a sealed probe reads only its frozen view. The generator supplies
the targets to the probe fit on FIT rows and to the scorer on ASSESS rows. The probes are offline
diagnostics and must not become a deployed encoder, head or detector.

Splits: FIT is DIAG replicate 81000 and ASSESS is DIAG replicate 81001. All views and rungs use
the same rows and targets. Every probe is sealed before ASSESS is drawn.

Rungs: LINEAR is a ridge fit on the view columns, standardized with FIT rows. SQUARES appends the
square of each standardized column and standardizes that basis with FIT rows. It has no cross
products. The intercept is free, RIDGE is fixed and one solve fits all 20 targets.

Metrics: squared_error is the ASSESS mean of (prediction - target)^2, and recovery is 1 minus it.
The reference is the generator variance of 1, not a sample variance, and negative values are
kept. Both have the standard error squared_error_se. FAMILY rows average the coordinates of a
family within each row first. CONTRAST rows are SQUARES minus LINEAR recovery, paired by row.

Control: CONDITIONAL_MEAN is E[target | X] from the generator covariance and loadings. Its
squared_error is measured on ASSESS rows and checks the formula and the scorer. Its
population_squared_error is the exact expected risk, which no ASSESS row enters. It is the lowest
expected risk of any predictor that reads X, but a sample mean can fall on either side of it.

Reading: the targets are orthonormal, so the population recoveries of a linear probe on d columns
sum to at most d over the 20 targets, and those of SQUARES to at most 2 d. A width-8 view cannot
recover every target linearly. RAW has 64 columns and is a dimension-unmatched control.

Standard errors: ASSESS rows are independent given the probes, so the SEM uses design effect 1,
stated and not estimated. It is conditional on one world, the encoders and the fitted probes.
Rows of the table share ASSESS draws and are dependent.
"""
import argparse
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l15 as l15
from experiments import masked_night_information as i0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    DIAG, N_FACTORS, PRIVATE_COLUMNS, PRIVATE_DIM, PRIVATE_SD, _draw_source, _integer, make_world,
    sample_rows, source_covariance)
from experiments.masked_night_heads import _frozen, _scaler, _standardize
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

FIT_REPLICATE, ASSESS_REPLICATE, RIDGE = 81000, 81001, 0.001
LINEAR, SQUARES = "LINEAR", "SQUARES"
RUNGS, VIEWS = (LINEAR, SQUARES), l15.VIEWS
COORDINATE, FAMILY = "COORDINATE", "FAMILY"
KEY = ("level", "family", "target")
FAMILIES = {"SHARED": N_FACTORS, "PRIVATE": PRIVATE_DIM}
N_TARGETS = sum(FAMILIES.values())
CONDITIONAL_MEAN, DESIGN = "CONDITIONAL_MEAN", "FACTOR_RECOVERY"
ASSESS_FEATURES_NONFINITE = "ASSESS_FEATURES_NONFINITE"
SPLIT = ("replicate", "n_rows", "x_sha256", "target_sha256")
COLUMNS = (
    "source", "protocol", "scope", "design", "profile", "cell", "seed", "world_id", "init_id",
    "device", "setup_sha256", "recipe_sha256", "source_csv_sha256", "manifest_sha256",
    "n_pretrain", "pretrain_sha256", "n_pre_dev", "pre_dev_sha256", "loadings_sha256", "role",
    *(f"{split}_{name}" for split in ("fit", "assess") for name in SPLIT), "record", "arm",
    "readout", "width", "dim_matched", "rank", "control", "encoder_fit_role", "readout_fit_role",
    "state_sha256", "normalizer_sha256", "fitted_pretrain_sha256", "initial_encoder_sha256",
    "readout_sha256", "checkpoint_epoch", "updates", "budget_updates", "access", "rung",
    "reference_rung", "ridge", "feature_width", "active_width", "n_coefficients", "probe_sha256",
    "status", *KEY, "squared_error", "squared_error_se", "recovery", "population_squared_error",
    "population_recovery", "delta_recovery", "delta_recovery_se", "deff")


@dataclass(frozen=True)
class Study:
    """L12 source identity and the row count of each split."""
    source: l12.Study
    n_fit: int
    n_assess: int


PRIMARY = Study(l12.PRIMARY, 8192, 8192)


class Split(NamedTuple):
    """Observed rows (n, 64) and generator-side targets (n, 20) of one DIAG replicate."""
    x: np.ndarray
    targets: np.ndarray


@dataclass(frozen=True, eq=False)
class Probe:
    """One sealed rung: read-only FIT scalers, bias (20,) and weights (columns, 20)."""
    rung: str
    input_dim: int
    status: str
    scalers: tuple = ()
    coefficients: tuple = ()

    @property
    def fields(self):
        """Table fields of the rung; the declared counts stay visible after a failed fit."""
        width = self.input_dim * (1 + RUNGS.index(self.rung))
        found = {"rung": self.rung, "ridge": RIDGE, "feature_width": width,
                 "n_coefficients": (width + 1) * N_TARGETS}
        if self.status == COMPLETE:
            arrays = [array for pair in (*self.scalers, self.coefficients) for array in pair]
            found["active_width"] = int((self.scalers[-1][1] > 0.0).sum())
            found["probe_sha256"] = e0._sha256("".join(map(array_sha256, arrays)).encode())
        return found


def draw_split(world, replicate, n):
    """DIAG rows of one replicate with the factors and private innovations behind them."""
    n = _integer("n", n, 2, 2 ** 32)
    x = sample_rows(world, DIAG, n, replicate=replicate)
    latent, source = _draw_source(world, DIAG, n, replicate)
    if not np.array_equal(x, source):
        raise ValueError("observed rows are not the linear source of the same draw")
    private = source[:, list(PRIVATE_COLUMNS)] / PRIVATE_SD
    return Split(x, _frozen(np.hstack([latent, private])))


def split_fields(name, replicate, split):
    """Replicate, size and digests of one split, as columns with its name."""
    values = replicate, len(split.x), array_sha256(split.x), array_sha256(split.targets)
    return {f"{name}_{field}": value for field, value in zip(SPLIT, values)}


def _with_squares(z):
    with np.errstate(over="ignore", invalid="ignore"):
        return np.hstack([z, z * z])


def _design(z, rung, scalers=None):
    """(columns, scalers) of one rung; scaling is fitted on z only when scalers is None."""
    used = []
    for expand in (np.asarray, _with_squares)[:1 + RUNGS.index(rung)]:
        columns = expand(z)
        used.append(_scaler(columns) if scalers is None else scalers[len(used)])
        z = _standardize(columns, *used[-1])
    return z, tuple(used)


def _features(z):
    z = np.asarray(z, dtype=np.float64)
    if z.ndim != 2 or 0 in z.shape:
        raise ValueError(f"features must be a nonempty matrix, got shape {z.shape}")
    return z


def fit_probe(z, targets, rung):
    """Sealed Probe from FIT features (n, d) and targets (n, 20); failures keep a status.

    Minimizes mean squared error + RIDGE |weights|^2 per target, with a free bias.
    """
    if rung not in RUNGS:
        raise ValueError(f"unknown rung {rung!r}, expected one of {RUNGS}")
    z, targets = _features(z), np.asarray(targets, dtype=np.float64)
    if targets.shape != (len(z), N_TARGETS) or not np.isfinite(targets).all():
        raise ValueError(f"targets must be finite with shape ({len(z)}, {N_TARGETS})")
    dim = z.shape[1]
    if not np.isfinite(z).all():
        return Probe(rung, dim, i0.FEATURES_NONFINITE)
    try:
        design, scalers = _design(z, rung)
    except ValueError:
        return Probe(rung, dim, l15.SCALING_NONFINITE)
    center, offset = design.mean(axis=0), targets.mean(axis=0)
    centered = design - center
    gram = centered.T @ centered / len(centered)
    moment = centered.T @ (targets - offset) / len(centered)
    try:
        weights = np.linalg.solve(gram + RIDGE * np.eye(len(gram)), moment)
    except np.linalg.LinAlgError:
        return Probe(rung, dim, l15.SOLVE_FAILED)
    bias = offset - center @ weights
    if not (np.isfinite(weights).all() and np.isfinite(bias).all()):
        return Probe(rung, dim, l15.WEIGHTS_NONFINITE)
    return Probe(rung, dim, COMPLETE, scalers, (_frozen(bias), _frozen(weights)))


def predict(probe, z):
    """(status, predictions (n, 20) or None) of one sealed probe from frozen features only."""
    z = _features(z)
    if z.shape[1] != probe.input_dim:
        raise ValueError(f"expected {probe.input_dim} feature columns, got {z.shape[1]}")
    if probe.status != COMPLETE:
        return probe.status, None
    if not np.isfinite(z).all():
        return ASSESS_FEATURES_NONFINITE, None
    try:
        design, _ = _design(z, probe.rung, probe.scalers)
    except ValueError:
        return i0.PREDICTIONS_NONFINITE, None
    bias, weights = probe.coefficients
    with np.errstate(over="ignore", invalid="ignore"):
        found = bias + design @ weights
        usable = np.isfinite(found * found).all()
    return (COMPLETE, found) if usable else (i0.PREDICTIONS_NONFINITE, None)


def fit_views(features, targets):
    """{view: {rung: sealed Probe}} of every view on the same FIT targets."""
    return {key: {rung: fit_probe(z, targets, rung) for rung in RUNGS}
            for key, z in features.items()}


def conditional_mean(world, x):
    """Generator-only E[targets | x] (n, 20) and its exact expected squared errors (20,)."""
    weights = np.linalg.solve(source_covariance(world), world.loadings)
    private = x[:, list(PRIVATE_COLUMNS)] / PRIVATE_SD
    risk = 1.0 - (world.loadings * weights).sum(axis=0)
    return np.hstack([x @ weights, private]), np.append(risk, np.zeros(PRIVATE_DIM))


def by_target(errors):
    """{(level, family, target): (n,) terms} of (n, 20) errors, averaging a family by row."""
    found, start = {}, 0
    for family, size in FAMILIES.items():
        own = errors[:, start:start + size]
        found.update({(COORDINATE, family, f"{family}_{i}"): own[:, i] for i in range(size)})
        found[FAMILY, family, f"{family}_MEAN"] = own.mean(axis=1)
        start += size
    return found


TARGETS = tuple(by_target(np.zeros((1, N_TARGETS))))


def _mean_sem(terms):
    return float(terms.mean()), float(terms.std(ddof=1) * math.sqrt(i0.DEFF / len(terms)))


def target_rows(base, errors=None):
    """One row per coordinate and family, without measurements if errors is None."""
    rows, terms = [], {} if errors is None else by_target(errors)
    for key in TARGETS:
        row = {**base, **dict(zip(KEY, key))}
        if key in terms:
            error, sem = _mean_sem(terms[key])
            row.update(squared_error=error, squared_error_se=sem, recovery=1.0 - error)
        rows.append(row)
    return rows


def control_rows(world, split):
    """CONDITIONAL_MEAN rows: the measured error beside the exact expected risk."""
    predictions, risk = conditional_mean(world, split.x)
    rows = target_rows({"record": i0.CONTROL, "arm": CONDITIONAL_MEAN, "access": i0.ANALYTIC,
                        "status": COMPLETE}, (predictions - split.targets) ** 2)
    for row, value in zip(rows, by_target(risk[None]).values()):
        row.update(population_squared_error=float(value[0]),
                   population_recovery=1.0 - float(value[0]))
    return rows


def contrast_rows(view, errors):
    """SQUARES minus LINEAR family recovery of one view, paired over ASSESS rows."""
    terms, rows = {rung: by_target(found) for rung, found in errors.items()}, []
    for key in TARGETS:
        if key[0] != FAMILY:
            continue
        row = {"record": i0.CONTRAST, **view, "rung": SQUARES, "reference_rung": LINEAR,
               **dict(zip(KEY, key)), "status": r0.PAIR_UNUSABLE}
        if len(terms) == len(RUNGS):
            delta, sem = _mean_sem(terms[LINEAR][key] - terms[SQUARES][key])
            row.update(status=COMPLETE, delta_recovery=delta, delta_recovery_se=sem)
        rows.append(row)
    return rows


def report(targets, sealed, features, fields):
    """PROBE and CONTRAST rows of sealed probes, all on the same ASSESS rows."""
    rows = []
    for key, probes in sealed.items():
        errors, view = {}, {**fields[key], "access": i0.FITTED}
        for rung, probe in probes.items():
            status, predictions = predict(probe, features[key])
            if predictions is not None:
                errors[rung] = (predictions - targets) ** 2
            base = {"record": l15.PROBE, **view, **probe.fields, "status": status}
            rows.extend(target_rows(base, errors.get(rung)))
        rows.extend(contrast_rows(view, errors))
    return rows


def setup_payload(study):
    """Every fixed choice of one run, as JSON types."""
    return {**asdict(study), "cell": l12.CELL, "role": DIAG, "fit_replicate": FIT_REPLICATE,
            "assess_replicate": ASSESS_REPLICATE, "views": VIEWS, "rungs": RUNGS, "ridge": RIDGE,
            "families": FAMILIES, "private_sd": PRIVATE_SD, "control": CONDITIONAL_MEAN,
            "deff": i0.DEFF}


def run(study, source_csv, directory, *, device):
    """Freeze views, seal probes on FIT, then score ASSESS; returns the table and setup."""
    device, source = resolve_device(device), study.source
    l12._match("device", str(device), source.device)
    families, provenance = l12.freeze_families(source, source_csv, directory, device)
    views = {key: view.fields for family in families for key, view in family.views.items()}
    world = make_world(e0.SEED, source.screen.profile.world_id)
    fit = draw_split(world, FIT_REPLICATE, study.n_fit)
    sealed = fit_views(l15.represent(families, fit.x), fit.targets)
    print(f"sealed views={len(sealed)} rungs={len(RUNGS)}", flush=True)
    held = draw_split(world, ASSESS_REPLICATE, study.n_assess)
    rows = [*control_rows(world, held),
            *report(held.targets, sealed, l15.represent(families, held.x), views)]
    setup = setup_payload(study)
    shared = {
        **provenance, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
        "scope": l03.PILOT_MECHANISTIC, "design": DESIGN, "role": DIAG, "deff": i0.DEFF,
        "loadings_sha256": array_sha256(world.loadings),
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        **split_fields("fit", FIT_REPLICATE, fit),
        **split_fields("assess", ASSESS_REPLICATE, held)}
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L16 observed factor recovery")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="private L13 directory with the four fitted states")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run(PRIMARY, args.source_csv, args.checkpoint_dir, device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
