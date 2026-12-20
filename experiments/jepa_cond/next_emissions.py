import argparse
import math
from pathlib import Path
from time import perf_counter

import numpy as np

from . import night_run as night
from .next_a import SCENARIOS, _warmup, publish
from .next_a4 import HMM, hmm_arm
from .next_hmm import _features, _forward, _log_emission, _posterior
from .next_rotation import NAMESPACE, PANEL, SEED
from .night_forecasts import GROUPED, _cholesky, _innovation, valid_qml
from .night_source import NightSource


EVAL_NAMESPACE, FULL_HMM = 2026121933, 'TRAIN_HMM_FULL_EMISSIONS'


def full_emission_covariances(innovation_train, grouped):
    """Estimate full state covariances from the grouped HMM's TRAIN responsibilities."""
    energy, sizes, _, logdet = _features(innovation_train, grouped.static)
    log_b = _log_emission(energy, sizes, grouped.scales, logdet)
    _, filtered, emissions, norm, _ = _forward(log_b, grouped.initial, grouped.transition)
    smoothed, _ = _posterior(emissions, filtered, norm, grouped.transition)
    scatter = np.einsum('ntk,nti,ntj->kij', smoothed, innovation_train, innovation_train, optimize=True)
    prior_weight = grouped.static.shape[0]
    mass = smoothed.sum(axis=(0, 1)) + prior_weight
    states = (scatter + prior_weight * grouped.static) / mass[:, None, None]
    return (states + states.swapaxes(-1, -2)) / 2


def full_emission_log_density(states, *, nu=None):
    """Return a callable for normalized Gaussian or Student state log densities."""
    chol = _cholesky(states)
    p = states.shape[-1]
    logdet = 2 * np.log(chol.diagonal(axis1=-2, axis2=-1)).sum(axis=-1)
    if nu is not None:
        if not math.isfinite(nu) or nu <= 2:
            raise ValueError('Student emission degrees of freedom must be finite and exceed two')
        constant = math.lgamma((nu + p) / 2) - math.lgamma(nu / 2) - p / 2 * math.log((nu - 2) * math.pi)

    def density(innovation):
        x = _innovation(innovation, scored=False)
        if x.shape[-1] != p:
            raise ValueError(f'full HMM needs {p} innovation channels')
        whitened = np.linalg.solve(chol, x.reshape(-1, p).T[None, ...])
        quad = np.einsum('kpn,kpn->nk', whitened, whitened).reshape(*x.shape[:2], 2)
        if nu is None:
            log_b = -.5 * (quad + logdet + p * np.log(2 * np.pi))
        else:
            log_b = constant - .5 * logdet - (nu + p) / 2 * np.log1p(quad / (nu - 2))
        if not np.isfinite(log_b).all():
            raise FloatingPointError('nonfinite full HMM log density')
        return log_b

    return density


def full_emission_filter(grouped, states, *, nu=None):
    """Return predictive state probabilities for fixed Gaussian or Student covariance emissions."""
    density = full_emission_log_density(states, nu=nu)

    def predictive(innovation):
        return _forward(density(innovation), grouped.initial, grouped.transition)[0]

    return predictive


def full_emission_forecast(grouped, states):
    """Filter from observed past innovations with fixed learned transitions and full Gaussian emissions."""
    predictive = full_emission_filter(grouped, states)

    def forecast(innovation):
        return np.einsum('ntk,kij->ntij', predictive(innovation), states)

    return forecast


def full_emission_arm(panel, grouped, fitted):
    """Keep the grouped HMM transitions and fit its full-covariance forecast arm on TRAIN."""
    started = perf_counter()
    common = panel.data.common
    states = full_emission_covariances(common.residual(panel.data.raw), fitted)
    forecast = full_emission_forecast(fitted, states)
    elapsed = perf_counter() - started
    valid = common.residual(panel.valid)
    info = dict(grouped.info, head='FULL_GAUSSIAN_EMISSIONS', valid_qml=valid_qml(valid, forecast(valid)),
                emission_prior_weight=states.shape[-1], emission_fit_seconds=elapsed,
                fit_wall_seconds=grouped.info['fit_wall_seconds'] + elapsed)
    return night.Arm(FULL_HMM, night.NONE, (night.SPREAD8,), lambda batch: forecast(batch.innovation), info=info)


def run(axes, device, store):
    """Isolate emission covariance restrictions while holding the grouped HMM's transitions fixed."""
    night._configure(device)
    rotated = axes == 'rotated'
    source = NightSource(night.F3, PANEL, NAMESPACE, rotate_f3=rotated)
    panel = night.Panel(source, source.draw('TRAIN', *night.TRAIN_FULL), source.draw('VALID', *night.VALID),
                        device, historical=False)
    panel.source = NightSource(night.F3, PANEL, EVAL_NAMESPACE, rotate_f3=rotated)
    static = night.Arm(night.STATIC, night.NONE, (night.SPREAD8,), night.static_forecast(panel))
    ewma, = night.tuned_arms(panel, (GROUPED,))
    grouped, fitted = hmm_arm(panel)
    known, _ = night.oracle_arms(panel)
    full = full_emission_arm(panel, grouped, fitted)
    arms = [static, *(_warmup(panel, arm) for arm in (ewma, grouped, full, known))]
    contrasts = ((FULL_HMM, HMM), (FULL_HMM, GROUPED), (HMM, GROUPED), (night.ORACLE_FILTER, FULL_HMM))
    pairs = night.resolve_pairs(arms, [(a, night.SPREAD8, b, night.SPREAD8) for a, b in contrasts])
    block = night.Block(f'F3_EMISSION_{axes.upper()}', (night.F3,), (PANEL,), (SEED,))
    cell = night._cell(block, 'NIGHT_SIZE', panel, SEED)
    night.evaluate(panel, cell, arms, SCENARIOS, pairs, night.OFFICIAL, store)


def main(argv=None):
    """Compare grouped and TRAIN-fitted full HMM emissions on fresh F3 evaluation draws."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--axes', choices=('shared', 'rotated'), required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        block = f'F3_EMISSION_{args.axes.upper()}'
        tables = {'METRICS': (block, 60), 'ORACLES': (f'{block}_DIAGNOSTICS', 15), 'PAIRED': (f'{block}_PAIRED', 112)}
        publish(args.publish_run, args.output, block=block, design=tables)
        return
    if args.root is None:
        parser.error('evaluation requires --root')
    run(args.axes, args.device, night.Store(args.output, args.root))


if __name__ == '__main__':
    main()
