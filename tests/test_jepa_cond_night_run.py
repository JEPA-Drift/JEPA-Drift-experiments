from dataclasses import dataclass

import numpy as np
import pandas as pd
import pytest
import torch

from experiments.jepa_cond import night_run as nr
from experiments.jepa_cond import night_train as nt
from experiments.jepa_cond.night_geometry import FULL_INPUT, SPREAD8
from experiments.jepa_cond.night_source import F1, P
from experiments.jepa_fast.financial_core import reference, shift


MIX = np.diag(np.linspace(1.5, .5, P)) + .1 * np.triu(np.ones((P, P)), 1)
ROLE = {'TRAIN': 1, 'VALID': 2, 'REF': 3, 'CAL': 4, 'HOLD': 5, 'ALT': 6, 'VOL': 7}
COUNTS = {'CAL': 64, 'HOLD': 64, 'ALT': 64, 'VOL': 64}


@dataclass(frozen=True)
class _Source:
    generator: str = F1
    panel: int = 0
    namespace: int = 11

    def draw(self, role, n, days, block=0, cell=0):
        rng = np.random.default_rng(np.random.SeedSequence([self.namespace, ROLE[role], self.panel, cell, block, n, days]))
        return rng.standard_normal((n, days, P)) @ MIX.T

    def reference(self):
        axes, eigenvalues = reference(np.random.default_rng(9).standard_normal((4096, P)) @ MIX.T)
        return eigenvalues, axes

    def delta(self, intensity, support):
        eigenvalues, axes = self.reference()
        return shift(axes, eigenvalues, intensity, support)


def _panel():
    source = _Source()
    return nr.Panel(source, source.draw('TRAIN', 8, 96), source.draw('VALID', 4, 64), 'cpu', historical=False,
                    fallback_geometry=True)


def _csv(monkeypatch):
    monkeypatch.setattr(nr, '_save_csv', lambda frame, path: frame.to_csv(path, index=False))


def test_report_command_preserves_the_public_report(tmp_path):
    output = tmp_path / 'results'
    root = tmp_path / 'logs'
    output.mkdir()
    report = output / 'REPORT.md'
    report.write_text('Published report\n')

    nr.main(['report', '--output', str(output), '--root', str(root)])

    assert report.read_text() == 'Published report\n'
    assert nr.CAMPAIGN in (root / 'paired-summary.md').read_text()


def test_signed_bases_are_averaged_after_lag_zero_event_windows():
    events, recall, loss = nr.base_outcomes(np.array([[125, 126], [250, 251], [-1, 200], [1, 375]]))
    np.testing.assert_array_equal(events['prealarm'], [[True, False], [False, False], [False, False], [True, False]])
    np.testing.assert_array_equal(events['late'], [[False, False], [False, True], [False, False], [False, True]])
    np.testing.assert_array_equal(recall, [.5, .5, .5, 0.])
    np.testing.assert_array_equal(loss, [62.5, 124.5, 99.5, 125.])
    assert nr.T == 375 and nr.ONSET == 126 and nr.H == 125 and nr.PATH_BLOCK == 64
    assert {k: nr.CELLS[k] for k in ('TAIL_125', 'DIFFUSE_125', 'TAIL_050', 'VOL')} == {
        'TAIL_125': 1, 'DIFFUSE_125': 2, 'TAIL_050': 3, 'VOL': 4}
    assert nr.PILOT == {'CAL': 1024, 'HOLD': 1024, 'ALT': 256, 'VOL': 256}
    assert nr.OFFICIAL == {'CAL': 2048, 'HOLD': 2048, 'ALT': 512, 'VOL': 512}


