"""Focused synthetic tests for jepadrift.representations.normal_scores (R29-I02)."""
import math

import numpy as np
import pytest
from scipy.special import ndtri

from jepadrift.representations.normal_scores import fit_normal_scores

EXAMPLE_TRAIN = np.array([[2.0, -1.0, 5.0], [1.0, 0.0, 5.0], [4.0, 3.0, 5.0], [2.0, 10.0, 5.0]])
EXAMPLE_QUERY = np.array([[0.0, -1.0, 5.0], [2.0, 1.0, 4.0], [4.0, 10.0, 6.0], [3.0, 1e300, 5.0], [1.5, -1e300, 5.0]])
Z75, Z875 = 0.6744897501960817, 1.150349380376008
EXAMPLE_Z = np.array([[-Z875, -Z875, 0.0], [0.0, 0.0, -Z875], [Z875, Z875, Z875], [Z75, Z875, 0.0], [-Z75, -Z875, 0.0]])
EXAMPLE_LOWER = np.array([1, 1, 1])
EXAMPLE_UPPER = np.array([0, 1, 1])


def _data():
    """Quarter-integer grids: many ties, plus one query row beyond each TRAIN tail."""
    g = np.random.default_rng(np.random.SeedSequence(2902))
    train = g.integers(-12, 13, size=(40, 3)) / 4.0
    query = np.vstack([g.integers(-20, 21, size=(60, 3)) / 4.0, np.full((1, 3), -50.0), np.full((1, 3), 50.0)])
    return train, query


def _assert_same(a, b):
    assert np.array_equal(a.z, b.z)
    assert np.array_equal(a.lower_clipped, b.lower_clipped)
    assert np.array_equal(a.upper_clipped, b.upper_clipped)


def test_fixed_example():
    out = fit_normal_scores(EXAMPLE_TRAIN).transform(EXAMPLE_QUERY)
    assert out.z.dtype == np.float64
    np.testing.assert_allclose(out.z, EXAMPLE_Z, rtol=0, atol=1e-12)
    assert np.array_equal(out.lower_clipped, EXAMPLE_LOWER)
    assert np.array_equal(out.upper_clipped, EXAMPLE_UPPER)


def test_mid_distribution_with_ties_matches_direct_counts():
    train, query = _data()
    n = train.shape[0]
    out = fit_normal_scores(train).transform(query)
    left = (train[None] < query[:, None]).sum(axis=1)
    right = (train[None] <= query[:, None]).sum(axis=1)
    u = (left + right) / (2 * n)
    np.testing.assert_allclose(out.z, ndtri(np.clip(u, 0.5 / n, 1 - 0.5 / n)), rtol=0, atol=1e-12)
    assert np.array_equal(out.lower_clipped, (query < train.min(axis=0)).sum(axis=0))
    assert np.array_equal(out.upper_clipped, (query > train.max(axis=0)).sum(axis=0))
    assert (out.lower_clipped >= 1).all() and (out.upper_clipped >= 1).all()


@pytest.mark.parametrize("mapping", [lambda x: 2.5 * x - 3.0, lambda x: math.asinh((x - 0.5) / 0.7)],
                         ids=["affine", "asinh"])
def test_increasing_maps_leave_scores_unchanged(mapping):
    train, query = _data()
    apply = np.vectorize(mapping, otypes=[np.float64])
    _assert_same(fit_normal_scores(apply(train)).transform(apply(query)), fit_normal_scores(train).transform(query))


def test_extreme_finite_values_saturate():
    train, _ = _data()
    n, d = train.shape
    big = np.finfo(np.float64).max
    out = fit_normal_scores(train).transform(np.array([[-big] * d, [big] * d]))
    limit = ndtri(1 - 0.5 / n)
    np.testing.assert_allclose(out.z, [[-limit] * d, [limit] * d], rtol=0, atol=1e-12)
    assert np.array_equal(out.lower_clipped, [1] * d) and np.array_equal(out.upper_clipped, [1] * d)


def test_state_is_owned_and_frozen():
    train, query = _data()
    original, query_before = train.copy(), query.copy()
    fitted = fit_normal_scores(train)
    assert np.array_equal(train, original)
    before = fitted.transform(query)
    train[:] = 1e6
    fitted.transform(query + 100.0)
    _assert_same(fitted.transform(query), before)
    assert np.array_equal(fitted.sorted_train, np.sort(original, axis=0))
    assert np.array_equal(query, query_before)
    with pytest.raises(ValueError):
        fitted.sorted_train[0, 0] = 0.0
    with pytest.raises(ValueError):
        fitted.sorted_train.setflags(write=True)
    assert fitted.sorted_train.flags.f_contiguous


def test_batch_consistency():
    train, query = _data()
    fitted = fit_normal_scores(train)
    full = fitted.transform(query)
    rows = [fitted.transform(query[i:i + 1]) for i in range(query.shape[0])]
    assert np.array_equal(np.vstack([r.z for r in rows]), full.z)
    assert np.array_equal(sum(r.lower_clipped for r in rows), full.lower_clipped)
    assert np.array_equal(sum(r.upper_clipped for r in rows), full.upper_clipped)
    assert np.array_equal(fitted.transform(query[::-1]).z, full.z[::-1])


def test_empty_query():
    out = fit_normal_scores(EXAMPLE_TRAIN).transform(np.empty((0, 3)))
    assert out.z.shape == (0, 3) and out.z.dtype == np.float64
    assert np.array_equal(out.lower_clipped, [0, 0, 0]) and np.array_equal(out.upper_clipped, [0, 0, 0])


def test_integer_input_matches_float():
    query = np.array([[0, 1, 4], [2, 3, 5], [9, 11, 6]])
    _assert_same(fit_normal_scores(EXAMPLE_TRAIN.astype(np.int64)).transform(query),
                 fit_normal_scores(EXAMPLE_TRAIN).transform(query.astype(np.float64)))


def test_inputs_rejected():
    fitted = fit_normal_scores(EXAMPLE_TRAIN)
    bad = [EXAMPLE_TRAIN[0], EXAMPLE_TRAIN[None], EXAMPLE_TRAIN > 0, EXAMPLE_TRAIN.astype(complex),
           EXAMPLE_TRAIN.astype(object)]
    for value in (np.nan, np.inf, -np.inf):
        x = EXAMPLE_TRAIN.copy()
        x[1, 2] = value
        bad.append(x)
    for call, shapes in ((fit_normal_scores, ((0, 3), (1, 3), (4, 0))), (fitted.transform, ((2, 2), (2, 4), (0, 2)))):
        for x in bad + [np.zeros(shape) for shape in shapes]:
            with pytest.raises(ValueError):
                call(x)
        for x in (EXAMPLE_TRAIN.tolist(), np.ma.masked_array(EXAMPLE_TRAIN)):
            with pytest.raises(TypeError):
                call(x)
