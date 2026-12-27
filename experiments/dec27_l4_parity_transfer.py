"""B-PARITY-3-K: the frozen W101 encoders on fresh W113 returns, with one CAL seal.

CLI: python -m experiments.dec27_l4_parity_transfer STAGE --lineage-root DIR --cache-root DIR
    cache   --cohort NAME --source-csv CSV --checkpoint-dir DIR --device cuda:0 --code-commit SHA
            [--seal JSON --seal-sha256 HEX]: one new cohort directory, encoded on the GPU
    seal    --output JSON: NORM transforms and all CAL cutoffs, on the CPU
    verify  --seal JSON --seal-sha256 HEX: check a published seal by scoring CAL again, on the CPU
Each stage takes --smoke for the few bases of the SMOKE_ONLY keys, in a cache root of their own.
Exit status is 0 for a complete stage. Any mismatch raises. Nothing is trained or overwritten.

Worlds: W101 is the encoder source and W113 the return generator. A manifest keeps them apart:
source and views are the W101 fit, generator and the raw digests are W113, and transfer names both
with the digest of the fit lineage. The B01 writer refuses such a pair by design and stays as it
is. Its guard runs here against W101, and this module has its own writer for W113 rows.

Lineage: --lineage-root is the B03 cache root. Only its norm/READY.json is read. Its fit table must
be the L05 table that L12 pins and its neural states those of epoch 40. Stage cache loads the
states through l24.load_views, and they must have that lineage before a directory is made.

Order: NORM and CAL, then the seal, then HOLD, which needs the seal and its published digest. NORM,
CAL and a seal are refused once a final cohort exists. ALT is reserved but closed here: the outcome
extension opens it after it verifies the exact published HOLD artifact. The seal pins this file,
so that phase needs its own module, which also holds the asymmetric null and the estimated center.

Fixed: arms, transforms, endpoints, policies, kernel, clock, MEAN target and its KL are those of
B-PARITY-2-K, whose functions fit, scan and rank. Odd arms have a center of exactly zero, known
from the reflection symmetry of the synthetic null. ORIENTATION_PLUS keeps its own ranking. Both
signs are one base, so 512 CAL bases give 512 ranked values.

Verification: raw rows are drawn again and must be the encoded reflected pairs. Stage verify and
every HOLD cohort rebuild the transforms and the whole cutoff grid from the caches. Cutoffs agree
up to CUT_RTOL, as another host may round the last bits, and all else exactly.

Reading: one new world, conditional on the transferred fits and on CAL. Equal nominal levels do not
make two attained risks equal. The findings of B-PARITY-2 stand, with its adverse CLEAN
known-regime changes and the raw PCA4 point, and every arm is reported whatever its sign.
"""
import argparse
import json
import math
import time
from dataclasses import asdict, astuple, dataclass
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_parity as parity
from experiments import dec27_l4_parity_control as pc
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, OBS_DIM, ONSET, TICKS
from experiments.masked_night_reconstruction import array_sha256

SCHEMA, DESIGN = "B_PARITY_3_SEAL_V1", "FROZEN_W101_ENCODERS_ON_W113_RETURNS"
TRANSFER_SCHEMA = "B_PARITY_3_TRANSFER_V1"
PRIMARY, SMOKE = pc.PRIMARY, pc.SMOKE
RETURN_WORLD_ID, EPOCH, CUT_RTOL = 113, 40, 1e-9
FIRST = {
    PRIMARY: {NORM: 4000000, CAL: 4010000, HOLD: 4020000, ALT: 4030000},
    SMOKE: {NORM: 4009000, CAL: 4019000, HOLD: 4029000, ALT: 4039000}}
# The role sizes of B-PARITY-2, which its rank and design functions read, at fresh replicates.
KEYS = {profile: {role: key._replace(first=FIRST[profile][role]) for role, key in keys.items()}
        for profile, keys in pc.KEYS.items()}


@dataclass(frozen=True)
class Cohort(pc.Cohort):
    """One declared B-PARITY-2 cohort at the W113 keys of its role and profile."""

    @property
    def key(self):
        """Reserved W113 generator keys."""
        return KEYS[self.profile][self.role]


