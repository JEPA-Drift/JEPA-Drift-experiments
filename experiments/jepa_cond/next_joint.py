import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from jepadrift.monitors.cusum import cusum_trajectory_vec

from . import night_run as night
from .next_a import NAMESPACE, SCENARIOS, _warmup, publish
from .next_a4 import hmm_arm
from .next_c2 import COUNTS
from .next_emissions import FULL_HMM, full_emission_arm
from .next_variance import variance_cusum
from .night_geometry import basis_scores
from .night_info import whiten
from .night_source import NightSource


BLOCK, EVAL_NAMESPACE = 'P2_TARGET_CHANNELS', 2026121946
REPLICATION, REPLICATION_NAMESPACE = 'P2_TARGET_CHANNELS_REPLICATION', 2026121947
SEED, NORMALIZATION_PATHS = 101, 256
LOCATION, SCALE, CORRELATION, UNION = 'LOCATION', 'SCALE', 'CORRELATION', 'JOINT_TARGETS'
HYBRID = 'HMM_LOCATION_STATIC_COVARIANCE'
COMPONENTS = (LOCATION, SCALE, CORRELATION)
BASES = (*COMPONENTS, UNION)
TARGETS = (*SCENARIOS[:3], *night.VAR_TARGETS, night.CORR_REFLECT)
PAIRS = (tuple((FULL_HMM, channel, night.STATIC, channel) for channel in BASES)
         + tuple((night.STATIC, UNION, night.STATIC, channel) for channel in COMPONENTS)
         + ((HYBRID, UNION, night.STATIC, UNION), (HYBRID, UNION, FULL_HMM, UNION),
            (HYBRID, UNION, FULL_HMM, LOCATION)))


def correlation_cusum(innovation, covariance):
    """Scan both directions of standardized cross-product residuals in stable asset pairs."""
    i, j = torch.triu_indices(innovation.shape[-1], innovation.shape[-1], offset=1, device=innovation.device)
    sd = covariance.diagonal(dim1=-2, dim2=-1).sqrt()
    normalized = innovation / sd
    expected = covariance[..., i, j] / (sd[..., i] * sd[..., j])
    product = normalized[..., i] * normalized[..., j]
    cross = ((product - expected) / (1 + expected.square()).sqrt()).cpu().numpy().swapaxes(-1, -2)
    return cusum_trajectory_vec(np.stack((cross, -cross)), .25).max(axis=(0, 2))


def _channels(panel, batch, covariance):
    location = basis_scores(batch.innovation, covariance, {LOCATION: panel.bases[night.SPREAD8]},
                            device=panel.data.device)[LOCATION]
    c = torch.as_tensor(covariance, device=panel.data.device, dtype=torch.float64)
    innovation = torch.as_tensor(batch.innovation, device=c.device, dtype=c.dtype)
    frame = torch.eye(c.shape[-1], device=c.device, dtype=c.dtype)
    white = whiten(innovation, c, frame)
    scale = variance_cusum(white.square().sum(dim=-1).cpu().numpy(), len(frame))
    return {LOCATION: location, SCALE: scale, CORRELATION: correlation_cusum(innovation, c)}


def _union(scores, scales):
    return np.maximum.reduce([scores[name] / scales[name] for name in COMPONENTS])


