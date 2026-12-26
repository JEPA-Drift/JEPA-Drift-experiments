"""L4-ACCESS conditional-score diagnostic of two frozen views on one linear world.

CLI: python -m experiments.dec26_l4_access --checkpoint-dir DIR --source-csv CSV
     --device cuda:0 --output CSV [--smoke]
Exit status is 0 for a published table with a valid twin gate and 1 for a published table whose
gate failed. Any other error publishes nothing. An arm can fail under exit status 0, so read the
status column. No encoder or readout is fitted, and nothing is overwritten.

Question: where a small change of P(Y | X) at fixed P(X) is lost on the way to an alarm. The
concept is the L06 one, the Y0 direction h at design KL 0.02, fixed before any outcome.

Arms: JEPA8 is the L13 JEPA TOKEN_PCA view at width 8 and RAW64 the L12 direct view of all 64
inputs. Each has the L06 VECTOR residual [1, B(Z)] (Y - p), once with the fitted p0 and once
with the true observed-X p0 of the generator. The fitted p0 is one logistic head on RAW64, shared
by both views as in L06 FIXED_SHARED. SCALAR_LOCAL_SCORE is s = (Y - p0(X)) h(X). It is a local
score at zero shift and not the L06 likelihood comparator. All five use the MEAN_BANK scan.

Access: the true p0 and h are privileged and not deployable. Every arm is offered the same head
labels, and used_head_train_labels and used_head_dev_labels count what its p0 really reads. A
label is available at its own tick.

Order: head, NORM references, CAL cutoffs, seal, HOLD, ALT, then the offline probes. Each role
has its own replicates, and all arms share every base. Cutoffs are strict rank cutoffs of
complete CAL trajectories. Paths are drawn, scored and dropped in R0 batches.

Gate: the ALT null twin only checks that X is equal bit for bit, that labels agree before ONSET
and that no score moves before ONSET. X is encoded once for both twins. One failure withholds
every ALT measurement. The twin is never a HOLD path.

Offline: one L15 LINEAR probe per view is trained and assessed on true null scores of separate
DIAG rows. XY_IDENTITY is the anchor m = s. This proxy runs last and reaches no sequential arm.

Reading: contrasts are paired by independent base with deff 1 and sit beside both attained HOLD
risks. Equal alpha does not make attained risks equal. Everything is conditional on one world,
the fits, NORM and CAL. If RAW64 is poor too, a poor JEPA8 arm shows no JEPA-specific limit.

Smoke: --smoke scores the same frozen states on small cohorts of the reserved smoke world at
separate counters. Its rows are labeled SMOKE_ONLY.
"""
import argparse
import hashlib
import json
import resource
import sys
import time
from dataclasses import asdict, replace
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l06 as l06
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l15 as l15
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_information as i0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_conditional_run import (
    VECTOR, WITHHELD, Kernel, NullProbabilities, conditional_scores, fit_kernel, hold_risk)
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HEAD_DEV, HEAD_TRAIN, HOLD, NORM, OBS_DIM, ONSET, PRETRAIN, TICKS,
    make_world)
from experiments.masked_night_heads import (
    CANDIDATES, DEV_ROWS, LOGISTIC, TRAIN_ROWS, HeadResult, fit_head, sample_head_rows)
from experiments.masked_night_linear import RAW
from experiments.masked_night_monitor import (
    MEAN_BANK, OK, first_alarms, fit_reference, score_paths)
from experiments.masked_night_reconstruction import JEPA, array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

PRIMARY, KL_TARGET, BUDGET, ALPHA = l12.PRIMARY, l06.KL_TARGET, l06.BUDGET, temp.ALPHA
JEPA8, RAW64 = (l12.TOKEN, JEPA, l12.DIMS[0]), (l12.DIRECT, RAW, OBS_DIM)
VIEWS, FINALS = (JEPA8, RAW64), (HOLD, ALT)
FITTED, TRUE = "FITTED_OBSERVED_X", "PRIVILEGED_TRUE_OBSERVED_X"
SOURCES = {FITTED: y2._source_name((RAW, LOGISTIC, BUDGET)), TRUE: "GENERATOR_P0"}
LOCAL_SCORE, TRUE_DIRECTION, NOT_USED = "LOCAL_SCORE", "PRIVILEGED_TRUE_DIRECTION", "NOT_USED"
CUT, DESIGN, SCOPE = "CUT", "CONDITIONAL_SCORE_ACCESS", "ONE_WORLD_CONDITIONAL"
NULL_LABELS, ALT_LABELS = "Y0_OBSERVED_NULL", "Y0_OBSERVED_CHANGED_FROM_ONSET"
CONTEMPORANEOUS, TRUE_SCORE = "CONTEMPORANEOUS", "PRIVILEGED_TRUE_NULL_SCORE"


