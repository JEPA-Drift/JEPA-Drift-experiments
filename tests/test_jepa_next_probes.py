from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import torch

from experiments.jepa_cond import night_run as night
from experiments.jepa_cond.next_b import METHODS, _b_arm, fixed_training
from experiments.jepa_cond.next_probes import _future_mean, _probe, _standardize, encode_contexts
from experiments.jepa_cond.temporal import CONTEXT, TARGET
from jepadrift.pipelines import save_fair_csv


def test_frozen_probe_targets_use_the_next_window_and_train_statistics():
    values = np.arange(2 * 45, dtype=float).reshape(2, 45, 1)
    expected = [values[:, day:day + TARGET].mean(axis=1) for day in range(CONTEXT, 45 - TARGET + 1)]
    np.testing.assert_array_equal(_future_mean(values), np.stack(expected, axis=1))
    rng = np.random.default_rng(42)
    states, held = rng.normal(size=(5, 40, 4)), rng.normal(size=(3, 40, 4)) + .2
    weights = rng.normal(size=(4, 2))
    truth, valid_truth = states @ weights, held @ weights
    x, held_x = _standardize(states, held)
    y, held_y = _standardize(truth, valid_truth)
    error = _probe(x, held_x, y, held_y)
    assert error.shape == (len(held),)
    assert np.all(error < .01 * np.square(held_y).mean(axis=(1, 2)))


def test_frozen_encoder_contexts_stop_before_the_scored_day():
    values = torch.arange(2 * 45, dtype=torch.float64).reshape(2, 45, 1)

    def encode(history):
        return history[:, -1]

    torch.testing.assert_close(encode_contexts(encode, values), values[:, CONTEXT - 1:-1])
    torch.testing.assert_close(encode_contexts(encode, values, tail=TARGET), values[:, CONTEXT - 1:-TARGET])


def test_frozen_checkpoints_match_the_source_namespace(tmp_path):
    tables = tmp_path / 'tables'
    tables.mkdir()
    namespace = 2026121929
    rows = pd.DataFrame(dict(method=list(METHODS), fixed=True, generator='F2', panel=1,
                             seed=102, namespace=namespace, qml_step=800))
    save_fair_csv(rows, tables / 'B_TRAINING.csv')
    with pytest.raises(ValueError, match='does not match'):
        fixed_training(tmp_path, 'F2', 1, 102)
    fixed = fixed_training(tmp_path, 'F2', 1, 102, namespace=namespace)
    assert tuple(fixed.index) == tuple(METHODS)


def test_fixed_and_valid_snapshots_keep_separate_forecast_cache_entries(monkeypatch):
    monkeypatch.setattr(night.p3, 'predict_windows', lambda model, x, baseline, batch: model)
    panel = SimpleNamespace(static=torch.eye(2))
    data = SimpleNamespace(raw=np.zeros((1, 33, 2)), x=None, cache={})
    fixed = _b_arm(panel, 'ALIGNED', 'endpoint', 800, 1., 10.)
    valid = _b_arm(panel, 'ALIGNED', 'selected', 800, .9, 10., snapshot=night.SELECTED)
    assert fixed.forecast(data) == 'endpoint'
    assert valid.forecast(data) == 'selected'
