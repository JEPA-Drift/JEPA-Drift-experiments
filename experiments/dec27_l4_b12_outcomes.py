"""B12 R matched-regime outcomes: nine temporal-bridge arms on one AR(1) null.

CLI: python -m experiments.dec27_l4_b12_outcomes STAGE --source-csv CSV --checkpoint-dir DIR
     --device cuda:0 --output PATH [...]
    cal   --dev-table CSV --dev-sha256 HEX: the seal, a JSON file with nine cutoffs
    hold  --seal JSON --seal-sha256 HEX --base-output CSV: the HOLD table and its first hits
    alt   the options of hold with --hold-table CSV --hold-sha256 HEX: the ALT table
Every HEX is a published digest that the operator supplies: the SHA-256 of a CSV file, or the
seal_sha256 that stage cal prints. Exit status is 0 for a complete stage, even if an arm or a path
failed, so read the status column. Any mismatch raises and publishes nothing. Nothing is trained,
selected, resealed or overwritten.

Arms: JEPA, RECONSTRUCTION and PCA at width 8, each UNFILTERED, RAW_FITTED and LATENT_FITTED, with
the DIAGONAL_LR_JS Page score of B03 from tick 65 on. Every stage repeats the B12 fits from the
same FILTER_FIT and NORM paths. Stage cal compares them with the published DEV table, and the
later stages with the seal, bit for bit. A detector gets rows, its filter and its NORM geometry,
and no lag, direction, alternative or onset.

Cohorts of world 101, one independent AR(1) path per base: base b is replicate 5760000 + b of CAL,
5770000 + b of HOLD and 5780000 + b of ALT. All arms and targets of a role share its bases.

Order: the published seal digest and every fixed choice are checked before a view is loaded, and
the fits before HOLD is drawn. Stage alt also checks the HOLD file digest, every fixed column and
the nine risk links against the path counts before a view is loaded. Only then is ALT drawn.

Cutoffs: each CAL path gives one maximum over windows and ticks, and the strict rank rule at 0.05
gives one cutoff per arm. It covers 375 ticks of this AR null and is not anytime valid.

Targets, all from tick index 125 on and on the same null innovations of a base:
    OBSERVED_STEP            the frozen MEAN vector added to the level
    INNOVATION_SHIFT         the same vector added to the standardized innovation
    INNOVATION_SHIFT_RAW_KL  that vector scaled to the raw path KL of OBSERVED_STEP
The first two differ in raw information. The match holds for the first 125 changed raw ticks given
the prefix. No encoded KL is available.

Tables: ARM rows hold one arm on one cohort. CONTRAST rows are paired by base:
    FILTER_MINUS_UNFILTERED                   a filter minus no filter, same view and target
    INNOVATION_MINUS_OBSERVED_UNEQUAL_RAW_KL  INNOVATION_SHIFT minus OBSERVED_STEP, same arm
    INNOVATION_MINUS_OBSERVED_MATCHED_RAW_KL  INNOVATION_SHIFT_RAW_KL minus OBSERVED_STEP
A negative LOSS delta favors the first side. Both sides carry their HOLD counts and risk. A path
that fails before an alarm is INVALID and withholds each reading that needs it. An arm without a
cutoff keeps its rows. --base-output holds the first hit of every base and stays local. A JSON
file beside --output has the digests and counts of both files.

Reading: exploratory, at the observed operating points of one world, conditional on the views,
fits and CAL. Equal nominal levels do not make two risks equal, so read every ALT row beside its
HOLD risks. Rows share bases and are dependent.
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

from experiments import dec26_l4_innov as innov
from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l18 as l18
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b12 as b12
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import (
    ALT, CAL, HEAD_TRAIN, HOLD, NORM, ONSET, TICKS, make_target, make_world, target_moments)
from experiments.masked_night_train import COMPLETE

SCHEMA, DESIGN = "B12_OUTCOMES_V1", "TEMPORAL_BRIDGE_MATCHED_AR_CALIBRATION"
CLAIM, ALPHA = "EXPLORATORY_OBSERVED_OPERATING_POINTS", temp.ALPHA
CROSSING, UNIT = "SCORE_STRICTLY_ABOVE_BOUNDARY", "ONE_INDEPENDENT_PATH_PER_BASE"
PLAN = risk.Plan(
    l03.PILOT_MECHANISTIC, b12.PLAN.world_id,
    {**{role: b12.PLAN.n[role] for role in (HEAD_TRAIN, NORM)}, CAL: 512, HOLD: 1024, ALT: 128},
    {**{role: b12.PLAN.first[role] for role in (HEAD_TRAIN, NORM)},
     CAL: 5760000, HOLD: 5770000, ALT: 5780000})
TARGETS, NAMES = b12.COHORTS[1:], tuple(name for _, name, _ in b12.VIEWS)
COHORTS, ARMS = {HOLD: (innov.AR_NULL,), ALT: TARGETS}, tuple(product(NAMES, b12.FILTERS))
FILTERED = "FILTER_MINUS_UNFILTERED"
TARGET_PAIRS = {
    "INNOVATION_MINUS_OBSERVED_UNEQUAL_RAW_KL": innov.INNOVATION_SHIFT,
    "INNOVATION_MINUS_OBSERVED_MATCHED_RAW_KL": b12.MATCHED_SHIFT}
# (cohort, view, filter) of every ARM row, and (contrast, left cell, right cell) of every pair.
CELLS = {role: tuple((cohort, *arm) for cohort, arm in product(cohorts, ARMS))
         for role, cohorts in COHORTS.items()}
PAIRS = {role: tuple(
    (FILTERED, (cohort, view, name), (cohort, view, b12.UNFILTERED))
    for cohort, view, name in product(cohorts, NAMES, b12.FILTERS[1:]))
    for role, cohorts in COHORTS.items()}
PAIRS[ALT] += tuple((label, (cohort, *arm), (innov.OBSERVED_STEP, *arm))
                    for (label, cohort), arm in product(TARGET_PAIRS.items(), ARMS))
# Record, cohort, arm, filter and status of every row of a complete DEV table.
PLACE = ("record", "cohort", "arm", "filter", "status")
DEV_ROWS = (
    *((b12.TARGET, name, None, None, b12.LOCKED) for name in TARGETS),
    *(row for view in NAMES for row in (
        *((r0.ARM, cohort, view, name, COMPLETE)
          for cohort, name in product(b12.COHORTS, b12.FILTERS)),
        *[(innov.IDENTITY, innov.IID_FIXTURE, view, innov.ZERO_LAG, COMPLETE)] * 2)))

# Modules behind the rows, fits, cutoffs and hits, whose digests the seal holds.
SOURCES = (
    b12, b03, b02, b01, kernels, monitor, audit_metrics, innov, temp, l18, l12, l24, risk, r0, e0,
    d0)
COMMON = (
    *b01.SOURCE, *l12.HORIZON, "target_lock_sha256", "frozen_sha256", "detector", "windows",
    "radial_cap", "null_condition", "ar_phi", "norm_first_replicate", "n_norm_paths", "norm_ticks",
    "norm_base_sha256", "norm_rows_sha256")
FITTED = (
    *b12.VIEW, "filter", "filter_space", "filter_class", "coefficient_source",
    "filter_lookback_rows", "filter_status", "lag_coefficient", "lag_rank", "filter_fit_role",
    "filter_fit_tag", "n_fit_paths", "n_lag_pairs", "filter_fit_sha256", "filter_sha256",
    "norm_status", "n_active", "monitor_reference_sha256")
TARGET_FIELDS = (
    "target_kind", "target_sha256", "shift_rule", "shift_added_to", "shift_units", "shift_scale",
    "shift_onset_index", "shift_sha256", "level_gain_first", "level_gain_limit", "pairing",
    "iid_tick_kl", "block_kl_ticks", "raw_block_kl", "raw_block_kl_status",
    "encoded_block_kl_status", "kl_comparison")
SIDE = ("cohort", *FITTED, "cut_status", "cal_n_failed", "rank_level", "boundary", *TARGET_FIELDS)
REFERENCE = ("cohort", "filter", "filter_sha256", "monitor_reference_sha256", "cut_status",
             "boundary", "shift_added_to", "shift_scale", "shift_sha256", "iid_tick_kl",
             "raw_block_kl", "kl_comparison")
COUNTS = ("n_alarm", "n_no_alarm", "n_invalid")
LINK = ("hold_status", "hold_n_base", *(f"hold_{name}" for name in COUNTS), "hold_risk")
# Columns that the seal decides, then those that the paths decide.
FIXED = (
    "schema", "scope", "design", "claim", "seal_sha256", "hold_csv_sha256", "dev_csv_sha256",
    "source_files_sha256", *COMMON, "alpha", "crossing", "uncertainty_unit", "risk_equivalence",
    "anytime_validity", "n_cal", "cal_first_replicate", "cal_base_sha256", "cal_rows_sha256",
    "role", "n_base", "first_replicate", "record", "contrast", "metric", *SIDE,
    *(f"reference_{name}" for name in REFERENCE))
MEASURED = (
    "base_csv_sha256", "base_sha256", "rows_sha256", "reference_rows_sha256", "status", "n_failed",
    *COUNTS, "n_prealarm", "n_useful", "n_late", "useful_recall", "prealarm_rate", "mean_loss",
    "mean_delay", *l18.SEMS.values(), *LINK, *(f"reference_{name}" for name in LINK), "n_pairs",
    "deff", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down", "interval")
COLUMNS = (*FIXED, *MEASURED)


class Study(NamedTuple):
    """Everything before CAL: encoders, draws, target lock, arms and their JSON identity."""
    embed: dict
    draws: temp.Draws
    locked: dict
    arms: dict
    identity: dict


def _reference(fields):
    return {f"reference_{name}": value for name, value in fields.items()}


def agree(label, row, expected):
    """Raise unless a CSV row has every expected value, with None for an empty one."""
    for name, value in expected.items():
        found = None if pd.isna(row[name]) else row[name]
        l12._match(f"{label} {name}", found, value)


def design():
    """Every fixed choice behind the cutoffs and hits, with the digests of the source files."""
    files = [Path(__file__), *(Path(module.__file__) for module in SOURCES)]
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "claim": CLAIM, "scope": PLAN.scope, "alpha": ALPHA,
        "crossing": CROSSING, "cal_unit": "PATH_MAXIMUM_OVER_WINDOWS_AND_TICKS",
        "uncertainty_unit": UNIT, "deff": r0.DEFF, "source_world": [e0.SEED, PLAN.world_id],
        "roles": {role: [first, PLAN.n[role]] for role, first in PLAN.first.items()},
        "norm_ticks": innov.NORM_TICKS, "clock": l12.HORIZON, "null": [l18.AR, l18.AR_PHI],
        "detector": kernels.DIAGONAL, "windows": kernels.WINDOWS, "radial_cap": kernels.RADIAL_CAP,
        "geometry": b02.DIAGONAL, "views": b12.VIEWS,
        "filters": {name: innov.FILTERS[name]._asdict() for name in b12.FILTERS},
        "targets": TARGETS, "contrasts": [FILTERED, TARGET_PAIRS], "path_batch": r0.PATH_BATCH,
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def prepare(views):
    """Study of three frozen views, from the target lock, FILTER_FIT and NORM alone."""
    l12._match("frozen views", tuple(views), b12.VIEWS)
    world = make_world(e0.SEED, PLAN.world_id)
    for key, view in views.items():
        found = view.fields["seed"], view.fields["world_id"]
        l12._match(f"{key[1]} source world", found, (world.seed, world.world_id))
    target = make_target(world, l12.TARGET_KIND, l12.KL)
    draws = temp.Draws(world, PLAN, target, target_moments(world, target)[0])
    locked = b12.lock_design(draws)
    paths, fit_set = innov.collect(draws, HEAD_TRAIN)
    norm, norm_set = innov.collect(draws, NORM, innov.NORM_TICKS)
    embed = {key: partial(b12._encode, view) for key, view in views.items()}
    arms, fields = b12.fit_arms(embed, paths, norm), []
    for (key, name), arm in arms.items():
        view = {field: views[key].fields.get(field) for field in b12.VIEW}
        state = arm.status, arm.fit and arm.fit.reference
        fields.append({**innov.arm_fields(view, name, arm.filter, state, fit_set),
                       "filter_lookback_rows": int(name != b12.UNFILTERED)})
    source = next(iter(views.values())).fields
    # frozen_sha256 is the digest that B12 prints and publishes for the same content.
    return Study(embed, draws, locked, arms, b03._plain({
        "source": {name: source.get(name) for name in b01.SOURCE},
        "target_lock_sha256": risk._json_sha256(locked),
        "frozen_sha256": risk._json_sha256([norm_set, *fields]),
        "filter_fit": fit_set, "norm": norm_set, "targets": locked, "arms": fields}))


def common(identity):
    """COMMON fields that the DEV table and both outcome tables share."""
    norm = identity["norm"]
    return {
        **identity["source"], **l12.HORIZON, "target_lock_sha256": identity["target_lock_sha256"],
        "frozen_sha256": identity["frozen_sha256"], "detector": kernels.DIAGONAL,
        "windows": " ".join(map(str, kernels.WINDOWS)), "radial_cap": kernels.RADIAL_CAP,
        "null_condition": l18.AR, "ar_phi": l18.AR_PHI,
        "norm_first_replicate": norm["first_replicate"], "n_norm_paths": norm["n_base"],
        "norm_ticks": innov.NORM_TICKS, "norm_base_sha256": norm["base_sha256"],
        "norm_rows_sha256": norm["rows_sha256"]}


def open_table(label, path, digest, columns):
    """Rows of a CSV file with the published digest and exactly these columns."""
    data = Path(path).read_bytes()
    l12._match(f"{label} file sha256", e0._sha256(data), digest)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    l12._match(f"{label} columns", list(table), list(columns))
    return table


def check_dev(table, identity):
    """Raise unless the DEV table is complete and holds the regenerated lock and arms."""
    rows = table.to_dict("records")
    found = [tuple(None if pd.isna(row[name]) else row[name] for name in PLACE) for row in rows]
    l12._match("DEV rows", found, list(DEV_ROWS))
    arms = {(fields["arm"], fields["filter"]): fields for fields in identity["arms"]}
    shared = {**common(identity), "scope": b12.PLAN.scope, "design": b12.DESIGN}
    for index, row in enumerate(rows):
        own = {}
        if row["record"] == b12.TARGET:
            own = identity["targets"][row["cohort"]]
        elif row["record"] == r0.ARM:
            own = arms[row["arm"], row["filter"]]
        agree(f"DEV row {index}", row, {**shared, **own})


def batches(study, role):
    """Yield (null innovations, {cohort: rows}) per R0 batch; ALT has the three TARGETS."""
    for null, cohorts in innov.batches(study.draws, role):
        if role == ALT:
            rows = null.copy()
            rows[:, ONSET:] += study.locked[b12.MATCHED_SHIFT]["shift_scale"] * study.draws.shift
            cohorts = {**cohorts, b12.MATCHED_SHIFT: l18.autoregress(rows)}
        yield null, cohorts


def scan(study, role, readers):
    """Stream one role, keeping only the (m,) values of readers {(view, filter): scores -> (m,)}.

    Returns {cell: (n,) values}, {cell: paths that fail at any tick} and {cohort: raw digests}.
    """
    n, started, parts, failed, digests = PLAN.n[role], time.perf_counter(), {}, {}, {}
    for null, cohorts in batches(study, role):
        for name, rows in {risk.BASE: null, **cohorts}.items():
            digests.setdefault(name, risk._path_digest(n)).update(rows.tobytes())
        for (cohort, rows), (key, encode) in product(cohorts.items(), study.embed.items()):
            operators = {name: study.arms[key, name].filter.operator for name in b12.FILTERS
                         if (key[1], name) in readers}
            for name, codes in innov.arm_codes(encode, operators, rows).items():
                cell = cohort, key[1], name
                scores = b12.score_codes(study.arms[key, name].fit, codes)
                failed[cell] = failed.get(cell, 0) + int(np.isnan(scores).any(axis=1).sum())
                parts.setdefault(cell, []).append(readers[key[1], name](scores))
    base = digests.pop(risk.BASE).hexdigest()
    sets = {name: {"base_sha256": base, "rows_sha256": digest.hexdigest()}
            for name, digest in digests.items()}
    print(f"{role} paths={n} seconds={time.perf_counter() - started:.1f}", flush=True)
    return {cell: np.concatenate(found) for cell, found in parts.items()}, failed, sets


def cut_rows(cuts, failed):
    """Seal rows of {arm: Monitor} and {arm: failed CAL paths}."""
    return b03._plain([
        {"arm": arm, "filter": name, "status": cut.status, "n_failed": failed[arm, name],
         "cut": cut.threshold and asdict(cut.threshold)} for (arm, name), cut in cuts.items()])


def make_seal(study, dev_sha256):
    """Content and digest of the seal, from the verified fits and complete CAL paths only."""
    maxima, failed, sets = scan(study, CAL, dict.fromkeys(ARMS, risk._path_maxima))
    cuts = {arm: temp.fresh_cut(innov.AR_NULL, maxima[(innov.AR_NULL, *arm)]) for arm in ARMS}
    body = b03._plain({
        "design": design(), "dev_csv_sha256": dev_sha256, **study.identity,
        "cal": {"role": CAL, "cohort": innov.AR_NULL, "first_replicate": PLAN.first[CAL],
                "n_base": PLAN.n[CAL], **sets[innov.AR_NULL]},
        "cuts": cut_rows(cuts, {cell[1:]: count for cell, count in failed.items()})})
    return {**body, "seal_sha256": risk._json_sha256(body)}


def read_seal(path, published):
    """b03.Sealed of the published seal, if its every choice is the one of this code."""
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("seal must be a JSON object")
    digest = body.pop("seal_sha256", None)
    l12._match("published seal sha256", digest, published)
    l12._match("seal sha256", risk._json_sha256(body), digest)
    expected, found = design(), body.get("design") or {}
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"seal {name}", found.get(name), expected.get(name))
    names, n = ("role", "cohort", "first_replicate", "n_base"), PLAN.n[CAL]
    l12._match("seal CAL cohort", tuple(body["cal"][name] for name in names),
               (CAL, innov.AR_NULL, PLAN.first[CAL], n))
    rows, cuts = body["cuts"], {}
    l12._match("seal arms", [(row["arm"], row["filter"]) for row in rows], list(ARMS))
    level = audit_metrics.rank_boundary(np.arange(float(n)), ALPHA)[1]
    for arm, row in zip(ARMS, rows):
        cuts[arm] = r0.Monitor(row["status"])
        if row["status"] == COMPLETE:
            boundary = row["cut"]["boundary"]
            cuts[arm] = r0.Monitor(COMPLETE, monitor.Threshold(
                boundary, ALPHA, level, (innov.AR_NULL,), {innov.AR_NULL: boundary}, n, TICKS))
    failed = {arm: row["n_failed"] for arm, row in zip(ARMS, rows)}
    l12._match("seal thresholds", rows, cut_rows(cuts, failed))
    return b03.Sealed(digest, body, cuts)


def attained(status, n_base, counts):
    """LINK fields of one arm from its COUNTS of HOLD paths, which are None without a cutoff."""
    if status != COMPLETE:
        l12._match("HOLD counts without a cutoff", list(counts), [None] * len(COUNTS))
        return {**dict.fromkeys(LINK), "hold_status": status}
    if None in counts or min(counts) < 0 or sum(counts) != n_base:
        raise ValueError(f"HOLD counts {tuple(counts)} do not partition {n_base} paths")
    alarm, quiet, invalid = map(int, counts)
    return dict(zip(LINK, (
        risk.WITHHELD if invalid else COMPLETE, n_base, alarm, quiet, invalid,
        None if invalid else alarm / n_base)))


def outline(role, sealed, hold_sha256=None):
    """FIXED fields of every ARM row in the order of CELLS, then of every CONTRAST row."""
    body, cal = sealed.body, sealed.body["cal"]
    arms = {(fields["arm"], fields["filter"]): fields for fields in body["arms"]}
    failed = {(row["arm"], row["filter"]): row["n_failed"] for row in body["cuts"]}
    shared = {
        **common(body), "schema": SCHEMA, "scope": PLAN.scope, "design": DESIGN, "claim": CLAIM,
        "seal_sha256": sealed.sha256, "hold_csv_sha256": hold_sha256,
        "dev_csv_sha256": body["dev_csv_sha256"],
        "source_files_sha256": risk._json_sha256(body["design"]["sources"]), "alpha": ALPHA,
        "crossing": CROSSING, "uncertainty_unit": UNIT, "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED, "n_cal": cal["n_base"],
        "cal_first_replicate": cal["first_replicate"], "cal_base_sha256": cal["base_sha256"],
        "cal_rows_sha256": cal["rows_sha256"], "role": role, "n_base": PLAN.n[role],
        "first_replicate": PLAN.first[role]}

    def side(cell):
        """SIDE fields of one arm on one cohort."""
        cohort, arm = cell[0], cell[1:]
        cut = sealed.cuts[arm]
        return {"cohort": cohort, **arms[arm], "cut_status": cut.status,
                "cal_n_failed": failed[arm], **{name: getattr(cut.threshold, name, None)
                                                for name in ("rank_level", "boundary")},
                **body["targets"].get(cohort, {})}

    rows = [{**shared, "record": r0.ARM, **side(cell)} for cell in CELLS[role]]
    for (label, left, right), metric in product(PAIRS[role], r0.METRICS[role]):
        other = side(right)
        rows.append({**shared, "record": r0.CONTRAST, "contrast": label, "metric": metric,
                     **side(left), **_reference({name: other.get(name) for name in REFERENCE})})
    return rows


def build_table(role, sealed, hits, failed, sets, *, links=None, hold_sha256=None):
    """Table of one role from {cell: hits}; links is {arm: LINK fields}, its own if HOLD."""
    if role == HOLD:
        links = {}
        for cell in CELLS[HOLD]:
            counts = r0._outcome_fields(HOLD, hits[cell]) if cell in hits else {}
            links[cell[1:]] = attained(sealed.cuts[cell[1:]].status, PLAN.n[HOLD],
                                       [counts.get(name) for name in COUNTS])
    measured = []
    for cell in CELLS[role]:
        row = {**sets[cell[0]], **links[cell[1:]], "status": sealed.cuts[cell[1:]].status}
        if cell in hits:
            row.update(**r0._outcome_fields(role, hits[cell]), **l18._sems(role, hits[cell]),
                       n_failed=failed[cell])
            row["status"] = risk.WITHHELD if row["n_invalid"] else COMPLETE
        measured.append(row)
    for (_, left, right), metric in product(PAIRS[role], r0.METRICS[role]):
        row = {**sets[left[0]], "reference_rows_sha256": sets[right[0]]["rows_sha256"],
               **links[left[1:]], **_reference(links[right[1:]]), "status": r0.PAIR_UNUSABLE}
        pair = [r0._base_values(role, hits[cell]) for cell in (left, right) if cell in hits]
        if len(pair) == 2:
            row.update(r0._contrast(metric, pair))
        measured.append(row)
    rows = [{**fixed, **found} for fixed, found in zip(
        outline(role, sealed, hold_sha256), measured)]
    l12._match("undeclared columns", sorted(set().union(*rows) - set(COLUMNS)), [])
    return pd.DataFrame(rows, columns=list(COLUMNS))


def base_table(role, sealed, hits):
    """Private first hit and status of every base in every cell, with its ALT loss."""
    parts, bases = [], PLAN.first[role] + np.arange(PLAN.n[role])
    for cell in CELLS[role]:
        (cohort, arm, name), status = cell, sealed.cuts[cell[1:]].status
        found = hits.get(cell, np.full(len(bases), monitor.INVALID))
        if cell in hits:
            status = np.where(found > 0, risk.ALARM, np.where(
                found == monitor.INVALID, risk.PATH_INVALID, risk.NO_ALARM))
        part = pd.DataFrame({
            "seal_sha256": sealed.sha256, "role": role, "cohort": cohort, "arm": arm,
            "filter": name, "base_id": bases,
            "first_hit": pd.Series(found, dtype="Int64").where(found > 0), "status": status})
        if role == ALT:
            part["loss"] = monitor.alarm_outcomes(found)["loss"]
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def evaluate(role, study, sealed, *, links=None, hold_sha256=None):
    """(table, private first hits, {cohort: raw digests}) of one role at the sealed cutoffs."""
    readers = {arm: partial(monitor.first_alarms, threshold=cut.threshold)
               for arm, cut in sealed.cuts.items() if cut.threshold is not None}
    hits, failed, sets = scan(study, role, readers)
    table = build_table(role, sealed, hits, failed, sets, links=links, hold_sha256=hold_sha256)
    return table, base_table(role, sealed, hits), sets


def read_hold(path, digest, sealed):
    """{arm: LINK fields} of the exact HOLD table of this seal, recounted from its paths."""
    table, expected = open_table("HOLD", path, digest, COLUMNS), outline(HOLD, sealed)
    l12._match("HOLD rows", len(table), len(expected))
    for name in ("base_csv_sha256", "base_sha256", "rows_sha256"):
        l12._match(f"HOLD number of {name}", table[name].nunique(dropna=False), 1)
    rows, links = table.to_dict("records"), {}
    for index, (row, fixed) in enumerate(zip(rows, expected)):
        agree(f"HOLD row {index}", row, {name: fixed.get(name) for name in FIXED})
    for arm, row in zip(ARMS, rows):
        counts = [None if pd.isna(row[name]) else row[name] for name in COUNTS]
        links[arm] = attained(sealed.cuts[arm].status, PLAN.n[HOLD], counts)
        agree(f"HOLD {' '.join(arm)} risk link", row, {
            **links[arm], "status": links[arm]["hold_status"]})
    for (_, left, right), row in zip(PAIRS[HOLD], rows[len(ARMS):]):
        sides, label = [links[cell[1:]] for cell in (left, right)], " ".join(left[1:])
        agree(f"HOLD {label} contrast", row, {**sides[0], **_reference(sides[1])})
        risks, status = [side["hold_risk"] for side in sides], COMPLETE
        if None in risks:
            same = pd.isna(row["delta"])
            statuses = {sealed.cuts[cell[1:]].status for cell in (left, right)}
            status = r0.PAIR_INVALID if statuses == {COMPLETE} else r0.PAIR_UNUSABLE
        else:
            same = math.isclose(row["delta"], risks[0] - risks[1], abs_tol=1e-12)
        l12._match(f"HOLD {label} contrast", (row["status"], bool(same)), (status, True))
    return links


def describe(role, sealed, private, sets, files, hold_sha256):
    """Audit metadata of one stage: its gates, cohort digests, files and complete path counts."""
    counts = private.groupby(["cohort", "arm", "filter", "status"], sort=False).size()
    names = "dev_csv_sha256", "target_lock_sha256", "frozen_sha256", "source", "cal"
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "claim": CLAIM, "role": role,
        "first_replicate": PLAN.first[role], "n_base": PLAN.n[role],
        "seal_sha256": sealed.sha256, "hold_csv_sha256": hold_sha256,
        **{name: sealed.body[name] for name in names}, "cohorts": sets, "files": files,
        "path_counts": [[*place, int(count)] for place, count in counts.items()],
        "versions": {"numpy": np.__version__, "pandas": pd.__version__}})


def _parser():
    """Command line of the three stages."""
    parser = argparse.ArgumentParser(description="B12 matched-regime calibration and outcomes")
    stages = parser.add_subparsers(dest="stage", required=True)
    files = {"cal": ("dev-table",), "hold": ("seal",), "alt": ("seal", "hold-table")}
    for stage, names in files.items():
        options = stages.add_parser(stage)
        options.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
        options.add_argument("--checkpoint-dir", type=Path, required=True,
                             help="private L13 directory with the manifest and the fitted states")
        options.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
        for name in names:
            options.add_argument(f"--{name}", type=Path, required=True, help="published file")
            options.add_argument(f"--{name.removesuffix('-table')}-sha256", required=True,
                                 help="its published digest, seal_sha256 for a seal")
        options.add_argument("--output", type=Path, required=True,
                             help="new seal JSON or aggregate CSV path")
        if stage != "cal":
            options.add_argument("--base-output", type=Path, required=True,
                                 help="new private first-hit CSV path")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    inputs = args.source_csv, args.checkpoint_dir, args.device
    if args.stage == "cal":
        e0._check_new(args.output)
        dev = open_table("DEV", args.dev_table, args.dev_sha256, b12.COLUMNS)
        study = prepare(b12.load_frozen(*inputs))
        check_dev(dev, study.identity)
        seal = make_seal(study, args.dev_sha256)
        b03.write_seal(seal, args.output)
        for row in read_seal(args.output, seal["seal_sha256"]).body["cuts"]:
            boundary = row["cut"] and f"{row['cut']['boundary']:.6g}"
            print(f"{row['arm']} {row['filter']} status={row['status']} "
                  f"n_failed={row['n_failed']} boundary={boundary}")
        print(f"{args.output.name} seal_sha256={seal['seal_sha256']}")
    else:
        role, notes = args.stage.upper(), args.output.with_suffix(".json")
        outputs = args.output, args.base_output, notes
        if len({path.resolve() for path in outputs}) < len(outputs):
            parser.error("--output, --base-output and the JSON beside --output must differ")
        for path in outputs:
            e0._check_new(path)
        sealed, links = read_seal(args.seal, args.seal_sha256), None
        hold_sha256 = args.hold_sha256 if role == ALT else None
        if role == ALT:
            links = read_hold(args.hold_table, hold_sha256, sealed)
        study = prepare(b12.load_frozen(*inputs))
        for name, value in study.identity.items():
            l12._match(f"sealed {name}", sealed.body.get(name), value)
        table, private, sets = evaluate(
            role, study, sealed, links=links, hold_sha256=hold_sha256)
        table["base_csv_sha256"] = e0.publish(private, args.base_output)
        args.base_output.chmod(0o400)
        digest = e0.publish(table, args.output)
        files = [
            {"name": args.output.name, "use": "AGGREGATE", "rows": len(table), "sha256": digest},
            {"name": args.base_output.name, "use": "LOCAL_ONLY", "rows": len(private),
             "sha256": table["base_csv_sha256"].iloc[0]}]
        b03.write_seal(describe(role, sealed, private, sets, files, hold_sha256), notes)
        for (record, status), count in table.groupby(["record", "status"]).size().items():
            print(f"{record} {status} rows={count}")
        print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
