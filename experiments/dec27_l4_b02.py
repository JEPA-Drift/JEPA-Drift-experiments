"""B02 fixed geometry of frozen B01 codes: historical DIAGONAL and shrunk FULL whitening.

CLI: python -m experiments.dec27_l4_b02 --norm-cache DIR --dev-cache DIR --output CSV
Exit status is 0 for a published table, even if a view is withheld, so read the status column.
An error raises and publishes nothing. Nothing is scored, calibrated, selected or overwritten.

Inputs: two READY B01 directories of world 101 and initialization 0, NORM and DEV, both CLEAN
and without a target. Roles, keys, shapes, lineage and code digests are checked before the fit.
Only NORM is fitted. The DEV positive control and every CAL, HOLD or ALT cache are refused.

DIAGONAL, primary: center, population scale and active columns of the R0 fit_reference.
FULL, labeled ablation: the same standardized columns z, then z W with the symmetric
W = S^(-1/2), S = 0.95 R + 0.05 I and R the population correlation of the NORM rows. The
shrinkage is fixed. Eigenvalues of S are floored at 1e-8. The floor only guards the arithmetic,
as S has none below 0.05. W S W = I, while the NORM covariance after the map is W R W.

Consumer: TRANSFORMS[geometry](fit, rows) maps codes (..., dim) to (..., active), and
score_paths(unit_reference(fit), mapped) scores them without a second standardization. Each
geometry needs its own calibration. No transform value is stored: fit_views on the loaded NORM
cache repeats the fit, and transform_sha256 identifies it.

Units: ticks and the two signs of a base are dependent. norm_n_base counts independent bases, and
n_rows only the rows behind the moments.

Table: one row per view and geometry. raw_* describe R, and raw_condition is empty if R is
numerically singular. shrunk_* describe S after the floor and are empty for DIAGONAL, as is
identity_error, the largest entry of |W S W - I|. prefix_discrepancy compares the mapped DEV
codes before ONSET with those found after all later rows are changed or removed, over their
largest absolute value. It must be 0, since every step is elementwise. It checks this transform,
not the encoder, and is no null calibration.
"""
import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping, NamedTuple, Optional

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import CLEAN, LINEAR_SHARED, NORM, ONSET, TICKS
from experiments.masked_night_monitor import Reference, fit_reference
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE

DIAGONAL, FULL = "DIAGONAL", "FULL"
LABELS = {DIAGONAL: "PRIMARY", FULL: "ABLATION"}
SHRINKAGE, EIGENVALUE_FLOOR, IDENTITY_ATOL = 0.05, 1e-8, 1e-10
DESIGN, CHECK_FAILED = "FIXED_NORM_GEOMETRY", "CHECK_FAILED"
RAW = ("raw_rank", "raw_min", "raw_max", "raw_condition")
SHRUNK = ("shrunk_min", "shrunk_max", "shrunk_condition", "floor_count", "identity_error")
SOURCE = ("cell", "seed", "world_id", "init_id", "recipe_sha256", "source_csv_sha256",
          "manifest_sha256")
VIEW = ("readout", "width", "checkpoint_epoch", "state_sha256")
COHORT = ("role", "stratum", "target", "first_replicate", "n_base", "code_commit",
          "input_sha256", "codes_sha256")
COLUMNS = (
    "schema", "design", *SOURCE, "view", *VIEW, "geometry", "geometry_label", "status",
    *(f"norm_{name}" for name in COHORT), *(f"dev_{name}" for name in COHORT), "n_rows",
    "norm_rows_sha256", "n_active", "active_columns", "shrinkage", "eigenvalue_floor", *RAW,
    *SHRUNK, "transform_sha256", "finite", "prefix_ticks", "prefix_discrepancy")


@dataclass(frozen=True, eq=False)
class Fit:
    """Fixed NORM geometry of one view; whitener is None and spectrum empty if it is withheld."""
    status: str
    role: str
    reference: Reference
    whitener: Optional[np.ndarray]
    spectrum: Mapping
    n_rows: int
    rows_sha256: str
    lineage: Mapping


