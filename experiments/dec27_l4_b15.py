"""B15 bounded episode duration and onset cost at the sealed B03 detectors.

Smoke, 4 bases at the smoke keys, a CSV of checks without outcomes:
    python -m experiments.dec27_l4_b15 smoke --source-csv L05_CSV --checkpoint-dir L13_DIR
        --cache-root B01_DIR --seal contracts/B03_SEAL.json
        --hold-table contracts/B03_HOLD.csv --hold-sha256 SHA --device cuda:0
        --code-commit SHA --output SMOKE_CSV
Full fresh ALT, 128 bases, the aggregate CSV of all twelve cells:
    python -m experiments.dec27_l4_b15 alt, with the same options, its own --output and
        --stage-dir DIR
The optional --stage-dir is a private directory of finished cells, which a later call verifies
and reuses. --cell CASE CONDITION stages that cell alone and takes no --output.
Exit status is 0 for a complete stage. Any mismatch raises and publishes nothing. Nothing is
trained, calibrated, selected or overwritten, and no NULL cohort is drawn.

Anchor: the published B03 seal, its HOLD table by file digest, the NORM cache under --cache-root
that refits the sealed transforms, and the four L24 views, whose lineage must be the sealed one.
All of it is checked before an ALT row is drawn. World, NULL conditions, detectors and cutoffs
are those of B03, so its attained HOLD risks are reused and labeled so.

Cases: CASES is the whole grid. A case adds the B03 MEAN shift to the rows first to last, which
are one-based and inclusive, in the linear source. PRIVATE_SCALE_X2 then doubles the private
columns from tick 126 in every case, and sign -1 reflects the observed path. All cells share the
innovations of a base, so a row outside the episode is the row of its null twin.

Detectors: MEAN_BANK and both LR-JS Page arms at the sealed nominal 5% composite cutoffs. They
read mapped codes only. Event times enter the scoring of first hits, and no clock restarts.

Outcomes of a path, from its first hit h. The first five partition the paths:
    prealarm       h < first
    before_offset  first <= h <= last, the useful hits
    late           h > last
    missed         no alarm in 375 ticks
    invalid        codes fail before an alarm, which withholds the means of the arm
    cap125_hit     first <= h < first + 125, whatever the offset
LOSS is h - first + 1 for a cap125_hit and 125 otherwise. It ignores the offset, so a late hit
can cost less than 125. The persistent comparator has no offset within the path, so its
before_offset window is its 250 changed ticks. It shares every row through tick 250 with the
125-tick episode, so their losses and prealarms are equal by causality.

Table: ARM rows hold one case, condition, view and detector. CONTRAST rows are one Page arm minus
MEAN_BANK, so a negative LOSS delta favors Page. Signs are averaged within a base, and every
interval is a 95% Wald interval over bases, conditional on one world, the fits and CAL. It is
empty without variance between bases and is not clipped to [0, 1]. Rows share bases and are
dependent. Attained risks differ between arms, so read each contrast beside both of them.
"""
import argparse
import io
import json
import math
import time
from dataclasses import asdict
from functools import partial
from itertools import combinations, product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, HOLD, MEAN, OBS_DIM, ONSET, TICKS
from experiments.masked_night_monitor import INVALID, LOSS_CAP, MEAN_BANK, NO_ALARM
from experiments.masked_night_reconstruction import JEPA, array_sha256
from experiments.masked_night_train import COMPLETE

SCHEMA, CELL_SCHEMA, DESIGN = "B15_V1", "B15_CELL_V1", "BOUNDED_EPISODE_DURATION_AND_ONSET"
SEAL_SHA256 = "5b333fcb7afecd0eeefe62ad3e6dce6872480f7b98d273ad6c8944a87eaa26fe"
# Digests of the rows behind the published HOLD risks, by condition.
HOLD_INPUTS = {
    d0.CLEAN: "4cd6298b7722044d5b748746eaae7f05ed0736cb7e197c644be6147e0e1e32c2",
    d0.PRIVATE_SCALE_X2: "39bb53e7ae84a098bf065ab49d50b33ea6b57b2704a80edc94477cf24624b187"}
