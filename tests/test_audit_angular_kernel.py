"""Deterministic targeted tests for experiments/audit_angular_kernel.py; no Monte Carlo benchmark."""
import importlib.util
import math
import sys
from pathlib import Path

import numpy as np
import pytest

_PATH = Path(__file__).resolve().parents[1] / 'experiments' / 'audit_angular_kernel.py'
_SPEC = importlib.util.spec_from_file_location('audit_angular_kernel', _PATH)
K = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = K
_SPEC.loader.exec_module(K)

X = np.array([1., -2., .5, 3e-3, 0., 0., 7., -1e-5, 4., -.25])
Y = np.array([2., 3., -.5, 1e-3, 0., 1.5, 0., -2e-5, 4., 6.])
B = np.array([[2., .3, 0.], [.3, 1., .2], [0., .2, .5]])
C = np.array([[1., .1, .1], [.1, 1.5, 0.], [.1, 0., .8]])
EIGHT = tuple((a, a + 1) for a in range(1, 17, 2))
DAYS = 375


def _days_scores(*hit_days, leading=(1,)):
    """Zero scores of shape (*leading, 375) equal to 1 on the given 1-based physical days."""
    scores = np.zeros((*leading, DAYS))
    for day in hit_days:
        scores[..., day - 1] = 1.
    return scores


def _angular_kl(rho, points=4096):
    """KL_A(rho || 0) and total mass by the periodic trapezoidal rule in theta with A = sin(2 theta)."""
    theta = 2 * np.pi * np.arange(points) / points
    llr = K.angular_log_ratio(K.angular_pair(np.cos(theta), np.sin(theta)).value, rho)
    ratio = np.exp(llr)
    return float(np.mean(ratio * llr)), float(np.mean(ratio))


def test_angular_pair_values_and_zero_convention():
    out = K.angular_pair([1., 1., 1., 0., 3.], [1., -1., 0., 0., 4.])
    np.testing.assert_allclose(out.value, [1., -1., 0., 0., .96], rtol=0, atol=1e-15)
    np.testing.assert_array_equal(out.zero_vector, [False, False, False, True, False])
    assert out.value[3] == K.ZERO_VECTOR_CONVENTION == 0.
    assert out.value.dtype == np.float64 and np.isfinite(out.value).all()


def test_angular_pair_is_stable_at_extreme_scales():
    out = K.angular_pair([1e200, 1e-300, 1e300, 5e-324], [1e200, -1e-300, 1e-300, 5e-324])
    np.testing.assert_array_equal(out.value[[0, 1, 3]], [1., -1., 1.])
    assert abs(out.value[2]) < 1e-300 and np.isfinite(out.value).all() and not out.zero_vector.any()


@pytest.mark.parametrize('bad', [np.nan, np.inf, -np.inf])
def test_angular_pair_rejects_nonfinite(bad):
    with pytest.raises(ValueError):
        K.angular_pair([1., bad], [1., 2.])
    with pytest.raises(ValueError):
        K.angular_pair([1., 2.], [bad, 2.])


def test_angular_pair_rejects_non_numeric_empty_and_unbroadcastable():
    for x, y in (([True], [1.]), (['a'], [1.]), ([], []), ([1., 2.], [1., 2., 3.])):
        with pytest.raises(ValueError):
            K.angular_pair(x, y)


@pytest.mark.parametrize('power', [-300, -40, -1, 1, 7, 40, 300])
def test_radial_invariance_is_bitwise_for_exact_scalings(power):
    r = 2. ** power
    base, scaled = K.angular_pair(X, Y), K.angular_pair(r * X, r * Y)
    np.testing.assert_array_equal(scaled.value, base.value)
    np.testing.assert_array_equal(scaled.zero_vector, base.zero_vector)
    signs, scaled_signs = np.sign(X) * np.sign(Y), np.sign(r * X) * np.sign(r * Y)
    np.testing.assert_array_equal(K.sign_log_ratio(scaled_signs, .6), K.sign_log_ratio(signs, .6))


