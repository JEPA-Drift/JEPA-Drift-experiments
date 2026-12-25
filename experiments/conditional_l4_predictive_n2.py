"""N2 screen of one-coordinate predictive objectives in the strong p=8 C1 flip law on fresh worlds."""
import argparse
import hashlib
import math
import os
import sys
import time
from functools import partial

import numpy as np
import scipy
import torch
from torch import nn
from torch.nn import functional as F

from experiments import audit_angular_kernel as K
from experiments import conditional_l4_context as C
from experiments import conditional_l4_matched as M
from experiments import conditional_l4_neural as N
from experiments import conditional_l4_neural_models as T
from experiments.jepa_cond.audit_metrics import paired_contrast, rank_boundary

FAMILY = 'l4-predictive-signal-20261224T235326Z-n2-objectives'
ORACLE, JEPA = 'ORACLE_C1', 'PREDICTABLE_JEPA'
KAPPA = .3
REGULARIZED = 'context variance hinge and covariance penalty on f(c)'
OBJECTIVES = dict(
    DIRECT_QML='end-to-end Gaussian QML at r=.95*tanh(s); no context regularization',
    DIRECT_PRODUCT_MSE='end-to-end MSE of r=.95*tanh(s) to observed y1*y2; no context regularization',
    FIXED_PRODUCT_PRED_ON=f'MSE of s to TRAIN-standardized y1*y2 + {REGULARIZED}',
    FIXED_PRODUCT_PRED_OFF='MSE of s to TRAIN-standardized y1*y2; no context regularization',
    BOUNDED_PRODUCT_PRED=(f'MSE of s to TRAIN-standardized tanh({KAPPA}*y1*y2)'
                          f' + {REGULARIZED}, as in FIXED_PRODUCT_PRED_ON'),
    PREDICTABLE_JEPA=('MSE of s to stopped g(T) + MSE of linear decoder(g(T)) to standardized y1*y2 only'
                      f' + variance hinge on g + {REGULARIZED}, as in FIXED_PRODUCT_PRED_ON'))
ARMS, DIRECT = tuple(OBJECTIVES), ('DIRECT_QML', 'DIRECT_PRODUCT_MSE')
WEIGHTS = dict(T.WEIGHTS, product_mse=1.)
INIT_TAG, ORDER_TAG = 0, 2
STREAMS = dict(
    convention='conditional_l4_predictive_n1.seed_streams on the raw declared keys, independent of world',
    modules=f'SeedSequence([{INIT_TAG}, init]).spawn(3) for encoder, head and target with decoder',
    batch_order=f'SeedSequence([{ORDER_TAG}, order])')
CONTRASTS = (
    ('DIRECT_PRODUCT_MSE', 'DIRECT_QML'), ('FIXED_PRODUCT_PRED_OFF', 'DIRECT_PRODUCT_MSE'),
    ('FIXED_PRODUCT_PRED_ON', 'FIXED_PRODUCT_PRED_OFF'), ('BOUNDED_PRODUCT_PRED', 'FIXED_PRODUCT_PRED_ON'),
    (JEPA, 'FIXED_PRODUCT_PRED_ON'), (JEPA, 'DIRECT_QML'), (JEPA, M.ARM), ('DIRECT_QML', M.ARM))
DEFINITIONS = dict(
    forecast='s=head(f(c)), one coordinate; direct arms use .95*tanh(s), others decode s then clip to +-.95',
    decoding='TRAIN least squares of y1*y2 on the standardized target; exact for products, approximate for tanh',
    jepa_decoding='linear decoder of the predicted g, then TRAIN mean and scale of y1*y2, then clip',
    kappa='a-priori constant, neither estimated nor set from the generator, though numerically close to its rho',
    selection='lowest deployed DEV Gaussian QML over completed epochs; no early stopping, so updates match',
    initialization='encoder and head draws are shared by all arms and, at equal raw keys, by all worlds; '
                   'batch order has its own key',
    truth='dev_true_* and recovery are offline, computed after fitting and never used by a fit or selection',
    paired='arm minus reference over path bases; negative favours the arm; nominal alpha, not matched risk')
