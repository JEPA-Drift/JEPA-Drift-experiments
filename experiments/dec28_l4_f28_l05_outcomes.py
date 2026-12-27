"""F28-L05-R: staged CAL, HOLD and ALT outcomes of the blind residual-sketch hybrids.

CLI: python -m experiments.dec28_l4_f28_l05_outcomes STAGE --published DIR [...]
    cal     SCORING: the seal CAL.json
    hold    SCORING --private-dir DIR --cal-sha256 HEX: HOLD.csv and HOLD.json
    alt     the options of hold, --hold-sha256 HEX: ALT.csv and ALT.json
    verify  --private-dir DIR --cal-sha256 HEX --hold-sha256 HEX [--alt-sha256 HEX]: rebuilds
            the published tables from the private first hits on the CPU and writes nothing
SCORING is --output-dir DIR --source-csv CSV --checkpoint-dir DIR --lineage-root DIR
--device cuda:0 --code-commit SHA. Exit status is 0 for a complete stage. Any mismatch raises.
Nothing is trained, tuned, selected or overwritten. The JSON file of a stage is written last, so
a stage without it is incomplete.

Gates: every stage needs CONTRACT.json and DEV.json at the digests fixed below, DEV.csv at the
one that DEV.json names, and a contract that this code repeats. hold also needs the approved file
digest of CAL.json, and alt those of CAL.json and HOLD.json, which names HOLD.csv. The caller
takes them from the published record. The raw rows of every earlier cohort are drawn again and
must have the recorded digests. A stage is refused once a file of it or of a later one exists.

Requalification: before a new cohort is drawn, the views, maps, NORM rows and transforms must be
those of DEV.json. The whole DEV pass is then repeated, and its cells, cutoffs, table and first
hits must have the published digests.

Scores, cutoffs and tables come from dec28_l4_f28_l05. CAL ranks the complete score of each arm,
one maximum per base, in both conditions. HOLD.csv has its RISK and RISK_CONTRAST rows, and
ALT.csv its ARM and CONTRAST rows for each target, beside the attained HOLD risks. All columns
are those of DEV.csv after the links. cutoff_over_code and search_cost are the price of the joint
search. useful_loss charges 125 without a hit before the offset, and mean_delay is conditional on
one. A failed path is counted, and every reading that needs it is empty.

Private: first hits go to --private-dir alone, which must be apart from every published file. A
receipt has their digest. content_sha256 covers a receipt without its profile, so a second run of
a stage must repeat it.

Reading: one world, conditional on the fits and CAL. The known-axis arm is privileged and no blind
result. Rows share bases and are dependent, and no cutoff is anytime valid.
"""
import argparse
import io
import json
import math
import resource
import time
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec28_l4_f28_l05 as l05
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as reconstruction
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, ONSET, TICKS
from experiments.masked_night_train import COMPLETE
from jepadrift import pipelines

SCHEMA, STAGES = "F28_L05_OUTCOMES_V1", (CAL, HOLD, ALT)
CONTRACT_SHA256 = "defd3b09bc8899d2586b029e348b7125ca307d9a414484a7a14ba4033d55ab7a"
# File digests of the accepted contract and DEV receipt.
PUBLISHED = {
    "CONTRACT.json": "eead48121ac91ee89b92b91d9b9f5dd278d8ad7dbf0839c9911c2cf083ec1aa4",
    "DEV.json": "d1add2e68897de102d2a06a52b72bbc4eb579af55833dbe5ddfd69e7633836c3"}
# A toy DEV receipt gives toy rows.
SCOPES = {f28.WITNESS: "W101_STAGED_OUTCOME", l05.TOY: l05.TOY}
LINKS, QUALIFIED = ("stage", "cal_sha256", "hold_sha256"), ("study", "norm", "transforms")
RECORDS = {HOLD: (l05.RISK, l05.RISK_CONTRAST, l05.UNAVAILABLE),
           ALT: (r0.ARM, r0.CONTRAST, l05.UNAVAILABLE)}
COUNTS = ("risk_n_base", "risk_n_alarm_base", "risk_n_invalid_base")
# Columns that only the paired hits decide.
PAIR = ("status", "n_pairs", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down",
        "interval")
MEANS = {b15.BEFORE_OFFSET: "before_offset_recall", f28.USEFUL_LOSS: "useful_loss",
         r0.LOSS: "mean_loss", r0.PREALARM: "prealarm_rate"}
