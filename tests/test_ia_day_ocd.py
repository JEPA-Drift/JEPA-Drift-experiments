"""ocd kernel: signed grid, hand-checked components, tail restart at equality, suffix-sum reference and access."""
import inspect
import math
from itertools import product

import numpy as np
import pytest

from experiments import ia_day_ocd as ocd

ROOT2, ROOT3 = math.sqrt(2.0), math.sqrt(3.0)


def reference(rows, beta):
    """(days, 3) components of one path from explicit suffix sums at the shortest maximizing tail of each anchor."""
    days, width = rows.shape
    last, hard = math.floor(math.log2(width)), math.sqrt(2.0 * math.log(width))
    out = np.zeros((days, 3))
    for day, level, sign, j in product(range(days), range(last + 2), (1.0, -1.0), range(width)):
        b = sign * beta / math.sqrt(2**level * math.log2(2 * width))
        totals = [rows[day + 1 - h:day + 1].sum(axis=0) for h in range(day + 2)]
        gains = [b * total[j] - 0.5 * b * b * h for h, total in enumerate(totals)]
        h = int(np.argmax(gains))
        z = np.delete(totals[h], j) / math.sqrt(max(h, 1))
        off = (np.sum(z * z), np.sum(z[np.abs(z) >= hard] ** 2)) if level <= last else (0.0, 0.0)
        out[day] = np.maximum(out[day], (gains[h], *off))
    return out


def test_grid_has_dyadic_pairs_and_one_extra_pair():
    """Width 4 has levels 0..2 in B and level 3 in B0, each with both signs."""
    magnitudes = 2.0 / np.sqrt(3.0 * np.array([1.0, 1.0, 2.0, 2.0, 4.0, 4.0, 8.0, 8.0]))
    np.testing.assert_allclose(ocd.signed_grid(4, 2.0), magnitudes * np.tile([1.0, -1.0], 4))


@pytest.mark.parametrize("rows, expected", (
    ([[3.0, 4.0], [3.0, -4.0]], [[4.0 * ROOT2 - 1.0, 16.0, 16.0], [6.0 * ROOT2 - 2.0, 9.0, 9.0]]),
    ([[3.0, 1.0, 1.0, 1.0]], [[2.0 * ROOT3 - 2.0 / 3.0, 11.0, 9.0]]),
    ([[0.4, 0.4]], [[0.2 * ROOT2 - 0.25, 0.0, 0.0]])))
def test_components_match_hand_values(rows, expected):
    """Anchors exclude themselves, small coordinates leave the sparse sum only and B0 enters the diagonal only."""
    np.testing.assert_allclose(ocd.ocd_path([rows], 2.0)[0], expected, atol=1e-12)


def test_tail_restarts_empty_at_equality():
    """At b = 1 the log-likelihood runs 1, 0, 1: the zero clears length and sums, so day 3 holds its own row only."""
    stream = ocd.OcdStream(1, 2, 2.0)
    assert stream.grid[2] == 1.0
    tails, sums = [], []
    for row in ([1.5, 2.0], [-0.5, 1.0], [1.5, -2.0]):
        stream.step([row])
        tails.append(stream.tails[0, 2, 0])
        sums.append(stream.sums[0, 2, 0].tolist())
    assert tails == [1.0, 0.0, 1.0] and sums == [[1.5, 2.0], [0.0, 0.0], [1.5, -2.0]]


def test_stream_matches_suffix_reference_and_is_causal():
    """Streaming equals the explicit suffix-sum reference, and a prefix gives the same scores as the full path."""
    rows = np.random.default_rng(3).standard_normal((2, 12, 3))
    rows[:, 5:, 0] += 1.5
    stream = ocd.OcdStream(2, 3, 1.0)
    streamed = np.stack([stream.step(rows[:, day]) for day in range(12)], axis=1)
    np.testing.assert_allclose(streamed, [reference(path, 1.0) for path in rows], rtol=1e-10, atol=1e-12)
    np.testing.assert_array_equal(ocd.ocd_path(rows, 1.0), streamed)
    np.testing.assert_array_equal(ocd.ocd_path(rows[:, :7], 1.0), streamed[:, :7])
    assert stream.tails.max() > 1.0


def test_access_is_rows_and_a_required_beta():
    """The scorer takes rows and an explicit positive beta, exactly the declared access, and nothing else."""
    parameters = inspect.signature(ocd.ocd_path).parameters
    assert list(parameters) == list(ocd.ACCESS) == ["rows", "beta"]
    assert parameters["beta"].default is inspect.Parameter.empty
    for beta in (0.0, -1.0, math.nan):
        with pytest.raises(ValueError):
            ocd.ocd_path(np.zeros((1, 2, 2)), beta)
