"""Focused synthetic checks of the bounded ECB pilot; no observation from the approved archive is used."""
import gzip
import hashlib
import json
from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from experiments import r29_ia_ecb_pilot as pilot

POISON = "POISON918273"
CODES = [f"C{index:02d}" for index in range(24)]
PEGGED, RETIRED = 22, 23
ROLES = dict(
    TRAIN=["2008-01-01", "2011-01-01"], DEV=["2011-01-01", "2012-01-01"], NORM=["2012-01-01", "2013-01-01"],
    CAL=["2013-01-01", "2016-01-01"], HOLD=["2016-01-01", "2018-01-01"],
    SENSITIVITY=["2018-01-01", "2020-01-01"], embargo_open_sessions=65,
    embargo_roles=["DEV", "NORM", "CAL", "HOLD", "SENSITIVITY"])
PROTOCOL = dict(
    vintage="SYNTHETIC", manifest_sha256="0" * 64, roles=ROLES,
    universe=dict(documentary_candidate_codes=CODES, exclude=dict(TRY="SYNTHETIC EXCLUSION")),
    comparison=dict(disclosure="SYNTHETIC FIXTURE"))


def make_panel(width=len(CODES)):
    """Seeded synthetic panel with one pegged code and one code retired during TRAIN."""
    sessions = pilot.open_sessions(date(2008, 1, 1), date(2020, 1, 1))
    steps = np.random.default_rng(7).normal(0.0, 0.005, (len(sessions), width))
    steps[:, PEGGED:PEGGED + 1] = 0.0
    levels = np.exp(np.cumsum(steps, axis=0))
    state = np.full(levels.shape, pilot.VALID, dtype=np.int8)
    state[200:, RETIRED:] = pilot.ABSENT
    levels[state == pilot.ABSENT] = np.nan
    return pilot.Panel(sessions, tuple(CODES[:width]), levels, state, {})


def absent_cells(panel, rows, column):
    """Copy of a panel with the given sessions of one code absent."""
    levels, state = panel.levels.copy(), panel.state.copy()
    levels[rows, column], state[rows, column] = np.nan, pilot.ABSENT
    return replace(panel, levels=levels, state=state)


def role_gaps(panel, role, step):
    """Copy of a panel whose first code is absent on regularly spaced usable sessions of one role."""
    span = pilot.role_spans(panel.sessions, ROLES)[role]
    return absent_cells(panel, slice(span.start, span.stop, step), 0)


def table(rows):
    """Compressed long table with one unused column."""
    lines = ["NOTE,CURRENCY,TIME_PERIOD,OBS_VALUE,OBS_STATUS", *rows, ""]
    return gzip.compress("\n".join(lines).encode(), compresslevel=1)


def long_rows(panel):
    """Long rows of the present cells, poisoned in the unused column."""
    return [
        f"{POISON},{code},{day},{float(panel.levels[i, j])!r},A"
        for i, day in enumerate(panel.sessions) for j, code in enumerate(panel.codes)
        if panel.state[i, j] != pilot.ABSENT]


def run(tmp_path, monkeypatch, archive, pinned=True):
    """(exit code, output directory) of the CLI on synthetic files, pinned to their own digests if requested."""
    files = dict(ARCHIVE=archive, PROTOCOL=json.dumps(PROTOCOL).encode())
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
        if pinned:
            monkeypatch.setattr(pilot, f"{name}_SHA256", hashlib.sha256(data).hexdigest())
    output = tmp_path / "output"
    code = pilot.main([
        "--input", str(tmp_path / "ARCHIVE"), "--protocol", str(tmp_path / "PROTOCOL"), "--output", str(output)])
    return code, output


def read(output, name):
    """Parsed aggregate output."""
    return json.loads((output / f"{name}.json").read_text())


