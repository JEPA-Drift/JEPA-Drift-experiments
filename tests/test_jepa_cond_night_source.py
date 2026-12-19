import math

import numpy as np
import pytest

from experiments.jepa_cond import night_source as ns
from experiments.jepa_fast import financial_core as legacy


def _logpdf(x, covariance):
    _, logdet = np.linalg.slogdet(covariance)
    return -.5 * (len(x) * math.log(2 * math.pi) + logdet + x @ np.linalg.solve(covariance, x))


def _naive_filter(path, covariances):
    probability = np.array([.5, .5])
    transition = np.array([[.97, .03], [.03, .97]])
    out = []
    for row in path:
        out.append(probability)
        logs = np.array([_logpdf(row, c) for c in covariances])
        weights = probability * np.exp(logs - logs.max())
        probability = transition.T @ (weights / weights.sum())
    return np.array(out)


def test_f3_filter_matches_one_step_hmm_transition_and_naive_recursion():
    source = ns.NightSource(ns.F3, 0)
    covariances = source.state_covariances()
    x = source.draw('CAL', 3, 12)
    predicted, covariance = source.oracle_filter(x)
    np.testing.assert_allclose(predicted[:, 0], .5)
    np.testing.assert_allclose(predicted.sum(axis=-1), 1.)
    for i in range(3):
        logs = np.array([_logpdf(x[i, 0], c) for c in covariances])
        posterior = np.exp(logs - np.logaddexp(*logs))
        expected = [.97 * posterior[0] + .03 * posterior[1], .03 * posterior[0] + .97 * posterior[1]]
        np.testing.assert_allclose(predicted[i, 1], expected, rtol=1e-10)
        np.testing.assert_allclose(predicted[i], _naive_filter(x[i], covariances), rtol=1e-9, atol=1e-12)
    np.testing.assert_allclose(covariance, np.einsum('nts,sij->ntij', predicted, covariances))
    np.testing.assert_allclose(covariance[:, 0], np.broadcast_to(source.mean_covariance(), (3, ns.P, ns.P)))


def test_f3_rotation_preserves_state_draws_and_spectra_and_updates_the_filter():
    shared = ns.NightSource(ns.F3, 1, 2026121930)
    rotated = ns.NightSource(ns.F3, 1, 2026121930, rotate_f3=True)
    original, shared_states = shared.draw_with_states('HOLD', 4, 80)
    paths, states = rotated.draw_with_states('HOLD', 4, 80)
    covariances = rotated.state_covariances()
    np.testing.assert_array_equal(states, shared_states)
    np.testing.assert_array_equal(paths[states == 0], original[states == 0])
    assert not np.allclose(paths[states == 1], original[states == 1])
    np.testing.assert_allclose(np.linalg.eigvalsh(covariances), np.linalg.eigvalsh(shared.state_covariances()))
    first, second = covariances
    assert np.linalg.norm(first @ second - second @ first) > .1
    probability, forecast = rotated.oracle_filter(paths)
    np.testing.assert_allclose(probability, np.stack([_naive_filter(path, covariances) for path in paths]))
    np.testing.assert_allclose(forecast, np.einsum('nts,sij->ntij', probability, covariances))
    np.testing.assert_allclose(rotated.j_proxy(rotated.delta(.125, 'TAIL')), .125)


def test_f3_transfer_profiles_change_only_the_prescribed_parameters():
    standard = ns.NightSource(ns.F3, 0)
    fast = ns.NightSource(ns.F3, 0, f3_profile='fast')
    weak = ns.NightSource(ns.F3, 0, f3_profile='weak')
    for source in (fast, weak):
        np.testing.assert_allclose(source.mean_covariance(), standard.mean_covariance())
    states = standard.state_covariances()
    np.testing.assert_allclose(fast.state_covariances(), states)
    weak_difference = weak.state_covariances()[1] - weak.state_covariances()[0]
    np.testing.assert_allclose(weak_difference, .4 * (states[1] - states[0]))
    x, fast_states = fast.draw_with_states('HOLD', 4, 200)
    _, standard_states = standard.draw_with_states('HOLD', 4, 200)
    assert np.count_nonzero(np.diff(fast_states)) > np.count_nonzero(np.diff(standard_states))
    logs = [_logpdf(x[0, 0], covariance) for covariance in states]
    posterior = np.exp(logs - np.logaddexp(*logs))
    probability, _ = fast.oracle_filter(x)
    np.testing.assert_allclose(probability[0, 1], posterior @ np.array([[.8, .2], [.2, .8]]))


