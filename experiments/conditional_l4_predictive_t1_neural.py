"""L4 predictive T1B: auxiliary-only neural pretraining and a target-only MLP on the shared T1A runner."""
import functools
import hashlib
import sys
import time
from typing import NamedTuple

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from experiments import conditional_l4_context as C
from experiments import conditional_l4_neural_models as N
from experiments import conditional_l4_predictive_t1 as T

TASKS = len(T.EDGES)
WIDTH, TARGET_DIM = 32, TASKS
BATCH, TARGET_BATCH = 256, 64
EPOCHS, TARGET_EPOCHS, SMOKE_EPOCHS = 100, 100, 3
JEPA = ('MSE to stopped g(T) + MSE reconstruction of T from a linear decoder on g(T) + variance hinge on g(T); '
        'T = five standardized products, forecast = clipped unstandardized decoder(head(f(c)))')
OBJECTIVES = dict(
    MULTITASK_DIRECT_QML='mean five-task Gaussian QML at r = .95*tanh(head(f(c)))',
    FIXED_MULTITASK_PRODUCT='MSE to five standardized products; forecast = clipped unstandardized head(f(c))',
    LEARNED_MULTITASK_JEPA=JEPA,
    SHUFFLED_MULTITASK_JEPA=JEPA + '; one fixed joint permutation of PRETRAIN rows of T')
PRETRAINED = tuple(OBJECTIVES)
DIRECT, FIXED, LEARNED, SHUFFLED = PRETRAINED
TARGET_ONLY = 'TARGET_DIRECT_MLP'
TARGET_OBJECTIVE = 'held-out pair Gaussian QML at r = .95*tanh(head(f(c)))'
ROLE_ACCESS = dict(
    PRETRAIN='contexts, five observed pairs, all normalizers and every update of the pretrained arms',
    AUX_DEV='epoch selection by five-task QML and forecast covariance, so AUX_DEV gains are optimistic',
    TRAIN='target probes after freezing; normalizers and updates of the target-only MLP',
    DEV='probe penalty and target-only MLP epoch selection')
DEFINITIONS = dict(
    matching='pretrained arms share data, initial encoder, head size and start, optimizer, batch order and updates',
    effective_rank='trace(S)^2/trace(S^2), S the covariance over AUX_DEV contexts of the five bounded forecasts',
    context_penalty='none', references='CONTRAST rows are arm minus RAW_CONTEXT and arm minus MOMENT_PLANE',
    target_only='TARGET_DIRECT_MLP is contrasted with each probe of both references, named in reference_probe')


class Network(NamedTuple):
    """Normalized inference through a network, from (n, p) contexts to float64 outputs."""

    net: nn.Module
    mean: np.ndarray
    sd: np.ndarray
    device: str

    def __call__(self, x):
        """Evaluate without gradients."""
        rows = torch.as_tensor((x - self.mean) / self.sd, dtype=torch.float32, device=self.device)
        return N.infer(self.net, rows)


def checked(data, tasks):
    """Accept only finite (n, p) contexts with (n, tasks, 2) outcomes."""
    x, y = (np.asarray(v, dtype=float) for v in data)
    finite = np.isfinite(x).all() and np.isfinite(y).all()
    if not finite or x.ndim != 2 or len(x) < 2 or y.shape != (len(x), tasks, 2):
        raise ValueError(f'need finite contexts (n, p) and outcomes (n, {tasks}, 2)')
    return x, y


def digest(net):
    """Short hash of all weights."""
    state = b''.join(v.detach().cpu().numpy().tobytes() for v in net.state_dict().values())
    return hashlib.sha256(state).hexdigest()[:16]


def size(*nets):
    """Parameter and multiply counts of sequential networks."""
    parameters = [v for net in nets for v in net.parameters()]
    return sum(v.numel() for v in parameters), sum(v.numel() for v in parameters if v.ndim == 2)


def build(arm, width, dim, tasks, streams, device):
    """Modules of one arm; equal streams give equal initial encoders and equal pretrained heads."""
    encoder, head, target = (np.random.default_rng(s) for s in streams[:3])
    jepa = arm in (LEARNED, SHUFFLED)
    nets = nn.ModuleDict(dict(encoder=N.network((width, WIDTH, dim), encoder, device),
                              head=N.network((dim, WIDTH, TARGET_DIM if jepa else tasks), head, device)))
    if jepa:
        nets['target'] = N.network((tasks, WIDTH, TARGET_DIM), target, device)
        nets['decoder'] = N.network((TARGET_DIM, tasks), target, device)
    return nets