def test_holiday_adjacency_differs_from_an_absent_session_on_aligned_dates():
    days = [
        date(2010, 3, 31), date(2010, 4, 1), date(2010, 4, 6), date(2010, 4, 7), date(2010, 4, 8),
        date(2010, 4, 9)]
    start, stop = date(2010, 3, 31), date(2010, 4, 10)
    assert pilot.open_sessions(start, stop) == tuple(days)
    rows = [
        f"x,{code},{day},{level ** power},A" for code, power in (("A", 1), ("B", 2)) for level, day in enumerate(days, 1)]
    rows.append("x,A,2010-04-02,,H")
    span, steps = pilot.Span(0, 0, len(days)), np.log(np.arange(2, 7) / np.arange(1, 6))
    panel = pilot.read_panel(table(rows), ("A", "B"), start, stop)
    returns, runs = pilot.role_returns(panel, [0, 1], span)
    assert runs == [(0, 5)] and panel.counts["on_closed_days"] == 1
    assert np.allclose(returns, np.column_stack([steps, 2 * steps]))
    kept = [row for row in rows if not row.startswith("x,B,2010-04-07")]
    returns, runs = pilot.role_returns(pilot.read_panel(table(kept), ("A", "B"), start, stop), [0, 1], span)
    assert runs == [(0, 2), (4, 5)]
    assert np.allclose(pilot.common_rows(returns, runs), np.column_stack([steps, 2 * steps])[[0, 1, 4]])


def test_refusal_causes_are_counted_by_session():
    state = np.full((6, 2), pilot.VALID, dtype=np.int8)
    state[1, 0], state[2, 1], state[3, 0] = pilot.ABSENT, pilot.HOLIDAY, pilot.OTHER
    panel = pilot.Panel((), ("A", "B"), np.ones((6, 2)), state, {})
    row = pilot.exposure_row(panel, [0, 1], pilot.Span(0, 0, 6))
    assert row["refused_sessions_by_cause"] == dict(absent=1, h=1, other_invalid=1)
    assert (row["refused_sessions"], row["eligible_intervals"], row["refused_intervals"]) == (3, 1, 4)
    assert pilot.classify("1.5", "H")[0] == pilot.HOLIDAY and pilot.classify("", "A")[0] == pilot.OTHER


def test_role_returns_never_cross_a_boundary_or_the_embargo():
    panel = make_panel()
    spans = pilot.role_spans(panel.sessions, ROLES)
    hold, train = spans["HOLD"], spans["TRAIN"]
    assert panel.sessions[hold.first].year == 2016 and hold.start - hold.first == 65 and train.start == train.first
    returns, runs = pilot.role_returns(panel, [0, 1], hold)
    assert runs == [(0, hold.stop - hold.start - 1)]
    outside = np.r_[0:hold.start, hold.stop:len(panel.sessions)]
    isolated = panel
    for column in (0, 1):
        isolated = absent_cells(isolated, outside, column)
    alone, alone_runs = pilot.role_returns(isolated, [0, 1], hold)
    assert np.array_equal(alone, returns) and alone_runs == runs


def test_membership_uses_train_only_and_later_attrition_refuses_exposure():
    panel = make_panel()
    spans = pilot.role_spans(panel.sessions, ROLES)
    columns, refused = pilot.select_universe(panel, spans["TRAIN"])
    assert columns == list(range(22))
    assert refused == {
        "C22": "TRAIN_RETURN_STD_BELOW_MINIMUM", "C23": "TRAIN_COVERAGE_BELOW_99_PERCENT"}
    later = absent_cells(panel, slice(spans["TRAIN"].stop, None), 3)
    assert pilot.select_universe(later, spans["TRAIN"]) == (columns, refused)
    row = pilot.exposure_row(later, columns, spans["HOLD"])
    assert row["eligible_intervals"] == 0 and row["capacity"]["180"]["epochs"] == 0
    assert row["refused_sessions_by_cause"]["absent"] == row["usable_sessions"]


def test_lagged_rms_uses_the_norm_prefix_never_the_present_and_resets():
    rows, seed = np.random.default_rng(3).normal(size=(2, 40, 3)), np.array([0.5, 1.0, 4.0])
    scaled = pilot.lagged_rms(rows, seed)
    assert np.allclose(scaled[:, 0], rows[:, 0] / np.sqrt(seed))
    assert np.allclose(scaled[:, 1], rows[:, 1] / np.sqrt((31 * seed + rows[:, 0] ** 2) / 32))
    assert np.allclose(scaled[:, 35], rows[:, 35] / np.sqrt(np.mean(rows[:, 3:35] ** 2, axis=1)))
    changed = rows.copy()
    changed[0, 20] *= 10.0
    after = pilot.lagged_rms(changed, seed)
    assert np.array_equal(after[0, :20], scaled[0, :20]) and np.allclose(after[0, 20], 10.0 * scaled[0, 20])
    assert not np.allclose(after[0, 21], scaled[0, 21])
    assert np.array_equal(after[1], scaled[1]) and np.allclose(pilot.lagged_rms(rows[1:], seed)[0], scaled[1])


