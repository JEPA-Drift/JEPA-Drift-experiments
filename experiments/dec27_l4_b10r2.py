"""B10-R2 HOLD risks, ALT caches and paired interactions of one locked new world, 111 or 112.

CLI: python -m experiments.dec27_l4_b10r2 STAGE (--world-id {111,112} | --smoke)
     --publication-dir DIR --stage-sha256 HEX --cache-root DIR --seal JSON --seal-sha256 HEX [...]
    hold       --output CSV: the HOLD table
    cache-alt  --hold-table CSV --hold-sha256 HEX --cohort NAME --checkpoint-dir DIR
               --device cuda:0 --code-commit SHA: one new ALT cohort, encoded on the GPU
    alt        --hold-table CSV --hold-sha256 HEX --output CSV: ALT arms and interactions
Exit status is 0 for a complete stage. Any mismatch raises and publishes no table. Nothing is
fitted or selected on HOLD or ALT, resealed or overwritten.

Order: one call reads one world. B10-R1 checks the publication, the seal against its external
digest, NORM and the CAL manifests. HOLD is refused once an ALT cohort exists. Both ALT stages
first check the exact published HOLD table: its file digest, all 32 arms, the seal and the HOLD
manifests of this world, no invalid path, and risks that follow from the counts. Only then is an
ALT file opened or an ALT row drawn. A scored role has its raw rows drawn again and compared.

Arms: four views, two detectors, two regimes and two policies. Both cutoffs read one scoring of
each path. Crossing is strict, nothing resets at the onset, and a path without finite scores from
the first score tick on stops the stage. COMPOSITE is primary and takes no regime. KNOWN_REGIME
is secondary and uses the declared regime, a privilege that a deployed detector lacks.

Interaction: for a comparator R,
    D = (JEPA_accumulated - R_accumulated) - (JEPA_two_window - R_two_window)
with DIAGONAL_LR_JS as the accumulated and MEAN_BANK as the two-window score. The signs are
averaged first, so D is one value per base. LOSS is the registered metric. It counts from tick
125 and is 125 for a prealarm, late or missing alarm. USEFUL and PREALARM describe the same arms.
tier is fixed by the design: PRIMARY for RECONSTRUCTION and PCA under PRIVATE_SCALE_X2 and
COMPOSITE, SECONDARY for the same pairs under KNOWN_REGIME, DIAGNOSTIC for CLEAN and for
SHUFFLED_JEPA. A null or reversed D keeps its row, and a constant D gets no interval.

Files: the tables hold aggregates and digests. The first hits of each role stay under
--cache-root with the private arrays, and hits_csv_sha256 identifies them.

Reading: one world and one fit, conditional on both and on CAL. Intervals are pointwise, and all
rows of a table share bases. Equal nominal levels do not make attained risks equal, so read each
D beside its four HOLD risks. Two worlds are two separate results and are not pooled here.
"""
import argparse
import io
import time
from functools import partial
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_b06_outcomes as b06r
from experiments import dec27_l4_b07 as b07
from experiments import dec27_l4_b10k as b10k
from experiments import dec27_l4_b10r1 as r1
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CLEAN, HOLD, MEAN, ONSET, PRIVATE_SCALE_X2, TICKS
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, SHUFFLED_JEPA
from experiments.masked_night_train import COMPLETE

SCHEMA, INTERACTION = "B10_OUTCOMES_V1", "INTERACTION"
PRIMARY, SECONDARY, DIAGNOSTIC = "PRIMARY", "SECONDARY", "DIAGNOSTIC"
KEYS = tuple(product(r1.VIEWS, r1.DETECTORS, b01.STRATA, b06.POLICIES))
KEY = ("view", "detector", "condition", "policy")
# Comparator, condition and policy of every interaction, the primary ones first.
PLACES = tuple(product((RECONSTRUCTION, risk.PCA, SHUFFLED_JEPA), (PRIVATE_SCALE_X2, CLEAN),
                       (b06.COMPOSITE, b06.KNOWN)))
