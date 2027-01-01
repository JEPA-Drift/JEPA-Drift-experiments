import numpy as np
import pytest

import experiments.r5_ia_variance as rv
from experiments.r5_ia_student_eval import changed_paths

SEED = {"entropy": 20270101, "prefix": (7, 8, 9)}
CUTS = {"empirical": np.ones(6), "r4_cutoffs": np.array([1.0, 1.0, 5.0])}


def install(monkeypatch, daily):
    """Replace both scorers by a controlled daily score; record their inputs."""
    calls = []

    def student(x, v):
        calls.append((x.copy(), v.copy()))
        return np.repeat(daily(v)[:, :, None], 6, axis=2)

    def day_one(paths):
        assert np.array_equal(paths, np.concatenate(calls[-1], axis=2))
        return np.repeat(daily(paths[:, :, 4:])[None], 3, axis=0)

    monkeypatch.setattr(rv, "score_paths", student)
    monkeypatch.setattr(rv, "r4_score_paths", day_one)
    return calls


def first_column(v):
    return np.abs(v[:, :, 0])


def test_late_scale_signal_keeps_early_history_and_boundaries(monkeypatch):
    install(monkeypatch, first_column)
    fixed = rv._fixed_cutoffs()
    level = fixed[np.isfinite(fixed)][0]
    x, v = np.zeros((8, 250, 4)), np.zeros((8, 250, 16))
    for row, day, value in [
        (0, 80, 0.8), (1, 81, 0.8), (2, 144, 0.8), (3, 145, 0.8),
        (4, 80, 2.0), (4, 100, 0.8), (5, 250, 2.0), (6, 10, 1.0), (7, 200, level),
    ]:
        v[row, day - 1, 0] = value
    out = rv.variance_paths(x, v, np.full(8, -1), **CUTS)
    reference = [0, 0, 0, 0, 80, 250, 0, 200]
    raised = [0, 81, 144, 0, 80, 250, 0, 200]
    assert set(out) == {
        f"first_{p}_{r}" for p in ("cal1", "fixed20", "r4") for r in rv.READINGS
    }
    for reading, expected in (("reference", reference), ("raised", raised)):
        for arm in range(6):
            assert out[f"first_cal1_{reading}"][:, arm].tolist() == expected
        r4 = out[f"first_r4_{reading}"]
        assert r4[:, 0].tolist() == r4[:, 1].tolist() == expected
        assert not r4[:, 2].any()
        hit = np.where(np.isfinite(fixed), 200, 0)
        assert out[f"first_fixed20_{reading}"][7].tolist() == hit.tolist()
        assert not out[f"first_fixed20_{reading}"][:7].any()
    paired = rv.paired_differences(out["first_cal1_reference"], out["first_cal1_raised"])
    assert paired["difference_81_144"].tolist() == [0.25] * 6


@pytest.mark.parametrize("hold", [True, False])
def test_future_leak_is_rejected(monkeypatch, hold):
    def leaking(v):
        return first_column(v) + np.abs(v).sum(axis=(1, 2))[:, None]

    install(monkeypatch, leaking)
    rng = np.random.default_rng(1)
    x, v = rng.normal(size=(2, 250, 4)), rng.normal(size=(2, 250, 16))
    direction = np.full(2, -1) if hold else np.array([0, 15])
    with pytest.raises(RuntimeError, match="before day 81"):
        rv.variance_paths(x, v, direction, **CUTS)


def test_noise_is_scaled_before_shift_without_mutation(monkeypatch):
    calls = install(monkeypatch, first_column)
    rng = np.random.default_rng(2)
    x, v = rng.normal(size=(3, 250, 4)), rng.normal(size=(3, 250, 16))
    direction = np.array([0, 7, 15])
    inputs = (x, v, direction, CUTS["empirical"], CUTS["r4_cutoffs"])
    before = [item.copy() for item in inputs]
    out = rv.variance_paths(*inputs)
    assert all(map(np.array_equal, inputs, before))
    assert len(out) == 12 and len(calls) == 4
    factor = np.ones((250, 1))
    factor[80:144] = 1.5
    onset = np.full(len(x), 81, dtype=np.int64)
    shift = changed_paths(np.zeros_like(x), onset, direction)
    assert not shift[:, :80].any() and not shift[:, 144:].any()
    assert shift[:, 80].any() and shift[:, 143].any()
    scaled = (x * factor, v * factor)
    expected = [(x + shift, v), (x, v), (scaled[0] + shift, scaled[1]), scaled]
    for (got_x, got_v), (want_x, want_v) in zip(calls, expected):
        np.testing.assert_allclose(got_x, want_x, rtol=0, atol=1e-12)
        assert np.array_equal(got_v, want_v)
        assert np.array_equal(got_x[:, :80], x[:, :80])
        assert np.array_equal(got_x[:, 144:], x[:, 144:])