def test_both_capacities_use_disjoint_windows_restarted_in_each_run():
    runs = [(0, 400), (401, 776)]
    for horizon, expected in ((180, [0, 180, 401, 581]), (375, [0, 401])):
        starts = pilot.epoch_starts(runs, horizon)
        assert starts == expected
        assert all(later - first >= horizon for first, later in zip(starts, starts[1:]))
        assert all(any(first <= start and start + horizon <= stop for first, stop in runs) for start in starts)


def test_width_support_is_decided_by_the_train_covariance():
    rows = np.random.default_rng(5).normal(size=(400, 12))
    support = pilot.fit_train(rows)[1]["support"]
    assert support == dict(PCA8=pilot.SUPPORTED, PCA20="SELECTED_CURRENCIES_BELOW_WIDTH")
    arms = pilot.declared_arms(support)
    assert [(arm.name, arm.width) for arm in arms] == [(pilot.PCA8, 8), (pilot.FULL, 8), (pilot.LAGGED, 8)]
    steep = rows * np.r_[1e3, np.ones(11)]
    fit, diagnostics = pilot.fit_train(steep)
    assert fit is None and diagnostics["reason"] == "PCA8_CONDITION_ABOVE_LIMIT"
    assert pilot.fit_train(rows[:127])[1]["reason"] == "TRAIN_COMMON_RETURNS_BELOW_MINIMUM"


def test_strict_first_hits_partition_and_paired_loss_endpoints():
    ticks = [0, 65, 80, 81, 144, 145, 180]
    scores = np.full((len(ticks), 180), -np.inf)
    scores[:, 64:] = 1.0
    for row, tick in enumerate(ticks):
        if tick:
            scores[row, tick - 1] = 2.0
    hits = pilot.first_hits(scores, 1.0)
    masks, loss = pilot.partition(hits)
    assert hits.tolist() == ticks
    assert {name: int(mask.sum()) for name, mask in masks.items()} == dict(prealarm=2, useful=2, late=2, miss=1)
    assert loss.tolist() == [64, 64, 64, 1, 64, 64, 64]
    assert pilot.outcome_row(hits)["useful_conditional_delay"] == 32.5
    row = pilot.contrast_row(loss - 64)
    assert (row["mean_difference"], row["larger"], row["smaller"], row["equal"]) == (-9.0, 0, 1, 6)


def test_cutoffs_are_archived_before_any_final_return(tmp_path, monkeypatch):
    panel, archived, original = make_panel(), {}, pilot.role_returns
    spans = pilot.role_spans(panel.sessions, ROLES)

    def watched(source, columns, span):
        role = next(name for name, known in spans.items() if known == span)
        archived[role] = (tmp_path / "output" / "CALIBRATION.json").exists()
        return original(source, columns, span)

    monkeypatch.setattr(pilot, "role_returns", watched)
    code, output = run(tmp_path, monkeypatch, table(long_rows(panel)))
    assert code == 0
    assert archived == dict(
        TRAIN=False, DEV=False, NORM=False, CAL=False, HOLD=True, SENSITIVITY=True)
    roles = read(output, "EXPOSURE")["roles"]
    assert [roles[role]["capacity"]["180"]["epochs"] for role in pilot.ROLES] == [4, 1, 1, 3, 2, 2]
    assert [roles[role]["capacity"]["375"]["epochs"] for role in pilot.ROLES] == [2, 0, 0, 1, 1, 1]
    status = read(output, "STATUS")
    assert status["status"] == pilot.COMPLETE and set(status["arms"].values()) == {"CALIBRATED"}
    for name, digest in status["outputs"].items():
        assert hashlib.sha256((output / f"{name}.json").read_bytes()).hexdigest() == digest
    for arm in read(output, "SENSITIVITY")["outcomes"].values():
        assert all(sum(row[name] for name in ("prealarm", "useful", "late", "miss")) == 2 for row in arm.values())
        assert len({row["prealarm"] for row in arm.values()}) == 1


