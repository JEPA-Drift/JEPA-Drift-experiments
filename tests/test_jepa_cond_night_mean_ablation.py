from dataclasses import dataclass

import numpy as np
import pandas as pd
import pytest
import torch

from experiments.jepa_cond import night_mean_ablation as ma
from experiments.jepa_cond import night_run as nr
from experiments.jepa_cond.night_geometry import SPREAD8
from experiments.jepa_cond.night_source import F2, P
from experiments.jepa_fast.financial_core import reference, shift


MIX = np.diag(np.linspace(1.5, .5, P)) + .1 * np.triu(np.ones((P, P)), 1)
ROLE = {'TRAIN': 1, 'VALID': 2, 'REF': 3, 'CAL': 4, 'HOLD': 5, 'ALT': 6, 'VOL': 7}
COUNTS = {'CAL': 64, 'HOLD': 64, 'ALT': 64, 'VOL': 64}
LEVEL = np.linspace(-.3, .3, P)
PHI = .4


@dataclass(frozen=True)
class _Source:
    generator: str = F2
    panel: int = 0
    namespace: int = 11

    def draw(self, role, n, days, block=0, cell=0):
        rng = np.random.default_rng(np.random.SeedSequence([self.namespace, ROLE[role], self.panel, cell, block, n, days]))
        noise = rng.standard_normal((n, days, P)) @ MIX.T
        paths = np.empty_like(noise)
        paths[:, 0] = LEVEL + noise[:, 0]
        for day in range(1, days):
            paths[:, day] = LEVEL + PHI * (paths[:, day - 1] - LEVEL) + noise[:, day]
        return paths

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


def test_zero_mean_copy_changes_only_the_mean():
    panel = _panel()
    common = panel.data.common
    names = ('scale', 'coefficient', 'intercept', 'covariance', 'basis', 'market')
    before = {name: np.array(getattr(common, name)) for name in names}
    train = panel.data.raw.copy()
    zero = ma.ZeroMeanPanel(panel)
    assert np.abs(common.coefficient).max() > 0 and np.abs(common.intercept).max() > 0
    assert zero.common is not common and panel.data.common is common and zero.data is panel.data
    for name in ('scale', 'covariance', 'basis', 'market'):
        assert getattr(zero.common, name) is getattr(common, name)
    assert zero.common.ridge == common.ridge and zero.bases is panel.bases and zero.source is panel.source
    np.testing.assert_array_equal(zero.common.coefficient, np.zeros_like(common.coefficient))
    np.testing.assert_array_equal(zero.common.intercept, np.zeros_like(common.intercept))
    raw, states = zero.draw('HOLD', 0, 0)
    np.testing.assert_array_equal(raw, panel.draw('HOLD', 0, 0)[0])
    kept = raw.copy()
    mine, theirs = zero.batch(raw, states), panel.batch(raw, states)
    assert torch.equal(mine.x, theirs.x)
    np.testing.assert_array_equal(mine.innovation, raw / common.scale)
    x = raw / common.scale
    np.testing.assert_allclose(theirs.innovation[:, 1:], x[:, 1:] - x[:, :-1] @ common.coefficient - common.intercept,
                               rtol=1e-12, atol=1e-12)
    arm = ma.zero_mean_arm(panel)
    assert (arm.name, arm.snapshot, arm.bases, arm.alias) == (ma.CANDIDATE, nr.NONE, (SPREAD8,), None)
    assert arm.forecast(mine) is common.covariance
    np.testing.assert_array_equal(zero.alternative(raw, None, 'TAIL_125', 0)[0],
                                  panel.alternative(raw, None, 'TAIL_125', 0)[0])
    np.testing.assert_array_equal(raw, kept)
    np.testing.assert_array_equal(panel.data.raw, train)
    for name, value in before.items():
        np.testing.assert_array_equal(getattr(common, name), value)


