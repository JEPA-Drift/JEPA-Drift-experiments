"""Small tests for the L4-G1 geometry screen: projections, KL, causality, cutoffs and row accounting."""
import numpy as np
import pytest

from experiments import conditional_l4_geometry as G

D, K, S = G.D, G.K, G.S
STRUCTURAL = ('FIT_DIAGONAL', 'FIT_RESIDUAL_ZCA', 'FIT_RESIDUAL_PCA', 'POPULATION_IDENTITY')


@pytest.fixture(scope='module')
def fit():
    return np.random.default_rng(3).standard_normal((200, S.WIDTH)) + .2


@pytest.fixture(scope='module')
def arms(fit):
    return {a.name: a for a in G.fit_arms(fit)}


@pytest.fixture(scope='module')
def paths():
    return np.random.default_rng(4).standard_normal((2, S.DAYS, S.WIDTH))


def test_maps(fit, arms):
    assert list(arms)[0] == G.HIST and set(arms) == {G.HIST, G.ALL20, *STRUCTURAL}
    for name in STRUCTURAL:
        w = arms[name].w
        assert not w[0, 1:].any() and not w[1:, 0].any()
    for name in ('FIT_RESIDUAL_ZCA', 'FIT_RESIDUAL_PCA', G.HIST):
        z = (fit - arms[name].centre) @ arms[name].w
        np.testing.assert_allclose(np.cov(z[:, 1:], rowvar=False), np.eye(19), atol=1e-10)
    zca = arms['FIT_RESIDUAL_ZCA'].w
    np.testing.assert_allclose(zca, zca.T, atol=1e-12)
    np.testing.assert_allclose((fit - arms[G.HIST].centre) @ arms[G.HIST].w, S.to_coordinates(fit, S.fit_geometry(fit)))
    np.testing.assert_array_equal(arms['POPULATION_IDENTITY'].w, np.eye(S.WIDTH))
    assert len(arms['FIT_DIAGONAL'].pairs) == 171 and len(arms[G.ALL20].pairs) == 190


@pytest.mark.parametrize('sign', (-1, 1))
@pytest.mark.parametrize('family,amp', G.CELLS)
def test_kl_retention(arms, family, amp, sign):
    sup = S.draw_support('unit', 'GAUSSIAN', 0, 'ALT', 0, family)
    target = S.covariance_target(sup, sign * amp)
    want = -.5 * np.log(1 - amp ** 2)
    for name, arm in arms.items():
        g = G.geometry(arm, target)
        assert g['kl_full_nats'] == pytest.approx(want, abs=1e-9)
        if name == G.HIST:
            assert g['kl_retained_nats'] < want and 0 < g['kl_fraction_projected_out'] < 1
        else:
            assert g['kl_retained_nats'] == pytest.approx(want, abs=1e-9)
    g = G.geometry(arms['POPULATION_IDENTITY'], target)
    rho = G.pair_rho(sup, amp)
    assert g['max_abs_offdiag_change'] == pytest.approx(rho)
    assert g['offdiag_change_energy'] == pytest.approx(2 * len(sup) * rho ** 2)
    assert g['diag_change_energy'] == pytest.approx(0, abs=1e-12)


@pytest.mark.parametrize('values', ((1., 2., 1.), (1., 1., 2.)))
def test_kl_violations_are_rejected(arms, monkeypatch, values):
    target = S.covariance_target(((1, 2),), .3)
    sequence = iter(values)
    monkeypatch.setattr(K, 'gaussian_covariance_kl', lambda *_: next(sequence))
    with pytest.raises(FloatingPointError):
        G.geometry(arms[G.HIST], target)


def test_product_window_matches_direct_sum(arms, paths):
    arm = arms['FIT_DIAGONAL']
    z = (paths - arm.centre) @ arm.w
    got = G.product_window(z, arm)
    i, j = np.asarray(arm.pairs).T
    p = (z[:, :, i] * z[:, :, j] - arm.product[0]) / arm.product[1]
    for day in (65, 80, 96, 97, 375):
        window = p[:, max(64, day - 32):day]
        want = np.abs(window.sum(1) / np.sqrt(window.shape[1])).max(1)
        np.testing.assert_allclose(got[:, day - 1], want)