LIMITATIONS = (
    'synthetic Gaussian law with known unit marginals, p=8 and one flip day; no claim about real data',
    'arms, dimensions and initializations share cohorts within a world and are not independent replications',
    'DEV selects checkpoints, so neural DEV metrics may be optimistic; HOLD and ALT select nothing',
    'MATCHED_PRODUCT is told the two-axis product form; ORACLE_C1 reads the true axes and rho',
    'clipped and tanh-bounded arms differ in output link as well as in objective')


def world_key(world):
    """Name the N2 cohort of one world, independent of counts and models."""
    return f'{FAMILY}-strong-world{world}'


def build(arm, p, latent_dim, width, init_key, device):
    """Build one arm from the N1 module streams of a raw key, with encoder and head draws common to every arm."""
    streams = np.random.SeedSequence([INIT_TAG, init_key]).spawn(3)
    encoder, head, target = (np.random.default_rng(s) for s in streams)
    nets = nn.ModuleDict(dict(encoder=T.network((p, width, latent_dim), encoder, device),
                              head=T.network((latent_dim, width, 1), head, device)))
    if arm == JEPA:
        nets['target'] = T.network((3, width, 1), target, device)
        nets['decoder'] = T.network((1, 1), target, device)
    return nets


def pathway(nets):
    """Chain the modules that map a context to the deployed scalar."""
    return nn.Sequential(*(nets[k] for k in ('encoder', 'head', 'decoder') if k in nets))


def objective_terms(arm, nets, x, y, target):
    """Return unweighted loss terms; latent prediction never trains the target network."""
    if arm == 'DIRECT_QML':
        return T.losses('DIRECT_MLP', nets, x, y, None)
    if arm == 'DIRECT_PRODUCT_MSE':
        r = T.R_MAX * torch.tanh(nets['head'](nets['encoder'](x))[:, 0])
        return dict(product_mse=F.mse_loss(r, y.prod(-1)))
    if arm == 'FIXED_PRODUCT_PRED_OFF':
        return dict(prediction=F.mse_loss(nets['head'](nets['encoder'](x)), target))
    if arm != JEPA:
        return T.losses('FIXED_MOMENT_PREDICTOR', nets, x, y, target)
    g = nets['target'](target)
    return dict(T.losses('FIXED_MOMENT_PREDICTOR', nets, x, y, g.detach()),
                reconstruction=F.mse_loss(nets['decoder'](g), target[:, :1]), target_variance=T.spread(g)[0])


def scale_targets(arm, y, y_dev):
    """Standardize targets with TRAIN statistics and fit the TRAIN affine map back to y1*y2."""
    def raw(outcomes):
        t = T.outcome_moments(outcomes)
        return t if arm == JEPA else np.tanh(KAPPA * t[:, :1]) if arm == 'BOUNDED_PRODUCT_PRED' else t[:, :1]
    train, dev, product = raw(y), raw(y_dev), y.prod(-1)
    mean, sd = train.mean(0), np.maximum(train.std(0), T.FLOOR)
    train, dev = (train - mean) / sd, (dev - mean) / sd
    offset = float(product.mean())
    return train, dev, offset, float((train[:, 0] * (product - offset)).mean())


def deploy(arm, nets, mean, sd, offset, gain, device):
    """Return the bounded forecaster of the current weights, reading contexts only."""
    def readout(v):
        return T.R_MAX * np.tanh(v[:, 0]) if arm in DIRECT else offset + gain * v[:, 0]
    return T.make_forecaster(pathway(nets), readout, mean, sd, device)


