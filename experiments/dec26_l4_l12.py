"""L12 compression dimension frontier of the four frozen L13 encoder states.

CLI: python -m experiments.dec26_l4_l12 --checkpoint-dir DIR --source-csv CSV --device cuda:0
     --output CSV
Exit status is 0 for a published table, even when a view failed, so read the status column. Any
identity, digest or projection mismatch raises before NORM, CAL, HOLD or ALT is drawn. Nothing
is trained, selected or overwritten, and no checkpoint path or row is exported.

Inputs: the private L13 directory and the exact L05 table, which is the L03 pilot run of the
linear L01 unit. PRETRAIN and PRE_DEV are regenerated to verify lineage. PRETRAIN also fits the
projections. The device must be the one that produced both inputs.

Views: each encoder has one sign-fixed, unwhitened PRETRAIN basis of its 512 centered column
tokens. TOKEN_PCA at width 8, 16 or 32 is a prefix of that basis, and width 8 reproduces the L05
and L13 readout digest. PCA is the same construction on the 64 standardized inputs, and width 8
reproduces the L05 state. RAW at 64 and the centered JEPA tokens at 512 (TOKEN_FULL) have no
matched control, so they are diagnostics without contrasts. No width is selected.

Cohorts: CLEAN rows of one world. NORM is replicate 6, and base b of CAL, HOLD or ALT is
replicate 70000 + b of its role. Every view reads the same rows. NORM sets each reference and
CAL each threshold before HOLD and ALT are drawn. ALT is the MEAN target at KL_LEVELS[1].

Table: FIT rows identify every view. ARM rows hold the CAL threshold, the HOLD risk and the ALT
first-hit partition of each view and alpha. An alarm before onset_tick is the first hit of its
path and costs the full loss_cap. CONTRAST rows are JEPA minus one control at the same width, so
a negative LOSS delta favors JEPA. Read them beside both attained HOLD risks.

Design effect: a contrast holds one difference per independent base, so deff is the fixed R0
value 1.0 and its root scales the SEM and the Wald half-widths. Intervals condition on one world,
the fits, the projections and CAL. Rows share bases and are dependent. This world was screened
before, so the scope is PILOT_MECHANISTIC and not a new replicate.
"""
import argparse
import io
import json
from dataclasses import asdict, dataclass, field
from functools import partial
from itertools import product
from pathlib import Path
from typing import Callable, NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.dec26_l4_l13 import ENCODERS, TOKEN_DIM, pair_sha256
from experiments.masked_night_conditional_run import calibrate_scores, hold_risk
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, KL_LEVELS, LINEAR_SHARED, MEAN, NORM, OBS_DIM, PRE_DEV, PRETRAIN,
    TICKS, make_target, make_world, sample_pair, sample_rows)
from experiments.masked_night_linear import (
    PCA, RAW, LinearEncoder, _prepare, _principal, fit_raw)
from experiments.masked_night_monitor import (
    MEAN_BANK, OK, Reference, first_alarms, fit_reference, score_paths)
from experiments.masked_night_readout_ablation import column_latents
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, SHUFFLED_JEPA, array_sha256, shuffle_columns, state_sha256)
from experiments.masked_night_tokens import fit_normalizer
from experiments.masked_night_train import COMPLETE, resolve_device

TOKEN, DIRECT, FULL = l03.READOUT.name, l03.DIRECT, "TOKEN_FULL"
DIMS = (l03.READOUT.dim, 16, 32)
MATCHED = (*((TOKEN, arm) for arm in ENCODERS if arm != JEPA), (DIRECT, PCA))
PAIRS = tuple(((TOKEN, JEPA, width), (*control, width)) for control in MATCHED for width in DIMS)
CELL, TARGET_KIND, KL = LINEAR_SHARED, MEAN, KL_LEVELS[1]
NORM_REPLICATE, FIRST_REPLICATE = 6, 70000
DESIGN = "COMPRESSION_DIMENSION"
HORIZON = {
    "ticks": TICKS, "first_score_tick": PROTOCOL.first_score_tick,
    "generator_onset": PROTOCOL.generator_onset, "onset_tick": PROTOCOL.onset_tick,
    "useful_last_tick": PROTOCOL.useful_last_tick, "loss_cap": PROTOCOL.loss_cap}
