"""Exploratory L4-C2C screen: the C2A evaluator on a four-axis sign-product law, p = 8.

Null: corr(Y1,Y2|c) = rho*h(c), h = sign(a.c)*sign(b.c)*sign(d.c)*sign(e.c) with orthonormal hidden axes.
ALT replaces r by -r from day 126. P(h=1) = 1/2 and rows are iid, so the law of the Y trajectory is unchanged.
Each monomial of degree <= 2 in the rotated coordinates omits at least two sign factors: its moment with h is zero.
C1 supplies streams, readouts, policies and the GCV ridge; C2A supplies the cell evaluator and the neural arms.
HERMITE_FOUR_RIDGE is told the relevant degree only. The axes and null r reach the generator and oracle alone.
A world key depends on the family, strength and world index only: TRAIN sizes and path counts are nested prefixes.
Smoke runs should use another --world, because small counts reveal prefixes of the full cohorts.
"""
import hashlib
import math
import os
import sys
import time
from functools import partial
from itertools import combinations_with_replacement

import numpy as np
import scipy
from numpy.polynomial.hermite_e import hermevander

from experiments import audit_angular_kernel as K
from experiments import conditional_l4_context as C
from experiments import conditional_l4_neural as N
from experiments.jepa_cond.audit_metrics import rank_boundary

FAMILY, LAW = 'l4-conditional-neural-20261224T212444Z-c2c', 'sign_product_four'
ORACLE, ARM = 'ORACLE_C2C', 'HERMITE_FOUR_RIDGE'
AXES, DEGREE, LATENT_DIMS = 4, 4, (2, 4, 8)
EXPONENTS = np.stack([np.bincount(c, minlength=C.WIDTH)
                      for c in combinations_with_replacement(range(C.WIDTH), DEGREE)])
NORMS = np.sqrt([math.factorial(k) for k in range(DEGREE + 1)])
ACCESS = {ORACLE: 'PRIVILEGED_TRUE_AXES_AND_RHO', 'EWMA': 'STRICTLY_LAGGED_OUTCOMES', 'STATIC': 'NO_CONTEXT',
          'MARGINAL_ONLY': 'NO_CONTEXT', ARM: 'CONTEXT_ONLY_KNOWN_RELEVANT_DEGREE'}
HERMITE = (f'C1 GCV ridge on all {len(EXPONENTS)} normalized degree-{DEGREE} Hermite products of the 8 raw contexts; '
           'told the relevant degree, not the axes; spans (2/pi)^4 = .164 of the variance of h')
LIMITATIONS = (
    'synthetic iid Gaussian law with known unit marginals, p=8 and one flip day; no claim about real data',
    'one world and one training seed per run; cells share cohorts and are not independent replications',
    'neural fits receive DEV, so their DEV metrics may be optimistic; HOLD gains are evaluation only',
    f'{ARM} knows the relevant degree and omits the higher-degree part of h; it is not an upper bound',
    'cutoffs share a nominal alpha, not an attained risk; HOLD and ALT select nothing')


def world_key(world, strength='strong'):
    """Name the streams of one C2C world; strengths use separate, unpaired namespaces."""
    return f'{FAMILY}-{strength}-world{world}'


def directions(namespace):
    """Four orthonormal hidden rows from the dedicated generator stream."""
    q, r = np.linalg.qr(C.stream(namespace, 'GENERATOR', 0, 'DIRECTIONS').standard_normal((AXES, C.WIDTH)).T)
    return (q * np.sign(np.diag(r))).T


def null_correlation(x, rho, axes):
    """True null r(c) = rho*h(c); generator and oracle use only."""
    return rho * np.where(x @ axes.T >= 0, 1., -1.).prod(-1)


def law_checks(kl, rho, axes):
    """Check orthonormal axes, which make the four signs independent and h balanced, and the C1 flip KL."""
    error = float(np.abs(axes @ axes.T - np.eye(AXES)).max())
    if error > 1e-12:
        raise ValueError('hidden axes must be orthonormal')
    return dict(C.law_checks('nonlinear', kl, rho, axes[:2]), prob_h_positive=.5, orthonormality_error=error)


def cohort(namespace, role, count, rho, axes, days=C.DAYS, flip=False):
    """Observed contexts and outcomes, plus the null r(c), which never reflects the flip."""
    if flip and role != 'ALT':
        raise ValueError('only ALT may be flipped')
    x, e = (np.stack(v) for v in zip(*(C.draw(namespace, role, base, days) for base in range(count))))
    null_r = null_correlation(x, rho, axes)
    r = null_r.copy()
    if flip:
        r[:, C.ONSET:] *= -1
    return x, np.stack([e[..., 0], r * e[..., 0] + np.sqrt(1 - r * r) * e[..., 1]], -1), null_r


