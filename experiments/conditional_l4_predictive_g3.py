"""L4-G3 predictive screen: residual correlation under a fixed physical scale nuisance (synthetic Gaussian)."""
import argparse
import os
import sys
import time

import numpy as np

from experiments import audit_c10dr_detectors as D
from experiments import audit_c10dr_run as R
from experiments import audit_c10dr_sim as S
from experiments import conditional_l4_accumulation as A
from experiments import conditional_l4_factor as F
from experiments import conditional_l4_factor_precondition as P
from experiments import conditional_l4_geometry as G
from experiments.jepa_cond.audit_metrics import paired_contrast


SCHEMA, NAMESPACE = 'l4-g3-predictive-nuisance-v1', 'l4-predictive-signal-20261224T235326Z-g3-nuisance'
PRIOR_NAMESPACES = (*P.PRIOR_NAMESPACES, P.NAMESPACE)
SCALE = 1.5
STARTS = dict(CLEAN=None, SCALE_LAST_X1P5_DAY1=1, SCALE_LAST_X1P5_DAY126=S.ONSET_DAY)
STRATA = tuple(STARTS)
BEFORE, AFTER = 'PREDICTABLE_RMS_RESIDUAL', 'RMS_AFTER_FIXED_PROJECTION'
ARMS = (P.REFERENCE, P.RAW, BEFORE, AFTER)
CONTRASTS = ((P.RAW, P.REFERENCE), (BEFORE, P.REFERENCE), (AFTER, P.REFERENCE), (AFTER, BEFORE))
FIELDS = (
    'table', 'schema', 'source', 'namespace', 'fit_id', 'policy', 'policy_role', 'calibration', 'label', *G.CLOCK,
    'n_fit', 'n_cal', 'arm', 'reference_arm', 'procedure', 'stratum', 'family', 'amplitude', 'pair_rho', 'joint_kl_nats',
    'n_support', 'alpha', 'alpha_role', 'threshold', 'stratum_cutoff', 'nominal_bound', 'binding', 'unit', 'n_base',
    'n_paths', 'n_alarm', 'risk', 'risk_minus_ref', 'in_risk_neighborhood', 'n_useful', 'recall', 'useful_delay',
    'capped_loss', 'n_prealarm', 'n_late', 'n_miss', 'metric', 'delta', 'se', 'lo95', 'hi95', 'seconds', 'item', 'value')
RANDOM_SCHEMA = 'l4-g3-predictive-random-nuisance-v1'
RANDOM_NAMESPACE = 'l4-predictive-signal-20261225T010550Z-g3-random-nuisance'
RANDOM_STARTS = dict(CLEAN=None, SCALE_RANDOM_X1P5_DAY1=1, SCALE_RANDOM_X1P5_DAY126=S.ONSET_DAY)
RANDOM_ARMS = (*ARMS, P.ORACLE)
RANDOM_CONTRASTS = (*CONTRASTS, *((n, P.ORACLE) for n in ARMS))
RANDOM_FIELDS = (*FIELDS, 'access', 'nuisance_policy')
NUISANCE_POLICY = 'UNIFORM_PHYSICAL_COORDINATE_PER_BASE_SEPARATE_KEY'


def row(table, meta, **kw):
    """Return one schema-checked aggregate row."""
    d = dict(meta, table=table, **kw)
    fields = RANDOM_FIELDS if d.get('schema') == RANDOM_SCHEMA else FIELDS
    if set(d) - set(fields):
        raise ValueError(f'unknown fields {sorted(set(d) - set(fields))}')
    return {f: d.get(f) for f in fields}


def apply_nuisance(paths, stratum):
    """Return a copy with the last physical coordinate scaled from the stratum's one-based start day."""
    out, start = paths.copy(), STARTS[stratum]
    if start is not None:
        out[..., start - 1:, -1] *= SCALE
    return out


def draw_coordinates(namespace, fit_id, role, count):
    """Return one uniform physical coordinate per base from a namespace apart from every path and support stream."""
    key = f'{namespace}|scale-coordinate', G.SOURCE, fit_id, role
    return np.array([S.stream(*key, b, 'SUPPORT').integers(S.WIDTH) for b in range(count)])


