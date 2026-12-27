"""F28-L01: odd codes about an input center estimated from raw rows, on the frozen W101 views.

CLI: python -m experiments.dec27_l4_input_center STAGE
    lock       --lineage-root DIR --output JSON: the grid, keys and FIT centers, on the CPU
    smoke      --lineage-root DIR --lock JSON --lock-sha256 HEX --source-csv CSV
               --checkpoint-dir DIR --device cuda:0 --code-commit SHA --output CSV
    synthetic  two toy views in a toy world, on the CPU; nothing is written
Exit status is 0 for a complete stage. Any mismatch raises and publishes nothing. Nothing is
trained or overwritten, and no stage draws or reads CAL, HOLD or ALT.

Code: O_c(x) = (phi(x) - phi(2c - x)) / 2, with x and 2c - x both encoded as inputs. phi(-x) is
not reused, as it does not determine phi(2c - x).

Centers: FIT128 and FIT1024 are the means of the first 128 and 1024 rows of one raw, unreflected
CENTER_FIT stream. They are nested and so dependent, and the small one reads no later row.
TRUE_CENTER is the generator mean. It is privileged: only ODD_KNOWN and the diagnostic column
privileged_center_error read it.

Latent part: every arm has the population scale of its own NORM codes at x, and NORM is separate
from CENTER_FIT and DEV. RAW and the RECENTERED arms subtract the NORM mean of their codes. The
other odd arms keep a nominal latent center of exactly zero.

Isolation: RAW reads the codes at x alone, and an odd arm those at x and at 2c - x of its own
center. Its fit, its scale floor, its validity and the size behind its gaps use these codes only.
The smoke adds TRUTH_PROBE to the codes at 2c - x of the true center, and a deployable arm must
keep its transform and its mapped codes bit for bit. depends_on_truth says whether an arm moves.

Keys: the band starts at replicate 4300000, above the C04 reservoirs, which end at 4130127.
CENTER_FIT, NORM, DEV and the reserved roles share no replicate, whatever their generator roles,
and the lock names the seed, world, generator role and replicate range of each.

Identities: for affine phi(x) = xA + b, O_c(x) = (x - c)A = phi(x) - phi(c). An error d in c is
then the constant -dA, which recentering removes, so a RECENTERED arm equals RAW. Other views
need not do this. Every view has O_c(2c - x) = -O_c(x) and O_c(c) = 0.

Rounding: 2c is exact in binary floating point, so the reflection is exact at c = 0 and at x = c.
Otherwise each subtraction rounds once, and two reflections give x back within
eps * (|2c - x| + |x|). An affine code sums 64 float64 products, with an error near 64 * eps =
1.4e-14 of their absolute sum, and AFFINE_RTOL = 1e-9 leaves room for cancellation. The neural
views compute in float32, so codes at inputs that differ by rounding agree up to CODE_RTOL =
1e-4, the tolerance of L24 for another batch shape.

Nulls: SOURCE has its center at the origin and cannot show code that takes the origin as known.
TRANSLATED adds one constant to every value and shows it. It is an input shift for frozen
encoders, so its codes are a witness and no result. A translation must follow any stratum, as
PRIVATE_SCALE_X2 scales about the origin. The mean is the reflection center of a symmetric null
only. An asymmetric null has no such center, and the estimate here does not repair that.

Reading: a smoke of identities, roles and access, without a score, cutoff, risk or power. F28-L02
adds those. The lock reserves its cohort keys, and this module refuses to draw them.
"""
import argparse
import json
import time
from dataclasses import replace
from itertools import product
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_parity as parity
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_transfer as pt
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, LINEAR_SHARED, NORM, OBS_DIM, ONSET, TICKS)
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE

SCHEMA, DESIGN = "F28_L01_INPUT_CENTER_V1", "REFLECTION_ABOUT_AN_ESTIMATED_INPUT_CENTER"
W101, SYNTHETIC = "W101_FIT_DEV_SMOKE", "SYNTHETIC_SMOKE"
CENTER_FIT, DEV = "CENTER_FIT", b01.DEV
TRUE, SIZES = "TRUE_CENTER", {"FIT128": 128, "FIT1024": 1024}
CENTERS = (TRUE, *SIZES)
ZERO, NORM_MEAN = "NOMINAL_ZERO", "SEPARATE_NORM_MEAN"
PRIVILEGED, DEPLOYABLE = "PRIVILEGED_TRUE_CENTER", "NO_TRUE_CENTER"
ROWS = {CENTER_FIT: max(SIZES.values()), NORM: TICKS, DEV: TICKS}
NULLS = {"SOURCE": 0.0, "TRANSLATED": 0.5}
# Cohorts of F28-L02, fixed before any outcome and closed here.
RESERVED = {CAL: b01.Key(CAL, 4310000, 512), HOLD: b01.Key(HOLD, 4320000, 1024),
            ALT: b01.Key(ALT, 4330000, 128)}
AFFINE_RTOL, CODE_RTOL = parity.AFFINE_RTOL, l24.CROSS_SHAPE_RTOL
# Added to the codes of the privileged endpoint by the isolation witness.
TRUTH_PROBE = 1e12
COLUMNS = (
    "schema", "design", "plan", "lock_sha256", "lineage_sha256", "declared_code_commit", "null",
    "view", "state_sha256", "arm", "input_center", "latent_center", "access", "depends_on_truth",
    "n_center_rows", "center_sha256", "center_noise_floor", "privileged_center_error",
    "norm_rows_sha256", "transform_sha256", "n_norm_base", "n_dev_base", "latent_offset",
    "largest_gap_to_raw", "affine_gap", "reflection_gap", "center_gap", "prefix_gap", "status")


class Arm(NamedTuple):
    """Input center of one arm, None for RAW, and its latent center."""
    center: Optional[str]
    latent: str


class Plan(NamedTuple):
    """World and open cohort keys of one run type."""
    name: str
    world_id: int
    keys: dict


class Center(NamedTuple):
    """Frozen mean of a FIT prefix; noise_floor is the length expected from sampling error."""
    value: np.ndarray
    n_rows: int
    rows_sha256: str
    noise_floor: float


ARMS = {
    "RAW": Arm(None, NORM_MEAN), "ODD_KNOWN": Arm(TRUE, ZERO),
    "ODD_FIT128": Arm("FIT128", ZERO), "ODD_FIT128_RECENTERED": Arm("FIT128", NORM_MEAN),
    "ODD_FIT1024": Arm("FIT1024", ZERO), "ODD_FIT1024_RECENTERED": Arm("FIT1024", NORM_MEAN)}
PLANS = {
    W101: Plan(W101, b01.UNIT.world_id, {
        CENTER_FIT: b01.Key(DIAG, 4300000, 1), NORM: b01.Key(NORM, 4301000, 32),
        DEV: b01.Key(DIAG, 4302000, 4)}),
    SYNTHETIC: Plan(SYNTHETIC, e0.SMOKE.world_id, {
        CENTER_FIT: b01.Key(DIAG, 4309000, 1), NORM: b01.Key(NORM, 4309100, 4),
        DEV: b01.Key(DIAG, 4309200, 2)})}


def access(name):
    """Whether an arm is allowed to read the true center."""
    return PRIVILEGED if ARMS[name].center == TRUE else DEPLOYABLE


def _frozen(values):
    """Copy of a vector over immutable bytes, so that no caller can make it writable again."""
    return np.frombuffer(np.asarray(values, dtype=np.float64).tobytes(), dtype=np.float64)


def true_center(null):
    """Privileged generator mean: the linear source has mean zero, and the null adds its shift."""
    return _frozen(np.full(OBS_DIM, NULLS[null]))


def draw(plan, role, null):
    """Unreflected raw rows (base, tick, 64) of one open role."""
    if role not in plan.keys:
        raise ValueError(f"{role} is closed in F28-L01")
    key, world = plan.keys[role], d0.make_world(e0.SEED, plan.world_id)
    paths = [d0.sample_rows(world, key.role, ROWS[role], replicate=base)
             for base in range(key.first, key.first + key.n_base)]
    return np.stack(paths) + NULLS[null]