def fit_arm(arm, x, y, x_dev, y_dev, *, latent_dim, width, batch_size, epochs, init_key, order_key, device):
    """Fit one arm on TRAIN with a fixed update count; DEV only selects its checkpoint."""
    for c, outcomes in ((x, y), (x_dev, y_dev)):
        if c.ndim != 2 or outcomes.shape != (len(c), 2) or not (np.isfinite(c).all() and np.isfinite(outcomes).all()):
            raise ValueError('need finite contexts (n,p) and outcomes (n,2)')
    if arm not in ARMS or len(x) < 8 or min(latent_dim, width, epochs) < 1 or batch_size < 4:
        raise ValueError('need a declared arm, 8 TRAIN rows, batch_size >= 4 and positive settings')
    start, device = time.perf_counter(), torch.device(device)

    def tensor(values):
        return torch.as_tensor(values, dtype=torch.float32, device=device)
    mean, sd = x.mean(0), np.maximum(x.std(0), T.FLOOR)
    scaled, scaled_dev, offset, gain = scale_targets(arm, y, y_dev)
    inputs, outcomes, target = tensor((x - mean) / sd), tensor(y), tensor(scaled)
    nets = build(arm, x.shape[1], latent_dim, width, init_key, device)
    initial = hashlib.sha256(b''.join(v.cpu().numpy().tobytes() for v in nets['encoder'].state_dict().values()))
    model = deploy(arm, nets, mean, sd, offset, gain, device)
    optimizer = torch.optim.AdamW(nets.parameters(), lr=T.LEARNING_RATE, weight_decay=T.WEIGHT_DECAY)
    rng = np.random.default_rng(np.random.SeedSequence([ORDER_TAG, order_key]))
    order, batches = hashlib.sha256(), -(-len(x) // batch_size)
    scores, history, chosen, state, updates = [], {}, 0, None, 0
    for epoch in range(1, epochs + 1):
        totals = {}
        for rows in np.array_split(rng.permutation(len(x)), batches):
            order.update(rows.astype('<i8').tobytes())
            index = torch.as_tensor(rows, device=device)
            terms = objective_terms(arm, nets, inputs[index], outcomes[index], target[index])
            optimizer.zero_grad()
            sum(WEIGHTS[k] * v for k, v in terms.items()).backward()
            optimizer.step()
            updates += 1
            for k, v in terms.items():
                totals[k] = totals.get(k, 0) + v.detach() * len(rows) / len(x)
        means = {k: float(v) for k, v in totals.items()}
        value = T.gaussian_qml(y_dev, model(x_dev)) if np.isfinite(list(means.values())).all() else np.nan
        if not np.isfinite(value):
            raise FloatingPointError(f'{arm} diverged at epoch {epoch} after {updates} updates')
        for k, v in means.items():
            history.setdefault(f'train_{k}', []).append(v)
        if value < min(scores, default=np.inf):
            chosen, state = epoch, {k: v.clone() for k, v in nets.state_dict().items()}
        scores.append(value)
    nets.load_state_dict(state)
    nets.requires_grad_(False)
    seconds = time.perf_counter() - start
    forecast, product = model(x_dev), y_dev.prod(-1)
    z = T.infer(nets['encoder'], tensor((x_dev - mean) / sd))
    s = T.infer(nets['head'], tensor(z))[:, 0]
    record = dict(
        objective=OBJECTIVES[arm], weights={k[6:]: WEIGHTS[k[6:]] for k in history}, init_key=init_key,
        order_key=order_key, encoder_init_sha256=initial.hexdigest()[:16], batch_order_sha256=order.hexdigest()[:16],
        parameters_trained=sum(v.numel() for v in nets.parameters()),
        parameters_forecast=sum(v.numel() for v in pathway(nets).parameters()), epoch_cap=epochs, epochs=len(scores),
        updates=updates, chosen_epoch=chosen, chosen_updates=chosen * batches, batch_size=batch_size,
        train_rows=len(x), fit_seconds=seconds, dev_qml=T.gaussian_qml(y_dev, forecast), dev_qml_history=scores,
        dev_product_r2=T.r_squared(product, forecast), dev_product_correlation=T.correlation(product, forecast),
        dev_forecast_sd=float(forecast.std()), dev_context_sd=z.std(0).tolist(),
        dev_context_participation=T.participation(z), dev_scalar_sd=float(s.std()), **history)
    if arm == JEPA:
        g = T.infer(nets['target'], tensor(scaled_dev))
        rebuilt = T.infer(nets['decoder'], tensor(g))[:, 0]
        record.update(
            dev_target_sd=float(g.std()), dev_target_prediction_r2=T.r_squared(g[:, 0], s),
            dev_product_reconstruction_r2=T.r_squared(scaled_dev[:, 0], rebuilt),
            dev_target_moment_correlations=[T.correlation(g[:, 0], scaled_dev[:, j]) for j in range(3)])
    elif arm not in DIRECT:
        record['dev_target_prediction_r2'] = T.r_squared(scaled_dev[:, 0], s)
    return model, record


def path_values(rows, forecasts, observed):
    """Collect per-base HOLD loss and ALT capped loss at the exported CAL cutoffs."""
    values = {('HOLD_QML', None, None): C.qml(observed['HOLD'][1], forecasts['HOLD']).mean(1)}
    scores = {k: score(observed['ALT'][1], forecasts['ALT']) for k, score in C.READOUTS.items()}
    for row in rows:
        if row['table'] == 'POLICY':
            hits = K.first_hit_outcomes(scores[row['readout']], row['cutoff'])
            values['ALT_CAPPED_LOSS', row['readout'], row['alpha']] = hits['loss']
    return values


def evaluate(arm, fit, observed, alphas, truth):
    """Evaluate one arm and return its rows and path values; a numeric failure leaves one FAILED row."""
    begin, fit_seconds, paths = time.perf_counter(), None, None
    try:
        model, record = fit()
        fit_seconds = time.perf_counter() - begin
        forecasts = {c: N.forecast(arm, model, *observed[c]) for c in ('DEV', *N.EVALUATED)}
        rows = N.arm_rows(arm, forecasts, observed, alphas, truth)
        rows[0]['dev_true_r_correlation'] = T.correlation(truth.ravel(), forecasts['DEV'].ravel())
        status, value = 'OK', N.dumps(record)
        paths = path_values(rows, forecasts, observed)
    except N.NUMERIC_ERRORS as error:
        rows, status, value = [], 'FAILED', N.dumps(dict(error=f'{type(error).__name__}: {error}'))
    return [*rows, dict(table='CELL', arm=arm, status=status, value=value, fit_seconds=fit_seconds,
                        seconds=time.perf_counter() - begin)], paths


def paired_rows(paths):
    """Contrast declared arm pairs over common path bases, marking pairs with a failed arm."""
    rows = []
    for arm, reference in CONTRASTS:
        row = dict(table='PAIRED', arm=arm, reference=reference)
        if paths[arm] is None or paths[reference] is None:
            rows.append(dict(row, status='UNAVAILABLE'))
            continue
        for key, values in paths[arm].items():
            metric = dict(zip(('metric', 'readout', 'alpha'), key))
            rows.append(dict(row, status='OK', **metric, **paired_contrast(values, paths[reference][key])))
    return rows


def fit_structural(x, y, axes):
    """Fit MATCHED_PRODUCT on TRAIN and attach offline axis recovery scalars."""
    model, weights, record = M.fit_matched(x, y)
    return model, dict(record, recovery=N.recovery(weights['fitted'], axes))


def run_world(world, latent_dims, inits, order, counts, alphas, settings):
    """Simulate one world, evaluate every declared arm and return aggregate rows."""
    start, namespace, kl = time.perf_counter(), world_key(world), N.STRENGTHS['strong']
    rho, axes = math.sqrt(kl / (kl + 2)), C.directions(namespace)
    checks = C.law_checks(N.LAW, kl, rho, axes)
    observed, privileged = N.cohorts(namespace, counts, rho, axes)
    x, y, x_dev, y_dev = (v[0] for role in ('TRAIN', 'DEV') for v in observed[role])
    truth, simulation = privileged['DEV'], time.perf_counter() - start
    rows = []

    def emit(items, size=len(x), latent=None, init=None):
        for item in items:
            access = N.ACCESS.get(item['arm'], 'CONTEXT_ONLY') if item['arm'] else ''
            rows.append(dict(namespace=namespace, world=world, context_dim=C.WIDTH, law=N.LAW, strength=kl,
                             train_size=size, latent_dim=latent, init=init, access=access, **item))

    def oracle(c):
        return C.null_correlation(c, N.LAW, rho, axes)
    emit(evaluate(ORACLE, lambda: (oracle, dict(role='privileged causal reference')), observed, alphas, truth)[0], 0)
    items, matched = evaluate(M.ARM, partial(fit_structural, x, y, axes), observed, alphas, truth)
    emit(items)
    for latent in latent_dims:
        for init in inits:
            paths = {M.ARM: matched}
            for arm in ARMS:
                fit = partial(fit_arm, arm, x, y, x_dev, y_dev, latent_dim=latent, init_key=init,
                              order_key=order, **settings)
                items, paths[arm] = evaluate(arm, fit, observed, alphas, truth)
                emit(items, latent=latent, init=init)
            emit(paired_rows(paths), latent=latent, init=init)
    cells = [row for row in rows if row['table'] == 'CELL']
    design = dict(
        counts=counts, alphas=alphas, generator=dict(rho=rho, width=C.WIDTH, kl=kl, **checks),
        keys=dict(init=inits, order=order, streams=STREAMS),
        neural=dict(settings, latent_dims=latent_dims, inits=inits, optimizer='AdamW', learning_rate=T.LEARNING_RATE,
                    weight_decay=T.WEIGHT_DECAY, kappa=KAPPA),
        objectives=OBJECTIVES, contrasts=CONTRASTS,
        definitions=dict(DEFINITIONS, matched=M.DEFINITIONS, readouts={k: C.DEFINITIONS[k] for k in C.READOUTS}),
        sample_balance={c: C.balance_summary(observed[c][1], privileged[c], rho) for c in observed},
        clock=dict(days=C.DAYS, first_day=K.FIRST_DAY, onset_day=K.ONSET_DAY,
                   last_useful_day=K.ONSET_DAY + K.HORIZON - 1, cap=K.HORIZON),
        seconds=dict(simulation=simulation, cells=sum(c['seconds'] for c in cells), total=time.perf_counter() - start),
        versions=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
                      torch=torch.__version__),
        failed_cells=sum(c['status'] == 'FAILED' for c in cells), missing_values=N.MISSING, limitations=LIMITATIONS,
        status='EXPLORATORY_SCREEN_NO_HOLD_OR_ALT_SELECTION')
    emit([dict(table='DESIGN', arm='', item=item, value=N.dumps(value)) for item, value in design.items()], 0)
    return rows