def test_radial_invariance_for_general_positive_radii():
    radius = np.array([.3, 1.7, 1e3, 1e-4, 5., 9., 2.2, 1e6, 3.3, .01])
    base, scaled = K.angular_pair(X, Y), K.angular_pair(radius * X, radius * Y)
    np.testing.assert_allclose(scaled.value, base.value, rtol=0, atol=4e-15)
    np.testing.assert_array_equal(scaled.zero_vector, base.zero_vector)
    signs, scaled_signs = np.sign(X) * np.sign(Y), np.sign(radius * X) * np.sign(radius * Y)
    np.testing.assert_array_equal(K.sign_log_ratio(scaled_signs, .3), K.sign_log_ratio(signs, .3))


@pytest.mark.parametrize('rho', [-.9, -.6, -.3, 0., .3, .6, .9])
def test_log_ratios_vanish_when_alternative_equals_reference(rho):
    a = np.linspace(-1., 1., 41)
    np.testing.assert_array_equal(K.angular_log_ratio(a, rho, rho), np.zeros_like(a))
    np.testing.assert_array_equal(K.sign_log_ratio([-1., 0., 1.], rho, rho), np.zeros(3))


def test_angular_log_ratio_matches_density_ratio_and_reference_shift():
    a = np.linspace(-1., 1., 21)
    for rho in (-.6, -.3, .3, .6):
        expected = np.log(np.sqrt(1 - rho ** 2) / (1 - rho * a))
        np.testing.assert_allclose(K.angular_log_ratio(a, rho), expected, rtol=1e-13, atol=1e-14)
    shifted = K.angular_log_ratio(a, .6, -.3)
    np.testing.assert_allclose(shifted, K.angular_log_ratio(a, .6) - K.angular_log_ratio(a, -.3), rtol=0, atol=1e-14)
    grid = K.angular_log_ratio(a[:, None], np.array([-.6, -.3, .3, .6]))
    assert grid.shape == (21, 4) and np.isfinite(grid).all()


def test_angular_log_ratio_roundoff_clipping_and_rejections():
    edge = np.array([np.nextafter(1., 2.), np.nextafter(-1., -2.)])
    np.testing.assert_array_equal(K.angular_log_ratio(edge, .6), K.angular_log_ratio([1., -1.], .6))
    for a, rho1, rho0 in ((1.001, .6, 0.), (np.nan, .6, 0.), (.5, 1., 0.), (.5, .6, -1.), (.5, np.inf, 0.),
                          (.5, True, 0.)):
        with pytest.raises(ValueError):
            K.angular_log_ratio(a, rho1, rho0)


@pytest.mark.parametrize('rho, documented', [(.6, .11778304), (-.6, .11778304), (.3, .02385560), (-.3, .02385560)])
def test_angular_information_by_periodic_quadrature_and_closed_identity(rho, documented):
    kl, mass = _angular_kl(rho)
    q = abs(rho) / (1 + math.sqrt(1 - rho * rho))
    assert abs(mass - 1.) < 1e-13
    assert abs(kl + math.log1p(-q * q)) < 1e-13
    assert abs(kl - documented) < 1e-8
    if abs(rho) == .6:
        assert abs(kl - .117783035656) < 1e-12
        assert abs(-.5 * math.log1p(-rho * rho) - .22314355131) < 1e-10


def test_angular_information_scipy_quadrature_if_available():
    integrate = pytest.importorskip('scipy.integrate')

    def integrand(theta):
        llr = float(K.angular_log_ratio(math.sin(2 * theta), .6))
        return math.exp(llr) * llr / (2 * math.pi)

    value, _ = integrate.quad(integrand, 0., 2 * math.pi, epsabs=1e-14, epsrel=1e-13, limit=200)
    assert abs(value - .117783035656) < 1e-11


def test_sign_information_at_rho_06_by_exact_orthant_law():
    m = 2 * math.asin(.6) / math.pi
    up, down = K.sign_log_ratio([1., -1.], .6)
    kl = (1 + m) / 2 * up + (1 - m) / 2 * down
    assert abs(kl - ((1 + m) * math.log1p(m) + (1 - m) * math.log1p(-m)) / 2) < 1e-15
    assert abs(kl - .08643345) < 1e-8
    points = 1 << 16
    theta = 2 * np.pi * (np.arange(points) + .5) / points
    density = np.sqrt(1 - .36) / (1 - .6 * np.sin(2 * theta))
    assert abs(np.mean(density * (np.sin(2 * theta) > 0)) - (1 + m) / 2) < 1e-8


