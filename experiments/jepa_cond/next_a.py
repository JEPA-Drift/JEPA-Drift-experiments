import argparse
import math
from dataclasses import replace
from pathlib import Path
from time import perf_counter

import pandas as pd
import torch

from jepadrift.pipelines import save_fair_csv

from . import night_run as night
from . import night_train as training
from .next_heads import DECAY, HistoryFeatures, SpectralCovariance
from .night_forecasts import GROUPED, ewma_forecast
from .temporal import CONTEXT, STATE, qml_loss


BLOCK, NAMESPACE = 'A1_A2', 2026121913
RANK5, SPECTRAL, DIRECT = 'EWMA_STATE_RANK5', 'EWMA_STATE_SPECTRAL2', 'EWMA_GROUPED_FIXED_090'
SCENARIOS = ('HEAD_125', 'TAIL_125', 'DIFFUSE_125', 'VOL')
BATCH, PREDICTION_BATCH = 128, 2048


@torch.no_grad()
def _validation_qml(readout, states, target):
    states = states[:, CONTEXT:].flatten(0, 1)
    target = target[:, CONTEXT:].flatten(0, 1)
    chunks = zip(states.split(PREDICTION_BATCH), target.split(PREDICTION_BATCH), strict=True)
    value = sum(float(qml_loss(readout(x), y)) * len(y) for x, y in chunks) / len(target)
    if not math.isfinite(value):
        raise ValueError('nonfinite normal VALID QML')
    return value


