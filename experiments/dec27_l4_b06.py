"""B06-K fresh cohorts and one seal of known-regime and composite cutoffs.

CLI: python -m experiments.dec27_l4_b06 STAGE --norm-root DIR [...]
    cache   --cache-root DIR --cohort NAME --source-csv CSV --checkpoint-dir DIR
            --device cuda:0 --code-commit SHA [--seal JSON]: one new cohort directory
    seal    --cache-root DIR --output JSON: both policies from one scoring of CAL, on the CPU
    verify  --seal JSON: check a seal against this code and NORM
Exit status is 0 for a complete stage. Any mismatch raises. Nothing is trained or overwritten.

Roots: --norm-root is the B03 cache root, of which only the norm directory is read. --cache-root
is a separate local directory for B06 cohorts. B01 loads the views, draws, encodes and writes.

Order: CAL, then the seal, then HOLD, which needs the verified seal. A seal is refused once a
final cohort exists under its cache root. ALT is reserved but closed here: B06-R must first check
the complete HOLD result of the seal. The seal pins this file, so B06-R needs its own module.

Views: all four frozen B03 views, in the B03 order. None is chosen from a result.

Policies: each CAL base keeps one maximum over windows, ticks and then both signs. The strict
rank recipe of B03 gives one cutoff per regime. KNOWN_REGIME uses the cutoff of the declared
regime, a diagnostic privilege that a deployed detector lacks. COMPOSITE uses the larger cutoff
and takes no regime. Both read the same maxima, so each detector scores a CAL path once.

Reading: one world, conditional on the fits and CAL. rank_level is the nominal bound on the
probability that either sign of a base alarms within 375 ticks, for bases exchangeable with CAL.
Equal nominal levels do not make two attained risks equal.
"""
import argparse
import json
import time
from collections import Counter
from dataclasses import asdict, astuple, dataclass, replace
from itertools import product
from pathlib import Path

import numpy as np

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, MEAN, TICKS
from experiments.masked_night_reconstruction import JEPA

SCHEMA, DESIGN = "B06_SEAL_V1", "KNOWN_REGIME_VERSUS_COMPOSITE"
KNOWN, COMPOSITE = "KNOWN_REGIME", "COMPOSITE"
POLICIES = {KNOWN: "DECLARED_REGIME_AS_DIAGNOSTIC_PRIVILEGE", COMPOSITE: "NO_REGIME_INPUT"}
ALPHA, VIEWS = 0.05, b03.VIEWS
KEYS = {CAL: b01.Key(CAL, 3600000, 2048), HOLD: b01.Key(HOLD, 3610000, 4096),
        ALT: b01.Key(ALT, 3620000, 256)}
# Design fields taken from B03 unchanged.
SHARED = ("cache_schema", "ia_commit", "radial_cap", "metrics", "windows", "geometry", "clock",
          "strata", "signs", "cal_unit", "risk_equivalence", "anytime_validity")
# Manifest fields that are not compared with NORM as a whole.
OWN = ("code_commit", "input_sha256", "prefix_sha256", "views", "versions")


@dataclass(frozen=True)
class Cohort(b01.Cohort):
    """One B06 cohort: a null CAL or HOLD, or an ALT MEAN, at the fresh keys of its role."""

    def __post_init__(self):
        super().__post_init__()
        if self.role not in KEYS or self.target not in (b01.NO_TARGET, MEAN):
            raise ValueError(f"undeclared B06 cohort {self}")

    @property
    def key(self):
        """Reserved B06 generator keys."""
        return KEYS[self.role]


COHORTS = {name: Cohort(*astuple(b03.COHORTS[name]))
           for pair in b03.PAIRS.values() for name in pair}


def cache_bytes(cohort):
    """Size of the four float64 code arrays of one cohort."""
    return cohort.key.n_base * len(b01.SIGNS) * TICKS * b01.WIDTH * 8 * len(b03.VIEWS)


