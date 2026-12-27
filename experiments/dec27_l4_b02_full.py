"""B02-FULL: FULL whitening against the historical DIAGONAL codes under one diagonal Page.

CLI: python -m experiments.dec27_l4_b02_full STAGE --lineage-root DIR --cache-root DIR
     --parity-seal JSON --parity-seal-sha256 HEX --output PATH [...]
    seal  NORM transforms and CAL cutoffs of both geometries: a JSON file
    hold  --seal JSON --seal-sha256 HEX [--parity-hold-table CSV --parity-hold-sha256 HEX]
    alt   the options of hold, all required, with --hold-table CSV --hold-sha256 HEX
Each stage takes --smoke for the SMOKE_ONLY keys of B-PARITY-2. Exit status is 0 for a complete
stage. Any mismatch or missing artifact raises and publishes nothing. Nothing is overwritten.

Inputs: the B-PARITY-2 cohorts, read in place. Only their raw JEPA and PCA codes of width 8 are
scored. No cohort is encoded, copied or written here. The published parity seal identifies NORM,
CAL and the DIAGONAL transforms. Only NORM is fitted, by B02 unchanged.

Geometries: DIAGONAL is the historical primary. FULL applies the symmetric B02 whitener to the
same standardized columns. The accepted DIAGONAL_LR_JS Page scores both code arrays. raw_rank is
the rank of the NORM correlation. B02 bounds eigenvalues from below by eigenvalue_floor and has no
ceiling: shrunk_max is the largest one found, and floor_count how many the floor has raised.

Cutoffs: each CAL base keeps one maximum over windows, ticks and both signs. Each geometry has its
own strict rank cutoff per regime, and COMPOSITE is the larger one. KNOWN_REGIME reads the
declared regime, a diagnostic privilege that a deployed detector lacks.

Order: HOLD needs the published seal of this study, which records the final cohorts that existed
before it by name only. The DIAGONAL cutoffs must equal the raw base-any cutoffs of the parity
seal, and the DIAGONAL alarm counts those of the parity HOLD table, if it is given. ALT needs that
table, checked by the parity gate, and the published HOLD table of this seal before it is opened.

Tables: ARM rows hold one view, geometry, condition and policy. CONTRAST rows are FULL minus
DIAGONAL on the same bases, each at its own cutoff, so a negative LOSS delta favors FULL. Zero and
negative results stay, and a zero variance gets no interval. hold_risk_base_any counts a base if
either sign alarms, and hold_risk_sign_mean averages the signs. Every mean and interval uses one
value per base. First hits are never written.

Reading: one world, conditional on the fits and CAL. Rows share bases and are dependent. One
nominal level does not make two population risks equal, so read a loss beside both HOLD risks.
"""
import argparse
import io
import json
import math
import time
from dataclasses import asdict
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
from experiments import dec27_l4_b06_outcomes as b06r
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, TICKS
from experiments.masked_night_reconstruction import JEPA
from experiments.masked_night_train import COMPLETE

SEAL_SCHEMA, SCHEMA = "B02_FULL_SEAL_V1", "B02_FULL_OUTCOMES_V1"
DESIGN, CONTRAST = "FULL_VERSUS_DIAGONAL_AT_FIXED_PAGE", "FULL_MINUS_DIAGONAL"
# Digest of the published B-PARITY-2 seal, the only PRIMARY one this study belongs to.
PARITY_SEAL_SHA256 = "c4e317b08171d8be77e87a384432c290ab5fa8e67b1f3d627b86004b8730744f"
# Raw parity arm of each view.
PARITY_ARMS = {view: f"{pc.RAW}_{view}{b01.WIDTH}" for view in (JEPA, risk.PCA)}
GEOMETRIES, CONTRASTED = tuple(b02.LABELS), (b02.FULL, b02.DIAGONAL)
ARMS = tuple(product(PARITY_ARMS, GEOMETRIES))
KEYS = tuple(product(PARITY_ARMS, GEOMETRIES, b01.STRATA, b06.POLICIES))
PLACES = tuple(product(PARITY_ARMS, b01.STRATA, b06.POLICIES))
# Design fields taken from the parity study unchanged.
SHARED = ("profile", "cache_schema", "ia_commit", "radial_cap", "clock", "strata", "signs",
          "risk_equivalence", "anytime_validity", "detector", "metric", "windows", "policies",
          "alpha", "rank", "n_cal_bases", "n_cal_signed_paths", "crossing", "kl_alt_null", "roles")