SIDE = ("arm", "readout", "rank", "control", *l03.OWNED)
RISK = ("hold_n_base", "hold_n_alarm", "hold_n_invalid", "hold_risk")
COLUMNS = (
    "source", "protocol", "scope", "design", "profile", "cell", "seed", "world_id", "init_id",
    "device", "setup_sha256", "recipe_sha256", "source_csv_sha256", "manifest_sha256",
    "n_pretrain", "pretrain_sha256", "n_pre_dev", "pre_dev_sha256", "norm_sha256",
    "norm_replicate", "n_norm", "n_cal", "n_hold", "n_alt", "bank", "stratum", *HORIZON,
    "record", "width", "dim_matched", *SIDE, *(f"reference_{name}" for name in SIDE),
    "initial_encoder_sha256", "checkpoint_epoch", "updates", "budget_updates", "role",
    "n_base", "first_replicate", "rows_sha256", "target_kind", "kl_alt_null", "alpha",
    "metric", "status", "n_active", "rank_level", "boundary", "n_failed", "n_invalid",
    "n_alarm", "n_prealarm", "n_useful", "n_late", "n_no_alarm", "useful_recall",
    "prealarm_rate", "mean_loss", "mean_delay", *RISK, *(f"reference_{name}" for name in RISK),
    "n_pairs", "deff", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down",
    "interval")


@dataclass(frozen=True)
class Study:
    """Cohort sizes, initialization, device and exact L05 source table of one run."""
    screen: r0.Screen
    init_id: int
    device: str
    source_rows: int
    source_sha256: str


PRIMARY = Study(
    l03.screen_for(PROTOCOL.pilot), PROTOCOL.pilot.init_id, "cuda:0", 823,
    "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")


class View(NamedTuple):
    """One frozen representation: FIT fields and its map from the features of its family."""
    fields: dict
    project: Callable


class Family(NamedTuple):
    """Views by (readout, arm, width) that share one encoding of observed rows."""
    encode: Callable
    views: dict


@dataclass(eq=False)
class Detector:
    """One view: status, NORM reference, CAL thresholds by alpha, hits by (role, alpha)."""
    status: str
    reference: Reference = None
    thresholds: dict = field(default_factory=dict)
    failed: dict = field(default_factory=dict)
    hits: dict = field(default_factory=dict)


def _match(name, found, expected):
    if found != expected:
        raise ValueError(f"{name} is {found!r}, expected {expected!r}")


def _fields(arm, readout, width, rank, **identity):
    return {"arm": arm, "readout": readout, "width": width, "rank": rank,
            "dim_matched": width in DIMS, "control": e0.CONTROLS[arm][0],
            "encoder_fit_role": PRETRAIN,
            "readout_fit_role": l03.NOT_FITTED if readout == DIRECT else PRETRAIN, **identity}


def nested_basis(tokens):
    """PRETRAIN center (512,), sign-fixed loadings (512, 512) and rank of finite tokens.

    Width k is the first k columns. They equal the L03 fit at k, which cuts the same SVD.
    """
    tokens = np.asarray(tokens, dtype=np.float64)
    if tokens.ndim != 2 or tokens.shape[1] != TOKEN_DIM or not np.isfinite(tokens).all():
        raise ValueError(f"tokens must be finite with shape (n, {TOKEN_DIM}), got {tokens.shape}")
    center = tokens.mean(axis=0)
    basis, rank = _principal(tokens - center, TOKEN_DIM, 0.0)
    return center, basis, rank


def _project(loadings, centered):
    return centered @ loadings


def token_family(arm, encode, pretrain, identity):
    """Family of one encoder: nested TOKEN_PCA views, and all centered tokens for JEPA."""
    center, basis, rank = nested_basis(encode(pretrain))
    loadings = {(TOKEN, width): basis[:, :width].copy() for width in DIMS}
    if arm == JEPA:
        loadings[FULL, TOKEN_DIM] = np.eye(TOKEN_DIM)
    views = {}
    for (readout, width), part in loadings.items():
        fields = _fields(arm, readout, width, min(rank, width), **identity,
                         readout_sha256=pair_sha256(center, part))
        views[readout, arm, width] = View(fields, partial(_project, part))
    return Family(lambda rows: encode(rows) - center, views)


def linear_family(pretrain):
    """Family of nested PCA views of the standardized inputs, and RAW with all 64 columns."""
    mean, gain, root = _prepare(pretrain, PRETRAIN)
    basis, rank = _principal(root, DIMS[-1], 1.0)
    encoders = {
        (PCA, width): LinearEncoder(
            PCA, min(rank, width), mean, gain, basis[:, :width].copy()) for width in DIMS}
    encoders[RAW, OBS_DIM] = fit_raw(pretrain, PRETRAIN)
    views, fitted = {}, array_sha256(pretrain)
    for (arm, width), encoder in encoders.items():
        state = "".join(map(array_sha256, (encoder.mean, encoder.gain, encoder.weights)))
        fields = _fields(arm, DIRECT, width, encoder.rank, updates=0, budget_updates=0,
                         state_sha256=e0._sha256(state.encode()), fitted_pretrain_sha256=fitted)
        views[DIRECT, arm, width] = View(fields, encoder.transform)
    return Family(lambda rows: rows, views)


