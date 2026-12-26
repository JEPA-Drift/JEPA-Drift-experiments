"""L15 capacity ladder of offline score probes on six frozen views of one linear world.

CLI: python -m experiments.dec26_l4_l15 --checkpoint-dir DIR --source-csv CSV --device cuda:0
     --output CSV
Exit status is 0 for a published table, even when a rung failed, so read the status column. Any
identity, digest or projection mismatch raises before a DIAG row is drawn. No encoder is trained
or selected, nothing is overwritten, and the table holds aggregates and digests only.

Quantity: s = (Y - p0(X)) h(X) is the I0 local score under the Y0 null law. A probe m(Z, Y) has
explained score mean(2 s m - m^2) on rows it never saw, and normalized divides that by the mean
of p0 (1 - p0) h^2 on the same rows. Negative values and ratios above one are kept.

Splits: TRAIN is DIAG replicate 80000 and EVAL is DIAG replicate 80001, both with null labels
from the Y0 stream of their role and replicate. Every view reads the same rows, labels and
scores. All probes are fitted and sealed before EVAL is drawn.

Access: encoders read X. A fitted probe reads the frozen features and Y. The generator supplies
s to the probe fit on TRAIN and to the scorer on EVAL, so these probes are offline diagnostics
and must not become a deployed encoder, head or detector.

Views: TOKEN_PCA at width 8 of the four L13 encoders, PCA at width 8 of the inputs, and RAW with
all 64 inputs. RAW is dimension-unmatched, so both of its ridge rungs have more coefficients.

Rungs: INTERCEPT, LINEAR and QUADRATIC fit each label value separately with a free intercept.
QUADRATIC has the I0 basis of linear columns, squares and distinct products. Both ridge rungs use
RIDGE on columns standardized with TRAIN rows. feature_width and n_coefficients count the
declared columns, and active_width those that vary on TRAIN.

Controls: XY_IDENTITY sets m = s. CONSTANT_Z is the I0 plug-in of what Y keeps without features.
Both are analytic offline benchmarks on EVAL rows. CONSTANT_Z has no standard error.

Reading: a RAW probe below XY_IDENTITY shows limited reachable capacity or training. It is not
information lost by observing X. train_explained_score is in-sample and only helps to tell an
overfitted rung from a weak one.

Standard errors: EVAL rows are independent draws given the probes, so the SEM uses design effect
1, stated and not estimated. It is conditional on the trained probes, the generator design and
the representation. CONTRAST rows are paired differences of adjacent rungs within one view. Rows
share EVAL draws and are dependent.
"""
import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_information as i0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import DIAG, OBS_DIM, _integer, make_world, sample_rows
from experiments.masked_night_heads import _frozen, _labels, _scaler, _standardize
from experiments.masked_night_linear import PCA, RAW
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

TRAIN_REPLICATE, EVAL_REPLICATE = 80000, 80001
KL_TARGET, RIDGE, WIDTH = y0.KL_TARGETS[0], 0.01, l12.DIMS[0]
VIEWS = (*((l12.TOKEN, arm, WIDTH) for arm in l12.ENCODERS), (l12.DIRECT, PCA, WIDTH),
         (l12.DIRECT, RAW, OBS_DIM))