COUNTS = ("n_alarm_pos", "n_alarm_neg", "n_alarm_any")
TRANSFORM = ("geometry", "geometry_label", "transform_sha256", "n_active", *b02.RAW, "shrinkage",
             "eigenvalue_floor", *b02.SHRUNK)
SIDE = (*TRANSFORM, "boundary", "cutoff_over_clean", "binding_strata")
# Columns that the seal and the manifests decide, then those that the paths decide.
FIXED = (
    "schema", "scope", "design", "profile", "stage", "seal_sha256", "parity_seal_sha256",
    "hold_csv_sha256", "ia_commit", "score_source_sha256", *b02.SOURCE, *l12.HORIZON,
    "sign_axis", "crossing", "risk_equivalence", "anytime_validity", "detector", "windows",
    "alpha", "rank_level", "n_cal", "record", "metric", "view", "parity_arm", "state_sha256",
    "condition", "policy", "regime_input", "first_replicate", "n_base", *b06r.INPUTS,
    "norm_codes_sha256", "cal_codes_sha256", "codes_sha256", *SIDE,
    *(f"reference_{name}" for name in SIDE))
MEASURED = (*b06r.MEASURED, "parity_hold_csv_sha256")
COLUMNS = (*FIXED, *MEASURED)


class Study(NamedTuple):
    """Verified inputs of every stage; fits is {view: b02.Fit}, which holds both geometries."""
    root: Path
    profile: str
    reference: dict
    parity: b03.Sealed
    fits: dict


def open_study(root, lineage_root, parity_seal, published, profile=pc.PRIMARY):
    """Study of the published parity seal, if NORM and the CAL manifests still match it."""
    if profile == pc.PRIMARY:
        l12._match("published parity seal", published, PARITY_SEAL_SHA256)
    parity, fits = pc.verify_seal(parity_seal, root, lineage_root, profile, published)
    return Study(root, profile, b03.read_manifest(lineage_root, "norm"), parity,
                 {view: fits[name] for view, name in PARITY_ARMS.items()})


def design(profile):
    """Every fixed choice of this study, with the digests of the source files behind it."""
    fixed, files = pc.design(profile), [Path(part.__file__) for part in (b06r, pr)]
    return b03._plain({
        "schema": SEAL_SCHEMA, "design": DESIGN, **{name: fixed[name] for name in SHARED},
        "arms": PARITY_ARMS, "geometries": b02.LABELS, "shrinkage": b02.SHRINKAGE,
        "eigenvalue_floor": b02.EIGENVALUE_FLOOR, "cal_unit": pc.ENDPOINTS[pc.BASE_ANY],
        "contrast": CONTRAST, "sources": {**fixed["sources"], **{
            file.name: e0._sha256(file.read_bytes()) for file in (*files, Path(__file__))}}})


def describe(fit, geometry):
    """TRANSFORM fields and NORM rows of one geometry; the FULL map must whiten."""
    names = b02.RAW
    fields = {"geometry": geometry, "geometry_label": b02.LABELS[geometry],
              "transform_sha256": b02.transform_sha256(fit, geometry),
              "n_active": int(fit.reference.active.sum()), "n_rows": fit.n_rows,
              "norm_rows_sha256": fit.rows_sha256}
    if geometry == b02.FULL:
        if not fit.spectrum["identity_error"] <= b02.IDENTITY_ATOL:
            raise ValueError(f"FULL identity error is {fit.spectrum['identity_error']:.3g}")
        names = (*b02.RAW, *b02.SHRUNK)
        fields.update(shrinkage=b02.SHRINKAGE, eigenvalue_floor=b02.EIGENVALUE_FLOOR)
    return {**fields, **{name: fit.spectrum[name] for name in names}}