def apply_random_nuisance(paths, stratum, coordinates, undo=False):
    """Return a copy with each base's own physical coordinate scaled, or with undo restored, from the start day."""
    out, start = paths.copy(), RANDOM_STARTS[stratum]
    if start is not None:
        cells = np.arange(len(out)), slice(start - 1, None), coordinates
        out[cells] = out[cells] / SCALE if undo else out[cells] * SCALE
    return out


def project(arms, paths):
    """Map observed rows into the 19 residual coordinates frozen on clean FIT."""
    model = arms[P.REFERENCE].model
    return (paths - model.centre) @ model.w


def fit_arms(fit):
    """Fit the four deployable arms from clean observed FIT rows only."""
    parent = P.fit_arms(fit)
    arms = {n: parent[n] for n in (P.REFERENCE, P.RAW, BEFORE)}
    y = project(arms, fit)
    pre = P.fit_preconditioner(y, 'RMS')
    z = P.precondition(pre, y)[P.LOOKBACK:]
    centre = z.mean(axis=0)
    reference = (z - centre).T @ (z - centre) / len(z)
    arms[AFTER] = P.Arm(pre, A.Model(centre, np.eye(z.shape[1]), reference, None), None)
    return arms


def score(arms, paths, cost=None):
    """Return causal daily joint-window correlation scores for every arm."""
    cost = {} if cost is None else cost
    out = P.score({n: arms[n] for n in arms if n != AFTER}, paths, cost)
    t0, spent = time.perf_counter(), cost.setdefault(AFTER, {})
    y = project(arms, paths)
    spent['FIXED_PROJECTION'] = spent.get('FIXED_PROJECTION', 0.) + time.perf_counter() - t0
    return {**out, **P.score({AFTER: arms[AFTER]}, y, cost)}


def calibrate(null, alpha, strata=STRATA):
    """Return the maximum of the three strict per-stratum CAL path-max boundaries."""
    if set(null) != set(strata):
        raise ValueError(f'null must have exactly the strata {strata}')
    ranked = {st: D.rank_boundary(null[st][:, D.FIRST_INDEX:].max(axis=1), alpha) for st in strata}
    threshold = max(b for b, _ in ranked.values())
    return dict(threshold=threshold, boundaries={st: b for st, (b, _) in ranked.items()},
                rank_bounds={st: size for st, (_, size) in ranked.items()},
                binding=tuple(st for st in strata if ranked[st][0] == threshold))


def design_rows(meta, counts, alphas, kls, overrides=()):
    """Describe the frozen design and its information limits."""
    items = dict(
        counts=counts, default_counts=counts == G.COUNTS, cells=F.CELLS, alphas=alphas,
        unattainable_alphas=[a for a in A.ALPHAS if a not in alphas], arms=ARMS,
        nuisance=dict(coordinate='last physical, after mixing and intervention', scale=SCALE, start_day=STARTS),
        scaler=dict(kind='RMS', lookback=P.LOOKBACK, lower_bound_x_fit_scale=P.FLOOR,
                    timing='strictly earlier rows; FIT scale during warmup'),
        after_arm='frozen FIT residual map, then own-coordinate prior RMS, with a reference from transformed FIT',
        declared_kl=dict(cells=kls, max_gap=max(kls.values()) - min(kls.values())),
        pairing='latent bases are shared by strata and arms, and ALT bases also by families and signs',
        endpoints='strict score > cutoff; risk days 65..375, useful first hits days 126..250, loss capped at 125 days',
        contrasts='ALT signs are averaged within base; intervals are 95% Wald, conditional on FIT and CAL')
    items.update(overrides)
    return [row('DESIGN', meta, item=k, value=R.canon(v)) for k, v in items.items()]


def random_design(coordinates):
    """Return the design items that differ in the random-coordinate mode."""
    return dict(
        alpha_policy='one nominal level; HOLD risk is reported per stratum and never refits a cutoff',
        unattainable_alphas=[], arms={n: P.access(n) for n in RANDOM_ARMS},
        nuisance=dict(coordinate='one physical coordinate per base, after mixing and intervention', scale=SCALE,
                      start_day=RANDOM_STARTS),
        nuisance_draw=dict(policy=NUISANCE_POLICY, key='sha256(namespace|scale-coordinate), source, fit id, role, base',
                           shared_by='strata, arms, families and ALT signs',
                           counts_by_coordinate={r: np.bincount(v, minlength=S.WIDTH) for r, v in coordinates.items()}),
        undo='privileged: inverts the known coordinate, scale and date, then applies the FIT residual score with its own '
             'CAL cutoffs; its strata differ by rounding only, so its binding stratum is uninformative',
        ordinary_arms='score observed paths only; contrasts against the undo arm measure privileged headroom',
        garch_t7='not run: the existing path interface does not return a volatility state')


