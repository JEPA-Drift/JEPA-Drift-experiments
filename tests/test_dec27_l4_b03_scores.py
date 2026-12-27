"""Tests of the B03 score adapter against the IA R1 formulas written out tick by tick."""
import math

import numpy as np
import pytest

from experiments import dec27_l4_b03_scores as b03

BANK, TICKS, CUT = (16, 32, 64, 128), 220, 125
BOTH = pytest.mark.parametrize("arm", [b03.IDENTITY, b03.DIAGONAL])


def reference_metric(past):
    """Diagonal matrix of the shrunk full second moment of the 64 earlier rows of one tick."""
    identity = np.eye(past.shape[1])
    second = sum(np.outer(x, x) for x in past) / 64
    noise = (sum(float(x @ x) ** 2 for x in past) / 64 - np.sum(second ** 2)) / 64
    distance = np.sum((second - identity) ** 2)
    intensity = max(min(noise, distance) / distance, 1 / 64)
    return np.diag(np.diag(intensity * identity + (1 - intensity) * second))


def reference_path(rows, arm, windows=BANK):
    """Joint Page path of one (ticks, dim) path, with every mean and solve recomputed per tick."""
    ticks, dim = rows.shape
    state, path = dict.fromkeys(windows, 0.0), np.zeros(ticks)
    for row in range(64, ticks):
        metric = np.eye(dim) if arm == b03.IDENTITY else reference_metric(rows[row - 64:row])
        for window in windows:
            n = min(window, row)
            mean = rows[row - n:row].mean(axis=0)
            squared = mean @ np.linalg.solve(metric, mean)
            shrink = 1 - (dim - 2) / max(n * squared, dim - 2) if dim > 2 else 1.0
            theta = shrink * mean / max(1.0, shrink * math.sqrt(squared))
            tilt = np.linalg.solve(metric, theta)
            state[window] = max(0.0, state[window] + tilt @ rows[row] - theta @ tilt / 2)
        path[row] = max(state.values())
    return path


@pytest.fixture(scope="module")
def codes():
    """Read-only null, mean shift, doubled scale, common factor and weak constant drift paths."""
    rng = np.random.default_rng(20261227)
    rows = rng.standard_normal((5, TICKS, 8))
    rows[1, CUT:] += 0.8
    rows[2, CUT:] *= 2.0
    rows[3] = 0.5 * rows[3] + 1.2 * rng.standard_normal((TICKS, 1))
    rows[4] += 0.2
    rows.setflags(write=False)
    return rows


def test_pins():
    assert b03.IA_COMMIT == "b7cbfc8d0a2aa582f9338a0e747c2e5c63e1251c"
    assert (b03.KERNEL_FAMILY, tuple(b03.METRICS)) == ("LR_JS", ("RAW_LR_JS", "DIAGONAL_LR_JS"))
    assert (b03.WINDOWS, b03.RADIAL_CAP) == (BANK, 1.0)
    assert (b03.FIRST_TICK, b03.MEMORY) == (65, 64)


@BOTH
def test_source_formula_parity(arm, codes):
    expected = np.stack([reference_path(rows, arm) for rows in codes])
    path, valid = b03.score_arm(arm, codes)
    assert path.dtype == np.float64 and valid.dtype == bool and valid.all()
    assert path.shape == valid.shape == codes.shape[:2] and not path[:, :64].any()
    np.testing.assert_allclose(path, expected, rtol=1e-10, atol=1e-10)
    without = np.stack([reference_path(rows, arm, BANK[:3]) for rows in codes])
    assert (expected - without).max() > 1e-3


@BOTH
def test_zero_path_scores_zero(arm):
    path, valid = b03.score_arm(arm, np.zeros((2, 100, 8)))
    assert valid.all() and not path.any()


