"""L4 transfer T2A: five-edge auxiliary forecasters, frozen-r target probes and FORM_KNOWN composition.

Cohorts, role streams, prefixes, clocks, probes, strict first-hit scoring and contrasts are T1A's
(conditional_l4_predictive_t1), recomputed with its primitives on the same keyed worlds. AUX_TEST is new: a separate
keyed namespace and role slot, drawn only after every arm is fitted and read by one isolated diagnostic call.
No fitter receives the axes or the planted rho; both enter only the generator, the ORACLE and offline diagnostics.
T2B reuses load_aux_test, fit_auxiliary, composition and aux_test_diagnostics.
"""
import argparse
import functools
import hashlib
import os
import sys
import time
from types import SimpleNamespace
from typing import Callable, NamedTuple

import numpy as np

from experiments import conditional_l4_context as C
from experiments import conditional_l4_matched as M
from experiments import conditional_l4_predictive_t1 as T

FAMILY, LABEL = 'l4-transfer-closure-20261225T010550Z-t2a', T.LABEL
WORLDS, WIDTH, AUX_ROWS, ALPHA = (0, 1, 101, 102), 32, (8192, 32768), .05
AUX_TEST, TASKS, PRIVILEGED = 'AUX_TEST', len(T.EDGES), 'PRIVILEGED_TRUE_AXES_AND_RHO'
COUNTS, SMOKE = dict(T.COUNTS, aux_test=4096), dict(T.SMOKE, aux_test=256)
NAMES = tuple(f'{i + 1}{j + 1}' for i, j in T.EDGES)
PATHS = tuple(tuple(T.EDGES.index((k, j)) for j in T.HELD_OUT) for k in range(T.AXES) if k not in T.HELD_OUT)
POOLED, MATCHED, TARGET_MATCHED, FORM = 'AUX_POOLED_QUADRATIC', 'AUX_MATCHED_EDGES', 'TARGET_MATCHED', 'FORM_KNOWN'
RHO_FLOOR, PROBE_ACCESS = .05, 'TRAIN prefix fit and standardization; DEV ridge penalty'
TARGET_REFERENCES = tuple((name, probe) for name in (T.REFERENCE, 'MOMENT_PLANE') for probe in T.PROBES)
REFERENCES = dict(
    T1=((T.REFERENCE, None),), TARGET=TARGET_REFERENCES,
    RPROBE=((T.REFERENCE, None), ('MOMENT_PLANE', None), (TARGET_MATCHED, T.TARGET_PROBE)),
    FORM_REFIT=TARGET_REFERENCES + ((TARGET_MATCHED, T.TARGET_PROBE),),
    FORM_ZERO=TARGET_REFERENCES + ((TARGET_MATCHED, T.TARGET_PROBE),))
ROLE_ACCESS = dict(
    T.ROLE_ACCESS,
    PRETRAIN='auxiliary TRAIN: moment plane, per-edge forecaster fits and rho_hat; T1 representations and diagnostics',
    AUX_DEV='auxiliary selection: per-edge ridge penalty, matched PLANE or FULL space and the useful flag',
    AUX_TEST='independent five-task rows in a separate keyed namespace, drawn after every fit; diagnostics only',
    TRAIN='nested target prefixes: probes, FORM_KNOWN_REFIT scale and TARGET_MATCHED; FORM_KNOWN_ZERO reads none')
