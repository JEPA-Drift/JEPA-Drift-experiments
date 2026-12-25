"""Focused Y0 conditional drift checks; run `python -m pytest` from the repository root."""
import itertools
from dataclasses import replace

import numpy as np
import pytest

from experiments import masked_night_conditional_data as y0
from experiments import masked_night_data as d0

SEED, SMALL = 20261225, 4096


@pytest.fixture(scope="module")
def world():
    return d0.make_world(SEED, 0)


@pytest.fixture(scope="module")
def concept(world):
    return y0.make_concept(world, 0.02, n_fit=SMALL, n_audit=SMALL)


def bernoulli_kl(p, q):
    return p * np.log(p / q) + (1 - p) * np.log((1 - p) / (1 - q))


def test_probabilities_respect_generative_bounds(concept):
    rows = np.zeros((16, d0.OBS_DIM))
    rows[:, list(y0.COLUMNS)] = list(itertools.product((-1e6, 1e6), repeat=4))
    p0, p1 = y0.oracle_probabilities(replace(concept, lam=y0.LAMBDA_MAX), rows)
    edge0, edge1 = 1 / (1 + np.exp(0.8)), 1 / (1 + np.exp(3.2))
    assert (p0.min(), p0.max()) == pytest.approx((edge0, 1 - edge0), abs=1e-12)
    assert (p1.min(), p1.max()) == pytest.approx((edge1, 1 - edge1), abs=1e-12)
    for lam in (-0.1, 2.5, float("nan")):
        with pytest.raises(ValueError):
            replace(concept, lam=lam)


def test_kl_orientation_is_changed_against_null():
    g0, h = np.array([0.8, -0.8, 0.3]), np.array([1.0, 1.0, -1.0])
    p0, p1 = y0._sigmoid(g0), y0._sigmoid(g0 + 2.4 * h)
    kl = y0._kl(g0, h, 2.4)
    np.testing.assert_allclose(kl, bernoulli_kl(p1, p0), rtol=1e-12)
    assert np.abs(kl - bernoulli_kl(p0, p1)).min() > 0.01