@BOTH
def test_capped_positive_control_and_predictable_clock(arm):
    """Rows of 3 give radius 1; a last row of 0 then costs 1/2, as it enters the increment only."""
    rows = np.full((1, 130, 8), 3.0)
    rows[0, -1] = 0.0
    variance = 1.0 if arm == b03.IDENTITY else 1 / 64 + 63 / 64 * 9
    path = b03.score_arm(arm, rows).path[0]
    step = math.sqrt(72 / variance) - 0.5
    np.testing.assert_allclose(path[64:129], step * np.arange(1, 66), rtol=1e-12)
    assert path[129] - path[128] == pytest.approx(-0.5, abs=1e-10)


@BOTH
def test_prefix_is_exactly_invariant(arm, codes):
    path = b03.score_arm(arm, codes).path
    changed = codes.copy()
    changed[:, CUT:] = 3.0 - 5.0 * changed[:, CUT:]
    found = b03.score_arm(arm, changed).path
    np.testing.assert_array_equal(found[:, :CUT], path[:, :CUT])
    assert (found[:, CUT:] != path[:, CUT:]).any(axis=1).all()
    for ticks in (80, CUT):
        short = b03.score_arm(arm, codes[:, :ticks]).path
        np.testing.assert_array_equal(short, path[:, :ticks])


@BOTH
def test_paths_and_memory_layout_are_independent(arm, codes):
    path = b03.score_arm(arm, codes).path
    for i in range(len(codes)):
        np.testing.assert_array_equal(b03.score_arm(arm, codes[i:i + 1]).path[0], path[i])
    np.testing.assert_array_equal(b03.score_arm(arm, np.asfortranarray(codes)).path, path)


@pytest.mark.parametrize("arm, huge", [(b03.IDENTITY, 1e200), (b03.DIAGONAL, 1e77)])
def test_overflow_is_causal_and_stays_in_its_path(arm, huge, codes):
    path = b03.score_arm(arm, codes).path
    changed = codes.copy()
    changed[0, CUT] = huge
    found = b03.score_arm(arm, changed)
    np.testing.assert_array_equal(found.path[0, :CUT], path[0, :CUT])
    np.testing.assert_array_equal(found.path[1:], path[1:])
    assert found.valid[1:].all() and found.valid[0, :CUT + 1].all()
    assert not found.valid[0, CUT + 1:].any() and np.isnan(found.path[0, CUT + 1:]).all()


@pytest.mark.parametrize("dim", [1, 2])
def test_low_dimensions_follow_the_source_or_fail(dim, codes):
    rows = codes[1, :, :dim]
    path = b03.score_arm(b03.IDENTITY, rows[None]).path[0]
    np.testing.assert_allclose(path, reference_path(rows, b03.IDENTITY), rtol=1e-10, atol=1e-10)
    with pytest.raises(ValueError, match="at least 65 ticks and 3 columns"):
        b03.score_arm(b03.DIAGONAL, rows[None])


GOOD = np.ones((2, 80, 8))
LAST = np.arange(GOOD.size).reshape(GOOD.shape) == GOOD.size - 1
BAD = {
    "list": GOOD.tolist(), "masked": np.ma.masked_array(GOOD, GOOD > 0),
    "float32": GOOD.astype(np.float32), "int64": GOOD.astype(np.int64),
    "bool": GOOD.astype(bool), "complex": GOOD.astype(complex), "object": GOOD.astype(object),
    "byte order": GOOD.astype(">f8"), "rank 2": GOOD[0], "rank 4": GOOD[None],
    "no path": GOOD[:0], "no column": GOOD[:, :, :0], "64 ticks": GOOD[:, :64],
    "nan": np.where(LAST, np.nan, GOOD), "inf": np.where(LAST, np.inf, GOOD)}


@BOTH
@pytest.mark.parametrize("name", BAD)
def test_unsupported_codes_are_rejected(arm, name):
    with pytest.raises(ValueError, match="codes must be|needs at least"):
        b03.score_arm(arm, BAD[name])


def test_unknown_arm_is_rejected():
    with pytest.raises(ValueError, match="arm must be one of"):
        b03.score_arm("LR_JS", GOOD)