def test_f3_filter_is_causal_and_uses_only_observed_paths():
    source = ns.NightSource(ns.F3, 1)
    eigenvalues, axes = np.linalg.eigh(source.mean_covariance())
    quiet = np.zeros((2, 20, ns.P))
    loud = quiet.copy()
    loud[:, 6:] = 3 * math.sqrt(1.75 * eigenvalues[-2]) * axes[:, -2]
    a, ca = source.oracle_filter(quiet)
    b, cb = source.oracle_filter(loud)
    np.testing.assert_allclose(a, .5)
    np.testing.assert_array_equal(a[:, :7], b[:, :7])
    np.testing.assert_array_equal(ca[:, :7], cb[:, :7])
    assert np.all(b[:, 7, 1] > .6)
    x = source.draw('ALT', 4, 20)
    full, full_cov = source.oracle_filter(x)
    prefix, prefix_cov = source.oracle_filter(x[:, :9])
    np.testing.assert_allclose(prefix, full[:, :9], rtol=1e-12, atol=1e-15)
    np.testing.assert_allclose(prefix_cov, full_cov[:, :9], rtol=1e-12, atol=1e-15)
    changed = x.copy()
    changed[:, 9:] += source.delta(.5, 'TAIL')
    np.testing.assert_allclose(source.oracle_filter(changed)[0][:, :10], full[:, :10], rtol=1e-12, atol=1e-15)
    scale = np.linspace(.5, 2., ns.P)
    np.testing.assert_allclose(source.oracle_filter(x, scale)[1], full_cov / np.outer(scale, scale))


def test_f3_limited_history_matches_stationary_restarts_for_every_day():
    source = ns.NightSource(ns.F3, 0)
    x = source.draw('VALID', 2, 43)
    for history in (1, 32, np.int64(np.iinfo(np.int64).max)):
        scores, covariances = source.oracle_filter(x, history=history)
        for t in range(x.shape[1]):
            expected, forecast = source.oracle_filter(x[:, max(0, t - history):t + 1])
            np.testing.assert_allclose(scores[:, t], expected[:, -1], rtol=1e-12, atol=1e-15)
            np.testing.assert_allclose(covariances[:, t], forecast[:, -1], rtol=1e-12, atol=1e-15)
    with pytest.raises(ValueError):
        source.oracle_filter(x, history=0)


def test_f3_state_and_mean_covariances_are_spd_with_registered_moments():
    source = ns.NightSource(ns.F3, 0)
    covariances, cbar = source.state_covariances(), source.mean_covariance()
    eigenvalues, axes = np.linalg.eigh(cbar)
    eigenvalues, axes = eigenvalues[::-1], axes[:, ::-1]
    np.testing.assert_allclose(eigenvalues, np.geomspace(4., .25, ns.P))
    assert np.all(np.diff(eigenvalues) < 0)
    np.testing.assert_allclose(axes.T @ axes, np.eye(ns.P), atol=1e-12)
    np.testing.assert_allclose(cbar, (covariances[0] + covariances[1]) / 2)
    np.testing.assert_allclose(cbar, (axes * eigenvalues) @ axes.T, atol=1e-12)
    multipliers = (np.r_[np.full(10, .25), np.full(10, 1.75)], np.r_[np.full(10, 1.75), np.full(10, .25)])
    for covariance, m in zip(covariances, multipliers, strict=True):
        np.testing.assert_array_equal(covariance, covariance.T)
        np.linalg.cholesky(covariance)
        np.testing.assert_allclose(axes.T @ covariance @ axes, np.diag(eigenvalues * m), atol=1e-12)
    rows = source.draw('REF', 128, 512).reshape(-1, ns.P)
    assert np.abs(rows.mean(axis=0) / np.sqrt(np.diag(cbar))).max() < .05
    root = (axes / np.sqrt(eigenvalues)) @ axes.T
    white = root @ (rows.T @ rows / len(rows)) @ root
    assert np.abs(white - np.eye(ns.P)).max() < .15
    other = np.linalg.eigh(ns.NightSource(ns.F3, 1).mean_covariance())[1][:, ::-1]
    assert not np.allclose(np.abs(axes), np.abs(other))
    np.testing.assert_allclose(other.T @ other, np.eye(ns.P), atol=1e-12)


