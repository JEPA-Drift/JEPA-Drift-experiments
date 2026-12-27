"""B-PARITY-2-R: HOLD and ALT outcomes of the nine sealed arms at both endpoints.

CLI: python -m experiments.dec27_l4_parity_outcomes STAGE --lineage-root DIR --cache-root DIR
     --seal JSON --seal-sha256 HEX [...]
    hold       --output CSV: the HOLD table
    cache-alt  --hold-table CSV --hold-sha256 HEX --cohort NAME --source-csv CSV
               --checkpoint-dir DIR --device cuda:0 --code-commit SHA [--cost-output JSON]:
               one new ALT cohort, then the timing probe if asked
    alt        --hold-table CSV --hold-sha256 HEX --output CSV [--base-output CSV]: the ALT table
Each stage takes --smoke for the SMOKE_ONLY keys of B-PARITY-2-K. Exit status is 0 for a complete
stage. Any mismatch raises and publishes no table. Nothing is fitted on HOLD or ALT, resealed or
overwritten.

Order: the published seal and NORM are verified first. The B-PARITY-2-K cache stage writes HOLD.
ALT is drawn or opened only after the complete HOLD table has the published file digest, names
this seal and the HOLD manifests under --cache-root, and holds risks that follow from its counts.

Scoring: each coded path is scored once per arm, and all four cutoffs read those scores. Odd and
PCA4 codes exist in bounded chunks only. Crossing is strict, nothing resets at the onset, and a
nonfinite score stops the stage, so no first hit is invalid.

Endpoints: BASE_ANY counts a HOLD base if either sign alarms. Its ALT loss, useful first-hit rate
and prealarm rate average both signs within a base, as in B03, at the cutoff calibrated for both.
ORIENTATION_PLUS reads sign +1 alone, in HOLD and ALT, at its own cutoff. hold_risk is the risk of
the event that the endpoint was calibrated for. The supplementary_earliest counts partition the
earlier first hit of both signs, for BASE_ANY only, and enter no contrast.

Tables: ARM rows hold one arm, endpoint, condition and policy. CONTRAST rows are arm minus
reference_arm on the same bases: each odd arm minus its own raw arm, and PCA4 minus PCA8.
delta_favoring_arm is the sign of a delta that favors arm. Zero and negative results stay, and a
zero variance gets no interval. Every interval uses one value per base, never one per sign.
sign_scores says whether x and -x scored the same, as they must for an odd arm. Its two endpoints
stay separate rows then too. KNOWN_REGIME reads the declared condition, a diagnostic privilege
that a deployed detector lacks.

Cost: encoder_passes_per_raw_row is 1 for a raw and 2 for an odd arm that runs online at sign +1.
The shared offline cache hides that difference. --cost-output times both on NORM rows of a key of
their own. No stage reads that file.

Reading: one world, conditional on the fits and CAL. Rows share bases and are dependent. Equal
nominal levels do not make two population risks equal, so read a loss beside both hold risks.
"""
import argparse
import io
import math
import time
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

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
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CLEAN, HOLD, MEAN, NORM, OBS_DIM, TICKS, make_target, sample_rows)
from experiments.masked_night_train import COMPLETE

SCHEMA, COST_SCHEMA = "B_PARITY_2_OUTCOMES_V1", "B_PARITY_2_COST_PROBE_V1"
# Cutoffs that read each scored path, in the order of the last axis of its first hits.
CUTS = tuple(product(pc.ENDPOINTS, b06.POLICIES))
PLACES = tuple(product(pc.ENDPOINTS, b01.STRATA, b06.POLICIES))
KEYS = tuple((name, *place) for name, place in product(pc.ARMS, PLACES))
# Each contrasted arm with its reference.
PAIRS = (*((f"{pc.ODD}_{view}{b01.WIDTH}", f"{pc.RAW}_{view}{b01.WIDTH}") for view in b03.VIEWS),
         ("RAW_PCA4", "RAW_PCA8"))
READINGS = {
    (HOLD, pc.BASE_ANY): "EITHER_SIGN_OF_A_BASE",
    (ALT, pc.BASE_ANY): "MEAN_OF_BOTH_SIGNS_OF_A_BASE",
    (HOLD, pc.PLUS): "SIGN_PLUS_OF_A_BASE", (ALT, pc.PLUS): "SIGN_PLUS_OF_A_BASE"}
