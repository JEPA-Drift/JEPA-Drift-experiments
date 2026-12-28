"""Render the R29-L11 manuscript figures from accepted synthetic aggregates, as published."""
import argparse
import hashlib
import json
from collections import Counter
from csv import DictReader
from math import isnan
from pathlib import Path

import matplotlib
from matplotlib.figure import Figure
from matplotlib.lines import Line2D


MATCHED, KERNEL = 'dec28_l4_r29_l02', 'dec28_l4_f28_l09'
CENTER, WORLDS = 'dec28_l4_f28_l02', 'dec28_l4_r29_l07'
X2 = 'PRIVATE_SCALE_X2'
PLUS = {'alpha': '0.050000000000000003', 'endpoint': 'ORIENTATION_PLUS'}
MATCHED_PINS = {
    'schema': 'R29_L02_TANGENT_POWER_V1',
    'plan': 'FINAL',
    'lock_sha256': '267eda80e4b11014f0bfff27d014b73f415f24e4ed036c4dfe60312621ba6369',
    'code_commit': '124bb8e5f8ebe2630d23ac30bf02af98089d81e7',
    'cal_sha256': 'cdbdcb858884c24248af24914c0e12839a5c4bfb0f3ac32b8fec07f807f032e2',
}
MATCHED_HOLD = 'f9e3e4fd5d5b1b64ae9c56fa7ce70915f3af76151f6a43eb8f26433b750e3c23'
MATCHED_ALT = 'c97be8910ecb0cf44d033ebe618136974afb9a3e537e78db0bbf9df9d2923c5c'
KERNEL_PINS = {
    'schema': 'F28_L09_OUTCOMES_V1',
    'design_sha256': 'e6a909ab31b7aa35adcce11cbfdaed440d0c66a31e7a896113fa89f1b752f568',
    'cal_sha256': '870d625aab493f2099d1aeaeb6088066096415153b2e6feaa1d51278606e9be5',
    'hold_sha256': '6304d3493df7f9c9064ad4c2a48e5273c025489a9160d6e03012b806f2462cc9',
}
KERNEL_ALT = '432ec7871d9456912e856b58dd58c412d21180d248903eef6b300d7b99ef6531'
CENTER_DECISION = '53e008f87002885ced5a69a781b493ac99837fe191b6d79788c1a6ff1512f09a'
CENTER_PINS = {
    'schema': 'F28_L02_DECISION_V1',
    'lock_sha256': '4999106a49882dd0e6c28e8bb1792dc86a9b3f0f0549840f589b1686ee0be116',
    'seal_sha256': 'e5ebe064db6480522a943cb21542244c976e84d5c75c13f72e26280a5a93699b',
    'decision_sha256': '8517b89c0e7ab38a0f5beca459f0033eb73a9965d380bf6cae85af5d7d124d04',
    'hold_csv_sha256': '63439a059c7efeff8a954fb595203807027311a04593580dac59d253e9c5f775',
    'endpoint': 'ORIENTATION_PLUS',
    'policy': 'COMPOSITE',
    'reference_arm': 'RAW',
}
WORLD_PINS = {
    'schema': 'R29_L07_NEW_WORLDS_V1',
    'plan': 'FINAL',
    'lock_sha256': '218231d811fbf9d9cc1dcf9388f91d9f90759ec78b277f4d1dded63458da368d',
}
WORLD_LINKS = ('fit_sha256', 'code_commit', 'cal_sha256')
STAGED = {'RUN.json': None, 'HOLD.json': 'RUN.json', 'HOLD.csv': 'HOLD.json',
          'ALT.json': 'RUN.json', 'ALT.csv': 'ALT.json'}