def test_f3_draw_with_states_is_identical_draw_with_consistent_states():
    source = ns.NightSource(ns.F3, 0)
    x = source.draw('HOLD', 64, 512, block=3, cell=2)
    y, states = source.draw_with_states('HOLD', 64, 512, block=3, cell=2)
    assert isinstance(x, np.ndarray) and x.shape == (64, 512, ns.P)
    np.testing.assert_array_equal(x, y)
    assert states.shape == (64, 512) and set(np.unique(states).tolist()) <= {0, 1}
    assert abs(np.mean(states[:, 1:] != states[:, :-1]) - .03) < .005
    covariances = source.state_covariances()
    inverse = np.linalg.inv(covariances)
    for s in (0, 1):
        rows = x[states == s]
        true = np.einsum('ri,ij,rj->r', rows, inverse[s], rows).mean()
        wrong = np.einsum('ri,ij,rj->r', rows, inverse[1 - s], rows).mean()
        assert abs(true - ns.P) < .5 and wrong > 40
    _, initial = source.draw_with_states('VOL', 4096, 2)
    assert abs(initial[:, 0].mean() - .5) < .05
    scale = np.linspace(.5, 2., ns.P)
    np.testing.assert_allclose(source.oracle_state(states[:2, :5], scale),
                               covariances[states[:2, :5]] / np.outer(scale, scale))
    with pytest.raises(ValueError):
        ns.NightSource(ns.F1, 0).draw_with_states('CAL', 1, 4)


def test_role_keys_are_fresh_isolated_and_reproducible():
    source = ns.NightSource(ns.F3, 0)
    assert (source.generator, source.panel, source.namespace) == (ns.F3, 0, 2026121901)
    assert ns.ROLES == ('TRAIN', 'VALID', 'REF', 'CAL', 'HOLD', 'ALT', 'VOL')
    base = source.draw('CAL', 2, 8)
    np.testing.assert_array_equal(base, ns.NightSource(ns.F3, 0).draw('CAL', 2, 8))
    others = [source.draw(role, 2, 8) for role in ns.ROLES if role != 'CAL']
    others += [source.draw('CAL', 2, 8, block=1), source.draw('CAL', 2, 8, cell=1),
               ns.NightSource(ns.F3, 1).draw('CAL', 2, 8), ns.NightSource(ns.F3, 0, ns.NAMESPACE + 1).draw('CAL', 2, 8)]
    assert all(not np.allclose(base, other) for other in others)
    np.random.seed(5)
    before = np.random.random()
    np.random.seed(5)
    source.draw('VALID', 2, 8)
    assert np.random.random() == before
    for bad in (lambda: source.draw('P1_CAL', 2, 8), lambda: source.draw('CAL', 0, 8),
                lambda: ns.NightSource('F4', 0), lambda: ns.NightSource(ns.F3, -1), lambda: ns.NightSource(ns.F3, True)):
        with pytest.raises(ValueError):
            bad()


def test_f2_donor_banks_are_role_separated_independent_and_immutable():
    zero, one = ns.NightSource(ns.F2, 0), ns.NightSource(ns.F2, 1)
    train, valid, ref = (zero.donor(role) for role in ('TRAIN', 'VALID', 'REF'))
    evaluation = zero.donor('CAL')
    assert all(zero.donor(role) is evaluation for role in ('HOLD', 'ALT', 'VOL'))
    assert one.donor('REF') is ref
    for bank, donor in (('TRAIN', train), ('VALID', valid), ('REF', ref), ('EVAL', evaluation)):
        assert donor.shape == (ns.DONOR_SIZES[bank], ns.P) == (65536, ns.P) and not donor.flags.writeable
    distinct = (train, valid, ref, evaluation, one.donor('TRAIN'), one.donor('VALID'), one.donor('CAL'))
    for i, a in enumerate(distinct):
        for b in distinct[i + 1:]:
            assert not np.array_equal(a, b)
            assert abs(np.corrcoef(a[:, 0], b[:, 0])[0, 1]) < .05
    for role, donor, foreign in (('TRAIN', train, valid), ('VALID', valid, evaluation), ('ALT', evaluation, train)):
        rows = {row.tobytes() for row in donor}
        others = {row.tobytes() for row in foreign}
        drawn = [row.tobytes() for row in zero.draw(role, 2, 32).reshape(-1, ns.P)]
        assert all(row in rows for row in drawn) and not any(row in others for row in drawn)
    rng = np.random.default_rng(np.random.SeedSequence([ns.NAMESPACE, 2, 1, 0, ns.ROLE_IDS['ALT'], 0, 0, 3, 16]))
    np.testing.assert_array_equal(zero.draw('ALT', 3, 16), legacy.sim_f2(evaluation, 3, 16, rng, mean_block=21))


