import argparse
import math
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from jepadrift.pipelines import save_fair_csv

from .task_runner import CAMPAIGN, atomic_json, digest, read_json


LABEL = 'EXPLORATORY_NOT_CONFIRMATORY'
REFERENCE = 'RANDOM_WHITE_q'
GRID = (.002, .008, .02, .05, .125)
GENERATORS = ('F1_SYNTH_PARAM', 'F2_SBOOT_SYNTH')
SUPPORTS = ('DIFFUSE', 'TAIL')


def _agree(actual, expected, key):
    if not (pd.isna(actual) and pd.isna(expected)) and not math.isclose(actual, expected, abs_tol=1e-12, rel_tol=1e-12):
        raise ValueError(f'P1 replay mismatch for {key}: {actual!r} vs {expected!r}')


def _flags(days):
    if not np.all((days == -1) | ((days >= 1) & (days <= 375))):
        raise ValueError('first-hit archive contains an invalid day')
    pre = (days > 0) & (days < 126)
    hit = (days >= 126) & (days <= 250)
    late = days > 250
    absent = days == -1
    if not np.all(pre.astype(np.int8) + hit + late + absent == 1):
        raise ValueError('first-hit event categories fail to partition the cohort')
    return pre, hit, late, absent


def _scenario(support, intensity):
    return 'VOL' if support == 'VOL' else f'{support}_{round(intensity * 1000):03d}'


def _replay_panel(curves, paired, arrays):
    keys = ['sign_order', 'CAL_base', 'HOLD_base', 'ALT_base']
    if any(not np.array_equal(arrays[key], value) for key, value in zip(
            keys, ([-1, 1], np.arange(1024), np.arange(2048), np.arange(512)), strict=True)):
        raise ValueError('P1 archive path order or cohort geometry changed')
    for row in curves.itertuples(index=False):
        key = (row.generator, row.panel, row.arm, row.support, row.intensity)
        maxima = arrays[f'{row.arm}__CAL_MAX']
        if maxima.shape != (1024,) or not np.isfinite(maxima).all():
            raise ValueError(f'invalid CAL maxima: {key}')
        _agree(np.sort(maxima)[-51], row.cal_boundary, key)
        _agree(51 / 1025, row.rank_bound, key)
        hold = arrays[f'{row.arm}__HOLD_FIRST']
        if hold.shape != (2048,):
            raise ValueError(f'invalid HOLD geometry: {key}')
        pre, hit, _, _ = _flags(hold)
        _agree(np.count_nonzero(hold > 0), row.fpr_hits, key)
        _agree((hold > 0).mean(), row.fpr, key)
        _agree(hit.mean(), row.hold_interval, key)
        _agree((~pre).mean(), row.hold_survival, key)
        alt = arrays[f'{row.arm}__ALT_FIRST__{_scenario(row.support, row.intensity)}']
        if alt.shape != ((512,) if row.support == 'VOL' else (512, 2)):
            raise ValueError(f'invalid ALT base or sign geometry: {key}')
        pre, hit, late, absent = _flags(alt)
        _agree(pre.mean(), row.prealarm, key)
        _agree(late.mean(), row.late, key)
        _agree(absent.mean(), row.no_alarm, key)
        _agree((alt[hit] - 126).mean() if hit.any() else math.nan, row.conditional_lag, key)
        if row.support == 'VOL':
            _agree(hit.mean(), row.nuisance_alert, key)
        else:
            _agree(hit.mean(), row.recall, key)
            _agree(np.where(hit, alt - 126, 125).mean(), row.capped_loss, key)
    for row in paired.itertuples(index=False):
        key = (row.generator, row.panel, row.arm, row.reference, row.contrast, row.support, row.intensity)
        risk = row.contrast.startswith('HOLD_')
        outcome = []
        for arm in (row.arm, row.reference):
            hold = arrays[f'{arm}__HOLD_FIRST']
            if risk:
                value = hold > 0 if row.contrast == 'HOLD_FPR' else _flags(hold)[1]
            else:
                first = arrays[f'{arm}__ALT_FIRST__{_scenario(row.support, row.intensity)}']
                hit = _flags(first)[1]
                value = np.where(hit, first - 126, 125) if row.contrast == 'LOSS' else hit
                if value.ndim == 2:
                    value = value.mean(axis=1)
            outcome.append(value.astype(float))
        difference = outcome[0] - outcome[1]
        _agree(len(difference), row.n_pairs, key)
        _agree(difference.mean(), row.delta, key)
        se = difference.std(ddof=1) / math.sqrt(len(difference))
        _agree(se if se else math.nan, row.se, key)
        if risk:
            _agree(np.count_nonzero(difference > 0), row.discordant_up, key)
            _agree(np.count_nonzero(difference < 0), row.discordant_down, key)