def test_scores_are_prefix_causal(arms, paths):
    cut, changed = 200, paths.copy()
    changed[:, cut:] = 3 * changed[:, cut:] + 1
    before = {n: G.score(arms[n], paths) for n in ('FIT_DIAGONAL', G.ALL20)}
    for name, old in before.items():
        new = G.score(arms[name], changed)
        assert set(new) == set(G.PROCS)
        for p in G.PROCS:
            assert np.isneginf(old[p][:, :64]).all() and np.isfinite(old[p][:, 64:]).all()
            np.testing.assert_allclose(new[p][:, :cut], old[p][:, :cut], rtol=1e-10)
            assert not np.allclose(new[p][:, cut:], old[p][:, cut:])
    for p in G.PROCS:
        assert (before[G.ALL20][p][:, 64:] >= before['FIT_DIAGONAL'][p][:, 64:] - 1e-9).all()


def test_cutoffs_are_strict_and_name_the_binding_stratum():
    clean = np.zeros((40, S.DAYS))
    clean[:, 100] = np.arange(1, 41)
    clean[:, 0] = 1000
    c = G.calibrate({'CLEAN': clean})
    assert c['binding'] == ('CLEAN',) and c['threshold'] <= 40
    assert (clean[:, 64:].max(1) > c['threshold']).sum() <= 2
    level = np.full((1, S.DAYS), float(c['threshold']))
    assert not D.alarm_outcomes(level, float(c['threshold']))['alarm'].any()
    both = G.calibrate(dict(zip(S.STRATA, (clean, 2 * clean))))
    assert both['binding'] == (S.STRATA[1],) and both['threshold'] == both['boundaries'][S.STRATA[1]]
    assert both['boundaries']['CLEAN'] == c['threshold']


@pytest.mark.parametrize('policy,n_strata', (('geometry', 0), ('clean', 1), ('composite', 2)))
def test_run_accounting(monkeypatch, tmp_path, policy, n_strata):
    monkeypatch.setattr(G, 'score', lambda arm, x: dict.fromkeys(G.PROCS, G.product_window((x - arm.centre) @ arm.w, arm)))
    saved = {}
    argv = ['--policy', policy, '--output', str(tmp_path / 'out.csv'), '--namespace', 'unit',
            '--fit', '60', '--cal', '20', '--hold', '4', '--alt', '2']
    assert G.main(argv, saver=lambda path, rows: saved.update(rows=rows)) == 0
    table = {t: [r for r in saved['rows'] if r['table'] == t] for t in ('RISK', 'ALT', 'GEOMETRY', 'COST')}
    assert all(tuple(r) == G.FIELDS and r['label'] == 'COMMON_NOMINAL_ONLY' for r in saved['rows'])
    assert len(table['RISK']) == 6 * len(G.PROCS) * n_strata
    assert len(table['ALT']) == 6 * len(G.PROCS) * len(G.CELLS) * n_strata
    assert len(table['GEOMETRY']) % (6 * len(G.CELLS)) == 0 and table['GEOMETRY']
    assert len(table['COST']) == 1 + (6 * (1 + len(G.CELLS)) if n_strata else 0)
    for r in table['RISK']:
        assert r['n_base'] == 4 and r['risk'] == pytest.approx(r['n_alarm'] / 4)
    for r in table['ALT']:
        assert r['n_base'] == 2 and r['n_paths'] == 4 and r['recall'] == pytest.approx(r['n_useful'] / 4)
        assert r['n_useful'] + r['n_prealarm'] + r['n_late'] + r['n_miss'] == 4
        assert (r['loss_minus_hist'] is None) == (r['arm'] == G.HIST)


def test_small_calibration_is_refused(tmp_path):
    argv = ['--output', str(tmp_path / 'out.csv'), '--cal', '5']
    assert G.main(argv, saver=lambda *_: pytest.fail('must not save')) == 2