SMOKE, FULL = "smoke", "alt"
KEYS = {SMOKE: b01.Key(ALT, 3703000, 4), FULL: b01.Key(ALT, 3700000, 128)}
ALPHA, PAGE = 0.05, b03.DETECTORS[1:]
BEFORE_OFFSET, REUSED = "BEFORE_OFFSET", "REUSED_B03_HOLD_NO_NEW_NULL"


class Case(NamedTuple):
    """One declared target support: its first changed tick and its number of changed ticks."""
    name: str
    first: int
    n_changed: int

    @property
    def last(self):
        """Last changed tick, one-based and inclusive."""
        return self.first + self.n_changed - 1

    @property
    def changed(self):
        """(375,) mask of the changed ticks."""
        tick = np.arange(1, TICKS + 1)
        return (tick >= self.first) & (tick <= self.last)


CASES = (
    Case("EPISODE_126_32", 126, 32), Case("EPISODE_126_64", 126, 64),
    Case("EPISODE_126_125", 126, 125), Case("EPISODE_97_64", 97, 64),
    Case("EPISODE_189_64", 189, 64), Case("PERSISTENT_126", 126, 250))
CELLS = tuple(product(CASES, b01.STRATA))
PREFIX = min(case.first for case in CASES) - 1
PARTS = ("prealarm", "before_offset", "late", "missed", "invalid", "cap125_hit")
# Outcome behind each metric, and the column of its mean.
METRICS = {
    r0.LOSS: ("loss", "mean_loss"),
    BEFORE_OFFSET: ("before_offset", "before_offset_recall"),
    r0.PREALARM: ("prealarm", "prealarm_rate")}
DIGESTS = ("innovation_sha256", "prefix_sha256", "prefix_codes_sha256")
SIDE = ("detector", "windows", "boundary", "stratum_boundary", *b03.RISK)
COLUMNS = (
    "schema", "scope", "design", "stage", "design_sha256", "seal_sha256", "hold_csv_sha256",
    "ia_commit", *b02.SOURCE, "ticks", "first_score_tick", "nuisance_first_tick", "loss_cap",
    "sign_axis", "clock_restart", "event_times_used_by", "risk_equivalence", "anytime_validity",
    "alpha", "rank_level", "n_cal", "hold_risk_origin", "hold_n_base", "record", "metric",
    "status", "case", "target_first_tick", "target_last_tick", "n_changed", "loss_last_tick",
    "condition", "role", "target", "kl_alt_null", "target_sha256", "first_replicate", "n_base",
    "code_commit", "innovation_sha256", "prefix_ticks", "prefix_sha256", "input_sha256", "view",
    "state_sha256", "transform_sha256", "codes_sha256", *SIDE,
    *(f"reference_{name}" for name in SIDE),
    *(f"n_{part}_{side}" for part, side in product(PARTS, b03.SIDES)),
    *(f"{name}{end}" for (_, name), end in product(
        METRICS.values(), ("", "_se", "_lo95", "_hi95"))),
    "n_delay_base", "mean_delay", "n_pairs", "delta", "se", "lo95", "hi95", "interval")


class Source(NamedTuple):
    """Linear world 101 with the B03 MEAN target and its shift (64,) per changed row."""
    world: d0.World
    target: d0.Target
    shift: np.ndarray


class Setup(NamedTuple):
    """Everything verified and fixed before an ALT row is drawn."""
    sealed: b03.Sealed
    risks: dict
    hold_sha256: str
    fits: dict
    views: dict
    source: Source
    design_sha256: str


def check_cases():
    """Raise unless every case lies in the scored clock and one is the persistent B03 change."""
    for case in CASES:
        window = monitor.FIRST_TICK <= case.first <= case.last <= TICKS
        inside = window and case.first + LOSS_CAP - 1 <= TICKS
        l12._match(f"{case.name} inside the clock", inside, True)
    persistent = [case.name for case in CASES if (case.first, case.last) == (ONSET + 1, TICKS)]
    l12._match("persistent comparators", persistent, [CASES[-1].name])


