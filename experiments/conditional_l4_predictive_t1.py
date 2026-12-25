"""L4 predictive T1A: synthetic task world, analytic representations, and shared probes and evaluation."""
import argparse
import hashlib
import json
import math
import os
import sys
import time
from typing import Callable, NamedTuple

import numpy as np

from experiments import audit_angular_kernel as K
from experiments import conditional_l4_context as C
from experiments.jepa_cond.audit_metrics import paired_contrast

FAMILY, LABEL = 'l4-predictive-signal-20261224T235326Z-t1a', 'EXPLORATORY_SYNTHETIC_COMMON_NOMINAL_ONLY'
STRENGTH = .2231435513142
RHO = math.sqrt(STRENGTH / (STRENGTH + 2))
AXES, DIM, CONTEXT_DIMS = 4, 4, (32, 8)
EDGES, HELD_OUT = ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3)), (2, 3)
ROLES = ('GENERATOR', 'MODEL', 'PRETRAIN', 'AUX_DEV', 'TRAIN', 'DEV', 'CAL', 'HOLD', 'ALT')
PURPOSES = ('AXES', 'PROJECTION', 'FITTER_SEED', 'CONTEXT', 'INNOVATION')
RESERVED = dict(GENERATOR=('AXES',), MODEL=('PROJECTION', 'FITTER_SEED'))
EVALUATED = ('CAL', 'HOLD', 'ALT', 'TWIN')
ALPHAS = (.01, .025, .05, .075)
PENALTIES, AUX_PENALTY = (100., 10., 1., .1, .01), .01
COUNTS = dict(aux=8192, aux_dev=4096, train=(128, 512, 2048), dev=4096, cal=256, hold=512, alt=128)
SMOKE = dict(aux=1024, aux_dev=256, train=(128,), dev=256, cal=100, hold=8, alt=8)
REFERENCE, BINARY = 'RAW_CONTEXT', ('HOLD_ALARM', 'ALT_USEFUL', 'TWIN_USEFUL')
TARGET_PROBE, FAILURES = 'DIRECT', (ArithmeticError, ValueError)
ROLE_ACCESS = dict(
    GENERATOR='axes: simulation, oracle and offline recovery only',
    MODEL='random projection and follow-on fitter seed',
    PRETRAIN='representation fits and auxiliary diagnostic probes; five observed tasks',
    AUX_DEV='follow-on checkpoint selection and auxiliary diagnostics; five observed tasks',
    TRAIN='target probe fits and standardization; held-out pair only',
    DEV='ridge penalty selection, so DEV gains are optimistic; contexts also serve offline recovery',
    CAL='strict cutoffs only', HOLD='null risk and predictive evaluation only',
    ALT='flip evaluation only', TWIN='ALT contexts and innovations without the flip, evaluation only')
DEFINITIONS = dict(
    MOMENT_PLANE='top 4 eigenvectors of sum_e H_e H_e^T, H_e = mean[y1*y2*(cc^T - I)] over the five PRETRAIN tasks',
    PCA='top 4 PRETRAIN context covariance eigenvectors; contexts are isotropic, so no signal is expected',
    RANDOM='orthonormal 4-plane from a MODEL stream', RAW_CONTEXT='all coordinates, target data only',
    ORACLE='true null r(c), never told of the flip onset; no probe, so it has no CONTRAST rows',
    PROBES='ridge of y1*y2 on TRAIN-standardized linear or linear plus degree-2 features, r clipped',
    capacity='probe parameters match across 4-dimensional embeddings; RAW_CONTEXT probes are larger',
    plane_error='offline: largest sine between the true 4-plane and the row space of a linear encoder',
    axis_r2='offline: in-sample R2 of true axis coordinates regressed on the embedding at DEV contexts',
    CONTRAST='arm minus RAW_CONTEXT at the same size, probe, readout and alpha, paired by base',
    monitors={name: C.DEFINITIONS[name] for name in C.READOUTS})


class Representation(NamedTuple):
    """Frozen encoder of (n, p) contexts into (n, d) embeddings, with its layer identity and fitting metadata."""

    encode: Callable
    layer: str
    access: str
    parameters: int
    macs: int
    seconds: float
    metadata: dict
    basis: object = None


