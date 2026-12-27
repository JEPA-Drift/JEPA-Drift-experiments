"""F28-L04-K: locked design and bounded fit qualification of the new linear worlds 121 and 122.

CLI: python -m experiments.dec28_l4_f28_l04 STAGE
    design  --output JSON: every choice below with its design_sha256, on the CPU
    fit     (--world-id {121,122} | --smoke) --design JSON --design-sha256 SHA --device DEVICE
            --code-commit SHA --output-dir DIR --checkpoint-dir DIR
Exit status is 0 for a written design or a QUALIFIED world. A failed fit or probe exits 1 with its
status published. An error raises after stage.json names the stage and the error type. Nothing is
overwritten, retried or selected, and one call fits one world once.

Order: the design is published first. A fit recomputes it and stops before any row is drawn if a
choice, a source file or the published digest differs. Its digest is in every fit row, in the
private manifest and in stage.json.

Fit: the W101 recipe through L13, initialization 0, PRETRAIN and PRE_DEV at replicate 0. JEPA,
RECONSTRUCTION and SHUFFLED_JEPA keep the state after epoch 40, and PRE_DEV scores are logged
only. FROZEN_RANDOM keeps its initial weights, at epoch 0 with no update. All four get the same
TOKEN_PCA readout of width 8, fitted on PRETRAIN alone, and PCA of width 8 is fitted on the same
raw rows. The initial encoder is replayed from its key, so tables that agree with each other but
not with that key are refused.

PCA4: the first four columns of the fitted PCA basis. It is labeled dimension-unmatched and enters
no matched contrast.

Comparison, locked here and run by a later delivery: the diagonal LR-JS Page at ORIENTATION_PLUS,
with BASE_ANY as a separate reading. RAW and ODD_KNOWN are mechanism anchors, and ODD_KNOWN reads
the true center. ODD_FIT1024 is a fixed stress arm with one centering and no latent recentering.
It is neither selected nor operational. The x1/x2 composite cutoffs are frozen before HOLD and
carried unchanged to x1.5 and x3, which promises no control there.

Roles: CLOSED_KEYS declares CENTER_FIT, NORM, CAL, HOLD and ALT, and nothing here draws them. The
only new rows are DIAG draws. Those that stand in for CENTER_FIT and NORM pass through the
accepted fits under the names of those roles, and are then discarded.

DEV: the L24 causal probe of every view, then the locked arms at every declared scale. The second
check covers finite scores, silence before tick 65, a causal prefix and access to the true center.
It reads no target, cutoff, alarm or risk. The L01 kernels index three centers, so the FIT128
reflection is encoded as well, and no locked arm reads it.

Files: --output-dir gets fit.csv, dev.csv, comparison.csv and, written last, stage.json.
--checkpoint-dir, mode 0700, has the private L13 layout with four states. Rows, states and private
paths stay out of --output-dir.
"""
import argparse
import io
import json
import resource
from dataclasses import replace
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l13 as l13
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b10k as b10k
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_center_risk as cr
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, LINEAR_SHARED, MEAN, NORM, OBS_DIM, ONSET, PRETRAIN,
    PRIVATE_SCALE_X2, SHARED_DIM, TICKS)
from experiments.masked_night_linear import PCA
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA)
from experiments.masked_night_train import COMPLETE, resolve_device

