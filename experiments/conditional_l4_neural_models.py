"""Neural conditional-correlation forecasters fitted on observed null TRAIN rows.

Trained arms share the encoder initialization, batch order and epoch cap. TRAIN supplies every statistic, update and
readout; DEV only chooses among checkpoints and bounds the training horizon.
Outcomes are assumed to have unit marginal variance, so the conditional mean of y1*y2 is the correlation.
"""
import argparse
import json
import platform
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

R_MAX, CHUNK, FLOOR = .95, 8192, 1e-6
LEARNING_RATE, WEIGHT_DECAY, RIDGE = 3e-3, 1e-2, 1e-3
PATIENCE = 10
PRIORITY = (1.5, .75, .75)
WEIGHTS = dict(qml=1., prediction=1., reconstruction=1., context_variance=1., context_covariance=.04,
               target_variance=1., target_covariance=.04)
JEPA = (f'MSE to stopped g(T) + linear reconstruction of T from g(T) weighted {PRIORITY}'
        ' + variance/covariance terms on f and g')
OBJECTIVES = dict(
    DIRECT_MLP='end-to-end Gaussian QML at r=.95*tanh(head(f(c)))',
    FIXED_MOMENT_PREDICTOR='MSE to fixed normalized T + variance/covariance terms on f; frozen ridge probe',
    QUADRATIC_JEPA=JEPA + '; frozen ridge probe',
    SHUFFLED=JEPA + '; one fixed permutation of TRAIN T; frozen ridge probe on original pairs',
    RANDOM_FROZEN='untrained initial encoder; frozen ridge probe',
    PCA_FROZEN='leading TRAIN context components; frozen ridge probe')
ARMS = tuple(OBJECTIVES)
TRAINED = ARMS[:4]
GROUPS = (ARMS[:1], ARMS[1:2], ARMS[2:4])
DEV_OBJECTIVE = 'DEV Gaussian QML of the forecaster; any ridge probe is refitted on original TRAIN pairs per score'


def network(sizes, rng, device):
    """GELU MLP initialized from a NumPy generator without using global PRNG state."""
    layers = []
    for a, b in zip(sizes, sizes[1:]):
        layer = nn.utils.skip_init(nn.Linear, a, b, device=device)
        with torch.no_grad():
            layer.weight.copy_(torch.as_tensor(rng.normal(0, a ** -.5, (b, a))))
            layer.bias.copy_(torch.as_tensor(rng.uniform(-1, 1, b)))
        layers += [layer, nn.GELU()]
    nn.init.zeros_(layers[-2].bias)
    return nn.Sequential(*layers[:-1])


def build(arm, p, latent_dim, width, streams, device):
    """Modules of one arm; equal streams give equal initial encoders across neural arms."""
    encoder, head, target = (np.random.default_rng(s) for s in streams[:3])
    sizes = (p, min(p, latent_dim)) if arm == 'PCA_FROZEN' else (p, width, latent_dim)
    nets = nn.ModuleDict(dict(encoder=network(sizes, encoder, device)))
    if arm == 'DIRECT_MLP':
        nets['head'] = network((latent_dim, 1), head, device)
    elif arm == 'FIXED_MOMENT_PREDICTOR':
        nets['head'] = network((latent_dim, width, 3), head, device)
    elif arm in TRAINED:
        nets['head'] = network((latent_dim, width, latent_dim), head, device)
        nets['target'] = network((3, width, latent_dim), target, device)
        nets['decoder'] = network((latent_dim, 3), target, device)
    return nets


def spread(z):
    """VICReg variance hinge and off-diagonal covariance penalty."""
    z = z - z.mean(0)
    covariance = z.T @ z / (len(z) - 1)
    diagonal = covariance.diagonal()
    off = covariance - torch.diag(diagonal)
    return F.relu(1 - torch.sqrt(diagonal + 1e-4)).mean(), off.square().sum() / z.shape[1]


def losses(arm, nets, x, y, t):
    """Unweighted objective terms of one batch; latent prediction never trains the target network."""
    z = nets['encoder'](x)
    out = nets['head'](z)
    if arm == 'DIRECT_MLP':
        r = R_MAX * torch.tanh(out[:, 0])
        quadratic = (y.square().sum(-1) - 2 * r * y.prod(-1)) / (1 - r * r)
        return dict(qml=.5 * (torch.log1p(-r * r) + quadratic).mean())
    variance, covariance = spread(z)
    terms = dict(context_variance=variance, context_covariance=covariance)
    if arm == 'FIXED_MOMENT_PREDICTOR':
        return dict(prediction=F.mse_loss(out, t), **terms)
    g = nets['target'](t)
    variance, covariance = spread(g)
    rebuilt = (nets['decoder'](g) - t).square() * t.new_tensor(PRIORITY)
    return dict(prediction=F.mse_loss(out, g.detach()), reconstruction=rebuilt.mean(),
                target_variance=variance, target_covariance=covariance, **terms)


