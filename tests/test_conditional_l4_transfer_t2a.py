"""Contracts of T2A: edge graph, AUX_TEST isolation, fit and evaluation boundaries, spectra and one smoke cell."""
import inspect

import numpy as np
import pytest

from experiments import conditional_l4_context as C
from experiments import conditional_l4_matched as M
from experiments import conditional_l4_predictive_t1 as T
from experiments import conditional_l4_transfer_t2a as X

SPACE = 'test-l4-transfer-t2a'
COUNTS = dict(aux=8192, aux_dev=1024, train=(128,), dev=256, cal=2, hold=2, alt=2)
T1_ARMS = ('ORACLE', T.REFERENCE, 'MOMENT_PLANE', 'PCA', 'RANDOM')


@pytest.fixture(scope='module')
def world():
    """One p = 8 world with a T1-sized PRETRAIN."""
    return T.simulate(SPACE, 8, COUNTS)


@pytest.fixture(scope='module')
def fitted(world):
    """Both auxiliary forecasters, fitted from PRETRAIN and AUX_DEV alone."""
    aux = world[0]
    return X.fit_auxiliary(aux['PRETRAIN'], aux['AUX_DEV'])


@pytest.fixture(scope='module')
def smoke(tmp_path_factory):
    """One smoke cell through main, logging every fit, the AUX_TEST draw and every score in call order."""
    saved, events = [], []

    def logged(name, original):
        def call(*args, **kwargs):
            events.append(name)
            return original(*args, **kwargs)
        return call
    with pytest.MonkeyPatch.context() as patch:
        for module, attribute, name in ((T, 'fit_probe', 'fit'), (M, 'fit_matched', 'fit'), (T, 'score', 'score'),
                                        (X, 'auxiliary_test', 'aux_test')):
            patch.setattr(module, attribute, logged(name, getattr(module, attribute)))
        path = tmp_path_factory.mktemp('t2a') / 'cell.csv'
        assert X.main(['--smoke', '--context-dim', '8', '--output', str(path)], lambda *args: saved.append(args)) == 0
    return saved, events


def arrays(world):
    """Every array of a simulated T1 world."""
    aux, observed, privileged = world
    return [*(v for data in (aux, observed) for pair in data.values() for v in pair), privileged['axes'],
            *privileged['null_r'].values()]


def test_edge_graph_maps_the_held_out_pair():
    """Paths come from the graph, compose the true held-out r exactly, refit by least squares, and stay bounded."""
    assert X.PATHS == ((1, 2), (3, 4)) and [X.NAMES[i] for path in X.PATHS for i in path] == ['13', '14', '23', '24']
    rng = np.random.default_rng(1)
    axes, x = T.orthonormal(rng, 8, T.AXES), rng.standard_normal((1000, 8))

    def truth(c):
        return np.stack([T.correlation(c, axes, edge) for edge in T.EDGES], -1)
    held, r = T.correlation(x, axes, T.HELD_OUT), truth(x)
    np.testing.assert_allclose(X.form_known(truth, 1 / T.RHO)(x), held, atol=1e-12)
    assert not np.allclose(.5 * (r[:, 0] * r[:, 1] + r[:, 3] * r[:, 4]) / T.RHO, held)
    g = X.composition(r)
    assert X.refit_scale(g, np.stack([g / T.RHO, np.ones_like(g)], -1)) == pytest.approx(1 / T.RHO)
    extreme = X.form_known(lambda c: np.full((*c.shape[:-1], 5), C.R_MAX), 1 / X.RHO_FLOOR)
    assert np.abs(extreme(x)).max() <= C.R_MAX
    with pytest.raises(ValueError):
        X.refit_scale(np.zeros(4), np.ones((4, 2)))


