import inspect
from importlib.util import find_spec

import numpy as np
import pytest
import torch


MODULE = 'experiments.jepa_cond.night_geometry'
MEMBERS = ('HEAD8', 'SPREAD8', 'BOTTOM8')


def _train(seed=0):
    from experiments.jepa_cond.forecasts import CommonFit
    from experiments.jepa_cond.sources import F1, P

    rng = np.random.default_rng(seed)
    rotation = np.linalg.qr(rng.standard_normal((P, P)))[0]
    raw = .01 * rng.standard_normal((6, 80, P)) @ (rotation * np.linspace(2.5, .4, P)).T
    return CommonFit.fit(raw, F1), raw


def _bases(common, raw, panel=0):
    from experiments.jepa_cond.night_geometry import fallback_residual_map, train_bases

    return train_bases(common, raw, 2026121818, panel, residual_map=fallback_residual_map(common, raw))


def test_bases_are_normalized_in_the_train_metric_and_match_the_static_fast_path():
    assert find_spec(MODULE), 'The NIGHT geometry module is missing'
    from experiments.jepa_cond.night_geometry import basis_scores, projection_sensitivity
    from experiments.jepa_cond.score import conditional_moments, prior_variance, scan

    common, raw = _train()
    bases = _bases(common, raw)
    widths = {'SPREAD8': 8, 'HEAD8': 8, 'BOTTOM8': 8, 'RANDOM_WHITE_q': 8, 'FULL_INPUT': 20, 'PC1': 1}
    assert {name: b.shape for name, b in bases.items()} == {name: (20, d) for name, d in widths.items()}
    for b in bases.values():
        np.testing.assert_allclose(b.T @ np.linalg.solve(common.covariance, b), np.eye(b.shape[1]), atol=1e-9)
    np.testing.assert_array_equal(bases['SPREAD8'], common.basis)
    axes = np.linalg.eigh(np.cov((raw / common.scale).reshape(-1, 20), rowvar=False))[1][:, ::-1]
    for name, span in (('HEAD8', axes[:, 1:9]), ('BOTTOM8', axes[:, 12:]), ('PC1', axes[:, :1])):
        np.testing.assert_allclose(span @ (span.T @ bases[name]), bases[name], atol=1e-9)
    np.testing.assert_allclose(axes[:, 0] @ bases['HEAD8'], 0, atol=1e-9)

    unit = projection_sensitivity(common, bases['SPREAD8'], common.scale * bases['SPREAD8'][:, 0])
    np.testing.assert_allclose(unit['onset_drift'], np.eye(8)[0], atol=1e-9)
    assert unit['steady_captured'] == pytest.approx(1) and unit['steady_fraction'] == pytest.approx(1)
    arbitrary = np.random.default_rng(2).standard_normal(20) * common.scale
    assert projection_sensitivity(common, bases['FULL_INPUT'], arbitrary)['onset_fraction'] == pytest.approx(1)
    assert projection_sensitivity(common, bases['HEAD8'], arbitrary)['onset_fraction'] < 1

    innovation = common.residual(raw[:3, :30])
    static = basis_scores(innovation, common.covariance, bases)
    for name, b in bases.items():
        linear = torch.as_tensor(innovation @ np.linalg.solve(common.covariance, b))
        identity = torch.eye(b.shape[1], dtype=torch.float64)
        expected = scan(linear, identity, prior_variance(30, b.shape[1])).numpy()
        np.testing.assert_allclose(static[name], expected, rtol=1e-8, atol=1e-10)

    forecast = common.covariance * (1 + np.random.default_rng(3).random((3, 30, 1, 1)))
    dynamic = basis_scores(innovation, forecast, bases, memory_bytes=1)
    for name, b in bases.items():
        s, j = conditional_moments(torch.as_tensor(innovation), torch.as_tensor(forecast), torch.as_tensor(b))
        expected = scan(s, j, prior_variance(30, b.shape[1])).numpy()
        np.testing.assert_allclose(dynamic[name], expected, rtol=1e-9, atol=1e-9)


