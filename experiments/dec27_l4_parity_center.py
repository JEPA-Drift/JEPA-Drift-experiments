"""B-PARITY-3-C: odd JEPA8 and PCA8 around a center estimated on separate W113 NORM bases.

CLI: python -m experiments.dec27_l4_parity_center STAGE --lineage-root DIR --cache-root DIR
     --center-root DIR --primary-seal JSON --primary-seal-sha256 HEX [...]
    cache  --source-csv CSV --checkpoint-dir DIR --device cuda:0 --code-commit SHA:
           the dedicated NORM cohort, encoded on the GPU
    seal   --output JSON: both centers and their CAL cutoffs, on the CPU
    hold   --primary-hold CSV --primary-hold-sha256 HEX --seal JSON --seal-sha256 HEX
           --output CSV: the HOLD table, on the CPU
    alt    the options of hold with --hold CSV --hold-sha256 HEX: the ALT table, on the CPU
Each stage takes --smoke for the SMOKE_ONLY keys. Exit status is 0 for a complete stage. Any
mismatch raises and publishes nothing. Nothing is trained or overwritten.

Question: the primary odd arms have a center of exactly zero, known from the synthetic symmetry.
Here the center is the mean odd code of sign +1 over 32 separate CLEAN bases, as if that zero were
unknown. The reflected partner is encoded only to form the odd code, and the mean over both signs
would be zero by construction. Scales and columns stay those of the primary NORM fit. This is a
synthetic sensitivity and changes no primary result.

Order: the primary seal comes first, by its published digest. Stages cache and seal read no HOLD
or ALT file, although the primary ones may exist. The primary NORM codes are read only to repeat
the sealed scales, as no seal stores them. HOLD opens after the published sensitivity seal, and
ALT after the published sensitivity HOLD table, which is scored again and must agree. The primary
HOLD table must have its published digest, and the reference risks found here must be its risks.

Arms: each *_ESTIMATED_CENTER arm has its own CAL cutoffs per endpoint and regime. Its reference
is the primary odd arm of the same view with the original fit and cutoff, on the same bases.

Signs: the kernel gives x and -x one score only around zero. Around a center c, sign -1 scores as
sign +1 would around -c. sign_scores says whether the two scores differ, largest_sign_gap by how
much at any tick, and n_sign_discordant counts the bases whose two first hits differ. BASE_ANY
and ORIENTATION_PLUS are therefore no longer the same reading of an arm.

Tables: ARM rows for both arms and both references, then CONTRAST rows of arm minus reference at
the same endpoint, condition and policy. Zero and adverse rows stay. center_norm is the length of
the center in primary NORM scales and center_noise_floor the length expected from sampling error
alone. No center vector is stored, only its digest. Code arrays stay local.

Reading: one return world, conditional on the fits, one estimated center and CAL. Equal nominal
levels do not make two attained risks equal, so read a loss beside both hold risks.
"""
import argparse
import io
import json
import math
import time
from dataclasses import dataclass, replace
from functools import partial
from itertools import product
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
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_parity as parity
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec27_l4_parity_transfer_outcomes as po
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, OBS_DIM, ONSET, TICKS
from experiments.masked_night_reconstruction import array_sha256
from jepadrift.pipelines import save_fair_csv

SCHEMA, DESIGN = "B_PARITY_3_CENTER_V1", "ESTIMATED_CENTER_SENSITIVITY"
PRIMARY, SMOKE, NAME = pt.PRIMARY, pt.SMOKE, "norm-center"
KEYS = {PRIMARY: b01.Key(NORM, 4050000, 32), SMOKE: b01.Key(NORM, 4059000, 4)}
# Each sensitivity arm with its primary known-zero reference.
ARMS = {f"{name}_ESTIMATED_CENTER": name for name in ("ODD_JEPA8", "ODD_PCA8")}
NAMES = tuple(name for pair in ARMS.items() for name in pair)
CELLS = tuple((name, *place) for name, place in product(NAMES, pr.PLACES))
CENTER = "MEAN_OF_SEPARATE_NORM_ODD_CODES_AT_ORIENTATION_PLUS"
BROKEN = "DIFFERENT_BETWEEN_SIGNS"
LABELS = {
    "schema": SCHEMA, "design": DESIGN, "analysis": "SYNTHETIC_ESTIMATED_CENTER_SENSITIVITY",
    "sensitivity": "ASYMMETRIC_NULL_IN_A_SEPARATE_DELIVERY",
    "interval_scope": "ONE_RETURN_WORLD_CONDITIONAL_ON_TRANSFERRED_FITS_CENTER_AND_CAL"}
