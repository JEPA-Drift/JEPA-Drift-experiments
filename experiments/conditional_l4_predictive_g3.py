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


def row(table, meta, **kw):
    """Return one schema-checked aggregate row."""
    d = dict(meta, table=table, **kw)
    if set(d) - set(FIELDS):
        raise ValueError(f'unknown fields {sorted(set(d) - set(FIELDS))}')
    return {f: d.get(f) for f in FIELDS}


def apply_nuisance(paths, stratum):
    """Return a copy with the last physical coordinate scaled from the stratum's one-based start day."""
    out, start = paths.copy(), STARTS[stratum]
    if start is not None:
        out[..., start - 1:, -1] *= SCALE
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


def calibrate(null, alpha):
    """Return the maximum of the three strict per-stratum CAL path-max boundaries."""
    if set(null) != set(STRATA):
        raise ValueError(f'null must have exactly the strata {STRATA}')
    ranked = {st: D.rank_boundary(null[st][:, D.FIRST_INDEX:].max(axis=1), alpha) for st in STRATA}
    threshold = max(b for b, _ in ranked.values())
    return dict(threshold=threshold, boundaries={st: b for st, (b, _) in ranked.items()},
                rank_bounds={st: size for st, (_, size) in ranked.items()},
                binding=tuple(st for st in STRATA if ranked[st][0] == threshold))


def design_rows(meta, counts, alphas, kls):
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
    return [row('DESIGN', meta, item=k, value=R.canon(v)) for k, v in items.items()]


def run(counts, namespace=NAMESPACE, fit_id=0):
    """Return aggregate rows for all arms, strata and families on shared latent paths."""
    started = time.perf_counter()
    draws, mix = R.Draws(namespace, G.SOURCE, fit_id), F.mixing(namespace)
    arms, cost = fit_arms(draws.path('FIT', 0, counts['fit']) @ mix), {}
    alphas = [a for a in A.ALPHAS if A.attainable(a, counts['cal'])]
    meta = dict(schema=SCHEMA, source=G.SOURCE, namespace=namespace, fit_id=fit_id, policy='COMPOSITE',
                policy_role='PRIMARY', calibration='MAX_OVER_THREE_STRATA', label=G.LABEL, n_fit=counts['fit'],
                n_cal=counts['cal'], **G.CLOCK)
    rows, kls = [], {}

    def bank(latent, st):
        return score(arms, apply_nuisance(np.stack(latent) @ mix, st), cost)

    def contrast(cell, a, st, metric, values, n_paths):
        for left, right in CONTRASTS:
            c = paired_contrast(values[left], values[right], binary=metric == 'RISK')
            rows.append(row('PAIRED', cell, alpha=a, stratum=st, arm=left, reference_arm=right, metric=metric,
                            unit='BASE', n_base=c['n_pairs'], n_paths=n_paths,
                            **{k: c[k] for k in ('delta', 'se', 'lo95', 'hi95')}))

    cal, hold = ({st: bank(latent, st) for st in STRATA} for latent in (
        [draws.path(role, b) for b in range(counts[role.lower()])] for role in ('CAL', 'HOLD')))
    cuts = {(a, n): calibrate({st: cal[st][n] for st in STRATA}, a) for a in alphas for n in ARMS}
    alarms = {(a, n, st): D.alarm_outcomes(hold[st][n], c['threshold'])['alarm']
              for (a, n), c in cuts.items() for st in STRATA}
    gaps = {(a, n, st): float(v.mean() - alarms[a, P.REFERENCE, st].mean()) for (a, n, st), v in alarms.items()}

    def operating(a, n, st):
        c = cuts[a, n]
        near = max(abs(gaps[a, n, s]) for s in STRATA) <= A.risk_tolerance(a) + 1e-12
        return dict(alpha=a, alpha_role='EXPLORATORY' if a in A.EXPLORATORY else 'NOMINAL', arm=n,
                    reference_arm=P.REFERENCE, procedure=P.METHOD, stratum=st, threshold=c['threshold'],
                    stratum_cutoff=c['boundaries'][st], nominal_bound=c['rank_bounds'][st],
                    binding=','.join(c['binding']), in_risk_neighborhood=near)

    for (a, n, st), v in alarms.items():
        rows.append(row('RISK', meta, **operating(a, n, st), unit='HOLD_BASE', n_base=len(v), n_paths=len(v),
                        n_alarm=int(v.sum()), risk=float(v.mean()), risk_minus_ref=gaps[a, n, st]))
    for a in alphas:
        for st in STRATA:
            contrast(meta, a, st, 'RISK', {n: alarms[a, n, st] for n in ARMS}, counts['hold'])

    bases = range(counts['alt'])
    raw = [draws.path('ALT', b) for b in bases]
    for family, amp in F.CELLS:
        sups = [draws.support('ALT', b, family) for b in bases]
        kls[family] = kl = S.target_kl(sups[0], amp)
        cell = dict(meta, family=family, amplitude=amp, pair_rho=G.pair_rho(sups[0], amp), joint_kl_nats=kl,
                    n_support=len(set(sups)))
        signed = {s: [S.intervene_covariance(z, sup, s * amp) for z, sup in zip(raw, sups)] for s in R.SIGNS}
        for st in STRATA:
            scores = {s: bank(signed[s], st) for s in R.SIGNS}
            for a in alphas:
                found = {n: R.outcomes({s: scores[s][n] for s in R.SIGNS},
                                       dict.fromkeys(R.SIGNS, cuts[a, n]['threshold'])) for n in ARMS}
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
    n_paths = len(STRATA) * (counts['cal'] + counts['hold'] + len(F.CELLS) * len(R.SIGNS) * counts['alt'])
    rows += [row('COST', meta, arm=n, procedure=k, unit='ALL_SCORED_PATHS', n_paths=n_paths, seconds=t)
             for n, spent in cost.items() for k, t in spent.items()]
    rows.append(row('COST', meta, unit='RUN_TOTAL', seconds=time.perf_counter() - started))
    return design_rows(meta, counts, alphas, kls) + rows


def parser():
    """Build the command-line parser."""
    p = argparse.ArgumentParser(description='L4-G3 predictive scale-nuisance screen (synthetic Gaussian only)')
    p.add_argument('--output', required=True, help='new aggregate CSV written through the FAIR export')
    p.add_argument('--namespace', default=NAMESPACE, help='use another namespace for smoke runs to keep the default fresh')
    p.add_argument('--fit-id', type=int, default=0)
    for k, v in G.COUNTS.items():
        p.add_argument(f'--{k}', type=int, default=v, help=f'{k} count (default {v}; alt is bases shared by families)')
    return p


def main(argv=None, saver=None):
    """Validate the request, run the screen and export one new aggregate file."""
    a = parser().parse_args(argv)
    counts = {k: getattr(a, k) for k in G.COUNTS}
    try:
        low = [k for k in counts if counts[k] < P.MINIMUM[k]]
        if low:
            raise R.Refusal(f'counts below the minimum {P.MINIMUM}: {low}')
        if not a.namespace or not 0 <= a.fit_id <= S.UINT32_MAX:
            raise R.Refusal('namespace must be nonempty and fit-id a uint32')
        if a.namespace in PRIOR_NAMESPACES:
            raise R.Refusal('namespace belongs to an earlier L4 screen')
        if os.path.exists(a.output):
            raise R.Refusal('--output already exists')
        saver = saver or R.repo_saver()
    except R.Refusal as e:
        print(f'REFUSED: {e}', file=sys.stderr)
        return 2
    saver(a.output, run(counts, a.namespace, a.fit_id))
    return 0


if __name__ == '__main__':
    sys.exit(main())
