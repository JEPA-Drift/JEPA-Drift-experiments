"""C10c pair-scan contract tests: banks, causality, maxima calibration, Gaussian control, joint cutoff and proxy."""
import itertools

import numpy as np
import pytest

from experiments.task_extension_pair_scan import (
    ALPHA, FIT, STATS, STRATA, T, calibrate, coords, daily_channels, draw, equal_information_rho, gaussian_target,
    geometry, make_bank, maxima, pair_stats, rank_cutoff, rolling_scores,
)


def test_all_bank_counts_residual_pairs_and_keeps_c8_overlaps():
    """ALL has C(width-1, 2) residual pairs without PC1; C8 and FIT4 are unpruned subsets."""
    for width in (5, 8, 20):
        full, c8, fit4 = make_bank('ALL', width), make_bank('C8', width), make_bank('FIT4', width)
        assert len(full) == len(set(full)) == (width - 1) * (width - 2) // 2
        assert all(0 not in pair for pair in full) and sum(1 in pair for pair in full) == width - 2
        assert len(c8) == (width - 1) // 2 and set(c8) <= set(full)
        assert len(fit4) == 4 and set(fit4) <= set(full)


def test_scores_are_causal_prefix_window_sums():
    """Overwriting days after n leaves score n unchanged; changing day n changes it."""
    z, n = np.random.default_rng(3).standard_normal((300, 3)), 270
    base = rolling_scores(z, 32, chunk=64)
    later, now = z.copy(), z.copy()
    later[n + 1:] = 99.
    now[n] += 1.
    assert np.array_equal(rolling_scores(later, 32, chunk=64)[n], base[n])
    assert not np.allclose(rolling_scores(now, 32, chunk=64)[n], base[n])
    assert np.allclose(base[n], z[n - 31:n + 1].sum(0) / np.sqrt(32))


def test_maxima_cutoff_controls_risk_and_pooled_quantile_is_more_liberal():
    """On fresh null maxima (n=2000) the CAL cutoff keeps risk <= alpha; a pooled daily quantile does not."""
    rng = np.random.default_rng(11)
    cal_days, fresh = rng.standard_normal((400, 256, 4)), rng.standard_normal((400, 2000, 4)).max(-1)
    risk = np.mean(fresh > rank_cutoff(cal_days.max(-1))[:, None])
    pooled = np.quantile(cal_days.reshape(400, -1), 1 - ALPHA, axis=-1)
    assert risk <= ALPHA
    assert np.mean(fresh > pooled[:, None]) > risk


def test_gaussian_control_is_spd_with_unit_diagonal_and_exact_rho():
    """The control target is SPD, unit diagonal, and equals rho exactly on the selected pairs."""
    width, pairs = 12, ((1, 2), (3, 7), (4, 11))
    for rho, support in [(r, pairs) for r in (.3, -.3, .6, -.6)] + [(.6, make_bank('ALL', 12))]:
        target = gaussian_target(width, support, rho)
        assert np.linalg.eigvalsh(target).min() > 0 and np.array_equal(np.diag(target), np.ones(width))
        assert all(target[a, b] == rho == target[b, a] for a, b in support)
    with pytest.raises(ValueError):
        gaussian_target(width, make_bank('ALL', width), -.6)


def test_joint_cutoff_is_calibrated_once_on_joint_maxima():
    """Moving the JOINT CAL maxima moves only the JOINT cutoff."""
    rng = np.random.default_rng(5)
    cal = {s: {c: rng.gamma(3., size=256) for c in ('MAX', 'L2', 'JOINT')} for s in STRATA}
    before = calibrate(cal)
    for s in STRATA:
        cal[s]['JOINT'] = cal[s]['JOINT'] + 5.
    after = calibrate(cal)
    assert after['JOINT'] != before['JOINT']
    assert (after['MAX'], after['L2']) == (before['MAX'], before['L2'])


def test_joint_statistic_perturbation_moves_only_joint_cutoff():
    """Rescaling the JOINT statistic inside maxima moves the JOINT cutoff and leaves MAX and L2 cutoffs unchanged."""
    rng = np.random.default_rng(7)
    daily = {st: (rng.gamma(2., size=(256, 40)), rng.gamma(9., size=(256, 40))) for st in STRATA}
    before = calibrate({st: maxima(daily[st], (1., 1.)) for st in STRATA})
    after = calibrate({st: maxima(daily[st], (1., .25)) for st in STRATA})
    assert after['JOINT'] != before['JOINT']
    assert (after['MAX'], after['L2']) == (before['MAX'], before['L2'])


def test_equal_information_rho_equates_gaussian_pair_kl():
    """k disjoint pairs at rho_k satisfy k * log(1 - rho_k^2) = log(1 - rho_1^2), so their Gaussian KL is one pair's."""
    disjoint = ((1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 16))
    for rho, k in itertools.product((.3, -.3, .6, -.6), (1, 4, 8)):
        rho_k = equal_information_rho(rho, k)
        assert abs(k * np.log1p(-rho_k ** 2) - np.log1p(-rho ** 2)) <= 1e-12 and np.sign(rho_k) == np.sign(rho)
        kl = -.5 * np.linalg.slogdet(gaussian_target(20, disjoint[:k], rho_k))[1]
        assert abs(kl + .5 * np.log1p(-rho ** 2)) <= 1e-12
    assert equal_information_rho(.3, 1) == .3


def test_daily_channels_are_bit_identical_across_batch_sizes():
    """The same seeded paths give bit-identical daily MAX and L2 at batch and day chunk 64 and 256."""
    width = 8
    fit, pairs = draw('GAUSSIAN', 'FIT', 0, FIT, width), make_bank('ALL', width)
    geom = geometry(fit)
    norm = {s: (v.mean(0), v.std(0)) for s, v in pair_stats(coords(fit, geom), pairs).items()}
    paths = np.stack([draw('GAUSSIAN', 'CAL', r, T, width) for r in range(300)])
    small = daily_channels(paths, geom, pairs, norm, 32, batch=64, chunk=64)
    large = daily_channels(paths, geom, pairs, norm, 32, batch=256, chunk=256)
    assert all(np.array_equal(small[s][i], large[s][i], equal_nan=True) for s in STATS for i in (0, 1))