def test_aux_test_has_its_own_stream_and_leaves_t1_untouched():
    """AUX_TEST rows are nested, follow the five-task law, and share no stream with T1, whose arrays are unchanged."""
    space = T.world_key(0, 8, True)
    before = T.simulate(space, 8, T.SMOKE)
    x, y = X.load_aux_test(0, 8, 64, smoke=True)
    after = T.simulate(space, 8, T.SMOKE)
    for left, right in zip(arrays(before), arrays(after)):
        np.testing.assert_array_equal(left, right)
    axes = before[2]['axes']
    for short, full in zip(X.auxiliary_test(space, 16, axes), (x, y)):
        np.testing.assert_array_equal(short, full[:16])
    e = X.aux_test_stream(space, 'INNOVATION').standard_normal((64, 5, 2))
    r = np.stack([T.correlation(x, axes, edge) for edge in T.EDGES], -1)
    np.testing.assert_allclose(y, T.pair_outcomes(e, r), atol=1e-12)
    t1 = [T.stream(space, role, base, purpose).standard_normal(8) for role in T.ROLES for base in (0, 1)
          for purpose in T.RESERVED.get(role, ('CONTEXT', 'INNOVATION'))]
    ours = [X.aux_test_stream(space, purpose).standard_normal(8) for purpose in ('CONTEXT', 'INNOVATION')]
    assert not any(np.allclose(a, b) for a in ours for b in t1) and not np.allclose(*ours)
    assert not np.allclose(X.load_aux_test(1, 8, 64, smoke=True)[0], x)
    assert not np.allclose(before[0]['PRETRAIN'][0][:64], x)
    with pytest.raises(ValueError):
        X.aux_test_stream(space, 'AXES')


def test_fits_read_auxiliary_or_train_and_dev_only(world, fitted):
    """Fitters take no axes, rho, AUX_TEST or evaluation role, and FORM_KNOWN_ZERO reads no target label."""
    aux, observed, _ = world
    for function in (X.fit_auxiliary, X.fit_pooled, X.fit_matched_edges, X.fit_cells):
        assert not {'axes', 'rho', 'aux_test', 'observed'} & set(inspect.signature(function).parameters)
    pooled, matched = fitted[X.POOLED].metadata, fitted[X.MATCHED].metadata
    assert pooled['useful'] and X.RHO_FLOOR <= pooled['rho_hat'] <= C.R_MAX
    assert {edge['space'] for edge in matched['edges']} <= {'PLANE', 'FULL'}
    representations = T.analytic_representations(aux['PRETRAIN'], SPACE)
    x, y = observed['TRAIN']
    cells, flipped = (X.fit_cells(representations, fitted, train, observed['DEV'], (128,))
                      for train in ((x, y), (x, y * np.array([1., -1.]))))
    assert len(cells) == len(flipped) == 9 + 4 * sum(f.metadata['useful'] for f in fitted.values())
    hold = observed['HOLD'][0]
    for cell, other in zip(cells, flipped):
        kind = cell.identity['kind']
        assert cell.identity['target_label_budget'] == (0 if kind == 'FORM_ZERO' else 128)
        if kind == 'FORM_ZERO':
            np.testing.assert_array_equal(cell.predict(hold), other.predict(hold))
        if kind == 'FORM_REFIT':
            assert other.identity['scale'] == pytest.approx(-cell.identity['scale'])


def test_aux_test_gains_spectrum_and_shapes(world, fitted):
    """Effective rank reads the spectrum, true r gain on AUX_TEST, and fitted forecasters keep bounded (..., 5) shapes."""
    rng = np.random.default_rng(0)
    values, rank = X.spectrum(rng.standard_normal((4000, 5)))
    assert values.shape == (5,) and np.all(np.diff(values) <= 0) and 4.8 < rank <= 5
    assert X.spectrum(np.repeat(rng.standard_normal((4000, 1)), 5, 1))[1] == pytest.approx(1)
    axes = world[2]['axes']
    aux_test = X.auxiliary_test(SPACE, 2048, axes)
    truth = X.Forecaster(lambda c: np.stack([T.correlation(c, axes, e) for e in T.EDGES], -1), 'TEST', 0, 0., {})
    oracle = X.aux_test_diagnostics(truth, aux_test)
    assert oracle['n_aux_test'] == 2048 and oracle['aux_test_qml_gain_min'] > 0
    assert oracle['aux_test_effective_rank'] > 4.5 and sum(k.startswith('aux_test_qml_gain_se_') for k in oracle) == 5
    assert X.aux_test_diagnostics(fitted[X.POOLED], aux_test)['aux_test_qml_gain_mean'] > 0
    assert X.offline_planes(fitted[X.POOLED], axes)['plane_error_max'] < .5
    for forecaster in fitted.values():
        assert forecaster.predict(np.zeros((2, 3, 8))).shape == (2, 3, 5)
        assert np.abs(forecaster.predict(1e3 * aux_test[0][:64])).max() <= C.R_MAX
        assert len(X.offline_planes(forecaster, axes)) == 6


