"""Focused L10 checks; run `python -m pytest` from the repository root."""
import numpy as np
import pandas as pd
import pytest
from scipy.special import expit

from experiments import dec26_l4_l10 as l10
from experiments import masked_night_data as d0
from experiments.masked_night_heads import row_scores

N_SMOKE = l10.ROWS["SMOKE"]


@pytest.fixture(scope="module")
def world():
    """Linear pilot world of the audit."""
    return d0.make_world(l10.PROTOCOL.seed, 101)


@pytest.fixture(scope="module")
def x(world):
    """Observed smoke rows."""
    return d0.sample_rows(world, d0.DIAG, N_SMOKE, replicate=50_000)


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """Path of one published smoke table."""
    path = tmp_path_factory.mktemp("l10") / "l10.csv"
    assert l10.main(["--smoke", "--output", str(path)]) == 0
    return path


def test_posterior_matches_gaussian_conditioning(world, x):
    """The projection agrees with covariance-form conditioning and with the D0 design."""
    loadings = np.array([[1.0, 0.5], [-0.3, 2.0], [0.0, 0.0]])
    noise_sd, directions = np.array([0.5, 1.0, 2.0]), np.array([[1.0, 0.0], [0.6, -0.8]])
    rows = np.array([[0.2, -1.0, 3.0], [1.5, 0.4, -2.0], [0.0, 0.7, 1.0]])
    gain = loadings.T @ np.linalg.inv(loadings @ loadings.T + np.diag(noise_sd ** 2))
    cov = np.eye(2) - gain @ loadings
    mean, variance = l10.projected_posterior(rows, loadings, noise_sd, directions)
    np.testing.assert_allclose(mean, directions @ gain @ rows.T, rtol=0, atol=1e-12)
    np.testing.assert_allclose(variance, np.diag(directions @ cov @ directions.T), atol=1e-12)
    pilot = l10.projected_posterior(x, world.loadings, d0._NOISE_SD, l10.DIRECTIONS)[1]
    np.testing.assert_allclose(pilot, np.full(4, 1.0 / 49.0), rtol=1e-12)


def test_logistic_normal_limit_symmetry_and_reference():
    """Zero variance is the logistic function, signs mirror, and a dense grid agrees."""
    mean = np.array([[-30.0, -0.7, 0.0, 2.0]])
    limit = np.exp(l10.logistic_normal(mean, [0.0], 64))
    np.testing.assert_allclose(limit, [expit(-mean), expit(mean)], rtol=1e-12)
    found, mirrored = (l10.logistic_normal(m, [0.5], 64) for m in (mean, -mean))
    np.testing.assert_allclose(found, mirrored[::-1], rtol=0, atol=1e-12)
    grid = np.linspace(-12.0, 12.0, 20_001)
    density = np.exp(-0.5 * grid ** 2)
    reference = expit(mean[0][:, None] + np.sqrt(0.5) * grid) @ density / density.sum()
    np.testing.assert_allclose(np.exp(found[1, 0]), reference, rtol=0, atol=1e-10)


def test_observed_rule_symmetry_and_private_invariance(world, x):
    """Negated rows mirror the probabilities and private columns never matter."""
    p = l10.observed_probabilities(world, x)
    assert p.shape == (4, N_SMOKE)
    np.testing.assert_allclose(p + l10.observed_probabilities(world, -x), 1.0, rtol=1e-12)
    changed, private = x.copy(), list(d0.PRIVATE_COLUMNS)
    changed[:, private] = 5.0 - 100.0 * changed[:, private]
    np.testing.assert_allclose(l10.observed_probabilities(world, changed), p, rtol=0, atol=1e-14)
    changed[:, 0] += 1.0
    assert np.abs(l10.observed_probabilities(world, changed) - p).max() > 1e-6


def test_audit_rows_are_a_prefix_aligned_with_the_factors(world, x):
    """Smoke rows are a prefix of a longer draw and come from the privileged factors."""
    longer = d0.sample_rows(world, d0.DIAG, 2 * N_SMOKE, replicate=l10.REPLICATE)
    np.testing.assert_allclose(longer[:N_SMOKE], x, rtol=0, atol=1e-12)
    noise = (x - l10.true_factors(world, N_SMOKE) @ world.loadings.T) / d0._NOISE_SD
    assert noise.std() == pytest.approx(1.0, abs=0.05)


def test_scores_match_t0_and_regret_is_stable():
    """Expected scores agree with row_scores, and a tiny regret keeps its leading digits."""
    logits, ones = np.array([-3.0, 0.0, 4.0]), np.ones(3, dtype=int)
    p, q = expit(logits), expit(logits + 0.3)
    truth, forecast = (np.log([1.0 - value, value]) for value in (p, q))
    expected = [p * one + (1.0 - p) * zero
                for one, zero in zip(row_scores(q, ones), row_scores(q, 1 - ones))]
    scores = l10.expected_scores(truth, forecast)
    np.testing.assert_allclose(scores, expected, rtol=1e-12)
    np.testing.assert_allclose(l10.log_loss_regret(truth, forecast),
                               scores[0] - l10.expected_scores(truth, truth)[0], atol=1e-12)
    close = l10.logistic_normal([[0.0], [1e-5]], [0.0, 0.0], 1)
    regret = l10.log_loss_regret(close[:, 0], close[:, 1])
    np.testing.assert_allclose(regret, [1.25e-11], rtol=1e-8)