def load_source(path, study, expected):
    """{arm: FIT row} of the exact L05 table, with expected fields checked on every row."""
    data = Path(path).read_bytes()
    _match("source CSV sha256", e0._sha256(data), study.source_sha256)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    _match("source row count", len(table), study.source_rows)
    fits = table[table["record"] == l03.FIT]
    owners = [(TOKEN if arm.readouts else DIRECT, arm.name) for arm in PROTOCOL.arms]
    _match("source FIT rows", list(zip(fits["readout"], fits["arm"])), owners)
    source = fits.set_index("arm").to_dict("index")
    for (arm, row), (name, value) in product(source.items(), expected.items()):
        _match(f"source {arm} {name}", row.get(name), value)
    return source


def _regular(directory, name):
    path = Path(directory) / name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{name} is not a regular file of the checkpoint directory")
    return path


def check_manifest(directory, expected):
    """SHA-256 of a manifest with the expected fields and the four canonical COMPLETE files."""
    data = _regular(directory, e0.MANIFEST).read_bytes()
    manifest = json.loads(data)
    for name, value in json.loads(json.dumps(expected)).items():
        _match(f"manifest {name}", manifest.get(name), value)
    learned = manifest.get("learned", {})
    _match("manifest arms", sorted(learned), sorted(ENCODERS))
    for arm in ENCODERS:
        found = learned[arm].get("status"), learned[arm].get("file")
        _match(f"manifest {arm} status and file", found, (COMPLETE, f"{arm}.pt"))
        _regular(directory, f"{arm}.pt")
    return e0._sha256(data)


def load_encoder(arm, directory, rows, study, source, device):
    """Token family of one retained state that matches its manifest, L05 row and PRETRAIN."""
    profile, fitted = study.screen.profile, rows[PRETRAIN]
    if arm == SHUFFLED_JEPA:
        fitted = shuffle_columns(fitted, PRETRAIN, e0.SEED, profile.world_id)
    epochs, updates = profile.recipe.epochs, profile.recipe.updates
    if arm == FROZEN_RANDOM:
        epochs, updates = 0, 0
    record, checkpoint, model = e0.load_private_arm(directory, arm, device=device)
    normalizer, refit = checkpoint.normalizer, fit_normalizer(fitted, PRETRAIN)
    digests = {
        "pretrain": array_sha256(rows[PRETRAIN]), "pre_dev": array_sha256(rows[PRE_DEV]),
        "fitted_pretrain": array_sha256(fitted),
        "initial_encoder": source["initial_encoder_sha256"],
        "checkpoint": state_sha256(checkpoint.state)}
    found = checkpoint.epoch, checkpoint.update, checkpoint.architecture
    _match(f"{arm} checkpoint", found, (epochs, updates, e0.ARCHITECTURE))
    found = tuple(record.get(name) for name in ("selected_epoch", "updates", "budget_updates"))
    _match(f"{arm} manifest budget", found, (epochs, updates, updates))
    _match(f"{arm} manifest digests", record.get("digests"), digests)
    identity = {
        "checkpoint_epoch": epochs, "updates": updates, "budget_updates": updates,
        "state_sha256": digests["checkpoint"],
        "fitted_pretrain_sha256": digests["fitted_pretrain"],
        "initial_encoder_sha256": digests["initial_encoder"]}
    for name, value in identity.items():
        _match(f"source {arm} {name}", source.get(name), value)
    if arm == FROZEN_RANDOM:
        _match(f"{arm} state", digests["checkpoint"], digests["initial_encoder"])
    moments = pair_sha256(normalizer.mean, normalizer.scale)
    _match(f"{arm} normalizer", moments, pair_sha256(refit.mean, refit.scale))
    identity["normalizer_sha256"] = moments
    encode = partial(column_latents, model, normalizer, device=device)
    family = token_family(arm, encode, rows[PRETRAIN], identity)
    readout = family.views[TOKEN, arm, DIMS[0]].fields["readout_sha256"]
    found = record.get("token_pca_sha256", {}).get(arm), source["readout_sha256"]
    _match(f"{arm} TOKEN_PCA digests", found, (readout, readout))
    return family