DEFINITIONS = dict(
    AUX_POOLED_QUADRATIC='per-edge T1 quadratic ridge of y1*y2 in the pooled MOMENT_PLANE; PRETRAIN fit, AUX_DEV penalty',
    AUX_MATCHED_EDGES=('per-edge conditional_l4_matched fit on PRETRAIN in the moment plane (PLANE) or all coordinates '
                       '(FULL), the space chosen per edge by AUX_DEV QML'),
    RPROBE='T1 LINEAR or QUADRATIC target probe on the five frozen predicted r of one useful auxiliary forecaster',
    FORM_KNOWN_ZERO='clip(.5*(r13*r14 + r23*r24)/rho_hat); no target label; one cell at train_size 0',
    FORM_KNOWN_REFIT='clip(b*.5*(r13*r14 + r23*r24)), b the no-intercept least-squares scale of y1*y2 on TRAIN; no DEV',
    rho_hat=f'PRETRAIN only: mean over rows and edges of y1*y2*sign(r_hat), clipped to [{RHO_FLOOR}, {C.R_MAX}]',
    useful='every AUX_DEV per-edge QML gain over r = 0 is positive (optimistic: AUX_DEV also selects); gates target arms',
    TARGET_MATCHED='conditional_l4_matched on a TRAIN prefix of all coordinates; target labels only, no DEV',
    T1_ARMS='RAW_CONTEXT, MOMENT_PLANE (original pooled quadratic), PCA, RANDOM, ORACLE: T1 primitives and cohorts',
    aux_test='per-edge mean QML gain over r = 0 and covariance spectrum of the five forecasts on AUX_TEST',
    effective_rank='trace(S)^2/trace(S^2), S the AUX_TEST covariance of the five forecasts',
    plane_error='offline: largest sine from the two true axes of an edge to its fitted row space (pooled: the 4-plane)',
    target_label_budget='target TRAIN rows read; zero-label contrasts repeat one cell per size, zero_label_repeated',
    modeled_parameters='auxiliary_parameters (plane entries, edge models, rho_hat) plus target_fitted_parameters',
    CONTRAST='arm minus reference by base at matched size, readout and alpha; reference_probe fixes the reference probe',
    HEADLINE=f'alpha {ALPHA}, both monitors: attained HOLD risk and capped loss; paired ALT_LOSS and HOLD_ALARM',
    phases='every auxiliary and target fit, then the AUX_TEST draw and diagnostics, then DEV and evaluation scoring',
    t1=T.DEFINITIONS)


class Forecaster(NamedTuple):
    """Frozen map from (..., p) contexts to (..., 5) bounded r; bases are offline-only row spaces, never exported."""

    predict: Callable
    access: str
    parameters: int
    seconds: float
    metadata: dict
    bases: tuple = ()


class Cell(NamedTuple):
    """One fitted target arm: identity fields and a frozen map from contexts to bounded held-out r."""

    identity: dict
    predict: Callable


def aux_test_stream(namespace, purpose):
    """AUX_TEST generator in its own keyed namespace and role slot, disjoint from every T1 stream."""
    if purpose not in ('CONTEXT', 'INNOVATION'):
        raise ValueError(f'{AUX_TEST} may not draw {purpose}')
    words = np.frombuffer(hashlib.sha256(f'{namespace}|{AUX_TEST}'.encode()).digest()[:16], '<u4').tolist()
    return np.random.default_rng(np.random.SeedSequence([*words, len(T.ROLES), 0, T.PURPOSES.index(purpose)]))


def auxiliary_test(namespace, count, axes):
    """AUX_TEST contexts (n, p) and five-task outcomes (n, 5, 2); rows are stable prefixes."""
    x = aux_test_stream(namespace, 'CONTEXT').standard_normal((count, axes.shape[1]))
    e = aux_test_stream(namespace, 'INNOVATION').standard_normal((count, TASKS, 2))
    return x, T.pair_outcomes(e, np.stack([T.correlation(x, axes, edge) for edge in T.EDGES], -1))


def load_aux_test(world, width, count=COUNTS['aux_test'], smoke=False):
    """T2B helper: AUX_TEST contexts and outcomes of one T1 world; the generator axes stay inside."""
    namespace = T.world_key(world, width, smoke)
    axes = T.orthonormal(T.stream(namespace, 'GENERATOR', 0, 'AXES'), width, T.AXES)
    return auxiliary_test(namespace, count, axes)


def bounded(r, shape):
    """Reject forecasts that are not finite, bounded by R_MAX and of the expected shape."""
    r = np.asarray(r, dtype=float)
    if r.shape != tuple(shape) or not np.isfinite(r).all() or np.abs(r).max(initial=0.) > C.R_MAX:
        raise ValueError(f'forecasts must be finite, |r| <= {C.R_MAX} and shaped {tuple(shape)}')
    return r


def fit_pooled(pretrain, aux_dev, basis):
    """Per-edge T1 quadratic probes in the pooled moment plane: PRETRAIN fit, AUX_DEV penalty."""
    (x, y), (dev_x, dev_y) = pretrain, aux_dev
    z, dev_z = x @ basis.T, dev_x @ basis.T
    models, fits = zip(*(T.fit_probe(T.quadratic, z, y[:, e], dev_z, dev_y[:, e]) for e in range(TASKS)))
    count = basis.size + sum(fit['probe_parameters'] for fit in fits)
    return (lambda c: np.stack([m(c @ basis.T) for m in models], -1), count,
            dict(penalties=[fit['penalty'] for fit in fits]), (basis,) * TASKS)


