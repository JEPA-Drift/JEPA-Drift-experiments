import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest
import torch
from torch import nn

from experiments.jepa_cond import night_train as nt
from experiments.jepa_cond import p3
from experiments.jepa_cond.forecasts import CommonFit
from experiments.jepa_cond.sources import F1, GENERATORS, P, SyntheticSource
from experiments.jepa_cond.temporal import CONTEXT, STATE, TARGET


DAYS = 48


@dataclass(frozen=True)
class _F3Source:
    generator: str
    panel: int
    namespace: int


def _data(n=6):
    rng = np.random.default_rng(3)
    mixing = np.eye(P) + .2 * rng.standard_normal((P, P)) / np.sqrt(P)
    raw = rng.standard_normal((n, DAYS, P)) @ mixing.T
    common = CommonFit.fit(raw, F1)
    return p3.TrainingData(SyntheticSource(F1, 0), common, None, 'STATIC', torch.device('cpu'), raw)


def _valid():
    return np.random.default_rng(4).standard_normal((3, DAYS, P))


def _moment(model, rng):
    predictor = nn.Linear(STATE, P)

    def loss(context, future):
        return (predictor(model.encoder(context)) - future.square().mean(dim=1).float()).square().mean()

    return nt.MomentPretext(predictor, loss, CONTEXT)


def test_streams_reuse_v2_keys_and_separate_new_phases():
    source = SyntheticSource(F1, 1)
    for stream in nt.V2_STREAMS:
        np.testing.assert_array_equal(nt.stream_generator(source, 102, stream).integers(2**31, size=8),
                                      p3._generator(source, 102, stream).integers(2**31, size=8))
    draws = {stream: tuple(nt.stream_generator(source, 102, stream).integers(2**31, size=8))
             for stream in nt.STREAM_KEYS}
    assert len(set(draws.values())) == len(draws)
    assert all(nt.GENERATOR_KEYS[g] == GENERATORS.index(g) for g in GENERATORS)
    f3 = _F3Source(nt.F3, 1, source.namespace)
    expected = np.random.default_rng(np.random.SeedSequence([source.namespace, 5, 2, 1, 4, 102]))
    np.testing.assert_array_equal(nt.stream_generator(f3, 102, 'warmup').integers(2**31, size=8),
                                  expected.integers(2**31, size=8))
    f3_draws = {stream: tuple(nt.stream_generator(f3, 102, stream).integers(2**31, size=8)) for stream in nt.STREAM_KEYS}
    assert not set(f3_draws.values()) & set(draws.values())
    with pytest.raises(ValueError):
        nt.stream_generator(_F3Source('F9_UNKNOWN', 1, 0), 102, 'qml')


def test_batches_and_schedules_reproduce_v2_sampling_and_ema():
    paths = torch.zeros((5, DAYS, 1))
    for phase, target in (('qml', 1), ('pretrain', TARGET), ('anchor', TARGET)):
        ours, theirs = np.random.default_rng(9), np.random.default_rng(9)
        ids, times = nt.draw_batches(ours, 5, DAYS, 3, 7, target)
        for step in range(3):
            i, t = p3._sample(paths, theirs, 7, phase)
            np.testing.assert_array_equal(ids[step], i.numpy())
            np.testing.assert_array_equal(times[step], t.numpy())
    assert nt.ema_decay(0, 800) == pytest.approx(.996)
    assert nt.ema_decay(799, 800) == pytest.approx(.9995)
    for step in (0, 123, 400, 799):
        assert nt.ema_decay(step, 800) == .9995 - (.9995 - .996) * .5 * (1 + math.cos(math.pi * step / 799))


def test_anchor_matches_v2():
    data = _data()
    x = data.batch_tensors(data.raw)[0]
    model = data.model(101)
    torch.testing.assert_close(nt.anchor_scale(model, x, data.source, 101), p3._anchor(model, x, data.source, 101),
                               rtol=0, atol=0)


def test_derangement_is_cross_path_permutation_for_repeated_ids():
    rng = np.random.default_rng(11)
    checked = 0
    for _ in range(400):
        size = int(rng.integers(1, 13))
        row = rng.integers(0, 4, size=size)
        if 2 * np.bincount(row).max() > size:
            with pytest.raises(ValueError):
                nt.path_derangement(row, rng)
            continue
        permutation = nt.path_derangement(row, rng)
        assert sorted(permutation.tolist()) == list(range(size))
        assert (row[permutation] != row).all()
        checked += 1
    assert checked > 50
    np.testing.assert_array_equal(nt.path_derangement(np.array([7, 3]), rng), [1, 0])