def run(counts, namespace=NAMESPACE, fit_id=0, random_coordinate=False):
    """Return aggregate rows for all arms, strata and families on shared latent paths."""
    started = time.perf_counter()
    draws, mix = R.Draws(namespace, G.SOURCE, fit_id), F.mixing(namespace)
    arms, cost = fit_arms(draws.path('FIT', 0, counts['fit']) @ mix), {}
    alphas = [R.ALPHA] if random_coordinate else [a for a in A.ALPHAS if A.attainable(a, counts['cal'])]
    meta = dict(schema=SCHEMA, source=G.SOURCE, namespace=namespace, fit_id=fit_id, policy='COMPOSITE',
                policy_role='PRIMARY', calibration='MAX_OVER_THREE_STRATA', label=G.LABEL, n_fit=counts['fit'],
                n_cal=counts['cal'], **G.CLOCK)
    strata, names, contrasts, coordinates = STRATA, ARMS, CONTRASTS, {}
    if random_coordinate:
        strata, names, contrasts = tuple(RANDOM_STARTS), RANDOM_ARMS, RANDOM_CONTRASTS
        meta.update(schema=RANDOM_SCHEMA, nuisance_policy=NUISANCE_POLICY)
        coordinates = {r: draw_coordinates(namespace, fit_id, r, counts[r.lower()]) for r in ('CAL', 'HOLD', 'ALT')}
    rows, kls = [], {}

    def access(n):
        return dict(access=P.access(n)) if random_coordinate else {}

    def bank(role, latent, st):
        x = np.stack(latent) @ mix
        if not random_coordinate:
            return score(arms, apply_nuisance(x, st), cost)
        x = apply_random_nuisance(x, st, coordinates[role])
        undone = apply_random_nuisance(x, st, coordinates[role], undo=True)
        return {**score(arms, x, cost), **P.score({P.ORACLE: arms[P.REFERENCE]}, undone, cost)}

    def contrast(cell, a, st, metric, values, n_paths):
        for left, right in contrasts:
            c = paired_contrast(values[left], values[right], binary=metric == 'RISK')
            rows.append(row('PAIRED', cell, alpha=a, stratum=st, arm=left, reference_arm=right, metric=metric,
                            unit='BASE', n_base=c['n_pairs'], n_paths=n_paths,
                            **access(right), **{k: c[k] for k in ('delta', 'se', 'lo95', 'hi95')}))

    cal, hold = ({st: bank(role, latent, st) for st in strata} for role, latent in (
        (role, [draws.path(role, b) for b in range(counts[role.lower()])]) for role in ('CAL', 'HOLD')))
    cuts = {(a, n): calibrate({st: cal[st][n] for st in strata}, a, strata) for a in alphas for n in names}
    alarms = {(a, n, st): D.alarm_outcomes(hold[st][n], c['threshold'])['alarm']
              for (a, n), c in cuts.items() for st in strata}
    gaps = {(a, n, st): float(v.mean() - alarms[a, P.REFERENCE, st].mean()) for (a, n, st), v in alarms.items()}

    def operating(a, n, st):
        c = cuts[a, n]
        near = max(abs(gaps[a, n, s]) for s in strata) <= A.risk_tolerance(a) + 1e-12
        return dict(alpha=a, alpha_role='EXPLORATORY' if a in A.EXPLORATORY else 'NOMINAL', arm=n,
                    reference_arm=P.REFERENCE, procedure=P.METHOD, stratum=st, threshold=c['threshold'],
                    stratum_cutoff=c['boundaries'][st], nominal_bound=c['rank_bounds'][st],
                    binding=','.join(c['binding']), in_risk_neighborhood=near, **access(n))

    for (a, n, st), v in alarms.items():
        rows.append(row('RISK', meta, **operating(a, n, st), unit='HOLD_BASE', n_base=len(v), n_paths=len(v),
                        n_alarm=int(v.sum()), risk=float(v.mean()), risk_minus_ref=gaps[a, n, st]))
    for a in alphas:
        for st in strata:
            contrast(meta, a, st, 'RISK', {n: alarms[a, n, st] for n in names}, counts['hold'])

    bases = range(counts['alt'])
    raw = [draws.path('ALT', b) for b in bases]
    for family, amp in F.CELLS:
        sups = [draws.support('ALT', b, family) for b in bases]
        kls[family] = kl = S.target_kl(sups[0], amp)
        cell = dict(meta, family=family, amplitude=amp, pair_rho=G.pair_rho(sups[0], amp), joint_kl_nats=kl,
                    n_support=len(set(sups)))
        signed = {s: [S.intervene_covariance(z, sup, s * amp) for z, sup in zip(raw, sups)] for s in R.SIGNS}
        for st in strata:
            scores = {s: bank('ALT', signed[s], st) for s in R.SIGNS}
            for a in alphas:
                found = {n: R.outcomes({s: scores[s][n] for s in R.SIGNS},
                                       dict.fromkeys(R.SIGNS, cuts[a, n]['threshold'])) for n in names}
                for n, o in found.items():
                    n_useful, delay = D.conditional_delay(o)
                    rows.append(row(
                        'ALT', cell, **operating(a, n, st), unit='BASE_X_SIGN', n_base=len(bases),
                        n_paths=o['loss'].size, n_useful=n_useful, recall=float(o['useful'].mean()), useful_delay=delay,
                        capped_loss=float(o['loss'].mean()), n_prealarm=int(o['prealarm'].sum()),
                        n_late=int(o['late'].sum()), n_miss=int(o['no_alarm'].sum())))
                for metric, key in (('CAPPED_LOSS', 'loss'), ('RECALL', 'useful')):
                    contrast(cell, a, st, metric, {n: o[key].mean(axis=1) for n, o in found.items()},
                             len(bases) * len(R.SIGNS))
    n_paths = len(strata) * (counts['cal'] + counts['hold'] + len(F.CELLS) * len(R.SIGNS) * counts['alt'])
    rows += [row('COST', meta, arm=n, procedure=k, unit='ALL_SCORED_PATHS', n_paths=n_paths, seconds=t, **access(n))
             for n, spent in cost.items() for k, t in spent.items()]
    rows.append(row('COST', meta, unit='RUN_TOTAL', seconds=time.perf_counter() - started))
    return design_rows(meta, counts, alphas, kls, random_design(coordinates) if random_coordinate else ()) + rows


