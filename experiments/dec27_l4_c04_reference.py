"""C04 reservoir cache: 64 extra CLEAN rows per monitored base, coded by the frozen W101 views.

CLI: python -m experiments.dec27_l4_c04_reference STAGE --role ROLE --cache-root DIR
     --reservoir DIR
    encode  --source-csv CSV --checkpoint-dir DIR --device cuda:0 --code-commit SHA: on the GPU
    verify  check a finished reservoir again, on the CPU
ROLE is DEV or CAL. Exit status is 0 for a complete stage, and any mismatch raises. Nothing is
fitted, scored, calibrated or overwritten.

Rows: base i of a role belongs to base i of its B01 monitoring cohorts under --cache-root, the B03
cache root, of which only manifests are read. Its 64 rows are one unshifted CLEAN DIAG draw at
replicate FIRST[role] + i, shared by both conditions of the role. Sign -1 is the exact reflection
of the raw rows. Each orientation is encoded by itself, as a view need not be odd, in the batches
of 1024 rows of B01, so that both caches round alike.

Directory, one per role, mode 0700 and ignored by Git: RAW_ROWS.npy (base, sign, row, column) and
ARM.npy per view (base, sign, row, dim), in float64, then READY.json. The marker is written last,
after the stored files pass the check of stage verify: shapes, digests, finite values, the replay
of every draw and its reflection. The CPU check does not encode again, so the code digests show
only that the codes are the stored ones.

Consumer: load_reservoir gives raw frozen codes in base order, the reference argument of
dec27_l4_c04_scores.score_arm, which maps them by the B02 fit and takes the first 16, 32 or 64.

HOLD and ALT are reserved. The CLI refuses them, and write_reservoir needs the digests of the
published artifacts in GATES. It records these digests. The caller must verify the artifacts.
"""
import argparse
import json
import math
import re
from pathlib import Path
from types import MappingProxyType

import numpy as np
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_c04_scores as c04
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, DIAG, HOLD, OBS_DIM
from experiments.masked_night_reconstruction import array_sha256

SCHEMA, RAW, DEV, ROWS = "C04_RESERVOIR_V1", "RAW_ROWS", b01.DEV, c04.REFERENCE_ROWS
FIRST = MappingProxyType({DEV: 4100000, CAL: 4110000, HOLD: 4120000, ALT: 4130000})
COHORTS = MappingProxyType({DEV: ("dev-null",), **b03.PAIRS})
GATES = MappingProxyType({
    DEV: (), CAL: (), HOLD: ("cal_seal_sha256",), ALT: ("cal_seal_sha256", "hold_table_sha256")})
OPEN, OWN = (DEV, CAL), ("code_commit", "gates", "raw_sha256", "versions")


def check_gates(role, gates):
    """The gate digests that a role needs, if they are all there and no other is."""
    if role not in GATES:
        raise ValueError(f"role must be one of {tuple(GATES)}, got {role!r}")
    gates = dict(gates or {})
    l12._match(f"{role} gates", sorted(gates), sorted(GATES[role]))
    for name, digest in gates.items():
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(f"{name} must be 64 lowercase hex digits, got {digest!r}")
    return gates


def reservoir_key(role):
    """Generator keys of one role, with as many bases as its monitoring cohort."""
    return b01.Key(DIAG, FIRST[role], b03.COHORTS[COHORTS[role][0]].key.n_base)


def _world():
    return d0.make_world(e0.SEED, b01.UNIT.world_id)


def _digest(array):
    return array_sha256(np.ascontiguousarray(array))


def read_monitors(cache_root, role, lineage):
    """{directory: identity} of the checked monitoring manifests of one role on shared bases."""
    manifests = {name: b03.read_cohort(cache_root, name, lineage) for name in COHORTS[role]}
    first, *others = manifests.values()
    for other in others:
        for field in ("base_range", "signs", "target_sha256", "prefix_sha256"):
            l12._match(f"{role} pair {field}", other[field], first[field])
    return {name: b03.cohort_identity(manifest) for name, manifest in manifests.items()}