COHORTS = {profile: {name: Cohort(*astuple(cohort)) for name, cohort in cohorts.items()}
           for profile, cohorts in pc.COHORTS.items()}


class Grid(NamedTuple):
    """Everything that NORM and CAL decide: fits, sealed fields, sign witness and cutoffs."""
    fits: dict
    fields: dict
    reflection: dict
    composites: dict


def _world():
    """The return generator; pc._world is the encoder source."""
    return d0.make_world(e0.SEED, RETURN_WORLD_ID)


def _target(cohort):
    """Target of one cohort in the return world, None for a null role."""
    if cohort.target == b01.NO_TARGET:
        return None
    return d0.make_target(_world(), cohort.target, b01.KL)


def worlds():
    """Encoder source and return generator as two independent identities."""
    pair = {"encoder_source": pc._world(), "return_generator": _world()}
    return {name: {"seed": world.seed, "world_id": world.world_id, "cell": world.kind}
            for name, world in pair.items()}


def read_lineage(root):
    """W101 source and view identities of the checked B03 NORM manifest, as plain JSON."""
    lineage = b03._plain(b03.lineage(b03.read_manifest(root, "norm")))
    l12._match("lineage source_csv_sha256", lineage["source"]["source_csv_sha256"],
               l12.PRIMARY.source_sha256)
    for readout, arm, _ in risk.VIEWS:
        l12._match(f"lineage {arm} checkpoint_epoch", lineage["views"][arm]["checkpoint_epoch"],
                   EPOCH if readout == l12.TOKEN else None)
    return lineage


def check_views(views, lineage):
    """Raise unless the loaded views pass the B01 guard for W101 and have the exact lineage."""
    source, identities = b01._lineage(views, pc._world())
    arrays = {arm: {"array": f"{arm}.npy", **fields} for arm, fields in identities.items()}
    for part, value in b03._plain({"source": source, "views": arrays}).items():
        l12._match(f"loaded {part}", value, lineage[part])


def contract(cohort, lineage):
    """Every manifest field that the declared cohort and the W101 lineage decide."""
    world, key, target = _world(), cohort.key, _target(cohort)
    return b03._plain({
        "schema": b01.SCHEMA, "status": b01.READY, "interface": dict(l24.INTERFACE),
        "transfer": {"schema": TRANSFER_SCHEMA, "profile": cohort.profile, **worlds(),
                     "encoder_lineage_sha256": risk._json_sha256(lineage), "refit": "NONE"},
        "source": lineage["source"], "role": cohort.role, "stratum": cohort.stratum,
        "target": cohort.target, "kl_alt_null": None if target is None else b01.KL,
        "target_sha256": None if target is None else risk._json_sha256(asdict(target)),
        "generator": {"seed": world.seed, "world_id": world.world_id, **key._asdict()},
        "base_range": [key.first, key.first + key.n_base], "signs": b01.SIGNS,
        "negative": "REFLECTED_OBSERVED_PATH_AFTER_STRATUM",
        "private_scale": 1.0 if cohort.stratum == CLEAN else r0.PRIVATE_SCALE,
        "clock": dict(l12.HORIZON), "axes": ["base", "sign", "tick", "dim"],
        "dtype": np.dtype(np.float64).str,
        "shape": [key.n_base, len(b01.SIGNS), TICKS, b01.WIDTH],
        "encode_rows": b01.ENCODE_ROWS, "padding": "ZERO_ROWS_DROPPED"})


