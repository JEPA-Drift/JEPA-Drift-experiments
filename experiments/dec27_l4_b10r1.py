"""B10-R1 cohort caches and one CAL seal for each locked new world, 111 and 112.

CLI: python -m experiments.dec27_l4_b10r1 STAGE (--world-id {111,112} | --smoke)
     --publication-dir DIR --stage-sha256 HEX --cache-root DIR [...]
    cache   --cohort NAME --checkpoint-dir DIR --device cuda:0 --code-commit SHA
            [--seal JSON --seal-sha256 HEX]: one new cohort directory, encoded on the GPU
    seal    --output JSON: NORM transforms and the 24 CAL cutoffs, on the CPU
    verify  --seal JSON --seal-sha256 HEX: check a published seal against code and caches
Exit status is 0 for a complete stage. Any mismatch raises. Nothing is trained or overwritten.

Inputs: --publication-dir holds the reviewed B10-K stage.json, fit.csv and dev.csv, all bound by
--stage-sha256. dev.csv gives the source and state identity that every cohort must repeat. Only
stage cache reads the private states, through b10k.load_frozen, which verifies each of them.

Root: --cache-root is an existing local directory for one world. A cohort of another world, fit
or key in it stops the cache and seal stages, as does a directory without READY.json.

Order: norm, cal-clean and cal-x2, then the seal, then hold-clean and hold-x2, which need the
seal and its externally recorded digest. NORM, CAL and a seal are refused once a final cohort
exists. ALT is reserved but closed here: B10-R2 opens it after it verifies the published HOLD
artifact. The seal pins this file, so that phase needs its own module.

Checks: load_role draws the raw rows again and compares both raw digests, so keys, regime, sign
order and reflection are those declared. The regimes of a role differ only from ONSET on. Their
equal prefix codes show that the codes before ONSET read no later row.

Cutoffs: MEAN_BANK and DIAGONAL_LR_JS read the same DIAGONAL codes, fitted on NORM only, and
score each CAL path once. A base keeps one maximum over windows, ticks and both signs. The strict
rank recipe gives one cutoff per regime, and COMPOSITE is the larger one. KNOWN_REGIME uses the
declared regime, a privilege that a deployed detector lacks. Every arm ranks the same bases in
the same order.

Reading: one world and one fit, conditional on both and on CAL. Equal nominal levels do not make
two attained risks equal. --smoke uses the B10-K smoke world and separate keys, labeled
SMOKE_ONLY.
"""
import argparse
import io
import json
import os
import re
import time
from dataclasses import asdict, astuple, dataclass, replace
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_b10k as b10k
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, MEAN, NORM, OBS_DIM, ONSET, TICKS

SCHEMA, DESIGN = "B10_SEAL_V1", "NEW_WORLD_REPRESENTATION_BY_DETECTOR"
PRIMARY, SMOKE = b10k.SCOPE, l03.SMOKE_ONLY
KEYS = {
    PRIMARY: b10k.LOCKED_KEYS,
    SMOKE: {NORM: b01.Key(NORM, 3950000, 4), CAL: b01.Key(CAL, 3951000, 40),
            HOLD: b01.Key(HOLD, 3952000, 4), ALT: b01.Key(ALT, 3953000, 2)}}
# Directories of each role in the order of the strata.
NAMES = {NORM: ("norm",), **b03.PAIRS}
VIEWS, DETECTORS = b03.VIEWS, (monitor.MEAN_BANK, kernels.DIAGONAL)
# Design fields taken from B03 unchanged.
SHARED = ("cache_schema", "ia_commit", "radial_cap", "geometry", "clock", "strata", "signs",
          "cal_unit", "risk_equivalence", "anytime_validity")


@dataclass(frozen=True)
class Cohort(b01.Cohort):
    """One B10 cohort: NORM, a null CAL or HOLD, or an ALT MEAN, at the keys of its scope."""
    scope: str = PRIMARY

    def __post_init__(self):
        super().__post_init__()
        if self.role not in KEYS[self.scope] or self.target not in (b01.NO_TARGET, MEAN):
            raise ValueError(f"undeclared B10 cohort {self}")

    @property
    def key(self):
        """Reserved generator keys of this role and scope."""
        return KEYS[self.scope][self.role]


COHORTS = {scope: {name: Cohort(*astuple(b03.COHORTS[name]), scope)
                   for names in NAMES.values() for name in names} for scope in KEYS}


class Study(NamedTuple):
    """One world with its root, its verified publication and the lineage its cohorts must have."""
    scope: str
    world: d0.World
    root: Path
    publication: Path
    tables: dict
    lineage: dict