def design():
    """Every fixed choice behind the cutoffs, with the digests of their source files."""
    shared = b03.design()
    files = [Path(module.__file__) for module in (b01, l24, d0)] + [Path(__file__)]
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, **{name: shared[name] for name in SHARED},
        "views": VIEWS, "policies": POLICIES, "alpha": ALPHA, "kl_alt_null": b01.KL,
        "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY",
        "roles": {name: [*asdict(cohort).values(), *cohort.key]
                  for name, cohort in COHORTS.items()},
        "cache_bytes": sum(map(cache_bytes, COHORTS.values())),
        "sources": {**shared["sources"],
                    **{file.name: e0._sha256(file.read_bytes()) for file in files}}})


def read_manifest(root, name, norm):
    """Manifest of one B06 directory, if it is that declared cohort in the lineage of NORM.

    norm is the checked NORM manifest. The B01 writer gives every cohort the same fields, so all
    but OWN must equal those of NORM after the role, keys, regime and target are replaced.
    """
    cohort, key, target = COHORTS[name], COHORTS[name].key, None
    if cohort.target != b01.NO_TARGET:
        world = d0.make_world(e0.SEED, b01.UNIT.world_id)
        target = d0.make_target(world, cohort.target, b01.KL)
    manifest = json.loads((Path(root) / name / b01.READY_FILE).read_text())
    if not isinstance(manifest, dict):
        raise ValueError(f"{name} manifest must be a JSON object")
    l12._match(f"{name} fields", sorted(manifest), sorted(norm))
    expected = {
        **{field: value for field, value in norm.items() if field not in OWN}, **asdict(cohort),
        "kl_alt_null": None if target is None else b01.KL,
        "target_sha256": None if target is None else risk._json_sha256(asdict(target)),
        "generator": {**norm["generator"], **key._asdict()},
        "base_range": [key.first, key.first + key.n_base],
        "private_scale": 1.0 if cohort.stratum == CLEAN else r0.PRIVATE_SCALE,
        "shape": [key.n_base, *norm["shape"][1:]]}
    for field, value in expected.items():
        l12._match(f"{name} {field}", manifest[field], value)
    b01._commit(manifest["code_commit"])
    l12._match(f"{name} view order", list(manifest["views"]), list(norm["views"]))
    identities = [b03.lineage(found)["views"] for found in (manifest, norm)]
    l12._match(f"{name} views", *identities)
    digests = [manifest["input_sha256"], manifest["prefix_sha256"], *(
        view.get(field) for view in manifest["views"].values()
        for field in ("codes_sha256", "prefix_codes_sha256"))]
    l12._match(f"{name} digests", all(digests), True)
    return manifest


def load_pair(root, role, norm):
    """{stratum: b02.Cache} of both conditions of one role, on the same bases, signs and prefix."""
    manifests = {name: read_manifest(root, name, norm) for name in b03.PAIRS[role]}
    clean, scaled = manifests.values()
    l12._match(f"{role} pair prefix_sha256", scaled["prefix_sha256"], clean["prefix_sha256"])
    for arm in b03.VIEWS:
        found = [side["views"][arm]["prefix_codes_sha256"] for side in (scaled, clean)]
        l12._match(f"{role} pair {arm} prefix_codes_sha256", *found)
    return {stratum: b03.open_arrays(root, name, manifest)
            for stratum, (name, manifest) in zip(b01.STRATA, manifests.items())}


def calibrate(maxima, bases):
    """Composite Threshold from {stratum: (base, sign) CAL path maxima}, one maximum per base."""
    reduced = {stratum: values.max(axis=1) for stratum, values in maxima.items()}
    return monitor.calibrate(reduced, bases, role=CAL, alpha=ALPHA)


