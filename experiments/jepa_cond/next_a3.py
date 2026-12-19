import argparse
from pathlib import Path

import torch
from torch.nn.functional import pad

from . import night_run as night
from . import night_train as training
from .next_a import BATCH, NAMESPACE, RANK5, SCENARIOS, SPECTRAL, _fit, _forecast, _heads, _warmup, publish
from .next_b import fixed_training, load_fixed
from .next_c2 import COUNTS
from .next_heads import HistoryFeatures
from .next_probes import encode_contexts
from .night_forecasts import GROUPED
from .night_source import NightSource
from .temporal import CONTEXT, STATE


BLOCK, EVAL_NAMESPACE = 'A3_FROZEN_READOUTS', 2026121927
STATES = ('EWMA2', 'TEMP_PRE', 'TEMP_POST', 'ALIGNED_PRE', 'SHUFFLED_PRE', 'MOMENT_CROSS_PRE')
TABLES = {'METRICS': ('A3', 168), 'PAIRED': ('A3_PAIRED', 450), 'A3_TRAINING': ('A3_TRAINING', 36)}


def _encoder_provider(encoder):
    encoder.eval().requires_grad_(False)
    return lambda batch: pad(encode_contexts(encoder, batch.x), (0, 0, CONTEXT, 0))


def _state_providers(panel, fixed_run, fixed, seed, train_batch):
    features = HistoryFeatures.fit(train_batch.innovation, panel.data.common.covariance)
    yield 'EWMA2', lambda batch: torch.as_tensor(features.transform(batch.innovation), device=panel.data.device)
    for name in STATES[1:]:
        method, stage = name.rsplit('_', 1)
        model = load_fixed(panel, fixed_run, method, seed, fixed.loc[method, 'qml_step'])
        if stage == 'PRE':
            directory = fixed_run / 'artifacts' / 'checkpoints' / f'B_{method}'
            path = directory / f'{panel.source.generator}_panel{panel.source.panel}_seed{seed}_pre_qml.pt'
            model.encoder.load_state_dict(torch.load(path, weights_only=True, map_location=panel.data.device))
        yield name, _encoder_provider(model.encoder)


def run(fixed_run, device, store):
    """Refit both readouts on common frozen states and validate against the same normal controls."""
    night._configure(device)
    generator, panel_id, seed, steps = night.F3, 0, 101, 400
    fixed = fixed_training(fixed_run, generator, panel_id, seed)
    panel = night.Panel.build(generator, panel_id, device, namespace=NAMESPACE, historical=False)
    panel.source = NightSource(generator, panel_id, EVAL_NAMESPACE)
    train, valid = panel.batch(panel.data.raw), panel.batch(panel.valid)
    target, valid_target = (torch.as_tensor(batch.innovation, device=panel.data.device) for batch in (train, valid))
    rng = training.stream_generator(panel.data.source, seed, 'qml')
    batches = training.draw_batches(rng, len(train.raw), train.raw.shape[1], steps, BATCH, 1)
    batches = tuple(torch.as_tensor(index, device=panel.data.device) for index in batches)
    block = night.Block(BLOCK, (generator,), (panel_id,), (seed,))
    cell = night._cell(block, 'PILOT_512', panel, seed)
    arms = [night.Arm(night.STATIC, night.NONE, (night.SPREAD8,), night.static_forecast(panel))]
    arms.extend(_warmup(panel, arm) for arm in night.tuned_arms(panel, (GROUPED,)))
    for state_name, provider in _state_providers(panel, fixed_run, fixed, seed, train):
        states, valid_states = provider(train), provider(valid)
        for suffix, head, readout, head_name in _heads(panel, seed):
            name = f'{state_name}__{suffix}'
            rows, best, qml = _fit(head, readout, states, target, valid_states, valid_target, batches)
            info = dict(input=state_name, head=head_name, state_width=STATE, base=night.STATIC,
                        fit_namespace=NAMESPACE, fit_updates=steps, selected_updates=best, valid_qml=qml,
                        fit_wall_seconds=rows[-1]['elapsed_seconds'])
            store.upsert('A3_TRAINING.csv', [dict(cell, arm=name, selected=row['updates'] == best, **row) for row in rows],
                         ('namespace', 'panel', 'seed', 'arm', 'updates'))
            forecast = _forecast(panel, provider, state_name, readout)
            arms.append(night.Arm(name, night.SELECTED, (night.SPREAD8,), forecast, info=info))
    comparisons = [(f'{name}__{SPECTRAL}', night.SPREAD8, f'{name}__{RANK5}', night.SPREAD8) for name in STATES]
    for head in (RANK5, SPECTRAL):
        comparisons += [(f'ALIGNED_PRE__{head}', night.SPREAD8, f'{name}__{head}', night.SPREAD8)
                        for name in STATES if name != 'ALIGNED_PRE']
        comparisons.append((f'ALIGNED_PRE__{head}', night.SPREAD8, GROUPED, night.SPREAD8))
    night.evaluate(panel, cell, arms, SCENARIOS[:3], night.resolve_pairs(arms, comparisons), COUNTS, store)


def main(argv=None):
    """Run the frozen-state historical-versus-spectral head attribution grid."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--fixed-run', type=Path)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        publish(args.publish_run, args.output, block=BLOCK, design=TABLES)
        return
    if args.fixed_run is None or args.root is None:
        parser.error('evaluation requires --fixed-run and --root')
    run(args.fixed_run, args.device, night.Store(args.output, args.root))


if __name__ == '__main__':
    main()
