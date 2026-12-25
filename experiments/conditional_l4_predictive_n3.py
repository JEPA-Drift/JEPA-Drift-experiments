"""Exploratory L4-N3 comparator: a four-index product forecaster on the L4-C2C sign-product law, p = 8.

C2C supplies the cohorts and Hermite columns; C2A supplies the cell evaluator, readouts and policies.
TENSOR_PLANE_PRODUCT takes a plane from the TRAIN fourth Hermite tensor of y1*y2 and fits the product inside it.
TRAIN fits every parameter, DEV chooses among starts or epochs, and HOLD and ALT never reach a fitter.
PRIVILEGED_PLANE_PRODUCT is told the true plane, not the axes; it separates plane error from in-plane fitting error.
Fresh worlds use their own family; --historical reruns parent world 0 and is not a fresh replication.
Smoke runs should use another --world, because small counts reveal prefixes of the full cohorts.
"""
import argparse
import hashlib
import math
import os
import sys
import time
from functools import partial
from itertools import combinations_with_replacement

import numpy as np
import scipy
from scipy.optimize import minimize

from experiments import audit_angular_kernel as K
from experiments import conditional_l4_context as C
from experiments import conditional_l4_matched as M
from experiments import conditional_l4_neural as N
from experiments import conditional_l4_order_four as O
from experiments.jepa_cond.audit_metrics import rank_boundary

FAMILY = 'l4-predictive-signal-20261224T235326Z-n3'
PLANE, RANDOM, KNOWN = 'TENSOR_PLANE_PRODUCT', 'RANDOM_CONTEXT_PRODUCT', 'PRIVILEGED_PLANE_PRODUCT'
HERMITE, DIRECT = 'HERMITE4_RIDGE', 'DIRECT_MLP'
STARTS, MAX_EVALUATIONS = 4, 1000
SHAPE = (C.WIDTH,) * O.DEGREE
MULTISETS = np.array(list(combinations_with_replacement(range(C.WIDTH), O.DEGREE)))
SCALES = O.NORMS[O.EXPONENTS].prod(1)
UNFOLD = np.searchsorted(np.ravel_multi_index(MULTISETS.T, SHAPE), np.ravel_multi_index(
    np.sort(np.indices(SHAPE).reshape(O.DEGREE, -1), axis=0), SHAPE)).reshape(C.WIDTH, -1)
ACCESS = {
    O.ORACLE: 'PRIVILEGED_TRUE_AXES_AND_RHO', PLANE: 'CONTEXT_ONLY', RANDOM: 'CONTEXT_ONLY', HERMITE: 'CONTEXT_ONLY',
    DIRECT: 'CONTEXT_ONLY', KNOWN: 'PRIVILEGED_TRUE_PLANE_ONLY'}
PRIOR = {
    O.ORACLE: 'true null r(c)', PLANE: 'four-index product form and relevant degree four', RANDOM: 'four-index product form',
    HERMITE: 'relevant degree four', DIRECT: 'none beyond a bounded MLP', KNOWN: 'four-index product form and true plane'}
DEFINITIONS = dict(
    forecast=f'a*prod_j tanh(w_j.z), j=1..4, |a| <= {C.R_MAX}, coordinates |w_jk| <= {M.WEIGHT_LIMIT}',
    tensor='T_ijkl = TRAIN mean of y1*y2 times the probabilists Hermite tensor He4_ijkl(c); normalized columns '
           'are multiplied by sqrt(alpha!) and copied from unique multisets',
    plane='z = first four left singular vectors of the 8 x 512 mode-1 unfolding, applied to c; fixed during the fit',
    random='z = c, one random orthonormal frame in all eight coordinates',
    known='z = coordinates in an arbitrary basis of the true plane, same start rotations as the tensor arm',
    start=f'orthonormal rows of slope {M.START_SLOPE}, least-squares amplitude clipped to {M.START_LIMIT}',
    budget=f'per start: L-BFGS-B, {M.MAX_ITERATIONS} iterations, {MAX_EVALUATIONS} evaluations, all TRAIN rows',
    fallback='a finite iterate no worse than the start is kept even if unconverged; otherwise the start is used',
    selection='lowest DEV Gaussian QML over the finite starts of one arm; DIRECT_MLP selects its epoch on DEV',
    offline='principal angles to the true plane are computed after fitting and never select anything',
    hermite=f'{HERMITE} is the C2C {O.ARM} fit: {O.HERMITE}',
    skipped='no full-context refinement of the plane solutions')