# Local first-hit files under the cache root.
HITS = {HOLD: "hold-first-hits.csv", ALT: "alt-first-hits.csv"}
SIDE = ("state_sha256", "transform_sha256", "codes_sha256", "n_active")
CUT = ("boundary", "binding_strata")
HELD = (*b03.RISK, "hold_n_alarm_any", "hold_n_base")
# Columns that the publication, the seal and the manifests decide.
FIXED = (
    "schema", "scope", "design", "b10k_stage_sha256", "seal_sha256", "hold_csv_sha256",
    "ia_commit", "score_source_sha256", *b02.SOURCE, *l12.HORIZON, "sign_axis", "crossing",
    "primary_risk", "risk_equivalence", "anytime_validity", "record", "view", *SIDE, "detector",
    "windows", "alpha", "rank_level", "n_cal", "condition", "first_replicate", "n_base",
    *b06r.INPUTS, "policy", "regime_input", *CUT)
LINKS = ("outcome_source_sha256", "hits_csv_sha256")
COUNTS = (*(f"n_{part}_{side}" for part, side in product(b03.PARTS[:3], b03.SIDES)),
          "n_alarm_any", "n_invalid_any")
READINGS = ("mean", "n_prealarm", *HELD, *CUT)
COLUMNS = {
    HOLD: (*FIXED, *LINKS, "status", *COUNTS, *b03.RISK),
    ALT: (
        *FIXED, *LINKS, "status", *HELD,
        *(f"n_{part}_{side}" for part, side in product(b03.PARTS, b03.SIDES)), "useful_recall",
        "prealarm_rate", "mean_loss", "n_delay_base", "mean_delay", "tier", "reference_view",
        *(f"reference_{name}" for name in SIDE), "reference_detector", "reference_windows",
        "metric", "sign_favoring_jepa", "reading", "interval_scope",
        *(f"{arm}_{name}" for arm, name in product(b07.ARMS, READINGS)), "accumulated_delta",
        "two_window_delta", *b07.PAIRED, "n_positive", "n_negative", "n_zero")}


def tier(comparator, condition, policy):
    """Label of one interaction place that the locked design gives, before any outcome."""
    if comparator == SHUFFLED_JEPA or condition == CLEAN:
        return DIAGNOSTIC
    return PRIMARY if policy == b06.COMPOSITE else SECONDARY


def source_sha256():
    """Digest of this file and of the two outcome modules it reuses, which no seal pins."""
    files = [Path(__file__), *(Path(part.__file__) for part in (b06r, b07))]
    return risk._json_sha256({file.name: e0._sha256(file.read_bytes()) for file in files})


def by_stratum(manifests):
    """{stratum: manifest} of the {directory: manifest} of one role."""
    return {manifest["stratum"]: manifest for manifest in manifests.values()}


def load_alt(study):
    """{stratum: b02.Cache} of ALT, if its raw rows are the declared MEAN paths and reflections."""
    manifests, fields = r1.read_role(study, ALT), {"input_sha256": TICKS, "prefix_sha256": ONSET}
    target = d0.make_target(study.world, MEAN, b01.KL)
    for name, manifest in manifests.items():
        cohort, shape = r1.COHORTS[study.scope][name], manifest["shape"][:2]
        digests = {field: b01._stream_digest((*shape, ticks, d0.OBS_DIM))
                   for field, ticks in fields.items()}
        for base in range(*manifest["base_range"]):
            block = b01.draw_base(study.world, cohort, target, base)
            null, changed = d0.sample_pair(study.world, target, replicate=base)
            path = r0.apply_stratum(changed[None], cohort.stratum, study.world.nonlinear)[0]
            paired = np.array_equal(block, np.stack([path, -path]))
            if not paired or not np.array_equal(path[:ONSET], null[:ONSET]):
                raise ValueError(f"{name} base {base} is not the reflected pair of one change")
            for field, ticks in fields.items():
                digests[field].update(block[:, :ticks].tobytes())
        for field, digest in digests.items():
            l12._match(f"{name} raw {field}", digest.hexdigest(), manifest[field])
    return {manifest["stratum"]: b03.open_arrays(study.root, name, manifest)
            for name, manifest in manifests.items()}


