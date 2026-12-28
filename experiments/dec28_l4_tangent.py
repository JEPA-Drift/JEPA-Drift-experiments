"""R29-L01: tangent-linear control of the odd codes of the frozen W101 views.

CLI: python -m experiments.dec28_l4_tangent STAGE
    synthetic  an affine and an untrained neural view of the toy world; nothing is written
    lock       --output JSON: roles, centers, derivative rule and target shift, on the CPU
    qualify    --lock JSON --lock-sha256 HEX --source-csv CSV --checkpoint-dir DIR
               --device cuda:0 --code-commit SHA --output-dir DIR --private-dir DIR
Exit status is 0 for a complete stage, even if a control is withheld, so read the status of
TANGENT_READY.json and of every control in it. A mismatch of identity, role, causality or access
raises. Nothing is trained, and no stage draws or reads CAL, HOLD or ALT.

Codes: O_c(x) = (phi(x) - phi(2c - x)) / 2 is the odd code of F28-L01, and T_c(x) = (x - c) J is
its tangent, with J (64, 8) the Jacobian of phi at c. phi is the whole frozen map: PRETRAIN
normalization, encoder, column tokens, and TOKEN_PCA center and loadings. An affine phi has
O_c = T_c. The central difference of phi about c is O_c at that step, so the derivative check
also shows that the two codes agree near c.

Derivative: reverse mode through a float64 CPU copy of the loaded weights in eval mode. The copy
skips only the float32 rounding of the deployed map, which has no useful derivative. Rows are
finite, so the missing indicator is False and constant. The copy must first give the codes of the
deployed view. RULE fixes the difference steps and tolerances in the lock, before any result. A
failed check withholds the tangent with its reason. No difference quotient or fitted map
replaces it.

Centers: FIT1024, the primary one, and FIT128 are the operational CENTER_FIT means of F28-L01,
reused with their published digests. TRUE_CENTER is the generator mean, zero, and privileged. The
PRETRAIN mean is no center here, as the encoders were fitted on those rows.

Scales: O and T each take the population scale of their own codes on a fresh NORM, about a nominal
center of zero. Width stays 8 and nothing is whitened. The rank fields tell how many directions a
tangent has. Ranks and checks read J per PRETRAIN standard deviation of each input column.

Diagnostics: fresh null DEV rows. The gap fields compare T with O in the units of O. The response
is the mean code change when the privileged MEAN target shift is added to every DEV row. It is no
ALT draw and gives no recall, risk or delay.
"""
import argparse
import copy
import inspect
import json
import resource
import time
from dataclasses import asdict, dataclass, replace
from functools import partial
from pathlib import Path
from types import MappingProxyType
from typing import Callable, NamedTuple, Optional

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_transfer as pt
from experiments import masked_night_data as d0
from experiments import masked_night_jepa as j0
from experiments import masked_night_linear as c0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_tokens as m0
from experiments import masked_night_train as j1
from experiments.masked_night_data import ALT, CAL, DIAG, HOLD, NORM, OBS_DIM, ONSET, PRETRAIN
from experiments.masked_night_reconstruction import FROZEN_RANDOM, array_sha256, state_sha256

WORK, SCHEMA = "R29-L01", "R29_L01_TANGENT_V1"
DESIGN = "TANGENT_OF_THE_FROZEN_MAP_AT_ONE_CENTER"
W101, SYNTHETIC = "W101_TANGENT_DEV", ic.SYNTHETIC
NULL, PRIMARY_CENTER = "SOURCE", "FIT1024"
CENTER_FIT, DEV = ic.CENTER_FIT, ic.DEV
SHIFTED, LATER = "DEV_TARGET_SHIFT", "DEV_LATER_ROWS_CHANGED"
REUSED, FRESH, FIXTURE = "REUSED_HISTORICAL_F28_L01", "FRESH_R29_L01", "SYNTHETIC_FIXTURE"
QUALIFIED = "QUALIFIED"
PRIMAL_MISMATCH = "WITHHELD_PRIMAL_MISMATCH"
UNSUPPORTED = "WITHHELD_UNSUPPORTED_DERIVATIVE"
NONFINITE = "WITHHELD_NONFINITE_DERIVATIVE"
UNSTABLE = "WITHHELD_UNSTABLE_DERIVATIVE"
NO_ACTIVE = "WITHHELD_NO_ACTIVE_COLUMN"
READY, PARTIAL, WITHHELD = "READY", "PARTIAL", "WITHHELD"
READY_FILE, TABLE_FILE = "TANGENT_READY.json", "TANGENT_DIAGNOSTICS.csv"
ARRAYS_FILE = "tangents.npz"
RANDOM = (l12.TOKEN, FROZEN_RANDOM, b01.WIDTH)
F28_LOCK = Path(__file__).resolve().parents[1] / "results" / "dec28_l4_f28_l01" / "LOCK.json"
F28_SHA256 = "c02b3e4fcabbdf3d56dac04e0f4af281a2b3aa4fe434440188429b3168d054a2"
PLANS = {
    W101: ic.Plan(W101, b01.UNIT.world_id, {
        CENTER_FIT: ic.PLANS[ic.W101].keys[CENTER_FIT], NORM: b01.Key(NORM, 4900000, 32),
        DEV: b01.Key(DIAG, 4901000, 4)}),
    SYNTHETIC: ic.PLANS[ic.SYNTHETIC]}
