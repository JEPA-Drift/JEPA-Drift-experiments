"""I0 offline local score-retention diagnostic on frozen E0 representations, one cell per run.

CLI: python -m experiments.masked_night_information --cell CELL --device DEVICE
     --e0-csv CSV --e0-checkpoint-dir DIR --output CSV [--smoke]
Exit status is 0 for a published table and nonzero without a table for any error. The output
parent must exist and nothing is overwritten. The table holds aggregates and digests only.

Quantity: with p0 and h from Y0, s = (Y - p0(X)) h(X) is the score at lam = 0 of the logit path
g0 + lam h, and full_information = mean(p0 (1 - p0) h^2) is the Fisher information of (X, Y).
explained_score = mean(2 s m - m^2) uses held-out predictions m of s from (Z, Y) only. Given the
fits, its expectation is E[E[s | Z, Y]^2] - E[(m - E[s | Z, Y])^2], so it is at most the
information kept by (Z, Y). Sample values can be negative and are never clipped.

Scope: the proxy is offline, since s needs the generator's p0 and h, and it is conditional on the
fitted diagnostic class: a low value can mean a poor class rather than lost information. It is not
a detection delay or an exact KL, and it must not tune an encoder, head or threshold.

Rows: DIAG replicate 0, a role that E0, R0, Y1 and Y2 never draw. Labels and folds use local
streams in seed domains 10 and 11. Every arm of a cell gets the same rows, labels and folds. The
two cells share source draws, so they are paired and not independent.

Class: for each label value, a ridge regression of s on the columns of Z, their squares and
their pairwise products, scaled on the fit rows, with a free intercept. For outer fold k, fold
k + 1 selects one of RIDGES using fits on the remaining folds. The selected ridge is then
refitted on every fold but k, and fold k is only predicted.

Controls: XY_IDENTITY sets m = s, which (X, Y) determines, so it averages s^2. CONSTANT_Z is the
plug-in A^2 / (q (1 - q)) with A = mean(p0 (1 - p0) h) and q = mean(p0), which is what Y keeps
without any feature. Both are analytic and fit nothing.

Table: CONTROL, ARM and CONTRAST rows, the last being JEPA minus reference_arm on shared rows.
normalized divides by full_information; if that is zero it is NaN and normalization_status is
ZERO_FULL_INFORMATION. An unusable arm keeps its row with a status and NaN measurements.

Standard errors: full_information and XY_IDENTITY average row terms that are independent draws
given the fixed generator design, so their SEM uses deff = 1, stated in the setup and not
estimated. Overlapping training folds can make fitted row terms and their paired differences
dependent, so explained_score_se of ARM rows and delta_se of CONTRAST rows are always NaN.
"""
import argparse
import json
import math
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_conditional_data as y0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    DIAG, NONLINEAR_SHARED, PRETRAIN, ROLES, _rng, make_world, sample_rows)
from experiments.masked_night_heads import _scaler, _standardize
from experiments.masked_night_reconstruction import JEPA, array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

N_FOLDS, DIAG_REPLICATE, MIN_LABEL_ROWS = 5, 0, 2
RIDGES = (1.0, 1e-1, 1e-2, 1e-3)
CONTROL, ARM, CONTRAST = "CONTROL", "ARM", "CONTRAST"
XY_IDENTITY, CONSTANT_Z = "XY_IDENTITY", "CONSTANT_Z"
ANALYTIC, FITTED = "OFFLINE_ANALYTIC", "OFFLINE_CONDITIONAL_ON_FITTED_CLASS"
DIAGNOSTIC_CLASS = "LABEL_SPECIFIC_QUADRATIC_RIDGE"
NORMALIZED, ZERO_FULL_INFORMATION = "NORMALIZED", "ZERO_FULL_INFORMATION"
FEATURES_NONFINITE, INCOMPLETE_LABELS = "FEATURES_NONFINITE", "INCOMPLETE_LABELS"
PREDICTIONS_NONFINITE = "PREDICTIONS_NONFINITE"
DEFF, DEFF_SCOPE = 1.0, ("full_information", "XY_IDENTITY explained_score")