WORLD_IDS, INIT_ID, SMOKE_WORLD = (121, 122), 0, b10k.SMOKE_PROFILE.world_id
SCHEMA, STAGE_SCHEMA = "F28_L04_DESIGN_V1", "F28_L04_STAGE_V1"
DESIGN, SCOPE = "INDEPENDENT_FITS_AND_NUISANCE_TRANSPORT", "LOCKED_INDEPENDENT_WORLD"
COMPARISON, COMPARISON_CSV = "COMPARISON", "comparison.csv"
ENCODERS = (JEPA, RECONSTRUCTION, SHUFFLED_JEPA, FROZEN_RANDOM)
VIEWS = (*((l12.TOKEN, arm, l24.WIDTH) for arm in ENCODERS), (l12.DIRECT, PCA, l24.WIDTH))
# Detector inputs by label: a fitted view and the number of its leading columns.
INPUTS = {**{arm: (arm, width) for _, arm, width in VIEWS}, "PCA4": (PCA, 4)}
RAW, KNOWN, STRESS = "RAW", "ODD_KNOWN", "ODD_FIT1024"
ARMS = {RAW: ("MECHANISM_ANCHOR", ic.DEPLOYABLE), KNOWN: ("MECHANISM_ANCHOR", ic.PRIVILEGED),
        STRESS: ("FIXED_ESTIMATED_CENTER_STRESS", ic.DEPLOYABLE)}
X1_5, X3 = "PRIVATE_SCALE_X1_5", "PRIVATE_SCALE_X3"
SCALES = {CLEAN: 1.0, PRIVATE_SCALE_X2: r0.PRIVATE_SCALE, X1_5: 1.5, X3: 3.0}
CALIBRATED, EPISODE = (CLEAN, PRIVATE_SCALE_X2), b15.Case("EPISODE_126_64", 126, 64)
BAND, CENTER_FIT, DEV = range(7200000, 7300000), ic.CENTER_FIT, ic.DEV
# Conditions, generator role and bases of each closed role; its conditions share those bases.
CLOSED = {
    CENTER_FIT: ((CLEAN,), DIAG, 1), NORM: ((CLEAN,), NORM, 32), CAL: (CALIBRATED, CAL, 512),
    HOLD: (CALIBRATED, HOLD, 1024), "HOLD_X1_5": ((X1_5,), HOLD, 1024),
    "HOLD_X3": ((X3,), HOLD, 1024), ALT: (CALIBRATED, ALT, 128),
    "ALT_X1_5": ((X1_5,), ALT, 128), "ALT_X3": ((X3,), ALT, 128)}
CLOSED_KEYS = {
    world: {name: b01.Key(role, first + 2000 * place, n_base)
            for place, (name, (_, role, n_base)) in enumerate(CLOSED.items())}
    for world, first in zip(WORLD_IDS, (7200000, 7250000))}
PROBE = "PROBE"
# DIAG keys of the DEV stage, where CENTER_FIT and NORM name the stand-ins.
DEV_KEYS = {
    world: {PROBE: b01.Key(DIAG, first, len(l24.PROBE_REPLICATES) + 1),
            CENTER_FIT: b01.Key(DIAG, first + 100, 1),
            NORM: b01.Key(DIAG, first + 200, 2 * n_base), DEV: b01.Key(DIAG, first + 300, n_base)}
    for world, first, n_base in (
        (WORLD_IDS[0], 7230000, 4), (WORLD_IDS[1], 7280000, 4), (SMOKE_WORLD, 7290000, 1))}
PARENTS = {
    "F28-L02": {"commit": "b3eba354cf73bbc8a178aa7b3c919e61f278c43e",
                "finding": "ZERO_VARIANTS_ADVANCE"},
    "F28-L03": {"commit": "e6e0c8fcf6966d20c9a96a8fe77fb60de598bc28",
                "finding": "KNOWN_ZERO_MECHANISM_WITHOUT_OPERATIONAL_QUALIFICATION"}}
GATES = (
    "BOTH_WORLDS_QUALIFIED_UNDER_ONE_DESIGN_AND_REVIEWED", "CENTER_FIT_THEN_NORM_THEN_CAL",
    "COMPOSITE_CAL_SEAL_PUBLISHED_AND_REPLAYED", "HOLD_OF_ALL_CONDITIONS_PUBLISHED",
    "ALT_OF_ALL_CONDITIONS", "EACH_WORLD_REPORTED_WITHOUT_POOLING_OR_SELECTION")