def sealed_inputs(study):
    """Seal fields that NORM and the parity seal decide."""
    parity = study.parity
    return b03._plain({
        "parity_seal_sha256": parity.sha256,
        **{name: parity.body[name] for name in ("lineage", "norm", "cal")},
        "transforms": {view: {geometry: describe(fit, geometry) for geometry in GEOMETRIES}
                       for view, fit in study.fits.items()}})


def map_paths(fit, geometry, codes):
    """(paths, tick, active) codes of one geometry from (base, sign, tick, dim) codes."""
    mapped = b02.TRANSFORMS[geometry](fit, codes)
    return np.ascontiguousarray(mapped.reshape(-1, *mapped.shape[2:]))


def scan(fit, geometry, codes, read):
    """(base, sign, ...) values that read(scores) keeps, from one kernel pass over every path."""
    parts = []
    for start in range(0, len(codes), b03.CHUNK):
        paths = map_paths(fit, geometry, codes[start:start + b03.CHUNK])
        scores = b03.score(kernels.DIAGONAL, fit, paths)
        if scores.shape[1] != TICKS or not np.isfinite(scores).all():
            raise ValueError(f"{geometry} needs finite scores at all {TICKS} ticks")
        values = read(scores)
        parts.append(values.reshape(-1, len(b01.SIGNS), *values.shape[1:]))
    return np.concatenate(parts)


def _maxima(scores):
    return scores.max(axis=1)


def _hits(cuts, scores):
    """(paths, cut) strict first hits."""
    return np.stack([monitor.first_alarms(scores, cut) for cut in cuts], axis=1)


def expand(composites):
    """{(view, geometry, policy, regime): Threshold}, with regime None for COMPOSITE."""
    return {(*arm, *place): cut for arm, composite in composites.items()
            for place, cut in b06.policies(composite).items()}


def cut_rows(composites):
    """Seal rows from {(view, geometry): composite Threshold}, three cutoffs for each arm."""
    return b03._plain([
        {"view": view, "geometry": geometry, "policy": policy, "regime": regime,
         "regime_access": b06.POLICIES[policy], "rank": round(cut.rank_level * (cut.n_base + 1)),
         "cutoff_over_clean": cut.boundary / composites[view, geometry].stratum_boundaries[CLEAN],
         "cut": asdict(cut)}
        for (view, geometry, policy, regime), cut in expand(composites).items()])


def check_parity(composites, parity):
    """Raise unless DIAGONAL repeats every raw base-any cutoff of the parity seal exactly."""
    for view, name in PARITY_ARMS.items():
        expected = parity.cuts[name, pc.BASE_ANY, b06.COMPOSITE, None]
        l12._match(f"{view} DIAGONAL CAL cutoffs", composites[view, b02.DIAGONAL], expected)


def make_seal(study):
    """Content and digest of the seal, from NORM and both CAL regimes only."""
    cal = pc.load_role(study.root, CAL, study.profile, study.reference)
    pr.pc.replay(study.profile, cal)
    bases, composites = np.arange(*cal[CLEAN].manifest["base_range"]), {}
    for view, geometry in ARMS:
        # The only CAL pass of this arm: both policies read these maxima.
        maxima = {stratum: scan(study.fits[view], geometry, cache.arrays[view], _maxima)
                  for stratum, cache in cal.items()}
        cut = composites[view, geometry] = b06.calibrate(maxima, bases)
        if not min(cut.stratum_boundaries.values()) > 0.0:
            raise ValueError(f"{view} {geometry} CAL cutoffs must be positive")
    check_parity(composites, study.parity)
    present = [name for role in (HOLD, ALT) for name in pc.NAMES[role]
               if (Path(study.root) / name).exists()]
    body = b03._plain({"design": design(study.profile), **sealed_inputs(study),
                       "final_cohorts_present": present, "cuts": cut_rows(composites)})
    return {**body, "seal_sha256": risk._json_sha256(body)}