def test_random_residual_deltas_follow_absolute_bases_and_keep_the_background():
    panel = _panel()
    eigenvalues, axes = panel.source.reference()
    deltas = panel.deltas(nr.RANDOM_RESIDUAL, np.arange(64, 128))
    np.testing.assert_array_equal(deltas[3], panel.deltas(nr.RANDOM_RESIDUAL, [67])[0])
    white = deltas @ axes / np.sqrt(eigenvalues)
    np.testing.assert_allclose(white[:, 0], 0, atol=1e-10)
    np.testing.assert_allclose(np.linalg.norm(white, axis=1), .5, rtol=1e-10)
    raw, _ = panel.draw('ALT', 1, nr.CELLS[nr.RANDOM_RESIDUAL])
    paths, states, signs = panel.alternative(raw, None, nr.RANDOM_RESIDUAL, 64)
    assert signs == 2 and states is None and paths.shape == (128, nr.T, P)
    np.testing.assert_array_equal(paths[0::2, :nr.ONSET - 1], raw[:, :nr.ONSET - 1])
    np.testing.assert_array_equal(paths[1::2, :nr.ONSET - 1], raw[:, :nr.ONSET - 1])
    np.testing.assert_allclose(paths[1::2, nr.ONSET - 1:] - raw[:, nr.ONSET - 1:], np.repeat(deltas[:, None], 250, 1))
    np.testing.assert_allclose(paths[0::2, nr.ONSET - 1:] - raw[:, nr.ONSET - 1:], -np.repeat(deltas[:, None], 250, 1))


def test_selected_snapshots_pair_only_when_they_differ_from_fixed():
    arms = [nr.Arm(nt.ALIGNED, nr.FIXED, (SPREAD8,)), nr.Arm(nt.ALIGNED, nr.SELECTED, (SPREAD8,)),
            nr.Arm(nt.TEMP_800, nr.FIXED, (SPREAD8,)),
            nr.Arm(nt.TEMP_800, nr.SELECTED, (SPREAD8,), alias=(nt.TEMP_800, nr.FIXED), publish=False),
            nr.Arm(nr.STATIC, nr.NONE, nr.N1_BASES)]
    pairs = nr.resolve_pairs(arms, nr.pair_specs('N1B', arms))
    assert ((nt.ALIGNED, nr.SELECTED, SPREAD8), (nt.TEMP_800, nr.SELECTED, SPREAD8)) in pairs
    assert ((nt.ALIGNED, nr.SELECTED, SPREAD8), (nr.STATIC, nr.NONE, SPREAD8)) in pairs
    assert ((nt.TEMP_800, nr.SELECTED, SPREAD8), (nr.STATIC, nr.NONE, SPREAD8)) not in pairs
    assert ((nr.STATIC, nr.NONE, SPREAD8), (nr.STATIC, nr.NONE, FULL_INPUT)) in pairs
    assert len(pairs) == len(set(pairs))


def test_upsert_preserves_n1a_and_replaces_matching_rows(tmp_path, monkeypatch):
    _csv(monkeypatch)
    store = nr.Store(tmp_path / 'public', tmp_path / 'private')
    store.output.mkdir()
    n1a = dict(block='N1A', generator=F1, panel=0, seed=101, arm='STATIC', qml_step=0, updates=0, valid_qml=1.25)
    pd.DataFrame([n1a]).to_csv(store.output / 'TRAINING.csv', index=False)
    row = dict(block='N1B', generator=F1, panel=0, seed=101, arm=nt.TEMP_800, n_train_paths=64, n_train_days=512,
               phase='qml', qml_step=800, updates=800, valid_qml=.1 + .2)
    store.upsert('TRAINING.csv', [row], nr.TRAINING_KEY)
    store.upsert('TRAINING.csv', [dict(row, valid_qml=.7)], nr.TRAINING_KEY)
    frame = pd.read_csv(store.output / 'TRAINING.csv', float_precision='round_trip')
    assert sorted(frame['block']) == ['N1A', 'N1B']
    assert frame.loc[frame['block'] == 'N1A', 'valid_qml'].item() == 1.25
    assert frame.loc[frame['block'] == 'N1B', 'valid_qml'].item() == .7
    with pytest.raises(ValueError):
        store.upsert('TRAINING.csv', [row, row], nr.TRAINING_KEY)


