import argparse
from pathlib import Path

import pandas as pd

from . import night_run as night
from .next_a import NAMESPACE, SCENARIOS, _warmup, publish
from .next_b import CLOCK, _b_arm, load_fixed
from .night_forecasts import GROUPED
from .night_source import NightSource


FRESH_FIT_NAMESPACE, EVAL_NAMESPACE = 2026121929, 2026121932
BLOCK = 'B_CLOCK_VALID'
TABLES = {'METRICS': ('B_CLOCK_VALID', 270), 'PAIRED': ('B_CLOCK_VALID_PAIRED', 504)}


def _saved_arms(panel, seed, method, folder, table):
    rows = pd.read_csv(folder / 'tables' / f'{table}.csv', float_precision='round_trip')
    source = panel.data.source
    subset = rows[rows['method'].eq(method)]
    identity = set(subset[['generator', 'panel', 'seed', 'namespace']].itertuples(index=False, name=None))
    expected = {(source.generator, source.panel, seed, source.namespace)}
    if identity != expected or subset['fixed'].sum() != 1 or subset['valid_selected'].sum() != 1:
        raise ValueError(f'{method}: invalid snapshot receipt for {expected}')
    last = subset.loc[subset['fixed']].iloc[0]
    best = subset.loc[subset['valid_selected']].iloc[0]
    pretext = 'NONE' if method == CLOCK else method
    shared = dict(fit_namespace=source.namespace, clock_allowance_seconds=last.get('clock_allowance_seconds',
                                                                                 last['end_to_end_fit_seconds']))
    fit_updates = last['qml_step']
    fit_time = last['end_to_end_fit_seconds']
    model = load_fixed(panel, folder, method, seed, fit_updates)
    endpoint = _b_arm(panel, method, model, fit_updates, last['valid_qml'], fit_time, pretext=pretext,
                      selected_updates=int(fit_updates), **shared)
    selected_updates = int(best['qml_step'])
    if selected_updates == fit_updates:
        selected = night.Arm(method, night.SELECTED, endpoint.bases, alias=(method, night.FIXED), info=endpoint.info)
    else:
        model = load_fixed(panel, folder, method, seed, selected_updates)
        selected = _b_arm(panel, method, model, fit_updates, best['valid_qml'], fit_time, snapshot=night.SELECTED,
                          pretext=pretext, selected_updates=selected_updates, **shared)
    return endpoint, selected


def run(generator, panel_id, seed, namespace, fixed_run, clock_run, device, store):
    """Compare final and VALID-selected snapshots under the recorded equal-clock training budgets."""
    panel = night.Panel.build(generator, panel_id, device, namespace=namespace, historical=False)
    panel.source = NightSource(generator, panel_id, EVAL_NAMESPACE)
    static = night.Arm(night.STATIC, night.NONE, (night.SPREAD8,), night.static_forecast(panel))
    grouped, = night.tuned_arms(panel, (GROUPED,))
    aligned, aligned_valid = _saved_arms(panel, seed, 'ALIGNED', fixed_run, 'B_TRAINING')
    temp, temp_valid = _saved_arms(panel, seed, CLOCK, clock_run, 'B_CLOCK_TRAINING')
    arms = [static, _warmup(panel, grouped), aligned, aligned_valid, temp, temp_valid]
    comparisons = ((aligned, temp), (aligned_valid, temp_valid), (temp_valid, temp), (aligned_valid, aligned),
                   (aligned_valid, grouped), (temp_valid, grouped))
    pairs = [((a.name, a.snapshot, night.SPREAD8), (b.name, b.snapshot, night.SPREAD8)) for a, b in comparisons]
    block = night.Block(BLOCK, (generator,), (panel_id,), (seed,))
    cell = night._cell(block, 'NIGHT_SIZE', panel, seed)
    night.evaluate(panel, cell, arms, SCENARIOS, pairs, night.OFFICIAL, store)


def main(argv=None):
    """Score validation-selected equal-clock forecasts on independent F1, F2 and F3 draws."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--fresh-run', type=Path)
    parser.add_argument('--f3-fixed', type=Path)
    parser.add_argument('--f3-scored', type=Path)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        publish(args.publish_run, args.output, block=BLOCK, design=TABLES)
        return
    if None in (args.fresh_run, args.f3_fixed, args.f3_scored, args.root):
        parser.error('evaluation requires --fresh-run, --f3-fixed, --f3-scored and --root')
    night._configure(args.device)
    store = night.Store(args.output, args.root)
    for label in ('F1', 'F2'):
        source = args.fresh_run / label
        run(night.GENERATOR_NAMES[label], 1, 102, FRESH_FIT_NAMESPACE, source / 'fixed', source / 'scored',
            args.device, store)
    run(night.F3, 0, 101, NAMESPACE, args.f3_fixed, args.f3_scored, args.device, store)


if __name__ == '__main__':
    main()