def write_cohort(views, cohort, output, *, lineage, code_commit):
    """Encode one W113 cohort with the W101 views, then write READY.json; returns the manifest.

    Rows, batches, digests and layout are those of b01.write_cohort.
    """
    code_commit, fixed = b01._commit(code_commit), contract(cohort, lineage)
    check_views(views, lineage)
    world, target, shape = _world(), _target(cohort), tuple(fixed["shape"])
    inputs, prefix = (b01._stream_digest((*shape[:2], ticks, OBS_DIM)) for ticks in (TICKS, ONSET))
    output.mkdir(mode=0o700)
    (output / ".gitignore").write_text("*\n")
    arrays = {arm: np.lib.format.open_memmap(
        output / f"{arm}.npy", mode="w+", dtype=np.float64, shape=shape) for arm in views}

    def blocks():
        """Rows of every base in order, with their prefix digested."""
        for base in range(*fixed["base_range"]):
            block = b01.draw_base(world, cohort, target, base)
            prefix.update(block[:, :ONSET].tobytes())
            yield block.reshape(-1, OBS_DIM)

    done = 0
    for rows, kept in b01.encode_batches(blocks()):
        inputs.update(rows[:kept].tobytes())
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
        **fixed, "code_commit": code_commit, "input_sha256": inputs.hexdigest(),
        "prefix_sha256": prefix.hexdigest(), "views": described,
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    staged = output / f"{b01.READY_FILE}.partial"
    staged.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    staged.rename(output / b01.READY_FILE)
    return manifest


def read_manifest(root, name, profile, lineage):
    """Manifest of one directory, if it is that declared W113 cohort of the W101 lineage."""
    expected = contract(COHORTS[profile][name], lineage)
    manifest = json.loads((Path(root) / name / b01.READY_FILE).read_text())
    if not isinstance(manifest, dict):
        raise ValueError(f"{name} manifest must be a JSON object")
    l12._match(f"{name} fields", sorted(manifest), sorted((*expected, *b06.OWN)))
    for field, value in expected.items():
        l12._match(f"{name} {field}", manifest[field], value)
    b01._commit(manifest["code_commit"])
    l12._match(f"{name} view order", list(manifest["views"]), list(b03.VIEWS))
    l12._match(f"{name} views", b03.lineage(manifest)["views"], lineage["views"])
    digests = [manifest["input_sha256"], manifest["prefix_sha256"], *(
        view.get(field) for view in manifest["views"].values()
        for field in ("codes_sha256", "prefix_codes_sha256"))]
    l12._match(f"{name} digests", all(digests), True)
    return manifest


def read_role(root, role, profile, lineage):
    """{directory: manifest} of one role; both regimes share bases, signs and prefix."""
    manifests = {name: read_manifest(root, name, profile, lineage) for name in pc.NAMES[role]}
    first, *others = manifests.values()
    for other in others:
        l12._match(f"{role} pair prefix_sha256", other["prefix_sha256"], first["prefix_sha256"])
        for view in b03.VIEWS:
            found = [side["views"][view]["prefix_codes_sha256"] for side in (other, first)]
            l12._match(f"{role} pair {view} prefix_codes_sha256", *found)
    return manifests


def replay(profile, manifests):
    """Draw the W113 rows of null cohorts again, and raise unless they are the encoded ones.

    Each base must hold the path x of its key after the stratum, and then exactly -x.
    """
    world, fields = _world(), {"input_sha256": TICKS, "prefix_sha256": ONSET}
    for name, manifest in manifests.items():
        cohort, shape = COHORTS[profile][name], manifest["shape"][:2]
        digests = {field: b01._stream_digest((*shape, ticks, OBS_DIM))
                   for field, ticks in fields.items()}
        for base in range(*manifest["base_range"]):
            block = b01.draw_base(world, cohort, None, base)
            clean = d0.sample_rows(world, cohort.role, TICKS, replicate=base)
            path = r0.apply_stratum(clean[None], cohort.stratum, world.nonlinear)[0]
            if not np.array_equal(block, np.stack([path, -path])):
                raise ValueError(f"{name} base {base} is not the reflected pair of one path")
            for field, ticks in fields.items():
                digests[field].update(block[:, :ticks].tobytes())
        for field, digest in digests.items():
            l12._match(f"{name} raw {field}", digest.hexdigest(), manifest[field])


def load_role(root, role, profile, lineage):
    """{stratum: b02.Cache} of one null role, with replayed rows and finite codes."""
    manifests = read_role(root, role, profile, lineage)
    replay(profile, manifests)
    caches = {manifest["stratum"]: b03.open_arrays(root, name, manifest)
              for name, manifest in manifests.items()}
    parity.check_finite(caches.values())
    return caches