def parser():
    """Build the command-line parser."""
    p = argparse.ArgumentParser(description='L4-G3 predictive scale-nuisance screen (synthetic Gaussian only)')
    p.add_argument('--output', required=True, help='new aggregate CSV written through the FAIR export')
    p.add_argument('--namespace', help='default is fixed per mode; use another namespace for smoke runs to keep it fresh')
    p.add_argument('--random-coordinate', action='store_true', help='scale one random physical coordinate per base')
    p.add_argument('--fit-id', type=int, default=0)
    for k, v in G.COUNTS.items():
        p.add_argument(f'--{k}', type=int, default=v, help=f'{k} count (default {v}; alt is bases shared by families)')
    return p


def main(argv=None, saver=None):
    """Validate the request, run the screen and export one new aggregate file."""
    a = parser().parse_args(argv)
    counts = {k: getattr(a, k) for k in G.COUNTS}
    own, other = (RANDOM_NAMESPACE, NAMESPACE) if a.random_coordinate else (NAMESPACE, RANDOM_NAMESPACE)
    namespace = own if a.namespace is None else a.namespace
    try:
        low = [k for k in counts if counts[k] < P.MINIMUM[k]]
        if low:
            raise R.Refusal(f'counts below the minimum {P.MINIMUM}: {low}')
        if not namespace or not 0 <= a.fit_id <= S.UINT32_MAX:
            raise R.Refusal('namespace must be nonempty and fit-id a uint32')
        if namespace in (*PRIOR_NAMESPACES, other):
            raise R.Refusal('namespace belongs to an earlier L4 screen or to the other mode')
        if os.path.exists(a.output):
            raise R.Refusal('--output already exists')
        saver = saver or R.repo_saver()
    except R.Refusal as e:
        print(f'REFUSED: {e}', file=sys.stderr)
        return 2
    saver(a.output, run(counts, namespace, a.fit_id, a.random_coordinate))
    return 0


if __name__ == '__main__':
    sys.exit(main())