def fit_center(rows, size, *, role):
    """Center of the first size raw FIT rows; later rows are not read, not even to check them."""
    if role != CENTER_FIT:
        raise ValueError(f"an input center is fitted on {CENTER_FIT} only, got role {role!r}")
    if size not in SIZES.values() or len(rows) < size:
        raise ValueError(f"needs a declared size and as many rows, got {size} of {len(rows)}")
    used = l24._check("FIT rows", rows[:size], OBS_DIM)
    # A repeated row, or a row with its reflection about the origin, is no independent row.
    if len(np.unique(np.abs(used), axis=0)) < size:
        raise ValueError("FIT rows must be distinct and unreflected")
    spread = used.std(axis=0, ddof=1)
    if not (spread > monitor.CONSTANT_RTOL * np.abs(used).max(axis=0)).all():
        raise ValueError("FIT rows have a constant column")
    return Center(_frozen(used.mean(axis=0)), size, array_sha256(used),
                  float(np.sqrt(np.sum(spread ** 2) / size)))


def fit_centers(plan, null):
    """({name: Center} of both sizes, {name: vector} with the privileged true center first)."""
    rows = draw(plan, CENTER_FIT, null)[0]
    fitted = {name: fit_center(rows, size, role=CENTER_FIT) for name, size in SIZES.items()}
    return fitted, {TRUE: true_center(null),
                    **{name: found.value for name, found in fitted.items()}}


def reflect(rows, center):
    """Rows 2c - x, to be encoded as inputs."""
    if center.shape != (OBS_DIM,) or rows.shape[-1:] != (OBS_DIM,):
        raise ValueError(f"needs {OBS_DIM} columns, got {rows.shape} and {center.shape}")
    mirrored = 2.0 * center - rows
    if not np.isfinite(mirrored).all():
        raise ValueError("reflected rows must be finite")
    return mirrored


def check_involution(rows, center):
    """Raise unless c is a fixed point and two reflections return x up to their rounding."""
    mirrored = reflect(rows, center)
    bound = np.finfo(np.float64).eps * (np.abs(mirrored) + np.abs(rows))
    if not (np.array_equal(reflect(center, center), center)
            and (np.abs(reflect(mirrored, center) - rows) <= bound).all()):
        raise ValueError("the reflection is not an involution about its center")


def encode(views, paths, centers):
    """{view: (base, endpoint, tick, 8) codes}: endpoint 0 is x, then 2c - x of each center.

    All views read the same padded B01 batches, and endpoints of one x keep its base and tick.
    """
    blocks = (np.stack([path, *(reflect(path, center) for center in centers.values())])
              for path in paths)
    parts = {name: [] for name in views}
    for rows, kept in b01.encode_batches(block.reshape(-1, OBS_DIM) for block in blocks):
        for name, view in views.items():
            parts[name].append(l24._check(f"{name} codes", view(rows), b01.WIDTH)[:kept])
    shape = len(paths), 1 + len(centers), paths.shape[1], b01.WIDTH
    return {name: np.concatenate(found).reshape(shape) for name, found in parts.items()}


def odd(codes, endpoint):
    """O_c(x) from the endpoint x and one reflected endpoint."""
    return (codes[:, 0] - codes[:, endpoint]) / 2.0


def own_codes(name, codes):
    """Codes (base, endpoint, tick, 8) that one arm may read: at x, then at its own 2c - x."""
    center = ARMS[name].center
    read = [0] if center is None else [0, 1 + CENTERS.index(center)]
    return np.take(codes, read, axis=1)


def arm_codes(name, codes):
    """Codes (base, tick, 8) of one arm at x, from the endpoints of all CENTERS."""
    own = own_codes(name, codes)
    return own[:, 0] if ARMS[name].center is None else odd(own, 1)