def _eligible(a, b):
    return max(abs(a - .05), abs(b - .05), abs(a - b)) <= .02 + 1e-14


def _gate(curves):
    records = []
    for generator in GENERATORS:
        for support in SUPPORTS:
            for intensity in GRID[1:4]:
                subset = curves[(curves.generator == generator) & (curves.support == support)
                                & (curves.intensity == intensity)]
                by_arm = {arm: frame.set_index('panel').sort_index() for arm, frame in subset.groupby('arm')}
                if any(list(group.index) != [0, 1] for group in by_arm.values()):
                    raise ValueError('gate requires each arm on both outer panels')
                status = {arm: all(_eligible(row.fpr, row.reference_fpr) for row in frame.itertuples())
                          for arm, frame in by_arm.items()}
                for arm, frame in by_arm.items():
                    if not all(bool(x) == _eligible(fpr, ref) for x, fpr, ref in zip(frame.eligible, frame.fpr,
                                                                                 frame.reference_fpr, strict=True)):
                        raise ValueError(f'invalid primary risk screen in {generator} {support} {intensity} {arm}')
                baselines = [arm for arm, frame in by_arm.items() if status[arm] and frame.role.iloc[0] == 'BASELINE']
                intermediate = [arm for arm in baselines if .10 <= by_arm[arm].recall.mean() <= .80]
                diagnostics = [arm for arm, frame in by_arm.items() if status[arm] and frame.role.iloc[0] == 'DIAGNOSTIC']
                edges = []
                for base in intermediate:
                    for diagnostic in diagnostics:
                        b, d = by_arm[base], by_arm[diagnostic]
                        if all(_eligible(x, y) for x, y in zip(b.fpr, d.fpr, strict=True)):
                            edges.append(((d.recall - b.recall).mean(), (b.capped_loss - d.capped_loss).mean()))
                passed = sum(r >= .05 - 1e-14 or loss >= 2 - 1e-14 for r, loss in edges)
                records.append(dict(generator=generator, support=support, intensity=intensity,
                                    eligible_baselines=len(baselines), eligible_baselines_in_recall_range=len(intermediate),
                                    eligible_headroom_pairs=len(edges), passing_pairs=passed,
                                    best_eligible_recall=max((by_arm[arm].recall.mean() for arm in baselines), default=None),
                                    largest_recall_headroom=max((r for r, _ in edges), default=None),
                                    largest_loss_headroom=max((d for _, d in edges), default=None)))
    return records