def test_sign_ties_deterministic_convention_and_independent_fair_randomisation():
    s = np.array([1., 0., -1., 0., 0., 1.])
    deterministic = K.sign_log_ratio(s, .6)
    assert deterministic[1] == deterministic[3] == deterministic[4] == 0.
    m = 2 * math.asin(.6) / math.pi
    randomised = K.sign_log_ratio(s, .6, tie_rng=np.random.default_rng(20261220))
    draws = 2. * np.random.default_rng(20261220).integers(0, 2, size=3) - 1.
    np.testing.assert_array_equal(randomised[[0, 2, 5]], deterministic[[0, 2, 5]])
    np.testing.assert_allclose(randomised[[1, 3, 4]], np.log1p(m * draws), rtol=0, atol=1e-15)
    flipped = K.sign_log_ratio(-s, .6, tie_rng=np.random.default_rng(20261220))
    np.testing.assert_array_equal(flipped[[1, 3, 4]], randomised[[1, 3, 4]])
    grid = K.sign_log_ratio(s[:, None], np.array([.3, .6]), tie_rng=np.random.default_rng(1))
    assert grid.shape == (6, 2)
    np.testing.assert_array_equal(np.sign(grid[[1, 3, 4], 0]), np.sign(grid[[1, 3, 4], 1]))
    for bad, rng in (([.5], None), ([np.nan], None), ([1.], 7)):
        with pytest.raises(ValueError):
            K.sign_log_ratio(bad, .6, tie_rng=rng)


def test_gaussian_covariance_kl_closed_forms():
    assert K.gaussian_covariance_kl(B, B) == pytest.approx(0., abs=1e-14)
    ratio, scale = np.array([2., .5, 3.]), np.array([1., 2., 4.])
    expected = .5 * float(np.sum(ratio - 1 - np.log(ratio)))
    assert K.gaussian_covariance_kl(np.diag(ratio * scale), np.diag(scale)) == pytest.approx(expected, rel=1e-13)
    reference = .5 * (np.trace(np.linalg.inv(C) @ B) - 3 + np.linalg.slogdet(C)[1] - np.linalg.slogdet(B)[1])
    assert K.gaussian_covariance_kl(B, C) == pytest.approx(reference, rel=1e-12)


def test_gaussian_covariance_kl_rejects_invalid_matrices():
    eye = np.eye(3)
    bad = (np.array([[1., .5, 0.], [0., 1., 0.], [0., 0., 1.]]), np.diag([1., 1., -1.]), np.diag([1., 1., 0.]),
           np.ones((3, 2)), np.eye(2), np.diag([1., np.nan, 1.]), np.diag([1., 1., 1e-14]))
    for matrix in bad:
        with pytest.raises(ValueError):
            K.gaussian_covariance_kl(matrix, eye)
        with pytest.raises(ValueError):
            K.gaussian_covariance_kl(eye, matrix)


@pytest.mark.parametrize('sign, expected', [(1., .14573341), (-1., .80829128)])
def test_overlapping_equicorrelated_target_breaks_equal_information(sign, expected):
    width, rho = 20, .6
    pairs = [(a, b) for a in range(1, width) for b in range(a + 1, width)]
    rho_k = math.sqrt(-math.expm1(math.log1p(-rho * rho) / len(pairs)))
    assert len(pairs) == 171 and abs(rho_k - .0510535342) < 1e-10
    target = np.eye(width)
    target[1:, 1:] += sign * rho_k * (np.ones((width - 1, width - 1)) - np.eye(width - 1))
    assert abs(K.gaussian_covariance_kl(target, np.eye(width)) - expected) < 1e-8
    assert abs(expected + .5 * math.log1p(-rho * rho)) > .07
    with pytest.raises(ValueError):
        K.disjoint_correlation_target(width, pairs, sign * rho)