# Fields of a receipt outside its content digest, and columns that are text even if all digits.
UNSEALED, TEXT = ("content_sha256", "profile"), ("_sha256", "_commit")
Z95, RTOL, ATOL = 1.959963984540054, 1e-9, 1e-12


class Published(NamedTuple):
    """Accepted DEV receipt and the column names of its table."""
    dev: dict
    columns: list


class Seal(NamedTuple):
    """Approved CAL.json and its {arm: Threshold}."""
    record: dict
    cuts: dict


class Held(NamedTuple):
    """Approved HOLD.json, its table, and stand-in hits that have its risk counts."""
    record: dict
    table: pd.DataFrame
    risks: dict


def _agree(name, found, expected):
    """Raise on a difference, without printing two long values."""
    l12._match(f"{name} agreement", found == expected, True)


def places(role):
    """Declared (role, target) coordinates of one role."""
    return [place for place in l05.KEYS if place[0] == role]


def read_exact(path, digest):
    """Bytes of one file, if they have the approved digest."""
    data = path.read_bytes()
    l12._match(f"{path.name} sha256", e0._sha256(data), digest)
    return data


def read_table(data):
    """Table of CSV bytes with exact floats, and every digest and commit as text."""
    names = pd.read_csv(io.BytesIO(data), nrows=0).columns
    text = {name: str for name in names if name.endswith(TEXT)}
    return pd.read_csv(io.BytesIO(data), dtype=text, float_precision="round_trip")


def fair_bytes(table):
    """The bytes that the accepted FAIR writer publishes for this table."""
    text = io.StringIO()
    pipelines.save_fair_csv(table, text)
    return text.getvalue().encode()


def count(value):
    """Whole number of a count, which a CSV may write as 2 or 2.0."""
    if pd.isna(value) or value != int(value):
        raise ValueError(f"{value!r} is no count")
    return int(value)


def agree(found, expected):
    """Whether a reading is the expected one: None is empty, and only a float has a tolerance."""
    if expected is None:
        return bool(pd.isna(found))
    if isinstance(expected, float):
        return math.isclose(found, expected, rel_tol=RTOL, abs_tol=ATOL)
    return bool(found == expected)


def same_table(name, found, expected):
    """Raise unless two read tables have one grid and equal values.

    Numbers are compared by value and without a tolerance, so 2 and 2.0 are one count.
    """
    _agree(f"{name} grid", (list(found), len(found)), (list(expected), len(expected)))
    for column in found:
        parts = found[column], expected[column]
        if all(part.dtype.kind in "iuf" for part in parts):
            same = np.array_equal(*(part.to_numpy(float) for part in parts), equal_nan=True)
        else:
            same = parts[0].equals(parts[1])
        l12._match(f"{name} {column} agreement", bool(same), True)


def versions():
    """Library versions that every stage must share."""
    return {"torch": str(torch.__version__), "numpy": np.__version__, "pandas": pd.__version__}


def rank_level():
    """Level of the strict rank recipe for the declared CAL bases."""
    return rank_boundary(np.arange(l05.KEYS[CAL, l05.NONE].n_base), pc.ALPHA)[1]


def design():
    """What every receipt fixes beyond the contract, with the sources that it does not name."""
    files = [Path(part.__file__) for part in (pipelines, e0, reconstruction, pr)]
    return b03._plain({
        "keys": {" ".join(place): l05.KEYS[place] for role in STAGES for place in places(role)},
        "rank_level": rank_level(), "cutoffs": "POSITIVE_FINITE_COMPOSITE_PER_COMPLETE_ARM",
        "invalid_paths": "COUNTED_AND_WITHHELD_NEVER_CAPPED", "records": RECORDS,
        "sources": {file.name: e0._sha256(file.read_bytes())
                    for file in (*files, Path(__file__))}})


def read_published(folder):
    """Published of the accepted files, if this code repeats the whole contract."""
    fixed, dev = (json.loads(read_exact(folder / name, digest))
                  for name, digest in PUBLISHED.items())
    l12._match("contract_sha256", fixed.pop("contract_sha256"), CONTRACT_SHA256)
    l12._match("contract content sha256", risk._json_sha256(fixed), CONTRACT_SHA256)
    here = l05.contract()
    for name in dict.fromkeys((*here, *fixed)):
        l12._match(f"contract {name}", here.get(name), fixed.get(name))
    l12._match("DEV contract_sha256", dev["contract_sha256"], CONTRACT_SHA256)
    return Published(dev, list(read_table(read_exact(folder / "DEV.csv", dev["csv_sha256"]))))


