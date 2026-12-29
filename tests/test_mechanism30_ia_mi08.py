"""Focused tests of the MI08 exact and fitted predictable-scale comparator."""
import json

import numpy as np
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi08 as mi08

TABLES = np.stack([mi08.SCALES, np.array([0.9, 1.6])])


def test_streams_are_distinct_and_repeatable():
    keys = [(role, stream, base) for role in mi08.ROLE_CODES for stream in mi08.STREAM_CODES for base in (0, 1)]
    first = [mi08.generator(*key).random() for key in keys]
    assert len(set(first)) == len(keys)
    assert first == [mi08.generator(*key).random() for key in keys]


def test_state_is_drawn_apart_from_the_innovation():
    rows, states = mi08.null_paths("CAL", 3)
    noise = np.stack([mi08.generator("CAL", "INNOVATION", base).standard_normal(180) for base in range(3)])
    np.testing.assert_allclose(rows / mi08.SCALES[states], noise)
    assert set(np.unique(states)) == {0, 1}


def test_scores_are_predictable_prefix_functions():
    rows, states = mi08.null_paths("CAL", 8)
    before = mi08.arm_scores(rows, states, TABLES)
    rows[:, 100:] += 3.0
    states[:, 100:] = 1 - states[:, 100:]
    after = mi08.arm_scores(rows, states, TABLES)
    np.testing.assert_array_equal(before[..., :100], after[..., :100])
    assert (before[..., 100:] != after[..., 100:]).any()


def test_arms_share_access_and_clock():
    rows, states = mi08.null_paths("CAL", 8)
    same = mi08.arm_scores(rows, states, np.stack([mi08.SCALES, mi08.SCALES]))
    np.testing.assert_array_equal(same[0], same[1])
    scores = mi08.arm_scores(rows, states, TABLES)
    assert np.isneginf(scores[..., :64]).all() and np.isfinite(scores[..., 64:]).all()
    rows[:, :64] = 5.0
    np.testing.assert_array_equal(scores, mi08.arm_scores(rows, states, TABLES))


def test_page_recursion_matches_the_cumulative_sum_form():
    rows, states = mi08.null_paths("CAL", 4)
    sides = []
    for sign in (1.0, -1.0):
        steps = (sign * 0.5 * rows - 0.125) / TABLES[1][states] ** 2
        walk = np.cumsum(np.pad(steps[:, 64:], ((0, 0), (1, 0))), axis=1)
        sides.append((walk - np.minimum.accumulate(walk, axis=1))[:, 1:])
    scores = mi08.page_scores(rows, states, TABLES[1])
    np.testing.assert_allclose(scores[:, 64:], np.maximum(*sides), atol=1e-12)


def test_bilateral_score_is_invariant_to_conditional_reflection():
    rows, states = mi08.null_paths("CAL", 8)
    np.testing.assert_array_equal(
        mi08.arm_scores(rows, states, TABLES), mi08.arm_scores(-rows, states, TABLES))


def test_common_scale_error_disappears_after_calibration():
    rows, states = mi08.null_paths("CAL", 64)
    exact, doubled = mi08.arm_scores(rows, states, np.stack([mi08.SCALES, 2.0 * mi08.SCALES]))
    np.testing.assert_array_equal(exact, 4.0 * doubled)
    alarms = [mi02.first_alarms(score, mi02.strict_cutoff(score.max(axis=1), 0.05)[0]) for score in (exact, doubled)]
    np.testing.assert_array_equal(*alarms)


def test_one_tick_means_match_quadrature():
    table = mi08.analytic_table(TABLES)
    np.testing.assert_allclose([row["closed_form"] for row in table], [row["quadrature"] for row in table], rtol=1e-10)
    means = {(row["factor"], row["state"]): row["closed_form"] for row in table}
    assert means["LR_EXACT", 0] == means["LR_EXACT", 1] == 1.0
    assert means["LR_FITTED", 0] > 1.0 > means["LR_FITTED", 1]