def test_shuffle_preserves_future_multiset_and_never_pairs_duplicated_paths():
    raw = np.random.default_rng(5).standard_normal((5, DAYS, 2))
    raw[3] = raw[0]
    labels = nt.trajectory_labels(raw)
    assert labels[3] == labels[0] and np.unique(labels).size == 4
    rng = np.random.default_rng(6)
    ids = rng.permuted(np.tile([0, 3, 0, 1, 2, 4, 1, 2], (50, 1)), axis=1)
    times = rng.integers(CONTEXT, DAYS - TARGET + 1, size=ids.shape)
    future_ids, future_times, policy = nt.cross_path_futures(ids, times, labels, DAYS, np.random.default_rng(1))
    assert policy == nt.DERANGEMENT
    assert (labels[future_ids] != labels[ids]).all()
    for step in range(len(ids)):
        assert sorted(zip(ids[step], times[step])) == sorted(zip(future_ids[step], future_times[step]))
    again = nt.cross_path_futures(ids, times, labels, DAYS, np.random.default_rng(1))
    np.testing.assert_array_equal(again[0], future_ids)
    np.testing.assert_array_equal(again[1], future_times)


def test_infeasible_or_tiny_batches_use_distinct_path_paired_sampling_with_uniform_marginal():
    labels = np.arange(4)
    rng = np.random.default_rng(2)
    ids = np.vstack([rng.integers(4, size=(30, 4)), [[0, 0, 0, 1]]])
    times = rng.integers(CONTEXT, DAYS - TARGET + 1, size=ids.shape)
    future_ids, future_times, policy = nt.cross_path_futures(ids, times, labels, DAYS, np.random.default_rng(3))
    assert policy == nt.PAIRED
    assert (future_ids != ids).all()
    assert future_times.min() >= CONTEXT and future_times.max() <= DAYS - TARGET
    ids = rng.integers(4, size=(20000, 1))
    times = rng.integers(CONTEXT, DAYS - TARGET + 1, size=ids.shape)
    future_ids, future_times, policy = nt.cross_path_futures(ids, times, labels, DAYS, np.random.default_rng(4))
    assert policy == nt.PAIRED and (future_ids != ids).all()
    np.testing.assert_allclose(np.bincount(future_ids.ravel(), minlength=4) / ids.size, .25, atol=.02)
    assert set(np.unique(future_times)) == set(range(CONTEXT, DAYS - TARGET + 1))
    with pytest.raises(ValueError):
        nt.cross_path_futures(ids, times, np.zeros(4, dtype=int), DAYS, np.random.default_rng(4))


def test_plans_share_last_qml_stream_and_long_first_stream():
    source = SyntheticSource(F1, 0)
    labels = np.arange(5)
    plans = {arm: nt.batch_plan(source, 101, arm, labels, DAYS, steps=3, batch_size=6) for arm in nt.ARMS}
    last = nt.draw_batches(p3._generator(source, 101, 'qml'), 5, DAYS, 3, 6, 1)
    for plan in plans.values():
        assert plan[-1].stream == 'qml' and plan[-1].objective == 'QML'
        np.testing.assert_array_equal(plan[-1].ids, last[0])
        np.testing.assert_array_equal(plan[-1].times, last[1])
    first, restart = plans[nt.TEMP_1600][0], plans[nt.TEMP_RESTART][0]
    assert first.stream == restart.stream == 'warmup'
    np.testing.assert_array_equal(first.ids, restart.ids)
    np.testing.assert_array_equal(first.times, restart.times)
    assert not (np.array_equal(first.ids, last[0]) and np.array_equal(first.times, last[1]))
    assert plans[nt.TEMP_1600][1].reset is False and plans[nt.TEMP_RESTART][1].reset is True
    context = nt.draw_batches(p3._generator(source, 101, 'pretrain'), 5, DAYS, 3, 6, TARGET)
    for arm in (nt.ALIGNED, nt.SHUFFLED, nt.MOMENT):
        np.testing.assert_array_equal(plans[arm][0].ids, context[0])
        np.testing.assert_array_equal(plans[arm][0].times, context[1])
    aligned, shuffled = plans[nt.ALIGNED][0], plans[nt.SHUFFLED][0]
    np.testing.assert_array_equal(aligned.future_ids, aligned.ids)
    np.testing.assert_array_equal(aligned.future_times, aligned.times)
    assert (shuffled.future_ids != shuffled.ids).all() and shuffled.policy in (nt.DERANGEMENT, nt.PAIRED)