def measure(root, profile, lineage):
    """Grid of all nine arms from the NORM and CAL cohorts alone."""
    norm, arrays = load_role(root, NORM, profile, lineage)[CLEAN]
    fits = {name: pc.fit_arm(name, arrays[arm.view]) for name, arm in pc.ARMS.items()}
    transforms = {name: {
        **arm._asdict(), "columns": list(range(arm.width)),
        "view_state_sha256": lineage["views"][arm.view]["state_sha256"],
        "center": pc.CENTERS[arm.component], "scale": "NORM_POPULATION_SD_OF_THE_ARM_CODES",
        "geometry": b02.DIAGONAL,
        "transform_sha256": b02.transform_sha256(fits[name], b02.DIAGONAL),
        "n_active": int(fits[name].reference.active.sum()), "n_rows": fits[name].n_rows,
        "norm_rows_sha256": fits[name].rows_sha256} for name, arm in pc.ARMS.items()}
    cal, reflection, composites = load_role(root, CAL, profile, lineage), {}, {}
    bases = np.arange(*cal[CLEAN].manifest["base_range"])
    for name, arm in pc.ARMS.items():
        # The only scoring pass: both endpoints and both policies read these maxima.
        found = {stratum: pc.scan(name, fits[name], cache.arrays[arm.view])
                 for stratum, cache in cal.items()}
        reflection[name] = {stratum: part for stratum, (_, part) in found.items()}
        cuts = pc.calibrate({stratum: maxima for stratum, (maxima, _) in found.items()}, bases)
        composites.update({(name, endpoint): cut for endpoint, cut in cuts.items()})
    return Grid(fits, b03._plain({
        "lineage": lineage, "norm": pc.identity(norm), "transforms": transforms,
        "cal": {stratum: pc.identity(cache.manifest) for stratum, cache in cal.items()}}),
        reflection, composites)


def design(profile):
    """Every fixed choice behind the cutoffs: B-PARITY-2-K with both worlds and the new keys."""
    shared, own = pc.design(profile), Path(__file__)
    return b03._plain({
        **shared, "schema": SCHEMA, "design": DESIGN, "worlds": worlds(),
        "checkpoint_epoch": EPOCH, "asymmetric_null": "DEFERRED_TO_OUTCOME_EXTENSION",
        "roles": {name: [cohort.role, cohort.stratum, cohort.target, *cohort.key]
                  for name, cohort in COHORTS[profile].items()},
        "sources": {**shared["sources"], own.name: e0._sha256(own.read_bytes())}})


def make_seal(root, lineage_root, profile=PRIMARY):
    """Content and digest of the seal, from NORM and both CAL regimes only."""
    pc.check_no_final(root)
    grid = measure(root, profile, read_lineage(lineage_root))
    body = b03._plain({"design": design(profile), **grid.fields, "reflection": grid.reflection,
                       "cuts": pc.cut_rows(grid.composites)})
    return {**body, "seal_sha256": risk._json_sha256(body)}


def composite(boundaries, profile):
    """Composite Threshold that the regime cutoffs of one arm and endpoint define."""
    boundaries = {stratum: boundaries[stratum] for stratum in b01.STRATA}
    level = max(boundaries.values())
    binding = tuple(stratum for stratum, value in boundaries.items() if value == level)
    return monitor.Threshold(level, pc.ALPHA, pc.rank_level(profile), binding, boundaries,
                             KEYS[profile][CAL].n_base, TICKS)


def read_seal(path, profile=PRIMARY, published=None):
    """b03.Sealed of an intact seal whose every choice is the one of this code.

    Its cuts are {(arm, endpoint, policy, regime): Threshold}, with regime None for COMPOSITE.
    published is the digest of the external record, which HOLD requires.
    """
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("seal must be a JSON object")
    digest = body.pop("seal_sha256", None)
    l12._match("seal sha256", risk._json_sha256(body), digest)
    if published is not None:
        l12._match("published seal sha256", digest, published)
    expected, found = design(profile), body.get("design") or {}
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"seal {name}", found.get(name), expected.get(name))
    composites = {
        (row["arm"], row["endpoint"]): composite(row["cut"]["stratum_boundaries"], profile)
        for row in body["cuts"] if row["policy"] == b06.COMPOSITE}
    l12._match("seal arms", list(composites), list(product(pc.ARMS, pc.ENDPOINTS)))
    l12._match("seal cuts", body["cuts"], pc.cut_rows(composites))
    return b03.Sealed(digest, body, {
        (*arm, *place): cut for arm, found in composites.items()
        for place, cut in b06.policies(found).items()})