def test_bets_are_nonnegative_and_need_symmetry_and_bounds():
    rows = np.linspace(-50.0, 50.0, 1001)
    for weight in (-1.0, *mi08.BET_WEIGHTS):
        bet = mi08.bounded_bet(rows, weight)
        assert bet.min() >= 0.0 and bet.max() <= 2.0
        np.testing.assert_allclose(bet + mi08.bounded_bet(-rows, weight), 2.0)
    with pytest.raises(ValueError, match="BET_WEIGHT"):
        mi08.bounded_bet(rows, 1.01)
    skewed, mass = np.array([2.0, -1.0]), np.array([1.0, 2.0]) / 3.0
    assert mass @ skewed == pytest.approx(0.0)
    assert mass @ mi08.bounded_bet(skewed, 1.0) == pytest.approx(2.0 / 3.0)


def test_fit_uses_each_state_and_rejects_an_empty_one():
    fitted, counts = mi08.fit_scales(np.array([1.0, -1.0, 3.0, -3.0]), np.array([0, 0, 1, 1]))
    np.testing.assert_allclose(fitted, [1.0, 3.0])
    assert counts.tolist() == [2, 2]
    with pytest.raises(RuntimeError, match="FIT_STATE_EMPTY"):
        mi08.fit_scales(np.ones(3), np.zeros(3, dtype=int))


def test_joint_rank_and_ties_are_conservative():
    maxima = np.stack([np.arange(1.0, 2049.0), np.full(2048, 7.0)])
    cutoffs, table = mi08.calibrate(maxima)
    assert [(row["k"], row["rank"]) for row in table] == [(102, 1947)] * 2
    assert cutoffs.tolist() == [1947.0, 7.0]
    assert (maxima > cutoffs[:, None]).sum(axis=1).tolist() == [101, 0]
    cutoffs, table = mi08.calibrate(np.ones((2, 10)))
    assert np.isposinf(cutoffs).all()
    assert table[0]["status"] == "UNATTAINABLE_NONTRIVIAL_CONTROL"


def test_partition_and_loss_cover_every_path():
    ticks = np.array([80.0, 81.0, 144.0, 145.0, 180.0, np.inf, np.nan])
    row = mi08.partition_row(ticks)
    assert row == dict(paths=7, prealarm=1, useful=2, late=2, miss=1, invalid=1)
    np.testing.assert_array_equal(mi02.endpoints(ticks)["L64"], [64, 1, 64, 64, 64, 64, np.nan])


def test_invalid_hold_paths_are_kept_apart():
    rows, states = mi08.null_paths("HOLD", 4)
    rows[2, 10] = np.nan
    risks, (contrast,) = mi08.hold_tables(mi08.arm_alarms(rows, states, TABLES, np.zeros(2)))
    assert [(row["n"], row["invalid"]) for row in risks] == [(3, 1)] * 2
    assert contrast["invalid"] == 1
    assert contrast["reading"] == "UNAVAILABLE_EQUIVALENCE_UNESTABLISHED"


def test_change_covers_only_the_target_ticks():
    rows, _ = mi08.null_paths("ALT", 2)
    change = mi08.changed_paths(rows) - rows
    np.testing.assert_allclose(change[0, :, 80:144], 0.5)
    np.testing.assert_allclose(change[1, :, 80:144], -0.5)
    assert not change[..., :80].any() and not change[..., 144:].any()


def test_signs_are_averaged_inside_each_base():
    exact = [[81.0, 90.0], [np.inf, 90.0]]
    fitted = [[82.0, 90.0], [np.inf, 90.0]]
    outcomes, estimates, contrasts = mi08.alternative_tables(np.array([exact, fitted]))
    assert len(outcomes) == 4
    assert [row["mean"] for row in estimates if row["endpoint"] == "L64"] == [21.25, 21.5]
    loss = next(row for row in contrasts if row["endpoint"] == "L64")
    assert (loss["bases"], loss["deff"], loss["mean_difference"]) == (2, 1.0, 0.25)


def test_small_run_writes_every_aggregate(tmp_path):
    mi08.run(tmp_path, dict(FIT=64, CAL=63, HOLD=64, ALT=8))
    names = (
        "FIT", "ANALYTIC", "CALIBRATION", "HOLD_RISK", "HOLD_CONTRAST", "ALT_PARTITION", "ALT_ESTIMATES",
        "ALT_CONTRASTS")
    assert all((tmp_path / f"{name}.csv").is_file() for name in names)
    design = json.loads((tmp_path / "DESIGN.json").read_text())
    assert design["fixed_default"] is False
    assert mi08.COUNTS == dict(FIT=769, CAL=2048, HOLD=4096, ALT=256)
