import argparse
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import torch

from jepadrift.pipelines import save_fair_csv

from . import night_run as night
from .next_a import NAMESPACE, publish
from .next_b import SpectralTemporal, fixed_training
from .next_c2 import COUNTS
from .night_geometry import MEMORY_BYTES, _scan
from .night_source import NightSource
from .temporal import CONTEXT, STATE


BLOCK, EVAL_NAMESPACE = 'P1_INNOVATION', 2026121943
METHODS = ('TEMP', 'ALIGNED', 'SHUFFLED', 'MOMENT_CROSS')
ENCODERS = tuple(f'{method}_PRE' for method in METHODS)
PANEL, SEED, PAST, RANK, CHUNK = 0, 101, CONTEXT - 1, 8, 1024
ALIGNED, ALIGNED_FULL = 'ALIGNED_PRE', 'ALIGNED_FULL'
PCA, TAIL, HISTORY, FULL = 'PCA_HEAD8', 'PCA_TAIL8', 'WINDOW_MEAN8', 'RAW_FULL'
RANDOM = ('RANDOM8_0', 'RANDOM8_1')
RANK8 = (*ENCODERS, PCA, TAIL, *RANDOM, HISTORY)
WIDTHS = dict.fromkeys(RANK8, RANK) | {ALIGNED_FULL: STATE, FULL: 20}
SCENARIOS = ('HEAD_125', 'TAIL_125', 'DIFFUSE_125', 'TAIL_050', night.RANDOM_RESIDUAL)
PROXY_SCENARIOS = SCENARIOS[:-1]
PAIRS = (tuple((ALIGNED, ref) for ref in RANK8 if ref != ALIGNED)
         + tuple((name, PCA) for name in ENCODERS if name != ALIGNED)
         + ((ALIGNED_FULL, FULL), (ALIGNED, ALIGNED_FULL), (PCA, FULL), (TAIL, FULL)))
PROXY_BASES = 128


@torch.no_grad()
def innovation_response(encoder, normalized, residual, mean, *, chunk=CHUNK):
    """Encode the odd response in the current innovation given the same observed past."""
    x = torch.as_tensor(normalized, dtype=torch.float64)
    e = torch.as_tensor(residual, device=x.device, dtype=x.dtype)
    mean = torch.as_tensor(mean, device=x.device, dtype=x.dtype)
    if (x.ndim != 3 or not len(x) or x.shape[1] <= PAST or x.shape != e.shape or mean.shape != x.shape[-1:]
            or chunk < 1 or not (torch.isfinite(x).all() and torch.isfinite(e).all() and torch.isfinite(mean).all())):
        raise ValueError('response requires finite observed windows, residuals and a matching mean')
    days = x.shape[1] - PAST
    offsets = torch.arange(-PAST, 0, device=x.device)
    parts = []
    for flat in torch.arange(len(x) * days, device=x.device).split(chunk):
        ids, times = flat // days, flat % days + PAST
        past = x[ids[:, None], times[:, None] + offsets]
        current = e[ids, times][:, None]
        windows = torch.cat((torch.cat((past, mean + current), dim=1), torch.cat((past, mean - current), dim=1)))
        pos, neg = encoder(windows).chunk(2)
        parts.append((pos - neg) / 2)
    return torch.cat(parts).reshape(len(x), days, STATE)


def fit_projection(features, rank, *, tail=False):
    """Fit a fixed TRAIN projection and whiten its retained feature coordinates."""
    if features.ndim != 3 or not 1 <= rank <= features.shape[-1]:
        raise ValueError('projection expects TRAIN trajectories with enough feature coordinates')
    flat = features.flatten(0, 1).double()
    if len(flat) <= flat.shape[-1] or not torch.isfinite(flat).all():
        raise ValueError('projection requires finite TRAIN rows and more observations than features')
    center = flat.mean(0)
    centered = flat - center
    values, axes = torch.linalg.eigh(centered.mT @ centered / (len(flat) - 1))
    values, axes = values.flip(0), axes.flip(1)
    selection = slice(-rank, None) if tail else slice(rank)
    selected = values[selection]
    if not (selected > 1e-10 * values[0]).all() or values[0] <= 0:
        raise ValueError('retained TRAIN feature coordinates have insufficient numerical rank')
    projection = axes[:, selection] / selected.sqrt()
    info = dict(feature_width=len(values), train_rows=len(flat),
                train_eigenvalue_min=float(selected.min()), train_eigenvalue_max=float(selected.max()))
    return (lambda value: (value - center) @ projection), info