def test_bases_use_only_train_inputs(monkeypatch):
    assert find_spec(MODULE), 'The NIGHT geometry module is missing'
    from experiments.jepa_cond import sources
    from experiments.jepa_cond.night_geometry import train_bases

    assert list(inspect.signature(train_bases).parameters) == ['common', 'raw_train', 'namespace', 'panel',
                                                               'residual_map']

    def forbidden(*args, **kwargs):
        raise AssertionError('basis learning touched non-TRAIN synthetic data')

    for name in ('draw', 'oracle_batch', 'delta', 'donor'):
        monkeypatch.setattr(sources.SyntheticSource, name, forbidden)
    monkeypatch.setattr(sources, '_reference', forbidden)
    monkeypatch.setattr(sources, '_donor', forbidden)
    common, raw = _train()
    first, second, other = _bases(common, raw), _bases(common, raw.copy()), _bases(common, raw, panel=1)
    for name in first:
        np.testing.assert_array_equal(first[name], second[name])
        if name != 'RANDOM_WHITE_q':
            np.testing.assert_array_equal(first[name], other[name])
    assert not np.allclose(first['RANDOM_WHITE_q'], other['RANDOM_WHITE_q'])
    _, foreign = _train(seed=1)
    with pytest.raises(ValueError, match='TRAIN'):
        _bases(common, foreign)


def test_bank3_is_calibrated_as_one_joint_arm_not_a_union_of_member_cutoffs():
    assert find_spec(MODULE), 'The NIGHT geometry module is missing'
    from experiments.jepa_cond.audit_metrics import first_hits
    from experiments.jepa_cond.night_geometry import calibrate, path_maxima, with_bank

    rng = np.random.default_rng(11)
    cal = {name: rng.standard_normal((999, 40)) for name in MEMBERS}
    scores = with_bank(cal)
    np.testing.assert_array_equal(scores['BANK3'], np.maximum(np.maximum(cal['HEAD8'], cal['SPREAD8']), cal['BOTTOM8']))
    maxima = path_maxima(scores)
    np.testing.assert_array_equal(maxima['BANK3'], np.max([maxima[name] for name in MEMBERS], axis=0))
    bounds = calibrate(maxima)
    assert set(bounds) == {*MEMBERS, 'BANK3'}
    joint = maxima['BANK3'] > bounds['BANK3'][0]
    union = np.any([maxima[name] > bounds[name][0] for name in MEMBERS], axis=0)
    assert bounds['BANK3'][1] == pytest.approx(.05) and joint.sum() == 49
    assert union.sum() > joint.sum()
    assert all(bounds['BANK3'][0] > bounds[name][0] for name in MEMBERS)
    joint_first = first_hits(scores['BANK3'], bounds['BANK3'][0])
    member_first = np.stack([first_hits(cal[name], bounds[name][0]) for name in MEMBERS])
    union_first = np.where((member_first > 0).any(axis=0), np.where(member_first > 0, member_first, 99).min(axis=0), -1)
    assert np.any(joint_first != union_first)


@pytest.fixture
def random_bank():
    """Return a synthetic TRAIN fit with its registered geometry and preassigned random white bank."""
    assert find_spec(MODULE), 'The NIGHT geometry module is missing'
    from experiments.jepa_cond.night_geometry import random_bank_bases, train_bases

    common, raw = _train()
    return common, raw, train_bases(common, raw, 2026121818, 0), random_bank_bases(common, raw, 2026121818, 0)