def design():
    """Every fixed choice of this study, with the digests of the files that define its paths."""
    files = Path(__file__), Path(b01.__file__), Path(d0.__file__)
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "cache_schema": b01.SCHEMA,
        "cases": [[*case, case.last] for case in CASES], "strata": b01.STRATA,
        "signs": b01.SIGNS, "nuisance_first_tick": ONSET + 1, "target": MEAN,
        "kl_alt_null": b01.KL, "keys": KEYS, "views": b03.VIEWS, "detectors": b03.DETECTORS,
        "geometry": b02.DIAGONAL, "alpha": ALPHA, "ticks": TICKS, "loss_cap": LOSS_CAP,
        "seal_sha256": SEAL_SHA256, "hold_inputs": HOLD_INPUTS,
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def make_source():
    """Source of world 101; the shift is the one that sample_pair adds from tick 126 on."""
    world = d0.make_world(e0.SEED, b01.UNIT.world_id)
    target = d0.make_target(world, MEAN, b01.KL)
    return Source(world, target, d0.target_moments(world, target)[0])


def read_anchor(seal, hold_table, hold_sha256):
    """(Sealed, {(view, detector, stratum): RISK fields}) of the two published B03 files."""
    sealed = b03.read_seal(seal)
    l12._match("published seal sha256", sealed.sha256, SEAL_SHA256)
    data = Path(hold_table).read_bytes()
    l12._match("HOLD table sha256", e0._sha256(data), hold_sha256)
    l12._match("parsed HOLD table sha256", b03.read_hold(hold_table, sealed)[1], hold_sha256)
    table, risks = pd.read_csv(io.BytesIO(data), float_precision="round_trip"), {}
    arms = table[(table["record"] == r0.ARM) & (table["alpha"] == ALPHA)]
    for row in arms.to_dict("records"):
        view, detector, stratum = key = row["view"], row["detector"], row["condition"]
        cohort = b03.COHORTS[b03.PAIRS[HOLD][b01.STRATA.index(stratum)]].key
        both, n_base = row["n_alarm_pos"] + row["n_alarm_neg"], cohort.n_base
        expected = {
            "status": COMPLETE, "first_replicate": cohort.first, "n_base": n_base,
            "input_sha256": HOLD_INPUTS[stratum],
            "state_sha256": sealed.body["lineage"]["views"][view]["state_sha256"],
            "transform_sha256": sealed.body["transforms"][view]["transform_sha256"],
            "boundary": sealed.cuts[view, detector, ALPHA].boundary,
            "hold_risk_sign_mean": both / (2 * n_base),
            "hold_risk_base_any": row["n_alarm_any"] / n_base}
        for name, value in expected.items():
            l12._match(f"HOLD {' '.join(key)} {name}", row[name], value)
        risks[key] = {name: row[name] for name in b03.RISK}
    return sealed, risks


def prepare(source_csv, checkpoint_dir, cache_root, seal, hold_table, hold_sha256, *, device):
    """Verified Setup; it draws no ALT row, and loads the views after all other checks."""
    check_cases()
    sealed, risks = read_anchor(seal, hold_table, hold_sha256)
    fits, source = b03.refit(cache_root, sealed), make_source()
    views = l24.load_views(source_csv, checkpoint_dir, device=device)
    l12._match("init_id", views[JEPA].fields["init_id"], b01.UNIT.init_id)
    shared, identities = b01._lineage(views, source.world)
    found = b03._plain({"source": shared, "views": {
        arm: {"array": f"{arm}.npy", **fields} for arm, fields in identities.items()}})
    for part, value in found.items():
        l12._match(f"loaded {part}", value, sealed.body["lineage"][part])
    digest = risk._json_sha256(design())
    return Setup(sealed, risks, hold_sha256, fits, views, source, digest)


def label(cell):
    """Name of one (case, stratum) cell in messages and staged files."""
    return f"{cell[0].name}-{cell[1]}"


