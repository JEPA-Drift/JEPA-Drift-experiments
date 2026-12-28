"""F28-L07-R: staged CAL, HOLD and ALT outcomes of the unknown conditional direction, world 101.

CLI: python -m experiments.dec28_l4_f28_l07_outcomes STAGE --private-dir DIR [...]
    smoke   --output-dir DIR: design, FIT, DEV, all stages and verify on toy codes, on the CPU
    cal     RUN: CAL.json, one strict joint cutoff per cell
    hold    RUN --cal-sha256 HEX: HOLD.csv and HOLD.json
    alt     RUN --cal-sha256 HEX --hold-sha256 HEX: ALT.csv and ALT.json
    verify  --published DIR --cal-sha256 HEX [--hold-sha256 HEX [--alt-sha256 HEX]]: checks
            every named stage on the CPU and writes nothing
RUN is --published DIR --output-dir DIR --source-csv CSV --checkpoint-dir DIR --device cuda:0
--code-commit SHA. A digest is the approved file SHA-256 of a JSON record. Exit status is 0 for
a complete stage. Any mismatch raises. Nothing is trained, selected or overwritten. The JSON file
of a stage is written last, so a stage without it is incomplete and must be cleared by hand.

Gates: every stage checks DESIGN.json, FIT.json, DEV.json and DEV.csv at their fixed digests, and
the private SEAL.npz with its head and bases. A drawing stage then repeats the whole DEV pass with
that seal, which must reproduce the published content. hold also needs the approved CAL.json, and
alt CAL.json and HOLD.json, with their private arrays. Only then is a row of the new role drawn.
A stage is refused once a file of it or of a later one exists.

Draws: the closed keys of dec28_l4_f28_l07 alone. The X-only control refits its scaling on the
NORM rows of DEV, which must have their DEV digest. The smoke scores the toy DEV cohorts again
under the stage names. It has no key of its own, and its rows are no evidence.

Scores: codes, directions, probabilities, the C03 kernel and the twin checks are those of
dec28_l4_f28_l07. A failed twin check raises, and then no ALT file is written.

Tables: ARM rows hold all 37 cells. CONTRAST rows are left minus reference, one difference per
shared base, for every registered contrast. LOSS charges 125 to a path without a hit in ticks 126
to 250, and mean_delay is conditional on such a hit. The hold_ columns are the attained risks of
both sides, and risk_gap_ is their paired difference on the HOLD bases. A path that fails before
an alarm is counted, and every reading that needs it is empty.

Access: reads_true_p0 and reads_true_h mark what a cell takes from the generator. Such a cell is
an oracle control. The X-only cell reads no label, so it is a negative control of the label law.

Private: CAL path maxima, first hits and the codes of the first REPLAY bases stay in
--private-dir. A record has the digest of their file.

Verify: raw rows are drawn again, cutoffs are order statistics of sorted maxima, tables are rebuilt
byte for byte and checked by plain arithmetic, and the first REPLAY bases are scored again without
the C03 kernel. Their neural codes are the stored ones, as verify loads no encoder.

Reading: one world, conditional on the fits and CAL. Rows share bases and are dependent, intervals
are pointwise, equal nominal levels do not make risks equal, and no cutoff is anytime valid.
"""
import argparse
import json
import math
import resource
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_access as access
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l15 as l15
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b04 as b04
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l06 as l06
from experiments import dec28_l4_f28_l07 as l07
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_data as d0
from experiments import masked_night_information as i0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as reconstruction
from experiments import masked_night_run as e0
from experiments.masked_night_conditional_run import (
    X_ONLY, bounded_features, conditional_scores, fit_kernel, hold_risk)
from experiments.masked_night_data import ALT, CAL, CLEAN, DIAG, HOLD, NORM, TICKS
from experiments.masked_night_monitor import (
    FIRST_TICK, INVALID, LOSS_CAP, NO_ALARM, WIDTHS, Threshold, first_alarms)
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE
from jepadrift import pipelines

SCHEMA, STAGES = "F28_L07_OUTCOMES_V1", (CAL, HOLD, ALT)
DESIGN_SHA256 = "a44998ec4d45521652eaab85a89012b07483c687b907379a0873e3bdb4687e28"
# File digests of the accepted FIT.json and DEV.json.
PUBLISHED = {
    l07.FIT: "38cbccf2b017c489e6ccd771f6abff764b99dd0d13c0294d9eb472e5f0c4a6cb",
    l07.DEV: "746e99f46102d07fc681c84c240829e7f846cb318113a48b227ff31a0aeb76e8"}
