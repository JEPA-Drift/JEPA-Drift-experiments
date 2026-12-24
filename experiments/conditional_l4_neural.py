"""Exploratory L4-C2A evaluator: neural forecasters in the C1 nonlinear flip law on fresh worlds, p = 8.

C1 supplies the generator, comparators, readouts and policies; neural arms come from conditional_l4_neural_models.
MATCHED_PRODUCT is a smooth two-axis product fitted to TRAIN outcomes by conditional_l4_matched.
A world key depends on the family, strength and world index only: TRAIN sizes and path counts are nested prefixes.
Smoke runs should use another --world, because small counts reveal prefixes of the full cohorts.
TWIN is ALT without the flip. No fitted forecaster reads the true axes or rho; offline recovery errors use the axes.
"""
import argparse
import hashlib
import json
import math
import os
import sys
import time
from functools import partial

import numpy as np
import scipy

from experiments import audit_angular_kernel as K
from experiments import conditional_l4_context as C
from experiments import conditional_l4_matched as M
from experiments.jepa_cond.audit_metrics import rank_boundary

FAMILY, LAW = 'l4-conditional-neural-20261224T212444Z-c2a', 'nonlinear'
STRENGTHS = dict(strong=C.STRENGTHS[0], weak=C.STRENGTHS[1])
ALPHAS = (.01, .025, .05, .075)
EVALUATED = ('CAL', 'HOLD', 'ALT', 'TWIN')
BOUND_ROUNDOFF = 1e-6
NUMERIC_ERRORS = (ArithmeticError, ValueError, np.linalg.LinAlgError)
ACCESS = dict(ORACLE_C1='PRIVILEGED_TRUE_AXES_AND_RHO', EWMA='STRICTLY_LAGGED_OUTCOMES', STATIC='NO_CONTEXT',
              MARGINAL_ONLY='NO_CONTEXT', MATCHED_PRODUCT='CONTEXT_ONLY_KNOWN_PRODUCT_FORM')
LIMITATIONS = (
    'synthetic Gaussian law with known unit marginals, p=8 and one flip day; no claim about real data',
    'one world and one training seed per run; cells share cohorts and are not independent replications',
    'neural fits receive DEV, so their DEV metrics may be optimistic; HOLD gains are evaluation only',
    'MATCHED_PRODUCT is told the two-axis product form, not the axes or rho; it is not a generic learner',
    'cutoffs share a nominal alpha, not an attained risk; HOLD and ALT select nothing')
MISSING = 'blank means inapplicable to the row; a blank POLICY delay means no useful hit (delay_defined is False)'


def world_key(world, strength='strong'):
    """Name the streams of one world; strengths use separate, unpaired namespaces."""
    return f'{FAMILY}-{strength}-world{world}'


def dumps(value):
    """Strict JSON: non-finite numbers raise ValueError."""
    return json.dumps(value, sort_keys=True, allow_nan=False,
                      default=lambda o: o.tolist() if hasattr(o, 'tolist') else str(o))


def cohorts(namespace, counts, rho, axes):
    """Simulate every role; observed (contexts, outcomes) are kept apart from the privileged null correlations."""
    plan = dict(TRAIN=('TRAIN', 1, max(counts['train']), False), DEV=('DEV', 1, counts['dev'], False),
                CAL=('CAL', counts['cal'], C.DAYS, False), HOLD=('HOLD', counts['hold'], C.DAYS, False),
                ALT=('ALT', counts['alt'], C.DAYS, True), TWIN=('ALT', counts['alt'], C.DAYS, False))
    observed, privileged = {}, {}
    for name, (role, count, days, flip) in plan.items():
        x, y, privileged[name] = C.cohort(namespace, role, count, LAW, rho, axes, days, flip)
        observed[name] = x, y
    return observed, privileged


def blind(model):
    """Hide outcomes from a C1 predictor, which then sees only their shape."""
    return lambda x: model(x, np.zeros((*x.shape[:-1], 2)))


def fit_comparators(x, y):
    """Fit the C1 and matched arms on TRAIN; only EWMA reads outcomes and the diagnostics are private."""
    models, penalties = C.fit_forecasters(x, y)
    moments, record = C.fit_moments(x, y)
    models.update(moments)
    models[M.ARM], weights, matched = M.fit_matched(x, y)
    return ({arm: model if arm == 'EWMA' else blind(model) for arm, model in models.items()},
            dict(penalties=penalties, moments=record, matched=matched, weights=weights))


def recovery(estimated, axes):
    """Offline scalars for two estimated directions: largest principal-angle sine and worst matched |cosine|."""
    left, right = (np.linalg.qr(np.transpose(v))[0] for v in (estimated, axes))
    cosine = np.linalg.svd(left.T @ right, compute_uv=False).min()
    units = estimated / np.maximum(np.linalg.norm(estimated, axis=1, keepdims=True), 1e-300)
    match = np.abs(units @ axes.T)
    return dict(subspace_error=math.sqrt(max(0., 1 - float(cosine) ** 2)),
                worst_axis_cosine=float(max(np.diag(match).min(), np.diag(match[::-1]).min())))