def world_identity(world):
    """Generator seed, world, initialization and cell of one study."""
    return {"seed": world.seed, "world_id": world.world_id, "init_id": b10k.INIT_ID,
            "cell": world.kind}


def dev_lineage(data, fixed):
    """Source and view identities of the B10-K DEV table, in the form of b03.lineage."""
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    rows = [{name: None if pd.isna(value) else value for name, value in row.items()}
            for row in table.to_dict("records")]
    found = [(row["readout"], row["arm"], row["width"]) for row in rows]
    l12._match("DEV table views", found, list(risk.VIEWS))
    sources = [{name: row[name] for name in b01.SOURCE} for row in rows]
    for (_, arm, _), source in zip(risk.VIEWS, sources):
        l12._match(f"DEV table {arm} source", source, {**sources[0], **fixed})
    names = "readout", "width", "checkpoint_epoch"
    return {"source": sources[0], "views": {
        row["arm"]: {"array": f"{row['arm']}.npy",
                     **{name: row[name] for name in (*names, *l24.DIGESTS[row["readout"]])}}
        for row in rows}}


def open_study(world_id, root, publication, stage_sha256):
    """Study of world 111 or 112, or of the smoke world for None, from its public files alone."""
    if world_id is not None and world_id not in b10k.WORLD_IDS:
        raise ValueError(f"world_id must be one of {b10k.WORLD_IDS}, got {world_id!r}")
    scope = SMOKE if world_id is None else PRIMARY
    number = b10k.SMOKE_PROFILE.world_id if world_id is None else world_id
    world, publication = d0.make_world(e0.SEED, number), Path(publication)
    data = (publication / b10k.STAGE_JSON).read_bytes()
    l12._match("stage sha256", e0._sha256(data), stage_sha256)
    stage, fixed = json.loads(data), world_identity(world)
    expected = {
        "schema": b10k.SCHEMA, "status": b10k.QUALIFIED, "scope": scope,
        **{name: fixed[name] for name in ("seed", "world_id", "init_id")},
        "locked_keys": {role: key._asdict() for role, key in b10k.LOCKED_KEYS.items()},
        "locked_keys_drawn": False}
    for name, value in expected.items():
        l12._match(f"stage {name}", stage.get(name), value)
    l12._match("stage files", sorted(stage["files"]), sorted((b10k.FIT_CSV, b10k.DEV_CSV)))
    files = {name: (publication / name).read_bytes() for name in stage["files"]}
    for name, content in files.items():
        l12._match(f"{name} sha256", e0._sha256(content), stage["files"][name])
    tables = {"stage_sha256": stage_sha256, "files": stage["files"],
              "manifest_sha256": stage["manifest_sha256"], "code_commit": stage["code_commit"]}
    lineage = dev_lineage(files[b10k.DEV_CSV], {
        **fixed, "source_csv_sha256": stage["files"][b10k.FIT_CSV],
        "manifest_sha256": stage["manifest_sha256"]})
    return Study(scope, world, Path(root), publication, tables, lineage)


def rank_level(scope):
    """Level of the strict rank recipe for the CAL bases of one scope."""
    return rank_boundary(np.arange(KEYS[scope][CAL].n_base), b06.ALPHA)[1]


def design(scope):
    """Every fixed choice behind the cutoffs, with the digests of their source files."""
    shared, n_cal = b03.design(), KEYS[scope][CAL].n_base
    files = [Path(part.__file__) for part in (b01, b06, b10k, l12, l24, risk, d0)]
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "scope": scope,
        **{name: shared[name] for name in SHARED}, "views": VIEWS, "detectors": DETECTORS,
        "metrics": {kernels.DIAGONAL: kernels.METRICS[kernels.DIAGONAL]},
        "windows": {name: b03.WINDOWS[name] for name in DETECTORS},
        "policies": b06.POLICIES, "alpha": b06.ALPHA, "n_cal_bases": n_cal,
        "rank": round(rank_level(scope) * (n_cal + 1)),
        "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY",
        "base_order": "ASCENDING_REPLICATE_SHARED_BY_ALL_ARMS", "kl_alt_null": b01.KL,
        "roles": {name: [cohort.role, cohort.stratum, cohort.target, *cohort.key]
                  for name, cohort in COHORTS[scope].items()},
        "sources": {**shared["sources"], **{
            file.name: e0._sha256(file.read_bytes()) for file in (*files, Path(__file__))}}})