INTERCEPT, LINEAR, QUADRATIC = "INTERCEPT", "LINEAR", "QUADRATIC"
RUNGS = (INTERCEPT, LINEAR, QUADRATIC)
RUNG_PAIRS = ((LINEAR, INTERCEPT), (QUADRATIC, LINEAR))
PROBE, DESIGN = "PROBE", "SCORE_PROBE_CAPACITY"
SCALING_NONFINITE, SOLVE_FAILED = "SCALING_NONFINITE", "SOLVE_FAILED"
WEIGHTS_NONFINITE, EVAL_FEATURES_NONFINITE = "WEIGHTS_NONFINITE", "EVAL_FEATURES_NONFINITE"
SPLIT = ("replicate", "n_rows", "n_label0", "n_label1", "x_sha256", "y_sha256", "score_sha256")
COLUMNS = (
    "source", "protocol", "scope", "design", "profile", "cell", "seed", "world_id", "init_id",
    "device", "setup_sha256", "recipe_sha256", "source_csv_sha256", "manifest_sha256",
    "n_pretrain", "pretrain_sha256", "n_pre_dev", "pre_dev_sha256", "kl_target", "role",
    *(f"{split}_{name}" for split in ("train", "eval") for name in SPLIT), "record", "arm",
    "readout", "width", "dim_matched", "rank", "control", "encoder_fit_role", "readout_fit_role",
    "state_sha256", "normalizer_sha256", "fitted_pretrain_sha256", "initial_encoder_sha256",
    "readout_sha256", "checkpoint_epoch", "updates", "budget_updates", "access", "rung",
    "reference_rung", "ridge", "feature_width", "active_width", "n_coefficients", "probe_sha256",
    "status", "train_explained_score", "full_information", "full_information_se",
    "explained_score", "explained_score_se", "normalized", "delta", "delta_se",
    "delta_normalized", "normalization_status", "deff")


@dataclass(frozen=True)
class Study:
    """L12 source identity and the row count of each split."""
    source: l12.Study
    n_train: int
    n_eval: int


PRIMARY = Study(l12.PRIMARY, 8192, 8192)


