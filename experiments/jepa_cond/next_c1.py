import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from jepadrift.pipelines import save_fair_csv

from . import night_run as night


CAMPAIGN = 'JEPA_NEXT_20261219-130414'
METHODS = (night.FULL_INPUT, night.BANK3, night.RANDOM_BANK4, night.PC1)


def bank_contrasts(folder, metrics):
    """Check joint CAL maxima and pair BANK3 with FULL_INPUT by ALT base path."""
    identity = metrics.iloc[0][list(night.METRIC_KEY[:6])].to_dict()
    identity['intensity_measure'] = metrics['intensity_measure'].iat[0]
    identity['campaign'] = CAMPAIGN
    hold = metrics[metrics['scenario'].eq('HOLD')]
    calibration = night._read_stage(folder, 'CAL')
    for bank, members in night.JOINT_BANKS.items():
        bank_maxima = calibration[night.STATIC, night.NONE, bank]
        members_maxima = np.maximum.reduce([calibration[night.STATIC, night.NONE, member] for member in members])
        if not (np.isfinite(bank_maxima).all() and np.array_equal(bank_maxima, members_maxima)):
            raise ValueError(f'{folder}: CAL maxima mismatch for {bank}')
    left = (night.STATIC, night.NONE, night.BANK3)
    right = (night.STATIC, night.NONE, night.FULL_INPUT)
    locations = metrics[metrics['capped_loss'].notna()]
    rows = []
    for scenario in locations['scenario'].unique():
        first = night._read_stage(folder, scenario)
        for alpha in night.ALPHAS:
            x, y = first['FIRST', *left, alpha], first['FIRST', *right, alpha]
            count = locations.loc[locations['scenario'].eq(scenario), 'n_bases'].iat[0]
            if x.shape != (count, 2) or y.shape != x.shape:
                raise ValueError(f'{folder}: paired exposure mismatch for {scenario}')
            _, recall, loss = night.base_outcomes(x)
            _, ref_recall, ref_loss = night.base_outcomes(y)
            rates = hold[hold['alpha'].eq(alpha)].set_index('basis')['fpr']
            for name, a, b in (('LOSS', loss, ref_loss), ('RECALL', recall, ref_recall)):
                rows.append(night._contrast_row(identity, left, right, scenario, alpha, name, night.DEPLOYABLE,
                                               rates[left[-1]], rates[right[-1]], a, b, False, identity['block']))
    return pd.DataFrame(rows)


def load_run(run):
    """Read one complete C1 cell and keep the original evaluator lineage."""
    metrics, paired, geometry = [pd.read_csv(run / 'tables' / f'{name}.csv', float_precision='round_trip')
                                 for name in ('METRICS', 'PAIRED', 'GEOMETRY')]
    if (len(metrics) != 264 or metrics.duplicated(list(night.METRIC_KEY)).any()
            or set(metrics['status']) != {'COMPLETE'} or set(metrics['block']) != {'N2_CONTROLS'}):
        raise ValueError(f'{run}: incomplete or duplicate C1 cell')
    row = metrics.iloc[0]
    arm_results = run / 'artifacts' / 'receipts' / row['cohort'] / row['block']
    folder = arm_results / f"{row['namespace']}_{row['generator']}_panel{row['panel']}_seed{row['seed']}"
    paired = pd.concat([paired, bank_contrasts(folder, metrics)], ignore_index=True)
    hold_columns = ['basis', 'alpha', 'null_incidence', 'hold_qml', 'n_cal', 'n_hold']
    hold = metrics[metrics['scenario'].eq('HOLD')][hold_columns]
    if (metrics.loc[metrics['scenario'].eq('HOLD'), 'cal_rank_bound'] > hold['alpha']).any():
        raise ValueError(f'{run}: CAL rank bound exceeds nominal risk')
    metrics = metrics.drop(columns=hold_columns[2:]).merge(hold, on=hold_columns[:2], validate='many_to_one')
    width = {basis: 8 for basis in night.N2_CONTROL_BASES}
    width.update({night.FULL_INPUT: 20, night.PC1: 1})
    wall = dict(pair.split('=', 1) for pair in (run / 'eval.time').read_text().split())
    member_counts = {bank: len(members) for bank, members in night.JOINT_BANKS.items()}
    metrics = metrics.assign(input='TRAIN-standardized innovation', head='STATIC', base='STATIC', pretext='NONE',
                             dimension_per_member=metrics['basis'].map(width),
                             bank_members=metrics['basis'].map(member_counts).fillna(1).astype(int),
                             train_paths=64, train_days=512, updates=0, batch_elapsed_seconds=float(wall['elapsed_seconds']))
    cohort = 'NIGHT_SIZE' if row['cohort'] == 'OFFICIAL' else row['cohort']
    return tuple(frame.rename(columns={'block': 'source_block', 'reference_block': 'reference_source_block'})
                 .drop(columns=['final_status'], errors='ignore')
                 .assign(campaign=CAMPAIGN, block='C1', cohort=cohort, scientific_label='EXPLORATORY_NOT_CONFIRMATORY')
                 for frame in (metrics, paired, geometry))


def plot_curves(csv, figures):
    """Plot recall against null incidence in the same window from the public C1 CSV."""
    metrics = pd.read_csv(csv, float_precision='round_trip')
    selected = metrics[metrics['basis'].isin(METHODS) & metrics['scenario'].isin(('HEAD_125', 'TAIL_125'))]
    panels = list(selected.groupby(['generator', 'panel'], sort=False))
    fig, grid = plt.subplots(len(panels), 2, squeeze=False, figsize=(9, 3.8 * len(panels)))
    for ((generator, panel), rows), axes in zip(panels, grid, strict=True):
        for support, axis in zip(('HEAD', 'TAIL'), axes, strict=True):
            for method in METHODS:
                points = rows[rows['scenario'].eq(f'{support}_125') & rows['basis'].eq(method)].sort_values('alpha')
                axis.plot(100 * points['null_incidence'], 100 * points['recall'], 'o-', label=method)
            axis.set_title(f'{generator.split("_")[0]} panel {panel} · {support}, J proxy = 0.125')
            axis.set_xlabel('Null incidence in the detection window (%)')
            axis.set_ylabel('Recall in the detection window (%)')
            axis.grid(alpha=.22)
    grid[0, 0].legend(frameon=False, loc='best')
    fig.tight_layout()
    figures.mkdir(parents=True, exist_ok=True)
    for suffix in ('png', 'pdf'):
        fig.savefig(figures / f'C1_CURVES.{suffix}', dpi=160)
    plt.close(fig)


def main(argv=None):
    """Export the tidy results, paired contrasts and operating curves of the C1 bank reference."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('run', type=Path, nargs='+')
    parser.add_argument('--output', type=Path, default=Path('results/jepa_next_23h'))
    parser.add_argument('--figures', type=Path, default=Path('figures/jepa_next_23h'))
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    tables = [load_run(run) for run in args.run]
    filenames = ('C1.csv', 'C1_PAIRED.csv', 'C1_GEOMETRY.csv')
    for filename, frames in zip(filenames, zip(*tables, strict=True), strict=True):
        save_fair_csv(pd.concat(frames, ignore_index=True), args.output / filename)
    plot_curves(args.output / 'C1.csv', args.figures)


if __name__ == '__main__':
    main()