class Arm(NamedTuple):
    """One sequential score: its form, its frozen view or None, and the access to its p0."""
    form: str
    view: Optional[tuple]
    p0: str


ARMS = {
    "JEPA8_FITTED_P0": Arm(VECTOR, JEPA8, FITTED),
    "JEPA8_TRUE_P0": Arm(VECTOR, JEPA8, TRUE),
    "RAW64_FITTED_P0": Arm(VECTOR, RAW64, FITTED),
    "RAW64_TRUE_P0": Arm(VECTOR, RAW64, TRUE),
    "SCALAR_LOCAL_SCORE": Arm(LOCAL_SCORE, None, TRUE)}
PAIRS = (
    ("TRUE_P0_MINUS_FITTED_P0", "JEPA8_TRUE_P0", "JEPA8_FITTED_P0"),
    ("TRUE_P0_MINUS_FITTED_P0", "RAW64_TRUE_P0", "RAW64_FITTED_P0"),
    ("LOCAL_SCORE_MINUS_TRUE_P0_RESIDUAL", "SCALAR_LOCAL_SCORE", "JEPA8_TRUE_P0"),
    ("LOCAL_SCORE_MINUS_TRUE_P0_RESIDUAL", "SCALAR_LOCAL_SCORE", "RAW64_TRUE_P0"))
HEAD_ROWS = {HEAD_TRAIN: TRAIN_ROWS, HEAD_DEV: DEV_ROWS}
FINAL = risk.Plan(
    l03.PILOT_MECHANISTIC, PRIMARY.screen.profile.world_id,
    {**HEAD_ROWS, NORM: 4096, CAL: 2048, HOLD: 4096, ALT: 256, DIAG: 8192},
    {HEAD_TRAIN: 200000, HEAD_DEV: 200000, NORM: 200001, CAL: 205000, HOLD: 210000,
     ALT: 220000, DIAG: 230000})
SMOKE = risk.Plan(
    l03.SMOKE_ONLY, r0.SMOKE.profile.world_id,
    {**HEAD_ROWS, NORM: 4096, CAL: 64, HOLD: 64, ALT: 32, DIAG: 1024},
    {HEAD_TRAIN: 960000, HEAD_DEV: 960000, NORM: 960001, CAL: 965000, HOLD: 970000,
     ALT: 975000, DIAG: 980000})
SIDE = (
    "score_arm", "form", "privileged", "p0_access", "p0_source", "direction_access", "arm",
    "readout", "width", "state_sha256", "normalizer_sha256", "readout_sha256", "head_sha256",
    "used_head_train_labels", "used_head_dev_labels", "used_norm_labels", "norm_p0_sha256",
    "feature_reference_sha256", "score_reference_sha256", "n_active_features",
    "n_active_scores", "rank_level", "boundary", *l12.RISK)
