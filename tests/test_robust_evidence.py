import numpy as np
import pandas as pd
import pytest

from experiments.jepa_cond.robust_evidence import (
    CUSUM, FACTORS, MIX, epoch_log_cusum, family_log_factors, fit_magnitude_cdf, projections, student_log_density,
    student_shift_log_factors, unit_weights)
from experiments.jepa_cond.robust_signed import epoch_log_wealth


TOP = np.finfo(np.float64).max
EXTREME = np.array([0., 5e-324, -1e-300, .3, -.3, 1., -7., 1e154, -1e200, 1e300, -TOP, TOP])


def _rng(tag):
    return np.random.default_rng(np.random.SeedSequence([2026122051, 900, tag]))


def _fit(k):
    return _rng(0).standard_t(7, size=(400, k))


@pytest.mark.parametrize('name', FACTORS)
def test_reflected_factors_sum_to_two_even_for_huge_projections(name):
    a = EXTREME.reshape(1, -1, 1)
    b = family_log_factors(name, a, _fit(1))
    assert b.shape == (1, len(EXTREME), 2) and not np.isnan(b).any() and not np.isposinf(b).any()
    np.testing.assert_allclose(np.exp(b[..., 0]) + np.exp(b[..., 1]), 2., rtol=1e-12, atol=0)
    np.testing.assert_array_equal(family_log_factors(name, -a, _fit(1))[..., 0], b[..., 1])


def test_student_factor_matches_direct_likelihood_ratio_and_redescends():
    a, nu, delta = np.linspace(-6., 6., 49), 7., .3

    def density(x):
        return (1 + x * x / (nu - 2)) ** (-(nu + 1) / 2)

    expected = 2 * density(a - delta) / (density(a - delta) + density(-a - delta))
    got = np.exp(student_shift_log_factors(a.reshape(1, -1, 1), delta=delta, nu=nu))[0]
    np.testing.assert_allclose(got[:, 0], expected, rtol=1e-13)
    np.testing.assert_allclose(got[:, 1], 2 - expected, rtol=1e-12)
    assert np.isfinite(student_log_density(np.array([TOP, -TOP, 0.]))).all()
    np.testing.assert_allclose(np.exp(student_shift_log_factors(np.full((1, 1, 1), 1e300))), 1.)
    with np.errstate(over='raise', invalid='raise'):
        wide = student_shift_log_factors(np.full((1, 1, 1), TOP), delta=TOP, nu=np.nextafter(2., 3.))
    assert np.isfinite(wide).all()
    np.testing.assert_allclose(np.exp(wide).sum(axis=-1), 2.)
    with pytest.raises(ValueError):
        student_log_density(0., nu=2.)
    with pytest.raises(ValueError):
        student_shift_log_factors(a.reshape(1, -1, 1), delta=0.)


def test_fit_rank_uses_deterministic_mid_ranks():
    fit = np.array([[0.], [1.], [-1.], [2.]])
    values = np.array([0., 1., -1., 1.5, 3.]).reshape(1, -1, 1)
    expected = [1 / 8, 4 / 8, 4 / 8, 6 / 8, 1.]
    np.testing.assert_allclose(fit_magnitude_cdf(values, fit)[0, :, 0], expected)
    np.testing.assert_array_equal(fit_magnitude_cdf(values, fit[::-1]), fit_magnitude_cdf(values, fit))
    with pytest.raises(ValueError):
        family_log_factors('RANK', values)


def test_inherited_mixture_and_cusum_match_tiny_direct_recurrence():
    b = _rng(1).normal(scale=.4, size=(2, 5, 3))
    paths, days, experts = b.shape
    mixture, cusum = np.empty((paths, days)), np.empty((paths, days))
    for p in range(paths):
        for t in range(days):
            sums = [b[p, s:t + 1, k].sum() for k in range(experts) for s in range(t + 1)]
            total = sum(np.exp(sums)) + experts * (days - 1 - t)
            mixture[p, t] = np.log(total / (days * experts))
            cusum[p, t] = max(0., *sums)
    np.testing.assert_allclose(epoch_log_wealth(b), mixture, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(epoch_log_cusum(b), cusum, rtol=1e-12, atol=1e-12)


def test_prefix_invariance_of_projections_factors_and_accumulators():
    rng, p, cut = _rng(2), 5, 23
    root = rng.standard_normal((p, p))
    static, basis = root @ root.T + p * np.eye(p), rng.standard_normal((p, 3))
    weights = unit_weights(static, basis)
    np.testing.assert_allclose(np.diag(weights.T @ static @ weights), 1.)
    x = rng.standard_normal((4, 40, p))
    y = x.copy()
    y[:, cut:] = 1e3 * rng.standard_t(1, size=(4, 40 - cut, p))
    fit = projections(rng.standard_normal((8, 60, p)), weights)
    seen, altered = projections(x, weights), projections(y, weights)
    for view in seen:
        np.testing.assert_array_equal(seen[view][:, :cut], altered[view][:, :cut])
        for factor in FACTORS:
            left, right = (family_log_factors(factor, v[view], fit[view]) for v in (seen, altered))
            np.testing.assert_array_equal(left[:, :cut], right[:, :cut])
            for accumulate in (epoch_log_wealth, epoch_log_cusum):
                np.testing.assert_array_equal(accumulate(left)[:, :cut], accumulate(right)[:, :cut])


def test_runner_smoke_on_fresh_f4_t7(tmp_path):
    from experiments.jepa_cond import robust_evidence_sim as sim

    sim.run(tmp_path, 'f4t7', null_paths=99, alt_bases=2)
    metrics = pd.read_csv(tmp_path / 'c1_f4t7_metrics.csv', float_precision='round_trip')
    pairs = pd.read_csv(tmp_path / 'c1_f4t7_pairs.csv', float_precision='round_trip')
    assert set(metrics['role']) == {'HOLD', 'ALT'}
    assert set(metrics['factor']) == set(FACTORS) and set(metrics['accumulator']) == {MIX, CUSUM}
    assert (metrics.loc[metrics['calibration'] == 'VILLE_CCS', 'accumulator'] == MIX).all()
    assert set(pairs['effect']) == {'FACTOR', 'ACCUMULATOR'}
    assert metrics[['cal_paths', 'hold_paths', 'alt_bases']].iloc[0].tolist() == [99, 99, 2]
