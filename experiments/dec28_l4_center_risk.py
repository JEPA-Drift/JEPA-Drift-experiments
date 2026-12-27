"""F28-L02: cohorts, DEV witness and one CAL seal of the F28-L01 arms on two center panels.

CLI: python -m experiments.dec28_l4_center_risk STAGE
    synthetic  toy DEV witness in a toy world, on the CPU; nothing is written
    lock       --lineage-root DIR --output JSON: every choice and both FIT panels, on the CPU
    dev        STUDY ENCODER --output CSV: the DEV witness of the frozen views, on the GPU
    cache      STUDY ENCODER --cache-root DIR --cohort NAME [--seal JSON --seal-sha256 HEX]:
               one new cohort directory, encoded on the GPU
    seal       STUDY --cache-root DIR --output JSON: transforms and all cutoffs, on the CPU
    verify     STUDY --cache-root DIR --seal JSON --seal-sha256 HEX: the seal, scored again
STUDY is --lineage-root DIR --lock JSON --lock-sha256 HEX, and ENCODER is --source-csv CSV
--checkpoint-dir DIR --device cuda:0 --code-commit SHA. Exit status is 0 for a complete stage.
Any mismatch raises. Nothing is trained or overwritten, and no stage reports an outcome.

Order: lock reads CENTER_FIT alone, and dev also NORM and DEV. The NORM and CAL cohorts come next,
then the seal, then HOLD, which needs the seal and its published digest. NORM, CAL and a seal are
refused once a final cohort exists. ALT stays closed, as only the outcome module can verify HOLD.

Panels: A has the centers of the published F28-L01 FIT stream, which must be reproduced, and B
those of a stream of its own. FIT128 and FIT1024 are nested within a panel. Each panel has its own
NORM, CAL, HOLD and ALT and its own conditional summary, and panels are never pooled.

Signs: a base has the observed path x and the historical second path -x. Each is encoded as an
input, and so is its own reflection: 2c - x for the first and 2c + x for the second. O_c(-x) is
-O_c(x) for c = 0 only, so the two paths of a fitted center have different scores, and nothing
here assumes otherwise. NORM holds sign +1 alone, as in F28-L01. A path -x in NORM would also
tell a deployable arm that the origin is the center.

Cutoffs: ORIENTATION_PLUS, the primary endpoint, ranks the maximum of sign +1 and BASE_ANY that of
both signs. Each has its own strict rank cutoff per regime and its own composite, from the
accepted pc.calibrate. KNOWN_REGIME reads the declared regime, which is a privilege.

Skew: the accepted centered quadratic map changes four private columns of CLEAN rows at every
tick. Only sign +1 exists, since a reflected path is no draw of an asymmetric null. Arms, centers
and NORM transforms stay those of the symmetric null. ODD_KNOWN is left out and the true center is
not encoded, as this null has no reflection center. The TRANSPORTED cutoffs are the symmetric
ones of sign +1, and MATCHED_SKEW_NULL ranks separate skewed CAL bases. Both panels read the same
skewed bases, so their skew results are dependent.

Outcome module, a separate delivery that only reads the seal:
    study = open_study(lock, lock_sha256, PRIMARY, lineage)
    sealed = read_seal(seal, seal_sha256, study)
    fits, cache = sealed_fits(root, study, sealed)[panel], load(root, name, study)
    hits = first_hits(arm, fits[view, arm], cache.arrays[view], cohort.endpoints, cuts)
cuts are sealed.cuts[panel, view, arm, endpoint, policy, regime], with regime None for COMPOSITE,
or sealed.skew[panel, view, arm, policy]. hits (base, sign, cut) go to the accepted pr.arm_fields,
pr.read_signs, b03.base_values and b03.contrast, for the locked PAIRS within one panel. Once a
published HOLD table is verified, that module may call write_cohort for ALT.

Reading: one world, conditional on the fits and CAL. Equal nominal levels do not make two attained
risks equal, and no cutoff is anytime valid.
"""
import argparse
import json
import math
import time
from dataclasses import asdict
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_asymmetric as pa
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_transfer as pt
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, MEAN, NORM, OBS_DIM, ONSET, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_reconstruction import array_sha256