def policies(composite):
    """{(policy, regime): Threshold} of both policies, with regime None for COMPOSITE."""
    known = {(KNOWN, stratum): replace(
        composite, boundary=boundary, binding=(stratum,), stratum_boundaries={stratum: boundary})
        for stratum, boundary in composite.stratum_boundaries.items()}
    return {**known, (COMPOSITE, None): composite}


def threshold_rows(composites):
    """Seal rows of both policies from {(view, detector): composite Threshold}."""
    return b03._plain([
        {"view": view, "detector": detector, "policy": policy, "regime": regime,
         "rank": round(cut.rank_level * (cut.n_base + 1)), "cut": asdict(cut)}
        for (view, detector), composite in composites.items()
        for (policy, regime), cut in policies(composite).items()])


def make_seal(root, norm_root):
    """Content and digest of the seal, from NORM and both CAL conditions only."""
    final = [name for role in (HOLD, ALT) for name in b03.PAIRS[role]
             if (Path(root) / name).exists()]
    l12._match("list of final cohorts before the seal", final, [])
    fits, fields = b03.load_norm(norm_root)
    pair = load_pair(root, CAL, b03.read_manifest(norm_root, "norm"))
    bases, composites = np.arange(*pair[CLEAN].manifest["base_range"]), {}
    for view in VIEWS:
        # The only scoring pass: both policies read these maxima.
        found = {stratum: b03.scan(fits[view], cache.arrays[view], b03._maxima)
                 for stratum, cache in pair.items()}
        for detector in b03.DETECTORS:
            maxima = {stratum: values[detector] for stratum, values in found.items()}
            composites[view, detector] = calibrate(maxima, bases)
    cal = {stratum: {**b03.cohort_identity(cache.manifest), "versions": cache.manifest["versions"]}
           for stratum, cache in pair.items()}
    body = b03._plain({"design": design(), **fields, "cal": cal,
                       "cuts": threshold_rows(composites)})
    return {**body, "seal_sha256": risk._json_sha256(body)}


def read_seal(path):
    """b03.Sealed of an intact seal whose every choice is the one of this code.

    Its cuts are {(view, detector, policy, regime): Threshold}, with regime None for COMPOSITE.
    """
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("seal must be a JSON object")
    digest = body.pop("seal_sha256", None)
    l12._match("seal sha256", risk._json_sha256(body), digest)
    expected, found = design(), body.get("design") or {}
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"seal {name}", found.get(name), expected.get(name))
    key = KEYS[CAL]
    sides = [[side[name] for name in ("role", "stratum", "base_range")]
             for side in body["cal"].values()]
    bases = [key.first, key.first + key.n_base]
    l12._match("seal CAL cohorts", sides, [[CAL, stratum, bases] for stratum in b01.STRATA])
    composites = {}
    for row in body["cuts"]:
        if row["policy"] == COMPOSITE:
            cut = monitor.Threshold(**{**row["cut"], "binding": tuple(row["cut"]["binding"])})
            level = max(cut.stratum_boundaries.values())
            binding = tuple(stratum for stratum in b01.STRATA
                            if cut.stratum_boundaries[stratum] == level)
            fixed = replace(cut, boundary=level, binding=binding, alpha=ALPHA,
                            n_base=key.n_base, ticks=TICKS)
            l12._match(f"seal {row['view']} {row['detector']} composite", cut, fixed)
            composites[row["view"], row["detector"]] = cut
    l12._match("seal arms", list(composites), list(product(VIEWS, b03.DETECTORS)))
    l12._match("seal policies", body["cuts"], threshold_rows(composites))
    cuts = {(*arm, *place): cut for arm, composite in composites.items()
            for place, cut in policies(composite).items()}
    return b03.Sealed(digest, body, cuts)


def verify_seal(path, norm_root):
    """(b03.Sealed, {view: Fit}) if the seal is intact and NORM still gives its transforms."""
    sealed = read_seal(path)
    return sealed, b03.refit(norm_root, sealed)


