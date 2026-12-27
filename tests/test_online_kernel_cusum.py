"""Contracts of the online kernel CUSUM port: hand values, author form, bounds, refusals and causal prefixes."""
from math import comb, log, sqrt

import numpy as np
import pytest

from jepadrift.monitors.online_kernel_cusum import FIT_MEDIAN, fit_kernel_cusum, score_kernel_cusum

FIXED = dict(bandwidth=1.0 / sqrt(2.0 * log(2.0)), bandwidth_provenance="test fixture: unit gap has kernel 1/2")
SMALL = dict(block_sizes=(3, 2), reference_blocks=2)


def _bits(text):
    return np.array([float(bit) for bit in text])[:, None]


FIT = _bits("101100011010")
MONITOR = _bits("110")


def _gauss(a, b, bandwidth):
    squared = np.sum(a * a, axis=1)[:, None] + np.sum(b * b, axis=1) - 2.0 * a @ b.T
    return np.exp(-np.maximum(squared, 0.0) / (2.0 * bandwidth ** 2))


def _author_form(pre, post, omega, blocks, bandwidth):
    """Direct transcription of the pinned MATLAB formulas with inclusive one-based row ranges."""
    def rows(sample, first, last):
        return sample[first - 1:last]

    def core(x, x_p, y, y_p):
        d1, d2, d3, d4 = (np.diag(_gauss(a, b, bandwidth)) for a, b in ((x, x_p), (y, y_p), (x, y_p), (x_p, y)))
        return d1 + d2 - d3 - d4

    m, b_max = len(pre), max(omega)
    n = m // 4
    eh_sq = np.mean(core(*(rows(pre, i * n + 1, (i + 1) * n) for i in range(4))) ** 2)
    n = m // 6
    x, x_p, y, y_p, x_pp, x_ppp = (rows(pre, i * n + 1, (i + 1) * n) for i in range(6))
    k1, k2 = core(x, x_p, y, y_p), core(x_pp, x_ppp, y, y_p)
    covh = np.mean(k1 * k2) - np.mean(k1) * np.mean(k2)
    sample = np.vstack([pre, post])
    reference = rows(sample, m - (blocks + 1) * b_max + 2, m - b_max + 1)
    output = []
    for t in range(m + 1, m + len(post) + 1):
        window, largest = rows(sample, t - b_max + 1, t), -np.inf
        for size in omega:
            statistic = 0.0
            for block in range(1, blocks + 1):
                p, q = window[-size:], rows(reference, (block - 1) * b_max + 1, block * b_max)[-size:]
                cross = _gauss(p, q, bandwidth)
                temp = _gauss(p, p, bandwidth) + _gauss(q, q, bandwidth) - cross - cross.T
                statistic += np.sum(2.0 * np.sum(temp - np.triu(temp), axis=0)) / size / (size - 1) / blocks
            statistic /= np.sqrt((eh_sq / blocks + (1.0 - 1.0 / blocks) * covh) / comb(size, 2))
            largest = max(largest, statistic)
        output.append((largest, statistic))
    return np.array(output).T


@pytest.mark.parametrize("scale", (FIXED, {}))
def test_hand_computed_binary_fixture(scale):
    state = fit_kernel_cusum(FIT, **SMALL, **scale)
    largest, last = score_kernel_cusum(state, MONITOR)
    np.testing.assert_allclose(largest, [0.0, 0.5 * sqrt(24 / 11), sqrt(72 / 11) / 6], rtol=0, atol=1e-12)
    np.testing.assert_allclose(last, [-0.5 * sqrt(24 / 11), 0.5 * sqrt(24 / 11), 0.0], rtol=0, atol=1e-12)
    if scale:
        np.testing.assert_allclose(state.variance, [11 / 72, 11 / 24], rtol=1e-12)
    else:
        assert (state.bandwidth, state.bandwidth_source) == (1.0, FIT_MEDIAN)


def test_last_output_follows_supplied_block_order():
    state = fit_kernel_cusum(FIT, block_sizes=(2, 3), reference_blocks=2, **FIXED)
    last = score_kernel_cusum(state, MONITOR)[1]
    np.testing.assert_allclose(last, [0.0, 0.0, sqrt(72 / 11) / 6], rtol=0, atol=1e-12)


