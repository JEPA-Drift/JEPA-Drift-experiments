"""B-PARITY-2-K: fresh paired cohorts and one CAL seal of raw and odd arms at two endpoints.

CLI: python -m experiments.dec27_l4_parity_control STAGE --lineage-root DIR --cache-root DIR
    cache   --cohort NAME --source-csv CSV --checkpoint-dir DIR --device cuda:0 --code-commit SHA
            [--seal JSON --seal-sha256 HEX]: one new cohort directory, encoded on the GPU
    seal    --output JSON: NORM transforms and all CAL cutoffs, on the CPU
    verify  --seal JSON [--seal-sha256 HEX]: check a seal against code and caches, on the CPU
Each stage takes --smoke for the few bases of the SMOKE_ONLY keys, in a cache root of their own.
Exit status is 0 for a complete stage. Any mismatch raises. Nothing is trained or overwritten.

Roots: --lineage-root is the B03 cache root. Only its norm/READY.json is read, as the identity of
the frozen encoders, and no historical code or moment. --cache-root is a new local directory for
the cohorts of this study. B01 loads the views, draws, encodes and writes their four arrays.

Order: NORM and CAL, then the seal, then HOLD, which needs the seal and its published digest.
NORM, CAL and a seal are refused once a final cohort exists. ALT is reserved but closed here:
B-PARITY-2-R opens it after it verifies the exact published HOLD artifact. The seal pins this
file, so that phase needs its own module.

Arms: raw and odd codes of the four views at width 8, and raw PCA4, the first four columns of the
PCA8 codes and so the first four directions of its frozen basis. An odd pair is (g(x) - g(-x)) / 2
and its negative. Derived codes exist in bounded chunks only. There is no JEPA4 arm, as no
readout of width 4 was verified.

Transforms: fitted on the fresh NORM only. Raw arms have the historical center, scale and active
columns. Odd arms have the same scale rule and a center of exactly zero. That zero is known from
the reflection symmetry of the synthetic null and the odd arithmetic, and is not an estimate. A
separate control covers an estimated center. Every column of an arm must be active.

Endpoints: BASE_ANY reads the maximum of both signs of a base, ORIENTATION_PLUS the sign +1 in
column 0, fixed in advance for every arm. One scoring pass feeds both. Each has its own strict
rank cutoff per regime, and its composite is the larger one. KNOWN_REGIME uses the declared
regime, a privilege that a deployed detector lacks. Equal cutoffs of both endpoints stay two
rows. The unit is the base, so 512 CAL bases with 1,024 signed paths give 512 ranked values.

Reading: one world, conditional on the fits and CAL. Equal nominal levels do not make two attained
risks equal, and an odd code costs two encoder passes. Targets reach the B01 writer and the ALT
manifest check only, never a fit, a score or a cutoff.
"""
import argparse
import json
import re
import time
from dataclasses import asdict, astuple, dataclass, replace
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
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_parity as parity
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, MEAN, NORM, OBS_DIM, ONSET, TICKS
from experiments.masked_night_reconstruction import JEPA
from experiments.masked_night_train import COMPLETE

SCHEMA, DESIGN = "B_PARITY_2_SEAL_V1", "RAW_VERSUS_ODD_AT_TWO_ENDPOINTS"
PRIMARY, SMOKE = "PRIMARY", "SMOKE_ONLY"
KEYS = {
    PRIMARY: {NORM: b01.Key(NORM, 3800000, 32), CAL: b01.Key(CAL, 3810000, 512),
              HOLD: b01.Key(HOLD, 3820000, 1024), ALT: b01.Key(ALT, 3830000, 128)},
    SMOKE: {NORM: b01.Key(NORM, 3809000, 4), CAL: b01.Key(CAL, 3819000, 40),
            HOLD: b01.Key(HOLD, 3829000, 4), ALT: b01.Key(ALT, 3839000, 2)}}
# Directories of each role in the order of the strata.
NAMES = {NORM: ("norm",), **b03.PAIRS}
RAW, ODD, PCA = parity.RAW, parity.ODD, risk.PCA
BASE_ANY, PLUS = "BASE_ANY", "ORIENTATION_PLUS"
ENDPOINTS = {BASE_ANY: "BASE_MAXIMUM_OVER_WINDOWS_TICKS_AND_BOTH_SIGNS",
             PLUS: "BASE_MAXIMUM_OVER_WINDOWS_AND_TICKS_OF_SIGN_COLUMN_0"}