ODD = {arm.center: name for name, arm in ic.ARMS.items() if arm.latent == ic.ZERO}
RULE = {
    "estimate": "CENTRAL_DIFFERENCE_BY_INPUT_COLUMN",
    "step_unit": "PRETRAIN_STANDARD_DEVIATION_OF_THE_COLUMN",
    "gap": "MAX_ABSOLUTE_ERROR_OVER_MAX_ABSOLUTE_JACOBIAN_ENTRY",
    "coarse_step": 1e-3, "coarse_use": "RECORDED_ONLY",
    "decision_step": 1e-4, "decision_rtol": 1e-5,
    "deployed_step": 1e-2, "deployed_rtol": 1e-2,
    "primal_rows": 64, "primal_rtol": ic.CODE_RTOL,
    "use": "DIAGNOSTIC_ONLY_NEVER_A_SUBSTITUTE_JACOBIAN"}
CHECKS = {"primal_gap_at_center": RULE["primal_rtol"], "fd_gap": RULE["decision_rtol"],
          "deployed_fd_gap": RULE["deployed_rtol"]}
ACCESS_RTOL, CHUNK, REPEATS = 1e-12, 256, 5
SCOPE = {
    "data": "SYNTHETIC_ONLY", "claim": "QUALIFICATION_OF_A_MECHANISTIC_CONTROL",
    "worlds": 1, "initializations": 1, "encoder_training": "NONE", "surrogate": "NONE",
    "final_roles_read": [], "detection_and_calibration": "NOT_EVALUATED",
    "target_shift": "DEV_DIAGNOSTIC_NOT_FINAL_ALT",
    "frozen_random": "CONTROL_ONLY_NO_EVIDENCE_OF_LEARNING"}
NOT_USED = {
    "PRETRAIN_MEAN_AS_CENTER": "NOT_INDEPENDENT_OF_THE_ENCODER_FIT",
    "HISTORICAL_CODE_CACHES": "NOT_READ_THEY_HOLD_CODES_AT_X_AND_MINUS_X_ONLY"}
IDENTITY = (
    "readout", "checkpoint_epoch", "state_sha256", "normalizer_sha256", "readout_sha256")
PAIRED = ("n_active", "null_mean_norm", "null_variance", "response_norm", "effective_rank",
          "transform_sha256")
COLUMNS = (
    "schema", "plan", "lock_sha256", "declared_code_commit", "view", "center", "center_role",
    "access", "status", "limitation", "width", "center_sha256", "tangent_sha256", "primal_gap",
    "primal_gap_at_center", "fd_gap_coarse", "fd_gap", "deployed_fd_gap", "jacobian_rank",
    "jacobian_effective_rank", "largest_singular_value", "smallest_singular_value",
    "depends_on_truth", "affine_gap", "gap_rms", "gap_relative", "gap_max",
    *(f"{kind}_{name}" for kind in ("odd", "tangent") for name in PAIRED), "response_gap",
    "response_cosine")


@dataclass(frozen=True, eq=False)
class SmoothMap:
    """Float64 torch form of one frozen map: ((features((x - mean) * gain) - center) @ loadings."""
    features: Callable
    mean: np.ndarray
    gain: np.ndarray
    center: np.ndarray
    loadings: np.ndarray

    def __call__(self, rows):
        mean, gain, center, loadings = (torch.tensor(part, dtype=torch.float64) for part in (
            self.mean, self.gain, self.center, self.loadings))
        return (self.features((rows - mean) * gain) - center) @ loadings

    @property
    def unit(self):
        """PRETRAIN standard deviation of each raw column, 1 for a column without gain."""
        return np.divide(1.0, self.gain, out=np.ones(OBS_DIM), where=self.gain > 0)


@dataclass(frozen=True, eq=False)
class Tangent:
    """Frozen T_c, called with raw rows (n, 64) and giving codes (n, 8), each from its own row."""
    center: np.ndarray
    jacobian: np.ndarray

    def __call__(self, rows):
        return (l24._check("rows", rows, OBS_DIM) - self.center) @ self.jacobian

    @property
    def sha256(self):
        """Digest of the center and the Jacobian."""
        return l12.pair_sha256(self.center, self.jacobian)


