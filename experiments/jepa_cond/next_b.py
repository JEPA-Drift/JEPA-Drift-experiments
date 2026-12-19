import argparse
from pathlib import Path
from time import perf_counter

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch

from jepadrift.pipelines import save_fair_csv

from . import night_run as night
from . import night_train as training
from .next_a import NAMESPACE, SCENARIOS, _warmup
from .next_heads import SpectralCovariance
from .night_forecasts import GROUPED
from .night_targets import moment_builder
from .temporal import CONTEXT, TemporalCovariance


METHODS = {'TEMP': training.TEMP_800, 'ALIGNED': training.ALIGNED, 'SHUFFLED': training.SHUFFLED,
           'MOMENT_DIAG': training.MOMENT, 'MOMENT_CROSS': training.MOMENT}
CLOCK = 'TEMP_CLOCK'


class SpectralTemporal(TemporalCovariance):
    def __init__(self, static, *, seed):
        _, axes = np.linalg.eigh(static)
        super().__init__(np.diag(static).copy(), axes[:, -5:].copy(), seed=seed)
        self.head = SpectralCovariance(static, seed=seed)
        self.register_buffer('static_anchor', torch.tensor(static, dtype=torch.float64))

    def forward(self, context, baseline):
        """Apply the spectral readout to the past-only temporal encoder state."""
        if context.shape[1] != CONTEXT:
            raise ValueError('spectral temporal forecast requires a complete history')
        return self.readout(self.encoder(context), baseline)

    def readout(self, state, baseline):
        """Apply this fixed-anchor spectral readout to an external temporal state."""
        if baseline.shape != (len(state), *self.static_anchor.shape) or not torch.allclose(baseline, self.static_anchor):
            raise ValueError('spectral temporal forecast requires its TRAIN STATIC anchor')
        return self.head(state)


def train(generator, panel_id, seed, steps, device, store, *, namespace=NAMESPACE):
    """Train the five pretexts with matched spectral heads and record pre-QML encoders."""
    night._configure(device)
    panel = night.Panel.build(generator, panel_id, device, namespace=namespace, historical=False)
    for method, arm in METHODS.items():
        started = perf_counter()
        model = SpectralTemporal(panel.data.common.covariance, seed=seed)
        directory = store.checkpoints(f'B_{method}')
        moment = (moment_builder(panel.data, panel.data.raw, cross_products=method == 'MOMENT_CROSS')
                  if arm == training.MOMENT else None)
        pre_qml = directory / f'{generator}_panel{panel_id}_seed{seed}_pre_qml.pt'
        _, rows = training.train_arm(panel.data, panel.data.raw, panel.valid, arm, seed, directory,
                                     steps=steps, moment=moment, model=model, pre_qml_checkpoint=pre_qml)
        elapsed = perf_counter() - started
        for row in rows:
            row.pop('checkpoint')
            row.update(block='B_FIXED', namespace=namespace, method=method, head='TRAIN_SPECTRAL_GROUP2',
                       end_to_end_fit_seconds=elapsed)
        store.upsert('B_TRAINING.csv', rows, ('namespace', 'generator', 'panel', 'seed', 'method', 'phase', 'updates'))
        print(f'{generator} panel {panel_id} {method} {elapsed:.3f}s', flush=True)


def _b_arm(panel, name, model, updates, valid_qml, seconds, *, snapshot=night.FIXED, pretext=None, **clock):
    return night.Arm(name, snapshot, (night.SPREAD8,), night.neural_forecast(panel, model, (name, snapshot)),
                     info=dict(input='past standardized observations', head='TRAIN_SPECTRAL_GROUP2',
                               pretext=name if pretext is None else pretext,
                               base=night.STATIC, state_width=16, fit_updates=int(updates), valid_qml=float(valid_qml),
                               fit_wall_seconds=float(seconds), **clock))