def contract(cache_root, role):
    """Every manifest field that the role, the B03 lineage and this code decide before a draw."""
    lineage, world = b03.lineage(b03.read_manifest(cache_root, "norm")), _world()
    key = reservoir_key(role)
    paths = [key.n_base, len(b01.SIGNS), ROWS]
    files = [Path(__file__), *(Path(module.__file__) for module in (b01, l24, d0, c04))]
    return b03._plain({
        "schema": SCHEMA, "status": b01.READY, "interface": dict(l24.INTERFACE), "role": role,
        "stratum": CLEAN, "target": b01.NO_TARGET, **lineage,
        "monitors": read_monitors(cache_root, role, lineage),
        "pairing": "BASE_ORDINAL_WITHIN_ROLE", "shared_by": "EVERY_MONITOR_OF_THE_ROLE",
        "generator": {"seed": world.seed, "world_id": world.world_id, **key._asdict()},
        "base_range": [key.first, key.first + key.n_base], "signs": b01.SIGNS,
        "negative": "REFLECTED_RAW_ROWS", "nested_widths": c04.WIDTHS, "fit_use": "NONE",
        "axes": ["base", "sign", "row", "dim"], "dtype": np.dtype(np.float64).str,
        "shape": [*paths, b01.WIDTH], "raw_shape": [*paths, OBS_DIM],
        "encode_rows": b01.ENCODE_ROWS, "padding": "ZERO_ROWS_DROPPED",
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def check_views(views, world, fixed):
    """Raise unless the loaded views have the states and bases of the monitored codes."""
    source, identities = b01._lineage(views, world)
    found = {arm: {"array": f"{arm}.npy", **fields} for arm, fields in identities.items()}
    for part, value in b03._plain({"source": source, "views": found}).items():
        l12._match(f"loaded {part}", value, fixed[part])


def check_arrays(directory, manifest):
    """{view: read-only codes}, if every array fits the manifest and every draw replays."""
    described = {RAW: (manifest["raw_shape"], manifest["raw_sha256"]), **{
        arm: (manifest["shape"], view.get("codes_sha256"))
        for arm, view in manifest["views"].items()}}
    arrays = {}
    for name, (shape, digest) in described.items():
        array = np.load(Path(directory) / f"{name}.npy", mmap_mode="r", allow_pickle=False)
        found = array.dtype.str, list(array.shape)
        l12._match(f"{name} array", found, (manifest["dtype"], shape))
        l12._match(f"{name} sha256", _digest(array), digest)
        if not np.isfinite(array).all():
            raise ValueError(f"{name} must be finite")
        arrays[name] = array
    raw, world = arrays.pop(RAW), _world()
    for pair, base in zip(raw, range(*manifest["base_range"])):
        rows = d0.sample_rows(world, DIAG, ROWS, replicate=base)
        if not np.array_equal(pair, np.stack([rows, -rows])):
            raise ValueError(f"base {base} is not the reflected pair of its own draw")
    return arrays


def write_reservoir(views, role, output, *, cache_root, code_commit, gates=None):
    """Encode the reservoir of one role, check it, then write READY.json; returns the manifest.

    views is {arm: FrozenView} in L24 order. HOLD and ALT need the digests named in GATES, which
    the caller takes from artifacts that it has verified.
    """
    gates, code_commit = check_gates(role, gates), b01._commit(code_commit)
    output, root = Path(output), Path(cache_root).resolve()
    if root in (output.resolve(), *output.resolve().parents):
        raise ValueError("a reservoir must lie outside the B03 cache root")
    fixed, world = contract(cache_root, role), _world()
    check_views(views, world, fixed)
    output.mkdir(mode=0o700)
    (output / ".gitignore").write_text("*\n")
    shapes = {RAW: fixed["raw_shape"], **dict.fromkeys(views, fixed["shape"])}
    arrays = {name: np.lib.format.open_memmap(
        output / f"{name}.npy", mode="w+", dtype=np.float64, shape=tuple(shape))
        for name, shape in shapes.items()}

    def blocks():
        """Signed raw rows of every base in order, stored as they are drawn."""
        for pair, base in zip(arrays[RAW], range(*fixed["base_range"])):
            rows = d0.sample_rows(world, DIAG, ROWS, replicate=base)
            pair[:] = np.stack([sign * rows for sign in b01.SIGNS])
            yield pair.reshape(-1, OBS_DIM)

    done = 0
    for rows, kept in b01.encode_batches(blocks()):
        for arm, view in views.items():
            arrays[arm].reshape(-1, b01.WIDTH)[done:done + kept] = view(rows)[:kept]
        done += kept
    l12._match("number of written rows", done, math.prod(fixed["shape"][:3]))
    for array in arrays.values():
        array.flush()
    described = {arm: {**fixed["views"][arm], "codes_sha256": _digest(arrays[arm])}
                 for arm in views}
    manifest = {
        **fixed, "views": described, "raw_sha256": _digest(arrays[RAW]), "gates": gates,
        "code_commit": code_commit,
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    check_arrays(output, manifest)
    staged = output / f"{b01.READY_FILE}.partial"
    staged.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    staged.rename(output / b01.READY_FILE)
    return manifest


def read_manifest(directory, role, cache_root):
    """Manifest of one finished reservoir, if it is the one declared for the role."""
    manifest = json.loads((Path(directory) / b01.READY_FILE).read_text())
    if not isinstance(manifest, dict):
        raise ValueError("reservoir manifest must be a JSON object")
    check_gates(role, manifest.get("gates"))
    expected = contract(cache_root, role)
    l12._match("reservoir fields", sorted(manifest), sorted((*expected, *OWN)))
    views = expected.pop("views")
    for field, value in expected.items():
        l12._match(f"reservoir {field}", manifest[field], value)
    b01._commit(manifest["code_commit"])
    l12._match("reservoir view order", list(manifest["views"]), list(views))
    l12._match("reservoir views", b03.lineage(manifest)["views"], views)
    return manifest


def load_reservoir(directory, role, *, cache_root):
    """b02.Cache of one checked reservoir: its manifest and {view: read-only raw codes}."""
    manifest = read_manifest(directory, role, cache_root)
    return b02.Cache(manifest, check_arrays(directory, manifest))


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="C04 independent reservoir cache")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("encode", "verify"):
        options = stages.add_parser(stage)
        options.add_argument("--role", choices=OPEN, required=True)
        options.add_argument("--cache-root", type=Path, required=True,
                             help="B03 cache root of the B01 cohort directories, read only")
        options.add_argument("--reservoir", type=Path, required=True,
                             help="local directory of this role, new for stage encode")
        if stage == "encode":
            options.add_argument("--source-csv", type=Path, required=True, help="L05 table")
            options.add_argument("--checkpoint-dir", type=Path, required=True,
                                 help="private L13 directory")
            options.add_argument("--device", required=True, help="cuda:0")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
    args = parser.parse_args(argv)
    if args.stage == "encode":
        e0._check_new(args.reservoir)
        views = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
        manifest = write_reservoir(views, args.role, args.reservoir, cache_root=args.cache_root,
                                   code_commit=args.code_commit)
    else:
        manifest = load_reservoir(args.reservoir, args.role, cache_root=args.cache_root).manifest
    print(f"{b01.READY} role={args.role} base_range={manifest['base_range']} "
          f"shape={manifest['shape']} raw_sha256={manifest['raw_sha256']}")
    for arm, view in manifest["views"].items():
        print(f"{arm} codes_sha256={view['codes_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
