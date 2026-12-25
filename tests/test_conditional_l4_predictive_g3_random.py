"""Focused contracts of the opt-in random-coordinate mode of the L4-G3 predictive runner."""
import numpy as np
import pytest

from experiments import audit_c10dr_run as R
from experiments import audit_c10dr_sim as S
from experiments import conditional_l4_factor as F
from experiments import conditional_l4_factor_precondition as P
from experiments import conditional_l4_predictive_g3 as N


COUNTS = dict(fit=80, cal=20, hold=2, alt=2)
COORDINATES = np.array([3, 17])


@pytest.fixture(scope='module')
def data():
    rng, mix = np.random.default_rng(12), F.mixing('predictive-g3-random-test')
    fit = rng.standard_normal((300, S.WIDTH)) @ mix
    return rng.standard_normal((2, S.DAYS, S.WIDTH)) @ mix, N.fit_arms(fit)


def test_coordinates_are_keyed_by_role_and_base():
    drawn = N.draw_coordinates('random-key-test', 0, 'ALT', 400)
    np.testing.assert_array_equal(drawn[:7], N.draw_coordinates('random-key-test', 0, 'ALT', 7))
    assert set(drawn.tolist()) == set(range(S.WIDTH))
    assert (drawn != N.draw_coordinates('random-key-test', 0, 'HOLD', 400)).any()


def test_nuisance_hits_each_base_coordinate_and_undo_restores_the_clean_score(data):
    paths, arms = data
    clean = N.score(arms, paths)[P.REFERENCE]
    for stratum, first in zip(N.RANDOM_STARTS, (S.DAYS, 0, 125)):
        expected = paths.copy()
        for b, c in enumerate(COORDINATES):
            expected[b, first:, c] *= 1.5
        observed = N.apply_random_nuisance(paths, stratum, COORDINATES)
        np.testing.assert_array_equal(observed, expected)
        undone = N.apply_random_nuisance(observed, stratum, COORDINATES, undo=True)
        scores = P.score({P.ORACLE: arms[P.REFERENCE]}, undone)[P.ORACLE]
        np.testing.assert_allclose(scores, clean, rtol=1e-9)


def test_same_day_rows_never_enter_either_rms(data):
    paths, arms = data
    observed = N.apply_random_nuisance(paths, 'SCALE_RANDOM_X1P5_DAY126', COORDINATES)
    t = S.ONSET_DAY - 1
    views = {N.BEFORE: (paths, observed), N.AFTER: (N.project(arms, paths), N.project(arms, observed))}
    for name, (x, y) in views.items():
        pre = arms[name].pre
        for b in range(len(x)):
            before, after = (P.prefix_scale(pre, v[b]) for v in (x, y))
            np.testing.assert_allclose(after[:t + 1], before[:t + 1])
            assert np.abs(after[t + 1] - before[t + 1]).max() > 1e-6
            np.testing.assert_allclose(P.precondition(pre, y[b])[t], (y[b][t] - pre.centre) / before[t])


