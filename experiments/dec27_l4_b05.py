"""B05 covariance lift of fixed B02 codes: three causal score arms and a bounded DEV smoke.

CLI: python -m experiments.dec27_l4_b05 --cache-root DIR --output CSV
Exit status is 0 for a published table, even if a check failed, so read the status column. An
error raises and publishes nothing. Nothing is calibrated, selected, trained or overwritten.

Inputs: the READY B01 directories norm, dev-null and dev-mean under --cache-root, with the
manifest, lineage and digest checks of B03. All three manifests are checked before an array is
opened. No CAL, HOLD or ALT directory is read, and no array is written.

Lifts of the B02 DIAGONAL codes z, which are centered and scaled on NORM:
    DIAG_LIFT  z_i^2, width d
    FULL_LIFT  z_i z_j for i <= j in row order, times sqrt(2) if i < j, width d (d + 1) / 2
The dot product of two FULL_LIFT rows is the Frobenius product of x x' and y y'. Each lift then
has its NORM mean subtracted and its active columns divided by their NORM scale, by the rule of
the codes. That scale cancels the sqrt(2), so the scored columns weigh each product by its own
NORM spread and their norm is no longer the Frobenius norm.

Arms, each (paths, ticks) with its own later calibration:
    SECOND_MOMENT_BANK    the historical two-window bank on z, at 16, 32 and 64 ticks
    DIAG_LIFT, FULL_LIFT  the B03-K RAW_LR_JS Page score on the standardized lift, at 16, 32,
                          64 and 128 ticks
The first score is at tick 65. A path is NaN from its first failed tick on and never restarts.

Reading: no window is centered by its own mean, so a mean change also moves these products, and
no arm identifies a covariance change. The scores are working scores without a likelihood ratio,
equal-risk or optional stopping claim. The smoke checks interface and cost, not power.

Table: one row per DEV cohort, view and arm. Ranks are those of the NORM correlation of the
active columns. The lift columns are empty for the historical bank, which reads z itself.
causal_prefix compares the scores up to tick 125 with those of two other futures, changed rows
and missing rows, and must hold bit for bit. The missing rows are NaN at the full length, as the
Gram product of the bank may round differently at another length. failure_persists requires NaN
at every tick of that missing future. score_seconds is the wall time of one pass over n_path
paths with its transforms, so a rerun does not reproduce the file digest.
"""
import argparse
import math
import time
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0
from experiments.masked_night_data import ONSET, TICKS
from experiments.masked_night_monitor import SECOND_MOMENT_BANK

DESIGN, DEV_COHORTS = "COVARIANCE_LIFT", ("dev-null", "dev-mean")
LIFTS = DIAG_LIFT, FULL_LIFT = "DIAG_LIFT", "FULL_LIFT"
# Score rule and windows of each arm.
ARMS = {
    SECOND_MOMENT_BANK: (SECOND_MOMENT_BANK, monitor.WIDTHS),
    **dict.fromkeys(LIFTS, (kernels.IDENTITY, kernels.WINDOWS))}
LIFT_COUNTS = ("lift_dim", "lift_rank", "lift_active")
COLUMNS = (
    "schema", "scope", "design", "stage", "risk_equivalence", "anytime_validity", "ia_commit",
    "score_source_sha256", *b02.SOURCE, *l12.HORIZON, "path_ticks", "cohort", "view", *b02.VIEW,
    "arm", "score_rule", "windows", "kl_alt_null", *(f"norm_{name}" for name in b02.COHORT),
    *(f"dev_{name}" for name in b02.COHORT), "n_norm_rows", "input_dim", "input_rank",
    "input_active", "input_transform_sha256", *LIFT_COUNTS, "lift_transform_sha256", "n_path",
    "n_finite_path", "score_seconds", "finite", "silent_before_first_score", "causal_prefix",
    "failure_persists", "status")


class Lifted(NamedTuple):
    """Fixed NORM maps of one view: the B02 Fit of its codes and {lift: Fit of its products}."""
    codes: b02.Fit
    lifts: dict


def products(lift, z):
    """C-ordered products (..., width) of standardized codes (..., d), not yet centered."""
    z = np.asarray(z, dtype=np.float64)
    left = right = np.arange(z.shape[-1])
    if lift != DIAG_LIFT:
        l12._match("lift", lift, FULL_LIFT)
        left, right = np.triu_indices(z.shape[-1])
    weight = np.where(left == right, 1.0, math.sqrt(2.0))
    with np.errstate(over="ignore", invalid="ignore"):
        return np.ascontiguousarray(z[..., left] * z[..., right] * weight)


def fit_lifts(rows, *, role):
    """Lifted maps of (n, dim) NORM rows; any other role or a map without columns raises."""
    codes = b02.fit_geometry(rows, role=role)
    z = b02.diagonal(codes, rows)
    lifts = {lift: b02.fit_geometry(products(lift, z), role=role) for lift in LIFTS}
    for fit in lifts.values():
        b02._usable(fit)
    return Lifted(codes, lifts)


