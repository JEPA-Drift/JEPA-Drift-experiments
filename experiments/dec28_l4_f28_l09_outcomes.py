"""F28-L09-R: staged CAL, HOLD and ALT outcomes of the kernel reference beside diagonal Page.

CLI: python -m experiments.dec28_l4_f28_l09_outcomes STAGE --private-dir DIR [...]
    smoke   --output-dir DIR: design, FIT, DEV, all stages and verify on toy codes, on the CPU
    cal     RUN: CAL.json, the strict cutoffs of every arm, detector and endpoint
    hold    RUN --cal-sha256 HEX: HOLD.csv and HOLD.json
    alt     RUN --cal-sha256 HEX --hold-sha256 HEX: ALT.csv and ALT.json
    verify  --published DIR --cal-sha256 HEX [--hold-sha256 HEX [--alt-sha256 HEX]]: checks
            every named stage on the CPU and writes nothing
RUN is --published DIR --output-dir DIR --source-csv CSV --checkpoint-dir DIR --lineage-root DIR
--device cuda:0 --code-commit SHA. A digest is the approved file SHA-256 of a JSON record. Exit
status is 0 for a complete stage. Any mismatch raises. Nothing is trained, selected or
overwritten. The JSON file of a stage is written last, so a stage without it is incomplete and
must be cleared by hand.

Gates: every stage checks DESIGN.json, FIT and DEV at their fixed digests, and the batch size that
DEV cost alone fixed. A drawing stage repeats FIT and the DEV cells exactly, then projects its own
cost from them and stops above STAGE_SECONDS, before a row of the new role is drawn. No option
shrinks a cohort. hold also needs the approved CAL.json, and alt CAL.json and HOLD.json, with
their private arrays. A stage is refused once a file of it or of a later one exists.

Scores: rows, codes, maps and both detectors are those of dec28_l4_f28_l09, in batches that are
dropped once read. Page reads ticks 1 to 64 as history. C08 starts at tick 65 from its FIT rows,
which its scores before tick 80 still read. No clock restarts.

Cutoffs: one maximum over the complete path per base, the strict rank cutoff of each regime, then
the larger one, for each arm, detector and endpoint. BASE_ANY ranks the larger sign of a base,
ORIENTATION_PLUS sign +1 alone.

Tables: RISK and RISK_CONTRAST rows in HOLD.csv, ARM and CONTRAST rows for each target in ALT.csv.
A contrast has one difference per base. DETECTOR is C08 minus Page, REPAIR is odd minus raw, and
INTERACTION is the C08 repair minus the Page repair, whose two arms have the page_ columns. Every
row has the attained HOLD risk of each side. useful_loss charges 125 without a hit in ticks 126 to
189, mean_loss is the B15 loss that ignores the offset, and mean_delay is conditional on a hit.

Failures: an arm without a C08 state or a cutoff keeps its rows with its status and no reading. A
path is failed from the first tick without a finite score. One that fails before an alarm is
counted, and every reading that needs it is empty. A nonfinite code stops the stage.

Private: CAL maxima, first hits, fitted states and the codes of the first REPLAY bases stay in
--private-dir. A record has the digest of their file.

Verify: raw rows are drawn again, cutoffs are order statistics of sorted maxima, tables are rebuilt
byte for byte and checked by plain arithmetic, and the first REPLAY bases are scored again without
either score kernel. Their codes are the stored ones, as verify loads no encoder.

Reading: one world, conditional on the fits and CAL. Rows share bases and are dependent, intervals
are pointwise, equal nominal levels do not make risks equal, and no cutoff is anytime valid.
"""
import argparse
import json
import math
import resource
import time
from dataclasses import asdict
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec28_l4_f28_l03_outcomes as f28r
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l06 as l06
from experiments import dec28_l4_f28_l07 as l07
from experiments import dec28_l4_f28_l07_outcomes as l07r
from experiments import dec28_l4_f28_l09 as l09
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as reconstruction
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, DIAG, HOLD, OBS_DIM, ONSET, TICKS
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE
from jepadrift import pipelines
from jepadrift.monitors import online_kernel_cusum as c08

SCHEMA, STAGES = "F28_L09_OUTCOMES_V1", (CAL, HOLD, ALT)
DESIGN_SHA256 = "e6a909ab31b7aa35adcce11cbfdaed440d0c66a31e7a896113fa89f1b752f568"
# File digests of the accepted FIT.json and DEV.json.
PUBLISHED = {
    l09.FIT: "bbd1b3f435f7dcb1e9bb78b8fa6789890e1b49c8a804d7bcf724f0ea2d6d3e73",
    l09.DEV: "d8e08442355fa280a669bbd82d529b0cc95fdb130705ab60fe9b750a3cd770f2"}
SCOPES = {l09.PRODUCTION: "W101_STAGED_OUTCOME", l09.TOY: l09.TOY}
# The approved records that must be open before a role is.
NEEDS = {CAL: (), HOLD: (CAL,), ALT: (CAL, HOLD)}
PRIVATE = {CAL: "CAL_MAXIMA.npz", HOLD: "HOLD_HITS.npz", ALT: "ALT_HITS.npz"}
# The toy cohorts draw DIAG and ALT rows at keys that no plan of dec28_l4_f28_l09 has.
COHORTS = {l09.PRODUCTION: l09.CLOSED, l09.TOY: {
    CAL: b01.Key(DIAG, 7994000, 20), HOLD: b01.Key(DIAG, 7995000, 4),
    ALT: b01.Key(ALT, 7996000, 2)}}