def _fit(head, readout, states, target, valid_states, valid_target, batches):
    started = perf_counter()
    optimizer = torch.optim.AdamW(head.parameters(), lr=training.LR, weight_decay=training.WEIGHT_DECAY)
    ids, times = batches
    best_qml = math.inf
    snapshots = {0, len(ids) // 2, len(ids)}
    rows = []
    for step in range(len(ids) + 1):
        if step:
            path, day = ids[step - 1], times[step - 1]
            optimizer.zero_grad(set_to_none=True)
            loss = qml_loss(readout(states[path, day]), target[path, day])
            if not torch.isfinite(loss):
                raise ValueError(f'nonfinite TRAIN QML at update {step}')
            loss.backward()
            optimizer.step()
        if step in snapshots:
            value = _validation_qml(readout, valid_states, valid_target)
            rows.append(dict(updates=step, valid_qml=value, elapsed_seconds=perf_counter() - started))
            if value < best_qml:
                best_qml, best_step = value, step
                best_weights = {key: tensor.detach().clone() for key, tensor in head.state_dict().items()}
    head.load_state_dict(best_weights)
    return rows, best_step, best_qml


def _forecast(panel, state_provider, cache_key, readout):
    def covariance(batch):
        states = batch.cache.get(cache_key)
        if states is None:
            states = state_provider(batch)
            batch.cache[cache_key] = states
        result = panel.static.expand(*states.shape[:2], *panel.static.shape).clone()
        flat = states[:, CONTEXT:].reshape(-1, STATE)
        values = torch.cat([readout(chunk) for chunk in flat.split(PREDICTION_BATCH)])
        result[:, CONTEXT:] = values.reshape(*states[:, CONTEXT:].shape[:2], *panel.static.shape)
        return result

    return covariance


def _heads(panel, seed):
    rank5 = panel.data.model(seed)
    spectral = SpectralCovariance(panel.data.common.covariance, seed=seed).to(panel.data.device)

    def rank5_readout(state):
        return rank5.readout(state, panel.static.expand(len(state), *panel.static.shape))

    return ((RANK5, rank5.head, rank5_readout, 'RANK5_BOUNDED'),
            (SPECTRAL, spectral.head, spectral, 'TRAIN_SPECTRAL_GROUP2'))


def _readout_arms(panel, store, cell, steps):
    common = panel.data.common
    raw_train, raw_valid = (common.residual(raw) for raw in (panel.data.raw, panel.valid))
    features = HistoryFeatures.fit(raw_train, common.covariance)
    states, valid_states, target, valid_target = [torch.as_tensor(values, device=panel.data.device) for values in
                                                 (features.transform(raw_train), features.transform(raw_valid),
                                                  raw_train, raw_valid)]
    seed = cell['seed']
    rng = training.stream_generator(panel.source, seed, 'qml')
    batches = training.draw_batches(rng, len(raw_train), raw_train.shape[1], steps, BATCH, 1)
    batches = tuple(torch.as_tensor(index, device=panel.data.device) for index in batches)
    def state_provider(batch):
        return torch.as_tensor(features.transform(batch.innovation), device=panel.data.device)

    arms = []
    for name, head, readout, head_name in _heads(panel, seed):
        rows, best, qml = _fit(head, readout, states, target, valid_states, valid_target, batches)
        info = dict(input='TRAIN-standardized log grouped EWMA', head=head_name, state_width=STATE,
                    base=night.STATIC, pretext='NONE', decay=DECAY, fit_updates=steps, selected_updates=best,
                    valid_qml=qml, fit_wall_seconds=rows[-1]['elapsed_seconds'])
        store.upsert('TRAINING.csv', [dict(cell, arm=name, selected=row['updates'] == best, **row) for row in rows],
                     ('namespace', 'generator', 'panel', 'seed', 'arm', 'updates'))
        checkpoint = store.checkpoints(cell['block']) / f"panel{cell['panel']}_seed{seed}_{name}.pt"
        training._atomic(checkpoint, lambda path: torch.save(head.state_dict(), path))
        forecast = _forecast(panel, state_provider, 'A1_A2_EWMA_STATE', readout)
        arms.append(night.Arm(name, night.SELECTED, (night.SPREAD8,), forecast, info=info))
    return arms


def _warmup(panel, arm):
    if arm.alias is not None:
        return arm

    def forecast(batch):
        covariance = arm.forecast(batch)
        covariance[:, :CONTEXT] = panel.data.common.covariance
        return covariance

    return replace(arm, forecast=forecast)


def run(panel_id, seed, steps, device, store):
    """Fit the matched EWMA-state readouts and evaluate jointly specified F3 contrasts."""
    night._configure(device)
    panel = night.Panel.build(night.F3, panel_id, device, namespace=NAMESPACE, historical=False)
    spec = night.Block(BLOCK, (night.F3,), (panel_id,), (seed,))
    cell = night._cell(spec, 'PILOT_SMALL', panel, seed)
    static = night.Arm(night.STATIC, night.NONE, (night.SPREAD8,), night.static_forecast(panel))
    direct = night.Arm(DIRECT, night.NONE, (night.SPREAD8,),
                      lambda batch: ewma_forecast(batch.innovation, panel.data.common.covariance, GROUPED, DECAY),
                      info=dict(input='past innovations', head='DIRECT_GROUP2', decay=DECAY, shrinkage=1.))
    tuned, = night.tuned_arms(panel, (GROUPED,))
    if tuned.info['decay'] == DECAY and tuned.info['shrinkage'] == 1.:
        tuned = replace(tuned, forecast=None, alias=(DIRECT, night.NONE))
    dynamic = (direct, tuned, *night.oracle_arms(panel))
    arms = [static, *(_warmup(panel, arm) for arm in dynamic), *_readout_arms(panel, store, cell, steps)]
    comparisons = [(a, night.SPREAD8, b, night.SPREAD8) for a, b in
                   ((RANK5, DIRECT), (SPECTRAL, DIRECT), (SPECTRAL, RANK5), (RANK5, night.STATIC),
                    (SPECTRAL, night.STATIC), (RANK5, GROUPED), (SPECTRAL, GROUPED),
                    (night.ORACLE_FILTER, GROUPED), (night.ORACLE_STATE, night.ORACLE_FILTER))]
    pairs = night.resolve_pairs(arms, comparisons)
    night.evaluate(panel, cell, arms, SCENARIOS, pairs, night.PILOT, store)


A_TABLES = {'METRICS': ('A1_A2', 75), 'ORACLES': ('A1_A2_DIAGNOSTICS', 30),
            'PAIRED': ('A1_A2_PAIRED', 252), 'TRAINING': ('A1_A2_TRAINING', 6)}


def publish(run_dir, output, *, block=BLOCK, design=A_TABLES, dimension=8):
    """Export completed state diagnostics separately from deployable monitor rows."""
    elapsed = dict(token.split('=', 1) for token in (run_dir / 'eval.time').read_text().split())
    for source, (name, count) in design.items():
        rows = pd.read_csv(run_dir / 'tables' / f'{source}.csv', float_precision='round_trip')
        if len(rows) != count or set(rows['block']) != {block} or rows.duplicated().any():
            raise ValueError(f'{source}: expected {count} distinct {block} rows, observed {len(rows)}')
        if source in ('METRICS', 'ORACLES'):
            keys = [key for key in night.METRIC_KEY if key != 'scenario']
            held = ['null_incidence', 'hold_qml', 'n_cal', 'n_hold']
            matched = rows.loc[rows['scenario'].eq('HOLD'), [*keys, *held]]
            rows = rows.drop(columns=held).merge(matched, on=keys, validate='many_to_one')
            if dimension is not None:
                width = rows['basis'].map(dimension) if isinstance(dimension, dict) else dimension
                rows = rows.assign(dimension=width)
            rows = rows.assign(covariance_dimension=20,
                               batch_elapsed_seconds=float(elapsed['elapsed_seconds']))
        rows = rows.drop(columns=['final_status'], errors='ignore').assign(campaign='JEPA_NEXT_20261219-130414',
                                                                          scientific_label='EXPLORATORY_NOT_CONFIRMATORY')
        output.mkdir(parents=True, exist_ok=True)
        save_fair_csv(rows, output / f'{name}.csv')


def main(argv=None):
    """Run the matched F3 grouped-state covariance head pilot."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--panel', type=int, choices=(0, 1), default=0)
    parser.add_argument('--seed', type=int, default=101)
    parser.add_argument('--steps', type=int, default=400)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        publish(args.publish_run, args.output)
        return
    if args.root is None:
        parser.error('evaluation requires --root')
    if args.steps < 2 or args.seed < 0:
        parser.error('steps must be at least two and seed must be nonnegative')
    run(args.panel, args.seed, args.steps, args.device, night.Store(args.output, args.root))


if __name__ == '__main__':
    main()