def check_private(args):
    """Raise unless the private directory is closed to others and apart from the public ones."""
    private = args.private_dir.resolve(strict=True)
    for folder in (args.published, getattr(args, "output_dir", args.published)):
        public = folder.resolve()
        if private == public or private in public.parents or public in private.parents:
            raise ValueError(f"--private-dir must be apart from {folder}")
    if private.stat().st_mode & 0o077:
        raise ValueError("--private-dir must have mode 0700")


def check_closed(args, *stages):
    """Raise if any file of these stages exists, private or published."""
    if not args.output_dir.is_dir():
        raise FileNotFoundError(f"{args.output_dir} must exist")
    folders = args.published, args.output_dir, getattr(args, "private_dir", args.output_dir)
    found = {path.name for folder in folders for stage in stages
             for path in folder.glob(f"{stage}[._]*")}
    l12._match("files of a stage that must still be closed", sorted(found), [])


def check_inputs(role, recorded):
    """Raise unless the raw rows of one opened role, drawn again, have the recorded digests."""
    source = b15.make_source()
    _agree(f"{role} coordinates", list(recorded), [" ".join(place) for place in places(role)])
    for place in places(role):
        parts = recorded[" ".join(place)]
        _agree(f"{role} conditions", list(parts), list(b01.STRATA))
        for stratum, part in parts.items():
            cell, axes = l05.Cell(*place, stratum), []
            l05.check_cell(cell, (role,))
            digests, key = l05.row_digests(cell), cell.key
            for base in range(key.first, key.first + key.n_base):
                null, rows = l05.draw_base(source, cell, base)
                for digest, block in zip(digests.values(), (null, rows[:, :ONSET], rows)):
                    digest.update(block.tobytes())
                axes.append(l05.hidden_axis(source, base))
            early = parts[CLEAN]["score_prefix_sha256"]
            _agree(f"{role} scored arms", list(early), list(l05.SCORED))
            _agree(f"{' '.join(cell)} identity", part, {
                **{name: digest.hexdigest() for name, digest in digests.items()},
                "score_prefix_sha256": early,
                "axes_sha256": reconstruction.array_sha256(np.array(axes))})


def read_cuts(rows):
    """{arm: Threshold}, if each is the positive larger condition cutoff at the locked rank."""
    _agree("sealed arms", list(rows), list(l05.SCORED))
    cuts, n_base = {}, l05.KEYS[CAL, l05.NONE].n_base
    for arm, row in rows.items():
        cut = cuts[arm] = monitor.Threshold(**{**row, "binding": tuple(row["binding"])})
        parts = cut.stratum_boundaries
        _agree(f"{arm} conditions", list(parts), list(b01.STRATA))
        if not all(math.isfinite(part) and part > 0.0 for part in parts.values()):
            raise ValueError(f"{arm} cutoffs must be positive and finite, got {parts}")
        top = max(parts.values())
        binding = tuple(stratum for stratum in b01.STRATA if parts[stratum] == top)
        l12._match(f"{arm} composite", cut, replace(
            cut, boundary=top, binding=binding, alpha=pc.ALPHA, rank_level=rank_level(),
            n_base=n_base, ticks=TICKS))
    for joint, code in l05.CODE_OF.items():
        if cuts[joint].boundary < cuts[code].boundary:
            raise ValueError(f"the cutoff of {joint} is below that of {code}")
    return cuts


def search_cost(cuts):
    """{hybrid: its cutoffs over those of its single code}, composite and by condition."""
    return {joint: {"code_arm": code, "composite": cuts[joint].boundary / cuts[code].boundary, **{
        stratum: cuts[joint].stratum_boundaries[stratum] / cuts[code].stratum_boundaries[stratum]
        for stratum in b01.STRATA}} for joint, code in l05.CODE_OF.items()}


def read_record(args, stage, digest, **links):
    """Approved JSON file of one stage, if its content, contract, sources and links agree."""
    record = json.loads(read_exact(args.published / f"{stage}.json", digest))
    body = {name: value for name, value in record.items() if name not in UNSEALED}
    l12._match(f"{stage} content_sha256", risk._json_sha256(body), record["content_sha256"])
    expected = {"schema": SCHEMA, "stage": stage, "contract_sha256": CONTRACT_SHA256,
                "published": PUBLISHED, "design": design(), **links}
    for name, value in expected.items():
        l12._match(f"{stage} {name}", record.get(name), value)
    return record