def _clock_arm(panel, seed, budget, updates, store):
    started = perf_counter()
    model = SpectralTemporal(panel.data.common.covariance, seed=seed)
    directory = store.checkpoints(CLOCK)
    model, rows = training.train_arm(panel.data, panel.data.raw, panel.valid, training.TEMP_800, seed, directory,
                                     steps=updates * 8, model=model, wall_deadline=started + budget)
    actual = perf_counter() - started
    for row in rows:
        row.pop('checkpoint')
        row.update(block='B_CLOCK', namespace=panel.data.source.namespace, method=CLOCK, head='TRAIN_SPECTRAL_GROUP2',
                   end_to_end_fit_seconds=actual, clock_allowance_seconds=budget)
    store.upsert('B_CLOCK_TRAINING.csv', rows, ('namespace', 'generator', 'panel', 'seed', 'method', 'phase', 'updates'))
    final = next(row for row in rows if row['fixed'])
    return _b_arm(panel, CLOCK, model, final['qml_step'], final['valid_qml'], actual, clock_allowance_seconds=budget)


def fixed_training(fixed_run, generator, panel_id, seed, *, namespace=NAMESPACE):
    """Validate the common fixed-update cell before using its checkpoints."""
    plan = pd.read_csv(fixed_run / 'tables' / 'B_TRAINING.csv', float_precision='round_trip')
    fixed = plan[plan['fixed']].set_index('method', verify_integrity=True)
    if (set(fixed.index) != set(METHODS) or set(fixed['generator']) != {generator} or set(fixed['panel']) != {panel_id}
            or set(fixed['seed']) != {seed} or set(fixed['namespace']) != {namespace} or fixed['qml_step'].nunique() != 1):
        raise ValueError('training receipt does not match the fixed-update evaluation cell')
    return fixed


def load_fixed(panel, fixed_run, method, seed, updates):
    """Load a saved spectral checkpoint with the same TRAIN transform and training source."""
    folder, schedule = (CLOCK, training.TEMP_800) if method == CLOCK else (f'B_{method}', METHODS[method])
    directory = fixed_run / 'artifacts' / 'checkpoints' / folder
    checkpoint = training.checkpoint_path(directory, panel.data, schedule, seed, panel.data.raw, updates)
    model = SpectralTemporal(panel.data.common.covariance, seed=seed).to(panel.data.device)
    model.load_state_dict(torch.load(checkpoint, map_location=panel.data.device, weights_only=True)['state'])
    return model


def evaluate(generator, panel_id, seed, device, store, fixed_run, *, namespace=NAMESPACE, night_size=False):
    """Score the fixed-update controls and an independently fit equal-clock TEMP."""
    night._configure(device)
    fixed = fixed_training(fixed_run, generator, panel_id, seed, namespace=namespace)
    panel = night.Panel.build(generator, panel_id, device, namespace=namespace, historical=False)
    arms = [night.Arm(night.STATIC, night.NONE, (night.SPREAD8,), night.static_forecast(panel))]
    arms.extend(_warmup(panel, arm) for arm in night.tuned_arms(panel, (GROUPED,)))
    for method in METHODS:
        row = fixed.loc[method]
        model = load_fixed(panel, fixed_run, method, seed, row['qml_step'])
        arms.append(_b_arm(panel, method, model, row['qml_step'], row['valid_qml'], row['end_to_end_fit_seconds']))
    aligned = fixed.loc['ALIGNED']
    arms.append(_clock_arm(panel, seed, float(aligned['end_to_end_fit_seconds']), int(aligned['qml_step']), store))
    references = (night.STATIC, GROUPED, 'TEMP', CLOCK, 'SHUFFLED', 'MOMENT_DIAG', 'MOMENT_CROSS')
    pairs = [('ALIGNED', night.SPREAD8, reference, night.SPREAD8) for reference in references]
    pairs += [('MOMENT_CROSS', night.SPREAD8, 'MOMENT_DIAG', night.SPREAD8)]
    pairs += [(CLOCK, night.SPREAD8, 'TEMP', night.SPREAD8)]
    block = night.Block('B_PRETEXT', (generator,), (panel_id,), (seed,))
    cohort, counts = ('NIGHT_SIZE', night.OFFICIAL) if night_size else ('PILOT_SMALL', night.PILOT)
    cell = night._cell(block, cohort, panel, seed)
    night.evaluate(panel, cell, arms, SCENARIOS, night.resolve_pairs(arms, pairs), counts, store)