def _gaussian_fixture():
    rng = np.random.default_rng(np.random.SeedSequence((8, 0)))
    pre, post = rng.normal(size=(241, 3)), rng.normal(0.5, 1.0, size=(12, 3))
    state = fit_kernel_cusum(pre, block_sizes=(5, 2, 4), reference_blocks=2, bandwidth=1.5, bandwidth_provenance="test")
    return pre, post, state


def test_port_matches_author_form():
    pre, post, state = _gaussian_fixture()
    expected = _author_form(pre, post, (5, 2, 4), 2, 1.5)
    np.testing.assert_allclose(np.array(score_kernel_cusum(state, post)), expected, rtol=0, atol=1e-10)


@pytest.mark.parametrize("count, first", ((11, 0), (12, 1)))
def test_reference_and_warm_start_boundary(count, first):
    fit = np.arange(float(count))[:, None]
    state = fit_kernel_cusum(fit, block_sizes=(2, 4), reference_blocks=2, **FIXED)
    np.testing.assert_array_equal(state.blocks.ravel(), np.arange(first, first + 8))
    np.testing.assert_array_equal(state.warm_start.ravel(), np.arange(first + 8, count))


@pytest.mark.parametrize("count, sizes, blocks", ((10, (2, 4), 2), (5, (2,), 1)))
def test_infeasible_history_is_refused(count, sizes, blocks):
    with pytest.raises(ValueError, match="at least"):
        fit_kernel_cusum(np.arange(float(count))[:, None], block_sizes=sizes, reference_blocks=blocks, **FIXED)


def test_degenerate_scales_are_refused():
    with pytest.raises(ValueError, match="variance"):
        fit_kernel_cusum(np.ones((12, 2)), **SMALL, **FIXED)
    with pytest.raises(ValueError, match="bandwidth"):
        fit_kernel_cusum(np.ones((12, 2)), **SMALL)
    with pytest.raises(ValueError, match="variance"):
        fit_kernel_cusum(_bits("101100001101"), **SMALL, **FIXED)


@pytest.mark.parametrize("change", (
    dict(bandwidth=0.0), dict(bandwidth=-1.0), dict(bandwidth=np.nan), dict(bandwidth=np.inf), dict(bandwidth=True),
    dict(bandwidth=1e-200), dict(bandwidth=1e200), dict(bandwidth=None), dict(bandwidth_provenance=None),
    dict(bandwidth_provenance=" "), dict(block_sizes=()), dict(block_sizes=(1, 2)), dict(block_sizes=(2.0, 3)),
    dict(reference_blocks=0), dict(reference_blocks=True)))
def test_invalid_parameters_are_refused(change):
    with pytest.raises(ValueError):
        fit_kernel_cusum(FIT, **{**SMALL, **FIXED, **change})


@pytest.mark.parametrize("rows", (np.full((12, 1), np.nan), np.full((12, 1), np.inf), np.ones(12), np.ones((0, 1))))
def test_invalid_rows_are_refused(rows):
    with pytest.raises(ValueError):
        fit_kernel_cusum(rows, **SMALL, **FIXED)
    with pytest.raises(ValueError):
        score_kernel_cusum(fit_kernel_cusum(FIT, **SMALL, **FIXED), rows)


def test_monitor_dimension_must_match_fit():
    with pytest.raises(ValueError, match="dimension"):
        score_kernel_cusum(fit_kernel_cusum(FIT, **SMALL, **FIXED), np.ones((3, 2)))


def test_scores_are_causal_prefixes():
    _, post, state = _gaussian_fixture()
    full = np.array(score_kernel_cusum(state, post))
    for ticks in (1, 7, 12):
        np.testing.assert_array_equal(np.array(score_kernel_cusum(state, post[:ticks])), full[:, :ticks])
    changed = post.copy()
    changed[7:] += 10.0
    altered = np.array(score_kernel_cusum(state, changed))
    np.testing.assert_array_equal(altered[:, :7], full[:, :7])
    assert (altered[0, 7:] != full[0, 7:]).all()