def authorize(name, norm_root, seal):
    """Lineage that a new cohort must have, if its role is open: CAL, or HOLD with its seal."""
    role = COHORTS[name].role
    if role == ALT:
        raise ValueError("ALT is closed until B06-R checks the complete HOLD result of the seal")
    if (role == HOLD) != (seal is not None):
        raise ValueError("HOLD needs the B06 seal, and CAL must precede it")
    if role == HOLD:
        return verify_seal(seal, norm_root)[0].body["lineage"]
    return b03.load_norm(norm_root)[1]["lineage"]


def write_cache(root, name, lineage, *, source_csv, checkpoint_dir, device, code_commit):
    """Write one authorized cohort with the B01 writer, if the loaded views have the lineage."""
    views = l24.load_views(source_csv, checkpoint_dir, device=device)
    l12._match("init_id", views[JEPA].fields["init_id"], b01.UNIT.init_id)
    world = d0.make_world(e0.SEED, b01.UNIT.world_id)
    source, identities = b01._lineage(views, world)
    arrays = {arm: {"array": f"{arm}.npy", **fields} for arm, fields in identities.items()}
    for part, value in b03._plain({"source": source, "views": arrays}).items():
        l12._match(f"{name} {part}", value, lineage[part])
    return b01.write_cohort(views, COHORTS[name], Path(root) / name, world=world,
                            code_commit=code_commit)


def report(sealed):
    """Print both cutoffs of every arm and how often each regime binds."""
    binding = Counter()
    for view, detector in product(VIEWS, b03.DETECTORS):
        cut = sealed.cuts[view, detector, COMPOSITE, None]
        binding["+".join(cut.binding)] += 1
        known = " ".join(f"{stratum}={value:.6g}"
                         for stratum, value in cut.stratum_boundaries.items())
        print(f"{view} {detector} {known} composite={cut.boundary:.6g} "
              f"rank_level={cut.rank_level:.5f} binding={'+'.join(cut.binding)}")
    print(f"binding_counts={dict(binding)} seal_sha256={sealed.sha256}")


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B06 cohorts and two-policy calibration seal")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("cache", "seal", "verify"):
        options = stages.add_parser(stage)
        options.add_argument("--norm-root", type=Path, required=True,
                             help="B03 cache root with the norm directory")
        if stage != "verify":
            options.add_argument("--cache-root", type=Path, required=True,
                                 help="existing local directory of the B06 cohorts")
        if stage != "seal":
            options.add_argument("--seal", type=Path, required=stage == "verify",
                                 help="B06 seal, required for HOLD")
        else:
            options.add_argument("--output", type=Path, required=True, help="new seal file")
        if stage == "cache":
            options.add_argument("--cohort", choices=tuple(COHORTS), required=True)
            options.add_argument("--source-csv", type=Path, required=True, help="L05 table")
            options.add_argument("--checkpoint-dir", type=Path, required=True,
                                 help="private L13 directory")
            options.add_argument("--device", required=True, help="cuda:0")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.stage != "verify" and args.cache_root.resolve() == args.norm_root.resolve():
        parser.error("--cache-root must differ from the B03 root")
    if args.stage == "cache":
        e0._check_new(args.cache_root / args.cohort)
        lineage = authorize(args.cohort, args.norm_root, args.seal)
        manifest = write_cache(
            args.cache_root, args.cohort, lineage, source_csv=args.source_csv,
            checkpoint_dir=args.checkpoint_dir, device=args.device, code_commit=args.code_commit)
        print(f"{args.cohort} shape={manifest['shape']} "
              f"bytes={cache_bytes(COHORTS[args.cohort])} input_sha256={manifest['input_sha256']}")
    else:
        path = args.seal if args.stage == "verify" else args.output
        if args.stage == "seal":
            e0._check_new(path)
            b03.write_seal(make_seal(args.cache_root, args.norm_root), path)
        report(verify_seal(path, args.norm_root)[0])
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
