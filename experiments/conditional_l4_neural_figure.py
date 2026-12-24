"""Plot the C2B strong world 0 sample-efficiency screen from four aggregate CSVs.

Observed values are plotted without smoothing; a shared nominal alpha does not imply equal attained risk.
Every selected arm must be present at all four TRAIN sizes for both context widths.
"""
import argparse
import io
import math
import sys
from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure

READOUT, ALPHA, LATENT, WIDTHS = 'FLIP_LR_CUSUM', .05, 8, (8, 32)
SIZES = (512, 2048, 8192, 32768)
ORACLE, PRODUCTS = 'ORACLE_C1', ('MOMENT_PRODUCT', 'MATCHED_PRODUCT')
STYLES = dict(
    MOMENT_PRODUCT=('Moment product (historical)', '#0072B2', 'o', '-'),
    MATCHED_PRODUCT=('Moment refined', '#D55E00', 's', '-'),
    DIRECT_MLP=('Direct (d = 8)', '#009E73', '^', '--'),
    QUADRATIC_JEPA=('JEPA (d = 8)', '#CC79A7', 'D', '-.'),
    SHUFFLED=('Shuffled (d = 8)', '#7F6000', 'v', ':'),
    RANDOM_FROZEN=('Random (d = 8)', '#555555', 'X', (0, (5, 1, 1, 1, 1, 1))))
REQUIRED = {'table', 'arm', 'readout', 'alpha', 'train_size', 'latent_dim', 'world', 'namespace', 'capped_loss',
            'hold_risk'}


def load_source(path, width):
    """Read one CSV and return its world namespace and {(width, arm, size): (loss, risk)}."""
    frame = pd.read_csv(path, float_precision='round_trip', low_memory=False)
    if not REQUIRED <= set(frame.columns):
        raise ValueError(f'{path}: missing columns {sorted(REQUIRED - set(frame.columns))}')
    if 'context_dim' in frame.columns:
        if not (pd.to_numeric(frame['context_dim'], errors='coerce') == width).all():
            raise ValueError(f'{path}: context_dim must be {width} in every row')
    elif width != WIDTHS[0]:
        raise ValueError(f'{path}: context_dim is required for the p = {width} source')
    if not (pd.to_numeric(frame['world'], errors='coerce') == 0).all():
        raise ValueError(f'{path}: every row must belong to world 0')
    namespaces = frame['namespace'].unique().tolist()
    suffix = '' if width == WIDTHS[0] else f'-p{width}'
    if len(namespaces) != 1 or not str(namespaces[0]).endswith(f'-strong-world0{suffix}'):
        raise ValueError(f'{path}: expected one strong world 0 namespace at p = {width}, found {namespaces}')

    arms = (ORACLE, *STYLES)
    rows = frame[(frame['table'] == 'POLICY') & (frame['readout'] == READOUT) & frame['arm'].isin(arms)].copy()
    numeric = ['alpha', 'train_size', 'latent_dim', 'capped_loss', 'hold_risk']
    try:
        rows[numeric] = rows[numeric].apply(pd.to_numeric)
    except (TypeError, ValueError) as error:
        raise ValueError(f'{path}: non-numeric policy field: {error}') from error
    if rows['alpha'].isna().any():
        raise ValueError(f'{path}: a policy row has no nominal alpha')
    fixed = rows['arm'].isin((ORACLE, *PRODUCTS))
    dimension = rows['latent_dim'].isna().where(fixed, rows['latent_dim'] == LATENT)
    rows = rows[((rows['alpha'] - ALPHA).abs() < 1e-12) & dimension]
    if rows.empty:
        raise ValueError(f'{path}: no {READOUT} rows to plot at nominal alpha {ALPHA}')

    values = {}
    for arm, size, y, r in zip(rows['arm'], rows['train_size'], rows['capped_loss'], rows['hold_risk']):
        size, y, r = float(size), float(y), float(r)
        if not (math.isfinite(size) and size.is_integer() and (size == 0 if arm == ORACLE else size > 0)):
            raise ValueError(f'{path}: invalid train_size {size} for {arm}')
        if not (math.isfinite(y) and y >= 0 and math.isfinite(r) and 0 <= r <= 1):
            raise ValueError(f'{path}: invalid loss {y} or risk {r} for {arm} at TRAIN {size:g}')
        key = width, arm, int(size)
        if key in values:
            raise ValueError(f'{path}: more than one plotted row for {key}')
        values[key] = y, r
    return namespaces[0][:len(namespaces[0]) - len(suffix)], values


def merge_sources(sources):
    """Merge the sources of one world, requiring redundant rows to agree."""
    if len({namespace for namespace, _ in sources}) != 1:
        raise ValueError('the CSVs do not share one world namespace')
    merged = {}
    for _, values in sources:
        for key, pair in values.items():
            kept = merged.setdefault(key, pair)
            if not all(math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12) for a, b in zip(kept, pair)):
                raise ValueError(f'redundant rows disagree for {key}: {kept} and {pair}')
    return merged


