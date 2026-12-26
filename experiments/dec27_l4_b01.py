"""B01 BRIDGE_V1 cache: frozen float64 codes of one cohort for the four L24 views.

CLI: python -m experiments.dec27_l4_b01 --source-csv CSV --checkpoint-dir DIR --device cuda:0
     --role ROLE --stratum STRATUM --target TARGET --code-commit SHA --output DIR
Exit status is 0 for a READY cohort. An error raises and leaves no READY.json. Nothing is trained,
scored, calibrated or overwritten. One call draws one cohort, so run HOLD and ALT only after the
external CAL seal. This module does not check that seal.

Source: linear world 101, initialization 0, through load_views, which verifies the L05 table, the
manifest, every state and the device. Logical roles DETECTOR_FIT and DEV draw DIAG keys, the
others their own role. A DEV MEAN cohort is a positive control on a reserved ALT subrange.

Rows: each base is one path of 375 ticks. The stratum is applied first, then sign -1 reflects
the observed path. That flips the mean change and keeps the covariance, as the source is linear,
centered and Gaussian. Both signs are one independent base. ALT cohorts share their base IDs, and
so every row before the change, across targets and strata: prefix_sha256 covers those raw rows
and prefix_codes_sha256 their codes in each view.

Encoding: all views read the same batches of 1024 rows, ordered by base, sign and tick. The last
batch is padded with zero rows, whose codes are dropped. input_sha256 covers the rows kept.

Directory, mode 0700 and ignored by Git: ARM.npy per view, float64 (base, sign, tick, dim), then
READY.json, written last, so a directory without it is incomplete. Raw rows are never stored.
Role, target and generator keys stay in READY.json, and load_arrays returns the arrays alone.
"""
import argparse
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, LINEAR_SHARED, MEAN, NORM, OBS_DIM, ONSET, PRIVATE_SCALE_X2,
    TARGET_KINDS, TICKS, make_target, make_world, sample_pair, sample_rows)
from experiments.masked_night_reconstruction import JEPA, array_sha256

SCHEMA, READY, READY_FILE = "BRIDGE_V1", "READY", "READY.json"
DEV, DETECTOR_FIT, DEV_POSITIVE = "DEV", "DETECTOR_FIT", "DEV_POSITIVE"
UNIT, KL, NO_TARGET = PROTOCOL.pilot, risk.KL, risk.NO_TARGET
SIGNS, STRATA = (1, -1), (CLEAN, PRIVATE_SCALE_X2)
ENCODE_ROWS, WIDTH = r0.ROW_BATCH, l24.WIDTH
SOURCE = (
    "profile", "cell", "seed", "world_id", "init_id", "device", "recipe_sha256", "n_pretrain",
    "pretrain_sha256", "n_pre_dev", "pre_dev_sha256", "source_csv_sha256", "manifest_sha256")


class Key(NamedTuple):
    """Reserved generator keys of one cohort: role, first replicate and number of bases."""
    role: str
    first: int
    n_base: int


KEYS = {
    DEV: Key(DIAG, 3270000, 4), DEV_POSITIVE: Key(ALT, 3275000, 4),
    DETECTOR_FIT: Key(DIAG, 3280000, 32), NORM: Key(NORM, 3290000, 32),
    CAL: Key(CAL, 3300000, 512), HOLD: Key(HOLD, 3310000, 1024), ALT: Key(ALT, 3320000, 128)}
NULL, BOTH_NULLS = ((CLEAN, NO_TARGET),), tuple(product(STRATA, (NO_TARGET,)))
ALLOWED = {
    DEV: (*NULL, (CLEAN, MEAN)), DETECTOR_FIT: NULL, NORM: NULL, CAL: BOTH_NULLS,
    HOLD: BOTH_NULLS, ALT: tuple(product(STRATA, TARGET_KINDS))}


@dataclass(frozen=True)
class Cohort:
    """One declared cohort; any other role, stratum and target combination raises."""
    role: str
    stratum: str
    target: str

    def __post_init__(self):
        if (self.stratum, self.target) not in ALLOWED.get(self.role, ()):
            raise ValueError(f"undeclared cohort {self}")

    @property
    def key(self):
        """Generator keys; the DEV positive control has its own ALT subrange."""
        positive = self.role == DEV and self.target != NO_TARGET
        return KEYS[DEV_POSITIVE if positive else self.role]