def fit_matched_edges(pretrain, aux_dev, basis):
    """Five individual matched fits on PRETRAIN, each in the moment plane or the full space by AUX_DEV QML."""
    (x, y), (dev_x, dev_y) = pretrain, aux_dev
    spaces, models, records, bases = dict(PLANE=basis, FULL=np.eye(x.shape[1])), [], [], []
    for e in range(TASKS):
        best = None
        for space, q in spaces.items():
            model, weights, record = M.fit_matched(x @ q.T, y[:, e])
            loss = float(C.qml(dev_y[:, e], model(dev_x @ q.T)).mean())
            if best is None or loss < best[0]:
                best = loss, space, q, model, weights['fitted'] @ q, record
        loss, space, q, model, row_space, record = best
        models.append((model, q))
        bases.append(row_space)
        records.append(dict(space=space, aux_dev_qml=loss, parameter_count=record['parameter_count'],
                            status=record['status'], iterations=record['iterations'], at_bound=record['at_bound'],
                            access='PRETRAIN edge rows' + ' and the pooled moment plane' * (space == 'PLANE')))
    count = sum(r['parameter_count'] for r in records) + basis.size * any(r['space'] == 'PLANE' for r in records)
    return lambda c: np.stack([m(c @ q.T) for m, q in models], -1), count, dict(edges=records), tuple(bases)


def estimate_rho(r, y):
    """PRETRAIN-only amplitude: mean of y1*y2*sign(r_hat) over rows and edges, floored and capped at R_MAX."""
    raw = float((y.prod(-1) * np.sign(r)).mean())
    return dict(rho_hat=float(np.clip(raw, RHO_FLOOR, C.R_MAX)), rho_hat_raw=raw, rho_hat_floored=raw < RHO_FLOOR)


def fit_auxiliary(pretrain, aux_dev):
    """Both auxiliary forecasters from PRETRAIN fits and AUX_DEV selection alone; T2B may call it unchanged."""
    (x, y), (dev_x, dev_y) = pretrain, aux_dev
    begin = time.perf_counter()
    basis, values = T.moment_plane(x, y)
    plane = dict(eigenvalues=values[:T.DIM + 1].tolist(), seconds=time.perf_counter() - begin)
    forecasters = {}
    for name, fitter, access in ((POOLED, fit_pooled, 'PRETRAIN_FIT_AUX_DEV_PENALTY'),
                                 (MATCHED, fit_matched_edges, 'PRETRAIN_FIT_AUX_DEV_SPACE_SELECTION')):
        begin = time.perf_counter()
        predict, count, metadata, bases = fitter(pretrain, aux_dev, basis)
        r_dev = bounded(predict(dev_x), (len(dev_x), TASKS))
        gains = [float(T.qml_gain(dev_y[:, e], r_dev[:, e]).mean()) for e in range(TASKS)]
        metadata.update(moment_plane=plane, aux_dev_qml_gain=dict(zip(NAMES, gains)), useful=min(gains) > 0,
                        source_roles=dict(fit='PRETRAIN', selection='AUX_DEV', rho_hat='PRETRAIN'),
                        **estimate_rho(bounded(predict(x), (len(x), TASKS)), y))
        seconds = time.perf_counter() - begin + plane['seconds']
        forecasters[name] = Forecaster(predict, access, count, seconds, metadata, bases)
    return forecasters


def composition(r):
    """Unscaled held-out composition .5*(r13*r14 + r23*r24); edge positions are read from the task graph."""
    return .5 * sum(r[..., a] * r[..., b] for a, b in PATHS)


def form_known(predict, scale):
    """Frozen FORM_KNOWN forecast clip(scale*composition(r_hat(c)))."""
    return lambda c: np.clip(scale * composition(predict(c)), -C.R_MAX, C.R_MAX)


def refit_scale(g, y):
    """No-intercept least-squares scale of y1*y2 on the composition over TRAIN rows."""
    norm = float(g @ g)
    if not norm > 1e-12:
        raise ValueError('the composition vanishes on TRAIN')
    return float(g @ y.prod(-1)) / norm