def fit_arm(name, codes, *, role):
    """b02.Fit of one arm from NORM endpoints; the B02 fit refuses any other role.

    The moments, the floor and so the refusal read the endpoints of this arm alone.
    """
    own, rows = own_codes(name, codes), arm_codes(name, codes).reshape(-1, b01.WIDTH)
    fit = b02.fit_geometry(rows, role=role)
    # The rounding residue of an absent odd part is small against the codes and no signal.
    floor = monitor.CONSTANT_RTOL * np.abs(own).max(axis=(0, 1, 2))
    if fit.status != COMPLETE or not (rows.std(axis=0) > floor).all():
        raise ValueError(f"{name} has a constant column in NORM")
    if ARMS[name].latent == ZERO:
        fit = replace(fit, reference=replace(fit.reference, center=_frozen(np.zeros(b01.WIDTH))))
    return fit


def move_truth(codes):
    """Copy of endpoint codes with only the privileged endpoint moved, by TRUTH_PROBE."""
    moved = codes.copy()
    moved[:, 1 + CENTERS.index(TRUE)] += TRUTH_PROBE
    return moved


def fit_reads_truth(name, fit, norm, codes):
    """Whether the validity, transform or mapped codes of one arm follow the privileged endpoint.

    fit is the accepted fit of norm, so a refusal after the move can come from the move only.
    """
    try:
        again = fit_arm(name, move_truth(norm), role=NORM)
    except ValueError:
        return True
    digests = [b02.transform_sha256(found, b02.DIAGONAL) for found in (fit, again)]
    mapped = b02.diagonal(again, arm_codes(name, move_truth(codes)))
    return digests[0] != digests[1] or not np.array_equal(
        mapped, b02.diagonal(fit, arm_codes(name, codes)))


def _gap(values, size):
    return float(np.abs(values).max() / size)


def measure(plan, views, null, affine):
    """One row per view and arm of one null; a failed check raises.

    affine names the views that must also satisfy the affine identities.
    """
    fitted, centers = fit_centers(plan, null)
    norm = encode(views, draw(plan, NORM, null), centers)
    paths = draw(plan, DEV, null)
    for center in centers.values():
        check_involution(paths, center)
    codes, later = encode(views, paths, centers), paths.copy()
    later[:, ONSET:] = 1.0 - 2.0 * later[:, ONSET:]
    changed = encode(views, later, centers)
    moved = encode(views, paths, {**centers, TRUE: centers[TRUE] + 1.0})
    again = {name: encode(views, reflect(paths, center), {name: center})
             for name, center in centers.items()}
    fixed = {name: encode(views, center[None, None], {name: center})
             for name, center in centers.items()}
    table = []
    for view, name in product(views, ARMS):
        (center, latent), own = ARMS[name], arm_codes(name, codes[view])
        fit, raw = (fit_arm(arm, norm[view], role=NORM) for arm in (name, "RAW"))
        size = np.abs(own_codes(name, codes[view])).max()
        reference = b02.diagonal(raw, codes[view][:, 0])
        prefix = arm_codes(name, changed[view])[:, :ONSET] - own[:, :ONSET]
        moves = not np.array_equal(arm_codes(name, moved[view]), own)
        found = {
            "depends_on_truth": moves or fit_reads_truth(name, fit, norm[view], codes[view]),
            "prefix_gap": _gap(prefix, size),
            "largest_gap_to_raw": _gap(b02.diagonal(fit, own) - reference, 1.0)}
        checks = {
            "causal_prefix": found["prefix_gap"] == l24.SAME_SHAPE_RTOL,
            "access": found["depends_on_truth"] == (access(name) == PRIVILEGED)}
        if center is not None:
            at = fixed[center][view]
            found.update(
                affine_gap=_gap(own - (codes[view][:, 0] - at[:, 0]), size),
                reflection_gap=_gap(own + odd(again[center][view], 1), size),
                center_gap=_gap(odd(at, 1), size))
            checks["reflection"] = found["reflection_gap"] <= CODE_RTOL
            checks["center"] = found["center_gap"] <= CODE_RTOL
            if view in affine:
                checks["affine"] = found["affine_gap"] <= AFFINE_RTOL
                checks["recentered_is_raw"] = latent == ZERO or (
                    found["largest_gap_to_raw"] <= AFFINE_RTOL * np.abs(reference).max())
        failed = [check for check, passed in checks.items() if not passed]
        if failed:
            raise ValueError(f"{null} {view} {name} failed {'+'.join(failed)}: {found}")
        offset = arm_codes(name, norm[view]).mean(axis=(0, 1)) / fit.reference.scale
        table.append({
            "null": null, "view": view, "arm": name, "input_center": center or risk.NO_TARGET,
            "state_sha256": getattr(views[view], "fields", {}).get("state_sha256"),
            "latent_center": latent, "access": access(name), "norm_rows_sha256": fit.rows_sha256,
            "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL),
            "latent_offset": float(np.linalg.norm(offset)), **found, "status": l24.PASS})
        if center is not None:
            table[-1]["center_sha256"] = array_sha256(centers[center])
        if center in fitted:
            table[-1].update(
                n_center_rows=fitted[center].n_rows,
                center_noise_floor=fitted[center].noise_floor,
                privileged_center_error=float(
                    np.linalg.norm(centers[center] - centers[TRUE])))
    return table


