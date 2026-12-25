"""Finite-prior LR kernel: singleton reduction, stability, prior validity, isolation from ALT and named controls."""
import inspect

import numpy as np
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_prior_lr as run
from experiments import pca_info_direction_transfer as m2
from experiments import pca_scale_invariant_run as c1
from experiments import pca_scale_invariant_stress as c5
from experiments.pca_info_direction import gaussian_increments

K, J = design.K20, design.STRONG_J


@pytest.fixture(scope="module")
def rows():
    """Whitened null rows of three paths over the full epoch."""
    return np.random.default_rng(3).standard_normal((3, design.LENGTH, K))


def running_lr(rows, shift):
    """Reference log LR: running sum of the parent Gaussian increments from the onset over the loss cap."""
    first = design.ONSET - 1
    return np.cumsum(gaussian_increments(rows, shift)[:, first:first + design.LOSS_CAP], axis=1)


def test_one_direction_is_the_simple_lr(rows):
    """A singleton prior equals the known-direction LR and the parent increments at every horizon."""
    shift = run.make_prior(K, J).shifts[0]
    sums, days = run.post_change_sums(rows)
    mixture = run.mixture_log_lr(sums, days, run.FinitePrior(shift[None], [1.0]))
    assert mixture.shape == (3, design.LOSS_CAP)
    np.testing.assert_allclose(mixture, run.known_direction_log_lr(sums, days, shift), atol=1e-10)
    np.testing.assert_allclose(mixture, running_lr(rows, shift), atol=1e-10)


def test_mixture_matches_the_direct_average(rows):
    """Unequal weights average the component likelihood ratios, and the order of the directions is irrelevant."""
    shifts, weights = run.make_prior(K, J).shifts[:3], np.array([0.2, 0.3, 0.5])
    sums, days = run.post_change_sums(rows)
    direct = np.log(sum(w * np.exp(running_lr(rows, shift)) for w, shift in zip(weights, shifts)))
    mixture = run.mixture_log_lr(sums, days, run.FinitePrior(shifts, weights))
    np.testing.assert_allclose(mixture, direct, atol=1e-9)
    reordered = run.FinitePrior(shifts[::-1], weights[::-1])
    np.testing.assert_allclose(run.mixture_log_lr(sums, days, reordered), mixture, atol=1e-10)


def test_logsumexp_stays_finite():
    """Terms far beyond the exponential range keep a finite and correctly bounded mixture."""
    prior = run.make_prior(K, J)
    sums, days = 1e6 * prior.shifts[0], design.LOSS_CAP
    best = run.known_direction_log_lr(sums, days, prior.shifts[0])
    value = run.mixture_log_lr(sums, days, prior)
    assert best > 1e5 and np.isfinite(value)
    assert best - np.log(len(prior.weights)) - 1e-6 <= value <= best + 1e-6
    np.testing.assert_allclose(run.mixture_log_lr(np.zeros(K), 10 ** 6, prior), -1e6 * J, rtol=1e-10)


def test_prior_is_valid_and_nested():
    """Weights sum to one, directions are signed, sparse and of norm sqrt(2 J), and 256 extends 64."""
    small, large = (run.make_prior(K, J, size) for size in run.SIZES)
    for prior, size in zip((small, large), (64, 256)):
        assert prior.shifts.shape == (size, K) and abs(prior.weights.sum() - 1.0) < 1e-12
        np.testing.assert_allclose(np.linalg.norm(prior.shifts, axis=1), np.sqrt(2.0 * J), rtol=1e-10)
        assert (np.count_nonzero(prior.shifts, axis=1) == m2.SUPPORT).all() and not prior.shifts[:, 0].any()
        assert (prior.shifts > 0.0).any() and (prior.shifts < 0.0).any()
        assert prior.j == pytest.approx(J) and not prior.shifts.flags.writeable
    np.testing.assert_array_equal(large.shifts[:64], small.shifts)
    shifts = small.shifts[:2]
    for weights in ([0.5, 0.4], [1.5, -0.5], [1.0, 0.0], [np.nan, 1.0], [1.0]):
        with pytest.raises(ValueError):
            run.FinitePrior(shifts, weights)
    for bad in (shifts * [[1.0], [2.0]], np.zeros((2, K)), np.full((2, K), np.nan), shifts[0]):
        with pytest.raises(ValueError):
            run.FinitePrior(bad, [0.5, 0.5])
    with pytest.raises(ValueError):
        run.make_prior(K, J, 65)


def test_no_alternative_direction_reaches_the_mixture():
    """The prior has its own namespace, holds no sampled ALT direction, and the mixture takes no realized truth."""
    others = (design.NAMESPACE, m2.NAMESPACE, c1.NAMESPACE, c1.ANGULAR_NAMESPACE, c5.NAMESPACE)
    assert run.NAMESPACE not in others
    assert list(inspect.signature(run.mixture_log_lr).parameters) == ["sums", "days", "prior"]
    width = design.K97
    prior = run.make_prior(width, J, 256, seed=design.SEED)
    whitened = m2.Population(np.eye(width), np.ones(width), np.eye(width))
    for role in design.ALT_ROLES:
        root = design.root_seed(design.SEED, width, role, "TARGET")
        sampled = m2.unit_targets(root, whitened, "RESIDUAL", range(256))
        cosine = sampled @ prior.shifts.T / (2.0 * np.sqrt(J))
        assert np.abs(cosine).max() < 1.0 - 1e-6
    assert set(run.ACCESS) == {"PRIOR_MIXTURE", "KNOWN_DIRECTION", "ENERGY"}


def test_controls_and_known_onset(rows):
    """Sums start on the onset day, the oracle accepts one shift per path and energy ignores the sign."""
    sums, days = run.post_change_sums(rows)
    first = design.ONSET - 1
    np.testing.assert_array_equal(sums[:, 0], rows[:, first])
    np.testing.assert_allclose(sums[:, -1], rows[:, first:design.USEFUL_LAST].sum(axis=1), atol=1e-10)
    assert days[0] == 1 and days[-1] == design.LOSS_CAP
    prior = run.make_prior(K, J)
    per_path = run.known_direction_log_lr(sums, days, prior.shifts[:3, None])
    for path, shift in enumerate(prior.shifts[:3]):
        np.testing.assert_allclose(per_path[path], run.known_direction_log_lr(sums[path], days, shift), atol=1e-10)
    energy = run.energy_statistic(sums, days)
    np.testing.assert_allclose(energy[:, 0], np.sum(rows[:, first] ** 2, axis=1))
    np.testing.assert_array_equal(energy, run.energy_statistic(-sums, days))
    for bad_sums, bad_days in ((sums[..., :-1], days), (sums, days[:-1]), (sums, 0 * days), (sums * np.nan, days)):
        with pytest.raises(ValueError):
            run.mixture_log_lr(bad_sums, bad_days, prior)
    for horizon in (0, design.LENGTH):
        with pytest.raises(ValueError):
            run.post_change_sums(rows, horizon)
