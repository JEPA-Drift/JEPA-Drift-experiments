"""F28-L10-R: staged CAL, HOLD and ALT outcomes of the type-blind bank in channel units.

CLI: python -m experiments.dec28_l4_f28_l10_outcomes STAGE --private-dir DIR [...]
    smoke   --output-dir DIR: design, FIT, DEV, every stage and verify on toy codes, on the CPU
    cal     RUN: CAL.json, the strict cutoffs of every view and arm
    hold    RUN --cal-sha256 HEX: HOLD.csv and HOLD.json
    alt     RUN --cal-sha256 HEX --hold-sha256 HEX: ALT.csv and ALT.json
    verify  --published DIR --maps NPZ --cal-sha256 HEX [--hold-sha256 HEX [--alt-sha256 HEX]]
RUN is --published DIR --output-dir DIR --maps NPZ --source-csv CSV --checkpoint-dir DIR
--cache-root DIR --scales JSON --device cuda:0 --code-commit SHA. A digest is the approved file
SHA-256 of a JSON record. Exit status is 0 for a complete stage. Any mismatch raises. Nothing is
trained, selected or overwritten. The JSON file of a stage is written last, so a stage without it
is incomplete and must be cleared by hand.

Gates: every stage checks the design, FIT and DEV at their fixed digests, the FIT commit, the
private score maps and the B11 scale lineage. A drawing stage repeats the scales and every DEV
cell exactly, then projects its cost, before a row of the new role is drawn. hold also needs the
approved CAL.json with every cutoff, and alt CAL.json and HOLD.json, with their private arrays.

Readings: rows, scores, units, ranks and first members are those of dec28_l4_f28_l10. Reflected
signs share one base. A channel is failed from its first nonfinite tick on, and a bank from the
first failed tick of any of its channels. A path that fails before its alarm is INVALID: it is
counted, and every mean that needs it is empty. Oracles are read in HOLD and at their own target.

Tables: RISK and RISK_CONTRAST rows in HOLD.csv. TARGET, CONTRAST, WORST and WORST_CONTRAST rows
in ALT.csv. A contrast has one difference per base, and both sides carry their HOLD risk. The
worst-target difference is one of two maxima of means, so it has no interval. mean_delay is
conditional on a useful hit.

Checks: every approval ranks the stored CAL maxima again, by sorting and in whole tail counts,
rebuilds its table byte for byte, repeats each field by plain counting, and reads the stored
scores of the first REPLAY bases again tick by tick. verify also draws the raw rows again.

Reading: one world, conditional on the fits, scales, maps and CAL. Rows share bases and are
dependent, intervals are pointwise, equal nominal levels do not make risks equal, and no cutoff
is anytime valid.
"""
import argparse
import json
import math
import resource
import time
from bisect import bisect_left
from collections import Counter
from dataclasses import asdict
from fractions import Fraction
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b11 as b11
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l06 as l06
from experiments import dec28_l4_f28_l07 as l07
from experiments import dec28_l4_f28_l10 as l10
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, COVARIANCE, HOLD, MEAN, OBS_DIM, ONSET, TICKS
from experiments.masked_night_monitor import INVALID, LOSS_CAP, NO_ALARM, USEFUL_LAST
from experiments.masked_night_train import COMPLETE
from jepadrift import pipelines

SCHEMA, STAGES = "F28_L10_OUTCOMES_V1", (CAL, HOLD, ALT)
# Accepted design content, FIT source commit, and file digests of FIT.json and DEV.json.
DESIGN_SHA256 = "ca158d9ee64655c6723e105587f4c41287cfa4ebc73caa82a44e9e586e37cb36"
FIT_COMMIT = "c1b61ae95d6e98fe6f4124d020e4f93ae5986297"
PUBLISHED = {
    l10.FIT: "7325abd9370d99a9964f4495bc8898a32b0fa90aaef4a0b4c08047db664b501f",
    l10.DEV: "21781f8e69719d5587ceb5fcfd1be17178e0d6b2eadb3e0c250691884ce76c9e"}
COMMITS = {l10.PRODUCTION: FIT_COMMIT, l10.TOY: None}
SCOPES = {l10.PRODUCTION: "W101_STAGED_OUTCOME", l10.TOY: l10.TOY}
# The approved records that must be open before a role is.
NEEDS = {CAL: (), HOLD: (CAL,), ALT: (CAL, HOLD)}
PRIVATE = {CAL: "CAL_MAXIMA.npz", HOLD: "HOLD_HITS.npz", ALT: "ALT_HITS.npz"}
# The toy cohorts are the witness keys of l10, so its toy rows must come out again.
COHORTS = {l10.PRODUCTION: l10.CLOSED, l10.TOY: {
    CAL: l10.PLANS[l10.TOY][l10.TOY_CAL], HOLD: l10.PLANS[l10.TOY][l10.TOY_HOLD],
    ALT: l10.PLANS[l10.TOY][l10.TOY_ALT]}}
STAGE_SECONDS, REPLAY, START = 3600.0, 2, l10.START
SCORES, LOWEST = "SCORES", -np.finfo(np.float64).max
RISK_CONTRAST, WORST_CONTRAST = "RISK_CONTRAST", "WORST_CONTRAST"
METRICS = {HOLD: (b03.ALARM_ANY,), ALT: r0.METRICS[ALT]}
FAVORING = {b03.ALARM_ANY: "NEGATIVE", r0.LOSS: "NEGATIVE", r0.USEFUL: "POSITIVE",
            r0.PREALARM: "NEGATIVE"}