SCHEMA, DESIGN = "F28_L02_LOCK_V1", "INPUT_CENTER_RISK_AND_POWER"
CACHE_SCHEMA, SEAL_SCHEMA = "F28_L02_CACHE_V1", "F28_L02_SEAL_V1"
PRIMARY, SMOKE = pc.PRIMARY, pc.SMOKE
# The published F28-L01 lock: its content digest, file digest, source commit and place.
L01_LOCK = "c02b3e4fcabbdf3d56dac04e0f4af281a2b3aa4fe434440188429b3168d054a2"
L01_FILE = "a8eafc735f73a58b1e2a4a88bb566cc7f669b2b0c214cdbf6646326bc7bbb1a7"
L01_COMMIT = "083957062b4404ac3cffc9b43da5e33e5900fe24"
PUBLISHED = Path(__file__).resolve().parents[1] / "results" / "dec28_l4_f28_l01" / "LOCK.json"
CENTER_FIT, DEV, SOURCE = ic.CENTER_FIT, ic.DEV, "SOURCE"
PANELS, SHARED, SKEWED = ("A", "B"), "SHARED", "SKEWED"
# Generator keys by owner and role; the skewed cohorts and DEV are read by both panels.
KEYS = {PRIMARY: {
    ("A", CENTER_FIT): ic.PLANS[ic.W101].keys[CENTER_FIT], ("A", NORM): b01.Key(NORM, 4303000, 32),
    **{("A", role): key for role, key in ic.RESERVED.items()},
    ("B", CENTER_FIT): b01.Key(DIAG, 4340000, 1), ("B", NORM): b01.Key(NORM, 4341000, 32),
    ("B", CAL): b01.Key(CAL, 4350000, 512), ("B", HOLD): b01.Key(HOLD, 4360000, 1024),
    ("B", ALT): b01.Key(ALT, 4370000, 128), (SHARED, DEV): b01.Key(DIAG, 4304000, 4),
    (SKEWED, CAL): b01.Key(CAL, 4380000, 512), (SKEWED, HOLD): b01.Key(HOLD, 4390000, 1024)}}
SMOKE_BASES = {CENTER_FIT: 1, NORM: 4, DEV: 2, CAL: 40, HOLD: 4, ALT: 2}
KEYS[SMOKE] = {(owner, role): b01.Key(key.role, key.first + 5500, SMOKE_BASES[role])
               for (owner, role), key in KEYS[PRIMARY].items()}
WORLDS = {PRIMARY: b01.UNIT.world_id, SMOKE: e0.SMOKE.world_id}
TAGS = {CLEAN: "clean", PRIVATE_SCALE_X2: "x2"}
RAW, KNOWN_CENTER = "RAW", "ODD_KNOWN"
DEPLOYED = tuple(name for name in ic.ARMS if ic.access(name) == ic.DEPLOYABLE)
# Arm minus reference, on the same bases of one panel.
PAIRS = (*((name, RAW) for name in ic.ARMS if name != RAW),
         *((name, KNOWN_CENTER) for name in DEPLOYED if name != RAW))
TRANSPORTED, TRANSPORTED_COMPOSITE, MATCHED = (
    "TRANSPORTED_KNOWN_REGIME", "TRANSPORTED_COMPOSITE", "MATCHED_SKEW_NULL")
SKEW_POLICIES = {
    TRANSPORTED: "SYMMETRIC_CLEAN_CUTOFF_UNCHANGED",
    TRANSPORTED_COMPOSITE: "SYMMETRIC_COMPOSITE_CUTOFF_UNCHANGED",
    MATCHED: "SKEWED_NULL_LAW_AS_DIAGNOSTIC_PRIVILEGE"}
# 128 bases of two signs and four endpoints fill whole batches of 1024 rows.
BLOCK = 128
MEASURED = ("code_commit", "input_sha256", "prefix_sha256", "codes_sha256", "versions")
IDENTITY = ("generator", "input_sha256", "codes_sha256", "code_commit")
COLUMNS = (
    "schema", "profile", "lock_sha256", "declared_code_commit", "panel", "condition", "view",
    "arm", "access", "depends_on_truth", "n_base", "n_signs", "n_endpoints", "transform_sha256",
    "sign_code_gap", "sign_score_gap", "gap_to_raw", "status")


class Cohort(NamedTuple):
    """One cohort of one panel; a skewed one has sign +1 alone and no true center."""
    panel: str
    role: str
    stratum: str
    key: b01.Key
    skewed: bool = False

    @property
    def signs(self):
        """Observed signs of every base, each with reflected inputs of its own."""
        return b01.SIGNS[:1] if self.skewed or self.role == NORM else b01.SIGNS

    @property
    def endpoints(self):
        """Centers whose reflections are encoded after the observed path itself."""
        return tuple(ic.SIZES) if self.skewed else ic.CENTERS

    @property
    def arms(self):
        """Arms that may be scored on this cohort."""
        return DEPLOYED if self.skewed else tuple(ic.ARMS)


class Study(NamedTuple):
    """Locked choices of one profile, with {panel: {center: vector}}."""
    profile: str
    sha256: str
    body: dict
    centers: dict


class Sealed(NamedTuple):
    """Verified seal, with the Threshold of every symmetric and skewed key."""
    sha256: str
    body: dict
    cuts: dict
    skew: dict


def directory(panel, *parts):
    """Directory name of one cohort."""
    return "-".join((panel, *parts)).lower()


def declare(profile):
    """{directory: Cohort} of both panels."""
    keys, found = KEYS[profile], {}
    for panel in PANELS:
        found[directory(panel, NORM)] = Cohort(panel, NORM, CLEAN, keys[panel, NORM])
        for role, (stratum, tag) in product((CAL, HOLD, ALT), TAGS.items()):
            found[directory(panel, role, tag)] = Cohort(panel, role, stratum, keys[panel, role])
        for role in (CAL, HOLD):
            found[directory(panel, "skew", role)] = Cohort(
                panel, role, CLEAN, keys[SKEWED, role], skewed=True)
    return found


