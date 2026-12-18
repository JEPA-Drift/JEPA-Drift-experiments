from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from .fast_v2 import CAMPAIGN, NAMESPACE, OUTPUT
from .p3 import JEPA, LABEL, TEMP
from .sources import F2


METHODS = ('STATIC', 'EWMA', 'FACTOR_GARCH', 'RANDOM_WHITE_q', 'FULL_INPUT', TEMP, JEPA)
SCENARIOS = ('TAIL_125', 'DIFFUSE_125', 'TAIL_050')
TIME = 'TEMP_QML_TIME_MATCHED'


def _pct(value, signed=False):
    return '—' if pd.isna(value) else format(value * 100, '+.2f' if signed else '.2f') + (' pp' if signed else '%')


def _value(value, signed=False):
    return '—' if pd.isna(value) else format(value, '+.3f' if signed else '.3f')


def _plot(frame):
    selected = frame[(frame.generator == F2) & (frame.seed == 101) & (frame['mode'] == 'main') & (frame.status == 'COMPLETE')]
    if selected.empty:
        return
    colors = dict(zip(METHODS, plt.get_cmap('tab10').colors, strict=False))
    fig, grid = plt.subplots(2, 2, figsize=(12.7, 7.5))
    legend = {}
    for axis, field, title in zip(grid.flat, ('recall', 'capped_loss', 'fpr_375', 'qml'),
                                  ('Recall by scenario', 'Capped loss (days)', 'Full-horizon HOLD false alarms',
                                   'Normal HOLD covariance QML'), strict=True):
        location = field in ('recall', 'capped_loss')
        shown = selected[selected.scenario.isin(SCENARIOS) if location else selected.scenario.eq('HOLD')]
        if location:
            axis.set_xticks(range(len(SCENARIOS)), ['TAIL 0.125', 'DIFFUSE 0.125', 'TAIL 0.05'])
        else:
            axis.set_xticks(range(len(METHODS)), ['STATIC', 'EWMA', 'GARCH', 'Random', 'Full', 'TEMP', 'JEPA'])
        for (arm, panel), part in shown.groupby(['arm', 'panel']):
            if arm not in colors:
                continue
            coord = part.scenario.map({s: i for i, s in enumerate(SCENARIOS)}) if location else [METHODS.index(arm) + (panel - .5) * .18]
            order = sorted(zip(coord, part[field], strict=True))
            line, = axis.plot([i for i, _ in order], [y * 100 if field in ('recall', 'fpr_375') else y for _, y in order],
                              color=colors[arm], linestyle='-' if panel == 0 else '--',
                              marker='o' if panel == 0 else 's', linewidth=1.5, markersize=5, label=arm)
            legend[arm] = line
        if field == 'fpr_375':
            axis.axhspan(3, 7, color='#d7eadf', alpha=.65)
            axis.axhline(5, color='#526a5b', linewidth=.8)
        if field in ('recall', 'fpr_375'):
            axis.set_ylabel('%')
        axis.set_title(title, loc='left')
        axis.grid(axis='y', alpha=.22)
    fig.suptitle('FAST V2 · Fresh F2 panels · Seed 101', fontsize=15)
    fig.text(.5, .075, 'Circles and solid lines are panel 0. Squares and dashed lines are panel 1.', ha='center', fontsize=9)
    fig.legend([legend[a] for a in METHODS if a in legend], [a for a in METHODS if a in legend],
               ncol=4, loc='lower center', frameon=False, bbox_to_anchor=(.5, .005), fontsize=8)
    fig.tight_layout(rect=(0, .105, 1, .95))
    fig.savefig(OUTPUT / 'COURVES.png', dpi=165)
    plt.close(fig)


def _tallies(rows, risk=False):
    lines = []
    for (generator, reference), part in sorted(rows.groupby(['generator', 'reference']), key=lambda item: (item[0][0] != F2, item[0][1])):
        text = (f'- {generator}{"" if generator == F2 else " (control)"}, reference `{reference}`. {len(part)} rows with '
                f'{int((part.delta < 0).sum())} negative differences, {int((part.hi95 < 0).sum())} intervals below zero '
                f'and {int((part.lo95 > 0).sum())} above zero')
        if risk:
            text += f'. {int((~part.risk_comparable.astype(bool)).sum())} rows fail risk comparability'
        lines.append(text + '.')
    return lines