def test_random_bank4_extends_the_registered_map_with_preassigned_draws_and_a_joint_cutoff(random_bank):
    from experiments.jepa_cond.night_geometry import (RANDOM_BANK4, RANDOM_BANK_MEMBERS, calibrate,
                                                      fallback_residual_map, path_maxima, random_bank_bases,
                                                      random_white_seed, score_arms, with_bank)

    common, raw, registered, bank = random_bank
    assert RANDOM_BANK4 == 'RANDOM_BANK4' and len(RANDOM_BANK_MEMBERS) == 4
    assert RANDOM_BANK_MEMBERS[0] == 'RANDOM_WHITE_q' and tuple(bank) == RANDOM_BANK_MEMBERS
    assert list(inspect.signature(random_bank_bases).parameters)[:4] == ['common', 'raw_train', 'namespace', 'panel']
    seeds = [random_white_seed(2026121818, 0, k) for k in range(4)]
    assert seeds[0] == random_white_seed(2026121818, 0)
    assert seeds == [int(np.random.SeedSequence(words).generate_state(1)[0])
                     for words in ([2026121818, 3, 0], *([2026121818, 3, 0, k] for k in (1, 2, 3)))]
    assert len(set(seeds)) == 4
    with pytest.raises(ValueError, match='draw_index'):
        random_white_seed(2026121818, 0, 4)

    np.testing.assert_array_equal(bank['RANDOM_WHITE_q'], registered['RANDOM_WHITE_q'])
    fallback = random_bank_bases(common, raw, 2026121818, 0, residual_map=fallback_residual_map(common, raw))
    np.testing.assert_array_equal(fallback['RANDOM_WHITE_q'], _bases(common, raw)['RANDOM_WHITE_q'])
    projectors = {}
    for name, b in bank.items():
        assert b.shape == (20, 8)
        np.testing.assert_allclose(b.T @ np.linalg.solve(common.covariance, b), np.eye(8), atol=1e-9)
        projectors[name] = b @ np.linalg.solve(common.covariance, b).T
    for i, first in enumerate(RANDOM_BANK_MEMBERS):
        for second in RANDOM_BANK_MEMBERS[i + 1:]:
            assert not np.allclose(projectors[first], projectors[second], atol=1e-6)
    other = random_bank_bases(common, raw, 2026121818, 1)
    assert all(not np.allclose(bank[name], other[name]) for name in RANDOM_BANK_MEMBERS)
    with pytest.raises(ValueError, match='TRAIN'):
        random_bank_bases(common, _train(seed=1)[1], 2026121818, 0)

    innovation = common.residual(raw[:3, :30])
    bases = {**{name: registered[name] for name in MEMBERS}, **bank}
    scored = score_arms(innovation, {'STATIC': common.covariance}, bases)['STATIC']
    assert set(scored) == {*bases, 'BANK3', RANDOM_BANK4}
    np.testing.assert_array_equal(scored[RANDOM_BANK4], np.maximum.reduce([scored[n] for n in RANDOM_BANK_MEMBERS]))
    np.testing.assert_array_equal(scored['BANK3'], np.maximum.reduce([scored[n] for n in MEMBERS]))
    partial = score_arms(innovation, {'STATIC': common.covariance}, {n: bank[n] for n in RANDOM_BANK_MEMBERS[:3]})
    assert set(partial['STATIC']) == set(RANDOM_BANK_MEMBERS[:3])

    rng = np.random.default_rng(13)
    cal = {name: rng.standard_normal((999, 40)) for name in RANDOM_BANK_MEMBERS}
    maxima = path_maxima(with_bank(cal, RANDOM_BANK_MEMBERS, RANDOM_BANK4))
    np.testing.assert_array_equal(maxima[RANDOM_BANK4], np.max([maxima[n] for n in RANDOM_BANK_MEMBERS], axis=0))
    bounds = calibrate(maxima)
    assert set(bounds) == {*RANDOM_BANK_MEMBERS, RANDOM_BANK4}
    joint = maxima[RANDOM_BANK4] > bounds[RANDOM_BANK4][0]
    union = np.any([maxima[n] > bounds[n][0] for n in RANDOM_BANK_MEMBERS], axis=0)
    assert bounds[RANDOM_BANK4][1] == pytest.approx(.05) and joint.sum() == 49
    assert union.sum() > joint.sum()
    assert all(bounds[RANDOM_BANK4][0] > bounds[n][0] for n in RANDOM_BANK_MEMBERS)