def test_ablation_scores_only_zero_mean_and_pairs_with_archived_n1b_static(tmp_path, monkeypatch):
    _csv(monkeypatch)
    panel = _panel()
    store = nr.Store(tmp_path / 'public', tmp_path / 'private')
    draws = []
    original = _Source.draw

    def recording(self, role, n, days, block=0, cell=0):
        draws.append((role, n, days, block, cell))
        return original(self, role, n, days, block, cell)

    monkeypatch.setattr(_Source, 'draw', recording)
    reference_cell = nr._cell(nr.BLOCKS['N1B'], 'TEST', panel, ma.SEED)
    static = nr.Arm(nr.STATIC, nr.NONE, (SPREAD8,), nr.static_forecast(panel))
    nr.evaluate(panel, reference_cell, [static], ma.LOCATION, [], COUNTS, store, sub_batch=32)
    reference_draws, draws[:] = list(draws), []
    stages = ('CAL', 'HOLD', *ma.LOCATION)
    archived = {stage: nr._read_stage(store.cell_dir(reference_cell), stage) for stage in stages}
    scored = []
    score = nr.score_batch

    def only_candidate(panel_, arms, batch, qml=False):
        scored.append(tuple(arm.name for arm in arms))
        return score(panel_, arms, batch, qml)

    monkeypatch.setattr(nr, 'score_batch', only_candidate)
    rows = ma.run_cell(store, panel, 'TEST', COUNTS, ma.LOCATION, sub_batch=32)
    assert draws == reference_draws and scored and set(scored) == {(ma.CANDIDATE,)}
    for stage, arrays in archived.items():
        again = nr._read_stage(store.cell_dir(reference_cell), stage)
        assert again.keys() == arrays.keys() and all(np.array_equal(again[k], v) for k, v in arrays.items())
    cell = nr._cell(ma.ABLATION, 'TEST', panel, ma.SEED)
    own = nr._read_stage(store.cell_dir(cell), 'HOLD')
    paired = pd.read_csv(store.output / 'PAIRED.csv', float_precision='round_trip')
    assert len(paired) == len(rows) == 7 and set(paired['block']) == {ma.BLOCK}
    assert set(paired['reference_block']) == {'N1B'} and set(paired['reference_arm']) == {nr.STATIC}
    assert set(paired['arm']) == {ma.CANDIDATE} and set(paired['basis']) == set(paired['reference_basis']) == {SPREAD8}
    assert set(paired['alpha']) == {.05} and set(paired['n_pairs']) == {64}
    assert {s: set(g) for s, g in paired.groupby('scenario')['metric']} == {
        'HOLD': {'HOLD_FPR', 'HOLD_INTERVAL', 'QML_HOLD'}, 'TAIL_125': {'RECALL', 'LOSS'},
        'DIFFUSE_125': {'RECALL', 'LOSS'}}
    qml = paired.loc[paired['metric'].eq('QML_HOLD')].iloc[0]
    var_qml, zero_qml = archived['HOLD'][('QML', nr.STATIC, nr.NONE)], own[('QML', ma.CANDIDATE, nr.NONE)]
    assert not np.allclose(var_qml, zero_qml)
    assert qml['delta'] == pytest.approx((zero_qml - var_qml).mean(), rel=1e-10)
    assert qml['fpr_ref'] == (archived['HOLD'][('FIRST', *ma.REFERENCE, .05)] > 0).mean()
    assert qml['fpr'] == (own[('FIRST', ma.CANDIDATE, nr.NONE, SPREAD8, .05)] > 0).mean()
    metrics = pd.read_csv(store.output / 'METRICS.csv', float_precision='round_trip')
    mine = metrics[metrics['block'].eq(ma.BLOCK)]
    assert set(mine['arm']) == {ma.CANDIDATE} and set(mine['scenario']) == {'HOLD', *ma.LOCATION} and len(mine) == 3
    assert not metrics['block'].eq('N3').any()
    diagnostic = pd.read_csv(store.output / ma.SHIFT_CSV, float_precision='round_trip')
    assert set(diagnostic['scenario']) == set(ma.LOCATION)
    np.testing.assert_allclose(diagnostic['zero_mean_onset_total'], diagnostic['zero_mean_steady_total'], rtol=1e-15)
    assert (diagnostic['carryover_norm_ratio'] > 0).all()
    assert not np.allclose(diagnostic['var_onset_total'], diagnostic['var_steady_total'])


def test_missing_n1b_reference_stops_before_any_scoring(tmp_path, monkeypatch):
    panel = _panel()
    store = nr.Store(tmp_path / 'public', tmp_path / 'private')

    def forbidden(*args, **kwargs):
        raise AssertionError('the zero-mean cell ran without its archived N1B reference')

    monkeypatch.setattr(nr, 'evaluate', forbidden)
    with pytest.raises(ma.MissingReference):
        ma.run_cell(store, panel, 'TEST', COUNTS, ma.LOCATION)
    with pytest.raises(ValueError):
        ma.run_cell(store, panel, 'TEST', COUNTS, ('TAIL_125',))