LIMITATIONS = (
    'synthetic iid Gaussian law with known unit marginals, p=8 and one flip day; no claim about real data',
    'one world per run; cells share cohorts and are not independent replications',
    'DEV selects starts and epochs, so DEV metrics may be optimistic; HOLD gains are evaluation only',
    f'plane arms have {STARTS} starts and {RANDOM} has one: budgets match per start, not per arm',
    'product arms are told the four-index form, which matches the generator up to smoothing of the signs',
    'cutoffs share a nominal alpha, not an attained risk; HOLD and ALT select nothing')


def world_key(world, strength='strong', historical=False):
    """Name a fresh N3 world, or parent C2C world 0 when historical."""
    if historical and world != 0:
        raise ValueError('only parent world 0 is available as a historical world')
    return O.world_key(0, strength) if historical else f'{FAMILY}-{strength}-world{world}'


def hermite_unfolding(x, product):
    """Mode-1 unfolding of the symmetric mean of product times the unnormalized fourth Hermite tensor."""
    total = np.zeros(len(O.EXPONENTS))
    for i in range(0, len(x), C.CHUNK):
        total += product[i:i + C.CHUNK] @ O.hermite_four(x[i:i + C.CHUNK])
    return (total / len(x) * SCALES)[UNFOLD]


def tensor_plane(x, product):
    """Orthonormal columns of the estimated plane and all singular values of the unfolding."""
    left, singular, _ = np.linalg.svd(hermite_unfolding(x, product), full_matrices=False)
    return left[:, :O.AXES], singular.tolist()


def frames(namespace, purpose, count, width):
    """Random orthonormal four-row frames from a stream keyed apart from every cohort stream."""
    words = np.frombuffer(hashlib.sha256(f'{namespace}|{purpose}'.encode()).digest()[:16], '<u4').tolist()
    rng, out = np.random.default_rng(np.random.SeedSequence(words)), []
    for _ in range(count):
        q, r = np.linalg.qr(rng.standard_normal((width, O.AXES)))
        out.append((q * np.sign(np.diag(r))).T)
    return np.stack(out)


def correlation(theta, z):
    """Forecast r for coordinates of shape (..., k) from the packed amplitude and four weight vectors."""
    return theta[0] * np.tanh(z @ theta[1:].reshape(O.AXES, -1).T).prod(-1)


def objective(theta, z, y):
    """Mean Gaussian QML and its analytic gradient."""
    factors = np.tanh(z @ theta[1:].reshape(O.AXES, -1).T)
    guide, p = factors.prod(-1), y.prod(-1)
    r = theta[0] * guide
    slack = 1 - r * r
    slope = (r * ((y * y).sum(-1) - slack) - p * (1 + r * r)) / (slack * slack * len(z))
    others = np.stack([np.delete(factors, j, 1).prod(1) for j in range(O.AXES)], 1)
    inner = theta[0] * slope[:, None] * others * (1 - factors * factors)
    return float(C.qml(y, r).mean()), np.concatenate([[slope @ guide], (inner.T @ z).ravel()])


