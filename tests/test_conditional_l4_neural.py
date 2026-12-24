import json
import math
import sys

import numpy as np
import pytest

from experiments import conditional_l4_context as C
from experiments import conditional_l4_neural as N

NS, KL = N.world_key(999), N.STRENGTHS['strong']
RHO, AXES = math.sqrt(KL / (KL + 2)), C.directions(NS)
COUNTS = dict(train=(128, 256), dev=128, cal=39, hold=4, alt=8)
ARGV = '--world 999 --train 128 256 --dev 128 --cal 39 --hold 4 --alt 8 --device cpu --output'.split()
MODELS = 'experiments.conditional_l4_neural_models'


@pytest.fixture(scope='module')
def data():
    return N.cohorts(NS, COUNTS, RHO, AXES)


def fake_fitter(x, y, x_dev, y_dev, *, latent_dim, width, batch_size, epochs, seed, device):
    assert x.shape == (len(y), C.WIDTH) and y.shape == (len(x), 2)
    assert x_dev.shape == (128, C.WIDTH) and y_dev.shape == (128, 2)
    assert (width, batch_size, epochs, device) == (32, 512, 30, 'cpu')
    value = .2 if latent_dim == 2 else np.nan
    return dict(FAKE=lambda c: value * np.sign(c[..., 0])), dict(FAKE=dict(seed=seed))


def test_world_streams_are_fresh_nested_and_paired(data):
    observed, privileged = data
    assert len({NS, N.world_key(998), N.world_key(999, 'weak'), C.FAMILY}) == 4
    assert not NS.startswith(C.FAMILY)
    small, _ = N.cohorts(NS, dict(COUNTS, train=(128,), cal=20), RHO, AXES)
    for part in range(2):
        np.testing.assert_array_equal(small['TRAIN'][part], observed['TRAIN'][part][:, :128])
        np.testing.assert_array_equal(small['CAL'][part], observed['CAL'][part][:20])
    (x, y), (x0, y0), r = observed['ALT'], observed['TWIN'], privileged['ALT']
    assert x.shape == (8, C.DAYS, C.WIDTH) and y.shape == (8, C.DAYS, 2)
    np.testing.assert_array_equal(x, x0)
    np.testing.assert_array_equal(r, privileged['TWIN'])
    np.testing.assert_array_equal(y[:, :C.ONSET], y0[:, :C.ONSET])
    np.testing.assert_array_equal(y[..., 0], y0[..., 0])
    np.testing.assert_allclose((y0 - y)[:, C.ONSET:, 1], (2 * r * y[..., 0])[:, C.ONSET:], atol=1e-12)


def test_predictor_input_boundary(data):
    observed, _ = data
    models, _ = N.fit_comparators(*(v[0] for v in observed['TRAIN']))
    assert {'STATIC', 'EWMA', 'QUADRATIC_RIDGE', 'RBF_RIDGE', 'MOMENT_PRODUCT', 'MATCHED_PRODUCT'} <= set(models)
    (x, y), cut = observed['HOLD'], 200
    changed = y.copy()
    changed[:, cut:] = 3 - changed[:, cut:]
    for arm, model in models.items():
        r, later = N.forecast(arm, model, x, y), N.forecast(arm, model, x, changed)
        assert r.shape == x.shape[:-1]
        np.testing.assert_array_equal(later[:, :cut + 1], r[:, :cut + 1])
        assert np.array_equal(later, r) == (arm != 'EWMA')
    for bad in (lambda c: np.full(c.shape[:-1], np.nan), lambda c: np.ones(c.shape[:-1]), lambda c: 0 * c):
        with pytest.raises(ValueError, match='BAD'):
            N.forecast('BAD', bad, x, y)


def test_cutoffs_are_strict_and_cal_only(data):
    observed, privileged = data
    copied = dict(observed, HOLD=observed['CAL'])
    first = N.arm_rows('ORACLE_C1', privileged, observed, [.05])
    second = N.arm_rows('ORACLE_C1', dict(privileged, HOLD=privileged['CAL']), copied, [.05])
    pairs = [(a, b) for a, b in zip(first, second) if a['table'] == 'POLICY']
    assert [a['readout'] for a, _ in pairs] == list(C.READOUTS)
    for a, b in pairs:
        assert a['cutoff'] == b['cutoff'] and a['rank_size'] == .05
        assert b['hold_risk'] == pytest.approx(1 / 39)


