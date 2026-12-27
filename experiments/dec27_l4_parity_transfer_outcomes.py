"""B-PARITY-3-R: primary HOLD and ALT outcomes of the frozen W101 encoders on W113 returns.

CLI: python -m experiments.dec27_l4_parity_transfer_outcomes STAGE --lineage-root DIR
     --cache-root DIR --seal JSON --seal-sha256 HEX [...]
    hold       --output CSV: the HOLD table
    cache-alt  --hold-table CSV --hold-sha256 HEX --cohort NAME --source-csv CSV
               --checkpoint-dir DIR --device cuda:0 --code-commit SHA: one new ALT cohort
    alt        --hold-table CSV --hold-sha256 HEX --output CSV [--base-output CSV]: the ALT table
Each stage takes --smoke for the SMOKE_ONLY keys of B-PARITY-3-K. Exit status is 0 for a complete
stage. Any mismatch raises and publishes no table. Nothing is fitted on HOLD or ALT, resealed or
overwritten.

Order: every stage first scores NORM and CAL again, which must give the published W113 seal. The
B-PARITY-3-K cache stage writes HOLD. The HOLD table is refused once an ALT cohort exists. ALT is
drawn or opened only after the complete HOLD table has the published file digest, names this seal,
this code and the HOLD manifests under --cache-root, and holds only what its counts imply.

Worlds: encoder_source_* is W101, whose frozen states and bases every row names by digest.
return_generator_* is W113. No column names a world without its part.

Raw rows are drawn again in both roles. Each base must be one observed path and then its exact
reflection. An ALT path must equal its null twin before the onset, so both conditions share that
prefix. The manifest check gives the digest of the W113 MEAN target.

Scores, endpoints, contrasts and costs come from the functions of B-PARITY-2-R. BASE_ANY counts a
HOLD base if either sign alarms and averages both signs of a base in ALT. ORIENTATION_PLUS reads
sign +1 in both roles, at its own cutoff. Every interval uses one value per base. KNOWN_REGIME
reads the declared condition, a diagnostic privilege that a deployed detector lacks. Adverse,
null and reversed contrasts keep their rows.

Separate: the asymmetric null and the estimated center follow in a module of their own, whatever
the sign or significance here. A HOLD table names the digests of this file and of B-PARITY-2-R,
so ALT needs the code that wrote it.

Reading: one return world, conditional on the transferred fits and on CAL. Rows share bases and
are dependent. Equal nominal levels do not make two population risks equal, so read a loss beside
both hold risks. --base-output has single first hits and stays local, as do the code arrays.
"""
import argparse
import io
import math
import time
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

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
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, HOLD, OBS_DIM, ONSET, TICKS

SCHEMA = "B_PARITY_3_PRIMARY_OUTCOMES_V1"
LABELS = {
    "schema": SCHEMA, "analysis": "PRIMARY_SYMMETRIC_RETURNS",
    "sensitivity": "ASYMMETRIC_NULL_AND_ESTIMATED_CENTER_IN_A_SEPARATE_DELIVERY",
    "transfer_schema": pt.TRANSFER_SCHEMA,
    "interval_scope": "ONE_RETURN_WORLD_CONDITIONAL_ON_TRANSFERRED_FITS_AND_CAL"}
# The shared columns name one world without its part, so both worlds get their own columns here.
WORLD, BASIS = ("seed", "world_id", "cell"), "readout_sha256"
WORLDS = tuple(f"{part}_{name}" for part, name
               in product(("encoder_source", "return_generator"), WORLD))
SOURCES = ("outcome_source_sha256", "shared_outcome_source_sha256")
# Columns that the seal, the manifests and this code decide, then those that the paths decide.
FIXED = (
    *(name for name in pr.FIXED if name not in WORLD), "analysis", "sensitivity",
    "transfer_schema", *WORLDS, "encoder_lineage_sha256", BASIS, f"reference_{BASIS}", *SOURCES)
MEASURED = tuple(name for name in pr.MEASURED if name not in SOURCES)
COLUMNS = (*FIXED, *MEASURED)
# Signed first hits of a base that alarms at both signs, at +1 alone, at -1 alone and at none.
PATTERNS = ((1, 1), (1, -1), (-1, 1), (-1, -1))


def replay_alt(profile, manifests):
    """Draw the W113 ALT rows again, and raise unless they are the encoded ones.

    Each base must hold the changed path x after the stratum and then exactly -x. Before the onset
    x must be the null twin of its key, so both conditions share that prefix.
    """
    world, fields = pt._world(), {"input_sha256": TICKS, "prefix_sha256": ONSET}
    for name, manifest in manifests.items():
        cohort, shape = pt.COHORTS[profile][name], manifest["shape"][:2]
        target = pt._target(cohort)
        digests = {field: b01._stream_digest((*shape, ticks, OBS_DIM))
                   for field, ticks in fields.items()}
        for base in range(*manifest["base_range"]):
            block = b01.draw_base(world, cohort, target, base)
            null, changed = d0.sample_pair(world, target, replicate=base)
            path = r0.apply_stratum(changed[None], cohort.stratum, world.nonlinear)[0]
            if not np.array_equal(block, np.stack([path, -path])):
                raise ValueError(f"{name} base {base} is not the reflected pair of one path")
            if not np.array_equal(path[:ONSET], null[:ONSET]):
                raise ValueError(f"{name} base {base} leaves its null twin before the onset")
            for field, ticks in fields.items():
                digests[field].update(block[:, :ticks].tobytes())
        for field, digest in digests.items():
            l12._match(f"{name} raw {field}", digest.hexdigest(), manifest[field])


