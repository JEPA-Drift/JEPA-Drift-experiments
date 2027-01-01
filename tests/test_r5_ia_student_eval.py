"""Deterministic checks for the Student evaluation driver."""

import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pytest

from jepadrift.monitors.r5_ia_student import ARMS, patterns, score_paths

SOURCE = Path(__file__).resolve().parents[1] / "experiments" / "r5_ia_student_eval.py"
SPEC = importlib.util.spec_from_file_location("r5_ia_student_eval", SOURCE)
ev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ev)

ENTROPY = 0x5EED
PREFIX = (7, 5, 3)
SEED = {"entropy": ENTROPY, "prefix": PREFIX}
LOW = {"cutoffs": [(0.5).hex()] * 6, "inclusive": False}
POLICIES = {"fixed": ev.FIXED_POLICY, "low": LOW}


def assert_same(left, right):
    assert left.keys() == right.keys()
    for key in left:
        assert left[key].dtype == right[key].dtype
        np.testing.assert_array_equal(left[key], right[key])


@pytest.mark.parametrize("world, world_code", [("shared", 1), ("independent", 2)])
def test_seed_namespace_and_scales(world, world_code):
    def stream(component):
        key = (*PREFIX, 2, world_code, 6, 0, 0, 4095, component)
        seed = np.random.SeedSequence(ENTROPY, spawn_key=key)
        return np.random.Generator(np.random.PCG64(seed))

    x, v, onset, direction = ev.draw_paths(world, "ALT", [4095], **SEED)
    z = stream(1).standard_normal((250, 20))
    x_scale = np.sqrt(5.0 / stream(2).chisquare(7, size=250))[:, None]
    v_scale = np.sqrt(5.0 / stream(3).chisquare(7, size=250))[:, None]
    np.testing.assert_array_equal(x[0], z[:, :4] * x_scale)
    expected = z[:, 4:] * (x_scale if world == "shared" else v_scale)
    np.testing.assert_array_equal(v[0], expected)
    assert direction[0] == stream(4).integers(0, 16)
    assert onset[0] == stream(5).integers(33, 188)
    assert not x.flags.writeable and not v.flags.writeable


def test_onset_and_direction_bounds():
    _, _, onset, direction = ev.draw_paths("shared", "ALT", range(2048), **SEED)
    assert (onset.min(), onset.max()) == (33, 187)
    assert set(direction.tolist()) == set(range(16))
    _, _, onset, direction = ev.draw_paths("shared", "HOLD", [0, 32767], **SEED)
    assert onset.tolist() == direction.tolist() == [-1, -1]


def test_base_order_and_cohort_separation():
    forward = ev.draw_paths("independent", "PILOT_ALT", [0, 9, 36], **SEED)
    backward = ev.draw_paths("independent", "PILOT_ALT", [36, 9, 0], **SEED)
    for left, right in zip(forward, backward):
        np.testing.assert_array_equal(left, right[::-1])
    cohorts = [
        ("shared", "CAL", 1),
        ("shared", "CAL", 2),
        ("independent", "CAL", 1),
        ("shared", "PILOT_CAL", 0),
        ("shared", "HOLD", 0),
    ]
    draws = {
        ev.draw_paths(world, split, [0], calibration=cal, **SEED)[0].tobytes()
        for world, split, cal in cohorts
    }
    assert len(draws) == len(cohorts)


@pytest.mark.parametrize("split", ["PILOT_CAL", "PILOT_HOLD", "PILOT_ALT"])
def test_batches_and_chunks_are_bitwise_equal(split):
    options = {**SEED, "policies": None if split == "PILOT_CAL" else POLICIES}
    whole = ev.run_range("independent", split, 2, 13, batch=11, **options)
    assert whole["bases"].tolist() == list(range(2, 13))
    for batch in (1, 3, 4, 128):
        again = ev.run_range("independent", split, 2, 13, batch=batch, **options)
        assert_same(whole, again)
    parts = [
        ev.run_range("independent", split, start, stop, batch=2, **options)
        for start, stop in ((2, 3), (3, 8), (8, 13))
    ]
    merged = {key: np.concatenate([part[key] for part in parts]) for key in whole}
    assert_same(whole, merged)