def train_epoch(arm, nets, optimizer, rng, x, y, t, batches):
    """Run AdamW on near-equal batches covering every TRAIN row once; return the mean of each term."""
    totals = {}
    for rows in np.array_split(rng.permutation(len(x)), batches):
        index = torch.as_tensor(rows, device=x.device)
        terms = losses(arm, nets, x[index], y[index], t[index])
        optimizer.zero_grad()
        sum(WEIGHTS[k] * v for k, v in terms.items()).backward()
        optimizer.step()
        for k, v in terms.items():
            totals[k] = totals.get(k, 0) + v.detach() * len(rows)
    return {k: float(v) / len(x) for k, v in totals.items()}


def train(nets, x, y, targets, batches, epochs, stream, score):
    """Train a group of arms in lockstep and restore each arm's own checkpoint with the lowest score.

    All arms get the same batch order and number of updates and scores. Training stops at the cap, or once every arm
    has gone PATIENCE epochs without a new best. The untrained state is no candidate, so one epoch leaves no choice.
    """
    runs, reason = {}, 'epoch cap'
    for arm in nets:
        optimizer = torch.optim.AdamW(nets[arm].parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
        runs[arm] = dict(optimizer=optimizer, rng=np.random.default_rng(stream), history={}, scores=[], seconds=0.)
    for epoch in range(1, epochs + 1):
        for arm, run in runs.items():
            start = time.perf_counter()
            means = train_epoch(arm, nets[arm], run['optimizer'], run['rng'], x, y, targets[arm], batches)
            value = score(arm) if np.isfinite(list(means.values())).all() else np.nan
            if not np.isfinite(value):
                raise FloatingPointError(f'{arm} training diverged')
            for k, v in means.items():
                run['history'].setdefault(k, []).append(v)
            if value < min(run['scores'], default=np.inf):
                run.update(chosen=epoch, state={k: v.clone() for k, v in nets[arm].state_dict().items()})
            run['scores'].append(value)
            run['seconds'] += time.perf_counter() - start
        if all(epoch - run['chosen'] >= PATIENCE for run in runs.values()):
            reason = 'DEV patience'
            break
    for arm, run in runs.items():
        nets[arm].load_state_dict(run['state'])
        run.update(epochs=epoch, reason=reason)
    return runs


def infer(net, values):
    """Chunked inference returning a float64 NumPy array."""
    with torch.no_grad():
        return np.concatenate([net(part).cpu().numpy() for part in values.split(CHUNK)]).astype(float)


def ridge_probe(z, target):
    """Fixed-penalty linear readout on standardized latents; constant latents are ignored."""
    mean, sd, centre = z.mean(0), z.std(0), target.mean()
    scale = np.where(sd > FLOOR, 1 / np.maximum(sd, FLOOR), 0.)
    s = (z - mean) * scale
    weight = np.linalg.solve(s.T @ s / len(s) + RIDGE * np.eye(s.shape[1]), s.T @ (target - centre) / len(s))
    return lambda q: centre + ((q - mean) * scale) @ weight


def make_forecaster(net, readout, mean, sd, device):
    """Bounded forecaster reading preceding contexts only."""
    def forecaster(c):
        c = np.asarray(c, float)
        if c.ndim == 0 or c.shape[-1] != len(mean) or not np.isfinite(c).all():
            raise ValueError(f'contexts must be finite with last dimension {len(mean)}')
        rows = torch.as_tensor((c.reshape(-1, len(mean)) - mean) / sd, dtype=torch.float32, device=device)
        return np.clip(readout(infer(net, rows)), -R_MAX, R_MAX).reshape(c.shape[:-1])
    return forecaster


def outcome_moments(y):
    """T(Y) = [y1*y2, y1^2-1, y2^2-1]."""
    return np.stack([y[:, 0] * y[:, 1], y[:, 0] ** 2 - 1, y[:, 1] ** 2 - 1], 1)


def gaussian_qml(y, r):
    """Mean Gaussian QML of outcomes at correlations r, up to a constant."""
    quadratic = ((y ** 2).sum(1) - 2 * r * y.prod(1)) / (1 - r * r)
    return float(.5 * (np.log1p(-r * r) + quadratic).mean())


def r_squared(truth, prediction):
    """One minus mean squared error over mean variance."""
    return float(1 - ((truth - prediction) ** 2).mean() / max(truth.var(0).mean(), 1e-12))


def correlation(a, b):
    """Pearson correlation, or zero when either input is constant."""
    scale = a.std() * b.std()
    return float(((a - a.mean()) * (b - b.mean())).mean() / scale) if scale > 1e-12 else 0.


def participation(z):
    """Covariance spectrum participation ratio, or zero for a collapsed latent."""
    z = z - z.mean(0)
    covariance = z.T @ z / len(z)
    return float(np.trace(covariance) ** 2 / max((covariance ** 2).sum(), 1e-24))


def fit_models(x, y, x_dev, y_dev, *, latent_dim, width, batch_size, epochs, seed, device):
    """Fit all arms on null TRAIN rows and return (models, diagnostics); DEV only selects checkpoints."""
    x, y, x_dev, y_dev = (np.asarray(v, float) for v in (x, y, x_dev, y_dev))
    for c, outcomes in ((x, y), (x_dev, y_dev)):
        if c.ndim != 2 or outcomes.shape != (len(c), 2) or not (np.isfinite(c).all() and np.isfinite(outcomes).all()):
            raise ValueError('need finite contexts (n,p) and outcomes (n,2)')
    if x.shape[1] != x_dev.shape[1] or len(x) < 8 or len(x_dev) < 2:
        raise ValueError('need matching context widths, at least 8 TRAIN rows and 2 DEV rows')
    if latent_dim < 2 or width < 1 or batch_size < 4 or epochs < 1:
        raise ValueError('need latent_dim >= 2, width >= 1, batch_size >= 4 and epochs >= 1')
    device = torch.device(device)

    def tensor(values):
        return torch.as_tensor(values, dtype=torch.float32, device=device)
    mean, sd = x.mean(0), np.maximum(x.std(0), FLOOR)
    t, t_dev = outcome_moments(y), outcome_moments(y_dev)
    product, product_dev = t[:, 0], t_dev[:, 0]
    t_mean, t_sd = t.mean(0), np.maximum(t.std(0), FLOOR)
    t_dev = (t_dev - t_mean) / t_sd
    inputs, inputs_dev = tensor((x - mean) / sd), tensor((x_dev - mean) / sd)
    outcomes, targets = tensor(y), tensor((t - t_mean) / t_sd)
    streams = np.random.SeedSequence(seed).spawn(5)
    permutation = torch.as_tensor(np.random.default_rng(streams[4]).permutation(len(x)), device=device)
    batches = -(-len(x) // batch_size)
    built, seconds, runs = {}, {}, {}
    untrained = dict(history={}, scores=[], chosen=0, epochs=0, reason='untrained', seconds=0.)

    def forecaster(arm):
        """Current weights of one arm behind a readout fitted on original TRAIN pairs only."""
        encoder = built[arm]['encoder']
        if arm == 'DIRECT_MLP':
            net = nn.Sequential(encoder, built[arm]['head'])
            return make_forecaster(net, lambda v: R_MAX * np.tanh(v[:, 0]), mean, sd, device)
        return make_forecaster(encoder, ridge_probe(infer(encoder, inputs), product), mean, sd, device)

    def score(arm):
        """Declared DEV objective on original, unshuffled DEV pairs."""
        return gaussian_qml(y_dev, forecaster(arm)(x_dev))
    for arm in ARMS:
        start = time.perf_counter()
        built[arm] = build(arm, x.shape[1], latent_dim, width, streams, device)
        if arm == 'PCA_FROZEN':
            weight = built[arm]['encoder'][0].weight
            weight.data.copy_(torch.linalg.eigh(inputs.T @ inputs)[1].flip(1)[:, :len(weight)].T)
        seconds[arm] = time.perf_counter() - start
    for group in GROUPS:
        paired = {arm: targets[permutation] if arm == 'SHUFFLED' else targets for arm in group}
        nets = {arm: built[arm] for arm in group}
        runs.update(train(nets, inputs, outcomes, paired, batches, epochs, streams[3], score))
    models, diagnostics = {}, {}
    for arm, nets in built.items():
        start, run, trained = time.perf_counter(), runs.get(arm, untrained), arm in TRAINED
        nets.requires_grad_(False)
        models[arm] = forecaster(arm)
        seconds[arm] += run['seconds'] + time.perf_counter() - start
        encoder = nets['encoder']
        count = sum(v.numel() for v in nets.parameters())
        probed_count = sum(v.numel() for v in encoder.parameters()) + encoder[-1].out_features + 1
        forecast_count = count if arm == 'DIRECT_MLP' else probed_count
        forecast, z_dev = models[arm](x_dev), infer(encoder, inputs_dev)
        row = dict(
            objective=OBJECTIVES[arm], dev_objective=DEV_OBJECTIVE if trained else 'none',
            selection='lowest DEV objective over completed epochs' if trained else 'none',
            epoch_cap=epochs if trained else 0, epochs=run['epochs'], chosen_epoch=run['chosen'],
            stop_reason=run['reason'], patience=PATIENCE if trained else 0, dev_evaluations=len(run['scores']),
            dev_objective_history=run['scores'], steps=run['epochs'] * batches,
            pretrain_rows_seen=run['epochs'] * len(x), probe_rows=0 if arm == 'DIRECT_MLP' else len(x),
            batch_size=batch_size, optimizer='AdamW' if trained else 'none', learning_rate=LEARNING_RATE,
            weight_decay=WEIGHT_DECAY, probe_ridge=RIDGE, parameters_trained=count if trained else 0,
            parameters_forecast=forecast_count, fit_seconds=seconds[arm], dev_qml=gaussian_qml(y_dev, forecast),
            dev_product_r2=r_squared(product_dev, forecast), dev_product_correlation=correlation(product_dev, forecast),
            dev_latent_sd=z_dev.std(0).tolist(), dev_latent_participation=participation(z_dev),
            **{f'weight_{k}': WEIGHTS[k] for k in run['history']},
            **{f'train_{k}': v for k, v in run['history'].items()})
        if 'target' in nets:
            g, g_dev = infer(nets['target'], targets), infer(nets['target'], tensor(t_dev))
            rebuilt = infer(nets['decoder'], tensor(g_dev))
            predicted = infer(nets['head'], tensor(z_dev))
            row.update(
                dev_target_latent_sd=g_dev.std(0).tolist(), dev_target_latent_participation=participation(g_dev),
                dev_reconstruction_r2=[r_squared(t_dev[:, j], rebuilt[:, j]) for j in range(3)],
                dev_target_product_readout_r2=r_squared(product_dev, ridge_probe(g, product)(g_dev)),
                dev_latent_prediction_r2=r_squared(g_dev, predicted))
        diagnostics[arm] = row
    return models, diagnostics


def smoke_cuda(path):
    """Check one CUDA update and an NPZ round trip at a new path; return a process exit code."""
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA is unavailable')
    rng, device = np.random.default_rng(0), torch.device('cuda')
    net = network((4, 16, 1), rng, device)
    x = torch.as_tensor(rng.standard_normal((64, 4)), dtype=torch.float32, device=device)
    before = [v.detach().clone() for v in net.parameters()]
    optimizer = torch.optim.AdamW(net.parameters(), lr=LEARNING_RATE)
    loss = net(x).square().mean()
    loss.backward()
    finite = bool(torch.isfinite(loss)) and all(bool(torch.isfinite(v.grad).all()) for v in net.parameters())
    optimizer.step()
    update = max(float((v.detach() - old).abs().max()) for v, old in zip(net.parameters(), before))
    output = infer(net, x)
    with open(path, 'xb') as handle:
        np.savez(handle, output=output)
    with np.load(path) as saved:
        round_trip = bool(np.array_equal(saved['output'], output))
    ok = finite and bool(np.isfinite(output).all()) and np.isfinite(update) and update > 0 and round_trip
    print(json.dumps(dict(python=platform.python_version(), torch=torch.__version__, numpy=np.__version__,
                          cuda=torch.version.cuda, device=torch.cuda.get_device_name(device), loss=float(loss),
                          finite_forward_backward=finite, max_update=update, npz_round_trip=round_trip, ok=bool(ok))))
    return 0 if ok else 1


def main(argv=None):
    """Run the CUDA smoke check from the command line."""
    parser = argparse.ArgumentParser(description='CUDA runtime check on small synthetic inputs')
    parser.add_argument('--smoke-cuda', required=True, metavar='NEW.npz', help='output path that does not exist')
    return smoke_cuda(parser.parse_args(argv).smoke_cuda)


if __name__ == '__main__':
    sys.exit(main())