def read_seal(args, published):
    """Seal of the approved CAL.json on the qualified views, maps and transforms."""
    record = read_record(args, CAL, args.cal_sha256)
    for name in QUALIFIED:
        _agree(f"sealed {name}", record[name], published.dev[name])
    cuts = read_cuts(record["cuts"])
    l12._match("sealed search_cost", record["search_cost"], search_cost(cuts))
    check_inputs(CAL, record["cells"])
    return Seal(record, cuts)


def make_table(published, cuts, stage, links, commit, hits):
    """Rows of one stage from the accepted DEV table; hits must cover HOLD and both targets."""
    scope = SCOPES[published.dev["scope"]]
    shared = {**l05.shared_fields(scope, CONTRACT_SHA256, commit), "stage": stage, **links}
    table = l05.build_table(shared, cuts, hits, HOLD, ALT)
    table = table[table["record"].isin(RECORDS[stage])]
    columns = dict.fromkeys((*LINKS, *published.columns, *table))
    return table.reindex(columns=list(columns)).reset_index(drop=True)


def unread():
    """Invalid stand-ins for the closed ALT hits, so that no reading of them could be a number."""
    return {(place, one, stratum): np.full((l05.KEYS[place].n_base, 2), monitor.INVALID)
            for place, one, stratum in product(places(ALT), l05.READINGS, b01.STRATA)}


def risk_hits(n_base, n_alarm, n_invalid):
    """(base, sign) stand-in hits with these HOLD counts; ALT rows read nothing else of HOLD."""
    states = [1, monitor.INVALID, monitor.NO_ALARM]
    found = np.repeat(states, [n_alarm, n_invalid, n_base - n_alarm - n_invalid])
    return np.stack([found, found], axis=1)


def check_pairs(table, risks):
    """Raise unless each HOLD contrast follows from both risks and its discordant counts."""
    rows = table[table["record"] == l05.RISK_CONTRAST].to_dict("records")
    for (contrast, stratum), row in zip(product(l05.CONTRASTS, b01.STRATA), rows):
        left, right = (risks[(HOLD, l05.NONE), one, stratum][:, 0] for one in contrast[1:])
        (alarm, lost), (other, missing) = (
            ((part > 0).sum(), (part == monitor.INVALID).sum()) for part in (left, right))
        if lost or missing:
            dropped = len(left) - count(row["n_pairs"])
            valid = (row["status"] == r0.PAIR_INVALID and max(lost, missing) <= dropped
                     and dropped <= lost + missing and all(pd.isna(row[name]) for name in PAIR[2:]))
        else:
            up, down = count(row["discordant_up"]), count(row["discordant_down"])
            sizes = alarm - up, up, down, len(left) - alarm - down
            valid = min(sizes) >= 0 and alarm - up + down == other
            if valid:
                sides = (np.repeat(bits, sizes) for bits in ([1, 1, 0, 0], [1, 0, 1, 0]))
                expected = b03.contrast(b03.ALARM_ANY, *sides)
                valid = all(agree(row[name], expected[name]) for name in PAIR)
        l12._match(f"HOLD contrast {contrast.question} {stratum} validity", valid, True)


def read_hold(args, published, seal):
    """Held of the approved HOLD, if its rows follow from the seal, the keys and its counts."""
    links = {"cal_sha256": args.cal_sha256}
    record = read_record(args, HOLD, args.hold_sha256, **links)
    check_inputs(HOLD, record["cells"])
    table = read_table(read_exact(args.published / f"{HOLD}.csv", record["csv_sha256"]))
    rows = table[table["record"] == l05.RISK].to_dict("records")
    grid, risks = list(product(l05.READINGS, b01.STRATA)), {}
    _agree("HOLD risk rows", [(row["arm"], row["cutoff_arm"], row["condition"]) for row in rows],
           [(*one, stratum) for one, stratum in grid])
    for (one, stratum), row in zip(grid, rows):
        counts = [count(row[name]) for name in COUNTS]
        l12._match("HOLD risk_n_base", counts[0], l05.KEYS[HOLD, l05.NONE].n_base)
        risks[(HOLD, l05.NONE), one, stratum] = risk_hits(*counts)
    expected = read_table(fair_bytes(make_table(
        published, seal.cuts, HOLD, links, record["code_commit"], {**risks, **unread()})))
    same_table("HOLD.csv", table.drop(columns=list(PAIR)), expected.drop(columns=list(PAIR)))
    single = [part[part["record"] != l05.RISK_CONTRAST] for part in (table, expected)]
    same_table("HOLD.csv", *single)
    check_pairs(table, risks)
    return Held(record, table, risks)


