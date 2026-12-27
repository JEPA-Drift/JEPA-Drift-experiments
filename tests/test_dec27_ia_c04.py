"""Tests of the C04 adjacent and independent-reference window response and its entry point."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_ia_c04 as c04

CONTRAST_ARMS = (c04.ADJACENT, c04.INDEPENDENT)
CASES = [(w, duration) for w in c04.WINDOWS for duration in c04.DURATIONS.values()]
COUNTS = ["count_early", "count_useful", "count_late", "count_absent"]


def _dev(n=4):
    return c04.draw("DEV", range(n))


def _run(stage, output, gate="600"):
    return c04.main(["--stage", stage, "--output", str(output), "--runtime-gate-seconds", gate])


def _track_roles(monkeypatch):
    seen, original = set(), c04.seed_sequence

    def tracked(role, base, *extra):
        seen.add(role)
        return original(role, base, *extra)

    monkeypatch.setattr(c04, "seed_sequence", tracked)
    return seen


def test_declared_clock_and_reference_budget():
    """The bridge clock, role sizes, late window-64 start and 64-row reference budget are explicit."""
    assert (c04.LENGTH, c04.SCAN_START, c04.ONSET, c04.USEFUL_LAST, c04.CAP) == (375, 65, 126, 250, 125)
    assert dict(c04.SIZES) == {"DEV": 16, "CAL": 512, "HOLD": 1024, "ALT": 128}
    clock = {(row["arm"], row["window"]): row for row in c04.clock_rows()}
    for arm in CONTRAST_ARMS:
        assert [clock[arm, w]["first_valid_day"] for w in c04.WINDOWS] == [65, 65, 128]
        assert not clock[arm, 64]["valid_at_onset"] and clock[arm, 64]["changed_rows_at_first_valid_day"] == 3
    assert [c04.labels(arm)["extra_reference_rows"] for arm in c04.ARMS] == [0, 64, 0]


@pytest.mark.parametrize("w, duration", CASES)
def test_analytic_response_matches_trajectory(w, duration):
    """Both closed-form mean contrasts equal the count formula and the scoring helpers on a noiseless episode."""
    day = np.arange(c04.first_valid_day(w), c04.LENGTH + 1)
    count = np.concatenate([np.zeros(2 * w), np.cumsum(c04.episode(duration))])
    now, lag, far = (count[day - 1 + 2 * w - shift] for shift in (0, w, 2 * w))
    expected = {c04.ADJACENT: (now - 2 * lag + far) / w, c04.INDEPENDENT: (now - lag) / w}
    trajectory = c04.mean_fixture(w, duration)
    for arm in CONTRAST_ARMS:
        np.testing.assert_allclose(c04.mean_response(arm, day, w, duration), expected[arm], atol=1e-12)
        np.testing.assert_allclose(trajectory[arm][day - 1], expected[arm], atol=1e-12)


@pytest.mark.parametrize("w, duration", CASES)
def test_landmarks_match_trajectory(w, duration):
    """Peak and final clearing days are the first maximum and the day after the last nonzero contrast."""
    for arm, path in c04.mean_fixture(w, duration).items():
        mark, size = c04.landmarks(arm, w, duration), np.abs(path)
        assert (mark["peak_day"], mark["peak_contrast"]) == (size.argmax() + 1, size.max())
        last = np.flatnonzero(size)[-1] + 1
        assert last == c04.LENGTH if math.isnan(mark["fully_cleared_day"]) else last + 1 == mark["fully_cleared_day"]


@pytest.mark.parametrize("w, peak, cleared", [(16, 141, 157), (32, 157, 189), (64, 189, 253)])
def test_persistent_onset_peak_and_clearing(w, peak, cleared):
    """The adjacent contrast peaks at one window and vanishes at two, while the reference contrast stays at one."""
    day = [125, 126, peak, cleared - 1, cleared]
    assert c04.mean_response(c04.ADJACENT, day, w, None).tolist() == [0, 1 / w, 1, 1 / w, 0]
    assert c04.mean_response(c04.INDEPENDENT, day, w, None).tolist() == [0, 1 / w, 1, 1, 1]
    mark = c04.landmarks(c04.ADJACENT, w, None)
    assert (mark["peak_day"], mark["cleared_while_shifted_day"]) == (peak, cleared)


@pytest.mark.parametrize("duration", (32, 64))
@pytest.mark.parametrize("w", c04.WINDOWS)
def test_offset_response(w, duration):
    """After the inclusive last shifted day the adjacent contrast reverses sign before its final clearing."""
    last, reach = c04.last_shifted_day(duration), min(w, duration) / w
    assert last == 125 + duration and c04.episode(duration)[[last - 1, last]].tolist() == [1, 0]
    adjacent = c04.mean_response(c04.ADJACENT, [last + w, last + 2 * w - 1, last + 2 * w], w, duration)
    independent = c04.mean_response(c04.INDEPENDENT, [last + w - 1, last + w], w, duration)
    assert adjacent.tolist() == [-reach, -1 / w, 0] and independent.tolist() == [1 / w, 0]
    mark = c04.landmarks(c04.ADJACENT, w, duration)
    assert mark["opposite_peak_day"] == last + w
    assert math.isnan(mark["cleared_while_shifted_day"]) == (2 * w > duration)


@pytest.mark.parametrize("w, duration", CASES)
def test_covariance_trace_matches_impulse_sum(w, duration):
    """The trace formula equals the summed squared impulse responses for identity and stepped variances."""
    day = np.arange(c04.first_valid_day(w), c04.LENGTH + 1)
    for variances in ((1.0,) * c04.K, c04.STEP_VARIANCES):
        trajectory = c04.trace_fixture(w, duration, variances)
        for arm in CONTRAST_ARMS:
            np.testing.assert_allclose(trajectory[arm][day - 1], c04.trace_term(arm, day, w, duration, variances))


@pytest.mark.parametrize("w", c04.WINDOWS)
def test_adjacent_score_stays_random_after_mean_clearing(w):
    """A cleared adjacent score equals its null score, keeps positive spread and keeps a covariance trace."""
    cleared = 125 + 2 * w
    assert c04.mean_response(c04.ADJACENT, cleared, w, None) == 0
    assert c04.trace_term(c04.ADJACENT, cleared, w, None) == 8
    assert c04.trace_term(c04.ADJACENT, cleared, w, None, c04.STEP_VARIANCES) == 12
    assert c04.trace_term(c04.INDEPENDENT, cleared, w, None, c04.STEP_VARIANCES) == 10
    rows, reference = _dev()
    null = c04.member_scores(rows, reference)[c04.ADJACENT, w][:, cleared - 1:]
    case = c04.member_scores(c04.signed_paths(rows, None)[:4], reference)[c04.ADJACENT, w][:, cleared - 1:]
    np.testing.assert_allclose(case, null, atol=1e-9)
    assert np.ptp(case, axis=0).min() > 0


@pytest.mark.parametrize("day", (65, 126, 200))
def test_current_and_future_rows_never_change_prior_scores(day):
    """Changing rows from one day onward leaves every earlier score bitwise unchanged in all arms."""
    rows, reference = _dev()
    changed = rows.copy()
    changed[:, day - 1:] += 3.0
    before, after = c04.arm_scores(rows, reference), c04.arm_scores(changed, reference)
    for arm in c04.ARMS:
        np.testing.assert_array_equal(before[arm][:, :day - 1], after[arm][:, :day - 1])
        assert not np.array_equal(before[arm][:, day - 1:], after[arm][:, day - 1:])


def test_reference_is_nested_and_isolated():
    """Reservoir rows beyond a window leave its member unchanged and never reach the other two arms."""
    rows, reference = _dev()
    moved = reference.copy()
    moved[:, 16:] += 1.0
    before, after = c04.member_scores(rows, reference), c04.member_scores(rows, moved)
    same = {key: np.array_equal(before[key], after[key]) for key in before}
    assert same == {(arm, w): arm == c04.ADJACENT or w == 16 for arm, w in before}
    np.testing.assert_array_equal(c04.arm_scores(rows, reference)[c04.LR_JS], c04.arm_scores(rows, moved)[c04.LR_JS])


@pytest.mark.parametrize("duration", c04.DURATIONS.values())
def test_case_and_control_validity_clocks_match(duration):
    """Shifted and null paths share per-member validity days and all scores before the onset."""
    rows, reference = _dev()
    paths, pair = c04.signed_paths(rows, duration), np.concatenate([reference, reference])
    day = np.arange(1, c04.LENGTH + 1)
    null, case = c04.member_scores(rows, reference), c04.member_scores(paths, pair)
    for arm, w in null:
        for scores in (null[arm, w], case[arm, w]):
            assert (np.isfinite(scores) == (day >= max(65, 2 * w))).all()
        for half in (case[arm, w][:4], case[arm, w][4:]):
            np.testing.assert_allclose(half[:, :125], null[arm, w][:, :125])
    for scores in c04.arm_scores(paths, pair).values():
        assert (np.isfinite(scores) == (day >= 65)).all()


def test_streams_and_signed_backgrounds():
    """Role, base and reference keys give distinct seeds, and both signs share one unshifted background."""
    states = {tuple(c04.seed_sequence(role, base, *extra).generate_state(4))
              for role in c04.ROLES for base in range(3) for extra in ((), (c04.REFERENCE_KEY,))}
    assert len(states) == 24 and c04.seed_sequence("DEV", 0).entropy == 2026122704
    rows, _ = _dev()
    plus, minus = np.split(c04.signed_paths(rows, 32), 2)
    np.testing.assert_allclose((plus + minus) / 2, rows, atol=1e-12)
    shift = (plus - minus) / 2
    np.testing.assert_allclose(shift[:, :, 0], np.tile(0.5 * c04.episode(32), (4, 1)), atol=1e-12)
    assert not shift[:, :, 1:].any()


def test_category_and_offset_bookkeeping():
    """First-hit categories, delays, inclusive before-offset hits and near-offset counts match a hand count."""
    days = np.array([[65, 126, 157, 158, 250, 251, -1], [125, 150, 165, 166, 375, -1, 126]])
    row = c04.reading(days, 32)
    assert row["n_paths"] == 14 and [row[name] for name in COUNTS] == [2, 8, 2, 2]
    assert (row["mean_useful_delay"], row["mean_before_offset_delay"]) == (37.25, 14.75)
    assert row["count_before_offset"] == 4
    assert (row["count_near_offset_shifted"], row["count_near_offset_after"]) == (2, 2)
    base = c04.base_values(days, 32)
    assert base["USEFUL_RECALL"].tolist() == [0, 1, 1, 1, 0.5, 0, 0.5]
    assert base["BEFORE_OFFSET_RECALL"].tolist() == [0, 1, 0.5, 0, 0, 0, 0.5]
    assert "count_before_offset" not in c04.reading(days, None)
    assert "BEFORE_OFFSET_RECALL" not in c04.base_values(days, None)
    maxima = np.arange(512.0)
    assert [c04.strict_cutoff(maxima, alpha) for alpha in c04.ALPHAS] == [(487.0, 488), (500.0, 501)]


def test_profile_stage_uses_dev_only(tmp_path, monkeypatch):
    """The profile stage draws DEV only, writes projections only, keeps the global RNG and refuses a rerun."""
    seen, output, state = _track_roles(monkeypatch), tmp_path / "profile", np.random.get_state()[1].copy()
    assert _run("profile", output) == 0
    assert seen == {"DEV"}
    assert {path.name for path in output.iterdir()} == {"PROFILE.csv", "PROJECTION.csv", "DESIGN.json"}
    projected = pd.read_csv(output / "PROJECTION.csv")
    assert dict(zip(projected["role"], projected["scored_paths"])) == {"CAL": 512, "HOLD": 1024, "ALT": 768}
    np.testing.assert_array_equal(np.random.get_state()[1], state)
    with pytest.raises(SystemExit):
        _run("profile", output)


def test_runtime_gate_refuses_before_cal(tmp_path, monkeypatch):
    """A budget below elapsed plus projected seconds stops a pilot before any CAL, HOLD or ALT draw."""
    seen, output = _track_roles(monkeypatch), tmp_path / "pilot"
    assert _run("pilot", output, "1e-9") == 3
    assert seen == {"DEV"} and not (output / "CUTOFFS.csv").exists()
    assert json.loads((output / "DESIGN.json").read_text())["status"] == "PILOT_REFUSED_BY_RUNTIME_GATE"
    assert c04.runtime_gate(1.0, 2.0, 3.0)["passed"] and not c04.runtime_gate(1.0, 2.1, 3.0)["passed"]
    for gate in ("0", "nan"):
        with pytest.raises(SystemExit):
            _run("pilot", tmp_path / "invalid", gate)


def test_pilot_tables_on_a_test_only_root(tmp_path, monkeypatch):
    """A miniature pilot on a test-only root keeps denominators, categories and pairing consistent."""
    monkeypatch.setattr(c04, "ROOT", 7)
    monkeypatch.setattr(c04, "SIZES", {"DEV": 2, "CAL": 64, "HOLD": 32, "ALT": 4})
    output = tmp_path / "pilot"
    assert _run("pilot", output) == 0
    tables = {path.stem: pd.read_csv(path) for path in output.glob("*.csv")}
    assert set(tables["CUTOFFS"]["n_cal"]) == {64} and set(tables["CUTOFFS"]["rank_k"]) == {62, 64}
    hold, outcomes, paired = tables["HOLD"], tables["OUTCOMES"], tables["PAIRED"]
    assert len(hold) == 6 and (hold[COUNTS].sum(axis=1) == 32).all()
    assert (hold["events"] == 32 - hold["count_absent"]).all()
    assert len(outcomes) == 54 and (outcomes[COUNTS].sum(axis=1) == outcomes["n_paths"]).all()
    useful = outcomes.pivot(index=["duration", "nominal_alpha", "arm"], columns="sign", values="count_useful")
    assert (useful["PLUS"] + useful["MINUS"] == useful["BOTH"]).all()
    assert (outcomes["count_before_offset"].isna() == (outcomes["duration"] == "PERSISTENT")).all()
    assert len(paired) == 48 and set(paired["n_base"]) == {4}
    assert set(tables["RESPONSE"]["status"]) == {"ANALYTIC_NOT_REALIZED_RISK"}