class Cache(NamedTuple):
    """Checked manifest and read-only {arm: (base, sign, tick, dim)} codes of one cohort."""
    manifest: dict
    arrays: dict


def _whitener(z):
    """Symmetric inverse root of the shrunk correlation of standardized rows, and its spectrum."""
    correlation, identity = z.T @ z / len(z), np.eye(z.shape[1])
    correlation = (correlation + correlation.T) / 2.0
    raw, basis = np.linalg.eigh(correlation)
    shrunk = (1.0 - SHRINKAGE) * raw + SHRINKAGE
    kept = np.maximum(shrunk, EIGENVALUE_FLOOR)
    whitener = (basis / np.sqrt(kept)) @ basis.T
    whitener = (whitener + whitener.T) / 2.0
    regularized = (1.0 - SHRINKAGE) * correlation + SHRINKAGE * identity
    error = np.abs(whitener @ regularized @ whitener - identity).max()
    rank = int((raw > max(z.shape) * np.finfo(np.float64).eps * raw[-1]).sum())
    spectrum = {
        "raw_rank": rank, "raw_min": float(raw[0]), "raw_max": float(raw[-1]),
        "raw_condition": float(raw[-1] / raw[0]) if rank == len(raw) else None,
        "shrunk_min": float(kept[0]), "shrunk_max": float(kept[-1]),
        "shrunk_condition": float(kept[-1] / kept[0]),
        "floor_count": int((shrunk < EIGENVALUE_FLOOR).sum()), "identity_error": float(error)}
    return whitener, spectrum


def fit_geometry(rows, *, role, lineage=None):
    """Fit both geometries on (n, dim) NORM rows; fit_reference raises on any other role."""
    reference = fit_reference(rows, role)
    rows = np.asarray(rows, dtype=np.float64)
    status, whitener, spectrum = r0.NORM_CONSTANT, None, {}
    if reference.active.any():
        z = (rows[:, reference.active] - reference.center) / reference.scale
        status, (whitener, spectrum) = COMPLETE, _whitener(z)
        whitener.setflags(write=False)
    for array in (reference.center, reference.scale, reference.active):
        array.setflags(write=False)
    return Fit(status, role, reference, whitener, MappingProxyType(spectrum), len(rows),
               array_sha256(rows), MappingProxyType(dict(lineage or {})))


def _usable(fit):
    """Reference of a complete fit; a withheld one has no transform."""
    if fit.status != COMPLETE:
        raise ValueError(f"geometry is withheld, fit status {fit.status}")
    return fit.reference


def diagonal(fit, rows):
    """Historical standardized active columns of codes (..., dim).

    A row with a nonfinite code in any column, active or not, maps to NaN, as score_paths fails it.
    """
    reference, rows = _usable(fit), np.asarray(rows)
    columns = reference.active.size
    if rows.ndim == 0 or rows.dtype.kind not in "iuf" or rows.shape[-1] != columns:
        raise ValueError(f"rows must be numeric with {columns} columns, got shape {rows.shape}")
    with np.errstate(over="ignore", invalid="ignore"):
        z = rows[..., reference.active].astype(np.float64) - reference.center
        z /= reference.scale
    z[~np.isfinite(rows).all(axis=-1)] = np.nan
    return z


def full(fit, rows):
    """DIAGONAL codes times the whitener, summed by column so no row depends on the batch shape."""
    z = diagonal(fit, rows)
    mapped = np.zeros_like(z)
    with np.errstate(over="ignore", invalid="ignore"):
        for column, weights in enumerate(fit.whitener):
            mapped += z[..., column, None] * weights
    return mapped


TRANSFORMS = MappingProxyType({DIAGONAL: diagonal, FULL: full})