@pytest.mark.parametrize("split, code", [("HOLD", 5), ("ALT", 6)])
def test_draw_matches_recipe(split, code):
    x, v, direction = rv.draw_shared(split, np.arange(3, 5), **SEED)
    for row, base in enumerate((3, 4)):
        rngs = {}
        for part in (1, 2, 4):
            key = (7, 8, 9, 3, 1, code, 0, 0, base, part)
            seed = np.random.SeedSequence(20270101, spawn_key=key)
            rngs[part] = np.random.Generator(np.random.PCG64(seed))
        scale = np.sqrt(5 / rngs[2].chisquare(7, size=250))
        noise = rngs[1].standard_normal((250, 20)) * scale[:, None]
        assert np.array_equal(np.concatenate([x[row], v[row]], axis=1), noise)
        expected = rngs[4].integers(0, 16) if split == "ALT" else -1
        assert direction[row] == expected


@pytest.mark.parametrize("split", ["HOLD", "ALT"])
def test_real_scorers_give_chunk_invariant_results(split):
    whole = rv.run_range(split, 3, 8, batch=5, **SEED, **CUTS)
    chunked = rv.run_range(split, 3, 8, batch=2, **SEED, **CUTS)
    assert set(whole) == set(chunked)
    assert len(whole) == (8 if split == "HOLD" else 14)
    for key, value in whole.items():
        assert np.array_equal(value, chunked[key]), key
    assert whole["bases"].tolist() == [3, 4, 5, 6, 7]
    assert whole["first_cal1_raised"].shape == (5, 6)
    assert whole["first_r4_raised"].shape == (5, 3)


def test_exposure_boundaries_no_hits_and_no_survivors():
    first = np.zeros((6, 3), dtype=np.int64)
    first[:, 0] = [80, 81, 144, 145, 250, 0]
    first[:, 1] = [1, 2, 3, 79, 80, 80]
    out = rv.exposure(first)
    assert out["n_initial"] == 6 and out["at_risk"].shape == (250, 3)
    days = np.array([1, 80, 81, 82, 144, 145, 146, 250])
    assert out["at_risk"][days - 1, 0].tolist() == [6, 6, 5, 4, 4, 3, 2, 2]
    assert (out["at_risk"][:, 2] == 6).all()
    assert out["at_risk_81"].tolist() == [5, 0, 6]
    assert out["count_by_80"].tolist() == [1, 6, 0]
    assert out["count_81_144"].tolist() == [2, 0, 0]
    assert out["count_after_144"].tolist() == [2, 0, 0]
    np.testing.assert_allclose(out["whole_horizon_risk"], [5 / 6, 1, 0])
    for name in ("81_144", "after_144"):
        np.testing.assert_allclose(out[f"prob_{name}_initial"], [2 / 6, 0, 0])
        np.testing.assert_allclose(out[f"prob_{name}_survivor"], [2 / 5, np.nan, 0])


def test_paired_differences_keep_all_initial_bases():
    reference = np.repeat([[80], [0], [0], [145]], 3, axis=1)
    raised = np.repeat([[80], [81], [0], [144]], 3, axis=1)
    out = rv.paired_differences(reference, raised)
    assert out["n_initial"] == 4
    assert out["difference_by_80"].tolist() == [0.0] * 3
    assert out["difference_81_144"].tolist() == [0.5] * 3
    assert out["difference_after_144"].tolist() == [-0.25] * 3
    assert out["difference_whole_horizon"].tolist() == [0.25] * 3
    raised[0] = 79
    with pytest.raises(ValueError, match="before day 81"):
        rv.paired_differences(reference, raised)


@pytest.mark.parametrize("bases", [[], [0, 2], [1, 1], [-1], [2048], [0.0], [True]])
def test_malformed_bases_are_rejected(bases):
    with pytest.raises(ValueError):
        rv.draw_shared("ALT", bases, **SEED)


@pytest.mark.parametrize(
    "change",
    [
        {"split": "CAL"}, {"start": 4}, {"stop": 2049}, {"batch": 0},
        {"entropy": None}, {"prefix": (1, 2)}, {"empirical": np.ones(5)},
        {"r4_cutoffs": np.full(3, np.nan)},
    ],
)
def test_malformed_ranges_and_cutoffs_are_rejected(change):
    args = {"split": "ALT", "start": 0, "stop": 2, **SEED, **CUTS, **change}
    with pytest.raises(ValueError):
        rv.run_range(**args)


def test_malformed_paths_and_hits_are_rejected():
    x, v = np.zeros((2, 250, 4)), np.zeros((2, 250, 16))
    for bad in ([-1, 3], [0, 16], [0]):
        with pytest.raises(ValueError):
            rv.variance_paths(x, v, np.array(bad), **CUTS)
    with pytest.raises(ValueError):
        rv.variance_paths(x, v[:, :, :15], np.full(2, -1), **CUTS)
    for bad in (np.zeros((2, 5), int), np.full((2, 3), 251), np.zeros((0, 3), int)):
        with pytest.raises(ValueError):
            rv.exposure(bad)