CENTERS = {RAW: "NORM_MEAN", ODD: "KNOWN_ZERO_FROM_SYNTHETIC_SYMMETRY_AND_ODD_ARITHMETIC"}
ALPHA, REFLECTION_RTOL = b06.ALPHA, 1e-9
# Design fields taken from B03 unchanged.
SHARED = ("cache_schema", "ia_commit", "radial_cap", "geometry", "clock", "strata", "signs",
          "risk_equivalence", "anytime_validity")


class Arm(NamedTuple):
    """Codes of one arm: a frozen view, RAW or ODD, and the number of leading columns."""
    view: str
    component: str
    width: int


ARMS = {f"{part}_{view}{b01.WIDTH}": Arm(view, part, b01.WIDTH)
        for part, view in product((RAW, ODD), b03.VIEWS)}
ARMS["RAW_PCA4"] = Arm(PCA, RAW, 4)


@dataclass(frozen=True)
class Cohort(b01.Cohort):
    """One cohort of this study: NORM, a null CAL or HOLD, or an ALT MEAN, at its fresh keys."""
    profile: str = PRIMARY

    def __post_init__(self):
        super().__post_init__()
        if self.role not in KEYS[self.profile] or self.target not in (b01.NO_TARGET, MEAN):
            raise ValueError(f"undeclared B-PARITY-2 cohort {self}")

    @property
    def key(self):
        """Reserved generator keys of this role and profile."""
        return KEYS[self.profile][self.role]


COHORTS = {profile: {name: Cohort(*astuple(b03.COHORTS[name]), profile)
                     for names in NAMES.values() for name in names} for profile in KEYS}


def _world():
    return d0.make_world(e0.SEED, b01.UNIT.world_id)


def rank_level(profile):
    """Level of the strict rank recipe for the CAL bases of one profile."""
    return rank_boundary(np.arange(KEYS[profile][CAL].n_base), ALPHA)[1]


def design(profile):
    """Every fixed choice behind the cutoffs, with the digests of their source files."""
    shared, n_cal = b03.design(), KEYS[profile][CAL].n_base
    files = [Path(part.__file__) for part in (b01, l12, l24, risk, d0, b06, parity)]
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "profile": profile,
        **{name: shared[name] for name in SHARED}, "detector": kernels.DIAGONAL,
        "metric": kernels.METRICS[kernels.DIAGONAL], "windows": kernels.WINDOWS,
        "arms": {name: arm._asdict() for name, arm in ARMS.items()}, "centers": CENTERS,
        "jepa4": "ABSENT_NO_VERIFIED_READOUT", "estimated_center": "DEFERRED_TO_SEPARATE_CONTROL",
        "endpoints": ENDPOINTS, "policies": b06.POLICIES, "alpha": ALPHA,
        "rank": round(rank_level(profile) * (n_cal + 1)), "n_cal_bases": n_cal,
        "n_cal_signed_paths": n_cal * len(b01.SIGNS),
        "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY",
        "margin": "BASE_MAXIMUM_OF_ENDPOINT_MINUS_BOUNDARY_ALARM_IF_POSITIVE",
        "inflation": "BOUNDARY_OVER_CLEAN_BOUNDARY_OF_THE_SAME_ARM_AND_ENDPOINT",
        "reflection_rtol": REFLECTION_RTOL, "kl_alt_null": b01.KL,
        "roles": {name: [cohort.role, cohort.stratum, cohort.target, *cohort.key]
                  for name, cohort in COHORTS[profile].items()},
        "cache_bytes": sum(map(b06.cache_bytes, COHORTS[profile].values())),
        "sources": {**shared["sources"], **{
            file.name: e0._sha256(file.read_bytes()) for file in (*files, Path(__file__))}}})