# Fields of the primary design that the sensitivity seal repeats; its digest pins them all.
SHARED = ("profile", "worlds", "detector", "metric", "windows", "geometry", "clock", "endpoints",
          "policies", "alpha", "rank", "n_cal_bases", "crossing", "reflection_rtol",
          "risk_equivalence", "anytime_validity")
FITTED = ("center_fit_role", "center_orientation", "center_first_replicate", "center_n_base",
          "center_input_sha256", "center_codes_sha256", "center_rows_sha256", "center_sha256",
          "center_norm", "center_noise_floor")
COLUMNS = (
    *po.FIXED, "primary_seal_sha256", "primary_hold_csv_sha256", "primary_outcome_source_sha256",
    *FITTED, *(name for name in po.MEASURED if name != "base_csv_sha256"), "n_sign_discordant")
FILES = {"cache": ("primary-seal",), "seal": ("primary-seal",),
         "hold": ("primary-seal", "primary-hold", "seal"),
         "alt": ("primary-seal", "primary-hold", "seal", "hold")}


@dataclass(frozen=True)
class Cohort(pt.Cohort):
    """The dedicated CLEAN NORM cohort at its own W113 keys."""

    @property
    def key(self):
        """Reserved W113 generator keys."""
        return KEYS[self.profile]


COHORTS = {profile: Cohort(NORM, CLEAN, b01.NO_TARGET, profile) for profile in KEYS}


class Study(NamedTuple):
    """Both verified seals, every fit and the digest of the primary HOLD table."""
    primary: b03.Sealed
    sealed: b03.Sealed
    fits: dict
    primary_hold_sha256: str


def design(profile):
    """Every fixed choice of the sensitivity, with the digest of the primary design."""
    shared, cohort, own = pt.design(profile), COHORTS[profile], Path(__file__)
    return b03._plain({
        **{name: shared[name] for name in SHARED}, "schema": SCHEMA, "design": DESIGN,
        "primary_design_sha256": risk._json_sha256(shared), "arms": ARMS, "center": CENTER,
        "scale": "PRIMARY_NORM_SCALE_AND_COLUMNS_UNCHANGED",
        "roles": {NAME: [cohort.role, cohort.stratum, cohort.target, *cohort.key],
                  **{name: shared["roles"][name] for name in (*pc.NAMES[NORM], *pc.NAMES[CAL])}},
        "sources": {**shared["sources"], own.name: e0._sha256(own.read_bytes())}})


def read_center(root, profile, lineage):
    """b02.Cache of the dedicated NORM cohort, with replayed rows and verified finite codes."""
    cohort = COHORTS[profile]
    expected = pt.contract(cohort, lineage)
    manifest = json.loads((Path(root) / NAME / b01.READY_FILE).read_text())
    if not isinstance(manifest, dict):
        raise ValueError(f"{NAME} manifest must be a JSON object")
    l12._match(f"{NAME} fields", sorted(manifest), sorted((*expected, *b06.OWN)))
    for field, value in expected.items():
        l12._match(f"{NAME} {field}", manifest[field], value)
    b01._commit(manifest["code_commit"])
    l12._match(f"{NAME} view order", list(manifest["views"]), list(b03.VIEWS))
    l12._match(f"{NAME} views", b03.lineage(manifest)["views"], lineage["views"])
    world, fields = pt._world(), {"input_sha256": TICKS, "prefix_sha256": ONSET}
    digests = {field: b01._stream_digest((*manifest["shape"][:2], ticks, OBS_DIM))
               for field, ticks in fields.items()}
    for base in range(*manifest["base_range"]):
        block = b01.draw_base(world, cohort, None, base)
        path = d0.sample_rows(world, NORM, TICKS, replicate=base)
        if not np.array_equal(block, np.stack([path, -path])):
            raise ValueError(f"{NAME} base {base} is not the reflected pair of one path")
        for field, ticks in fields.items():
            digests[field].update(block[:, :ticks].tobytes())
    for field, digest in digests.items():
        l12._match(f"{NAME} raw {field}", digest.hexdigest(), manifest[field])
    cache = b03.open_arrays(root, NAME, manifest)
    parity.check_finite([cache])
    return cache


