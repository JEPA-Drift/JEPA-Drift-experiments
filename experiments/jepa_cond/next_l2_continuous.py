"""Explore covariance forecasts under a continuously varying Gaussian or elliptical law."""
import argparse
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import torch

from jepadrift.pipelines import save_fair_csv

from . import night_train as training, p3
from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary, risk_eligible
from .forecasts import CommonFit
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


NAMESPACE, LAW, P = 2026121963, training.F4_CONTINUOUS, 20
ROLES = ('TRAIN', 'DEV', 'REF', 'CAL', 'HOLD', 'ALT')
PHI = np.array([.98, .72])
RIDGE, J_PROXY, RANK, ALPHA, BATCH = 1e-4, .125, 8, .05, 16
LAGS = (1, 5, 22)
SPECTRUM = np.geomspace(3., .35, P)
TARGETS = (LOCATION, SCALE, CORRELATION)
LOADINGS = np.linalg.qr(np.random.default_rng(np.random.SeedSequence([NAMESPACE, 0])).standard_normal((P, P)))[0]
PILOT_NAMESPACE, PILOT_ROLES = 2026121964, ('CAL', 'HOLD', 'ALT')
SEED, STEPS, FIT_BATCH, SNAPSHOTS = 101, 400, 128, (100, 200, 400, 800)
EQUAL = 'TEMP_EQUAL_UPDATES'
CLOCK = 'TEMP_EQUAL_WALL_BUDGET'
LEARNED = ('TEMP', 'ALIGNED', 'SHUFFLED', 'MOMENT_CROSS', EQUAL, CLOCK)
CONTRASTS = {'ALIGNED': ('TEMP', EQUAL, CLOCK, 'SHUFFLED', 'MOMENT_CROSS'), 'SHUFFLED': ('TEMP', EQUAL),
             'MOMENT_CROSS': ('TEMP', EQUAL)}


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


def draw(role, n, days, tails='gaussian', namespace=NAMESPACE):
    """Draw role-isolated centered paths with stationary factors and fixed raw loadings.

    Another namespace redraws only CAL/HOLD/ALT; the law, LOADINGS and TRAIN/DEV/REF stay fixed.
    """
    if (role not in ROLES or tails not in ('gaussian', 't7') or min(n, days) < 1
            or (namespace != NAMESPACE and role not in PILOT_ROLES)):
        raise ValueError(f'invalid continuous draw: {(role, n, days, tails, namespace)}')
    rng = np.random.default_rng(np.random.SeedSequence([namespace, ROLES.index(role) + 1]))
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


@dataclass(frozen=True)
class FitSource:
    """Stream identity of the continuous TRAIN fit under its registered night_train generator key."""

    generator: str = LAW
    panel: int = 0
    namespace: int = NAMESPACE


def runner_data(train, static, device):
    """Derive unit-variance encoder coordinates from the existing centered TRAIN anchor."""
    scale = np.sqrt(np.diag(static))
    anchor = static / np.outer(scale, scale)
    common = CommonFit(scale=scale, coefficient=np.zeros((P, P)), intercept=np.zeros(P),
                       covariance=anchor, basis=None, market=None, ridge=None)
    return p3.TrainingData(FitSource(), common, None, 'STATIC', torch.device(device), train)


def learned_forecast(model, static, data):
    """Forecast from prior observations and convert encoder covariances back to raw units."""
    device = data.device
    scale = torch.as_tensor(data.common.scale, dtype=torch.float64, device=device)
    anchor = torch.as_tensor(data.common.covariance, dtype=scale.dtype, device=device)
    raw_anchor = torch.as_tensor(static, dtype=scale.dtype, device=device)
    outer = torch.outer(scale, scale)

    def forecast(values):
        x = torch.as_tensor(np.asarray(values, dtype=np.float64), device=device) / scale
        cov = p3.predict_windows(model, x, anchor.expand(*x.shape, P), batch=2048) * outer
        cov[:, :CONTEXT] = raw_anchor
        return cov.cpu().numpy()

    return forecast


def fit_learned(train, dev, static, artifacts, device, *, seed=SEED, steps=STEPS, batch_size=FIT_BATCH):
    """Fit every learned arm on centered TRAIN into a new directory; DEV only reports snapshot QML."""
    from .next_b import SpectralTemporal
    from .night_targets import moment_builder

    schedule = {'TEMP': (training.TEMP_800, steps), 'ALIGNED': (training.ALIGNED, steps),
                'SHUFFLED': (training.SHUFFLED, steps), 'MOMENT_CROSS': (training.MOMENT, steps),
                EQUAL: (training.TEMP_800, 2 * steps), CLOCK: (training.TEMP_800, 8 * steps)}
    artifacts = Path(artifacts)
    artifacts.mkdir(parents=True, exist_ok=False)
    data = runner_data(train, static, device)
    forecasts, fits, rows = {}, {}, []
    for name, (arm, updates) in schedule.items():
        started = perf_counter()
        model = SpectralTemporal(data.common.covariance, seed=seed)
        budget = fits['ALIGNED']['end_to_end_fit_seconds'] if name == CLOCK else None
        moment = moment_builder(data, data.raw, cross_products=True) if arm == training.MOMENT else None
        model, fitted = training.train_arm(data, data.raw, dev, arm, seed, artifacts / name, steps=updates,
                                           batch_size=batch_size, snapshot_steps=SNAPSHOTS, moment=moment,
                                           model=model, wall_deadline=started + budget if budget is not None else None)
        elapsed = perf_counter() - started
        final = next(row for row in fitted if row['fixed'])
        fits[name] = dict(fit_arm=arm, fit_seed=seed, fit_batch=batch_size, fit_input='TRAIN_CENTERED_AND_STANDARDIZED',
                          head='TRAIN_SPECTRAL_GROUP2', fit_updates=final['updates'], qml_updates=final['qml_step'],
                          pretext_updates=final['pretext_updates'],
                          encoder_sequence_steps=final['encoder_sequence_steps'],
                          fit_wall_seconds=final['train_wall_seconds'], end_to_end_fit_seconds=elapsed,
                          fit_budget_seconds=budget)
        forecasts[name] = learned_forecast(model.eval(), static, data)
        for row in fitted:
            row.pop('checkpoint')
            rows.append(dict(row, method=name, end_to_end_fit_seconds=elapsed, fit_budget_seconds=budget,
                             qml_units='TRAIN_STANDARDIZED'))
    return forecasts, fits, rows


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