def map_lift(fits, lift, codes):
    """(paths, tick, active) standardized products of (base, sign, tick, dim) codes."""
    z = b03.map_paths(fits.codes, codes)
    return b02.diagonal(fits.lifts[lift], products(lift, z))


def score(arm, fits, codes):
    """(paths, ticks) scores of (base, sign, tick, dim) codes, NaN from the first failure on."""
    if arm == SECOND_MOMENT_BANK:
        z = b03.map_paths(fits.codes, codes)
        return monitor.score_paths(b02.unit_reference(fits.codes), z)[0][arm]
    return b03.score(kernels.IDENTITY, fits.lifts[arm], map_lift(fits, arm, codes))


def check(arm, fits, codes):
    """Table fields of one arm on (base, sign, tick, dim) codes: cost, finite paths, causality."""
    started = time.perf_counter()
    scores = score(arm, fits, codes)
    seconds = time.perf_counter() - started
    changed, missing = np.array(codes), np.array(codes)
    changed[:, :, ONSET:] = 1.0 - 2.0 * changed[:, :, ONSET:]
    missing[:, :, ONSET:] = np.nan
    changed, missing = score(arm, fits, changed), score(arm, fits, missing)
    first = kernels.FIRST_TICK - 1
    valid = np.isfinite(scores[:, first:]).all(axis=1)
    checks = {
        "finite": bool(valid.all()),
        "silent_before_first_score": not (scores[:, :first] > 0.0).any(),
        "causal_prefix": all(np.array_equal(
            other[:, :ONSET], scores[:, :ONSET], equal_nan=True) for other in (changed, missing)),
        "failure_persists": bool(np.isnan(missing[:, ONSET:]).all())}
    return {"n_path": len(scores), "n_finite_path": int(valid.sum()), "score_seconds": seconds,
            **checks, "status": l24.PASS if all(checks.values()) else b02.CHECK_FAILED}


def arm_fields(arm, fits):
    """Rule, dimensions and transform digests of one arm; the bank has no lift fields."""
    (rule, windows), found = ARMS[arm], {}
    maps = {"input": fits.codes, **({"lift": fits.lifts[arm]} if arm in fits.lifts else {})}
    for name, fit in maps.items():
        active = fit.reference.active
        found.update({f"{name}_dim": active.size, f"{name}_rank": fit.spectrum["raw_rank"],
                      f"{name}_active": int(active.sum()),
                      f"{name}_transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL)})
    return {"arm": arm, "score_rule": rule, "windows": " ".join(map(str, windows)), **found}


def smoke(root):
    """Check table of every DEV cohort, view and arm, from one NORM fit per view."""
    manifest = b03.read_manifest(root, "norm")
    source, lineage = manifest["source"], b03.lineage(manifest)
    cohorts = {name: b03.read_cohort(root, name, lineage) for name in DEV_COHORTS}
    norm = b03.open_arrays(root, "norm", manifest)
    fits = {view: fit_lifts(np.asarray(codes).reshape(-1, codes.shape[-1]), role=manifest["role"])
            for view, codes in norm.arrays.items()}
    own = Path(__file__)
    files = {**b03.design()["sources"], own.name: e0._sha256(own.read_bytes())}
    shared = {
        "schema": b01.SCHEMA, "scope": l24.INTERFACE["scope"], "design": DESIGN, "stage": "SMOKE",
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "ia_commit": kernels.IA_COMMIT, "score_source_sha256": risk._json_sha256(files),
        **{name: source[name] for name in b02.SOURCE}, **l12.HORIZON, "path_ticks": TICKS}
    rows = []
    for name, found in cohorts.items():
        dev = b03.open_arrays(root, name, found)
        for view, codes in dev.arrays.items():
            identity = lineage["views"][view]
            place = {
                "cohort": name, "view": view, **{key: identity.get(key) for key in b02.VIEW},
                "kl_alt_null": found["kl_alt_null"], "n_norm_rows": fits[view].codes.n_rows,
                **b02._cohort_fields("norm", norm, view), **b02._cohort_fields("dev", dev, view)}
            rows.extend({**shared, **place, **arm_fields(arm, fits[view]),
                         **check(arm, fits[view], codes)} for arm in ARMS)
    table = pd.DataFrame(rows, columns=list(COLUMNS))
    return table.astype(dict.fromkeys(LIFT_COUNTS, "Int64"))


def main(argv=None):
    """Publish the smoke table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B05 covariance lift DEV smoke")
    parser.add_argument("--cache-root", type=Path, required=True,
                        help="local directory of the B01 cohort directories")
    parser.add_argument("--output", type=Path, required=True, help="new smoke CSV path")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table = smoke(args.cache_root)
    digest = e0.publish(table, args.output)
    for row in table.itertuples():
        print(f"{row.cohort} {row.view} {row.arm} status={row.status} "
              f"seconds={row.score_seconds:.3f}")
    print(f"numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