def read_manifest(study, name):
    """Manifest of one directory, if it is that declared cohort of this world and publication."""
    cohort, target = COHORTS[study.scope][name], None
    if cohort.target != b01.NO_TARGET:
        target = d0.make_target(study.world, cohort.target, b01.KL)
    manifest, key = json.loads((study.root / name / b01.READY_FILE).read_text()), cohort.key
    if not isinstance(manifest, dict):
        raise ValueError(f"{name} manifest must be a JSON object")
    expected = {
        "schema": b01.SCHEMA, "status": b01.READY, "interface": dict(l24.INTERFACE),
        "role": cohort.role, "stratum": cohort.stratum, "target": cohort.target,
        "kl_alt_null": None if target is None else b01.KL,
        "target_sha256": None if target is None else risk._json_sha256(asdict(target)),
        "generator": {"seed": study.world.seed, "world_id": study.world.world_id,
                      **key._asdict()},
        "base_range": [key.first, key.first + key.n_base], "signs": list(b01.SIGNS),
        "negative": "REFLECTED_OBSERVED_PATH_AFTER_STRATUM",
        "private_scale": 1.0 if cohort.stratum == CLEAN else r0.PRIVATE_SCALE,
        "clock": dict(l12.HORIZON), "axes": ["base", "sign", "tick", "dim"],
        "dtype": np.dtype(np.float64).str, "encode_rows": b01.ENCODE_ROWS,
        "padding": "ZERO_ROWS_DROPPED",
        "shape": [key.n_base, len(b01.SIGNS), TICKS, b01.WIDTH]}
    fields = sorted((*expected, *b06.OWN, "source"))
    l12._match(f"{name} fields", sorted(manifest), fields)
    for field, value in expected.items():
        l12._match(f"{name} {field}", manifest[field], value)
    b01._commit(manifest["code_commit"])
    l12._match(f"{name} view order", list(manifest["views"]), list(VIEWS))
    for part, value in b03.lineage(manifest).items():
        l12._match(f"{name} {part}", value, study.lineage[part])
    digests = [manifest["input_sha256"], manifest["prefix_sha256"], *(
        view.get(field) for view in manifest["views"].values()
        for field in ("codes_sha256", "prefix_codes_sha256"))]
    l12._match(f"{name} digests", all(digests), True)
    return manifest


def read_role(study, role):
    """{directory: manifest} of one role; both regimes share bases, signs and prefix."""
    manifests = {name: read_manifest(study, name) for name in NAMES[role]}
    first, *others = manifests.values()
    for other in others:
        l12._match(f"{role} pair prefix_sha256", other["prefix_sha256"], first["prefix_sha256"])
        for view in VIEWS:
            found = [side["views"][view]["prefix_codes_sha256"] for side in (other, first)]
            l12._match(f"{role} pair {view} prefix_codes_sha256", *found)
    return manifests


def replay(study, manifests):
    """Draw the raw rows of null cohorts again, and raise unless they are the encoded ones."""
    fields = {"input_sha256": TICKS, "prefix_sha256": ONSET}
    for name, manifest in manifests.items():
        cohort, shape = COHORTS[study.scope][name], manifest["shape"][:2]
        digests = {field: b01._stream_digest((*shape, ticks, OBS_DIM))
                   for field, ticks in fields.items()}
        for base in range(*manifest["base_range"]):
            block = b01.draw_base(study.world, cohort, None, base)
            clean = d0.sample_rows(study.world, cohort.role, TICKS, replicate=base)
            path = r0.apply_stratum(clean[None], cohort.stratum, study.world.nonlinear)[0]
            if not np.array_equal(block, np.stack([path, -path])):
                raise ValueError(f"{name} base {base} is not the reflected pair of one path")
            for field, ticks in fields.items():
                digests[field].update(block[:, :ticks].tobytes())
        for field, digest in digests.items():
            l12._match(f"{name} raw {field}", digest.hexdigest(), manifest[field])


def load_role(study, role):
    """{stratum: b02.Cache} of one null role, with replayed raw rows and verified code digests."""
    manifests = read_role(study, role)
    replay(study, manifests)
    return {manifest["stratum"]: b03.open_arrays(study.root, name, manifest)
            for name, manifest in manifests.items()}


def identity(manifest):
    """What the seal records of one cohort."""
    return {**b03.cohort_identity(manifest), "generator": manifest["generator"],
            "versions": manifest["versions"]}


def load_norm(study):
    """({view: DIAGONAL Fit}, sealed fields) from the NORM cohort of this world alone."""
    cache = load_role(study, NORM)[CLEAN]
    fits = b02.fit_views(cache)
    transforms = {view: {
        "geometry": b02.DIAGONAL, "fit_role": fit.role,
        "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL),
        "n_active": int(fit.reference.active.sum()), "n_rows": fit.n_rows,
        "norm_rows_sha256": fit.rows_sha256} for view, fit in fits.items()}
    return fits, b03._plain({"lineage": b03.lineage(cache.manifest),
                             "norm": identity(cache.manifest), "transforms": transforms})