class Extension(NamedTuple):
    """Opt-in target-only fitters(train, dev, dim, seed), contrast references, failure records and design items."""

    target_fitters: dict = {}
    references: tuple = (REFERENCE,)
    record_failures: bool = False
    design: dict = {}


def world_key(world, width, smoke=False):
    """Name one world; the key ignores counts because every cohort is a nested prefix."""
    return f'{FAMILY}-world{world}-p{width}' + '-smoke' * smoke


def stream(namespace, role, base, purpose):
    """Generator keyed by namespace, role, base and purpose; axes and model streams are reserved."""
    if purpose not in RESERVED.get(role, ('CONTEXT', 'INNOVATION')):
        raise ValueError(f'{role} may not draw {purpose}')
    words = np.frombuffer(hashlib.sha256(namespace.encode()).digest()[:16], '<u4').tolist()
    return np.random.default_rng(np.random.SeedSequence([*words, ROLES.index(role), base, PURPOSES.index(purpose)]))


def orthonormal(rng, width, count):
    """Haar orthonormal rows."""
    q, r = np.linalg.qr(rng.standard_normal((width, count)))
    return (q * np.sign(np.diag(r))).T


def correlation(x, axes, edge):
    """True null r(c) = rho*sign(a_i.c)*sign(a_j.c); generator and oracle use only."""
    signs = np.where(x @ axes[list(edge)].T >= 0, 1., -1.)
    return RHO * signs.prod(-1)


def pair_outcomes(e, r):
    """Unit-variance Gaussian pairs with conditional correlation r."""
    return np.stack([e[..., 0], r * e[..., 0] + np.sqrt(1 - r * r) * e[..., 1]], -1)


def auxiliary(namespace, role, count, axes):
    """Contexts (n, p) and outcomes (n, 5, 2) of the five observed tasks, with no held-out pair."""
    if role not in ('PRETRAIN', 'AUX_DEV'):
        raise ValueError('auxiliary tasks belong to PRETRAIN and AUX_DEV')
    x = stream(namespace, role, 0, 'CONTEXT').standard_normal((count, axes.shape[1]))
    e = stream(namespace, role, 0, 'INNOVATION').standard_normal((count, len(EDGES), 2))
    return x, pair_outcomes(e, np.stack([correlation(x, axes, edge) for edge in EDGES], -1))


def target(namespace, role, count, days, axes, flip=False):
    """Held-out contexts and outcomes by base, plus the privileged null r(c), which never reflects the flip."""
    if role not in ('TRAIN', 'DEV', 'CAL', 'HOLD', 'ALT') or flip and role != 'ALT':
        raise ValueError('invalid target role, or a flip outside ALT')
    x = np.stack([stream(namespace, role, b, 'CONTEXT').standard_normal((days, axes.shape[1])) for b in range(count)])
    e = np.stack([stream(namespace, role, b, 'INNOVATION').standard_normal((days, 2)) for b in range(count)])
    null_r = correlation(x, axes, HELD_OUT)
    r = null_r.copy()
    if flip:
        r[:, C.ONSET:] *= -1
    return x, pair_outcomes(e, r), null_r


def simulate(namespace, width, counts):
    """Return auxiliary data, observed target data, and privileged axes and oracle nulls as separate objects."""
    axes = orthonormal(stream(namespace, 'GENERATOR', 0, 'AXES'), width, AXES)
    aux = {role: auxiliary(namespace, role, counts[name], axes) for role, name in
           (('PRETRAIN', 'aux'), ('AUX_DEV', 'aux_dev'))}
    plan = dict(TRAIN=('TRAIN', 1, max(counts['train'])), DEV=('DEV', 1, counts['dev']),
                CAL=('CAL', counts['cal'], C.DAYS), HOLD=('HOLD', counts['hold'], C.DAYS),
                ALT=('ALT', counts['alt'], C.DAYS), TWIN=('ALT', counts['alt'], C.DAYS))
    observed, nulls = {}, {}
    for name, (role, count, days) in plan.items():
        x, y, nulls[name] = target(namespace, role, count, days, axes, flip=name == 'ALT')
        observed[name] = x, y
    return aux, observed, dict(axes=axes, null_r=nulls)