def _commit(value):
    """The value, if it is a full lowercase Git commit SHA-1."""
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{40}", value):
        raise ValueError(f"code commit must be 40 lowercase hex digits, got {value!r}")
    return value


def _stream_digest(shape):
    """Running SHA-256 that equals array_sha256 of the float64 array once all rows are in."""
    return hashlib.sha256(f"{np.dtype(np.float64).str}{shape}".encode())


def _lineage(views, world):
    """(shared source fields, {arm: identity}) of the four views of this linear world."""
    l12._match("views", list(views), [arm for _, arm, _ in risk.VIEWS])
    found, identities = {}, {}
    for key, view in zip(risk.VIEWS, views.values()):
        readout, arm, _ = key
        if type(view) is not l24.FrozenView:
            raise ValueError(f"{arm} must be a FrozenView, which checks its rows and codes")
        l24._check_fit(key, view.fields)
        found[arm] = {name: view.fields.get(name) for name in SOURCE}
        l12._match(f"{arm} source", found[arm], found[JEPA])
        names = ("readout", "width", "checkpoint_epoch", *l24.DIGESTS[readout])
        identities[arm] = {name: view.fields.get(name) for name in names}
    source = found[JEPA]
    missing = [name for name, value in source.items() if value in (None, "")]
    l12._match("missing source lineage", missing, [])
    expected = world.seed, world.world_id, world.kind
    l12._match("source world", (source["seed"], source["world_id"], source["cell"]), expected)
    l12._match("source cell", world.kind, LINEAR_SHARED)
    return source, identities


def draw_base(world, cohort, target, base):
    """Observed rows (2, 375, 64) of one base: the path after its stratum, then its reflection."""
    if target is None:
        path = sample_rows(world, cohort.key.role, TICKS, replicate=base)
    else:
        path = sample_pair(world, target, replicate=base)[1]
    path = r0.apply_stratum(path[None], cohort.stratum, world.nonlinear)[0]
    return np.stack([sign * path for sign in SIGNS])


def encode_batches(blocks):
    """Yield (read-only rows (1024, 64), number kept) from row blocks, padding the last batch."""
    rows, kept = np.zeros((ENCODE_ROWS, OBS_DIM)), 0
    for block in blocks:
        while len(block):
            part = block[:ENCODE_ROWS - kept]
            rows[kept:kept + len(part)] = part
            kept, block = kept + len(part), block[len(part):]
            if kept == ENCODE_ROWS:
                rows.setflags(write=False)
                yield rows, kept
                rows, kept = np.zeros((ENCODE_ROWS, OBS_DIM)), 0
    if kept:
        rows.setflags(write=False)
        yield rows, kept