def check_root(study, closed):
    """Raise if this root has a cohort of a closed role, or any cohort of another study."""
    found = {name: role for role, names in NAMES.items() for name in names
             if os.path.lexists(study.root / name)}
    later = [name for name, role in found.items() if role in closed]
    l12._match("list of later cohorts", later, [])
    for name in found:
        read_manifest(study, name)


def scan(fit, codes, read):
    """{detector: (base, sign, ...)} values that read(detector, scores) keeps of every path."""
    parts = {detector: [] for detector in DETECTORS}
    for start in range(0, len(codes), b03.CHUNK):
        paths = b03.map_paths(fit, codes[start:start + b03.CHUNK])
        for detector, kept in parts.items():
            values = read(detector, b03.score(detector, fit, paths))
            kept.append(values.reshape(-1, len(b01.SIGNS), *values.shape[1:]))
    return {detector: np.concatenate(kept) for detector, kept in parts.items()}


def make_seal(study):
    """Content and digest of the seal, from NORM and both CAL regimes of this world only."""
    check_root(study, (HOLD, ALT))
    fits, fields = load_norm(study)
    cal, composites = load_role(study, CAL), {}
    bases = np.arange(*cal[CLEAN].manifest["base_range"])
    for view in VIEWS:
        # The only scoring pass: every cutoff of this view reads these maxima.
        found = {stratum: scan(fits[view], cache.arrays[view], b03._maxima)
                 for stratum, cache in cal.items()}
        for detector in DETECTORS:
            maxima = {stratum: values[detector] for stratum, values in found.items()}
            composites[view, detector] = b06.calibrate(maxima, bases)
    body = b03._plain({
        "design": design(study.scope), "world": world_identity(study.world),
        "tables": study.tables, **fields,
        "cal": {stratum: identity(cache.manifest) for stratum, cache in cal.items()},
        "cuts": b06.threshold_rows(composites)})
    return {**body, "seal_sha256": risk._json_sha256(body)}


def read_seal(path, study, published=None):
    """b03.Sealed of an intact seal of this world and publication, with the choices of this code.

    Its cuts are {(view, detector, policy, regime): Threshold}, with regime None for COMPOSITE.
    published is the digest of the external record, which HOLD requires.
    """
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("seal must be a JSON object")
    digest = body.pop("seal_sha256", None)
    l12._match("seal sha256", risk._json_sha256(body), digest)
    if published is not None:
        l12._match("published seal sha256", digest, published)
    bound = {"world": world_identity(study.world), "tables": study.tables,
             "lineage": study.lineage}
    for name, value in bound.items():
        l12._match(f"seal {name}", body.get(name), value)
    expected, found = design(study.scope), body.get("design") or {}
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"seal {name}", found.get(name), expected.get(name))
    composites = {}
    for row in body["cuts"]:
        if row["policy"] == b06.COMPOSITE:
            cut = monitor.Threshold(**{**row["cut"], "binding": tuple(row["cut"]["binding"])})
            level = max(cut.stratum_boundaries.values())
            binding = tuple(stratum for stratum in b01.STRATA
                            if cut.stratum_boundaries[stratum] == level)
            fixed = replace(cut, boundary=level, binding=binding, alpha=b06.ALPHA,
                            rank_level=rank_level(study.scope), ticks=TICKS,
                            n_base=KEYS[study.scope][CAL].n_base)
            l12._match(f"seal {row['view']} {row['detector']} composite", cut, fixed)
            composites[row["view"], row["detector"]] = cut
    l12._match("seal arms", list(composites), list(product(VIEWS, DETECTORS)))
    l12._match("seal cuts", body["cuts"], b06.threshold_rows(composites))
    cuts = {(*arm, *place): cut for arm, composite in composites.items()
            for place, cut in b06.policies(composite).items()}
    return b03.Sealed(digest, body, cuts)


def verify_seal(path, study, published=None):
    """(b03.Sealed, {view: Fit}) if NORM, every transform and the CAL manifests are as sealed."""
    sealed = read_seal(path, study, published)
    fits, fields = load_norm(study)
    cal = read_role(study, CAL).values()
    fields["cal"] = b03._plain({found["stratum"]: identity(found) for found in cal})
    for name, value in fields.items():
        l12._match(f"sealed {name}", sealed.body.get(name), value)
    return sealed, fits