# Published mean of each metric that an arm row has.
MEANS = {HOLD: {r0.ALARM: b03.RISK[0], b03.ALARM_ANY: b03.RISK[1]},
         ALT: {r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall", r0.PREALARM: "prealarm_rate"}}
WORST_LOSS, NO_INTERVAL = "WORST_TARGET_LOSS", "NOT_COMPUTED_FOR_A_MAXIMUM_OF_MEANS"
INTERVALS = "POINTWISE_PAIRED_95_CONDITIONAL_ON_ONE_WORLD_FIT_MAPS_AND_CAL"


class Contrast(NamedTuple):
    """Question, arm, its reference, and the one target that both are read at or NONE."""
    question: str
    arm: str
    reference: str
    target: str


class Approved(NamedTuple):
    """Checked predecessors: digests, records, DEV cells, frozen units, cutoffs and arrays."""
    scope: str
    links: dict
    fit: dict
    dev: dict
    dev_cells: pd.DataFrame
    frozen: l10.Frozen
    records: dict
    cuts: dict
    values: dict


def _contrasts():
    """Every registered contrast of dec28_l4_f28_l10 within one view."""
    parts, rules = tuple(l10.LOCATIONS), (l10.SCALED, l10.TAIL, l10.UNION)
    found = [Contrast(question, f"{part}_{l10.TAIL}", f"{part}_{rule}", l10.NONE)
             for question, rule in (("UNITS", l10.SCALED), ("CALIBRATION", l10.UNION))
             for part in parts]
    found += [Contrast("READING", f"{l10.ODD}_{rule}", f"{l10.RAW}_{rule}", l10.NONE)
              for rule in rules]
    for rule, part in product(rules, parts):
        for target, channel in ((MEAN, l10.LOCATIONS[part]), (COVARIANCE, l10.SPREAD)):
            found.append(Contrast(
                "SEARCH_COST", f"{part}_{rule}", f"{l10.ORACLE}_{channel}", target))
    return tuple(found)


CONTRASTS = _contrasts()


def label(*parts):
    """Name of one private array or cohort."""
    return " ".join(parts)


def cells(role):
    """Every cell of one role in published order: its targets, then both regimes."""
    targets = l10.TARGETS if role == ALT else (l10.NONE,)
    return [l10.Cell(role, *place) for place in product(targets, b01.STRATA)]


def applies(target, cell):
    """Whether an arm or contrast of this target is read in a cell; a null cell reads all."""
    return l10.NONE in (target, cell.target) or target == cell.target


def plan(scope):
    """What every record of one scope fixes beyond the design, with the sources it omits."""
    l10.check_plans()
    files = Path(__file__), Path(pipelines.__file__), Path(l10.tails.__file__)
    return b03._plain({
        "cohorts": {stage: key._asdict() for stage, key in COHORTS[scope].items()},
        "needs": NEEDS, "chunk_bases": l10.CHUNK, "contrasts": CONTRASTS, "metrics": METRICS,
        "cutoff": "STRICT_RANK_PER_REGIME_THEN_LARGER_OF_BOTH_AND_FIXED_AFTER_CAL",
        "failed_paths": "COUNTED_AND_WITHHELD_NEVER_CAPPED", "replay_bases": REPLAY,
        "stage_seconds": STAGE_SECONDS,
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def open_role(approved, role):
    """Generator key of one role, if its predecessors alone are approved with every cutoff."""
    l12._match(f"approved records before {role}", tuple(approved.records), NEEDS[role])
    missing = [label(*place) for place, cut in approved.cuts.items() if cut is None]
    l12._match(f"cutoffs missing before {role}", missing, [])
    return COHORTS[approved.scope][role]


def check_record(name, record, expected):
    """Raise unless a record has its own content digest and every expected field."""
    body = {field: value for field, value in record.items() if field not in out.UNSEALED}
    l12._match(f"{name} content_sha256", record.get("content_sha256"), risk._json_sha256(body))
    for field, value in expected.items():
        out._agree(f"{name} {field}", record.get(field), value)


def check_scales(fit, table, scope):
    """Raise unless the FIT scales are the four-base means of the accepted B11 lineage."""
    rows = table[table["record"] == l10.SCALE].set_index(["view", "channel"])
    for view, channel in product(l10.VIEWS, l10.CHANNELS):
        sealed, name = fit["anchor"][view], f"{view} {channel}"
        scale = sealed["scales"][channel]
        l12._match(f"{name} scale", b11.mean_scale(name, sealed["base_maxima"][channel]), scale)
        l12._match(f"{name} FIT.csv scale", float(rows.loc[(view, channel), "scale"]), scale)
    if scope == l10.PRODUCTION:
        study = fit["study"]
        l12._match("B11 scale artifact", study["scales_sha256"], l10.SCALES_SHA256)
        l12._match("registered targets", study["target_sha256"], l10.TARGET_SHA256)
        origin = {channel: l10.HISTORICAL if channel in l10.MEMBER else l10.PROSPECTIVE
                  for channel in l10.CHANNELS}
        for view, channel in product(l10.VIEWS, l10.CHANNELS):
            found = rows.loc[(view, channel), "scale_origin"]
            l12._match(f"{view} {channel} scale origin", found, origin[channel])
        for view in l10.VIEWS:
            raw = fit["anchor"][view]["transform_sha256"][l10.RAW]
            l12._match(f"{view} B11 transform", raw, study["transforms"][view]["transform_sha256"])


def bind(args):
    """Approved of the published design, FIT, DEV and private score maps; draws nothing."""
    fixed, pins = json.loads((args.published / "DESIGN.json").read_bytes()), args.pins
    l12._match("design_sha256", fixed.pop("design_sha256", None), DESIGN_SHA256)
    l12._match("design content sha256", risk._json_sha256(fixed), DESIGN_SHA256)
    here = l10.design()
    for name in dict.fromkeys((*here, *fixed)):
        out._agree(f"design {name}", here.get(name), fixed.get(name))
    fit, dev = (json.loads(out.read_exact(args.published / f"{stage}.json", pins[stage]))
                for stage in (l10.FIT, l10.DEV))
    shared = {"schema": l10.SCHEMA, "scope": args.scope, "design_sha256": DESIGN_SHA256,
              "code_commit": COMMITS[args.scope], "closed_roles": list(l10.CLOSED)}
    check_record(l10.FIT, fit, {**shared, "stage": l10.FIT})
    check_record(l10.DEV, dev, {
        **shared, "stage": l10.DEV, "fit_sha256": pins[l10.FIT],
        "cutoffs": "TOY_ONLY_AND_DISCARDED" if args.scope == l10.TOY else "NONE_COMPUTED",
        **{name: fit[name] for name in ("study", "versions")}})
    key = l10.PLANS[args.scope][l10.SCORE_FIT]._asdict()
    l12._match("SCORE_FIT key", {name: fit["score_fit"][name] for name in key}, key)
    tables = [out.read_table(out.read_exact(args.published / f"{name}.csv", body["csv_sha256"]))
              for name, body in ((l10.FIT, fit), (l10.DEV, dev))]
    check_scales(fit, tables[0], args.scope)
    cells_of_dev = tables[1][tables[1]["record"] == l10.CHECK]
    l12._match("DEV check status", set(cells_of_dev["status"]), {l24.PASS})
    stored = l06.load_private(args.maps, fit["maps_file_sha256"])
    maps = {view: l10.restore_map(stored[view]) for view in l10.VIEWS}
    found = {view: tail_map.sha256() for view, tail_map in maps.items()}
    l12._match("private score map sha256", found, fit["map_sha256"])
    scales = {view: np.array([fit["anchor"][view]["scales"][channel] for channel in l10.CHANNELS])
              for view in l10.VIEWS}
    links = {"design_sha256": DESIGN_SHA256, "fit_sha256": pins[l10.FIT],
             "dev_sha256": pins[l10.DEV]}
    return Approved(args.scope, links, fit, dev, cells_of_dev, l10.Frozen({}, scales, maps),
                    {}, {}, {})


def requalify(approved, source, reference, stage):
    """({(view, reading): Fit}, projected seconds), if the scales and all DEV cells repeat."""
    l12._match("library versions", out.versions(), approved.fit["versions"])
    out._agree("requalified study", source.identity, approved.fit["study"])
    fits, _, anchor = l10.fit_anchor(reference)
    out._agree("repeated FIT anchor", b03._plain(anchor), approved.fit["anchor"])
    started, frozen = time.perf_counter(), approved.frozen._replace(fits=fits)
    rows, cohorts, n_cells = l10.dev_rows(source, frozen, approved.scope, Counter())
    seconds = time.perf_counter() - started
    out._agree("repeated DEV cohorts", b03._plain(cohorts), approved.dev["cohorts"])
    names = ["role", "target", "condition", "view", "scores_sha256"]
    out._agree("repeated DEV cells", [[row[name] for name in names] for row in rows],
               approved.dev_cells[names].to_numpy().tolist())
    projected = seconds / n_cells * len(cells(stage)) * COHORTS[approved.scope][stage].n_base
    if projected > STAGE_SECONDS:
        raise ValueError(f"{stage} projects to {projected:.0f} s, above {STAGE_SECONDS:.0f} s")
    return fits, projected


def open_scores(fits, view, codes):
    """l10.channel_scores of a block with failed paths, NaN from the first failed tick on."""
    raw, fit = b11.member_scores(fits[view, l10.RAW], codes), fits[view, l10.ODD]
    paths = b03.map_paths(fit, pc.arm_codes(f"{l10.ODD}_{view}{b01.WIDTH}", codes))
    odd = b03.score(b11.LOCATION, fit, paths).reshape(raw[b11.LOCATION].path.shape)
    scores = np.stack([raw[b11.LOCATION].path, odd, raw[b11.SPREAD].path], axis=-1)
    gap = np.abs(odd[:, 0, START:] - odd[:, 1, START:])
    limit = pc.REFLECTION_RTOL * np.nanmax(odd, initial=0.0)
    if not np.array_equal(paths[1::2], -paths[::2], equal_nan=True) or (gap > limit).any():
        raise ValueError(f"{view} odd codes or scores differ between the signs")
    failed = np.isnan(scores)
    failed[:, :, START:] |= ~np.isfinite(scores[:, :, START:])
    scores[np.logical_or.accumulate(failed, axis=2)] = np.nan
    return scores


def scored(source, fits, key, cell, seconds):
    """l10.scored_chunks of one cell, where a chunk with a failed path is kept as open_scores."""
    bases = l10.key_bases(key)
    for start in range(0, len(bases), l10.CHUNK):
        part = bases[start:start + l10.CHUNK]
        try:
            found = list(l10.scored_chunks(source, fits, key, cell, part, seconds))
        except ValueError:
            rows = l10.draw_rows(source, key, cell, part)
            codes = l07.encode(source.views, rows)
            scores = {view: open_scores(fits, view, block) for view, block in codes.items()}
            if not any(np.isnan(block).any() for block in scores.values()):
                raise
            found = [(part, rows, scores)]
        yield from found


def unit_values(rule, frozen, view, scores):
    """l10.statistic of every path, NaN where a channel has failed; no later score is read."""
    failed = np.isnan(scores)
    if rule != l10.TAIL or not failed.any():
        return l10.statistic(rule, frozen, view, scores)
    values = l10.statistic(rule, frozen, view, np.where(failed, LOWEST, scores))
    values[failed] = np.nan
    return values


def read_members(values, cutoffs):
    """l10.member_hits, with INVALID for a member that is silent when any channel fails."""
    members = l10.member_hits(values, cutoffs)
    failed = np.isnan(values[:, :, START:]).any(axis=3)
    lost = failed.any(axis=2)
    stop = np.where(lost, failed.argmax(axis=2) + START + 1, TICKS + 1)[..., None]
    silent = (members == NO_ALARM) | (members >= stop)
    return np.where(lost[..., None] & silent, INVALID, members)


def bank_hits(members):
    """(base, sign) first hits of a bank, INVALID for a path that fails before its alarm."""
    hits = l10.lead(members)[0]
    return np.where((hits == NO_ALARM) & (members == INVALID).any(axis=2), INVALID, hits)


def outcome(arm, role, members):
    """l10.outcome_fields, with the failed paths counted and their means withheld."""
    hits = bank_hits(members)
    fields = {**l10.outcome_fields(arm, role, members), **b03.arm_fields(role, hits)}
    if (hits == INVALID).any():
        fields.pop("mean_delay", None)
    return fields


def read(approved, role, cell, view, scores):
    """{place: values} kept of one block: CAL base maxima by rule, then member ticks by arm."""
    units = {rule: unit_values(rule, approved.frozen, view, scores) for rule in l10.LEVELS}
    if role == CAL:
        return {(view, rule): l10.path_maxima(values) for rule, values in units.items()}
    found = {}
    for name, arm in l10.ARMS.items():
        if applies(arm.target, cell):
            levels = [approved.cuts[view, name][channel].boundary for channel in arm.channels]
            found[view, name] = read_members(units[arm.rule][..., l10.columns(arm)], levels)
    return found


def scan(source, fits, approved, role):
    """({name: array}, {cell: cohort fields}, {part: seconds}) of one opened role."""
    key, kept, cohorts, seconds = open_role(approved, role), {}, {}, Counter()
    shape = key.n_base, len(b01.SIGNS)
    for cell in cells(role):
        where, early = cell[1:], {}
        whole = b01._stream_digest((*shape, TICKS, OBS_DIM))
        prefix = b01._stream_digest((*shape, ONSET, OBS_DIM))
        for _, rows, scores in scored(source, fits, key, cell, seconds):
            whole.update(rows.tobytes())
            prefix.update(rows[:, :, :ONSET].tobytes())
            for view, found in scores.items():
                digest = early.setdefault(
                    view, b01._stream_digest((*shape, ONSET, len(l10.CHANNELS))))
                digest.update(found[:, :, :ONSET].tobytes())
                kept.setdefault(label(SCORES, view, *where), [found[:REPLAY].copy()])
                for place, values in read(approved, role, cell, view, found).items():
                    kept.setdefault(label(*place, *where), []).append(values)
        cohorts[label(*where)] = {
            **key._asdict(), "input_sha256": whole.hexdigest(),
            "prefix_sha256": prefix.hexdigest(),
            "score_prefix_sha256": {view: digest.hexdigest() for view, digest in early.items()}}
    check_cohorts(role, cohorts, key)
    return {name: np.concatenate(parts) for name, parts in kept.items()}, cohorts, seconds


def check_cohorts(role, cohorts, key):
    """Raise unless all cells have this key, one raw prefix and one prefix of every score."""
    l12._match(f"{role} cells", list(cohorts), [label(*cell[1:]) for cell in cells(role)])
    first = next(iter(cohorts.values()))
    for name, part in cohorts.items():
        l12._match(f"{role} {name} key", {field: part[field] for field in key._fields},
                   key._asdict())
        for field in ("prefix_sha256", "score_prefix_sha256"):
            out._agree(f"{role} {name} {field}", part[field], first[field])


def cal_groups(arm, maxima):
    """One {regime: (base,) maxima} per cutoff of an arm: each member alone, or all jointly."""
    own = {stratum: values[:, l10.columns(arm)] for stratum, values in maxima.items()}
    if arm.rule != l10.UNION:
        return [{stratum: values.max(axis=1) for stratum, values in own.items()}]
    return [{stratum: values[:, column] for stratum, values in own.items()}
            for column in range(len(arm.channels))]


def seal_cuts(approved, arrays):
    """Record row of every view and arm: status, cutoffs, and ranks with ties and saturation."""
    rows, bases = [], np.arange(COHORTS[approved.scope][CAL].n_base)
    for view, (name, arm) in product(l10.VIEWS, l10.ARMS.items()):
        maxima = {stratum: arrays[label(view, arm.rule, l10.NONE, stratum)]
                  for stratum in b01.STRATA}
        groups, row = cal_groups(arm, maxima), {"view": view, "arm": name}
        states = [state for state in map(r0._cal_status, groups) if state != COMPLETE]
        row["status"] = states[0] if states else COMPLETE
        if not states:
            top = approved.frozen.maps[view].levels[0] if arm.rule == l10.TAIL else math.inf
            cuts, row["cuts"], row["ranks"] = l10.rank_arm(arm, maxima, bases), {}, {}
            for index, channel in enumerate(arm.channels):
                cut, group = cuts[channel], groups[index % len(groups)]
                row["cuts"][channel] = asdict(cut)
                row["ranks"][channel] = {stratum: {
                    "n_above": int((values > cut.boundary).sum()),
                    "n_tied": int((values == cut.boundary).sum()),
                    "n_saturated": int((values >= top).sum())}
                    for stratum, values in group.items()}
        rows.append(row)
    return b03._plain(rows)


def direct_unit(approved, rule, view, column, value):
    """Ordered value of one raw score: a tail unit is minus its count of maxima at or above it."""
    if math.isnan(value):
        return None
    if rule == l10.TAIL:
        fitted = approved.frozen.maps[view].sorted_maxima[:, column]
        return bisect_left(fitted, value) - len(fitted)
    return value / float(approved.frozen.scales[view][column]) if rule == l10.SCALED else value


def shown(approved, rule, view, value):
    """The published statistic of one ordered value."""
    return float(approved.frozen.maps[view].levels[-value]) if rule == l10.TAIL else value


def direct_row(approved, arrays, view, name):
    """The record row of seal_cuts from sorted raw maxima, without a rank or tail helper."""
    arm, row, groups = l10.ARMS[name], {"view": view, "arm": name, "status": COMPLETE}, []
    level = l10.LEVELS[arm.rule]
    own = {stratum: [[direct_unit(approved, arm.rule, view, column, base[column])
                      for column in l10.columns(arm)]
                     for base in arrays[label(view, l10.ORACLE, l10.NONE, stratum)].tolist()]
           for stratum in b01.STRATA}
    for index in range(len(arm.channels) if arm.rule == l10.UNION else 1):
        groups.append({stratum: [
            base[index] if arm.rule == l10.UNION else None if None in base else max(base)
            for base in bases] for stratum, bases in own.items()})
    for group in groups:
        lost = any(None in values for values in group.values())
        if lost or any(min(values) == max(values) for values in group.values()):
            return {**row, "status": r0.CAL_INVALID if lost else r0.CAL_DEGENERATE}
    row.update(cuts={}, ranks={})
    for index, channel in enumerate(arm.channels):
        group = {stratum: sorted(values) for stratum, values in groups[index % len(groups)].items()}
        n_base = len(group[b01.STRATA[0]])
        rank = math.floor(Fraction(str(level)) * (n_base + 1))
        tops = {stratum: values[n_base - rank] for stratum, values in group.items()}
        top = max(tops.values())
        row["cuts"][channel] = {
            "boundary": shown(approved, arm.rule, view, top), "alpha": level,
            "rank_level": rank / (n_base + 1),
            "binding": [stratum for stratum in b01.STRATA if tops[stratum] == top],
            "stratum_boundaries": {stratum: shown(approved, arm.rule, view, value)
                                   for stratum, value in tops.items()},
            "n_base": n_base, "ticks": TICKS}
        ranks = row["ranks"][channel] = {stratum: {
            "n_above": sum(value > top for value in values), "n_tied": values.count(top),
            "n_saturated": values.count(0) if arm.rule == l10.TAIL else 0}
            for stratum, values in group.items()}
        for stratum, found in ranks.items():
            reached = found["n_above"] + found["n_tied"] >= rank
            if found["n_above"] >= rank or (tops[stratum] == top and not reached):
                raise ValueError(f"{view} {name} {stratum} cutoff has no strict rank {rank}")
    return row


def read_cuts(approved, rows, arrays):
    """{(view, arm): {channel: Threshold} or None}, if each row follows from the raw maxima."""
    places, cuts = list(product(l10.VIEWS, l10.ARMS)), {}
    l12._match("sealed arms", [(row["view"], row["arm"]) for row in rows], places)
    for place, row in zip(places, rows):
        out._agree(f"sealed {label(*place)}", row, direct_row(approved, arrays, *place))
        cuts[place] = {channel: monitor.Threshold(**{**cut, "binding": tuple(cut["binding"])})
                       for channel, cut in row["cuts"].items()} if "cuts" in row else None
    return cuts


def risk_fields(approved, view, name, stratum):
    """Attained HOLD risk of one arm in one regime, with its counts of bases."""
    hits = bank_hits(approved.values[HOLD][label(view, name, l10.NONE, stratum)])
    found = b03.arm_fields(HOLD, hits)
    return {**{field: found[field] for field in b03.RISK}, "hold_n_base": len(hits),
            "hold_n_alarm_any": found["n_alarm_any"],
            "hold_n_invalid_any": found["n_invalid_any"]}


def side(approved, view, name, stratum):
    """Access, cutoffs and attained HOLD risk of one arm in one regime."""
    arm, cuts = l10.ARMS[name], approved.cuts[view, name]
    return {**l10.arm_fields(name), **l10.cut_fields(arm, approved.frozen, view, cuts),
            **risk_fields(approved, view, name, stratum)}


def make_table(approved, stage, cohorts, commit):
    """Rows of all arms, then of every registered contrast and worst target; none is dropped."""
    key, own, rows = COHORTS[approved.scope][stage], approved.values[stage], []
    shared = {
        "schema": SCHEMA, "design": l10.DESIGN, "scope": SCOPES[approved.scope], "stage": stage,
        **approved.links, "code_commit": commit, "world_id": b01.UNIT.world_id,
        "init_id": b01.UNIT.init_id, "kl_alt_null": b01.KL, **l12.HORIZON,
        "generator_role": key.role, "first_replicate": key.first, "n_base": key.n_base,
        "independent_unit": risk.BASE, "interval_scope": INTERVALS,
        "multiplicity": "NOT_CORRECTED", "selection": "NONE",
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED}
    single, paired = (l10.RISK, RISK_CONTRAST) if stage == HOLD else (l10.TARGET, r0.CONTRAST)

    def where(record, cell, view):
        """Record, view and cohort of one row."""
        return {**shared, "record": record, "target": cell.target, "condition": cell.stratum,
                "view": view, "input_sha256": cohorts[label(*cell[1:])]["input_sha256"]}

    def compare(question, left, right, view, stratum):
        """Question and both sides of one contrast."""
        reference = side(approved, view, right, stratum)
        return {"question": question, "contrast": l10.CONTRASTS[question],
                **side(approved, view, left, stratum),
                **{f"reference_{name}": value for name, value in reference.items()}}

    for cell, view, (name, arm) in product(cells(stage), l10.VIEWS, l10.ARMS.items()):
        if applies(arm.target, cell):
            rows.append({**where(single, cell, view), **side(approved, view, name, cell.stratum),
                         **outcome(arm, stage, own[label(view, name, *cell[1:])])})
    worst = l10.worst_rows(rows)
    for cell, view, one in product(cells(stage), l10.VIEWS, CONTRASTS):
        if applies(one.target, cell):
            row = {**where(paired, cell, view), "oracle_target": one.target,
                   **compare(one.question, one.arm, one.reference, view, cell.stratum)}
            values = [b03.base_values(stage, bank_hits(own[label(view, name, *cell[1:])]))
                      for name in (one.arm, one.reference)]
            rows.extend({**row, "metric": metric, "delta_favoring_left": FAVORING[metric],
                         **b03.contrast(metric, *(part[metric] for part in values))}
                        for metric in METRICS[stage])
    rows.extend({**shared, **row} for row in worst)
    losses = {(row["view"], row["arm"], row["condition"]): row for row in worst}
    for view, stratum, one in product(l10.VIEWS, b01.STRATA, CONTRASTS) if worst else ():
        if one.target == l10.NONE:
            pair = [losses[view, name, stratum] for name in (one.arm, one.reference)]
            usable = all(row["status"] == COMPLETE for row in pair)
            rows.append({
                **shared, "record": WORST_CONTRAST, "condition": stratum, "view": view,
                **compare(one.question, one.arm, one.reference, view, stratum),
                "metric": WORST_LOSS, "delta_favoring_left": "NEGATIVE", "interval": NO_INTERVAL,
                "status": COMPLETE if usable else r0.PAIR_INVALID,
                **({"delta": pair[0]["worst_target_loss"] - pair[1]["worst_target_loss"],
                    "worst_target": pair[0]["worst_target"],
                    "reference_worst_target": pair[1]["worst_target"]} if usable else {})})
    return pd.DataFrame(rows)


def direct_lead(ticks):
    """(first hit, positions of the members at it) of one path, from its member ticks."""
    alarms = [tick for tick in ticks if tick > 0]
    if not alarms:
        return (INVALID if INVALID in ticks else NO_ALARM), []
    first = min(alarms)
    return first, [column for column, tick in enumerate(ticks) if tick == first]


def direct_base(metric, pair):
    """Reading of one base from its two signed first hits, None if a failed path is needed."""
    if metric == b03.ALARM_ANY:
        return 1.0 if max(pair) > 0 else None if INVALID in pair else 0.0
    if INVALID in pair:
        return None
    if metric == r0.LOSS:
        return sum(hit - ONSET if ONSET < hit <= USEFUL_LAST else LOSS_CAP for hit in pair) / 2
    low, high = {r0.ALARM: (1, TICKS), r0.USEFUL: (ONSET + 1, USEFUL_LAST),
                 r0.PREALARM: (1, ONSET)}[metric]
    return sum(low <= hit <= high for hit in pair) / 2


def direct_mean(values):
    """Mean of one value per base, None for no value or a withheld one."""
    return None if None in values or not values else math.fsum(values) / len(values)


def direct_hits(approved, stage, view, name, *where):
    """First hits of a bank as one pair per base, from its stored member ticks."""
    members = approved.values[stage][label(view, name, *where)].tolist()
    return [[direct_lead(ticks)[0] for ticks in base] for base in members]


def direct_arm(stage, arm, members):
    """Every measured field of one arm row, by counting lists of member ticks."""
    leads = [[direct_lead(ticks) for ticks in base] for base in members]
    hits = [[first for first, _ in base] for base in leads]
    spans = {"alarm": (1, TICKS), "no_alarm": (NO_ALARM,) * 2, "invalid": (INVALID,) * 2}
    groups, useful = {"first": (1, TICKS)}, (ONSET + 1, USEFUL_LAST)
    if stage == ALT:
        spans.update(prealarm=(1, ONSET), useful=useful, late=(USEFUL_LAST + 1, TICKS))
        groups["useful_first"] = useful
    found = {f"n_{part}_{name}": sum(low <= pair[column] <= high for pair in hits)
             for part, (low, high) in spans.items() for column, name in enumerate(b03.SIDES)}
    for metric, name in MEANS[stage].items():
        found[name] = direct_mean([direct_base(metric, pair) for pair in hits])
    for group, (low, high) in groups.items():
        chosen = [who for base in leads for first, who in base if low <= first <= high]
        found[f"n_{group}_tie"] = sum(len(who) > 1 for who in chosen)
        for column, channel in enumerate(arm.channels):
            found[f"n_{group}_{l10.KIND[channel]}"] = sum(who == [column] for who in chosen)
    for column, channel in enumerate(arm.channels):
        ticks = [path[column] for base in members for path in base if path[column] > 0]
        found[f"n_cross_{l10.KIND[channel]}"] = len(ticks)
        found[f"mean_cross_tick_{l10.KIND[channel]}"] = direct_mean(ticks)
    lost = any(INVALID in pair for pair in hits)
    found.update(n_signed_paths=2 * len(hits), status=risk.WITHHELD if lost else COMPLETE)
    if stage == HOLD:
        values = [direct_base(b03.ALARM_ANY, pair) for pair in hits]
        return {**found, "n_alarm_any": values.count(1.0), "n_invalid_any": values.count(None)}
    delays = [[hit - ONSET for hit in pair if ONSET < hit <= USEFUL_LAST] for pair in hits]
    means = [sum(part) / len(part) for part in delays if part]
    return {**found, "n_delay_base": len(means),
            "mean_delay": None if lost else direct_mean(means)}


def direct_contrast(metric, sides):
    """Paired fields of two lists of first hits on the same bases."""
    values = [[direct_base(metric, pair) for pair in hits] for hits in sides]
    gaps = [None if None in both else both[0] - both[1] for both in zip(*values)]
    binary = metric == b03.ALARM_ANY and None not in gaps
    return {**dict(zip(("delta", "se", "lo95", "hi95"), out.direct_interval(gaps))),
            "status": r0.PAIR_INVALID if None in gaps else COMPLETE,
            "n_pairs": len(gaps) - gaps.count(None),
            "discordant_up": sum(gap > 0 for gap in gaps) if binary else None,
            "discordant_down": sum(gap < 0 for gap in gaps) if binary else None}


def direct_worst(approved, view, name, stratum):
    """(larger mean loss, its targets, smaller loss) of one bank, None for a withheld loss."""
    losses = {target: direct_mean([direct_base(r0.LOSS, pair) for pair in direct_hits(
        approved, ALT, view, name, target, stratum)]) for target in l10.TARGETS}
    if None in losses.values():
        return None
    top = max(losses.values())
    names = "+".join(target for target, loss in losses.items() if loss == top)
    return top, names, min(losses.values())


def direct_fields(approved, stage, row):
    """Every measured field of one table row, from the stored member ticks alone."""
    record, view, stratum, name = (row[part] for part in ("record", "view", "condition", "arm"))
    if record in (l10.RISK, l10.TARGET):
        members = approved.values[stage][label(view, name, row["target"], stratum)].tolist()
        return direct_arm(stage, l10.ARMS[name], members)
    if record in (RISK_CONTRAST, r0.CONTRAST):
        return direct_contrast(row["metric"], [
            direct_hits(approved, stage, view, one, row["target"], stratum)
            for one in (name, row["reference_arm"])])
    found = direct_worst(approved, view, name, stratum)
    if record == l10.WORST:
        return {"status": risk.WITHHELD} if found is None else {
            "status": COMPLETE, "worst_target_loss": found[0], "worst_target": found[1],
            "other_target_loss": found[2]}
    other = direct_worst(approved, view, row["reference_arm"], stratum)
    if None in (found, other):
        return {"status": r0.PAIR_INVALID, "delta": None}
    return {"status": COMPLETE, "delta": found[0] - other[0], "worst_target": found[1],
            "reference_worst_target": other[1]}


def check_direct(table, approved, stage):
    """Raise unless the grid, risks, cutoffs and every measured field of a read table follow."""
    arms = sum(applies(arm.target, cell) for cell in cells(stage) for arm in l10.ARMS.values())
    pairs = sum(applies(one.target, cell) for cell in cells(stage) for one in CONTRASTS)
    size = arms + pairs * len(METRICS[stage])
    if stage == ALT:
        size += len(b01.STRATA) * sum(
            part.target == l10.NONE for part in (*l10.ARMS.values(), *CONTRASTS))
    l12._match(f"{stage}.csv rows", len(table), size * len(l10.VIEWS))
    risks = {}
    for place in product(l10.VIEWS, l10.ARMS, b01.STRATA):
        hits = direct_hits(approved, HOLD, *place[:2], l10.NONE, place[2])
        values = [direct_base(b03.ALARM_ANY, pair) for pair in hits]
        risks[place] = {
            "hold_n_base": len(hits), "hold_n_alarm_any": values.count(1.0),
            "hold_n_invalid_any": values.count(None), b03.RISK[1]: direct_mean(values),
            b03.RISK[0]: direct_mean([direct_base(r0.ALARM, pair) for pair in hits])}
    for row in table.to_dict("records"):
        found = direct_fields(approved, stage, row)
        sides = [("", row["arm"])]
        if row["record"] in (RISK_CONTRAST, r0.CONTRAST, WORST_CONTRAST):
            sides.append(("reference_", row["reference_arm"]))
        for prefix, name in sides:
            fields = dict(risks[row["view"], name, row["condition"]])
            if row["record"] == l10.WORST:
                fields = {field: fields[field] for field in b03.RISK}
            else:
                for channel, cut in approved.cuts[row["view"], name].items():
                    fields[f"boundary_{l10.KIND[channel]}"] = cut.boundary
            found.update({f"{prefix}{field}": value for field, value in fields.items()})
        wrong = [field for field, value in found.items()
                 if not out.agree(row.get(field, math.nan), value)]
        place = label(row["record"], row["view"], row["arm"], row["condition"])
        l12._match(f"{stage} {place} differences", wrong, [])


def direct_path(approved, rule, view, column, path):
    """Ordered value of one channel at every scored tick, None from a failed score on."""
    top, found = -math.inf, []
    for score in path[START:].tolist():
        if math.isnan(score):
            return found + [None] * (TICKS - START - len(found))
        top = max(top, score) if rule == l10.TAIL else score
        found.append(direct_unit(approved, rule, view, column, top))
    return found


def direct_members(paths, levels):
    """First strict one-based tick of each member; a failed channel ends the whole bank."""
    stop = min(path.index(None) if None in path else len(path) for path in paths)
    quiet = INVALID if stop < TICKS - START else NO_ALARM
    return [next((START + 1 + index for index, value in enumerate(path[:stop]) if value > level),
                 quiet) for path, level in zip(paths, levels)]


def replay(approved, stage):
    """Read the stored scores of the first bases of every cell again, tick by tick."""
    own = approved.values[stage]
    for cell, view in product(cells(stage), l10.VIEWS):
        scores = own[label(SCORES, view, *cell[1:])]
        paths = {(rule, column): [[direct_path(approved, rule, view, column, path[:, column])
                                   for path in base] for base in scores]
                 for rule, column in product(l10.LEVELS, range(len(l10.CHANNELS)))}
        if stage == CAL:
            for rule in l10.LEVELS:
                columns = [paths[rule, column] for column in range(len(l10.CHANNELS))]
                found = [[None if None in (*plus, *minus) else
                          shown(approved, rule, view, max(*plus, *minus)) for plus, minus in base]
                         for base in zip(*columns)]
                stored = [[None if math.isnan(value) else value for value in base]
                          for base in own[label(view, rule, *cell[1:])][:REPLAY].tolist()]
                l12._match(f"CAL replayed {label(view, rule, *cell[1:])}", found, stored)
            continue
        for name, arm in l10.ARMS.items():
            if not applies(arm.target, cell):
                continue
            levels = [cut.boundary for cut in approved.cuts[view, name].values()]
            if arm.rule == l10.TAIL:
                units = approved.frozen.maps[view].levels.tolist()
                levels = [-units.index(level) for level in levels]
            found = [[direct_members([paths[arm.rule, column][base][sign]
                                      for column in l10.columns(arm)], levels)
                      for sign in range(len(b01.SIGNS))] for base in range(len(scores))]
            place = label(view, name, *cell[1:])
            l12._match(f"{stage} replayed {place}", found, own[place][:REPLAY].tolist())


def fixed_fields(approved, stage):
    """Fields of a record that its predecessors and this code decide before the draw."""
    fit = approved.fit
    return {"schema": SCHEMA, "stage": stage, "scope": SCOPES[approved.scope], **approved.links,
            "fit_commit": fit["code_commit"], "plan": plan(approved.scope), "study": fit["study"],
            "versions": fit["versions"], "maps_file_sha256": fit["maps_file_sha256"],
            "map_sha256": fit["map_sha256"],
            "scales": {view: fit["anchor"][view]["scales"] for view in l10.VIEWS}}


def check_arrays(approved, stage, arrays):
    """Raise unless exactly the values of every reading and the replayed scores are stored."""
    n_base, n_signs, expected = COHORTS[approved.scope][stage].n_base, len(b01.SIGNS), {}
    for cell, view in product(cells(stage), l10.VIEWS):
        width, where = len(l10.CHANNELS), cell[1:]
        expected[label(SCORES, view, *where)] = (min(REPLAY, n_base), n_signs, TICKS, width)
        if stage == CAL:
            expected.update({label(view, rule, *where): (n_base, width) for rule in l10.LEVELS})
            continue
        expected.update({label(view, name, *where): (n_base, n_signs, len(arm.channels))
                         for name, arm in l10.ARMS.items() if applies(arm.target, cell)})
    found = {name: values.shape for name, values in arrays.items()}
    out._agree(f"{stage} private arrays", found, expected)


def approve(args, approved, stage):
    """Approved with one more stage, if its files follow from its private arrays."""
    key, digest = open_role(approved, stage), getattr(args, f"{stage.lower()}_sha256", None)
    if digest is None:
        raise ValueError(f"{stage} needs the approved file SHA-256 of its JSON record")
    record = json.loads(out.read_exact(args.published / f"{stage}.json", digest))
    check_record(stage, record, fixed_fields(approved, stage))
    check_cohorts(stage, record["cohorts"], key)
    arrays = l06.load_private(args.private_dir / PRIVATE[stage], record["private_sha256"])
    check_arrays(approved, stage, arrays)
    found = approved._replace(values={**approved.values, stage: arrays})
    if stage == CAL:
        found = found._replace(cuts=read_cuts(approved, record["cuts"], arrays))
    else:
        data = out.read_exact(args.published / f"{stage}.csv", record["csv_sha256"])
        table = make_table(found, stage, record["cohorts"], record["code_commit"])
        rebuilt = e0._sha256(out.fair_bytes(table))
        l12._match(f"{stage}.csv rebuilt from the member ticks", rebuilt, record["csv_sha256"])
        check_direct(out.read_table(data), found, stage)
    replay(found, stage)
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
    open_role(approved, stage)
    toy = approved.scope == l10.TOY
    source, reference = l10.toy_study() if toy else l10.load_study(args)
    fits, projected = requalify(approved, source, reference, stage)
    opened = time.perf_counter()
    arrays, cohorts, parts = scan(source, fits, approved, stage)
    check_arrays(approved, stage, arrays)
    found = approved._replace(values={**approved.values, stage: arrays})
    fields = {"cohorts": b03._plain(cohorts)}
    if stage == CAL:
        fields["cuts"] = seal_cuts(approved, arrays)
        found = found._replace(cuts=read_cuts(approved, fields["cuts"], arrays))
        missing = [label(*place) for place, cut in found.cuts.items() if cut is None]
        fields.update(status="MISSING_CUTOFF" if missing else COMPLETE, missing_cutoffs=missing)
    else:
        table = make_table(found, stage, fields["cohorts"], args.code_commit)
        check_direct(out.read_table(out.fair_bytes(table)), found, stage)
    replay(found, stage)
    fields["private_sha256"] = l06.save_private(args.private_dir / PRIVATE[stage], arrays)
    if stage != CAL:
        digest = e0.publish(table, args.output_dir / f"{stage}.csv")
        fields.update(rows=len(table), csv_sha256=digest)
    ended = time.perf_counter()
    return write_record(args, approved, stage, {
        "seconds": ended - started, "seconds_after_opening": ended - opened,
        "projected_seconds": projected, "part_seconds": dict(parts)}, **fields)


def redraw(approved, source, stage):
    """Raise unless the raw rows of an approved stage, drawn again, have its digest."""
    key, bases = COHORTS[approved.scope][stage], l10.key_bases(COHORTS[approved.scope][stage])
    for cell in cells(stage):
        digest = b01._stream_digest((key.n_base, len(b01.SIGNS), TICKS, OBS_DIM))
        for start in range(0, key.n_base, l10.CHUNK):
            rows = l10.draw_rows(source, key, cell, bases[start:start + l10.CHUNK])
            out._agree(f"{label(*cell)} reflection", np.array_equal(rows[:, 1], -rows[:, 0]), True)
            digest.update(rows.tobytes())
        recorded = approved.records[stage]["cohorts"][label(*cell[1:])]["input_sha256"]
        l12._match(f"{label(*cell)} input_sha256", digest.hexdigest(), recorded)


def run_verify(args):
    """Check every stage whose digest is given, in order, and write nothing."""
    approved = bind(args)
    world = d0.make_world(e0.SEED, b01.UNIT.world_id)
    source = l10.make_source(dict.fromkeys(l10.VIEWS), world, {})
    out._agree("target digests", source.identity["target_sha256"],
               approved.fit["study"]["target_sha256"])
    for stage in STAGES:
        if getattr(args, f"{stage.lower()}_sha256") is not None:
            approved = approve(args, approved, stage)
            redraw(approved, source, stage)
            print(f"{stage} verified arms={len(l10.ARMS)} replay_bases={REPLAY}", flush=True)
    return approved


def run_smoke(args):
    """Every stage on toy codes and toy cohorts, each approved by the digest it returned."""
    fixed = l10.design()
    b03.write_seal({**fixed, "design_sha256": risk._json_sha256(fixed)},
                   args.output_dir / "DESIGN.json")
    l10.main(["smoke", "--output-dir", str(args.output_dir),
              "--private-dir", str(args.private_dir)])
    args.maps = args.private_dir / l10.MAPS_FILE
    args.pins = {stage: e0._sha256((args.output_dir / f"{stage}.json").read_bytes())
                 for stage in (l10.FIT, l10.DEV)}
    for stage in STAGES:
        setattr(args, f"{stage.lower()}_sha256", run_stage(args, stage))
    run_verify(args)


def _parser():
    """Command line of the five stages."""
    parser = argparse.ArgumentParser(description="F28-L10 staged CAL, HOLD and ALT outcomes")
    stages = parser.add_subparsers(dest="stage", required=True)
    digests = {"smoke": (), "cal": (), "hold": (CAL,), "alt": (CAL, HOLD), "verify": STAGES}
    for stage, approved in digests.items():
        options = stages.add_parser(stage)
        options.set_defaults(scope=l10.PRODUCTION, pins=PUBLISHED)
        paths = {"--private-dir": "existing local directory of mode 0700, apart from the others"}
        if stage != "verify":
            paths["--output-dir"] = "existing directory of the new published files"
        if stage == "smoke":
            options.set_defaults(scope=l10.TOY, device="cpu", code_commit=None)
        else:
            paths["--published"] = "directory of the accepted files and of every approved stage"
            paths["--maps"] = "private MAPS.npz of the accepted FIT"
        if stage in ("cal", "hold", "alt"):
            paths.update({
                "--source-csv": "original L05 table", "--checkpoint-dir": "private L13 directory",
                "--cache-root": "B03 cache root, read for norm and dev-null alone",
                "--scales": "published B11 SCALES.json"})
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
