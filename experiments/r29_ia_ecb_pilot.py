"""R29 ECB pre-2020 pilot: frozen TRAIN PCA arms of the LR-JS monitor on common TARGET-session returns.

Command:
  python -m experiments.r29_ia_ecb_pilot --input ARCHIVE --protocol PROTOCOL --output OUTPUT
Order: verify pins, parse, select on TRAIN, report exposure, fit on TRAIN, check DEV, seed NORM, archive CAL cutoffs,
then replay HOLD and SENSITIVITY. Outputs hold aggregates, fixed identifiers and digests only.
Exit codes: 0 calibrated with final roles scored or absent, 2 unusable output, 3 infeasible pilot, 4 failed closed.
"""
import os

for _var, _value in dict(
        OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_CBWR="COMPATIBLE").items():
    os.environ[_var] = _value

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import sys
import time
import zlib
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from jepadrift.monitors.bridge_scores import SCORE_START, lr_js_scores
from jepadrift.stats.covariance import eigh_desc

ARCHIVE_SHA256 = "b5d17f9c2054527565b99161bd77c00f5b848cec08b141a6b0eaf73ad588607a"
PROTOCOL_SHA256 = "0462dd6a2b52480d8dae8a155ebf92084065e0c377e63d4b1e17911d4ea9937a"
SCHEMA = "R29_ECB_PRE2020_PILOT_RESULT_V1"
ROLES = ("TRAIN", "DEV", "NORM", "CAL", "HOLD", "SENSITIVITY")
OUTPUTS = ("EXPOSURE", "CALIBRATION", "REPLAY", "SENSITIVITY")
SOURCE_WINDOW = (date(1999, 1, 1), date(2019, 12, 31))
FIELDS = dict(
    currency=("currency",), day=("time_period", "date"), level=("obs_value", "value", "level"),
    status=("obs_status", "status"))
ABSENT, VALID, HOLIDAY, OTHER = range(4)
HORIZON, DIAGNOSTIC_HORIZON = 180, 375
WIDTHS, MAX_CONDITION = (8, 20), 10000.0
MIN_RETURN_STD, MIN_COVERAGE_PERCENT = 1e-7, 99
RMS_MEMORY, RMS_FLOOR = 32, 1e-8
ONSET, LAST_SHIFT, EPISODE, SHIFT_SCALE = 81, 144, 64, 0.5
ORIENTATIONS = dict(PLUS=1.0, MINUS=-1.0)
SUPPORTED, NOT_REACHED, NO_EPOCH = "SUPPORTED", "NOT_REACHED", "NO_ELIGIBLE_180_SESSION_EPOCH"
PCA8, PCA20, FULL, LAGGED = "PCA8_DIAGONAL", "PCA20_DIAGONAL", "PCA_CHOSEN_FULL", "PCA_CHOSEN_DIAGONAL_LAGGED_RMS"
COMPLETE, PARTIAL = "COMPLETE", "CALIBRATED_WITH_ABSENT_FINAL_ROLES"
INFEASIBLE, FAILED = "STOPPED_INFEASIBLE", "FAILED_CLOSED"


