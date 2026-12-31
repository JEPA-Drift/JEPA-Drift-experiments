import itertools
import math

import numpy as np
import pytest
from scipy import special, stats

from jepadrift.monitors import r4_ia_student as student

MAGNITUDE = math.sqrt(0.125)
PREDICTED_INCREMENTS = {4: 0.28954178847, 20: 0.32177671325}


def _paths(n_paths, horizon):
    k = np.arange(n_paths * horizon * 20, dtype=np.float64)
    return (3.0 * np.sin(1.7 * k + 0.013 * k * k)).reshape(n_paths, horizon, 20)


def _with_entry(value):
    paths = _paths(2, 3)
    paths[1, 2, 7] = value
    return paths


def _scalar_scores(path):
    patterns = list(itertools.product((-MAGNITUDE, MAGNITUDE), repeat=4))
    totals = [[0.0] * 16 for _ in range(3)]
    streams = [[], [], []]
    for day in path.tolist():
        x, v = day[:4], day[4:]
        x_sq = math.fsum(c * c for c in x)
        v_sq = math.fsum(c * c for c in v)
        for k, theta in enumerate(patterns):
            moved = math.fsum((c - s) ** 2 for c, s in zip(x, theta))
            totals[0][k] += 5.5 * (math.log(5.0 + x_sq) - math.log(5.0 + moved))
            totals[1][k] += 13.5 * (
                math.log(5.0 + v_sq + x_sq) - math.log(5.0 + v_sq + moved)
            )
            totals[2][k] += 0.5 * (x_sq - moved)
        for arm in range(3):
            peak = max(totals[arm])
            mass = math.fsum(math.exp(total - peak) for total in totals[arm])
            streams[arm].append(peak + math.log(mass) - math.log(16.0))
    return streams


def _quadrature(p, order):
    nodes, weights = np.polynomial.legendre.leggauss(order)
    phi = 0.25 * math.pi * (nodes + 1.0)
    psi = 0.5 * math.pi * (nodes + 1.0)
    phi_weight = 0.5 * math.pi * weights * np.sin(phi) ** (p - 1) * np.cos(phi) ** 6
    phi_weight /= special.beta(p / 2, 3.5)
    psi_weight = 0.5 * math.pi * weights * np.sin(psi) ** (p - 2)
    psi_weight /= special.beta((p - 1) / 2, 0.5)
    phi, psi = np.meshgrid(phi, psi, indexing="ij")
    return phi.ravel(), psi.ravel(), np.outer(phi_weight, psi_weight).ravel()


def test_patterns_are_the_sixteen_sign_choices():
    patterns = student.candidate_patterns()
    assert patterns.shape == (16, 4)
    assert patterns.dtype == np.float64
    expected = set(itertools.product((-MAGNITUDE, MAGNITUDE), repeat=4))
    assert set(map(tuple, patterns.tolist())) == expected


def test_increments_match_multivariate_student_log_density_differences():
    day = _paths(7, 1)[:, 0, :]
    increments = student.pattern_increments(day)
    for arm, p in ((0, 4), (1, 20)):
        scale = (5.0 / 7.0) * np.eye(p)
        null = stats.multivariate_t(np.zeros(p), scale, df=7).logpdf(day[:, :p])
        for k, theta in enumerate(student.candidate_patterns()):
            loc = np.concatenate([theta, np.zeros(p - 4)])
            shifted = stats.multivariate_t(loc, scale, df=7).logpdf(day[:, :p])
            np.testing.assert_allclose(
                increments[arm, :, k], shifted - null, rtol=0, atol=1e-11
            )


def test_scalar_implementation_matches_all_three_streams():
    assert student.ARMS == ("marginal", "conditional", "gaussian")
    paths = _paths(2, 3)
    scores = student.score_paths(paths)
    assert scores.shape == (3, 2, 3)
    assert scores.dtype == np.float64
    for i, path in enumerate(paths):
        np.testing.assert_allclose(
            scores[:, i], _scalar_scores(path), rtol=0, atol=1e-11
        )


def test_zero_shift_scores_are_exactly_zero():
    paths = _paths(3, 4)
    assert np.all(student.pattern_increments(paths[:, 0], 0.0) == 0.0)
    assert np.all(student.score_paths(paths, 0.0) == 0.0)


def test_pattern_persists_over_time():
    day = np.zeros(20)
    day[:4] = 2.0 * student.candidate_patterns()[5]
    paths = np.array([[day, day], [day, -day]])
    scores = student.score_paths(paths)
    assert np.all(scores[:, 0, 1] > 2.0 * scores[:, 0, 0])
    assert scores[2, 1, 1] == pytest.approx(-0.5, abs=1e-12)
    cumulative = np.cumsum(
        [student.pattern_increments(paths[:, t]) for t in range(2)], axis=0
    )
    expected = special.logsumexp(cumulative, axis=3) - math.log(16.0)
    np.testing.assert_allclose(
        scores, np.moveaxis(expected, 0, 2), rtol=0, atol=1e-12
    )


def test_permutations_within_blocks_leave_scores_unchanged():
    paths = _paths(3, 5)
    scores = student.score_paths(paths)
    order = [2, 0, 3, 1] + list(range(19, 3, -1))
    np.testing.assert_allclose(
        student.score_paths(paths[:, :, order]), scores, rtol=0, atol=1e-11
    )
    across = [4, 1, 2, 3, 0] + list(range(5, 20))
    assert not np.allclose(student.score_paths(paths[:, :, across]), scores)