FAVORING = {r0.ALARM: "NEGATIVE", r0.LOSS: "NEGATIVE", r0.USEFUL: "POSITIVE",
            r0.PREALARM: "NEGATIVE"}
# B03 names of the HOLD readings, which here describe the event of either endpoint.
RENAMED = {"n_alarm_any": "n_alarm_base", "n_invalid_any": "n_invalid_base",
           "hold_risk_base_any": "hold_risk"}
EXACT, WITHIN_RTOL = "EXACTLY_EQUAL", "EQUAL_WITHIN_REFLECTION_RTOL"
UNCONSTRAINED = "NOT_CONSTRAINED"
EARLIEST = ("prealarm", "useful", "late", "no_alarm")
PASSES = {pc.RAW: 1, pc.ODD: 2}
PROBE_REPLICATE, PROBE_REPEATS = 3808000, 20
SIDE = ("arm", "view", "component", "width", "center", "state_sha256", "codes_sha256",
        "transform_sha256", "n_active", "encoder_passes_per_raw_row", "boundary",
        "cutoff_over_clean", "binding_strata")
# Columns that the seal and the manifests decide, then those that the paths decide.
FIXED = (
    "schema", "scope", "design", "profile", "stage", "seal_sha256", "hold_csv_sha256",
    "ia_commit", "score_source_sha256", *b02.SOURCE, *l12.HORIZON, "sign_axis", "crossing",
    "inflation", "cost_scope", "interval_scope", "risk_equivalence", "anytime_validity",
    "detector", "windows", "alpha", "rank_level", "n_cal", "record", "metric",
    "delta_favoring_arm", "endpoint", "calibrated_event", "reading", "policy", "regime_input",
    "condition", "first_replicate", "n_base", *b06r.INPUTS, *SIDE,
    *(f"reference_{name}" for name in SIDE))
MEASURED = (
    "outcome_source_sha256", "base_csv_sha256", "status", "hold_risk", "reference_hold_risk",
    *(f"n_{part}_{side}" for part, side in product(b03.PARTS, b03.SIDES)), "n_alarm_base",
    "n_invalid_base", "useful_recall", "prealarm_rate", "mean_loss", "n_delay_base", "mean_delay",
    *(f"supplementary_earliest_n_{part}" for part in EARLIEST), "sign_scores", "largest_sign_gap",
    "largest_score", "n_pairs", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down",
    "interval")
COLUMNS = (*FIXED, *MEASURED)


def cut_of(cuts, name, endpoint, stratum, policy):
    """Sealed Threshold of one arm and endpoint; only KNOWN_REGIME reads the condition."""
    return cuts[name, endpoint, policy, stratum if policy == b06.KNOWN else None]


def read_signs(endpoint, hits):
    """(base, 2) first hits that an endpoint reads: both signs, or sign +1 in both columns.

    With sign +1 repeated, every B03 mean, count of bases and delay is that of sign +1 alone.
    """
    return hits if endpoint == pc.BASE_ANY else hits[:, [0, 0]]


def earliest(hits):
    """{column: number of bases} for the earlier first hit of both signs of each base."""
    first = np.where(hits > 0, hits, TICKS + 1).min(axis=1)
    found = monitor.alarm_outcomes(np.where(first > TICKS, monitor.NO_ALARM, first))
    return {f"supplementary_earliest_n_{part}": int(found[part].sum()) for part in EARLIEST}


def arm_fields(role, endpoint, hits):
    """Status, counts and base-level readings of (base, sign) first hits at one endpoint."""
    found = b03.arm_fields(role, read_signs(endpoint, hits))
    if endpoint == pc.PLUS:
        found = {name: value for name, value in found.items() if not name.endswith("_neg")}
    if role == HOLD:
        del found["hold_risk_sign_mean"]
    elif endpoint == pc.BASE_ANY:
        found.update(earliest(hits))
    return {RENAMED.get(name, name): value for name, value in found.items()}