KINDS = {'RAW': ('s', 'Raw map'), 'ODD': ('o', 'Odd map'), 'TANGENT': ('^', 'Tangent map')}
VIEWS = {
    'JEPA': ('J', '#111111', 'JEPA8'),
    'RECONSTRUCTION': ('R', '#1f5fa8', 'Reconstruction8'),
    'SHUFFLED_JEPA': ('S', '#c8741a', 'Shuffled-target JEPA8'),
    'PCA': ('P', '#8f8f8f', 'PCA8'),
}
ARMS = {f'{kind}_{view}8' for view in VIEWS for kind in KINDS} - {'ODD_PCA8', 'TANGENT_PCA8'} | {'RAW_PCA4'}
CENTERS = {
    'ODD_FIT128': 'FIT128',
    'ODD_FIT128_RECENTERED': 'FIT128 rec.',
    'ODD_FIT1024': 'FIT1024',
    'ODD_FIT1024_RECENTERED': 'FIT1024 rec.',
}
SHAPES = {'CLEAN': ('v', 'CLEAN'), X2: ('P', 'X2')}
STATES = {'MET': ('#b5b5b5', 'met'), 'INCONCLUSIVE': ('white', 'inconcl.'), 'NOT_MET': ('#111111', 'not met')}
VERDICTS = {'CRITERION_NOT_MET': 'FAILED', 'INCONCLUSIVE': 'INCONCLUSIVE'}
GUIDE = {'color': '#777777', 'linewidth': .8, 'zorder': 1}


class Inputs:
    """Read aggregates and keep the SHA-256 lineage of each file."""

    def __init__(self, results):
        self.results = results
        self.lineage = {}

    def read(self, name, published=None, root=False):
        """Refuse a file whose SHA-256 is not the published one. Only a root receipt may have none."""
        data = (self.results / name).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != published and not root:
            raise ValueError(f'{name} has SHA-256 {digest}, its receipt publishes {published}')
        self.lineage[name] = {'sha256': digest, 'published_sha256': published}
        text = data.decode()
        return json.loads(text) if name.endswith('.json') else list(DictReader(text.splitlines()))


def require(rows, pins):
    for key, value in pins.items():
        found = {row[key] for row in rows}
        if found != {value}:
            raise ValueError(f'{key} is {found}, expected {value!r}')


def staged(inputs, folder, pins, world, links=()):
    """Verify every file present in a staged run. RUN.json publishes the stage JSONs and each of them its CSV.

    Return the run, the rows of each stage and the missing files. A file without its receipt is refused.
    """
    present = {name for name in STAGED if (inputs.results / folder / name).is_file()}
    for name, receipt in STAGED.items():
        if name in present and receipt not in {None, *present}:
            raise ValueError(f'{folder}/{name} cannot be verified without {receipt}')
    missing = [f'{folder}/{name}' for name in STAGED if name not in present]
    if 'RUN.json' not in present:
        return None, {}, missing
    run, tables = inputs.read(f'{folder}/RUN.json', root=True), {}
    require([run], {**pins, 'stage': 'RUN'})
    pins = {**pins, **{name: run[name] for name in links}}
    for stage in ('HOLD', 'ALT'):
        if stage == 'ALT':
            pins['hold_sha256'] = run['hold_sha256']
        if f'{stage}.json' not in present:
            continue
        receipt = inputs.read(f'{folder}/{stage}.json', run[f'{stage.lower()}_sha256'])
        require([receipt], {**pins, 'stage': stage})
        require([receipt['cohort']], {'role': stage, 'world_id': world})
        if f'{stage}.csv' in present:
            tables[stage] = inputs.read(f'{folder}/{stage}.csv', receipt['csv_sha256'])
            require(tables[stage], {**PLUS, 'role': stage, **{name: str(value) for name, value in pins.items()}})
    return run, tables, missing


def pick(rows, **where):
    found = [row for row in rows if all(row[key] == value for key, value in where.items())]
    if len(found) != 1:
        raise ValueError(f'{len(found)} rows for {where}')
    return found[0]


def bar(ax, row, y, prefix='', scale=1):
    """Draw a published interval. A degenerate one has no bar."""
    lo, hi = (scale * float(row[f'{prefix}{end}']) for end in ('lo95', 'hi95'))
    if lo < hi:
        ax.plot([lo, hi], [y, y], color='#444444', linewidth=1.1, zorder=2)


def estimate(row, scale=1, digits=1):
    delta, lo, hi = (scale * float(row[key]) for key in ('delta', 'lo95', 'hi95'))
    if isnan(delta):
        return 'no estimate'
    interval = f'[{lo:+.{digits}f}, {hi:+.{digits}f}]' if lo < hi else '(no interval)'
    return f'{delta:+.{digits}f} {interval}'.replace('-', '−')


def key(marker, face, label, edge='#111111'):
    return Line2D([], [], linestyle='none', marker=marker, markerfacecolor=face, markeredgecolor=edge,
                  markersize=5, label=label)