def verify_seal(path, root, lineage_root, profile=PRIMARY, published=None):
    """(b03.Sealed, {arm: Fit}) if NORM and CAL, scored again, give the whole sealed grid."""
    sealed = read_seal(path, profile, published)
    grid = measure(root, profile, read_lineage(lineage_root))
    for name, value in grid.fields.items():
        l12._match(f"sealed {name}", sealed.body.get(name), value)
    for arm, cut in grid.composites.items():
        found = sealed.cuts[(*arm, b06.COMPOSITE, None)].stratum_boundaries
        if not all(math.isclose(found[stratum], value, rel_tol=CUT_RTOL)
                   for stratum, value in cut.stratum_boundaries.items()):
            raise ValueError(f"sealed {' '.join(arm)} cutoffs differ from those of CAL")
    return sealed, grid.fits


def authorize(root, lineage_root, name, profile=PRIMARY, seal=None, published=None):
    """Lineage that a new cohort must have, if its role is open; no view is loaded before this."""
    role = COHORTS[profile][name].role
    if role == ALT:
        raise ValueError("ALT is closed until the outcome extension verifies the published HOLD")
    if role == HOLD:
        if seal is None or published is None:
            raise ValueError("HOLD needs the CAL seal and its published digest")
        return verify_seal(seal, root, lineage_root, profile, published)[0].body["lineage"]
    if seal is not None or published is not None:
        raise ValueError("NORM and CAL must precede the seal")
    pc.check_no_final(root)
    return read_lineage(lineage_root)


def _parser():
    """Command line of the three stages."""
    parser = argparse.ArgumentParser(description="B-PARITY-3 W113 transfer cohorts and CAL seal")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("cache", "seal", "verify"):
        options = stages.add_parser(stage)
        options.add_argument("--lineage-root", type=Path, required=True,
                             help="B03 cache root, of which only norm/READY.json is read")
        options.add_argument("--cache-root", type=Path, required=True,
                             help="existing local directory of the B-PARITY-3 cohorts")
        options.add_argument("--smoke", action="store_true", help="few bases at separate keys")
        if stage == "seal":
            options.add_argument("--output", type=Path, required=True, help="new seal file")
            continue
        options.add_argument("--seal", type=Path, required=stage == "verify",
                             help="CAL seal, required for HOLD")
        options.add_argument("--seal-sha256", type=pc._digest, required=stage == "verify",
                             help="seal_sha256 of the published record, required for HOLD")
        if stage == "cache":
            options.add_argument("--cohort", choices=tuple(COHORTS[PRIMARY]), required=True)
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
    profile, place = SMOKE if args.smoke else PRIMARY, (args.cache_root, args.lineage_root)
    if args.cache_root.resolve() == args.lineage_root.resolve():
        parser.error("--cache-root must differ from the B03 root")
    if args.stage == "cache":
        output = args.cache_root / args.cohort
        e0._check_new(output)
        lineage = authorize(*place, args.cohort, profile, args.seal, args.seal_sha256)
        views = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
        manifest = write_cohort(views, COHORTS[profile][args.cohort], output, lineage=lineage,
                                code_commit=args.code_commit)
        print(f"{profile} {args.cohort} return_world_id={manifest['generator']['world_id']} "
              f"shape={manifest['shape']} input_sha256={manifest['input_sha256']}")
    else:
        if args.stage == "seal":
            e0._check_new(args.output)
            b03.write_seal(make_seal(*place, profile), args.output)
            path, published = args.output, None
        else:
            path, published = args.seal, args.seal_sha256
        pc.report(verify_seal(path, *place, profile, published)[0])
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