SCOPES = {l07.PRODUCTION: "W101_STAGED_OUTCOME", l07.TOY: l07.TOY}
# The approved records that must be open before a role is.
NEEDS = {CAL: (), HOLD: (CAL,), ALT: (CAL, HOLD)}
PRIVATE = {CAL: "CAL_MAXIMA.npz", HOLD: "HOLD_HITS.npz", ALT: "ALT_HITS.npz"}
TOY_ROLES = {CAL: l07.DEV_RANK, HOLD: l07.DEV_RISK, ALT: l07.DEV_EPISODE}
COHORTS = {l07.PRODUCTION: l07.CLOSED,
           l07.TOY: {stage: l07.PLANS[l07.TOY][role] for stage, role in TOY_ROLES.items()}}
CELLS = (*l07.CELLS, l07.X_CELL)
NAMES = {cell: " ".join((*cell[0], cell[1])) for cell in CELLS}
PRIMARY, SECONDARY, DISPARITY = "PRIMARY", "SECONDARY", "HOLD_RISK_DISPARITY"
JEPA_MINUS_CONTROL = "JEPA8_MINUS_CONTROL"
SQUARED, LINEAR = "SQUARED17", "LINEAR9"
FAVORING = {r0.LOSS: "NEGATIVE", r0.USEFUL: "POSITIVE", r0.PREALARM: "NEGATIVE",
            r0.ALARM: "NEGATIVE"}
