"""B05 covariance-lift pilot: the three B05-K arms under one CAL seal, HOLD first, then ALT.

CLI: python -m experiments.dec27_l4_b05_run STAGE --cache-root DIR --output PATH [...]
    seal   NORM maps and CAL cutoffs: a JSON file
    hold   --seal JSON: the HOLD table
    alt    --seal JSON --hold-table CSV: the ALT table
Exit status is 0 for a complete stage. Any mismatch raises and publishes nothing. Nothing is
trained, selected, resealed or overwritten, and no stage uses a GPU.

Inputs: READY B01 directories under --cache-root. norm, cal-* and hold-* pass the B03 readers.
alt-cov-clean and alt-cov-x2 hold the one declared change, COVARIANCE at the larger KL level.
B01 can write them after the HOLD table, as no earlier stage looks for them. Their manifests must
repeat the source, views and layout of NORM, the sealed target digest and one shared prefix.

Cutoffs: one maximum over windows, ticks and both signs per CAL base, the strict rank recipe in
each stratum, and the larger of the two cutoffs. Only this composite is evaluated. rank_level is
the nominal bound on the probability that either sign of a base alarms within 375 ticks, for
bases exchangeable with CAL. An arm receives no label, target, stratum or onset, and none resets
at the onset.

Order: hold and alt verify the seal and repeat the NORM fit before any HOLD or ALT file is read.
alt also needs the complete HOLD table of its seal with finite risks. A failed HOLD path leaves
a withheld row in that table, and ALT then stays closed.

Tables: ARM rows hold one view, arm, condition and alpha. CONTRAST rows are a lift minus
SECOND_MOMENT_BANK in the same view on shared bases, so a negative LOSS delta favors the lift.
Signs are averaged within a base first, and each SEM and interval uses one value per base. The
risk, count and delay columns have the meaning given in B03. Rows share bases and are dependent.

Reading: one world, conditional on the fits and CAL. Equal alpha does not make two risks equal.
A mean shift also moves second moments, so no row identifies a covariance-only mechanism.
"""
import argparse
import io
import json
import time
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b05 as b05
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, COVARIANCE, HOLD, KL_LEVELS, PRIVATE_SCALE_X2, make_target, make_world)
from experiments.masked_night_monitor import SECOND_MOMENT_BANK, STRATA, Threshold
from experiments.masked_night_train import COMPLETE

SEAL_SCHEMA, DESIGN = "B05_SEAL_V1", "COVARIANCE_LIFT_PILOT"
VIEWS, ARMS, ALPHAS, KL = b03.VIEWS, tuple(b05.ARMS), b03.ALPHAS, max(KL_LEVELS)
# Directories of the declared change in the order of STRATA.
CHANGED = {"alt-cov-clean": b01.Cohort(ALT, CLEAN, COVARIANCE),
           "alt-cov-x2": b01.Cohort(ALT, PRIVATE_SCALE_X2, COVARIANCE)}
COHORTS = {name: b03.COHORTS[name] for name in ("norm", *b03.PAIRS[CAL], *b03.PAIRS[HOLD])}
KEYS = tuple(product(VIEWS, ARMS, STRATA, ALPHAS))
PAIRED = tuple(product(VIEWS, b05.LIFTS, STRATA, ALPHAS))
# Manifest fields that every cohort shares with the verified NORM cohort.
SHARED = ("schema", "status", "interface", "source", "signs", "negative", "clock", "axes",
          "dtype", "encode_rows")
READINGS = {HOLD: "HOLD_ALARM_FREQUENCY_WITHIN_375_TICKS_GIVEN_FIT_AND_CAL",
            ALT: "ALT_FIRST_HIT_FREQUENCY_WITHIN_375_TICKS_GIVEN_FIT_AND_CAL"}
LABELS = {
    "evidence_scope": "ONE_WORLD_FINITE_SAMPLE", "sign_axis": b03.SIGN_AXIS,
    "cutoff_rule": "LARGEST_STRATUM_CUTOFF",
    "rank_level_reading": "NOMINAL_BASE_ANY_SIGN_ALARM_WITHIN_375_TICKS",
    "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
    "covariance_only_mechanism": risk.NOT_ESTABLISHED}
COHORT = ("role", "target", "kl_alt_null", "target_sha256", "code_commit", "input_sha256",
          "prefix_sha256")
SIDE = ("arm", "score_rule", "windows", "boundary", "stratum_boundary", "binding_strata",
        *b03.RISK)
