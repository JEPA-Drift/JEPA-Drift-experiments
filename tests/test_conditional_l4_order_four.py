import json
import math
import sys
from itertools import combinations, product

import numpy as np
import pytest

from experiments import conditional_l4_context as C
from experiments import conditional_l4_neural as N
from experiments import conditional_l4_order_four as O

NS, KL = O.world_key(999), N.STRENGTHS['strong']
RHO, AXES = math.sqrt(KL / (KL + 2)), O.directions(NS)
COUNTS = dict(train=(512, 1024), dev=128, cal=39, hold=4, alt=8)
ARGV = '--world 999 --train 512 1024 --dev 128 --cal 39 --hold 4 --alt 8 --device cpu --output'.split()
SETTINGS = dict(width=8, batch_size=128, epochs=2, device='cpu')


@pytest.fixture(scope='module')
def data():
    return O.cohorts(NS, COUNTS, RHO, AXES)


def fake_fitter(x, y, x_dev, y_dev, *, latent_dim, width, batch_size, epochs, seed, device):
    """Constant-amplitude sign forecaster with the diagnostic fields of the neural fit."""
    assert x.shape == (len(y), C.WIDTH) and x_dev.shape == (128, C.WIDTH) and latent_dim in O.LATENT_DIMS
    record = dict(dev_evaluations=2, chosen_epoch=1, steps=8, pretrain_rows_seen=2 * len(x), probe_rows=len(x),
                  fit_seconds=0., dev_objective_history=[.5, .75], train_prediction=[1., 2.])
    return dict(FAKE=lambda c: .2 * np.sign(c[..., 0])), dict(FAKE=record)


def leaves(value):
    """Yield every scalar of a parsed JSON value."""
    if isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from leaves(item)
    else:
        yield value


def test_world_is_fresh_nested_and_flip_paired(data):
    observed, privileged = data
    assert len({NS, O.world_key(998), O.world_key(999, 'weak'), N.world_key(999), C.FAMILY}) == 5
    np.testing.assert_allclose(AXES @ AXES.T, np.eye(4), atol=1e-12)
    small, _ = O.cohorts(NS, dict(COUNTS, train=(512,)), RHO, AXES)
    for part in range(2):
        np.testing.assert_array_equal(small['TRAIN'][part], observed['TRAIN'][part][:, :512])
    (x, y), (x0, y0), r = observed['ALT'], observed['TWIN'], privileged['ALT']
    np.testing.assert_array_equal(x, x0)
    np.testing.assert_array_equal(r, privileged['TWIN'])
    np.testing.assert_array_equal(y[:, :C.ONSET], y0[:, :C.ONSET])
    np.testing.assert_array_equal(y[..., 0], y0[..., 0])
    np.testing.assert_allclose((y0 - y)[:, C.ONSET:, 1], (2 * r * y[..., 0])[:, C.ONSET:], atol=1e-12)
    with pytest.raises(ValueError, match='ALT'):
        O.cohort(NS, 'HOLD', 2, RHO, AXES, flip=True)


def test_reflecting_hidden_axes_pairs_the_sign_law(data):
    x = data[0]['DEV'][0][0]
    h = O.null_correlation(x, 1., AXES)
    assert set(h) == {-1., 1.}
    for count in range(1, 5):
        for chosen in combinations(range(4), count):
            part = AXES[list(chosen)]
            reflected = x - 2 * (x @ part.T) @ part
            np.testing.assert_array_equal(O.null_correlation(reflected, 1., AXES), (-1) ** count * h)


def test_moments_through_degree_two_cancel_exactly():
    signs = np.array(list(product((-1., 1.), repeat=4)))
    z = signs * np.array([1., 2., 3., 4.])
    x = z @ AXES
    h = O.null_correlation(x, 1., AXES)
    np.testing.assert_array_equal(h, signs.prod(1))
    assert h.sum() == 0 and not (h @ z).any() and not ((z * h[:, None]).T @ z).any()
    assert h @ z.prod(1) == 16 * 24
    np.testing.assert_allclose(h @ C.quadratic(x), 0, atol=1e-12)


def test_hermite_basis_is_complete_and_rotation_invariant():
    rng = np.random.default_rng(0)
    x, y = rng.standard_normal((2, 16, C.WIDTH))
    q = np.linalg.qr(rng.standard_normal((C.WIDTH, C.WIDTH)))[0]
    f, exponents = O.hermite_four(x), O.EXPONENTS.tolist()
    assert f.shape == (16, 330) and len(set(map(tuple, exponents))) == 330 and set(O.EXPONENTS.sum(1)) == {4}
    quartic = (x[:, 0] ** 4 - 6 * x[:, 0] ** 2 + 3) / math.sqrt(24)
    np.testing.assert_allclose(f[:, exponents.index([1] * 4 + [0] * 4)], x[:, :4].prod(1), atol=1e-12)
    np.testing.assert_allclose(f[:, exponents.index([4] + [0] * 7)], quartic, atol=1e-12)
    np.testing.assert_allclose(O.hermite_four(x @ q) @ O.hermite_four(y @ q).T, f @ O.hermite_four(y).T, atol=1e-9)


def test_order_four_ridge_represents_a_hidden_product_without_axes(data):
    x, query = (data[0][role][0][0] for role in ('TRAIN', 'HOLD'))
    model, _ = C.ridge(O.hermite_four, x, .01 * (x @ AXES.T).prod(1))
    assert np.corrcoef(model(query), (query @ AXES.T).prod(1))[0, 1] > .99


