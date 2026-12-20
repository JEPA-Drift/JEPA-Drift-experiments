import argparse
from csv import DictReader
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter


ARMS = {
    'STATIC_SIGN': ('Sign CUSUM', '#275d95'),
    'BET_FIXED_SOFT_0.3': ('Soft .30', '#148161'),
    'HMM_GAUSSIAN': ('Gaussian HMM score', '#b24729'),
    'HMM_CLIPPED': ('Clipped HMM score', '#765a9b'),
}
MARKS = {0.01: '^', .05: 'o', .10: 's'}


def plot(results, output):
    """Plot the strong TAIL-plus-rotation contrast at three predeclared CAL settings."""
    figure, grid = plt.subplots(2, 2, figsize=(9.2, 6.1), sharey=True)
    figure.subplots_adjust(top=.82, bottom=.22, hspace=.36, wspace=.23)
    for (title, law), axes in zip((('F3 switching covariance', 'f3'), ('F4 continuous Student t7', 't7')), grid, strict=True):
        with (results / f'r0_{law}_metrics.csv').open() as source:
            rows = [r for r in DictReader(source) if r['role'] == 'ALT' and r['case'] == 'COV_ROTATE'
                    and r['calibration'] == 'COMPOSITE_CAL' and r['support'] == 'TAIL'
                    and float(r['gaussian_j_proxy']) == .125 and r['arm'] in ARMS]
        for column, ax, risk in zip(range(2), axes, ('clean_risk', 'worst_nuisance'), strict=True):
            for arm, (_, color) in ARMS.items():
                series = {float(r['alpha']): (float(r[risk]), float(r['capped_loss'])) for r in rows if r['arm'] == arm}
                if set(series) != set(MARKS):
                    raise ValueError(f'{law} {arm} has CAL levels {sorted(series)}')
                xs, ys = zip(*(series[alpha] for alpha in MARKS), strict=True)
                ax.plot(xs, ys, color=color, linewidth=1.6)
                for alpha, marker in MARKS.items():
                    ax.scatter(*series[alpha], marker=marker, color=color, s=33, zorder=3)
            label = 'Clean HOLD risk' if column == 0 else 'Worst nuisance HOLD risk'
            ax.set_title(f'{title} · {label}', loc='left', fontsize=10)
            ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=1))
            ax.set_xlim(left=-.018 * ax.get_xlim()[1])
            ax.grid(alpha=.22)
            ax.spines[['right', 'top']].set_visible(False)
            if column == 0:
                ax.set_ylabel('Capped loss (trading days)')
    figure.suptitle('Location detection with covariance rotation', x=.125, ha='left', fontsize=15)
    figure.text(.125, .905, 'Strong TAIL shift (Gaussian J proxy .125), composite CAL', fontsize=10, color='#444444')
    model_handles = [Line2D([], [], color=color, lw=2, label=label) for label, color in ARMS.values()]
    level_handles = [Line2D([], [], marker=marker, linestyle='none', color='#444444', label=f'{alpha:.0%} CAL')
                     for alpha, marker in MARKS.items()]
    figure.legend(handles=model_handles, loc='lower center', bbox_to_anchor=(.5, .075), ncol=4, frameon=False)
    figure.legend(handles=level_handles, loc='lower center', bbox_to_anchor=(.5, .025), ncol=3, frameon=False)
    output.mkdir(parents=True, exist_ok=True)
    for extension in ('png', 'pdf'):
        figure.savefig(output / f'r0_attained_risk.{extension}', dpi=180)
    plt.close(figure)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=plot.__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    plot(args.results, args.output)