@pytest.mark.parametrize("case, reason", [
    ("gapped_cal", "CAL_NO_ELIGIBLE_180_SESSION_EPOCH"), ("narrow", "PCA8_SELECTED_CURRENCIES_BELOW_WIDTH")])
def test_infeasible_pilots_stop_before_scoring(tmp_path, monkeypatch, case, reason):
    panel = role_gaps(make_panel(), "CAL", 100) if case == "gapped_cal" else make_panel(7)
    code, output = run(tmp_path, monkeypatch, table(long_rows(panel)))
    status = read(output, "STATUS")
    assert (code, status["status"], status["reason"]) == (3, pilot.INFEASIBLE, reason)
    assert {path.name for path in output.iterdir()} == {"EXPOSURE.json", "STATUS.json"}
    assert status["diagnostics"]["primary_epochs"]["CAL"] == (0 if case == "gapped_cal" else 3)


def test_absent_role_and_refused_rms_arm_are_explicit(tmp_path, monkeypatch):
    panel = role_gaps(role_gaps(make_panel(), "HOLD", 100), "NORM", 2)
    code, output = run(tmp_path, monkeypatch, table(long_rows(panel)))
    status = read(output, "STATUS")
    assert code == 0 and status["status"] == pilot.PARTIAL
    assert status["final_roles"] == dict(HOLD="ABSENT", SENSITIVITY="SCORED")
    assert status["arms"][pilot.LAGGED] == "ABSENT_NORM_COMMON_RETURNS_BELOW_32"
    assert read(output, "REPLAY")["status"] == "ABSENT"
    assert read(output, "SENSITIVITY")["paired_loss_between_arms"]["LAGGED_RMS_MINUS_DIAGONAL"] == "ABSENT_ARM"


def leaked(capsys, output, tokens):
    """Whether any token reached the console or an output file, as a bare boolean."""
    captured = capsys.readouterr()
    texts = [captured.out, captured.err, *(path.read_text() for path in output.iterdir())]
    return any(token in text for token in tokens for text in texts)


def test_poisoned_fields_and_native_levels_never_reach_an_output(tmp_path, monkeypatch, capsys):
    panel = make_panel()
    cell = pilot.role_spans(panel.sessions, ROLES)["HOLD"].start + 5
    native = repr(float(panel.levels[cell, 1]))
    rows = long_rows(absent_cells(panel, cell, 0))
    rows += [f"{POISON},C00,{panel.sessions[cell]},{POISON},A", f"{POISON},{POISON},2016-05-02,1.0,A"]
    code, output = run(tmp_path, monkeypatch, table(rows))
    found = leaked(capsys, output, (POISON, native))
    causes = read(output, "EXPOSURE")["roles"]["HOLD"]["refused_sessions_by_cause"]
    assert code == 0 and not found
    assert causes == dict(absent=0, h=0, other_invalid=1)


@pytest.mark.parametrize("day, phase, reason", [
    (POISON, "PARSE", "DATE_NOT_NORMALIZED"), ("2008-01-02", "UNIVERSE", "UNEXPECTED_FAILURE")],
    ids=["date", "internal"])
def test_failures_report_fixed_identifiers_only(tmp_path, monkeypatch, capsys, day, phase, reason):
    def broken(*_):
        raise RuntimeError(POISON)

    monkeypatch.setattr(pilot, "select_universe", broken)
    code, output = run(tmp_path, monkeypatch, table([f"{POISON},C00,{day},{POISON},A"]))
    found = leaked(capsys, output, (POISON,))
    status = read(output, "STATUS")
    assert not found
    assert (code, status["status"], status["phase"], status["reason"]) == (4, pilot.FAILED, phase, reason)
    assert [path.name for path in output.iterdir()] == ["STATUS.json"]


def test_unpinned_files_are_refused_before_parsing(tmp_path, monkeypatch):
    code, output = run(tmp_path, monkeypatch, table([]), pinned=False)
    status = read(output, "STATUS")
    assert (code, status["status"], status["reason"]) == (4, pilot.FAILED, "PROTOCOL_DIGEST_MISMATCH")
    assert set(status["outputs"].values()) == {"ABSENT"}