def test_comparator_forecasts_are_bounded_and_batched(data, monkeypatch):
    observed, seen, features = data[0], [], O.hermite_four

    def spy(x):
        seen.append(len(x))
        return features(x)
    monkeypatch.setattr(O, 'hermite_four', spy)
    models, _ = O.fit_comparators(*(v[0] for v in observed['TRAIN']))
    assert set(models) == {'STATIC', 'EWMA', 'LINEAR_RIDGE', 'QUADRATIC_RIDGE', 'RBF_RIDGE', 'MOMENT_LINEAR',
                           'MOMENT_PRODUCT', O.ARM}
    full = {arm: N.forecast(arm, model, *observed['HOLD']) for arm, model in models.items()}
    assert all(np.abs(r).max() <= C.R_MAX + N.BOUND_ROUNDOFF for r in full.values())
    seen.clear()
    monkeypatch.setattr(C, 'CHUNK', 400)
    chunked = N.forecast(O.ARM, models[O.ARM], *observed['HOLD'])
    assert seen == [400, 400, 400, 300]
    np.testing.assert_allclose(chunked, full[O.ARM], atol=1e-12)
    extreme = models[O.ARM](50 * observed['HOLD'][0])
    assert np.isfinite(extreme).all() and np.abs(extreme).max() <= C.R_MAX


def test_export_is_silent_on_hidden_axes_and_fits_read_observed_train(data, tmp_path):
    (x, y), seen, saved = (v[0] for v in data[0]['TRAIN']), [], {}

    def fitter(*args, **kwargs):
        seen.append((args, kwargs))
        return fake_fitter(*args, **kwargs)
    code = O.main([*ARGV, str(tmp_path / 'out.csv')], saver=lambda path, rows: saved.update(rows=rows),
                  fitter=fitter)
    rows = saved['rows']
    assert code == 0
    assert [(len(a[0]), k['latent_dim']) for a, k in seen] == [(512, 4), (512, 8), (1024, 4), (1024, 8)]
    for args, kwargs in seen:
        assert len(args) == 4 and set(kwargs) == {'latent_dim', 'seed', *SETTINGS}
        for got, expected in zip(args, (x, y)):
            np.testing.assert_array_equal(got, expected[:len(got)])
    hidden = [AXES]
    for size in COUNTS['train']:
        moments = O.fit_comparators(x[:size], y[:size])[1]['moments']
        hidden += [moments['eigenvectors'], moments['linear_moment'], list(moments['amplitudes'].values())]
    parsed = [json.loads(row['value']) for row in rows if row['table'] in ('CELL', 'DESIGN')]
    published = {abs(v) for value in parsed for v in leaves(value) if isinstance(v, float)}
    assert published and not published & {abs(float(v)) for part in hidden for v in np.ravel(part)}
    assert {row['arm'] for row in rows if row['access'].startswith('PRIVILEGED')} == {O.ORACLE}
    assert {row['readout'] for row in rows if row['table'] == 'POLICY' and row['arm'] == O.ARM} == set(C.READOUTS)
    clock = next(json.loads(row['value']) for row in rows if row['item'] == 'clock')
    assert clock == dict(days=375, first_day=65, onset_day=126, last_useful_day=250, cap=125, inclusive=True)
    fake = next(json.loads(row['value'])['FAKE'] for row in rows if row['table'] == 'CELL' and row['latent_dim'] == 4)
    assert fake['cost']['probe_fits'] == 3 and fake['train_prediction_at_chosen'] == 1


def test_cli_boundaries_and_comparators_only(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, 'experiments.conditional_l4_neural_models', None)
    saved, output = {}, tmp_path / 'out.csv'

    def saver(path, rows):
        saved.update(rows=rows)
    for extra in ([], ['--comparators-only', '--latent-dim', '3'], ['--comparators-only', '--context-dim', '32']):
        with pytest.raises(SystemExit):
            O.main([*ARGV, str(output), *extra], saver=saver)
    assert not saved
    assert O.main([*ARGV, str(output), '--comparators-only'], saver=saver) == 0
    assert {row['latent_dim'] for row in saved['rows']} == {None}
    assert [m.parser().parse_args([*ARGV, 'x']).latent_dim for m in (O, N)] == [[4, 8], [2, 4]]


def test_neural_costs_are_scalar_and_counted():
    pytest.importorskip('torch')
    from experiments.conditional_l4_neural_models import ARMS, fit_models
    rows = O.run(999, 'weak', dict(COUNTS, train=(512,)), [.05], (4,), SETTINGS, fit_models)
    cell = next(row for row in rows if row['table'] == 'CELL' and row['latent_dim'] == 4)
    assert cell['status'] == 'OK', cell['value']
    value = json.loads(cell['value'])
    assert set(value) == set(ARMS) and not any(isinstance(v, list) for arm in value.values() for v in arm.values())
    work = {arm: (record['cost']['optimizer_steps'], record['cost']['probe_fits']) for arm, record in value.items()}
    assert work == dict(DIRECT_MLP=(8, 0), FIXED_MOMENT_PREDICTOR=(8, 3), QUADRATIC_JEPA=(8, 3), SHUFFLED=(8, 3),
                        RANDOM_FROZEN=(0, 1), PCA_FROZEN=(0, 1))
