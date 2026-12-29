"""Focused synthetic checks of the MI02 width, metric and gain cross."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi02_cross as cross
from jepadrift.monitors import bridge_scores as kernel

INF, NAN = math.inf, math.nan
OUTCOMES = ["prealarm", "useful", "late", "miss", "invalid"]


@pytest.fixture(scope="module")
def rows():
    """Both signed copies of two excluded pilot bases, with one stronger change that reaches the cap."""
    paths = np.concatenate(mi02.signed_copies(cross.draw("PILOT", 0, 2)))
    paths[0, mi02.CHANGED, 0] += 2.0
    return paths


def unit_gain_scores(rows, metric):
    """Unmodified kernel steps whose count is so large that the shrinkage gain is exactly one."""
    capital, scores = np.zeros((len(rows), len(kernel.WINDOWS))), np.full(rows.shape[:2], -INF)
    for tick in range(kernel.MEMORY, rows.shape[1]):
        means = np.stack([rows[:, max(0, tick - window):tick].mean(axis=1) for window in kernel.WINDOWS], axis=1)
        tilt = kernel._tilt(means, rows[:, tick - kernel.MEMORY:tick], metric)
        capital = np.maximum(0.0, capital + kernel._increments(rows[:, tick], means, tilt, 1e300))
        scores[:, tick] = capital.max(axis=1)
    return scores


def test_arms_match_the_reference_kernel_and_its_unit_gain_limit(rows):
    scores = dict(zip(cross.ARMS, cross.score_paths(rows)))
    for name, arm in cross.ARMS.items():
        part = rows[..., :arm["width"]]
        if arm["gain"] == "JS":
            centre, scale = np.zeros(arm["width"]), np.ones(arm["width"])
            expected = kernel.lr_js_scores(part, centre=centre, scale=scale, metric=arm["metric"])[0]
        else:
            expected = unit_gain_scores(part, arm["metric"])
        assert np.isneginf(scores[name][:, :64]).all()
        assert np.allclose(scores[name][:, 64:], expected[:, 64:], rtol=1e-10, atol=1e-10)
    for width in (8, 20):
        reference = mi02.score_paths(rows[..., :width])
        assert np.allclose(scores[f"PCA{width}_DIAGONAL_JS"][:, 64:], reference[:, 64:], rtol=1e-10, atol=1e-10)


def test_no_arm_predicts_from_the_current_row_or_scores_from_a_later_one(rows):
    altered = rows.copy()
    altered[:, 100:] *= -3.0
    for one, two in zip(cross.predictions(rows, 100), cross.predictions(altered, 100)):
        assert all(np.allclose(left, right, rtol=1e-12, atol=1e-12) for left, right in zip(one, two))
    before, after = cross.score_paths(rows), cross.score_paths(altered)
    assert np.allclose(before[..., 64:100], after[..., 64:100], rtol=1e-12, atol=1e-12)
    assert (np.abs(before[..., 100:] - after[..., 100:]).max(axis=(1, 2)) > 0.0).all()


def test_terms_sum_to_the_conditional_mean_and_the_realized_noise(rows):
    signs = np.repeat(mi02.SIGNS, 2)
    capped = 0.0
    for tick in (80, 100, 143):
        for arm, values in zip(cross.ARMS.values(), cross.predictions(rows, tick)):
            readings = dict(zip(cross.READINGS, cross.terms(rows[:, tick], signs, values)))
            _, _, theta, tilt = values
            delta = np.zeros((len(rows), 1, arm["width"]))
            delta[:, 0, 0] = 0.5 * signs
            distance = np.sum((tilt - delta) ** 2, axis=-1)
            assert np.allclose(readings["amplitude"] + readings["angle"], -0.5 * distance, rtol=0.0, atol=1e-12)
            mean = np.sum(tilt * (delta - 0.5 * theta), axis=-1)
            noise = np.sum(tilt * (rows[:, tick, None, :arm["width"]] - delta), axis=-1)
            assert np.allclose(readings["expected"], mean, rtol=0.0, atol=1e-12)
            assert np.allclose(readings["realized"], mean + noise, rtol=0.0, atol=1e-12)
            assert arm["metric"] == "diagonal" or not readings["metric_mismatch"].any()
            capped += readings["capped"].sum()
    assert capped > 0.0


def test_zero_tilt_leaves_only_the_amplitude_shortfall():
    assert (cross.score_paths(np.zeros((1, 180, 26)))[..., 64:] == 0.0).all()
    paths = np.full((1, 180, 26), 0.005)
    for arm, values in zip(cross.ARMS.values(), cross.predictions(paths, 100)):
        readings = dict(zip(cross.READINGS, cross.terms(paths[:, 100], np.ones(1), values)))
        shrunk = arm["gain"] == "JS"
        assert (readings["zero_gain"] == shrunk).all() and (values[0] == (0.0 if shrunk else 1.0)).all()
        if shrunk:
            assert (readings["amplitude"] == -0.125).all()
            assert not any(readings[key].any() for key in ("angle", "metric_mismatch", "expected", "realized"))


def test_contrasts_are_twelve_pairs_and_six_double_differences():
    losses = np.random.default_rng(5).integers(1, 65, (8, 3, 4)).astype(float)
    _, table = cross.alternative_tables(80.0 + losses)
    found = {(row["effect"], row["held"], row["endpoint"]): row for row in table}
    assert len(found) == 36 and sum(len(weights) == 2 for _, weights in cross.CONTRASTS) == 12
    assert found["width", "metric=diagonal gain=JS", "L64"]["expression"] == "+PCA20_DIAGONAL_JS -PCA8_DIAGONAL_JS"
    base = dict(zip(cross.ARMS, losses[:, :2].mean(axis=1)))
    change = base["PCA20_DIAGONAL_JS"] - base["PCA8_DIAGONAL_JS"]
    change = change - (base["PCA20_DIAGONAL_MEAN"] - base["PCA8_DIAGONAL_MEAN"])
    row = found["width*gain", "metric=diagonal", "L64"]
    assert row["mean_difference"] == pytest.approx(change.mean())
    assert (row["bases"], row["standard_error"]) == (4, pytest.approx(change.std(ddof=1) / 2.0))


def test_twin_table_pairs_each_sign_with_the_same_unchanged_base():
    alarms = np.full((8, 3, 3), INF)
    alarms[0] = [[90.0, 70.0, 100.0], [120.0, 70.0, INF], [95.0, 70.0, INF]]
    counts, changes = cross.twin_tables(alarms)
    keys = "both_useful", "changed_only", "twin_only", "neither", "net_useful", "both_earlier", "both_later"
    assert [tuple(row[key] for key in keys) for row in counts[:2]] == [(1, 1, 0, 1, 1, 1, 0), (1, 0, 0, 2, 0, 0, 1)]
    assert [row["mean_both_change"] for row in counts[:2]] == [-5.0, 25.0]
    assert [row["mean_difference"] for row in changes[:2]] == [pytest.approx(-4.0), pytest.approx(1.0 / 6.0)]


def test_an_invalid_path_is_marked_in_every_arm_without_touching_its_batch(rows):
    broken = rows.copy()
    broken[1, 100, 0] = NAN
    scores, clean = cross.score_paths(broken), cross.score_paths(rows)
    assert np.isnan(scores[:, 1]).all()
    assert np.allclose(scores[:, [0, 2, 3], 64:], clean[:, [0, 2, 3], 64:], rtol=1e-10, atol=1e-10)


def test_streams_are_disjoint_from_the_reference_and_batch_free():
    drawn = {
        module.generator(role, base).standard_normal(4).tobytes()
        for module in (mi02, cross) for role in mi02.ROLE_CODES for base in range(3)}
    assert len(drawn) == 24
    assert np.array_equal(cross.draw("PILOT", 1, 3), cross.draw("PILOT", 0, 3)[1:])


def watch_draws(output, patch):
    """Record every draw beside the files already written."""
    calls, original = [], cross.draw

    def watched(role, first, stop):
        calls.append((role, first, stop, {path.stem for path in output.iterdir()}))
        return original(role, first, stop)

    patch.setattr(cross, "draw", watched)
    return calls


def test_final_run_freezes_design_and_cutoffs_before_the_scored_roles(tmp_path, monkeypatch):
    calls = watch_draws(tmp_path, monkeypatch)
    monkeypatch.setattr(mi02, "BATCH", 8)
    monkeypatch.setitem(mi02.TIERS, "TINY", (19, 8, 3))
    command = ["final", "--tier", "TINY", "--output", str(tmp_path)]
    cross.main(command)
    ranges = [("CAL", 0, 8), ("CAL", 8, 16), ("CAL", 16, 19), ("HOLD", 0, 8), ("ALT", 0, 3)]
    assert [call[:3] for call in calls] == ranges
    assert calls[0][3] == {"DESIGN"} and calls[3][3] == {"DESIGN", "CALIBRATION"}
    design = json.loads((tmp_path / "DESIGN.json").read_text())
    assert design["counts"] == dict(CAL=19, HOLD=8, ALT=3) and design["seeds"]["root"] != mi02.SEED_ROOT
    lengths = dict(
        CALIBRATION=8, HOLD_RISK=8, HOLD_CONTRASTS=12, ALT_PARTITION=24, ALT_CONTRASTS=36, ALT_TWIN_COUNTS=16,
        ALT_TWIN_CHANGES=16, ALT_INCREMENTS=32)
    tables = {name: pd.read_csv(tmp_path / f"{name}.csv") for name in lengths}
    assert {name: len(table) for name, table in tables.items()} == lengths
    assert (tables["ALT_PARTITION"][OUTCOMES].sum(axis=1) == 3).all()
    assert (tables["ALT_INCREMENTS"]["path_ticks"] == 3 * 2 * 64).all()
    with pytest.raises(SystemExit):
        cross.main(command)


def test_pilot_touches_only_its_own_role_and_reports_only_cost(tmp_path, monkeypatch):
    calls = watch_draws(tmp_path, monkeypatch)
    cross.main(["pilot", "--bases", "2", "--output", str(tmp_path)])
    assert [call[:3] for call in calls] == [("PILOT", 0, 2), ("PILOT", 2, 4)]
    assert {path.name for path in tmp_path.iterdir()} == {"PILOT_COST.csv", "PILOT_TIERS.csv"}
    null, changed = pd.read_csv(tmp_path / "PILOT_COST.csv")["seconds_per_base"]
    tiers = pd.read_csv(tmp_path / "PILOT_TIERS.csv")
    expected = (tiers["cal"] + tiers["hold"]) * null + tiers["alt"] * changed
    assert np.allclose(tiers["projected_seconds"], expected)