def fit_center(name, codes, reference):
    """(Fit, center fields) of one arm: its reference Fit with the zero center replaced.

    codes are the paired codes of the dedicated NORM cohort. The center averages the odd codes of
    sign +1 within each base and then over bases, which are the independent units.
    """
    odd = np.ascontiguousarray(pc.arm_codes(ARMS[name], codes)[:, 0])
    means, scale = odd.mean(axis=1), reference.reference.scale
    center, error = means.mean(axis=0), means.std(axis=0, ddof=1) / len(means) ** 0.5
    if not (np.isfinite(center).all() and center.any()):
        raise ValueError(f"{name} needs a finite center that is not exactly zero")
    center.setflags(write=False)
    fit = replace(reference, reference=replace(reference.reference, center=center))
    return fit, {
        "center_orientation": b01.SIGNS[0], "center_n_base": len(means),
        "center_rows_sha256": array_sha256(odd), "center_sha256": array_sha256(center),
        "center_norm": float(np.sqrt(np.sum((center / scale) ** 2))),
        "center_noise_floor": float(np.sqrt(np.sum((error / scale) ** 2)))}


def scan(name, fit, codes, read):
    """(values (base, sign, ...) that read(scores) keeps, sign-score fields) of one arm.

    One kernel pass. Unlike pr.scan it lets the scores of x and -x differ and reports the gap.
    """
    parts, gap, largest = [], 0.0, 0.0
    for start in range(0, len(codes), b03.CHUNK):
        paths = b03.map_paths(fit, pc.arm_codes(ARMS[name], codes[start:start + b03.CHUNK]))
        scores = b03.score(kernels.DIAGONAL, fit, paths)
        if scores.shape[1] != TICKS or not np.isfinite(scores).all():
            raise ValueError(f"{name} needs finite scores at all {TICKS} ticks")
        gap = max(gap, float(np.abs(scores[::2] - scores[1::2]).max()))
        largest = max(largest, float(scores.max()))
        values = read(scores)
        parts.append(values.reshape(-1, len(b01.SIGNS), *values.shape[1:]))
    label = pr.WITHIN_RTOL if gap <= pc.REFLECTION_RTOL * largest else BROKEN
    return np.concatenate(parts), {
        "sign_scores": pr.EXACT if gap == 0.0 else label, "largest_sign_gap": gap,
        "largest_score": largest}


def _maxima(scores):
    return scores.max(axis=1)


def _first_hits(cuts, scores):
    return np.stack([monitor.first_alarms(scores, cut) for cut in cuts], axis=1)


