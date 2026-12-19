import argparse
from pathlib import Path
from time import perf_counter

import numpy as np
import torch

from . import night_run as night
from .next_a import NAMESPACE, publish
from .next_c2 import COUNTS
from .next_innovation import (ALIGNED, ENCODERS, FULL, PANEL, PCA, PROXY_SCENARIOS, RANK, SCENARIOS,
                              SEED, TAIL, _features, _plot, _proxy, _score, fit_projection)
from .night_source import NightSource
from .temporal import CONTEXT, STATE


BLOCK, DEV_NAMESPACE, EVAL_NAMESPACE = 'P1_DEV_PROJECTION', 2026121944, 2026121945
DEV_BASES, RIDGE = 512, .01
DEV_NAMES = tuple(f'{name}_DEV8' for name in ENCODERS)
DEV_ALIGNED, PRIOR = 'ALIGNED_PRE_DEV8', 'DEV_LINEAR_PRIOR8'
ARM_NAMES = (*DEV_NAMES, ALIGNED, PRIOR, PCA, TAIL, FULL)
PAIRS = (tuple((DEV_ALIGNED, ref) for ref in ARM_NAMES if ref != DEV_ALIGNED)
         + tuple((name, PRIOR) for name in DEV_NAMES if name != DEV_ALIGNED))


def dev_readout(responses, directions, rank=RANK):
    """Keep the leading feature directions of a ridge fit to the DEV drift vectors."""
    if (responses.ndim != 2 or directions.ndim != 2 or len(responses) != len(directions)
            or not len(responses) or not 1 <= rank <= min(responses.shape[-1], directions.shape[-1])
            or not (torch.isfinite(responses).all() and torch.isfinite(directions).all())):
        raise ValueError('DEV readout requires paired finite features and targets with enough coordinates')
    identity = torch.eye(responses.shape[-1], dtype=responses.dtype, device=responses.device)
    weights = torch.linalg.solve(responses.mT @ responses + RIDGE * len(responses) * identity,
                                 responses.mT @ directions)
    axes, spectrum, _ = torch.linalg.svd(weights, full_matrices=False)
    if not spectrum[rank - 1] > spectrum[0] * 1e-8:
        raise ValueError('DEV fitted map has insufficient numerical rank')
    return axes[:, :rank]


