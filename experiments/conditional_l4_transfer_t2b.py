"""L4 transfer T2B: a bias-free p->4 bottleneck pretrained on the five T1 tasks, 3 starts x 3 objectives.

Cohorts, roles, clock, probes and strict first-hit scoring are T1's; AUX_TEST, target fitting and cell scoring are
T2A's. All auxiliary fits are frozen before AUX_TEST is drawn, and AUX_TEST is read before any target cohort exists.
Axes enter only the generator, the ORACLE rows and the offline row-space diagnostics.
"""
import argparse
import hashlib
import os
import sys
import time
from types import SimpleNamespace

import numpy as np
import torch
from torch import nn

from experiments import conditional_l4_context as C
from experiments import conditional_l4_neural_models as N
from experiments import conditional_l4_predictive_t1 as T
from experiments import conditional_l4_predictive_t1_neural as B
from experiments import conditional_l4_transfer_t2a as X

FAMILY = 'l4-transfer-closure-20261225T010550Z-t2b'
WORLDS, INITS, AUX_ROWS, EPOCHS = (0, 1), (0, 1), (8192, 32768), 40
FEATURES = T.DIM + T.DIM * (T.DIM + 1) // 2
OBJECTIVES = dict(DIRECT=B.DIRECT, MSE=B.FIXED, JEPA=B.LEARNED)
STARTS = dict(RANDOM=True, POOLED=True, POOLED_FROZEN=False)
ARMS = {f'{start}_{objective}': (start, objective) for start in STARTS for objective in OBJECTIVES}
DIAGNOSTIC = ('POOLED_DIRECT', 'POOLED_MSE', 'POOLED_JEPA', 'POOLED_FROZEN_DIRECT')
CONTROL, PLANE, POOLED = 'RANDOM_UNTOUCHED', 'MOMENT_PLANE', f'{X.POOLED}_RPROBE'
SPACES = ('z4', 'r5')
ROLE_ACCESS = dict(
    T.ROLE_ACCESS, MODEL='unused: init and order keys are local to T2B',
    PRETRAIN='every auxiliary update, context and product scaling, and the pooled moment plane',
    AUX_DEV='epoch selection and the pooled ridge penalty, so AUX_DEV gains are optimistic',
    AUX_TEST='independent rows drawn and read once after every arm is frozen; selects nothing')
DEFINITIONS = dict(
    bottleneck='z = W c, W bias-free (4, p); training divides contexts by PRETRAIN sd without centring them',
    head='all 14 linear and degree-2 monomials of z into one 32-unit GELU layer and five outputs; same for all arms',
    starts='RANDOM: orthonormal plane keyed by init; POOLED: T1 moment plane, trainable; POOLED_FROZEN: same, fixed',
    objectives={name: B.OBJECTIVES[arm] for name, arm in OBJECTIVES.items()},
    learned_target='JEPA alone trains g (5->32->5, discarded after training) and a linear decoder (5->5, deployed); '
                   'the head regresses stopped g(T), so g learns only from reconstruction and its variance hinge',
    context_penalty='none',
    selection='lowest mean AUX_DEV five-task QML over completed epochs; the untrained start is not a candidate',
    pairing='head, target and random-plane draws are keyed by init alone; one fixed order key serves all arms and inits',
    probe_inputs='z4: frozen z, probes fit 5 (LINEAR) or 15 (QUADRATIC) target parameters; r5: frozen bounded '
                 'forecasts, 6 or 21; compare objectives within one input, since z4 versus r5 changes probe size',
    deployed='auxiliary_parameters: W for z4; W, head and, for JEPA, decoder for r5',
    identical_cells='z4 cells of the POOLED_FROZEN arms equal MOMENT_PLANE by construction; only r5 cells differ',
    controls='RANDOM_UNTOUCHED is the RANDOM start with no update; without a forecaster it has no r5 or AUX_TEST rows',
    CONTRAST='arm minus reference, paired by base: both pooled quadratic references; same-start JEPA for DIRECT, MSE',
    count_matched='both sides of a CONTRAST use the same probe input and probe, hence equal target parameter counts',
    row_space='offline: plane_error is the largest sine to the true 4-plane, row_space_overlap the mean squared cosine',
    historical='the T1 MLP encoders are not refitted here; their rows are in the T1B output')


class Quadratic(nn.Module):
    """Linear and all degree-2 monomials in T.quadratic order, built from slices rather than index gathers."""

    def forward(self, z):
        """Expand (n, d) embeddings."""
        return torch.cat([z, *(z[:, i:i + 1] * z[:, i:] for i in range(z.shape[1]))], 1)