def check_coverage(values):
    """Require every selected arm at the four fixed TRAIN sizes and both context widths."""
    sizes = sorted({size for _, arm, size in values if arm != ORACLE})
    if sizes != list(SIZES):
        raise ValueError(f'expected TRAIN sizes {list(SIZES)}, found {sizes}')
    needed = [(w, ORACLE, 0) for w in WIDTHS] + [(w, a, s) for w in WIDTHS for a in STYLES for s in SIZES]
    absent = [key for key in needed if key not in values]
    if absent:
        raise ValueError(f'missing rows for (width, arm, TRAIN size): {absent}')


def draw(values):
    """Draw capped loss and HOLD risk by TRAIN size, with one column per context width."""
    figure = Figure(figsize=(7.6, 7.2))
    axes = figure.subplots(2, 2, sharex=True, sharey='row')
    figure.subplots_adjust(left=.1, right=.98, top=.89, bottom=.25, hspace=.12, wspace=.07)
    for column, width in enumerate(WIDTHS):
        for metric in range(2):
            ax = axes[metric, column]
            for arm, (label, color, marker, line) in STYLES.items():
                heights = [values[width, arm, size][metric] for size in SIZES]
                ax.plot(SIZES, heights, label=label, color=color, marker=marker, linestyle=line, linewidth=1.5,
                        markersize=6, markerfacecolor='white', markeredgewidth=1.4, clip_on=False, zorder=3)
            ax.axhline(values[width, ORACLE, 0][metric], label='Oracle (true axes)', color='black',
                       linestyle=(0, (8, 3)), linewidth=1.3)
            if metric:
                ax.axhline(ALPHA, label=f'Nominal alpha = {ALPHA}', color='#999999', linestyle='-', linewidth=3,
                           alpha=.6, zorder=1)
            ax.set_xscale('log', base=2)
            ax.set_xticks(SIZES)
            ax.set_xticklabels([f'{size:,}' for size in SIZES])
            ax.minorticks_off()
            ax.grid(axis='y', color='#DDDDDD', linewidth=.6)
            ax.set_axisbelow(True)
            ax.spines[['top', 'right']].set_visible(False)
        axes[0, column].set_title(f'Context width p = {width}', fontsize=11)
        axes[1, column].set_xlabel('TRAIN size (rows, log2 scale)')
    axes[0, 0].set_ylabel('Capped loss (trading days)')
    axes[1, 0].set_ylabel('Observed HOLD risk (fraction)')
    axes[1, 0].set_ylim(bottom=0)
    handles, labels = axes[1, 0].get_legend_handles_labels()
    figure.legend(handles, labels, loc='lower center', bbox_to_anchor=(.5, .055), ncol=3, frameon=False,
                  fontsize=9, handlelength=3.6)
    figure.suptitle('C2B strong world 0: sample-efficiency screen (FLIP_LR_CUSUM)', fontsize=12, y=.97)
    figure.text(.5, .02, 'One world and one training seed. Arms share a nominal alpha, not an attained risk.',
                ha='center', fontsize=8.5)
    return figure


def save_figure(figure, targets):
    """Render every format in memory, then create the files without overwriting anything."""
    rendered = []
    for target in targets:
        buffer = io.BytesIO()
        figure.savefig(buffer, format=target.suffix[1:], dpi=300)
        rendered.append(buffer.getvalue())
    created = []
    try:
        for target, data in zip(targets, rendered):
            with open(target, 'xb') as handle:
                created.append(target)
                handle.write(data)
    except OSError:
        for target in created:
            target.unlink()
        raise


def parser():
    """Command line of the figure."""
    p = argparse.ArgumentParser(description='C2B strong world 0 sample-efficiency figure (PNG and PDF)')
    p.add_argument('--c2a-p8', type=Path, required=True, help='C2A_STRONG_P8_WORLD0.csv')
    p.add_argument('--c2b-p8', type=Path, nargs=2, required=True, metavar='CSV', help='both C2B_STRONG_P8_*.csv')
    p.add_argument('--c2b-p32', type=Path, required=True, help='C2B_STRONG_P32_WORLD0.csv')
    p.add_argument('--output-prefix', required=True, help='new path prefix; .png and .pdf are appended')
    return p


def main(argv=None):
    """Validate the CSVs and write one PNG and one PDF."""
    p = parser()
    a = p.parse_args(argv)
    sources = [(a.c2a_p8, 8), *((path, 8) for path in a.c2b_p8), (a.c2b_p32, 32)]
    targets = [Path(f'{a.output_prefix}{suffix}') for suffix in ('.png', '.pdf')]
    if len({path.resolve() for path, _ in sources}) != len(sources):
        p.error('the four CSV paths must be distinct')
    if a.output_prefix.endswith(('/', '\\')) or not targets[0].parent.is_dir():
        p.error('the output prefix needs a file name in an existing directory')
    existing = [str(target) for target in targets if target.exists() or target.is_symlink()]
    if existing:
        p.error(f'output already exists: {", ".join(existing)}')
    try:
        values = merge_sources([load_source(path, width) for path, width in sources])
        check_coverage(values)
        save_figure(draw(values), targets)
    except (OSError, ValueError) as error:
        p.error(str(error))
    return 0


if __name__ == '__main__':
    sys.exit(main())