def test_tiny_cpu_fits_all_arms_with_matched_restart_and_checkpoints(tmp_path):
    data = _data()
    raw_train, raw_valid = data.raw[:5], _valid()
    x, e, baseline = data.batch_tensors(raw_train)
    assert baseline.shape == (5, DAYS, P, P)
    torch.testing.assert_close(baseline, baseline.mT)
    assert baseline[0, 0].abs().sum() > baseline[0, 0].diagonal().abs().sum()
    before = torch.random.get_rng_state()
    results = {}
    for arm in nt.ARMS:
        results[arm] = nt.train_arm(data, raw_train, raw_valid, arm, 101, tmp_path, steps=2, batch_size=4,
                                    snapshot_steps=(1, 2, 4), moment=_moment if arm == nt.MOMENT else None)
    assert torch.equal(torch.random.get_rng_state(), before)
    expected = {nt.TEMP_800: [1, 2], nt.TEMP_1600: [1, 2, 4], nt.TEMP_RESTART: [1, 2, 4],
                nt.ALIGNED: [0, 1, 2], nt.SHUFFLED: [0, 1, 2], nt.MOMENT: [0, 1, 2]}
    for arm, (model, rows) in results.items():
        assert [row['qml_step'] for row in rows] == expected[arm]
        assert sum(row['valid_selected'] for row in rows) == 1
        assert [row['fixed'] for row in rows] == [False] * (len(rows) - 1) + [True]
        for row in rows:
            assert np.isfinite([row['loss'], row['train_qml'], row['valid_qml'], row['valid_baseline_qml']]).all()
            assert row['examples'] == 4 * row['updates'] and row['train_wall_seconds'] >= 0
            assert row['train_cpu_seconds'] >= 0
            assert (row['checkpoint'] is None) == (row['phase'] == 'pretrain')
            if row['checkpoint']:
                assert Path(row['checkpoint']) == nt.checkpoint_path(tmp_path, data, arm, 101, raw_train,
                                                                     row['qml_step'])
                payload = torch.load(row['checkpoint'], map_location='cpu', weights_only=True)
                assert payload['metrics']['qml_step'] == row['qml_step'] and 'state' in payload
        manifest = json.loads(nt.manifest_path(tmp_path, data, arm, 101, raw_train).read_text())
        assert manifest == rows
        forecast = p3.predict_windows(model, x, baseline)
        assert forecast.shape == baseline.shape
        assert torch.linalg.cholesky_ex(forecast)[1].eq(0).all()
        final = torch.load(rows[-1]['checkpoint'], map_location='cpu', weights_only=True)
        fresh = data.model(101)
        fresh.load_state_dict(final['state'])
        torch.testing.assert_close(p3.predict_windows(fresh, x, baseline), forecast, rtol=0, atol=0)
    assert results[nt.SHUFFLED][1][0]['shuffle_policy'] in (nt.DERANGEMENT, nt.PAIRED)
    assert results[nt.TEMP_1600][1][-1]['optimizer_state_step'] == 4
    assert results[nt.TEMP_RESTART][1][-1]['optimizer_state_step'] == 2
    assert results[nt.TEMP_1600][1][-1]['optimizer_reset_at_boundary'] is False
    assert results[nt.TEMP_RESTART][1][-1]['optimizer_reset_at_boundary'] is True

    def state(arm, step):
        return torch.load(nt.checkpoint_path(tmp_path, data, arm, 101, raw_train, step), map_location='cpu',
                          weights_only=True)['state']

    for step in (1, 2):
        long, restart = state(nt.TEMP_1600, step), state(nt.TEMP_RESTART, step)
        assert all(torch.equal(long[key], restart[key]) for key in long)
    long, restart = state(nt.TEMP_1600, 4), state(nt.TEMP_RESTART, 4)
    assert not all(torch.equal(long[key], restart[key]) for key in long)


def test_inputs_and_shared_head_are_guarded(tmp_path):
    data = _data()
    valid = _valid()
    nested = data.raw[:4, :CONTEXT + TARGET + 1]
    _, rows = nt.train_arm(data, nested, valid, nt.TEMP_800, 101, tmp_path, steps=1, batch_size=2)
    assert rows[-1]['n_train_days'] == nested.shape[1]
    with pytest.raises(ValueError):
        nt.train_arm(data, valid, valid, nt.TEMP_800, 101, tmp_path, steps=1, batch_size=2)
    with pytest.raises(ValueError):
        nt.train_arm(data, data.raw, valid, nt.TEMP_800, 101, tmp_path, steps=1, batch_size=2, moment=_moment)
    with pytest.raises(ValueError):
        nt.train_arm(data, data.raw, valid, nt.MOMENT, 101, tmp_path, steps=1, batch_size=2)
    with pytest.raises(ValueError):
        nt.train_arm(data, data.raw[:1], valid, nt.SHUFFLED, 101, tmp_path, steps=1, batch_size=2)

    def tampering(model, rng):
        with torch.no_grad():
            model.head.bias.fill_(1.)
        return _moment(model, rng)

    with pytest.raises(ValueError):
        nt.train_arm(data, data.raw, valid, nt.MOMENT, 101, tmp_path, steps=1, batch_size=2, moment=tampering)