def smoke(plan, views, affine, **shared):
    """Checked table of both nulls."""
    rows = [row for null in NULLS for row in measure(plan, views, null, affine)]
    shared.update(schema=SCHEMA, design=DESIGN, plan=plan.name,
                  n_norm_base=plan.keys[NORM].n_base, n_dev_base=plan.keys[DEV].n_base)
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS))


def identity(key, world_id, n_rows):
    """Generator coordinates of one cohort as the lock names them."""
    return {"seed": e0.SEED, "world_id": world_id, **key._asdict(),
            "base_range": [key.first, key.first + key.n_base], "rows_per_base": n_rows}


def check_disjoint(plan):
    """Raise if two roles, open or reserved, share a replicate, even with two generator roles."""
    used = [base for key in (*plan.keys.values(), *RESERVED.values())
            for base in range(key.first, key.first + key.n_base)]
    if len(set(used)) < len(used):
        raise ValueError("two F28-L01 roles share a replicate")


def make_lock(plan, lineage):
    """Every choice fixed before an outcome, both FIT centers by digest, and the lock digest.

    lineage has the verified encoder identities, or None for the toy views, which have none.
    """
    check_disjoint(plan)
    modules = b01, b02, b03, l12, l24, parity, pc, pt, d0, monitor
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    body = b03._plain({
        "schema": SCHEMA, "design": DESIGN, "status": "LOCKED_BEFORE_FINAL_OUTCOMES",
        "plan": plan.name,
        "world": {"seed": e0.SEED, "world_id": plan.world_id, "cell": LINEAR_SHARED},
        "roles": {role: identity(key, plan.world_id, ROWS[role])
                  for role, key in plan.keys.items()},
        "role_overlap": "NO_REPLICATE_IN_TWO_ROLES",
        "reserved_and_closed": {role: identity(key, b01.UNIT.world_id, TICKS)
                                for role, key in RESERVED.items()},
        "nulls": {"translation": NULLS, "stratum": CLEAN, "order": "TRANSLATION_AFTER_STRATUM",
                  "center_identified_by": "SYMMETRY_AND_A_FINITE_MEAN"},
        "arms": {name: {**arm._asdict(), "access": access(name),
                        "encoder_passes": 1 if arm.center is None else 2}
                 for name, arm in ARMS.items()},
        "center": {"estimator": "MEAN_OF_UNREFLECTED_RAW_ROWS", "sizes": SIZES,
                   "nesting": "PREFIXES_OF_ONE_STREAM", "update": "NONE_AFTER_FIT"},
        "normalization": {"fit_role": NORM, "geometry": b02.DIAGONAL,
                          "scale": "POPULATION_SD_OF_THE_ARM_CODES_AT_X",
                          "floor_and_validity": "ENDPOINTS_OF_THE_SAME_ARM_ONLY"},
        "truth_probe": TRUTH_PROBE,
        "availability": {"reflected_input": "CURRENT_ROW_AND_FROZEN_CENTER",
                         "order": [CENTER_FIT, NORM, DEV], "lookahead_rows": 0},
        "interface": dict(l24.INTERFACE), "encode_rows": b01.ENCODE_ROWS,
        "tolerances": {"affine": AFFINE_RTOL, "code": CODE_RTOL,
                       "input": "EPS_TIMES_SUM_OF_ABS_2C_MINUS_X_AND_ABS_X"},
        "encoders": lineage,
        "centers": {null: {name: {
            "n_rows": found.n_rows, "rows_sha256": found.rows_sha256,
            "center_sha256": array_sha256(found.value), "noise_floor": found.noise_floor}
            for name, found in fit_centers(plan, null)[0].items()} for null in NULLS},
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})
    return {**body, "lock_sha256": risk._json_sha256(body)}


