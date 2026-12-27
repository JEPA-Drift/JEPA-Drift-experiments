"""B06-R outcomes of both calibration policies of the published B06 seal.

CLI: python -m experiments.dec27_l4_b06_outcomes STAGE --norm-root DIR --cache-root DIR
     --seal JSON [...]
    hold       --output CSV: the HOLD table
    cache-alt  --hold-table CSV --hold-sha256 HEX --cohort NAME --source-csv CSV
               --checkpoint-dir DIR --device cuda:0 --code-commit SHA: one new ALT cohort
    alt        --hold-table CSV --hold-sha256 HEX --output CSV: the ALT table
Exit status is 0 for a complete stage. Any mismatch raises and publishes no table. Nothing is
fitted on HOLD or ALT, resealed or overwritten.

Order: the seal, NORM and the complete HOLD table are checked before ALT is drawn or opened. The
table must have the given file digest, name the published seal, match the HOLD manifests under
--cache-root, and hold risks that follow from its own counts.

Policies: KNOWN_REGIME uses the cutoff of the declared condition, a diagnostic privilege that a
deployed detector lacks. COMPOSITE takes no regime. Each path is scored once per view and
detector, and both cutoffs read those scores. Crossing is strict and nothing resets at the onset.
A path without finite scores from the first score tick to the last stops the stage.

Tables: ARM rows hold one view, detector, condition and policy. CONTRAST rows are COMPOSITE minus
KNOWN_REGIME on the same bases, so a positive LOSS delta is a cost of the composite cutoff. In a
binding condition both cutoffs are equal, and the zero contrast is kept without an interval.
hold_risk_base_any is the primary risk and counts a base if either sign alarms, and
hold_risk_sign_mean averages the signs. useful_recall is the useful first-hit rate. Every mean
and interval uses one value per base.

Reading: one world, conditional on the fits and CAL. Rows share bases and are dependent. Equal
nominal levels do not make two population risks equal, so read a loss beside its HOLD risks.
"""
import argparse
import io
import math
import time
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
from experiments import dec27_l4_b06 as b06
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, HOLD, TICKS
from experiments.masked_night_train import COMPLETE

SCHEMA = "B06_OUTCOMES_V1"
# Digest of the published B06 CAL seal, the only one these outcomes belong to.
SEAL_SHA256 = "3e4ee613d237ca24b22ed1f67781387140e6fb3b3645f5d9722d5f3737857808"
PLACES = tuple(product(b06.VIEWS, b03.DETECTORS, b01.STRATA))
KEYS = tuple((*place, policy) for place, policy in product(PLACES, b06.POLICIES))
CONTRASTED = b06.COMPOSITE, b06.KNOWN
METRICS = {HOLD: (r0.ALARM, b03.ALARM_ANY), ALT: r0.METRICS[ALT]}
RISK_OF = dict(zip(METRICS[HOLD], b03.RISK))
INPUTS = ("role", "target", "kl_alt_null", "target_sha256", "code_commit", "input_sha256",
          "prefix_sha256")
POLICY = ("policy", "regime_input", "boundary", "binding_strata")
# Columns that the seal and the manifests decide, then those that the paths decide.
FIXED = (
    "schema", "scope", "design", "stage", "seal_sha256", "hold_csv_sha256", "ia_commit",
    "score_source_sha256", *b02.SOURCE, *l12.HORIZON, "sign_axis", "crossing", "primary_risk",
    "risk_equivalence", "anytime_validity", "record", "metric", "view", "state_sha256",
    "transform_sha256", "n_active", "detector", "windows", "alpha", "rank_level", "n_cal",
    "condition", "first_replicate", "n_base", *INPUTS, "codes_sha256", *POLICY,
    *(f"reference_{name}" for name in POLICY))