def publish(fixed_run, evaluated, output, figures, *, label='B'):
    """Publish the matched pretext results and clock audit from completed runs."""
    fit = pd.read_csv(fixed_run / 'tables' / 'B_TRAINING.csv', float_precision='round_trip')
    results, paired, clock = [pd.read_csv(evaluated / 'tables' / f'{name}.csv', float_precision='round_trip')
                              for name in ('METRICS', 'PAIRED', 'B_CLOCK_TRAINING')]
    if ((len(results), len(paired)) != (120, 252) or set(results['status']) != {'COMPLETE'}
            or results.duplicated(list(night.METRIC_KEY)).any() or paired.duplicated(list(night.PAIRED_KEY)).any()):
        raise ValueError('incomplete or duplicate B evaluation')
    keys, held = ['arm', 'basis', 'alpha'], ['n_cal', 'n_hold', 'null_incidence', 'hold_qml']
    hold = results.loc[results['scenario'].eq('HOLD'), [*keys, *held]]
    results = results.drop(columns=held).merge(hold, on=keys, validate='many_to_one')
    results.loc[results['arm'].isin(('TEMP', CLOCK, night.STATIC, GROUPED)), 'pretext'] = 'NONE'
    elapsed = dict(token.split('=', 1) for token in (evaluated / 'eval.time').read_text().split())
    results = results.assign(dimension=8, covariance_dimension=20, batch_elapsed_seconds=float(elapsed['elapsed_seconds']))
    output.mkdir(parents=True, exist_ok=True)
    for name, table in ((label, results), (f'{label}_PAIRED', paired),
                        (f'{label}_TRAINING', pd.concat([fit, clock], ignore_index=True))):
        save_fair_csv(table.drop(columns='final_status', errors='ignore').assign(campaign='JEPA_NEXT_20261219-130414',
                                                                                scientific_label='EXPLORATORY_NOT_CONFIRMATORY'),
                      output / f'{name}.csv')

    contrasts = pd.read_csv(output / f'{label}_PAIRED.csv', float_precision='round_trip')
    contrasts = contrasts[contrasts['arm'].eq('ALIGNED') & contrasts['metric'].eq('LOSS') & contrasts['alpha'].eq(.05)]
    fig, axes = plt.subplots(1, 3, sharey=True, figsize=(10, 4))
    for scenario, axis in zip(SCENARIOS[:3], axes, strict=True):
        rows = contrasts[contrasts['scenario'].eq(scenario)]
        y = np.arange(len(rows))
        axis.errorbar(rows['delta'], y, xerr=[rows['delta'] - rows['lo95'], rows['hi95'] - rows['delta']], fmt='o', capsize=3)
        axis.axvline(0, color='.6', linewidth=1)
        axis.set_yticks(y, rows['reference_arm'])
        axis.set_title(scenario.removesuffix('_125'))
        axis.set_xlabel('Aligned minus reference, capped days')
        axis.grid(axis='x', alpha=.2)
    axes[0].invert_yaxis()
    fig.tight_layout()
    figures.mkdir(parents=True, exist_ok=True)
    for suffix in ('png', 'pdf'):
        fig.savefig(figures / f'{label}_CONTRASTS.{suffix}', dpi=160)
    plt.close(fig)


def main(argv=None):
    """Fit matched temporal models or evaluate their fixed-update and equal-clock contrasts."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--generator', choices=('F1', 'F2', 'F3'), default='F3')
    parser.add_argument('--panel', type=int, choices=(0, 1), default=0)
    parser.add_argument('--seed', type=int, default=101)
    parser.add_argument('--namespace', type=int, default=NAMESPACE)
    parser.add_argument('--night-size', action='store_true')
    parser.add_argument('--steps', type=int, default=800)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixed-run', type=Path)
    parser.add_argument('--publish-run', type=Path)
    parser.add_argument('--figures', type=Path, default=Path('figures/jepa_next_23h'))
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        if args.fixed_run is None:
            parser.error('publication requires --fixed-run and --publish-run')
        label = f'B_{args.generator}_NIGHT' if args.night_size else 'B'
        publish(args.fixed_run, args.publish_run, args.output, args.figures, label=label)
        return
    if args.root is None:
        parser.error('training and evaluation require --root')
    if args.steps < 1 or args.seed < 0:
        parser.error('steps must be positive and seed must be nonnegative')
    generator = night.GENERATOR_NAMES[args.generator]
    store = night.Store(args.output, args.root)
    if args.fixed_run is None:
        train(generator, args.panel, args.seed, args.steps, args.device, store, namespace=args.namespace)
    else:
        evaluate(generator, args.panel, args.seed, args.device, store, args.fixed_run, namespace=args.namespace,
                 night_size=args.night_size)


if __name__ == '__main__':
    main()