def composite_of(boundaries, profile):
    """Composite Threshold that the two regime cutoffs of one arm define."""
    level = max(boundaries.values())
    binding = tuple(stratum for stratum in b01.STRATA if boundaries[stratum] == level)
    return monitor.Threshold(level, b06.ALPHA, pc.rank_level(profile), binding, boundaries,
                             pc.KEYS[profile][CAL].n_base, TICKS)


def open_seal(path, published, study):
    """b03.Sealed of an intact seal of this code, NORM and parity seal; its cuts are expand's.

    published is the digest of the external record, or None right after the seal was written.
    """
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("follow-up seal must be a JSON object")
    digest = body.pop("seal_sha256", None)
    l12._match("follow-up seal sha256", risk._json_sha256(body), digest)
    if published is not None:
        l12._match("published follow-up seal sha256", digest, published)
    expected, found = design(study.profile), body.get("design") or {}
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"follow-up seal {name}", found.get(name), expected.get(name))
    composites = {
        (row["view"], row["geometry"]): composite_of(
            row["cut"]["stratum_boundaries"], study.profile)
        for row in body["cuts"] if row["policy"] == b06.COMPOSITE}
    l12._match("follow-up seal arms", list(composites), list(ARMS))
    l12._match("follow-up seal cuts", body["cuts"], cut_rows(composites))
    for name, value in sealed_inputs(study).items():
        l12._match(f"sealed {name}", body.get(name), value)
    check_parity(composites, study.parity)
    return b03.Sealed(digest, body, expand(composites))


def audit(study, role, sealed):
    """({stratum: manifest}, {key of KEYS: (base, sign) first hits}) from one scoring pass."""
    caches, hits = pc.load_role(study.root, role, study.profile, study.reference), {}
    pr.check_rows(role, study.profile, caches)
    for (view, geometry), (stratum, cache) in product(ARMS, caches.items()):
        cuts = [b06r.cut_of(sealed.cuts, view, geometry, stratum, policy)
                for policy in b06.POLICIES]
        found = scan(study.fits[view], geometry, cache.arrays[view], partial(_hits, cuts))
        for column, policy in enumerate(b06.POLICIES):
            hits[view, geometry, stratum, policy] = found[:, :, column]
    return {stratum: cache.manifest for stratum, cache in caches.items()}, hits