def linear_representation(basis, layer, access, begin, parameters=None, **metadata):
    """Wrap a frozen (d, p) linear map; parameters defaults to its entry count."""
    count = basis.size if parameters is None else parameters
    return Representation(lambda x: x @ basis.T, layer, access, count, count, time.perf_counter() - begin,
                          metadata, basis)


def moment_plane(x, y, dim=DIM):
    """Top eigenvectors and spectrum of sum H H^T over the product-weighted second moments of the given tasks."""
    products, identity = y.prod(-1), np.eye(x.shape[1])
    moments = [(x * q[:, None]).T @ x / len(x) - q.mean() * identity for q in products.T]
    values, vectors = np.linalg.eigh(sum(h @ h.T for h in moments))
    return vectors[:, ::-1][:, :dim].T, values[::-1]


def analytic_representations(pretrain, namespace):
    """Raw, moment-plane, PCA and random encoders; only PRETRAIN arrays and a MODEL stream enter."""
    x, y = pretrain
    width, begin = x.shape[1], time.perf_counter()
    arms = {REFERENCE: linear_representation(np.eye(width), 'context', 'TARGET_ONLY', begin, 0)}
    begin = time.perf_counter()
    basis, values = moment_plane(x, y)
    arms['MOMENT_PLANE'] = linear_representation(basis, 'linear_embedding', 'PRETRAIN_CONTEXTS_AND_FIVE_TASKS', begin,
                                                 eigenvalues=values[:DIM + 1].tolist())
    begin = time.perf_counter()
    values, vectors = np.linalg.eigh(np.cov(x, rowvar=False))
    arms['PCA'] = linear_representation(vectors[:, ::-1][:, :DIM].T, 'linear_embedding', 'PRETRAIN_CONTEXTS', begin,
                                        eigenvalues=values[::-1][:DIM + 1].tolist())
    begin = time.perf_counter()
    basis = orthonormal(stream(namespace, 'MODEL', 0, 'PROJECTION'), width, DIM)
    arms['RANDOM'] = linear_representation(basis, 'linear_embedding', 'NO_DATA', begin)
    return arms


def embed(representation, x):
    """Encode contexts of any leading shape in chunks and reject malformed embeddings."""
    flat = x.reshape(-1, x.shape[-1])
    z = np.concatenate([np.asarray(representation.encode(flat[i:i + C.CHUNK]), dtype=float)
                        for i in range(0, len(flat), C.CHUNK)])
    if z.ndim != 2 or len(z) != len(flat) or not np.isfinite(z).all():
        raise ValueError('an encoder must return one finite embedding row per context')
    return z.reshape(*x.shape[:-1], z.shape[1])


def quadratic(z):
    """Linear and all degree-2 monomials."""
    i, j = np.triu_indices(z.shape[1])
    return np.concatenate([z, z[:, i] * z[:, j]], 1)


PROBES = dict(LINEAR=lambda z: z, QUADRATIC=quadratic)


def fit_probe(features, z, y, dev_z, dev_y, penalties=PENALTIES):
    """Fit TRAIN-standardized ridge of y1*y2 and keep the penalty with the lowest DEV QML; returns bounded r."""
    f, products = features(z), y.prod(-1)
    centre, mean, sd = products.mean(), f.mean(0), f.std(0)
    sd = np.where(sd > 1e-12, sd, 1.)
    u, s, vt = np.linalg.svd((f - mean) / sd, full_matrices=False)
    projected, best = u.T @ (products - centre), None

    def predictor(coef):
        def predict(query):
            flat = query.reshape(-1, query.shape[-1])
            parts = [(features(flat[i:i + C.CHUNK]) - mean) / sd @ coef for i in range(0, len(flat), C.CHUNK)]
            return np.clip(centre + np.concatenate(parts), -C.R_MAX, C.R_MAX).reshape(query.shape[:-1])
        return predict
    for penalty in penalties:
        predict = predictor(vt.T @ (s / (s * s + len(z) * penalty) * projected))
        loss = float(C.qml(dev_y, predict(dev_z)).mean())
        if best is None or loss < best[0]:
            best = loss, penalty, predict
    return best[2], dict(penalty=best[1], probe_parameters=f.shape[1] + 1)


