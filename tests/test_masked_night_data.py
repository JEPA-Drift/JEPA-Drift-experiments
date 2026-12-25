"""Focused D0 source checks; run `python -m pytest` from the repository root."""
import itertools

import numpy as np
import pytest

from experiments import masked_night_data as d0

SEED = 20261225
TARGETS = list(itertools.product(d0.TARGET_KINDS, d0.KL_LEVELS))
ROW_ROLES = [role for role in d0.ROLES if role != d0.ALT]


@pytest.fixture(scope="module")
def world():
    return d0.make_world(SEED, 0)


def test_groups_and_loading_convention(world):
    assert np.array_equal(np.ravel(d0.GROUPS), np.arange(48))
    assert d0.PRIVATE_COLUMNS == tuple(range(48, 64)) and len(d0.GROUPS) == 6
    for group in d0.GROUPS:
        block = world.loadings[list(group)]
        np.testing.assert_allclose(block.T @ block, 2.0 * np.eye(4), atol=1e-12)
    assert not world.loadings[48:].any()
    assert not np.allclose(world.loadings, d0.make_world(SEED, 1).loadings)


def test_draws_are_deterministic_and_order_independent(world):
    first = d0.sample_rows(world, d0.PRETRAIN, 50)
    target = d0.make_target(world, d0.MEAN, d0.KL_LEVELS[0])
    d0.sample_rows(world, d0.HOLD, 7, replicate=3)
    d0.sample_pair(world, target)
    fresh = d0.make_world(SEED, 0)
    assert np.array_equal(first, d0.sample_rows(fresh, d0.PRETRAIN, 50))
    assert d0.make_target(fresh, d0.MEAN, d0.KL_LEVELS[0]) == target


def test_roles_and_replicates_are_uncorrelated(world):
    target = d0.make_target(world, d0.MEAN, d0.KL_LEVELS[0])
    streams = [d0.sample_rows(world, role, d0.TICKS, replicate=rep).ravel()
               for role in ROW_ROLES for rep in (0, 1)]
    streams += [d0.sample_pair(world, target, replicate=rep)[0].ravel() for rep in (0, 1)]
    corr = np.corrcoef(streams)
    assert np.abs(corr - np.eye(len(streams))).max() < 0.09


def test_observed_covariance_is_spd_and_matches_samples(world):
    cov = d0.source_covariance(world)
    assert np.allclose(cov, cov.T, rtol=0, atol=1e-12) and np.linalg.eigvalsh(cov).min() > 0.2
    rows = d0.sample_rows(world, d0.DIAG, 100_000)
    assert np.abs(rows.T @ rows / len(rows) - cov).max() < 0.06


@pytest.mark.parametrize("kind,kl", TARGETS)
def test_exact_observed_gaussian_kl(world, kind, kl):
    null = d0.source_covariance(world)
    target = d0.make_target(world, kind, kl)
    mean, cov = d0.target_moments(world, target)
    inv = np.linalg.inv(null)
    log_det = np.linalg.slogdet(null)[1] - np.linalg.slogdet(cov)[1]
    direct = 0.5 * (np.trace(inv @ cov) + mean @ inv @ mean - d0.OBS_DIM + log_det)
    assert direct == pytest.approx(kl, abs=1e-10)
    assert d0.gaussian_kl(mean, cov, np.zeros(d0.OBS_DIM), null) == pytest.approx(kl, abs=1e-10)
    assert target.kl_alt_null == kl and np.linalg.eigvalsh(cov).min() > 0.2
    if kind == d0.COVARIANCE:
        assert not mean.any() and np.linalg.matrix_rank(cov - null, tol=1e-9) == 1
        kl_null_alt = d0.gaussian_kl(mean, null, mean, cov)
        assert abs(kl_null_alt - kl) > 1e-3
    else:
        assert np.array_equal(cov, null)