GATE = ("gate", "gate_x_failed", "gate_label_failed", "gate_score_failed", "gate_failed_bases")
COLUMNS = (
    "source", "protocol", "scope", "inference_scope", "design", "profile", "cell", "seed",
    "world_id", "init_id", "device", "setup_sha256", "seal_sha256", "recipe_sha256",
    "source_csv_sha256", "manifest_sha256", "n_pretrain", "pretrain_sha256", "n_pre_dev",
    "pre_dev_sha256", "data_world_id", "kl_target", "kl_fit", "kl_audit", "kl_audit_se", "lam",
    "direction_sha256", "bank", "alpha", *l12.HORIZON, "label_timing", "label_delay_ticks",
    "offered_head_train_labels", "offered_head_dev_labels", "head_replicate",
    "head_train_sha256", "head_dev_sha256", "n_norm", "norm_replicate", "norm_x_sha256",
    "norm_y_sha256", *GATE, "record", "contrast", *SIDE, *(f"reference_{name}" for name in SIDE),
    "rank", "dim_matched", "control", "encoder_fit_role", "readout_fit_role",
    "fitted_pretrain_sha256", "initial_encoder_sha256", "checkpoint_epoch", "updates",
    "budget_updates", "role", "label_source", "n_base", "first_replicate", "x_sha256",
    "y_sha256", "null_x_sha256", "null_y_sha256", "metric", "status", "n_failed", "n_invalid",
    "n_alarm", "n_prealarm", "n_useful", "n_late", "n_no_alarm", "useful_recall",
    "prealarm_rate", "mean_loss", "mean_delay", "n_pairs", "deff", "delta", "se", "lo95", "hi95",
    "discordant_up", "discordant_down", "interval", "head", "budget", "input_dim", "active_dim",
    "n_candidates", "n_incomplete", "train_positive", "dev_positive", "head_labels_sha256",
    "selected_kind", "selected_l2", "selected_iterations", "selected_width",
    "selected_learning_rate", "train_log_loss", "train_brier", "train_n_rows",
    "train_n_clipped", "dev_log_loss", "dev_brier", "dev_n_rows", "dev_n_clipped", "access",
    "probe_training", "probe_evaluation",
    *(f"{split}_{name}" for split in ("diag_fit", "diag_eval") for name in l15.SPLIT), "rung",
    "ridge", "feature_width", "active_width", "n_coefficients", "probe_sha256",
    "train_explained_score", "full_information", "full_information_se", "explained_score",
    "explained_score_se", "normalized", "normalization_status")


class Sources(NamedTuple):
    """Everything fixed before NORM is drawn: frozen encoders by view, concept and shared head."""
    encoders: dict
    concept: y0.Concept
    head: HeadResult


class Observed(NamedTuple):
    """What X gives on one block: features by view, null probabilities by access, privileged h."""
    features: dict
    p0: dict
    h: np.ndarray


class Sealed(NamedTuple):
    """Everything fixed before HOLD and ALT are drawn, with its digest.

    kernels has the usable NORM references, monitors one cutoff without hits per arm, fields the
    NORM and cutoff identity of each arm, and norm, cal and failed describe the NORM and CAL draws.
    """
    kernels: dict
    monitors: dict
    fields: dict
    norm: dict
    cal: dict
    failed: dict
    sha256: str


def _encode(family, view, rows):
    return view.project(family.encode(rows))


def load_views(study, source_csv, directory, device):
    """Encoders and FIT fields of both views with their provenance, after every L12 check."""
    families, provenance = l12.freeze_families(study, source_csv, directory, device)
    found = {key: (family, view) for family in families for key, view in family.views.items()
             if key in VIEWS}
    l12._match("frozen views", sorted(found), sorted(VIEWS))
    encoders = {key: partial(_encode, *found[key]) for key in VIEWS}
    return encoders, {key: found[key][1].fields for key in VIEWS}, provenance


def fit_shared_head(encoders, concept, plan):
    """(HeadResult, table fields) of the L06 logistic recipe on RAW64 and its fresh label split."""
    replicate, encode = plan.first[HEAD_TRAIN], encoders[RAW64]
    train, dev = sample_head_rows(concept, replicate=replicate)
    result = fit_head(LOGISTIC, encode(train[0]), train[1], encode(dev[0]), dev[1],
                      train_role=HEAD_TRAIN, dev_role=HEAD_DEV, budget=BUDGET, seed=e0.SEED,
                      world_id=plan.world_id)
    return result, {"head_replicate": replicate, "head_train_sha256": y2._cohort_sha256(train),
                    "head_dev_sha256": y2._cohort_sha256(dev)}


def observe(sources, x):
    """Observed of raw rows (..., 64); the fitted p0 is absent when the head is unusable."""
    rows, shape, concept = x.reshape(-1, OBS_DIM), x.shape[:-1], sources.concept
    features = {key: encode(rows) for key, encode in sources.encoders.items()}
    p0 = {TRUE: y0.oracle_probabilities(concept, rows)[0]}
    if sources.head.status == COMPLETE:
        p0[FITTED] = y2._predict(sources.head.head, features[RAW64])
    _, h = y0._features(rows, concept.center, concept.scale)
    return Observed(
        {key: z.reshape(*shape, -1) for key, z in features.items()},
        {access: NullProbabilities(SOURCES[access], p.reshape(shape)) for access, p in p0.items()},
        h.reshape(shape))


