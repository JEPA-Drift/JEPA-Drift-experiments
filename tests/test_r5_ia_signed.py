"""Synthetic checks of the common-sign return-block evaluation."""

import math

import numpy as np
import pytest

from experiments import r5_ia_signed as signed
from experiments.r5_ia_student_eval import (
    changed_paths,
    episode_outcomes,
    rank_cutoffs,
)
from jepadrift.monitors.r5_ia_student import log_factors, patterns, score_paths

ASSETS = 24
SEED = {"entropy": 987654321, "prefix": (5, 1)}
CODES = {
    "CAL": 4,
    "HOLD_2016_17": 7,
    "ALT_2016_17": 8,
    "HOLD_2018_19": 9,
    "ALT_2018_19": 10,
}


@pytest.fixture(scope="module")
def block():
    rng = np.random.default_rng(20)
    returns = 0.002 + 0.01 * rng.standard_t(5, size=(400, ASSETS))
    whitening = 80.0 * np.linalg.qr(rng.standard_normal((ASSETS, 20)))[0]
    returns.setflags(write=False)
    whitening.setflags(write=False)
    return returns, whitening


def _draw(split, bases):
    return signed.draw_indices(split, bases, 151, **SEED)


def _stream(split, base, component):
    calibration = int(split == "CAL")
    key = (*SEED["prefix"], 4, 3, CODES[split], 1, calibration, base, component)
    seed = np.random.SeedSequence(SEED["entropy"], spawn_key=key)
    return np.random.Generator(np.random.PCG64(seed))


def _first(hits):
    return [
        [next((t + 1 for t, hit in enumerate(arm) if hit), 0) for arm in path.T]
        for path in hits
    ]


def test_windows_sign_whole_days_before_projection(block):
    returns, whitening = block
    starts = np.array([150, 0, 150, 7])
    signs = np.random.default_rng(1).choice([-1, 1], size=(4, 250))
    saved = [a.copy() for a in (returns, whitening, starts, signs)]
    x, v = signed.signed_windows(returns, whitening, starts, signs)
    assert x.shape == (4, 250, 4) and v.shape == (4, 250, 16)
    expected = np.array(
        [
            [(sign * returns[s + t]) @ whitening for t, sign in enumerate(row)]
            for s, row in zip(starts, signs)
        ]
    )
    joint = np.concatenate((x, v), axis=-1)
    np.testing.assert_allclose(joint, expected, rtol=0, atol=1e-12)
    for before, after in zip(saved, (returns, whitening, starts, signs)):
        np.testing.assert_array_equal(before, after)


def test_windows_stay_inside_the_explicit_block(block):
    returns, whitening = block
    joined = np.concatenate((returns, returns[::-1]))
    ones = np.ones((1, 250))
    x, _ = signed.signed_windows(joined[:400], whitening, [150], ones)
    last = (returns[399] @ whitening)[:4]
    np.testing.assert_allclose(x[0, -1], last, rtol=0, atol=1e-12)
    with pytest.raises(ValueError):
        signed.signed_windows(joined[:400], whitening, [151], ones)
    for rows in (joined, joined[:399]):
        with pytest.raises(ValueError):
            signed.run_range("CAL", rows, whitening, 0, 1, **SEED)


@pytest.mark.parametrize(
    "change",
    [
        {"starts": [-1]},
        {"starts": [0.0]},
        {"signs": np.zeros((1, 250))},
        {"signs": np.full((1, 250), 0.5)},
        {"signs": np.ones((1, 250, ASSETS))},
        {"returns": np.full((400, ASSETS), np.nan)},
        {"returns": np.ones((400, ASSETS), dtype=np.float32)},
        {"whitening": np.full((ASSETS, 20), np.inf)},
        {"whitening": np.ones((ASSETS, 19))},
        {"horizon": 401},
    ],
)
def test_windows_reject_malformed_inputs(block, change):
    inputs = {
        "returns": block[0],
        "whitening": block[1],
        "starts": [0],
        "signs": np.ones((1, 250)),
    }
    with pytest.raises(ValueError):
        signed.signed_windows(**(inputs | change))


def test_raw_reflection_and_sign_orientation(block):
    returns, whitening = block
    signed.verify_reflection(returns, whitening)
    starts, signs, _, _ = _draw("CAL", [0, 1, 2])
    plain = signed.signed_windows(returns, whitening, starts, signs)
    raw = signed.signed_windows(-returns, whitening, starts, signs)
    flipped = signed.signed_windows(returns, whitening, starts, -signs)
    for left, right in zip(raw, flipped):
        np.testing.assert_allclose(left, right, rtol=0, atol=1e-12)
    total = sum(np.exp(log_factors(*p)[..., 2:4, :]) for p in (plain, raw))
    np.testing.assert_allclose(total, 2.0, rtol=0, atol=2e-12)


@pytest.mark.parametrize("row", [0, 211, 399])
def test_reflection_check_covers_each_row(block, monkeypatch, row):
    def broken(x, v):
        factors = log_factors(x, v).copy()
        factors[row] += 1e-9
        return factors

    monkeypatch.setattr(signed, "log_factors", broken)
    with pytest.raises(ValueError, match="sum to 2"):
        signed.verify_reflection(*block)


@pytest.mark.parametrize("split", list(CODES))
def test_draws_follow_the_declared_streams(split):
    bases = [5, 0, 1234]
    starts, signs, onset, direction = _draw(split, bases)
    for row, base in enumerate(bases):
        assert starts[row] == _stream(split, base, 6).integers(0, 151)
        bits = _stream(split, base, 7).integers(0, 2, size=250)
        np.testing.assert_array_equal(signs[row], 2 * bits - 1)
        if split.startswith("ALT"):
            assert direction[row] == _stream(split, base, 4).integers(0, 16)
            assert onset[row] == _stream(split, base, 5).integers(33, 188)
        else:
            assert onset[row] == direction[row] == -1