def load_role(root, role, profile, lineage):
    """{stratum: b02.Cache} of HOLD or ALT, with replayed rows and finite codes."""
    if role == HOLD:
        return pt.load_role(root, role, profile, lineage)
    manifests = pt.read_role(root, role, profile, lineage)
    replay_alt(profile, manifests)
    caches = {manifest["stratum"]: b03.open_arrays(root, name, manifest)
              for name, manifest in manifests.items()}
    parity.check_finite(caches.values())
    return caches


def audit(root, role, profile, sealed, fits):
    """({stratum: manifest}, {key of pr.KEYS: (base, sign) first hits}, reflection fields).

    Every arm scores each path of its role once, as in B-PARITY-2-R.
    """
    caches, hits, reflection = load_role(root, role, profile, sealed.body["lineage"]), {}, {}
    for (name, arm), (stratum, cache) in product(pc.ARMS.items(), caches.items()):
        cuts = [pr.cut_of(sealed.cuts, name, endpoint, stratum, policy)
                for endpoint, policy in pr.CUTS]
        found, reflection[name, stratum] = pr.scan(name, fits[name], cache.arrays[arm.view], cuts)
        for column, (endpoint, policy) in enumerate(pr.CUTS):
            hits[name, endpoint, stratum, policy] = found[:, :, column]
    return {stratum: cache.manifest for stratum, cache in caches.items()}, hits, reflection


def outline(role, sealed, manifests, hold_sha256=None):
    """FIXED fields of every row in the order of pr.outline, with both worlds and the code."""
    body, rows = sealed.body, []
    shared = {
        **LABELS, "encoder_lineage_sha256": risk._json_sha256(body["lineage"]),
        **{f"{part}_{name}": value for part, world in body["design"]["worlds"].items()
           for name, value in world.items()},
        **{name: e0._sha256(Path(module).read_bytes())
           for name, module in zip(SOURCES, (__file__, pr.__file__))}}
    for row in pr.outline(role, sealed, manifests, hold_sha256):
        views = manifests[row["condition"]]["views"]
        bases = {f"{side}{BASIS}": views[row[f"{side}view"]].get(BASIS)
                 for side in ("", "reference_") if f"{side}view" in row}
        rows.append({**row, **shared, **bases})
    return rows


def build_table(role, sealed, audited, *, risks=None, hold_sha256=None):
    """Table of one role; risks is {key: hold_risk} of the HOLD table, its own if not given."""
    measured = pr.build_table(role, sealed, audited, risks=risks, hold_sha256=hold_sha256)
    fixed = pd.DataFrame(outline(role, sealed, audited[0], hold_sha256), columns=list(FIXED))
    return pd.concat([fixed, measured[list(MEASURED)]], axis=1)


def agree(label, row, expected):
    """Raise unless a HOLD row measures what is expected, and nothing where nothing is."""
    for name in MEASURED:
        found, value = row[name], expected.get(name)
        if value is None:
            same = pd.isna(found)
        elif isinstance(value, str):
            same = found == value
        else:
            same = math.isclose(found, value, rel_tol=1e-9, abs_tol=1e-12)
        if not same:
            raise ValueError(f"{label} {name} is {found!r}, expected {value!r}")