def _inputs(arm, observed, y):
    """Keyword inputs of the L06 kernel: the view, labels and p0 that the arm declares."""
    return {"representation": observed.features[arm.view], "labels": y,
            "probabilities": observed.p0[arm.p0]}


def _local_rows(arm, observed, y):
    """The one privileged column s = (Y - p0) h, with the I0 definition of the score."""
    return i0.Diag(None, y, observed.p0[arm.p0].values, observed.h).score[..., None]


def fit_score(arm, observed, y, head_status):
    """(status, Kernel or None) of one arm, from labeled NORM rows only."""
    if arm.p0 not in observed.p0:
        return head_status, None
    rows = _local_rows(arm, observed, y) if arm.view is None else observed.features[arm.view]
    if not np.isfinite(rows).all():
        return r0.NORM_NONFINITE, None
    reference = fit_reference(rows, NORM)
    if not reference.active.any():
        return r0.NORM_CONSTANT, None
    if arm.view is None:
        return COMPLETE, Kernel(arm.form, observed.p0[arm.p0].source, None, reference)
    return COMPLETE, fit_kernel(arm.form, NORM, **_inputs(arm, observed, y))


def score_arm(arm, kernel, observed, y):
    """Causal MEAN_BANK scores (m, 375), NaN from a failure on, and (m,) status of one arm."""
    if arm.view is None:
        scores, status = score_paths(kernel.score, _local_rows(arm, observed, y))
        return scores[MEAN_BANK], status
    return conditional_scores(kernel, **_inputs(arm, observed, y))


def batches(concept, plan, role):
    """Yield ((x, y), null twin) per R0 batch; only ALT has a twin, any other role has None."""
    first, n = plan.first[role], plan.n[role]
    for start in range(first, first + n, r0.PATH_BATCH):
        bases = range(start, min(start + r0.PATH_BATCH, first + n))
        if role == ALT:
            pairs = [y0.sample_pair(concept, replicate=base) for base in bases]
            twin, rows = map(y2._stack, zip(*pairs))
            yield rows, twin
        else:
            yield y2._stack(y0.sample_labeled(concept, role, TICKS, replicate=base)
                            for base in bases), None


def _digest(array, n):
    """Running SHA-256 that equals array_sha256 of n stacked entries after the last batch."""
    return hashlib.sha256(f"{array.dtype.str}{(n, *array.shape[1:])}".encode())


def _prefix_moved(left, right):
    """(m,) True where two score paths differ before ONSET, counting NaN as equal to NaN."""
    a, b = left[:, :ONSET], right[:, :ONSET]
    return ((a != b) & ~(np.isnan(a) & np.isnan(b))).any(axis=1)


def _twin_moved(twin, rows):
    """(m,) failures of the bits of X and of the labels before ONSET."""
    (x_null, y_null), (x, y) = twin, rows
    bits = (x_null.view(np.uint64) != x.view(np.uint64)).any(axis=(1, 2))
    return bits, (y_null[:, :ONSET] != y[:, :ONSET]).any(axis=1)


def scan(sources, kernels, readers, plan, role):
    """Stream one role, keeping only what readers {arm: scores -> (m,)} return.

    Returns {arm: (n,) values}, the cohort fields, the failed path counts by arm and, for ALT
    only, the (3, n) twin failures of X, labels and scores. Both twins share one encoding of X.
    """
    first, n, started = plan.first[role], plan.n[role], time.perf_counter()
    parts, failed = {name: [] for name in readers}, dict.fromkeys(readers, 0)
    digests, moved = {}, []
    for rows, twin in batches(sources.concept, plan, role):
        arrays = dict(zip(("x", "y", "null_x", "null_y"), (*rows, *(twin or ()))))
        for name, array in arrays.items():
            digests.setdefault(name, _digest(array, n)).update(array.tobytes())
        (x, y), prefix = rows, np.zeros(len(rows[0]), dtype=bool)
        observed = observe(sources, x)
        for name, read in readers.items():
            scores, status = score_arm(ARMS[name], kernels[name], observed, y)
            parts[name].append(read(scores))
            failed[name] += int((status != OK).sum())
            if twin:
                null, _ = score_arm(ARMS[name], kernels[name], observed, twin[1])
                prefix |= _prefix_moved(null, scores)
        if twin:
            moved.append(np.stack([*_twin_moved(twin, rows), prefix]))
    fields = {"role": role, "n_base": n, "first_replicate": first,
              "label_source": ALT_LABELS if role == ALT else NULL_LABELS,
              **{f"{name}_sha256": digest.hexdigest() for name, digest in digests.items()}}
    print(f"{role} paths={n} seconds={time.perf_counter() - started:.1f}", flush=True)
    found = {name: np.concatenate(part) for name, part in parts.items()}
    return found, fields, failed, np.concatenate(moved, axis=1) if moved else None