def _interpretation(completed, paired):
    jepa = paired[(paired.arm == JEPA) & paired['mode'].isin(('main', 'time'))]
    loss = jepa[(jepa.metric == 'LOSS') & (jepa.scenario == 'TAIL_125') & jepa.reference.isin((TEMP, TIME, 'STATIC'))]
    qml = jepa[(jepa.metric == 'QML_HOLD') & jepa.reference.isin((TEMP, TIME, 'STATIC'))]
    if loss.empty and qml.empty:
        return []
    out = ['## Interpretation and proposed decision', '',
           'Capped loss combines recall and delay, so a lower value does not show earlier alarms among detected paths. Seeds within a panel share evaluation paths. Rows from one panel are therefore dependent and every tally describes rows only. F1 is a control and informs no arm choice.', '']
    if not loss.empty:
        out.extend(['TAIL_125 capped loss, JEPA minus the reference, with 95% intervals conditional on each fit, donor and realized CAL threshold. A detection contrast that fails risk comparability is labelled and stays descriptive.', '',
                    '| Generator | Panel | Seed | Reference | Δ capped loss, days | Risk |', '| --- | ---: | ---: | --- | --- | --- |'])
        for row in loss[loss.reference != 'STATIC'].sort_values(['generator', 'reference', 'seed', 'panel'], ascending=[False, True, True, True]).itertuples(index=False):
            flag = 'Comparable' if bool(row.risk_comparable) else 'Fails risk comparability'
            out.append(f'| {row.generator}{"" if row.generator == F2 else " (control)"} | {row.panel} | {row.seed} '
                       f'| {row.reference} | {_value(row.delta, True)} [{_value(row.lo95, True)}, {_value(row.hi95, True)}] | {flag} |')
        out.extend(['', *_tallies(loss, risk=True), ''])
    fits = completed[(completed.scenario == 'HOLD') & completed.train_gpu_seconds.notna()].drop_duplicates(['generator', 'panel', 'seed', 'arm', 'mode'])
    base = fits[(fits.arm == JEPA) & (fits['mode'] == 'main')].set_index(['generator', 'panel', 'seed']).train_gpu_seconds
    ratios = [f'| {r.generator} | {r.panel} | {r.seed} | {base[k]:.2f} | {r.train_gpu_seconds:.2f} | {r.train_gpu_seconds / base[k]:.3f} |'
              for r in fits[fits.arm == TIME].sort_values(['generator', 'seed', 'panel'], ascending=[False, True, True]).itertuples(index=False)
              if (k := (r.generator, r.panel, r.seed)) in base.index]
    if ratios:
        out.extend(['The time-matched rows above show the effect of matching training time. The realised L4 seconds below carry no assumption of strict equality.', '',
                    '| Generator | Panel | Seed | JEPA L4 seconds | Time-matched L4 seconds | Ratio |', '| --- | ---: | ---: | ---: | ---: | ---: |', *ratios, ''])
    if not qml.empty:
        out.extend(['Normal HOLD covariance QML, JEPA minus the reference. Negative values mean lower QML. These rows are read independently of the risk filter.', '', *_tallies(qml), ''])
    out.extend(['Proposed decision', '',
                '- Report the QML differences with TEMP and with STATIC exactly as the tallies show.',
                '- Describe F2 detection through the panel and seed intervals above, since the loss differences vary across them.',
                '- No formal count acts as a promotion gate and no p-value chooses an arm.',
                '- Keep thresholds and fits as run and propose no automatic confirmation.',
                '- The label stays `FINAL_GO_ABSENT`. Any next step is a human decision after reading the full tables.', ''])
    return out


def _charges():
    columns = dict(real=0., user=0., sys=0.)
    logs = Path('logs/jepa_cond/fast_v2')
    for path in (*logs.glob('*.time'), *logs.glob('*.cpu')):
        for line in path.read_text().splitlines():
            tokens = line.split()
            if len(tokens) == 2 and tokens[0] in columns and (path.suffix == '.time' or tokens[0] != 'real'):
                columns[tokens[0]] += float(tokens[1])
    return columns['real'] / 3600, (columns['user'] + columns['sys']) / 3600