_DIAG_LABEL_KEY, _FOLD_KEY = 10, 11

COLUMNS = (
    "profile", "cell", "seed", "world_id", "device", "setup_sha256", "e0_recipe_sha256",
    "e0_csv_sha256", "pretrain_sha256", "role", "replicate", "n_diag", "n_positive", "n_folds",
    "diag_x_sha256", "diag_y_sha256", "folds_sha256", "record", "arm", "reference_arm",
    "control", "scope", "dim", "state_sha256", "status", "selected_ridges", "full_information",
    "full_information_se", "explained_score", "explained_score_se", "normalized", "delta",
    "delta_se", "delta_normalized", "normalization_status")


@dataclass(frozen=True)
class Study:
    """E0 profile and DIAG row count of one run type."""
    profile: e0.Profile
    n_diag: int


PRIMARY = Study(e0.PRIMARY, 8192)
SMOKE = Study(e0.SMOKE, 256)


@dataclass(frozen=True, eq=False)
class Diag:
    """Generator-side DIAG draw: encoders get x only, and the diagnostic fits get y and score."""
    x: np.ndarray
    y: np.ndarray
    p0: np.ndarray
    h: np.ndarray

    @property
    def score(self):
        """Local score (Y - p0) h of each row."""
        return (self.y - self.p0) * self.h

    @property
    def information(self):
        """Variance p0 (1 - p0) h^2 of the score given X, per row."""
        return self.p0 * (1.0 - self.p0) * self.h ** 2


@dataclass(frozen=True, eq=False)
class CrossFit:
    """Held-out predictions and selected ridges of one arm, empty unless COMPLETE."""
    status: str
    predictions: Optional[np.ndarray] = None
    ridges: tuple = ()


def _stream(world, key):
    return _rng(world.seed, key, world.world_id, ROLES.index(DIAG), DIAG_REPLICATE)


def draw_diag(concept, n):
    """DIAG rows with null labels; p0 and h do not depend on the KL target of the concept."""
    x = sample_rows(concept.world, DIAG, n, replicate=DIAG_REPLICATE)
    p0, _ = y0.oracle_probabilities(concept, x)
    _, h = y0._features(x, concept.center, concept.scale)
    y = _stream(concept.world, _DIAG_LABEL_KEY).random(n) < p0
    return Diag(x, y.astype(np.int64), p0, h)


def assign_folds(world, n):
    """Balanced random fold of each DIAG row, independent of its features and label."""
    return _stream(world, _FOLD_KEY).permutation(n) % N_FOLDS


def explained_terms(s, m):
    """Row terms 2 s m - m^2 of the proxy, kept when negative."""
    return 2.0 * s * m - m ** 2


def constant_z_information(p0, h):
    """A^2 / (q (1 - q)), the information left when Z is constant and Y is observed."""
    a, q = (p0 * (1.0 - p0) * h).mean(), p0.mean()
    return float(a ** 2 / (q * (1.0 - q)))


def normalize(value, full):
    """(value / full, status), with ratio None when the full information is zero."""
    if full > 0.0:
        return value / full, NORMALIZED
    return None, ZERO_FULL_INFORMATION


def _design(z, fit):
    """Linear and quadratic columns of every row, scaled with the fit rows only."""
    z = _standardize(z, *_scaler(z[fit]))
    left, right = np.triu_indices(z.shape[1])
    columns = np.hstack([z, z[:, left] * z[:, right]])
    return _standardize(columns, *_scaler(columns[fit]))


def _predict(z, y, s, fit, rows, ridges):
    """(ridge, row) predictions of s from (z, y), fitted per label on the fit rows only."""
    design, out = _design(z, fit), np.empty((len(ridges), len(rows)))
    for label in (0, 1):
        own, at = fit[y[fit] == label], y[rows] == label
        center, offset = design[own].mean(axis=0), s[own].mean()
        centered, target = design[own] - center, design[rows[at]] - center
        gram = centered.T @ centered / len(own)
        moment = centered.T @ (s[own] - offset) / len(own)
        for i, ridge in enumerate(ridges):
            weights = np.linalg.solve(gram + ridge * np.eye(len(gram)), moment)
            out[i, at] = offset + target @ weights
    return out