def _threshold_fields(monitor):
    if monitor.threshold is None:
        return {}
    return {"rank_level": monitor.threshold.rank_level, "boundary": monitor.threshold.boundary}


def seal(sources, plan, lineage):
    """Sealed NORM references and CAL cutoffs of every arm; lineage only enters the digest."""
    x, y = y0.sample_labeled(
        sources.concept, NORM, plan.n[NORM], replicate=plan.first[NORM])
    observed = observe(sources, x)
    fitted = {name: fit_score(arm, observed, y, sources.head.status)
              for name, arm in ARMS.items()}
    kernels = {name: kernel for name, (_, kernel) in fitted.items() if kernel is not None}
    readers = dict.fromkeys(kernels, risk._path_maxima)
    maxima, cal, failed, _ = scan(sources, kernels, readers, plan, CAL)
    monitors = {name: temp.fresh_cut(CLEAN, maxima[name]) if name in kernels
                else r0.Monitor(status) for name, (status, _) in fitted.items()}
    fields = {}
    for name, arm in ARMS.items():
        p0, (_, kernel) = observed.p0.get(arm.p0), fitted[name]
        fields[name] = {"norm_p0_sha256": p0 and array_sha256(p0.values),
                        **_threshold_fields(monitors[name])}
        for part in ("feature", "score") if kernel is not None else ():
            reference = getattr(kernel, part)
            fields[name][f"{part}_reference_sha256"] = risk._reference_sha256(reference)
            fields[name][f"n_active_{part}s"] = reference and int(reference.active.sum())
    norm = {"n_norm": plan.n[NORM], "norm_replicate": plan.first[NORM],
            "norm_x_sha256": array_sha256(x), "norm_y_sha256": array_sha256(y)}
    digest = risk._json_sha256({
        "alpha": ALPHA, "arms": ARMS, "plan": asdict(plan), "lineage": lineage, "norm": norm,
        "cal": cal, "fields": fields,
        "status": {name: monitor.status for name, monitor in monitors.items()}})
    print(f"sealed cutoffs={len(monitors)} seal_sha256={digest}", flush=True)
    return Sealed(kernels, monitors, fields, norm, cal, failed, digest)


def audit(sources, sealed, plan):
    """Monitors with hits, cohort fields and failed counts by role, and the twin gate fields."""
    readers = {name: partial(first_alarms, threshold=monitor.threshold)
               for name, monitor in sealed.monitors.items() if monitor.threshold is not None}
    hits, sets, failed = {}, {}, {}
    for role in FINALS:
        hits[role], sets[role], failed[role], moved = scan(
            sources, sealed.kernels, readers, plan, role)
    monitors = {name: replace(monitor, hits={role: hits[role][name] for role in FINALS}
                              if name in readers else {})
                for name, monitor in sealed.monitors.items()}
    bases = plan.first[ALT] + np.flatnonzero(moved.any(axis=0))
    status = WITHHELD if len(bases) else y2.GATE_VALID
    return monitors, sets, failed, dict(zip(GATE, (
        status, *moved.sum(axis=1).tolist(), " ".join(map(str, bases)) or None)))


def describe(name, views, sealed, head, plan):
    """Access, lineage, label use, references and cutoff of one sequential arm."""
    arm, fitted = ARMS[name], ARMS[name].p0 == FITTED
    return {
        **views.get(arm.view, {}), "score_arm": name, "form": arm.form, "privileged": not fitted,
        "p0_access": arm.p0, "p0_source": SOURCES[arm.p0],
        "direction_access": TRUE_DIRECTION if arm.view is None else NOT_USED,
        "head_sha256": y2._head_sha256(head) if fitted else None,
        "used_head_train_labels": BUDGET if fitted else 0,
        "used_head_dev_labels": DEV_ROWS if fitted else 0,
        "used_norm_labels": plan.n[NORM], **sealed.fields[name]}


