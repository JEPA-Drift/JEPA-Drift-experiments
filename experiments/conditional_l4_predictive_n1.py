"""Exploratory readout and initialization intervention on frozen L4-C2 networks in fixed strong p=8 worlds."""
import argparse
import math
import os
import sys
import time
from functools import partial
from types import SimpleNamespace

import numpy as np
import torch
from torch import nn

from experiments import conditional_l4_context as C
from experiments import conditional_l4_matched as T
from experiments import conditional_l4_neural as N
from experiments import conditional_l4_neural_models as M
from experiments.jepa_cond.audit_metrics import rank_boundary

JEPA_READOUTS = ('Z_RIDGE', 'PRED_LATENT_RIDGE', 'PRED_DECODE', 'Z_NONLINEAR_PROBE')
READOUTS = dict(DIRECT_MLP=('ORIGINAL_HEAD', 'Z_RIDGE'), FIXED_MOMENT_PREDICTOR=('Z_RIDGE', 'PRED_PRODUCT'),
                QUADRATIC_JEPA=JEPA_READOUTS, SHUFFLED=JEPA_READOUTS, RANDOM_FROZEN=('Z_RIDGE', 'Z_NONLINEAR_PROBE'))
GROUPS = (*M.GROUPS, ('RANDOM_FROZEN',))
ERRORS = (*N.NUMERIC_ERRORS, RuntimeError)
SMOKE = dict(world=[9000], train=[256], dev=128, cal=100, hold=4, alt=4, init=[0], epochs=2, probe_epochs=2)
DEFINITIONS = dict(
    ORIGINAL_HEAD='.95*tanh of the jointly trained DIRECT head',
    Z_RIDGE='historical fixed ridge on f(c)',
    PRED_LATENT_RIDGE='historical fixed ridge on the predicted target latent h(f(c))',
    PRED_DECODE='product coordinate of decoder(h(f(c))), TRAIN normalization inverted, clipped',
    PRED_PRODUCT='product coordinate of the FIXED head, TRAIN normalization inverted, clipped',
    Z_NONLINEAR_PROBE='one-hidden-layer GELU probe on TRAIN-standardized f(c), QML at .95*tanh, DEV QML checkpoint',
    ARM_DIAGNOSTICS='latent moments on DEV and HOLD; no forecast',
    NATIVE='reference forecast without a neural readout')
ROLES = 'TRAIN fits; DEV selects checkpoints only; CAL sets cutoffs; HOLD, ALT, TWIN and true r evaluate only'
LIMITATIONS = (
    'historical worlds 0 and 1 are reused as fixed mechanism interventions, not fresh confirmation',
    'init keys share cohorts, batch order and shuffle; they are not independent data replications',
    'DEV metrics are optimistic where DEV chose a checkpoint; the common alpha is nominal, not attained risk',
    'SHUFFLED latent prediction is scored here on original pairs')


def seed_streams(init, order, shuffle):
    """Local streams: networks and probe depend on init only, batch orders and shuffle on their fixed keys."""
    def sequence(tag, key):
        return np.random.SeedSequence([tag, key])
    return dict(nets=sequence(0, init).spawn(3), probe=sequence(1, init), order=sequence(2, order),
                probe_order=sequence(3, order), shuffle=sequence(4, shuffle))


def prepare(x, y, x_dev, y_dev, device):
    """TRAIN-normalized tensors and original observed rows; true correlations are not accepted."""
    def tensor(values):
        return torch.as_tensor(values, dtype=torch.float32, device=device)
    t, mean, sd = M.outcome_moments(y), x.mean(0), np.maximum(x.std(0), M.FLOOR)
    t_mean, t_sd = t.mean(0), np.maximum(t.std(0), M.FLOOR)
    return SimpleNamespace(
        device=device, tensor=tensor, mean=mean, sd=sd, t_mean=t_mean, t_sd=t_sd, product=t[:, 0], x_dev=x_dev,
        y_dev=y_dev, inputs=tensor((x - mean) / sd), outcomes=tensor(y), targets=tensor((t - t_mean) / t_sd))