def _development(panel):
    rng = np.random.default_rng(np.random.SeedSequence([DEV_NAMESPACE, PANEL, SEED, 1]))
    nu, frame = np.linalg.eigh(panel.data.common.covariance)
    nu, frame = nu[::-1], frame[:, ::-1]
    width = len(nu)
    directions = rng.standard_normal((DEV_BASES, width))
    directions[::4, width // 2:] = 0.
    directions[1::4, :width // 2] = 0.
    sparse = np.argsort(rng.random((len(directions[2::4]), width)), axis=1)[:, :3]
    sparse_mask = np.zeros_like(directions[2::4], dtype=bool)
    np.put_along_axis(sparse_mask, sparse, True, axis=1)
    directions[2::4] *= sparse_mask
    j = np.where(np.arange(DEV_BASES) % 8 < 4, .05, .125)
    directions *= (np.sqrt(2 * j) / np.linalg.norm(directions, axis=1))[:, None]
    delta = (directions * np.sqrt(nu)) @ frame.T
    source = NightSource(night.F3, PANEL, DEV_NAMESPACE)
    raw = source.draw('TRAIN', DEV_BASES, CONTEXT)
    signed = np.repeat(raw, 2, axis=0)
    signed[::2, -1] -= delta * panel.data.common.scale
    signed[1::2, -1] += delta * panel.data.common.scale
    return panel.batch(signed), panel.static.new_tensor(directions), panel.static.new_tensor(frame / np.sqrt(nu))


def run(fixed_run, device, store):
    """Compare equally supervised frozen rank-eight maps with the analytic DEV prior subspace."""
    night._configure(device)
    panel = night.Panel.build(night.F3, PANEL, device, namespace=NAMESPACE, historical=False)
    if np.any(panel.data.common.coefficient):
        raise ValueError('DEV readouts require the fixed TRAIN mean in encoder coordinates')
    panel.source = NightSource(night.F3, PANEL, EVAL_NAMESPACE)
    raw_features = dict(_features(panel, fixed_run))
    train = panel.batch(panel.data.raw)
    dev, targets, white = _development(panel)
    arms, features = [], {}

    def add(name, feature, dimension, started, supervised):
        features[name] = feature
        info = dict(dimension=dimension, first_monitor_day=CONTEXT, base=night.STATIC,
                    fit_namespace=NAMESPACE, dev_namespace=DEV_NAMESPACE if supervised else None,
                    dev_bases=DEV_BASES if supervised else 0, dev_objective=supervised,
                    fit_wall_seconds=perf_counter() - started)
        arms.append(night.Arm(name, night.NONE, ('TRAIN_WHITE',), night.static_forecast(panel),
                              scan=_score(feature), info=info))

    for name, dev_name in zip(ENCODERS, DEV_NAMES, strict=True):
        started = perf_counter()
        raw = night._cached(raw_features[name], raw_features[name])
        projection, _ = fit_projection(raw(train), STATE)
        mapped = projection(raw(dev)).reshape(DEV_BASES, 2, STATE)
        response = (mapped[:, 1] - mapped[:, 0]) / 2
        readout = dev_readout(response, targets)
        add(dev_name, lambda batch, raw=raw, fit=projection, weight=readout: fit(raw(batch)) @ weight,
            RANK, started, 'RIDGE_DRIFT_RECONSTRUCTION')
        if name == ALIGNED:
            started = perf_counter()
            normal, _ = fit_projection(raw(train), RANK)
            add(name, lambda batch, raw=raw, fit=normal: fit(raw(batch)), RANK, started, None)

    started = perf_counter()
    _, axes = torch.linalg.eigh(targets.mT @ targets)
    prior = white @ axes[:, -RANK:]
    whiten_prior, _ = fit_projection(raw_features[PCA](train) @ prior, RANK)
    add(PRIOR, lambda batch: whiten_prior(raw_features[PCA](batch) @ prior), RANK, started,
        'DEV_DIRECTION_SECOND_MOMENT')
    for name in (PCA, TAIL, FULL):
        started = perf_counter()
        dimension = panel.static.shape[-1] if name == FULL else RANK
        projection, _ = fit_projection(raw_features[name](train), dimension, tail=name == TAIL)
        add(name, lambda batch, raw=raw_features[name], fit=projection: fit(raw(batch)), dimension, started, None)

    cell = night._cell(night.Block(BLOCK, (night.F3,), (PANEL,), (SEED,)), 'PILOT_512', panel, SEED)
    pairs = night.resolve_pairs(arms, [(a, 'TRAIN_WHITE', b, 'TRAIN_WHITE') for a, b in PAIRS])
    night.evaluate(panel, cell, arms, SCENARIOS, pairs, COUNTS, store, sub_batch=16)
    _proxy(panel, store, cell, features)


def main(argv=None):
    """Evaluate DEV-supervised projections against a matched linear prior and normal-only baselines."""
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
        design = {'METRICS': (BLOCK, len(ARM_NAMES) * n_alpha * (1 + len(SCENARIOS))),
                  'PAIRED': (f'{BLOCK}_PAIRED', len(PAIRS) * (1 + 2 * n_alpha * (1 + len(SCENARIOS)))),
                  'PROXY': (f'{BLOCK}_PROXY', len(ARM_NAMES) * 2 * len(PROXY_SCENARIOS))}
        publish(args.publish_run, args.output, block=BLOCK, design=design, dimension=None)
        if args.figures is not None:
            _plot(args.output, args.figures, block=BLOCK, focal=DEV_ALIGNED,
                  groups=(tuple(name for name in DEV_NAMES if name != DEV_ALIGNED), (ALIGNED, PRIOR, PCA, TAIL, FULL)))
        return
    if args.root is None or args.fixed_run is None:
        parser.error('evaluation requires --root and --fixed-run')
    run(args.fixed_run, args.device, night.Store(args.output, args.root))


if __name__ == '__main__':
    main()
