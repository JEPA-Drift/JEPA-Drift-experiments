import argparse
import json
from dataclasses import replace
from pathlib import Path
from time import perf_counter

import torch

from . import night_run as night
from . import night_train as training
from .next_a import SCENARIOS, publish
from .night_forecasts import WEIGHTS, _first_best, shrink_covariance, valid_qml
from .p3 import GROUPED_BASE, GROUPED_DECAY, GROUPED_WEIGHT, predict_windows
from .temporal import STATE, qml_loss


NAMESPACE, BLOCK, PENALTY = 2026121928, 'D_EWMA_RESIDUAL', .05
METHODS = {'TEMP': training.TEMP_800, 'ALIGNED': training.ALIGNED, 'SHUFFLED': training.SHUFFLED}
TABLES = {'METRICS': ('D_RESIDUAL', 240), 'PAIRED': ('D_RESIDUAL_PAIRED', 672),
          'D_TRAINING': ('D_RESIDUAL_TRAINING', 30)}


def residual_objective(model, context, baseline, innovation):
    """Penalize the actual bounded log corrections in addition to TRAIN QML."""
    state = model.encoder(context)
    correction = model.bounded_correction(state)
    return qml_loss(model._readout(state, baseline, correction), innovation) + PENALTY * correction.square().sum(-1).mean()


def _arms(panel, data, store, cell, steps):
    seed = cell['seed']
    valid = panel.batch(panel.valid)

    def covariance(batch):
        value = data.covariance(GROUPED_BASE, batch.innovation)
        return torch.as_tensor(value, dtype=torch.float64, device=data.device)

    baseline = night._cached(GROUPED_BASE, covariance)
    anchor = baseline(valid).cpu().numpy()
    static = night.Arm(night.STATIC, night.NONE, (night.SPREAD8,), night.static_forecast(panel))
    identity = night.Arm(GROUPED_BASE, night.NONE, (night.SPREAD8,), baseline,
                        info=dict(head='IDENTITY', decay=GROUPED_DECAY, base_weight=GROUPED_WEIGHT,
                                  valid_qml=valid_qml(valid.innovation, anchor)))
    arms = [static, identity]
    for method, schedule in METHODS.items():
        started = perf_counter()
        model, rows = training.train_arm(data, data.raw, panel.valid, schedule, seed, store.checkpoints(BLOCK),
                                         steps=steps, qml_objective=residual_objective)
        elapsed = perf_counter() - started

        def corrected(batch, model=model):
            return predict_windows(model, batch.x, baseline(batch), batch=2048)

        unshrunk = night._cached((BLOCK, method), corrected)
        updated = unshrunk(valid).cpu().numpy()
        table = {w: valid_qml(valid.innovation, shrink_covariance(anchor, updated, w)) for w in WEIGHTS}
        weight = _first_best(table, WEIGHTS)
        info = dict(input='past standardized observations', head='BOUNDED_RANK5_RESIDUAL', state_width=STATE,
                    base=GROUPED_BASE, pretext=method if method != 'TEMP' else 'NONE', fit_updates=steps,
                    correction_penalty=PENALTY, decay=GROUPED_DECAY, base_weight=GROUPED_WEIGHT,
                    fit_wall_seconds=elapsed, valid_weight=weight, valid_weight_table=json.dumps(table))
        raw_arm = night.Arm(method, night.FIXED, (night.SPREAD8,), unshrunk,
                            info=dict(info, residual_weight=1., valid_qml=table[1.]))
        tuned_info = dict(info, residual_weight=weight, valid_qml=table[weight])
        tuned_name = f'{method}_TUNED'
        if weight == 0. or weight == 1.:
            alias = (GROUPED_BASE, night.NONE) if weight == 0. else (method, night.FIXED)
            tuned = night.Arm(tuned_name, night.FIXED, (night.SPREAD8,), alias=alias, info=tuned_info)
        else:
            def forecast(batch, unshrunk=unshrunk, weight=weight):
                base = baseline(batch)
                return base + weight * (unshrunk(batch) - base)

            tuned = night.Arm(tuned_name, night.FIXED, (night.SPREAD8,), forecast, info=tuned_info)
        arms.extend((raw_arm, tuned))
        store.upsert('D_TRAINING.csv', [dict(cell, method=method, updates=row['qml_step'],
                                             pretext_updates=row['pretext_updates'], weight=w, selected=w == weight,
                                             valid_qml=value, correction_penalty=PENALTY, fit_wall_seconds=elapsed)
                                       for row in rows if row['fixed'] for w, value in table.items()],
                     ('namespace', 'generator', 'panel', 'seed', 'method', 'weight'))
        valid.cache.clear()
    return arms


def run(generator, device, store):
    """Compare a common residual architecture on a fixed grouped EWMA anchor."""
    night._configure(device)
    panel = night.Panel.build(generator, 0, device, namespace=NAMESPACE, historical=False)
    data = replace(panel.data, reference=GROUPED_BASE)
    spec = night.Block(BLOCK, (generator,), (0,), (101,))
    cell = night._cell(spec, 'PILOT_SMALL', panel, 101)
    arms = _arms(panel, data, store, cell, 800)
    pairs = [(name, night.SPREAD8, GROUPED_BASE, night.SPREAD8)
             for method in METHODS for name in (method, f'{method}_TUNED')]
    pairs += [(a, night.SPREAD8, b, night.SPREAD8) for a, b in
              (('ALIGNED', 'TEMP'), ('ALIGNED', 'SHUFFLED'), ('ALIGNED_TUNED', 'TEMP_TUNED'),
               ('ALIGNED_TUNED', 'SHUFFLED_TUNED'), ('ALIGNED_TUNED', night.STATIC), (GROUPED_BASE, night.STATIC))]
    night.evaluate(panel, cell, arms, SCENARIOS, night.resolve_pairs(arms, pairs), night.PILOT, store)


def main(argv=None):
    """Fit and evaluate residual covariance corrections on the same grouped EWMA."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--generator', choices=('F1', 'F2'))
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        publish(args.publish_run, args.output, block=BLOCK, design=TABLES)
        return
    if args.root is None:
        parser.error('evaluation requires --root')
    store = night.Store(args.output, args.root)
    for name in ('F1', 'F2') if args.generator is None else (args.generator,):
        run(night.GENERATOR_NAMES[name], args.device, store)


if __name__ == '__main__':
    main()