def outline(role, sealed, manifests, hold_sha256=None):
    """FIXED fields of every ARM row in the order of KEYS, then of every CONTRAST row."""
    body, fixed = sealed.body, sealed.body["design"]
    shared = {
        "schema": SCHEMA, "scope": l24.INTERFACE["scope"], "design": fixed["design"],
        "profile": fixed["profile"], "stage": role, "seal_sha256": sealed.sha256,
        "parity_seal_sha256": body["parity_seal_sha256"], "hold_csv_sha256": hold_sha256,
        "ia_commit": fixed["ia_commit"],
        "score_source_sha256": risk._json_sha256(fixed["sources"]),
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, **l12.HORIZON,
        "sign_axis": b03.SIGN_AXIS, "crossing": fixed["crossing"],
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "detector": fixed["detector"], "windows": " ".join(map(str, fixed["windows"])),
        "alpha": fixed["alpha"], "rank_level": pc.rank_level(fixed["profile"]),
        "n_cal": fixed["n_cal_bases"]}

    def where(view, stratum, policy):
        """View, policy and cohort of one row, with the code digests of all its roles."""
        manifest = manifests[stratum]
        first, stop = manifest["base_range"]
        return {**shared, "view": view, "parity_arm": PARITY_ARMS[view],
                "state_sha256": manifest["views"][view]["state_sha256"], "condition": stratum,
                "policy": policy, "regime_input": b06.POLICIES[policy],
                "first_replicate": first, "n_base": stop - first,
                **{name: manifest[name] for name in b06r.INPUTS},
                "norm_codes_sha256": body["norm"]["codes_sha256"][view],
                "cal_codes_sha256": body["cal"][stratum]["codes_sha256"][view],
                "codes_sha256": manifest["views"][view]["codes_sha256"]}

    def side(view, geometry, stratum, policy):
        """SIDE fields of one arm."""
        transform = body["transforms"][view][geometry]
        cut = b06r.cut_of(sealed.cuts, view, geometry, stratum, policy)
        clean = b06r.cut_of(sealed.cuts, view, geometry, CLEAN, b06.KNOWN)
        return {**{name: transform.get(name) for name in TRANSFORM}, "boundary": cut.boundary,
                "cutoff_over_clean": cut.boundary / clean.boundary,
                "binding_strata": " ".join(cut.binding)}

    rows = [{"record": r0.ARM, **where(view, *place), **side(view, geometry, *place)}
            for view, geometry, *place in KEYS]
    for (view, *place), metric in product(PLACES, b06r.METRICS[role]):
        left, right = (side(view, geometry, *place) for geometry in CONTRASTED)
        rows.append({"record": r0.CONTRAST, "metric": metric, **where(view, *place), **left,
                     **b06r._reference(right)})
    return rows


def build_table(role, sealed, manifests, hits, *, risks=None, hold_sha256=None):
    """Table of one role; risks is {key: RISK fields} of HOLD, its own if not given."""
    arms = {key: b03.arm_fields(role, hits[key]) for key in KEYS}
    risks = risks or {key: {name: arms[key][name] for name in b03.RISK} for key in KEYS}
    measured = [{**risks[key], **arms[key]} for key in KEYS]
    for view, *place in PLACES:
        left, right = ((view, geometry, *place) for geometry in CONTRASTED)
        values, reference = (b03.base_values(role, hits[key]) for key in (left, right))
        measured.extend({**risks[left], **b06r._reference(risks[right]),
                         **b03.contrast(metric, values[metric], reference[metric])}
                        for metric in b06r.METRICS[role])
    source = sealed.body["design"]["sources"][Path(__file__).name]
    rows = zip(outline(role, sealed, manifests, hold_sha256), measured)
    return pd.DataFrame([{**fixed, **found, "outcome_source_sha256": source}
                         for fixed, found in rows], columns=list(COLUMNS))


def read_parity_hold(study, path, digest):
    """{key of PLACES: COUNTS} of the raw base-any arms, if the table passes the parity gate."""
    pr.read_hold(path, digest, study.root, study.profile, study.parity, study.reference)
    data = Path(path).read_bytes()
    l12._match("parity HOLD file sha256", e0._sha256(data), digest)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    views = {name: view for view, name in PARITY_ARMS.items()}
    return {(views[row["arm"]], row["condition"], row["policy"]):
            [row[name] for name in ("n_alarm_pos", "n_alarm_neg", "n_alarm_base")]
            for row in table.to_dict("records")
            if (row["record"], row["endpoint"]) == (r0.ARM, pc.BASE_ANY) and row["arm"] in views}


def check_counts(table, expected):
    """Raise unless the DIAGONAL arms of a HOLD table have the parity alarm counts."""
    found = {(row["view"], row["condition"], row["policy"]): [row[name] for name in COUNTS]
             for row in table.to_dict("records")
             if (row["record"], row["geometry"]) == (r0.ARM, b02.DIAGONAL)}
    l12._match("HOLD DIAGONAL alarm counts", found, expected)