def matched_controls(inputs):
    """Figure 1: W101 observed risk against useful loss for the 11 prespecified arms."""
    run, tables, missing = staged(inputs, MATCHED, MATCHED_PINS, 101)
    if missing:
        raise ValueError(f'missing {", ".join(missing)}')
    require([run], {'hold_sha256': MATCHED_HOLD, 'alt_sha256': MATCHED_ALT, 'status': 'COMPLETE'})
    hold, alt = tables['HOLD'], tables['ALT']
    figure = Figure(figsize=(7.2, 4.5))
    axes = figure.subplots(1, 2, sharex=True, sharey=True)
    figure.subplots_adjust(left=.08, right=.985, top=.92, bottom=.36, wspace=.07)
    for ax, (condition, (_, name)) in zip(axes, SHAPES.items(), strict=True):
        arms = [row for row in alt if row['record'] == 'ARM' and row['condition'] == condition]
        if len(arms) != len(ARMS) or {row['arm'] for row in arms} != ARMS:
            raise ValueError(f'{condition} has arms {sorted(row["arm"] for row in arms)}')
        require(arms, {'n_base': '128', 'status': 'COMPLETE'})
        points = {}
        for row in arms:
            null = pick(hold, record='ARM', condition=condition, arm=row['arm'])
            require([null], {'risk_n_base': '1024', 'risk_status': 'COMPLETE'})
            point = 100 * int(null['risk_n_alarm_base']) / 1024, float(row['useful_loss'])
            points.setdefault(point, []).append(row)
        ax.axvline(5, linestyle='--', **GUIDE)
        ax.axhline(125, linestyle=':', **GUIDE)
        for (x, y), members in points.items():
            for nested, row in enumerate(members):
                color = VIEWS[row['view']][1]
                marker = 'D' if row['width'] == '4' else KINDS[row['kind']][0]
                ax.scatter(x, y, s=(5.5 + 3.5 * nested) ** 2, marker=marker, edgecolor=color, linewidth=1.3,
                           facecolor='none' if row['kind'] == 'RAW' else color, zorder=3)
            unmatched = members[0]['width'] == '4'
            below = unmatched or members[0]['kind'] == 'TANGENT'
            label = 'PCA4, dimension-unmatched' if unmatched else ', '.join(VIEWS[r['view']][0] for r in members)
            offset = 4 + 2 * len(members)
            ax.annotate(label, (x, y), xytext=(0, -offset if below else offset), textcoords='offset points',
                        ha='center', va='top' if below else 'bottom', fontsize=6.8)
        ax.text(.03, .05, '↙ lower risk and lower loss are better', transform=ax.transAxes, fontsize=6.5)
        ax.text(.985, 126, '125-tick cap', transform=ax.get_yaxis_transform(), ha='right', va='bottom', fontsize=6.5)
        ax.set_title(f'{name} condition', loc='left')
        ax.set_xlabel('Observed false-alarm risk (% of 1,024 HOLD bases)')
    axes[0].set(xlim=(-.6, 9), ylim=(32, 138), ylabel='Mean useful loss (ticks, 128 ALT bases)')
    maps = [key(marker, 'none' if kind == 'RAW' else '#111111', label) for kind, (marker, label) in KINDS.items()]
    maps += [key('D', 'none', 'PCA4 raw map, 4 dimensions', VIEWS['PCA'][1]),
             Line2D([], [], linestyle='--', label='Nominal 5%', **GUIDE)]
    views = [Line2D([], [], color=color, linewidth=4, label=f'{letter}: {label}')
             for letter, color, label in VIEWS.values()]
    figure.legend(handles=maps, loc='lower center', bbox_to_anchor=(.5, .195), ncol=5, frameon=False)
    figure.legend(handles=views, loc='lower center', bbox_to_anchor=(.5, .14), ncol=4, frameon=False)
    figure.text(.02, .02, (
        'R29-L02, world 101, one initialization. Positive orientation, one threshold per arm for both conditions.\n'
        'ALT is a mean shift at ticks 126–189. HOLD is the null over 375 ticks. Nested squares mark coincident arms.\n'
        'Observed risks differ between arms, and equal population risk is not established. All data are synthetic.'
    ), fontsize=6.3)
    return figure


