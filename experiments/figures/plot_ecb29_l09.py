"""Render the ECB29-L09 compact evidence figure and its table from the pinned L03 and L04 aggregates."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import matplotlib
import pandas as pd
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure

from jepadrift import pipelines


HOLD_SHA256 = '5de6b822c86e10255ab03570c740cae3b02036c3ef16dcb6e7ef828478cbfbf3'
SENSITIVITY_SHA256 = '94f1d28ccb458e1a92aa29be295d1e0ff234ca37943c946b7b6e2ad61c3f8481'
SEAL_SHA256 = 'a248d447acc0e0cca2bfd867c5755dc68e7460509cfd33d1286addf9b88a5ac7'
HOLD_PINS = {'schema': 'ECB29_L4_HOLD_REPLAY_AGGREGATE_V1', 'task': 'ECB29-L03',
             'status': 'COMPLETE_RETROSPECTIVE_HOLD', 'seal_sha256': SEAL_SHA256}
SENSITIVITY_PINS = {'stage': 'run', 'plan': 'PRODUCTION', 'reproduction': 'REPRODUCED',
                    'l03_seal_sha256': SEAL_SHA256}
EPOCHS, SESSIONS, SETTINGS = 2, 116, 8
NONE = 'NOT_APPLICABLE'

ARMS = {
    'JEPA-0-ODD': ('JEPA', '0', 'odd'),
    'JEPA-0-TANGENT': ('JEPA', '0', 'tangent'),
    'JEPA-1-ODD': ('JEPA', '1', 'odd'),
    'JEPA-1-TANGENT': ('JEPA', '1', 'tangent'),
    'RECONSTRUCTION-0-ODD': ('Reconstruction', '0', 'odd'),
    'RECONSTRUCTION-1-ODD': ('Reconstruction', '1', 'odd'),
    'SHUFFLED_JEPA-0-ODD': ('Column-shuffled JEPA', '0', 'odd'),
    'SHUFFLED_JEPA-1-ODD': ('Column-shuffled JEPA', '1', 'odd'),
    'FROZEN_RANDOM-0-ODD': ('Frozen random', '0', 'odd'),
    'FROZEN_RANDOM-1-ODD': ('Frozen random', '1', 'odd'),
    'PCA8_DIAGONAL': ('PCA8', NONE, 'diagonal'),
    'PCA20_DIAGONAL': ('PCA20', NONE, 'diagonal'),
}
GROUP_STARTS = (4, 6, 8, 10)
TARGETS = {'PC1': 'PC1', 'PC8': 'PC8', 'PC12': 'PC12', 'PC20': 'PC20',
           'RAW_COORDINATE': 'Raw\ncoord.', 'DENSE': 'Dense'}
CELLS = [(background, target) for background in ('B1', 'B2') for target in TARGETS]
READINGS = [('HOLD_NATIVE', NONE)] + [(f'SENSITIVITY_{background}', target) for background, target in CELLS]
DESIGN = ('target', 'information_nats', 'duration', 'sign', 'background')
OUTCOMES = {'useful', 'prealarm', 'late', 'miss'}

WIDTH, HEIGHT = 7.2, 4.1
PANELS = {
    'SENSITIVITY_B1': (1.70, 2.10, 'a  Background B1', 'Useful detections out of 8, by target'),
    'SENSITIVITY_B2': (3.90, 2.10, 'b  Background B2', 'Useful detections out of 8, by target'),
    'HOLD_NATIVE': (6.28, .80, 'c  Native HOLD', 'Alarm epochs of 2'),
}
NOTE = (
    'Panels a and b show useful detections among eight registered settings per target and background. Panel c shows\n'
    'the number of epochs with an alarm among two chronological HOLD epochs of 116 scored sessions each, under the\n'
    'historical max-of-three CAL threshold. Settings within a background share market history. The native null\n'
    'status is unresolved. Init denotes initialization and Raw coord. denotes raw coordinate. Source: ECB statistics.'
)


def read_pinned(path, published):
    """Refuse an aggregate before parsing it unless its SHA-256 is the published one."""
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != published:
        raise ValueError(f'{path.name} has SHA-256 {digest}, expected {published}')
    return json.loads(data)


def require(record, name, pins):
    for key, value in pins.items():
        if record.get(key) != value:
            raise ValueError(f'{name} {key} is {record.get(key)!r}, expected {value!r}')


def tabulate(hold, sensitivity):
    """Count HOLD alarms and useful settings for every displayed cell, zeros included."""
    rows, designs = [], set()
    for arm, (treatment, initialization, geometry) in ARMS.items():
        replay, scored = hold['arms'][arm], sensitivity['arms'][arm]
        require(replay, f'L03 {arm}', {'status': 'SCORED'})
        require(scored, f'L04 {arm}', {'status': 'SCORED'})
        epochs, variants = replay['epochs'], scored['variants']
        if [epoch['scored_sessions'] for epoch in epochs] != [SESSIONS] * EPOCHS:
            raise ValueError(f'L03 {arm} does not have {EPOCHS} epochs of {SESSIONS} scored sessions')
        if not {epoch['outcome'] for epoch in epochs} <= {'ALARM', 'NO_ALARM'}:
            raise ValueError(f'L03 {arm} has an unregistered outcome')
        if not {variant['outcome'] for variant in variants} <= OUTCOMES:
            raise ValueError(f'L04 {arm} has an unregistered outcome')
        design = frozenset(tuple(variant[field] for field in DESIGN) for variant in variants)
        settings = Counter((variant['background'], variant['target']) for variant in variants)
        if len(design) != len(variants) or dict(settings) != dict.fromkeys(CELLS, SETTINGS):
            raise ValueError(f'L04 {arm} does not have {SETTINGS} distinct settings in each of {len(CELLS)} cells')
        designs.add(design)
        alarms = sum(epoch['outcome'] == 'ALARM' for epoch in epochs)
        useful = Counter((variant['background'], variant['target']) for variant in variants
                         if variant['outcome'] == 'useful')
        counts = [(alarms, EPOCHS, 'epochs with alarm', HOLD_SHA256)]
        counts += [(useful[cell], SETTINGS, 'useful settings', SENSITIVITY_SHA256) for cell in CELLS]
        for (exposure, target), (count, total, unit, source) in zip(READINGS, counts, strict=True):
            rows.append({'arm': arm, 'treatment': treatment, 'initialization': initialization, 'geometry': geometry,
                         'exposure': exposure, 'target': target, 'count': count, 'total': total, 'unit': unit,
                         'input_sha256': source})
    if len(designs) != 1:
        raise ValueError('L04 arms do not share one registered design')
    return rows


def check(table, rows, hold, sensitivity):
    """Reconcile the table read back from disk with the fixed scope and the approved aggregates."""
    if table.to_dict('records') != rows:
        raise ValueError('the written table does not round-trip')
    scope = [(arm, *reading) for arm in ARMS for reading in READINGS]
    if list(zip(table['arm'], table['exposure'], table['target'], strict=True)) != scope:
        raise ValueError('the table does not cover every displayed arm, exposure and target once')
    for arm, part in table.groupby('arm'):
        native = part['exposure'] == 'HOLD_NATIVE'
        alarms = [epoch['outcome'] for epoch in hold['arms'][arm]['epochs']].count('ALARM')
        useful = [variant['outcome'] for variant in sensitivity['arms'][arm]['variants']].count('useful')
        if (part.loc[native, 'count'].sum(), part.loc[~native, 'count'].sum()) != (alarms, useful):
            raise ValueError(f'{arm} totals disagree with the aggregates')


def draw(table):
    """Draw two useful-count matrices on one 0-8 scale and an uncolored HOLD column."""
    figure = Figure(figsize=(WIDTH, HEIGHT))
    for exposure, (x, width, title, subtitle) in PANELS.items():
        native = exposure == 'HOLD_NATIVE'
        targets = [NONE] if native else list(TARGETS)
        cells = table[table['exposure'] == exposure].pivot(index='arm', columns='target', values='count')
        counts = cells.loc[list(ARMS), targets].to_numpy()
        ax = figure.add_axes((x / WIDTH, 1.32 / HEIGHT, width / WIDTH, 2.4 / HEIGHT))
        shades = ListedColormap(['white']) if native else matplotlib.colormaps['Blues'].resampled(SETTINGS + 1)
        mesh = ax.pcolormesh(counts, cmap=shades, vmin=-.5, vmax=SETTINGS + .5, edgecolors='#b5b5b5', linewidth=.5)
        mesh.set_clip_on(False)
        for y, line in enumerate(counts):
            for column, count in enumerate(line):
                ax.text(column + .5, y + .5, f'{count}/{EPOCHS}' if native else f'{count}', ha='center', va='center',
                        fontsize=7, color='white' if not native and count > 5 else '#111111')
        for start in GROUP_STARTS:
            ax.axhline(start, color='#111111', linewidth=.8)
        ax.set(xlim=(0, len(targets)), ylim=(len(ARMS), 0), xticks=[], yticks=[])
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0)
        ax.set_title(title, loc='left', pad=13)
        ax.annotate(subtitle, (0, 1), xycoords='axes fraction', xytext=(0, 3.5), textcoords='offset points',
                    fontsize=6.5)
        if not native:
            ax.set_xticks([column + .5 for column in range(len(targets))], list(TARGETS.values()), fontsize=6.5)
        if exposure == 'SENSITIVITY_B1':
            names = [f'{treatment}, {geometry}' if initialization == NONE else
                     f'{treatment}, init {initialization}, {geometry}'
                     for treatment, initialization, geometry in ARMS.values()]
            ax.set_yticks([y + .5 for y in range(len(ARMS))], names, fontsize=7)
            scale = figure.add_axes((x / WIDTH, .82 / HEIGHT, width / WIDTH, .09 / HEIGHT))
            bar = figure.colorbar(mesh, cax=scale, orientation='horizontal', ticks=range(SETTINGS + 1))
            bar.outline.set_linewidth(.5)
            scale.tick_params(length=0, labelsize=6.5)
            figure.text((x - .06) / WIDTH, .865 / HEIGHT, 'Useful detections', ha='right', va='center',
                        fontsize=6.5)
    figure.text(.02, .06 / HEIGHT, NOTE, fontsize=6.3)
    return figure


def render(hold_path, sensitivity_path, output):
    hold = read_pinned(hold_path, HOLD_SHA256)
    sensitivity = read_pinned(sensitivity_path, SENSITIVITY_SHA256)
    require(hold, 'L03', HOLD_PINS)
    require(sensitivity, 'L04', SENSITIVITY_PINS)
    rows = tabulate(hold, sensitivity)
    output.mkdir(parents=True)
    paths = {extension: output / f'ecb29_l09_evidence.{extension}' for extension in ('csv', 'pdf', 'png')}
    pipelines.save_fair_csv(pd.DataFrame(rows), paths['csv'])
    table = pd.read_csv(paths['csv'], float_precision='round_trip')
    check(table, rows, hold, sensitivity)
    matplotlib.rcdefaults()
    matplotlib.rcParams.update({'font.size': 7.5, 'axes.titlesize': 8, 'pdf.fonttype': 42})
    figure = draw(table)
    figure.savefig(paths['pdf'], metadata={'CreationDate': None})
    figure.savefig(paths['png'], dpi=300)
    read_pinned(hold_path, HOLD_SHA256)
    read_pinned(sensitivity_path, SENSITIVITY_SHA256)
    sources = {'experiments/figures/plot_ecb29_l09.py': Path(__file__),
               'jepadrift/pipelines.py': Path(pipelines.__file__)}
    manifest = {
        'schema': 'ECB29_L09_FIGURE_V1',
        'sources': {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in sources.items()},
        'inputs': {'L03 HOLD_REPLAY.json': HOLD_SHA256, 'L04 SENSITIVITY.json': SENSITIVITY_SHA256},
        'l03_seal_sha256': SEAL_SHA256,
        'outputs': {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths.values()},
        'coverage': {'arms': len(ARMS), 'targets': len(TARGETS), 'table_rows': len(table)},
        'versions': {'matplotlib': matplotlib.__version__, 'pandas': pd.__version__},
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(f'rendered {len(ARMS)} arms, {len(table)} table rows')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hold', type=Path, required=True, help='L03 HOLD_REPLAY.json')
    parser.add_argument('--sensitivity', type=Path, required=True, help='L04 SENSITIVITY.json')
    parser.add_argument('--output', type=Path, required=True, help='new directory for CSV, PDF, PNG and manifest.json')
    args = parser.parse_args()
    render(args.hold, args.sensitivity, args.output)
