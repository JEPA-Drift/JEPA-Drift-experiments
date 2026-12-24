"""Focused contracts of the L4-G3 predictable preconditioning runner."""
import numpy as np
import pytest

from experiments import audit_c10dr_detectors as D
from experiments import audit_c10dr_sim as S
from experiments import conditional_l4_factor as F
from experiments import conditional_l4_factor_precondition as P


@pytest.fixture(scope='module')
def data():
    rng, mix = np.random.default_rng(7), F.mixing('precondition-test')
    fit = rng.standard_normal((300, S.WIDTH)) @ mix
    return fit, rng.standard_normal((3, S.DAYS, S.WIDTH)) @ mix, P.fit_arms(fit)


@pytest.mark.parametrize('kind', ('RMS', 'MAD'))
def test_scale_uses_strictly_earlier_rows(data, kind):
    fit, paths, _ = data
    pre, t = P.fit_preconditioner(fit, kind), 150
    changed = paths[0].copy()
    changed[t:] *= 50.
    before, after = P.prefix_scale(pre, paths[0]), P.prefix_scale(pre, changed)
    np.testing.assert_array_equal(before[:t + 1], after[:t + 1])
    assert (after[t + P.LOOKBACK] > before[t + P.LOOKBACK]).all()


def test_scores_are_causal(data):
    _, paths, arms = data
    changed = paths.copy()
    changed[:, 150:] *= -3.
    before, after = P.score(arms, paths), P.score(arms, changed)
    for name in arms:
        np.testing.assert_allclose(before[name][:, :150], after[name][:, :150], rtol=1e-9)


@pytest.mark.parametrize('kind', ('RMS', 'MAD'))
def test_warmup_and_lower_bound(data, kind):
    fit, paths, _ = data
    pre = P.fit_preconditioner(fit, kind)
    np.testing.assert_array_equal(P.prefix_scale(pre, paths[0])[:P.LOOKBACK], np.tile(pre.scale, (P.LOOKBACK, 1)))
    constant = np.tile(pre.centre, (S.DAYS, 1))
    np.testing.assert_array_equal(P.prefix_scale(pre, constant)[P.LOOKBACK:],
                                  np.tile(P.FLOOR * pre.scale, (S.DAYS - P.LOOKBACK, 1)))
    assert np.isfinite(P.precondition(pre, constant)).all()


def test_fixed_diagonal_scale_invariance(data):
    fit, paths, arms = data
    centre = fit.mean(axis=0)
    scaled = centre + (paths - centre) * np.geomspace(.5, 5., S.WIDTH)
    before, after = P.score(arms, paths), P.score(arms, scaled)
    np.testing.assert_allclose(before[P.RAW][:, D.FIRST_INDEX:], after[P.RAW][:, D.FIRST_INDEX:], rtol=1e-8)
    settled = P.LOOKBACK + 63
    for name in P.PRECONDITIONED:
        np.testing.assert_allclose(before[name][:, settled:], after[name][:, settled:], rtol=1e-8)
    assert np.abs(before[P.REFERENCE] - after[P.REFERENCE])[:, D.FIRST_INDEX:].max() > .1


def test_raw_invariance_fails_only_while_scale_changes_inside_the_window(data):
    fit, paths, arms = data
    centre, onset = fit.mean(axis=0), S.ONSET_DAY - 1
    changed = paths.copy()
    changed[:, onset:, -1] = centre[-1] + S.NUISANCE * (paths[:, onset:, -1] - centre[-1])
    raw = {P.RAW: arms[P.RAW]}
    before, after = P.score(raw, paths)[P.RAW], P.score(raw, changed)[P.RAW]
    np.testing.assert_allclose(before[:, onset + 63:], after[:, onset + 63:], rtol=1e-8)
    assert np.abs(before - after)[:, onset:onset + 63].max() > 1e-3


def test_projection_and_reference_come_from_fit_only(data):
    fit, paths, arms = data
    P.score(arms, 10. * paths)
    for name, kind in P.PRECONDITIONED.items():
        z = P.precondition(P.fit_preconditioner(fit, kind), fit)[P.LOOKBACK:]
        g, model = S.fit_geometry(z), arms[name].model
        y = (z - g.centre) @ g.basis[:, 1:]
        np.testing.assert_array_equal(model.centre, g.centre)
        np.testing.assert_array_equal(model.w, g.basis[:, 1:])
        np.testing.assert_allclose(model.reference, y.T @ y / len(y), atol=1e-12)


def test_run_reports_both_policies_and_isolates_the_oracle():
    rows = P.run(dict(fit=80, cal=20, hold=2, alt=2), 'precondition-smoke', oracle=True)
    assert all(tuple(r) == P.FIELDS for r in rows)
    risk = [r for r in rows if r['table'] == 'RISK']
    alt = [r for r in rows if r['table'] == 'ALT']
    assert {(r['policy_role'], r['stratum']) for r in risk} == {
        (role, st) for role in ('PRIMARY', 'DIAGNOSTIC') for st in S.STRATA}
    cut = {(r['policy'], r['alpha'], r['arm']): r['threshold'] for r in risk}
    assert all(cut['COMPOSITE', a, n] >= c for (p, a, n), c in cut.items() if p == 'CLEAN')
    oracle = [r for r in risk + alt if r['arm'] == P.ORACLE]
    assert oracle and all(r['access'] == 'ORACLE_DIAGNOSTIC' for r in oracle)
    assert all(r[k] is None for r in oracle
               for k in ('risk_minus_ref', 'loss_minus_ref', 'recall_minus_ref', 'in_risk_neighborhood'))
    kl = {r['family']: r['joint_kl_nats'] for r in alt}
    assert kl['ONE'] == pytest.approx(kl['EIGHT'], rel=1e-9)


def test_main_refuses_a_prior_namespace_and_a_short_fit(tmp_path):
    def saver(path, rows):
        raise AssertionError('a refused request must not be saved')

    output = str(tmp_path / 'out.csv')
    assert P.main(['--output', output, '--namespace', F.NAMESPACE], saver) == 2
    assert P.main(['--output', output, '--fit', str(P.MINIMUM['fit'] - 1)], saver) == 2