def qml_gain(y, r):
    """QML improvement over r = 0 per row."""
    return C.qml(y, np.zeros_like(r)) - C.qml(y, r)


def mean_se(values):
    """Mean and standard error over the entries of a vector."""
    return float(values.mean()), float(values.std(ddof=1) / math.sqrt(values.size))


def score(forecasts, observed, alphas):
    """Aggregate FORECAST and POLICY rows, plus in-memory base vectors used only for paired contrasts."""
    y, r = observed['DEV'][1], forecasts['DEV']
    dev, hold = qml_gain(y, r).ravel(), qml_gain(observed['HOLD'][1], forecasts['HOLD']).mean(1)
    (dev_gain, dev_se), (hold_gain, hold_se) = mean_se(dev), mean_se(hold)
    rows = [dict(table='FORECAST', n_dev=dev.size, dev_qml_gain=dev_gain, dev_qml_gain_se=dev_se,
                 dev_product_mse=float(((y.prod(-1) - r) ** 2).mean()), n_hold=len(hold), hold_qml_gain=hold_gain,
                 hold_qml_gain_se=hold_se, hold_clip_rate=float((np.abs(forecasts['HOLD']) >= C.R_MAX).mean()))]
    paths = {('', None): dict(HOLD_QML_GAIN=hold)}
    for readout, statistic in C.READOUTS.items():
        scores = {role: statistic(observed[role][1], forecasts[role]) for role in EVALUATED}
        for row in C.policy_rows(scores, alphas):
            rows.append(dict(row, table='POLICY', readout=readout))
            null, alt, twin = (K.first_hit_outcomes(scores[c], row['cutoff']) for c in ('HOLD', 'ALT', 'TWIN'))
            paths[readout, row['alpha']] = dict(HOLD_ALARM=null['alarm'], ALT_USEFUL=alt['useful'],
                                                ALT_LOSS=alt['loss'], TWIN_USEFUL=twin['useful'])
    return rows, paths


def evaluate(arm, representation, observed, sizes, alphas):
    """Fit both probes at every TRAIN size on one frozen representation and score the shared target cohorts."""
    z = {role: embed(representation, x) for role, (x, _) in observed.items()}
    rows, paths = [], {}
    for size in sizes:
        for probe, features in PROBES.items():
            begin = time.perf_counter()
            model, fit = fit_probe(features, z['TRAIN'][0, :size], observed['TRAIN'][1][0, :size],
                                   z['DEV'], observed['DEV'][1])
            fit_seconds = time.perf_counter() - begin
            cell, paths[size, probe] = score({role: model(z[role]) for role in ('DEV', *EVALUATED)}, observed, alphas)
            identity = dict(
                arm=arm, layer=representation.layer, access=representation.access, train_size=size, probe=probe,
                embedding_dim=z['DEV'].shape[-1], representation_parameters=representation.parameters,
                probe_fit_seconds=fit_seconds, cell_seconds=time.perf_counter() - begin, **fit)
            rows += [dict(identity, **row) for row in cell]
    return rows, paths


def evaluate_target(arm, fitter, observed, size, alphas, seed):
    """Fit one target-only forecaster on a TRAIN prefix with DEV selection and score the shared cohorts."""
    begin, (x, y), (dev_x, dev_y) = time.perf_counter(), observed['TRAIN'], observed['DEV']
    model = fitter((x[0, :size], y[0, :size]), (dev_x[0], dev_y[0]), dim=DIM, seed=seed)
    forecasts = {role: embed(model, observed[role][0]) for role in ('DEV', *EVALUATED)}
    if any(r.shape[-1] != 1 or np.abs(r).max() > C.R_MAX for r in forecasts.values()):
        raise ValueError('a target-only forecaster must return one bounded correlation per context')
    cell, paths = score({role: r[..., 0] for role, r in forecasts.items()}, observed, alphas)
    identity = dict(arm=arm, layer=model.layer, access=model.access, train_size=size, probe=TARGET_PROBE,
                    representation_parameters=model.parameters)
    rows = [dict(identity, probe_fit_seconds=model.seconds, cell_seconds=time.perf_counter() - begin, **row)
            for row in cell]
    rows.append(dict(identity, table='DIAGNOSTIC', representation_macs=model.macs,
                     representation_seconds=model.seconds, value=dumps(model.metadata)))
    return rows, {(size, TARGET_PROBE): paths}, model