def read_hold(path, digest, sealed, manifests):
    """(table, {key of KEYS: RISK fields}) of the exact, complete HOLD table of this seal.

    The seal and the HOLD manifests give every FIXED column, and the counts the risks and deltas.
    """
    data, label = Path(path).read_bytes(), "follow-up HOLD"
    l12._match(f"{label} file sha256", e0._sha256(data), digest)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    text = pd.DataFrame(outline(HOLD, sealed, manifests), columns=list(FIXED)).to_csv(index=False)
    expected = pd.read_csv(io.StringIO(text), float_precision="round_trip")
    l12._match(f"{label} columns", list(table), list(COLUMNS))
    l12._match(f"{label} rows", len(table), len(expected))
    for name in FIXED:
        l12._match(f"{label} {name} agreement", table[name].equals(expected[name]), True)
    rows, risks = table.to_dict("records"), {}
    for key, row in zip(KEYS, rows):
        place, n_base = f"{label} {' '.join(key)}", row["n_base"]
        pos, neg, either = (row[name] for name in COUNTS)
        counts = [pos + row["n_no_alarm_pos"], neg + row["n_no_alarm_neg"],
                  *(row[f"n_invalid_{name}"] for name in (*b03.SIDES, "any"))]
        l12._match(f"{place} status", row["status"], COMPLETE)
        l12._match(f"{place} counts", counts, [n_base, n_base, 0, 0, 0])
        bounded = max(pos, neg) <= either <= min(n_base, pos + neg)
        l12._match(f"{place} base-any count in range", bounded, True)
        risks[key] = {name: row[name] for name in b03.RISK}
        attained = dict(zip(b03.RISK, ((pos + neg) / (2 * n_base), either / n_base)))
        l12._match(f"{place} risks", risks[key], attained)
    for *arm, stratum in product(PARITY_ARMS, GEOMETRIES, b01.STRATA):
        keys = [(*arm, stratum, policy) for policy in (b06.KNOWN, b06.COMPOSITE)]
        levels = [b06r.cut_of(sealed.cuts, *key).boundary for key in keys]
        known, composite = (risks[key][b03.RISK[1]] for key in keys)
        nested = composite == known if levels[0] == levels[1] else composite <= known
        l12._match(f"{label} {' '.join((*arm, stratum))} policy order", nested, True)
    for ((view, *place), metric), row in zip(
            product(PLACES, b06r.METRICS[HOLD]), rows[len(KEYS):]):
        sides = [risks[(view, geometry, *place)] for geometry in CONTRASTED]
        carried = [{name: row[f"{prefix}{name}"] for name in b03.RISK}
                   for prefix in ("", "reference_")]
        name, reading = " ".join((label, view, *place, metric)), b06r.RISK_OF[metric]
        l12._match(f"{name} risks", carried, sides)
        delta = sides[0][reading] - sides[1][reading]
        found = row["status"], row["n_pairs"], math.isclose(row["delta"], delta, abs_tol=1e-12)
        l12._match(f"{name} contrast", found, (COMPLETE, row["n_base"], True))
    return table, risks


def outcomes(study, sealed, parity_hold=None, hold=None):
    """(table, {stratum: manifest}) of HOLD, or of ALT if hold names the published HOLD table.

    parity_hold and hold are (path, digest). ALT needs both, and is opened after both checks.
    """
    role, published, counts = HOLD, {}, None
    if parity_hold is not None:
        counts = read_parity_hold(study, *parity_hold)
    if hold is not None:
        if counts is None:
            raise ValueError("ALT needs the published parity HOLD table")
        found = pc.read_role(study.root, HOLD, study.profile, study.reference).values()
        previous, risks = read_hold(
            *hold, sealed, {manifest["stratum"]: manifest for manifest in found})
        named = set(previous["parity_hold_csv_sha256"].dropna()) - {parity_hold[1]}
        l12._match("follow-up HOLD other parity tables", named, set())
        check_counts(previous, counts)
        role, published = ALT, {"risks": risks, "hold_sha256": hold[1]}
    manifests, hits = audit(study, role, sealed)
    table = build_table(role, sealed, manifests, hits, **published)
    if counts is not None:
        if role == HOLD:
            check_counts(table, counts)
        table["parity_hold_csv_sha256"] = parity_hold[1]
    return table, manifests