def audit(study, role, sealed, fits):
    """({stratum: manifest}, {key of KEYS: (base, sign) first hits}) from one scoring pass."""
    caches = load_alt(study) if role == ALT else r1.load_role(study, role)
    hits = {}
    for view, (stratum, cache) in product(r1.VIEWS, caches.items()):
        read = partial(b06r.first_hits, sealed.cuts, view, stratum)
        for detector, found in r1.scan(fits[view], cache.arrays[view], read).items():
            for column, policy in enumerate(b06.POLICIES):
                hits[view, detector, stratum, policy] = found[:, :, column]
    return {stratum: cache.manifest for stratum, cache in caches.items()}, hits


def hits_table(sealed, manifests, hits):
    """Local first hit and status of every path at both cutoffs of every arm."""
    parts = []
    for key in KEYS:
        found, manifest = hits[key].reshape(-1), manifests[key[2]]
        bases = np.arange(*manifest["base_range"])
        parts.append(pd.DataFrame({
            "seal_sha256": sealed.sha256, "world_id": manifest["generator"]["world_id"],
            "role": manifest["role"], "target": manifest["target"], **dict(zip(KEY, key)),
            "base_id": np.repeat(bases, len(b01.SIGNS)), "sign": np.tile(b01.SIGNS, len(bases)),
            "first_hit": pd.Series(found, dtype="Int64").where(found > 0),
            "status": np.where(found > 0, risk.ALARM, risk.NO_ALARM)}))
    return pd.concat(parts, ignore_index=True)


def outline(study, sealed, manifests, hold_sha256=None):
    """{key of KEYS: FIXED fields} of one role, from the checked seal and manifests alone."""
    body, rows = sealed.body, {}
    fixed = body["design"]
    shared = {
        "schema": SCHEMA, "scope": study.scope, "design": fixed["design"],
        "b10k_stage_sha256": study.tables["stage_sha256"], "seal_sha256": sealed.sha256,
        "hold_csv_sha256": hold_sha256, "ia_commit": fixed["ia_commit"],
        "score_source_sha256": risk._json_sha256(fixed["sources"]),
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, **l12.HORIZON,
        "sign_axis": b03.SIGN_AXIS, "crossing": fixed["crossing"], "primary_risk": b03.RISK[1],
        "risk_equivalence": fixed["risk_equivalence"],
        "anytime_validity": fixed["anytime_validity"], "record": r0.ARM}
    for key in KEYS:
        view, detector, stratum, policy = key
        manifest, transform = manifests[stratum], body["transforms"][view]
        cut, (first, stop) = b06r.cut_of(sealed.cuts, *key), manifest["base_range"]
        rows[key] = {
            **shared, **dict(zip(KEY, key)), "regime_input": b06.POLICIES[policy],
            "state_sha256": manifest["views"][view]["state_sha256"],
            "codes_sha256": manifest["views"][view]["codes_sha256"],
            "transform_sha256": transform["transform_sha256"], "n_active": transform["n_active"],
            "windows": " ".join(map(str, b03.WINDOWS[detector])), "alpha": cut.alpha,
            "rank_level": cut.rank_level, "n_cal": cut.n_base, "first_replicate": first,
            "n_base": stop - first, **{name: manifest[name] for name in b06r.INPUTS},
            "boundary": cut.boundary, "binding_strata": " ".join(cut.binding)}
    return rows


def hold_table(study, sealed, manifests, hits):
    """HOLD counts and attained risks of every arm."""
    fixed = outline(study, sealed, manifests)
    rows = [{**fixed[key], **b03.arm_fields(HOLD, hits[key])} for key in KEYS]
    table = pd.DataFrame(rows, columns=list(COLUMNS[HOLD]))
    return table.assign(outcome_source_sha256=source_sha256())


