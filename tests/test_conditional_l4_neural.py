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


def test_wide_world_embeds_p8_and_nests_nuisance(data):
    wide, truth = N.cohorts(NS, COUNTS, RHO, AXES, 32)
    small, _ = N.cohorts(NS, dict(COUNTS, train=(128,), cal=20), RHO, AXES, 32)
    for role, (x, y) in data[0].items():
        assert wide[role][0].shape == (*x.shape[:-1], 32)
        np.testing.assert_array_equal(wide[role][0][..., :C.WIDTH], x)
        np.testing.assert_array_equal(wide[role][1], y)
        np.testing.assert_array_equal(truth[role], data[1][role])
    for part in range(2):
        np.testing.assert_array_equal(small['TRAIN'][part], wide['TRAIN'][part][:, :128])
        np.testing.assert_array_equal(small['CAL'][part], wide['CAL'][part][:20])
    np.testing.assert_array_equal(wide['ALT'][0], wide['TWIN'][0])
    full = N.nuisance(NS, 'TRAIN', 0, 32768, 24)
    for size in (512, 2048, 8192):
        np.testing.assert_array_equal(N.nuisance(NS, 'TRAIN', 0, size, 24), full[:size])
    np.testing.assert_array_equal(wide['TRAIN'][0][0, :, C.WIDTH:], full[:256])
    assert N.world_key(999, context_dim=32) == f'{NS}-p32' and N.world_key(999, context_dim=8) == NS


def test_nuisance_streams_are_independent():
    keys = [(role, base) for role in C.ROLES[1:] for base in range(2)]
    blocks = [N.nuisance(NS, role, base, 64, 24) for role, base in keys]
    blocks += [N.nuisance(name, 'TRAIN', 0, 64, 24) for name in (N.world_key(998), N.world_key(999, 'weak'))]
    blocks += [C.stream(NS, role, base, purpose).standard_normal((64, 24))
               for role, base in keys for purpose in C.PURPOSES[1:]]
    blocks.append(C.stream(NS, 'GENERATOR', 0, 'DIRECTIONS').standard_normal((64, 24)))
    values = np.concatenate(blocks)
    assert len(np.unique(values)) == values.size
    n = 8192
    extra = N.nuisance(NS, 'TRAIN', 0, n + 1, 24)
    others = np.concatenate([*C.draw(NS, 'TRAIN', 0, n), extra[1:], N.nuisance(NS, 'DEV', 0, n, 24),
                             N.nuisance(NS, 'TRAIN', 1, n, 24)], 1)
    cross = np.corrcoef(extra[:-1], others, rowvar=False)[:24, 24:]
    assert np.abs(cross).max() < 6 / math.sqrt(n)
    np.testing.assert_allclose(np.cov(extra, rowvar=False), np.eye(24), atol=.1)


def test_moment_product_equals_c1_at_p8(data):
    x, y = (v[0] for v in data[0]['TRAIN'])
    models, record = N.fit_moment_product(x, y)
    expected, reference = C.fit_moments(x, y)
    query = data[0]['HOLD'][0]
    np.testing.assert_array_equal(models['MOMENT_PRODUCT'](query), expected['MOMENT_PRODUCT'](query))
    assert record['amplitudes']['MOMENT_PRODUCT'] == reference['amplitudes']['MOMENT_PRODUCT']
    for key in ('direction_rows', 'amplitude_rows', 'eigenvalues', 'eigenvectors'):
        assert record[key] == reference[key]