def _features(panel, fixed_run):
    common = panel.data.common
    fixed_training(fixed_run, night.F3, PANEL, SEED)
    for method, name in zip(METHODS, ENCODERS, strict=True):
        filename = f'{night.F3}_panel{PANEL}_seed{SEED}_pre_qml.pt'
        path = fixed_run / 'artifacts' / 'checkpoints' / f'B_{method}' / filename
        model = SpectralTemporal(common.covariance, seed=SEED).to(panel.data.device)
        encoder = model.encoder.eval().requires_grad_(False)
        encoder.load_state_dict(torch.load(path, weights_only=True, map_location=panel.data.device))

        def feature(batch, frozen=encoder):
            return innovation_response(frozen, batch.x, batch.innovation, common.intercept)

        yield name, feature
        if name == ALIGNED:
            yield ALIGNED_FULL, feature

    def raw(batch):
        return torch.as_tensor(batch.innovation[:, PAST:], dtype=batch.x.dtype, device=batch.x.device)

    for name in (PCA, TAIL, FULL):
        yield name, raw
    chol = np.linalg.cholesky(common.covariance)
    for draw, name in enumerate(RANDOM):
        rng = np.random.default_rng(np.random.SeedSequence([EVAL_NAMESPACE, PANEL, 43, draw]))
        directions, _ = np.linalg.qr(rng.standard_normal((len(chol), RANK)))
        weights = panel.static.new_tensor(np.linalg.solve(chol.T, directions))
        yield name, lambda batch, weights=weights: raw(batch) @ weights
    yield HISTORY, lambda batch: batch.x.unfold(1, CONTEXT, 1).mean(dim=-1) - panel.static.new_tensor(common.intercept)


def _score(feature):
    def scan(batch, covariance):
        values = feature(batch)
        identity = torch.eye(values.shape[-1], dtype=values.dtype, device=values.device)
        scan_values = _scan(values, identity, MEMORY_BYTES)
        return {'TRAIN_WHITE': np.pad(scan_values, ((0, 0), (PAST, 0)), constant_values=-np.inf)}

    return scan


def _proxy(panel, store, cell, features):
    rows = []
    for scenario in PROXY_SCENARIOS:
        reference = panel.source.draw('REF', PROXY_BASES, night.T, cell=night.CELLS[scenario])
        signed, _, _ = panel.alternative(reference, None, scenario, 0)
        for day in (night.ONSET, night.ONSET + PAST):
            batch = panel.batch(signed[:, day - CONTEXT:day])
            for name, feature in features.items():
                score = feature(batch)[:, 0].cpu().numpy().reshape(PROXY_BASES, 2, -1)
                response = (score[:, 1] - score[:, 0]) / 2
                first, second = np.split(response, 2)
                proxy = float(first.mean(0) @ second.mean(0) / 2)
                rows.append(dict(cell, arm=name, scenario=scenario, day=day, dimension=score.shape[-1],
                                 j_proxy=proxy, n_reference_bases=PROXY_BASES, reference_role='REF'))
    store.upsert('PROXY.csv', rows, ('namespace', 'panel', 'seed', 'arm', 'scenario', 'day'))