def measure(cache_root, center_root, profile, primary, fits):
    """(seal content, {arm: Fit}) from the dedicated NORM and the primary CAL cohorts alone.

    primary and fits are the verified primary seal and its NORM fits, which give the scales.
    """
    lineage = primary.body["lineage"]
    norm, arrays = read_center(center_root, profile, lineage)
    cal = pt.load_role(cache_root, CAL, profile, lineage)
    identities = b03._plain({name: pc.identity(cache.manifest) for name, cache in cal.items()})
    l12._match("primary CAL cohorts", identities, primary.body["cal"])
    bases = np.arange(*cal[CLEAN].manifest["base_range"])
    centered, transforms, reflection, composites = {}, {}, {}, {}
    for name, reference in ARMS.items():
        arm = pc.ARMS[reference]
        fit, fields = fit_center(name, arrays[arm.view], fits[reference])
        centered[name], view = fit, norm["views"][arm.view]
        transforms[name] = {
            "reference_arm": reference, **arm._asdict(), "view_state_sha256": view["state_sha256"],
            "center": CENTER, "center_fit_role": norm["role"],
            "center_first_replicate": norm["generator"]["first"],
            "center_input_sha256": norm["input_sha256"],
            "center_codes_sha256": view["codes_sha256"], **fields,
            "scale_sha256": array_sha256(fit.reference.scale),
            "n_active": int(fit.reference.active.sum()),
            "reference_transform_sha256": b02.transform_sha256(fits[reference], b02.DIAGONAL),
            "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL)}
        found = {stratum: scan(name, fit, cache.arrays[arm.view], _maxima)
                 for stratum, cache in cal.items()}
        reflection[name] = {stratum: signs for stratum, (_, signs) in found.items()}
        cuts = pc.calibrate({stratum: maxima for stratum, (maxima, _) in found.items()}, bases)
        composites.update({(name, endpoint): cut for endpoint, cut in cuts.items()})
    return b03._plain({
        "design": design(profile), "primary_seal_sha256": primary.sha256, "lineage": lineage,
        "center_cohort": pc.identity(norm), "cal": identities, "transforms": transforms,
        "reflection": reflection, "cuts": pc.cut_rows(composites)}), centered


def agree(label, found, expected):
    """Raise unless two JSON values are equal, with floats up to the rounding of another host."""
    if isinstance(found, dict) and isinstance(expected, dict):
        l12._match(f"{label} fields", sorted(found), sorted(expected))
        for name, value in expected.items():
            agree(f"{label} {name}", found[name], value)
    elif isinstance(found, list) and isinstance(expected, list) and len(found) == len(expected):
        for index, pair in enumerate(zip(found, expected)):
            agree(f"{label} {index}", *pair)
    elif not (isinstance(found, float) and isinstance(expected, float)
              and math.isclose(found, expected, rel_tol=pt.CUT_RTOL)):
        l12._match(label, found, expected)


def verify_seal(path, published, cache_root, center_root, profile, primary, fits):
    """(b03.Sealed, {arm: Fit}) if the file has the published digest and CAL gives it again."""
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("sensitivity seal must be a JSON object")
    digest = body.pop("seal_sha256", None)
    l12._match("sensitivity seal sha256", risk._json_sha256(body), digest)
    l12._match("published sensitivity seal sha256", digest, published)
    expected, centered = measure(cache_root, center_root, profile, primary, fits)
    agree("sensitivity seal", body, expected)
    composites = {
        (row["arm"], row["endpoint"]): pt.composite(row["cut"]["stratum_boundaries"], profile)
        for row in body["cuts"] if row["policy"] == b06.COMPOSITE}
    l12._match("sensitivity seal cuts", body["cuts"], pc.cut_rows(composites))
    return b03.Sealed(digest, body, {
        (*arm, *place): cut for arm, composite in composites.items()
        for place, cut in b06.policies(composite).items()}), centered


def audit(root, role, profile, study):
    """({stratum: manifest}, {cell: (base, sign) first hits}, {(arm, stratum): sign fields})."""
    caches = po.load_role(root, role, profile, study.primary.body["lineage"])
    cuts, hits, reflection = {**study.primary.cuts, **study.sealed.cuts}, {}, {}
    for name, (stratum, cache) in product(NAMES, caches.items()):
        codes = cache.arrays[pc.ARMS[ARMS.get(name, name)].view]
        used = [pr.cut_of(cuts, name, endpoint, stratum, policy) for endpoint, policy in pr.CUTS]
        if name in ARMS:
            found, signs = scan(name, study.fits[name], codes, partial(_first_hits, used))
        else:
            found, signs = pr.scan(name, study.fits[name], codes, used)
        reflection[name, stratum] = signs
        for column, (endpoint, policy) in enumerate(pr.CUTS):
            hits[name, endpoint, stratum, policy] = found[:, :, column]
    return {stratum: cache.manifest for stratum, cache in caches.items()}, hits, reflection


def outline(role, study, manifests, hold_sha256=None):
    """Fields of every row that the seals, the manifests and this code decide, in table order."""
    primary, sealed = study.primary, study.sealed
    known = dict(zip(pr.KEYS, po.outline(role, primary, manifests, hold_sha256)))
    shared = {
        **LABELS, "seal_sha256": sealed.sha256, "primary_seal_sha256": primary.sha256,
        "primary_hold_csv_sha256": study.primary_hold_sha256,
        "score_source_sha256": risk._json_sha256(sealed.body["design"]["sources"]),
        "outcome_source_sha256": e0._sha256(Path(__file__).read_bytes()),
        "primary_outcome_source_sha256": e0._sha256(Path(po.__file__).read_bytes())}

    def arm_row(name, endpoint, stratum, policy):
        """Row of one arm; a sensitivity arm replaces the center and cutoff of its reference."""
        row = {**known[ARMS.get(name, name), endpoint, stratum, policy], **shared}
        if name in ARMS:
            transform = sealed.body["transforms"][name]
            cut = pr.cut_of(sealed.cuts, name, endpoint, stratum, policy)
            clean = pr.cut_of(sealed.cuts, name, endpoint, CLEAN, b06.KNOWN)
            row.update({field: transform[field] for field in (*FITTED, "transform_sha256")})
            row.update(arm=name, center=CENTER, boundary=cut.boundary,
                       cutoff_over_clean=cut.boundary / clean.boundary,
                       binding_strata=" ".join(cut.binding))
        return row

    rows = [arm_row(*cell) for cell in CELLS]
    for (left, right), place, metric in product(ARMS.items(), pr.PLACES, r0.METRICS[role]):
        reference = arm_row(right, *place)
        rows.append({**arm_row(left, *place), "record": r0.CONTRAST, "metric": metric,
                     "delta_favoring_arm": pr.FAVORING[metric],
                     **{f"reference_{field}": reference.get(field)
                        for field in (*pr.SIDE, po.BASIS)}})
    return rows


def evaluate(root, role, profile, study, *, risks=None, hold_sha256=None):
    """(table, {cell: hold_risk}) of one role; HOLD gives the risks that ALT takes."""
    manifests, hits, reflection = audit(root, role, profile, study)
    arms = {cell: pr.arm_fields(role, cell[1], hits[cell]) for cell in CELLS}
    if role == HOLD:
        risks = {cell: float(found["hold_risk"]) for cell, found in arms.items()}
    measured = []
    for cell, found in arms.items():
        row = {**found, **reflection[cell[0], cell[2]], "hold_risk": risks[cell]}
        if cell[1] == pc.BASE_ANY:
            row["n_sign_discordant"] = int((hits[cell][:, 0] != hits[cell][:, 1]).sum())
        measured.append(row)
    for pair, place in product(ARMS.items(), pr.PLACES):
        left, right = ((name, *place) for name in pair)
        values = [b03.base_values(role, pr.read_signs(place[0], hits[cell]))
                  for cell in (left, right)]
        for metric in r0.METRICS[role]:
            read = b03.ALARM_ANY if metric == r0.ALARM else metric
            measured.append({"hold_risk": risks[left], "reference_hold_risk": risks[right],
                             **b03.contrast(read, *(found[read] for found in values))})
    rows = zip(outline(role, study, manifests, hold_sha256), measured)
    table = pd.DataFrame([{**fixed, **found} for fixed, found in rows], columns=list(COLUMNS))
    return table, risks


def hold(root, profile, study, published):
    """(HOLD table, risks), if the references attain the risks of the primary HOLD table."""
    table, risks = evaluate(root, HOLD, profile, study)
    for cell, value in risks.items():
        if cell in published:
            l12._match(f"primary HOLD risk of {' '.join(cell)}", value, published[cell])
    return table, risks


def check_hold(path, digest, expected):
    """Raise unless the file has the published digest and holds the HOLD table scored again.

    Both sides take the published CSV form, in which a column of whole floats reads as integers.
    """
    data = Path(path).read_bytes()
    l12._match("sensitivity HOLD file sha256", e0._sha256(data), digest)
    text = io.StringIO()
    save_fair_csv(expected, text)
    table, again = (pd.read_csv(io.BytesIO(part), float_precision="round_trip")
                    for part in (data, text.getvalue().encode()))
    l12._match("sensitivity HOLD columns", list(table), list(COLUMNS))
    l12._match("sensitivity HOLD rows", len(table), len(again))
    for name in COLUMNS:
        left, right = table[name], again[name]
        if left.dtype.kind == right.dtype.kind == "f":
            same = np.isclose(left, right, rtol=pt.CUT_RTOL, atol=1e-12, equal_nan=True).all()
        else:
            same = left.equals(right)
        l12._match(f"sensitivity HOLD {name} agreement", bool(same), True)


def report(seal):
    """Print the size of both centers and the cutoffs of both arms."""
    for name, found in seal["transforms"].items():
        print(f"{name} center_norm={found['center_norm']:.6g} "
              f"center_noise_floor={found['center_noise_floor']:.6g}")
    for row in seal["cuts"]:
        print(f"{row['arm']} {row['endpoint']} {row['policy']} regime={row['regime']} "
              f"boundary={row['cut']['boundary']:.6g}")
    print(f"seal_sha256={seal['seal_sha256']}")


def _parser():
    """Command line of the four stages."""
    parser = argparse.ArgumentParser(description="B-PARITY-3 estimated-center sensitivity")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage, files in FILES.items():
        options = stages.add_parser(stage)
        options.add_argument("--smoke", action="store_true", help="few bases at separate keys")
        options.add_argument("--lineage-root", type=Path, required=True,
                             help="B03 cache root, of which only norm/READY.json is read")
        options.add_argument("--cache-root", type=Path, required=True,
                             help="directory of the primary cohorts, not read by stage cache")
        options.add_argument("--center-root", type=Path, required=True,
                             help="existing local directory of the dedicated NORM cohort")
        for name in files:
            options.add_argument(f"--{name}", type=Path, required=True, help="published file")
            options.add_argument(f"--{name}-sha256", type=pc._digest, required=True,
                                 help="its published digest, seal_sha256 for a seal")
        if stage != "cache":
            options.add_argument("--output", type=Path, required=True, help="new file")
            continue
        options.add_argument("--source-csv", type=Path, required=True, help="L05 table")
        options.add_argument("--checkpoint-dir", type=Path, required=True,
                             help="private L13 directory")
        options.add_argument("--device", required=True, help="cuda:0")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    profile, roots = SMOKE if args.smoke else PRIMARY, (args.cache_root, args.center_root)
    if len({root.resolve() for root in (*roots, args.lineage_root)}) < 3:
        parser.error("--lineage-root, --cache-root and --center-root must differ")
    output = args.center_root / NAME if args.stage == "cache" else args.output
    e0._check_new(output)
    if args.stage == "cache":
        sealed = pt.read_seal(args.primary_seal, profile, args.primary_seal_sha256)
        lineage = pt.read_lineage(args.lineage_root)
        l12._match("primary lineage", sealed.body["lineage"], lineage)
        views = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
        manifest = pt.write_cohort(views, COHORTS[profile], output, lineage=lineage,
                                   code_commit=args.code_commit)
        print(f"{profile} {NAME} return_world_id={manifest['generator']['world_id']} "
              f"shape={manifest['shape']} input_sha256={manifest['input_sha256']}")
    else:
        primary, fits = pt.verify_seal(args.primary_seal, args.cache_root, args.lineage_root,
                                       profile, args.primary_seal_sha256)
        if args.stage == "seal":
            body = measure(*roots, profile, primary, fits)[0]
            b03.write_seal({**body, "seal_sha256": risk._json_sha256(body)}, output)
            report(json.loads(output.read_text()))
        else:
            sealed, centered = verify_seal(
                args.seal, args.seal_sha256, *roots, profile, primary, fits)
            study = Study(primary, sealed, {**fits, **centered}, args.primary_hold_sha256)
            published = po.read_hold(args.primary_hold, args.primary_hold_sha256,
                                     args.cache_root, profile, primary)
            table, risks = hold(args.cache_root, profile, study, published)
            if args.stage == "alt":
                check_hold(args.hold, args.hold_sha256, table)
                table = evaluate(args.cache_root, ALT, profile, study, risks=risks,
                                 hold_sha256=args.hold_sha256)[0]
            digest = e0.publish(table, output)
            print(f"{profile} {output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