def test_nested_loss_pairs_the_same_base_and_schedule(tmp_path, monkeypatch):
    _csv(monkeypatch)
    store = nr.Store(tmp_path / 'public', tmp_path / 'private')
    cell = dict(block='N1C', cohort='TEST', generator=F1, panel=0, seed=101, namespace=11)
    signal = (nt.ALIGNED, nr.FIXED, SPREAD8)
    hold = np.full(64, -1)
    hold[:3] = 126
    for block, first in [('N1B', [[126, -1], [250, -1]]), ('N1C', [[-1, -1], [249, -1]])]:
        folder = store.cell_dir(dict(cell, block=block))
        normal = {('FIRST', *signal, alpha): hold for alpha in nr.ALPHAS}
        normal[('QML', *signal[:2])] = np.ones(64)
        alternative = {('FIRST', *signal, alpha): np.asarray(first) for alpha in nr.ALPHAS}
        nr._stage(folder, 'HOLD', 'test', lambda: normal)
        nr._stage(folder, 'TAIL_125', 'test', lambda: alternative)
    nr.compare_nested(store, cell, [nr.Arm(nt.ALIGNED, nr.FIXED, (SPREAD8,))], ('TAIL_125',))
    rows = pd.read_csv(store.output / 'PAIRED.csv', float_precision='round_trip')
    loss = rows.loc[rows['metric'].eq('LOSS') & rows['alpha'].eq(.05)].iloc[0]
    assert (loss['block'], loss['reference_block'], loss['n_pairs'], loss['risk_comparable']) == ('N1C', 'N1B', 2, True)
    assert loss['delta'] == 31.


def test_n3_reuses_matched_n1b_hits_and_only_scores_new_forecasts(tmp_path, monkeypatch):
    store = nr.Store(tmp_path / 'public', tmp_path / 'private')
    cell = dict(block='N3', cohort='TEST', generator=F1, panel=0, seed=101, namespace=11)
    static = nr.Arm(nr.STATIC, nr.NONE, (SPREAD8,))
    neural = nr.Arm(nt.ALIGNED, nr.FIXED, (SPREAD8,), info=dict(shrinkage_rule='UNSHRUNK'))
    alias = nr.Arm('SHRUNK', nr.FIXED, (SPREAD8,), alias=(nr.STATIC, nr.NONE))
    new = nr.Arm('NEW', nr.FIXED, (SPREAD8,))
    alpha = (.05,)
    keys = [nr._reduction_keys(arm, 'ALT', alpha)[0] for arm in (static, neural, alias, new)]
    raw = np.array([[126, -1], [251, 250]])
    folder = store.cell_dir(dict(cell, block='N1B'))
    nr._stage(folder, 'TAIL_125', 'test', lambda: {keys[0]: raw, keys[1]: raw[::-1]})

    def sweep(panel, arms, role, count, cell_id, scenario, sub_batch, reduce, qml):
        assert arms == [new] and role == 'ALT' and cell_id == 1
        return {keys[3]: raw.reshape(-1)}, 2

    monkeypatch.setattr(nr, 'sweep', sweep)
    rows = nr._score_stage(None, cell, store, [static, neural, alias, new],
                           'ALT', 2, 'TAIL_125', 64, alpha)
    for key, expected in zip(keys, (raw, raw[::-1], raw, raw), strict=True):
        np.testing.assert_array_equal(rows[key], expected)