# Bases per batch, fixed by DEV cost, and the largest projected time of one drawing stage.
BATCH, STAGE_SECONDS = {l09.PRODUCTION: 16, l09.TOY: 4}, 3600.0
# Reference and warm-up rows of every accepted production C08 state.
C08_ROWS, REPLAY = (48, 15), 2
PAGE, KERNEL, START = l09.PAGE, l09.KERNEL, l09.START
TRACKS = tuple(product(l09.ARMS, (PAGE, KERNEL)))
ENDPOINTS = {pc.BASE_ANY: "PRIMARY_HISTORICAL", pc.PLUS: "SEPARATE_READING_WITH_ITS_OWN_CAL_RANK"}
READINGS = tuple((*track, endpoint) for track, endpoint in product(TRACKS, ENDPOINTS))
DETECTOR, REPAIR, INTERACTION = l09.CONTRASTS
# Column prefix of each side of a contrast; only an interaction has the last two.
PREFIXES = ("", "reference_", "page_", "page_reference_")
SIGNS_OF = {2: (1, -1), 4: (1, -1, -1, 1)}
RISK, RISK_CONTRAST = "RISK", "RISK_CONTRAST"
METRICS = {HOLD: (b03.ALARM_ANY,), ALT: f28.METRICS}
FAVORING = {b03.ALARM_ANY: "NEGATIVE", b15.BEFORE_OFFSET: "POSITIVE", f28.USEFUL_LOSS: "NEGATIVE",
            r0.LOSS: "NEGATIVE", r0.PREALARM: "NEGATIVE"}
NONPOSITIVE = "CAL_CUTOFF_NOT_POSITIVE"
REFERENCE_STATE = ("center", "scale", "active")
KERNEL_STATE = ("bandwidth", "variance", "blocks", "warm_start")
NORM_LINEAGE = ("transform_sha256", "norm_rows_sha256", "norm_rows", "norm_bases")
KERNEL_LINEAGE = (
    "kernel_rows_sha256", "kernel_sha256", "bandwidth",
    *(f"variance_b{size}" for size in l09.BLOCK_SIZES), "reference_rows", "warm_start_rows",
    "active_state_floats")
# What a contrast row repeats of each of its sides.
SIDE = ("arm", "detector", "arm_status", "boundary", "reference_blocks", "reference_rows",
        "warm_start_rows", "transform_sha256", "kernel_sha256", *out.COUNTS, "attained_risk")
# Digests that every cell of one role must share.
PAIRED = ("innovation_sha256", "prefix_sha256", "score_prefix_sha256")
INTERVALS = "POINTWISE_PAIRED_95_CONDITIONAL_ON_ONE_WORLD_FIT_NORM_AND_CAL"


class Approved(NamedTuple):
    """Checked predecessors of a stage: digests, records, DEV cells, cutoffs and arrays."""
    scope: str
    links: dict
    fit: dict
    dev: dict
    dev_cells: pd.DataFrame
    records: dict
    statuses: dict
    cuts: dict
    values: dict


def _contrasts():
    """(question, sides) of every registered contrast; a side is an (arm, detector) track."""
    pairs = [[f"{part}_{view}{b01.WIDTH}" for part in (pc.ODD, pc.RAW)] for view in l09.VIEWS]
    found = [(DETECTOR, ((arm, KERNEL), (arm, PAGE))) for arm in l09.ARMS]
    found += [(REPAIR, tuple((arm, detector) for arm in pair))
              for pair, detector in product(pairs, (PAGE, KERNEL))]
    found += [(INTERACTION, tuple((arm, detector) for detector in (KERNEL, PAGE) for arm in pair))
              for pair in pairs]
    return tuple(found)


CONTRASTS = _contrasts()


def label(*parts):
    """Name of one private array or cohort."""
    return " ".join(parts)


def cells(role):
    """Every cell of one role in published order: its targets, then both regimes."""
    targets = tuple(l09.TARGETS) if role == ALT else (l09.NONE,)
    return [l09.Cell(role, *place) for place in product(targets, b01.STRATA)]


def check_keys():
    """Raise unless the toy cohorts lie in the region and share no replicate with any plan."""
    used = [base for keys in (*l09.PLANS.values(), COHORTS[l09.TOY]) for key in keys.values()
            for base in range(key.first, key.first + key.n_base)]
    l12._match("replicates outside the region",
               [base for base in used if base not in l09.REGION], [])
    l12._match("number of distinct replicates", len(set(used)), len(used))


