import argparse
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import torch
from torch import nn

from experiments.pca_ia_hapt_bridge import LAG, _linear
from jepadrift.pipelines import save_fair_csv

from . import next_l2_continuous as law
from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary
from .robust_signed import epoch_log_wealth, signed_log_factors
from .temporal import CONTEXT


NAMESPACE, K, ALPHA, SOFT = 2026122091, 4, .05, .30
STEPS, BATCH, RIDGE = 200, 128, .02
SUPPORT = ('HEAD', 'TAIL', 'DIFFUSE', 'RANDOM')
MODES = ('EMA_ALIGNED', 'EMA_SHUFFLED', 'FROZEN_RANDOM')
SCENARIOS = (('HEAD', .125, False), ('TAIL', .125, False), ('DIFFUSE', .05, False),
             ('RANDOM', .05, False), ('TAIL', .125, True))


def _past(paths):
    windows = np.lib.stride_tricks.sliding_window_view(paths, LAG, axis=1).swapaxes(-1, -2)
    return windows[:, CONTEXT - LAG:-1]


def _mask(priority):
    indices = np.argsort(-priority, axis=-1, kind='stable')[..., :K]
    output = np.zeros_like(priority, dtype=bool)
    np.put_along_axis(output, indices, True, axis=-1)
    return output


def _bet(projected, choices):
    if (choices.dtype != bool or choices.shape != projected.shape or not np.all(choices.sum(axis=-1) == K)):
        raise ValueError(f'expected exactly {K} fixed-identity axes per path and day')
    experts = signed_log_factors(np.where(choices, projected, 0.), soft=SOFT).swapaxes(1, 2)
    n, d, m = experts.shape
    per_axis = epoch_log_wealth(experts.reshape(n * d, m, 1)).reshape(n, d, m)
    return np.logaddexp.reduce(per_axis, axis=1) - np.log(d), per_axis.argmax(axis=1)


def _geometry(train):
    covariance = np.cov(train.reshape(-1, law.P), rowvar=False)
    eigen, axes = np.linalg.eigh(covariance)
    return axes[:, ::-1], np.sqrt(eigen[::-1])


def _inputs(z, models):
    lag = _past(z)
    trend = lag.mean(axis=-2)
    centered = lag - trend[..., None, :]
    cov = centered.swapaxes(-1, -2) @ centered / LAG
    analytic = np.linalg.solve(.75 * np.eye(law.P) + .25 * cov, trend[..., None])[..., 0]
    spread = np.zeros(law.P)
    spread[np.linspace(0, law.P - 1, K, dtype=int)] = 1.
    controls = {'FIXED_SPREAD': np.broadcast_to(spread, trend.shape), 'PAST_TOPK': abs(trend),
                'COV_RIDGE_RULE': abs(analytic)}
    learned = {'RIDGE_SUMMARY': np.concatenate((trend, np.log1p(cov.diagonal(axis1=-2, axis2=-1))), axis=-1),
               'MLP_RAW': lag.reshape(*lag.shape[:2], -1)}
    for mode, model in models.items():
        learned[f'MLP_{mode}'] = np.stack([model.encode(path)[0][CONTEXT - 1:-1] for path in z])
    return controls, learned


def _fit_head(inputs, goals, batch_indices, ridge):
    inputs = inputs.reshape(-1, inputs.shape[-1])
    goals = goals.reshape(-1, goals.shape[-1])
    mean, std = inputs.mean(axis=0), np.maximum(inputs.std(axis=0), 1e-8)
    inputs = (inputs - mean) / std
    if ridge:
        design = np.c_[np.ones(len(inputs)), inputs]
        coef = np.linalg.solve(design.T @ design + RIDGE * len(inputs) * np.eye(design.shape[1]), design.T @ goals)

        def predict(x):
            return ((x - mean) / std) @ coef[1:] + coef[0]

        return predict, coef.size

    gen = torch.Generator().manual_seed(NAMESPACE)
    width = 32
    model = nn.Sequential(_linear(inputs.shape[-1], width, gen), nn.GELU(), _linear(width, law.P, gen))
    x = torch.as_tensor(inputs, dtype=torch.float32)
    y = torch.tensor(goals, dtype=torch.float32)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    for ix in batch_indices:
        loss = (model(x[ix]) - y[ix]).square().mean()
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()

    @torch.no_grad()
    def predict(values):
        return model(torch.as_tensor((values - mean) / std, dtype=torch.float32)).double().numpy()

    return predict, sum(param.numel() for param in model.parameters())


