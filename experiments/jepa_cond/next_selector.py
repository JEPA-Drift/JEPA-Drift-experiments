import argparse
from pathlib import Path

import numpy as np
import torch

from experiments.pca_info_online import masked_scan

from . import night_run as night
from .next_a import NAMESPACE, publish
from .next_c2 import COUNTS
from .night_geometry import MEMORY_BYTES, _scan
from .night_info import FULL, PC1, WINDOW, train_frame, whiten
from .night_source import NightSource
from .score import prior_variance


BLOCK, EVAL_NAMESPACE = 'P1_SELECTOR', 2026121942
RANK = 8
FIXED, ADAPTIVE = 'FIXED_SPREAD8', 'PAST_TOP8'
FIXED_BANK, ADAPTIVE_BANK = 'FIXED_SPREAD8_BANK', 'PAST_TOP8_BANK'
MEMBERS = (FIXED, ADAPTIVE, FULL, PC1)
BASES = (*MEMBERS, FIXED_BANK, ADAPTIVE_BANK)
SCENARIOS = ('HEAD_125', 'TAIL_125', 'DIFFUSE_125', 'TAIL_050', night.RANDOM_RESIDUAL)
COMPARISONS = ((ADAPTIVE, FIXED), (ADAPTIVE_BANK, FIXED_BANK), (ADAPTIVE_BANK, FULL), (FIXED_BANK, FULL))
NORMALIZATION_PATHS = 256


def selector_masks(values, rank=RANK, window=WINDOW):
    """Keep rank stable coordinates, ordering each day's choice using only the preceding window."""
    n, horizon, width = values.shape
    if not 0 < rank <= width or window < 1:
        raise ValueError('selector rank and lookback must fit the stable coordinate frame')
    spread = np.rint(np.linspace(0, width - 1, rank)).astype(int)
    priority = np.r_[spread, np.setdiff1d(np.arange(width), spread)]
    end = np.arange(horizon)
    prefix = np.pad(np.cumsum(values, axis=1), ((0, 0), (1, 0), (0, 0)))
    past = prefix[:, end] - prefix[:, np.maximum(end - window, 0)]
    chosen = np.argsort(-np.abs(past[..., priority]), axis=-1, kind='stable')[..., :rank]
    adaptive = np.zeros((n, horizon, width), dtype=bool)
    np.put_along_axis(adaptive, priority[chosen], True, axis=-1)
    return np.broadcast_to(np.isin(np.arange(width), spread), adaptive.shape), adaptive


def _component_scores(values):
    residual = values[..., 1:].cpu().numpy()
    fixed, adaptive = selector_masks(residual)
    prior = prior_variance(values.shape[1], residual.shape[-1])
    return {FIXED: masked_scan(residual, fixed, prior)[0],
            ADAPTIVE: masked_scan(residual, adaptive, prior)[0],
            FULL: _scan(values, torch.eye(values.shape[-1], dtype=values.dtype, device=values.device), MEMORY_BYTES),
            PC1: _scan(values[..., :1], values.new_ones((1, 1)), MEMORY_BYTES)}, adaptive


def _bank_members(scores, scales, selection):
    return np.stack([scores[name] / scales[name] for name in (selection, FULL, PC1)])


def _diagnostics(panel, cell, store, values, scales):
    cal = night._read_stage(store.cell_dir(cell), 'CAL')
    rows = []
    for role, scenario in (('HOLD', None), *(('ALT', item) for item in SCENARIOS)):
        stage = role if scenario is None else scenario
        raw, states = panel.draw(role, 0, night.CELLS.get(scenario, 0))
        paths, _, signs = panel.alternative(raw, states, scenario, 0)
        white = values(panel.batch(paths), panel.static)
        scores, mask = _component_scores(white)
        first = night.ONSET - 1
        included = mask[:, first:first + night.H].mean(axis=(0, 1))
        base = dict(cell, scenario=stage, paths=len(paths), signs=signs, diagnostic_bases=len(raw))
        for axis, share in enumerate(included, start=2):
            rows.append(dict(base, measure='SELECTION_INCLUSION', item=f'PC{axis}', value=share))
        for selection, bank in ((FIXED, FIXED_BANK), (ADAPTIVE, ADAPTIVE_BANK)):
            components = _bank_members(scores, scales, selection)
            maximum = components.max(axis=0)
            cutoff, _ = night.rank_boundary(cal[night.STATIC, night.NONE, bank], night.MAIN_ALPHA)
            hit = night.first_hits(maximum, cutoff)
            paths_with_alarm = np.flatnonzero(hit > 0)
            winners = components[:, paths_with_alarm, hit[paths_with_alarm] - 1].argmax(axis=0)
            for index, name in enumerate((selection, FULL, PC1)):
                rows.append(dict(base, measure=bank, item=name, value=int(np.count_nonzero(winners == index))))
    store.upsert('SELECTOR_DIAGNOSTICS.csv', rows, ('namespace', 'panel', 'scenario', 'measure', 'item'))