def keyed(purpose, init=None):
    """Local generator keyed by purpose and init, never by world, arm or call order."""
    words = np.frombuffer(hashlib.sha256(f'{FAMILY}|{purpose}|{init}'.encode()).digest()[:16], '<u4').tolist()
    return np.random.default_rng(np.random.SeedSequence(words))


def random_plane(init, width):
    """Orthonormal 4-plane shared by the RANDOM arms and the untouched control."""
    return T.orthonormal(keyed('PLANE', init), width, T.DIM)


def build(objective, weight, trainable, init, device):
    """Modules of one arm; equal init gives equal heads in every arm, and equal target machinery in JEPA arms."""
    encoder = nn.utils.skip_init(nn.Linear, weight.shape[1], T.DIM, bias=False, device=device)
    with torch.no_grad():
        encoder.weight.copy_(torch.as_tensor(weight))
    encoder.requires_grad_(trainable)
    head = N.network((FEATURES, B.WIDTH, X.TASKS), keyed('HEAD', init), device)
    nets = nn.ModuleDict(dict(encoder=encoder, head=nn.Sequential(Quadratic(), head)))
    if objective == 'JEPA':
        rng = keyed('TARGET', init)
        nets['target'] = N.network((X.TASKS, B.WIDTH, X.TASKS), rng, device)
        nets['decoder'] = N.network((X.TASKS, X.TASKS), rng, device)
    return nets