GAP = ("status", "n_pairs", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down")
INTERVALS = "POINTWISE_PAIRED_95_CONDITIONAL_ON_ONE_WORLD_FIT_NORM_AND_CAL"
FIRST, LAST = l12.HORIZON["onset_tick"], l12.HORIZON["useful_last_tick"]
REPLAY, ATOL = 4, 1e-8


class Approved(NamedTuple):
    """Checked predecessors of a stage: file digests, records, seal, cutoffs, values and codes."""
    scope: str
    links: dict
    fit: dict
    dev: dict
    seal: l07.Seal
    records: dict
    cuts: dict
    values: dict
    codes: dict


def _contrasts():
    """(question, left cell, reference cell) of every contrast that the design registers."""
    def primary(name):
        """The primary operational cell of one input."""
        return l07.Arm(l07.FITTED, name, SQUARED), l07.PAGE

    found = [(JEPA_MINUS_CONTROL, primary(l07.JEPA8), primary(name)) for name in l07.INPUTS[1:]]
    found += [("SQUARED17_MINUS_LINEAR9", (arm, kind), (arm._replace(rung=LINEAR), kind))
              for arm, kind in l07.CELLS if arm.rung == SQUARED]
    found += [("START_MIXTURE_MINUS_PAGE", (arm, kind), (arm, l07.PAGE))
              for arm, kind in l07.CELLS if kind == l07.MIXTURE]
    found += [("TRUE_P0_MINUS_FITTED_P0", (arm, kind), (arm._replace(p0=l07.FITTED), kind))
              for arm, kind in l07.CELLS if arm.p0 == l07.TRUE]
    found += [("TRUE_H_MINUS_EACH_INPUT", (l07.Arm(arm.p0, l07.TRUE_H, l07.TRUE_H1), kind),
               (arm, kind)) for arm, kind in l07.CELLS if arm.direction != l07.TRUE_H]
    return tuple(found)


CONTRASTS = _contrasts()


def plan(scope):
    """What every record of one scope fixes beyond the design, with the sources it omits."""
    modules = out, pipelines, e0, reconstruction, i0, pc
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    return b03._plain({
        "cohorts": {stage: key._asdict() for stage, key in COHORTS[scope].items()},
        "needs": NEEDS, "cells": list(NAMES.values()),
        "contrasts": [(name, NAMES[left], NAMES[right]) for name, left, right in CONTRASTS],
        "metrics": {stage: r0.METRICS[stage] for stage in (HOLD, ALT)},
        "invalid_paths": "COUNTED_AND_WITHHELD_NEVER_CAPPED", "replay_bases": REPLAY,
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def open_role(approved, role):
    """The Cohort of one role, if its predecessors and nothing else are approved."""
    l12._match(f"approved records before {role}", tuple(approved.records), NEEDS[role])
    return COHORTS[approved.scope][role]


def check_record(name, record, expected):
    """Raise unless a record has its own content digest and every expected field."""
    body = {field: value for field, value in record.items() if field not in out.UNSEALED}
    l12._match(f"{name} content_sha256", record.get("content_sha256"), risk._json_sha256(body))
    for field, value in expected.items():
        out._agree(f"{name} {field}", record.get(field), value)


def _joined_sha256(arrays):
    """Digest of the array digests, as FIT.json records a head and a basis."""
    return e0._sha256("".join(map(array_sha256, arrays)).encode())


def check_seal(seal, fit):
    """Raise unless the private head, bases and direction scale are those of FIT.json."""
    weights, bias = seal.head.parameters
    head = seal.head.center, seal.head.gain, weights, bias.reshape(())
    l12._match("sealed head sha256", _joined_sha256(head), fit["head"]["head_sha256"])
    for name, basis in seal.bases.items():
        expected = fit["bases"][name]["basis_sha256"]
        l12._match(f"sealed {name} basis", _joined_sha256(basis), expected)
    l12._match("sealed direction scale", seal.h_scale, fit["privileged_h_scale"])


def bind(args):
    """Approved of the published design, FIT and DEV with their private seal; draws nothing."""
    fixed, pins = json.loads((args.published / "DESIGN.json").read_bytes()), args.pins
    l12._match("design_sha256", fixed.pop("design_sha256", None), DESIGN_SHA256)
    l12._match("design content sha256", risk._json_sha256(fixed), DESIGN_SHA256)
    here = l07.design()
    for name in dict.fromkeys((*here, *fixed)):
        out._agree(f"design {name}", here.get(name), fixed.get(name))
    questions = list(dict.fromkeys(name for name, _, _ in CONTRASTS))
    out._agree("registered contrasts", questions, [JEPA_MINUS_CONTROL, *fixed["secondary"]])
    fit, dev = (json.loads(out.read_exact(args.published / f"{stage}.json", pins[stage]))
                for stage in (l07.FIT, l07.DEV))
    shared = {"schema": l07.SCHEMA, "scope": args.scope, "design_sha256": DESIGN_SHA256,
              "closed_roles": list(l07.CLOSED)}
    check_record(l07.FIT, fit, {**shared, "stage": l07.FIT})
    check_record(l07.DEV, dev, {
        **shared, "stage": l07.DEV, "fit_sha256": pins[l07.FIT], "dev_cutoffs": "DISCARDED",
        **{name: fit[name] for name in ("study", "versions", "code_commit")}})
    out.read_exact(args.published / f"{l07.DEV}.csv", dev["csv_sha256"])
    arrays = l06.load_private(args.private_dir / l07.SEAL_FILE, fit["seal_sha256"])
    seal = l07.read_seal(arrays)
    check_seal(seal, fit)
    links = {"design_sha256": DESIGN_SHA256, "fit_sha256": pins[l07.FIT],
             "dev_sha256": pins[l07.DEV]}
    return Approved(args.scope, links, fit, dev, seal, {}, {}, {}, {})


def requalify(args, approved, study):
    """Raise unless these views and the private seal repeat the whole accepted DEV pass."""
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder)
        data = out.read_exact(args.published / f"{l07.FIT}.json", args.pins[l07.FIT])
        (output / f"{l07.FIT}.json").write_bytes(data)
        l07.run_dev(SimpleNamespace(
            output_dir=output, private_dir=args.private_dir, fit_sha256=args.pins[l07.FIT],
            code_commit=approved.fit["code_commit"], device=args.device),
            study, approved.scope, time.perf_counter())
        again = json.loads((output / f"{l07.DEV}.json").read_text())
    l12._match("requalified DEV content_sha256", again["content_sha256"],
               approved.dev["content_sha256"])


def make_concept(approved):
    """Generator only: the label law, if it is the one behind FIT.json."""
    concept = y0.make_concept(d0.make_world(e0.SEED, l07.WORLD_ID), l07.KL_TARGET)
    law = [y0.COLUMNS, concept.center, concept.scale, concept.lam]
    expected = approved.fit["study"]["direction_sha256"]
    l12._match("direction_sha256", risk._json_sha256(law), expected)
    return concept


def fit_x_only(approved, concept):
    """(X-only Kernel, its digests) from the NORM rows that DEV recorded."""
    key = l07.PLANS[approved.scope][NORM]
    rows = d0.sample_rows(concept.world, NORM, key.n_rows, replicate=key.first)
    expected = approved.dev["cohorts"][NORM]["x_sha256"]
    l12._match("NORM x_sha256", array_sha256(rows), expected)
    kernel = fit_kernel(X_ONLY, NORM, representation=rows)
    digests = {part: risk._reference_sha256(getattr(kernel, part))
               for part in ("feature", "score")}
    if CAL in approved.records:
        out._agree("sealed X-only kernel", digests, approved.records[CAL]["x_only_kernel"])
    return kernel, digests


def draw(concept, key):
    """Yield ((x, y), null twin or None) per batch of one opened Cohort."""
    stop = key.first + key.n_base
    for start in range(key.first, stop, r0.PATH_BATCH):
        bases = range(start, min(start + r0.PATH_BATCH, stop))
        if key.role == ALT:
            twin, rows = map(y2._stack, zip(*(
                y0.sample_pair(concept, replicate=base) for base in bases)))
            yield rows, twin
        elif key.role == DIAG:
            splits = [l15.draw_split(concept, base, key.n_rows) for base in bases]
            yield y2._stack((split.x, split.y) for split in splits), None
        else:
            yield y2._stack(y0.sample_labeled(concept, key.role, key.n_rows, replicate=base)
                            for base in bases), None


def stream(concept, key, cohort):
    """The batches of draw; once they end, cohort holds the key and every raw digest."""
    digests, names = {}, ("x_sha256", "y_sha256", "null_x_sha256", "null_y_sha256")
    for rows, twin in draw(concept, key):
        for name, array in zip(names, (*rows, *(twin or ()))):
            digests.setdefault(name, access._digest(array, key.n_base)).update(array.tobytes())
        yield rows, twin
    cohort.update({**key._asdict(), **{name: part.hexdigest() for name, part in digests.items()}})


def scan(study, approved, kernel, role, read):
    """({cell: (n,) read(cell, scores)}, cohort, codes of the first bases) of one opened role."""
    key, concept, seal = open_role(approved, role), study.concept, approved.seal
    kept, cohort, first = {cell: [] for cell in CELLS}, {}, None
    for (x, y), twin in stream(concept, key, cohort):
        codes = l07.encode(study.views, x)
        operational = l07.operational_inputs(seal, codes, x)
        privileged = l07.privileged_inputs(seal, concept, x)
        scores = l07.arm_scores(operational, privileged, y)
        scores[l07.X_CELL], _ = conditional_scores(kernel, representation=x)
        if twin is not None:
            l07.check_twins(kernel, operational, privileged, (x, y), twin, scores)
        for cell, parts in kept.items():
            parts.append(read(cell, scores[cell]))
        first = first or {name: part[:REPLAY].copy() for name, part in codes.items()}
    return {cell: np.concatenate(parts) for cell, parts in kept.items()}, cohort, first


def seal_cuts(maxima):
    """Record row of every cell: its access and the strict rank cutoff of its CAL maxima."""
    rows = []
    for cell, values in maxima.items():
        monitor, fields = b04.cut(values, l07.ALPHA)
        l12._match(f"{NAMES[cell]} cutoff", monitor.status, COMPLETE)
        rows.append({"cell": NAMES[cell], **l07.budget(cell), "n_base": len(values), **fields})
    return b03._plain(rows)


def read_cuts(rows, maxima):
    """{cell: Threshold}, if every sealed row follows from the sorted private maxima."""
    out._agree("sealed cells", [row["cell"] for row in rows], list(NAMES.values()))
    cuts = {}
    for (cell, values), row in zip(maxima.items(), rows):
        ordered, n_base = sorted(values.tolist()), len(values)
        rank = (n_base + 1) // round(1.0 / l07.ALPHA)
        boundary, level = ordered[n_base - rank], rank / (n_base + 1)
        out._agree(f"{NAMES[cell]} cutoff", row, {
            "cell": NAMES[cell], **b03._plain(l07.budget(cell)), "n_base": n_base,
            "rank_level": level, "boundary": boundary,
            "cutoff_rank": sum(value <= boundary for value in ordered)})
        cuts[cell] = Threshold(
            boundary, l07.ALPHA, level, (CLEAN,), {CLEAN: boundary}, n_base, TICKS)
    return cuts


def side(cell, cut, hits):
    """Access, sealed cutoff and attained HOLD risk of one cell."""
    (arm, _), report = cell, hold_risk({CLEAN: hits}, np.arange(len(hits)), role=HOLD)[CLEAN]
    truth = arm.p0 == l07.TRUE, arm.direction == l07.TRUE_H
    return {**l07.budget(cell), "reads_true_p0": truth[0], "reads_true_h": truth[1],
            "oracle_access": any(truth), "label_law_negative_control": cell == l07.X_CELL,
            "boundary": cut.boundary, **{f"hold_{name}": value for name, value in report.items()}}


def make_table(approved, stage, cohort, commit, values):
    """ARM rows of all cells, then every registered contrast; no row is filtered."""
    own, held = values[stage], values[HOLD]
    sides = {cell: side(cell, approved.cuts[cell], held[cell]) for cell in CELLS}
    cut, rows = approved.cuts[CELLS[0]], []
    shared = {
        "schema": SCHEMA, "design": l07.DESIGN, "scope": SCOPES[approved.scope], "stage": stage,
        **approved.links, "code_commit": commit, "world_id": l07.WORLD_ID,
        "kl_target": l07.KL_TARGET, "label_delay_ticks": y2.LABEL_DELAY, **l12.HORIZON,
        "alpha": cut.alpha, "rank_level": cut.rank_level, "n_cal": cut.n_base,
        "generator_role": cohort["role"], "first_replicate": cohort["first"],
        "n_base": cohort["n_base"],
        **{name: value for name, value in cohort.items() if name.endswith("_sha256")},
        "independent_unit": risk.BASE, "interval_scope": INTERVALS, "selection": "NONE",
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": "NOT_CLAIMED"}
    for cell in CELLS:
        counts = r0._outcome_fields(stage, own[cell])
        status = risk.WITHHELD if counts["n_invalid"] else COMPLETE
        rows.append({"record": r0.ARM, "status": status, **sides[cell], **counts})
    for question, left, right in CONTRASTS:
        row = {"record": r0.CONTRAST, "question": question, **sides[left],
               **{f"reference_{name}": value for name, value in sides[right].items()},
               "equal_feature_budget": l07.SIZES[left[0].rung] == l07.SIZES[right[0].rung]}
        if stage == ALT:
            gap = pair(HOLD, r0.ALARM, held[left], held[right])
            row.update({f"risk_gap_{name}": gap.get(name) for name in GAP})
        for metric in r0.METRICS[stage]:
            main_row = question == JEPA_MINUS_CONTROL and metric == r0.LOSS
            family = DISPARITY if stage == HOLD else PRIMARY if main_row else SECONDARY
            rows.append({**row, "family": family, "metric": metric,
                         "delta_favoring_left": FAVORING[metric],
                         **pair(stage, metric, own[left], own[right])})
    return pd.DataFrame([{**shared, **row} for row in rows])


def pair(role, metric, left, right):
    """Accepted paired contrast of two cells, one difference per independent base."""
    return r0._contrast(metric, [r0._base_values(role, hits) for hits in (left, right)])


def direct_value(metric, hit):
    """Reading of one path from its first hit, None for a path that failed before an alarm."""
    if hit == INVALID:
        return None
    useful = FIRST <= hit <= LAST
    return {r0.ALARM: float(hit > 0), r0.USEFUL: float(useful),
            r0.PREALARM: float(0 < hit < FIRST),
            r0.LOSS: float(hit - FIRST + 1 if useful else LOSS_CAP)}[metric]


def direct_mean(metric, hits):
    """Mean reading over bases, None if any base is lost."""
    return out.direct_interval([direct_value(metric, hit) for hit in hits])[0]


def direct_arm(stage, hits):
    """Status, counts, means and conditional delay of one cell."""
    useful, lost = [hit - FIRST + 1 for hit in hits if FIRST <= hit <= LAST], hits.count(INVALID)
    found = {"n_invalid": lost, "n_alarm": sum(hit > 0 for hit in hits),
             "n_no_alarm": hits.count(NO_ALARM), "status": risk.WITHHELD if lost else COMPLETE}
    if stage == ALT:
        found.update(
            n_prealarm=sum(0 < hit < FIRST for hit in hits), n_useful=len(useful),
            n_late=sum(hit > LAST for hit in hits), useful_recall=direct_mean(r0.USEFUL, hits),
            prealarm_rate=direct_mean(r0.PREALARM, hits), mean_loss=direct_mean(r0.LOSS, hits),
            mean_delay=None if lost or not useful else sum(useful) / len(useful))
    return found


def direct_risk(prefix, hits):
    """Attained HOLD risk of one side with its base denominator."""
    counts = len(hits), sum(hit > 0 for hit in hits), hits.count(INVALID)
    return dict(zip((f"{prefix}{name}" for name in y2.HOLD_FIELDS),
                    (*counts, direct_mean(r0.ALARM, hits))))


def direct_pair(metric, left, right):
    """GAP fields of two cells on the same bases."""
    sides = [[direct_value(metric, hit) for hit in hits] for hits in (left, right)]
    gaps = [None if None in both else both[0] - both[1] for both in zip(*sides)]
    lost, up, down = gaps.count(None), None, None
    if not lost and metric != r0.LOSS:
        up, down = sum(gap > 0 for gap in gaps), sum(gap < 0 for gap in gaps)
    return dict(zip(GAP, (r0.PAIR_INVALID if lost else COMPLETE, len(gaps) - lost,
                          *out.direct_interval(gaps), up, down)))


def _cell(row, prefix=""):
    """The cell that one table row names."""
    arm = l07.Arm(*(row[f"{prefix}{name}"] for name in l07.Arm._fields))
    return arm, row[f"{prefix}statistic"]


def check_direct(table, stage, values):
    """Raise unless every measured field of a read table follows from the first hits."""
    own, held = ({cell: hits.tolist() for cell, hits in values[role].items()}
                 for role in (stage, HOLD))
    expected = len(CELLS) + len(CONTRASTS) * len(r0.METRICS[stage])
    l12._match(f"{stage}.csv rows", len(table), expected)
    for row in table.to_dict("records"):
        left = _cell(row)
        found = direct_risk("", held[left])
        if row["record"] == r0.ARM:
            found.update(direct_arm(stage, own[left]))
        else:
            right = _cell(row, "reference_")
            found.update(direct_pair(row["metric"], own[left], own[right]))
            found.update(direct_risk("reference_", held[right]))
            if stage == ALT:
                gap = direct_pair(r0.ALARM, held[left], held[right])
                found.update({f"risk_gap_{name}": value for name, value in gap.items()})
        wrong = [name for name, value in found.items()
                 if not out.agree(row.get(name, math.nan), value)]
        l12._match(f"{stage} {row['record']} {NAMES[left]} differences", wrong, [])


def fixed_fields(approved, stage):
    """Fields of a record that its predecessors and this code decide before the draw."""
    return {"schema": SCHEMA, "stage": stage, "scope": SCOPES[approved.scope], **approved.links,
            "seal_sha256": approved.fit["seal_sha256"], "plan": plan(approved.scope),
            "study": approved.fit["study"], "versions": approved.fit["versions"]}


def approve(args, approved, stage):
    """Approved with one more stage, if its files follow from its private arrays."""
    key, digest = open_role(approved, stage), getattr(args, f"{stage.lower()}_sha256", None)
    if digest is None:
        raise ValueError(f"{stage} needs the approved file SHA-256 of its JSON record")
    record = json.loads(out.read_exact(args.published / f"{stage}.json", digest))
    expected = fixed_fields(approved, stage)
    if stage != CAL:
        expected["x_only_kernel"] = approved.records[CAL]["x_only_kernel"]
    check_record(stage, record, expected)
    cohort = record["cohort"]
    out._agree(f"{stage} key", {name: cohort.get(name) for name in key._fields}, key._asdict())
    arrays = l06.load_private(args.private_dir / PRIVATE[stage], record["private_sha256"])
    own = {cell: arrays[name] for cell, name in NAMES.items()}
    for cell, part in own.items():
        l12._match(f"{stage} {NAMES[cell]} shape", part.shape, (key.n_base,))
    values = {**approved.values, stage: own}
    found = approved._replace(
        links={**approved.links, f"{stage.lower()}_sha256": digest},
        records={**approved.records, stage: record}, values=values,
        codes={**approved.codes, stage: {name: arrays[f"CODES {name}"] for name in l07.INPUTS}})
    if stage == CAL:
        return found._replace(cuts=read_cuts(record["cuts"], own))
    data = out.read_exact(args.published / f"{stage}.csv", record["csv_sha256"])
    table = make_table(approved, stage, cohort, record["code_commit"], values)
    rebuilt = e0._sha256(out.fair_bytes(table))
    l12._match(f"{stage}.csv rebuilt from the first hits", rebuilt, record["csv_sha256"])
    check_direct(out.read_table(data), stage, values)
    return found


def direct_bank(labels, p0, bank, sizes):
    """{(rung, statistic): (m, 375)} joint scores by plain sums, without the C03 kernel."""
    n_direction, n_eta = bank.shape[2], len(l07.ETAS)
    shifts = np.stack([eta * bank[..., k] for k in range(n_direction) for eta in l07.ETAS])
    steps = b04.tilt_increments(
        np.broadcast_to(labels, shifts.shape), np.broadcast_to(p0, shifts.shape), shifts)
    steps[..., :FIRST_TICK - 1] = 0.0
    grid = (n_direction, n_eta, *labels.shape)
    page = b04.page_scores(steps.reshape(-1, TICKS)).reshape(grid).max(axis=1)
    total, capital, found = steps.cumsum(axis=-1), np.zeros(steps.shape), {}
    for start in l07.STARTS:
        gain = total - total[..., start - 2:start - 1]
        gain[..., :start - 1] = 0.0
        capital += np.exp(gain)
    capital = capital.reshape(grid).mean(axis=1) / len(l07.STARTS)
    for rung, size in sizes.items():
        found[rung, l07.PAGE] = page[:size].max(axis=0)
        mixture = found[rung, l07.MIXTURE] = np.log(capital[:size].mean(axis=0))
        mixture[:, :FIRST_TICK - 1] = -np.inf
    return found


def direct_x_only(kernel, x):
    """(m, 375) two-window mean scores of the bounded raw columns, one window at a time."""
    rows = bounded_features(kernel.feature, x)[..., kernel.score.active]
    z = (rows - kernel.score.center) / kernel.score.scale
    scores = np.full(z.shape[:2], -np.inf)
    for width in WIDTHS:
        for tick in range(max(FIRST_TICK, 2 * width), TICKS + 1):
            late, early = z[:, tick - width:tick], z[:, tick - 2 * width:tick - width]
            gap = late.mean(axis=1) - early.mean(axis=1)
            value = width * (gap ** 2).sum(axis=1) / (2 * z.shape[2])
            scores[:, tick - 1] = np.maximum(scores[:, tick - 1], value)
    return scores


def direct_scores(approved, concept, kernel, codes, x, y):
    """{cell: (m, 375)} scores of m paths with plain sums in place of both score kernels."""
    banks, fitted = l07.operational_inputs(approved.seal, codes, x)
    true_h, true_p0 = l07.privileged_inputs(approved.seal, concept, x)
    groups = [(name, bank, l07.RUNGS) for name, bank in banks.items()]
    groups.append((l07.TRUE_H, true_h, {l07.TRUE_H1: 1}))
    found = {l07.X_CELL: direct_x_only(kernel, x)}
    for p0, values in ((l07.FITTED, fitted), (l07.TRUE, true_p0)):
        for name, bank, sizes in groups:
            for (rung, kind), part in direct_bank(y, values, bank, sizes).items():
                found[l07.Arm(p0, name, rung), kind] = part
    return found


def follows(stage, value, path, boundary):
    """Whether one stored maximum or first hit agrees with a replayed score path."""
    if stage == CAL:
        return bool(abs(path.max() - value) <= ATOL)
    if value == INVALID:
        return False
    quiet = path if value == NO_ALARM else path[:value - 1]
    crossed = value == NO_ALARM or path[value - 1] > boundary - ATOL
    return bool(crossed and (quiet <= boundary + ATOL).all())


def replay(approved, concept, kernel, stage):
    """Draw the raw rows of an approved stage again and score its first bases independently."""
    key, cohort, first = COHORTS[approved.scope][stage], {}, None
    for rows, twin in stream(concept, key, cohort):
        first = first or rows
        if twin is not None:
            moved = [int(part.sum()) for part in access._twin_moved(twin, rows)]
            l12._match("twin bases with a moved X or early label", moved, [0, 0])
    out._agree(f"{stage} raw rows", b03._plain(cohort), approved.records[stage]["cohort"])
    codes, n_base = approved.codes[stage], min(REPLAY, key.n_base)
    for name, part in codes.items():
        l12._match(f"{stage} {name} codes", part.shape, (n_base, TICKS, l07.WIDTH))
    x, y = (part[:n_base] for part in first)
    for cell, paths in direct_scores(approved, concept, kernel, codes, x, y).items():
        stored, boundary = approved.values[stage][cell].tolist(), approved.cuts[cell].boundary
        agreed = [follows(stage, *one, boundary) for one in zip(stored, paths)]
        l12._match(f"{stage} replayed {NAMES[cell]}", agreed, [True] * n_base)


def write_record(args, approved, stage, times, **fields):
    """Write the JSON record of one stage once and return the digest that approval must quote."""
    body = b03._plain({**fixed_fields(approved, stage), "code_commit": args.code_commit, **fields})
    started, opened = times
    profile = {"seconds": time.perf_counter() - started,
               "seconds_after_opening": time.perf_counter() - opened,
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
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
    if approved.scope == l07.TOY:
        study = l07.toy_study()
    else:
        study = l07.load_study(args.source_csv, args.checkpoint_dir, device=args.device)
    requalify(args, approved, study)
    kernel, digests = fit_x_only(approved, study.concept)
    opened = time.perf_counter()

    def read(cell, scores):
        """What stays of a batch: path maxima in CAL, first strict crossings afterwards."""
        return scores.max(axis=1) if stage == CAL else first_alarms(scores, approved.cuts[cell])

    own, cohort, codes = scan(study, approved, kernel, stage, read)
    fields, table = {"cohort": cohort, "x_only_kernel": digests}, None
    if stage == CAL:
        fields["cuts"] = seal_cuts(own)
        read_cuts(fields["cuts"], own)
    else:
        values = {**approved.values, stage: own}
        table = make_table(approved, stage, cohort, args.code_commit, values)
        check_direct(out.read_table(out.fair_bytes(table)), stage, values)
    if stage == ALT:
        fields["twins"] = {"status": y2.GATE_VALID, "n_pairs": cohort["n_base"],
                           "checked": ["X_ONLY", "X_BITS", "LABELS", "SCORES"]}
    fields["private_sha256"] = l06.save_private(args.private_dir / PRIVATE[stage], {
        **{NAMES[cell]: part for cell, part in own.items()},
        **{f"CODES {name}": part for name, part in codes.items()}})
    if table is not None:
        digest = e0.publish(table, args.output_dir / f"{stage}.csv")
        fields.update(rows=len(table), csv_sha256=digest)
    return write_record(args, approved, stage, (started, opened), **fields)


def run_verify(args):
    """Check every stage whose digest is given, in order, and write nothing."""
    approved = bind(args)
    concept = make_concept(approved)
    for stage in STAGES:
        if getattr(args, f"{stage.lower()}_sha256") is not None:
            approved = approve(args, approved, stage)
            kernel, _ = fit_x_only(approved, concept)
            replay(approved, concept, kernel, stage)
            print(f"{stage} verified cells={len(CELLS)} max_replay_bases={REPLAY}", flush=True)


def run_smoke(args):
    """Every stage on toy codes and toy DEV cohorts, each approved by the digest it returned."""
    l07.main(["design", "--output", str(args.output_dir / "DESIGN.json")])
    l07.main(["smoke", "--output-dir", str(args.output_dir),
              "--private-dir", str(args.private_dir)])
    args.pins = {stage: e0._sha256((args.output_dir / f"{stage}.json").read_bytes())
                 for stage in (l07.FIT, l07.DEV)}
    for stage in STAGES:
        setattr(args, f"{stage.lower()}_sha256", run_stage(args, stage))
    run_verify(args)


def _parser():
    """Command line of the five stages."""
    parser = argparse.ArgumentParser(description="F28-L07 staged CAL, HOLD and ALT outcomes")
    stages = parser.add_subparsers(dest="stage", required=True)
    digests = {"smoke": (), "cal": (), "hold": (CAL,), "alt": (CAL, HOLD), "verify": STAGES}
    for stage, approved in digests.items():
        options = stages.add_parser(stage)
        options.set_defaults(scope=l07.PRODUCTION, pins=PUBLISHED)
        paths = {"--private-dir": "existing directory of SEAL.npz, of mode 0700"}
        if stage != "verify":
            paths["--output-dir"] = "existing directory of the new published files"
        if stage == "smoke":
            options.set_defaults(scope=l07.TOY, device="cpu", code_commit=None)
        else:
            paths["--published"] = "directory of the accepted files and of every approved stage"
        if stage in ("cal", "hold", "alt"):
            paths.update({"--source-csv": "original L05 table",
                          "--checkpoint-dir": "private L13 directory"})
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