def unit_reference(fit):
    """Reference under which score_paths takes mapped codes as they are, for either geometry."""
    dim = len(_usable(fit).center)
    return Reference(np.zeros(dim), np.ones(dim), np.ones(dim, dtype=bool))


def transform_sha256(fit, geometry):
    """Digest of one transform; DIAGONAL has the monitor_reference_sha256 of L4-RISK."""
    digest = risk._reference_sha256(_usable(fit))
    if geometry == DIAGONAL:
        return digest
    l12._match("geometry", geometry, FULL)
    return e0._sha256(f"{FULL}{digest}{array_sha256(fit.whitener)}".encode())


def load_cache(directory, role):
    """Checked Cache of the CLEAN cohort of one role without a target, NORM or DEV."""
    if role not in (NORM, b01.DEV):
        raise ValueError(f"B02 reads {NORM} and {b01.DEV} caches only, got {role!r}")
    manifest = json.loads((Path(directory) / b01.READY_FILE).read_text())
    if not isinstance(manifest, dict):
        raise ValueError(f"{role} cache manifest must be a JSON object")
    key = b01.Cohort(role, CLEAN, b01.NO_TARGET).key
    world = {"seed": e0.SEED, "world_id": b01.UNIT.world_id}
    expected = {
        "role": role, "stratum": CLEAN, "target": b01.NO_TARGET, "schema": b01.SCHEMA,
        "status": b01.READY, "interface": dict(l24.INTERFACE),
        "generator": {**world, **key._asdict()},
        "base_range": [key.first, key.first + key.n_base], "signs": list(b01.SIGNS),
        "clock": dict(l12.HORIZON), "axes": ["base", "sign", "tick", "dim"],
        "dtype": np.dtype(np.float64).str, "encode_rows": b01.ENCODE_ROWS,
        "shape": [key.n_base, len(b01.SIGNS), TICKS, b01.WIDTH]}
    for name, value in expected.items():
        l12._match(f"{role} cache {name}", manifest.get(name), value)
    b01._commit(manifest.get("code_commit"))
    if not manifest.get("input_sha256"):
        raise ValueError(f"{role} cache has no input_sha256")
    source, views = manifest.get("source") or {}, manifest.get("views") or {}
    world = {**world, "init_id": b01.UNIT.init_id, "cell": LINEAR_SHARED}
    l12._match(f"{role} cache source world", {name: source.get(name) for name in world}, world)
    missing = [name for name in b01.SOURCE if source.get(name) in (None, "")]
    l12._match(f"{role} cache missing source lineage", missing, [])
    l12._match(f"{role} cache views", list(views), [arm for _, arm, _ in risk.VIEWS])
    for readout, arm, width in risk.VIEWS:
        found = tuple(views[arm].get(name) for name in ("array", "readout", "width"))
        l12._match(f"{role} cache {arm} view", found, (f"{arm}.npy", readout, width))
        missing = [name for name in l24.DIGESTS[readout] if not views[arm].get(name)]
        l12._match(f"{role} cache {arm} missing digests", missing, [])
    arrays = b01.load_arrays(directory)
    for arm, codes in arrays.items():
        digest = array_sha256(np.ascontiguousarray(codes))
        l12._match(f"{role} cache {arm} codes_sha256", digest, views[arm].get("codes_sha256"))
    return Cache(manifest, arrays)


def _identities(cache):
    """{arm: view fields that do not depend on the cohort}."""
    return {arm: {name: value for name, value in view.items() if not name.endswith("codes_sha256")}
            for arm, view in cache.manifest["views"].items()}


def fit_views(norm):
    """{arm: Fit} of a NORM Cache, each view from its own rows with its lineage attached."""
    manifest, fits = norm.manifest, {}
    shared = {name: manifest[name] for name in ("code_commit", "source", "input_sha256")}
    for arm, codes in norm.arrays.items():
        rows = np.asarray(codes).reshape(-1, codes.shape[-1])
        lineage = {"view": arm, **shared, **manifest["views"][arm]}
        fits[arm] = fit_geometry(rows, role=manifest["role"], lineage=lineage)
    return fits