def test_regret_is_finite_for_extreme_log_probabilities():
    """Logits a against -a cost |a| tanh(|a| / 2) nats both ways, without overflow."""
    mean = np.array([[-1000.0, -3.0, 3.0, 1000.0]])
    log_p = l10.logistic_normal(mean, [0.0], 1)
    with np.errstate(over="raise", invalid="raise"):
        regret = l10.log_loss_regret(log_p, log_p[..., ::-1])
    np.testing.assert_allclose(regret, np.abs(mean) * np.tanh(np.abs(mean) / 2.0), rtol=1e-12)


def test_invalid_inputs_are_rejected(world, x):
    """Nonlinear worlds, wrong shapes, nonfinite values and invalid scales raise."""
    warped = d0.make_world(world.seed, world.world_id, nonlinear=True)
    missing, infinite = x.copy(), x.copy()
    missing[3, 5], infinite[3, 60] = np.nan, np.inf
    eye, ones = np.eye(2), np.ones(2)
    calls = [lambda rows=rows: l10.observed_probabilities(world, rows)
             for rows in (x[:, :48], x[0], x[:0], missing, infinite)]
    calls += [
        lambda: l10.observed_probabilities(warped, x),
        lambda: l10.projected_posterior(eye, eye, np.array([1.0, 0.0]), eye),
        lambda: l10.projected_posterior(eye, eye, np.ones(3), eye),
        lambda: l10.projected_posterior(eye, eye, ones, np.eye(3)),
        lambda: l10.logistic_normal(eye, -ones, 16),
        lambda: l10.logistic_normal(eye, np.array([1.0, np.nan]), 16),
        lambda: l10.logistic_normal(eye, np.ones(3), 16),
        lambda: l10.logistic_normal(eye, ones, 0),
        lambda: l10.latent_log_proba(x)]
    for call in calls:
        with pytest.raises(ValueError):
            call()


def test_smoke_audit_converges_with_proper_risks(smoke, world, x):
    """Published aggregates converge and satisfy the proper-score identities."""
    table = pd.read_csv(smoke, float_precision="round_trip")
    assert len(table) == 12 and set(table["n_rows"]) == {N_SMOKE}
    assert set(table["role"]) == {d0.DIAG} and set(table["cell"]) == {d0.LINEAR_SHARED}
    observed, latent, paired = (
        table[table["access"] == name].set_index("task").loc[list(l10.TASKS)]
        for name in (l10.OBSERVED_X, l10.PRIVILEGED_LATENT, l10.OBSERVED_VS_LATENT))
    assert set(observed["quadrature_order"]) == {64}
    changes = observed[list(l10.CHANGES)].to_numpy()
    assert np.isfinite(changes).all() and (changes[:, 1] <= 1e-10).all()
    truth = l10.latent_log_proba(l10.true_factors(world, N_SMOKE))
    forecast = l10.observed_log_proba(world, x)
    for found, log_p in ((observed, forecast), (latent, truth)):
        p = np.exp(log_p[1])
        entropy = -(p * np.log(p) + (1.0 - p) * np.log1p(-p)).mean(axis=1)
        np.testing.assert_allclose(found["bayes_log_loss"], entropy, atol=1e-12)
        np.testing.assert_allclose(found["bayes_brier"], (p * (1.0 - p)).mean(axis=1), atol=1e-12)
    cross = l10.expected_scores(truth, forecast)[0]
    regret = paired["log_loss_regret"].to_numpy()
    assert (regret > 0.0).all()
    np.testing.assert_allclose(regret, cross.mean(axis=1) - latent["bayes_log_loss"], atol=1e-12)
    gap = cross - l10.expected_scores(forecast, forecast)[0]
    sem = gap.std(axis=1, ddof=1) / np.sqrt(N_SMOKE)
    assert (np.abs(gap.mean(axis=1)) < 5.0 * sem).all()
    with pytest.raises(FileExistsError):
        l10.main(["--smoke", "--output", str(smoke)])


def test_observed_records_ignore_factors_and_convergence_is_enforced(monkeypatch):
    """Other factors change privileged records only, and a failed order check stops the run."""
    before = l10.run("SMOKE")
    assert tuple(before.columns) == l10.COLUMNS
    monkeypatch.setattr(l10, "true_factors", lambda world, n: np.ones((n, d0.N_FACTORS)))
    after = l10.run("SMOKE")
    seen = before["access"] == l10.OBSERVED_X
    pd.testing.assert_frame_equal(before[seen], after[seen])
    latent = before["access"] == l10.PRIVILEGED_LATENT
    assert (before["bayes_log_loss"] != after["bayes_log_loss"])[latent].all()
    monkeypatch.setattr(l10, "TOLERANCE", -1.0)
    with pytest.raises(ArithmeticError, match="converge"):
        l10.run("SMOKE")