@pytest.mark.parametrize('rho', [.3, -.3, .6, -.6])
def test_disjoint_target_is_spd_and_equalises_gaussian_kl(rho):
    kl_pair, eye = -.5 * math.log1p(-rho * rho), np.eye(20)
    one = K.disjoint_correlation_target(20, ((5, 11),), rho)
    eight = K.disjoint_correlation_target(20, EIGHT, rho)
    rho_8 = math.copysign(math.sqrt(1 - (1 - rho ** 2) ** (1 / 8)), rho)
    for target, support, value in ((one, ((5, 11),), rho), (eight, EIGHT, rho_8)):
        np.testing.assert_array_equal(target, target.T)
        np.testing.assert_array_equal(np.diag(target), np.ones(20))
        assert np.linalg.eigvalsh(target).min() > 0
        off = target - eye
        assert all(off[a, b] == pytest.approx(value, rel=1e-13) for a, b in support)
        assert np.count_nonzero(off) == 2 * len(support)
        assert K.gaussian_covariance_kl(target, eye) == pytest.approx(kl_pair, rel=1e-12)
    assert abs(K.gaussian_covariance_kl(eight, eye) - K.gaussian_covariance_kl(one, eye)) < 1e-12
    assert np.abs(eight[0]).sum() == 1.


def test_disjoint_target_rejects_overlap_and_invalid_input():
    cases = (((1, 2), (2, 3)), ((1, 2), (1, 2)), ((1, 2), (2, 1)), ((3, 3),), ((1, 20),), ((-1, 2),), (),
             ((1, 2, 3),), ((1., 2),), 5)
    for pairs in cases:
        with pytest.raises(ValueError):
            K.disjoint_correlation_target(20, pairs, .6)
    for width, rho in ((True, .6), (1, .6), (20., .6), (20, 1.), (20, np.nan), (20, [.3, .6])):
        with pytest.raises(ValueError):
            K.disjoint_correlation_target(width, ((1, 2),), rho)


def test_cusum_clock_and_recursion():
    increments = np.empty((2, 80, 3))
    increments[:, :32] = np.nan
    increments[:, 32:64] = 1e9
    increments[:, 64:] = np.linspace(-1., 1.5, 2 * 16 * 3).reshape(2, 16, 3)
    out = K.cusum_from_increments(increments)
    assert out.shape == increments.shape and (out[:, :64] == -np.inf).all()
    np.testing.assert_array_equal(out[:, 64], np.maximum(0., increments[:, 64]))
    state = np.zeros((2, 3))
    for t in range(64, 80):
        state = np.maximum(0., state + increments[:, t])
        np.testing.assert_array_equal(out[:, t], state)
    assert (out[:, 64:] >= 0).all() and np.isfinite(out[:, 64:]).all()


def test_cusum_rejects_invalid_input():
    good = np.zeros((1, 70, 2))
    bad_tail = good.copy()
    bad_tail[0, 64, 0] = np.inf
    for array, first in ((np.zeros((70, 2)), 64), (bad_tail, 64), (good, 71), (good, -1), (good, True),
                         (good.astype(bool), 64)):
        with pytest.raises(ValueError):
            K.cusum_from_increments(array, first)
    assert (K.cusum_from_increments(good, 70) == -np.inf).all()


def test_no_evidence_or_alarm_before_day_65():
    increments = np.full((1, DAYS, 1), -1.)
    increments[0, :64, 0] = 1e9
    cusum = K.cusum_from_increments(increments)
    assert (cusum[0, :64, 0] == -np.inf).all() and (cusum[0, 64:, 0] == 0.).all()
    out = K.first_hit_outcomes(cusum[..., 0], 0.)
    assert bool(out['no_alarm'][0]) and not bool(out['alarm'][0])
    warm = _days_scores(64)
    warm[0, :63] = np.nan
    assert bool(K.first_hit_outcomes(warm, .5)['no_alarm'][0])


def test_suffix_changes_never_alter_a_prefix():
    increments = np.sin(1.3 * np.arange(3 * DAYS * 4)).reshape(3, DAYS, 4) + .05
    changed = increments.copy()
    changed[:, 200:] = 3. - changed[:, 200:]
    left, right = K.cusum_from_increments(increments), K.cusum_from_increments(changed)
    np.testing.assert_array_equal(left[:, :200], right[:, :200])
    assert not np.array_equal(left[:, 200:], right[:, 200:])
    threshold = float(left[:, 64:150].max()) / 2
    first, second = (K.first_hit_outcomes(x.max(-1), threshold) for x in (left, right))
    early = (first['alarm_day'] > 0) & (first['alarm_day'] <= 200)
    assert early.any()
    np.testing.assert_array_equal(first['alarm_day'][early], second['alarm_day'][early])