def draw_base(source, cell, base):
    """(null twin (375, 64), observed rows (2, 375, 64)) of one base in one cell.

    The rows are checked against the B03 pair of this base: shift, support, offset and signs.
    """
    (world, target, shift), (case, stratum), changed = source, cell, cell[0].changed
    null, historical = d0.sample_pair(world, target, replicate=base)
    path = null.copy()
    path[changed] += shift
    twin, rows = (r0.apply_stratum(one[None], stratum, world.nonlinear)[0]
                  for one in (null, path))
    observed, shared = np.stack([sign * rows for sign in b01.SIGNS]), changed.copy()
    shared[:ONSET] = False
    checks = {
        "B03 shift": np.array_equal(path[shared], historical[shared]),
        "support": np.array_equal((rows != twin).any(axis=1), changed),
        "shift after the stratum": np.array_equal(rows[changed], twin[changed] + shift),
        "reflection": np.array_equal(observed[1], -observed[0])}
    failed = [name for name, valid in checks.items() if not valid]
    l12._match(f"{label((case, stratum))} base {base} failed checks", failed, [])
    return null, observed


def encode_cell(setup, key, cell):
    """({view: (base, sign, tick, dim) codes}, digests) of one cell, in the batches of B01.

    Every cell sends the same row of a base at the same place of the same batch.
    """
    paths = key.n_base, len(b01.SIGNS)
    codes = {arm: np.empty((*paths, TICKS, b01.WIDTH)) for arm in setup.views}
    streams = {
        "innovation_sha256": b01._stream_digest((key.n_base, TICKS, OBS_DIM)),
        "prefix_sha256": b01._stream_digest((*paths, PREFIX, OBS_DIM)),
        "input_sha256": b01._stream_digest((*paths, TICKS, OBS_DIM))}

    def blocks():
        """Observed rows of every base in order, with all three streams digested."""
        for base in range(key.first, key.first + key.n_base):
            null, rows = draw_base(setup.source, cell, base)
            for stream, part in zip(streams.values(), (null, rows[:, :PREFIX], rows)):
                stream.update(part.tobytes())
            yield rows.reshape(-1, OBS_DIM)

    done = 0
    for rows, kept in b01.encode_batches(blocks()):
        for arm, view in setup.views.items():
            codes[arm].reshape(-1, b01.WIDTH)[done:done + kept] = view(rows)[:kept]
        done += kept
    l12._match(f"{label(cell)} encoded rows", done, math.prod(paths) * TICKS)
    return codes, {
        **{name: stream.hexdigest() for name, stream in streams.items()},
        "codes_sha256": {arm: array_sha256(array) for arm, array in codes.items()},
        "prefix_codes_sha256": {
            arm: array_sha256(array[:, :, :PREFIX]) for arm, array in codes.items()}}


def _first_hits(cuts, view, detector, scores):
    """(paths,) one-based first strict exceedances of the sealed cutoff of one arm."""
    return monitor.first_alarms(scores, cuts[view, detector, ALPHA])


def identity(setup, key, cell):
    """Fields of one cell record that are fixed before its rows are drawn."""
    return b03._plain({
        "schema": CELL_SCHEMA, "design_sha256": setup.design_sha256,
        "hold_csv_sha256": setup.hold_sha256, "case": cell[0].name, "condition": cell[1],
        "role": key.role, "base_range": [key.first, key.first + key.n_base],
        "target_sha256": risk._json_sha256(asdict(setup.source.target))})


def make_record(setup, key, cell, encoded, code_commit):
    """Local record of one encoded cell: identity, digests and first hits, no row or score."""
    (codes, digests), hits = encoded, {}
    for view, array in codes.items():
        read = partial(_first_hits, setup.sealed.cuts, view)
        found = b03.scan(setup.fits[view], array, read)
        hits[view] = {detector: values.tolist() for detector, values in found.items()}
    return b03._plain({**identity(setup, key, cell), "code_commit": code_commit, **digests,
                       "hits": hits})