def _plot(curves, figures, panel):
    visible = curves[(curves.panel == panel) & curves.intensity.notna()]
    fig, grid = plt.subplots(4, 2, figsize=(13, 13), sharex=True)
    arms = sorted(visible.arm.unique())
    colors = dict(zip(arms, plt.get_cmap('tab20').colors, strict=False))
    styles = {'BASELINE': '-', 'DIAGNOSTIC': '--', 'CONTROL': ':', 'OPTIMISTIC_CONTROL': '-.'}
    legend = {}
    contexts = [(g, s) for g in GENERATORS for s in SUPPORTS]
    for i, (generator, support) in enumerate(contexts):
        subset = visible[(visible.generator == generator) & (visible.support == support)]
        for axis, field in zip(grid[i], ('recall', 'capped_loss'), strict=True):
            for arm, group in subset.groupby('arm'):
                group = group.sort_values('intensity')
                plotted, = axis.plot(group.intensity, group[field], marker='o', markersize=3, linewidth=1.3,
                                     color=colors[arm], linestyle=styles[group.role.iloc[0]], label=arm)
                legend[arm] = plotted
            axis.set_xscale('log')
            axis.set_xticks(GRID, [str(j) for j in GRID])
            axis.set_title(f'{generator} / {support}', loc='left', fontsize=10)
            axis.set_ylabel('Recall' if field == 'recall' else 'Capped loss (days)')
            axis.set_ylim((0, 1.02) if field == 'recall' else (0, 128))
            axis.grid(alpha=.22)
            if field == 'recall':
                for bound in (.1, .8):
                    axis.axhline(bound, color='#6b7280', linewidth=.7, alpha=.6)
    for axis in grid[-1]:
        axis.set_xlabel('Working intensity J')
    fig.suptitle(f'P1 development power and loss · outer panel {panel}', fontsize=15)
    fig.legend(list(legend.values()), list(legend), ncol=4, loc='lower center', frameon=False, fontsize=8)
    fig.tight_layout(rect=(0, .11, 1, .96))
    fig.savefig(figures / f'P1_power_loss_panel{panel}.png', dpi=170)
    fig.savefig(figures / f'P1_power_loss_panel{panel}.pdf', metadata={'CreationDate': None, 'ModDate': None})
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description='Independently replay P1 first hits and regenerate panel figures')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--figures', type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    output, figures = args.output.resolve(), args.figures.resolve()
    if output != root / 'results/jepa_cond' / CAMPAIGN or not figures.is_relative_to(root / 'figures/jepa_cond'):
        parser.error('audit artifacts must remain in the designated worktree directories')
    gate = read_json(output / 'p1_gate.json')
    for name, checksum in gate['outputs'].items():
        if digest(output / name) != checksum:
            raise ValueError(f'P1 decision artifact changed: {name}')
    curves = pd.read_csv(output / 'p1_curves.csv', float_precision='round_trip')
    paired = pd.read_csv(output / 'p1_paired.csv', float_precision='round_trip')
    manifest = read_json(output / 'p1_first_hit_references.json')
    if {(ref['generator'], ref['panel']) for ref in manifest} != {(g, p) for g in GENERATORS for p in (0, 1)} or len(manifest) != 4:
        raise ValueError('P1 first-hit manifest must cover all four registered generator/panels')
    for ref in manifest:
        path = (root / ref['path']).resolve()
        if not path.is_relative_to(root / 'logs/jepa_cond') or digest(path) != ref['sha256']:
            raise ValueError(f'local P1 reference failed verification: {ref["path"]}')
        generator, panel = ref['generator'], ref['panel']
        subset = curves[(curves.generator == generator) & (curves.panel == panel)]
        contrasts = paired[(paired.generator == generator) & (paired.panel == panel)]
        with np.load(path, allow_pickle=False) as archive:
            _replay_panel(subset, contrasts, archive)
    gate_table = _gate(curves)
    actual = {(r['generator'], r['support'], r['intensity']) for r in gate['informative_cells']}
    expected = {}
    for row in gate_table:
        if row['passing_pairs']:
            expected.setdefault((row['generator'], row['support']), row['intensity'])
    if actual != {(g, support, j) for (g, support), j in expected.items()}:
        raise ValueError('the independent P1 gate disagrees with the recorded decision')
    save_fair_csv(pd.DataFrame(gate_table), output / 'p1_gate_audit.csv')
    figures.mkdir(parents=True, exist_ok=True)
    for panel in (0, 1):
        _plot(curves, figures, panel)
    summary = dict(campaign=CAMPAIGN, scientific_label=LABEL, status='PASS', decision=gate['status'],
                   generator_panels=len(manifest), verified_event_rows=len(curves), verified_paired_rows=len(paired),
                   paired_contrast_counts=dict(Counter(paired.contrast)), independent_gate_rows=len(gate_table),
                   independent_gate_sha256=digest(output / 'p1_gate_audit.csv'),
                   figure_sha256={path.name: digest(path) for path in sorted(figures.glob('P1_power_loss_panel*'))})
    atomic_json(output / 'p1_replay_audit.json', summary)
    print(summary)


if __name__ == '__main__':
    main()