@pytest.mark.parametrize("nonlinear", [False, True])
@pytest.mark.parametrize("kl_target", y0.KL_TARGETS)
def test_design_fit_and_independent_audit(kl_target, nonlinear):
    world = d0.make_world(SEED, 0, nonlinear=nonlinear)
    concept = y0.make_concept(world, kl_target, n_fit=SMALL, n_audit=SMALL)
    fit, audit = (d0.sample_rows(world, d0.GENERATOR_DESIGN, SMALL, replicate=rep)
                  for rep in (y0.DESIGN_FIT, y0.DESIGN_AUDIT))
    assert not np.isclose(fit, audit).all(axis=1).any()
    np.testing.assert_allclose(concept.center, fit[:, list(y0.COLUMNS)].mean(axis=0))
    fit_kl, audit_kl = (bernoulli_kl(*y0.oracle_probabilities(concept, rows)[::-1])
                        for rows in (fit, audit))
    assert fit_kl.mean() == pytest.approx(concept.fit_kl, abs=1e-12)
    assert concept.fit_residual == concept.fit_kl - kl_target
    assert abs(concept.fit_residual) <= concept.tolerance == y0.KL_TOLERANCE
    assert audit_kl.mean() == pytest.approx(concept.audit_kl, abs=1e-12)
    assert audit_kl.std(ddof=1) / np.sqrt(SMALL) == pytest.approx(concept.audit_se, rel=1e-9)
    assert 0 < abs(concept.audit_kl - kl_target) < 6 * concept.audit_se
    shorter = y0.make_concept(world, kl_target, n_fit=SMALL, n_audit=SMALL // 2)
    assert (shorter.lam, shorter.center) == (concept.lam, concept.center)
    assert shorter.audit_kl != concept.audit_kl


def test_default_design_size_and_lambda_order(world):
    low, high = (y0.make_concept(world, kl) for kl in y0.KL_TARGETS)
    assert (low.n_fit, low.n_audit) == (32_768, 32_768)
    assert 0 < low.lam < high.lam < y0.LAMBDA_MAX


def test_labels_are_reproducible_with_nested_budgets(concept):
    x, y = y0.sample_labeled(concept, d0.HEAD_TRAIN, max(y0.HEAD_TRAIN_BUDGETS))
    y0.sample_labeled(concept, d0.HOLD, 7, replicate=3)
    fresh = y0.make_concept(d0.make_world(SEED, 0), 0.02, n_fit=SMALL, n_audit=SMALL)
    assert fresh == concept
    for n in y0.HEAD_TRAIN_BUDGETS:
        x_n, y_n = y0.sample_labeled(fresh, d0.HEAD_TRAIN, n)
        np.testing.assert_allclose(x_n, x[:n], rtol=0, atol=1e-12)
        assert np.array_equal(y_n, y[:n])


def test_label_streams_differ_by_role_and_replicate(world):
    roles = (*y0.LABEL_ROLES, d0.ALT)
    streams = [y0._uniforms(world, role, SMALL, rep) for role in roles for rep in (0, 1)]
    assert np.abs(np.corrcoef(streams) - np.eye(len(streams))).max() < 0.08


@pytest.mark.parametrize("role", y0.LABEL_ROLES)
def test_null_rows_are_observed_x_and_calibrated_y(world, concept, role):
    sample = y0.sample_labeled(concept, role, 20_000)
    assert type(sample) is tuple and len(sample) == 2
    x, y = sample
    assert np.array_equal(x, d0.sample_rows(world, role, 20_000))
    assert y.shape == (20_000,) and y.dtype == np.int64 and set(np.unique(y)) == {0, 1}
    residual = y - y0.oracle_probabilities(concept, x)[0]
    assert abs(residual.mean()) < 0.02 and abs((residual * np.tanh(x[:, 0])).mean()) < 0.02


def test_twins_share_x_and_uniforms_and_change_from_tick_126(world, concept):
    strong = replace(concept, lam=y0.LAMBDA_MAX)
    target = d0.make_target(world, d0.MEAN, d0.KL_LEVELS[0])
    tick = np.arange(1, 376)
    changed = np.zeros(375, dtype=int)
    for rep in range(100):
        (x_null, y_null), (x_alt, y_alt) = y0.sample_pair(strong, replicate=rep)
        assert x_null.shape == (375, 64) and y_null.shape == y_alt.shape == (375,)
        assert np.array_equal(x_null, x_alt) and not np.shares_memory(x_null, x_alt)
        assert np.array_equal(x_null, d0.sample_pair(world, target, replicate=rep)[0])
        p0, p1 = y0.oracle_probabilities(strong, x_null)
        uniforms = y0._uniforms(world, d0.ALT, 375, rep)
        assert np.array_equal(y_null, uniforms < p0)
        assert np.array_equal(y_alt, uniforms < np.where(tick >= 126, p1, p0))
        changed += y_null != y_alt
    assert not changed[:125].any() and changed[125] > 0
    hold = d0.sample_rows(world, d0.HOLD, 375)
    assert not np.isclose(hold, y0.sample_pair(strong)[0][0]).all(axis=1).any()


def test_x_only_and_generator_roles_have_no_labels(concept):
    for role in (d0.PRETRAIN, d0.PRE_DEV, d0.ALT, d0.GENERATOR_DESIGN, d0.DIAG, "TEST"):
        with pytest.raises(ValueError, match="no labels"):
            y0.sample_labeled(concept, role, 5)


def test_degenerate_columns_and_unreachable_targets_are_rejected(world, monkeypatch):
    rows = d0.sample_rows(world, d0.GENERATOR_DESIGN, 64)
    rows[:, 8] = 0.1
    with monkeypatch.context() as patch:
        patch.setattr(d0, "sample_rows", lambda *args, **kwargs: rows)
        with pytest.raises(ValueError, match="degenerate"):
            y0.make_concept(world, 0.02, n_fit=64, n_audit=64)
    monkeypatch.setattr(y0, "LAMBDA_MAX", 0.01)
    with pytest.raises(ValueError, match="unreachable"):
        y0.make_concept(world, 0.005, n_fit=64, n_audit=64)


def test_invalid_inputs_are_rejected(world, concept):
    calls = [lambda kl=kl: y0.make_concept(world, kl, n_fit=64, n_audit=64)
             for kl in (0.0, -0.005, 0.01, 10.0, float("nan"), float("inf"), None)]
    calls += [
        lambda: y0.make_concept(world, 0.02, n_fit=1),
        lambda: y0.make_concept(world, 0.02, n_audit=2.5),
        lambda: y0.sample_labeled(concept, d0.HOLD, 0),
        lambda: y0.sample_labeled(concept, d0.HOLD, 5, replicate=-1),
        lambda: y0.sample_pair(concept, replicate=True),
        lambda: y0.oracle_probabilities(concept, np.zeros((5, 4))),
        lambda: y0.oracle_probabilities(concept, np.full((5, 64), np.nan)),
    ]
    for call in calls:
        with pytest.raises(ValueError):
            call()