def fit_cells(representations, forecasters, train, dev, sizes):
    """Fit every target arm from nested TRAIN prefixes and DEV alone; no evaluation role enters."""
    (x, y), (dev_x, dev_y) = ([v[0] for v in data] for data in (train, dev))
    cells = []

    def add(predict, begin, arm, size, probe, budget, fitted, aux_parameters, **tag):
        cells.append(Cell(dict(arm=arm, train_size=size, probe=probe, target_label_budget=budget,
                               target_fitted_parameters=fitted, auxiliary_parameters=aux_parameters,
                               modeled_parameters=fitted + aux_parameters,
                               probe_fit_seconds=time.perf_counter() - begin, **tag), predict))

    def probes(arm, encode, inputs, size, aux_parameters, **tag):
        for probe, features in T.PROBES.items():
            begin = time.perf_counter()
            model, fit = T.fit_probe(features, inputs[0][:size], y[:size], inputs[1], dev_y)
            add(lambda c, m=model: m(encode(c)), begin, arm, size, probe, size, fit['probe_parameters'],
                aux_parameters, target_label_access=PROBE_ACCESS, penalty=fit['penalty'],
                embedding_dim=inputs[0].shape[-1], **tag)
    for arm, representation in representations.items():
        encode = functools.partial(T.embed, representation)
        inputs = encode(x), encode(dev_x)
        for size in sizes:
            probes(arm, encode, inputs, size, representation.parameters, kind='T1', layer=representation.layer,
                   access=representation.access)
    for name, forecaster in forecasters.items():
        if not forecaster.metadata['useful']:
            continue
        predict, extra = forecaster.predict, forecaster.parameters
        inputs = bounded(predict(x), (len(x), TASKS)), bounded(predict(dev_x), (len(dev_x), TASKS))
        tag = dict(layer='five_forecast_r', access=forecaster.access, forecaster=name)
        for size in sizes:
            probes(f'{name}_RPROBE', predict, inputs, size, extra, kind='RPROBE', **tag)
            begin = time.perf_counter()
            scale = refit_scale(composition(inputs[0][:size]), y[:size])
            add(form_known(predict, scale), begin, f'{name}_{FORM}_REFIT', size, FORM, size, 1, extra,
                kind='FORM_REFIT', target_label_access='TRAIN prefix: one no-intercept scale; no DEV', scale=scale,
                **tag)
        begin, rho = time.perf_counter(), forecaster.metadata['rho_hat']
        add(form_known(predict, 1 / rho), begin, f'{name}_{FORM}_ZERO', 0, FORM, 0, 0, extra + 1, kind='FORM_ZERO',
            target_label_access='NONE: no target TRAIN or DEV label; CAL cutoffs as in every arm', scale=1 / rho,
            **tag)
    for size in sizes:
        begin = time.perf_counter()
        model, _, record = M.fit_matched(x[:size], y[:size])
        add(model, begin, TARGET_MATCHED, size, T.TARGET_PROBE, size, record['parameter_count'], 0, kind='TARGET',
            layer='forecast', access='TARGET_ONLY', target_label_access='TRAIN prefix only; no DEV',
            matched_status=record['status'], matched_iterations=record['iterations'])
    return cells


def spectrum(r):
    """Descending covariance eigenvalues of (n, k) forecasts and their effective rank."""
    values = np.clip(np.linalg.eigvalsh(np.cov(r, rowvar=False))[::-1], 0., None)
    return values, float(values.sum() ** 2 / max(float(values @ values), 1e-24))


def aux_test_diagnostics(forecaster, aux_test):
    """The isolated AUX_TEST call: per-edge zero-reference QML gains and the five-forecast covariance spectrum."""
    x, y = aux_test
    r = bounded(forecaster.predict(x), (len(x), TASKS))
    gains = [T.mean_se(T.qml_gain(y[:, e], r[:, e])) for e in range(TASKS)]
    values, rank = spectrum(r)
    out = dict(n_aux_test=len(x), aux_test_qml_gain_min=min(g for g, _ in gains),
               aux_test_qml_gain_mean=float(np.mean([g for g, _ in gains])), aux_test_effective_rank=rank,
               aux_test_eigenvalues=T.dumps(values.tolist()), aux_test_clip_rate=float((np.abs(r) >= C.R_MAX).mean()))
    for name, (gain, se) in zip(NAMES, gains):
        out.update({f'aux_test_qml_gain_{name}': gain, f'aux_test_qml_gain_se_{name}': se})
    return out


def offline_planes(forecaster, axes):
    """Offline only: largest sine from each edge's true axes to the row space its forecast reads."""
    errors = [T.plane_error(basis, axes[list(edge)]) for basis, edge in zip(forecaster.bases, T.EDGES)]
    return dict({f'plane_error_{name}': error for name, error in zip(NAMES, errors)}, plane_error_max=max(errors))