def read_manifest(root, name, profile, reference):
    """Manifest of one directory, if it is that declared cohort in the lineage of B03.

    reference is the checked B03 NORM manifest. The B01 writer gives every cohort the same fields,
    so all but b06.OWN must equal it after the role, keys, regime and target are replaced.
    """
    cohort, key, target = COHORTS[profile][name], COHORTS[profile][name].key, None
    if cohort.target != b01.NO_TARGET:
        target = d0.make_target(_world(), cohort.target, b01.KL)
    manifest = json.loads((Path(root) / name / b01.READY_FILE).read_text())
    if not isinstance(manifest, dict):
        raise ValueError(f"{name} manifest must be a JSON object")
    l12._match(f"{name} fields", sorted(manifest), sorted(reference))
    expected = {
        **{field: value for field, value in reference.items() if field not in b06.OWN},
        "role": cohort.role, "stratum": cohort.stratum, "target": cohort.target,
        "kl_alt_null": None if target is None else b01.KL,
        "target_sha256": None if target is None else risk._json_sha256(asdict(target)),
        "generator": {**reference["generator"], **key._asdict()},
        "base_range": [key.first, key.first + key.n_base],
        "private_scale": 1.0 if cohort.stratum == CLEAN else r0.PRIVATE_SCALE,
        "shape": [key.n_base, *reference["shape"][1:]]}
    for field, value in expected.items():
        l12._match(f"{name} {field}", manifest[field], value)
    b01._commit(manifest["code_commit"])
    l12._match(f"{name} view order", list(manifest["views"]), list(reference["views"]))
    identities = [b03.lineage(found)["views"] for found in (manifest, reference)]
    l12._match(f"{name} views", *identities)
    digests = [manifest["input_sha256"], manifest["prefix_sha256"], *(
        view.get(field) for view in manifest["views"].values()
        for field in ("codes_sha256", "prefix_codes_sha256"))]
    l12._match(f"{name} digests", all(digests), True)
    return manifest


def read_role(root, role, profile, reference):
    """{directory: manifest} of one role; both regimes share bases, signs and prefix."""
    manifests = {name: read_manifest(root, name, profile, reference) for name in NAMES[role]}
    first, *others = manifests.values()
    for other in others:
        l12._match(f"{role} pair prefix_sha256", other["prefix_sha256"], first["prefix_sha256"])
        for view in b03.VIEWS:
            found = [side["views"][view]["prefix_codes_sha256"] for side in (other, first)]
            l12._match(f"{role} pair {view} prefix_codes_sha256", *found)
    return manifests


def load_role(root, role, profile, reference):
    """{stratum: b02.Cache} of one role, with verified digests and finite codes."""
    manifests = read_role(root, role, profile, reference)
    caches = {manifest["stratum"]: b03.open_arrays(root, name, manifest)
              for name, manifest in manifests.items()}
    parity.check_finite(caches.values())
    return caches


def replay(profile, caches):
    """Draw the raw rows of one null role again, and raise unless they are the encoded ones.

    Each base must hold one path x in every regime, changed by the stratum only, and then -x.
    """
    world, fields = _world(), {"input_sha256": TICKS, "prefix_sha256": ONSET}
    cohorts = {stratum: Cohort(*(cache.manifest[name] for name in ("role", "stratum", "target")),
                               profile) for stratum, cache in caches.items()}
    key = cohorts[CLEAN].key
    digests = {(stratum, field): b01._stream_digest(
        (key.n_base, len(b01.SIGNS), ticks, OBS_DIM))
        for stratum, (field, ticks) in product(caches, fields.items())}
    for base in range(key.first, key.first + key.n_base):
        clean = b01.draw_base(world, cohorts[CLEAN], None, base)[:1]
        for stratum, cohort in cohorts.items():
            block = b01.draw_base(world, cohort, None, base)
            path = r0.apply_stratum(clean, stratum, world.nonlinear)[0]
            if not (np.array_equal(block[0], path) and np.array_equal(block[1], -path)):
                raise ValueError(f"base {base} {stratum} is not the reflected pair of one path")
            for field, ticks in fields.items():
                digests[stratum, field].update(block[:, :ticks].tobytes())
    for (stratum, field), digest in digests.items():
        l12._match(f"{stratum} raw {field}", digest.hexdigest(), caches[stratum].manifest[field])


def leading(name, codes):
    """Stored paired codes of the view of one arm, cut to its leading columns."""
    codes = np.asarray(codes)
    if codes.ndim != 4 or codes.shape[1::2] != (len(b01.SIGNS), b01.WIDTH):
        raise ValueError(f"{name} needs (base, 2, tick, {b01.WIDTH}) codes, got {codes.shape}")
    return codes[..., :ARMS[name].width]