class Control(NamedTuple):
    """One deployed view, its smooth form, its verified identity and its loaded model."""
    view: Callable
    smooth: SmoothMap
    identity: dict
    affine: bool = False
    model: Optional[torch.nn.Module] = None


class Derivative(NamedTuple):
    """Tangent of one view and center, None if a check withheld it, and its table fields."""
    tangent: Optional[Tangent]
    fields: dict


def make_tangent(center, jacobian):
    """Tangent over immutable copies of a center (64,) and a Jacobian (64, 8)."""
    shapes = np.shape(center), np.shape(jacobian)
    l12._match("tangent shapes", shapes, ((OBS_DIM,), (OBS_DIM, b01.WIDTH)))
    return Tangent(ic._frozen(center), ic._frozen(jacobian).reshape(OBS_DIM, b01.WIDTH))


def read_published(path=F28_LOCK):
    """Content of the published F28-L01 lock, the lineage of the encoders and FIT centers."""
    lock = json.loads(Path(path).read_text())
    digest = lock.pop("lock_sha256", None)
    l12._match("F28-L01 lock digest", digest, F28_SHA256)
    l12._match("F28-L01 lock content", risk._json_sha256(lock), digest)
    return lock


def target_shift(plan):
    """(Target, (64,) mean shift) of the MEAN change; generator-side and diagnostic only."""
    world = d0.make_world(e0.SEED, plan.world_id)
    target = d0.make_target(world, d0.MEAN, b01.KL)
    return target, d0.target_moments(world, target)[0]


def make_lock(plan, published):
    """Every choice fixed before a derivative; published is the F28-L01 lock, None for toys."""
    ic.check_disjoint(plan)
    fitted, centers = ic.fit_centers(plan, NULL)
    digests = {name: array_sha256(value) for name, value in centers.items()}
    if published is not None:
        for name in fitted:
            l12._match(f"F28-L01 {name} center", digests[name],
                       published["centers"][NULL][name]["center_sha256"])
    target, shift = target_shift(plan)
    origin = dict.fromkeys(plan.keys, FIXTURE if published is None else FRESH)
    if published is not None:
        origin[CENTER_FIT] = REUSED
    modules = ic, b01, b02, b03, l12, l24, pt, d0, m0, j0, j1, a0, c0, e0, monitor
    files = [Path(__file__), Path(inspect.getfile(inspect.unwrap(l12.column_latents))),
             *(Path(module.__file__) for module in modules)]
    body = b03._plain({
        "schema": SCHEMA, "work_item": WORK, "design": DESIGN, "plan": plan.name,
        "status": "LOCKED_BEFORE_ANY_DERIVATIVE", "scope": SCOPE, "rule": RULE,
        "f28_l01_lock_sha256": None if published is None else F28_SHA256,
        "roles": {role: {**ic.identity(key, plan.world_id, ic.ROWS[role]),
                         "allocation": origin[role]} for role, key in plan.keys.items()},
        "closed_roles": [CAL, HOLD, ALT],
        "centers": {name: {"sha256": digest, "access": ic.access(ODD[name]),
                           "primary": name == PRIMARY_CENTER}
                    for name, digest in digests.items()},
        "normalization": {"fit_role": NORM, "geometry": b02.DIAGONAL, "latent_center": ic.ZERO,
                          "scale": "POPULATION_SD_OF_THE_OWN_CODES"},
        "views": [*(arm for _, arm, _ in risk.VIEWS), FROZEN_RANDOM],
        "frozen_random": "ONLY_AS_A_VERIFIED_L12_VIEW",
        "target_shift": {
            "use": "ADDED_TO_EVERY_NULL_DEV_ROW", "access": "PRIVILEGED_GENERATOR_TARGET",
            "final_alt": False, "kl_alt_null": b01.KL, "shift_sha256": array_sha256(shift),
            "target_sha256": risk._json_sha256(asdict(target))},
        "tolerances": {"affine": ic.AFFINE_RTOL, "access": ACCESS_RTOL, "causal": 0.0},
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})
    return {**body, "lock_sha256": risk._json_sha256(body)}


def read_lock(path, digest, plan, published):
    """The published lock, if this code, its roles and the F28-L01 lineage give it again."""
    lock, expected = json.loads(Path(path).read_text()), make_lock(plan, published)
    l12._match("published lock sha256", lock.get("lock_sha256"), digest)
    for name in dict.fromkeys((*expected, *lock)):
        l12._match(f"lock {name}", lock.get(name), expected.get(name))
    return lock


def freeze(families, keys, provenance):
    """{arm: FrozenView} of the wanted views that some verified L12 family has."""
    views = {}
    for key in keys:
        for family in families:
            if key in family.views:
                view = family.views[key]
                l24._check_fit(key, view.fields)
                views[key[1]] = l24.FrozenView(
                    MappingProxyType({**provenance, **view.fields}), family.encode, view.project)
    return views