def test_runner_scores_shared_paths_publishes_unique_rows_and_resumes(tmp_path, monkeypatch):
    _csv(monkeypatch)
    panel = _panel()
    store = nr.Store(tmp_path / 'public', tmp_path / 'private')
    model = panel.data.model(101).eval()
    arms = [nr.Arm(nt.ALIGNED, nr.FIXED, (SPREAD8,), nr.neural_forecast(panel, model, 'zero'), info=dict(qml_step=0)),
            nr.Arm(nt.ALIGNED, nr.SELECTED, (SPREAD8,), alias=(nt.ALIGNED, nr.FIXED), publish=False),
            nr.Arm(nr.STATIC, nr.NONE, nr.N1_BASES, nr.static_forecast(panel))]
    pairs = nr.resolve_pairs(arms, nr.pair_specs('N1B', arms))
    assert len(pairs) == 5 and all(left[1] != nr.SELECTED for left, _ in pairs)
    cell = dict(block='N1B', cohort='TEST', generator=F1, panel=0, seed=101, namespace=11,
                intensity_measure=nr.intensity_measure(F1))
    draws = []
    original = _Source.draw

    def recording(self, role, n, days, block=0, cell=0):
        draws.append((role, n, days, block, cell))
        return original(self, role, n, days, block, cell)

    monkeypatch.setattr(_Source, 'draw', recording)
    nr.evaluate(panel, cell, arms, ('TAIL_125', 'VOL'), pairs, COUNTS, store, sub_batch=32)
    assert draws == [('CAL', 64, 375, 0, 0), ('HOLD', 64, 375, 0, 0), ('ALT', 64, 375, 0, 1), ('VOL', 64, 375, 0, 4)]
    metrics = pd.read_csv(store.output / 'METRICS.csv', float_precision='round_trip')
    paired = pd.read_csv(store.output / 'PAIRED.csv', float_precision='round_trip')
    assert len(metrics) == 4 * 3 * 3 and not metrics.duplicated(list(nr.METRIC_KEY)).any()
    assert len(paired) == 5 * (7 + 6 + 3) and not paired.duplicated(list(nr.PAIRED_KEY)).any()
    assert set(metrics['scientific_label']) == {'EXPLORATORY_NOT_CONFIRMATORY'}
    assert set(metrics['final_status']) == {'FINAL_GO_ABSENT'} and 'checkpoint' not in metrics
    for frame in (metrics, paired):
        assert not frame.astype(str).apply(lambda column: column.str.contains(str(tmp_path))).any().any()
    main = metrics[metrics['alpha'] == .05].set_index(['scenario', 'arm', 'basis'])
    neural, static = (nt.ALIGNED, SPREAD8), (nr.STATIC, SPREAD8)
    assert main.loc[('HOLD', *neural), 'fpr'] == main.loc[('HOLD', *static), 'fpr']
    assert main.loc[('HOLD', *neural), 'hold_qml'] == pytest.approx(main.loc[('HOLD', *static), 'hold_qml'], rel=1e-10)
    assert main.loc[('TAIL_125', *neural), 'recall'] == main.loc[('TAIL_125', *static), 'recall']
    assert main.loc[('TAIL_125', *static), 'signs'] == 2 and main.loc[('TAIL_125', *static), 'n_bases'] == 64
    assert main.loc[('VOL', *static), 'signs'] == 1 and np.isfinite(main.loc[('VOL', *static), 'nuisance_alert'])
    loss = paired[(paired['metric'] == 'LOSS') & (paired['arm'] == nt.ALIGNED)
                  & (paired['reference_basis'] == SPREAD8) & (paired['alpha'] == .05)]
    assert loss['delta'].abs().max() < 1e-12
    receipts = sorted(path.name for path in store.cell_dir(cell).iterdir())
    assert receipts == sorted(f'{stage}.{suffix}' for stage in ('CAL', 'HOLD', 'TAIL_125', 'VOL')
                              for suffix in ('json', 'npz'))

    def forbidden(*args, **kwargs):
        raise AssertionError('completed stages were scored again')

    monkeypatch.setattr(nr, 'score_batch', forbidden)
    nr.evaluate(panel, cell, arms, ('TAIL_125', 'VOL'), pairs, COUNTS, store, sub_batch=32)
    assert len(draws) == 4
    pd.testing.assert_frame_equal(pd.read_csv(store.output / 'METRICS.csv', float_precision='round_trip'), metrics)
    assert torch.equal(nr.neural_forecast(panel, model, 'x')(panel.batch(panel.valid[:, :40])),
                       panel.static.expand(4, 40, P, P))