COLUMNS = (
    "schema", "scope", "design", "stage", *LABELS, "probability_reading", "seal_sha256",
    "hold_csv_sha256", "ia_commit", "score_source_sha256", *b02.SOURCE, *l12.HORIZON, "record",
    "metric", "status", "view", *b02.VIEW, *SIDE, "input_dim", "input_rank", "input_active",
    "input_transform_sha256", *b05.LIFT_COUNTS, "lift_transform_sha256",
    *(f"reference_{name}" for name in SIDE), "condition", "alpha", "rank", "rank_level", "n_cal",
    "n_norm_rows", "norm_rows_sha256", "cal_input_sha256", *COHORT, "codes_sha256",
    "first_replicate", "n_base",
    *(f"n_{part}_{side}" for part, side in product(b03.PARTS, b03.SIDES)), "n_alarm_any",
    "n_invalid_any", "useful_recall", "prealarm_rate", "mean_loss", "n_delay_base", "mean_delay",
    "n_pairs", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down", "interval")


def rank(cut):
    """Integer rank behind one cutoff, counted from the largest CAL maximum."""
    return round(cut.rank_level * (cut.n_base + 1))


def design():
    """Every fixed choice behind the cutoffs and hits, with the declared change and sources."""
    accepted, files = b03.design(), (Path(__file__), Path(b05.__file__))
    kept = ("cache_schema", "ia_commit", "radial_cap", "views", "geometry", "alphas", "clock",
            "strata", "signs", "cal_unit")
    # Generator truth enters as a digest only, to identify the declared cohorts.
    target = make_target(make_world(e0.SEED, b01.UNIT.world_id), COVARIANCE, KL)
    sources = {file.name: e0._sha256(file.read_bytes()) for file in files}
    return b03._plain({
        **{name: accepted[name] for name in kept}, **LABELS, "schema": SEAL_SCHEMA,
        "design": DESIGN, "arms": b05.ARMS, "kl_alt_null": KL,
        "target_sha256": risk._json_sha256(asdict(target)),
        "sources": {**accepted["sources"], **sources},
        "cohorts": {name: [*asdict(cohort).values(), *cohort.key]
                    for name, cohort in {**COHORTS, **CHANGED}.items()}})


def load_norm(root):
    """({view: Lifted}, sealed fields) from the NORM cohort alone."""
    cache = b03.open_arrays(root, "norm", b03.read_manifest(root, "norm"))
    fits = {view: b05.fit_lifts(np.asarray(codes).reshape(-1, codes.shape[-1]),
                                role=cache.manifest["role"])
            for view, codes in cache.arrays.items()}
    transforms = {view: {
        "n_norm_rows": fit.codes.n_rows, "norm_rows_sha256": fit.codes.rows_sha256,
        "arms": {arm: b05.arm_fields(arm, fit) for arm in ARMS}} for view, fit in fits.items()}
    return fits, b03._plain({
        "lineage": b03.lineage(cache.manifest), "norm": b03.cohort_identity(cache.manifest),
        "transforms": transforms})


def scan(fits, codes, read):
    """{arm: (base, sign, ...)} values that read(arm, scores) keeps of every path."""
    parts = {arm: [] for arm in ARMS}
    for start in range(0, len(codes), b03.CHUNK):
        block = codes[start:start + b03.CHUNK]
        for arm, kept in parts.items():
            values = read(arm, b05.score(arm, fits, block))
            kept.append(values.reshape(-1, len(b01.SIGNS), *values.shape[1:]))
    return {arm: np.concatenate(kept) for arm, kept in parts.items()}


def make_seal(root):
    """Content and digest of a seal, from NORM and then both CAL conditions only."""
    fits, fields = load_norm(root)
    pair, cuts = b03.load_pair(root, CAL, fields["lineage"]), []
    bases = np.arange(*pair[CLEAN].manifest["base_range"])
    for view, fit in fits.items():
        found = {stratum: scan(fit, cache.arrays[view], b03._maxima)
                 for stratum, cache in pair.items()}
        for arm in ARMS:
            maxima = {stratum: values[arm] for stratum, values in found.items()}
            for cut in b03.cutoffs(maxima, bases).values():
                cuts.append({"view": view, "arm": arm, "rank": rank(cut), "cut": asdict(cut)})
    cal = {stratum: b03.cohort_identity(cache.manifest) for stratum, cache in pair.items()}
    body = b03._plain({"design": design(), **fields, "cal": cal, "cuts": cuts})
    return {**body, "seal_sha256": risk._json_sha256(body)}


def read_seal(path):
    """Sealed, if the content matches its digest and every choice is the one of this code."""
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("seal must be a JSON object")
    digest, expected, found = body.pop("seal_sha256", None), design(), body.get("design") or {}
    l12._match("seal sha256", risk._json_sha256(body), digest)
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"seal {name}", found.get(name), expected.get(name))
    cuts = {}
    for row in body["cuts"]:
        cut = Threshold(**{**row["cut"], "binding": tuple(row["cut"]["binding"])})
        parts = cut.stratum_boundaries
        binding = tuple(name for name in STRATA if parts[name] == cut.boundary)
        found = cut.boundary, cut.binding, row["rank"]
        l12._match(f"seal {row['view']} {row['arm']} composite", found,
                   (max(parts.values()), binding, rank(cut)))
        cuts[row["view"], row["arm"], cut.alpha] = cut
    l12._match("seal cutoffs", list(cuts), list(product(VIEWS, ARMS, ALPHAS)))
    return b03.Sealed(digest, body, cuts)


