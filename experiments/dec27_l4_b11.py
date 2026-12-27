"""B11 type-blind joint bank: one maximum of two accepted members at scales frozen on DEV_NULL.

CLI: python -m experiments.dec27_l4_b11 STAGE --cache-root DIR [...]
    freeze  --output JSON: NORM maps, DEV_NULL scales and DEV checks, written once
    verify  --scales JSON: repeat the freeze and compare every field, writing nothing
Exit status is 0 for a complete stage. Any mismatch raises and publishes nothing. Nothing is
trained, calibrated or overwritten, and no stage uses a GPU.

Inputs: the READY B01 directories norm and dev-null under --cache-root, through the B03 readers.
Both manifests are checked before an array is opened. No other directory is looked for, so no
stage reads DEV MEAN, CAL, HOLD or ALT.

Members, fixed before CAL, on the same B02 DIAGONAL codes and first scored at tick 65:
    DIAGONAL_LR_JS      the B03 Page score at 16, 32, 64 and 128 ticks, for location
    SECOND_MOMENT_BANK  the historical two-window bank of B05 at 16, 32 and 64 ticks
Each is returned as accepted, without a scale. As a single arm it is a privileged reference for
the change type it matches, since choosing it needs that type.

JOINT_MAX at one tick is the larger of the two member scores, each over its scale. It takes
member scores and locked scales only, so it cannot receive a target label or pick a member.
It is -inf before tick 65. A path is NaN from the first tick at which either member has failed,
even if the other goes on, and never restarts.

Scales: one per view and member, the mean over the DEV_NULL bases of the largest score over both
signs and ticks 65 to 375. An invalid path or a scale that is not finite and positive raises.

Later calibration, recorded in the design but not run here: the maximum of JOINT_MAX over ticks
and both signs is one value per CAL base, which already covers both members. One composite cutoff
of rank 25 per view follows from it, and no member cutoff enters the joint arm.

Artifact: JSON with the design and source digests, the identities of both cohorts, the NORM
transforms, one scale row per view and member and one check row per view and arm. Lists in a row
follow the base order, then the signs 1 and -1. verify and load_scales need bit-equal scales, so
another NumPy or BLAS build may be refused.

Reading: the scales rest on four bases. They only balance the members and control no risk, which
is left to CAL. The checks cover interface and causality, not power.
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

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0
from experiments.masked_night_data import COVARIANCE, MEAN, ONSET
from experiments.masked_night_monitor import NONFINITE, OK, SECOND_MOMENT_BANK

SCHEMA, DESIGN, STAGE = "B11_SCALES_V1", "TYPE_BLIND_JOINT_BANK", "DEV_SCALE_FREEZE"
NORM_COHORT, SCALE_COHORT = "norm", "dev-null"
LOCATION, SPREAD, JOINT = kernels.DIAGONAL, SECOND_MOMENT_BANK, "JOINT_MAX"
# Windows of each member, in the fixed member order.
MEMBERS = {LOCATION: kernels.WINDOWS, SPREAD: monitor.WIDTHS}
ARMS, VIEWS = (*MEMBERS, JOINT), b03.VIEWS
PLACES = tuple(product(VIEWS, MEMBERS))
START, CAL_RANK = kernels.FIRST_TICK - 1, 25
BODY = ("design", "lineage", "norm", "dev", "transforms", "scales", "checks")
SCALE_ROW = ("view", "member", "windows", "n_base", "n_path", "path_status", "base_maxima",
             "scale")
CHECK_ROW = ("view", "arm", "n_base", "n_path", "n_finite_path", "finite",
             "silent_before_first_score", "causal_prefix", "failure_persists", "status")


class Scored(NamedTuple):
    """Scores (base, sign, tick) of one arm, NaN from a failure on, and (base, sign) status."""
    path: np.ndarray
    status: np.ndarray


class Locked(NamedTuple):
    """Verified artifact: digest, content, {view: NORM Fit} and {view: {member: scale}}."""
    sha256: str
    body: dict
    fits: dict
    scales: dict


def checked_scale(name, value):
    """The value as a float, if it is a finite positive number."""
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not number or not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} scale must be finite and positive, got {value!r}")
    return float(value)


def mean_scale(name, maxima):
    """Scale of one view and member from its DEV_NULL maxima, one per base."""
    with np.errstate(over="ignore", invalid="ignore"):
        return checked_scale(name, float(np.mean(maxima)))


def member_scores(fit, codes):
    """{member: Scored} of raw (base, sign, tick, dim) codes of one view, exactly as accepted."""
    shape = np.shape(codes)
    l12._match("base and sign axes", (len(shape), shape[1:2]), (4, (len(b01.SIGNS),)))
    paths = b03.map_paths(fit, codes)
    page = b03.score(LOCATION, fit, paths)
    banks, status = monitor.score_paths(b02.unit_reference(fit), paths)
    found = {LOCATION: (page, np.where(np.isnan(page).any(axis=1), NONFINITE, OK)),
             SPREAD: (banks[SPREAD], status)}
    return {member: Scored(path.reshape(shape[:3]), label.reshape(shape[:2]))
            for member, (path, label) in found.items()}


def joint(members, scales):
    """Scored JOINT_MAX of {member: Scored} at one locked {member: scale} for every path."""
    l12._match("joint members", set(members), set(MEMBERS))
    l12._match("joint scales", set(scales), set(MEMBERS))
    with np.errstate(over="ignore", invalid="ignore"):
        scaled = np.stack([members[name].path / checked_scale(name, scales[name])
                           for name in MEMBERS])
        path = scaled.max(axis=0)
    failed = ~np.isfinite(scaled)
    # The bank is -inf before its first score, which is silence and not a failure.
    failed[..., :START] = np.isnan(scaled[..., :START])
    failed = np.logical_or.accumulate(failed.any(axis=0), axis=-1)
    path[..., :START] = -np.inf
    path[failed] = np.nan
    first, second = (members[name].status for name in MEMBERS)
    status = np.where(first != OK, first, second)
    return Scored(path, np.where(failed[..., -1] & (status == OK), NONFINITE, status))


def score(fit, codes, scales):
    """{arm: Scored} of both unscaled members and their joint maximum."""
    members = member_scores(fit, codes)
    return {**members, JOINT: joint(members, scales)}


def scale_row(view, member, scored):
    """Artifact row of one member on DEV_NULL; a failed path raises, as it has no maximum."""
    name, n_failed = f"{view} {member}", int((scored.status != OK).sum())
    l12._match(f"{name} number of failed {SCALE_COHORT} paths", n_failed, 0)
    maxima = scored.path[..., START:].max(axis=(1, 2)).tolist()
    return {"view": view, "member": member, "windows": MEMBERS[member], "n_base": len(maxima),
            "n_path": scored.status.size, "path_status": scored.status.tolist(),
            "base_maxima": maxima, "scale": mean_scale(name, maxima)}


def check_rows(view, fit, codes, scales):
    """Artifact rows of every arm on DEV_NULL; a failed finite, clock or causal check raises."""
    changed, missing = np.array(codes), np.array(codes)
    changed[:, :, ONSET:] = 1.0 - 2.0 * changed[:, :, ONSET:]
    missing[:, :, ONSET:] = np.nan
    found, changed, missing = (score(fit, block, scales) for block in (codes, changed, missing))
    rows = []
    for arm in ARMS:
        path, later = found[arm].path, missing[arm].path
        valid = np.isfinite(path[..., START:]).all(axis=-1) & (found[arm].status == OK)
        checks = {
            "finite": bool(valid.all()),
            "silent_before_first_score": not (path[..., :START] > 0.0).any(),
            "causal_prefix": all(np.array_equal(
                other[..., :ONSET], path[..., :ONSET], equal_nan=True)
                for other in (changed[arm].path, later)),
            "failure_persists": bool(np.isnan(later[..., ONSET:]).all())}
        l12._match(f"{view} {arm} checks", checks, dict.fromkeys(checks, True))
        rows.append({"view": view, "arm": arm, "n_base": len(path), "n_path": valid.size,
                     "n_finite_path": int(valid.sum()), **checks, "status": l24.PASS})
    return rows


def design():
    """Every fixed choice behind the joint score, with the digests of its source files."""
    accepted, files = b03.design(), (Path(__file__), Path(b01.__file__))
    kept = ("cache_schema", "ia_commit", "radial_cap", "views", "geometry", "clock", "strata",
            "signs")
    sources = {file.name: e0._sha256(file.read_bytes()) for file in files}
    cohorts = {name: b03.COHORTS[name] for name in (NORM_COHORT, SCALE_COHORT)}
    return b03._plain({
        **{name: accepted[name] for name in kept}, "schema": SCHEMA, "design": DESIGN,
        "stage": STAGE, "members": MEMBERS, "first_tick": kernels.FIRST_TICK,
        "joint_rule": "MAX_OVER_MEMBERS_OF_SCORE_OVER_SCALE",
        "joint_inputs": "MEMBER_SCORES_AND_LOCKED_SCALES",
        "matched_type": {MEAN: LOCATION, COVARIANCE: SPREAD},
        "matched_type_reading": "PRIVILEGED_REFERENCE_WITH_KNOWN_CHANGE_TYPE",
        "scale_rule": "MEAN_OF_DEV_NULL_BASE_MAXIMA_OVER_SIGNS_AND_SCORED_TICKS",
        "later_calibration": {
            "unit": "BASE_MAXIMUM_OVER_MEMBERS_TICKS_AND_SIGNS", "rank": CAL_RANK,
            "cutoff_rule": "LARGEST_STRATUM_CUTOFF", "cutoffs_per_view": 1,
            "member_cutoffs_in_joint_arm": 0},
        "fields": {"scales": SCALE_ROW, "checks": CHECK_ROW},
        "cohorts": {name: [*asdict(cohort).values(), *cohort.key]
                    for name, cohort in cohorts.items()},
        "sources": {**accepted["sources"], **sources},
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED})


def identities(root):
    """(DEV_NULL manifest, artifact fields) from the two manifests; no array is opened."""
    norm = b03.read_manifest(root, NORM_COHORT)
    lineage = b03.lineage(norm)
    dev = b03.read_cohort(root, SCALE_COHORT, lineage)
    return dev, b03._plain({"lineage": lineage, "norm": b03.cohort_identity(norm),
                            "dev": b03.cohort_identity(dev)})


def measure(root, manifest):
    """({view: Fit}, artifact fields) from the NORM and DEV_NULL arrays."""
    fits, fields = b03.load_norm(root)
    dev, rows, checks = b03.open_arrays(root, SCALE_COHORT, manifest), [], []
    for view, fit in fits.items():
        codes = dev.arrays[view]
        own = [scale_row(view, member, scored)
               for member, scored in member_scores(fit, codes).items()]
        rows.extend(own)
        scales = {row["member"]: row["scale"] for row in own}
        checks.extend(check_rows(view, fit, codes, scales))
    return fits, b03._plain({**fields, "scales": rows, "checks": checks})


def freeze(root):
    """Content and digest of a new artifact."""
    manifest, cohorts = identities(root)
    _, measured = measure(root, manifest)
    body = {"design": design(), **cohorts, **measured}
    return {**body, "scales_sha256": risk._json_sha256(body)}


def locked_scales(rows):
    """{view: {member: scale}} of complete artifact rows whose scale is the mean of its maxima."""
    found = [(row.get("view"), row.get("member")) for row in rows]
    l12._match("artifact places", found, list(PLACES))
    scales = {view: {} for view in VIEWS}
    for (view, member), row in zip(PLACES, rows):
        name = f"{view} {member}"
        l12._match(f"{name} fields", sorted(row), sorted(SCALE_ROW))
        scales[view][member] = mean_scale(name, row["base_maxima"])
        l12._match(f"{name} scale", row["scale"], scales[view][member])
    return scales


def read_artifact(path):
    """(digest, content, scales) of an artifact of this code; no cache is read."""
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("artifact must be a JSON object")
    digest = body.pop("scales_sha256", None)
    l12._match("artifact sha256", risk._json_sha256(body), digest)
    l12._match("artifact fields", sorted(body), sorted(BODY))
    found, expected = body["design"], design()
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"artifact {name}", found.get(name), expected.get(name))
    return digest, body, locked_scales(body["scales"])


def load_scales(root, path):
    """Locked, if this code repeats the artifact; a later CAL stage must call it first.

    The artifact is checked alone, then both manifests, and only then NORM and DEV_NULL arrays.
    """
    digest, body, scales = read_artifact(path)
    manifest, found = identities(root)
    for name, value in found.items():
        l12._match(f"artifact {name}", body[name], value)
    fits, found = measure(root, manifest)
    for name, value in found.items():
        l12._match(f"artifact {name}", body[name], value)
    return Locked(digest, body, fits, scales)


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B11 type-blind joint bank DEV scale freeze")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage, option, text in (("freeze", "--output", "new artifact JSON path"),
                                ("verify", "--scales", "artifact of stage freeze")):
        options = stages.add_parser(stage)
        options.add_argument("--cache-root", type=Path, required=True,
                             help="local directory of the B01 cohort directories")
        options.add_argument(option, type=Path, required=True, help=text)
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.stage == "freeze":
        e0._check_new(args.output)
        body = freeze(args.cache_root)
        b03.write_seal(body, args.output)
        digest = body["scales_sha256"]
    else:
        digest, body, _, _ = load_scales(args.cache_root, args.scales)
    for row in body["scales"]:
        print(f"{row['view']} {row['member']} scale={row['scale']:.6g} n_base={row['n_base']}")
    print(f"{args.stage} checks={len(body['checks'])} scales_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