SOURCES = (
    "dec26_l4_l01", "dec26_l4_l03", "dec26_l4_l12", "dec26_l4_l13", "dec26_l4_l24",
    "dec26_l4_risk", "dec27_l4_b01", "dec27_l4_b02", "dec27_l4_b03", "dec27_l4_b03_scores",
    "dec27_l4_b10k", "dec27_l4_b15", "dec27_l4_input_center", "dec27_l4_parity_control",
    "dec28_l4_center_risk", "dec28_l4_f28_l04", "jepa_cond/audit_metrics", "masked_night_data",
    "masked_night_jepa", "masked_night_linear", "masked_night_mask_ablation",
    "masked_night_monitor", "masked_night_monitor_run", "masked_night_readout_ablation",
    "masked_night_reconstruction", "masked_night_run", "masked_night_tokens",
    "masked_night_train")
FIT_COLUMNS = ("design_sha256", *b10k.FIT_COLUMNS)
COMPARISON_COLUMNS = (
    "schema", "design_sha256", "scope", "world_id", "condition", "private_scale", "calibrated",
    "input", "view", "width", "dim_matched", "arm", "arm_role", "access", "depends_on_truth",
    "state_sha256", "transform_sha256", "n_norm_base", "n_dev_base", "n_signs", "sign_code_gap",
    "sign_score_gap", "gap_to_raw", "status")


def check_keys():
    """Raise unless all replicates lie in the reserved band and no two roles share one."""
    keys = [key for part in (CLOSED_KEYS, DEV_KEYS) for own in part.values()
            for key in own.values()]
    used = [base for key in keys for base in range(key.first, key.first + key.n_base)]
    l12._match("replicates outside the band", [base for base in used if base not in BAND], [])
    l12._match("number of distinct replicates", len(set(used)), len(used))


def production_profile(world_id):
    """The W101 profile, and so its exact recipe, on one new world."""
    return replace(l12.PRIMARY.screen.profile, name="DEC28_F28_L04", world_id=world_id)


def initial_encoder_sha256(world_id):
    """Digest of the initial encoder, replayed from its key without any row."""
    encoder = a0._random_encoder(
        a0.initial_generator(e0.SEED, world_id, INIT_ID), e0.ARCHITECTURE)
    return a0.state_sha256(a0._cpu_state(encoder))


def resources(recipe):
    """Projected counts of one world. Each later path is encoded once per arm: x, then 2c - x."""
    paths = sum(n_base * len(conditions) * (1 if name == NORM else len(b01.SIGNS))
                for name, (conditions, _, n_base) in CLOSED.items() if name != CENTER_FIT)
    rows = paths * TICKS * len(ARMS)
    return {
        "host": "L4", "concurrent_worlds": 1, "trained_fits": len(ENCODERS) - 1,
        "updates_per_trained_fit": recipe.updates, "batch_rows": recipe.batch_size,
        "frozen_fits": 1, "linear_fits": 1, "later_paths": paths,
        "later_encoder_rows_per_view": rows,
        "later_cache_bytes": rows * b01.WIDTH * np.dtype(np.float64).itemsize * len(VIEWS),
        "seconds": "MEASURED_IN_STAGE_JSON_NOT_PROJECTED"}