def test_cli_with_injected_fitter_and_failed_cells(tmp_path):
    saved = {}
    code = N.main([*ARGV, str(tmp_path / 'out.csv')], saver=lambda path, rows: saved.update(rows=rows),
                  fitter=fake_fitter)
    rows = saved['rows']
    cells = {(row['train_size'], row['latent_dim']): row for row in rows if row['table'] == 'CELL'}
    assert code == 1 and len(cells) == 6
    assert {key for key, row in cells.items() if row['status'] == 'FAILED'} == {(128, 4), (256, 4)}
    assert 'FAKE' in json.loads(cells[128, 4]['value'])['error']
    assert not any(row['latent_dim'] == 4 for row in rows if row['table'] != 'CELL')
    policies = [row for row in rows if row['table'] == 'POLICY']
    assert len(policies) == 2 * (2 + 2 * (8 * 2 + 1) + 2 * 2)
    assert all(row['delay_defined'] == (row['delay'] is not None) == (row['n_useful'] > 0) for row in policies)
    assert all(math.isfinite(row['hold_qml_gain']) for row in rows if row['table'] == 'FORECAST')
    assert {row['train_size'] for row in rows if row['arm'] == 'ORACLE_C1'} == {0}
    assert {row['arm'] for row in rows if row['access'].startswith('PRIVILEGED')} == {'ORACLE_C1'}
    assert {row['namespace'] for row in rows} == {NS}
    design = {row['item']: json.loads(row['value']) for row in rows if row['table'] == 'DESIGN'}
    assert design['counts']['train'] == [128, 256] and design['neural']['latent_dims'] == [2, 4]
    assert design['failed_cells'] == 2 and design['strength']['kl'] == KL and design['clock']['cap'] == 125
    seeds = {json.loads(cells[size, 2]['value'])['FAKE']['seed'] for size in (128, 256)}
    assert seeds == {design['neural']['seed']}


def test_comparators_only_never_imports_neural_models(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, MODELS, None)
    saved, output = {}, tmp_path / 'out.csv'

    def saver(path, rows):
        saved.update(rows=rows)
    with pytest.raises(SystemExit):
        N.main([*ARGV, str(output)], saver=saver)
    assert not saved
    assert N.main([*ARGV, str(output), '--comparators-only'], saver=saver) == 0
    assert {row['latent_dim'] for row in saved['rows']} == {None}
    output.write_text('kept')
    with pytest.raises(SystemExit):
        N.main([*ARGV, str(output), '--comparators-only'], saver=saver)
    assert output.read_text() == 'kept'


def test_fair_cli_smoke(tmp_path):
    pytest.importorskip('jepadrift.pipelines')
    pd = pytest.importorskip('pandas')
    output = tmp_path / 'fair.csv'
    assert N.main([*ARGV, str(output), '--comparators-only']) == 0
    frame = pd.read_csv(output, float_precision='round_trip')
    assert {'FORECAST', 'POLICY', 'CELL', 'DESIGN'} == set(frame['table'])
    assert set(frame['namespace']) == {NS}
    assert not {'cutoff', 'hold_risk', 'recall', 'capped_loss'} - set(frame.columns)


def test_alpha_choices_keep_the_defaults():
    parse = N.parser().parse_args
    assert parse([*ARGV, 'x']).alpha == [.025, .05]
    assert parse([*ARGV, 'x', '--alpha', '.01', '.075']).alpha == [.01, .075]


def leaves(value):
    """Yield every scalar of a parsed JSON value."""
    if isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from leaves(item)
    else:
        yield value


def test_export_is_aggregate_only_and_matched_fit_reads_train_prefixes(data, monkeypatch):
    (x, y), seen, fit, hidden = (v[0] for v in data[0]['TRAIN']), [], N.M.fit_matched, [AXES]

    def spy(*args):
        seen.append(args)
        return fit(*args)
    monkeypatch.setattr(N.M, 'fit_matched', spy)
    rows = N.run(999, 'strong', COUNTS, [.05])
    assert [len(args[0]) for args in seen] == [128, 256] and all(len(args) == 2 for args in seen)
    for size, args in zip(COUNTS['train'], tuple(seen)):
        for got, expected in zip(args, (x, y)):
            np.testing.assert_array_equal(got, expected[:size])
        private = N.fit_comparators(*args)[1]
        moments, weights = private['moments'], private['weights']
        hidden += [moments['eigenvectors'], moments['linear_moment'], list(moments['amplitudes'].values()),
                   weights['start'], weights['fitted']]
    parsed = [(row['table'], row.get('item'), json.loads(row['value'])) for row in rows
              if row['table'] in ('CELL', 'DESIGN')]
    published = {abs(v) for _, _, value in parsed for v in leaves(value) if isinstance(v, float)}
    assert published and not published & {abs(float(v)) for part in hidden for v in np.ravel(part)}
    cells = [row for row in rows if row['table'] == 'CELL']
    assert len(cells) == 2 and all(row['status'] == 'OK' and '[' not in row['value'] for row in cells)
    for row in cells:
        matched = json.loads(row['value'])['matched']
        assert matched['parameter_count'] == 17 and set(matched['recovery']) == {'subspace_error', 'worst_axis_cosine'}
    generator = next(value for _, item, value in parsed if item == 'generator')
    assert 'directions' not in generator
    readouts = {row['readout'] for row in rows if row['table'] == 'POLICY' and row['arm'] == N.M.ARM}
    assert readouts == set(C.READOUTS)