def score_cells(cells, observed, alphas):
    """Score frozen cells with T1 score on DEV, CAL, HOLD, ALT and TWIN; paths by arm and (size, probe)."""
    rows, paths = [], {}
    for cell in cells:
        begin, identity = time.perf_counter(), cell.identity
        forecasts = {role: bounded(cell.predict(observed[role][0]), observed[role][0].shape[:-1])
                     for role in ('DEV', *T.EVALUATED)}
        scored, cell_paths = T.score(forecasts, observed, alphas)
        paths.setdefault(identity['arm'], {})[identity['train_size'], identity['probe']] = cell_paths
        rows += [dict(identity, score_seconds=time.perf_counter() - begin, **row) for row in scored]
    return rows, paths


def contrast_cells(cells, paths, sizes):
    """T1 paired contrasts per arm; the zero-label cell is repeated at each reference size and flagged."""
    rows, done = [], {T.REFERENCE}
    for cell in cells:
        arm, kind = cell.identity['arm'], cell.identity['kind']
        if arm in done:
            continue
        done.add(arm)
        zero, own = kind == 'FORM_ZERO', paths[arm]
        if zero:
            own = {(size, FORM): own[0, FORM] for size in sizes}
        tag = SimpleNamespace(layer=cell.identity['layer'], access=cell.identity['access'])
        for name, probe in REFERENCES[kind]:
            rows += [dict(row, kind=kind, target_label_budget=0 if zero else row['train_size'],
                          zero_label_repeated=zero or None)
                     for row in T.contrasts(arm, tag, own, paths[name], name, probe)]
    return rows


def headline(rows):
    """Nominal-.05 view of both monitors: attained HOLD risk and capped loss, paired ALT_LOSS and HOLD_ALARM."""
    keep = ('arm', 'kind', 'train_size', 'probe', 'readout', 'alpha', 'target_label_budget', 'modeled_parameters',
            'hold_risk', 'capped_loss', 'capped_loss_se', 'recall', 'reference', 'reference_probe', 'metric',
            'n_pairs', 'delta', 'se', 'lo95', 'hi95', 'zero_label_repeated')
    return [dict({k: row[k] for k in keep if k in row}, table='HEADLINE', source=row['table']) for row in rows
            if row.get('alpha') == ALPHA and (row['table'] == 'POLICY' or row['table'] == 'CONTRAST'
                                              and row['metric'] in ('ALT_LOSS', 'HOLD_ALARM'))]