COHORTS = {profile: declare(profile) for profile in KEYS}


def dev_cohorts(profile, panel):
    """{condition: Cohort} of the DEV witness; its paths are never cached."""
    key = KEYS[profile][SHARED, DEV]
    found = {stratum: Cohort(panel, DEV, stratum, key) for stratum in TAGS}
    return {**found, SKEWED: Cohort(panel, DEV, CLEAN, key, skewed=True)}


def check_domains(profile):
    """Raise if two owners, or an open role of F28-L01, share a replicate."""
    own = list(KEYS[profile].values())
    parent = ic.PLANS[ic.W101 if profile == PRIMARY else ic.SYNTHETIC].keys.values()
    used = [base for key in (*own, *(key for key in parent if key not in own))
            for base in range(key.first, key.first + key.n_base)]
    if len(set(used)) < len(used):
        raise ValueError("two F28-L02 roles share a replicate")


def skew_budget(world):
    """The skewed null: its map, what it changes, and what the frozen centers mean there."""
    c, spread = pa.COEFFICIENT, math.sqrt(1.0 + 2.0 * pa.COEFFICIENT ** 2)
    return {
        "schema": pa.TRANSFORM, "coefficient": c, "columns": pa.STRESSED, "of_columns": OBS_DIM,
        "input_scales": pa.marginal_scales(world).tolist(), "ticks": "ALL", "stratum": CLEAN,
        "mean_shift": 0.0, "variance_ratio": 1.0,
        "skewness": (6.0 * c + 8.0 * c ** 3) / spread ** 3,
        "excess_kurtosis": 48.0 * (c ** 2 + c ** 4) / spread ** 4,
        "rms_change_in_sd": math.sqrt(2.0 - 2.0 / spread),
        "center_scope": "SYMMETRIC_FIT_MEAN_KEPT_NO_REFLECTION_CENTER_EXISTS",
        "transforms": "SYMMETRIC_NORM_UNCHANGED", "signs": b01.SIGNS[:1], "arms": DEPLOYED,
        "policies": SKEW_POLICIES,
        "pairs": [[MATCHED, TRANSPORTED], [MATCHED, TRANSPORTED_COMPOSITE]]}


def make_study(profile, lineage):
    """Study of one profile; only its two CENTER_FIT streams are drawn.

    lineage has the verified encoder identities, or None for the toy views, which have none.
    """
    check_domains(profile)
    keys, fitted, centers = KEYS[profile], {}, {}
    world = d0.make_world(e0.SEED, WORLDS[profile])
    for panel in PANELS:
        plan = ic.Plan(profile, world.world_id, {CENTER_FIT: keys[panel, CENTER_FIT]})
        fitted[panel], centers[panel] = ic.fit_centers(plan, SOURCE)
    modules = (ic, pa, pc, pt, b01, b02, b03, kernels, b06, l12, l24, risk, d0, monitor, r0,
               audit_metrics)
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    body = b03._plain({
        "schema": SCHEMA, "design": DESIGN, "status": "LOCKED_BEFORE_CAL_HOLD_AND_ALT",
        "profile": profile,
        "parent": {"lock_sha256": L01_LOCK, "file_sha256": L01_FILE, "commit": L01_COMMIT},
        "world": {"seed": e0.SEED, "world_id": world.world_id, "cell": world.kind},
        "roles": {f"{owner} {role}": ic.identity(
            key, world.world_id, ic.ROWS[CENTER_FIT] if role == CENTER_FIT else TICKS)
            for (owner, role), key in keys.items()},
        "cohorts": {name: {
            "panel": cohort.panel, "role": cohort.role, "stratum": cohort.stratum,
            "skewed": cohort.skewed, "signs": cohort.signs, "endpoints": cohort.endpoints}
            for name, cohort in COHORTS[profile].items()},
        "panels": "INDEPENDENT_CENTER_FITS_SUMMARIZED_SEPARATELY_NEVER_POOLED",
        "independent_unit": "BASE",
        "signed_inputs": "EACH_OBSERVED_SIGN_AND_ITS_OWN_2C_MINUS_X_ENCODED",
        "arms": {name: {**arm._asdict(), "access": ic.access(name),
                        "encoder_passes": 1 if arm.center is None else 2}
                 for name, arm in ic.ARMS.items()},
        "views": b03.VIEWS, "pairs": PAIRS, "normalization": "NORM_SIGN_PLUS_OF_THE_SAME_PANEL",
        "centers": {panel: {name: {
            "n_rows": part.n_rows, "rows_sha256": part.rows_sha256,
            "center_sha256": array_sha256(part.value), "noise_floor": part.noise_floor}
            for name, part in found.items()} for panel, found in fitted.items()},
        "detector": kernels.DIAGONAL, "windows": kernels.WINDOWS, "clock": dict(l12.HORIZON),
        "alpha": pc.ALPHA, "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY",
        "primary_endpoint": pc.PLUS, "endpoints": pc.ENDPOINTS, "policies": b06.POLICIES,
        "alternative": {"target": MEAN, "kl_alt_null": b01.KL}, "skew": skew_budget(world),
        "encode_rows": b01.ENCODE_ROWS, "encoders": lineage,
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})
    return Study(profile, risk._json_sha256(body), body, centers)