def public_diagnostics(axes, private):
    """Keep scalars only: fitted directions, moments, weights and amplitudes never reach the export."""
    moments, weights = private['moments'], private['weights']
    top, bottom = np.array(moments['eigenvectors'])
    start, stop = moments['amplitude_rows']
    return dict(
        penalties=private['penalties'],
        moments=dict(direction_rows=start, amplitude_rows=stop - start, eigenvalue_max=moments['eigenvalues'][0],
                     eigenvalue_min=moments['eigenvalues'][1],
                     parameter_count=dict(MOMENT_LINEAR=C.WIDTH + 1, MOMENT_PRODUCT=2 * C.WIDTH + 1),
                     recovery=recovery(np.stack([top + bottom, top - bottom]), axes)),
        matched=dict(private['matched'], start_recovery=recovery(weights['start'], axes),
                     recovery=recovery(weights['fitted'], axes)))


def forecast(arm, model, x, y):
    """Evaluate one predictor, passing outcomes to EWMA alone, and reject malformed or unbounded values."""
    r = np.asarray(model(x, y) if arm == 'EWMA' else model(x), dtype=float)
    if r.shape != x.shape[:-1] or not np.isfinite(r).all() or np.abs(r).max() > C.R_MAX + BOUND_ROUNDOFF:
        raise ValueError(f'{arm}: forecasts must be finite, bounded by {C.R_MAX} and shaped like the contexts')
    return r


def policies(arm, readout, scores, alphas):
    """C1 policy rows with CAL-only strict cutoffs."""
    return [dict(row, table='POLICY', arm=arm, readout=readout, delay_defined=row['delay'] is not None)
            for row in C.policy_rows(scores, alphas)]


def arm_rows(arm, forecasts, observed, alphas):
    """Predictive metrics and both readout policies of one arm; HOLD standard errors are across paths."""
    def gains(role):
        y, r = observed[role][1], forecasts[role]
        return C.qml(y, np.zeros_like(r)) - C.qml(y, r)
    y, r = observed['DEV'][1], forecasts['DEV']
    dev, hold = gains('DEV'), gains('HOLD').mean(1)
    rows = [dict(
        table='FORECAST', arm=arm, n_dev=dev.size, dev_qml=float(C.qml(y, r).mean()), dev_qml_gain=float(dev.mean()),
        dev_qml_gain_se=float(dev.std(ddof=1) / math.sqrt(dev.size)),
        dev_product_mse=float(((y.prod(-1) - r) ** 2).mean()), dev_clip_rate=float((np.abs(r) >= C.R_MAX).mean()),
        n_hold=len(hold), hold_qml_gain=float(hold.mean()),
        hold_qml_gain_se=float(hold.std(ddof=1) / math.sqrt(len(hold))))]
    for readout, score in C.READOUTS.items():
        rows += policies(arm, readout, {c: score(observed[c][1], forecasts[c]) for c in EVALUATED}, alphas)
    return rows


def marginal_rows(y, observed, alphas):
    """Context-free C1 bank standardized on TRAIN outcomes."""
    bank = C.channels(y)
    mean, sd = bank.mean(1), bank.std(1)
    return policies('MARGINAL_ONLY', 'MARGINAL_BANK',
                    {c: C.marginal_bank(observed[c][1], mean, sd) for c in EVALUATED}, alphas)


def evaluate_cell(fit, observed, alphas, train_y=None, publish=lambda diagnostics: diagnostics):
    """Fit and evaluate one cell; a numeric failure discards its metrics and leaves one FAILED row."""
    begin, fit_seconds = time.perf_counter(), None
    try:
        models, diagnostics = fit()
        fit_seconds = time.perf_counter() - begin
        if not models:
            raise ValueError('the fitter returned no models')
        rows = [] if train_y is None else marginal_rows(train_y, observed, alphas)
        for arm, model in models.items():
            forecasts = {c: forecast(arm, model, *observed[c]) for c in ('DEV', *EVALUATED)}
            rows += arm_rows(arm, forecasts, observed, alphas)
        status, value = 'OK', dumps(publish(diagnostics))
    except NUMERIC_ERRORS as error:
        rows, status, value = [], 'FAILED', dumps(dict(error=f'{type(error).__name__}: {error}'))
    return [*rows, dict(table='CELL', arm='', status=status, value=value, fit_seconds=fit_seconds,
                        seconds=time.perf_counter() - begin)]


