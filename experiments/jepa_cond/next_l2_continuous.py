"""Explore covariance forecasts under a continuously varying Gaussian or elliptical law."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from jepadrift.pipelines import save_fair_csv

from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary, risk_eligible
from .next_emissions import full_emission_covariances, full_emission_forecast
from .next_hmm import fit_hmm
from .next_joint import CORRELATION, LOCATION, SCALE, correlation_cusum
from .next_variance import variance_cusum
from .night_forecasts import FULL, GROUPED, _groups, _inputs, select_baselines, valid_qml
from .night_geometry import basis_scores
from .night_info import whiten
from .night_run import H, ONSET, T, _configure
from .night_source import signed_alternatives
from .temporal import CONTEXT


NAMESPACE, LAW, P = 2026121963, 'F4_CONTINUOUS', 20
ROLES = ('TRAIN', 'DEV', 'REF', 'CAL', 'HOLD', 'ALT')
PHI = np.array([.98, .72])
RIDGE, J_PROXY, RANK, ALPHA, BATCH = 1e-4, .125, 8, .05, 16
LAGS = (1, 5, 22)
SPECTRUM = np.geomspace(3., .35, P)
TARGETS = (LOCATION, SCALE, CORRELATION)
LOADINGS = np.linalg.qr(np.random.default_rng(np.random.SeedSequence([NAMESPACE, 0])).standard_normal((P, P)))[0]


def _rotate(values, angle):
    a, b = np.split(values, 2, axis=-1)
    c, s = np.cos(angle)[..., None], np.sin(angle)[..., None]
    return np.concatenate((a * c - b * s, a * s + b * c), axis=-1)


def _geometry(rng, n, days):
    drivers = rng.standard_normal((n, days + 1, 2))
    for day in range(1, days + 1):
        drivers[:, day] = PHI * drivers[:, day - 1] + np.sqrt(1 - PHI**2) * drivers[:, day]
    slow, fast = np.moveaxis(np.tanh(drivers[:, 1:]), -1, 0)
    log_vol = np.repeat(np.stack((.9 * slow + .25 * fast, -.5 * slow + .5 * fast), axis=-1), P // 2, axis=-1)
    return SPECTRUM * np.exp(log_vol), .55 * np.tanh(drivers[:, :-1, 1])


def draw(role, n, days, tails='gaussian'):
    """Draw role-isolated centered paths with stationary factors and fixed raw loadings."""
    if role not in ROLES or tails not in ('gaussian', 't7') or min(n, days) < 1:
        raise ValueError(f'invalid continuous draw: {(role, n, days, tails)}')
    rng = np.random.default_rng(np.random.SeedSequence([NAMESPACE, ROLES.index(role) + 1]))
    variance, angle = _geometry(rng, n, days)
    paths = _rotate(rng.standard_normal(variance.shape) * np.sqrt(variance), angle) @ LOADINGS.T
    paths += np.sqrt(RIDGE) * rng.standard_normal(paths.shape)
    if tails == 't7':
        paths *= np.sqrt(5 / rng.chisquare(7, size=(n, days, 1)))
    return paths


def alternative(raw, target, delta):
    """Inject one raw-space change while preserving the original paired base."""
    if target == LOCATION:
        shifted = signed_alternatives(raw, ONSET, delta)
        return shifted.reshape(-1, *raw.shape[1:]), 2
    shifted = raw.copy()
    post = shifted[:, ONSET - 1:]
    if target == SCALE:
        post *= np.sqrt(1.5)
    elif target == CORRELATION:
        angle = .6 * np.minimum(1., (np.arange(post.shape[1]) + 1) / 16)
        post[:] = _rotate(post @ LOADINGS, angle) @ LOADINGS.T
    else:
        raise ValueError(f'unknown continuous target {target!r}')
    return shifted, 1


def _har_features(energy):
    end = np.arange(energy.shape[1])
    total = np.pad(np.cumsum(energy, axis=1), ((0, 0), (1, 0), (0, 0)))
    lagged = [np.log(np.clip((total[:, end] - total[:, np.maximum(0, end - lag)] +
                             np.maximum(0, lag - end)[:, None]) / lag, .01, 100.)) for lag in LAGS]
    return np.stack((np.ones_like(energy), *lagged), axis=-1)


def fit_har(train, static):
    """Fit grouped log-energy forecasts on past 1, 5 and 22 day averages."""
    e, c, chol = _inputs(train, static)
    energy, _, loadings = _groups(e, c, chol, GROUPED)
    x = _har_features(energy)[:, CONTEXT:]
    y = energy[:, CONTEXT:]
    weights = np.stack([np.linalg.lstsq(x[..., g, :].reshape(-1, x.shape[-1]),
                                       np.log(y[..., g].clip(.01, 100.)).ravel(), rcond=None)[0]
                        for g in range(y.shape[-1])])
    fitted = np.exp(np.clip(np.einsum('ntgf,gf->ntg', x, weights), -5, 5))
    correction = (y / fitted).mean(axis=(0, 1))

    def forecast(values):
        rows, _, _ = _inputs(values, c)
        power, _, _ = _groups(rows, c, chol, GROUPED)
        log_scale = np.einsum('ntgf,gf->ntg', _har_features(power), weights)
        scale = np.maximum(1e-3, np.exp(np.clip(log_scale, -5, 5)) * correction)
        return np.einsum('ntg,gij->ntij', scale, loadings)

    return forecast


def fit_controls(train, dev, static):
    """Fit TRAIN controls and choose each EWMA setting by independent DEV QML."""
    ewma = select_baselines(dev, static, (GROUPED, FULL))
    hmm = fit_hmm(train, static)
    states = full_emission_covariances(train, hmm)
    controls = {'STATIC': lambda _: static, **{name: fit.forecast for name, fit in ewma.items()},
                'HAR_GROUPED': fit_har(train, static),
                'HMM_FULL': full_emission_forecast(hmm, states)}
    settings = {name: dict(decay=fit.decay, weight=fit.weight) for name, fit in ewma.items()}
    return controls, settings


@torch.no_grad()
def monitor(e, c, directions, device):
    """Score common location, scale and correlation channels after the common burn."""
    rows = e[:, CONTEXT:]
    cov = c if c.ndim == 2 else c[:, CONTEXT:]
    result = basis_scores(rows, cov, {LOCATION: directions}, device=device)
    cov = torch.as_tensor(cov, dtype=torch.float64, device=device)
    rows = torch.as_tensor(rows, dtype=torch.float64, device=device)
    white = whiten(rows, cov, torch.eye(P, dtype=rows.dtype, device=device))
    result[SCALE] = variance_cusum(white.square().sum(dim=-1).cpu().numpy(), P)
    result[CORRELATION] = correlation_cusum(rows, cov)
    return {key: np.pad(value, ((0, 0), (CONTEXT, 0)), constant_values=-np.inf)
            for key, value in result.items()}


def _score(paths, center, forecasts, directions, device):
    results = {(name, channel): [] for name in forecasts for channel in TARGETS}
    quality = {name: [] for name in forecasts}
    for start in range(0, len(paths), BATCH):
        x = paths[start:start + BATCH] - center
        for name, forecast in forecasts.items():
            c = forecast(x)
            quality[name].append(valid_qml(x, c))
            for channel, values in monitor(x, c, directions, device).items():
                results[name, channel].append(values)
    return ({key: np.concatenate(parts) for key, parts in results.items()},
            {name: float(np.mean(values)) for name, values in quality.items()})


def run(output, device, tails, n_null=256, n_alt=64):
    """Fit controls once, calibrate on CAL and compare on common independent HOLD/ALT paths."""
    if min(n_null, n_alt) < BATCH or n_null % BATCH or n_alt % BATCH:
        raise ValueError(f'cohort sizes must be multiples of {BATCH}')
    _configure(device)
    train, dev = draw('TRAIN', 64, 512, tails), draw('DEV', 32, 512, tails)
    center = train.mean(axis=(0, 1))
    train -= center
    dev -= center
    static = np.cov(train.reshape(-1, P), rowvar=False)
    eigenvalues, axes = np.linalg.eigh(static)
    directions = axes[:, ::-1][:, np.linspace(0, P - 1, RANK, dtype=int)].copy()
    delta = np.sqrt(2 * J_PROXY * eigenvalues[-1]) * axes[:, -1]
    ref = draw('REF', 32, T, tails)
    ref_covariance = np.cov(ref.reshape(-1, P), rowvar=False)
    ref_proxy = .5 * float(delta @ np.linalg.solve(ref_covariance, delta))
    forecasts, settings = fit_controls(train, dev, static)
    dev_qml = {key: valid_qml(dev, forecast(dev)) for key, forecast in forecasts.items()}
    reference = min((name for name in forecasts if name != 'STATIC'), key=dev_qml.__getitem__)
    cal, _ = _score(draw('CAL', n_null, T, tails), center, forecasts, directions, device)
    thresholds = {key: rank_boundary(values.max(axis=1), ALPHA)[0] for key, values in cal.items()}
    hold, hold_qml = _score(draw('HOLD', n_null, T, tails), center, forecasts, directions, device)
    fpr = {key: float((first_hits(hold[key], threshold) > 0).mean()) for key, threshold in thresholds.items()}
    base = draw('ALT', n_alt, T, tails)
    model_rows, metric_rows, pair_rows = [], [], []
    provenance = dict(law=LAW, namespace=NAMESPACE, tails=tails, epoch=T, first_score_day=CONTEXT + 1,
                      onset=ONSET, horizon=H, alpha=ALPHA, cal_paths=n_null, hold_paths=n_null,
                      location_j_proxy=J_PROXY, location_ref_j_proxy=ref_proxy, location_rank=RANK)
    for name in forecasts:
        model_rows.append(dict(provenance, forecast=name, dev_qml=dev_qml[name], hold_qml=hold_qml[name],
                               dev_dynamic_reference=name == reference, **settings.get(name, {})))
    for target in TARGETS:
        paths, signs = alternative(base, target, delta)
        scores, qml = _score(paths, center, forecasts, directions, device)
        by_key = {key: event_outcomes(first_hits(values, thresholds[key]).reshape(n_alt, signs))
                  for key, values in scores.items()}
        for key, event in by_key.items():
            name, channel = key
            info = dict(provenance, forecast=name, channel=channel, target=target, alt_bases=n_alt, signs=signs,
                        target_matched=channel == target, threshold=thresholds[key], hold_fpr=fpr[key],
                        alt_qml=qml[name], alarm=float(event['alarm'].mean()),
                        window_alert=float(event['hit'].mean()), prealarm=float(event['prealarm'].mean()),
                        capped_loss=float(event['loss'].mean()) if channel == target else np.nan)
            metric_rows.append(info)
            ref_key = (reference, channel)
            if channel == target and key != ref_key:
                diff = paired_contrast(event['loss'].mean(axis=1), by_key[ref_key]['loss'].mean(axis=1))
                pair_rows.append(dict(info, reference=reference, reference_fpr=fpr[ref_key],
                                      risk_comparable=risk_eligible(fpr[key], fpr[ref_key], alpha=ALPHA), **diff))
    output.mkdir(parents=True, exist_ok=True)
    for name, rows in (('forecasts', model_rows), ('metrics', metric_rows), ('paired', pair_rows)):
        save_fair_csv(pd.DataFrame(rows), output / f'l2_continuous_{name}.csv')


def main(argv=None):
    """Run the predeclared L2 baseline pilot."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--tails', choices=('gaussian', 't7'), default='gaussian')
    parser.add_argument('--null-paths', type=int, default=256)
    parser.add_argument('--alt-bases', type=int, default=64)
    args = parser.parse_args(argv)
    run(args.output, args.device, args.tails, args.null_paths, args.alt_bases)


if __name__ == '__main__':
    main()