def comparison_design():
    """The downstream detector comparison, fixed before any outcome of a new world."""
    controls = [arm for _, arm, _ in VIEWS if arm != JEPA]
    return {
        "detector": kernels.DIAGONAL, "windows": kernels.WINDOWS, "clock": dict(l12.HORIZON),
        "alpha": pc.ALPHA, "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY",
        "primary_endpoint": pc.PLUS, "separate_reading": pc.BASE_ANY, "endpoints": pc.ENDPOINTS,
        "inputs": {label: {"view": view, "width": width, "dim_matched": width == l24.WIDTH}
                   for label, (view, width) in INPUTS.items()},
        "arms": {name: {**ic.ARMS[name]._asdict(), "role": role, "access": access}
                 for name, (role, access) in ARMS.items()},
        "operational_finalist": None,
        "scales": {name: {"private_scale": scale, "first_tick": ONSET + 1,
                          "cutoff": "OWN_COMPOSITE" if name in CALIBRATED else "TRANSPORTED"}
                   for name, scale in SCALES.items()},
        "cutoff": "LARGER_OF_THE_X1_AND_X2_RANK_CUTOFFS_PER_WORLD_INPUT_ARM_AND_ENDPOINT",
        "transport": "NO_RECALIBRATION_AND_NO_CLAIM_OF_CONTROL_AT_UNSEEN_SCALES",
        "alternative": {"target": MEAN, "kl_alt_null": b01.KL, "space": "LINEAR_SOURCE",
                        "first_tick": EPISODE.first, "last_tick": EPISODE.last},
        "readings": ["HOLD_RISK", "PREALARM", "BEFORE_OFFSET_HIT", "CONDITIONAL_DELAY",
                     "CAPPED_LOSS"],
        "paired_within_condition": {
            "arm_minus_raw": [[name, RAW] for name in ARMS if name != RAW],
            "jepa_minus_matched_control": [[JEPA, control] for control in controls]},
        "pca4": "SEPARATE_DIMENSION_UNMATCHED_READING_WITHOUT_MATCHED_CONTRAST",
        "summary": "DIRECTION_AND_RANGE_OF_EACH_WORLD_NEVER_POOLED",
        "selection": "NONE_ON_HELD_OUT_OUTCOMES"}


def design():
    """Every choice fixed before a new world is drawn, as strict JSON with its design_sha256."""
    check_keys()
    profile, root = production_profile(WORLD_IDS[0]), Path(__file__).parent
    payload, recipe = e0.recipe_payload(profile), profile.recipe
    last = {arm: recipe.epochs for arm in ENCODERS if arm != FROZEN_RANDOM}
    body = b03._plain({
        "schema": SCHEMA, "design": DESIGN, "status": "LOCKED_BEFORE_ANY_NEW_WORLD_ROW",
        "parents": PARENTS, "cell": LINEAR_SHARED, "seed": e0.SEED, "world_ids": WORLD_IDS,
        "smoke_world_id": SMOKE_WORLD, "init_id": INIT_ID, "device": l12.PRIMARY.device,
        "recipe": payload, "recipe_sha256": risk._json_sha256(payload),
        "recipe_lineage": {"world_id": l12.PRIMARY.screen.profile.world_id,
                           "source_csv_sha256": l12.PRIMARY.source_sha256},
        "checkpoint_rule": PROTOCOL.checkpoint_rule,
        "selected_epoch": {**last, FROZEN_RANDOM: 0},
        "views": [{"readout": readout, "arm": arm, "width": width,
                   "control": e0.CONTROLS[arm][0], "loss_units": e0.CONTROLS[arm][1],
                   "encoder_fit_role": PRETRAIN,
                   "readout_fit_role": PRETRAIN if readout == l12.TOKEN else l03.NOT_FITTED}
                  for readout, arm, width in VIEWS],
        "initial_encoder_sha256": {
            str(world): initial_encoder_sha256(world) for world in (*WORLD_IDS, SMOKE_WORLD)},
        "fit_replicate": 0, "band": [BAND.start, BAND.stop],
        "closed_roles": {str(world): {
            name: {**key._asdict(), "conditions": CLOSED[name][0]} for name, key in keys.items()}
            for world, keys in CLOSED_KEYS.items()},
        "dev_roles": {str(world): {name: key._asdict() for name, key in keys.items()}
                      for world, keys in DEV_KEYS.items()},
        "expected_files": {
            "published": [b10k.FIT_CSV, b10k.DEV_CSV, COMPARISON_CSV, b10k.STAGE_JSON],
            "private": [e0.MANIFEST, *(f"{arm}.pt" for arm in ENCODERS)]},
        "comparison": comparison_design(), "release_gates": GATES,
        "projected_resources_per_world": resources(recipe),
        "sources": {name: e0._sha256((root / f"{name}.py").read_bytes()) for name in SOURCES}})
    return {**body, "design_sha256": risk._json_sha256(body)}


