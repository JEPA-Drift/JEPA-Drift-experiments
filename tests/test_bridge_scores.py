"""Focused float64 checks of the NumPy LR-JS bridge scores, without assets."""
import numpy as np
import pytest

from jepadrift.monitors.bridge_scores import METRICS, lr_js_scores

DIMENSIONS = (4, 8)


def unit_scores(rows, metric):
    """Score already normalized rows with zero centre and unit scale."""
    dim = rows.shape[2]
    return lr_js_scores(rows, centre=np.zeros(dim), scale=np.ones(dim), metric=metric)


def hadamard_rows(dim, ticks):
    """Return one periodic sign path with past second moment I and full-period mean equal to the first axis."""
    matrix = np.ones((1, 1))
    while len(matrix) < dim:
        matrix = np.block([[matrix, matrix], [matrix, -matrix]])
    return np.tile(matrix, (ticks // dim, 1))[None]


def correlated_rows(paths, ticks, dim):
    """Return seeded correlated Gaussian rows with a late location shift."""
    rows = np.random.default_rng(7).normal(size=(paths, ticks, dim)) @ (np.eye(dim) + 0.4 * np.tri(dim, k=-1)).T
    rows[:, 80:] += 0.4
    return rows


def direct_scores(rows, metric):
    """Score one normalized path by explicit loops over days and windows."""
    dim, capital = rows.shape[1], dict.fromkeys((16, 32, 64, 128), 0.0)
    identity, scores = np.eye(dim), np.zeros(len(rows))
    for tick in range(64, len(rows)):
        outer = [np.outer(row, row) for row in rows[tick - 64:tick]]
        second = sum(outer) / 64
        noise = sum(np.sum((item - second) ** 2) for item in outer) / 64 ** 2
        intensity = max(min(1.0, noise / np.sum((second - identity) ** 2)), 1 / 64)
        covariance = intensity * identity + (1 - intensity) * second
        choices = {"identity": identity, "diagonal": covariance * identity, "full": covariance}
        precision = np.linalg.inv(choices[metric])
        for window in capital:
            past = rows[max(0, tick - window):tick]
            mean = past.mean(axis=0)
            length = mean @ precision @ mean
            shrink = max(0.0, 1 - (dim - 2) / (len(past) * length))
            theta = mean * min(shrink, 1 / np.sqrt(length))
            capital[window] = max(0.0, capital[window] + theta @ precision @ (rows[tick] - theta / 2))
        scores[tick] = max(capital.values())
    return scores


@pytest.mark.parametrize("dim, expected", [(4, 1023 / 2048), (8, 1015 / 2048)])
def test_identity_covariance_gives_equal_metrics(dim, expected):
    """Day 65 equals (1 - ((dim - 2) / 64)^2) / 2 and every metric agrees when the past second moment is I."""
    rows = hadamard_rows(dim, 160)
    anchor = unit_scores(rows, "identity")[0]
    assert anchor[0, 64] == pytest.approx(expected, rel=1e-12)
    assert (anchor[:, 64:] > 0.0).all()
    for metric in METRICS:
        np.testing.assert_allclose(unit_scores(rows, metric)[0], anchor, rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize("dim", DIMENSIONS)
def test_repeated_rows_match_closed_form(dim):
    """Constant rows of twos give C = I / 64 + 63 yy' / 64 and three distinct closed-form scores."""
    energy = 4.0 * dim
    lengths = {"identity": energy, "diagonal": 64 * energy / 253, "full": 64 * energy / (1 + 63 * energy)}
    for metric, length in lengths.items():
        factor = min(1 - (dim - 2) / (64 * length), 1 / np.sqrt(length))
        scores, _ = unit_scores(np.full((1, 65, dim), 2.0), metric)
        assert scores[0, 64] == pytest.approx(length * factor * (1 - factor / 2), rel=1e-10)


@pytest.mark.parametrize("metric", METRICS)
@pytest.mark.parametrize("dim", DIMENSIONS)
def test_correlated_rows_match_direct_reference(dim, metric):
    """Normalization, shrinkage, windows and Page capitals match an explicit reference on correlated rows."""
    rows = correlated_rows(2, 160, dim)
    centre, scale = np.linspace(-1.0, 1.0, dim), np.linspace(0.5, 2.0, dim)
    expected = np.stack([direct_scores(path, metric) for path in rows])
    scores, _ = lr_js_scores(centre + scale * rows, centre=centre, scale=scale, metric=metric)
    assert expected.max() > 0.0
    np.testing.assert_allclose(scores, expected, rtol=1e-10, atol=1e-10)


@pytest.mark.parametrize("metric", METRICS)
@pytest.mark.parametrize("dim", DIMENSIONS)
def test_changed_future_leaves_prefix_unchanged(dim, metric):
    """Scores through the cut ignore changed or removed later rows."""
    rows, cut = correlated_rows(2, 130, dim), 100
    changed = rows.copy()
    changed[:, cut:] = 5.0 - 3.0 * changed[:, cut:]
    scores, other = unit_scores(rows, metric)[0], unit_scores(changed, metric)[0]
    np.testing.assert_allclose(other[:, :cut], scores[:, :cut], rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(unit_scores(rows[:, :cut], metric)[0], scores[:, :cut], rtol=1e-12, atol=1e-12)
    assert not np.allclose(other[:, cut:], scores[:, cut:])


@pytest.mark.parametrize("metric", METRICS)
@pytest.mark.parametrize("dim", DIMENSIONS)
def test_first_valid_row_is_day_sixty_five(dim, metric):
    """Short prefixes hold zero placeholders and row 65 is the first valid positive score."""
    for ticks in (1, 64, 65, 70):
        scores, valid = unit_scores(np.full((2, ticks, dim), 2.0), metric)
        assert scores.dtype == np.float64 and valid.dtype == np.bool_
        assert scores.shape == valid.shape == (2, ticks)
        np.testing.assert_array_equal(valid, np.tile(np.arange(1, ticks + 1) >= 65, (2, 1)))
        np.testing.assert_array_equal(scores > 0.0, valid)


@pytest.mark.parametrize("metric", METRICS)
@pytest.mark.parametrize("dim", DIMENSIONS)
def test_batched_paths_are_isolated(dim, metric):
    """Each path scores the same alone and beside a path of much larger scale."""
    rows = correlated_rows(3, 100, dim)
    rows[1] *= 50.0
    scores = unit_scores(rows, metric)[0]
    for path in range(3):
        alone = unit_scores(rows[[path]], metric)[0]
        np.testing.assert_allclose(scores[[path]], alone, rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize("dim", (1, 2))
def test_low_dimension_is_not_shrunk(dim):
    """Constant halves score dim / 8 on day 65 because the past mean stays raw."""
    scores, _ = unit_scores(np.full((1, 65, dim), 0.5), "identity")
    assert scores[0, 64] == pytest.approx(dim / 8, rel=1e-12)


@pytest.mark.parametrize("override", [
    dict(codes=np.ones((65, 4))),
    dict(codes=np.ones((2, 0, 4))),
    dict(codes=np.ones((2, 65, 4), dtype=bool)),
    dict(codes=np.full((2, 65, 4), 1j)),
    dict(codes=np.full((2, 65, 4), np.nan)),
    dict(codes=np.full((2, 65, 4), 1e200)),
    dict(codes=np.full((2, 65, 4), 1e200), metric="identity"),
    dict(centre=np.zeros(3)),
    dict(centre=np.full(4, np.inf)),
    dict(scale=np.ones((1, 4))),
    dict(scale=np.array([1.0, 1.0, 1.0, 0.0])),
    dict(scale=-np.ones(4)),
    dict(scale=np.full(4, 1e-310)),
    dict(metric="FULL"),
    dict(metric=None),
])
def test_invalid_input_is_rejected(override):
    """Invalid shapes, types, values, metric names and overflowing arithmetic raise ValueError."""
    arguments = dict(codes=np.ones((2, 65, 4)), centre=np.zeros(4), scale=np.ones(4), metric="full")
    arguments.update(override)
    codes = arguments.pop("codes")
    with pytest.raises(ValueError):
        lr_js_scores(codes, **arguments)
