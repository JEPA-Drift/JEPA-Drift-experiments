"""B-PARITY-3-S: one asymmetric CLEAN null stress of the nine sealed arms on W113 returns.

CLI: python -m experiments.dec27_l4_parity_asymmetric STAGE --lineage-root DIR --cache-root DIR
     --stress-root DIR --seal JSON --seal-sha256 HEX [...]
    cache   --source-csv CSV --checkpoint-dir DIR --device cuda:0 --code-commit SHA: the one
            stress cohort, encoded on the GPU
    assess  --output CSV [--base-output CSV] [--hold-table CSV --hold-sha256 HEX]: the risk table
Each stage takes --smoke for the few bases of the SMOKE_ONLY keys. Exit status is 0 for a complete
stage. Any mismatch raises and publishes no table. Nothing is fitted or calibrated on a stress
row, resealed or overwritten.

Roots: --cache-root holds the primary B-PARITY-3-K cohorts and is only read. --stress-root is a
separate local directory for the stress cohort. Its arrays and --base-output stay local.

Order: both stages first score the primary NORM and CAL again, which must give the published W113
seal. The stress rows are drawn and read after that, at the sealed NORM geometry and cutoffs.

Stress: each base is one CLEAN null path of W113 at a HOLD key of its own. In the first four
private columns, z = x / s with the generator marginal scale s, and x becomes
s (z + c (z z - 1)) / sqrt(1 + 2 c c) with c = 0.25. All other columns keep their bits. The result
is the designated orientation, sign +1, and sign -1 is its exact reflection. Both are one base.

Digests: encoder_source_* names the frozen W101 fit. basis repeats the digest that covers the
projection basis, which is the readout of a neural view and the state of PCA, as PCA has no
readout. return_generator_* is W113. generator_rows_sha256 covers the paths before the transform,
and transformed_input_sha256 the signed rows that were encoded.

Table: one row per arm, endpoint and policy, whatever its result. BASE_ANY counts a base if either
sign alarms and ORIENTATION_PLUS reads sign +1 alone, each at its own sealed cutoff. KNOWN_REGIME
is the CLEAN cutoff, a diagnostic privilege. attained_risk is n_alarm_base over n_base.
symmetric_hold_* comes from the published primary HOLD table, if given, after its verification.
It has other independent bases, so the difference is descriptive and has no interval.

Reading: for a Gaussian input the transform keeps the marginal mean and variance, but it changes
the distribution beyond its third moment: skewness 1.36, excess kurtosis 2.52, a lower bound at
-1.18 scales and a fold at z = -2. A nonlinear view may also change its code mean and covariance.
No difference is due to the third moment alone. The zero center of the odd arms was known from the
symmetric null and stays fixed here. One return world, conditional on the transferred fits and
CAL. The primary tables and the estimated-center assay are separate deliveries.
"""
import argparse
import json
import math
import time
from dataclasses import dataclass
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_parity as parity
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec27_l4_parity_transfer_outcomes as po
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments.masked_night_data import CLEAN, HOLD, OBS_DIM, ONSET, TICKS
from experiments.masked_night_reconstruction import array_sha256

SCHEMA, TRANSFORM = "B_PARITY_3_ASYMMETRIC_NULL_V1", "B_PARITY_3_CENTERED_QUADRATIC_V1"
NAME, ROWS = "stress-clean", "generator_rows_sha256"
COEFFICIENT, STRESSED = 0.25, list(d0.PRIVATE_COLUMNS[:4])
ORDER = "TRANSFORM_THE_GENERATED_PATH_AS_SIGN_PLUS_THEN_REFLECT_IT"
KEYS = {pt.PRIMARY: b01.Key(HOLD, 4040000, 512), pt.SMOKE: b01.Key(HOLD, 4049000, 4)}
ARM_KEYS = tuple((name, *cut) for name, cut in product(pc.ARMS, pr.CUTS))
COMPARED, UNREAD = "DESCRIPTIVE_OTHER_INDEPENDENT_BASES_NO_INTERVAL", "SYMMETRIC_HOLD_NOT_READ"
LABELS = {
    "schema": SCHEMA, "scope": l24.INTERFACE["scope"],
    "analysis": "ASYMMETRIC_CLEAN_NULL_STRESS",
    "primary_results": "SYMMETRIC_HOLD_AND_ALT_IN_THEIR_OWN_TABLES",
    "estimated_center": "SEPARATE_ASSAY_NOT_IN_THIS_TABLE",
    "cutoff_source": "PUBLISHED_SYMMETRIC_W113_CAL_SEAL_UNCHANGED", "stress_calibration": "NONE",
    "distribution_change": "MARGINAL_MEAN_AND_VARIANCE_KEPT_THIRD_AND_HIGHER_MOMENTS_CHANGED",
    "inference_scope": "ONE_RETURN_WORLD_CONDITIONAL_ON_TRANSFERRED_FITS_AND_CAL",
    "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
    "independent_unit": "BASE", "condition": CLEAN, "designated_sign": b01.SIGNS[0]}