def contrasts(arm, representation, paths, reference, name=REFERENCE, reference_probe=None):
    """Paired arm-minus-reference rows at matched size, readout and alpha, and matched probe unless one is named."""
    rows, extra = [], {} if reference_probe is None else dict(reference_probe=reference_probe)
    for (size, probe), cell in paths.items():
        for (readout, alpha), metrics in cell.items():
            for metric, values in metrics.items():
                base = reference[size, reference_probe or probe][readout, alpha][metric]
                rows.append(dict(table='CONTRAST', arm=arm, layer=representation.layer, access=representation.access,
                                 reference=name, train_size=size, probe=probe, readout=readout, alpha=alpha,
                                 metric=metric, **extra, **paired_contrast(values, base, binary=metric in BINARY)))
    return rows


def plane_error(basis, axes):
    """Largest principal-angle sine from the true plane to the row space of a full-rank linear map."""
    q = np.linalg.qr(np.transpose(basis))[0]
    return float(np.linalg.norm(axes - axes @ q @ q.T, 2))


def diagnose(representation, aux, observed, axes):
    """Offline axis recovery and auxiliary-task DEV gains at a fixed penalty; nothing is selected."""
    x = observed['DEV'][0][0]
    z, truth = embed(representation, x), x @ axes.T
    design = np.column_stack([np.ones(len(z)), z])
    residual = truth - design @ np.linalg.lstsq(design, truth, rcond=None)[0]
    r2 = 1 - residual.var(0) / truth.var(0)
    (train_x, train_y), (dev_x, dev_y) = aux['PRETRAIN'], aux['AUX_DEV']
    train_z, dev_z, gains = embed(representation, train_x), embed(representation, dev_x), []
    for task in range(len(EDGES)):
        model, _ = fit_probe(quadratic, train_z, train_y[:, task], dev_z, dev_y[:, task], (AUX_PENALTY,))
        gains.append(float(qml_gain(dev_y[:, task], model(dev_z)).mean()))
    basis = representation.basis
    return dict(plane_error=None if basis is None else plane_error(basis, axes), axis_r2_min=float(r2.min()),
                axis_r2_mean=float(r2.mean()), held_out_axis_r2_min=float(r2[list(HELD_OUT)].min()),
                aux_dev_qml_gain_min=min(gains), aux_dev_qml_gain_mean=float(np.mean(gains)))


def dumps(value):
    """Strict JSON with a string fallback for unusual metadata."""
    return json.dumps(value, sort_keys=True, allow_nan=False, default=str)