def fit_start(frame, z, y):
    """Fit one start on TRAIN; returns packed parameters, or None if not finite, and a coefficient-free record."""
    begin, p = time.perf_counter(), y.prod(-1)
    guide = np.tanh(z @ (M.START_SLOPE * frame).T).prod(-1)
    amplitude = np.clip(p @ guide / max(guide @ guide, 1e-300), -M.START_LIMIT, M.START_LIMIT)
    start = np.concatenate([[amplitude], (M.START_SLOPE * frame).ravel()])
    initial, gradient = objective(start, z, y)
    if not (math.isfinite(initial) and np.isfinite(gradient).all()):
        return None, dict(status='NONFINITE_START', converged=False, fallback=False, iterations=0, evaluations=1,
                          optimizer_rows=len(z), seconds=time.perf_counter() - begin)
    limit = np.array([C.R_MAX, *[M.WEIGHT_LIMIT] * (len(start) - 1)])
    result = minimize(objective, start, args=(z, y), jac=True, method='L-BFGS-B', bounds=list(zip(-limit, limit)),
                      options=dict(maxiter=M.MAX_ITERATIONS, maxfun=MAX_EVALUATIONS, ftol=1e-10, gtol=1e-6))
    usable = bool(np.isfinite(result.x).all() and float(result.fun) <= initial)
    theta = np.clip(result.x, -limit, limit) if usable else start
    final, gradient = objective(theta, z, y)
    finite = bool(math.isfinite(final) and np.isfinite(gradient).all())
    converged = usable and finite and bool(result.success)
    status = ('NONFINITE_SOLUTION' if not finite else 'CONVERGED' if converged else
              'UNCONVERGED_FINITE_ITERATE' if usable else 'START_FALLBACK')
    evaluations = int(result.nfev) + 2
    projected = np.abs(theta - np.clip(theta - gradient, -limit, limit)).max()
    record = dict(status=status, converged=converged, fallback=not usable, iterations=int(result.nit),
                  evaluations=evaluations, optimizer_rows=evaluations * len(z),
                  at_bound=int((np.abs(theta) >= limit).sum()), start_objective=initial,
                  final_objective=final if finite else None,
                  projected_gradient_max=float(projected) if finite else None, seconds=time.perf_counter() - begin)
    return theta if finite else None, record


def fit_product(arm, basis, starts, x, y, x_dev, y_dev):
    """Fit all starts on TRAIN inside a basis, estimated if None, and keep the start with the lowest DEV QML."""
    begin = time.perf_counter()
    for c, outcomes in ((x, y), (x_dev, y_dev)):
        if c.ndim != 2 or c.shape[1] != C.WIDTH or outcomes.shape != (len(c), 2):
            raise ValueError(f'need contexts (n,{C.WIDTH}) and outcomes (n,2)')
        if not (np.isfinite(c).all() and np.isfinite(outcomes).all()):
            raise ValueError('need finite contexts and outcomes')
    planes, extra = {}, {}
    if basis is None:
        basis, singular = tensor_plane(x, y.prod(-1))
        planes['tensor'] = basis.T
        extra = dict(singular_values=singular, tensor_entries=len(O.EXPONENTS),
                     singular_gap_ratio=singular[O.AXES - 1] / max(singular[O.AXES], 1e-300))
    plane_seconds = time.perf_counter() - begin
    z, z_dev = x @ basis, x_dev @ basis
    solutions, records = zip(*(fit_start(frame, z, y) for frame in starts))
    for index, (theta, record) in enumerate(zip(solutions, records)):
        loss = math.nan if theta is None else float(C.qml(y_dev, correlation(theta, z_dev)).mean())
        record.update(start=index, eligible=math.isfinite(loss), dev_qml=loss if math.isfinite(loss) else None)
    eligible = [record for record in records if record['eligible']]
    if not eligible:
        raise ValueError(f"{arm}: no finite TRAIN solution, statuses {[record['status'] for record in records]}")
    chosen = min(eligible, key=lambda record: record['dev_qml'])['start']
    theta = solutions[chosen]
    planes['fitted'] = theta[1:].reshape(O.AXES, -1) @ basis.T
    diagnostics = dict(
        extra, rows=len(x), fit_dimension=basis.shape[1], parameter_count=len(theta), starts=list(records),
        selected_start=chosen, selected_status=records[chosen]['status'], dev_evaluations=len(eligible),
        n_converged=sum(record['converged'] for record in records),
        n_fallback=sum(record['fallback'] for record in records), n_nonfinite=len(records) - len(eligible),
        cost=dict(plane_seconds=plane_seconds, iterations=sum(record['iterations'] for record in records),
                  evaluations=sum(record['evaluations'] for record in records),
                  optimizer_rows=sum(record['optimizer_rows'] for record in records),
                  fit_seconds=time.perf_counter() - begin),
        planes=planes)
    return {arm: lambda c, _=None: correlation(theta, c @ basis)}, diagnostics