def read_design(path, published):
    """The published digest, if the file has it and this code gives every choice again."""
    found, expected = json.loads(Path(path).read_text()), design()
    if not isinstance(found, dict):
        raise ValueError("design must be a JSON object")
    digest = found.pop("design_sha256", None)
    l12._match("design content sha256", risk._json_sha256(found), digest)
    l12._match("published design sha256", digest, published)
    del expected["design_sha256"]
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"design {name}", found.get(name), expected.get(name))
    return digest


def unit_for(world_id, device):
    """Unit of world 121 or 122 on the W101 device; None is the smoke unit."""
    if world_id is not None and world_id not in WORLD_IDS:
        raise ValueError(f"world_id must be one of {WORLD_IDS}, got {world_id!r}")
    device = str(resolve_device(device))
    if world_id is None:
        scope, profile = l03.SMOKE_ONLY, replace(b10k.SMOKE_PROFILE, name="DEC28_F28_L04_SMOKE")
    else:
        l12._match("device", device, l12.PRIMARY.device)
        scope, profile = SCOPE, production_profile(world_id)
    return b10k.Unit(scope, profile, device, DEV_KEYS[profile.world_id][PROBE].first)


def describe(unit, rows, design_sha256):
    """The B10 identity of one fit and its manifest fields, both bound to this design."""
    own = {"design": DESIGN, "design_sha256": design_sha256}
    shared, fixed = b10k.describe(unit, rows)
    return {**shared, **own}, {**fixed, **own}


