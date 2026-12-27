"""Tests of the C04 memory controls against the B03 source and direct tick-by-tick loops."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_c04_scores as c04
from experiments import masked_night_monitor as monitor
from experiments.masked_night_data import NORM, ONSET

HORIZON, CUT = 260, 150
EACH = pytest.mark.parametrize("arm", list(c04.ARMS))


@pytest.fixture(scope="module")
def data():
    """One null and one shifted base with reflected signs, extra rows and their mapped values."""
    rng = np.random.default_rng(20261227)
    norm = 2.0 * rng.standard_normal((500, 8))
    rows, extra = rng.standard_normal((2, HORIZON, 8)), rng.standard_normal((2, 64, 8))
    rows[1, ONSET:] += 0.8
    codes, reference = (2.0 * np.stack([part, -part], axis=1) for part in (rows, extra))
    center, scale = norm.mean(axis=0), norm.std(axis=0)
    found = SimpleNamespace(
        fit=b02.fit_geometry(norm, role=NORM), codes=codes, reference=reference,
        z=((codes - center) / scale).reshape(4, HORIZON, 8),
        pool=((reference - center) / scale).reshape(4, 64, 8))
    for array in (found.codes, found.reference, found.z, found.pool):
        array.setflags(write=False)
    return found


def run(arm, data, codes=None):
    """ArmScore of one arm, with the extra rows only where they are declared."""
    codes = data.codes if codes is None else codes
    return c04.score_arm(arm, data.fit, codes,
                         data.reference if c04.ARMS[arm].extra_rows else None)


def constant(data):
    """Codes whose rows are all near three NORM scales, so every increment is positive."""
    return np.full_like(data.codes, 6.0)


def direct_increment(rows, row, window):
    """Diagonal working increment of one zero-based row, written out from earlier rows."""
    past = rows[row - 64:row]
    second = sum(np.outer(x, x) for x in past) / 64
    noise = (sum(float(x @ x) ** 2 for x in past) / 64 - np.sum(second ** 2)) / 64
    distance = np.sum((second - np.eye(8)) ** 2)
    intensity = max(min(noise, distance) / distance, 1 / 64)
    variance = intensity + (1 - intensity) * np.diag(second)
    mean = rows[max(0, row - window):row].mean(axis=0)
    squared = float(mean @ (mean / variance))
    shrink = 1 - 6 / max(min(window, row) * squared, 6)
    theta = shrink * mean / max(1.0, shrink * math.sqrt(squared))
    return float((theta / variance) @ (rows[row] - theta / 2))


@pytest.fixture(scope="module")
def steps(data):
    """For each path, {window: direct increments of the zero-based rows from 64}."""
    return [{window: [direct_increment(rows, row, window) for row in range(64, HORIZON)]
             for window in (16, 32, 64, 128)} for rows in data.z]


def direct_page(steps, windows, first):
    """Joint Page path from a zero state before the one-based tick first."""
    state, path = dict.fromkeys(windows, 0.0), []
    for row in range(first - 1, HORIZON):
        for window in windows:
            state[window] = max(0.0, state[window] + steps[window][row - 64])
        path.append(max(state.values()))
    return path


def direct_bounded(steps):
    """Largest nonnegative sum over at most 64 last increments, none before tick 128."""
    path = []
    for row in range(127, HORIZON):
        sums = [sum(steps[window][start - 64:row - 63]) for window in (16, 32, 64)
                for start in range(max(127, row - 63), row + 1)]
        path.append(max(0.0, max(sums)))
    return path


def test_declared_arms():
    bank = (16, 32, 64)
    assert {arm: tuple(spec) for arm, spec in c04.ARMS.items()} == {
        "ADJACENT": (bank, 128, 0, None), "INDEPENDENT_REFERENCE": (bank, 128, 64, None),
        "PREFIX_REFERENCE": (bank, 128, 0, None),
        "PAGE_HISTORICAL": ((*bank, 128), 65, 0, None), "PAGE_MATCHED": (bank, 65, 0, None),
        "PAGE_MATCHED_COMMON": (bank, 128, 0, None),
        "PAGE_BOUNDED_COMMON": (bank, 128, 0, 64)}


@EACH
def test_warm_up_and_first_valid_tick(arm, data):
    """Nothing is scored before the declared tick, and every later tick has a finite score."""
    found, first = run(arm, data), c04.ARMS[arm].first_tick
    assert found.path.shape == found.valid.shape == (2, 2, HORIZON)
    assert (found.valid == (np.arange(1, HORIZON + 1) >= first)).all()
    assert (c04.attained_clock(found) == first).all()
    assert np.isneginf(found.path[..., :first - 1]).all()
    assert (found.path[..., first - 1:] >= 0).all() and np.isfinite(found.path[found.valid]).all()


def test_historical_arm_is_the_source_score(data):
    source = kernels.score_arm(kernels.DIAGONAL, np.array(data.z)).path
    found = run(c04.PAGE_HISTORICAL, data).path.reshape(4, HORIZON)
    np.testing.assert_array_equal(found[:, 64:], source[:, 64:])


@pytest.mark.parametrize("arm, windows, first", [
    (c04.PAGE_HISTORICAL, (16, 32, 64, 128), 65), (c04.PAGE_MATCHED, (16, 32, 64), 65),
    (c04.PAGE_COMMON, (16, 32, 64), 128)])
def test_page_arms_match_direct_loops(arm, windows, first, data, steps):
    expected = [direct_page(one, windows, first) for one in steps]
    found = run(arm, data).path.reshape(4, HORIZON)[:, first - 1:]
    np.testing.assert_allclose(found, expected, rtol=1e-10, atol=1e-10)


def test_bounded_page_matches_direct_suffix_sums(data, steps):
    bounded = run(c04.PAGE_BOUNDED, data).path
    expected = [direct_bounded(one) for one in steps]
    np.testing.assert_allclose(
        bounded.reshape(4, HORIZON)[:, 127:], expected, rtol=1e-10, atol=1e-10)
    common = run(c04.PAGE_COMMON, data).path
    np.testing.assert_allclose(
        bounded[..., 127:191], common[..., 127:191], rtol=1e-10, atol=1e-10)
    assert (bounded[..., 127:] <= common[..., 127:] + 1e-9).all()
    assert (bounded[1, :, -1] < common[1, :, -1] - 1.0).all()


@pytest.mark.parametrize("arm", c04.WINDOW_ARMS)
def test_window_arms_match_the_accepted_formula(arm, data):
    """Every score is the C04 formula, and no recent block shares a row with its comparison."""
    found = run(arm, data).path.reshape(4, HORIZON)
    for rows, pool, path in zip(data.z, data.pool, found):
        for tick in range(128, HORIZON + 1):
            members = []
            for w in (16, 32, 64):
                recent = range(tick - w, tick)
                past = range(tick - 2 * w, tick - w) if arm == c04.ADJACENT else range(w)
                assert arm == c04.INDEPENDENT or not set(recent) & set(past)
                assert arm != c04.PREFIX or min(recent) >= 64
                other = pool if arm == c04.INDEPENDENT else rows
                gap = (sum(rows[i] for i in recent) - sum(other[i] for i in past)) / w
                members.append(w / 2 * float(gap @ gap))
            assert path[tick - 1] == pytest.approx(max(members), rel=1e-10, abs=1e-10)


def test_prefix_overlap_is_refused(data, monkeypatch):
    """One tick earlier, the 64-row block would contain tick 64."""
    early = c04.ARMS[c04.PREFIX]._replace(first_tick=127)
    monkeypatch.setattr(c04, "ARMS", {**c04.ARMS, c04.PREFIX: early})
    with pytest.raises(ValueError, match="starts at tick 64, inside the reference prefix"):
        run(c04.PREFIX, data)


@EACH
def test_extra_row_budget_is_enforced(arm, data):
    """Only the independent arm takes extra rows, exactly 64 for each signed path."""
    if arm != c04.INDEPENDENT:
        with pytest.raises(ValueError, match="takes reference rows of shape None"):
            c04.score_arm(arm, data.fit, data.codes, data.reference)
        return
    longer = np.concatenate([data.reference, data.reference[:, :, :1]], axis=2)
    for wrong in (None, data.reference[:, :, :63], longer, data.reference[:, :1],
                  data.reference[:1]):
        with pytest.raises(ValueError, match="takes reference rows of shape"):
            c04.score_arm(arm, data.fit, data.codes, wrong)
    with pytest.raises(ValueError, match="reference rows must be finite"):
        c04.score_arm(arm, data.fit, data.codes, np.full_like(data.reference, np.nan))


@EACH
def test_no_arm_uses_later_rows(arm, data):
    path, changed = run(arm, data).path, data.codes.copy()
    changed[:, :, CUT:] = 3.0 - 5.0 * changed[:, :, CUT:]
    found = run(arm, data, changed).path
    np.testing.assert_array_equal(found[..., :CUT], path[..., :CUT])
    assert (found[..., CUT:] != path[..., CUT:]).any(axis=-1).all()
    short = run(arm, data, data.codes[:, :, :CUT]).path
    np.testing.assert_array_equal(short, path[..., :CUT])


def test_bounded_score_forgets_forbidden_rows(data):
    """At tick 230 rows before tick 103 have no effect, while the cumulative Page keeps them."""
    changed = data.codes.copy()
    changed[:, :, :102] = 3.0 - 5.0 * changed[:, :, :102]
    before, after = (run(c04.PAGE_BOUNDED, data, codes).path for codes in (data.codes, changed))
    np.testing.assert_array_equal(after[..., 229:], before[..., 229:])
    assert (after[..., 127:229] != before[..., 127:229]).any()
    before, after = (run(c04.PAGE_COMMON, data, codes).path for codes in (data.codes, changed))
    assert (after[1, :, 229:] != before[1, :, 229:]).any()


def test_bounded_read_is_exactly_128_ticks(data):
    """With positive increments, tick 103 enters the score of tick 230 and tick 102 does not."""
    rows = constant(data)
    path = run(c04.PAGE_BOUNDED, data, rows).path
    for tick, enters in ((102, False), (103, True)):
        changed = rows.copy()
        changed[:, :, tick - 1] = 0.0
        found = run(c04.PAGE_BOUNDED, data, changed).path
        assert ((found[..., 229] != path[..., 229]) == enters).all()
    assert c04.monitor_rows_read(c04.PAGE_BOUNDED, 230) == (103, 230)
    np.testing.assert_allclose(path[..., 191:], path[..., 190:191].repeat(HORIZON - 191, -1))
    assert (run(c04.PAGE_COMMON, data, rows).path[..., -1] > path[..., -1] + 1.0).all()


def test_declared_reads():
    """Adjacent and bounded arms never read more than 128 ticks; the common Page keeps growing."""
    for arm in (c04.ADJACENT, c04.PAGE_BOUNDED):
        spans = [c04.monitor_rows_read(arm, tick) for tick in range(128, 376)]
        assert max(last - first + 1 for first, last in spans) == 128
    assert c04.monitor_rows_read(c04.PREFIX, 128) == (65, 128)
    assert c04.monitor_rows_read(c04.PAGE_COMMON, 375) == (64, 375)
    assert c04.monitor_rows_read(c04.PAGE_HISTORICAL, 375) == (1, 375)
    with pytest.raises(ValueError, match="no score before tick 128"):
        c04.monitor_rows_read(c04.ADJACENT, 127)


@pytest.mark.parametrize("arm", [c04.PAGE_COMMON, c04.PAGE_BOUNDED])
def test_common_clock_keeps_the_original_onset(arm, data):
    """A hit on the first common tick has delay 3, as the changed ticks start at 126."""
    path = run(arm, data, constant(data)).path.reshape(4, HORIZON)
    cut = monitor.Threshold(0.0, 0.05, 0.05, (), {}, 1, HORIZON)
    hits = monitor.first_alarms(path, cut)
    outcome = monitor.alarm_outcomes(hits)
    assert hits.tolist() == [128] * 4 and monitor.USEFUL_FIRST == 126
    assert outcome["useful"].all() and outcome["delay"].tolist() == [3.0] * 4


@EACH
def test_overflow_is_causal_and_stays_in_its_path(arm, data):
    path, changed = run(arm, data).path, data.codes.copy()
    changed[0, 0, CUT] = 1e200
    found = run(arm, data, changed)
    np.testing.assert_array_equal(found.path[0, 0, :CUT], path[0, 0, :CUT])
    np.testing.assert_array_equal(found.path[0, 1], path[0, 1])
    np.testing.assert_array_equal(found.path[1], path[1])
    assert not found.valid[0, 0, CUT + 1:].any()
    assert np.isnan(found.path[0, 0, CUT + 1:]).all()


BAD = {
    "rank 3": lambda codes: codes[0], "one sign": lambda codes: codes[:, :1],
    "seven columns": lambda codes: codes[..., :7], "127 ticks": lambda codes: codes[:, :, :127],
    "nan": lambda codes: np.where(np.arange(8) == 7, np.nan, codes)}


@EACH
@pytest.mark.parametrize("name", BAD)
def test_unsupported_codes_are_rejected(arm, name, data):
    codes = BAD[name](data.codes)
    reference = None
    if c04.ARMS[arm].extra_rows:
        reference = data.reference
    with pytest.raises(ValueError, match="codes must be"):
        c04.score_arm(arm, data.fit, codes, reference)


def test_unknown_arm_is_rejected(data):
    with pytest.raises(ValueError, match="arm must be one of"):
        c04.score_arm("LR_JS", data.fit, data.codes)


def test_profile_fixture(data):
    """Every arm is timed once on synthetic codes, without a wall-time assertion."""
    timings = c04.profile(data.fit, data.codes, data.reference)
    assert [row["arm"] for row in timings] == list(c04.ARMS)
    assert all(row["seconds"] > 0 and (row["n_base"], row["n_path"]) == (2, 4) for row in timings)
    assert [row["extra_reference_rows"] for row in timings] == [0, 64, 0, 0, 0, 0, 0]
    total = sum(row["seconds"] for row in timings)
    assert c04.projected_seconds(timings, 20) == pytest.approx(10 * total)