def scan(name, fit, codes, cuts):
    """((base, sign, cut) first hits, reflection fields) of one arm, from one kernel pass.

    The checks are those of pc.scan, which keeps the path maxima only.
    """
    odd, parts, gap, largest = pc.ARMS[name].component == pc.ODD, [], 0.0, 0.0
    for start in range(0, len(codes), b03.CHUNK):
        paths = b03.map_paths(fit, pc.arm_codes(name, codes[start:start + b03.CHUNK]))
        if not np.isfinite(paths).all():
            raise ValueError(f"{name} codes must be finite")
        if odd and not np.array_equal(paths[1::2], -paths[::2]):
            raise ValueError(f"{name} mapped codes are not exact negatives")
        scores = b03.score(kernels.DIAGONAL, fit, paths)
        if scores.shape[1] != TICKS or not np.isfinite(scores).all():
            raise ValueError(f"{name} needs finite scores at all {TICKS} ticks")
        gap = max(gap, float(np.abs(scores[::2] - scores[1::2]).max()))
        largest = max(largest, float(scores.max()))
        hits = [monitor.first_alarms(scores, cut) for cut in cuts]
        parts.append(np.stack(hits, axis=1).reshape(-1, len(b01.SIGNS), len(cuts)))
    if odd and not gap <= pc.REFLECTION_RTOL * largest:
        raise ValueError(f"{name} scores differ between signs by {gap:.3g}")
    label = (EXACT if gap == 0.0 else WITHIN_RTOL) if odd else UNCONSTRAINED
    return np.concatenate(parts), {
        "sign_scores": label, "largest_sign_gap": gap, "largest_score": largest}


def check_rows(role, profile, caches):
    """Raise unless the raw rows of one role, drawn again, have the digests of its manifests."""
    if role == HOLD:
        pc.replay(profile, caches)
        return
    world = pc._world()
    target = make_target(world, MEAN, b01.KL)
    for name in pc.NAMES[role]:
        cohort = pc.COHORTS[profile][name]
        _, first, n_base = cohort.key
        digest = b01._stream_digest((n_base, len(b01.SIGNS), TICKS, OBS_DIM))
        for base in range(first, first + n_base):
            digest.update(b01.draw_base(world, cohort, target, base).tobytes())
        expected = caches[cohort.stratum].manifest["input_sha256"]
        l12._match(f"{name} raw input_sha256", digest.hexdigest(), expected)


def audit(root, role, profile, sealed, fits, reference):
    """({stratum: manifest}, {key of KEYS: (base, sign) first hits}, reflection fields).

    Every arm scores each path of its role once. Reflection fields are {(arm, stratum): fields}.
    """
    caches, hits, reflection = pc.load_role(root, role, profile, reference), {}, {}
    check_rows(role, profile, caches)
    for (name, arm), (stratum, cache) in product(pc.ARMS.items(), caches.items()):
        cuts = [cut_of(sealed.cuts, name, endpoint, stratum, policy) for endpoint, policy in CUTS]
        found, reflection[name, stratum] = scan(name, fits[name], cache.arrays[arm.view], cuts)
        for column, (endpoint, policy) in enumerate(CUTS):
            hits[name, endpoint, stratum, policy] = found[:, :, column]
    return {stratum: cache.manifest for stratum, cache in caches.items()}, hits, reflection