def test_wide_comparators_end_to_end(tmp_path):
    saved, argv = {}, [*ARGV, str(tmp_path / 'out.csv'), '--comparators-only', '--context-dim']

    def saver(path, rows):
        saved.update(rows=rows)
    with pytest.raises(SystemExit):
        N.main([*argv, '64'], saver=saver)
    assert not saved and N.main([*argv, '32'], saver=saver) == 0
    rows = saved['rows']
    assert {row['context_dim'] for row in rows} == {32} and {row['namespace'] for row in rows} == {f'{NS}-p32'}
    assert {row['arm'] for row in rows} == {'', 'ORACLE_C1', 'STATIC', 'MARGINAL_ONLY', 'MOMENT_PRODUCT', N.M.ARM}
    cells = [row for row in rows if row['table'] == 'CELL']
    assert len(cells) == 2 and all('[' not in row['value'] for row in cells)
    for row in cells:
        value = json.loads(row['value'])
        assert value['matched']['parameter_count'] == 65 and value['moments']['parameter_count'] == {'MOMENT_PRODUCT': 65}
        for part in (value['moments'], value['matched']):
            assert 0 <= part['recovery']['subspace_error'] <= 1
    forecasts = [row for row in rows if row['table'] == 'FORECAST']
    assert all(math.isfinite(row[key]) for row in forecasts for key in ('dev_product_mse', 'dev_true_r_mse'))
    assert forecasts[0]['arm'] == 'ORACLE_C1' and forecasts[0]['dev_true_r_mse'] == 0
    design = {row['item']: json.loads(row['value']) for row in rows if row['table'] == 'DESIGN'}
    assert design['context']['dim'] == 32 and design['context']['nuisance_width'] == 24
    assert design['context']['stream_namespace'] == NS and design['world_key']['namespace'] == f'{NS}-p32'
    assert 'scoped out' in design['comparators'] and 'directions' not in design['generator']

    def context_free(items):
        return [{k: v for k, v in row.items() if v is not None and k not in ('namespace', 'context_dim')}
                for row in items if row['arm'] in ('ORACLE_C1', 'STATIC', 'MARGINAL_ONLY')]
    assert context_free(rows) == context_free(N.run(999, 'strong', COUNTS, [.05, .025]))


def test_wide_fitter_receives_only_observed_train_and_dev():
    calls = []

    def fitter(*arrays, **settings):
        calls.append((arrays, settings))
        return dict(FAKE=lambda c: .2 * np.sign(c[..., 0])), {}
    rows = N.run(999, 'strong', COUNTS, [.05], (2, 4, 8), dict(width=16), fitter, 32)
    observed, _ = N.cohorts(NS, COUNTS, RHO, AXES, 32)
    sizes = [size for size in COUNTS['train'] for _ in range(3)]
    assert [settings['latent_dim'] for _, settings in calls] == [2, 4, 8] * 2
    for size, (arrays, settings) in zip(sizes, calls):
        assert set(settings) == {'latent_dim', 'seed', 'width'} and settings['width'] == 16
        expected = [*(v[0, :size] for v in observed['TRAIN']), *(v[0] for v in observed['DEV'])]
        assert len(arrays) == len(expected)
        for got, want in zip(arrays, expected):
            np.testing.assert_array_equal(got, want)
    fake = [row for row in rows if row['table'] == 'FORECAST' and row['arm'] == 'FAKE']
    assert len(fake) == 6 and all(0 <= row['dev_true_sign_agreement'] <= 1 for row in fake)


def test_recovery_reports_maximal_error_for_rank_deficient_pairs():
    axes = np.pad(AXES, ((0, 0), (0, 24)))
    collapsed = (np.stack([axes[0], -3 * axes[0]]), np.stack([axes[0], 0 * axes[1]]), 0 * axes)
    for estimated in collapsed:
        assert N.recovery(estimated, axes)['subspace_error'] == 1
    exact = N.recovery(np.stack([5 * axes[1], -.1 * axes[0]]), axes)
    assert exact['subspace_error'] < 1e-6 and exact['worst_axis_cosine'] == pytest.approx(1)
    outside = N.recovery(np.eye(32)[-2:], axes)
    assert outside['subspace_error'] == pytest.approx(1) and outside['worst_axis_cosine'] == 0


def test_context_dim_defaults_to_p8_and_is_not_the_network_width():
    parsed = N.parser().parse_args([*ARGV, 'x', '--width', '64'])
    assert (parsed.context_dim, parsed.width) == (8, 64)