def refit(root, sealed):
    """{view: Lifted} from NORM, if cohort, lineage and maps are the sealed ones."""
    fits, fields = load_norm(root)
    for name, value in fields.items():
        l12._match(f"sealed {name}", sealed.body.get(name), value)
    return fits


def read_changed(root, name, norm, target):
    """Manifest of one directory of CHANGED, if it holds that declared cohort; opens no array."""
    cohort = CHANGED[name]
    manifest, key = json.loads((Path(root) / name / b01.READY_FILE).read_text()), cohort.key
    if not isinstance(manifest, dict):
        raise ValueError(f"{name} manifest must be a JSON object")
    expected = {
        **{field: norm[field] for field in SHARED}, **asdict(cohort), "kl_alt_null": KL,
        "target_sha256": target, "generator": {**norm["generator"], **key._asdict()},
        "base_range": [key.first, key.first + key.n_base],
        "private_scale": 1.0 if cohort.stratum == CLEAN else r0.PRIVATE_SCALE,
        "shape": [key.n_base, *norm["shape"][1:]]}
    for field, value in expected.items():
        l12._match(f"{name} {field}", manifest.get(field), value)
    b01._commit(manifest.get("code_commit"))
    views = manifest.get("views") or {}
    l12._match(f"{name} view order", list(views), list(VIEWS))
    l12._match(f"{name} views", b03.lineage(manifest)["views"], b03.lineage(norm)["views"])
    digests = [manifest.get(field) for field in ("input_sha256", "prefix_sha256")]
    digests += [view.get(field) for view in views.values()
                for field in ("codes_sha256", "prefix_codes_sha256")]
    l12._match(f"{name} complete digests", all(digests), True)
    return manifest


def load_changed(root, sealed):
    """{stratum: Cache} of the declared ALT pair, on the same bases, signs and exact prefix."""
    norm = b03.read_cohort(root, "norm", sealed.body["lineage"])
    target = sealed.body["design"]["target_sha256"]
    manifests = {name: read_changed(root, name, norm, target) for name in CHANGED}
    clean, scaled = manifests.values()
    l12._match("ALT pair prefix_sha256", scaled["prefix_sha256"], clean["prefix_sha256"])
    for view in VIEWS:
        found = [side["views"][view]["prefix_codes_sha256"] for side in (scaled, clean)]
        l12._match(f"ALT pair {view} prefix_codes_sha256", *found)
    return {stratum: b03.open_arrays(root, name, manifest)
            for stratum, (name, manifest) in zip(STRATA, manifests.items())}


def audit(pair, sealed, fits):
    """({stratum: manifest}, {key of KEYS: (base, sign) first hits}) at the sealed composites."""
    hits = {}
    for view, (stratum, cache) in product(VIEWS, pair.items()):
        read = partial(b03._hits, sealed.cuts, view)
        for arm, found in scan(fits[view], cache.arrays[view], read).items():
            for column, alpha in enumerate(ALPHAS):
                hits[view, arm, stratum, alpha] = found[:, :, column]
    return {stratum: cache.manifest for stratum, cache in pair.items()}, hits


