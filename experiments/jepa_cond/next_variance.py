import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch

from jepadrift.monitors.cusum import cusum_trajectory_vec

from . import night_run as night
from .next_a import NAMESPACE, _warmup, publish
from .next_a4 import HMM, hmm_arm
from .next_b import _b_arm, fixed_training, load_fixed
from .night_forecasts import GROUPED
from .night_info import whiten
from .night_source import NightSource


EVAL_NAMESPACE, BLOCK = 2026121935, 'E_VARIANCE_TARGET'
ANCHOR_NAMESPACE, ANCHOR_BLOCK = 2026121938, 'E_VARIANCE_ANCHOR'
BASIS = 'JOINT_SCALE_CUSUM'
TABLES = {'METRICS': ('E_VARIANCE', 54), 'ORACLES': ('E_VARIANCE_DIAGNOSTICS', 9),
          'PAIRED': ('E_VARIANCE_PAIRED', 114)}
ANCHOR_TABLES = {'METRICS': ('E_VARIANCE_ANCHOR', 81), 'ORACLES': ('E_VARIANCE_ANCHOR_DIAGNOSTICS', 9),
                 'PAIRED': ('E_VARIANCE_ANCHOR_PAIRED', 228)}
ANCHOR_ARMS = (GROUPED, HMM, 'ALIGNED')
ANCHOR_SUFFIX = '_DET_ANCHOR'


def variance_cusum(energy, p):
    """Run both covariance-scale likelihood scores and return their joint trajectory."""
    ratios = np.array(tuple(night.VAR_TARGETS.values()), dtype=np.float64)
    scores = .5 * ((1 - 1 / ratios)[:, None, None] * energy - p * np.log(ratios)[:, None, None])
    return cusum_trajectory_vec(scores, 0).max(axis=0)


def variance_arm(panel, arm):
    """Attach the same two-direction scale detector to a full covariance forecast."""
    frame = torch.eye(panel.static.shape[-1], dtype=panel.static.dtype, device=panel.data.device)

    def scan(batch, covariance):
        x = whiten(batch.innovation, covariance, frame)
        return {BASIS: variance_cusum(x.square().sum(dim=-1).cpu().numpy(), len(frame))}

    info = dict(arm.info, monitor='TWO_DIRECTION_GAUSSIAN_SCALE_CUSUM',
                monitored_variance_ratios=tuple(night.VAR_TARGETS.values()))
    return replace(arm, bases=(BASIS,), scan=scan, info=info)


def match_determinant(covariance, anchor):
    """Keep covariance shape and set the log determinant to the TRAIN anchor."""
    c = torch.as_tensor(covariance, dtype=anchor.dtype, device=anchor.device)
    sign, logdet = torch.linalg.slogdet(c)
    reference = torch.linalg.slogdet(anchor).logabsdet
    scale = ((reference - logdet) / anchor.shape[-1]).exp()
    if torch.any(sign <= 0) or torch.any(scale <= 0) or not torch.isfinite(scale).all():
        raise ValueError('determinant matching requires finite positive definite covariance forecasts')
    return c * scale[..., None, None]


def determinant_arm(panel, arm):
    """Make an anchored comparison without changing the model or the two-direction monitor."""
    def forecast(batch):
        return match_determinant(arm.forecast(batch), panel.static)

    return replace(arm, name=f'{arm.name}{ANCHOR_SUFFIX}', forecast=None if arm.alias else forecast,
                   info=dict(arm.info, scale_anchor='TRAIN_STATIC_LOGDET'))


def run(fixed_run, device, store, *, with_anchor=False):
    """Measure covariance-shift detection under identical causal forecasts and calibration."""
    night._configure(device)
    generator, panel_id, seed = night.F3, 0, 101
    panel = night.Panel.build(generator, panel_id, device, namespace=NAMESPACE, historical=False)
    panel.source = NightSource(generator, panel_id, ANCHOR_NAMESPACE if with_anchor else EVAL_NAMESPACE)
    static = night.Arm(night.STATIC, night.NONE, (), night.static_forecast(panel))
    grouped, = night.tuned_arms(panel, (GROUPED,))
    learned, _ = hmm_arm(panel)
    known, _ = night.oracle_arms(panel)
    arms = [static, *(_warmup(panel, arm) for arm in (grouped, learned, known))]
    fixed = fixed_training(fixed_run, generator, panel_id, seed)
    for method in ('TEMP', 'ALIGNED', 'SHUFFLED'):
        row = fixed.loc[method]
        model = load_fixed(panel, fixed_run, method, seed, row['qml_step'])
        arms.append(_b_arm(panel, method, model, row['qml_step'], row['valid_qml'], row['end_to_end_fit_seconds'],
                           pretext='NONE' if method == 'TEMP' else method, fit_namespace=NAMESPACE))
    contrasts = ((HMM, night.STATIC), (HMM, GROUPED), (HMM, 'ALIGNED'), ('ALIGNED', 'SHUFFLED'),
                 ('ALIGNED', 'TEMP'), (night.ORACLE_FILTER, HMM))
    if with_anchor:
        arms.extend([determinant_arm(panel, arm) for arm in arms if arm.name in ANCHOR_ARMS])
        contrasts += tuple((f'{name}{ANCHOR_SUFFIX}', reference) for name in ANCHOR_ARMS
                           for reference in (name, night.STATIC))
    arms = [variance_arm(panel, arm) for arm in arms]
    pairs = night.resolve_pairs(arms, [(a, BASIS, b, BASIS) for a, b in contrasts])
    block = night.Block(ANCHOR_BLOCK if with_anchor else BLOCK, (generator,), (panel_id,), (seed,))
    cell = night._cell(block, 'NIGHT_SIZE', panel, seed)
    cell['intensity_measure'] = 'POST_PRE_VARIANCE_RATIO_NOT_KL'
    night.evaluate(panel, cell, arms, tuple(night.VAR_TARGETS), pairs, night.OFFICIAL, store)


def main(argv=None):
    """Run the separate variance-target benchmark with two-direction calibration."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--fixed-run', type=Path)
    parser.add_argument('--with-anchor', action='store_true')
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        block, tables = (ANCHOR_BLOCK, ANCHOR_TABLES) if args.with_anchor else (BLOCK, TABLES)
        publish(args.publish_run, args.output, block=block, design=tables, dimension=20)
        return
    if args.fixed_run is None or args.root is None:
        parser.error('evaluation requires --fixed-run and --root')
    run(args.fixed_run, args.device, night.Store(args.output, args.root), with_anchor=args.with_anchor)


if __name__ == '__main__':
    main()