def count(module):
    """Number of scalar parameters."""
    return sum(v.numel() for v in module.parameters())


def squash(v):
    """Historical DIRECT bound on one raw output column."""
    return M.R_MAX * np.tanh(v[:, 0])


def bounded(data, net, readout=None):
    """Context-only bounded forecaster; the default readout is the historical ridge on original TRAIN pairs."""
    readout = readout or M.ridge_probe(M.infer(net, data.inputs), data.product)
    return M.make_forecaster(net, readout, data.mean, data.sd, data.device)


def fit_group(data, group, keys, *, latent_dim, width, batch_size, epochs):
    """Train one historical lockstep group from scratch; return frozen selected networks and fit records."""
    rows = len(data.inputs)
    nets = {arm: M.build(arm, data.inputs.shape[1], latent_dim, width, keys['nets'], data.device) for arm in group}
    permutation = torch.as_tensor(np.random.default_rng(keys['shuffle']).permutation(rows), device=data.device)
    targets = {arm: data.targets[permutation] if arm == 'SHUFFLED' else data.targets for arm in group}
    batches, runs = -(-rows // batch_size), {}

    def score(arm):
        encoder = nets[arm]['encoder']
        direct = arm == 'DIRECT_MLP'
        model = bounded(data, nn.Sequential(encoder, nets[arm]['head']), squash) if direct else bounded(data, encoder)
        return M.gaussian_qml(data.y_dev, model(data.x_dev))
    if group[0] in M.TRAINED:
        runs = M.train(nets, data.inputs, data.outcomes, targets, batches, epochs, keys['order'], score)
    records = {}
    for arm in group:
        nets[arm].requires_grad_(False)
        run = runs.get(arm, dict(epochs=0, chosen=0, reason='untrained', seconds=0., scores=[]))
        records[arm] = dict(
            epochs=run['epochs'], chosen_epoch=run['chosen'], stop_reason=run['reason'],
            pretrain_updates=run['epochs'] * batches, pretrain_seconds=run['seconds'],
            dev_objective=min(run['scores'], default=None), dev_candidates=len(run['scores']),
            parameters_pretrained=count(nets[arm]) if runs else 0)
    return nets, records


def fit_probe(data, encoder, keys, *, width, batch_size, epochs):
    """Fit the nonlinear probe for a fixed update count on frozen latents; return model, head and record."""
    if not 1 <= epochs <= M.PATIENCE:
        raise ValueError('probe epochs above the historical patience would allow unequal updates')
    z, arm = M.infer(encoder, data.inputs), 'DIRECT_MLP'
    mean, sd = z.mean(0), z.std(0)
    scale = np.where(sd > M.FLOOR, 1 / np.maximum(sd, M.FLOOR), 0.)
    head = M.network((z.shape[1], width, 1), np.random.default_rng(keys['probe']), data.device)

    def standardize(v):
        return data.tensor((v - mean) * scale)
    model = bounded(data, encoder, lambda v: squash(M.infer(head, standardize(v))))
    batches = -(-len(z) // batch_size)
    run = M.train({arm: nn.ModuleDict(dict(encoder=nn.Identity(), head=head))}, standardize(z), data.outcomes,
                  {arm: data.targets}, batches, epochs, keys['probe_order'],
                  lambda _: M.gaussian_qml(data.y_dev, model(data.x_dev)))[arm]
    head.requires_grad_(False)
    return model, head, dict(probe_updates=run['epochs'] * batches, probe_candidates=len(run['scores']),
                             probe_chosen_epoch=run['chosen'], probe_dev_objective=min(run['scores']))


def fit_readout(data, readout, nets, keys, probe):
    """Return one bounded context-only forecaster on frozen networks and its cost record."""
    start, net, fitted, record = time.perf_counter(), nets['encoder'], 0, dict(probe_updates=0)
    if readout == 'Z_NONLINEAR_PROBE':
        model, head, record = fit_probe(data, net, keys, **probe)
        fitted = count(head)
    elif readout in ('Z_RIDGE', 'PRED_LATENT_RIDGE'):
        fitted = net[-1].out_features + 1
        net = net if readout == 'Z_RIDGE' else nn.Sequential(net, nets['head'])
        model = bounded(data, net)
    elif readout == 'ORIGINAL_HEAD':
        net = nn.Sequential(net, nets['head'])
        model = bounded(data, net, squash)
    else:
        net = nn.Sequential(net, nets['head'], *([nets['decoder']] if readout == 'PRED_DECODE' else []))
        model = bounded(data, net, lambda v: data.t_mean[0] + data.t_sd[0] * v[:, 0])
    return model, dict(record, parameters_readout=fitted, parameters_forecast=count(net) + fitted,
                       readout_seconds=time.perf_counter() - start)


def latent_moments(name, z):
    """Per-coordinate variances and descending covariance eigenvalues as JSON."""
    covariance = np.cov(z, rowvar=False)
    return {f'{name}_variance': N.dumps(np.diag(covariance)),
            f'{name}_spectrum': N.dumps(np.linalg.eigvalsh(covariance)[::-1])}


def latent_rows(data, arm, nets, observed):
    """Offline DEV and HOLD latent aggregates on original pairs."""
    rows = []
    for role in ('DEV', 'HOLD'):
        x, y = (v.reshape(-1, v.shape[-1]) for v in observed[role])
        z = M.infer(nets['encoder'], data.tensor((x - data.mean) / data.sd))
        target = t = (M.outcome_moments(y) - data.t_mean) / data.t_sd
        row = dict(table='LATENT', arm=arm, role=role, n_rows=len(x), **latent_moments('context', z))
        if 'target' in nets:
            target = M.infer(nets['target'], data.tensor(t))
            rebuilt = M.infer(nets['decoder'], data.tensor(target))
            row['reconstructed_product_r2'] = M.r_squared(t[:, 0], rebuilt[:, 0])
        if arm == 'FIXED_MOMENT_PREDICTOR' or 'target' in nets:
            predicted = M.infer(nets['head'], data.tensor(z))
            row.update(target_prediction_r2=M.r_squared(target, predicted), **latent_moments('target', target),
                       **latent_moments('predicted_target', predicted))
        rows.append(row)
    return rows


def evaluate(arm, model, observed, truth, alphas):
    """Historical arm rows plus offline HOLD metrics, naming the path score a monitor."""
    forecasts = {c: N.forecast(arm, model, *observed[c]) for c in ('DEV', *N.EVALUATED)}
    rows, r = N.arm_rows(arm, forecasts, observed, alphas, truth['DEV']), forecasts['HOLD']
    rows[0].update(
        hold_true_r_mse=float(((r - truth['HOLD']) ** 2).mean()),
        hold_true_sign_agreement=float((np.sign(r) == np.sign(truth['HOLD'])).mean()),
        **{f'{c.lower()}_product_r2': M.r_squared(observed[c][1].prod(-1).ravel(), forecasts[c].ravel())
           for c in ('DEV', 'HOLD')})
    for row in rows[1:]:
        row['monitor'] = row.pop('readout')
    return rows


def cell(labels, fit):
    """Run one cell, keeping a labelled FAILED row after a numeric or runtime error."""
    start, items, status = time.perf_counter(), [], 'OK'
    try:
        items, record = fit()
    except ERRORS as error:
        record, status = dict(error=f'{type(error).__name__}: {error}'), 'FAILED'
    record = dict(record, table='CELL', status=status, cell_seconds=time.perf_counter() - start)
    return [{**labels, **item} for item in (*items, record)]


def run(world, counts, alphas, inits, order, shuffle, settings, probe, device):
    """Evaluate every neural init and both CPU references in one historical strong p=8 world."""
    begin, namespace, kl = time.perf_counter(), N.world_key(world), N.STRENGTHS['strong']
    rho, axes = math.sqrt(kl / (kl + 2)), C.directions(namespace)
    C.law_checks(N.LAW, kl, rho, axes)
    observed, truth = N.cohorts(namespace, counts, rho, axes)
    score = partial(evaluate, observed=observed, truth=truth, alphas=alphas)
    dev = [v[0] for v in observed['DEV']]
    base = dict(namespace=namespace, world=world, strength=kl, context_dim=C.WIDTH, roles=ROLES,
                n_dev_rows=counts['dev'], n_cal_paths=counts['cal'], n_hold_paths=counts['hold'],
                n_alt_paths=counts['alt'])
    rows = []

    def reference(arm, x, y):
        start, record = time.perf_counter(), {}
        if arm == 'ORACLE_C1':
            model = partial(C.null_correlation, law=N.LAW, rho=rho, axes=axes)
        else:
            model, _, record = T.fit_matched(x, y)
            model = N.blind(model)
        record = dict(fit_record=N.dumps(record), readout_seconds=time.perf_counter() - start)
        return score(arm, model), record

    def neural(data, keys, arm, readout, trained):
        if isinstance(trained, Exception):
            raise trained
        nets, record = trained[0][arm], trained[1][arm]
        if readout == 'ARM_DIAGNOSTICS':
            return latent_rows(data, arm, nets, observed), record
        model, cost = fit_readout(data, readout, nets, keys, probe)
        return score(arm, model), dict(record, **cost)
    for size in counts['train']:
        x, y = (v[0][:size] for v in observed['TRAIN'])
        sized = dict(base, train_size=size)
        for arm in ('ORACLE_C1', 'MATCHED_PRODUCT'):
            labels = dict(sized, arm=arm, readout='NATIVE', readout_definition=DEFINITIONS['NATIVE'],
                          access=N.ACCESS[arm])
            rows += cell(labels, partial(reference, arm, x, y))
        data = prepare(x, y, *dev, device)
        for init in inits:
            keys = seed_streams(init, order, shuffle)
            for group in GROUPS:
                try:
                    trained = fit_group(data, group, keys, **settings)
                except ERRORS as error:
                    trained = error
                for arm in group:
                    selection = 'DEV QML of the encoder ridge' if arm in M.TRAINED else 'none'
                    selection = 'DEV QML of the original head' if arm == 'DIRECT_MLP' else selection
                    for readout in (*READOUTS[arm], 'ARM_DIAGNOSTICS'):
                        labels = dict(
                            sized, latent_dim=settings['latent_dim'], init_key=init, order_key=order,
                            shuffle_key=shuffle, arm=arm, readout=readout, readout_definition=DEFINITIONS[readout],
                            access='CONTEXT_ONLY', network_objective=M.OBJECTIVES[arm], network_selection=selection)
                        rows += cell(labels, partial(neural, data, keys, arm, readout, trained))
    clock = dict(days=C.DAYS, first_day=C.K.FIRST_DAY, onset_day=C.K.ONSET_DAY, cap=C.K.HORIZON,
                 last_useful_day=C.K.ONSET_DAY + C.K.HORIZON - 1, inclusive=True)
    design = dict(
        counts=counts, alphas=alphas, keys=dict(init=inits, order=order, shuffle=shuffle), network=settings,
        probe=dict(probe, rule='equal updates and candidates across arms at one TRAIN size'), clock=clock,
        monitors={k: C.DEFINITIONS[k] for k in C.READOUTS}, device=str(device), limitations=LIMITATIONS,
        versions=dict(python=sys.version.split()[0], numpy=np.__version__, torch=torch.__version__),
        seconds=time.perf_counter() - begin, status='EXPLORATORY_INTERVENTION_NO_HOLD_OR_ALT_SELECTION')
    return rows + [dict(base, table='DESIGN', item=k, value=N.dumps(v)) for k, v in design.items()]


def parser():
    """Command line of the readout and initialization intervention."""
    p = argparse.ArgumentParser(description='L4 predictive readout intervention (synthetic, exploratory)')
    p.add_argument('--world', type=int, nargs='+', default=[0, 1], help='one or more historical world indices')
    p.add_argument('--train', type=int, nargs='+', default=[8192, 32768], help='nested TRAIN row counts')
    p.add_argument('--init', type=int, nargs='+', default=[0, 1, 2, 3], help='independent initialization keys')
    p.add_argument('--alpha', type=float, nargs='+', choices=N.ALPHAS, default=list(N.ALPHAS))
    for name, default in (('dev', 4096), ('cal', 128), ('hold', 256), ('alt', 64), ('order-key', 0),
                          ('shuffle-key', 0), ('latent-dim', 2), ('width', 32), ('batch-size', 512), ('epochs', 30),
                          ('probe-width', 32), ('probe-batch-size', 128), ('probe-epochs', 10)):
        p.add_argument(f'--{name}', type=int, default=default)
    p.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    p.add_argument('--smoke', action='store_true', help='reduced defaults on a separate world; explicit options win')
    p.add_argument('--output', required=True, help='new aggregate CSV')
    return p


def main(argv=None, saver=None):
    """Run the requested worlds and save one new CSV; return 1 if any cell failed."""
    p = parser()
    a = p.parse_args(argv)
    if a.smoke:
        p.set_defaults(**SMOKE)
        a = p.parse_args(argv)
    if os.path.exists(a.output):
        p.error('the output path already exists')
    if min(*a.train, a.dev) < 128 or min(a.hold, a.alt, a.latent_dim) < 2 or min(a.batch_size, a.probe_batch_size) < 4:
        p.error('need train and dev >= 128, hold, alt and latent-dim >= 2 and batch sizes >= 4')
    if min(*a.world, *a.init, a.order_key, a.shuffle_key) < 0 or min(a.width, a.epochs, a.probe_width) < 1:
        p.error('worlds and keys must be nonnegative; widths and epochs must be positive')
    if not 1 <= a.probe_epochs <= M.PATIENCE:
        p.error(f'probe-epochs must lie in 1..{M.PATIENCE} so that every probe gets equal updates')
    if a.device == 'cuda' and not torch.cuda.is_available():
        p.error('CUDA is unavailable; pass --device cpu')
    alphas = sorted(set(a.alpha), reverse=True)
    try:
        for alpha in alphas:
            rank_boundary(np.zeros(a.cal), alpha)
    except ValueError as error:
        p.error(f'--cal {a.cal}: {error}')
    if saver is None:
        from experiments.audit_c10dr_run import repo_saver
        saver = repo_saver()
    counts = dict(train=tuple(sorted(set(a.train))), dev=a.dev, cal=a.cal, hold=a.hold, alt=a.alt)
    settings = dict(latent_dim=a.latent_dim, width=a.width, batch_size=a.batch_size, epochs=a.epochs)
    probe = dict(width=a.probe_width, batch_size=a.probe_batch_size, epochs=a.probe_epochs)
    rows = []
    for world in sorted(set(a.world)):
        rows += run(world, counts, alphas, sorted(set(a.init)), a.order_key, a.shuffle_key, settings, probe,
                    torch.device(a.device))
    if os.path.exists(a.output):
        raise FileExistsError(a.output)
    fields = dict.fromkeys(k for row in rows for k in row)
    saver(a.output, [{k: row.get(k) for k in fields} for row in rows])
    return int(any(row.get('status') == 'FAILED' for row in rows))


if __name__ == '__main__':
    sys.exit(main())