def open_study(path, published, profile, lineage):
    """Study of a published lock, if this code, its keys and the encoders give it again."""
    lock = json.loads(Path(path).read_text())
    if not isinstance(lock, dict):
        raise ValueError("lock must be a JSON object")
    digest = lock.pop("lock_sha256", None)
    l12._match("L02 lock sha256", risk._json_sha256(lock), digest)
    l12._match("published L02 lock sha256", digest, published)
    study = make_study(profile, lineage)
    for name in dict.fromkeys((*study.body, *lock)):
        l12._match(f"L02 lock {name}", lock.get(name), study.body.get(name))
    return study


def check_parent(study, lineage):
    """Raise unless panel A, its closed roles and all arms are those of the published L01 lock."""
    data = PUBLISHED.read_bytes()
    l12._match("published L01 file sha256", e0._sha256(data), L01_FILE)
    ic.read_lock(PUBLISHED, L01_LOCK, ic.PLANS[ic.W101], lineage)
    parent, body = json.loads(data), study.body
    l12._match("panel A centers", body["centers"]["A"], parent["centers"][SOURCE])
    l12._match("arms", body["arms"], parent["arms"])
    l12._match("encoders", body["encoders"], parent["encoders"])
    roles = {CENTER_FIT: parent["roles"][CENTER_FIT], **parent["reserved_and_closed"]}
    for role, identity in roles.items():
        l12._match(f"panel A {role}", body["roles"][f"A {role}"], identity)


def draw_base(world, cohort, target, base):
    """Observed rows (sign, 375, 64) of one base; a skewed base is a single path."""
    if cohort.skewed:
        path = d0.sample_rows(world, cohort.key.role, TICKS, replicate=base)
        return pa.transform(path, pa.marginal_scales(world))[None]
    return b01.draw_base(world, cohort, target, base)[:len(cohort.signs)]


def raw_blocks(cohort, study, edit=None):
    """Yield (first index, observed rows (base, sign, 375, 64)), changed by edit if given."""
    world, key = d0.make_world(e0.SEED, WORLDS[study.profile]), cohort.key
    target = d0.make_target(world, MEAN, b01.KL) if cohort.role == ALT else None
    for start in range(0, key.n_base, BLOCK):
        bases = range(key.first + start, key.first + min(start + BLOCK, key.n_base))
        rows = np.stack([draw_base(world, cohort, target, base) for base in bases])
        yield start, rows if edit is None else edit(rows)


def encode_blocks(views, cohort, study, edit=None):
    """Yield (first index, observed rows, {view: (base, sign, endpoint, tick, 8) codes}).

    Endpoint 0 is the observed path, and the others are its own reflections, all encoder inputs.
    """
    centers = {name: study.centers[cohort.panel][name] for name in cohort.endpoints}
    for start, rows in raw_blocks(cohort, study, edit):
        found = ic.encode(views, rows.reshape(-1, TICKS, OBS_DIM), centers)
        shape = (*rows.shape[:2], 1 + len(centers), TICKS, b01.WIDTH)
        yield start, rows, {view: codes.reshape(shape) for view, codes in found.items()}


def contract(name, study):
    """Every manifest field that the lock decides for one cohort."""
    cohort = COHORTS[study.profile][name]
    centers = study.centers[cohort.panel]
    return b03._plain({
        "schema": CACHE_SCHEMA, "status": b01.READY, "lock_sha256": study.sha256, "cohort": name,
        **study.body["cohorts"][name],
        "center_sha256": {center: array_sha256(centers[center]) for center in cohort.endpoints},
        "generator": ic.identity(cohort.key, WORLDS[study.profile], TICKS),
        "axes": ["base", "sign", "endpoint", "tick", "dim"], "dtype": np.dtype(np.float64).str,
        "shape": [cohort.key.n_base, len(cohort.signs), 1 + len(cohort.endpoints), TICKS,
                  b01.WIDTH]})