def main():
    metrics = pd.read_csv(OUTPUT / 'METRICS.csv', float_precision='round_trip')
    paired = pd.read_csv(OUTPUT / 'PAIRED.csv', float_precision='round_trip')
    completed = metrics[metrics.status == 'COMPLETE']
    _plot(completed)
    gpu, cpu = _charges()
    report = ['# JEPA-Cond FAST V2', '', f'`{CAMPAIGN}` · `{LABEL}` · `FINAL_GO_ABSENT`', '',
              '## Comparison', '',
              f'Two fresh synthetic outer panels per evaluated generator use namespace {NAMESPACE}. Two-sided location trials retain the two signs within each base. The QML endpoint is a per-path mean over days 33–375 on the independent normal HOLD cohort. F2 HOLD uses an evaluation donor distinct from its TRAIN donor.',
              '', 'The STATIC anchor, conditional mean, causal temporal encoder, covariance head and normal training paths are common to TEMP_QML and JEPA_PRETRAIN_QML. Each primary fit uses 1,600 updates at batch size 128. FULL_INPUT and RANDOM_WHITE_q share the full STATIC covariance for QML and apply their own monitoring maps.',
              '', 'Each scanner calibrates its strict boundary on 2,048 independent CAL maxima. HOLD has 2,048 paths. Each ALT scenario uses 512 independent bases. A location first hit counts inside [126,251). Capped loss charges 125 days to all other paths. VOL uses the separate 1.5 variance multiplier.',
              '', '## Primary F2 TAIL result at J = 0.125, seed 101', '',
              '| Panel | Method | HOLD QML | FPR, 375 days | Matched null incidence | Recall | Capped loss |',
              '| ---: | --- | ---: | ---: | ---: | ---: | ---: |']
    primary = completed[(completed.generator == F2) & (completed.seed == 101) & (completed['mode'] == 'main')
                        & (completed.scenario == 'TAIL_125')]
    for row in primary.sort_values(['panel', 'arm']).itertuples(index=False):
        report.append(f'| {row.panel} | {row.arm} | {_value(row.qml)} | {_pct(row.fpr_375)} | {_pct(row.null_incidence)} '
                      f'| {_pct(row.recall)} | {_value(row.capped_loss)} |')
    report.extend(['', '## Paired neural comparisons', '',
                   'Differences are JEPA minus the indicated TEMP arm. The risk flag applies to the actual paired comparison. Alert-rate differences require both marginal rates within [3%,7%] and a gap of at most two percentage points. The CSV keeps the paired intervals and one row per reported contrast.', '',
                   '| Generator | Panel | Seed | Basis or schedule | Scenario | Δ recall | Δ capped loss, days | DEV risk |',
                   '| --- | ---: | ---: | --- | --- | ---: | ---: | --- |'])
    contrasts = paired[(paired.arm == JEPA) & paired.reference.isin((TEMP, TIME))]
    for key, group in contrasts[contrasts.metric.isin(('RECALL', 'LOSS'))].groupby(['generator', 'panel', 'seed', 'mode', 'scenario']):
        generator, panel, seed, mode, scenario = key
        values = group.set_index('metric')
        if not {'LOSS', 'RECALL'} <= set(values.index):
            continue
        risk = 'Comparable' if bool(values.risk_comparable.all()) else 'Risk alert'
        report.append(f'| {generator} | {panel} | {seed} | {mode} | {scenario} | {_pct(values.at["RECALL", "delta"], True)} '
                      f'| {_value(values.at["LOSS", "delta"], True)} | {risk} |')
    report.extend(['', 'For the primary F2 TAIL contrast, the paired loss intervals below are conditional on each fit, donor and realized CAL threshold.', ''])
    intervals = contrasts[(contrasts.generator == F2) & (contrasts.seed == 101) & (contrasts.scenario == 'TAIL_125')
                          & contrasts['mode'].isin(('main', 'time')) & (contrasts.metric == 'LOSS')]
    for row in intervals.sort_values(['mode', 'panel']).itertuples(index=False):
        report.append(f'- Panel {row.panel}, reference `{row.reference}`. Paired loss difference {_value(row.delta, True)} days '
                      f'[{_value(row.lo95, True)}, {_value(row.hi95, True)}]. Risk {"comparable" if row.risk_comparable else "alert"}.')
    report.extend(['', *_interpretation(completed, paired)])
    report.extend(['## Training cost and normal prediction', '',
                   '| Generator | Panel | Seed | Method | Examples | CPU seconds | L4 seconds | HOLD QML |',
                   '| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |'])
    trained = completed[(completed.scenario == 'HOLD') & completed.train_examples.notna()]
    for row in trained.drop_duplicates(['generator', 'panel', 'seed', 'arm']).sort_values(
            ['generator', 'seed', 'panel', 'arm']).itertuples(index=False):
        report.append(f'| {row.generator} | {row.panel} | {row.seed} | {row.arm} | {int(row.train_examples):,} '
                      f'| {row.train_cpu_seconds:.2f} | {row.train_gpu_seconds:.2f} | {_value(row.qml)} |')
    report.extend(['', f'Command accounting charged {gpu:.3f} L4-hours as GPU allocation wall time, '
                   f'and {cpu:.3f} CPU core-hours. [Detailed measurements](METRICS.csv)', '', '## Volatility-only control', '',
                   'VOL is a separate alternative. The endpoint is the first alarm in [126,251), alongside the matched null incidence in the same window.', '',
                   '| Generator | Panel | Seed | Arm | VOL incidence | Matched null incidence |',
                   '| --- | ---: | ---: | --- | ---: | ---: |'])
    vol = completed[(completed.scenario == 'VOL') & completed.arm.isin(('STATIC', TEMP, JEPA))]
    for row in vol.sort_values(['generator', 'seed', 'panel', 'arm']).itertuples(index=False):
        report.append(f'| {row.generator} | {row.panel} | {row.seed} | {row.arm} | {_pct(row.nuisance_alert)} | {_pct(row.null_incidence)} |')
    report.extend(['', '## Targeted diagnostics', ''])
    oracle = completed[(completed['mode'] == 'oracle') & (completed.scenario == 'TAIL_125')]
    if not oracle.empty:
        report.extend(['The previous F2 oracle receives the unshifted bootstrap path’s previous donor index. Conditional on it, the next null row is the cyclic successor with probability 20/21 and a uniformly drawn donor row with probability 1/21. Its conditional mean and covariance both enter the working score. V2 holds the basis fixed and separates these sources of information. The neural arrays are built solely from observations and TRAIN parameters.', '',
                       '| Panel | Privileged input | Recall | Full HOLD FPR | Capped loss |',
                       '| ---: | --- | ---: | ---: | ---: |'])
        for row in oracle.sort_values(['panel', 'arm']).itertuples(index=False):
            report.append(f'| {row.panel} | {row.arm} | {_pct(row.recall)} | {_pct(row.fpr_375)} | {_value(row.capped_loss)} |')
        report.append('')
    if 'bottom' in set(completed['mode']):
        report.extend(['PCA_BOTTOM8 is a TAIL-informed control fitted on TRAIN. STATIC and both fitted temporal arms use the same eight lowest-variance axes and a fresh CAL cohort. Each comparison between the two bases below is descriptive.', '',
                       '| Panel | Scenario | Arm | Spread recall | Bottom-eight recall | Spread FPR | Bottom-eight FPR |',
                       '| ---: | --- | --- | ---: | ---: | ---: | ---: |'])
        bottom = completed[(completed['mode'] == 'bottom') & completed.scenario.isin(('TAIL_125', 'DIFFUSE_125'))]
        for row in bottom.sort_values(['panel', 'scenario', 'arm']).itertuples(index=False):
            other = completed[(completed.generator == row.generator) & (completed['mode'] == 'main') & (completed.panel == row.panel)
                              & (completed.seed == row.seed) & (completed.arm == row.arm) & (completed.scenario == row.scenario)]
            if len(other) == 1:
                reference = other.iloc[0]
                report.append(f'| {row.panel} | {row.scenario} | {row.arm} | {_pct(reference.recall)} | {_pct(row.recall)} '
                              f'| {_pct(reference.fpr_375)} | {_pct(row.fpr_375)} |')
        report.append('')
    report.extend(['The oracle diagnostics use Gaussian working moments for the synthetic donor distribution. They do not measure an exact likelihood or true KL. The risk intervals and inference remain conditional on the fitted objects, calibration and donor bank.', '',
                   '[Detailed metrics](METRICS.csv) · [Paired contrasts](PAIRED.csv) · [F2 curves](COURVES.png)'])
    (OUTPUT / 'REPORT.md').write_text('\n'.join(report) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