def outline(role, sealed, manifests, hold_sha256=None):
    """FIXED fields of every ARM row in the order of KEYS, then of every CONTRAST row."""
    body, fixed = sealed.body, sealed.body["design"]
    shared = {
        "schema": SCHEMA, "scope": l24.INTERFACE["scope"], "design": fixed["design"],
        "profile": fixed["profile"], "stage": role, "seal_sha256": sealed.sha256,
        "hold_csv_sha256": hold_sha256, "ia_commit": fixed["ia_commit"],
        "score_source_sha256": risk._json_sha256(fixed["sources"]),
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, **l12.HORIZON,
        "sign_axis": b03.SIGN_AXIS, "crossing": fixed["crossing"], "inflation": fixed["inflation"],
        "cost_scope": "ONLINE_AT_ORIENTATION_PLUS_WITHOUT_OFFLINE_CACHE_SHARING",
        "interval_scope": "ONE_WORLD_CONDITIONAL_ON_FITS_AND_CAL",
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "detector": fixed["detector"], "windows": " ".join(map(str, fixed["windows"])),
        "alpha": fixed["alpha"], "rank_level": pc.rank_level(fixed["profile"]),
        "n_cal": fixed["n_cal_bases"]}

    def where(endpoint, stratum, policy):
        """Endpoint, policy and cohort of one row."""
        manifest = manifests[stratum]
        first, stop = manifest["base_range"]
        return {**shared, "endpoint": endpoint, "calibrated_event": pc.ENDPOINTS[endpoint],
                "reading": READINGS[role, endpoint], "policy": policy,
                "regime_input": b06.POLICIES[policy], "condition": stratum,
                "first_replicate": first, "n_base": stop - first,
                **{name: manifest[name] for name in b06r.INPUTS}}

    def side(name, endpoint, stratum, policy):
        """SIDE fields of one arm."""
        arm, transform = pc.ARMS[name], body["transforms"][name]
        view = manifests[stratum]["views"][arm.view]
        cut = cut_of(sealed.cuts, name, endpoint, stratum, policy)
        clean = cut_of(sealed.cuts, name, endpoint, CLEAN, b06.KNOWN)
        return {"arm": name, **arm._asdict(), "center": transform["center"],
                "state_sha256": view["state_sha256"], "codes_sha256": view["codes_sha256"],
                "transform_sha256": transform["transform_sha256"],
                "n_active": transform["n_active"],
                "encoder_passes_per_raw_row": PASSES[arm.component], "boundary": cut.boundary,
                "cutoff_over_clean": cut.boundary / clean.boundary,
                "binding_strata": " ".join(cut.binding)}

    rows = [{"record": r0.ARM, **where(*place), **side(name, *place)} for name, *place in KEYS]
    for (left, right), place, metric in product(PAIRS, PLACES, r0.METRICS[role]):
        rows.append({"record": r0.CONTRAST, "metric": metric, **where(*place),
                     "delta_favoring_arm": FAVORING[metric], **side(left, *place),
                     **b06r._reference(side(right, *place))})
    return rows


def build_table(role, sealed, audited, *, risks=None, hold_sha256=None):
    """Table of one role; risks is {key: hold_risk} of the HOLD table, its own if not given."""
    manifests, hits, reflection = audited
    arms = {key: arm_fields(role, key[1], hits[key]) for key in KEYS}
    risks = risks or {key: arms[key]["hold_risk"] for key in KEYS}
    measured = [{**arms[key], "hold_risk": risks[key], **reflection[key[0], key[2]]}
                for key in KEYS]
    for pair, place in product(PAIRS, PLACES):
        left, right = ((name, *place) for name in pair)
        values = [b03.base_values(role, read_signs(place[0], hits[key])) for key in (left, right)]
        for metric in r0.METRICS[role]:
            read = b03.ALARM_ANY if metric == r0.ALARM else metric
            measured.append({"hold_risk": risks[left], "reference_hold_risk": risks[right],
                             **b03.contrast(read, *(found[read] for found in values))})
    source = e0._sha256(Path(__file__).read_bytes())
    rows = zip(outline(role, sealed, manifests, hold_sha256), measured)
    return pd.DataFrame([{**fixed, **found, "outcome_source_sha256": source}
                         for fixed, found in rows], columns=list(COLUMNS))


def base_table(manifests, hits):
    """One row per ALT path and arm with its four first hits: -1 for none, empty if not read."""
    parts = []
    for name, stratum in product(pc.ARMS, b01.STRATA):
        bases = np.arange(*manifests[stratum]["base_range"])
        sign = np.tile(b01.SIGNS, len(bases))
        part = {"arm": name, "condition": stratum, "base_id": np.repeat(bases, len(b01.SIGNS)),
                "sign": sign}
        for endpoint, policy in CUTS:
            first = pd.Series(hits[name, endpoint, stratum, policy].reshape(-1), dtype="Int64")
            read = (sign == b01.SIGNS[0]) | (endpoint == pc.BASE_ANY)
            part[f"first_hit_{endpoint}_{policy}".lower()] = first.where(read)
        parts.append(pd.DataFrame(part))
    return pd.concat(parts, ignore_index=True)