def run(output, device, tails, n_null=256, n_alt=64, *, artifacts=None):
    """Fit controls once, calibrate on CAL and compare on common independent HOLD/ALT paths.

    With artifacts, also fit the learned arms into that new directory and score every arm on CAL/HOLD/ALT from
    the independent pilot namespace; TRAIN/DEV/REF, the controls and the dynamic reference are unchanged.
    """
    if min(n_null, n_alt) < BATCH or n_null % BATCH or n_alt % BATCH:
        raise ValueError(f'cohort sizes must be multiples of {BATCH}')
    learned = artifacts is not None
    if learned and tails != 'gaussian':
        raise ValueError('the learned pilot is Gaussian only; tail stress stays separate')
    namespace, label = (PILOT_NAMESPACE, 'l2_learned') if learned else (NAMESPACE, 'l2_continuous')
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
    controls, settings = fit_controls(train, dev, static)
    forecasts, fits, training_rows = dict(controls), {}, []
    if learned:
        learned_forecasts, fits, training_rows = fit_learned(train, dev, static, artifacts, device)
        forecasts.update(learned_forecasts)
    dev_qml = {key: valid_qml(dev, forecast(dev)) for key, forecast in forecasts.items()}
    reference = min((name for name in controls if name != 'STATIC'), key=dev_qml.__getitem__)
    cal, _ = _score(draw('CAL', n_null, T, tails, namespace), center, forecasts, directions, device)
    thresholds = {key: rank_boundary(values.max(axis=1), ALPHA)[0] for key, values in cal.items()}
    hold, hold_qml = _score(draw('HOLD', n_null, T, tails, namespace), center, forecasts, directions, device)
    fpr = {key: float((first_hits(hold[key], threshold) > 0).mean()) for key, threshold in thresholds.items()}
    base = draw('ALT', n_alt, T, tails, namespace)
    model_rows, metric_rows, pair_rows = [], [], []
    provenance = dict(law=LAW, namespace=NAMESPACE, tails=tails, epoch=T, first_score_day=CONTEXT + 1,
                      onset=ONSET, horizon=H, alpha=ALPHA, cal_paths=n_null, hold_paths=n_null,
                      location_j_proxy=J_PROXY, location_ref_j_proxy=ref_proxy, location_rank=RANK)
    if learned:
        provenance.update(mode='LEARNED_PILOT', draw_namespace=namespace, fit_namespace=NAMESPACE, fit_steps=STEPS)
    for name in forecasts:
        model_rows.append(dict(provenance, forecast=name, dev_qml=dev_qml[name], hold_qml=hold_qml[name],
                               dev_dynamic_reference=name == reference, **settings.get(name, {}), **fits.get(name, {})))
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
            for other in (reference, *CONTRASTS.get(name, ())):
                ref_key = (other, channel)
                if channel == target and key != ref_key:
                    diff = paired_contrast(event['loss'].mean(axis=1), by_key[ref_key]['loss'].mean(axis=1))
                    pair_rows.append(dict(info, reference=other, reference_fpr=fpr[ref_key],
                                          risk_comparable=risk_eligible(fpr[key], fpr[ref_key], alpha=ALPHA),
                                          **diff))
    output.mkdir(parents=True, exist_ok=True)
    tables = [('forecasts', model_rows), ('metrics', metric_rows), ('paired', pair_rows)]
    if learned:
        tables.append(('training', training_rows))
    for name, rows in tables:
        save_fair_csv(pd.DataFrame(rows), output / f'{label}_{name}.csv')


def main(argv=None):
    """Run the predeclared L2 baseline pilot, or the learned pilot when --learned-artifacts is given."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--tails', choices=('gaussian', 't7'), default='gaussian')
    parser.add_argument('--null-paths', type=int, default=256)
    parser.add_argument('--alt-bases', type=int, default=64)
    parser.add_argument('--learned-artifacts', type=Path,
                        help='new directory for learned fits; scores them on independent CAL/HOLD/ALT draws')
    args = parser.parse_args(argv)
    if args.learned_artifacts is not None and (args.tails != 'gaussian' or args.learned_artifacts.exists()):
        parser.error('the learned pilot needs Gaussian tails and a new artifact directory')
    run(args.output, args.device, args.tails, args.null_paths, args.alt_bases, artifacts=args.learned_artifacts)


if __name__ == '__main__':
    main()