def read_hold(path, digest, root, profile, sealed):
    """{key of pr.KEYS: hold_risk} of the exact, complete HOLD table of this seal and this code.

    The seal, the code and the HOLD manifests under root give every FIXED column. The alarm counts
    give all else: the accepted functions read signed pairs with those counts again. A higher
    cutoff cannot alarm on more bases than a lower one.
    """
    data = Path(path).read_bytes()
    l12._match("HOLD file sha256", e0._sha256(data), digest)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    manifests = {manifest["stratum"]: manifest for manifest
                 in pt.read_role(root, HOLD, profile, sealed.body["lineage"]).values()}
    text = pd.DataFrame(outline(HOLD, sealed, manifests), columns=list(FIXED)).to_csv(index=False)
    expected = pd.read_csv(io.StringIO(text), float_precision="round_trip")
    l12._match("HOLD columns", list(table), list(COLUMNS))
    l12._match("HOLD rows", len(table), len(expected))
    for name in FIXED:
        l12._match(f"HOLD {name} agreement", table[name].equals(expected[name]), True)
    rows, alarms, risks = table.to_dict("records"), {}, {}
    for key, row in zip(pr.KEYS, rows):
        name, endpoint, *_ = key
        label, odd = " ".join(("HOLD", *key)), pc.ARMS[name].component == pc.ODD
        count, pos = int(row["n_alarm_base"]), int(row["n_alarm_pos"])
        neg = int(row["n_alarm_neg"]) if endpoint == pc.BASE_ANY else pos
        cells = [pos + neg - count, count - neg, count - pos, row["n_base"] - count]
        l12._match(f"{label} base count in range", min(cells) >= 0, True)
        gap, largest = row["largest_sign_gap"], row["largest_score"]
        signs = pr.UNCONSTRAINED
        if odd:
            signs = pr.EXACT if gap == 0.0 else pr.WITHIN_RTOL
            l12._match(f"{label} sign gap in range", gap <= pc.REFLECTION_RTOL * largest, True)
        if signs == pr.EXACT:
            l12._match(f"{label} bases with one alarmed sign", sum(cells[1:3]), 0)
        found = pr.arm_fields(HOLD, endpoint, np.repeat(PATTERNS, cells, axis=0))
        agree(label, row, {**found, "sign_scores": signs, "largest_sign_gap": gap,
                           "largest_score": largest})
        alarms[key], risks[key] = count, float(found["hold_risk"])
    for place in product(pc.ARMS, pc.ENDPOINTS, b01.STRATA):
        known, composite = ((*place, policy) for policy in (b06.KNOWN, b06.COMPOSITE))
        levels = [pr.cut_of(sealed.cuts, *key).boundary for key in (known, composite)]
        nested = alarms[composite] <= alarms[known]
        if levels[0] == levels[1]:
            nested = alarms[composite] == alarms[known]
        l12._match(f"HOLD {' '.join(place)} policy order", nested, True)
    for (pair, place, metric), row in zip(
            product(pr.PAIRS, pr.PLACES, r0.METRICS[HOLD]), rows[len(pr.KEYS):]):
        label = " ".join(("HOLD", *pair, *place, metric))
        left, right = ((name, *place) for name in pair)
        up, down = int(row["discordant_up"]), int(row["discordant_down"])
        both = alarms[left] - up
        cells = [up, down, both, row["n_base"] - up - down - both]
        l12._match(f"{label} pair counts", (both + down, min(cells) >= 0), (alarms[right], True))
        sides = [np.repeat(alarm, cells) for alarm in ((1, 0, 1, 0), (0, 1, 1, 0))]
        agree(label, row, {"hold_risk": risks[left], "reference_hold_risk": risks[right],
                           **b03.contrast(b03.ALARM_ANY, *sides)})
    return risks


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B-PARITY-3 primary W113 HOLD and ALT outcomes")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("hold", "cache-alt", "alt"):
        options = stages.add_parser(stage)
        options.add_argument("--lineage-root", type=Path, required=True,
                             help="B03 cache root, of which only norm/READY.json is read")
        options.add_argument("--cache-root", type=Path, required=True,
                             help="existing local directory of the B-PARITY-3 cohorts")
        options.add_argument("--seal", type=Path, required=True, help="B-PARITY-3 CAL seal")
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
                                 help="new local CSV of the ALT first hits")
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
    args, started = parser.parse_args(argv), time.perf_counter()
    profile, place = pt.SMOKE if args.smoke else pt.PRIMARY, (args.cache_root, args.lineage_root)
    if args.cache_root.resolve() == args.lineage_root.resolve():
        parser.error("--cache-root must differ from the B03 root")
    outputs = [args.cache_root / args.cohort] if args.stage == "cache-alt" else [args.output]
    if getattr(args, "base_output", None) is not None:
        outputs.append(args.base_output)
    if len({path.resolve() for path in outputs}) < len(outputs):
        parser.error("--output and --base-output must differ")
    for path in outputs:
        e0._check_new(path)
    if args.stage == "hold":
        opened = [name for name in pc.NAMES[ALT] if (args.cache_root / name).exists()]
        l12._match("list of ALT cohorts before the HOLD table", opened, [])
    sealed, fits = pt.verify_seal(args.seal, *place, profile, args.seal_sha256)
    role, published = HOLD, {}
    if args.stage != "hold":
        risks = read_hold(args.hold_table, args.hold_sha256, args.cache_root, profile, sealed)
        role, published = ALT, {"risks": risks, "hold_sha256": args.hold_sha256}
    if args.stage == "cache-alt":
        views = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
        manifest = pt.write_cohort(
            views, pt.COHORTS[profile][args.cohort], outputs[0],
            lineage=sealed.body["lineage"], code_commit=args.code_commit)
        print(f"{profile} {args.cohort} return_world_id={manifest['generator']['world_id']} "
              f"shape={manifest['shape']} input_sha256={manifest['input_sha256']}")
    else:
        audited = audit(args.cache_root, role, profile, sealed, fits)
        table = build_table(role, sealed, audited, **published)
        if role == ALT and args.base_output is not None:
            table["base_csv_sha256"] = e0.publish(pr.base_table(*audited[:2]), args.base_output)
        digest = e0.publish(table, args.output)
        print(f"{profile} {args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