def check_record(setup, key, cell, record):
    """{(view, detector): (base, sign) first hits} of a record of exactly this cell."""
    for name, value in identity(setup, key, cell).items():
        l12._match(f"{label(cell)} {name}", record.get(name), value)
    found = {}
    for view, detector in product(b03.VIEWS, b03.DETECTORS):
        hits = np.array(record["hits"][view][detector], dtype=np.int64)
        l12._match(f"{label(cell)} hit shape", hits.shape, (key.n_base, len(b01.SIGNS)))
        found[view, detector] = monitor._checked_hits(hits.ravel(), TICKS).reshape(hits.shape)
    return found


def same_rows(left, right):
    """(375,) mask of the ticks at which two cells observe identical rows of every base."""
    same = left[0].changed == right[0].changed
    if left[1] != right[1]:
        same[ONSET:] = False
    return same


def check_members(setup, key, records):
    """First hits of the twelve cells in order, if they share innovations and chronology.

    Two cells must have equal hits up to their first different row, as every score is causal.
    """
    l12._match("number of cells", len(records), len(CELLS))
    members = []
    for cell, record in zip(CELLS, records):
        members.append(check_record(setup, key, cell, record))
        for name in DIGESTS:
            l12._match(f"{label(cell)} {name}", record.get(name), records[0].get(name))
    for (left, first), (right, second) in combinations(zip(CELLS, members), 2):
        lead = monitor._leading(same_rows(left, right))
        for arm in first:
            early = [np.where((hits > 0) & (hits <= lead), hits, NO_ALARM)
                     for hits in (first[arm], second[arm])]
            l12._match(f"{label(left)} and {label(right)} {' '.join(arm)} equal early hits",
                       np.array_equal(*early), True)
    return members


def collect(setup, key, cells, code_commit, stage_dir=None):
    """Records of the given cells; staged ones are verified first and never recomputed."""
    records, files = {}, {}
    if stage_dir is not None:
        stage_dir.mkdir(mode=0o700, exist_ok=True)
        (stage_dir / ".gitignore").write_text("*\n")
        files = {cell: stage_dir / f"{label(cell)}.json" for cell in cells}
    for cell, file in files.items():
        if file.exists():
            record = json.loads(file.read_text())
            digest = record.pop("record_sha256", None)
            l12._match(f"{file.name} record_sha256", risk._json_sha256(record), digest)
            check_record(setup, key, cell, record)
            records[cell] = record
    for cell in cells:
        started, state = time.perf_counter(), "REUSED" if cell in records else "NEW"
        if cell not in records:
            encoded = encode_cell(setup, key, cell)
            record = records[cell] = make_record(setup, key, cell, encoded, code_commit)
            if cell in files:
                b03.write_seal({**record, "record_sha256": risk._json_sha256(record)},
                               files[cell])
        print(f"{label(cell)} {state} seconds={time.perf_counter() - started:.1f}", flush=True)
    return [records[cell] for cell in cells]


def outcomes(case, hits):
    """PARTS masks and the capped loss of first hits, with onset and offset of one case."""
    delay = hits - case.first + 1.0
    capped = (delay >= 1.0) & (delay <= LOSS_CAP)
    return {"prealarm": (hits > 0) & (hits < case.first),
            "before_offset": (hits >= case.first) & (hits <= case.last),
            "late": hits > case.last, "missed": hits == NO_ALARM, "invalid": hits == INVALID,
            "cap125_hit": capped, "loss": np.where(capped, delay, float(LOSS_CAP))}


def base_values(case, hits):
    """{metric: (base,) values} with the signs averaged, NaN for a base with an invalid path."""
    found = outcomes(case, hits)
    return {metric: np.where(found["invalid"], np.nan, found[part]).mean(axis=1)
            for metric, (part, _) in METRICS.items()}