def test_smoke_cell_fits_everything_before_scoring(smoke):
    """Every fit precedes the single AUX_TEST draw, which precedes every score; rows are aggregate and labelled."""
    (saved, events), tables = smoke, {}
    assert len(saved) == 1
    for row in saved[0][1]:
        tables.setdefault(row['table'], []).append(row)
    last_fit = max(i for i, event in enumerate(events) if event == 'fit')
    assert events.count('aux_test') == 1 and last_fit < events.index('aux_test') < events.index('score')
    aux = {row['arm']: row for row in tables['DIAGNOSTIC'] if row['kind'] == 'AUXILIARY'}
    useful = sum(bool(row['useful']) for row in aux.values())
    assert set(aux) == {X.POOLED, X.MATCHED} and {row['n_aux_test'] for row in aux.values()} == {256}
    assert aux[X.POOLED]['auxiliary_parameters'] == T.DIM * 8 + 5 * 15
    assert len(tables['FORECAST']) == 10 + 4 * useful and len(tables['POLICY']) == 8 * (10 + 4 * useful)
    assert len(tables['CONTRAST']) == 330 + 528 * useful
    head = tables['HEADLINE']
    assert {row['alpha'] for row in head} == {X.ALPHA} and {row['readout'] for row in head} == set(C.READOUTS)
    assert {row['metric'] for row in head if row['source'] == 'CONTRAST'} == {'ALT_LOSS', 'HOLD_ALARM'}
    rows = saved[0][1]
    assert all(value is None or isinstance(value, (str, int, float)) for row in rows for value in row.values())
    assert not {'axes', 'weights', 'basis'} & set(rows[0]) and {row['family'] for row in rows} == {X.FAMILY}
    for row in tables['FORECAST']:
        if row['kind'] != 'ORACLE':
            assert row['modeled_parameters'] == row['auxiliary_parameters'] + row['target_fitted_parameters']
    zero = [row for table in ('FORECAST', 'CONTRAST') for row in tables[table] if row['kind'] == 'FORM_ZERO']
    assert all(row['target_label_budget'] == 0 for row in zero)
    assert all(row['zero_label_repeated'] for row in zero if row['table'] == 'CONTRAST')
    assert all(row['train_size'] == 0 for row in zero if row['table'] == 'FORECAST')
    assert {*T1_ARMS, X.TARGET_MATCHED} <= {row['arm'] for row in tables['FORECAST']}


def test_t1_arms_reproduce_the_t1_rows(smoke):
    """RAW, MOMENT_PLANE, PCA, RANDOM and ORACLE equal the T1 runner on the same smoke cohorts."""
    reference = T.run(0, 8, dict(T.SMOKE), sorted(T.ALPHAS, reverse=True), smoke=True)

    def index(rows):
        return {(r['table'], r['arm'], r['train_size'], r.get('probe'), r.get('readout'), r.get('alpha')): r
                for r in rows if r['table'] in ('FORECAST', 'POLICY') and r['arm'] in T1_ARMS}
    ours, theirs = index(smoke[0][0][1]), index(reference)
    assert set(ours) == set(theirs) and len(theirs) == 9 * 9
    for key, row in theirs.items():
        for field in ('dev_qml_gain', 'hold_qml_gain', 'hold_risk', 'capped_loss', 'cutoff', 'recall'):
            if row.get(field) is not None:
                assert ours[key][field] == pytest.approx(row[field], rel=1e-12, abs=1e-15)


def test_cli_rejects_overwrite_and_off_plan_cells(tmp_path):
    """Existing outputs, p = 8 outside smoke, unknown worlds and unrequested PRETRAIN sizes stop before any work."""
    path, saved = tmp_path / 'old.csv', []
    path.write_text('keep')
    new = str(tmp_path / 'new.csv')
    for argv in (['--smoke', '--output', str(path)], ['--context-dim', '8', '--output', new],
                 ['--world', '2', '--smoke', '--output', new], ['--aux', '4096', '--output', new]):
        with pytest.raises(SystemExit):
            X.main(argv, lambda *args: saved.append(args))
    assert path.read_text() == 'keep' and not saved
    a = X.parser().parse_args(['--world', '101', '--aux', '32768', '--output', new])
    assert (a.world, a.aux, a.context_dim, a.smoke) == (101, 32768, X.WIDTH, False)