def describe_view(view, verified_by):
    """Lineage fields of one view and the record that verified them."""
    return {**{name: view.fields.get(name) for name in IDENTITY}, "verified_by": verified_by}


def neural_control(view, model, normalizer, pretrain, *, device, verified_by):
    """Control of a TOKEN_PCA view from the loaded model, if every digest is that of the view.

    The token center and loadings are those of the L12 readout, found again on PRETRAIN.
    """
    arm = view.fields["arm"]
    tokens = l12.column_latents(model, normalizer, pretrain, device=device)
    center, basis, _ = l12.nested_basis(tokens)
    loadings = basis[:, :b01.WIDTH].copy()
    found = {"state_sha256": state_sha256(model.state_dict()),
             "normalizer_sha256": l12.pair_sha256(normalizer.mean, normalizer.scale),
             "readout_sha256": l12.pair_sha256(center, loadings)}
    for name, digest in found.items():
        l12._match(f"{arm} {name}", digest, view.fields[name])
    source = getattr(model, "online", model)
    if any(module.training for module in source.modules()):
        raise ValueError(f"{arm} must be in eval mode")
    encoder = copy.deepcopy(source).to("cpu", torch.float64).requires_grad_(False)

    def features(values):
        """Column tokens (n, 512) of normalized rows without a missing entry."""
        missing = torch.zeros_like(values, dtype=torch.bool)
        return encoder(values, missing, j0.ALL_COLUMNS).flatten(1)

    smooth = SmoothMap(features, normalizer.mean, 1.0 / normalizer.scale, center, loadings)
    return Control(view, smooth, describe_view(view, verified_by), model=model)


def linear_control(view, pretrain, verified_by):
    """Control of the PCA view, whose PRETRAIN fit must have the digest of the view."""
    encoder = c0.fit_pca(pretrain, PRETRAIN, b01.WIDTH)
    state = "".join(map(array_sha256, (encoder.mean, encoder.gain, encoder.weights)))
    l12._match("PCA state_sha256", e0._sha256(state.encode()), view.fields["state_sha256"])
    smooth = SmoothMap(lambda values: values, encoder.mean, encoder.gain, np.zeros(OBS_DIM),
                       encoder.weights)
    return Control(view, smooth, describe_view(view, verified_by), affine=True)


def load_controls(source_csv, directory, *, device, lineage):
    """({arm: Control}, {arm: reason it is unavailable}) of the verified W101 views.

    The views are built as in l24.load_views, from one L12 verification that also covers the
    frozen random encoder. The four accepted views must have the F28-L01 lineage.
    """
    device = j1.resolve_device(device)
    l12._match("device", str(device), l12.PRIMARY.device)
    families, provenance = l12.freeze_families(l12.PRIMARY, source_csv, directory, device)
    views = freeze(families, (*risk.VIEWS, RANDOM), provenance)
    pt.check_views({arm: views[arm] for _, arm, _ in risk.VIEWS if arm in views}, lineage)
    pretrain = l12.a1._fit_rows(l12.CELL, l12.PRIMARY.screen.profile)[PRETRAIN]
    l12._match("PRETRAIN rows", array_sha256(pretrain), provenance["pretrain_sha256"])
    controls = {}
    for arm, view in views.items():
        verified_by = "F28_L01_LOCK"
        if arm == FROZEN_RANDOM:
            verified_by = "L05_TABLE_AND_L13_MANIFEST"
        if view.fields["readout"] != l12.TOKEN:
            controls[arm] = linear_control(view, pretrain, verified_by)
            continue
        _, checkpoint, model = e0.load_private_arm(directory, arm, device=device)
        controls[arm] = neural_control(view, model, checkpoint.normalizer, pretrain,
                                       device=device, verified_by=verified_by)
    missing = {} if FROZEN_RANDOM in views else {FROZEN_RANDOM: "NO_VERIFIED_L12_VIEW"}
    return controls, missing


def checkpoint_control(arm, checkpoint, pretrain):
    """CPU control of any checkpoint through the production restore, token reader and readout."""
    device, normalizer = torch.device("cpu"), checkpoint.normalizer
    model = a0.restore_arm(arm, checkpoint, device=device)
    encode = partial(l12.column_latents, model, normalizer, device=device)
    family = l12.token_family(arm, encode, pretrain, {
        "checkpoint_epoch": checkpoint.epoch, "state_sha256": state_sha256(checkpoint.state),
        "normalizer_sha256": l12.pair_sha256(normalizer.mean, normalizer.scale)})
    view = freeze([family], ((l12.TOKEN, arm, b01.WIDTH),), {})[arm]
    return neural_control(view, model, normalizer, pretrain, device=device, verified_by=FIXTURE)