@pytest.mark.parametrize("nonlinear", [False, True])
@pytest.mark.parametrize("kind,kl", TARGETS)
def test_twins_match_before_onset_only(kind, kl, nonlinear):
    world = d0.make_world(SEED, 0, nonlinear=nonlinear)
    null, alt = d0.sample_pair(world, d0.make_target(world, kind, kl))
    assert null.shape == alt.shape == (375, 64)
    assert np.array_equal(null[:125], alt[:125])
    assert (null[125:, :48] != alt[125:, :48]).any(axis=1).all()
    assert np.array_equal(null[:, 48:], alt[:, 48:])


@pytest.mark.parametrize("kind,kl", TARGETS)
def test_paths_realise_declared_moments(world, kind, kl):
    target = d0.make_target(world, kind, kl)
    mean, cov = d0.target_moments(world, target)
    w = np.linalg.solve(d0.source_covariance(world), world.loadings @ np.array(target.direction))
    score = np.concatenate([d0.sample_pair(world, target, replicate=rep)[1][d0.ONSET:] @ w
                            for rep in range(40)])
    assert score.mean() == pytest.approx(w @ mean, abs=0.08)
    assert score.var() == pytest.approx(w @ cov @ w, rel=0.08)


def test_nonlinear_world_is_finite_and_invertible(world):
    warped = d0.make_world(SEED, 0, nonlinear=True)
    target = d0.make_target(world, d0.COVARIANCE, d0.KL_LEVELS[1])
    assert (world.kind, warped.kind) == (d0.LINEAR_SHARED, d0.NONLINEAR_SHARED)
    assert d0.make_target(warped, d0.COVARIANCE, d0.KL_LEVELS[1]) == target
    linear = [d0.sample_rows(world, d0.HOLD, 500), *d0.sample_pair(world, target)]
    observed = [d0.sample_rows(warped, d0.HOLD, 500), *d0.sample_pair(warped, target)]
    for x, y in zip(linear, observed):
        assert np.isfinite(y).all() and not np.allclose(x, y)
        np.testing.assert_allclose(y[:, ::2], x[:, ::2])
        np.testing.assert_allclose(np.sinh(y[:, 1::2]), x[:, 1::2], rtol=1e-10)


def test_pretrain_has_no_labels_or_latents(world):
    rows = d0.sample_rows(world, d0.PRETRAIN, 200)
    assert type(rows) is np.ndarray and rows.dtype == np.float64 and rows.shape == (200, 64)
    latent, _ = d0._draw_source(world, d0.PRETRAIN, 200, 0)
    assert not any(np.allclose(x, z) for x in rows.T for z in latent.T)
    assert "loadings" not in repr(world)


def test_invalid_inputs_are_rejected(world):
    target = d0.make_target(world, d0.MEAN, d0.KL_LEVELS[0])
    eye, zero = np.eye(2), np.zeros(2)
    calls = [
        lambda: d0.make_world(-1, 0),
        lambda: d0.make_world(SEED, 2 ** 32),
        lambda: d0.make_world(SEED, 0, nonlinear="yes"),
        lambda: d0.sample_rows(world, "TEST", 5),
        lambda: d0.sample_rows(world, d0.ALT, 5),
        lambda: d0.sample_rows(world, d0.HOLD, 0),
        lambda: d0.sample_rows(world, d0.HOLD, 2.5),
        lambda: d0.sample_rows(world, d0.HOLD, 5, replicate=-1),
        lambda: d0.make_target(world, "SCALE", d0.KL_LEVELS[0]),
        lambda: d0.sample_pair(d0.make_world(SEED, 1), target),
        lambda: d0.gaussian_kl(np.zeros(3), eye, zero, eye),
        lambda: d0.gaussian_kl(zero, np.eye(3), zero, eye),
        lambda: d0.gaussian_kl(zero, np.full((2, 2), np.nan), zero, eye),
    ]
    calls += [lambda kl=kl: d0.make_target(world, d0.MEAN, kl)
              for kl in (0.0, -0.05, 0.1, float("nan"), float("inf"), None)]
    for call in calls:
        with pytest.raises(ValueError):
            call()