def run(world, width, counts, alphas, smoke=False):
    """One T1 world: fit every arm, then draw and read AUX_TEST once, then score the shared target cohorts."""
    start, namespace = time.perf_counter(), T.world_key(world, width, smoke)
    aux, observed, privileged = T.simulate(namespace, width, counts)
    axes, sizes = privileged['axes'], sorted(counts['train'])
    checks = C.law_checks('nonlinear', T.STRENGTH, T.RHO, axes[list(T.HELD_OUT)])
    simulated = time.perf_counter()
    representations = T.analytic_representations(aux['PRETRAIN'], namespace)
    forecasters = fit_auxiliary(aux['PRETRAIN'], aux['AUX_DEV'])
    cells = fit_cells(representations, forecasters, observed['TRAIN'], observed['DEV'], sizes)
    rows = [dict(table='DIAGNOSTIC', arm=arm, kind='T1', layer=rep.layer, access=rep.access,
                 auxiliary_parameters=rep.parameters, representation_seconds=rep.seconds, value=T.dumps(rep.metadata),
                 **T.diagnose(rep, aux, observed, axes)) for arm, rep in representations.items()]
    fitted = time.perf_counter()
    aux_test = auxiliary_test(namespace, counts['aux_test'], axes)
    truth = Forecaster(lambda c: np.stack([T.correlation(c, axes, edge) for edge in T.EDGES], -1),
                       PRIVILEGED, 0, 0., {})
    rows.append(dict(table='DIAGNOSTIC', arm='ORACLE', kind='ORACLE', access=PRIVILEGED,
                     **aux_test_diagnostics(truth, aux_test)))
    for name, forecaster in forecasters.items():
        metadata = forecaster.metadata
        rows.append(dict(
            table='DIAGNOSTIC', arm=name, kind='AUXILIARY', layer='five_forecast_r', access=forecaster.access,
            auxiliary_parameters=forecaster.parameters, representation_seconds=forecaster.seconds,
            useful=metadata['useful'], rho_hat=metadata['rho_hat'],
            aux_dev_qml_gain_min=min(metadata['aux_dev_qml_gain'].values()), value=T.dumps(metadata),
            **aux_test_diagnostics(forecaster, aux_test), **offline_planes(forecaster, axes)))
    oracle, _ = T.score(privileged['null_r'], observed, alphas)
    rows += [dict(row, arm='ORACLE', kind='ORACLE', layer='', access=PRIVILEGED, train_size=0) for row in oracle]
    scored, paths = score_cells(cells, observed, alphas)
    rows += scored + contrast_cells(cells, paths, sizes)
    rows += headline(rows)
    design = dict(
        parent=dict(t1_family=T.FAMILY, t1_namespace=namespace, t1_label=T.LABEL),
        counts=counts, alphas=alphas, headline_alpha=ALPHA, penalties=T.PENALTIES,
        generator=dict(rho=T.RHO, strength=T.STRENGTH, one_based_tasks=NAMES,
                       one_based_held_out=''.join(str(i + 1) for i in T.HELD_OUT), **checks),
        composition=dict(paths=[[NAMES[a], NAMES[b]] for a, b in PATHS], intercept=False, rho_floor=RHO_FLOOR),
        aux_test=dict(key=f'{namespace}|{AUX_TEST}', role_slot=len(T.ROLES), rows=counts['aux_test']),
        clock=dict(days=C.DAYS, first_day=T.K.FIRST_DAY, onset_day=T.K.ONSET_DAY, cap=T.K.HORIZON, inclusive=True),
        role_access=ROLE_ACCESS, definitions=DEFINITIONS, status=LABEL,
        useful={name: forecaster.metadata['useful'] for name, forecaster in forecasters.items()},
        seconds=dict(simulation=simulated - start, fit=fitted - simulated, total=time.perf_counter() - start),
        versions=dict(python=sys.version.split()[0], numpy=np.__version__))
    rows += [dict(table='DESIGN', arm='', item=item, value=T.dumps(value)) for item, value in design.items()]
    return [dict(family=FAMILY, namespace=namespace, world=world, context_dim=width, aux_rows=counts['aux'], **row)
            for row in rows]


def parser():
    """Command line of one T2A cell: one world, one PRETRAIN prefix."""
    p = argparse.ArgumentParser(description='L4 transfer T2A on the T1A cohorts (synthetic, exploratory)')
    p.add_argument('--world', type=int, choices=WORLDS, default=WORLDS[0], help='T1 worlds 0 and 1; fresh 101, 102')
    p.add_argument('--context-dim', type=int, choices=T.CONTEXT_DIMS, default=WIDTH, help='8 only with --smoke')
    p.add_argument('--aux', type=int, choices=AUX_ROWS, default=AUX_ROWS[0],
                   help='PRETRAIN prefix rows; 32768 is the production option')
    p.add_argument('--alpha', type=float, nargs='+', choices=T.ALPHAS, default=list(T.ALPHAS),
                   help=f'{ALPHA} is always added for the HEADLINE rows')
    p.add_argument('--smoke', action='store_true', help='tiny fixed counts in the T1 smoke namespace; ignores --aux')
    p.add_argument('--output', required=True, help='new aggregate CSV for this one cell')
    return p


def main(argv=None, saver=None):
    """Run one cell and save one new CSV of aggregate rows through repo_saver, never overwriting."""
    p = parser()
    a = p.parse_args(argv)
    if a.context_dim != WIDTH and not a.smoke or os.path.exists(a.output):
        p.error(f'need --context-dim {WIDTH} outside --smoke and an output path that does not exist')
    if saver is None:
        from experiments.audit_c10dr_run import repo_saver
        saver = repo_saver()
    counts = dict(SMOKE) if a.smoke else dict(COUNTS, aux=a.aux)
    rows = run(a.world, a.context_dim, counts, sorted(set(a.alpha) | {ALPHA}, reverse=True), a.smoke)
    if os.path.exists(a.output):
        raise FileExistsError(a.output)
    fields = dict.fromkeys(k for row in rows for k in row)
    saver(a.output, [{k: row.get(k) for k in fields} for row in rows])
    return 0


if __name__ == '__main__':
    sys.exit(main())