MEASURED = (
    "outcome_source_sha256", "status", *b03.RISK, *(f"reference_{name}" for name in b03.RISK),
    *(f"n_{part}_{side}" for part, side in product(b03.PARTS, b03.SIDES)), "n_alarm_any",
    "n_invalid_any", "useful_recall", "prealarm_rate", "mean_loss", "n_delay_base", "mean_delay",
    "n_pairs", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down", "interval")
COLUMNS = (*FIXED, *MEASURED)


def _reference(fields):
    return {f"reference_{name}": value for name, value in fields.items()}


def cut_of(cuts, view, detector, stratum, policy):
    """Sealed Threshold of one arm; only KNOWN_REGIME reads the condition."""
    return cuts[view, detector, policy, stratum if policy == b06.KNOWN else None]


def open_seal(path, norm_root):
    """(b03.Sealed, {view: Fit}, NORM manifest) of the published seal, checked against NORM."""
    sealed, fits = b06.verify_seal(path, norm_root)
    l12._match("published seal", sealed.sha256, SEAL_SHA256)
    return sealed, fits, b03.read_manifest(norm_root, "norm")


def first_hits(cuts, view, stratum, detector, scores):
    """(paths, policy) first hits of both cutoffs on the same scores; a failed path raises."""
    complete = scores.shape[1], bool(np.isfinite(scores[:, monitor.FIRST_TICK - 1:]).all())
    l12._match(f"{view} {detector} {stratum} complete paths", complete, (TICKS, True))
    return np.stack([monitor.first_alarms(scores, cut_of(cuts, view, detector, stratum, policy))
                     for policy in b06.POLICIES], axis=1)


def audit(root, role, sealed, fits, norm):
    """({stratum: manifest}, {key of KEYS: (base, sign) first hits}) from one scoring pass."""
    pair, hits = b06.load_pair(root, role, norm), {}
    for view, (stratum, cache) in product(b06.VIEWS, pair.items()):
        read = partial(first_hits, sealed.cuts, view, stratum)
        for detector, found in b03.scan(fits[view], cache.arrays[view], read).items():
            for column, policy in enumerate(b06.POLICIES):
                hits[view, detector, stratum, policy] = found[:, :, column]
    return {stratum: cache.manifest for stratum, cache in pair.items()}, hits


def outline(role, sealed, manifests, hold_sha256=None):
    """FIXED fields of every ARM row in the order of KEYS, then of every CONTRAST row."""
    body = sealed.body
    shared = {
        "schema": SCHEMA, "scope": l24.INTERFACE["scope"], "design": b06.DESIGN, "stage": role,
        "seal_sha256": sealed.sha256, "hold_csv_sha256": hold_sha256,
        "ia_commit": body["design"]["ia_commit"],
        "score_source_sha256": risk._json_sha256(body["design"]["sources"]),
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, **l12.HORIZON,
        "sign_axis": b03.SIGN_AXIS, "crossing": body["design"]["crossing"],
        "primary_risk": RISK_OF[b03.ALARM_ANY], "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED}

    def where(view, detector, stratum):
        """View, detector and cohort of one row."""
        manifest, transform = manifests[stratum], body["transforms"][view]
        cut = cut_of(sealed.cuts, view, detector, stratum, b06.COMPOSITE)
        first, stop = manifest["base_range"]
        return {**shared, "view": view, "detector": detector, "condition": stratum,
                "state_sha256": manifest["views"][view]["state_sha256"],
                "codes_sha256": manifest["views"][view]["codes_sha256"],
                "transform_sha256": transform["transform_sha256"],
                "n_active": transform["n_active"],
                "windows": " ".join(map(str, b03.WINDOWS[detector])), "alpha": cut.alpha,
                "rank_level": cut.rank_level, "n_cal": cut.n_base, "first_replicate": first,
                "n_base": stop - first, **{name: manifest[name] for name in INPUTS}}

    def side(place, policy):
        """POLICY fields of one arm."""
        cut = cut_of(sealed.cuts, *place, policy)
        return {"policy": policy, "regime_input": b06.POLICIES[policy],
                "boundary": cut.boundary, "binding_strata": " ".join(cut.binding)}

    rows = [{"record": r0.ARM, **where(*place), **side(place, policy)}
            for *place, policy in KEYS]
    for place, metric in product(PLACES, METRICS[role]):
        left, right = (side(place, policy) for policy in CONTRASTED)
        rows.append({"record": r0.CONTRAST, "metric": metric, **where(*place), **left,
                     **_reference(right)})
    return rows


def build_table(role, sealed, manifests, hits, *, risks=None, hold_sha256=None):
    """Table of one role; risks is {key: RISK fields} of HOLD, its own if not given."""
    arms = {key: b03.arm_fields(role, hits[key]) for key in KEYS}
    risks = risks or {key: {name: arms[key][name] for name in b03.RISK} for key in KEYS}
    measured = [{**risks[key], **arms[key]} for key in KEYS]
    for place in PLACES:
        left, right = ((*place, policy) for policy in CONTRASTED)
        values, reference = (b03.base_values(role, hits[key]) for key in (left, right))
        measured.extend({**risks[left], **_reference(risks[right]),
                         **b03.contrast(metric, values[metric], reference[metric])}
                        for metric in METRICS[role])
    source = e0._sha256(Path(__file__).read_bytes())
    rows = zip(outline(role, sealed, manifests, hold_sha256), measured)
    return pd.DataFrame([{**fixed, **found, "outcome_source_sha256": source}
                         for fixed, found in rows], columns=list(COLUMNS))


def read_hold(path, digest, root, sealed, norm):
    """{key of KEYS: RISK fields} of the exact, complete HOLD table of this seal.

    The HOLD manifests under root give every FIXED column. The counts give the risks and deltas.
    """
    data = Path(path).read_bytes()
    l12._match("HOLD file sha256", e0._sha256(data), digest)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    manifests = {stratum: b06.read_manifest(root, name, norm)
                 for stratum, name in zip(b01.STRATA, b03.PAIRS[HOLD])}
    text = pd.DataFrame(outline(HOLD, sealed, manifests), columns=list(FIXED)).to_csv(index=False)
    expected = pd.read_csv(io.StringIO(text), float_precision="round_trip")
    l12._match("HOLD columns", list(table), list(COLUMNS))
    l12._match("HOLD rows", len(table), len(expected))
    for name in FIXED:
        l12._match(f"HOLD {name} agreement", table[name].equals(expected[name]), True)
    rows, risks = table.to_dict("records"), {}
    for key, row in zip(KEYS, rows):
        place, n_base = " ".join(key), row["n_base"]
        pos, neg, either = (row[f"n_alarm_{name}"] for name in (*b03.SIDES, "any"))
        counts = [pos + row["n_no_alarm_pos"], neg + row["n_no_alarm_neg"],
                  *(row[f"n_invalid_{name}"] for name in (*b03.SIDES, "any"))]
        l12._match(f"HOLD {place} status", row["status"], COMPLETE)
        l12._match(f"HOLD {place} counts", counts, [n_base, n_base, 0, 0, 0])
        bounded = max(pos, neg) <= either <= min(n_base, pos + neg)
        l12._match(f"HOLD {place} base-any count in range", bounded, True)
        risks[key] = {name: row[name] for name in b03.RISK}
        attained = dict(zip(b03.RISK, ((pos + neg) / (2 * n_base), either / n_base)))
        l12._match(f"HOLD {place} risks", risks[key], attained)
    for (place, metric), row in zip(product(PLACES, METRICS[HOLD]), rows[len(KEYS):]):
        sides = [risks[(*place, policy)] for policy in CONTRASTED]
        carried = [{name: row[f"{prefix}{name}"] for name in b03.RISK}
                   for prefix in ("", "reference_")]
        label = " ".join((*place, metric))
        l12._match(f"HOLD {label} risks", carried, sides)
        delta = sides[0][RISK_OF[metric]] - sides[1][RISK_OF[metric]]
        found = row["status"], row["n_pairs"], math.isclose(row["delta"], delta, abs_tol=1e-12)
        l12._match(f"HOLD {label} contrast", found, (COMPLETE, row["n_base"], True))
    return risks


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B06 HOLD and ALT outcomes of both policies")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("hold", "cache-alt", "alt"):
        options = stages.add_parser(stage)
        options.add_argument("--norm-root", type=Path, required=True,
                             help="B03 cache root with the norm directory")
        options.add_argument("--cache-root", type=Path, required=True,
                             help="existing local directory of the B06 cohorts")
        options.add_argument("--seal", type=Path, required=True, help="published B06 seal")
        if stage != "hold":
            options.add_argument("--hold-table", type=Path, required=True,
                                 help="published HOLD table of the seal")
            options.add_argument("--hold-sha256", required=True,
                                 help="published SHA-256 of that file")
        if stage != "cache-alt":
            options.add_argument("--output", type=Path, required=True, help="new table")
            continue
        options.add_argument("--cohort", choices=b03.PAIRS[ALT], required=True)
        options.add_argument("--source-csv", type=Path, required=True, help="L05 table")
        options.add_argument("--checkpoint-dir", type=Path, required=True,
                             help="private L13 directory")
        options.add_argument("--device", required=True, help="cuda:0")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.cache_root.resolve() == args.norm_root.resolve():
        parser.error("--cache-root must differ from the B03 root")
    writes = args.stage == "cache-alt"
    e0._check_new(args.cache_root / args.cohort if writes else args.output)
    sealed, fits, norm = open_seal(args.seal, args.norm_root)
    role, published = HOLD, {}
    if args.stage != "hold":
        risks = read_hold(args.hold_table, args.hold_sha256, args.cache_root, sealed, norm)
        role, published = ALT, {"risks": risks, "hold_sha256": args.hold_sha256}
    if writes:
        manifest = b06.write_cache(
            args.cache_root, args.cohort, sealed.body["lineage"], source_csv=args.source_csv,
            checkpoint_dir=args.checkpoint_dir, device=args.device, code_commit=args.code_commit)
        print(f"{args.cohort} shape={manifest['shape']} input_sha256={manifest['input_sha256']}")
    else:
        found = audit(args.cache_root, role, sealed, fits, norm)
        table = build_table(role, sealed, *found, **published)
        digest = e0.publish(table, args.output)
        print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