def test_run_pairs_coordinates_and_gives_ordinary_arms_observed_paths_only(monkeypatch):
    namespace, forward, undone, scored = 'predictive-g3-random-smoke', [], [], []
    nuisance, score = N.apply_random_nuisance, N.score

    def spy_nuisance(paths, stratum, coordinates, undo=False):
        out = nuisance(paths, stratum, coordinates, undo)
        (undone if undo else forward).append((paths, stratum, coordinates, out))
        return out

    def spy_score(arms, paths, cost=None):
        scored.append((tuple(arms), paths))
        return score(arms, paths, cost)

    monkeypatch.setattr(N, 'apply_random_nuisance', spy_nuisance)
    monkeypatch.setattr(N, 'score', spy_score)
    rows = N.run(COUNTS, namespace, random_coordinate=True)

    strata = tuple(N.RANDOM_STARTS)
    assert len(forward) == len(undone) == len(scored) == 18
    for f, u, (names, x) in zip(forward, undone, scored):
        assert names == N.ARMS and x is f[3] and u[0] is f[3]
    for role, calls in zip(('CAL', 'HOLD', 'ALT'), (forward[:3], forward[3:6], forward[6:])):
        expected = N.draw_coordinates(namespace, 0, role, COUNTS[role.lower()])
        for f in calls:
            np.testing.assert_array_equal(f[2], expected)
    for calls in (forward[:3], forward[3:6]):
        assert tuple(f[1] for f in calls) == strata
        for f in calls:
            np.testing.assert_array_equal(f[0], calls[0][0])
    alt = forward[6:]
    for cell in (alt[:6], alt[6:]):
        assert [f[1] for f in cell] == [st for st in strata for _ in R.SIGNS]
        for k in range(len(R.SIGNS)):
            for f in cell[k::2]:
                np.testing.assert_array_equal(f[0], cell[k][0])
            np.testing.assert_allclose(cell[k][0][:, :125], alt[0][0][:, :125])
        assert not np.array_equal(cell[0][0], cell[1][0])

    assert all(tuple(r) == N.RANDOM_FIELDS and r['nuisance_policy'] == N.NUISANCE_POLICY for r in rows)
    for table in ('RISK', 'ALT'):
        part = [r for r in rows if r['table'] == table]
        assert {(r['arm'], r['stratum']) for r in part} == {(n, st) for n in N.RANDOM_ARMS for st in strata}
        assert all(r['alpha'] == .05 and r['access'] == P.access(r['arm']) for r in part)
    paired = [r for r in rows if r['table'] == 'PAIRED']
    assert {(r['arm'], r['reference_arm']) for r in paired} == set(N.RANDOM_CONTRASTS)
    kl = {r['family']: r['joint_kl_nats'] for r in rows if r['table'] == 'ALT'}
    assert kl['ONE'] == pytest.approx(kl['EIGHT'], rel=1e-9)


def test_default_run_never_touches_the_random_mode(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError('default mode used the random-coordinate path')

    monkeypatch.setattr(N, 'draw_coordinates', refuse)
    monkeypatch.setattr(N, 'apply_random_nuisance', refuse)
    rows = N.run(COUNTS, 'predictive-g3-default-smoke')
    assert not {'access', 'nuisance_policy'} & set(N.FIELDS)
    assert all(tuple(r) == N.FIELDS and r['schema'] == 'l4-g3-predictive-nuisance-v1' for r in rows)
    risk = [r for r in rows if r['table'] == 'RISK']
    assert {(r['arm'], r['stratum']) for r in risk} == {(n, st) for n in N.ARMS for st in N.STRATA}
    assert {r['alpha'] for r in risk} == {.05, .075}


def test_cli_keeps_the_old_default_and_refuses_reuse_and_overwrite(monkeypatch, tmp_path):
    calls, saved, out = [], [], tmp_path / 'new.csv'
    monkeypatch.setattr(N, 'run', lambda *args: calls.append(args) or [])
    base, random = ['--output', str(out)], ['--output', str(out), '--random-coordinate']
    counts = dict(fit=600, cal=128, hold=256, alt=64)
    assert N.main(base, lambda *args: saved.append(args)) == 0
    assert N.main(random, lambda *args: saved.append(args)) == 0
    assert calls == [(counts, 'l4-predictive-signal-20261224T235326Z-g3-nuisance', 0, False),
                     (counts, N.RANDOM_NAMESPACE, 0, True)]
    assert N.main([*random, '--namespace', N.NAMESPACE], lambda *args: saved.append(args)) == 2
    assert N.main([*base, '--namespace', N.RANDOM_NAMESPACE], lambda *args: saved.append(args)) == 2
    out.write_text('kept')
    assert N.main(random, lambda *args: saved.append(args)) == 2
    assert out.read_text() == 'kept'