def write_cohort(views, name, root, study, *, code_commit):
    """Encode one cohort, then write READY.json; returns the manifest. Call authorize first."""
    code_commit, fixed = b01._commit(code_commit), contract(name, study)
    l12._match("views", list(views), list(b03.VIEWS))
    output, shape = Path(root) / name, tuple(fixed["shape"])
    inputs, prefix = (b01._stream_digest((*shape[:2], ticks, OBS_DIM)) for ticks in (TICKS, ONSET))
    output.mkdir(mode=0o700)
    (output / ".gitignore").write_text("*\n")
    arrays = {view: np.lib.format.open_memmap(
        output / f"{view}.npy", mode="w+", dtype=np.float64, shape=shape) for view in views}
    for start, rows, codes in encode_blocks(views, COHORTS[study.profile][name], study):
        inputs.update(rows.tobytes())
        prefix.update(rows[:, :, :ONSET].tobytes())
        for view, part in codes.items():
            arrays[view][start:start + len(part)] = part
    for array in arrays.values():
        array.flush()
    manifest = {
        **fixed, "code_commit": code_commit, "input_sha256": inputs.hexdigest(),
        "prefix_sha256": prefix.hexdigest(),
        "codes_sha256": {view: array_sha256(array) for view, array in arrays.items()},
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    staged = output / f"{b01.READY_FILE}.partial"
    staged.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    staged.rename(output / b01.READY_FILE)
    return manifest


def read_manifest(root, name, study):
    """Manifest of one directory, if it is that locked cohort."""
    manifest = json.loads((Path(root) / name / b01.READY_FILE).read_text())
    if not isinstance(manifest, dict):
        raise ValueError(f"{name} manifest must be a JSON object")
    fixed = contract(name, study)
    l12._match(f"{name} fields", sorted(manifest), sorted((*fixed, *MEASURED)))
    for field, value in fixed.items():
        l12._match(f"{name} {field}", manifest[field], value)
    b01._commit(manifest["code_commit"])
    return manifest


def load(root, name, study):
    """b02.Cache of one cohort, if its raw rows, drawn again, and its codes have their digests."""
    manifest, arrays = read_manifest(root, name, study), {}
    shape, inputs = manifest["shape"], b01._stream_digest((*manifest["shape"][:2], TICKS, OBS_DIM))
    for _, rows in raw_blocks(COHORTS[study.profile][name], study):
        inputs.update(rows.tobytes())
    l12._match(f"{name} raw input_sha256", inputs.hexdigest(), manifest["input_sha256"])
    for view in b03.VIEWS:
        codes = np.load(Path(root) / name / f"{view}.npy", mmap_mode="r", allow_pickle=False)
        l12._match(f"{name} {view} array", (codes.dtype.str, list(codes.shape)),
                   (manifest["dtype"], shape))
        l12._match(f"{name} {view} codes_sha256", array_sha256(codes),
                   manifest["codes_sha256"][view])
        if not np.isfinite(codes).all():
            raise ValueError(f"{name} {view} codes must be finite")
        arrays[view] = codes
    return b02.Cache(manifest, arrays)


def check_inputs(rows, cohort, study):
    """Raise unless sign -1 is the observed reflection and every center reflects each sign."""
    if len(cohort.signs) > 1 and not np.array_equal(rows[:, 1], -rows[:, 0]):
        raise ValueError("sign -1 must be the historical reflection of sign +1")
    for name, column in product(cohort.endpoints, range(len(cohort.signs))):
        ic.check_involution(rows[:, column], study.centers[cohort.panel][name])


def arm_codes(name, codes, endpoints):
    """Codes (base, sign, tick, 8) of one arm, each sign from its own observed inputs.

    An arm whose center is not among the endpoints raises ValueError.
    """
    center, observed = ic.ARMS[name].center, codes[:, :, 0]
    if center is None:
        return observed
    return (observed - codes[:, :, 1 + endpoints.index(center)]) / 2.0


def fit_panel(arrays):
    """{(view, arm): Fit} from the NORM codes of one panel, by the F28-L01 fit."""
    return {(view, name): ic.fit_arm(name, np.asarray(arrays[view])[:, 0], role=NORM)
            for view, name in product(b03.VIEWS, ic.ARMS)}


def path_scores(name, fit, codes, endpoints):
    """Yield (base, sign, 375) accepted diagonal LR-JS scores of one arm, a chunk at a time."""
    for start in range(0, len(codes), b03.CHUNK):
        own = arm_codes(name, np.asarray(codes[start:start + b03.CHUNK]), endpoints)
        scores = b03.score(kernels.DIAGONAL, fit, b03.map_paths(fit, own))
        if scores.shape[1] != TICKS or not np.isfinite(scores).all():
            raise ValueError(f"{name} needs finite scores at all {TICKS} ticks")
        yield scores.reshape(*own.shape[:2], TICKS)


def maxima(name, fit, codes, endpoints):
    """(base, sign) maxima over windows and all ticks."""
    parts = path_scores(name, fit, codes, endpoints)
    return np.concatenate([scores.max(axis=2) for scores in parts])


def first_hits(name, fit, codes, endpoints, cuts):
    """(base, sign, cut) one-based first strict crossings, -1 for none, from one scoring pass."""
    parts = []
    for scores in path_scores(name, fit, codes, endpoints):
        flat = scores.reshape(-1, TICKS)
        hits = np.stack([monitor.first_alarms(flat, cut) for cut in cuts], axis=1)
        parts.append(hits.reshape(*scores.shape[:2], len(cuts)))
    return np.concatenate(parts)


def threshold(boundaries, n_base):
    """Threshold at the largest of some rank cutoffs, each from n_base CAL bases."""
    level = max(boundaries.values())
    binding = tuple(name for name, value in boundaries.items() if value == level)
    rank_level = audit_metrics.rank_boundary(np.arange(n_base), pc.ALPHA)[1]
    return monitor.Threshold(
        level, pc.ALPHA, rank_level, binding, dict(boundaries), n_base, TICKS)


def calibrate_skew(values):
    """Matched Threshold from one maximum of sign +1 per skewed CAL base."""
    boundary = audit_metrics.rank_boundary(values, pc.ALPHA)[0]
    if not (boundary > 0.0 and values.min() < values.max()):
        raise ValueError("skewed CAL maxima define no positive cutoff")
    return threshold({SKEWED: boundary}, len(values))


def symmetric_rows(composites):
    """Seal rows from {(panel, view, arm, endpoint): composite Threshold}, three for each key."""
    return b03._plain([
        {"panel": panel, "view": view, "arm": name, "endpoint": endpoint, "policy": policy,
         "regime": regime, "regime_access": b06.POLICIES[policy], "cut": asdict(cut)}
        for (panel, view, name, endpoint), composite in composites.items()
        for (policy, regime), cut in b06.policies(composite).items()])


def skew_cuts(composites, matched):
    """{(panel, view, arm, policy): Threshold} at sign +1: two transported and one matched."""
    found = {}
    for place, own in matched.items():
        symmetric = b06.policies(composites[(*place, pc.PLUS)])
        found.update({
            (*place, TRANSPORTED): symmetric[b06.KNOWN, CLEAN],
            (*place, TRANSPORTED_COMPOSITE): symmetric[b06.COMPOSITE, None],
            (*place, MATCHED): own})
    return found


def skew_rows(cuts):
    """Seal rows of the skew cutoffs."""
    return b03._plain([
        {"panel": panel, "view": view, "arm": name, "endpoint": pc.PLUS, "policy": policy,
         "cutoff_access": SKEW_POLICIES[policy], "cut": asdict(cut)}
        for (panel, view, name, policy), cut in cuts.items()])


def identities(root, study):
    """{directory: digests} of the NORM and CAL cohorts; no array is opened."""
    return {name: {field: found[field] for field in IDENTITY}
            for name, cohort in COHORTS[study.profile].items() if cohort.role in (NORM, CAL)
            for found in [read_manifest(root, name, study)]}


def transform_rows(panel, fits):
    """Seal rows of the NORM transforms of one panel."""
    return [{"panel": panel, "view": view, "arm": name,
             "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL)}
            for (view, name), fit in fits.items()]


def measure(root, study):
    """Content of the seal, from NORM, both CAL regimes and the skewed CAL of both panels."""
    composites, matched, transforms = {}, {}, []
    for panel in PANELS:
        fits = fit_panel(load(root, directory(panel, NORM), study).arrays)
        transforms += transform_rows(panel, fits)
        cal = {stratum: load(root, directory(panel, CAL, tag), study)
               for stratum, tag in TAGS.items()}
        prefixes = [cache.manifest["prefix_sha256"] for cache in cal.values()]
        l12._match(f"{panel} CAL pair prefix_sha256", prefixes[1], prefixes[0])
        skewed = load(root, directory(panel, "skew", CAL), study)
        key = KEYS[study.profile][panel, CAL]
        bases = np.arange(key.first, key.first + key.n_base)
        for (view, name), fit in fits.items():
            found = {stratum: maxima(name, fit, cache.arrays[view], ic.CENTERS)
                     for stratum, cache in cal.items()}
            for endpoint, cut in pc.calibrate(found, bases).items():
                composites[panel, view, name, endpoint] = cut
            if name in DEPLOYED:
                values = maxima(name, fit, skewed.arrays[view], tuple(ic.SIZES))
                matched[panel, view, name] = calibrate_skew(values[:, 0])
    return b03._plain({
        "schema": SEAL_SCHEMA, "lock_sha256": study.sha256, "cohorts": identities(root, study),
        "transforms": transforms, "cuts": symmetric_rows(composites),
        "skew_cuts": skew_rows(skew_cuts(composites, matched))})


def check_no_final(root, profile):
    """Raise if a HOLD or ALT directory of either panel already exists."""
    final = [name for name, cohort in COHORTS[profile].items()
             if cohort.role in (HOLD, ALT) and (Path(root) / name).exists()]
    l12._match("list of final cohorts before the seal", final, [])


def make_seal(root, study):
    """Content and digest of the seal, before any final cohort exists."""
    check_no_final(root, study.profile)
    body = measure(root, study)
    return {**body, "seal_sha256": risk._json_sha256(body)}


def read_seal(path, published, study):
    """Sealed of an intact published seal of this lock with its whole grid; opens no array."""
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("seal must be a JSON object")
    digest, keys = body.pop("seal_sha256", None), KEYS[study.profile]
    l12._match("seal sha256", risk._json_sha256(body), digest)
    l12._match("published seal sha256", digest, published)
    l12._match("seal schema", body.get("schema"), SEAL_SCHEMA)
    l12._match("seal lock_sha256", body.get("lock_sha256"), study.sha256)
    composites = {tuple(row[name] for name in ("panel", "view", "arm", "endpoint")): threshold(
        row["cut"]["stratum_boundaries"], keys[row["panel"], CAL].n_base)
        for row in body["cuts"] if row["policy"] == b06.COMPOSITE}
    matched = {tuple(row[name] for name in ("panel", "view", "arm")): threshold(
        row["cut"]["stratum_boundaries"], keys[SKEWED, CAL].n_base)
        for row in body["skew_cuts"] if row["policy"] == MATCHED}
    grid = list(product(PANELS, b03.VIEWS, ic.ARMS, pc.ENDPOINTS))
    l12._match("seal arms", list(composites), grid)
    l12._match("seal skew arms", list(matched), list(product(PANELS, b03.VIEWS, DEPLOYED)))
    skew = skew_cuts(composites, matched)
    l12._match("seal cuts", body["cuts"], symmetric_rows(composites))
    l12._match("seal skew_cuts", body["skew_cuts"], skew_rows(skew))
    cuts = {(*place, *policy): cut for place, composite in composites.items()
            for policy, cut in b06.policies(composite).items()}
    return Sealed(digest, body, cuts, skew)


def verify_seal(path, published, root, study):
    """Sealed, if the NORM and CAL caches, scored again, give the whole seal."""
    sealed, body = read_seal(path, published, study), measure(root, study)
    for name in dict.fromkeys((*body, *sealed.body)):
        l12._match(f"sealed {name}", sealed.body.get(name), body.get(name))
    return sealed


def sealed_fits(root, study, sealed):
    """{panel: {(view, arm): Fit}} from NORM, if their transforms are the sealed ones."""
    fits = {panel: fit_panel(load(root, directory(panel, NORM), study).arrays) for panel in PANELS}
    found = [row for panel in PANELS for row in transform_rows(panel, fits[panel])]
    l12._match("sealed transforms", sealed.body["transforms"], found)
    return fits


def authorize(name, root, study, seal=None, published=None):
    """Raise unless the role of a new cohort is open; no view is loaded before this."""
    role = COHORTS[study.profile][name].role
    if role == ALT:
        raise ValueError("ALT is closed until the outcome module verifies the published HOLD")
    if role == HOLD:
        if seal is None or published is None:
            raise ValueError("HOLD needs the CAL seal and its published digest")
        sealed = read_seal(seal, published, study)
        l12._match("sealed cohorts", sealed.body["cohorts"], identities(root, study))
        return
    if seal is not None or published is not None:
        raise ValueError("NORM and CAL must precede the seal")
    check_no_final(root, study.profile)


def only_block(views, cohort, study, edit=None):
    """(observed rows, {view: codes}) of a cohort that fits into one block."""
    (_, rows, codes), = encode_blocks(views, cohort, study, edit)
    return rows, codes


def change_future(rows):
    """Copy of (base, sign, tick, 64) rows with every row from the onset on changed."""
    later = rows.copy()
    later[:, :, ONSET:] = 1.0 - 2.0 * later[:, :, ONSET:]
    return later


def witness(name, cohort, fit, norm, codes, runs, affine):
    """Checked fields of one arm on DEV codes, without a cutoff, risk or first hit.

    runs has the scores of the arm, those after a changed future and those of RAW.
    """
    scores, again, raw = runs
    own = arm_codes(name, codes, cohort.endpoints)
    truth = not cohort.skewed and ic.fit_reads_truth(
        name, fit, norm[:, 0], codes[:, 0])
    found = {"depends_on_truth": truth, "gap_to_raw": float(np.abs(scores - raw).max())}
    checks = {
        "silent_before_first_score": not scores[:, :, :kernels.BURN].any(),
        "causal_prefix": np.array_equal(again[:, :, :ONSET], scores[:, :, :ONSET]),
        "access": truth == (ic.access(name) == ic.PRIVILEGED)}
    if len(cohort.signs) > 1:
        found["sign_code_gap"] = float(np.abs(own[:, 0] + own[:, 1]).max() / np.abs(codes).max())
        found["sign_score_gap"] = float(np.abs(scores[:, 0] - scores[:, 1]).max())
    if name == KNOWN_CENTER:
        checks["odd_about_the_origin"] = found["sign_code_gap"] <= ic.CODE_RTOL
    if affine and name.endswith("_RECENTERED"):
        checks["recentered_is_raw"] = found["gap_to_raw"] <= ic.AFFINE_RTOL * max(1.0, raw.max())
    failed = [check for check, passed in checks.items() if not passed]
    if failed:
        raise ValueError(f"{name} failed {'+'.join(failed)}: {found}")
    return {**found, "status": l24.PASS}


def dev_table(study, views, **shared):
    """Witness of every panel, condition, view and arm, from CENTER_FIT, NORM and DEV alone."""
    table = []
    for panel in PANELS:
        _, norm = only_block(views, COHORTS[study.profile][directory(panel, NORM)], study)
        fits = fit_panel(norm)
        for condition, cohort in dev_cohorts(study.profile, panel).items():
            rows, codes = only_block(views, cohort, study)
            check_inputs(rows, cohort, study)
            _, later = only_block(views, cohort, study, change_future)
            for view in b03.VIEWS:
                scores = {name: np.concatenate(list(path_scores(
                    name, fits[view, name], codes[view], cohort.endpoints))) for name in cohort.arms}
                for name, found in scores.items():
                    fit = fits[view, name]
                    again = np.concatenate(list(path_scores(
                        name, fit, later[view], cohort.endpoints)))
                    checked = witness(name, cohort, fit, norm[view], codes[view],
                                      (found, again, scores[RAW]), view == risk.PCA)
                    table.append({
                        "panel": panel, "condition": condition, "view": view, "arm": name,
                        "access": ic.access(name), "n_base": len(rows), "n_signs": rows.shape[1],
                        "n_endpoints": 1 + len(cohort.endpoints),
                        "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL), **checked})
    shared.update(
        schema=SCHEMA, profile=study.profile, lock_sha256=study.sha256)
    return pd.DataFrame([{**shared, **row} for row in table], columns=list(COLUMNS))


def toy_views():
    """Three curved views and an affine one in the place of PCA; two read skewed columns."""
    affine, curved = ic.toy_views().values()
    return dict(zip(b03.VIEWS, (
        curved, lambda rows: np.tanh(rows[:, 44:52]),
        lambda rows: curved(np.roll(rows, 8, axis=1)), affine)))


def report(table):
    """Print the access and the sign gaps of every arm."""
    for row in table.itertuples():
        print(f"{row.panel} {row.condition} {row.view} {row.arm} truth={row.depends_on_truth} "
              f"sign_code_gap={row.sign_code_gap:.3g} sign_score_gap={row.sign_score_gap:.3g} "
              f"gap_to_raw={row.gap_to_raw:.3g} {row.status}")


def _parser():
    """Command line of all stages."""
    parser = argparse.ArgumentParser(description="F28-L02 center panels, DEV witness and CAL seal")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("synthetic")
    for stage in ("lock", "dev", "cache", "seal", "verify"):
        options = stages.add_parser(stage)
        options.add_argument("--lineage-root", type=Path, required=True,
                             help="B03 cache root, of which only norm/READY.json is read")
        if stage != "lock":
            options.add_argument("--lock", type=Path, required=True, help="file of stage lock")
            options.add_argument("--lock-sha256", type=pc._digest, required=True,
                                 help="its published lock_sha256")
        if stage in ("cache", "seal", "verify"):
            options.add_argument("--cache-root", type=Path, required=True,
                                 help="existing local directory of the F28-L02 cohorts")
        if stage in ("lock", "dev", "seal"):
            options.add_argument("--output", type=Path, required=True, help="new file")
        if stage in ("cache", "verify"):
            needed = stage == "verify"
            options.add_argument("--seal", type=Path, required=needed, help="needed for HOLD")
            options.add_argument("--seal-sha256", type=pc._digest, required=needed,
                                 help="its published seal_sha256, needed for HOLD")
        if stage in ("dev", "cache"):
            options.add_argument("--source-csv", type=Path, required=True, help="L05 table")
            options.add_argument("--checkpoint-dir", type=Path, required=True,
                                 help="private L13 directory")
            options.add_argument("--device", required=True, help="cuda:0")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        if stage == "cache":
            options.add_argument("--cohort", choices=tuple(COHORTS[PRIMARY]), required=True)
    return parser


def run(args, study, lineage, output):
    """Run one stage of the primary profile on its verified study."""
    if args.stage == "lock":
        b03.write_seal({**study.body, "lock_sha256": study.sha256}, output)
    elif args.stage in ("dev", "cache"):
        if args.stage == "cache":
            authorize(args.cohort, args.cache_root, study, args.seal, args.seal_sha256)
        views = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
        pt.check_views(views, lineage)
        if args.stage == "dev":
            table = dev_table(study, views, declared_code_commit=args.code_commit)
            report(table)
            print(f"{output.name} rows={len(table)} csv_sha256={e0.publish(table, output)}")
        else:
            manifest = write_cohort(
                views, args.cohort, args.cache_root, study, code_commit=args.code_commit)
            print(f"{args.cohort} shape={manifest['shape']} input={manifest['input_sha256']}")
    else:
        if args.stage == "seal":
            seal = make_seal(args.cache_root, study)
            b03.write_seal(seal, output)
            sealed = read_seal(output, seal["seal_sha256"], study)
        else:
            sealed = verify_seal(args.seal, args.seal_sha256, args.cache_root, study)
        print(f"symmetric_cuts={len(sealed.cuts)} skew_cuts={len(sealed.skew)} "
              f"seal_sha256={sealed.sha256}")


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.stage == "synthetic":
        study = make_study(SMOKE, None)
        report(dev_table(study, toy_views()))
    else:
        root = getattr(args, "cache_root", None)
        if root is not None and root.resolve() == args.lineage_root.resolve():
            parser.error("--cache-root must differ from the B03 root")
        output = root / args.cohort if args.stage == "cache" else getattr(args, "output", None)
        if output is not None:
            e0._check_new(output)
        lineage = pt.read_lineage(args.lineage_root)
        if args.stage == "lock":
            study = make_study(PRIMARY, lineage)
        else:
            study = open_study(args.lock, args.lock_sha256, PRIMARY, lineage)
        check_parent(study, lineage)
        run(args, study, lineage, output)
    print(f"{study.profile} lock_sha256={study.sha256}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