def run(world, strength, counts, alphas, latent_dims=(), settings=None, fitter=None):
    """Evaluate one world; without a fitter only the oracle and the C1 comparators run."""
    start, namespace, kl = time.perf_counter(), world_key(world, strength), STRENGTHS[strength]
    rho, axes = math.sqrt(kl / (kl + 2)), C.directions(namespace)
    checks = C.law_checks(LAW, kl, rho, axes)
    observed, privileged = cohorts(namespace, counts, rho, axes)
    simulation = time.perf_counter() - start
    seed = int.from_bytes(hashlib.sha256(f'{namespace}|NEURAL'.encode()).digest()[:4], 'little')
    rows = []

    def emit(size, latent, items):
        for item in items:
            access = ACCESS.get(item['arm'], 'CONTEXT_ONLY') if item['arm'] else ''
            rows.append(dict(namespace=namespace, world=world, law=LAW, strength=kl, train_size=size,
                             latent_dim=latent, access=access, **item))

    emit(0, None, arm_rows('ORACLE_C1', privileged, observed, alphas))
    train_x, train_y = (v[0] for v in observed['TRAIN'])
    dev = [v[0] for v in observed['DEV']]
    for size in counts['train']:
        x, y = train_x[:size], train_y[:size]
        emit(size, None, evaluate_cell(partial(fit_comparators, x, y), observed, alphas, y,
                                       partial(public_diagnostics, axes)))
        for latent in latent_dims if fitter else ():
            fit = partial(fitter, x, y, *dev, latent_dim=latent, seed=seed, **settings)
            emit(size, latent, evaluate_cell(fit, observed, alphas))
    cells = [row for row in rows if row['table'] == 'CELL']
    costs = dict(simulation=simulation, comparators=sum(c['seconds'] for c in cells if c['latent_dim'] is None),
                 neural=sum(c['seconds'] for c in cells if c['latent_dim'] is not None),
                 total=time.perf_counter() - start)
    design = dict(
        world_key=dict(namespace=namespace, family=FAMILY, world=world, parent=C.FAMILY,
                       rule='independent of counts, TRAIN size and models; strengths are not paired'),
        counts=counts, alphas=alphas, strength=dict(name=strength, kl=kl, fixed=True),
        generator=dict(rho=rho, width=C.WIDTH, **checks),
        sample_balance={c: C.balance_summary(observed[c][1], privileged[c], rho) for c in observed},
        clock=dict(days=C.DAYS, first_day=K.FIRST_DAY, onset_day=K.ONSET_DAY,
                   last_useful_day=K.ONSET_DAY + K.HORIZON - 1, cap=K.HORIZON, inclusive=True),
        neural=dict(settings, latent_dims=latent_dims, seed=seed) if fitter else 'NOT_RUN_COMPARATORS_ONLY',
        definitions=dict(c1=C.DEFINITIONS, moments=C.MOMENT_DEFINITIONS, matched=M.DEFINITIONS, access=ACCESS,
                         clip=C.R_MAX),
        oracle='ORACLE_C1 is reported once at train_size 0 and uses the privileged true axes and rho',
        seconds=costs, versions=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
                                     torch=getattr(sys.modules.get('torch'), '__version__', None)),
        failed_cells=sum(c['status'] == 'FAILED' for c in cells), missing_values=MISSING, limitations=LIMITATIONS,
        status='EXPLORATORY_SCREEN_NO_HOLD_OR_ALT_SELECTION')
    emit(0, None, [dict(table='DESIGN', arm='', item=item, value=dumps(value)) for item, value in design.items()])
    return rows


def parser():
    """Command line of the C2A screen."""
    p = argparse.ArgumentParser(description='L4-C2A conditional neural screen (synthetic, exploratory)')
    p.add_argument('--world', type=int, default=0, help='world index; use a separate one for smoke runs')
    p.add_argument('--strength', choices=tuple(STRENGTHS), default='strong')
    p.add_argument('--train', type=int, nargs='+', default=[8192, 32768], help='nested TRAIN row counts')
    for name, default in (('dev', 4096), ('cal', 128), ('hold', 256), ('alt', 64)):
        p.add_argument(f'--{name}', type=int, default=default)
    p.add_argument('--alpha', type=float, nargs='+', choices=ALPHAS, default=[.025, .05])
    p.add_argument('--latent-dim', type=int, nargs='+', default=[2, 4])
    for name, default in (('width', 32), ('batch-size', 512), ('epochs', 30)):
        p.add_argument(f'--{name}', type=int, default=default)
    p.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    p.add_argument('--comparators-only', action='store_true', help='skip the neural arms and never import Torch')
    p.add_argument('--output', required=True, help='new aggregate CSV')
    return p


def main(argv=None, saver=None, fitter=None):
    """Run the screen and save one CSV; returns 1 if any cell failed its numeric checks."""
    p = parser()
    a = p.parse_args(argv)
    counts = dict(train=tuple(sorted(set(a.train))), dev=a.dev, cal=a.cal, hold=a.hold, alt=a.alt)
    if min(*counts['train'], a.dev) < 128 or min(a.hold, a.alt) < 2 or a.world < 0 or os.path.exists(a.output):
        p.error('need train and dev >= 128, hold and alt >= 2, world >= 0 and an output path that does not exist')
    if min(*a.latent_dim, a.width, a.batch_size, a.epochs) < 1:
        p.error('neural settings must be positive')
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