def check_transform(fit, geometry, norm_codes, dev_codes):
    """Table fields of one usable transform: spectrum, digest, finite check and causal prefix."""
    transform = TRANSFORMS[geometry]
    codes, changed = transform(fit, dev_codes), np.array(dev_codes)
    changed[:, :, ONSET:] = 1.0 - 2.0 * changed[:, :, ONSET:]
    prefix = codes[:, :, :ONSET]
    again = transform(fit, changed)[:, :, :ONSET], transform(fit, dev_codes[:, :, :ONSET])
    gap = max(float(np.abs(other - prefix).max()) for other in again)
    discrepancy = gap / (float(np.abs(prefix).max()) or 1.0)
    finite = all(bool(np.isfinite(found).all()) for found in (codes, transform(fit, norm_codes)))
    fields = {name: fit.spectrum[name] for name in RAW}
    valid = finite and discrepancy == 0.0
    if geometry == FULL:
        fields.update({name: fit.spectrum[name] for name in SHRUNK})
        fields.update(shrinkage=SHRINKAGE, eigenvalue_floor=EIGENVALUE_FLOOR)
        valid = valid and fields["identity_error"] <= IDENTITY_ATOL
    return {**fields, "status": COMPLETE if valid else CHECK_FAILED, "finite": finite,
            "transform_sha256": transform_sha256(fit, geometry), "prefix_ticks": ONSET,
            "prefix_discrepancy": discrepancy}


def _cohort_fields(side, cache, arm):
    """Lineage columns of one cache and view."""
    manifest = cache.manifest
    found = {**manifest, "first_replicate": manifest["generator"]["first"],
             "n_base": manifest["generator"]["n_base"],
             "codes_sha256": manifest["views"][arm]["codes_sha256"]}
    return {f"{side}_{name}": found[name] for name in COHORT}


def run(norm_cache, dev_cache):
    """Check both caches, fit NORM once per view and return the table of both geometries."""
    norm, dev = load_cache(norm_cache, NORM), load_cache(dev_cache, b01.DEV)
    source, identities = norm.manifest["source"], _identities(norm)
    l12._match("DEV source", dev.manifest["source"], source)
    l12._match("DEV views", _identities(dev), identities)
    table = []
    for arm, fit in fit_views(norm).items():
        active = np.flatnonzero(fit.reference.active)
        shared = {
            "schema": b01.SCHEMA, "design": DESIGN, **{name: source[name] for name in SOURCE},
            "view": arm, **{name: identities[arm].get(name) for name in VIEW},
            **_cohort_fields("norm", norm, arm), **_cohort_fields("dev", dev, arm),
            "n_rows": fit.n_rows, "norm_rows_sha256": fit.rows_sha256, "status": fit.status,
            "n_active": len(active), "active_columns": " ".join(map(str, active))}
        for geometry, label in LABELS.items():
            row = {**shared, "geometry": geometry, "geometry_label": label}
            if fit.status == COMPLETE:
                row.update(check_transform(fit, geometry, norm.arrays[arm], dev.arrays[arm]))
            table.append(row)
    return pd.DataFrame(table, columns=list(COLUMNS))


def main(argv=None):
    """Publish the geometry table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B02 fixed NORM geometry of frozen codes")
    parser.add_argument("--norm-cache", type=Path, required=True, help="READY B01 NORM directory")
    parser.add_argument("--dev-cache", type=Path, required=True,
                        help="READY B01 DEV directory without a target")
    parser.add_argument("--output", type=Path, required=True, help="new aggregate CSV path")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table = run(args.norm_cache, args.dev_cache)
    digest = e0.publish(table, args.output)
    for row in table.itertuples():
        print(f"{row.view} {row.geometry} status={row.status} n_active={row.n_active}")
    print(f"numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