def read_hold(path, digest, study, sealed):
    """{key of KEYS: HELD fields} of the exact, complete HOLD table of this seal and world.

    The HOLD manifests give every FIXED column, and the counts give the risks. No ALT file is read.
    """
    data = Path(path).read_bytes()
    l12._match("HOLD file sha256", e0._sha256(data), digest)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    fixed = outline(study, sealed, by_stratum(r1.read_role(study, HOLD)))
    text = pd.DataFrame(list(fixed.values()), columns=list(FIXED)).to_csv(index=False)
    expected = pd.read_csv(io.StringIO(text), float_precision="round_trip")
    l12._match("HOLD columns", list(table), list(COLUMNS[HOLD]))
    l12._match("HOLD rows", len(table), len(KEYS))
    for name in FIXED:
        l12._match(f"HOLD {name} agreement", table[name].equals(expected[name]), True)
    for name in LINKS:
        l12._match(f"HOLD {name} values", table[name].nunique(), 1)
    l12._match("HOLD count types", {table[name].dtype.kind for name in COUNTS}, {"i"})
    held = {}
    for key, row in zip(KEYS, table.to_dict("records")):
        place, n_base = f"HOLD {' '.join(key)}", row["n_base"]
        pos, neg, either = (row[f"n_alarm_{name}"] for name in (*b03.SIDES, "any"))
        invalid = [row[f"n_invalid_{name}"] for name in (*b03.SIDES, "any")]
        l12._match(f"{place} status", row["status"], COMPLETE)
        l12._match(f"{place} invalid first hits", invalid, [0, 0, 0])
        paths = [pos + row["n_no_alarm_pos"], neg + row["n_no_alarm_neg"]]
        l12._match(f"{place} paths by sign", paths, [n_base, n_base])
        bounded = max(pos, neg) <= either <= min(n_base, pos + neg)
        l12._match(f"{place} base-any count in range", bounded, True)
        attained = dict(zip(b03.RISK, ((pos + neg) / (2 * n_base), either / n_base)))
        l12._match(f"{place} risks", {name: row[name] for name in b03.RISK}, attained)
        held[key] = {**attained, "hold_n_alarm_any": either, "hold_n_base": n_base}
    return held


def open_alt(study, seal, seal_sha256, hold_path, hold_sha256):
    """(b03.Sealed, {view: Fit}, HELD fields) once the published HOLD table permits ALT."""
    sealed, fits = r1.verify_seal(seal, study, seal_sha256)
    held = read_hold(hold_path, hold_sha256, study, sealed)
    r1.check_root(study, ())
    return sealed, fits, held


def interaction_rows(place, arms, values):
    """One row per metric of one place, beside the cutoffs and HOLD risks of its four arms."""
    comparator, condition, policy = place
    sides = product((kernels.DIAGONAL, monitor.MEAN_BANK), (JEPA, comparator))
    keys = {arm: (view, detector, condition, policy)
            for arm, (detector, view) in zip(b07.ARMS, sides)}
    left, right, bank = (arms[keys[arm]] for arm in b07.ARMS[:3])
    row = {
        **{name: left[name] for name in FIXED if name not in CUT}, "record": INTERACTION,
        "status": COMPLETE, "tier": tier(*place), "reference_view": comparator,
        **{f"reference_{name}": right[name] for name in SIDE},
        "reference_detector": monitor.MEAN_BANK, "reference_windows": bank["windows"],
        "reading": b07.READING, "interval_scope": b07.INTERVAL_SCOPE}
    for arm, key in keys.items():
        row.update({f"{arm}_{name}": arms[key][name] for name in (*HELD, *CUT)})
        row[f"{arm}_n_prealarm"] = arms[key]["n_prealarm_pos"] + arms[key]["n_prealarm_neg"]
    for metric, favors in b07.FAVORS_JEPA.items():
        four = {arm: values[key][metric] for arm, key in keys.items()}
        means = {f"{arm}_mean": found.mean() for arm, found in four.items()}
        yield {**row, "metric": metric, "sign_favoring_jepa": favors, **means,
               **b07.interaction(**four)}


def alt_table(study, sealed, manifests, hits, held, hold_sha256):
    """ALT arms beside their HOLD risks, then every interaction of PLACES, whatever its sign."""
    fixed = outline(study, sealed, manifests, hold_sha256)
    arms = {key: {**fixed[key], **held[key], **b03.arm_fields(ALT, hits[key])} for key in KEYS}
    values = {key: b03.base_values(ALT, hits[key]) for key in KEYS}
    rows = [*arms.values(),
            *(row for place in PLACES for row in interaction_rows(place, arms, values))]
    table = pd.DataFrame(rows, columns=list(COLUMNS[ALT]))
    return table.assign(outcome_source_sha256=source_sha256())