def feature_width(dim, rung):
    """Declared feature columns of one rung on dim inputs, without the intercept."""
    return {INTERCEPT: 0, LINEAR: dim, QUADRATIC: dim + dim * (dim + 1) // 2}[rung]


@dataclass(frozen=True, eq=False)
class Probe:
    """One sealed rung: read-only TRAIN scalers and (bias, weights) by label if COMPLETE."""
    rung: str
    input_dim: int
    status: str
    scalers: tuple = ()
    coefficients: tuple = ()
    train_explained_score: Optional[float] = None

    @property
    def fields(self):
        """Table fields of the rung; the declared counts stay visible after a failed fit."""
        width = feature_width(self.input_dim, self.rung)
        found = {"rung": self.rung, "ridge": None if self.rung == INTERCEPT else RIDGE,
                 "feature_width": width, "n_coefficients": 2 * (width + 1),
                 "train_explained_score": self.train_explained_score}
        if self.status == COMPLETE:
            arrays = [array for pair in (*self.scalers, *self.coefficients) for array in pair]
            found["active_width"] = int((self.scalers[-1][1] > 0.0).sum()) if self.scalers else 0
            found["probe_sha256"] = e0._sha256("".join(map(array_sha256, arrays)).encode())
        return found


def draw_split(concept, replicate, n):
    """Generator-side DIAG rows of one replicate with null labels from their Y0 stream."""
    n = _integer("n", n, 2, 2 ** 32)
    x = sample_rows(concept.world, DIAG, n, replicate=replicate)
    p0, _ = y0.oracle_probabilities(concept, x)
    _, h = y0._features(x, concept.center, concept.scale)
    y = y0._uniforms(concept.world, DIAG, n, replicate) < p0
    return i0.Diag(x, y.astype(np.int64), p0, h)


def split_fields(name, replicate, split):
    """Replicate, label counts and digests of one split, as columns with its name."""
    values = (replicate, len(split.y), *np.bincount(split.y, minlength=2).tolist(),
              *map(array_sha256, (split.x, split.y, split.score)))
    return {f"{name}_{field}": value for field, value in zip(SPLIT, values)}


def represent(families, x):
    """{view: frozen features} of observed rows, encoding them once per family."""
    found = {}
    for family in families:
        encoded = family.encode(x)
        found.update({key: view.project(encoded) for key, view in family.views.items()
                      if key in VIEWS})
    return {key: found[key] for key in VIEWS}


def _basis(z):
    """I0 columns of z: linear terms, then squares and distinct pairwise products."""
    left, right = np.triu_indices(z.shape[1])
    with np.errstate(over="ignore", invalid="ignore"):
        return np.hstack([z, z[:, left] * z[:, right]])


def _design(z, rung, scalers=None):
    """(columns, scalers) of one rung; scaling is fitted on z only when scalers is None."""
    if rung == INTERCEPT:
        return z[:, :0], ()
    used = []
    for expand in (np.asarray, _basis)[:RUNGS.index(rung)]:
        columns = expand(z)
        used.append(_scaler(columns) if scalers is None else scalers[len(used)])
        z = _standardize(columns, *used[-1])
    return z, tuple(used)


def _fit_label(design, target):
    """(bias, weights) minimizing mean squared error + RIDGE |weights|^2 with a free bias."""
    center, offset, weights = design.mean(axis=0), target.mean(), np.zeros(0)
    if design.shape[1]:
        centered = design - center
        gram = centered.T @ centered / len(centered)
        moment = centered.T @ (target - offset) / len(centered)
        weights = np.linalg.solve(gram + RIDGE * np.eye(len(gram)), moment)
    return _frozen(offset - center @ weights), _frozen(weights)


def _combine(design, y, coefficients):
    """Predictions of every row from the coefficients of its own label."""
    m = np.empty(len(y))
    with np.errstate(over="ignore", invalid="ignore"):
        for label, (bias, weights) in enumerate(coefficients):
            m[y == label] = bias + design[y == label] @ weights
    return m


def _checked(z, y):
    z = np.asarray(z, dtype=np.float64)
    if z.ndim != 2 or 0 in z.shape:
        raise ValueError(f"features must be a nonempty matrix, got shape {z.shape}")
    return z, _labels(DIAG, y, len(z))


def fit_probe(z, y, s, rung):
    """Sealed Probe of one rung from TRAIN features, labels and scores; failures keep a status."""
    if rung not in RUNGS:
        raise ValueError(f"unknown rung {rung!r}, expected one of {RUNGS}")
    (z, y), s = _checked(z, y), np.asarray(s, dtype=np.float64)
    if s.shape != y.shape or not np.isfinite(s).all():
        raise ValueError("scores must be finite with one entry per row")
    dim = z.shape[1]
    if not np.isfinite(z).all():
        return Probe(rung, dim, i0.FEATURES_NONFINITE)
    if np.bincount(y, minlength=2).min() < i0.MIN_LABEL_ROWS:
        return Probe(rung, dim, i0.INCOMPLETE_LABELS)
    try:
        design, scalers = _design(z, rung)
    except ValueError:
        return Probe(rung, dim, SCALING_NONFINITE)
    try:
        coefficients = tuple(_fit_label(design[y == label], s[y == label]) for label in (0, 1))
    except np.linalg.LinAlgError:
        return Probe(rung, dim, SOLVE_FAILED)
    if not all(np.isfinite(part).all() for pair in coefficients for part in pair):
        return Probe(rung, dim, WEIGHTS_NONFINITE)
    fitted = i0.explained_terms(s, _combine(design, y, coefficients)).mean()
    return Probe(rung, dim, COMPLETE, scalers, coefficients, float(fitted))


def predict(probe, z, y):
    """(status, predictions or None) of one sealed probe from frozen features and labels only."""
    z, y = _checked(z, y)
    if z.shape[1] != probe.input_dim:
        raise ValueError(f"expected {probe.input_dim} feature columns, got {z.shape[1]}")
    if probe.status != COMPLETE:
        return probe.status, None
    if not np.isfinite(z).all():
        return EVAL_FEATURES_NONFINITE, None
    try:
        design, _ = _design(z, probe.rung, probe.scalers)
    except ValueError:
        return i0.PREDICTIONS_NONFINITE, None
    m = _combine(design, y, probe.coefficients)
    with np.errstate(over="ignore", invalid="ignore"):
        usable = np.isfinite(m * m).all()
    return (COMPLETE, m) if usable else (i0.PREDICTIONS_NONFINITE, None)


def fit_views(features, y, s):
    """{view: {rung: sealed Probe}} of every view on the same TRAIN labels and scores."""
    return {key: {rung: fit_probe(z, y, s, rung) for rung in RUNGS}
            for key, z in features.items()}


def report(split, sealed, features, fields):
    """CONTROL, PROBE and CONTRAST rows of sealed probes, all on the same EVAL rows."""
    s, full = split.score, float(split.information.mean())
    identity, limit = i0.explained_terms(s, s), i0.constant_z_information(split.p0, split.h)
    normalized, status = i0.normalize(limit, full)
    control = {"record": i0.CONTROL, "access": i0.ANALYTIC, "status": COMPLETE}
    rows = [{**control, "arm": i0.XY_IDENTITY, **i0._measured(identity, full),
             "explained_score_se": i0._sem(identity)},
            {**control, "arm": i0.CONSTANT_Z, "explained_score": limit, "normalized": normalized,
             "normalization_status": status}]
    for key, probes in sealed.items():
        terms, view = {}, {**fields[key], "access": i0.FITTED}
        for rung, probe in probes.items():
            status, m = predict(probe, features[key], split.y)
            row = {"record": PROBE, **view, **probe.fields, "status": status}
            if m is not None:
                terms[rung] = i0.explained_terms(s, m)
                row.update(i0._measured(terms[rung], full),
                           explained_score_se=i0._sem(terms[rung]))
            rows.append(row)
        for left, right in RUNG_PAIRS:
            row = {"record": i0.CONTRAST, **view, "rung": left, "reference_rung": right,
                   "status": r0.PAIR_UNUSABLE}
            if left in terms and right in terms:
                paired = terms[left] - terms[right]
                delta = float(paired.mean())
                normalized, status = i0.normalize(delta, full)
                row.update(status=COMPLETE, delta=delta, delta_se=i0._sem(paired),
                           delta_normalized=normalized, normalization_status=status)
            rows.append(row)
    shared = {"full_information": full, "full_information_se": i0._sem(split.information),
              "deff": i0.DEFF}
    return [{**shared, **row} for row in rows]


def setup_payload(study):
    """Every fixed choice of one run, as JSON types."""
    return {**asdict(study), "cell": l12.CELL, "role": DIAG,
            "train_replicate": TRAIN_REPLICATE, "eval_replicate": EVAL_REPLICATE,
            "label_key": y0._LABEL_KEY, "kl_target": KL_TARGET, "concept_columns": y0.COLUMNS,
            "g0_scale": y0.G0_SCALE, "design_rows": y0.DESIGN_ROWS, "views": VIEWS,
            "rungs": RUNGS, "rung_pairs": RUNG_PAIRS, "ridge": RIDGE,
            "min_label_rows": i0.MIN_LABEL_ROWS, "deff": i0.DEFF}


def run(study, source_csv, directory, *, device):
    """Freeze views, seal probes on TRAIN, then score EVAL; returns the table and setup."""
    device, source = resolve_device(device), study.source
    l12._match("device", str(device), source.device)
    families, provenance = l12.freeze_families(source, source_csv, directory, device)
    views = {key: view.fields for family in families for key, view in family.views.items()}
    concept = y0.make_concept(make_world(e0.SEED, source.screen.profile.world_id), KL_TARGET)
    train = draw_split(concept, TRAIN_REPLICATE, study.n_train)
    sealed = fit_views(represent(families, train.x), train.y, train.score)
    print(f"sealed views={len(sealed)} rungs={len(RUNGS)}", flush=True)
    held = draw_split(concept, EVAL_REPLICATE, study.n_eval)
    rows = report(held, sealed, represent(families, held.x), views)
    setup = setup_payload(study)
    shared = {
        **provenance, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
        "scope": l03.PILOT_MECHANISTIC, "design": DESIGN, "kl_target": KL_TARGET, "role": DIAG,
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        **split_fields("train", TRAIN_REPLICATE, train),
        **split_fields("eval", EVAL_REPLICATE, held)}
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L15 score probe capacity ladder")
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