def read_lock(path, published, plan, lineage):
    """Digest of the published lock, if this code, its keys and the encoders give it again."""
    lock = json.loads(Path(path).read_text())
    if not isinstance(lock, dict):
        raise ValueError("lock must be a JSON object")
    digest = lock.pop("lock_sha256", None)
    l12._match("lock sha256", risk._json_sha256(lock), digest)
    l12._match("published lock sha256", digest, published)
    expected = make_lock(plan, lineage)
    del expected["lock_sha256"]
    for name in dict.fromkeys((*expected, *lock)):
        l12._match(f"lock {name}", lock.get(name), expected.get(name))
    return digest


def toy_views():
    """An affine view and a curved one with odd and even parts, for the synthetic smoke."""
    mix = np.eye(OBS_DIM)[:, :b01.WIDTH] + np.eye(OBS_DIM)[:, -b01.WIDTH:]

    def curved(rows):
        linear = rows @ mix
        return np.tanh(linear) + 0.2 * linear ** 2

    return {"AFFINE": lambda rows: rows @ mix + 0.5, "CURVED": curved}


def report(table):
    """Print the access, the identities and the recentering gap of every arm."""
    for row in table.itertuples():
        print(f"{row.null} {row.view} {row.arm} {row.access} truth={row.depends_on_truth} "
              f"affine_gap={row.affine_gap:.3g} reflection_gap={row.reflection_gap:.3g} "
              f"gap_to_raw={row.largest_gap_to_raw:.3g} {row.status}")


def _parser():
    """Command line of the three stages."""
    parser = argparse.ArgumentParser(description="F28-L01 estimated input reflection center")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("synthetic")
    for stage in ("lock", "smoke"):
        options = stages.add_parser(stage)
        options.add_argument("--lineage-root", type=Path, required=True,
                             help="B03 cache root, of which only norm/READY.json is read")
        options.add_argument("--output", type=Path, required=True, help="new file")
    # options is now the parser of stage smoke, the only one that loads the encoders.
    options.add_argument("--lock", type=Path, required=True, help="file of stage lock")
    options.add_argument("--lock-sha256", type=pc._digest, required=True,
                         help="its published lock_sha256")
    options.add_argument("--source-csv", type=Path, required=True, help="L05 table")
    options.add_argument("--checkpoint-dir", type=Path, required=True,
                         help="private L13 directory")
    options.add_argument("--device", required=True, help="cuda:0")
    options.add_argument("--code-commit", type=b01._commit, required=True,
                         help="full SHA-1 of the checkout; the lock pins the sources themselves")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    args, started = _parser().parse_args(argv), time.perf_counter()
    if args.stage == "synthetic":
        plan = PLANS[SYNTHETIC]
        digest = make_lock(plan, None)["lock_sha256"]
        report(smoke(plan, toy_views(), ("AFFINE",), lock_sha256=digest))
    else:
        e0._check_new(args.output)
        plan, lineage = PLANS[W101], pt.read_lineage(args.lineage_root)
        if args.stage == "lock":
            lock = make_lock(plan, lineage)
            b03.write_seal(lock, args.output)
            digest = lock["lock_sha256"]
        else:
            digest = read_lock(args.lock, args.lock_sha256, plan, lineage)
            views = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
            pt.check_views(views, lineage)
            table = smoke(plan, views, (risk.PCA,), lock_sha256=digest,
                          lineage_sha256=risk._json_sha256(lineage),
                          declared_code_commit=args.code_commit)
            report(table)
            print(f"{args.output.name} rows={len(table)} "
                  f"csv_sha256={e0.publish(table, args.output)}")
    print(f"{plan.name} lock_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
