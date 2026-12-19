import numpy as np
import torch

from experiments.jepa_cond.next_probes import _future_mean, _probe, _standardize, encode_contexts
from experiments.jepa_cond.temporal import CONTEXT, TARGET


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