def write_cohort(views, cohort, output, *, world, code_commit):
    """Write every code array of one cohort, then READY.json; returns the manifest.

    views is {arm: FrozenView} in L24 order. The caller owns their verification: run uses
    load_views, and tests pass toy callables.
    """
    code_commit, (source, identities) = _commit(code_commit), _lineage(views, world)
    key, target = cohort.key, None
    if cohort.target != NO_TARGET:
        target = make_target(world, cohort.target, KL)
    paths = key.n_base, len(SIGNS)
    shape, bases = (*paths, TICKS, WIDTH), range(key.first, key.first + key.n_base)
    inputs = _stream_digest((*paths, TICKS, OBS_DIM))
    prefix = _stream_digest((*paths, ONSET, OBS_DIM))
    output.mkdir(mode=0o700)
    (output / ".gitignore").write_text("*\n")
    arrays = {arm: np.lib.format.open_memmap(
        output / f"{arm}.npy", mode="w+", dtype=np.float64, shape=shape) for arm in views}

    def blocks():
        """Rows of every base in order, with their prefix digested."""
        for base in bases:
            block = draw_base(world, cohort, target, base)
            prefix.update(block[:, :ONSET].tobytes())
            yield block.reshape(-1, OBS_DIM)

    done = 0
    for rows, kept in encode_batches(blocks()):
        inputs.update(rows[:kept].tobytes())
        for arm, view in views.items():
            arrays[arm].reshape(-1, WIDTH)[done:done + kept] = view(rows)[:kept]
        done += kept
    l12._match("number of written rows", done, key.n_base * len(SIGNS) * TICKS)
    described = {}
    for arm, array in arrays.items():
        array.flush()
        described[arm] = {
            "array": f"{arm}.npy", **identities[arm],
            "codes_sha256": array_sha256(np.ascontiguousarray(array)),
            "prefix_codes_sha256": array_sha256(np.ascontiguousarray(array[:, :, :ONSET]))}
    manifest = {
        "schema": SCHEMA, "status": READY, "interface": dict(l24.INTERFACE),
        "code_commit": code_commit, "source": source, "role": cohort.role,
        "stratum": cohort.stratum, "target": cohort.target,
        "kl_alt_null": None if target is None else KL,
        "target_sha256": None if target is None else risk._json_sha256(asdict(target)),
        "generator": {"seed": world.seed, "world_id": world.world_id, **key._asdict()},
        "base_range": [bases.start, bases.stop], "signs": list(SIGNS),
        "negative": "REFLECTED_OBSERVED_PATH_AFTER_STRATUM",
        "private_scale": 1.0 if cohort.stratum == CLEAN else r0.PRIVATE_SCALE,
        "clock": dict(l12.HORIZON), "axes": ["base", "sign", "tick", "dim"],
        "dtype": np.dtype(np.float64).str, "shape": list(shape), "encode_rows": ENCODE_ROWS,
        "padding": "ZERO_ROWS_DROPPED", "input_sha256": inputs.hexdigest(),
        "prefix_sha256": prefix.hexdigest(), "views": described,
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    staged = output / f"{READY_FILE}.partial"
    staged.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    staged.rename(output / READY_FILE)
    return manifest


def load_arrays(directory):
    """{arm: read-only (base, sign, tick, dim) array} of a READY cohort, without metadata."""
    manifest = json.loads((Path(directory) / READY_FILE).read_text())
    l12._match("cohort state", (manifest["schema"], manifest["status"]), (SCHEMA, READY))
    arrays = {}
    for arm, view in manifest["views"].items():
        array = np.load(Path(directory) / view["array"], mmap_mode="r", allow_pickle=False)
        found = array.dtype.str, list(array.shape)
        l12._match(f"{arm} array", found, (manifest["dtype"], manifest["shape"]))
        arrays[arm] = array
    return arrays


def run(source_csv, directory, cohort, output, *, device, code_commit):
    """Verify the four production views on their device, then write one cohort of world 101."""
    views = l24.load_views(source_csv, directory, device=device)
    l12._match("init_id", views[JEPA].fields["init_id"], UNIT.init_id)
    world = make_world(e0.SEED, UNIT.world_id)
    return write_cohort(views, cohort, output, world=world, code_commit=code_commit)


def main(argv=None):
    """Write one cohort from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B01 local frozen-code cohort cache")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="private L13 directory with the manifest and the fitted states")
    parser.add_argument("--output", type=Path, required=True, help="new local cohort directory")
    parser.add_argument("--role", choices=tuple(ALLOWED), required=True)
    parser.add_argument("--stratum", choices=STRATA, required=True)
    parser.add_argument("--target", choices=(NO_TARGET, *TARGET_KINDS), required=True)
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--code-commit", type=_commit, required=True,
                        help="full SHA-1 of the checkout that runs this module")
    args = parser.parse_args(argv)
    cohort = Cohort(args.role, args.stratum, args.target)
    e0._check_new(args.output)
    manifest = run(args.source_csv, args.checkpoint_dir, cohort, args.output,
                   device=args.device, code_commit=args.code_commit)
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{READY} role={cohort.role} stratum={cohort.stratum} target={cohort.target} "
          f"shape={manifest['shape']} input_sha256={manifest['input_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
