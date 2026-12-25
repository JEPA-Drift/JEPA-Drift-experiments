"""Plot the T1B p32 predictive pilot at nominal calibration from its aggregate CSV."""
import argparse
import math
import sys
from pathlib import Path

import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from experiments.conditional_l4_neural_figure import save_figure

WIDTH, SIZES, READOUT, ALPHA = 32, (128, 512, 2048), 'FLIP_LR_CUSUM', .05
PANELS = (
    ('FORECAST', 'hold_qml_gain', 'Held-out HOLD QML gain over r = 0'),
    ('POLICY', 'capped_loss', 'Capped ALT loss (days)'),
    ('POLICY', 'recall', 'Useful ALT recall (fraction)'),
    ('POLICY', 'hold_risk', 'Observed HOLD risk (fraction)'))
STYLES = dict(
    RAW_CONTEXT=('QUADRATIC', 'Raw context', '#000000', 'o', '-'),
    MOMENT_PLANE=('QUADRATIC', 'Moment plane', '#0072B2', 's', '-'),
    MULTITASK_DIRECT_QML=('QUADRATIC', 'Multitask direct QML', '#009E73', '^', '--'),
    FIXED_MULTITASK_PRODUCT=('QUADRATIC', 'Fixed multitask product', '#E69F00', 'D', '--'),
    LEARNED_MULTITASK_JEPA=('QUADRATIC', 'Learned multitask JEPA', '#D55E00', 'P', '-.'),
    SHUFFLED_MULTITASK_JEPA=('QUADRATIC', 'Shuffled multitask JEPA', '#CC79A7', 'v', ':'),
    TARGET_DIRECT_MLP=('DIRECT', 'Target-only MLP', '#56B4E9', 'X', '-.'))
KEYS = {'table', 'world', 'context_dim', 'arm', 'probe', 'train_size', 'readout', 'alpha'}


def load_curves(path, world):
    """Return {(field, arm): values by TRAIN size}, requiring exactly one finite row per plotted point."""
    frame = pd.read_csv(path, float_precision='round_trip', low_memory=False)
    missing = sorted((KEYS | {field for _, field, _ in PANELS}) - set(frame.columns))
    if missing:
        raise ValueError(f'{path}: missing columns {missing}')
    frame = frame[(frame['world'] == world) & (frame['context_dim'] == WIDTH) & frame['train_size'].isin(SIZES)]
    policy = (frame['readout'] == READOUT) & (frame['alpha'] == ALPHA)
    curves = {}
    for table, field, _ in PANELS:
        rows = frame[(frame['table'] == table) & (policy | (table == 'FORECAST'))]
        for arm, (probe, *_) in STYLES.items():
            cells = rows[(rows['arm'] == arm) & (rows['probe'] == probe)].sort_values('train_size')
            sizes = cells['train_size'].astype(int).tolist()
            if sizes != list(SIZES):
                raise ValueError(f'{path}: world {world}, p = {WIDTH}, {table} {arm}/{probe} needs one row at each '
                                 f'TRAIN size {list(SIZES)}, found {sizes}')
            values = pd.to_numeric(cells[field]).tolist()
            if not all(map(math.isfinite, values)):
                raise ValueError(f'{path}: non-finite {field} for {arm}/{probe}')
            curves[field, arm] = values
    return curves


def draw(curves, world):
    """Draw four panels by target budget with shared arm styles and one legend."""
    figure = Figure(figsize=(9.6, 7.6))
    FigureCanvasAgg(figure)
    axes = figure.subplots(2, 2, sharex=True)
    figure.subplots_adjust(left=.09, right=.98, top=.9, bottom=.21, hspace=.16, wspace=.22)
    for ax, (_, field, label) in zip(axes.flat, PANELS):
        for arm, (_, name, color, marker, line) in STYLES.items():
            ax.plot(SIZES, curves[field, arm], label=name, color=color, marker=marker, linestyle=line,
                    linewidth=1.5, markersize=6.5, markerfacecolor='white', markeredgewidth=1.4, zorder=3)
        ax.set_xscale('log', base=2)
        ax.set_xticks(SIZES, [str(size) for size in SIZES])
        ax.minorticks_off()
        ax.tick_params(labelbottom=True)
        ax.set_ylabel(label)
        ax.grid(axis='y', color='#DDDDDD', linewidth=.6)
        ax.spines[['top', 'right']].set_visible(False)
    axes[0, 0].axhline(0, color='#777777', linewidth=1, zorder=1)
    axes[1, 1].axhline(ALPHA, label=f'Nominal alpha = {ALPHA}', color='#999999', linewidth=3, alpha=.6, zorder=1)
    axes[1, 1].set_ylim(bottom=0)
    for ax in axes[1]:
        ax.set_xlabel('Target TRAIN budget (rows, log2 scale)')
    handles, labels = axes[1, 1].get_legend_handles_labels()
    figure.legend(handles, labels, loc='lower center', bbox_to_anchor=(.5, .05), ncol=4, frameon=False,
                  fontsize=9, handlelength=3.4)
    figure.suptitle(f'T1B p32 pilot (world {world}), nominal calibration at alpha = {ALPHA} ({READOUT})', fontsize=12)
    figure.text(.5, .02, 'Calibration uses the same nominal alpha across arms. '
                'The risk panel shows false alarms observed on HOLD.',
                ha='center', fontsize=8.5)
    return figure


def parser():
    """Command line of the figure."""
    p = argparse.ArgumentParser(description='T1B p32 predictive pilot figure (PNG and PDF)')
    p.add_argument('input', type=Path, help='T1B aggregate CSV')
    p.add_argument('output_stem', help='new path stem; .png and .pdf are appended')
    p.add_argument('--world', type=int, default=0, help='world index')
    return p


def main(argv=None):
    """Validate the CSV and write one new PNG and one new PDF."""
    p = parser()
    a = p.parse_args(argv)
    targets = [Path(f'{a.output_stem}{suffix}') for suffix in ('.png', '.pdf')]
    if a.world < 0:
        p.error('need world >= 0')
    if a.output_stem.endswith(('/', '\\')) or not targets[0].parent.is_dir():
        p.error('the output stem needs a file name in an existing directory')
    existing = [str(target) for target in targets if target.exists() or target.is_symlink()]
    if existing:
        p.error(f'output already exists: {", ".join(existing)}')
    try:
        save_figure(draw(load_curves(a.input, a.world), a.world), targets)
    except (OSError, ValueError) as error:
        p.error(str(error))
    return 0


if __name__ == '__main__':
    sys.exit(main())