ENCODER = tuple(f"encoder_source_{name}_sha256" for name in ("state", "readout", "basis"))
COLUMNS = (
    *LABELS, "profile", "seal_sha256", "hold_csv_sha256", "base_csv_sha256",
    "score_source_sha256", "stress_source_sha256", "shared_outcome_source_sha256", *po.WORLDS,
    "encoder_lineage_sha256", "return_generator_loadings_sha256", ROWS,
    "transformed_input_sha256", "transformed_prefix_sha256", "code_commit", "coefficient",
    "stressed_columns", "input_scales", "order", "role", "first_replicate", "n_base", "arm",
    "view", "component", "width", "center", *ENCODER, "codes_sha256", "transform_sha256",
    "endpoint", "reading", "policy", "regime_input", "alpha", "rank_level", "n_cal", "boundary",
    "binding_strata", "status",
    *(f"n_{part}_{side}" for part, side in product(b03.PARTS[:3], b03.SIDES)), "n_alarm_base",
    "n_invalid_base", "attained_risk", "sign_scores", "largest_sign_gap", "largest_score",
    "comparison", "symmetric_hold_n_alarm_base", "symmetric_hold_n_base", "symmetric_hold_risk",
    "risk_minus_symmetric_hold")


@dataclass(frozen=True)
class Cohort(pt.Cohort):
    """The CLEAN null cohort at the stress keys of its profile, drawn from the HOLD role."""

    @property
    def key(self):
        """Reserved W113 stress keys."""
        return KEYS[self.profile]


COHORTS = {profile: Cohort(HOLD, CLEAN, b01.NO_TARGET, profile) for profile in KEYS}


def marginal_scales(world):
    """Generator standard deviations of the STRESSED columns before the transform."""
    return np.sqrt(np.diag(d0.source_covariance(world))[STRESSED])


def transform(rows, scales):
    """Copy of observed rows (..., 64) with the centered quadratic map in the STRESSED columns."""
    changed, z = rows.copy(), rows[..., STRESSED] / scales
    z = (z + COEFFICIENT * (z * z - 1.0)) / math.sqrt(1.0 + 2.0 * COEFFICIENT ** 2)
    changed[..., STRESSED] = scales * z
    return changed


def draw_base(world, base):
    """(generated path, signed rows (2, 375, 64)): its transform, then the reflection of that."""
    path = d0.sample_rows(world, HOLD, TICKS, replicate=base)
    changed = transform(path, marginal_scales(world))
    return path, np.stack([sign * changed for sign in b01.SIGNS])


def _digests(n_base):
    """Running digests of the generated paths, the signed rows and their prefix."""
    pair = n_base, len(b01.SIGNS)
    return {ROWS: b01._stream_digest((n_base, TICKS, OBS_DIM)),
            "input_sha256": b01._stream_digest((*pair, TICKS, OBS_DIM)),
            "prefix_sha256": b01._stream_digest((*pair, ONSET, OBS_DIM))}