def run(device, store):
    """Evaluate equal-rank fixed and predictable selection with identical STATIC, FULL and PC1 controls."""
    night._configure(device)
    generator = night.F3
    panel = night.Panel.build(generator, 0, device, namespace=NAMESPACE, historical=False)
    panel.source = NightSource(generator, 0, EVAL_NAMESPACE)
    frame = torch.as_tensor(train_frame(panel.data.common.covariance), dtype=torch.float64, device=panel.data.device)

    def values(batch, covariance):
        return whiten(batch.innovation, covariance, frame)

    normal = panel.source.draw('VALID', NORMALIZATION_PATHS, night.T)
    validation = []
    for block in np.split(normal, NORMALIZATION_PATHS // 16):
        scores, _ = _component_scores(values(panel.batch(block), panel.static))
        validation.append(np.stack([scores[name].max(axis=1) for name in MEMBERS]))
    scales = dict(zip(MEMBERS, np.quantile(np.concatenate(validation, axis=1), .95, axis=1), strict=True))
    if any(not np.isfinite(scale) or scale <= 0 for scale in scales.values()):
        raise ValueError('normal VALID maxima must give positive finite bank scales')

    def scan(batch, covariance):
        scores, _ = _component_scores(values(batch, covariance))
        return dict(scores, **{bank: _bank_members(scores, scales, selection).max(axis=0)
                              for selection, bank in ((FIXED, FIXED_BANK), (ADAPTIVE, ADAPTIVE_BANK))})

    info = dict(input='current innovation in TRAIN PCA order', selector_rank=RANK, selection_lookback=WINDOW,
                normalization='VALID_Q95', normalization_paths=NORMALIZATION_PATHS,
                **{f'q95_{name.lower()}': float(scale) for name, scale in scales.items()})
    arm = night.Arm(night.STATIC, night.NONE, BASES, night.static_forecast(panel), info=info, scan=scan)
    pairs = night.resolve_pairs([arm], [(arm.name, a, arm.name, b) for a, b in COMPARISONS])
    cell = night._cell(night.Block(BLOCK, (generator,), (0,), (night.SEED_FREE,)), 'PILOT_512', panel, night.SEED_FREE)
    night.evaluate(panel, cell, [arm], SCENARIOS, pairs, COUNTS, store, sub_batch=16)
    _diagnostics(panel, cell, store, values, scales)


def _plot(output, figures):
    import matplotlib.pyplot as plt
    import pandas as pd

    table = pd.read_csv(output / f'{BLOCK}_PAIRED.csv', float_precision='round_trip')
    contrasts = table[(table['alpha'] == night.MAIN_ALPHA) & (table['metric'] == 'LOSS')]
    fig, axis = plt.subplots(figsize=(8, 4))
    for i, ((left, right), label) in enumerate(zip(COMPARISONS, (
            'Adaptive minus fixed', 'Adaptive bank minus fixed bank',
            'Adaptive bank minus FULL', 'Fixed bank minus FULL'), strict=True)):
        rows = contrasts[(contrasts['basis'] == left) & (contrasts['reference_basis'] == right)]
        rows = rows.set_index('scenario').loc[list(SCENARIOS)]
        axis.errorbar(rows['delta'], np.arange(len(SCENARIOS)) + (i - 1.5) * .17,
                      xerr=[rows['delta'] - rows['lo95'], rows['hi95'] - rows['delta']], fmt='o', capsize=2, label=label)
    axis.set_yticks(range(len(SCENARIOS)), ('HEAD .125', 'TAIL .125', 'Diffuse .125', 'TAIL .050', 'Random .125'))
    axis.invert_yaxis()
    axis.axvline(0, color='.55', lw=.8)
    axis.set_xlabel('Paired capped loss difference (days)')
    axis.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    figures.mkdir(parents=True, exist_ok=True)
    for suffix in ('png', 'pdf'):
        fig.savefig(figures / f'{BLOCK}_LOSS.{suffix}', dpi=160)
    plt.close(fig)


def main(argv=None):
    """Run the matching fixed and adaptive PCA selector pilot."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    parser.add_argument('--figures', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        n_alpha = len(night.ALPHAS)
        design = {'METRICS': (BLOCK, len(BASES) * n_alpha * (1 + len(SCENARIOS))),
                  'PAIRED': (f'{BLOCK}_PAIRED', len(COMPARISONS) * (1 + 2 * n_alpha * (1 + len(SCENARIOS)))),
                  'SELECTOR_DIAGNOSTICS': (f'{BLOCK}_DIAGNOSTICS', (1 + len(SCENARIOS)) * (19 + 6))}
        publish(args.publish_run, args.output, block=BLOCK, design=design,
                dimension={name: {FULL: 20, PC1: 1}.get(name, RANK) for name in BASES})
        if args.figures is not None:
            _plot(args.output, args.figures)
        return
    if args.root is None:
        parser.error('evaluation requires --root')
    run(args.device, night.Store(args.output, args.root))


if __name__ == '__main__':
    main()