def test_only_the_conditional_arm_uses_v():
    paths = _paths(3, 5)
    changed = paths.copy()
    changed[:, :, 4:] *= 2.0
    before = student.score_paths(paths)
    after = student.score_paths(changed)
    np.testing.assert_array_equal(after[[0, 2]], before[[0, 2]])
    assert np.all(after[1] != before[1])


@pytest.mark.parametrize("chunk", [1, 2, 3, 5, 8, 12])
def test_scores_are_identical_across_chunk_sizes(chunk):
    paths = _paths(13, 9)
    chunks = [
        student.score_paths(paths[start : start + chunk])
        for start in range(0, 13, chunk)
    ]
    np.testing.assert_array_equal(
        np.concatenate(chunks, axis=1), student.score_paths(paths)
    )


@pytest.mark.parametrize("p", [4, 20])
def test_quadrature_formula_reproduces_predicted_increment(p):
    values = []
    for order in (64, 96):
        phi, psi, weight = _quadrature(p, order)
        assert weight.sum() == pytest.approx(1.0, abs=1e-12)
        r, w, c = np.sin(phi) ** 2, np.cos(psi), 0.5 / 5.0
        ratio = c * (1.0 - r) + 2.0 * np.sqrt(c * r * (1.0 - r)) * w
        values.append(np.sum(weight * (7 + p) / 2 * np.log1p(ratio)))
    assert values[0] == pytest.approx(values[1], abs=1e-12)
    assert values[1] == pytest.approx(PREDICTED_INCREMENTS[p], abs=1e-9)


@pytest.mark.parametrize("arm, p", [(0, 4), (1, 20)])
def test_monitor_true_pattern_increment_has_predicted_mean(arm, p):
    phi, psi, weight = _quadrature(p, 64)
    k = 5
    theta = student.candidate_patterns()[k]
    along = theta / math.sqrt(0.5)
    across = np.array([theta[1], -theta[0], 0.0, 0.0]) / (math.sqrt(2.0) * MAGNITUDE)
    radius = math.sqrt(5.0) * np.tan(phi)
    day = np.zeros((phi.size, 20))
    day[:, :4] = theta + np.outer(radius * np.cos(psi), along)
    if p == 4:
        day[:, :4] += np.outer(radius * np.sin(psi), across)
    else:
        day[:, 4] = radius * np.sin(psi)
    mean = np.sum(weight * student.pattern_increments(day)[arm, :, k])
    assert mean == pytest.approx(PREDICTED_INCREMENTS[p], abs=1e-9)


@pytest.mark.parametrize(
    "paths",
    [
        _paths(2, 3).tolist(),
        _paths(2, 3).astype(np.float32),
        np.ma.array(_paths(2, 3)),
        _paths(2, 3)[0],
        _paths(2, 3)[:, :, :19],
        np.empty((0, 3, 20)),
        np.empty((2, 0, 20)),
        _with_entry(np.nan),
        _with_entry(np.inf),
        _with_entry(-np.inf),
        _with_entry(1e200),
    ],
)
def test_invalid_paths_are_rejected(paths):
    with pytest.raises(ValueError):
        student.score_paths(paths)


@pytest.mark.parametrize("magnitude", [-0.1, math.nan, math.inf, 1e200, 1, "0.1"])
def test_invalid_magnitudes_are_rejected(magnitude):
    with pytest.raises(ValueError):
        student.score_paths(_paths(1, 1), magnitude)


def test_first_crossings_handle_ties_misses_and_boundary_days():
    cutoffs = np.array([1.0, 2.0, 3.0])
    offsets = np.array(
        [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, -1.0, 0.0, 1.0],
            [-1.0, 0.0, 0.0, -1.0],
            [-1.0, 1.0, -1.0, 2.0],
        ]
    )
    result = student.first_crossings(cutoffs[:, None, None] + offsets, cutoffs)
    for arm in range(3):
        assert result.times[arm].tolist() == [1, 4, 4, 2]
        assert result.hits[arm].tolist() == [True, True, False, True]
        expected_maxima = cutoffs[arm] + np.array([1.0, 1.0, 0.0, 2.0])
        np.testing.assert_array_equal(result.maxima[arm], expected_maxima)


def test_first_crossings_apply_each_arm_cutoff_separately():
    scores = np.tile(np.array([0.0, 1.0, 2.0, 0.0]), (3, 1, 1))
    result = student.first_crossings(scores, np.array([-0.5, 0.0, 2.0]))
    assert result.times.tolist() == [[1], [2], [4]]
    assert result.hits.tolist() == [[True], [True], [False]]
    assert result.maxima.tolist() == [[2.0], [2.0], [2.0]]


@pytest.mark.parametrize(
    "scores, cutoffs",
    [
        (np.zeros((2, 1, 4)), np.zeros(3)),
        (np.zeros((3, 4)), np.zeros(3)),
        (np.zeros((3, 0, 4)), np.zeros(3)),
        (np.zeros((3, 1, 0)), np.zeros(3)),
        (np.zeros((3, 1, 4), dtype=np.float32), np.zeros(3)),
        (np.full((3, 1, 4), np.nan), np.zeros(3)),
        (np.zeros((3, 1, 4)), np.zeros(2)),
        (np.zeros((3, 1, 4)), np.zeros((3, 1))),
        (np.zeros((3, 1, 4)), np.array([0.0, np.nan, 0.0])),
        (np.zeros((3, 1, 4)), np.array([0.0, np.inf, 0.0])),
        (np.zeros((3, 1, 4)), [0.0, 0.0, 0.0]),
    ],
)
def test_malformed_crossing_inputs_are_rejected(scores, cutoffs):
    with pytest.raises(ValueError):
        student.first_crossings(scores, cutoffs)