@pytest.mark.parametrize('day, category, loss', [
    (64, 'no_alarm', 125), (65, 'prealarm', 125), (125, 'prealarm', 125), (126, 'useful', 1),
    (250, 'useful', 125), (251, 'late', 125), (None, 'no_alarm', 125)])
def test_first_hit_outcome_days(day, category, loss):
    out = K.first_hit_outcomes(_days_scores(*(() if day is None else (day,))), .5)
    categories = ('prealarm', 'useful', 'late', 'no_alarm')
    assert [bool(out[c][0]) for c in categories] == [c == category for c in categories]
    assert int(out['loss'][0]) == loss
    assert int(out['alarm_day'][0]) == (-1 if category == 'no_alarm' else day)
    assert bool(out['alarm'][0]) == (category != 'no_alarm')
    if category == 'useful':
        assert out['delay'][0] == loss
    else:
        assert np.isnan(out['delay'][0])


def test_first_hit_only_without_onset_reset():
    out = K.first_hit_outcomes(_days_scores(65, 130, 300), .5)
    assert int(out['alarm_day'][0]) == 65 and bool(out['prealarm'][0]) and not bool(out['useful'][0])
    assert int(out['loss'][0]) == 125


def test_strict_threshold_equality_is_not_an_alarm():
    assert bool(K.first_hit_outcomes(np.full((1, DAYS), 2.), 2.)['no_alarm'][0])
    increments = np.full((1, DAYS, 1), -1.)
    increments[0, 125:133, 0] = .25
    cusum = K.cusum_from_increments(increments)[..., 0]
    assert cusum.max() == 2.
    assert bool(K.first_hit_outcomes(cusum, 2.)['no_alarm'][0])
    out = K.first_hit_outcomes(cusum, float(np.nextafter(2., 0.)))
    assert int(out['alarm_day'][0]) == 133 and bool(out['useful'][0]) and int(out['loss'][0]) == 8


def test_deterministic_positive_detection_and_null_controls():
    angular = np.zeros((1, DAYS, 1))
    angular[0, 125:, 0] = .9
    cusum = K.cusum_from_increments(K.angular_log_ratio(angular, .6))
    assert (cusum[0, 64:125, 0] == 0.).all()
    gain = .5 * math.log1p(-.36) - math.log1p(-.54)
    steps = int(np.argmax(np.cumsum(np.full(DAYS, gain)) > 5.)) + 1
    assert steps == 10
    out = K.first_hit_outcomes(cusum.max(-1), 5.)
    assert bool(out['useful'][0]) and int(out['alarm_day'][0]) == 125 + steps and int(out['loss'][0]) == steps
    null = K.cusum_from_increments(K.angular_log_ratio(np.zeros((1, DAYS, 1)), .6))
    assert bool(K.first_hit_outcomes(null.max(-1), 5.)['no_alarm'][0])


def test_sign_pairs_stay_grouped_as_runner_metadata():
    scores = np.zeros((3, 2, DAYS))
    scores[0, 0, 129] = scores[0, 1, 140] = scores[1, 0, 70] = 1.
    out = K.first_hit_outcomes(scores, .5)
    assert all(np.shape(value) == (3, 2) for value in out.values())
    np.testing.assert_array_equal(out['useful'], [[True, True], [False, False], [False, False]])
    np.testing.assert_array_equal(out['prealarm'], [[False, False], [True, False], [False, False]])
    np.testing.assert_array_equal(out['useful'].mean(axis=1), [1., 0., 0.])


def test_first_hit_outcomes_rejects_invalid_input():
    good = np.zeros((2, DAYS))
    nan_scored, pos_inf = good.copy(), good.copy()
    nan_scored[0, 64] = np.nan
    pos_inf[1, 300] = np.inf
    for scores, threshold in ((nan_scored, 1.), (pos_inf, 1.), (good, np.nan), (good, True), (good, '1'),
                              (np.zeros((2, 200)), 1.), (good.astype(bool), 1.)):
        with pytest.raises(ValueError):
            K.first_hit_outcomes(scores, threshold)
    for kwargs in ({'first_day': 0}, {'first_day': 127}, {'horizon': 0}, {'horizon': 251}):
        with pytest.raises(ValueError):
            K.first_hit_outcomes(good, 1., **kwargs)