def run(world, width, counts, alphas, smoke=False, fitter=None, extension=Extension()):
    """Evaluate one world; fitter(pretrain, aux_dev, dim, seed) may add named frozen Representations."""
    start, namespace = time.perf_counter(), world_key(world, width, smoke)
    aux, observed, privileged = simulate(namespace, width, counts)
    axes, sizes = privileged['axes'], sorted(counts['train'])
    checks = C.law_checks('nonlinear', STRENGTH, RHO, axes[list(HELD_OUT)])
    simulation = time.perf_counter() - start
    arms = analytic_representations(aux['PRETRAIN'], namespace)
    seed = int(stream(namespace, 'MODEL', 0, 'FITTER_SEED').integers(2 ** 31))
    if fitter is not None:
        extra = fitter(aux['PRETRAIN'], aux['AUX_DEV'], dim=DIM, seed=seed)
        if set(extra) & {*arms, 'ORACLE'}:
            raise ValueError('a follow-on arm reuses an existing name')
        arms.update(extra)
    if set(extension.target_fitters) & {*arms, 'ORACLE'}:
        raise ValueError('a target-only arm reuses an existing name')
    oracle, _ = score(privileged['null_r'], observed, alphas)
    rows = [dict(row, arm='ORACLE', layer='', access='PRIVILEGED_TRUE_AXES_AND_RHO', train_size=0) for row in oracle]
    kept, failures = {}, []

    def failed(arm, error, size=None):
        if not extension.record_failures:
            raise error
        detail = dict(error=type(error).__name__, message=str(error))
        failures.append(dict(table='FAILURE', arm=arm, train_size=size, value=dumps(detail)))
    for arm, representation in arms.items():
        try:
            if isinstance(representation, Exception):
                raise representation
            cells, paths = evaluate(arm, representation, observed, sizes, alphas)
            for name, reference in kept.items():
                cells += contrasts(arm, representation, paths, reference, name)
            cells.append(dict(
                table='DIAGNOSTIC', arm=arm, layer=representation.layer, access=representation.access,
                representation_parameters=representation.parameters, representation_macs=representation.macs,
                representation_seconds=representation.seconds, value=dumps(representation.metadata),
                **diagnose(representation, aux, observed, axes)))
        except FAILURES as error:
            failed(arm, error)
            continue
        rows += cells
        if arm in extension.references:
            kept[arm] = paths
    for arm, fit in extension.target_fitters.items():
        for size in sizes:
            try:
                cells, paths, model = evaluate_target(arm, fit, observed, size, alphas, seed)
                for name, reference in kept.items():
                    for probe in PROBES:
                        cells += contrasts(arm, model, paths, reference, name, probe)
            except FAILURES as error:
                failed(arm, error, size)
                continue
            rows += cells
    rows += failures
    design = dict(
        counts=counts, alphas=alphas, penalties=dict(target=PENALTIES, auxiliary=AUX_PENALTY),
        generator=dict(rho=RHO, strength=STRENGTH, one_based_tasks=[[i + 1, j + 1] for i, j in EDGES],
                       one_based_held_out=[i + 1 for i in HELD_OUT], **checks),
        clock=dict(days=C.DAYS, first_day=K.FIRST_DAY, onset_day=K.ONSET_DAY, cap=K.HORIZON, inclusive=True),
        role_access=ROLE_ACCESS, definitions=DEFINITIONS, status=LABEL,
        seconds=dict(simulation=simulation, total=time.perf_counter() - start),
        versions=dict(python=sys.version.split()[0], numpy=np.__version__))
    design.update(extension.design)
    if extension.record_failures:
        design['failures'] = len(failures)
    rows += [dict(table='DESIGN', arm='', item=item, value=dumps(value)) for item, value in design.items()]
    return [dict(namespace=namespace, world=world, context_dim=width, **row) for row in rows]


def parser():
    """Command line of the T1A screen."""
    p = argparse.ArgumentParser(description='L4 predictive T1A analytic screen (synthetic, exploratory)')
    p.add_argument('--world', type=int, default=0)
    p.add_argument('--context-dim', type=int, choices=CONTEXT_DIMS, default=CONTEXT_DIMS[0], help='8 is for debugging')
    p.add_argument('--aux', type=int, choices=(8192, 32768), default=COUNTS['aux'], help='PRETRAIN rows')
    p.add_argument('--alpha', type=float, nargs='+', choices=ALPHAS, default=list(ALPHAS))
    p.add_argument('--smoke', action='store_true', help='tiny fixed counts in a separate namespace; ignores --aux')
    p.add_argument('--output', required=True, help='new aggregate CSV')
    return p


def execute(p, a, saver=None, fitter=None, extension=Extension()):
    """Check parsed arguments, run one world and save one new CSV without overwriting."""
    if a.world < 0 or os.path.exists(a.output):
        p.error('need world >= 0 and an output path that does not exist')
    if saver is None:
        from experiments.audit_c10dr_run import repo_saver
        saver = repo_saver()
    counts = dict(SMOKE) if a.smoke else dict(COUNTS, aux=a.aux)
    rows = run(a.world, a.context_dim, counts, sorted(set(a.alpha), reverse=True), a.smoke, fitter, extension)
    if os.path.exists(a.output):
        raise FileExistsError(a.output)
    fields = dict.fromkeys(k for row in rows for k in row)
    saver(a.output, [{k: row.get(k) for k in fields} for row in rows])
    return 0


def main(argv=None, saver=None, fitter=None):
    """Run one world and save one new CSV of aggregate rows."""
    p = parser()
    return execute(p, p.parse_args(argv), saver, fitter)


if __name__ == '__main__':
    sys.exit(main())
