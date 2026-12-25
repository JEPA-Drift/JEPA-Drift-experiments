"""Focused contracts of the opt-in GARCH background of the L4-G3 random-coordinate screen."""
import numpy as np
import pytest

from experiments import audit_c10dr_run as R
from experiments import audit_c10dr_sim as S
from experiments import conditional_l4_factor as F
from experiments import conditional_l4_factor_precondition as P
from experiments import conditional_l4_predictive_g3 as N


KEY = 'predictive-g3-garch-test', N.GARCH, 0
COUNTS = dict(fit=80, cal=20, hold=2, alt=2)


def test_opt_in_scale_is_predictable_and_default_draws_are_unchanged():
    path, scale = S.draw_path(*KEY, 'ALT', 3, with_scale=True)
    shape = S.DAYS + S.BURN, S.WIDTH
    eps = S.stream(*KEY, 'ALT', 3, 'PATH').standard_t(S.T_DF, shape) * np.sqrt((S.T_DF - 2) / S.T_DF)
    var, old = np.ones(S.WIDTH), np.empty_like(eps)
    for t in range(len(eps)):
        old[t] = np.sqrt(var) * eps[t]
        var = 1 - S.GARCH_A - S.GARCH_B + S.GARCH_A * old[t] ** 2 + S.GARCH_B * var
    np.testing.assert_array_equal(S.draw_path(*KEY, 'ALT', 3), old[S.BURN:])
    np.testing.assert_array_equal(path, old[S.BURN:])
    np.testing.assert_allclose(path / scale, eps[S.BURN:])
    following = 1 - S.GARCH_A - S.GARCH_B + S.GARCH_A * path[:-1] ** 2 + S.GARCH_B * scale[:-1] ** 2
    np.testing.assert_allclose(scale[1:] ** 2, following)
    gaussian = KEY[0], 'GAUSSIAN', 0, 'ALT', 3
    path, scale = S.draw_path(*gaussian, with_scale=True)
    np.testing.assert_array_equal(path, S.draw_path(*gaussian))
    assert (scale == 1).all()


def test_state_oracle_scores_are_causal():
    mix, t = F.mixing(N.RANDOM_NAMESPACE), 150
    fit, fit_scale = S.draw_path(*KEY, 'FIT', 0, 300, with_scale=True)
    arm = N.fit_state_arm(fit @ mix, fit_scale, mix)
    path, scale = S.draw_path(*KEY, 'ALT', 0, with_scale=True)
    changed = path.copy()
    changed[t:] *= -3.
    before, after = (P.score({N.STATE_ORACLE: arm}, N.normalize_state((z @ mix)[None], scale, mix))[N.STATE_ORACLE]
                     for z in (path, changed))
    np.testing.assert_allclose(before[:, :t], after[:, :t], rtol=1e-9)
    assert np.abs(before[:, t:] - after[:, t:]).max() > 1e-3


def test_run_holds_state_fixed_and_gives_ordinary_arms_physical_paths(monkeypatch):
    normalized, scored = [], []
    normalize, score = N.normalize_state, N.score

    def spy_normalize(paths, scale, mix):
        out = normalize(paths, scale, mix)
        normalized.append((scale, mix, out))
        return out

    def spy_score(arms, paths, cost=None):
        scored.append((tuple(arms), paths))
        return score(arms, paths, cost)

    monkeypatch.setattr(N, 'normalize_state', spy_normalize)
    monkeypatch.setattr(N, 'score', spy_score)
    rows = N.run(COUNTS, KEY[0], random_coordinate=True, garch=True)

    mix, strata, first = F.mixing(N.RANDOM_NAMESPACE), tuple(N.RANDOM_STARTS), S.ONSET_DAY - 1
    plan = [(role, None, st, 0.) for role in ('CAL', 'HOLD') for st in strata]
    plan += [('ALT', family, st, s * amp) for family, amp in F.CELLS for st in strata for s in R.SIGNS]
    assert len(normalized) - 1 == len(scored) == len(plan) == 18
    for (role, family, st, rho), (scale, used, z), (names, x) in zip(plan, normalized[1:], scored):
        n = COUNTS[role.lower()]
        path, baseline = map(np.stack, zip(*(S.draw_path(*KEY, role, b, with_scale=True) for b in range(n))))
        expected = path / baseline
        for b in range(n if family else 0):
            lower = S.intervention_map(S.draw_support(*KEY, role, b, family), rho)
            expected[b, first:] = expected[b, first:] @ lower.T
        np.testing.assert_array_equal(used, mix)
        np.testing.assert_array_equal(scale, baseline)
        np.testing.assert_allclose(z, expected, atol=1e-10)
        coordinates = N.draw_coordinates(KEY[0], 0, role, n, N.GARCH)
        observed = N.apply_random_nuisance((expected * baseline) @ mix, st, coordinates)
        assert names == N.ARMS
        np.testing.assert_allclose(x, observed, atol=1e-10)

    assert all(tuple(r) == N.GARCH_FIELDS and r['source'] == N.GARCH and r['joint_kl_nats'] is None for r in rows)
    for table in ('RISK', 'ALT'):
        part = [r for r in rows if r['table'] == table]
        assert {(r['arm'], r['stratum']) for r in part} == {(n, st) for n in N.GARCH_ARMS for st in strata}
        assert all((r['access'] == 'ORACLE_DIAGNOSTIC') == (r['arm'] == N.STATE_ORACLE) for r in part)
    paired = [r for r in rows if r['table'] == 'PAIRED']
    assert {(r['arm'], r['reference_arm']) for r in paired} == set(N.GARCH_CONTRASTS)
    alt = [r for r in rows if r['table'] == 'ALT']
    assert all(r['kl_type'] == N.KL_TYPE and r['gaussian_reference_kl_nats'] > 0 for r in alt)


def test_garch_is_opt_in_on_the_random_mode_with_its_own_namespace(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(N, 'run', lambda *args: calls.append(args) or [])
    base = ['--output', str(tmp_path / 'new.csv'), '--garch']
    garch = [*base, '--random-coordinate']
    assert N.main(garch, lambda *args: None) == 0
    assert calls == [(dict(fit=600, cal=128, hold=256, alt=64), N.GARCH_NAMESPACE, 0, True, True)]
    assert N.main(base, lambda *args: None) == 2
    for namespace in (N.NAMESPACE, N.RANDOM_NAMESPACE):
        assert N.main([*garch, '--namespace', namespace], lambda *args: None) == 2
    assert len(calls) == 1
    with pytest.raises(ValueError):
        S.draw_path(*KEY, 'ALT', 0, 10, with_scale=True)
