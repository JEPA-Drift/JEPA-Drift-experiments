"""Focused synthetic checks of the MI02 reference adapter."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from jepadrift.monitors import bridge_scores as kernel

INF, NAN = math.inf, math.nan
OUTCOMES = ["prealarm", "useful", "late", "miss", "invalid"]


@pytest.fixture(scope="module")
def rows():
    """Three null bases of the excluded pilot role."""
    return mi02.draw("PILOT", 0, 3)


def plain_scores(path):
    """Loop form of the stated LR-JS diagonal score for one path."""
    width = path.shape[1]
    capital, scores = dict.fromkeys(kernel.WINDOWS, 0.0), np.full(len(path), -INF)
    for tick in range(65, len(path) + 1):
        past = path[tick - 65:tick - 1]
        second = past.T @ past / 64
        distance = np.sum((second - np.eye(width)) ** 2)
        noise = (np.mean(np.sum(past ** 2, axis=1) ** 2) - np.sum(second ** 2)) / 64
        weight = max(min(noise, distance) / distance, 1 / 64)
        precision = 1.0 / (weight + (1.0 - weight) * np.diag(second))
        for window in kernel.WINDOWS:
            m = min(window, tick - 1)
            mean = path[tick - 1 - m:tick - 1].mean(axis=0)
            energy = m * np.sum(precision * mean ** 2)
            theta = mean * (max(0.0, 1.0 - (width - 2) / energy) if width > 2 else 1.0)
            theta = theta / max(math.sqrt(np.sum(precision * theta ** 2)), 1.0)
            capital[window] = max(0.0, capital[window] + np.sum(theta * precision * (path[tick - 1] - theta / 2)))
        scores[tick - 1] = max(capital.values())
    return scores


@pytest.mark.parametrize("width", mi02.ARMS.values())
def test_reference_scores_match_the_stated_formula(rows, width):
    paths = mi02.signed_copies(rows[:2])[0, ..., :width].copy()
    paths[1, mi02.CHANGED, 0] += 2.0
    scores = mi02.score_paths(paths)
    expected = np.stack([plain_scores(path) for path in paths])
    assert np.isneginf(scores[:, :64]).all() and np.isfinite(scores[:, 64:]).all()
    assert np.allclose(scores[:, 64:], expected[:, 64:], rtol=1e-9, atol=1e-9)
    replay = mi02.window_readings(paths, np.ones(2))
    assert np.allclose(replay[-1].max(axis=-1), scores[:, mi02.CHANGED], rtol=1e-10, atol=1e-10)
    assert replay[mi02.READINGS.index("capped")].any()


def test_scores_never_read_later_ticks_or_neighbouring_paths(rows):
    altered = rows[::-1].copy()
    altered[:, 100:] *= -3.0
    for width in mi02.ARMS.values():
        first, second = mi02.score_paths(rows[..., :width]), mi02.score_paths(altered[..., :width])[::-1]
        assert np.allclose(first[:, 64:100], second[:, 64:100], rtol=1e-10, atol=1e-10)
        assert not np.allclose(first[:, 100:], second[:, 100:])


def test_window_128_uses_its_partial_support_across_onset(rows):
    altered = rows.copy()
    altered[:, 0, 0] += 8.0
    signs = np.ones(len(rows))
    before, after = (mi02.window_readings(part[..., :8], signs) for part in (rows, altered))
    change = (after - before)[mi02.READINGS.index("projection")]
    ticks = np.arange(80, 144)
    expected = np.where(ticks <= 128, 8.0 / ticks, 0.0)
    assert np.allclose(change[..., :3], 0.0, atol=1e-12)
    assert np.allclose(change[..., 3], expected, rtol=0.0, atol=1e-12)


def test_calibration_uses_the_strict_rank_and_ties_never_cross():
    maxima = np.random.default_rng(3).permutation(2048) + 1.0
    assert mi02.strict_cutoff(maxima, 0.05) == (1947.0, 102)
    tied = np.minimum(maxima, 1900.0)
    cutoff = mi02.strict_cutoff(tied, 0.05)[0]
    assert cutoff == 1900.0 and not (tied > cutoff).any()
    assert mi02.strict_cutoff(maxima[:18], 0.05) == (INF, 0)
    assert mi02.strict_cutoff(maxima[:19], 0.05) == (maxima[:19].max(), 1)
    with pytest.raises(RuntimeError, match="CAL_INVALID_PATHS"):
        mi02.strict_cutoff(np.array([1.0, NAN]), 0.05)


def test_the_first_alarm_survives_onset_and_a_tie_is_no_alarm():
    scores = np.zeros((4, 180))
    scores[0, [69, 89]] = 1.0
    scores[1, 89] = 1.0
    scores[2, 89] = 0.5
    scores[3] = NAN
    assert np.array_equal(mi02.first_alarms(scores, 0.5), [70.0, 90.0, INF, NAN], equal_nan=True)


def test_partition_is_complete_and_other_outcomes_take_the_capped_loss():
    alarms = np.array([80.0, 81.0, 144.0, 145.0, 180.0, INF, NAN])
    masks = mi02.partition(alarms)
    assert {key: int(mask.sum()) for key, mask in masks.items()} == dict(zip(OUTCOMES, (1, 2, 2, 1, 1)))
    assert np.array_equal(np.sum(list(masks.values()), axis=0), np.ones(7))
    values = mi02.endpoints(alarms)
    assert np.array_equal(values["L64"], [64.0, 1.0, 64.0, 64.0, 64.0, 64.0, NAN], equal_nan=True)
    assert np.array_equal(values["USEFUL"], [0.0, 1.0, 1.0, 0.0, 0.0, 0.0, NAN], equal_nan=True)


def test_zero_gain_adds_nothing_and_keeps_the_cosine_before_zeroing():
    paths = np.full((1, 180, 8), 0.005)
    replay = mi02.window_readings(paths, np.ones(1))
    readings = dict(zip(mi02.READINGS, replay))
    assert (mi02.score_paths(paths)[:, 64:] == 0.0).all() and (readings["zero_gain"] == 1.0).all()
    assert np.allclose(readings["cosine"], 1.0 / math.sqrt(8.0))
    assert not mi02.reading_totals(replay)[1].any()


def test_signs_share_one_base_and_change_only_the_target_ticks(rows):
    copies = mi02.signed_copies(rows)
    expected = np.zeros((180, 26))
    expected[80:144, 0] = 0.5
    assert np.allclose(copies[0] - rows, expected, rtol=0.0, atol=1e-12)
    assert np.allclose(copies[1] - rows, -expected, rtol=0.0, atol=1e-12)
    before = [mi02.score_paths(part[..., :8])[:, 64:80] for part in (*copies, rows)]
    assert np.array_equal(before[0], before[2]) and np.array_equal(before[1], before[2])
    mirrored = mi02.score_paths(-rows[..., :20])[:, 64:]
    assert np.allclose(mirrored, mi02.score_paths(rows[..., :20])[:, 64:], rtol=1e-10, atol=1e-10)


def test_losses_are_averaged_over_signs_inside_each_base():
    alarms = np.full((3, 3, 2, 2), INF)
    alarms[:, 0] = [[90.0, 70.0], [81.0, 70.0]]
    alarms[:, 1] = [[144.0, 70.0], [145.0, 70.0]]
    outcomes, contrasts = mi02.alternative_tables(alarms)
    row = contrasts[0]
    assert (row["arm_a"], row["arm_b"], row["endpoint"], row["bases"]) == ("PCA20", "PCA8", "L64", 2)
    assert (row["mean_difference"], row["standard_error"]) == (29.25, pytest.approx(29.25))
    assert all(sum(line[key] for key in OUTCOMES) == 2 for line in outcomes)


@pytest.mark.parametrize("b, c, reading", [
    (128, 128, "EQUIVALENT_WITHIN_MARGIN"), (200, 50, "MISMATCH"),
    (150, 120, "EQUIVALENCE_UNESTABLISHED")])
def test_paired_risk_reads_the_interval_against_both_margins(b, c, reading):
    one, two = np.zeros(4096), np.zeros(4096)
    one[:100 + b] = 1.0
    two[:100] = 1.0
    two[100 + b:100 + b + c] = 1.0
    row = mi02.risk_contrast(one, two)
    counts = row["both"], row["a_only"], row["b_only"], row["neither"]
    assert counts == (100, b, c, 3996 - b - c) and row["reading"] == reading
    assert row["low95"] < row["low90"] < row["difference"] < row["high90"] < row["high95"]
    one[0] = NAN
    broken = mi02.risk_contrast(one, two)
    assert (broken["invalid"], broken["reading"]) == (1, "UNAVAILABLE_EQUIVALENCE_UNESTABLISHED")


def test_an_invalid_path_is_marked_without_touching_its_batch(rows):
    broken = rows[..., :8].copy()
    broken[1, 100] = NAN
    scores, clean = mi02.score_paths(broken), mi02.score_paths(rows[..., :8])
    assert np.isnan(scores[1]).all()
    assert np.allclose(scores[[0, 2], 64:], clean[[0, 2], 64:], rtol=1e-10, atol=1e-10)


def test_role_streams_are_isolated_batch_free_and_not_the_i05_streams(rows):
    drawn = {
        mi02.generator(role, base).standard_normal(4).tobytes() for role in mi02.ROLE_CODES for base in range(3)}
    historical = np.random.Generator(np.random.PCG64(np.random.SeedSequence((20261229, 5, 2, 0))))
    assert len(drawn) == 12 and historical.standard_normal(4).tobytes() not in drawn
    assert np.array_equal(mi02.draw("PILOT", 1, 3), rows[1:])


def watch_draws(output, patch):
    """Record every draw beside the files already written."""
    calls, original = [], mi02.draw

    def watched(role, first, stop):
        calls.append((role, first, stop, {path.stem for path in output.iterdir()}))
        return original(role, first, stop)

    patch.setattr(mi02, "draw", watched)
    return calls


def test_final_run_freezes_design_and_cutoffs_before_the_scored_roles(tmp_path, monkeypatch):
    calls = watch_draws(tmp_path, monkeypatch)
    monkeypatch.setattr(mi02, "BATCH", 8)
    command = ["final", "--cal", "19", "--hold", "8", "--alt", "3", "--output", str(tmp_path)]
    mi02.main(command)
    ranges = [("CAL", 0, 8), ("CAL", 8, 16), ("CAL", 16, 19), ("HOLD", 0, 8), ("ALT", 0, 3)]
    assert [call[:3] for call in calls] == ranges
    assert calls[0][3] == {"DESIGN"} and calls[3][3] == {"DESIGN", "CALIBRATION"}
    design = json.loads((tmp_path / "DESIGN.json").read_text())
    assert design["counts"] == dict(CAL=19, HOLD=8, ALT=3) and design["tier"] == "UNLISTED"
    calibration = pd.read_csv(tmp_path / "CALIBRATION.csv")
    assert calibration["k"].tolist() == [0, 0, 0, 1, 1, 1, 2, 2, 2] and np.isposinf(calibration["cutoff"][:3]).all()
    partition = pd.read_csv(tmp_path / "ALT_PARTITION.csv")
    assert (partition[OUTCOMES].sum(axis=1) == 3).all()
    readings = pd.read_csv(tmp_path / "ALT_READINGS.csv")
    assert (readings.loc[readings["selection"] == "ALL_WINDOWS", "path_ticks"] == 3 * 2 * 64).all()
    assert [len(pd.read_csv(tmp_path / f"{name}_CONTRASTS.csv")) for name in ("HOLD", "ALT")] == [9, 18]
    with pytest.raises(SystemExit):
        mi02.main(command)


def test_pilot_touches_only_its_own_role_and_reports_only_cost(tmp_path, monkeypatch):
    calls = watch_draws(tmp_path, monkeypatch)
    mi02.main(["pilot", "--bases", "2", "--output", str(tmp_path)])
    assert [call[:3] for call in calls] == [("PILOT", 0, 2), ("PILOT", 2, 4)]
    assert {path.name for path in tmp_path.iterdir()} == {"PILOT_COST.csv", "PILOT_TIERS.csv"}
    null, changed = pd.read_csv(tmp_path / "PILOT_COST.csv")["seconds_per_base"]
    tiers = pd.read_csv(tmp_path / "PILOT_TIERS.csv")
    expected = (tiers["cal"] + tiers["hold"]) * null + tiers["alt"] * changed
    assert np.allclose(tiers["projected_seconds"], expected)