def contract(profile, lineage):
    """Every manifest field that the stress design and the W101 lineage decide."""
    world = pt._world()
    return b03._plain({
        **pt.contract(COHORTS[profile], lineage), "negative": "REFLECTED_TRANSFORMED_PATH",
        "stress": {
            "schema": TRANSFORM, "coefficient": COEFFICIENT, "columns": STRESSED,
            "formula": "s * (z + c * (z * z - 1)) / sqrt(1 + 2 * c * c) with z = x / s",
            "input_scales": marginal_scales(world).tolist(),
            "scale_source": "GENERATOR_MARGINAL_SD_BEFORE_THE_TRANSFORM", "order": ORDER,
            "loadings_sha256": array_sha256(world.loadings)}})


def write_cohort(views, output, *, lineage, profile, code_commit):
    """Encode the stress cohort with the W101 views, then write READY.json; returns the manifest.

    Batches, padding, digests and layout are those of pt.write_cohort.
    """
    code_commit, fixed = b01._commit(code_commit), contract(profile, lineage)
    pt.check_views(views, lineage)
    world, shape = pt._world(), tuple(fixed["shape"])
    digests = _digests(shape[0])
    output.mkdir(mode=0o700)
    (output / ".gitignore").write_text("*\n")
    arrays = {arm: np.lib.format.open_memmap(
        output / f"{arm}.npy", mode="w+", dtype=np.float64, shape=shape) for arm in views}

    def blocks():
        """Signed rows of every base in order, with the generated path and prefix digested."""
        for base in range(*fixed["base_range"]):
            path, block = draw_base(world, base)
            digests[ROWS].update(path.tobytes())
            digests["prefix_sha256"].update(block[:, :ONSET].tobytes())
            yield block.reshape(-1, OBS_DIM)

    done = 0
    for rows, kept in b01.encode_batches(blocks()):
        digests["input_sha256"].update(rows[:kept].tobytes())
        for arm, view in views.items():
            arrays[arm].reshape(-1, b01.WIDTH)[done:done + kept] = view(rows)[:kept]
        done += kept
    l12._match("number of written rows", done, math.prod(shape[:3]))
    described = {}
    for arm, array in arrays.items():
        array.flush()
        described[arm] = {
            **lineage["views"][arm], "codes_sha256": array_sha256(np.ascontiguousarray(array)),
            "prefix_codes_sha256": array_sha256(np.ascontiguousarray(array[:, :, :ONSET]))}
    manifest = {
        **fixed, "code_commit": code_commit, "views": described,
        **{field: digest.hexdigest() for field, digest in digests.items()},
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    staged = output / f"{b01.READY_FILE}.partial"
    staged.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    staged.rename(output / b01.READY_FILE)
    return manifest


def read_manifest(root, profile, lineage):
    """Manifest of the stress directory, if it is that declared cohort of the W101 lineage."""
    expected = contract(profile, lineage)
    manifest = json.loads((Path(root) / NAME / b01.READY_FILE).read_text())
    if not isinstance(manifest, dict):
        raise ValueError(f"{NAME} manifest must be a JSON object")
    l12._match(f"{NAME} fields", sorted(manifest), sorted((*expected, *b06.OWN, ROWS)))
    for field, value in expected.items():
        l12._match(f"{NAME} {field}", manifest[field], value)
    b01._commit(manifest["code_commit"])
    l12._match(f"{NAME} view order", list(manifest["views"]), list(b03.VIEWS))
    l12._match(f"{NAME} views", b03.lineage(manifest)["views"], lineage["views"])
    return manifest


def replay(manifest):
    """Raise unless the stress rows, drawn and transformed again, are the encoded ones."""
    world, digests = pt._world(), _digests(manifest["shape"][0])
    for base in range(*manifest["base_range"]):
        path, block = draw_base(world, base)
        parts = {ROWS: path, "input_sha256": block, "prefix_sha256": block[:, :ONSET]}
        for field, rows in parts.items():
            digests[field].update(rows.tobytes())
    for field, digest in digests.items():
        l12._match(f"{NAME} raw {field}", digest.hexdigest(), manifest[field])


def load(root, profile, lineage):
    """b02.Cache of the stress cohort, with replayed rows, verified digests and finite codes."""
    manifest = read_manifest(root, profile, lineage)
    replay(manifest)
    cache = b03.open_arrays(root, NAME, manifest)
    parity.check_finite([cache])
    return cache


def audit(cache, sealed, fits):
    """({key of ARM_KEYS: (base, sign) first hits}, {arm: reflection fields})."""
    hits, reflection = {}, {}
    for name, arm in pc.ARMS.items():
        cuts = [pr.cut_of(sealed.cuts, name, endpoint, CLEAN, policy)
                for endpoint, policy in pr.CUTS]
        found, reflection[name] = pr.scan(name, fits[name], cache.arrays[arm.view], cuts)
        hits.update({(name, *cut): found[:, :, column] for column, cut in enumerate(pr.CUTS)})
    return hits, reflection


def read_symmetric(path, digest, root, profile, sealed):
    """{key of ARM_KEYS: (alarmed bases, bases)} of CLEAN in the verified HOLD table."""
    risks = po.read_hold(path, digest, root, profile, sealed)
    n_base, found = pt.KEYS[profile][HOLD].n_base, {}
    for name, endpoint, policy in ARM_KEYS:
        count = round(risks[name, endpoint, CLEAN, policy] * n_base)
        found[name, endpoint, policy] = count, n_base
    return found


def build_table(sealed, manifest, hits, reflection, *, symmetric=None, hold_sha256=None):
    """One row per key of ARM_KEYS; symmetric has the counts of read_symmetric, if read."""
    body, fixed, stress = sealed.body, sealed.body["design"], manifest["stress"]
    first, stop = manifest["base_range"]
    shared = {
        **LABELS, "profile": fixed["profile"], "seal_sha256": sealed.sha256,
        "hold_csv_sha256": hold_sha256, "score_source_sha256": risk._json_sha256(fixed["sources"]),
        "stress_source_sha256": e0._sha256(Path(__file__).read_bytes()),
        "shared_outcome_source_sha256": e0._sha256(Path(pr.__file__).read_bytes()),
        **{f"{part}_{name}": value for part, world in fixed["worlds"].items()
           for name, value in world.items()},
        "encoder_lineage_sha256": risk._json_sha256(body["lineage"]),
        "return_generator_loadings_sha256": stress["loadings_sha256"], ROWS: manifest[ROWS],
        "transformed_input_sha256": manifest["input_sha256"],
        "transformed_prefix_sha256": manifest["prefix_sha256"],
        "code_commit": manifest["code_commit"], "coefficient": stress["coefficient"],
        "stressed_columns": " ".join(map(str, stress["columns"])),
        "input_scales": " ".join(map(str, stress["input_scales"])), "order": stress["order"],
        "role": manifest["role"], "first_replicate": first, "n_base": stop - first}
    rows = []
    for key in ARM_KEYS:
        (name, endpoint, policy), arm = key, pc.ARMS[key[0]]
        view, geometry = manifest["views"][arm.view], body["transforms"][name]
        cut = pr.cut_of(sealed.cuts, name, endpoint, CLEAN, policy)
        state, readout = view["state_sha256"], view.get("readout_sha256")
        found = pr.arm_fields(HOLD, endpoint, hits[key])
        found["attained_risk"] = found.pop("hold_risk")
        row = {
            **shared, "arm": name, **arm._asdict(), "center": geometry["center"],
            **dict(zip(ENCODER, (state, readout, readout or state))),
            "codes_sha256": view["codes_sha256"],
            "transform_sha256": geometry["transform_sha256"], "endpoint": endpoint,
            "reading": pr.READINGS[HOLD, endpoint], "policy": policy,
            "regime_input": b06.POLICIES[policy], "alpha": cut.alpha,
            "rank_level": cut.rank_level, "n_cal": cut.n_base, "boundary": cut.boundary,
            "binding_strata": " ".join(cut.binding), **found, **reflection[name],
            "comparison": UNREAD if symmetric is None else COMPARED}
        if symmetric is not None:
            count, n_base = symmetric[key]
            row.update(
                symmetric_hold_n_alarm_base=count, symmetric_hold_n_base=n_base,
                symmetric_hold_risk=count / n_base,
                risk_minus_symmetric_hold=found["attained_risk"] - count / n_base)
        rows.append(row)
    return pd.DataFrame(rows, columns=list(COLUMNS))


def base_table(manifest, hits):
    """One row per stress path and arm with its four first hits: -1 for none, empty if unread."""
    bases, parts = np.arange(*manifest["base_range"]), []
    sign = np.tile(b01.SIGNS, len(bases))
    for name in pc.ARMS:
        part = {"arm": name, "base_id": np.repeat(bases, len(b01.SIGNS)), "sign": sign}
        for endpoint, policy in pr.CUTS:
            first = pd.Series(hits[name, endpoint, policy].reshape(-1), dtype="Int64")
            read = (sign == b01.SIGNS[0]) | (endpoint == pc.BASE_ANY)
            part[f"first_hit_{endpoint}_{policy}".lower()] = first.where(read)
        parts.append(pd.DataFrame(part))
    return pd.concat(parts, ignore_index=True)


def _parser():
    """Command line of both stages."""
    parser = argparse.ArgumentParser(description="B-PARITY-3 asymmetric CLEAN null stress")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("cache", "assess"):
        options = stages.add_parser(stage)
        options.add_argument("--lineage-root", type=Path, required=True,
                             help="B03 cache root, of which only norm/READY.json is read")
        options.add_argument("--cache-root", type=Path, required=True,
                             help="local directory of the primary B-PARITY-3 cohorts")
        options.add_argument("--stress-root", type=Path, required=True,
                             help="existing separate local directory of the stress cohort")
        options.add_argument("--seal", type=Path, required=True, help="B-PARITY-3 CAL seal")
        options.add_argument("--seal-sha256", type=pc._digest, required=True,
                             help="seal_sha256 of the published record")
        options.add_argument("--smoke", action="store_true", help="few bases at separate keys")
        if stage == "assess":
            options.add_argument("--output", type=Path, required=True, help="new table")
            options.add_argument("--base-output", type=Path,
                                 help="new local CSV of the stress first hits")
            options.add_argument("--hold-table", type=Path,
                                 help="published symmetric HOLD table of the seal")
            options.add_argument("--hold-sha256", type=pc._digest,
                                 help="published SHA-256 of that file")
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
    profile, stress = pt.SMOKE if args.smoke else pt.PRIMARY, args.stress_root.resolve()
    if {args.cache_root.resolve(), args.lineage_root.resolve()} & {stress, *stress.parents}:
        parser.error("--stress-root must lie outside the B03 and primary cache roots")
    if args.stage == "cache":
        outputs = [args.stress_root / NAME]
    else:
        outputs = [path for path in (args.output, args.base_output) if path is not None]
        if len({path.resolve() for path in outputs}) < len(outputs):
            parser.error("--output and --base-output must differ")
        if (args.hold_table is None) != (args.hold_sha256 is None):
            parser.error("--hold-table and --hold-sha256 go together")
    for path in outputs:
        e0._check_new(path)
    sealed, fits = pt.verify_seal(
        args.seal, args.cache_root, args.lineage_root, profile, args.seal_sha256)
    lineage = sealed.body["lineage"]
    if args.stage == "cache":
        views = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
        manifest = write_cohort(views, outputs[0], lineage=lineage, profile=profile,
                                code_commit=args.code_commit)
        print(f"{profile} {NAME} return_world_id={manifest['generator']['world_id']} "
              f"shape={manifest['shape']} transformed_input_sha256={manifest['input_sha256']}")
    else:
        symmetric = None
        if args.hold_table is not None:
            symmetric = read_symmetric(
                args.hold_table, args.hold_sha256, args.cache_root, profile, sealed)
        cache = load(args.stress_root, profile, lineage)
        hits, reflection = audit(cache, sealed, fits)
        table = build_table(sealed, cache.manifest, hits, reflection, symmetric=symmetric,
                            hold_sha256=args.hold_sha256)
        if args.base_output is not None:
            table["base_csv_sha256"] = e0.publish(
                base_table(cache.manifest, hits), args.base_output)
        digest = e0.publish(table, args.output)
        print(f"{profile} {args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