def read_hold(path, digest, root, profile, sealed, reference):
    """{key of KEYS: hold_risk} of the exact, complete HOLD table of this seal.

    The seal and the HOLD manifests under root give every FIXED column. The counts give the risks
    and deltas, and a higher cutoff cannot alarm on more bases than a lower one.
    """
    data = Path(path).read_bytes()
    l12._match("HOLD file sha256", e0._sha256(data), digest)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    manifests = {manifest["stratum"]: manifest for manifest
                 in pc.read_role(root, HOLD, profile, reference).values()}
    text = pd.DataFrame(outline(HOLD, sealed, manifests), columns=list(FIXED)).to_csv(index=False)
    expected = pd.read_csv(io.StringIO(text), float_precision="round_trip")
    l12._match("HOLD columns", list(table), list(COLUMNS))
    l12._match("HOLD rows", len(table), len(expected))
    for name in FIXED:
        l12._match(f"HOLD {name} agreement", table[name].equals(expected[name]), True)
    rows, alarms, risks = table.to_dict("records"), {}, {}
    for key, row in zip(KEYS, rows):
        place, n_base, count = "HOLD " + " ".join(key), row["n_base"], row["n_alarm_base"]
        sides = b03.SIDES if key[1] == pc.BASE_ANY else b03.SIDES[:1]
        signed = [row[f"n_alarm_{side}"] for side in sides]
        counts = [*(row[f"n_alarm_{side}"] + row[f"n_no_alarm_{side}"] for side in sides),
                  *(row[f"n_invalid_{side}"] for side in (*sides, "base"))]
        l12._match(f"{place} status", row["status"], COMPLETE)
        l12._match(f"{place} counts", counts, [n_base] * len(sides) + [0] * (len(sides) + 1))
        unread = all(pd.isna(row[f"n_{part}_neg"]) for part in b03.PARTS[:3])
        l12._match(f"{place} unread sign", unread, key[1] == pc.PLUS)
        bounded = max(signed) <= count <= min(n_base, sum(signed))
        if row["sign_scores"] == EXACT:
            bounded = bounded and set(signed) == {count}
        l12._match(f"{place} base count in range", bounded, True)
        l12._match(f"{place} risk", row["hold_risk"], count / n_base)
        alarms[key], risks[key] = count, row["hold_risk"]
    for place in product(pc.ARMS, pc.ENDPOINTS, b01.STRATA):
        known, composite = ((*place, policy) for policy in (b06.KNOWN, b06.COMPOSITE))
        levels = [cut_of(sealed.cuts, *key).boundary for key in (known, composite)]
        nested = alarms[composite] <= alarms[known]
        if levels[0] == levels[1]:
            nested = alarms[composite] == alarms[known]
        l12._match(f"HOLD {' '.join(place)} policy order", nested, True)
    for (pair, place, metric), row in zip(
            product(PAIRS, PLACES, r0.METRICS[HOLD]), rows[len(KEYS):]):
        left, right = ((name, *place) for name in pair)
        label, count = " ".join((*pair, *place, metric)), alarms[left] - alarms[right]
        carried = [row["hold_risk"], row["reference_hold_risk"]]
        l12._match(f"HOLD {label} risks", carried, [risks[left], risks[right]])
        found = (row["status"], row["n_pairs"], row["discordant_up"] - row["discordant_down"],
                 math.isclose(row["delta"], count / row["n_base"], abs_tol=1e-12))
        l12._match(f"HOLD {label} contrast", found, (COMPLETE, row["n_base"], count, True))
    return risks