def report(role, table):
    """Print the attained risk of every HOLD arm, or every LOSS interaction, in table order."""
    if role == HOLD:
        for row in table.itertuples():
            print(f"{row.view} {row.detector} {row.condition} {row.policy} "
                  f"base_any={row.n_alarm_any}/{row.n_base} risk={row.hold_risk_base_any:.6g}")
        return
    for row in table[table["metric"] == r0.LOSS].itertuples():
        print(f"{row.tier} {row.view}-{row.reference_view} {row.condition} {row.policy} "
              f"loss_delta={row.delta:.4f} lo95={row.lo95} hi95={row.hi95}")


def _parser():
    """Command-line parser of the three stages."""
    parser = argparse.ArgumentParser(description="B10-R2 outcomes of one locked new world")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("hold", "cache-alt", "alt"):
        options = stages.add_parser(stage)
        world = options.add_mutually_exclusive_group(required=True)
        world.add_argument("--world-id", type=int, choices=b10k.WORLD_IDS)
        world.add_argument("--smoke", action="store_true", help="few bases of the smoke world")
        options.add_argument("--publication-dir", type=Path, required=True,
                             help="reviewed B10-K directory of this world")
        options.add_argument("--stage-sha256", type=r1._digest, required=True,
                             help="reviewed digest of its stage.json")
        options.add_argument("--cache-root", type=Path, required=True,
                             help="local B10-R1 directory of the cohorts of this world")
        options.add_argument("--seal", type=Path, required=True, help="CAL seal of this world")
        options.add_argument("--seal-sha256", type=r1._digest, required=True,
                             help="seal_sha256 of the published record")
        if stage != "hold":
            options.add_argument("--hold-table", type=Path, required=True,
                                 help="published HOLD table of this world")
            options.add_argument("--hold-sha256", type=r1._digest, required=True,
                                 help="published SHA-256 of that file")
        if stage != "cache-alt":
            options.add_argument("--output", type=Path, required=True,
                                 help="new table outside the cache root")
            continue
        options.add_argument("--cohort", choices=b03.PAIRS[ALT], required=True)
        options.add_argument("--checkpoint-dir", type=Path, required=True,
                             help="private B10-K directory of this world")
        options.add_argument("--device", required=True, help="cuda:0, or cpu with --smoke")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser, started = _parser(), time.perf_counter()
    args = parser.parse_args(argv)
    role, writes = ALT if args.stage == "alt" else HOLD, args.stage == "cache-alt"
    local = args.cache_root / (args.cohort if writes else HITS[role])
    if not writes:
        if args.cache_root.resolve() in args.output.resolve().parents:
            parser.error("--output must be outside --cache-root, which stays local")
        e0._check_new(args.output)
    e0._check_new(local)
    study = r1.open_study(args.world_id, args.cache_root, args.publication_dir, args.stage_sha256)
    if args.stage == "hold":
        r1.check_root(study, (ALT,))
        sealed, fits = r1.verify_seal(args.seal, study, args.seal_sha256)
    else:
        sealed, fits, held = open_alt(
            study, args.seal, args.seal_sha256, args.hold_table, args.hold_sha256)
    if writes:
        manifest = r1.write_cache(study, args.cohort, checkpoint_dir=args.checkpoint_dir,
                                  device=args.device, code_commit=args.code_commit)
        print(f"{study.scope} world_id={study.world.world_id} {args.cohort} "
              f"shape={manifest['shape']} input_sha256={manifest['input_sha256']}")
    else:
        manifests, hits = audit(study, role, sealed, fits)
        if role == HOLD:
            table = hold_table(study, sealed, manifests, hits)
        else:
            table = alt_table(study, sealed, manifests, hits, held, args.hold_sha256)
        table["hits_csv_sha256"] = e0.publish(hits_table(sealed, manifests, hits), local)
        digest = e0.publish(table, args.output)
        report(role, table)
        print(f"{study.scope} world_id={study.world.world_id} {args.output.name} "
              f"rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