def test_draws_cover_the_legal_ranges():
    starts, signs, onset, direction = _draw("ALT_2016_17", np.arange(2048))
    assert (starts.min(), starts.max()) == (0, 150)
    assert (onset.min(), onset.max()) == (33, 187)
    assert set(direction.tolist()) == set(range(16))
    assert set(np.unique(signs).tolist()) == {-1, 1}


@pytest.mark.parametrize("split", ["CAL", "HOLD_2018_19", "ALT_2016_17"])
def test_results_ignore_batches_and_worker_order(block, split):
    options = SEED if split == "CAL" else SEED | {"thresholds": np.full(6, 0.5)}
    whole = signed.run_range(split, *block, 0, 23, **options)
    late = signed.run_range(split, *block, 9, 23, batch=5, **options)
    early = signed.run_range(split, *block, 0, 9, batch=4, **options)
    merged = {name: np.concatenate((late[name], early[name])) for name in whole}
    order = np.argsort(merged["bases"])
    np.testing.assert_array_equal(whole["bases"], np.arange(23))
    for name, values in whole.items():
        np.testing.assert_allclose(merged[name][order], values, rtol=0, atol=1e-10)


def test_policies_share_scores_and_cal_cutoffs(block):
    cal = signed.run_range("CAL", *block, 0, 39, **SEED)
    starts, signs, _, _ = _draw("CAL", np.arange(39))
    scores = score_paths(*signed.signed_windows(*block, starts, signs))
    np.testing.assert_allclose(cal["maxima"], scores.max(axis=1), rtol=0, atol=1e-10)
    k, thresholds = rank_cutoffs(cal["maxima"])
    assert k == 2
    fixed = np.array([np.inf, np.inf, *[math.log(20)] * 3, np.inf])
    options = SEED | {"thresholds": thresholds}
    for split in ("HOLD_2016_17", "ALT_2018_19"):
        result = signed.run_range(split, *block, 0, 12, **options)
        starts, signs, onset, direction = _draw(split, np.arange(12))
        x, v = signed.signed_windows(*block, starts, signs)
        paths = {"first": x}
        if split.startswith("ALT"):
            paths = {"first": changed_paths(x, onset, direction), "twin": x}
        assert ("twin_cal1" in result) == ("twin" in paths)
        for name, path in paths.items():
            scores = score_paths(path, v)
            strict = _first(scores > thresholds)
            inclusive = _first(scores >= fixed)
            np.testing.assert_array_equal(result[f"{name}_cal1"], strict)
            np.testing.assert_array_equal(result[f"{name}_fixed20"], inclusive)


def test_twin_matches_shifted_path_before_onset(block):
    options = SEED | {"thresholds": np.zeros(6)}
    result = signed.run_range("ALT_2016_17", *block, 0, 32, **options)
    first, twin, onset = (result[n] for n in ("first_cal1", "twin_cal1", "onset"))
    early = (twin > 0) & (twin < onset[:, None])
    assert early.any()
    np.testing.assert_array_equal(first[early], twin[early])
    codes, loss64, loss125 = episode_outcomes(first, onset)
    assert (codes[early] == 1).all()
    assert (loss64[early] == 64).all() and (loss125[early] == 125).all()


def test_tie_rules_last_day_and_shift_window(block, monkeypatch):
    level = math.log(20)
    calls = []

    def fake(x, v):
        calls.append((x.copy(), v.copy()))
        scores = np.full((*x.shape[:2], 6), -1.0)
        scores[:, -1] = level
        return scores

    monkeypatch.setattr(signed, "score_paths", fake)
    cutoffs = [level] * 3 + [math.nextafter(level, 0.0)] * 3
    options = SEED | {"thresholds": cutoffs}
    result = signed.run_range("ALT_2018_19", *block, 0, 5, **options)
    for name in ("first", "twin"):
        assert (result[f"{name}_cal1"] == [0, 0, 0, 250, 250, 250]).all()
        assert (result[f"{name}_fixed20"] == [0, 0, 250, 250, 250, 0]).all()
    (null_x, null_v), (x, v) = calls
    np.testing.assert_array_equal(v, null_v)
    expected = np.zeros_like(x)
    for row, onset in enumerate(result["onset"]):
        shift = patterns()[result["direction"][row]]
        expected[row, onset - 1 : onset + 63] = shift
    np.testing.assert_allclose(x - null_x, expected, rtol=0, atol=1e-12)


@pytest.mark.parametrize(
    "split, start, stop, change",
    [
        ("OTHER", 0, 1, {}),
        ("CAL", 0, 8193, {}),
        ("CAL", 1, 1, {}),
        ("CAL", 0, 1, {"batch": 0}),
        ("CAL", 0, 1, {"entropy": None}),
        ("CAL", 0, 1, {"thresholds": np.zeros(6)}),
        ("HOLD_2016_17", 0, 1, {}),
        ("HOLD_2016_17", 0, 8193, {"thresholds": np.zeros(6)}),
        ("ALT_2016_17", 0, 2049, {"thresholds": np.zeros(6)}),
        ("ALT_2016_17", 0, 1, {"thresholds": np.full(6, np.nan)}),
    ],
)
def test_run_rejects_invalid_requests(block, split, start, stop, change):
    with pytest.raises(ValueError):
        signed.run_range(split, *block, start, stop, **(SEED | change))