def parser():
    """Build the command line of the N2 objective screen."""
    p = argparse.ArgumentParser(description='L4 N2 predictive-objective screen (synthetic, exploratory)')
    p.add_argument('--world', type=int, nargs='+', default=[0, 1], help='world indices; use others for smoke runs')
    p.add_argument('--latent-dim', type=int, nargs='+', choices=(1, 2), default=[1, 2])
    p.add_argument('--init', type=int, nargs='+', default=[0], help='initialization indices')
    p.add_argument('--order', type=int, default=0, help='batch-order index, independent of --init')
    for name, default in (('train', 8192), ('dev', 4096), ('cal', 256), ('hold', 512), ('alt', 128), ('width', 32),
                          ('batch-size', 512), ('epochs', 30)):
        p.add_argument(f'--{name}', type=int, default=default)
    p.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    p.add_argument('--output', required=True, help='new aggregate CSV')
    return p


def main(argv=None, saver=None):
    """Run the screen and save one new CSV; return 1 if any arm failed."""
    p = parser()
    a = p.parse_args(argv)
    if os.path.exists(a.output):
        p.error('the output path already exists')
    if min(a.train, a.dev) < 128 or min(a.hold, a.alt) < 2 or min(*a.world, *a.init, a.order) < 0:
        p.error('need train and dev >= 128, hold and alt >= 2, and nonnegative indices')
    if min(a.width, a.epochs) < 1 or a.batch_size < 4:
        p.error('need positive width and epochs, and batch-size >= 4')
    if a.device == 'cuda' and not torch.cuda.is_available():
        p.error('CUDA is unavailable; pass --device cpu')
    try:
        for alpha in N.ALPHAS:
            rank_boundary(np.zeros(a.cal), alpha)
    except ValueError as error:
        p.error(f'--cal {a.cal}: {error}')
    if saver is None:
        from experiments.audit_c10dr_run import repo_saver
        saver = repo_saver()
    counts = dict(train=(a.train,), dev=a.dev, cal=a.cal, hold=a.hold, alt=a.alt)
    settings = dict(width=a.width, batch_size=a.batch_size, epochs=a.epochs, device=a.device)
    rows = []
    for world in sorted(set(a.world)):
        rows += run_world(world, sorted(set(a.latent_dim)), sorted(set(a.init)), a.order, counts, N.ALPHAS, settings)
    if os.path.exists(a.output):
        raise FileExistsError(a.output)
    fields = dict.fromkeys(k for row in rows for k in row)
    saver(a.output, [{k: row.get(k) for k in fields} for row in rows])
    return int(any(row.get('status') == 'FAILED' for row in rows))


if __name__ == '__main__':
    sys.exit(main())