def cross_fit(z, y, s, folds):
    """Held-out predictions of s for every row, with the ridge selected inside each fit."""
    z = np.asarray(z, dtype=np.float64)
    if z.ndim != 2 or not len(z) == len(y) == len(s) == len(folds):
        raise ValueError("features, labels, scores and folds must have one entry per row")
    if not np.array_equal(np.unique(folds), np.arange(N_FOLDS)):
        raise ValueError(f"folds must use every index below {N_FOLDS}")
    if not np.isfinite(z).all():
        return CrossFit(FEATURES_NONFINITE)
    predictions, selected = np.empty(len(z)), []
    for fold in range(N_FOLDS):
        held = np.flatnonzero(folds == fold)
        inner = np.flatnonzero(folds == (fold + 1) % N_FOLDS)
        fit = np.flatnonzero(folds != fold)
        core = np.setdiff1d(fit, inner)
        if np.bincount(y[core], minlength=2).min() < MIN_LABEL_ROWS:
            return CrossFit(INCOMPLETE_LABELS)
        trials = explained_terms(s[inner], _predict(z, y, s, core, inner, RIDGES))
        selected.append(RIDGES[int(trials.mean(axis=1).argmax())])
        predictions[held] = _predict(z, y, s, fit, held, selected[-1:])[0]
    if not np.isfinite(predictions).all():
        return CrossFit(PREDICTIONS_NONFINITE)
    return CrossFit(COMPLETE, predictions, tuple(selected))


def _sem(values):
    """SEM over row terms independent given the generator design, scaled by sqrt(DEFF)."""
    return float(math.sqrt(DEFF) * values.std(ddof=1) / math.sqrt(len(values)))


def _measured(terms, full):
    value = float(terms.mean())
    normalized, status = normalize(value, full)
    return {"explained_score": value, "normalized": normalized, "normalization_status": status}


def report(diag, fits, described):
    """CONTROL, ARM and CONTRAST rows of one cell, all on the same DIAG rows."""
    s, full = diag.score, float(diag.information.mean())
    limit = constant_z_information(diag.p0, diag.h)
    identity = explained_terms(s, s)
    normalized, status = normalize(limit, full)
    rows = [
        {"record": CONTROL, "arm": XY_IDENTITY, "scope": ANALYTIC, "status": COMPLETE,
         **_measured(identity, full), "explained_score_se": _sem(identity)},
        {"record": CONTROL, "arm": CONSTANT_Z, "scope": ANALYTIC, "status": COMPLETE,
         "explained_score": limit, "normalized": normalized, "normalization_status": status}]
    terms = {}
    for arm, fit in fits.items():
        row = {"record": ARM, "arm": arm, "control": e0.CONTROLS[arm][0], "scope": FITTED,
               **described[arm], "status": fit.status}
        if fit.status == COMPLETE:
            terms[arm] = explained_terms(s, fit.predictions)
            row.update(_measured(terms[arm], full),
                       selected_ridges="/".join(map(str, fit.ridges)))
        rows.append(row)
    for arm in r0.REFERENCES:
        row = {"record": CONTRAST, "arm": JEPA, "reference_arm": arm, "scope": FITTED,
               "status": r0.PAIR_UNUSABLE}
        if JEPA in terms and arm in terms:
            difference = terms[JEPA] - terms[arm]
            delta = float(difference.mean())
            normalized, status = normalize(delta, full)
            row.update(status=COMPLETE, delta=delta, delta_normalized=normalized,
                       normalization_status=status)
        rows.append(row)
    shared = {"full_information": full, "full_information_se": _sem(diag.information)}
    return [{**shared, **row} for row in rows]