def _risk(monitor):
    """Attained HOLD risk of one arm, empty without a cutoff."""
    if not monitor.hits:
        return {}
    hits = monitor.hits[HOLD]
    report = hold_risk({CLEAN: hits}, np.arange(len(hits)), role=HOLD)[CLEAN]
    return {f"hold_{name}": value for name, value in report.items()}


def head_row(result, lineage):
    """HEAD row of the shared head, with the view it reads and its HEAD_DEV selection."""
    row = {"record": y2.HEAD, **lineage, "role": HEAD_TRAIN, "label_source": NULL_LABELS,
           "status": result.status, "head": result.kind, "budget": result.budget,
           "head_sha256": y2._head_sha256(result), "input_dim": result.input_dim,
           "active_dim": result.active_dim, "n_candidates": len(result.candidates),
           "n_incomplete": sum(c.status != COMPLETE for c in result.candidates),
           "train_positive": result.train_counts[1], "dev_positive": result.dev_counts[1],
           "head_labels_sha256": result.labels_sha256}
    parts = {"selected": result.selected, "train": result.train_score, "dev": result.dev_score}
    for prefix, part in parts.items():
        if part is not None:
            row.update({f"{prefix}_{name}": value for name, value in asdict(part).items()})
    return row


def outcome_rows(described, monitors, sets, failed, gate):
    """HOLD and ALT row of every arm, withheld after a failed gate or a path without outcome."""
    for name, role in product(ARMS, FINALS):
        monitor = monitors[name]
        row = {"record": r0.ARM, **described[name], **sets[role], **_risk(monitor),
               "status": monitor.status, "n_failed": failed[role].get(name)}
        if monitor.hits and role == ALT and gate["gate"] != y2.GATE_VALID:
            row["status"] = WITHHELD
        elif monitor.hits:
            row.update(r0._outcome_fields(role, monitor.hits[role]))
            if row["n_invalid"]:
                row["status"] = WITHHELD
        yield row


def contrast_rows(described, monitors, sets, gate):
    """Predeclared paired differences by base, beside the attained HOLD risk of both sides."""
    for (contrast, *pair), role in product(PAIRS, FINALS):
        left, right = ({**described[name], **_risk(monitors[name])} for name in pair)
        row = {"record": r0.CONTRAST, "contrast": contrast, **sets[role],
               "status": r0.PAIR_UNUSABLE}
        for field in SIDE:
            row[field], row[f"reference_{field}"] = left.get(field), right.get(field)
        values = [r0._base_values(role, monitors[name].hits[role])
                  for name in pair if monitors[name].hits]
        for metric in r0.METRICS[role]:
            measured = {}
            if len(values) == 2:
                withheld = role == ALT and gate["gate"] != y2.GATE_VALID
                measured = {"status": WITHHELD} if withheld else r0._contrast(metric, values)
            yield {**row, "metric": metric, **measured}


def offline_rows(encoders, concept, plan, views):
    """XY_IDENTITY and one LINEAR probe per view, both sealed before assessment rows are drawn."""
    first, n, rung = plan.first[DIAG], plan.n[DIAG], l15.LINEAR
    fit = l15.draw_split(concept, first, n)
    probes = {key: {rung: l15.fit_probe(encode(fit.x), fit.y, fit.score, rung)}
              for key, encode in encoders.items()}
    held = l15.draw_split(concept, first + 1, n)
    features = {key: encode(held.x) for key, encode in encoders.items()}
    shared = {"role": DIAG, "label_source": NULL_LABELS, "probe_evaluation": TRUE_SCORE,
              **l15.split_fields("diag_fit", first, fit),
              **l15.split_fields("diag_eval", first + 1, held)}
    for row in l15.report(held, probes, features, views):
        if row["record"] == l15.PROBE:
            yield {**shared, "probe_training": TRUE_SCORE, **row}
        elif row["arm"] == i0.XY_IDENTITY:
            yield {**shared, "probe_training": l03.NOT_FITTED, **row}


