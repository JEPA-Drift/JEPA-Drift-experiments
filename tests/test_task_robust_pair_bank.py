import numpy as np
import pytest

from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.jepa_cond.temporal import CONTEXT
from experiments.pca_ia_matched_transfer import LENGTH, ONSET
from experiments.task_robust_covariance_bank import WEAK_RHO, angular_cross_product
from experiments.task_robust_pair_bank import (
    ALPHA, STRONG_RHO, bank_statistic, declared_mixing, joint_boundary, pair_bank, pair_name, pair_streams,
    sparse_pair,
)


def _geometry(width, seed):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    return rng, np.linalg.qr(rng.standard_normal((width, width)))[0], np.geomspace(4., .25, width)


def test_bank_is_fixed_adjacent_pairs_after_pc1_from_the_width_only():
    assert pair_bank(7) == pair_bank(8) == ((1, 2), (3, 4), (5, 6))
    assert [pair_name(pair) for pair in pair_bank(5)] == ['PC2_PC3', 'PC4_PC5']
    bank = pair_bank(50)
    axes = [axis for pair in bank for axis in pair]
    assert len(bank) == 24 and bank[-1] == (47, 48) and 0 not in axes and len(set(axes)) == len(axes)
    target = sparse_pair(bank)
    assert target in bank and target != bank[0]
    with pytest.raises(ValueError):
        sparse_pair(pair_bank(4))


@pytest.mark.parametrize('rho', (WEAK_RHO, STRONG_RHO))
def test_declared_pair_mixing_is_spd_with_unit_marginals_on_iid_gaussian_base(rho):
    width, pair = 7, (3, 4)
    rng, basis, variance = _geometry(width, 8801)
    physical = (np.eye(width) * np.sqrt(variance)) @ basis.T
    units = np.repeat(physical[:, None, :], LENGTH, axis=1)
    changed = declared_mixing(units, basis, variance, (pair,), rho)
    np.testing.assert_array_equal(changed[:, :ONSET - 1], units[:, :ONSET - 1])
    image = (changed[:, -1] @ basis) / np.sqrt(variance)
    population = image.T @ image
    block = population[np.ix_(pair, pair)]
    np.testing.assert_allclose(block, block.T, atol=1e-12)
    assert np.linalg.eigvalsh(block).min() > 0
    np.testing.assert_allclose(np.diag(block), 1., atol=1e-12)
    np.testing.assert_allclose(block[0, 1], rho, atol=1e-12)
    others = np.delete(np.delete(population, pair, 0), pair, 1)
    np.testing.assert_allclose(others, np.eye(width - 2), atol=1e-12)
    base = rng.standard_normal((64, LENGTH, width)) @ physical
    post = (declared_mixing(base, basis, variance, (pair,), rho)[:, ONSET - 1:] @ basis) / np.sqrt(variance)
    sample = np.cov(post[..., list(pair)].reshape(-1, 2), rowvar=False)
    assert np.linalg.eigvalsh(sample).min() > 0
    np.testing.assert_allclose(np.diag(sample), 1., atol=.05)


def test_angular_product_is_invariant_to_a_common_positive_scalar():
    z = np.random.default_rng(np.random.SeedSequence(8802)).standard_t(3, size=(6, 40, 2))
    for scalar in (1e-3, .7, 9.):
        np.testing.assert_allclose(angular_cross_product(scalar * z), angular_cross_product(z),
                                   rtol=1e-12, atol=1e-15)


def test_sign_product_is_invariant_to_positive_coordinatewise_scaling_but_angular_is_not():
    width = 5
    rng, basis, variance = _geometry(width, 8803)
    z = rng.standard_normal((4, 60, width))
    scales = np.array([1., 3., .2, 5., .5])
    physical = (np.eye(width) * np.sqrt(variance)) @ basis.T
    pairs = pair_bank(width)
    sign, angular = pair_streams(z @ physical, basis, variance, pairs)
    scaled_sign, scaled_angular = pair_streams((z * scales) @ physical, basis, variance, pairs)
    np.testing.assert_array_equal(scaled_sign, sign)
    assert not np.allclose(scaled_angular, angular)
    _, common = pair_streams(2.5 * z @ physical, basis, variance, pairs)
    np.testing.assert_allclose(common, angular, rtol=1e-9, atol=1e-12)


def test_bank_boundary_uses_the_joint_maximum_not_per_pair_quantiles():
    per_pair = np.random.default_rng(np.random.SeedSequence(8804)).standard_normal((12, 399, CONTEXT + 50))
    statistic = bank_statistic(per_pair)
    np.testing.assert_array_equal(statistic, per_pair.max(axis=0))
    cutoff, size = joint_boundary(statistic, ALPHA)
    assert (cutoff, size) == rank_boundary(per_pair[..., CONTEXT:].max(axis=(0, 2)), ALPHA)
    maxima = per_pair[..., CONTEXT:].max(axis=2)
    separate = [rank_boundary(values, ALPHA)[0] for values in maxima]
    assert cutoff > max(separate)
    joint_rate = (maxima.max(axis=0) > cutoff).mean()
    union_rate = (maxima > np.array(separate)[:, None]).any(axis=0).mean()
    assert joint_rate <= ALPHA < 2 * ALPHA < union_rate
    spiked = per_pair.copy()
    spiked[..., :CONTEXT] = 1e6
    assert joint_boundary(bank_statistic(spiked), ALPHA) == (cutoff, size)