def _represent(arm, tabled, directory, pretrain, x, device):
    """(status, features) of one verified E0 arm; a rejected arm has no features."""
    state, encode = tabled["state_sha256"].iloc[0], None
    if isinstance(state, str):
        encode = r0._restore(arm, directory, pretrain, state, device)
    rejected = tabled.loc[tabled["status"] != COMPLETE, "status"]
    if len(rejected):
        return rejected.iloc[0], None
    return COMPLETE, encode(x)


def setup_payload(study):
    """Every fixed choice of one run type, as JSON types."""
    return {**asdict(study), "seed": e0.SEED, "role": DIAG, "replicate": DIAG_REPLICATE,
            "label_key": _DIAG_LABEL_KEY, "fold_key": _FOLD_KEY, "n_folds": N_FOLDS,
            "min_label_rows": MIN_LABEL_ROWS, "ridges": RIDGES,
            "diagnostic_class": DIAGNOSTIC_CLASS, "scope": FITTED, "arms": e0.ARMS,
            "deff": DEFF, "deff_scope": DEFF_SCOPE,
            "references": r0.REFERENCES, "concept_columns": y0.COLUMNS,
            "g0_scale": y0.G0_SCALE, "design_rows": y0.DESIGN_ROWS}


def run_cell(cell, study, csv, directory, *, device):
    """Restore and diagnose every E0 arm of one cell; returns the table and setup payload."""
    device, profile = resolve_device(device), study.profile
    e0_table, manifest = r0.load_e0(csv, directory, cell, profile)
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    pretrain = sample_rows(world, PRETRAIN, profile.recipe.n_pretrain)
    pretrain_sha256 = array_sha256(pretrain)
    if pretrain_sha256 != manifest["sets"][PRETRAIN]["sha256"]:
        raise ValueError("PRETRAIN rows do not reproduce the E0 digest")
    diag = draw_diag(y0.make_concept(world, y0.KL_TARGETS[0]), study.n_diag)
    folds, fits, described = assign_folds(world, study.n_diag), {}, {}
    for arm in e0.ARMS:
        started, tabled = time.perf_counter(), e0_table[e0_table["arm"] == arm]
        described[arm] = {"dim": int(tabled["dim"].iloc[0]),
                          "state_sha256": tabled["state_sha256"].iloc[0]}
        status, z = _represent(arm, tabled, directory, pretrain, diag.x, device)
        fits[arm] = CrossFit(status) if z is None else cross_fit(z, diag.y, diag.score, folds)
        print(f"{arm} status={fits[arm].status} "
              f"seconds={time.perf_counter() - started:.1f}", flush=True)
    setup = setup_payload(study)
    identity = {
        "profile": profile.name, "cell": cell, "seed": e0.SEED, "world_id": profile.world_id,
        "device": str(device),
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        "e0_recipe_sha256": manifest["recipe_sha256"], "e0_csv_sha256": manifest["csv_sha256"],
        "pretrain_sha256": pretrain_sha256, "role": DIAG, "replicate": DIAG_REPLICATE,
        "n_diag": study.n_diag, "n_positive": int(diag.y.sum()), "n_folds": N_FOLDS,
        "diag_x_sha256": array_sha256(diag.x), "diag_y_sha256": array_sha256(diag.y),
        "folds_sha256": array_sha256(folds)}
    rows = [{**identity, **row} for row in report(diag, fits, described)]
    return pd.DataFrame(rows, columns=list(COLUMNS)), setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="I0 offline score-retention diagnostic")
    parser.add_argument("--cell", choices=e0.CELLS, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--e0-csv", type=Path, required=True, help="published E0 table")
    parser.add_argument("--e0-checkpoint-dir", type=Path, required=True,
                        help="private E0 directory of the same run")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="small run on the E0 smoke world")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run_cell(
        args.cell, SMOKE if args.smoke else PRIMARY, args.e0_csv, args.e0_checkpoint_dir,
        device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"columns={','.join(table)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