def freeze_families(study, source_csv, directory, device):
    """All verified families and their shared provenance, from PRETRAIN and PRE_DEV only."""
    profile = study.screen.profile
    rows, payload = a1._fit_rows(CELL, profile), e0.recipe_payload(profile)
    sets = {role: {"n": len(part), "sha256": array_sha256(part)} for role, part in rows.items()}
    recipe = json.dumps(payload, sort_keys=True)
    identity = {"profile": profile.name, "cell": CELL, "seed": e0.SEED,
                "world_id": profile.world_id, "init_id": study.init_id, "device": str(device),
                "recipe_sha256": e0._sha256(recipe.encode())}
    lineage = {"pretrain_sha256": sets[PRETRAIN]["sha256"],
               "pre_dev_sha256": sets[PRE_DEV]["sha256"]}
    source = load_source(source_csv, study, {
        **identity, **lineage, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
        "role": PRETRAIN, "status": COMPLETE})
    manifest = check_manifest(directory, {
        **identity, **payload, "checkpoint_rule": PROTOCOL.checkpoint_rule, "sets": sets})
    initial = {source[arm]["initial_encoder_sha256"] for arm in ENCODERS}
    _match("number of source initial encoders", len(initial), 1)
    families = [load_encoder(arm, directory, rows, study, source[arm], device)
                for arm in ENCODERS]
    families.append(linear_family(rows[PRETRAIN]))
    for arm, width in ((PCA, DIMS[0]), (RAW, OBS_DIM)):
        state = families[-1].views[DIRECT, arm, width].fields["state_sha256"]
        _match(f"source {arm} state_sha256", source[arm]["state_sha256"], state)
    return families, {
        **identity, **lineage, "n_pretrain": sets[PRETRAIN]["n"], "n_pre_dev": sets[PRE_DEV]["n"],
        "source_csv_sha256": study.source_sha256, "manifest_sha256": manifest}


def _bases(n):
    return range(FIRST_REPLICATE, FIRST_REPLICATE + n)


def _null_paths(world, role, n):
    return np.stack([sample_rows(world, role, TICKS, replicate=base) for base in _bases(n)])


def score_views(family, detectors, paths):
    """{key: ((n, 375) mean-bank scores, (n,) status)} of the usable views of one family.

    Each R0 path batch is encoded once and projected to every width.
    """
    parts = {key: [] for key, detector in detectors.items() if detector.status == COMPLETE}
    for start in range(0, len(paths), r0.PATH_BATCH):
        batch = paths[start:start + r0.PATH_BATCH]
        features = family.encode(batch.reshape(-1, OBS_DIM))
        for key, found in parts.items():
            rows = family.views[key].project(features).reshape(*batch.shape[:2], -1)
            # ponytail: also computes the unused covariance bank, one O(375^2) Gram per path.
            scores, status = score_paths(detectors[key].reference, rows)
            found.append((scores[MEAN_BANK], status))
    return {key: tuple(map(np.concatenate, zip(*found))) for key, found in parts.items()}


def fit_detectors(family, norm, cal, alphas):
    """{key: Detector} with references from NORM and thresholds from CAL only."""
    features, detectors = family.encode(norm), {}
    for key, view in family.views.items():
        rows = view.project(features)
        if not np.isfinite(rows).all():
            detectors[key] = Detector(r0.NORM_NONFINITE)
            continue
        reference = fit_reference(rows, NORM)
        status = COMPLETE if reference.active.any() else r0.NORM_CONSTANT
        detectors[key] = Detector(status, reference)
    for key, (scores, labels) in score_views(family, detectors, cal).items():
        detector = detectors[key]
        detector.failed[CAL] = int((labels != OK).sum())
        detector.status = r0._cal_status({CLEAN: scores.max(axis=1)})
        if detector.status == COMPLETE:
            detector.thresholds = {
                alpha: calibrate_scores({CLEAN: scores}, _bases(len(cal)), role=CAL, alpha=alpha)
                for alpha in alphas}
    return detectors


def screen_families(families, world, screen):
    """NORM digest, cohort fields by role and {key: Detector} of every view."""
    norm = sample_rows(world, NORM, screen.n_norm, replicate=NORM_REPLICATE)
    cohorts = {CAL: _null_paths(world, CAL, screen.n_cal)}
    fitted = [fit_detectors(family, norm, cohorts[CAL], screen.alphas) for family in families]
    target = make_target(world, TARGET_KIND, KL)
    cohorts[HOLD] = _null_paths(world, HOLD, screen.n_hold)
    cohorts[ALT] = np.stack(
        [sample_pair(world, target, replicate=base)[1] for base in _bases(screen.n_alt)])
    for (family, detectors), role in product(zip(families, fitted), (HOLD, ALT)):
        for key, (scores, labels) in score_views(family, detectors, cohorts[role]).items():
            detectors[key].failed[role] = int((labels != OK).sum())
            for alpha, threshold in detectors[key].thresholds.items():
                detectors[key].hits[role, alpha] = first_alarms(scores, threshold)
    sets = {role: {"role": role, "n_base": len(paths), "first_replicate": FIRST_REPLICATE,
                   "rows_sha256": array_sha256(paths)} for role, paths in cohorts.items()}
    sets[ALT].update(target_kind=TARGET_KIND, kl_alt_null=KL)
    merged = {key: detector for detectors in fitted for key, detector in detectors.items()}
    return array_sha256(norm), sets, merged