def synthetic_controls():
    """Untrained neural and affine PCA controls of the smoke world; no update is taken."""
    profile, roles = e0.SMOKE, {"pretrain_role": PRETRAIN, "pre_dev_role": d0.PRE_DEV}
    world = d0.make_world(e0.SEED, profile.world_id)
    pretrain = d0.sample_rows(world, PRETRAIN, profile.recipe.n_pretrain)
    pre_dev = d0.sample_rows(world, d0.PRE_DEV, profile.recipe.n_pre_dev)
    fit = a0.fit_arm(FROZEN_RANDOM, pretrain, pre_dev, **roles, seed=e0.SEED,
                     world_id=profile.world_id, recipe=profile.recipe,
                     architecture=e0.ARCHITECTURE).fit
    linear = freeze([l12.linear_family(pretrain)], (risk.VIEWS[-1],), {})[risk.PCA]
    return {FROZEN_RANDOM: checkpoint_control(FROZEN_RANDOM, fit.checkpoint, pretrain),
            risk.PCA: linear_control(linear, pretrain, FIXTURE)}


def evaluate(smooth, rows):
    """Codes of raw rows from the smooth map, with the gradient graph that a Jacobian uses.

    A leaf that needs a gradient keeps torch off the inference fast path, so the primal check
    reads the differentiated operations.
    """
    parts = []
    for start in range(0, len(rows), CHUNK):
        leaf = torch.tensor(rows[start:start + CHUNK], dtype=torch.float64, requires_grad=True)
        parts.append(smooth(leaf).detach().numpy())
    return np.concatenate(parts)


def deployed(view, rows):
    """Codes of raw rows from a deployed view, in the padded batches of B01."""
    return np.concatenate([view(batch)[:kept] for batch, kept in b01.encode_batches([rows])])


def jacobian(smooth, center):
    """(codes (8,) at the center, Jacobian (64, 8) in raw input units) by reverse mode."""
    leaf = torch.tensor(center[None], dtype=torch.float64, requires_grad=True)
    codes = smooth(leaf)[0]
    rows = [torch.autograd.grad(code, leaf, retain_graph=True)[0][0] for code in codes]
    return codes.detach().numpy(), torch.stack(rows, dim=1).numpy()


def central_difference(call, center, unit, step):
    """Difference quotient (64, 8) per PRETRAIN standard deviation of each input column."""
    moves = np.diag(step * unit)
    codes = call(np.concatenate([center + moves, center - moves]))
    return (codes[:OBS_DIM] - codes[OBS_DIM:]) / (2.0 * step)


def rank_fields(scaled):
    """Numerical and effective rank and extreme singular values of a scaled Jacobian."""
    values = np.linalg.svd(scaled, compute_uv=False)
    energy, rank = values ** 2, int((values > c0.RANK_RTOL * values[0]).sum())
    effective = float(energy.sum() ** 2 / (energy ** 2).sum()) if rank else 0.0
    return {"jacobian_rank": rank, "jacobian_effective_rank": effective,
            "largest_singular_value": float(values[0]),
            "smallest_singular_value": float(values[-1])}


def primal_gap(control, rows):
    """(largest code error of the smooth map over the largest deployed code, that code)."""
    codes = deployed(control.view, rows)
    size = float(np.abs(codes).max()) or 1.0
    return float(np.abs(evaluate(control.smooth, rows) - codes).max() / size), size


def differentiate(control, center, size):
    """Derivative at one center under RULE; size is the largest deployed code of the fixture."""
    smooth = control.smooth
    try:
        value, matrix = jacobian(smooth, center)
    except RuntimeError as error:
        reason = " ".join(str(error).split())[:300]
        return Derivative(None, {"status": UNSUPPORTED,
                                 "limitation": f"{type(error).__name__}: {reason}"})
    if not (np.isfinite(value).all() and np.isfinite(matrix).all()):
        return Derivative(None, {"status": NONFINITE, "limitation": "nonfinite code or entry"})
    scaled = matrix * smooth.unit[:, None]
    largest = max(float(np.abs(scaled).max()), monitor.CONSTANT_RTOL * size)

    def gap(call, step):
        """Largest error of one difference quotient over the largest Jacobian entry."""
        found = central_difference(call, center, smooth.unit, step)
        return float(np.abs(found - scaled).max() / largest)

    copied, frozen = partial(evaluate, smooth), partial(deployed, control.view)
    fields = {
        "primal_gap_at_center": float(np.abs(value - frozen(center[None])[0]).max() / size),
        "fd_gap_coarse": gap(copied, RULE["coarse_step"]),
        "fd_gap": gap(copied, RULE["decision_step"]),
        "deployed_fd_gap": gap(frozen, RULE["deployed_step"]), **rank_fields(scaled)}
    failed = [f"{name}={fields[name]:.3g}>{limit:g}" for name, limit in CHECKS.items()
              if not fields[name] <= limit]
    if failed:
        return Derivative(None, {**fields, "status": UNSTABLE, "limitation": " ".join(failed)})
    return Derivative(make_tangent(center, matrix), {**fields, "status": QUALIFIED})


