import numpy as np
import pytest

from experiments import audit_angular_kernel as K
from experiments import audit_c10dr_run as R
from experiments import audit_c10dr_sim as S
from experiments import conditional_l4_accumulation as A
from experiments import conditional_l4_factor as F


NS = 'test-l4-g2-factor'
SMALL = dict(fit=120, cal=20, hold=3, alt=2)


@pytest.fixture(scope='module')
def observed():
    draws, mix = R.Draws(NS, 'GAUSSIAN', 0), F.mixing(NS)
    return mix, draws.path('FIT', 0, 600) @ mix, np.stack([draws.path('HOLD', b) @ mix for b in range(2)])


def test_cells_share_observed_kl_under_invertible_maps(observed):
    mix, fit, _ = observed
    g = S.fit_geometry(fit)
    warp = F.orthogonal('warp', S.WIDTH) * np.linspace(.5, 2., S.WIDTH)
    for family, amp in F.CELLS:
        sup = S.draw_support(NS, 'GAUSSIAN', 0, 'ALT', 0, family)
        for s in R.SIGNS:
            d = F.projection(mix, g.basis / np.sqrt(g.values), sup, s * amp)
            m = mix @ warp
            warped = K.gaussian_covariance_kl(m.T @ S.covariance_target(sup, s * amp) @ m, m.T @ m)
            assert d['kl_observed_nats'] == pytest.approx(-.5 * np.log1p(-.8 ** 2), abs=1e-9)
            assert warped == pytest.approx(d['kl_observed_nats'], abs=1e-9)
            assert .5 * d['kl_observed_nats'] < d['kl_retained_nats'] <= d['kl_observed_nats'] + 1e-9


def test_factor_gap_is_real_and_recovered_from_fit_alone(observed):
    mix, fit, _ = observed
    np.testing.assert_allclose(np.linalg.eigvalsh(mix.T @ mix), np.sort(F.LATENT_VAR))
    g, axis = S.fit_geometry(fit), mix[0] / np.linalg.norm(mix[0])
    assert np.abs(axis).max() < .95
    assert g.values[0] > 3 * g.values[1]
    assert abs(axis @ g.basis[:, 0]) > .95


def test_scoring_needs_only_observed_returns_and_is_causal(observed, monkeypatch):
    _, fit, paths = observed

    def forbidden(*args, **kwargs):
        raise AssertionError('simulator input reached the detector')

    for owner, name in ((S, 'draw_path'), (S, 'draw_support'), (S, 'covariance_target'), (F, 'mixing')):
        monkeypatch.setattr(owner, name, forbidden)
    models = F.fit_arms(fit.copy())
    scores, again = F.score(models, paths), F.score(F.fit_arms(fit), paths.copy())
    changed = paths.copy()
    changed[:, 200:] *= 5.
    later = F.score(models, changed)
    assert set(scores) == {(arm, p) for arm, names in F.ARMS.items() for p in names}
    for key, v in scores.items():
        np.testing.assert_allclose(v, again[key])
        np.testing.assert_allclose(v[:, :200], later[key][:, :200])
        assert np.isneginf(v[:, :64]).all() and np.isfinite(v[:, 64:]).all()
        assert not np.allclose(v[:, 200:], later[key][:, 200:])


def test_whitening_changes_only_the_covariance_score(observed):
    _, fit, paths = observed
    models = F.fit_arms(fit)
    bank = {p: A.METHODS[p] for p in F.BANK}
    pca, white = (A.score(models[arm], paths, None, bank) for arm in (F.PCA, F.WHITE))
    full = A.score(models[F.PCA], paths)
    assert set(full) == set(A.METHODS)
    for p in F.BANK:
        np.testing.assert_array_equal(pca[p], full[p])
        same = np.allclose(pca[p], white[p], rtol=1e-6, atol=1e-8)
        assert same == (p != 'COV_FROBENIUS')


def test_runs_are_deterministic_with_cal_only_cutoffs(tmp_path):
    saved, argv = {}, ['--output', str(tmp_path / 'new.csv'), '--namespace', NS]
    argv += [x for k, v in SMALL.items() for x in (f'--{k}', str(v))]
    assert F.main(argv, lambda path, rows: saved.update({path: rows})) == 0
    (rows,) = saved.values()

    def stable(table):
        return [{k: v for k, v in r.items() if k != 'seconds'} for r in table if r['table'] != 'INVARIANCE']

    def cuts(table):
        return {(r['alpha'], r['arm'], r['procedure']): r['stratum_cutoff'] for r in table
                if r['table'] == 'RISK' and r['stratum'] == 'CLEAN'}

    assert stable(rows) == stable(F.run('clean', SMALL, NS))
    assert len(cuts(rows)) == 2 * sum(map(len, F.ARMS.values()))
    assert cuts(rows) == cuts(F.run('clean', dict(SMALL, hold=4, alt=3), NS)) == cuts(F.run('composite', SMALL, NS))
    kl = {r['family']: r['joint_kl_nats'] for r in rows if r['table'] == 'ALT'}
    assert set(kl) == {'ONE', 'EIGHT'} and kl['ONE'] == pytest.approx(kl['EIGHT'])
