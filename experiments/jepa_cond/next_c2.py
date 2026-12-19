import argparse
from dataclasses import replace
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from jepadrift.pipelines import save_fair_csv

from . import night_run as night
from .next_a import NAMESPACE
from .night_forecasts import GROUPED
from .night_info import BANK, BASES, FULL, INFO, PC1, SCALED, SCALE_FIELDS, pca_info_arm


COUNTS = {'CAL': 512, 'HOLD': 512, 'ALT': 128, 'VOL': 128}
BLOCK = 'C2_PCA_INFO'
SCENARIOS = ('HEAD_125', 'TAIL_125', 'DIFFUSE_125', 'RANDOM_RESIDUAL_125')


def standard_arms(panel):
    """Construct matched PCA information banks under STATIC and VALID-tuned grouped EWMA."""
    static = pca_info_arm(panel, night.Arm(night.STATIC, night.NONE, (), night.static_forecast(panel)))
    grouped, = night.tuned_arms(panel, (GROUPED,))
    if grouped.alias is None:
        grouped = pca_info_arm(panel, grouped)
    else:
        grouped = replace(grouped, bases=BASES, info=dict(static.info, **grouped.info))
    return [static, grouped]


def run(generator, panel_id, device, store):
    """Compare a common adaptive bank on separated CAL, HOLD and alternatives."""
    night._configure(device)
    panel = night.Panel.build(generator, panel_id, device, namespace=NAMESPACE, historical=False)
    arms = standard_arms(panel)
    comparisons = [(arm.name, basis, arm.name, FULL) for arm in arms for basis in (INFO, BANK)]
    comparisons += [(GROUPED, basis, night.STATIC, basis) for basis in BASES]
    spec = night.Block(BLOCK, (generator,), (panel_id,), (night.SEED_FREE,))
    cell = night._cell(spec, 'PILOT_512', panel, night.SEED_FREE)
    night.evaluate(panel, cell, arms, SCENARIOS, night.resolve_pairs(arms, comparisons), COUNTS, store, sub_batch=16)


def publish(run_dir, output, figures, *, label='C2', counts=(120, 248), curve_bases=(INFO, FULL, BANK)):
    """Publish selector risk curves and verify joint CAL maxima from saved path scores."""
    metrics, paired = [pd.read_csv(run_dir / 'tables' / f'{name}.csv', float_precision='round_trip')
                       for name in ('METRICS', 'PAIRED')]
    if (len(metrics), len(paired)) != counts or set(metrics['status']) != {'COMPLETE'}:
        raise ValueError(f'{label} result cell is incomplete ({len(metrics)}, {len(paired)})')
    identity = metrics.iloc[0]
    folder = night.Store(output, run_dir / 'artifacts').cell_dir(identity)
    cal = night._read_stage(folder, 'CAL')
    for arm, snapshot in metrics[['arm', 'snapshot']].drop_duplicates().itertuples(index=False, name=None):
        bank = cal[arm, snapshot, BANK]
        joint = np.maximum.reduce([cal[arm, snapshot, basis] for basis in BASES[:-1]])
        if not (np.isfinite(bank).all() and np.array_equal(bank, joint)):
            raise ValueError(f'{arm}: CAL archive does not contain the full bank maximum')
        scaled_rows = metrics.loc[metrics['arm'].eq(arm) & metrics['snapshot'].eq(snapshot) & metrics['basis'].eq(SCALED)]
        if not scaled_rows.empty:
            scales = scaled_rows[list(SCALE_FIELDS)].iloc[0].to_numpy(dtype=float)
            scaled = np.maximum.reduce([cal[arm, snapshot, b] / s for b, s in zip(BASES[:-1], scales, strict=True)])
            if not np.array_equal(cal[arm, snapshot, SCALED], scaled):
                raise ValueError(f'{arm}: scaled bank CAL archive does not match the scaled member maxima')
    keys = ['arm', 'snapshot', 'basis', 'alpha']
    hold_columns = ['n_cal', 'n_hold', 'null_incidence', 'hold_qml']
    hold = metrics.loc[metrics['scenario'].eq('HOLD'), [*keys, *hold_columns]]
    metrics = metrics.drop(columns=hold_columns).merge(hold, on=keys, validate='many_to_one')
    elapsed = dict(x.split('=', 1) for x in (run_dir / 'eval.time').read_text().split())
    pretext = metrics['pretext'].fillna('NONE') if 'pretext' in metrics else 'NONE'
    metrics = metrics.assign(input='causally whitened TRAIN PCA innovation', pretext=pretext,
                             dimension_min=metrics['basis'].map({FULL: 20}).fillna(1).astype(int),
                             dimension_max=metrics['basis'].map({PC1: 1}).fillna(20).astype(int),
                             bank_members=np.where(metrics['basis'].isin((BANK, SCALED)), 3, 1),
                             batch_elapsed_seconds=float(elapsed['elapsed_seconds']))
    output.mkdir(parents=True, exist_ok=True)
    for name, table in ((label, metrics), (f'{label}_PAIRED', paired)):
        save_fair_csv(table.drop(columns='final_status').assign(campaign='JEPA_NEXT_20261219-130414'),
                      output / f'{name}.csv')
    recorded = pd.read_csv(output / f'{label}.csv', float_precision='round_trip')
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(9, 3.8))
    for scenario, axis in zip(SCENARIOS[:2], axes, strict=True):
        selected = recorded[recorded['scenario'].eq(scenario) & recorded['basis'].isin(curve_bases)]
        for (arm, basis), points in selected.groupby(['arm', 'basis'], sort=False):
            points = points.sort_values('alpha')
            axis.plot(100 * points['null_incidence'], 100 * points['recall'], 'o-',
                      label=f'{"Grouped EWMA" if arm == GROUPED else arm} · {basis[4:]}')
        axis.set_title(scenario.removesuffix('_125'))
        axis.set_xlabel('Null incidence in the detection window (%)')
        axis.grid(alpha=.22)
    axes[0].set_ylabel('Recall in the detection window (%)')
    axes[1].legend(frameon=False, fontsize=8)
    fig.tight_layout()
    figures.mkdir(parents=True, exist_ok=True)
    for suffix in ('png', 'pdf'):
        fig.savefig(figures / f'{label}_CURVES.{suffix}', dpi=160)
    plt.close(fig)


def main(argv=None):
    """Run the jointly calibrated C2 PCA information-selector reference."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--generator', choices=('F1', 'F2', 'F3'), default='F3')
    parser.add_argument('--panel', type=int, choices=(0, 1), default=0)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    parser.add_argument('--figures', type=Path, default=Path('figures/jepa_next_23h'))
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        publish(args.publish_run, args.output, args.figures)
        return
    if args.root is None:
        parser.error('evaluation requires --root')
    run(night.GENERATOR_NAMES[args.generator], args.panel, args.device, night.Store(args.output, args.root))


if __name__ == '__main__':
    main()