def fit_hermite(x, y):
    """Refit the parent order-four GCV ridge on TRAIN; DEV is not used."""
    begin = time.perf_counter()
    model, penalty = C.ridge(O.hermite_four, x, y.prod(-1))
    return {HERMITE: model}, dict(
        rows=len(x), parameter_count=len(O.EXPONENTS) + 1, penalty=penalty, dev_evaluations=0,
        penalty_at_grid_edge=penalty in (C.PENALTIES[0], C.PENALTIES[-1]),
        cost=dict(evaluations=0, optimizer_rows=0, fit_seconds=time.perf_counter() - begin))


def fit_direct(x, y, x_dev, y_dev, *, latent_dim, width, batch_size, epochs, seed, device):
    """Train only the parent DIRECT_MLP with its initialization, batches and DEV checkpoint rule."""
    from experiments import conditional_l4_neural_models as D
    begin, device = time.perf_counter(), D.torch.device(device)
    mean, sd = x.mean(0), np.maximum(x.std(0), D.FLOOR)
    inputs, outcomes = (D.torch.as_tensor(v, dtype=D.torch.float32, device=device) for v in ((x - mean) / sd, y))
    streams, batches = np.random.SeedSequence(seed).spawn(5), -(-len(x) // batch_size)
    nets = D.build(DIRECT, x.shape[1], latent_dim, width, streams, device)
    net = D.nn.Sequential(nets['encoder'], nets['head'])
    model = D.make_forecaster(net, lambda v: D.R_MAX * np.tanh(v[:, 0]), mean, sd, device)
    record = D.train({DIRECT: nets}, inputs, outcomes, {DIRECT: outcomes}, batches, epochs, streams[3],
                     lambda _: D.gaussian_qml(y_dev, model(x_dev)))[DIRECT]
    return {DIRECT: model}, dict(
        rows=len(x), objective=D.OBJECTIVES[DIRECT], parameter_count=sum(v.numel() for v in nets.parameters()),
        epoch_cap=epochs, epochs=record['epochs'], chosen_epoch=record['chosen'], stop_reason=record['reason'],
        dev_evaluations=len(record['scores']), device=str(device), cpu_threads=D.torch.get_num_threads(),
        cost=dict(optimizer_steps=record['epochs'] * batches, optimizer_rows=record['epochs'] * len(x),
                  fit_seconds=time.perf_counter() - begin))


def principal_angles(rows, axes):
    """Offline ascending principal angles in degrees between two row spaces, or None if rows are rank deficient."""
    _, singular, right = np.linalg.svd(rows, full_matrices=False)
    if singular[-1] <= N.RANK_TOLERANCE * singular[0]:
        return None
    cosines = np.linalg.svd(right @ axes.T, compute_uv=False)
    return np.degrees(np.arccos(np.clip(cosines, 0, 1))).tolist()


def public_record(axes, private):
    """Replace private planes by offline principal angles, so no direction or weight reaches the export."""
    public = {k: v for k, v in private.items() if k != 'planes'}
    if 'planes' in private:
        public['offline_principal_angles_deg'] = {k: principal_angles(v, axes) for k, v in private['planes'].items()}
    return public


def run(world, strength, counts, alphas, settings=None, privileged_plane=False, historical=False):
    """Evaluate one world; without settings the DIRECT_MLP is skipped and Torch is never imported."""
    begin, namespace, kl = time.perf_counter(), world_key(world, strength, historical), N.STRENGTHS[strength]
    rho, axes = math.sqrt(kl / (kl + 2)), O.directions(namespace)
    checks = O.law_checks(kl, rho, axes)
    observed, privileged = O.cohorts(namespace, counts, rho, axes)
    simulation = time.perf_counter() - begin
    seed = int.from_bytes(hashlib.sha256(f'{namespace}|NEURAL'.encode()).digest()[:4], 'little')
    plane_starts = frames(namespace, 'N3_PLANE_STARTS', STARTS, O.AXES)
    random_start = frames(namespace, 'N3_CONTEXT_START', 1, C.WIDTH)
    origin, rows = 'HISTORICAL_PARENT_WORLD' if historical else 'FRESH_N3_WORLD', []

    def emit(size, cell, items):
        for item in items:
            rows.append(dict(namespace=namespace, world=world, world_origin=origin, law=O.LAW, strength=kl,
                             train_size=size, cell=cell, access=ACCESS.get(cell, ''), prior=PRIOR.get(cell, ''), **item))

    emit(0, O.ORACLE, N.arm_rows(O.ORACLE, privileged, observed, alphas))
    train_x, train_y = (v[0] for v in observed['TRAIN'])
    dev = [v[0] for v in observed['DEV']]
    for size in counts['train']:
        x, y = train_x[:size], train_y[:size]
        plan = {PLANE: partial(fit_product, PLANE, None, plane_starts, x, y, *dev),
                RANDOM: partial(fit_product, RANDOM, np.eye(C.WIDTH), random_start, x, y, *dev),
                HERMITE: partial(fit_hermite, x, y)}
        if settings:
            plan[DIRECT] = partial(fit_direct, x, y, *dev, seed=seed, **settings)
        if privileged_plane:
            true_plane = np.linalg.eigh(axes.T @ axes)[1][:, -O.AXES:]
            plan[KNOWN] = partial(fit_product, KNOWN, true_plane, plane_starts, x, y, *dev)
        for arm, fit in plan.items():
            emit(size, arm, N.evaluate_cell(fit, observed, alphas, publish=partial(public_record, axes)))
    cells = [row for row in rows if row['table'] == 'CELL']
    failed = [dict(train_size=row['train_size'], cell=row['cell']) for row in cells if row['status'] == 'FAILED']
    design = dict(
        world_key=dict(namespace=namespace, origin=origin, world=world, family=O.FAMILY if historical else FAMILY,
                       parents=[C.FAMILY, N.FAMILY, O.FAMILY],
                       rule='independent of counts, TRAIN size and models; strengths are not paired'),
        counts=counts, alphas=alphas, strength=dict(name=strength, kl=kl, fixed=True),
        generator=dict(rho=rho, width=C.WIDTH, hidden_axes=O.AXES, **checks),
        sample_balance={c: C.balance_summary(observed[c][1], privileged[c], rho) for c in observed},
        clock=dict(days=C.DAYS, first_day=K.FIRST_DAY, onset_day=K.ONSET_DAY,
                   last_useful_day=K.ONSET_DAY + K.HORIZON - 1, cap=K.HORIZON, inclusive=True),
        direct=dict(settings, seed=seed) if settings else 'NOT_RUN_COMPARATORS_ONLY',
        privileged_plane='RUN_AS_DIAGNOSTIC' if privileged_plane else 'NOT_RUN',
        definitions=dict(c1=C.DEFINITIONS, n3=DEFINITIONS, access=ACCESS, prior=PRIOR, clip=C.R_MAX),
        oracle=f'{O.ORACLE} is reported once at train_size 0 and uses the privileged true axes and rho',
        seconds=dict(simulation=simulation, cells=sum(row['seconds'] for row in cells),
                     total=time.perf_counter() - begin),
        versions=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
                      torch=getattr(sys.modules.get('torch'), '__version__', None)),
        finite_cells=len(cells) - len(failed), failed_cells=failed, missing_values=N.MISSING, limitations=LIMITATIONS,
        status='EXPLORATORY_SCREEN_NO_HOLD_OR_ALT_SELECTION')
    emit(0, '', [dict(table='DESIGN', arm='', item=item, value=N.dumps(value)) for item, value in design.items()])
    return rows