def _risk(detector, alpha):
    """Attained HOLD risk at one alpha, empty without a threshold."""
    hits = detector.hits.get((HOLD, alpha))
    if hits is None:
        return {}
    report = hold_risk({CLEAN: hits}, _bases(len(hits)), role=HOLD)[CLEAN]
    return {f"hold_{name}": value for name, value in report.items()}


def view_rows(views, detectors, sets, alphas):
    """FIT row of every view, then its CAL, HOLD and ALT rows at every alpha."""
    for key, fields in views.items():
        detector = detectors[key]
        yield {"record": l03.FIT, **fields, "role": PRETRAIN, "status": COMPLETE}
        for role, alpha in product(sets, alphas):
            row = {"record": r0.ARM, **fields, **sets[role], "alpha": alpha,
                   "status": detector.status, "n_failed": detector.failed.get(role)}
            if detector.reference is not None:
                row["n_active"] = int(detector.reference.active.sum())
            if alpha in detector.thresholds:
                threshold = detector.thresholds[alpha]
                row.update(rank_level=threshold.rank_level, boundary=threshold.boundary)
                if role != CAL:
                    row.update(r0._outcome_fields(role, detector.hits[role, alpha]))
                    row.update(_risk(detector, alpha))
            yield row


def contrast_rows(views, detectors, sets, alphas):
    """JEPA minus each matched control at one width, with the attained HOLD risk of both."""
    for (left, right), alpha, role in product(PAIRS, alphas, (HOLD, ALT)):
        pair = [detectors[key] for key in (left, right)]
        row = {"record": r0.CONTRAST, "width": left[-1], "dim_matched": True, **sets[role],
               "alpha": alpha, "status": r0.PAIR_UNUSABLE, **_risk(pair[0], alpha)}
        for name in SIDE:
            row[name] = views[left].get(name)
            row[f"reference_{name}"] = views[right].get(name)
        for name, value in _risk(pair[1], alpha).items():
            row[f"reference_{name}"] = value
        values = [r0._base_values(role, detector.hits[role, alpha])
                  for detector in pair if detector.thresholds]
        for metric in r0.METRICS[role]:
            measured = {}
            if len(values) == 2:
                measured = {"rank_level": pair[0].thresholds[alpha].rank_level,
                            **r0._contrast(metric, values)}
            yield {**row, "metric": metric, **measured}


def run(study, source_csv, directory, *, device):
    """Verify and freeze every view, then screen it; returns the table and setup payload."""
    device, screen = resolve_device(device), study.screen
    _match("device", str(device), study.device)
    families, provenance = freeze_families(study, source_csv, directory, device)
    views = {key: view.fields for family in families for key, view in family.views.items()}
    print(f"frozen views={len(views)}", flush=True)
    world = make_world(e0.SEED, screen.profile.world_id)
    norm_sha256, sets, detectors = screen_families(families, world, screen)
    fixed = {"norm_replicate": NORM_REPLICATE, "bank": MEAN_BANK, "stratum": CLEAN, **HORIZON}
    setup = {**asdict(study), **fixed, "cell": CELL, "first_replicate": FIRST_REPLICATE,
             "dims": DIMS, "views": tuple(views), "pairs": PAIRS, "target_kind": TARGET_KIND,
             "kl_alt_null": KL, "windows": r0.WIDTHS, "path_batch": r0.PATH_BATCH,
             "row_batch": r0.ROW_BATCH, "deff": r0.DEFF}
    shared = {**provenance, **fixed, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
              "scope": l03.PILOT_MECHANISTIC, "design": DESIGN, "norm_sha256": norm_sha256,
              "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
              "n_norm": screen.n_norm, "n_cal": screen.n_cal, "n_hold": screen.n_hold,
              "n_alt": screen.n_alt}
    rows = [*view_rows(views, detectors, sets, screen.alphas),
            *contrast_rows(views, detectors, sets, screen.alphas)]
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L12 compression dimension frontier")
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