def setup_payload(study, plan):
    """Every fixed choice of one run, as JSON types."""
    return {
        "init_id": study.init_id, "device": study.device, "source_rows": study.source_rows,
        "source_sha256": study.source_sha256, "profile": asdict(study.screen.profile),
        "plan": asdict(plan), "cell": l12.CELL, "design": DESIGN, "views": VIEWS, "arms": ARMS,
        "pairs": PAIRS, "p0_sources": SOURCES, "head": LOGISTIC, "budget": BUDGET,
        "candidates": [asdict(recipe) for recipe in CANDIDATES[LOGISTIC]], "alpha": ALPHA,
        "bank": MEAN_BANK, "windows": r0.WIDTHS, **l12.HORIZON, "kl_target": KL_TARGET,
        "concept_columns": y0.COLUMNS, "g0_scale": y0.G0_SCALE, "design_rows": y0.DESIGN_ROWS,
        "label_delay_ticks": y2.LABEL_DELAY, "clip": y2.CLIP, "probe_rung": l15.LINEAR,
        "probe_ridge": l15.RIDGE, "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH,
        "deff": r0.DEFF}


def run(study, plan, source_csv, directory, *, device):
    """Verify, seal, audit and then probe both views; returns the table and the setup payload."""
    device = resolve_device(device)
    l12._match("device", str(device), study.device)
    encoders, views, provenance = load_views(study, source_csv, directory, device)
    concept = y0.make_concept(make_world(e0.SEED, plan.world_id), KL_TARGET)
    head, head_fields = fit_shared_head(encoders, concept, plan)
    sources, setup = Sources(encoders, concept, head), setup_payload(study, plan)
    direction = risk._json_sha256([y0.COLUMNS, concept.center, concept.scale, concept.lam])
    owned = [[*key, {name: views[key].get(name) for name in l03.OWNED}] for key in VIEWS]
    sealed = seal(sources, plan, {
        "provenance": provenance, "views": owned, "direction_sha256": direction, **head_fields,
        "head_sha256": y2._head_sha256(head)})
    monitors, sets, failed, gate = audit(sources, sealed, plan)
    described = {name: describe(name, views, sealed, head, plan) for name in ARMS}
    shared = {
        **provenance, **l12.HORIZON, **head_fields, **sealed.norm, **gate,
        "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "scope": plan.scope,
        "inference_scope": SCOPE, "design": DESIGN, "setup_sha256": risk._json_sha256(setup),
        "seal_sha256": sealed.sha256, "data_world_id": plan.world_id, "bank": MEAN_BANK,
        "alpha": ALPHA, "kl_target": concept.kl_target, "kl_fit": concept.fit_kl,
        "kl_audit": concept.audit_kl, "kl_audit_se": concept.audit_se, "lam": concept.lam,
        "direction_sha256": direction, "label_timing": CONTEMPORANEOUS,
        "label_delay_ticks": y2.LABEL_DELAY, "offered_head_train_labels": TRAIN_ROWS,
        "offered_head_dev_labels": DEV_ROWS}
    rows = [
        *({"record": l03.FIT, **view, "role": PRETRAIN, "status": COMPLETE}
          for view in views.values()),
        head_row(head, views[RAW64]),
        *({"record": CUT, **described[name], **sealed.cal, "status": sealed.monitors[name].status,
           "n_failed": sealed.failed.get(name)} for name in ARMS),
        *outcome_rows(described, monitors, sets, failed, gate),
        *contrast_rows(described, monitors, sets, gate),
        *offline_rows(encoders, concept, plan, views)]
    l12._match("undeclared columns", sorted(set(shared).union(*rows) - set(COLUMNS)), [])
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L4-ACCESS conditional-score diagnostic")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="local L13 directory with the manifest and the fitted states")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new aggregate CSV path")
    parser.add_argument("--smoke", action="store_true",
                        help="small run on the smoke world at separate counters")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    started = time.perf_counter()
    table, setup = run(PRIMARY, SMOKE if args.smoke else FINAL, args.source_csv,
                       args.checkpoint_dir, device=args.device)
    digest = e0.publish(table, args.output)
    usage = {"seconds": round(time.perf_counter() - started, 1),
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"profile={json.dumps(usage, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    gate = table.iloc[0]
    if gate["gate"] != y2.GATE_VALID:
        print(f"twin gate failed at bases {gate['gate_failed_bases']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