def fit_unit(unit, design_sha256):
    """(fit table, {arm: ArmResult}, private manifest) of one L13 fit per encoder, then PCA."""
    rows, results, fits = b10k.fit_rows(unit), {}, []
    shared, fixed = describe(unit, rows, design_sha256)
    for arm in ENCODERS:
        results[arm], row, _ = l13.fit_encoder(arm, rows, unit.profile, INIT_ID, unit.device)
        fits.append(row)
        print(f"{arm} fit={row['status']}", flush=True)
    expected = initial_encoder_sha256(unit.profile.world_id)
    for arm, result in results.items():
        l12._match(f"{arm} initial encoder", result.digests["initial_encoder"], expected)
    fields, _ = e0._linear(PCA, rows[PRETRAIN])
    control, loss_units = e0.CONTROLS[PCA]
    fits.append({
        **fields, "record": l03.FIT, "arm": PCA, "readout": l03.DIRECT, "dim": l24.WIDTH,
        "control": control, "loss_units": loss_units, "role": PRETRAIN,
        "encoder_fit_role": PRETRAIN, "readout_fit_role": l03.NOT_FITTED,
        "status": fields["fit_status"]})
    manifest = {
        **fixed, "token_pca_sha256": {row["arm"]: row.get("readout_sha256") for row in fits[:-1]},
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    table = pd.DataFrame([{**shared, **row} for row in fits], columns=list(FIT_COLUMNS))
    return table, results, manifest


def load_fit(path, sha256, expected):
    """{arm: row} of the exact fit table, with the five views and expected fields on every row."""
    data = Path(path).read_bytes()
    l12._match("fit CSV sha256", e0._sha256(data), sha256)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    l12._match("fit rows", list(zip(table["readout"], table["arm"], table["dim"])), list(VIEWS))
    source = table.set_index("arm").to_dict("index")
    for (arm, row), (name, value) in product(source.items(), expected.items()):
        l12._match(f"fit {arm} {name}", row.get(name), value)
    return source


def load_views(unit, fit_csv, directory, *, design_sha256, fit_sha256, manifest_sha256):
    """{arm: FrozenView} of the five verified views; any lineage mismatch raises ValueError."""
    rows = b10k.fit_rows(unit)
    shared, fixed = describe(unit, rows, design_sha256)
    source = load_fit(fit_csv, fit_sha256, {**shared, "role": PRETRAIN, "status": COMPLETE})
    found = l12.check_manifest(directory, {**fixed, "csv_sha256": fit_sha256})
    l12._match("manifest sha256", found, manifest_sha256)
    initial = initial_encoder_sha256(unit.profile.world_id)
    for arm in ENCODERS:
        l12._match(f"fit {arm} initial encoder", source[arm]["initial_encoder_sha256"], initial)
    screen = replace(l12.PRIMARY.screen, profile=unit.profile)
    study = l12.Study(screen, INIT_ID, unit.device, len(VIEWS), fit_sha256)
    families = {arm: l12.load_encoder(arm, directory, rows, study, source[arm], unit.device)
                for arm in ENCODERS}
    families[PCA] = l12.linear_family(rows[PRETRAIN])
    provenance = {**shared, "source_csv_sha256": fit_sha256, "manifest_sha256": manifest_sha256}
    views = {}
    for key in VIEWS:
        arm, neural, family = key[1], key[0] == l12.TOKEN, families[key[1]]
        view, trained = family.views[key], neural and key[1] != FROZEN_RANDOM
        l24._check_fit(key, view.fields)
        for name in ("state_sha256", "fitted_pretrain_sha256"):
            l12._match(f"fit {arm} {name}", source[arm][name], view.fields[name])
        fields = {**provenance, **view.fields, "needs_checkpoint": neural,
                  "needs_readout_fit": neural,
                  "checkpoint_rule": PROTOCOL.checkpoint_rule if trained else l24.NOT_APPLICABLE}
        views[arm] = l24.FrozenView(MappingProxyType(fields), family.encode, view.project)
    return views


def load_frozen(world_id, publication, directory, *, stage_sha256, design_sha256, device):
    """Views of a QUALIFIED world, from the reviewed digests of its stage.json and this design."""
    unit, publication = unit_for(world_id, device), Path(publication)
    l12._match("design sha256", design()["design_sha256"], design_sha256)
    data = (publication / b10k.STAGE_JSON).read_bytes()
    l12._match("stage sha256", e0._sha256(data), stage_sha256)
    stage = json.loads(data)
    names = "schema", "status", "world_id", "init_id", "design_sha256"
    expected = STAGE_SCHEMA, b10k.QUALIFIED, unit.profile.world_id, INIT_ID, design_sha256
    l12._match("stage outcome", tuple(stage.get(name) for name in names), expected)
    files = b10k.FIT_CSV, b10k.DEV_CSV, COMPARISON_CSV
    l12._match("stage files", sorted(stage["files"]), sorted(files))
    for name, digest in stage["files"].items():
        l12._match(f"{name} sha256", e0._sha256((publication / name).read_bytes()), digest)
    return load_views(
        unit, publication / b10k.FIT_CSV, directory, design_sha256=design_sha256,
        fit_sha256=stage["files"][b10k.FIT_CSV], manifest_sha256=stage["manifest_sha256"])


def scale_private(paths, factor):
    """Copy of linear paths (..., 375, 64) with the private columns scaled from tick 126 on."""
    scaled = paths.copy()
    scaled[..., ONSET:, SHARED_DIM:] *= factor
    return scaled


def encode(views, rows, centers):
    """{view: (base, sign, endpoint, tick, 8) codes} of observed rows and their reflections."""
    shape = (*rows.shape[:2], 1 + len(centers), TICKS, b01.WIDTH)
    found = ic.encode(views, rows.reshape(-1, TICKS, OBS_DIM), centers)
    return {view: codes.reshape(shape) for view, codes in found.items()}


def leading(fit, width):
    """The diagonal fit of the first width columns, which is elementwise in the columns."""
    part = {name: getattr(fit.reference, name)[:width] for name in ("center", "scale", "active")}
    return replace(fit, reference=replace(fit.reference, **part))


def page_scores(name, fit, codes, width):
    """(base, sign, 375) locked Page scores of one arm on the leading columns."""
    return np.concatenate(list(
        cr.path_scores(name, leading(fit, width), codes[..., :width], ic.CENTERS)))


def comparison_table(unit, views, design_sha256):
    """Access and causality of every locked arm on DIAG rows; a failed check raises ValueError."""
    world, table = unit.profile.world_id, []
    plan = ic.Plan(DESIGN, world, DEV_KEYS[world])
    centers = ic.fit_centers(plan, cr.SOURCE)[1]
    norm = encode(views, ic.draw(plan, NORM, cr.SOURCE)[:, None], centers)
    fits = {(view, name): ic.fit_arm(name, norm[view][:, 0], role=NORM)
            for view, name in product(views, ARMS)}
    paths = ic.draw(plan, DEV, cr.SOURCE)
    shared = {
        "schema": STAGE_SCHEMA, "design_sha256": design_sha256, "scope": unit.scope,
        "world_id": world, "n_norm_base": plan.keys[NORM].n_base, "n_dev_base": len(paths),
        "n_signs": len(b01.SIGNS)}
    for condition, scale in SCALES.items():
        rows = np.stack([sign * scale_private(paths, scale) for sign in b01.SIGNS], axis=1)
        codes, later = (encode(views, part, centers) for part in (rows, cr.change_future(rows)))
        cohort = cr.Cohort(DESIGN, DEV, condition, plan.keys[DEV])
        for label, (view, width) in INPUTS.items():
            scores = {name: page_scores(name, fits[view, name], codes[view], width)
                      for name in ARMS}
            for name, (role, access) in ARMS.items():
                fit = fits[view, name]
                again = page_scores(name, fit, later[view], width)
                # The truth probe and the code gap read all eight columns, which include the four.
                checked = cr.witness(name, cohort, fit, norm[view], codes[view],
                                     (scores[name], again, scores[RAW]), False)
                l12._match(f"{name} access", checked["depends_on_truth"], access == ic.PRIVILEGED)
                table.append({
                    **shared, "condition": condition, "private_scale": scale,
                    "calibrated": condition in CALIBRATED, "input": label, "view": view,
                    "width": width, "dim_matched": width == l24.WIDTH, "arm": name,
                    "arm_role": role, "access": access,
                    "state_sha256": views[view].fields["state_sha256"],
                    "transform_sha256": b02.transform_sha256(leading(fit, width), b02.DIAGONAL),
                    **checked})
    return pd.DataFrame(table, columns=list(COMPARISON_COLUMNS))


def _execute(unit, design_sha256, output, directory, record):
    """Fit and freeze, reload from disk, probe, then check the locked arms on DEV rows."""
    files, profile = record["files"], record["profile"]
    with b10k._stage(record, b10k.FIT):
        table, results, manifest = fit_unit(unit, design_sha256)
        record["fit_status"] = dict(zip(table["arm"], table["status"]))
        record["selected_epoch"] = {arm: found.selected_epoch for arm, found in results.items()}
        profile["fit_seconds"] = {
            arm: round(found.fit.wall_seconds, 3) for arm, found in results.items()}
        files[b10k.FIT_CSV] = e0.publish(table, output / b10k.FIT_CSV, checkpoint_dir=directory,
                                         results=results, manifest=manifest)
        record["manifest_sha256"] = e0._sha256((directory / e0.MANIFEST).read_bytes())
    if set(record["fit_status"].values()) != {COMPLETE}:
        return
    with b10k._stage(record, b10k.RELOAD):
        views = load_views(
            unit, output / b10k.FIT_CSV, directory, design_sha256=design_sha256,
            fit_sha256=files[b10k.FIT_CSV], manifest_sha256=record["manifest_sha256"])
    with b10k._stage(record, b10k.DEV):
        table = b10k.dev_table(unit, views)
        record["probe_status"] = dict(zip(table["arm"], table["probe_status"]))
        files[b10k.DEV_CSV] = e0.publish(table, output / b10k.DEV_CSV)
        profile["encode_rows"] = b01.ENCODE_ROWS
        profile["encode_seconds"] = b10k.encode_seconds(unit, views)
    if set(record["probe_status"].values()) != {l24.PASS}:
        return
    with b10k._stage(record, COMPARISON):
        table = comparison_table(unit, views, design_sha256)
        files[COMPARISON_CSV] = e0.publish(table, output / COMPARISON_CSV)
    record["status"] = b10k.QUALIFIED


def run_unit(unit, design_sha256, output, directory, *, code_commit):
    """Run one unit once and return the record that stage.json keeps, also after an error."""
    record = {
        "schema": STAGE_SCHEMA, "status": b10k.FAILED, "stage": None, "error": None,
        "scope": unit.scope, "design_sha256": design_sha256, "seed": e0.SEED,
        "world_id": unit.profile.world_id, "init_id": INIT_ID, "device": unit.device,
        "code_commit": code_commit, "fit_status": {}, "selected_epoch": {}, "probe_status": {},
        "files": {}, "manifest_sha256": None, "closed_roles_drawn": False,
        "profile": {"seconds": {}},
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    output.mkdir()
    try:
        _execute(unit, design_sha256, output, directory, record)
    except BaseException as error:
        # The message can name a private path, so only the type is published.
        record["error"] = type(error).__name__
        raise
    finally:
        record["profile"]["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if unit.device.startswith("cuda"):
            peak = torch.cuda.max_memory_allocated(unit.device)
            record["profile"]["peak_cuda_bytes"] = peak
        with open(output / b10k.STAGE_JSON, "x") as file:
            file.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def _parser():
    """Command line of both stages."""
    parser = argparse.ArgumentParser(description="F28-L04-K locked design and fit qualification")
    stages = parser.add_subparsers(dest="stage", required=True)
    options = stages.add_parser("design")
    options.add_argument("--output", type=Path, required=True, help="new design JSON")
    options = stages.add_parser("fit")
    world = options.add_mutually_exclusive_group(required=True)
    world.add_argument("--world-id", type=int, choices=WORLD_IDS)
    world.add_argument("--smoke", action="store_true", help="reduced run on the smoke world")
    options.add_argument("--design", type=Path, required=True, help="file of stage design")
    options.add_argument("--design-sha256", type=pc._digest, required=True,
                         help="its reviewed design_sha256")
    options.add_argument("--device", required=True, help="cuda:0, or also cpu with --smoke")
    options.add_argument("--code-commit", type=b01._commit, required=True,
                         help="full SHA-1 of the checkout that runs this module")
    options.add_argument("--output-dir", type=Path, required=True,
                         help="new directory of the reviewed tables and stage.json")
    options.add_argument("--checkpoint-dir", type=Path, required=True,
                         help="new private local directory of the four states")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.stage == "design":
        e0._check_new(args.output)
        body = design()
        b03.write_seal(body, args.output)
        print(f"{args.output.name} design_sha256={body['design_sha256']}")
        return 0
    if args.output_dir.resolve() == args.checkpoint_dir.resolve():
        parser.error("--output-dir and --checkpoint-dir must differ")
    for path in (args.output_dir, args.checkpoint_dir):
        e0._check_new(path)
    unit = unit_for(args.world_id, args.device)
    digest = read_design(args.design, args.design_sha256)
    record = run_unit(
        unit, digest, args.output_dir, args.checkpoint_dir, code_commit=args.code_commit)
    stage = e0._sha256((args.output_dir / b10k.STAGE_JSON).read_bytes())
    print(f"profile={json.dumps(record['profile'], sort_keys=True)}")
    print(f"{record['status']} world_id={record['world_id']} stage={record['stage']} "
          f"stage_sha256={stage}")
    return 0 if record["status"] == b10k.QUALIFIED else 1


if __name__ == "__main__":
    raise SystemExit(main())