def cohorts(namespace, counts, rho, axes):
    """Simulate every role; observed (contexts, outcomes) are kept apart from the privileged null correlations."""
    plan = dict(TRAIN=('TRAIN', 1, max(counts['train']), False), DEV=('DEV', 1, counts['dev'], False),
                CAL=('CAL', counts['cal'], C.DAYS, False), HOLD=('HOLD', counts['hold'], C.DAYS, False),
                ALT=('ALT', counts['alt'], C.DAYS, True), TWIN=('ALT', counts['alt'], C.DAYS, False))
    observed, privileged = {}, {}
    for name, (role, count, days, flip) in plan.items():
        x, y, privileged[name] = cohort(namespace, role, count, rho, axes, days, flip)
        observed[name] = x, y
    return observed, privileged


def hermite_four(x):
    """All degree-four multivariate Hermite products, orthonormal under the standard Gaussian context law."""
    table, out = hermevander(x, DEGREE) / NORMS, np.ones((len(x), len(EXPONENTS)))
    for j in range(C.WIDTH):
        out *= table[:, j, EXPONENTS[:, j]]
    return out


def fit_comparators(x, y):
    """Fit the C1 arms and the order-four ridge on TRAIN; only EWMA reads outcomes and the record is private."""
    start = time.perf_counter()
    models, penalties = C.fit_forecasters(x, y)
    moments, record = C.fit_moments(x, y)
    models.update(moments)
    middle = time.perf_counter()
    models[ARM], penalties[ARM] = C.ridge(hermite_four, x, y.prod(-1))
    seconds = dict(c1=middle - start, hermite=time.perf_counter() - middle)
    return ({arm: model if arm == 'EWMA' else N.blind(model) for arm, model in models.items()},
            dict(penalties=penalties, moments=record, rows=len(x), seconds=seconds))


def public_comparators(private):
    """Keep scalars only: fitted directions, moments, coefficients and amplitudes never reach the export."""
    moments, penalties = private['moments'], private['penalties']
    start, stop = moments['amplitude_rows']
    return dict(
        penalties=penalties,
        moments=dict(direction_rows=start, amplitude_rows=stop - start, eigenvalue_max=moments['eigenvalues'][0],
                     eigenvalue_min=moments['eigenvalues'][1]),
        hermite=dict(features=len(EXPONENTS), parameter_count=len(EXPONENTS) + 1, rows=private['rows'],
                     penalty_at_grid_edge=penalties[ARM] in (C.PENALTIES[0], C.PENALTIES[-1])),
        cost=dict(optimizer_steps=0, seconds=private['seconds']))


def public_neural(diagnostics):
    """Reduce neural diagnostics to scalars and report the optimizer and probe work actually done."""
    public = {}
    for arm, record in diagnostics.items():
        scalars = {k: v for k, v in record.items() if not isinstance(v, list)}
        for k, v in record.items():
            if k.startswith('train_'):
                scalars[f'{k}_at_chosen'] = v[record['chosen_epoch'] - 1]
            elif isinstance(v, list) and v:
                scalars[f'{k}_min'] = min(v)
        fits = record['dev_evaluations'] + 1 if record['probe_rows'] else 0
        public[arm] = dict(scalars, cost=dict(
            optimizer_steps=record['steps'], optimizer_rows=record['pretrain_rows_seen'], probe_fits=fits,
            probe_rows_total=fits * record['probe_rows'], fit_seconds=record['fit_seconds']))
    return public