def requalify(study, dev, device):
    """{channel: Fit} of NORM, if this process repeats the whole accepted DEV pass."""
    _agree("requalified DEV study", b03._plain(study.identity), dev["study"])
    fits, norm = l05.fit_channels(study)
    transforms = {name: b02.transform_sha256(fit, b02.DIAGONAL) for name, fit in fits.items()}
    for name, value in (("norm", norm), ("transforms", transforms)):
        _agree(f"requalified DEV {name}", value, dev[name])
    shared = l05.shared_fields(dev["scope"], dev["contract_sha256"], dev["code_commit"])
    table, hits, found = l05.witness(study, shared, device)
    for name, part in (("csv_sha256", table), ("hits_sha256", hits)):
        found[name] = e0._sha256(fair_bytes(part))
    for name in dev:
        if name not in ("profile", "csv"):
            _agree(f"requalified DEV {name}", found.get(name), dev[name])
    return fits


def prepare(args, published, sealed=None):
    """(study, fits) of the qualified views, in the library versions of the seal."""
    if sealed is not None:
        l12._match("library versions", versions(), sealed["versions"])
    study = l05.load_study(
        args.source_csv, args.checkpoint_dir, args.lineage_root, device=args.device)
    return study, requalify(study, published.dev, args.device)


def write_record(args, stage, started, links, **fields):
    """Write the JSON file of one stage once and print the digest that its approval must quote."""
    body = b03._plain({
        "schema": SCHEMA, "stage": stage, "contract_sha256": CONTRACT_SHA256,
        "published": PUBLISHED, "design": design(), **links, "code_commit": args.code_commit,
        "versions": versions(), **fields})
    bases = sum(l05.KEYS[place].n_base for place in places(stage))
    profile = {"seconds_after_requalification": time.perf_counter() - started,
               "scored_base_cells": len(b01.STRATA) * bases,
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        profile["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    output, content = args.output_dir / f"{stage}.json", risk._json_sha256(body)
    b03.write_seal({**body, "content_sha256": content, "profile": profile}, output)
    print(f"{output.name} sha256={e0._sha256(output.read_bytes())} content_sha256={content}")
    print(f"profile={profile}")


def direct_value(metric, pair):
    """Reading of one base from its two signed first hits, None if a failed path is needed."""
    first, last, cap = l05.CASE.first, l05.CASE.last, monitor.LOSS_CAP
    if metric == b03.ALARM_ANY:
        return 1.0 if max(pair) > 0 else None if monitor.INVALID in pair else 0.0
    if monitor.INVALID in pair:
        return None
    ends = {f28.USEFUL_LOSS: last, r0.LOSS: first + cap - 1}
    if metric in ends:
        return sum(hit - first + 1 if first <= hit <= ends[metric] else cap for hit in pair) / 2
    low, high = (first, last) if metric == b15.BEFORE_OFFSET else (1, first - 1)
    return sum(low <= hit <= high for hit in pair) / 2


def direct_interval(values):
    """(mean, se, lo95, hi95) of one value per base, None for a lost value or no spread."""
    if None in values:
        return (None,) * 4
    n_base, mean = len(values), math.fsum(values) / len(values)
    if min(values) == max(values):
        return mean, None, None, None
    se = math.sqrt(math.fsum((value - mean) ** 2 for value in values) / (n_base - 1) / n_base)
    return mean, se, mean - Z95 * se, mean + Z95 * se


def direct_risk(pairs):
    """Risk fields of HOLD hits."""
    values = [direct_value(b03.ALARM_ANY, pair) for pair in pairs]
    lost = values.count(None)
    return {**dict(zip(COUNTS, (len(values), values.count(1.0), lost))),
            "attained_risk": None if lost else values.count(1.0) / len(values),
            "status": risk.WITHHELD if lost else COMPLETE}


def direct_arm(pairs):
    """Counts by sign, means with intervals, and the conditional delay of ALT hits."""
    first, last = l05.CASE.first, l05.CASE.last
    spans = {"prealarm": (1, first - 1), "before_offset": (first, last), "late": (last + 1, TICKS),
             "missed": (monitor.NO_ALARM,) * 2, "invalid": (monitor.INVALID,) * 2,
             "cap125_hit": (first, first + monitor.LOSS_CAP - 1), "full_horizon": (1, TICKS)}
    found = {f"n_{part}_{side}": sum(low <= pair[column] <= high for pair in pairs)
             for part, (low, high) in spans.items() for column, side in enumerate(b03.SIDES)}
    for metric, name in MEANS.items():
        names = name, f"{name}_se", f"{name}_lo95", f"{name}_hi95"
        found.update(zip(names, direct_interval([direct_value(metric, pair) for pair in pairs])))
    useful = [[hit - first + 1 for hit in pair if first <= hit <= last] for pair in pairs]
    delays = [sum(part) / len(part) for part in useful if part]
    lost = any(monitor.INVALID in pair for pair in pairs)
    return {**found, "n_delay_base": len(delays), "status": risk.WITHHELD if lost else COMPLETE,
            "mean_delay": None if lost or not delays else math.fsum(delays) / len(delays)}


def direct_pair(metric, left, right):
    """PAIR fields of two lists of hits on the same bases."""
    sides = [[direct_value(metric, pair) for pair in pairs] for pairs in (left, right)]
    gaps = [None if None in both else both[0] - both[1] for both in zip(*sides)]
    binary = metric == b03.ALARM_ANY and None not in gaps
    return {**dict(zip(("delta", "se", "lo95", "hi95"), direct_interval(gaps))),
            "status": r0.PAIR_INVALID if None in gaps else COMPLETE,
            "n_pairs": len(gaps) - gaps.count(None),
            "discordant_up": sum(gap > 0 for gap in gaps) if binary else None,
            "discordant_down": sum(gap < 0 for gap in gaps) if binary else None}


def check_direct(table, hits):
    """Raise unless every measured field follows from the first hits by plain arithmetic."""
    for row in table.to_dict("records"):
        if row["record"] == l05.UNAVAILABLE:
            continue
        place, stratum = (row["role"], row["target"]), row["condition"]
        names = (("arm", "cutoff_arm"), ("reference_arm", "reference_cutoff_arm"))
        if row["record"] in (l05.RISK, r0.ARM):
            names = names[:1]
        sides = [hits[place, l05.Reading(*(row[name] for name in pair)), stratum].tolist()
                 for pair in names]
        if len(sides) == 2:
            expected = direct_pair(row["metric"], *sides)
        else:
            expected = (direct_risk if row["record"] == l05.RISK else direct_arm)(*sides)
        wrong = [name for name, value in expected.items()
                 if not agree(row.get(name, math.nan), value)]
        l12._match(f"direct {' '.join(place)} {stratum} {row['arm']} {row['cutoff_arm']} "
                   f"{row['record']} differences", wrong, [])


def read_hits(args, stage, digest):
    """{(place, reading, stratum): (base, sign) first hits} of the private file of one stage."""
    path, hits = args.private_dir / f"{stage}_HITS.csv", {}
    names = ["role", "target", "condition", *l05.Reading._fields]
    for key, part in read_table(read_exact(path, digest)).groupby(names, sort=False):
        role, target, stratum, *one = key
        found = part["first_hit"].to_numpy().reshape(-1, len(b01.SIGNS))
        hits[(role, target), l05.Reading(*one), stratum] = found
    _agree(f"{stage} private grid", set(hits), set(product(
        places(stage), l05.READINGS, b01.STRATA)))
    l12._match(f"{path.name} layout", e0._sha256(fair_bytes(l05.hits_table(hits))), digest)
    return hits


def publish_outcome(args, stage, started, links, cells, hits, table):
    """Check the table directly, then write the private hits, the table and, last, the receipt."""
    check_direct(read_table(fair_bytes(table)), hits)
    private = args.private_dir / f"{stage}_HITS.csv"
    hits_sha256 = e0.publish(l05.hits_table(hits), private)
    private.chmod(0o400)
    digest = e0.publish(table, args.output_dir / f"{stage}.csv")
    write_record(args, stage, started, links, cells=cells, rows=len(table), csv=f"{stage}.csv",
                 csv_sha256=digest, hits_sha256=hits_sha256)


def run_cal(args, published):
    """Draw CAL after the accepted files and the requalification, and seal every cutoff."""
    check_closed(args, *STAGES)
    study, fits = prepare(args, published)
    started = time.perf_counter()
    found, cells = l05.rank_arms(study, fits, CAL, (CAL,))
    rows = b03._plain({arm: asdict(cut) for arm, cut in found.items()})
    cuts = read_cuts(rows)
    write_record(args, CAL, started, {}, **{name: published.dev[name] for name in QUALIFIED},
                 cells={" ".join(places(CAL)[0]): cells}, cuts=rows, search_cost=search_cost(cuts))
    for arm, cut in cuts.items():
        print(f"{arm} boundary={cut.boundary:.6g} binding={'+'.join(cut.binding)}")


def run_hold(args, published):
    """Draw and score HOLD after the approved seal."""
    check_closed(args, HOLD, ALT)
    seal = read_seal(args, published)
    study, fits = prepare(args, published, seal.record)
    started, place = time.perf_counter(), places(HOLD)[0]
    hits, cells = l05.audit(study, fits, seal.cuts, place, (HOLD,))
    links = {"cal_sha256": args.cal_sha256}
    table = make_table(
        published, seal.cuts, HOLD, links, args.code_commit, {**hits, **unread()})
    publish_outcome(args, HOLD, started, links, {" ".join(place): cells}, hits, table)


def run_alt(args, published):
    """Draw and score both ALT targets after the approved seal and the approved HOLD."""
    check_closed(args, ALT)
    seal = read_seal(args, published)
    held = read_hold(args, published, seal)
    study, fits = prepare(args, published, seal.record)
    started, hits, cells = time.perf_counter(), {}, {}
    for place in places(ALT):
        found, cells[" ".join(place)] = l05.audit(study, fits, seal.cuts, place, (ALT,))
        hits.update(found)
    links = {"cal_sha256": args.cal_sha256, "hold_sha256": args.hold_sha256}
    table = make_table(
        published, seal.cuts, ALT, links, args.code_commit, {**held.risks, **hits})
    publish_outcome(args, ALT, started, links, cells, hits, table)


def run_verify(args, published):
    """Rebuild each published table from its private hits and check it by direct arithmetic."""
    seal = read_seal(args, published)
    held = read_hold(args, published, seal)
    links, found = {"cal_sha256": args.cal_sha256}, [(HOLD, held.record, held.table, unread())]
    if args.alt_sha256 is not None:
        record = read_record(args, ALT, args.alt_sha256, hold_sha256=args.hold_sha256, **links)
        check_inputs(ALT, record["cells"])
        table = read_table(read_exact(args.published / f"{ALT}.csv", record["csv_sha256"]))
        found.append((ALT, record, table, held.risks))
    for stage, record, table, others in found:
        if stage == ALT:
            links["hold_sha256"] = args.hold_sha256
        hits = read_hits(args, stage, record["hits_sha256"])
        rebuilt = make_table(
            published, seal.cuts, stage, links, record["code_commit"], {**others, **hits})
        same_table(f"{stage}.csv", table, read_table(fair_bytes(rebuilt)))
        check_direct(table, hits)
        print(f"{stage} verified rows={len(table)}")


RUNS = {"cal": run_cal, "hold": run_hold, "alt": run_alt, "verify": run_verify}


def _parser():
    """Command line of the four stages."""
    parser = argparse.ArgumentParser(description="F28-L05 staged CAL, HOLD and ALT outcomes")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in RUNS:
        options = stages.add_parser(stage)
        paths = {"--published": "directory of the accepted files and of every approved stage"}
        if stage != "cal":
            paths["--private-dir"] = "existing directory of the first hits, of mode 0700"
        if stage != "verify":
            paths.update({"--output-dir": "existing directory of the new published files",
                          "--source-csv": "original L05 table",
                          "--checkpoint-dir": "private L13 directory",
                          "--lineage-root": "B03 cache root, read for norm/READY.json alone"})
            options.add_argument("--device", required=True, help="cuda:0")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
        digests = {"cal": (), "hold": (CAL,), "alt": (CAL, HOLD), "verify": STAGES}[stage]
        for role in digests:
            options.add_argument(f"--{role.lower()}-sha256", type=pc._digest, required=role != ALT,
                                 help=f"approved file SHA-256 of {role}.json")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    args, started = _parser().parse_args(argv), time.perf_counter()
    if args.stage != "cal":
        check_private(args)
    RUNS[args.stage](args, read_published(args.published))
    print(f"stage={args.stage} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