def test_random_residual_deltas_have_the_registered_norm_and_independent_base_streams():
    assert find_spec(MODULE), 'The NIGHT geometry module is missing'
    from experiments.jepa_fast.financial_core import reference, shift
    from experiments.jepa_cond.night_geometry import random_residual_deltas

    rng = np.random.default_rng(5)
    rows = rng.standard_normal((400, 20)) @ (np.linalg.qr(rng.standard_normal((20, 20)))[0] * np.linspace(3, .2, 20)).T
    u, lam = reference(rows)
    key = (2026121818, 1, 0, 2)
    deltas = random_residual_deltas(u, lam, .125, [0, 1, 2, 7], key)
    assert deltas.shape == (4, 20)
    precision = np.linalg.inv((u * lam) @ u.T)
    np.testing.assert_allclose(np.einsum('ij,jk,ik->i', deltas, precision, deltas), .25, rtol=1e-9)
    whitened = deltas @ u / np.sqrt(lam)
    np.testing.assert_allclose(whitened[:, 0], 0, atol=1e-12)
    np.testing.assert_allclose(np.linalg.norm(whitened, axis=1), .5, rtol=1e-12)
    np.testing.assert_array_equal(random_residual_deltas(u, lam, .125, [7], key)[0], deltas[3])
    np.testing.assert_allclose(random_residual_deltas(u, lam, .5, [0, 1, 2, 7], key), 2 * deltas, rtol=1e-12)
    assert not np.allclose(random_residual_deltas(u, lam, .125, [0], (2026121818, 1, 1, 2))[0], deltas[0])
    assert len({tuple(np.round(row, 12)) for row in deltas}) == 4
    assert not np.allclose(np.abs(deltas), np.abs(shift(u, lam, .125, 'DIFFUSE')))
    with pytest.raises(ValueError, match='descending'):
        random_residual_deltas(u[:, ::-1], lam[::-1], .125, [0], key)


def test_fixed_score_equals_the_conditional_formula_on_every_one_based_day():
    assert find_spec(MODULE), 'The NIGHT geometry module is missing'
    from experiments.jepa_cond.audit_metrics import first_hits
    from experiments.jepa_cond.night_geometry import basis_scores
    from experiments.jepa_cond.score import conditional_moments, prior_variance, scan

    n, horizon, p, d, onset = 2, 250, 3, 2, 126
    root = np.array([[1.2, 0., 0.], [.3, .8, 0.], [-.2, .4, .6]])
    covariance = root @ root.T
    basis = np.array([[1., .2], [0., 1.], [.5, -.3]])
    innovation = np.random.default_rng(7).standard_normal((n, horizon, p)) @ root.T
    innovation[:, onset - 1:] += np.array([.9, -.6, .4])
    fixed = basis_scores(innovation, covariance, {'B': basis})['B']

    s, a = conditional_moments(torch.as_tensor(innovation), torch.as_tensor(covariance).expand(n, horizon, p, p),
                               torch.as_tensor(basis))
    conditional = scan(s, a, prior_variance(horizon, d)).numpy()

    information = basis.T @ np.linalg.solve(covariance, basis)
    score = innovation @ np.linalg.solve(covariance, basis)
    v = prior_variance(horizon, d)
    prefix = np.concatenate((np.zeros((n, 1, d)), score.cumsum(axis=1)), axis=1)
    expected = np.empty((n, horizon))
    for end in range(horizon):
        starts = np.arange(end + 1)
        sums = prefix[:, end + 1, None] - prefix[:, starts]
        lengths = (end + 1 - starts)[:, None, None]
        solved = np.linalg.solve(lengths * information + np.eye(d) / v, sums[..., None])[..., 0]
        logdet = np.linalg.slogdet(np.eye(d) + v * lengths * information)[1]
        expected[:, end] = (.5 * np.einsum('nkd,nkd->nk', sums, solved) - .5 * logdet).max(axis=1)

    first_day = .5 * np.einsum('nd,nd->n', score[:, 0], np.linalg.solve(information + np.eye(d) / v, score[:, 0].T).T)
    first_day -= .5 * np.linalg.slogdet(np.eye(d) + v * information)[1]
    np.testing.assert_allclose(fixed[:, 0], first_day, rtol=1e-10, atol=1e-12)
    np.testing.assert_allclose(fixed, expected, rtol=1e-10, atol=1e-10)
    np.testing.assert_allclose(conditional, expected, rtol=1e-10, atol=1e-10)
    np.testing.assert_allclose(fixed[:, onset - 1:250], conditional[:, onset - 1:250], rtol=1e-10, atol=1e-10)
    boundary = float(expected[:, :onset - 1].max()) + 1e-6
    hits = first_hits(fixed, boundary)
    np.testing.assert_array_equal(hits, first_hits(conditional, boundary))
    assert np.all((hits >= onset) & (hits <= 250))