def build_table(role, sealed, manifests, hits, *, risks=None, **shared):
    """ARM and CONTRAST rows of one evaluated role; risks is {key: RISK fields}, own for HOLD."""
    arms, body = {key: b03.arm_fields(role, hits[key]) for key in KEYS}, sealed.body
    risks = risks or {key: {name: arms[key][name] for name in b03.RISK} for key in KEYS}

    def side(key):
        """Arm, map and cutoff fields of one arm with its attained HOLD risks."""
        view, arm, stratum, alpha = key
        cut = sealed.cuts[view, arm, alpha]
        return {**body["transforms"][view]["arms"][arm], "boundary": cut.boundary,
                "stratum_boundary": cut.stratum_boundaries[stratum],
                "binding_strata": " ".join(cut.binding), **risks[key]}

    def where(key):
        """View, cohort and cutoff level of one row."""
        view, arm, stratum, alpha = key
        cut, manifest = sealed.cuts[view, arm, alpha], manifests[stratum]
        fit, identity = body["transforms"][view], body["lineage"]["views"][view]
        first, stop = manifest["base_range"]
        return {"view": view, **{name: identity.get(name) for name in b02.VIEW},
                "condition": stratum, "alpha": alpha, "rank": rank(cut),
                "rank_level": cut.rank_level, "n_cal": cut.n_base,
                "n_norm_rows": fit["n_norm_rows"], "norm_rows_sha256": fit["norm_rows_sha256"],
                "cal_input_sha256": body["cal"][stratum]["input_sha256"],
                **{name: manifest[name] for name in COHORT},
                "codes_sha256": manifest["views"][view]["codes_sha256"],
                "first_replicate": first, "n_base": stop - first}

    rows = [{"record": r0.ARM, **where(key), **side(key), **arms[key]} for key in KEYS]
    for key in PAIRED:
        view, _, stratum, alpha = key
        other = view, SECOND_MOMENT_BANK, stratum, alpha
        row, reference = {"record": r0.CONTRAST, **where(key), **side(key)}, side(other)
        row.update({f"reference_{name}": reference[name] for name in SIDE})
        left, right = (b03.base_values(role, hits[one]) for one in (key, other))
        rows.extend({**row, "metric": metric, **b03.contrast(metric, values, right[metric])}
                    for metric, values in left.items())
    shared = {
        **shared, **LABELS, "schema": b01.SCHEMA, "scope": l24.INTERFACE["scope"],
        "design": DESIGN, "stage": role, "probability_reading": READINGS[role],
        "seal_sha256": sealed.sha256, "ia_commit": kernels.IA_COMMIT,
        "score_source_sha256": risk._json_sha256(body["design"]["sources"]),
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, **l12.HORIZON}
    table = pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS))
    return table.astype(dict.fromkeys(b05.LIFT_COUNTS, "Int64"))


def read_hold(path, sealed):
    """({key: RISK fields}, file digest) of the complete, finite HOLD table of this seal."""
    data = Path(path).read_bytes()
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    l12._match("HOLD table columns", list(table), list(COLUMNS))
    found = set(zip(table["stage"], table["seal_sha256"]))
    l12._match("HOLD table seal", found, {(HOLD, sealed.sha256)})
    places = ["view", "arm", "condition", "alpha"]
    arms, pairs = (table[table["record"] == name] for name in (r0.ARM, r0.CONTRAST))
    keys = list(arms[places].itertuples(index=False, name=None))
    l12._match("HOLD table arms", keys, list(KEYS))
    found = list(pairs[[*places, "metric"]].itertuples(index=False, name=None))
    metrics = r0.ALARM, b03.ALARM_ANY
    l12._match("HOLD table contrasts", found, [(*key, name) for key in PAIRED for name in metrics])
    l12._match("HOLD table status", set(table["status"]), {COMPLETE})
    risks = arms[list(b03.RISK)].to_numpy(dtype=float)
    l12._match("HOLD table finite risks", bool(((risks >= 0.0) & (risks <= 1.0)).all()), True)
    return dict(zip(keys, arms[list(b03.RISK)].to_dict("records"))), e0._sha256(data)


def hold(root, seal):
    """HOLD table at the sealed composites."""
    sealed = read_seal(seal)
    fits = refit(root, sealed)
    pair = b03.load_pair(root, HOLD, sealed.body["lineage"])
    return build_table(HOLD, sealed, *audit(pair, sealed, fits))


def alt(root, seal, hold_table):
    """ALT table; the HOLD table of this seal is checked before any ALT file is read."""
    sealed = read_seal(seal)
    risks, digest = read_hold(hold_table, sealed)
    fits = refit(root, sealed)
    found = audit(load_changed(root, sealed), sealed, fits)
    return build_table(ALT, sealed, *found, risks=risks, hold_csv_sha256=digest)


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B05 fixed covariance-lift pilot")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("seal", "hold", "alt"):
        options = stages.add_parser(stage)
        options.add_argument("--cache-root", type=Path, required=True,
                             help="local directory of the B01 cohort directories")
        options.add_argument("--output", type=Path, required=True, help="new file of this stage")
        if stage != "seal":
            options.add_argument("--seal", type=Path, required=True, help="file of stage seal")
        if stage == "alt":
            options.add_argument("--hold-table", type=Path, required=True,
                                 help="published HOLD table of the same seal")
    args, started = parser.parse_args(argv), time.perf_counter()
    e0._check_new(args.output)
    if args.stage == "seal":
        seal = make_seal(args.cache_root)
        b03.write_seal(seal, args.output)
        for row in seal["cuts"]:
            cut = row["cut"]
            print(f"{row['view']} {row['arm']} alpha={cut['alpha']} rank={row['rank']} "
                  f"boundary={cut['boundary']:.6g} binding={'+'.join(cut['binding'])}")
        print(f"{args.output.name} seal_sha256={seal['seal_sha256']}")
    else:
        if args.stage == "hold":
            table = hold(args.cache_root, args.seal)
        else:
            table = alt(args.cache_root, args.seal, args.hold_table)
        digest = e0.publish(table, args.output)
        print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