def cost_probe(views, device):
    """Median seconds to encode one fixed NORM batch, alone and with its reflection.

    views is {arm: FrozenView}. The first repeat warms the device up and is dropped. The result is
    timing context for one host and no input of any stage.
    """
    rows = sample_rows(pc._world(), NORM, b01.ENCODE_ROWS, replicate=PROBE_REPLICATE)
    device, reflected, found = torch.device(device), -rows, {}
    cuda = device.type == "cuda"

    def seconds(view, *batches):
        """Wall time of the passes, with the device idle at both ends."""
        if cuda:
            torch.cuda.synchronize(device)
        started = time.perf_counter()
        for batch in batches:
            view(batch)
        if cuda:
            torch.cuda.synchronize(device)
        return time.perf_counter() - started

    for arm, view in views.items():
        pairs = [(seconds(view, rows), seconds(view, rows, reflected))
                 for _ in range(PROBE_REPEATS + 1)]
        raw, odd = np.median(pairs[1:], axis=0).tolist()
        found[arm] = {"raw_seconds": raw, "odd_seconds": odd, "odd_over_raw": odd / raw}
    return {
        "schema": COST_SCHEMA, "use": "TIMING_CONTEXT_ONLY", "role": NORM,
        "replicate": PROBE_REPLICATE, "rows_per_batch": b01.ENCODE_ROWS,
        "repeats": PROBE_REPEATS, "dropped_warmup_repeats": 1, "statistic": "MEDIAN",
        "timed": "VIEW_CALLS_WITH_HOST_TRANSFER", "encoder_passes_per_raw_row": PASSES,
        "device": str(device), "synchronized": cuda,
        "device_name": torch.cuda.get_device_name(device) if cuda else device.type,
        "views": found, "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B-PARITY-2 HOLD and ALT outcomes")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("hold", "cache-alt", "alt"):
        options = stages.add_parser(stage)
        options.add_argument("--lineage-root", type=Path, required=True,
                             help="B03 cache root, of which only norm/READY.json is read")
        options.add_argument("--cache-root", type=Path, required=True,
                             help="existing local directory of the B-PARITY-2 cohorts")
        options.add_argument("--seal", type=Path, required=True, help="B-PARITY-2 CAL seal")
        options.add_argument("--seal-sha256", type=pc._digest, required=True,
                             help="seal_sha256 of the published record")
        options.add_argument("--smoke", action="store_true", help="few bases at separate keys")
        if stage != "hold":
            options.add_argument("--hold-table", type=Path, required=True,
                                 help="published HOLD table of the seal")
            options.add_argument("--hold-sha256", type=pc._digest, required=True,
                                 help="published SHA-256 of that file")
        if stage == "alt":
            options.add_argument("--base-output", type=Path,
                                 help="new private CSV of the ALT first hits")
        if stage != "cache-alt":
            options.add_argument("--output", type=Path, required=True, help="new table")
            continue
        options.add_argument("--cohort", choices=pc.NAMES[ALT], required=True)
        options.add_argument("--source-csv", type=Path, required=True, help="L05 table")
        options.add_argument("--checkpoint-dir", type=Path, required=True,
                             help="private L13 directory")
        options.add_argument("--device", required=True, help="cuda:0")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
        options.add_argument("--cost-output", type=Path, help="new JSON file of the timing probe")
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.cache_root.resolve() == args.lineage_root.resolve():
        parser.error("--cache-root must differ from the B03 root")
    if args.stage == "cache-alt":
        outputs = args.cache_root / args.cohort, args.cost_output
    else:
        outputs = args.output, getattr(args, "base_output", None)
    outputs = [path for path in outputs if path is not None]
    if len({path.resolve() for path in outputs}) < len(outputs):
        parser.error("the outputs of a stage must differ")
    for path in outputs:
        e0._check_new(path)
    profile = pc.SMOKE if args.smoke else pc.PRIMARY
    sealed, fits = pc.verify_seal(
        args.seal, args.cache_root, args.lineage_root, profile, args.seal_sha256)
    reference = b03.read_manifest(args.lineage_root, "norm")
    role, published = HOLD, {}
    if args.stage != "hold":
        risks = read_hold(args.hold_table, args.hold_sha256, args.cache_root, profile, sealed,
                          reference)
        role, published = ALT, {"risks": risks, "hold_sha256": args.hold_sha256}
    if args.stage == "cache-alt":
        manifest = pc.write_cache(
            args.cache_root, args.cohort, sealed.body["lineage"], profile,
            source_csv=args.source_csv, checkpoint_dir=args.checkpoint_dir, device=args.device,
            code_commit=args.code_commit)
        print(f"{profile} {args.cohort} shape={manifest['shape']} "
              f"input_sha256={manifest['input_sha256']}")
        if args.cost_output is not None:
            views = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
            b03.write_seal(cost_probe(views, args.device), args.cost_output)
    else:
        audited = audit(args.cache_root, role, profile, sealed, fits, reference)
        table = build_table(role, sealed, audited, **published)
        if role == ALT and args.base_output is not None:
            table["base_csv_sha256"] = e0.publish(base_table(*audited[:2]), args.base_output)
        digest = e0.publish(table, args.output)
        print(f"{profile} {args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