def authorize(study, name, seal=None, published=None):
    """Raise unless the role of a new cohort is open; no private state is loaded before this."""
    role = COHORTS[study.scope][name].role
    if role == ALT:
        raise ValueError("ALT is closed until B10-R2 verifies the published HOLD artifact")
    if role == HOLD:
        if seal is None or published is None:
            raise ValueError("HOLD needs the CAL seal and its published digest")
        check_root(study, (ALT,))
        verify_seal(seal, study, published)
        return
    if seal is not None or published is not None:
        raise ValueError("NORM and CAL must precede the seal")
    check_root(study, (HOLD, ALT))


def write_cache(study, name, *, checkpoint_dir, device, code_commit):
    """Write one authorized cohort with the B01 writer, if the private states have the lineage."""
    views = b10k.load_frozen(
        None if study.scope == SMOKE else study.world.world_id, study.publication, checkpoint_dir,
        stage_sha256=study.tables["stage_sha256"], device=device)
    source, identities = b01._lineage(views, study.world)
    arrays = {arm: {"array": f"{arm}.npy", **fields} for arm, fields in identities.items()}
    for part, value in (("source", source), ("views", arrays)):
        l12._match(f"{name} {part}", value, study.lineage[part])
    return b01.write_cohort(views, COHORTS[study.scope][name], study.root / name,
                            world=study.world, code_commit=code_commit)


def report(sealed):
    """Print the regime cutoffs and the composite of every arm, then the digest of the seal."""
    for view, detector in product(VIEWS, DETECTORS):
        cut = sealed.cuts[view, detector, b06.COMPOSITE, None]
        known = " ".join(f"{stratum}={value:.6g}"
                         for stratum, value in cut.stratum_boundaries.items())
        print(f"{view} {detector} {known} composite={cut.boundary:.6g} "
              f"binding={'+'.join(cut.binding)}")
    fixed, world = sealed.body["design"], sealed.body["world"]
    print(f"{fixed['scope']} world_id={world['world_id']} alpha={fixed['alpha']} "
          f"rank={fixed['rank']} n_cal_bases={fixed['n_cal_bases']} cutoffs={len(sealed.cuts)} "
          f"seal_sha256={sealed.sha256}")


def _digest(value):
    """The value, if it is a lowercase SHA-256 hex digest."""
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("must be 64 lowercase hex digits")
    return value


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B10-R1 cohorts and CAL seal of one new world")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("cache", "seal", "verify"):
        options = stages.add_parser(stage)
        world = options.add_mutually_exclusive_group(required=True)
        world.add_argument("--world-id", type=int, choices=b10k.WORLD_IDS)
        world.add_argument("--smoke", action="store_true", help="few bases of the smoke world")
        options.add_argument("--publication-dir", type=Path, required=True,
                             help="reviewed B10-K directory of this world")
        options.add_argument("--stage-sha256", type=_digest, required=True,
                             help="reviewed digest of its stage.json")
        options.add_argument("--cache-root", type=Path, required=True,
                             help="existing local directory for the cohorts of this world")
        if stage == "seal":
            options.add_argument("--output", type=Path, required=True, help="new seal file")
            continue
        options.add_argument("--seal", type=Path, required=stage == "verify",
                             help="CAL seal of this world, required for HOLD")
        options.add_argument("--seal-sha256", type=_digest, required=stage == "verify",
                             help="seal_sha256 of the published record, required for HOLD")
        if stage == "cache":
            options.add_argument("--cohort", choices=tuple(COHORTS[PRIMARY]), required=True)
            options.add_argument("--checkpoint-dir", type=Path, required=True,
                                 help="private B10-K directory of this world")
            options.add_argument("--device", required=True, help="cuda:0, or cpu with --smoke")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.stage != "verify":
        e0._check_new(args.output if args.stage == "seal" else args.cache_root / args.cohort)
    study = open_study(args.world_id, args.cache_root, args.publication_dir, args.stage_sha256)
    if args.stage == "cache":
        authorize(study, args.cohort, args.seal, args.seal_sha256)
        manifest = write_cache(study, args.cohort, checkpoint_dir=args.checkpoint_dir,
                               device=args.device, code_commit=args.code_commit)
        print(f"{study.scope} world_id={study.world.world_id} {args.cohort} "
              f"bytes={b06.cache_bytes(COHORTS[study.scope][args.cohort])} "
              f"input_sha256={manifest['input_sha256']}")
    else:
        if args.stage == "seal":
            b03.write_seal(make_seal(study), args.output)
            path, published = args.output, None
        else:
            path, published = args.seal, args.seal_sha256
        report(verify_seal(path, study, published)[0])
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