def historical_adverse(inputs):
    """Figure 2: the F28-L09 detector readings and the F28-L02 center-promotion outcomes."""
    receipt = inputs.read(f'{KERNEL}/ALT.json', root=True)
    require([receipt], {**KERNEL_PINS, 'csv_sha256': KERNEL_ALT})
    rows = inputs.read(f'{KERNEL}/ALT.csv', KERNEL_ALT)
    require(rows, {**KERNEL_PINS, 'world_id': '101', 'alpha': PLUS['alpha'], 'loss_cap': '125', 'n_base': '128'})
    decisions = inputs.read(f'{CENTER}/ALT_DECISION.csv', CENTER_DECISION)
    require(decisions, CENTER_PINS)
    verdicts = dict({((row['view'], row['arm']), row['verdict']) for row in decisions})
    pairs = {(row['view'], row['arm'], row['verdict']) for row in decisions}
    if len(decisions) != 192 or len(pairs) != 16 or set(Counter(verdicts.values()).values()) != {8}:
        raise ValueError(f'{len(decisions)} decision rows give {Counter(verdicts.values())}')

    figure = Figure(figsize=(7.2, 8.6))
    (loss, risk), bottom = figure.subplots(2, 2, gridspec_kw={'height_ratios': (1, 3)})
    figure.subplots_adjust(left=.25, right=.805, top=.91, bottom=.165, wspace=.34, hspace=.32)
    ticks = {}
    for start, (detector, name) in zip((0, 3), (('DIAGONAL_LR_JS', 'Page'), ('C08_AUTHOR_MAXIMUM', 'C08')), strict=True):
        cell = {'endpoint': 'BASE_ANY', 'endpoint_rank': 'PRIMARY_HISTORICAL', 'target': 'MEAN', 'condition': X2,
                'detector': detector}
        for y, kind in enumerate(('RAW', 'ODD'), start):
            row = pick(rows, record='ARM', arm=f'{kind}_JEPA8', **cell)
            alarms, n = int(row['risk_n_alarm_base']), int(row['risk_n_base'])
            style = {'marker': KINDS[kind][0], 'markerfacecolor': 'white' if kind == 'RAW' else '#111111',
                     'markeredgecolor': '#111111', 'markersize': 5.5, 'zorder': 3}
            bar(loss, row, y, 'useful_loss_')
            loss.plot(float(row['useful_loss']), y, **style)
            risk.plot(100 * alarms / n, y, **style)
            risk.text(100 * alarms / n + .4, y, f'{alarms}/{n:,}', va='center', fontsize=6.5)
            ticks[y] = f'{name}, {kind.lower()} JEPA8'
        contrast = pick(rows, record='CONTRAST', arm='ODD_JEPA8', reference_arm='RAW_JEPA8', question='REPAIR',
                        metric='USEFUL_LOSS', **cell)
        loss.text(.02, start + 1.75, f'Odd − raw {estimate(contrast)}', transform=loss.get_yaxis_transform(),
                  va='center', fontsize=6.5)
    loss.axvline(125, linestyle=':', **GUIDE)
    risk.axvline(5, linestyle='--', **GUIDE)
    loss.set(xlim=(50, 130), ylim=(5.3, -.7), xlabel='Mean useful loss (ticks, cap 125)')
    risk.set(xlim=(0, 8.5), ylim=(5.3, -.7), yticks=[], xlabel='Observed HOLD risk (%)')
    loss.set_yticks(list(ticks), list(ticks.values()))
    loss.set_title('a  Useful loss', loc='left')
    risk.set_title('b  Attained risk', loc='left')
    risk.legend(handles=[key('s', 'white', 'Raw'), key('o', '#111111', 'Odd, privileged\nknown-zero center'),
                         Line2D([], [], linestyle='--', label='Nominal 5%', **GUIDE)],
                loc='upper left', bbox_to_anchor=(1.02, 1.05), frameon=False, fontsize=6.5)

    slots = [(4.5 * group + place, view, arm) for group, view in enumerate(VIEWS) for place, arm in enumerate(CENTERS)]
    for ax, panel, letter in zip(bottom, 'AB', 'cd', strict=True):
        side = ax.get_yaxis_transform()
        ax.axvline(0, linestyle='-', **GUIDE)
        ax.axvline(1, linestyle='--', **GUIDE)
        for y, view, arm in slots:
            for shift, condition in ((-.2, 'CLEAN'), (.2, X2)):
                row = pick(decisions, view=view, arm=arm, panel=panel, condition=condition, metric='ALARM')
                require([row], {'allowance': '0.01', 'n_pairs': '1024', 'requirement': 'HI95_AT_MOST_ALLOWANCE'})
                bar(ax, row, y + shift, scale=100)
                ax.plot(100 * float(row['delta']), y + shift, marker=SHAPES[condition][0], markersize=4.8,
                        markerfacecolor=STATES[row['state']][0], markeredgecolor='#111111', markeredgewidth=.8, zorder=3)
            recall = pick(decisions, view=view, arm=arm, panel=panel, condition=X2, metric='USEFUL')
            require([recall], {'requirement': 'LO95_ABOVE_ZERO', 'n_pairs': '128'})
            ax.text(1.03, y, STATES[recall['state']][1], transform=side, va='center', fontsize=6.3)
            if panel == 'B':
                ax.text(1.3, y, VERDICTS[verdicts[view, arm]], transform=side, va='center', fontsize=6.3, weight='bold')
        ax.text(1.03, -.85, 'X2 recall', transform=side, va='bottom', fontsize=6.3)
        ax.set(xlim=(-4.2, 7.8), ylim=(17.2, -.7), yticks=[], xlabel='HOLD risk difference (points)')
        ax.set_title(f'{letter}  FIT panel {panel}', loc='left')
    bottom[1].text(1.3, -.85, 'Verdict,\nboth panels', transform=bottom[1].get_yaxis_transform(), va='bottom', fontsize=6.3)
    names = {view: label.replace('-target', '') for view, (_, _, label) in VIEWS.items()}
    bottom[0].set_yticks([y for y, _, _ in slots], [f'{names[view]}, {CENTERS[arm]}' for _, view, arm in slots])

    for ax, text in (
        (loss, 'F28-L09: W101 X2 mean shift, historical base-any endpoint (alarm on either sign)'),
        (bottom[0], 'F28-L02: W101 center promotion, estimated-center odd minus raw, positive orientation'),
    ):
        figure.text(.02, ax.get_position().y1 + .035, text, fontsize=7.8, weight='bold')
    states = [key('o', face, f'Risk requirement {label}')
              for face, label in (('#b5b5b5', 'met'), ('white', 'inconclusive'), ('#111111', 'not met'))]
    figure.legend(handles=[key(marker, 'white', name) for marker, name in SHAPES.values()] + states
                  + [Line2D([], [], linestyle='--', label='Allowance, +1 point (c, d)', **GUIDE)],
                  loc='lower center', bbox_to_anchor=(.5, .068), ncol=3, frameon=False)
    figure.text(.02, .012, (
        'a, b: 128 ALT bases with both signs averaged, and 1,024 HOLD bases. Loss intervals are pointwise 95%.\n'
        'c, d: 1,024 paired HOLD bases per panel and condition, composite cut. X2 recall uses 128 paired ALT bases.\n'
        'c, d: centers are FIT estimates, rec. adds latent recentering. The risk rule needs an upper limit within +1 point.\n'
        'Verdicts are as published. A point without a bar has no published interval. All data are synthetic.'
    ), fontsize=6.3)
    return figure