def report(sealed):
    """Print the code digest, the transform and the cutoffs of every arm."""
    body = sealed.body
    for view, geometry in ARMS:
        cut, fields = sealed.cuts[view, geometry, b06.COMPOSITE, None], body["transforms"][view]
        known = " ".join(f"{name}={value:.6g}" for name, value in cut.stratum_boundaries.items())
        print(f"{view} {geometry} rank={fields[geometry]['raw_rank']} "
              f"n_active={fields[geometry]['n_active']} {known} composite={cut.boundary:.6g} "
              f"transform_sha256={fields[geometry]['transform_sha256']}")
    print(f"code_sha256={body['design']['sources'][Path(__file__).name]} "
          f"parity_seal_sha256={body['parity_seal_sha256']} seal_sha256={sealed.sha256}")


def report_role(role, cohorts):
    """Print the raw and code digests of one role from {stratum: cohort identity}."""
    for stratum, found in cohorts.items():
        codes = " ".join(f"{view}={found['codes_sha256'][view]}" for view in PARITY_ARMS)
        print(f"{role} {stratum} input_sha256={found['input_sha256']} {codes}")


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B02 FULL whitening follow-up at fixed Page")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("seal", "hold", "alt"):
        options = stages.add_parser(stage)
        options.add_argument("--lineage-root", type=Path, required=True,
                             help="B03 cache root, of which only norm/READY.json is read")
        options.add_argument("--cache-root", type=Path, required=True,
                             help="existing local directory of the B-PARITY-2 cohorts")
        options.add_argument("--smoke", action="store_true", help="few bases at separate keys")
        options.add_argument("--output", type=Path, required=True, help="new file of this stage")
        files = [("parity-seal", True)]
        if stage != "seal":
            files += [("seal", True), ("parity-hold", stage == "alt")]
        if stage == "alt":
            files.append(("hold", True))
        for name, required in files:
            path = f"--{name}-table" if name.endswith("hold") else f"--{name}"
            options.add_argument(path, type=Path, required=required, help="published file")
            options.add_argument(f"--{name}-sha256", type=pc._digest, required=required,
                                 help="its published digest")
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.cache_root.resolve() == args.lineage_root.resolve():
        parser.error("--cache-root must differ from the B03 root")
    parity_hold = hold = None
    if args.stage != "seal":
        parity_hold = args.parity_hold_table, args.parity_hold_sha256
        if parity_hold.count(None) == 1:
            parser.error("--parity-hold-table and --parity-hold-sha256 go together")
        parity_hold = None if None in parity_hold else parity_hold
    if args.stage == "alt":
        hold = args.hold_table, args.hold_sha256
    e0._check_new(args.output)
    study = open_study(args.cache_root, args.lineage_root, args.parity_seal,
                       args.parity_seal_sha256, pc.SMOKE if args.smoke else pc.PRIMARY)
    if args.stage == "seal":
        b03.write_seal(make_seal(study), args.output)
        sealed = open_seal(args.output, None, study)
    else:
        sealed = open_seal(args.seal, args.seal_sha256, study)
    report(sealed)
    report_role(NORM, {CLEAN: sealed.body["norm"]})
    report_role(CAL, sealed.body["cal"])
    if args.stage != "seal":
        table, manifests = outcomes(study, sealed, parity_hold, hold)
        report_role(HOLD if hold is None else ALT, {
            stratum: pc.identity(manifest) for stratum, manifest in manifests.items()})
        digest = e0.publish(table, args.output)
        print(f"{study.profile} {args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} pandas={pd.__version__} "
          f"seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