def plan(scope):
    """What every record of one scope fixes beyond the design, with the sources it omits."""
    check_keys()
    l12._match("episode of the direct check", out.l05.CASE, l09.CASE)
    modules = f28r, l06, l07r, out.l05, pr, pipelines, reconstruction
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    return b03._plain({
        "cohorts": {stage: key._asdict() for stage, key in COHORTS[scope].items()},
        "needs": NEEDS, "batch_bases": BATCH[scope], "readings": READINGS, "contrasts": CONTRASTS,
        "metrics": METRICS, "cutoff": "STRICT_RANK_PER_REGIME_THEN_LARGER_OF_BOTH",
        "failed_paths": "COUNTED_AND_WITHHELD_NEVER_CAPPED", "replay_bases": REPLAY,
        "stage_seconds": STAGE_SECONDS,
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def open_role(approved, role):
    """Generator key of one role, if its predecessors and nothing else are approved."""
    l12._match(f"approved records before {role}", tuple(approved.records), NEEDS[role])
    return COHORTS[approved.scope][role]


def check_batch(table, gaps, scope):
    """Raise unless DEV cost alone gives the locked batch size and no size moved a score."""
    costs = table[table["record"] == l09.PROJECTION].groupby("batch_bases")["projected_seconds"]
    l12._match("batch size of the lowest DEV cost", int(costs.sum().idxmin()), BATCH[scope])
    l12._match("DEV batch score gaps", set(gaps.values()), {0.0})


def bind(args):
    """Approved of the published design, FIT and DEV with the batch lock; draws nothing."""
    fixed, pins = json.loads((args.published / "DESIGN.json").read_bytes()), args.pins
    l12._match("design_sha256", fixed.pop("design_sha256", None), DESIGN_SHA256)
    l12._match("design content sha256", risk._json_sha256(fixed), DESIGN_SHA256)
    here = l09.design()
    for name in dict.fromkeys((*here, *fixed)):
        out._agree(f"design {name}", here.get(name), fixed.get(name))
    fit, dev = (json.loads(out.read_exact(args.published / f"{stage}.json", pins[stage]))
                for stage in (l09.FIT, l09.DEV))
    shared = {"schema": l09.SCHEMA, "scope": args.scope, "design_sha256": DESIGN_SHA256,
              "closed_roles": list(l09.CLOSED)}
    l07r.check_record(l09.FIT, fit, {**shared, "stage": l09.FIT})
    l07r.check_record(l09.DEV, dev, {
        **shared, "stage": l09.DEV, "fit_sha256": pins[l09.FIT],
        "scores": "DISCARDED_WITHOUT_CUTOFF_OR_CROSSING",
        **{name: fit[name] for name in ("study", "versions", "code_commit")}})
    out.read_exact(args.published / f"{l09.FIT}.csv", fit["csv_sha256"])
    table = out.read_table(out.read_exact(args.published / f"{l09.DEV}.csv", dev["csv_sha256"]))
    check_batch(table, dev["batch_score_gaps"], args.scope)
    l12._match("fitted arms", list(fit["arms"]), list(l09.ARMS))
    if args.scope == l09.PRODUCTION:
        found = [(arm["kernel_status"], arm["reference_rows"], arm["warm_start_rows"])
                 for arm in fit["arms"].values()]
        l12._match("accepted C08 states", found, [(l09.ACCEPTED, *C08_ROWS)] * len(l09.ARMS))
    links = {"design_sha256": DESIGN_SHA256, "fit_sha256": pins[l09.FIT],
             "dev_sha256": pins[l09.DEV]}
    return Approved(args.scope, links, fit, dev, table[table["record"] == l09.CELL], {}, {}, {}, {})


def requalify(approved, study, stage):
    """({arm: l09.Frozen}, projected seconds), if this process repeats FIT and every DEV cell."""
    l12._match("library versions", out.versions(), approved.fit["versions"])
    out._agree("requalified study", study.identity, approved.fit["study"])
    frozen, sealed, _, cohorts = l09.fit_arms(study, approved.scope)
    for name, value in (("arms", sealed), ("cohorts", cohorts)):
        out._agree(f"repeated FIT {name}", b03._plain(value), approved.fit[name])
    started = time.perf_counter()
    rows, cohorts = l09.cell_rows(study, frozen, approved.scope)
    seconds = time.perf_counter() - started
    out._agree("repeated DEV cohorts", b03._plain(cohorts), approved.dev["cohorts"])
    names = ["role", "target", "stratum", "arm", "detector", "status", "mapped_sha256"]
    out._agree("repeated DEV cells", [[row[name] for name in names] for row in rows],
               approved.dev_cells[names].to_numpy().tolist())
    drawn = sum(part["n_base"] for part in cohorts.values())
    projected = seconds / drawn * len(cells(stage)) * COHORTS[approved.scope][stage].n_base
    if projected > STAGE_SECONDS:
        raise ValueError(f"{stage} projects to {projected:.0f} s, above {STAGE_SECONDS:.0f} s")
    return frozen, projected


def kernel_scores(state, paths):
    """(path, 375) scores of l09.kernel_scores, NaN from the first tick that C08 refuses on."""
    try:
        return l09.kernel_scores(state, paths)
    except ValueError:
        scores = np.full(paths.shape[:2], -np.inf)
    for kept, path in zip(scores, paths):
        # C08 is causal, so a refused prefix makes every longer one refused.
        valid, refused = START, TICKS + 1
        while refused - valid > 1:
            stop = (valid + refused) // 2
            try:
                kept[START:stop] = c08.score_kernel_cusum(state, path[START:stop])[0]
            except ValueError:
                refused = stop
            else:
                valid = stop
        kept[valid:] = np.nan
    return scores


def score_batch(study, frozen, key, cell, bases, seconds):
    """(unchanged paths, observed pairs, {view: codes}, {track: scores}) of some bases of a cell.

    seconds accumulates {part: wall time}. A failed path has NaN scores from its first bad tick.
    """
    def timed(part, function, *args):
        """Value of one call, with its time added to the clock of its part."""
        started = time.perf_counter()
        value = function(*args)
        seconds[part] = seconds.get(part, 0.0) + time.perf_counter() - started
        return value

    null, rows = timed("DRAW", l09.draw_batch, study, key, cell, bases)
    codes, scores = timed("ENCODE", l07.encode, study.views, rows), {}
    for name, (transform, state) in frozen.items():
        paths = timed("MAP", l09.map_arm, name, transform, codes[pc.ARMS[name].view])
        found = [timed(PAGE, b03.score, PAGE, None, paths)]
        if state is not None:
            found.append(timed(KERNEL, kernel_scores, state, paths))
        scores.update(zip(((name, PAGE), (name, KERNEL)), found))
        filled = [np.where(np.isnan(part), 0.0, part) for part in found]
        l09.check_scores(name, paths, filled[0], filled[1] if len(filled) == 2 else None)
    return null, rows, codes, scores


def read(approved, role, track, scores):
    """{place: (path,) values} kept of one track: CAL path maxima, then first strict crossings."""
    if role == CAL:
        return {track: scores.max(axis=1)}
    places = [(*track, endpoint) for endpoint in ENDPOINTS]
    return {place: monitor.first_alarms(scores, approved.cuts[place])
            for place in places if place in approved.cuts}


def row_digests(key):
    """Running digests of the unchanged paths, the common prefix and all rows of one cell."""
    shape = key.n_base, len(b01.SIGNS)
    return {"innovation_sha256": b01._stream_digest((key.n_base, TICKS, OBS_DIM)),
            "prefix_sha256": b01._stream_digest((*shape, ONSET, OBS_DIM)),
            "input_sha256": b01._stream_digest((*shape, TICKS, OBS_DIM))}


def batches(key, size):
    """Ranges of at most size bases that cover one cohort in order."""
    stop = key.first + key.n_base
    return [range(start, min(start + size, stop)) for start in range(key.first, stop, size)]


def update_rows(digests, null, rows):
    """Add one batch to the digests of row_digests."""
    for digest, part in zip(digests.values(), (null, rows[:, :, :ONSET], rows)):
        digest.update(part.tobytes())


def scan(study, frozen, approved, role):
    """({name: array}, {cell: cohort fields}, {part: seconds}) of one opened role, by batches."""
    key, kept, cohorts, seconds = open_role(approved, role), {}, {}, {}
    for cell in cells(role):
        digests, early, where = row_digests(key), {}, cell[1:]
        for bases in batches(key, BATCH[approved.scope]):
            null, rows, codes, scores = score_batch(study, frozen, key, cell, bases, seconds)
            update_rows(digests, null, rows)
            for view, part in codes.items():
                kept.setdefault(label("CODES", view, *where), [part[:REPLAY].copy()])
            for track, part in scores.items():
                shape = key.n_base, len(b01.SIGNS), ONSET
                digest = early.setdefault(label(*track), b01._stream_digest(shape))
                digest.update(part[:, :ONSET].tobytes())
                for place, values in read(approved, role, track, part).items():
                    pairs = values.reshape(-1, len(b01.SIGNS))
                    kept.setdefault(label(*place, *where), []).append(pairs)
        cohorts[label(*where)] = {
            **key._asdict(), **{name: digest.hexdigest() for name, digest in digests.items()},
            "score_prefix_sha256": {name: digest.hexdigest() for name, digest in early.items()}}
    check_cohorts(role, cohorts, key)
    return {name: np.concatenate(parts) for name, parts in kept.items()}, cohorts, seconds


def check_cohorts(role, cohorts, key):
    """Raise unless all cells have this key, one set of innovations and one prefix."""
    l12._match(f"{role} cells", list(cohorts), [label(*cell[1:]) for cell in cells(role)])
    first = next(iter(cohorts.values()))
    for name, part in cohorts.items():
        found = {field: part.get(field) for field in key._fields}
        l12._match(f"{role} {name} key", found, key._asdict())
        for field in PAIRED:
            out._agree(f"{role} {name} {field}", part.get(field), first.get(field))


def state_arrays(frozen):
    """{name: array} of every map and C08 state, so that verify needs no encoder."""
    found = {}
    for name, (transform, state) in frozen.items():
        parts = {part: getattr(transform.reference, part) for part in REFERENCE_STATE}
        if state is not None:
            parts.update({part: np.atleast_1d(getattr(state, part)) for part in KERNEL_STATE})
        found.update({label("STATE", name, part): value for part, value in parts.items()})
    return found


def check_states(arms, arrays):
    """Raise unless the private maps and C08 states have the digests of FIT.json."""
    for name, arm in arms.items():
        reference = monitor.Reference(*(
            arrays[label("STATE", name, part)] for part in REFERENCE_STATE))
        found = risk._reference_sha256(reference)
        l12._match(f"private {name} transform", found, arm["transform_sha256"])
        if arm["kernel_status"] == l09.ACCEPTED:
            parts = [array_sha256(arrays[label("STATE", name, part)]) for part in KERNEL_STATE]
            found = e0._sha256("".join(parts).encode())
            l12._match(f"private {name} C08 state", found, arm["kernel_sha256"])


def cal_parts(arms, arrays, place):
    """{regime: one CAL maximum per base} of one reading, None for a refused C08 state."""
    name, detector, endpoint = place
    if detector == KERNEL and arms[name]["kernel_status"] != l09.ACCEPTED:
        return None
    found = {stratum: arrays[label(name, detector, l09.NONE, stratum)] for stratum in b01.STRATA}
    return {stratum: values.max(axis=1) if endpoint == pc.BASE_ANY else values[:, 0]
            for stratum, values in found.items()}


def seal_cuts(arms, arrays):
    """Record row of every reading: its status and its Threshold, None without a cutoff."""
    rows = []
    for place in READINGS:
        parts, cut = cal_parts(arms, arrays, place), None
        status = l09.REFUSED if parts is None else r0._cal_status(parts)
        if status == COMPLETE:
            bases = np.arange(len(parts[b01.STRATA[0]]))
            cut = monitor.calibrate(parts, bases, role=CAL, alpha=pc.ALPHA)
            if not min(cut.stratum_boundaries.values()) > 0.0:
                status, cut = NONPOSITIVE, None
        rows.append({**dict(zip(("arm", "detector", "endpoint"), place)), "status": status,
                     "cut": None if cut is None else asdict(cut)})
    return b03._plain(rows)


def direct_cut(parts):
    """(status, cut fields) of {regime: maxima} from sorted values, without the rank helper."""
    lists = {stratum: sorted(values.tolist()) for stratum, values in parts.items()}
    if any(math.isnan(value) for values in lists.values() for value in values):
        return r0.CAL_INVALID, None
    if any(values[0] == values[-1] for values in lists.values()):
        return r0.CAL_DEGENERATE, None
    n_base = len(next(iter(lists.values())))
    rank = (n_base + 1) // round(1.0 / pc.ALPHA)
    levels = {stratum: values[n_base - rank] for stratum, values in lists.items()}
    top = max(levels.values())
    if min(levels.values()) <= 0.0:
        return NONPOSITIVE, None
    return COMPLETE, {
        "boundary": top, "alpha": pc.ALPHA, "rank_level": rank / (n_base + 1),
        "binding": [stratum for stratum, level in levels.items() if level == top],
        "stratum_boundaries": levels, "n_base": n_base, "ticks": TICKS}


def read_cuts(arms, rows, arrays):
    """({place: status}, {place: Threshold}), if each row follows from the private maxima."""
    statuses, cuts = {}, {}
    l12._match("sealed readings", len(rows), len(READINGS))
    for place, row in zip(READINGS, rows):
        parts = cal_parts(arms, arrays, place)
        status, cut = (l09.REFUSED, None) if parts is None else direct_cut(parts)
        out._agree(f"sealed {label(*place)}", row, {
            **dict(zip(("arm", "detector", "endpoint"), place)), "status": status, "cut": cut})
        statuses[place] = status
        if cut is not None:
            cuts[place] = monitor.Threshold(**{**cut, "binding": tuple(cut["binding"])})
    return statuses, cuts


def side(approved, place, stratum):
    """Access, fit lineage, reference cost, cutoff and attained HOLD risk of one reading."""
    (name, detector, endpoint), kernel = place, place[1] == KERNEL
    sealed, cut = approved.fit["arms"][name], approved.cuts.get(place)
    fields = {
        **l09.arm_fields(name), "detector": detector, "arm_status": approved.statuses[place],
        **{part: sealed[part] for part in NORM_LINEAGE}, "history_rows": 0 if kernel else START,
        "kernel_fit_rows": l09.KERNEL_ROWS if kernel else 0,
        "first_tick_without_fit_rows": START + (max(l09.BLOCK_SIZES) if kernel else 1)}
    if kernel:
        fields["reference_blocks"] = sealed["attempts"][-1]["reference_blocks"]
        fields.update({part: sealed.get(part) for part in KERNEL_LINEAGE})
    else:
        fields.update(reference_blocks=0, reference_rows=0, warm_start_rows=0)
    if cut is not None:
        hits = approved.values[HOLD][label(*place, l09.NONE, stratum)]
        fields.update(
            boundary=cut.boundary, stratum_boundary=cut.stratum_boundaries[stratum],
            binding_strata=" ".join(cut.binding), rank_level=cut.rank_level,
            n_rank_base=cut.n_base, **f28r.null_risk(endpoint, hits))
    return fields


def base_values(stage, endpoint, hits):
    """{metric: one value per base} of one reading, NaN where a failed path is needed."""
    if stage == ALT:
        return f28r.base_values(l09.CASE, endpoint, hits)
    return b03.base_values(HOLD, pr.read_signs(endpoint, hits))


def compare(metric, values):
    """Paired fields of two readings, or of the two repairs of an interaction."""
    if len(values) == 2:
        return b03.contrast(metric, *values)
    # A difference of indicators is no indicator, so it has no discordant counts.
    return b03.contrast(INTERACTION, values[0] - values[1], values[2] - values[3])


def make_table(approved, stage, cohorts, commit):
    """Rows of all readings, then of every registered contrast; no row is filtered."""
    key, own, rows = COHORTS[approved.scope][stage], approved.values[stage], []
    shared = {
        "schema": SCHEMA, "design": l09.DESIGN, "scope": SCOPES[approved.scope], "stage": stage,
        **approved.links, "code_commit": commit, "world_id": b01.UNIT.world_id,
        "init_id": b01.UNIT.init_id, "kl_alt_null": b01.KL, **f28.CLOCK, "case": l09.CASE.name,
        "target_first_tick": l09.CASE.first, "target_last_tick": l09.CASE.last,
        "nuisance_first_tick": ONSET + 1, "loss_cap": monitor.LOSS_CAP, "alpha": pc.ALPHA,
        "generator_role": key.role, "first_replicate": key.first, "n_base": key.n_base,
        "batch_bases": BATCH[approved.scope], "independent_unit": risk.BASE,
        "interval_scope": INTERVALS, "multiplicity": "NOT_CORRECTED", "selection": "NONE",
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED}

    def where(record, endpoint, cell):
        """Record, endpoint and cohort of one row."""
        cohort = cohorts[label(*cell[1:])]
        return {
            **shared, "record": record, "endpoint": endpoint,
            "endpoint_rank": ENDPOINTS[endpoint], "calibrated_event": pc.ENDPOINTS[endpoint],
            "reading": pr.READINGS[stage, endpoint], "target": cell.target,
            "target_sha256": approved.fit["study"]["target_sha256"].get(cell.target),
            "condition": cell.stratum, "innovation_sha256": cohort["innovation_sha256"],
            "input_sha256": cohort["input_sha256"]}

    for place, cell in product(READINGS, cells(stage)):
        found = side(approved, place, cell.stratum)
        row = {**where(RISK if stage == HOLD else r0.ARM, place[2], cell), **found,
               "status": approved.statuses[place]}
        if place in approved.cuts:
            hits = own[label(*place, *cell[1:])]
            row["hits_sha256"] = array_sha256(hits)
            if stage == HOLD:
                row["status"] = found["risk_status"]
            else:
                row.update(f28r.arm_fields(l09.CASE, place[2], hits))
        rows.append(row)
    for (question, tracks), endpoint, cell in product(CONTRASTS, ENDPOINTS, cells(stage)):
        places = [(*track, endpoint) for track in tracks]
        row = {**where(RISK_CONTRAST if stage == HOLD else r0.CONTRAST, endpoint, cell),
               "question": question, "view": pc.ARMS[tracks[0][0]].view}
        blocks = set()
        for prefix, place in zip(PREFIXES, places):
            found = side(approved, place, cell.stratum)
            row.update({f"{prefix}{name}": found.get(name) for name in SIDE})
            if place[1] == KERNEL:
                blocks.add(found["reference_blocks"])
        row["c08_block_counts"] = {0: "NO_C08_SIDE", 1: "EQUAL"}.get(len(blocks), "UNEQUAL")
        usable = all(place in approved.cuts for place in places)
        values = [base_values(stage, endpoint, own[label(*place, *cell[1:])])
                  for place in places] if usable else []
        for metric in METRICS[stage]:
            main_row = metric == f28.USEFUL_LOSS and endpoint == pc.BASE_ANY
            measured = {"status": r0.PAIR_UNUSABLE}
            if usable:
                measured = compare(metric, [part[metric] for part in values])
            rows.append({**row, "metric": metric, "delta_favoring_left": FAVORING[metric],
                         "family": "PRIMARY" if main_row else "SECONDARY", **measured})
    return pd.DataFrame(rows)


def direct_pairs(approved, stage, place, cell):
    """Signed first hits of every base as lists, with sign +1 twice for ORIENTATION_PLUS."""
    pairs = approved.values[stage][label(*place, *cell)].tolist()
    return [[pair[0]] * 2 for pair in pairs] if place[2] == pc.PLUS else pairs


def direct_contrast(metric, sides):
    """Paired fields of two or four lists of signed first hits on the same bases."""
    values = [[out.direct_value(metric, pair) for pair in pairs] for pairs in sides]
    gaps = [None if None in base else sum(
        sign * value for sign, value in zip(SIGNS_OF[len(sides)], base)) for base in zip(*values)]
    binary = metric == b03.ALARM_ANY and len(sides) == 2 and None not in gaps
    return {**dict(zip(("delta", "se", "lo95", "hi95"), out.direct_interval(gaps))),
            "status": r0.PAIR_INVALID if None in gaps else COMPLETE,
            "n_pairs": len(gaps) - gaps.count(None),
            "discordant_up": sum(gap > 0 for gap in gaps) if binary else None,
            "discordant_down": sum(gap < 0 for gap in gaps) if binary else None}


def check_direct(table, approved, stage):
    """Raise unless every measured field of a read table follows from the first hits."""
    risks = {(place, stratum): out.direct_risk(direct_pairs(
        approved, HOLD, place, (l09.NONE, stratum)))
        for place, stratum in product(approved.cuts, b01.STRATA)}
    per_cell = len(READINGS) + len(CONTRASTS) * len(ENDPOINTS) * len(METRICS[stage])
    l12._match(f"{stage}.csv rows", len(table), per_cell * len(cells(stage)))
    for row in table.to_dict("records"):
        single, cell = row["record"] in (RISK, r0.ARM), (row["target"], row["condition"])
        size = 1 if single else 4 if row["question"] == INTERACTION else 2
        places = [(row[f"{prefix}arm"], row[f"{prefix}detector"], row["endpoint"])
                  for prefix in PREFIXES[:size]]
        usable, found = all(place in approved.cuts for place in places), {}
        for prefix, place in zip(PREFIXES, places):
            known, names = place in approved.cuts, (*out.COUNTS, "attained_risk")
            found[f"{prefix}boundary"] = approved.cuts[place].boundary if known else None
            found.update({f"{prefix}{name}": risks[place, cell[1]][name] if known else None
                          for name in names})
        if not usable:
            found["status"] = approved.statuses[places[0]] if single else r0.PAIR_UNUSABLE
        else:
            sides = [direct_pairs(approved, stage, place, cell) for place in places]
            if row["record"] == RISK:
                found["status"] = risks[places[0], cell[1]]["status"]
            elif single:
                found.update(out.direct_arm(sides[0]))
            else:
                found.update(direct_contrast(row["metric"], sides))
        if single and row["endpoint"] == pc.PLUS:
            found = {name: value for name, value in found.items() if not name.endswith("_neg")}
        wrong = [name for name, value in found.items()
                 if not out.agree(row.get(name, math.nan), value)]
        l12._match(f"{stage} {row['record']} {label(*places[0], *cell)} differences", wrong, [])


def fixed_fields(approved, stage):
    """Fields of a record that its predecessors and this code decide before the draw."""
    return {"schema": SCHEMA, "stage": stage, "scope": SCOPES[approved.scope], **approved.links,
            "plan": plan(approved.scope), "study": approved.fit["study"],
            "versions": approved.fit["versions"]}


def check_arrays(approved, stage, arrays):
    """Raise unless one signed pair per base is stored for every reading of a stage."""
    places = approved.cuts
    if stage == CAL:
        places = [track for track in TRACKS if track[1] == PAGE
                  or approved.fit["arms"][track[0]]["kernel_status"] == l09.ACCEPTED]
    expected = {label(*place, *cell[1:]) for place, cell in product(places, cells(stage))}
    found = {name for name in arrays if not name.startswith(("CODES ", "STATE "))}
    out._agree(f"{stage} private arrays", found, expected)
    shape = COHORTS[approved.scope][stage].n_base, len(b01.SIGNS)
    l12._match(f"{stage} private shapes", {arrays[name].shape for name in found}, {shape})


def approve(args, approved, stage):
    """Approved with one more stage, if its files follow from its private arrays."""
    key, digest = open_role(approved, stage), getattr(args, f"{stage.lower()}_sha256", None)
    if digest is None:
        raise ValueError(f"{stage} needs the approved file SHA-256 of its JSON record")
    record = json.loads(out.read_exact(args.published / f"{stage}.json", digest))
    l07r.check_record(stage, record, fixed_fields(approved, stage))
    check_cohorts(stage, record["cohorts"], key)
    arrays = l06.load_private(args.private_dir / PRIVATE[stage], record["private_sha256"])
    check_arrays(approved, stage, arrays)
    found = approved._replace(values={**approved.values, stage: arrays})
    if stage == CAL:
        check_states(approved.fit["arms"], arrays)
        statuses, cuts = read_cuts(approved.fit["arms"], record["cuts"], arrays)
        found = found._replace(statuses=statuses, cuts=cuts)
    else:
        data = out.read_exact(args.published / f"{stage}.csv", record["csv_sha256"])
        table = make_table(found, stage, record["cohorts"], record["code_commit"])
        rebuilt = e0._sha256(out.fair_bytes(table))
        l12._match(f"{stage}.csv rebuilt from the first hits", rebuilt, record["csv_sha256"])
        check_direct(out.read_table(data), found, stage)
    return found._replace(links={**approved.links, f"{stage.lower()}_sha256": digest},
                          records={**approved.records, stage: record})


def write_record(args, approved, stage, profile, **fields):
    """Write the JSON record of one stage once and return the digest that approval must quote."""
    body = b03._plain({**fixed_fields(approved, stage), "code_commit": args.code_commit, **fields})
    profile = {**profile, "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        profile["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    output = args.output_dir / f"{stage}.json"
    b03.write_seal({**body, "content_sha256": risk._json_sha256(body), "profile": profile}, output)
    digest = e0._sha256(output.read_bytes())
    print(f"{output.name} sha256={digest} profile={json.dumps(profile)}", flush=True)
    return digest


def run_stage(args, stage):
    """Open one role after every gate, publish its aggregates and return its record digest."""
    started = time.perf_counter()
    out.check_closed(args, *STAGES[STAGES.index(stage):])
    approved = bind(args)
    for earlier in NEEDS[stage]:
        approved = approve(args, approved, earlier)
    if approved.scope == l09.TOY:
        study = l09.toy_study()
    else:
        study = l09.load_study(
            args.source_csv, args.checkpoint_dir, args.lineage_root, device=args.device)
    frozen, projected = requalify(approved, study, stage)
    opened = time.perf_counter()
    arrays, cohorts, parts = scan(study, frozen, approved, stage)
    fields = {"cohorts": b03._plain(cohorts)}
    if stage == CAL:
        arrays.update(state_arrays(frozen))
        check_states(approved.fit["arms"], arrays)
        fields["cuts"] = seal_cuts(approved.fit["arms"], arrays)
        read_cuts(approved.fit["arms"], fields["cuts"], arrays)
    else:
        found = approved._replace(values={**approved.values, stage: arrays})
        table = make_table(found, stage, fields["cohorts"], args.code_commit)
        check_direct(out.read_table(out.fair_bytes(table)), found, stage)
    check_arrays(approved, stage, arrays)
    fields["private_sha256"] = l06.save_private(args.private_dir / PRIVATE[stage], arrays)
    if stage != CAL:
        digest = e0.publish(table, args.output_dir / f"{stage}.csv")
        fields.update(rows=len(table), csv_sha256=digest)
    ended = time.perf_counter()
    return write_record(args, approved, stage, {
        "seconds": ended - started, "seconds_after_opening": ended - opened,
        "projected_seconds": projected, "part_seconds": parts}, **fields)


def redraw(approved, study, stage):
    """Raise unless the raw rows of an approved stage, drawn again, have its digests and support."""
    key, recorded = COHORTS[approved.scope][stage], approved.records[stage]["cohorts"]
    for cell in cells(stage):
        digests = row_digests(key)
        expected = l09.CASE.changed if stage == ALT else np.zeros(TICKS, dtype=bool)
        for bases in batches(key, BATCH[approved.scope]):
            null, rows = l09.draw_batch(study, key, cell, bases)
            update_rows(digests, null, rows)
            twin = r0.apply_stratum(null, cell.stratum, study.world.nonlinear)
            moved = (rows[:, 0] != twin).any(axis=(0, 2))
            checks = np.array_equal(moved, expected), np.array_equal(rows[:, 1], -rows[:, 0])
            l12._match(f"{label(*cell)} support and reflection", checks, (True, True))
        for name, digest in digests.items():
            l12._match(f"{label(*cell)} {name}", digest.hexdigest(),
                       recorded[label(*cell[1:])][name])


def direct_page(path):
    """(375,) diagonal Page score of one mapped path, one tick and window at a time."""
    dim, scores = path.shape[1], np.full(TICKS, -np.inf)
    totals = dict.fromkeys(l09.kernels.WINDOWS, 0.0)
    for index in range(START, TICKS):
        past = path[index - START:index]
        second, energy = past.T @ past / START, (past ** 2).sum(axis=1)
        noise = ((energy ** 2).mean() - (second ** 2).sum()) / START
        distance = ((second - np.eye(dim)) ** 2).sum()
        share = max(min(noise, distance) / distance, 1.0 / START) if distance > 0.0 else 1.0
        variance = share + (1.0 - share) * np.diag(second)
        for window, total in totals.items():
            count = min(window, index)
            theta = path[index - count:index].mean(axis=0)
            strength = count * (theta ** 2 / variance).sum()
            theta = theta * (1.0 - (dim - 2.0) / max(strength, dim - 2.0))
            theta = theta / max(1.0, math.sqrt((theta ** 2 / variance).sum()))
            step = (theta / variance * (path[index] - theta / 2.0)).sum()
            totals[window] = max(0.0, total + step)
        scores[index] = max(totals.values())
    return scores


def direct_kernel(bandwidth, variance, blocks, warm_start, path):
    """(375,) C08 maximum of one mapped path from whole Gram matrices, without its recursion."""
    def gram(left, right):
        """Gaussian kernel of every pair of rows."""
        squared = ((left[:, None] - right[None]) ** 2).sum(axis=-1)
        return np.exp(-squared / (2.0 * bandwidth[0] ** 2))

    history, scores = np.concatenate([warm_start, path[START:]]), np.full(TICKS, -np.inf)
    own, width = gram(history, history), blocks.shape[1]
    sides = [(gram(block, block), gram(history, block)) for block in blocks]
    for index, (size, spread) in product(range(START, TICKS), zip(l09.BLOCK_SIZES, variance)):
        stop, apart = index - START + width, ~np.eye(size, dtype=bool)
        recent, total = slice(stop - size, stop), 0.0
        for within, across in sides:
            cross = across[recent, -size:]
            total += (own[recent, recent] + within[-size:, -size:] - cross - cross.T)[apart].sum()
        value = total / (len(blocks) * size * (size - 1)) / math.sqrt(spread)
        scores[index] = max(scores[index], value)
    return scores


def follows(stage, value, path, boundary):
    """Whether one stored maximum or first hit agrees with a replayed score path."""
    if math.isnan(value) or (stage != CAL and value == monitor.INVALID):
        return not np.isfinite(path[START:]).all()
    return l07r.follows(stage, value, path, boundary)


def replay(approved, stage):
    """Score the stored codes of the first bases of every cell again, without both kernels."""
    state, own, arms = approved.values[CAL], approved.values[stage], approved.fit["arms"]
    for cell, name in product(cells(stage), l09.ARMS):
        codes = own[label("CODES", pc.ARMS[name].view, *cell[1:])]
        if pc.ARMS[name].component == pc.ODD:
            half = (codes[:, 0] - codes[:, 1]) / 2.0
            codes = np.stack([half, -half], axis=1)
        center, scale, active = (state[label("STATE", name, part)] for part in REFERENCE_STATE)
        mapped = (codes[..., active] - center) / scale
        paths = mapped.reshape(-1, *mapped.shape[2:])
        scores = {PAGE: [direct_page(path) for path in paths]}
        if arms[name]["kernel_status"] == l09.ACCEPTED:
            parts = [state[label("STATE", name, part)] for part in KERNEL_STATE]
            scores[KERNEL] = [direct_kernel(*parts, path) for path in paths]
        for detector, found in scores.items():
            places = [(name, detector)] if stage == CAL else [
                place for place in approved.cuts if place[:2] == (name, detector)]
            for place in places:
                stored = own[label(*place, *cell[1:])][:REPLAY].reshape(-1).tolist()
                boundary = None if stage == CAL else approved.cuts[place].boundary
                agreed = [follows(stage, value, path, boundary)
                          for value, path in zip(stored, found)]
                l12._match(f"{stage} replayed {label(*place, *cell[1:])}", agreed,
                           [True] * REPLAY * len(b01.SIGNS))


def run_verify(args):
    """Check every stage whose digest is given, in order, and write nothing."""
    approved = bind(args)
    study = l09.make_study({}, d0.make_world(e0.SEED, b01.UNIT.world_id), {})
    out._agree("target digests", study.identity["target_sha256"],
               approved.fit["study"]["target_sha256"])
    for stage in STAGES:
        if getattr(args, f"{stage.lower()}_sha256") is not None:
            approved = approve(args, approved, stage)
            redraw(approved, study, stage)
            replay(approved, stage)
            print(f"{stage} verified readings={len(READINGS)} replay_bases={REPLAY}", flush=True)


def run_smoke(args):
    """Every stage on toy codes and toy cohorts, each approved by the digest it returned."""
    fixed = l09.design()
    b03.write_seal({**fixed, "design_sha256": risk._json_sha256(fixed)},
                   args.output_dir / "DESIGN.json")
    l09.main(["smoke", "--output-dir", str(args.output_dir)])
    args.pins = {stage: e0._sha256((args.output_dir / f"{stage}.json").read_bytes())
                 for stage in (l09.FIT, l09.DEV)}
    for stage in STAGES:
        setattr(args, f"{stage.lower()}_sha256", run_stage(args, stage))
    run_verify(args)


def _parser():
    """Command line of the five stages."""
    parser = argparse.ArgumentParser(description="F28-L09 staged CAL, HOLD and ALT outcomes")
    stages = parser.add_subparsers(dest="stage", required=True)
    digests = {"smoke": (), "cal": (), "hold": (CAL,), "alt": (CAL, HOLD), "verify": STAGES}
    for stage, approved in digests.items():
        options = stages.add_parser(stage)
        options.set_defaults(scope=l09.PRODUCTION, pins=PUBLISHED)
        paths = {"--private-dir": "existing local directory of mode 0700, apart from the others"}
        if stage != "verify":
            paths["--output-dir"] = "existing directory of the new published files"
        if stage == "smoke":
            options.set_defaults(scope=l09.TOY, device="cpu", code_commit=None)
        else:
            paths["--published"] = "directory of the accepted files and of every approved stage"
        if stage in ("cal", "hold", "alt"):
            paths.update({"--source-csv": "original L05 table",
                          "--checkpoint-dir": "private L13 directory",
                          "--lineage-root": "B03 cache root, read for norm/READY.json alone"})
            options.add_argument("--device", required=True, help="cuda:0")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
        for role in approved:
            options.add_argument(
                f"--{role.lower()}-sha256", type=pc._digest,
                required=stage != "verify" or role == CAL,
                help=f"approved file SHA-256 of {role}.json")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    args = _parser().parse_args(argv)
    if args.stage == "smoke":
        args.published = args.output_dir
    out.check_private(args)
    if args.stage in ("smoke", "verify"):
        {"smoke": run_smoke, "verify": run_verify}[args.stage](args)
    else:
        run_stage(args, args.stage.upper())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