def test_exact_injection_timing():
    x = np.zeros((3, 250, 4))
    expected = x.copy()
    expected[0, 32:96] = patterns()[0]
    expected[1, 186:250] = patterns()[15]
    changed = ev.changed_paths(x, [33, 187, -1], [0, 15, -1])
    np.testing.assert_array_equal(changed, expected)
    assert not x.any()


def test_alternative_twin_and_outcomes():
    x, v, onset, direction = ev.draw_paths("shared", "PILOT_ALT", range(5), **SEED)
    before = x.tobytes(), v.tobytes()
    changed = ev.changed_paths(x, onset, direction)
    for row, tick in enumerate(onset):
        inside = np.zeros(250, dtype=bool)
        inside[tick - 1 : tick + 63] = True
        shifted = x[row, inside] + patterns()[direction[row]]
        np.testing.assert_array_equal(changed[row, inside], shifted)
        np.testing.assert_array_equal(changed[row, ~inside], x[row, ~inside])
    result = ev.run_range("shared", "PILOT_ALT", 0, 5, policies=POLICIES, **SEED)
    assert (x.tobytes(), v.tobytes()) == before
    twin = ev.first_hits(score_paths(x, v), np.full(6, 0.5))
    first = ev.first_hits(score_paths(changed, v), np.full(6, 0.5))
    np.testing.assert_array_equal(result["twin_low"], twin)
    np.testing.assert_array_equal(result["first_low"], first)
    names = ("episode_low", "loss64_low", "loss125_low")
    for name, value in zip(names, ev.episode_outcomes(first, onset)):
        np.testing.assert_array_equal(result[name], value)


@pytest.mark.parametrize("split, calls", [("PILOT_HOLD", 1), ("PILOT_ALT", 2)])
def test_scores_are_reused_across_policies(monkeypatch, split, calls):
    seen = []

    def kernel(x, v):
        seen.append(x.shape)
        return np.zeros((len(x), 250, 6))

    monkeypatch.setattr(ev, "score_paths", kernel)
    ev.run_range("shared", split, 0, 3, policies=POLICIES, **SEED)
    assert seen == [(3, 250, 4)] * calls


def test_strict_inclusive_and_censored_hits():
    scores = np.zeros((2, 250, 6))
    scores[0, 0, 0] = 2.0
    scores[0, 249, 1] = 2.0
    scores[0, 4, 2] = 1.0
    scores[0, 9, 2] = 2.0
    scores[0, :, 5] = 1e300
    cutoffs = [1.0] * 5 + [math.inf]
    strict = ev.first_hits(scores, cutoffs)
    inclusive = ev.first_hits(scores, cutoffs, inclusive=True)
    assert strict.tolist() == [[1, 250, 10, 0, 0, 0], [0] * 6]
    assert inclusive.tolist() == [[1, 250, 5, 0, 0, 0], [0] * 6]


def test_fixed_policy():
    assert ARMS == ("M", "C", "SM", "SC", "P", "G")
    cutoffs = [float.fromhex(text) for text in ev.FIXED_POLICY["cutoffs"]]
    assert cutoffs == [math.inf, math.inf] + [math.log(20)] * 3 + [math.inf]
    assert ev.FIXED_POLICY["inclusive"] is True


def test_rank_cutoffs():
    maxima = np.arange(39.0)[:, None] + 100.0 * np.arange(6)
    for count, rank in ((18, 0), (19, 1), (38, 1), (39, 2)):
        k, cutoffs = ev.rank_cutoffs(maxima[:count][::-1])
        expected = maxima[count - rank] if rank else np.full(6, np.inf)
        assert k == rank
        np.testing.assert_array_equal(cutoffs, expected)


def test_episode_boundaries_and_loss_identity():
    first = [[0, 32, 33, 96, 97, 250], [0, 1, 186, 187, 249, 250]]
    episode, loss64, loss125 = ev.episode_outcomes(first, [33, 187])
    assert episode.tolist() == [[0, 1, 2, 2, 3, 3], [0, 1, 1, 2, 2, 2]]
    assert loss64.tolist() == [[64, 64, 1, 64, 64, 64], [64, 64, 64, 1, 63, 64]]
    assert loss125.tolist() == [[125, 125, 1, 64, 125, 125], [125, 125, 125, 1, 63, 64]]
    np.testing.assert_array_equal(loss125 - loss64, 61 * (episode != 2))