def fit(objective, basis, trainable, pretrain, aux_dev, init, epochs, device):
    """Fit on PRETRAIN, restore the best AUX_DEV epoch, freeze, and return the z and r representations."""
    begin, (x, y), (dev_x, dev_y), arm = time.perf_counter(), pretrain, aux_dev, OBJECTIVES[objective]
    products, sd = y.prod(-1), np.maximum(x.std(0), N.FLOOR)
    product_scale = products.mean(0), np.maximum(products.std(0), N.FLOOR)
    inputs, outcomes, targets = (torch.as_tensor(v, dtype=torch.float32, device=device)
                                 for v in (x / sd, y, (products - product_scale[0]) / product_scale[1]))
    nets = build(objective, basis * sd, trainable, init, device)
    forecast = B.forecaster(arm, nets, (0., sd), product_scale, device)
    initial = {f'initial_{k}_sha256': B.digest(net) for k, net in nets.items()}
    parameters = [v for v in nets.parameters() if v.requires_grad]
    optimizer = torch.optim.AdamW(parameters, lr=N.LEARNING_RATE, weight_decay=N.WEIGHT_DECAY)
    rng, order, batches = keyed('ORDER'), hashlib.sha256(), -(-len(x) // B.BATCH)
    history, scores, updates, chosen, state = {}, [], 0, 0, None
    for epoch in range(1, epochs + 1):
        totals = {}
        for rows in np.array_split(rng.permutation(len(x)), batches):
            order.update(rows.tobytes())
            index = torch.as_tensor(rows, device=device)
            terms = B.losses(arm, nets, inputs[index], outcomes[index], targets[index])
            optimizer.zero_grad()
            sum(terms.values()).backward()
            optimizer.step()
            updates += 1
            for k, v in terms.items():
                totals[k] = totals.get(k, 0.) + v.detach() * len(rows) / len(x)
        means = {k: float(v) for k, v in totals.items()}
        value = float(C.qml(dev_y, forecast(dev_x)).mean())
        if not np.isfinite([value, *means.values()]).all():
            raise FloatingPointError(f'diverged at epoch {epoch} after {updates} updates')
        for k, v in means.items():
            history.setdefault(k, []).append(v)
        if value < min(scores, default=np.inf):
            chosen, state = epoch, {k: v.detach().clone() for k, v in nets.state_dict().items()}
        scores.append(value)
    nets.load_state_dict(state)
    nets.requires_grad_(False)
    seconds = time.perf_counter() - begin
    deployed, macs = B.size(*(nets[k] for k in ('encoder', 'head', 'decoder') if k in nets))
    if trainable:
        basis = nets['encoder'].weight.cpu().numpy().astype(float) / sd
    record = dict(
        objective_definition=B.OBJECTIVES[arm], optimizer='AdamW', learning_rate=N.LEARNING_RATE,
        weight_decay=N.WEIGHT_DECAY, batch_size=B.BATCH, epochs=epochs, optimizer_updates=updates,
        selected_epoch=chosen, selected_updates=chosen * batches, fit_seconds=seconds,
        aux_dev_qml=scores[chosen - 1], aux_dev_qml_gain=float(T.qml_gain(dev_y, forecast(dev_x)).mean()),
        parameters_trainable=sum(v.numel() for v in parameters), parameters_deployed_z=basis.size,
        parameters_deployed_r=deployed, parameters_target_discarded=B.size(nets['target'])[0] if 'target' in nets else 0,
        encoder_sha256=B.digest(nets['encoder']), batch_order_sha256=order.hexdigest()[:16], **initial,
        aux_dev_qml_history=scores, train_history=history)
    access = 'PRETRAIN_FIT_AUX_DEV_EPOCH'
    return (T.Representation(lambda c: c @ basis.T, 'z', access, basis.size, basis.size, seconds, {}, basis),
            T.Representation(forecast, 'r', access, deployed, macs, seconds, record))


def fit_arms(pretrain, aux_dev, plane, init, arms, epochs, device):
    """Fit the named arms one after another on auxiliary rows alone; a diverged arm is returned as its exception."""
    data, fitted = [B.checked(v, X.TASKS) for v in (pretrain, aux_dev)], {}
    for arm in arms:
        start, objective = ARMS[arm]
        basis = random_plane(init, plane.shape[1]) if start == 'RANDOM' else plane
        try:
            fitted[arm] = fit(objective, basis, STARTS[start], *data, init, epochs, device)
        except FloatingPointError as error:
            fitted[arm] = error
    return fitted


def recovery(basis, axes):
    """Offline only: how well the row space of a linear map covers the true 4-plane."""
    _, s, vt = np.linalg.svd(basis, full_matrices=False)
    return dict(plane_error=T.plane_error(basis, axes), row_space_overlap=float(((axes @ vt.T) ** 2).sum() / len(axes)),
                basis_condition=float(s[0] / max(s[-1], 1e-12)))


def contrast_rows(representations, labels, paths):
    """Paired contrasts with both pooled quadratic references and, for DIRECT and MSE, with same-start JEPA."""
    rows = []
    for arm, representation in representations.items():
        label = labels[arm]
        if label['kind'] == 'REFERENCE':
            continue
        pairs = [(PLANE, 'QUADRATIC'), (POOLED, 'QUADRATIC')]
        if label.get('objective') in ('DIRECT', 'MSE'):
            pairs.append((f"{label['start']}_JEPA.{label['probe_input']}", None))
        for name, probe in pairs:
            if name not in paths:
                continue
            same = labels[name]['probe_input'] == label['probe_input']
            rows += [dict(row, **label, count_matched=same and probe in (None, row['probe']))
                     for row in T.contrasts(arm, representation, paths[arm], paths[name], name, probe)]
    return rows


def run(world, init, counts, arms, epochs, device, smoke=False, width=X.WIDTH):
    """Fit and freeze every arm, read AUX_TEST once, and only then draw, fit and score the target cohorts."""
    begin, namespace, alphas = time.perf_counter(), T.world_key(world, width, smoke), [X.ALPHA]
    axes = T.orthonormal(T.stream(namespace, 'GENERATOR', 0, 'AXES'), width, T.AXES)
    pretrain, aux_dev = (T.auxiliary(namespace, role, counts[name], axes)
                         for role, name in (('PRETRAIN', 'aux'), ('AUX_DEV', 'aux_dev')))
    clock = time.perf_counter()
    plane = T.moment_plane(*pretrain)[0]
    representations = {PLANE: T.linear_representation(plane, 'z', 'PRETRAIN_CONTEXTS_AND_FIVE_TASKS', clock)}
    predict, count, metadata, _ = X.fit_pooled(pretrain, aux_dev, plane)
    representations[POOLED] = T.Representation(
        predict, 'r', 'PRETRAIN_FIT_AUX_DEV_PENALTY', count, count, time.perf_counter() - clock, metadata)
    representations[CONTROL] = T.linear_representation(random_plane(init, width), 'z', 'NO_DATA', time.perf_counter())
    labels = {PLANE: dict(kind='REFERENCE', probe_input='z4'), POOLED: dict(kind='REFERENCE', probe_input='r5'),
              CONTROL: dict(kind='CONTROL', start='RANDOM', probe_input='z4')}
    rows, failures = [], 0
    for arm, result in fit_arms(pretrain, aux_dev, plane, init, arms, epochs, device).items():
        label = dict(kind='T2B', start=ARMS[arm][0], objective=ARMS[arm][1])
        if isinstance(result, Exception):
            failures += 1
            rows.append(dict(label, table='FAILURE', arm=arm, value=T.dumps(dict(message=str(result)))))
            continue
        for space, representation in zip(SPACES, result):
            representations[f'{arm}.{space}'] = representation
            labels[f'{arm}.{space}'] = dict(label, probe_input=space)
    frozen = time.perf_counter()
    aux_test = X.load_aux_test(world, width, counts['aux_test'], smoke)
    for name, representation in representations.items():
        row = dict(labels[name], table='DIAGNOSTIC', arm=name, layer=representation.layer, access=representation.access,
                   auxiliary_parameters=representation.parameters, representation_seconds=representation.seconds)
        if representation.basis is not None:
            row.update(recovery(representation.basis, axes))
        else:
            row.update({k: v for k, v in representation.metadata.items() if isinstance(v, (str, int, float))})
            row.update(X.aux_test_diagnostics(SimpleNamespace(predict=representation.encode), aux_test),
                       value=T.dumps(representation.metadata))
        rows.append(row)
    _, observed, privileged = T.simulate(namespace, width, counts)
    cells = X.fit_cells(representations, {}, observed['TRAIN'], observed['DEV'], sorted(counts['train']))
    scored, paths = X.score_cells(cells, observed, alphas)
    rows += [dict(row, **labels.get(row['arm'], {})) for row in scored]
    rows += contrast_rows(representations, labels, paths)
    rows += [dict(row, arm='ORACLE', kind='ORACLE', access=X.PRIVILEGED, train_size=0)
             for row in T.score(privileged['null_r'], observed, alphas)[0]]
    design = dict(
        counts=counts, arms=list(arms), alphas=alphas, penalties=T.PENALTIES, definitions=DEFINITIONS, status=T.LABEL,
        role_access=ROLE_ACCESS, failures=failures,
        schedule=dict(epochs=epochs, batch_size=B.BATCH, early_stopping=False, device=str(device), workers=1),
        clock=dict(days=C.DAYS, first_day=T.K.FIRST_DAY, onset_day=T.K.ONSET_DAY, cap=T.K.HORIZON, inclusive=True),
        seconds=dict(auxiliary=frozen - begin, total=time.perf_counter() - begin),
        versions=dict(python=sys.version.split()[0], numpy=np.__version__, torch=str(torch.__version__)))
    rows += [dict(table='DESIGN', arm='', item=item, value=T.dumps(value)) for item, value in design.items()]
    return [dict(family=FAMILY, namespace=namespace, world=world, init=init, context_dim=width, aux_rows=counts['aux'],
                 **row) for row in rows]


def parser():
    """Command line of one T2B cell: one world, one init, one PRETRAIN prefix."""
    p = argparse.ArgumentParser(description='L4 transfer T2B bottleneck screen (synthetic, exploratory)')
    p.add_argument('--world', type=int, choices=WORLDS, default=WORLDS[0])
    p.add_argument('--init', type=int, choices=INITS, default=INITS[0])
    p.add_argument('--aux', type=int, choices=AUX_ROWS, default=AUX_ROWS[0], help='32768 runs the diagnostic subset only')
    p.add_argument('--arms', nargs='+', choices=DIAGNOSTIC,
                   help='part of the diagnostic subset, with --aux 32768 only; the 8192 screen always runs all nine arms')
    p.add_argument('--smoke', action='store_true', help='reduced counts and epochs in the T1 smoke namespace')
    p.add_argument('--device', help='torch device; default cuda, or cpu with --smoke')
    p.add_argument('--output', required=True, help='new aggregate CSV for this one cell')
    return p


def main(argv=None, saver=None):
    """Run one cell and save one new CSV of aggregate rows through repo_saver, never overwriting."""
    p = parser()
    a = p.parse_args(argv)
    device, large = a.device or ('cpu' if a.smoke else 'cuda'), a.aux != AUX_ROWS[0]
    if os.path.exists(a.output) or a.arms and not large or a.smoke and large:
        p.error('need an output path that does not exist; --arms needs --aux 32768, which --smoke excludes')
    if torch.device(device).type == 'cuda' and not torch.cuda.is_available():
        p.error('CUDA is unavailable; pass --device cpu to run without it')
    if saver is None:
        from experiments.audit_c10dr_run import repo_saver
        saver = repo_saver()
    counts = dict(X.SMOKE) if a.smoke else dict(X.COUNTS, aux=a.aux)
    arms = tuple(dict.fromkeys(a.arms or DIAGNOSTIC)) if large else tuple(ARMS)
    rows = run(a.world, a.init, counts, arms, B.SMOKE_EPOCHS if a.smoke else EPOCHS, device, a.smoke)
    if os.path.exists(a.output):
        raise FileExistsError(a.output)
    fields = dict.fromkeys(k for row in rows for k in row)
    saver(a.output, [{k: row.get(k) for k in fields} for row in rows])
    return 0


if __name__ == '__main__':
    sys.exit(main())