def tangent_codes(tangent, paths):
    """Codes (base, tick, 8) of raw paths (base, tick, 64), in the batches of the views."""
    return ic.encode({"TANGENT": tangent}, paths, {})["TANGENT"][:, 0]


def fit_zero(codes, size):
    """b02.Fit of NORM codes (base, tick, 8) about zero, with the scale of the codes.

    A column whose spread is only the rounding of codes of the given size (8,) is inactive. It is
    dropped and not replaced.
    """
    rows = codes.reshape(-1, b01.WIDTH)
    live = rows.std(axis=0) > monitor.CONSTANT_RTOL * size
    fit = b02.fit_geometry(np.where(live, rows, 0.0), role=NORM)
    if fit.status != j1.COMPLETE:
        return fit
    zero = ic._frozen(np.zeros(len(fit.reference.center)))
    return replace(fit, reference=replace(fit.reference, center=zero))


def describe(fit, codes):
    """PAIRED fields of one arm in its own NORM units; codes is {part: (base, tick, 8)}."""
    norm, null, moved = (b02.diagonal(fit, codes[part]) for part in (NORM, DEV, SHIFTED))
    norm, null, moved = (part.reshape(-1, part.shape[-1]) for part in (norm, null, moved))
    return {
        "n_active": null.shape[1], "null_mean_norm": float(np.linalg.norm(null.mean(axis=0))),
        "null_variance": float(null.var(axis=0).mean()),
        "response_norm": float(np.linalg.norm((moved - null).mean(axis=0))),
        "effective_rank": float(j1.embedding_rank(norm)[1]),
        "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL)}


def compare(control, tangent, arm, codes, paths):
    """Table fields of T against the matched odd arm, both scaled on NORM alone.

    codes is {part: endpoint codes of ic.encode} of the view, and paths the raw rows behind it.
    """
    odd = {part: ic.arm_codes(arm, found) for part, found in codes.items()}
    flat = {part: tangent_codes(tangent, rows) for part, rows in paths.items()}
    for kind, found in (("odd", odd), ("tangent", flat)):
        if not np.array_equal(found[LATER][:, :ONSET], found[DEV][:, :ONSET]):
            raise ValueError(f"{arm} {kind} codes read later rows")
    size = np.abs(ic.own_codes(arm, codes[NORM])).max(axis=(0, 1, 2))
    fields = {}
    if control.affine:
        largest = float(np.abs(ic.own_codes(arm, codes[DEV])).max())
        fields["affine_gap"] = float(np.abs(odd[DEV] - flat[DEV]).max() / largest)
        if not fields["affine_gap"] <= ic.AFFINE_RTOL:
            raise ValueError(f"{arm} differs from its affine tangent: {fields['affine_gap']:.3g}")
    fits = {"odd": fit_zero(odd[NORM], size), "tangent": fit_zero(flat[NORM], size)}
    dead = [kind for kind, fit in fits.items() if fit.status != j1.COMPLETE]
    if dead:
        return {**fields, "status": NO_ACTIVE,
                "limitation": f"no active NORM column: {' '.join(dead)}"}
    for kind, found in (("odd", odd), ("tangent", flat)):
        fields.update({f"{kind}_{name}": value
                       for name, value in describe(fits[kind], found).items()})
    active, scale = fits["odd"].reference.active, fits["odd"].reference.scale
    own, gap = (part[..., active] / scale for part in (odd[DEV], odd[DEV] - flat[DEV]))
    left, right = ((found[SHIFTED] - found[DEV]).mean(axis=(0, 1))[active] / scale
                   for found in (odd, flat))
    lengths = float(np.linalg.norm(left) * np.linalg.norm(right))
    rms = float(np.sqrt(np.mean(gap ** 2)))
    fields.update(
        gap_rms=rms, gap_relative=rms / float(np.sqrt(np.mean(own ** 2))),
        gap_max=float(np.abs(gap).max()), response_gap=float(np.linalg.norm(left - right)),
        response_cosine=float(left @ right) / lengths if lengths else None)
    return fields


def check_access(control, tangent, arm, centers, size, codes, paths):
    """Move the true center: only the privileged odd code and tangent may follow it."""
    moved = {**centers, ic.TRUE: centers[ic.TRUE] + 1.0}
    again = differentiate(control, moved[ic.ARMS[arm].center], size).tangent
    follows = again is None
    if not follows:
        change = tangent_codes(again, paths) - tangent_codes(tangent, paths)
        follows = bool(np.abs(change).max() > ACCESS_RTOL * size)
    odd = not np.array_equal(ic.arm_codes(arm, ic.move_truth(codes)), ic.arm_codes(arm, codes))
    privileged = ic.access(arm) == ic.PRIVILEGED
    if (follows, odd) != (privileged, privileged):
        raise ValueError(f"{arm} failed access: tangent follows={follows} odd follows={odd}")
    return {"depends_on_truth": privileged}


def _median_seconds(call):
    """Median wall time of a few calls after one warm-up."""
    call()
    seconds = []
    for _ in range(REPEATS):
        started = time.perf_counter()
        call()
        seconds.append(time.perf_counter() - started)
    return float(np.median(seconds))


def inference_cost(control, tangent, rows):
    """Wall time and work of both codes on one batch; the tangent runs in NumPy on the CPU."""
    def odd():
        """The two passes of the odd code."""
        return (control.view(rows) - control.view(ic.reflect(rows, tangent.center))) / 2.0

    return {"rows": len(rows), "repeats": REPEATS, "odd_view_passes": 2,
            "odd_median_seconds": _median_seconds(odd), "tangent_view_passes": 0,
            "tangent_multiply_adds_per_row": tangent.jacobian.size,
            "tangent_median_seconds": _median_seconds(partial(tangent, rows))}


def measure(plan, controls):
    """(rows, {(view, center): Tangent}, {view: cost}) of every view and center of one plan."""
    centers, dev = ic.fit_centers(plan, NULL)[1], ic.draw(plan, DEV, NULL)
    later = dev.copy()
    later[:, ONSET:] = 1.0 - 2.0 * later[:, ONSET:]
    paths = {NORM: ic.draw(plan, NORM, NULL), DEV: dev, SHIFTED: dev + target_shift(plan)[1],
             LATER: later}
    views = {name: control.view for name, control in controls.items()}
    codes = {part: ic.encode(views, rows, centers) for part, rows in paths.items()}
    first = dev[0, :RULE["primal_rows"]]
    fixture = np.concatenate([first, ic.reflect(first, centers[PRIMARY_CENTER])])
    batch = paths[NORM].reshape(-1, OBS_DIM)[:b01.ENCODE_ROWS]
    table, tangents, costs = [], {}, {}
    for name, control in controls.items():
        gap, size = primal_gap(control, fixture)
        own, costs[name] = {part: found[name] for part, found in codes.items()}, {}
        for center, arm in ODD.items():
            row = {"view": name, "center": center, "access": ic.access(arm), "width": b01.WIDTH,
                   "center_role": "GENERATOR" if center == ic.TRUE else CENTER_FIT,
                   "center_sha256": array_sha256(centers[center]), "primal_gap": gap}
            table.append(row)
            if not gap <= RULE["primal_rtol"]:
                row.update(status=PRIMAL_MISMATCH,
                           limitation=f"primal_gap={gap:.3g}>{RULE['primal_rtol']:g}")
                continue
            started = time.perf_counter()
            tangent, fields = differentiate(control, centers[center], size)
            costs[name][f"offline_seconds_{center}"] = time.perf_counter() - started
            row.update(fields)
            if tangent is None:
                continue
            row.update(compare(control, tangent, arm, own, paths))
            row.update(check_access(control, tangent, arm, centers, size, own[DEV], dev))
            if row["status"] == QUALIFIED:
                row["tangent_sha256"], tangents[name, center] = tangent.sha256, tangent
                if center == PRIMARY_CENTER:
                    costs[name].update(inference_cost(control, tangent, batch))
        if control.model is not None:
            l12._match(f"{name} state after use", state_sha256(control.model.state_dict()),
                       control.identity["state_sha256"])
    return table, tangents, costs


def overall(table):
    """READY if every control qualified, PARTIAL if some did, else WITHHELD."""
    passed = [row["status"] == QUALIFIED for row in table]
    return READY if passed and all(passed) else PARTIAL if any(passed) else WITHHELD


def write_tangents(tangents, directory):
    """Write every center and Jacobian to a new private directory; returns the file digest."""
    directory.mkdir(mode=0o700)
    (directory / ".gitignore").write_text("*\n")
    arrays = {}
    for (view, center), tangent in tangents.items():
        arrays[f"{view}-{center}-center"] = tangent.center
        arrays[f"{view}-{center}-jacobian"] = tangent.jacobian
    np.savez(directory / ARRAYS_FILE, **arrays)
    return e0._sha256((directory / ARRAYS_FILE).read_bytes())


def load_tangents(ready, arrays):
    """{(view, center): Tangent} of the qualified controls of one TANGENT_READY.json."""
    body = json.loads(Path(ready).read_text())
    l12._match("tangent schema", body.get("schema"), SCHEMA)
    l12._match("tangent arrays", e0._sha256(Path(arrays).read_bytes()), body["arrays"]["sha256"])
    tangents = {}
    with np.load(arrays, allow_pickle=False) as stored:
        for row in body["controls"]:
            if row["status"] == QUALIFIED:
                place = f"{row['view']}-{row['center']}"
                tangent = make_tangent(stored[f"{place}-center"], stored[f"{place}-jacobian"])
                l12._match(f"{place} tangent", tangent.sha256, row["tangent_sha256"])
                tangents[row["view"], row["center"]] = tangent
    return tangents


def qualify(plan, controls, missing, lock, *, code_commit, output, private, device):
    """Measure every control, then write the table, the private arrays and TANGENT_READY.json."""
    started = time.perf_counter()
    table, tangents, costs = measure(plan, controls)
    shared = {"schema": SCHEMA, "plan": plan.name, "lock_sha256": lock["lock_sha256"],
              "declared_code_commit": code_commit}
    output.mkdir()
    frame = pd.DataFrame([{**shared, **row} for row in table], columns=list(COLUMNS))
    table_sha256 = e0.publish(frame, output / TABLE_FILE)
    arrays_sha256 = write_tangents(tangents, private)
    usage = {"seconds": time.perf_counter() - started,
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if str(device).startswith("cuda") and torch.cuda.is_available():
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(device)
    body = b03._plain({
        **shared, "work_item": WORK, "design": DESIGN, "status": overall(table), "scope": SCOPE,
        **{name: lock[name] for name in (
            "f28_l01_lock_sha256", "roles", "closed_roles", "centers", "rule", "target_shift")},
        "primary_center": PRIMARY_CENTER,
        "encoders": {name: control.identity for name, control in controls.items()},
        "controls": table, "unavailable": missing, "not_used": NOT_USED,
        "cost": {"device": str(device), "views": costs, "run": usage},
        "table": {"file": TABLE_FILE, "sha256": table_sha256},
        "arrays": {"file": ARRAYS_FILE, "sha256": arrays_sha256, "place": "PRIVATE_LOCAL"},
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}})
    b03.write_seal(body, output / READY_FILE)
    return body


def report(table):
    """Print the status, checks, rank and gap of every control."""
    names = ("primal_gap", "fd_gap", "deployed_fd_gap", "jacobian_effective_rank",
             "gap_relative", "response_cosine")
    for row in table:
        shown = " ".join(f"{name}={row[name]:.3g}" for name in names if row.get(name) is not None)
        print(f"{row['view']} {row['center']} {row['access']} {row['status']} "
              f"rank={row.get('jacobian_rank')}/{row['width']} {shown} "
              f"{row.get('limitation', '')}".rstrip())


def _parser():
    """Command line of the three stages."""
    parser = argparse.ArgumentParser(description="R29-L01 frozen tangent-linear control")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("synthetic")
    stages.add_parser("lock").add_argument("--output", type=Path, required=True, help="new file")
    options = stages.add_parser("qualify")
    options.add_argument("--lock", type=Path, required=True, help="file of stage lock")
    options.add_argument("--lock-sha256", type=pc._digest, required=True,
                         help="its published lock_sha256")
    options.add_argument("--source-csv", type=Path, required=True, help="L05 table")
    options.add_argument("--checkpoint-dir", type=Path, required=True,
                         help="private L13 directory")
    options.add_argument("--device", required=True, help="cuda:0")
    options.add_argument("--code-commit", type=b01._commit, required=True,
                         help="full SHA-1 of the checkout; the lock pins the sources themselves")
    options.add_argument("--output-dir", type=Path, required=True,
                         help="new directory of the JSON and the small table")
    options.add_argument("--private-dir", type=Path, required=True,
                         help="new local directory of the Jacobians, not for Git")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.stage == "synthetic":
        plan = PLANS[SYNTHETIC]
        digest, table = make_lock(plan, None)["lock_sha256"], measure(plan, synthetic_controls())[0]
        report(table)
        status = overall(table)
    elif args.stage == "lock":
        e0._check_new(args.output)
        plan = PLANS[W101]
        lock = make_lock(plan, read_published())
        b03.write_seal(lock, args.output)
        digest, status = lock["lock_sha256"], lock["status"]
    else:
        if args.output_dir.resolve() == args.private_dir.resolve():
            parser.error("--output-dir and --private-dir must differ")
        for path in (args.output_dir, args.private_dir):
            e0._check_new(path)
        plan, published = PLANS[W101], read_published()
        lock = read_lock(args.lock, args.lock_sha256, plan, published)
        controls, missing = load_controls(args.source_csv, args.checkpoint_dir,
                                          device=args.device, lineage=published["encoders"])
        body = qualify(plan, controls, missing, lock, code_commit=args.code_commit,
                       output=args.output_dir, private=args.private_dir, device=args.device)
        report(body["controls"])
        digest, status = lock["lock_sha256"], body["status"]
    print(f"{plan.name} status={status} lock_sha256={digest}")
    print(f"torch={torch.__version__} numpy={np.__version__} "
          f"seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