def losses(arm, nets, x, y, t):
    """Equally weighted objective terms of one batch; latent prediction never trains the target network."""
    out = nets['head'](nets['encoder'](x))
    if 'target' in nets:
        g = nets['target'](t)
        return dict(prediction=F.mse_loss(out, g.detach()), reconstruction=F.mse_loss(nets['decoder'](g), t),
                    target_variance=N.spread(g)[0])
    if arm == FIXED:
        return dict(prediction=F.mse_loss(out, t))
    r = N.R_MAX * torch.tanh(out)
    quadratic = (y.square().sum(-1) - 2 * r * y.prod(-1)) / (1 - r * r)
    return dict(qml=.5 * (torch.log1p(-r * r) + quadratic).mean())


def forecaster(arm, nets, scale, product_scale, device):
    """Causal map from contexts alone to one bounded correlation per task."""
    net = Network(nn.Sequential(*(nets[k] for k in ('encoder', 'head', 'decoder') if k in nets)), *scale, device)
    mean, sd = product_scale
    if arm in (DIRECT, TARGET_ONLY):
        return lambda x: N.R_MAX * np.tanh(net(x))
    return lambda x: np.clip(mean + sd * net(x), -N.R_MAX, N.R_MAX)


def fit(arm, train, dev, dim, seed, epochs, batch_size, device):
    """Run a fixed update schedule, restore the epoch with the lowest DEV QML, and freeze every module."""
    begin, (x, y), (dev_x, dev_y) = time.perf_counter(), train, dev
    if epochs < 1:
        raise ValueError('need at least one epoch')
    products, tasks = y.prod(-1), y.shape[1]
    scale, product_scale = ((v.mean(0), np.maximum(v.std(0), N.FLOOR)) for v in (x, products))
    streams = np.random.SeedSequence(seed).spawn(5)
    targets = (products - product_scale[0]) / product_scale[1]
    if arm == SHUFFLED:
        targets = targets[np.random.default_rng(streams[4]).permutation(len(x))]
    inputs, outcomes, targets = (torch.as_tensor(v, dtype=torch.float32, device=device)
                                 for v in ((x - scale[0]) / scale[1], y, targets))
    nets = build(arm, x.shape[1], dim, tasks, streams, device)
    initial, forecast = digest(nets['encoder']), forecaster(arm, nets, scale, product_scale, device)
    optimizer = torch.optim.AdamW(nets.parameters(), lr=N.LEARNING_RATE, weight_decay=N.WEIGHT_DECAY)
    rng, order, batches = np.random.default_rng(streams[3]), hashlib.sha256(), -(-len(x) // batch_size)
    history, scores, updates, chosen, state = {}, [], 0, 0, None
    for epoch in range(1, epochs + 1):
        totals = {}
        for rows in np.array_split(rng.permutation(len(x)), batches):
            order.update(rows.tobytes())
            index = torch.as_tensor(rows, device=device)
            terms = losses(arm, nets, inputs[index], outcomes[index], targets[index])
            optimizer.zero_grad()
            sum(terms.values()).backward()
            optimizer.step()
            updates += 1
            for k, v in terms.items():
                totals[k] = totals.get(k, 0.) + v.detach() * len(rows) / len(x)
        means = {k: float(v) for k, v in totals.items()}
        value = float(C.qml(dev_y, forecast(dev_x)).mean())
        if not np.isfinite([value, *means.values()]).all():
            raise FloatingPointError(f'{arm} diverged at epoch {epoch} after {updates} updates')
        for k, v in means.items():
            history.setdefault(k, []).append(v)
        if value < min(scores, default=np.inf):
            chosen, state = epoch, {k: v.detach().clone() for k, v in nets.state_dict().items()}
        scores.append(value)
    nets.load_state_dict(state)
    nets.requires_grad_(False)
    deployed = size(*(nets[k] for k in ('encoder', 'head', 'decoder') if k in nets))
    record = dict(
        optimizer='AdamW', learning_rate=N.LEARNING_RATE, weight_decay=N.WEIGHT_DECAY, batch_size=batch_size,
        epochs=epochs, optimizer_updates=updates, chosen_epoch=chosen, chosen_updates=chosen * batches,
        selection='lowest DEV QML over completed epochs', dev_qml=scores[chosen - 1], dev_qml_history=scores,
        dev_qml_gain=float(T.qml_gain(dev_y, forecast(dev_x)).mean()), train_history=history,
        train_rows=len(x), dev_rows=len(dev_x), embedding_dim=dim, hidden_width=WIDTH,
        target_latent_dim=TARGET_DIM if 'target' in nets else None, parameters_trained=size(nets)[0],
        parameters_encoder=size(nets['encoder'])[0], parameters_forecast=deployed[0],
        initial_encoder_sha256=initial, encoder_sha256=digest(nets['encoder']),
        batch_order_sha256=order.hexdigest()[:16],
        compute=dict(device=str(device), torch=str(torch.__version__), threads=torch.get_num_threads(),
                     forecast_macs=deployed[1], fit_seconds=time.perf_counter() - begin))
    return Network(nets['encoder'], *scale, device), forecast, record


def fit_pretrained(pretrain, aux_dev, dim, seed, *, epochs=EPOCHS, device='cpu'):
    """Fit four frozen encoders from auxiliary rows alone; a diverged arm is returned as its exception."""
    data, arms = [checked(v, TASKS) for v in (pretrain, aux_dev)], {}
    for arm, objective in OBJECTIVES.items():
        try:
            encoder, forecast, record = fit(arm, *data, dim, seed, epochs, BATCH, device)
        except FloatingPointError as error:
            arms[arm] = error
            continue
        r = forecast(data[1][0])
        record.update(
            objective=objective, source_roles=dict(fit='PRETRAIN', normalizers='PRETRAIN', epoch_selection='AUX_DEV'),
            aux_dev_effective_rank=N.participation(r), aux_dev_forecast_variance=float(r.var(0).sum()),
            aux_dev_forecast_eigenvalues=np.linalg.eigvalsh(np.cov(r, rowvar=False))[::-1].tolist())
        arms[arm] = T.Representation(encoder, 'encoder_output', 'PRETRAIN_CONTEXTS_AND_FIVE_TASKS',
                                     *size(encoder.net), record['compute']['fit_seconds'], record)
    return arms


def fit_target(train, dev, dim, seed, *, epochs=TARGET_EPOCHS, device='cpu'):
    """Fit the compact MLP on target TRAIN rows alone, with its own epoch cap and target DEV selection."""
    data = [checked((x, np.asarray(y)[:, None]), 1) for x, y in (train, dev)]
    _, forecast, record = fit(TARGET_ONLY, *data, dim, seed, epochs, TARGET_BATCH, device)
    record.update(objective=TARGET_OBJECTIVE,
                  source_roles=dict(fit='TRAIN', normalizers='TRAIN', epoch_selection='DEV'))
    compute = record['compute']
    return T.Representation(forecast, 'forecast', 'TARGET_ONLY', record['parameters_forecast'],
                            compute['forecast_macs'], compute['fit_seconds'], record)


def extension(epochs, target_epochs, device):
    """Target-only MLP, both contrast references, failure records and the neural design."""
    design = dict(
        neural_role_access=ROLE_ACCESS, neural_definitions=DEFINITIONS,
        neural_objectives={**OBJECTIVES, TARGET_ONLY: TARGET_OBJECTIVE},
        neural_schedule=dict(epochs=epochs, batch_size=BATCH, target_epoch_cap=target_epochs,
                             target_batch_size=TARGET_BATCH, early_stopping=False, device=device))
    fitter = functools.partial(fit_target, epochs=target_epochs, device=device)
    return T.Extension({TARGET_ONLY: fitter}, (T.REFERENCE, 'MOMENT_PLANE'), True, design)


def parser():
    """Command line of the T1A screen plus the neural schedule and device."""
    p = T.parser()
    p.description = 'L4 predictive T1B neural pilot on the T1A cohorts (synthetic, exploratory)'
    p.add_argument('--epochs', type=int, help=f'pretraining epochs; default {EPOCHS}, or {SMOKE_EPOCHS} with --smoke')
    p.add_argument('--target-epochs', type=int,
                   help=f'target-only MLP epoch cap; default {TARGET_EPOCHS}, or {SMOKE_EPOCHS} with --smoke')
    p.add_argument('--device', default='cpu', help='torch device')
    return p


def main(argv=None, saver=None):
    """Run every analytic and neural arm on one world and save one new CSV of aggregate rows."""
    p = parser()
    a = p.parse_args(argv)
    epochs, target_epochs = (
        value if value is not None else SMOKE_EPOCHS if a.smoke else default
        for value, default in ((a.epochs, EPOCHS), (a.target_epochs, TARGET_EPOCHS)))
    if min(epochs, target_epochs) < 1:
        p.error('need at least one epoch')
    fitter = functools.partial(fit_pretrained, epochs=epochs, device=a.device)
    return T.execute(p, a, saver, fitter, extension(epochs, target_epochs, a.device))


if __name__ == '__main__':
    sys.exit(main())