def arm_fields(case, hits):
    """Counts by sign, base-level means with their intervals, and the delay of useful hits."""
    found, zeros = outcomes(case, hits), np.zeros(len(hits))
    fields = {f"n_{part}_{side}": int(found[part][:, column].sum())
              for part in PARTS for column, side in enumerate(b03.SIDES)}
    for metric, values in base_values(case, hits).items():
        name, measured = METRICS[metric][1], b03.contrast(metric, values, zeros)
        fields[name] = measured.get("delta")
        fields.update({f"{name}_{end}": measured.get(end) for end in ("se", "lo95", "hi95")})
    useful, withheld = found["before_offset"].sum(axis=1), found["invalid"].any()
    timed = useful > 0
    fields["n_delay_base"] = int(timed.sum())
    if timed.any() and not withheld:
        delay = np.where(found["before_offset"], hits - case.first + 1.0, 0.0).sum(axis=1)
        fields["mean_delay"] = float((delay[timed] / useful[timed]).mean())
    return {**fields, "status": risk.WITHHELD if withheld else COMPLETE}


def side(setup, view, detector, stratum):
    """SIDE fields of one detector at its sealed cutoff, with its reused HOLD risks."""
    cut = setup.sealed.cuts[view, detector, ALPHA]
    return {"detector": detector, "windows": " ".join(map(str, b03.WINDOWS[detector])),
            "boundary": cut.boundary, "stratum_boundary": cut.stratum_boundaries[stratum],
            **setup.risks[view, detector, stratum]}


def build_table(setup, key, records, members):
    """Every ARM row, then every CONTRAST row, of the twelve cells; no row is filtered."""
    body, cut = setup.sealed.body, setup.sealed.cuts[JEPA, MEAN_BANK, ALPHA]
    names = ("condition", "target_sha256", "code_commit", "innovation_sha256",
             "prefix_sha256", "input_sha256")
    shared = {
        "schema": SCHEMA, "scope": l24.INTERFACE["scope"], "design": DESIGN, "stage": key.role,
        "design_sha256": setup.design_sha256, "seal_sha256": setup.sealed.sha256,
        "hold_csv_sha256": setup.hold_sha256, "ia_commit": body["design"]["ia_commit"],
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, "ticks": TICKS,
        "first_score_tick": monitor.FIRST_TICK, "nuisance_first_tick": ONSET + 1,
        "loss_cap": LOSS_CAP, "sign_axis": b03.SIGN_AXIS, "clock_restart": "NONE",
        "event_times_used_by": "OUTCOME_SCORING_ONLY", "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED, "alpha": ALPHA, "rank_level": cut.rank_level,
        "n_cal": cut.n_base, "hold_risk_origin": REUSED,
        "hold_n_base": b03.COHORTS[b03.PAIRS[HOLD][0]].key.n_base, "role": key.role,
        "target": MEAN, "kl_alt_null": b01.KL, "first_replicate": key.first,
        "n_base": key.n_base, "prefix_ticks": PREFIX}
    arms, contrasts = [], []
    for (case, stratum), record, hits in zip(CELLS, records, members):
        place = {**shared, "case": case.name, "target_first_tick": case.first,
                 "target_last_tick": case.last, "n_changed": case.n_changed,
                 "loss_last_tick": case.first + LOSS_CAP - 1,
                 **{name: record[name] for name in names}}
        for view in b03.VIEWS:
            place.update(
                view=view, state_sha256=body["lineage"]["views"][view]["state_sha256"],
                transform_sha256=body["transforms"][view]["transform_sha256"],
                codes_sha256=record["codes_sha256"][view])
            sides = {arm: side(setup, view, arm, stratum) for arm in b03.DETECTORS}
            values = {arm: base_values(case, hits[view, arm]) for arm in b03.DETECTORS}
            reference = {f"reference_{name}": value for name, value in sides[MEAN_BANK].items()}
            arms.extend({**place, "record": r0.ARM, **sides[arm],
                         **arm_fields(case, hits[view, arm])} for arm in b03.DETECTORS)
            contrasts.extend(
                {**place, "record": r0.CONTRAST, "metric": metric, **sides[arm], **reference,
                 **b03.contrast(metric, values[arm][metric], values[MEAN_BANK][metric])}
                for arm, metric in product(PAGE, METRICS))
    return pd.DataFrame([*arms, *contrasts], columns=list(COLUMNS))