class Refusal(Exception):
    """Fail-closed stop carrying one fixed reason identifier and never any input content."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class Infeasible(Refusal):
    """Declared feasibility stop of the pilot; its aggregate diagnostics are already in the ledger."""


@dataclass(frozen=True, eq=False, repr=False)
class Panel:
    """Private levels and status masks, open sessions by frozen codes, with aggregate row counts."""
    sessions: tuple
    codes: tuple
    levels: np.ndarray
    state: np.ndarray
    counts: dict


@dataclass(frozen=True)
class Span:
    """Session positions of one role: calendar start, usable start after the embargo, and stop."""
    first: int
    start: int
    stop: int


@dataclass(frozen=True, eq=False, repr=False)
class Fit:
    """Frozen TRAIN centre, signed loadings and standard deviations by decreasing variance."""
    centre: np.ndarray
    loadings: np.ndarray
    deviations: np.ndarray


@dataclass(frozen=True)
class Arm:
    """One registered scoring arm of the pinned LR-JS kernel."""
    name: str
    width: int
    metric: str
    lagged: bool


class Ledger:
    """Stage order, aggregate diagnostics and output digests of one run."""

    def __init__(self, output, provenance):
        self.output, self.provenance = output, provenance
        self.stages, self.files, self.diagnostics = [], {}, {}
        self.roles = dict.fromkeys(("HOLD", "SENSITIVITY"), NOT_REACHED)
        self.arms = dict.fromkeys((PCA8, PCA20, FULL, LAGGED), NOT_REACHED)

    def close(self, state):
        """Set the state of the current stage, if any."""
        if self.stages:
            self.stages[-1]["state"] = state

    def enter(self, phase):
        """Close the current stage as done and start the next one."""
        self.close("DONE")
        self.stages.append(dict(phase=phase, state="STARTED"))

    def save(self, name, payload):
        """Write one aggregate JSON file atomically and record its SHA-256."""
        record = dict(schema=SCHEMA, provenance=self.provenance, **payload)
        data = (json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
        partial = self.output / f"{name}.partial"
        with open(partial, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(partial, self.output / f"{name}.json")
        self.files[f"{name}.json"] = hashlib.sha256(data).hexdigest()


def easter_sunday(year):
    """Gregorian Easter Sunday of one year."""
    golden, century, rest = year % 19, year // 100, year % 100
    epact = (19 * golden + century - century // 4 - (century - (century + 8) // 25 + 1) // 3 + 15) % 30
    offset = (32 + 2 * (century % 4) + 2 * (rest // 4) - epact - rest % 4) % 7
    shift = (golden + 11 * epact + 22 * offset) // 451
    month, day = divmod(epact + offset - 7 * shift + 114, 31)
    return date(year, month, day + 1)


def is_open(day):
    """Whether a date is a TARGET operating weekday under the frozen holiday convention."""
    easter = easter_sunday(day.year)
    closed = (easter - timedelta(days=2), easter + timedelta(days=1))
    fixed = ((1, 1), (5, 1), (12, 25), (12, 26))
    return day.weekday() < 5 and day not in closed and (day.month, day.day) not in fixed


def open_sessions(start, stop):
    """Ordered open dates of a half-open interval."""
    days = (start + timedelta(days=offset) for offset in range((stop - start).days))
    return tuple(day for day in days if is_open(day))


def normalized_date(text):
    """Date of one canonical YYYY-MM-DD field inside the source window."""
    try:
        day = date.fromisoformat(text)
    except ValueError:
        raise Refusal("DATE_NOT_NORMALIZED") from None
    if day.isoformat() != text:
        raise Refusal("DATE_NOT_NORMALIZED")
    if not SOURCE_WINDOW[0] <= day <= SOURCE_WINDOW[1]:
        raise Refusal("DATE_OUTSIDE_SOURCE_WINDOW")
    return day


def classify(level, status):
    """(mask, level) of one row: only status A with a finite positive level is valid."""
    if status != "A":
        return (HOLIDAY if status == "H" else OTHER), math.nan
    try:
        value = float(level)
    except ValueError:
        return OTHER, math.nan
    return (VALID, value) if math.isfinite(value) and value > 0.0 else (OTHER, math.nan)


def used_columns(header):
    """Positions of the four used fields; a missing or ambiguous declared name refuses the archive."""
    names = [name.strip().lower() for name in header]
    found = {field: [i for i, name in enumerate(names) if name in known] for field, known in FIELDS.items()}
    if any(len(hits) != 1 for hits in found.values()):
        raise Refusal("HEADER_MISMATCH")
    return {field: hits[0] for field, hits in found.items()}


def read_panel(archive, codes, start, stop):
    """Panel of the frozen codes on open sessions; every other row is validated by key and only counted."""
    try:
        text = gzip.decompress(archive).decode("utf-8-sig")
        header, *rows = csv.reader(io.StringIO(text, newline=""))
    except (OSError, EOFError, ValueError, zlib.error, csv.Error):
        raise Refusal("ARCHIVE_UNREADABLE") from None
    at, sessions = used_columns(header), open_sessions(start, stop)
    row_of = {day: i for i, day in enumerate(sessions)}
    column_of = {code: j for j, code in enumerate(codes)}
    levels = np.full((len(sessions), len(codes)), np.nan)
    state = np.full(levels.shape, ABSENT, dtype=np.int8)
    seen, counts = set(), dict(
        rows=len(rows), outside_universe=0, outside_analysis_window=0, on_closed_days=0, on_open_sessions=0)
    for row in rows:
        if len(row) != len(header):
            raise Refusal("ROW_WIDTH_MISMATCH")
        key = row[at["currency"]], normalized_date(row[at["day"]])
        if key in seen:
            raise Refusal("DUPLICATE_KEY")
        seen.add(key)
        code, day = key
        if code not in column_of:
            counts["outside_universe"] += 1
        elif not start <= day < stop:
            counts["outside_analysis_window"] += 1
        elif day not in row_of:
            counts["on_closed_days"] += 1
        else:
            cell = row_of[day], column_of[code]
            state[cell], levels[cell] = classify(row[at["level"]], row[at["status"]])
            counts["on_open_sessions"] += 1
    return Panel(sessions, tuple(codes), levels, state, counts)


def role_spans(sessions, roles):
    """{role: Span} with the embargo taken from the first open sessions of each embargoed role."""
    spans = {}
    for role in ROLES:
        first, stop = (bisect_left(sessions, date.fromisoformat(edge)) for edge in roles[role])
        embargo = roles["embargo_open_sessions"] if role in roles["embargo_roles"] else 0
        spans[role] = Span(first, min(first + embargo, stop), stop)
    return spans


def select_universe(panel, train):
    """TRAIN-only column positions in frozen order and the attrition reason of every refused code."""
    kept, refused = [], {}
    valid = panel.state[train.start:train.stop] == VALID
    returns = np.diff(np.log(panel.levels[train.start:train.stop]), axis=0)
    for column, code in enumerate(panel.codes):
        usable = returns[np.isfinite(returns[:, column]), column]
        if 100 * int(valid[:, column].sum()) < MIN_COVERAGE_PERCENT * len(valid):
            refused[code] = "TRAIN_COVERAGE_BELOW_99_PERCENT"
        elif usable.size < 2 or usable.std(ddof=1) < MIN_RETURN_STD:
            refused[code] = "TRAIN_RETURN_STD_BELOW_MINIMUM"
        else:
            kept.append(column)
    return kept, refused


def true_runs(mask):
    """Half-open (start, stop) runs of true values in a one-dimensional mask."""
    edges = np.flatnonzero(np.diff(np.concatenate([[0], np.asarray(mask, dtype=np.int8), [0]])))
    return [(int(start), int(stop)) for start, stop in edges.reshape(-1, 2)]


def common_sessions(panel, columns, span):
    """Mask of usable sessions on which every selected currency is valid."""
    return (panel.state[span.start:span.stop][:, columns] == VALID).all(axis=1)


def eligible_runs(common):
    """Runs of eligible intervals, interval i joining usable sessions i and i + 1."""
    return true_runs(common[:-1] & common[1:])


def epoch_starts(runs, horizon):
    """First intervals of consecutive disjoint epochs, restarted at the beginning of every run."""
    return [start for first, stop in runs for start in range(first, stop - horizon + 1, horizon)]


def exposure_row(panel, columns, span):
    """Aggregate exposure of one role: sessions, refusals by cause, intervals and both epoch capacities."""
    state, common = panel.state[span.start:span.stop][:, columns], common_sessions(panel, columns, span)
    runs, intervals = eligible_runs(common), max(0, len(common) - 1)
    eligible = sum(stop - start for start, stop in runs)
    causes = dict(absent=ABSENT, h=HOLIDAY, other_invalid=OTHER)
    refused = {name: int((state == mark).any(axis=1).sum()) for name, mark in causes.items()}
    capacity = {}
    for horizon in (HORIZON, DIAGNOSTIC_HORIZON):
        epochs = len(epoch_starts(runs, horizon))
        capacity[str(horizon)] = dict(
            epochs=epochs, epoch_intervals=epochs * horizon, discarded_tail_intervals=eligible - epochs * horizon,
            runs_with_discarded_tail=sum((stop - start) % horizon > 0 for start, stop in runs),
            use="PRIMARY" if horizon == HORIZON else "DIAGNOSTIC_ONLY")
    return dict(
        open_sessions=span.stop - span.first, embargoed_sessions=span.start - span.first, usable_sessions=len(common),
        refused_sessions=int((~common).sum()), refused_sessions_by_cause=refused,
        candidate_intervals=intervals, eligible_intervals=eligible, refused_intervals=intervals - eligible,
        eligible_runs=len(runs), capacity=capacity)


def role_returns(panel, columns, span):
    """(returns, runs) of one role on common dates; refused intervals stay outside every run."""
    returns = np.diff(np.log(panel.levels[span.start:span.stop][:, columns]), axis=0)
    return returns, eligible_runs(common_sessions(panel, columns, span))


def common_rows(returns, runs):
    """(n, d) returns of every eligible interval."""
    return np.concatenate([returns[:0], *(returns[start:stop] for start, stop in runs)])


def epoch_panels(returns, runs):
    """(epochs, 180, d) returns of the disjoint primary epochs; at least one epoch must exist."""
    return np.stack([returns[start:start + HORIZON] for start in epoch_starts(runs, HORIZON)])


def fit_train(rows):
    """(fit, diagnostics) of the TRAIN sample covariance; the fit is None when PCA8 is not supported."""
    count, dimension = rows.shape
    minimum = max(128, 10 * dimension)
    diagnostics = dict(common_returns=count, minimum_common_returns=minimum, selected_dimension=dimension)
    if count < minimum:
        return None, dict(diagnostics, reason="TRAIN_COMMON_RETURNS_BELOW_MINIMUM")
    centre = rows.mean(axis=0)
    covariance = (rows - centre).T @ (rows - centre) / (count - 1)
    if not np.isfinite(covariance).all():
        return None, dict(diagnostics, reason="TRAIN_COVARIANCE_NONFINITE")
    variances, loadings = eigh_desc(covariance)
    support, condition = {}, {}
    for width in WIDTHS:
        name = f"PCA{width}"
        condition[name], support[name] = None, SUPPORTED
        if dimension < width:
            support[name] = "SELECTED_CURRENCIES_BELOW_WIDTH"
        elif variances[width - 1] <= 0.0:
            support[name] = "NONPOSITIVE_RETAINED_EIGENVALUE"
        else:
            condition[name] = float(variances[0] / variances[width - 1])
            if condition[name] > MAX_CONDITION:
                support[name] = "CONDITION_ABOVE_LIMIT"
    diagnostics.update(support=support, condition=condition)
    if support["PCA8"] != SUPPORTED:
        return None, dict(diagnostics, reason=f"PCA8_{support['PCA8']}")
    fit = Fit(centre, loadings, np.sqrt(np.maximum(variances, 0.0)))
    return fit, dict(diagnostics, reason=SUPPORTED)


def declared_arms(support):
    """Registered arms in fixed order at the width chosen by TRAIN support alone."""
    chosen = 20 if support["PCA20"] == SUPPORTED else 8
    arms = [Arm(PCA8, 8, "diagonal", False)]
    if chosen == 20:
        arms.append(Arm(PCA20, 20, "diagonal", False))
    return (*arms, Arm(FULL, chosen, "full", False), Arm(LAGGED, chosen, "diagonal", True))


def standardize(fit, width, returns):
    """Leading projected coordinates over their TRAIN standard deviations."""
    return (returns - fit.centre) @ fit.loadings[:, :width] / fit.deviations[:width]


def norm_seed(fit, width, rows):
    """Coordinatewise NORM mean squares after the TRAIN map, or None below 32 common returns."""
    if len(rows) < RMS_MEMORY:
        return None
    return np.mean(standardize(fit, width, rows) ** 2, axis=0)


def lagged_rms(rows, seed):
    """Epoch rows over the RMS of their 32 strictly previous ticks, seeded afresh in every epoch."""
    prefix = np.broadcast_to(seed, (len(rows), RMS_MEMORY, rows.shape[2]))
    history = np.concatenate([prefix, rows[:, :-1] ** 2], axis=1)
    means = np.lib.stride_tricks.sliding_window_view(history, RMS_MEMORY, axis=1).mean(axis=-1)
    return rows / np.sqrt(np.maximum(means, RMS_FLOOR))


def score_arm(fit, arm, returns, seed):
    """(epochs, ticks) causal scores reset at every epoch, with minus infinity before tick 65."""
    rows = standardize(fit, arm.width, returns)
    if arm.lagged:
        rows = lagged_rms(rows, seed)
    try:
        scores, valid = lr_js_scores(rows, centre=np.zeros(arm.width), scale=np.ones(arm.width), metric=arm.metric)
    except ValueError:
        raise Refusal("SCORES_NOT_FINITE") from None
    return np.where(valid, scores, -np.inf)


def first_hits(scores, cutoff):
    """One-based tick of the first score strictly above the cutoff in each epoch, zero where there is none."""
    above = scores > cutoff
    return np.where(above.any(axis=1), above.argmax(axis=1) + 1, 0)


def cost_row(begun, epochs):
    """Elapsed scoring seconds and scored exposure of one arm."""
    return dict(seconds=time.perf_counter() - begun, scored_epochs=epochs, processed_ticks=epochs * HORIZON)


def replay_row(scores, cutoff):
    """Descriptive burden of one arm: one first alarm per epoch, above-cutoff sessions and crossing runs."""
    above, hits = scores > cutoff, first_hits(scores, cutoff)
    lengths = [stop - start for epoch in above for start, stop in true_runs(epoch)]
    sessions = len(scores) * (HORIZON - SCORE_START + 1)
    return dict(
        epochs=len(scores), scored_sessions=sessions, first_alarm_ticks=[int(hit) or None for hit in hits],
        epochs_alarmed=int((hits > 0).sum()), above_cutoff_sessions=int(above.sum()),
        above_cutoff_share=float(above.sum() / sessions), crossing_runs=len(lengths),
        longest_crossing_run=max(lengths, default=0), mean_crossing_run=float(np.mean(lengths)) if lengths else None)


def hold_tables(fit, arms, cutoffs, seed, returns):
    """Unchanged chronological replay of every available arm with its cost."""
    table, cost = {}, {}
    for arm in arms:
        begun = time.perf_counter()
        scores = score_arm(fit, arm, returns, seed)
        cost[arm.name] = cost_row(begun, len(returns))
        table[arm.name] = replay_row(scores, cutoffs[arm.name])
    return dict(arms=table, cost=cost)


def partition(hits):
    """First-hit masks and 64-capped loss; only a first hit on ticks 81..144 earns its delay."""
    masks = dict(
        prealarm=(hits > 0) & (hits < ONSET), useful=(hits >= ONSET) & (hits <= LAST_SHIFT),
        late=hits > LAST_SHIFT, miss=hits == 0)
    return masks, np.where(masks["useful"], hits - ONSET + 1, EPISODE)


def outcome_row(hits):
    """Partition counts, mean delay given a useful hit and mean capped loss over background epochs."""
    masks, loss = partition(hits)
    useful = masks["useful"]
    return dict(
        backgrounds=len(hits), **{name: int(mask.sum()) for name, mask in masks.items()},
        useful_conditional_delay=float(loss[useful].mean()) if useful.any() else None,
        mean_capped_loss=float(loss.mean()))


def contrast_row(change):
    """Descriptive paired summary with one value per background epoch."""
    return dict(
        backgrounds=len(change), mean_difference=float(np.mean(change)), larger=int((change > 0).sum()),
        smaller=int((change < 0).sum()), equal=int((change == 0).sum()))


def sensitivity_tables(fit, arms, cutoffs, seed, returns):
    """Outcomes and paired losses of unchanged and reflected injected copies of the same background epochs."""
    shift = SHIFT_SCALE * fit.deviations[0] * fit.loadings[:, 0]
    copies = dict(UNCHANGED=returns)
    for orientation, sign in ORIENTATIONS.items():
        copies[orientation] = returns.copy()
        copies[orientation][:, ONSET - 1:LAST_SHIFT] += sign * shift
    outcomes, paired, losses, cost = {}, {}, {}, {}
    for arm in arms:
        begun = time.perf_counter()
        hits = {
            name: first_hits(score_arm(fit, arm, rows, seed), cutoffs[arm.name]) for name, rows in copies.items()}
        cost[arm.name] = cost_row(begun, len(returns) * len(copies))
        outcomes[arm.name] = {name: outcome_row(ticks) for name, ticks in hits.items()}
        loss = {name: partition(ticks)[1] for name, ticks in hits.items()}
        losses[arm.name] = (loss["PLUS"] + loss["MINUS"]) / 2.0
        compared = dict({name: loss[name] for name in ORIENTATIONS}, SIGN_AVERAGED=losses[arm.name])
        paired[arm.name] = {
            f"{name}_MINUS_UNCHANGED": contrast_row(values - loss["UNCHANGED"]) for name, values in compared.items()}
    reference = PCA20 if PCA20 in losses else PCA8
    pairs = dict(
        FULL_MINUS_DIAGONAL=(FULL, reference), LAGGED_RMS_MINUS_DIAGONAL=(LAGGED, reference),
        PCA20_MINUS_PCA8=(PCA20, PCA8))
    between = {
        name: contrast_row(losses[first] - losses[second]) if first in losses else "ABSENT_ARM"
        for name, (first, second) in pairs.items()}
    return dict(
        outcomes=outcomes, paired_loss_against_unchanged=paired, paired_loss_between_arms=between, cost=cost)


def archived_cutoffs(output, digest):
    """Cutoffs read back from the archived calibration file after checking its recorded digest."""
    data = (output / "CALIBRATION.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise Refusal("CALIBRATION_ARCHIVE_CHANGED")
    return {name: row["cutoff"] for name, row in json.loads(data)["arms"].items()}


def execute(archive, protocol, ledger):
    """Run the frozen stage order and return the terminal status; final returns exist only after CAL is archived."""
    roles, universe = protocol["roles"], protocol["universe"]
    codes = [code for code in universe["documentary_candidate_codes"] if code not in universe["exclude"]]
    ledger.enter("PARSE")
    start, stop = date.fromisoformat(roles["TRAIN"][0]), date.fromisoformat(roles["SENSITIVITY"][1])
    panel = read_panel(archive, codes, start, stop)
    ledger.enter("UNIVERSE")
    spans = role_spans(panel.sessions, roles)
    columns, refused = select_universe(panel, spans["TRAIN"])
    ledger.enter("EXPOSURE")
    exposure = {role: exposure_row(panel, columns, spans[role]) for role in ROLES} if columns else {}
    ledger.save("EXPOSURE", dict(
        documentary_candidates=len(codes), documentary_exclusions=universe["exclude"],
        train_attrition=refused, selected_codes=[panel.codes[column] for column in columns],
        selected_dimension=len(columns), archive_rows=panel.counts, roles=exposure))
    if not columns:
        raise Infeasible("TRAIN_UNIVERSE_EMPTY")
    capacity = {role: row["capacity"][str(HORIZON)]["epochs"] for role, row in exposure.items()}
    ledger.diagnostics["primary_epochs"] = capacity

    def load(role):
        return role_returns(panel, columns, spans[role])

    ledger.enter("FIT")
    fit, diagnostics = fit_train(common_rows(*load("TRAIN")))
    ledger.diagnostics["fit"] = diagnostics
    if fit is None:
        raise Infeasible(diagnostics["reason"])
    arms = declared_arms(diagnostics["support"])
    ledger.arms.update({arm.name: "DECLARED" for arm in arms})
    if diagnostics["support"]["PCA20"] != SUPPORTED:
        ledger.arms[PCA20] = f"ABSENT_{diagnostics['support']['PCA20']}"
    ledger.enter("CAPACITY")
    if not capacity["CAL"]:
        raise Infeasible(f"CAL_{NO_EPOCH}")
    ledger.enter("DEV")
    ledger.diagnostics["dev"] = NO_EPOCH
    if capacity["DEV"]:
        epochs = epoch_panels(*load("DEV"))
        for arm in arms:
            score_arm(fit, arm, epochs, np.ones(arm.width))
        ledger.diagnostics["dev"] = "DECLARED_ARMS_FINITE_WITH_UNIT_RMS_SEED"
    ledger.enter("NORM")
    width = arms[-1].width
    seed = norm_seed(fit, width, common_rows(*load("NORM")))
    if seed is None:
        arms = arms[:-1]
        ledger.arms[LAGGED] = "ABSENT_NORM_COMMON_RETURNS_BELOW_32"
    ledger.enter("CAL")
    epochs, table = epoch_panels(*load("CAL")), {}
    for arm in arms:
        cutoff = float(score_arm(fit, arm, epochs, seed).max())
        table[arm.name] = dict(
            width=arm.width, metric=arm.metric, lagged_rms=arm.lagged, cutoff=cutoff,
            cal_epochs=len(epochs), exchangeability_only_rank_resolution=1.0 / (len(epochs) + 1))
        ledger.arms[arm.name] = "CALIBRATED"
    absent = {name: state for name, state in ledger.arms.items() if state.startswith("ABSENT")}
    ledger.save("CALIBRATION", dict(
        rule="SCORE STRICTLY ABOVE THE MAXIMUM OF THE DISJOINT CAL EPOCH MAXIMA; DESCRIPTIVE HISTORICAL REFERENCE",
        chosen_width=width, fit=diagnostics, arms=table, absent_arms=absent))
    cutoffs = archived_cutoffs(ledger.output, ledger.files["CALIBRATION.json"])
    final = (("HOLD", "REPLAY", hold_tables), ("SENSITIVITY", "SENSITIVITY", sensitivity_tables))
    for role, name, evaluate in final:
        ledger.enter(role)
        payload = dict(role=role, exposure=exposure[role], absent_arms=absent)
        if capacity[role]:
            epochs = epoch_panels(*load(role))
            payload.update(status="SCORED", **evaluate(fit, arms, cutoffs, seed, epochs))
        else:
            payload.update(status="ABSENT", reason=NO_EPOCH)
        ledger.save(name, payload)
        ledger.roles[role] = payload["status"]
    ledger.close("DONE")
    return COMPLETE if all(capacity[role] for role in ledger.roles) else PARTIAL


def verified_bytes(path, digest, label):
    """File content whose SHA-256 equals the frozen pin."""
    try:
        data = path.read_bytes()
    except OSError:
        raise Refusal(f"{label}_UNREADABLE") from None
    if hashlib.sha256(data).hexdigest() != digest:
        raise Refusal(f"{label}_DIGEST_MISMATCH")
    return data


def main(argv=None):
    """Command-line entry point; it prints and writes fixed identifiers and aggregates only."""
    parser = argparse.ArgumentParser(description="R29 bounded ECB EXR pre-2020 pilot.")
    for name, text in (
            ("--input", "approved long-table archive"), ("--protocol", "frozen protocol JSON"),
            ("--output", "new or empty output directory")):
        parser.add_argument(name, type=Path, required=True, help=text)
    args = parser.parse_args(argv)
    try:
        args.output.mkdir(parents=True, exist_ok=True)
        usable = not any(args.output.iterdir())
    except OSError:
        usable = False
    if not usable:
        print(FAILED, "OUTPUT", "OUTPUT_NOT_AN_EMPTY_DIRECTORY", file=sys.stderr)
        return 2
    ledger = Ledger(args.output, dict(
        attribution="Source: ECB statistics", numpy=np.__version__,
        code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
    reason, code = None, 0
    try:
        ledger.enter("VERIFY")
        protocol = json.loads(verified_bytes(args.protocol, PROTOCOL_SHA256, "PROTOCOL"))
        archive = verified_bytes(args.input, ARCHIVE_SHA256, "ARCHIVE")
        ledger.provenance.update(
            archive_sha256=ARCHIVE_SHA256, protocol_sha256=PROTOCOL_SHA256,
            manifest_sha256=protocol["manifest_sha256"], vintage=protocol["vintage"],
            limitations=protocol["comparison"]["disclosure"])
        status = execute(archive, protocol, ledger)
    except Infeasible as stop:
        status, reason, code = INFEASIBLE, stop.reason, 3
    except Refusal as stop:
        status, reason, code = FAILED, stop.reason, 4
    except Exception:
        status, reason, code = FAILED, "UNEXPECTED_FAILURE", 4
    if reason:
        ledger.close("STOPPED")
    phase = ledger.stages[-1]["phase"]
    try:
        ledger.save("STATUS", dict(
            status=status, phase=phase, reason=reason, stages=ledger.stages, diagnostics=ledger.diagnostics,
            final_roles=ledger.roles, arms=ledger.arms,
            outputs={name: ledger.files.get(f"{name}.json", "ABSENT") for name in OUTPUTS}))
    except (OSError, ValueError):
        status, reason, code = FAILED, "STATUS_NOT_WRITTEN", 4
    print(status, phase, reason or "NONE", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