@pytest.mark.parametrize(
    "split, start, stop, options",
    [
        ("CAL", 0, 1, {}),
        ("CAL", 0, 1, {"calibration": 3}),
        ("CAL", 0, 1, {"calibration": 1, "policies": POLICIES}),
        ("PILOT_CAL", 0, 1, {"calibration": 1}),
        ("PILOT_CAL", 0, 140, {}),
        ("PILOT_CAL", -1, 1, {}),
        ("PILOT_CAL", 1, 1, {}),
        ("PILOT_CAL", 0, 1, {"batch": 0}),
        ("HOLD", 0, 1, {}),
        ("HOLD", 0, 1, {"policies": {}}),
        ("OTHER", 0, 1, {}),
    ],
)
def test_invalid_ranges_and_roles(split, start, stop, options):
    with pytest.raises(ValueError):
        ev.run_range("shared", split, start, stop, **SEED, **options)


@pytest.mark.parametrize("bases", [[], [0, 0], [-1], [37], [0.0], [True], [[0]]])
def test_invalid_bases(bases):
    with pytest.raises(ValueError):
        ev.draw_paths("shared", "PILOT_ALT", bases, **SEED)


@pytest.mark.parametrize(
    "name, change",
    [
        ("bad-name", {}),
        ("p", {"cutoffs": ["inf"] * 5}),
        ("p", {"cutoffs": ["0.5"] * 6}),
        ("p", {"cutoffs": ["nan"] * 6}),
        ("p", {"cutoffs": ["-inf"] * 6}),
        ("p", {"cutoffs": [0.5] * 6}),
        ("p", {"inclusive": 1}),
        ("p", {"extra": 0}),
    ],
)
def test_invalid_policies(name, change):
    with pytest.raises(ValueError):
        ev.run_range("shared", "HOLD", 0, 1, policies={name: {**LOW, **change}}, **SEED)


def test_invalid_arrays():
    bad = np.full((1, 250, 6), np.nan)
    with pytest.raises(ValueError):
        ev.first_hits(bad, np.ones(6))
    with pytest.raises(ValueError):
        ev.first_hits(np.zeros((1, 250, 6)), np.ones(5))
    with pytest.raises(ValueError):
        ev.rank_cutoffs(bad[0])
    with pytest.raises(ValueError):
        ev.changed_paths(np.zeros((1, 250, 3)), [33], [0])
    with pytest.raises(ValueError):
        ev.changed_paths(np.zeros((1, 250, 4)), [33], [-1])


def test_entry_point(tmp_path):
    registry = tmp_path / "registry.json"
    registry.write_text('{"entropy_hex": "5eed", "namespace_prefix": [7, 5, 3]}')
    policies = tmp_path / "policies.json"
    policies.write_text(json.dumps(POLICIES))
    out = tmp_path / "alt.npz"
    common = ["--world", "shared", "--start", "1", "--stop", "4", "--batch", "2"]
    common += ["--registry", str(registry)]
    alt = [*common, "--split", "PILOT_ALT", "--policies", str(policies)]
    ev.main([*alt, "--out", str(out)])
    expected = ev.run_range("shared", "PILOT_ALT", 1, 4, policies=POLICIES, **SEED)
    with np.load(out, allow_pickle=False) as saved:
        assert_same(dict(saved), expected)
    content = out.read_bytes()
    with pytest.raises(FileExistsError):
        ev.main([*alt, "--out", str(out)])
    assert out.read_bytes() == content

    cal = tmp_path / "cal.npz"
    ev.main([*common, "--split", "CAL", "--calibration", "2", "--out", str(cal)])
    with np.load(cal, allow_pickle=False) as saved:
        assert set(saved.files) == {"bases", "maxima"}
        assert saved["maxima"].shape == (3, 6)

    entry = json.dumps(LOW)
    policies.write_text(f'{{"low": {entry}, "low": {entry}}}')
    missing = tmp_path / "missing.npz"
    with pytest.raises(ValueError, match="duplicate"):
        ev.main([*alt, "--out", str(missing)])
    assert not missing.exists()