def smoke(setup, code_commit):
    """Check table of all cells at the smoke keys; outcomes are built, checked and dropped."""
    key, records, rows, kept = KEYS[SMOKE], [], [], {}
    start = monitor.FIRST_TICK - 1
    for cell in CELLS:
        started, encoded = time.perf_counter(), encode_cell(setup, key, cell)
        records.append(make_record(setup, key, cell, encoded, code_commit))
        same = same_rows(CELLS[0], cell)
        lead = monitor._leading(same)
        for view, detector in product(b03.VIEWS, b03.DETECTORS):
            codes, fit = encoded[0][view], setup.fits[view]
            scores = b03.score(detector, fit, b03.map_paths(fit, codes))
            first_codes, first_scores = kept.setdefault((view, detector), (codes, scores))
            checks = {
                "finite": bool(np.isfinite(scores[:, start:]).all()),
                "silent_before_first_score": not (scores[:, :start] > 0.0).any(),
                "same_rows_same_codes": np.array_equal(
                    codes[:, :, same], first_codes[:, :, same]),
                "causal_prefix": np.array_equal(
                    scores[:, :lead], first_scores[:, :lead], equal_nan=True)}
            l12._match(f"{label(cell)} {view} {detector} checks", checks,
                       dict.fromkeys(checks, True))
            rows.append({
                "schema": SCHEMA, "stage": "SMOKE_ONLY", "design_sha256": setup.design_sha256,
                "seal_sha256": setup.sealed.sha256, "hold_csv_sha256": setup.hold_sha256,
                "case": cell[0].name, "target_first_tick": cell[0].first,
                "target_last_tick": cell[0].last, "condition": cell[1], "view": view,
                "detector": detector, "role": key.role, "first_replicate": key.first,
                "n_base": key.n_base, "code_commit": code_commit, "same_ticks": int(same.sum()),
                "prefix_ticks": lead, **checks, "status": l24.PASS})
        print(f"{label(cell)} smoke seconds={time.perf_counter() - started:.1f}", flush=True)
    table = build_table(setup, key, records, check_members(setup, key, records))
    per_view = len(b03.DETECTORS) + len(PAGE) * len(METRICS)
    l12._match("smoke table rows", len(table), len(CELLS) * len(b03.VIEWS) * per_view)
    return pd.DataFrame(rows)


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B15 bounded episode duration and onset cost")
    stages = parser.add_subparsers(dest="stage", required=True)
    paths = {
        "--source-csv": "original L05 table", "--checkpoint-dir": "private L13 directory",
        "--cache-root": "local directory that holds the B01 norm cohort",
        "--seal": "published B03 seal", "--hold-table": "published B03 HOLD table"}
    for stage in (SMOKE, FULL):
        options = stages.add_parser(stage)
        options.set_defaults(stage_dir=None, cell=None)
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
        options.add_argument("--hold-sha256", required=True,
                             help="hold_csv_sha256 of the published B03 ALT table")
        options.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
        options.add_argument("--output", type=Path, help="new aggregate CSV path")
        if stage == FULL:
            options.add_argument("--stage-dir", type=Path, help="private directory of cells")
            options.add_argument("--cell", nargs=2, metavar=("CASE", "CONDITION"),
                                 help="stage this cell alone")
    args, started = parser.parse_args(argv), time.perf_counter()
    cells = [cell for cell in CELLS if args.cell in (None, [cell[0].name, cell[1]])]
    if not cells:
        parser.error(f"undeclared cell {args.cell}")
    if args.cell is None and args.output is None:
        parser.error("--output is required")
    if args.cell is not None and (args.stage_dir is None or args.output is not None):
        parser.error("--cell needs --stage-dir and takes no --output")
    if args.output is not None:
        e0._check_new(args.output)
    setup = prepare(args.source_csv, args.checkpoint_dir, args.cache_root, args.seal,
                    args.hold_table, args.hold_sha256, device=args.device)
    if args.stage == SMOKE:
        table = smoke(setup, args.code_commit)
    else:
        key = KEYS[FULL]
        records = collect(setup, key, cells, args.code_commit, args.stage_dir)
        if args.cell is None:
            members = check_members(setup, key, records)
            table = build_table(setup, key, records, members)
    if args.output is not None:
        digest = e0.publish(table, args.output)
        print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