def run(fixed_run, device, store):
    """Evaluate frozen current-innovation maps on a common clock, forecast and sequential score."""
    night._configure(device)
    panel = night.Panel.build(night.F3, PANEL, device, namespace=NAMESPACE, historical=False)
    common = panel.data.common
    if np.any(common.coefficient):
        raise ValueError('P1 requires a fixed TRAIN mean in the frozen encoder frame')
    panel.source = NightSource(night.F3, PANEL, EVAL_NAMESPACE)
    train = panel.batch(panel.data.raw)
    arms, features = [], {}
    for name, raw_feature in _features(panel, fixed_run):
        started = perf_counter()
        cached = night._cached(raw_feature, raw_feature)
        projection, info = fit_projection(cached(train), WIDTHS[name], tail=name == TAIL)

        def mapped(batch, raw=cached, project=projection):
            return project(raw(batch))

        features[name] = mapped
        arms.append(night.Arm(name, night.NONE, ('TRAIN_WHITE',), night.static_forecast(panel), scan=_score(mapped),
                              info=dict(info, dimension=WIDTHS[name], first_monitor_day=CONTEXT,
                                        head='TRAIN_PCA_WHITE', fit_namespace=NAMESPACE,
                                        fit_wall_seconds=perf_counter() - started)))
    cell = night._cell(night.Block(BLOCK, (night.F3,), (PANEL,), (SEED,)), 'PILOT_512', panel, SEED)
    contrasts = night.resolve_pairs(arms, [(a, 'TRAIN_WHITE', b, 'TRAIN_WHITE') for a, b in PAIRS])
    night.evaluate(panel, cell, arms, SCENARIOS, contrasts, COUNTS, store, sub_batch=16)
    _proxy(panel, store, cell, features)


def _plot(output, figures, *, block=BLOCK, focal=ALIGNED,
          groups=(('TEMP_PRE', 'SHUFFLED_PRE', 'MOMENT_CROSS_PRE'), (PCA, TAIL, *RANDOM))):
    import matplotlib.pyplot as plt

    table = pd.read_csv(output / f'{block}_PAIRED.csv', float_precision='round_trip')
    contrasts = table[(table['alpha'] == night.MAIN_ALPHA) & (table['metric'] == 'LOSS') & (table['arm'] == focal)]
    fig, axes = plt.subplots(1, 2, sharex=True, sharey=True, figsize=(9.4, 4))
    for refs, axis in zip(groups, axes, strict=True):
        for i, reference in enumerate(refs):
            rows = contrasts[contrasts['reference_arm'] == reference].set_index('scenario').loc[list(SCENARIOS)]
            offset = (i - (len(refs) - 1) / 2) * .17
            axis.errorbar(rows['delta'], np.arange(len(SCENARIOS)) + offset,
                          xerr=[rows['delta'] - rows['lo95'], rows['hi95'] - rows['delta']],
                          fmt='o', capsize=2, label=reference)
        axis.set_yticks(range(len(SCENARIOS)), ('HEAD .125', 'TAIL .125', 'Diffuse .125', 'TAIL .050', 'Random .125'))
        axis.axvline(0, color='.55', lw=.8)
        axis.set_xlabel('ALIGNED minus reference (capped days)')
        axis.legend(frameon=False, fontsize=8)
    axes[0].invert_yaxis()
    fig.tight_layout()
    figures.mkdir(parents=True, exist_ok=True)
    for suffix in ('png', 'pdf'):
        fig.savefig(figures / f'{block}_LOSS.{suffix}', dpi=160)
    plt.close(fig)


def main(argv=None):
    """Evaluate rank-matched current-innovation representations from frozen B checkpoints."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--fixed-run', type=Path)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    parser.add_argument('--figures', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        n_alpha = len(night.ALPHAS)
        design = {'METRICS': (BLOCK, len(WIDTHS) * n_alpha * (1 + len(SCENARIOS))),
                  'PAIRED': (f'{BLOCK}_PAIRED', len(PAIRS) * (1 + 2 * n_alpha * (1 + len(SCENARIOS))))}
        publish(args.publish_run, args.output, block=BLOCK, design=design, dimension=None)
        proxy = pd.read_csv(args.publish_run / 'tables' / 'PROXY.csv', float_precision='round_trip')
        proxy = proxy[proxy['scenario'].isin(PROXY_SCENARIOS)]
        if len(proxy) != len(WIDTHS) * 2 * len(PROXY_SCENARIOS) or set(proxy['block']) != {BLOCK}:
            raise ValueError('incomplete common-direction REF information proxy')
        save_fair_csv(proxy.assign(campaign='JEPA_NEXT_20261219-130414',
                                   scientific_label='EXPLORATORY_NOT_CONFIRMATORY'), args.output / f'{BLOCK}_PROXY.csv')
        if args.figures is not None:
            _plot(args.output, args.figures)
        return
    if args.fixed_run is None or args.root is None:
        parser.error('evaluation requires --fixed-run and --root')
    run(args.fixed_run, args.device, night.Store(args.output, args.root))


if __name__ == '__main__':
    main()