def parser():
    """Command line of the N3 comparator."""
    p = argparse.ArgumentParser(description='L4-N3 four-index structured comparator (synthetic, exploratory, p=8)')
    p.add_argument('--world', type=int, default=0, help='fresh world index; use a separate one for smoke runs')
    p.add_argument('--historical', action='store_true', help='rerun parent C2C world 0 instead of a fresh world')
    p.add_argument('--strength', choices=tuple(N.STRENGTHS), default='strong')
    p.add_argument('--train', type=int, nargs='+', default=[8192, 32768], help='nested TRAIN row counts')
    for name, default in (('dev', 4096), ('cal', 256), ('hold', 512), ('alt', 128)):
        p.add_argument(f'--{name}', type=int, default=default)
    p.add_argument('--alpha', type=float, nargs='+', choices=N.ALPHAS, default=list(N.ALPHAS))
    p.add_argument('--privileged-plane', action='store_true', help='add the diagnostic arm that knows the true plane')
    p.add_argument('--comparators-only', action='store_true', help='skip DIRECT_MLP and never import Torch')
    for name, default in (('latent-dim', 4), ('width', 32), ('batch-size', 512), ('epochs', 30), ('threads', 4)):
        p.add_argument(f'--{name}', type=int, default=default, help='DIRECT_MLP setting')
    p.add_argument('--device', choices=('cpu', 'cuda'), default='cpu', help='DIRECT_MLP device')
    p.add_argument('--output', required=True, help='new aggregate CSV')
    return p