def new_worlds(inputs):
    """Figure 3: tangent minus odd JEPA8 in W151 and W152, or the reason it is absent."""
    runs, reasons = {}, []
    for world in (151, 152):
        pins = {**WORLD_PINS, 'world_id': world, 'init_id': 0}
        run, tables, missing = staged(inputs, f'{WORLDS}/w{world}', pins, world, WORLD_LINKS)
        runs[world] = run, tables
        if missing:
            reasons.append('MISSING ' + ', '.join(missing))
        if run:
            require([run], {'world_level_interval': None})
            if run['status'] != 'COMPLETE':
                reasons.append(f'W{world} STATUS {run["status"]}')
    if reasons:
        return '; '.join(reasons)
    figure = Figure(figsize=(7.2, 3.8))
    loss, risk = figure.subplots(1, 2)
    figure.subplots_adjust(left=.12, right=.985, top=.92, bottom=.35, wspace=.08)
    loss.axvline(0, linestyle='-', **GUIDE)
    risk.axvline(5, linestyle='--', **GUIDE)
    ticks = {}
    for start, world in ((0, 151), (2.6, 152)):
        run, tables = runs[world]
        hold, alt = tables['HOLD'], tables['ALT']
        for y, condition, role in ((start, X2, 'PRIMARY'), (start + 1, 'CLEAN', 'COMPANION')):
            pair = {'record': 'CONTRAST', 'arm': 'TANGENT_JEPA8', 'reference_arm': 'ODD_JEPA8', 'condition': condition}
            contrast = pick(alt, metric='USEFUL_LOSS', reading_role=role, **pair)
            result = pick(run['primary'], condition=condition, reading_role=role)['result']
            marker, name = SHAPES[condition]
            bar(loss, contrast, y)
            loss.plot(float(contrast['delta']), y, marker=marker, markersize=6.5, markeredgecolor='#111111',
                      markerfacecolor='#111111' if role == 'PRIMARY' else 'white', zorder=3)
            loss.text(.02, y + .42, f'{estimate(contrast)}, n = {contrast["n_pairs"]}: {result.replace("_", " ").lower()}',
                      transform=loss.get_yaxis_transform(), va='center', fontsize=6.5,
                      bbox={'facecolor': 'white', 'edgecolor': 'none', 'pad': 1})
            counts = []
            for shift, kind in ((-.13, 'TANGENT'), (.13, 'ODD')):
                null = pick(hold, record='ARM', arm=f'{kind}_JEPA8', condition=condition)
                alarms, n = int(null['risk_n_alarm_base']), int(null['risk_n_base'])
                risk.plot(100 * alarms / n, y + shift, marker=KINDS[kind][0], markersize=5.5, color='#111111', zorder=3)
                counts.append(str(alarms))
            paired = pick(hold, metric='ALARM', **pair)
            risk.text(.02, y + .42, f'{" / ".join(counts)} of {n:,}; Δ {estimate(paired, 100, 2)} points',
                      transform=risk.get_yaxis_transform(), va='center', fontsize=6.5)
            ticks[y] = f'W{world} {name}\n{role.lower()}'
    loss.set(ylim=(4.3, -.5), xlabel='Tangent − odd useful loss (ticks)\nnegative favors tangent, positive favors odd')
    risk.set(ylim=(4.3, -.5), yticks=[], xlabel='Observed HOLD risk (%)\ntext: tangent / odd alarms and paired difference')
    risk.set_xlim(left=0)
    loss.set_yticks(list(ticks), list(ticks.values()))
    loss.set_title('a  Paired useful-loss contrast', loc='left')
    risk.set_title('b  Paired HOLD risks', loc='left')
    figure.legend(handles=[key('^', '#111111', 'Tangent JEPA8'), key('o', '#111111', 'Odd JEPA8'),
                           Line2D([], [], linestyle='--', label='Nominal 5%', **GUIDE)],
                  loc='lower center', bbox_to_anchor=(.5, .13), ncol=3, frameon=False)
    figure.text(.02, .02, (
        'R29-L07, one initialization per world, positive orientation, cap 125 ticks. Intervals are paired pointwise 95%\n'
        'over bases within one world. Worlds are not pooled and no world-level interval is given. A point without a bar\n'
        'has no published interval. Equal population risk is not established. All data are synthetic.'
    ), fontsize=6.3)
    return figure