def arm_codes(name, codes):
    """Codes (base, sign, tick, width) of one arm from the stored codes of its view."""
    return parity.components(leading(name, codes))[ARMS[name].component]


def fit_arm(name, codes):
    """b02.Fit of one arm from the NORM codes of its view; a constant column raises."""
    component = ARMS[name].component
    fit = parity.fit_parts(leading(name, codes))[component]
    if fit.status != COMPLETE or not fit.reference.active.all():
        raise ValueError(f"{name} has a constant column in NORM")
    if component == ODD and fit.reference.center.any():
        raise ValueError(f"{name} must have a center of exactly zero")
    return fit


def scan(name, fit, codes):
    """((base, sign) path maxima, sign witness) of one arm, from one pass of the B03 kernel.

    The witness is the largest score difference between x and -x at any tick. For an odd arm the
    mapped codes must be exact negatives, and their scores equal up to REFLECTION_RTOL.
    """
    odd, parts, gap, largest = ARMS[name].component == ODD, [], 0.0, 0.0
    for start in range(0, len(codes), b03.CHUNK):
        paths = b03.map_paths(fit, arm_codes(name, codes[start:start + b03.CHUNK]))
        if not np.isfinite(paths).all():
            raise ValueError(f"{name} codes must be finite")
        if odd and not np.array_equal(paths[1::2], -paths[::2]):
            raise ValueError(f"{name} mapped codes are not exact negatives")
        scores = b03.score(kernels.DIAGONAL, fit, paths)
        if not np.isfinite(scores).all():
            raise ValueError(f"{name} scores must be finite")
        gap = max(gap, float(np.abs(scores[::2] - scores[1::2]).max()))
        largest = max(largest, float(scores.max()))
        parts.append(scores.max(axis=1).reshape(-1, len(b01.SIGNS)))
    if odd and not gap <= REFLECTION_RTOL * largest:
        raise ValueError(f"{name} scores differ between signs by {gap:.3g}")
    return np.concatenate(parts), {"largest_sign_gap": gap, "largest_score": largest}


def calibrate(maxima, bases):
    """{endpoint: composite Threshold} from {stratum: (base, sign) CAL maxima} of one arm.

    Each endpoint ranks one value per base in each regime and then takes its own larger cutoff.
    """
    readings = {BASE_ANY: lambda values: values.max(axis=1), PLUS: lambda values: values[:, 0]}
    cuts = {endpoint: monitor.calibrate(
        {stratum: read(values) for stratum, values in maxima.items()}, bases, role=CAL,
        alpha=ALPHA) for endpoint, read in readings.items()}
    if not all(min(cut.stratum_boundaries.values()) > 0.0 for cut in cuts.values()):
        raise ValueError("every CAL cutoff must be positive")
    return cuts


def cut_rows(composites):
    """Seal rows from {(arm, endpoint): composite Threshold}, three cutoffs for each pair."""
    return b03._plain([
        {"arm": name, "endpoint": endpoint, "policy": policy, "regime": regime,
         "regime_access": b06.POLICIES[policy],
         "rank": round(cut.rank_level * (cut.n_base + 1)),
         "cutoff_over_clean": cut.boundary / composite.stratum_boundaries[CLEAN],
         "cut": asdict(cut)}
        for (name, endpoint), composite in composites.items()
        for (policy, regime), cut in b06.policies(composite).items()])


def identity(manifest):
    """What the seal records of one cohort."""
    return {**b03.cohort_identity(manifest), "generator": manifest["generator"],
            "versions": manifest["versions"]}


def load_norm(root, profile, reference):
    """({arm: Fit}, sealed fields) from the fresh NORM cohort alone."""
    caches = load_role(root, NORM, profile, reference)
    replay(profile, caches)
    manifest, arrays = caches[CLEAN]
    fits = {name: fit_arm(name, arrays[arm.view]) for name, arm in ARMS.items()}
    transforms = {name: {
        **arm._asdict(), "columns": list(range(arm.width)),
        "view_state_sha256": manifest["views"][arm.view]["state_sha256"],
        "center": CENTERS[arm.component], "scale": "NORM_POPULATION_SD_OF_THE_ARM_CODES",
        "geometry": b02.DIAGONAL,
        "transform_sha256": b02.transform_sha256(fits[name], b02.DIAGONAL),
        "n_active": int(fits[name].reference.active.sum()), "n_rows": fits[name].n_rows,
        "norm_rows_sha256": fits[name].rows_sha256} for name, arm in ARMS.items()}
    return fits, b03._plain({"lineage": b03.lineage(manifest), "norm": identity(manifest),
                             "transforms": transforms})