def test_f1_reuses_historical_law_on_fresh_keys_and_reference_metric():
    source = ns.NightSource(ns.F1, 1)
    rng = np.random.default_rng(np.random.SeedSequence([ns.NAMESPACE, 2, 0, 1, ns.ROLE_IDS['TRAIN'], 0, 0, 2, 8]))
    expected = legacy.sim_f1(legacy.synthetic_model(ns.P), 2, 8, rng, burn=2000)
    np.testing.assert_array_equal(source.draw('TRAIN', 2, 8), expected)
    eigenvalues, axes = source.reference()
    assert ns.NightSource(ns.F1, 0).reference()[0] is eigenvalues
    assert np.all(np.diff(eigenvalues) < 0)
    np.testing.assert_allclose(axes.T @ axes, np.eye(ns.P), atol=1e-10)
    assert source.j_proxy(source.delta(.1, 'HEAD')) == pytest.approx(.1, rel=1e-10)


def test_f3_directions_have_exact_j_proxy_under_cbar():
    source = ns.NightSource(ns.F3, 1)
    cbar = source.mean_covariance()
    eigenvalues, axes = source.reference()
    for support in ns.F3_SUPPORTS:
        delta = source.delta(.03, support)
        assert .5 * delta @ np.linalg.solve(cbar, delta) == pytest.approx(.03, rel=1e-10)
        assert source.j_proxy(delta) == pytest.approx(.03, rel=1e-10)
    ref_rows = np.concatenate([source.draw('REF', 16, 256, block).reshape(-1, ns.P) for block in range(16)])
    ref_axes, ref_eigenvalues = legacy.reference(ref_rows)
    np.testing.assert_array_equal(axes, ref_axes)
    np.testing.assert_array_equal(eigenvalues, ref_eigenvalues)
    ref_tail = axes[:, -4:] @ np.sqrt(eigenvalues[-4:])
    tail = source.delta(.5, 'TAIL')
    np.testing.assert_allclose(tail / np.linalg.norm(tail), ref_tail / np.linalg.norm(ref_tail))
    with pytest.raises(ValueError):
        source.delta(.03, 'FACTOR')
    direction = np.random.default_rng(3).standard_normal(ns.P)
    scaled = source.scale_direction(direction, .08)
    assert .5 * scaled @ np.linalg.solve(cbar, scaled) == pytest.approx(.08, rel=1e-10)
    np.testing.assert_allclose(source.scale_direction(7 * direction, .08), scaled)
    with pytest.raises(ValueError):
        source.scale_direction(np.zeros(ns.P), .08)
    null = source.draw('ALT', 2, 6)
    pair = ns.signed_alternatives(null, 3, scaled)
    np.testing.assert_allclose(pair[:, 1, 2:] - null[:, 2:], np.broadcast_to(scaled, (2, 4, ns.P)))
    np.testing.assert_array_equal(source.draw('ALT', 2, 6), null)


def test_fit_common_accepts_f3_with_exact_f1_zero_mean_convention():
    from experiments.jepa_cond.forecasts import CommonFit

    raw = ns.NightSource(ns.F3, 0).draw('TRAIN', 8, 64)
    fit, reference = ns.fit_common(raw, ns.F3), CommonFit.fit(raw, ns.F1)
    for name in ('scale', 'coefficient', 'intercept', 'covariance', 'basis', 'market'):
        np.testing.assert_array_equal(getattr(fit, name), getattr(reference, name))
    assert fit.ridge is None and not fit.coefficient.any() and not fit.intercept.any()
    np.testing.assert_allclose(fit.residual(raw), raw / fit.scale)
    f1 = ns.NightSource(ns.F1, 0).draw('TRAIN', 8, 64)
    np.testing.assert_array_equal(ns.fit_common(f1, ns.F1).covariance, CommonFit.fit(f1, ns.F1).covariance)
    with pytest.raises(ValueError):
        ns.fit_common(raw, 'F4')