def run(world, strength, counts, alphas, latent_dims=(), settings=None, fitter=None):
    """Evaluate one world; without a fitter only the oracle and the TRAIN-only comparators run."""
    start, namespace, kl = time.perf_counter(), world_key(world, strength), N.STRENGTHS[strength]
    rho, axes = math.sqrt(kl / (kl + 2)), directions(namespace)
    checks = law_checks(kl, rho, axes)
    observed, privileged = cohorts(namespace, counts, rho, axes)
    simulation = time.perf_counter() - start
    seed = int.from_bytes(hashlib.sha256(f'{namespace}|NEURAL'.encode()).digest()[:4], 'little')
    rows = []

    def emit(size, latent, items):
        for item in items:
            access = ACCESS.get(item['arm'], 'CONTEXT_ONLY') if item['arm'] else ''
            rows.append(dict(namespace=namespace, world=world, law=LAW, strength=kl, train_size=size,
                             latent_dim=latent, access=access, **item))

    emit(0, None, N.arm_rows(ORACLE, privileged, observed, alphas))
    train_x, train_y = (v[0] for v in observed['TRAIN'])
    dev = [v[0] for v in observed['DEV']]
    for size in counts['train']:
        x, y = train_x[:size], train_y[:size]
        emit(size, None, N.evaluate_cell(partial(fit_comparators, x, y), observed, alphas, y, public_comparators))
        for latent in latent_dims if fitter else ():
            fit = partial(fitter, x, y, *dev, latent_dim=latent, seed=seed, **settings)
            emit(size, latent, N.evaluate_cell(fit, observed, alphas, publish=public_neural))
    cells = [row for row in rows if row['table'] == 'CELL']
    costs = dict(simulation=simulation, comparators=sum(c['seconds'] for c in cells if c['latent_dim'] is None),
                 neural=sum(c['seconds'] for c in cells if c['latent_dim'] is not None),
                 total=time.perf_counter() - start)
    design = dict(
        world_key=dict(namespace=namespace, family=FAMILY, world=world, parents=[C.FAMILY, N.FAMILY],
                       rule='independent of counts, TRAIN size and models; strengths are not paired'),
        counts=counts, alphas=alphas, strength=dict(name=strength, kl=kl, fixed=True),
        generator=dict(rho=rho, width=C.WIDTH, hidden_axes=AXES, **checks),
        sample_balance={c: C.balance_summary(observed[c][1], privileged[c], rho) for c in observed},
        clock=dict(days=C.DAYS, first_day=K.FIRST_DAY, onset_day=K.ONSET_DAY,
                   last_useful_day=K.ONSET_DAY + K.HORIZON - 1, cap=K.HORIZON, inclusive=True),
        neural=dict(settings, latent_dims=latent_dims, seed=seed) if fitter else 'NOT_RUN_COMPARATORS_ONLY',
        definitions=dict(c1=C.DEFINITIONS, moments=C.MOMENT_DEFINITIONS, hermite=HERMITE, access=ACCESS, clip=C.R_MAX),
        oracle=f'{ORACLE} is reported once at train_size 0 and uses the privileged true axes and rho',
        seconds=costs, versions=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
                                     torch=getattr(sys.modules.get('torch'), '__version__', None)),
        failed_cells=sum(c['status'] == 'FAILED' for c in cells), missing_values=N.MISSING, limitations=LIMITATIONS,
        status='EXPLORATORY_SCREEN_NO_HOLD_OR_ALT_SELECTION')
    emit(0, None, [dict(table='DESIGN', arm='', item=item, value=N.dumps(value)) for item, value in design.items()])
    return rows


def parser():
    """C2A command line with the C2C description and default latent widths."""
    p = N.parser()
    p.description = 'L4-C2C four-axis sign-product screen (synthetic, exploratory, p=8)'
    p.set_defaults(latent_dim=[4, 8])
    return p


def main(argv=None, saver=None, fitter=None):
    """Run the screen and save one CSV; returns 1 if any cell failed its numeric checks."""
    p = parser()
    a = p.parse_args(argv)
    counts = dict(train=tuple(sorted(set(a.train))), dev=a.dev, cal=a.cal, hold=a.hold, alt=a.alt)
    if min(*counts['train'], a.dev) < 128 or min(a.hold, a.alt) < 2 or a.world < 0 or os.path.exists(a.output):
        p.error('need train and dev >= 128, hold and alt >= 2, world >= 0 and an output path that does not exist')
    if a.context_dim != C.WIDTH:
        p.error(f'--context-dim {a.context_dim}: the C2C screen is defined for p={C.WIDTH} only')
    if min(a.width, a.batch_size, a.epochs) < 1 or not set(a.latent_dim) <= set(LATENT_DIMS):
        p.error(f'neural settings must be positive and latent dimensions among {LATENT_DIMS}')
    try:
        for alpha in a.alpha:
            rank_boundary(np.zeros(a.cal), alpha)
    except ValueError as error:
        p.error(f'--cal {a.cal}: {error}')
    if a.comparators_only:
        fitter = None
    elif fitter is None:
        try:
            from experiments.conditional_l4_neural_models import fit_models as fitter
        except ImportError as error:
            p.error(f'neural arms are unavailable ({error}); pass --comparators-only to run without them')
    if saver is None:
        from experiments.audit_c10dr_run import repo_saver
        saver = repo_saver()
    settings = dict(width=a.width, batch_size=a.batch_size, epochs=a.epochs, device=a.device)
    rows = run(a.world, a.strength, counts, sorted(set(a.alpha), reverse=True), sorted(set(a.latent_dim)), settings,
               fitter)
    if os.path.exists(a.output):
        raise FileExistsError(a.output)
    fields = dict.fromkeys(k for row in rows for k in row)
    saver(a.output, [{k: row.get(k) for k in fields} for row in rows])
    return int(any(row.get('status') == 'FAILED' for row in rows))


if __name__ == '__main__':
    sys.exit(main())