def check_no_final(root):
    """Raise if a HOLD or ALT directory already exists under this root."""
    final = [name for role in (HOLD, ALT) for name in NAMES[role] if (Path(root) / name).exists()]
    l12._match("list of final cohorts before the seal", final, [])


def make_seal(root, lineage_root, profile=PRIMARY):
    """Content and digest of the seal, from NORM and both CAL regimes only."""
    check_no_final(root)
    reference = b03.read_manifest(lineage_root, "norm")
    fits, fields = load_norm(root, profile, reference)
    cal = load_role(root, CAL, profile, reference)
    replay(profile, cal)
    bases, composites, witness = np.arange(*cal[CLEAN].manifest["base_range"]), {}, {}
    for name, arm in ARMS.items():
        # The only scoring pass: both endpoints and both policies read these maxima.
        found = {stratum: scan(name, fits[name], cache.arrays[arm.view])
                 for stratum, cache in cal.items()}
        witness[name] = {stratum: part for stratum, (_, part) in found.items()}
        cuts = calibrate({stratum: maxima for stratum, (maxima, _) in found.items()}, bases)
        composites.update({(name, endpoint): cut for endpoint, cut in cuts.items()})
    body = b03._plain({
        "design": design(profile), **fields,
        "cal": {stratum: identity(cache.manifest) for stratum, cache in cal.items()},
        "reflection": witness, "cuts": cut_rows(composites)})
    return {**body, "seal_sha256": risk._json_sha256(body)}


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
    composites, n_base = {}, KEYS[profile][CAL].n_base
    for row in body["cuts"]:
        if row["policy"] == b06.COMPOSITE:
            cut = monitor.Threshold(**{**row["cut"], "binding": tuple(row["cut"]["binding"])})
            level = max(cut.stratum_boundaries.values())
            binding = tuple(stratum for stratum in b01.STRATA
                            if cut.stratum_boundaries[stratum] == level)
            fixed = replace(cut, boundary=level, binding=binding, alpha=ALPHA,
                            rank_level=rank_level(profile), n_base=n_base, ticks=TICKS)
            l12._match(f"seal {row['arm']} {row['endpoint']} composite", cut, fixed)
            composites[row["arm"], row["endpoint"]] = cut
    l12._match("seal arms", list(composites), list(product(ARMS, ENDPOINTS)))
    l12._match("seal cuts", body["cuts"], cut_rows(composites))
    cuts = {(*arm, *place): cut for arm, composite in composites.items()
            for place, cut in b06.policies(composite).items()}
    return b03.Sealed(digest, body, cuts)


def verify_seal(path, root, lineage_root, profile=PRIMARY, published=None):
    """(b03.Sealed, {arm: Fit}) if NORM, every transform and the CAL manifests are as sealed."""
    sealed = read_seal(path, profile, published)
    reference = b03.read_manifest(lineage_root, "norm")
    fits, fields = load_norm(root, profile, reference)
    cal = read_role(root, CAL, profile, reference).values()
    fields["cal"] = b03._plain({found["stratum"]: identity(found) for found in cal})
    for name, value in fields.items():
        l12._match(f"sealed {name}", sealed.body.get(name), value)
    return sealed, fits


def authorize(root, lineage_root, name, profile=PRIMARY, seal=None, published=None):
    """Lineage that a new cohort must have, if its role is open; no view is loaded before this."""
    role = COHORTS[profile][name].role
    if role == ALT:
        raise ValueError("ALT is closed until B-PARITY-2-R verifies the published HOLD artifact")
    if role == HOLD:
        if seal is None or published is None:
            raise ValueError("HOLD needs the CAL seal and its published digest")
        return verify_seal(seal, root, lineage_root, profile, published)[0].body["lineage"]
    if seal is not None or published is not None:
        raise ValueError("NORM and CAL must precede the seal")
    check_no_final(root)
    return b03._plain(b03.lineage(b03.read_manifest(lineage_root, "norm")))