def main(argv=None, saver=None):
    """Run the comparator and save one CSV; returns 1 if any cell failed its numeric checks."""
    p = parser()
    a = p.parse_args(argv)
    counts = dict(train=tuple(sorted(set(a.train))), dev=a.dev, cal=a.cal, hold=a.hold, alt=a.alt)
    if min(*counts['train'], a.dev) < 128 or min(a.hold, a.alt) < 2 or a.world < 0 or os.path.exists(a.output):
        p.error('need train and dev >= 128, hold and alt >= 2, world >= 0 and an output path that does not exist')
    if a.historical and a.world != 0:
        p.error('--historical is defined for parent world 0 only')
    if a.latent_dim < 2 or a.batch_size < 4 or min(a.width, a.epochs, a.threads) < 1:
        p.error('need latent-dim >= 2, batch-size >= 4 and positive width, epochs and threads')
    try:
        for alpha in a.alpha:
            rank_boundary(np.zeros(a.cal), alpha)
    except ValueError as error:
        p.error(f'--cal {a.cal}: {error}')
    settings = None
    if not a.comparators_only:
        try:
            import torch
        except ImportError as error:
            p.error(f'{DIRECT} is unavailable ({error}); pass --comparators-only to run without it')
        torch.set_num_threads(a.threads)
        settings = dict(latent_dim=a.latent_dim, width=a.width, batch_size=a.batch_size, epochs=a.epochs,
                        device=a.device)
    if saver is None:
        from experiments.audit_c10dr_run import repo_saver
        saver = repo_saver()
    rows = run(a.world, a.strength, counts, sorted(set(a.alpha), reverse=True), settings, a.privileged_plane,
               a.historical)
    if os.path.exists(a.output):
        raise FileExistsError(a.output)
    fields = dict.fromkeys(k for row in rows for k in row)
    saver(a.output, [{k: row.get(k) for k in fields} for row in rows])
    return int(any(row.get('status') == 'FAILED' for row in rows))


if __name__ == '__main__':
    sys.exit(main())