FIGURES = {
    'fig1_w101_matched_controls': matched_controls,
    'fig2_historical_adverse': historical_adverse,
    'fig3_new_worlds': new_worlds,
}


def render(results, output):
    matplotlib.rcParams.update({'font.size': 7.5, 'axes.titlesize': 8, 'axes.spines.top': False,
                                'axes.spines.right': False, 'legend.fontsize': 7, 'pdf.fonttype': 42})
    drawn = {}
    for name, draw in FIGURES.items():
        inputs = Inputs(results)
        drawn[name] = draw(inputs), inputs.lineage
    output.mkdir(parents=True)
    entries = {}
    for name, (figure, lineage) in drawn.items():
        entry = entries[name] = {'status': 'RENDERED', 'inputs': lineage}
        if isinstance(figure, str):
            entry.update(status='NOT_RENDERED', reason=figure)
        else:
            entry['outputs'] = {}
            for extension, metadata in (('png', None), ('pdf', {'CreationDate': None})):
                path = output / f'{name}.{extension}'
                figure.savefig(path, dpi=300, metadata=metadata)
                entry['outputs'][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        print(name, entry['status'], entry.get('reason', ''))
    manifest = {
        'schema': 'R29_L11_FIGURES_V1',
        'evidence': 'SYNTHETIC',
        'renderer_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'matplotlib': matplotlib.__version__,
        'figures': entries,
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path, help='repository results directory')
    parser.add_argument('output', type=Path, help='new directory for PNG, PDF and manifest.json')
    args = parser.parse_args()
    render(args.results, args.output)