def write_cache(root, name, lineage, profile=PRIMARY, *, source_csv, checkpoint_dir, device,
                code_commit):
    """Write one authorized cohort with the B01 writer, if the loaded views have the lineage."""
    views = l24.load_views(source_csv, checkpoint_dir, device=device)
    l12._match("init_id", views[JEPA].fields["init_id"], b01.UNIT.init_id)
    world = _world()
    source, identities = b01._lineage(views, world)
    arrays = {arm: {"array": f"{arm}.npy", **fields} for arm, fields in identities.items()}
    for part, value in b03._plain({"source": source, "views": arrays}).items():
        l12._match(f"{name} {part}", value, lineage[part])
    return b01.write_cohort(views, COHORTS[profile][name], Path(root) / name, world=world,
                            code_commit=code_commit)


def report(sealed):
    """Print the three cutoffs and the composite inflation of every arm and endpoint."""
    for name, endpoint in product(ARMS, ENDPOINTS):
        cut = sealed.cuts[name, endpoint, b06.COMPOSITE, None]
        known = " ".join(f"{stratum}={value:.6g}"
                         for stratum, value in cut.stratum_boundaries.items())
        print(f"{name} {endpoint} {known} composite={cut.boundary:.6g} "
              f"over_clean={cut.boundary / cut.stratum_boundaries[CLEAN]:.4g} "
              f"binding={'+'.join(cut.binding)}")
    fixed = sealed.body["design"]
    print(f"profile={fixed['profile']} alpha={fixed['alpha']} rank={fixed['rank']} "
          f"n_cal_bases={fixed['n_cal_bases']} seal_sha256={sealed.sha256}")


def _digest(value):
    """The value, if it is a lowercase SHA-256 hex digest."""
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("must be 64 lowercase hex digits")
    return value


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B-PARITY-2 cohorts and two-endpoint CAL seal")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("cache", "seal", "verify"):
        options = stages.add_parser(stage)
        options.add_argument("--lineage-root", type=Path, required=True,
                             help="B03 cache root, of which only norm/READY.json is read")
        options.add_argument("--cache-root", type=Path, required=True,
                             help="existing local directory of the B-PARITY-2 cohorts")
        options.add_argument("--smoke", action="store_true", help="few bases at separate keys")
        if stage == "seal":
            options.add_argument("--output", type=Path, required=True, help="new seal file")
            continue
        options.add_argument("--seal", type=Path, required=stage == "verify",
                             help="CAL seal, required for HOLD")
        options.add_argument("--seal-sha256", type=_digest,
                             help="seal_sha256 of the published record, required for HOLD")
        if stage == "cache":
            options.add_argument("--cohort", choices=tuple(COHORTS[PRIMARY]), required=True)
            options.add_argument("--source-csv", type=Path, required=True, help="L05 table")
            options.add_argument("--checkpoint-dir", type=Path, required=True,
                                 help="private L13 directory")
            options.add_argument("--device", required=True, help="cuda:0")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
    args, started = parser.parse_args(argv), time.perf_counter()
    profile = SMOKE if args.smoke else PRIMARY
    if args.cache_root.resolve() == args.lineage_root.resolve():
        parser.error("--cache-root must differ from the B03 root")
    if args.stage == "cache":
        e0._check_new(args.cache_root / args.cohort)
        lineage = authorize(args.cache_root, args.lineage_root, args.cohort, profile, args.seal,
                            args.seal_sha256)
        manifest = write_cache(
            args.cache_root, args.cohort, lineage, profile, source_csv=args.source_csv,
            checkpoint_dir=args.checkpoint_dir, device=args.device, code_commit=args.code_commit)
        print(f"{profile} {args.cohort} shape={manifest['shape']} "
              f"input_sha256={manifest['input_sha256']}")
    else:
        if args.stage == "seal":
            e0._check_new(args.output)
            b03.write_seal(make_seal(args.cache_root, args.lineage_root, profile), args.output)
            path, published = args.output, None
        else:
            path, published = args.seal, args.seal_sha256
        report(verify_seal(path, args.cache_root, args.lineage_root, profile, published)[0])
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