def _scale_fit(panel, components):
    fit = panel.source.draw('VALID', NORMALIZATION_PATHS, night.T)
    maxima = {name: [] for name in components}
    for raw in np.split(fit, NORMALIZATION_PATHS // 16):
        batch = panel.batch(raw)
        for name, compute in components.items():
            maxima[name].append(np.stack([path.max(axis=1) for path in compute(batch).values()]))
    scales = {}
    for name, rows in maxima.items():
        q95 = np.quantile(np.concatenate(rows, axis=1), .95, axis=1)
        if not (np.isfinite(q95).all() and (q95 > 0).all()):
            raise ValueError(f'{name} has invalid normal VALID channel scales')
        scales[name] = dict(zip(COMPONENTS, map(float, q95), strict=True))
    return scales


def run(device, store, *, replication=False):
    """Score mean, scale and correlation shifts with a single jointly calibrated alarm rule per bank."""
    night._configure(device)
    panel_id = int(replication)
    block, namespace = (REPLICATION, REPLICATION_NAMESPACE) if replication else (BLOCK, EVAL_NAMESPACE)
    cohort, counts = ('NIGHT_SIZE', night.OFFICIAL) if replication else ('PILOT_512', COUNTS)
    panel = night.Panel.build(night.F3, panel_id, device, namespace=NAMESPACE, historical=False)
    panel.source = NightSource(night.F3, panel_id, namespace)
    static = night.Arm(night.STATIC, night.NONE, (), night.static_forecast(panel))
    grouped, fitted = hmm_arm(panel)
    full = _warmup(panel, full_emission_arm(panel, grouped, fitted))
    full = replace(full, forecast=night._cached('P2_HMM_COVARIANCE', full.forecast))
    components = {}
    for arm in (static, full):
        def compute(batch, forecast=arm.forecast):
            return _channels(panel, batch, forecast(batch))
        components[arm.name] = night._cached(arm.name, compute)
    scales = _scale_fit(panel, components)

    def attach(arm):
        def scan(batch, covariance):
            scores = components[arm.name](batch)
            return dict(scores, **{UNION: _union(scores, scales[arm.name])})
        return replace(arm, bases=BASES, scan=scan, info=dict(arm.info, **_info(scales[arm.name])))

    hybrid_scales = dict(scales[night.STATIC], **{LOCATION: scales[FULL_HMM][LOCATION]})

    def hybrid_scan(batch, covariance):
        scores = dict(components[night.STATIC](batch), **{LOCATION: components[FULL_HMM](batch)[LOCATION]})
        return {UNION: _union(scores, hybrid_scales)}

    hybrid = night.Arm(HYBRID, night.NONE, (UNION,), full.forecast, scan=hybrid_scan,
                       info=dict(full.info, **_info(hybrid_scales), even_channels='TRAIN_STATIC'))
    arms = [attach(static), attach(full), hybrid]
    pairs = night.resolve_pairs(arms, PAIRS)
    cell = night._cell(night.Block(block, (night.F3,), (panel_id,), (SEED,)), cohort, panel, SEED)
    cell['intensity_measure'] = 'LOCATION_J_PROXY_OR_VARIANCE_RATIO_OR_CORRELATION_REFLECTION'
    night.evaluate(panel, cell, arms, TARGETS, pairs, counts, store, sub_batch=16)


def _info(scales):
    return dict(location_basis=night.SPREAD8, covariance_pairs=190, normalization_paths=NORMALIZATION_PATHS,
                **{f'q95_{channel.lower()}': value for channel, value in scales.items()})


def _verify_banks(run_dir):
    metrics = pd.read_csv(run_dir / 'tables' / 'METRICS.csv', float_precision='round_trip')
    cell = metrics.iloc[0]
    cal = night._read_stage(night.Store(run_dir / 'tables', run_dir / 'artifacts').cell_dir(cell), 'CAL')
    for arm in (night.STATIC, FULL_HMM, HYBRID):
        row = metrics[metrics['arm'].eq(arm) & metrics['basis'].eq(UNION)].iloc[0]
        sources = (FULL_HMM, night.STATIC, night.STATIC) if arm == HYBRID else (arm,) * len(COMPONENTS)
        scores = {name: cal[source, night.NONE, name] for name, source in zip(COMPONENTS, sources, strict=True)}
        scales = {name: row[f'q95_{name.lower()}'] for name in COMPONENTS}
        np.testing.assert_array_equal(cal[arm, night.NONE, UNION], _union(scores, scales))


def _plot(output, figures, block):
    import matplotlib.pyplot as plt

    table = pd.read_csv(output / f'{block}_PAIRED.csv', float_precision='round_trip')
    contrasted = table[(table['alpha'] == night.MAIN_ALPHA) & (table['metric'] == 'LOSS') & table['arm'].eq(HYBRID)]
    fig, axis = plt.subplots(figsize=(8, 4))
    for i, (reference, basis, label) in enumerate(((night.STATIC, UNION, 'STATIC bank'),
                                                   (FULL_HMM, UNION, 'HMM bank'),
                                                   (FULL_HMM, LOCATION, 'HMM location only'))):
        rows = contrasted[contrasted['reference_arm'].eq(reference) & contrasted['reference_basis'].eq(basis)]
        rows = rows.set_index('scenario').loc[list(TARGETS)]
        axis.errorbar(rows['delta'], np.arange(len(TARGETS)) + (i - 1) * .19,
                      xerr=[rows['delta'] - rows['lo95'], rows['hi95'] - rows['delta']], fmt='o', capsize=2, label=label)
    axis.set_yticks(range(len(TARGETS)), ('HEAD', 'TAIL', 'Diffuse', 'Variance up', 'Variance down', 'Correlation'))
    axis.invert_yaxis()
    axis.axvline(0, color='.55', lw=.8)
    axis.set_xlabel('Hybrid minus reference (capped days)')
    axis.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    figures.mkdir(parents=True, exist_ok=True)
    for suffix in ('png', 'pdf'):
        fig.savefig(figures / f'{block}_LOSS.{suffix}', dpi=160)
    plt.close(fig)


def main(argv=None):
    """Compare frozen, conditional and hybrid target channels."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--replication', action='store_true')
    parser.add_argument('--publish-run', type=Path)
    parser.add_argument('--figures', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        _verify_banks(args.publish_run)
        block = REPLICATION if args.replication else BLOCK
        n_alpha = len(night.ALPHAS)
        design = {'METRICS': (block, (2 * len(BASES) + 1) * n_alpha * (1 + len(TARGETS))),
                  'PAIRED': (f'{block}_PAIRED', len(PAIRS) * (1 + 2 * n_alpha * (1 + len(TARGETS))))}
        publish(args.publish_run, args.output, block=block, design=design, dimension=None)
        if args.figures is not None:
            _plot(args.output, args.figures, block)
        return
    if args.root is None:
        parser.error('evaluation requires --root')
    run(args.device, night.Store(args.output, args.root), replication=args.replication)


if __name__ == '__main__':
    main()