def _direction(support, n, role):
    rng = np.random.default_rng(np.random.SeedSequence([NAMESPACE, role, SUPPORT.index(support)]))
    included = {'HEAD': np.arange(law.P // 4), 'TAIL': np.arange(3 * law.P // 4, law.P),
                'DIFFUSE': np.arange(law.P)}
    priority = rng.random((n, law.P))
    if support == 'RANDOM':
        mask = _mask(priority)
    else:
        mask = np.broadcast_to(np.isin(np.arange(law.P), included[support]), (n, law.P))
    signs = 2 * rng.integers(2, size=mask.shape) - 1
    return mask * signs / np.sqrt(mask.sum(axis=1, keepdims=True))


def _training(train, dev, models):
    rng = np.random.default_rng(np.random.SeedSequence([NAMESPACE, 17]))
    _, fit = _inputs(train, models)
    directions = np.concatenate([_direction(support, len(dev) // len(SUPPORT), 1) for support in SUPPORT])
    shifted = dev.copy()
    shifted[:, law.ONSET - 1:] += np.sqrt(.10) * directions[:, None, :]
    _, altered = _inputs(shifted, models)
    first = law.ONSET + LAG - 1 - CONTEXT
    supervised = {k: v[:, first:] for k, v in altered.items()}
    goals = np.broadcast_to((directions != 0)[:, None, :], supervised['MLP_RAW'].shape[:2] + (law.P,))
    fits, history = {}, []
    for regime, features, targets in (('NORMAL', fit, -np.log1p(train[:, CONTEXT:] ** 2)),
                                      ('DEV_DRIFT', supervised, goals)):
        pairs = int(np.prod(targets.shape[:2]))
        batches = rng.integers(pairs, size=(STEPS, BATCH))
        for arm, x in features.items():
            start = perf_counter()
            ridge = arm == 'RIDGE_SUMMARY'
            head, parameters = _fit_head(x, targets, batches, ridge)
            fits[regime, arm] = head
            history.append(dict(regime=regime, arm=arm, pairs=pairs, input_dimension=x.shape[-1],
                                parameters=parameters, updates=0 if ridge else STEPS,
                                head_wall_seconds=perf_counter() - start))
    return fits, history


def _scores(z, models, heads, direction=None):
    rule, learned = _inputs(z, models)
    choices = {('RULE', label): x for label, x in rule.items()}
    choices.update({(regime, label): head(learned[label]) for (regime, label), head in heads.items()})
    output = {}
    start = law.ONSET - 1 - CONTEXT
    for key, priority in choices.items():
        mask = _mask(priority)
        wealth, winner = _bet(z[:, CONTEXT:], mask)
        churn = (mask[:, 1:] != mask[:, :-1]).sum(axis=-1).mean() / (2 * K)
        retention = inclusion = None
        if direction is not None:
            seen = mask[:, start:start + law.H]
            retention = (seen * direction[:, None, :] ** 2).sum(axis=-1).mean()
            inclusion = np.any(seen & (direction[:, None, :] != 0), axis=-1).mean()
        output[key] = wealth, winner, dict(churn=churn, diagonal_signal_share=retention, support_included=inclusion)
    return output


def run(output, n_null, n_alt, pretext_steps):
    """Use lagged representations only to select predictable raw innovation axes."""
    from experiments.robust_ema_jepa import fit_jepa
    from .robust_latent_stress import run as score_latents

    started = perf_counter()
    law._configure('cpu')
    raw = law.draw('TRAIN', 48, 375, 't7')
    axes, scale = _geometry(raw)
    train = (raw @ axes) / scale
    dev = (law.draw('DEV', 32, 375, 't7') @ axes) / scale
    models, pretext_time = {}, {}
    for mode in (*MODES, 'MOMENT_CROSS'):
        before = perf_counter()
        models[mode] = fit_jepa(list(train), K, mode=mode, steps=pretext_steps, seed=3, horizons=(1, 4, 16))
        pretext_time[f'MLP_{mode}'] = perf_counter() - before
    selector_models = {mode: models[mode] for mode in MODES}
    heads, training = _training(train, dev, selector_models)
    for info in training:
        info['pretext_seconds'] = pretext_time.get(info['arm'], 0.)
        info['pretext_updates'] = pretext_steps if info['arm'] in pretext_time else 0

    def evaluate(x, direction=None):
        return _scores((x @ axes) / scale, selector_models, heads, direction)

    def draw(role, n):
        return law.draw(role, n, law.T, 't7', NAMESPACE)

    def rotate(x):
        return law.alternative(x, law.CORRELATION, np.zeros(law.P))[0]

    cal_raw = draw('CAL', n_null)
    cases = {'CLEAN': evaluate(cal_raw), 'COV_ROTATE': evaluate(rotate(cal_raw))}
    cuts = {key: max(rank_boundary(rows[key][0].max(axis=1), ALPHA)[0] for rows in cases.values())
            for key in cases['CLEAN']}
    hold = draw('HOLD', n_null)
    metrics, paired = [], []

    def collect(role, case, rows, support=None, magnitude=None, signs=1):
        exits = {key: first_hits(values[0], cuts[key]) for key, values in rows.items()}
        events = {key: event_outcomes(np.where(day > 0, day + CONTEXT, -1).reshape(-1, signs))
                  for key, day in exits.items()}
        for key, (_, experts, extras) in rows.items():
            day, event = exits[key], events[key]
            hit = day > 0
            winner = experts[np.flatnonzero(hit), day[hit] - 1] % law.P
            delay = event['lag'] + 1
            alt = role == 'ALT'
            loss = np.where(event['hit'], delay, law.H)
            row = dict(regime=key[0], arm=key[1], role=role, case=case, support=support, gaussian_j_proxy=magnitude,
                       namespace=NAMESPACE, burn=CONTEXT, epoch=law.T, onset=law.ONSET, horizon=law.H, alpha=ALPHA,
                       cal_paths=n_null, paths=len(day) // signs, signs=signs, threshold=cuts[key], raw_rank=K)
            reference = (key[0] if key[0] != 'RULE' else 'NORMAL', 'MLP_RAW')
            metrics.append(dict(row, **extras, alarm=hit.mean(), prealarm=event['prealarm'].mean(),
                                post_onset=(event['alarm'] & ~event['prealarm']).mean(),
                                dominant_axis=np.bincount(winner, minlength=law.P).argmax() if len(winner) else None,
                                recall=event['hit'].mean() if alt else None, capped_loss=loss.mean() if alt else None,
                                conditional_delay=np.nanmean(delay) if alt and event['hit'].any() else None))
            if reference == key:
                continue
            peer = events[reference]
            if alt:
                other = np.where(peer['hit'], peer['lag'] + 1, law.H)
                diff = paired_contrast(loss.mean(axis=1), other.mean(axis=1))
            else:
                diff = paired_contrast(event['alarm'][:, 0], peer['alarm'][:, 0], binary=True)
            paired.append(dict(row, reference_regime=reference[0], reference=reference[1],
                               metric='CAPPED_LOSS' if alt else 'RISK', **diff))

    collect('HOLD', 'CLEAN', evaluate(hold))
    collect('HOLD', 'COV_ROTATE', evaluate(rotate(hold)))
    base = draw('ALT', n_alt)
    for support, strength, rotated in SCENARIOS:
        direction = _direction(support, n_alt, 2)
        shift = ((direction * scale) @ axes.T)[:, None] * np.sqrt(2 * strength)
        certain = rotate(base) if rotated else base
        changed = np.repeat(certain[:, None], 2, axis=1)
        changed[:, 0, law.ONSET - 1:] += shift
        changed[:, 1, law.ONSET - 1:] -= shift
        rows = evaluate(changed.reshape(-1, law.T, law.P), np.repeat(direction, 2, axis=0))
        collect('ALT', 'COV_ROTATE' if rotated else 'CLEAN', rows, support, strength, 2)

    output.mkdir(parents=True, exist_ok=True)
    elapsed = perf_counter() - started
    for label, values in (('metrics', metrics), ('pairs', paired), ('training', training)):
        save_fair_csv(pd.DataFrame(values).assign(wall_seconds=elapsed), output / f'r3_{label}.csv')
    score_latents(output, train, axes, scale, models, n_null, n_alt, K)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--null-paths', type=int, default=256)
    parser.add_argument('--alt-bases', type=int, default=64)
    parser.add_argument('--pretext-steps', type=int, default=200)
    args = parser.parse_args()
    if args.null_paths < 19 or min(args.alt_bases, args.pretext_steps) < 2:
        parser.error('need at least 19 CAL paths, two ALT bases and two pretext steps')
    run(args.output, args.null_paths, args.alt_bases, args.pretext_steps)
