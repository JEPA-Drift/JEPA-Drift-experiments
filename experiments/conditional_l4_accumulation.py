"""L4-G2: rolling accumulation screen in raw structural coordinates (synthetic only).

Axes 1..19 are the predeclared residual block, centred and scaled by FIT alone; supports, signs and onset never reach
fit_model or score. Every method is a daily maximum over one fixed joint bank of full trailing windows (16, 32, 64),
scored from day 65. Cutoffs come from CAL path maxima only and HOLD is never used to refit them. Arms share a nominal
level, not a verified attained risk, hence COMMON_NOMINAL_ONLY; in_risk_neighborhood marks the comparisons at
common attained HOLD risk.

The default source is Gaussian. GARCH11_T7 is opt-in, with its own namespace, schema and small method set. There the pair
LR is a Gaussian working score and the declared KL is a Gaussian covariance proxy, so joint_kl_nats stays null.
"""
import argparse
import os
import sys
import time
from decimal import Decimal
from typing import NamedTuple

import numpy as np

from experiments import audit_c10dr_detectors as D
from experiments import audit_c10dr_run as R
from experiments import audit_c10dr_sim as S
from experiments import conditional_l4_geometry as G


SCHEMA, NAMESPACE = 'l4-g2-v1', 'l4-conditional-20261224T184815Z-g2'
CELLS, WEAK = (('ONE', .6), ('EIGHT', .6)), ('ONE', .3)
POLICIES = ('clean', 'composite')
ALPHAS, EXPLORATORY = (.01, .025, .05, .075), (.075,)
WINDOWS, TOP_K, CHUNK = (16, 32, 64), 8, 8
VAR_FLOOR, RHO_CLIP, AGREEMENT_TOL = 1e-12, .95, 1e-8
I, J = np.asarray(D.PAIRS).T - 1
REFERENCE, INVARIANT = 'MAX_PRODUCT', ('COV_FROBENIUS', 'COV_SPECTRAL')
FIELDS = (
    'table', 'schema', 'source', 'namespace', 'fit_id', 'policy', 'calibration', 'label', *G.CLOCK, 'arm', 'n_fit',
    'n_cal', 'alpha', 'alpha_role', 'procedure', 'stratum', 'threshold', 'stratum_cutoff', 'nominal_bound', 'binding',
    'n_base', 'n_paths', 'n_alarm', 'risk', 'risk_minus_ref', 'in_risk_neighborhood', 'family', 'amplitude', 'pair_rho',
    'joint_kl_nats', 'n_support', 'n_useful', 'recall', 'useful_delay', 'capped_loss', 'n_prealarm', 'n_late', 'n_miss',
    'loss_minus_ref', 'recall_minus_ref', 'expected_invariant', 'max_abs_diff', 'max_rel_diff', 'unit', 'seconds',
    'item', 'value')
GARCH = S.SOURCES[1]
SCHEMAS = {G.SOURCE: SCHEMA, GARCH: 'l4-g2-garch-v1'}
NAMESPACES = {G.SOURCE: NAMESPACE, GARCH: NAMESPACE + '-garch'}
GARCH_METHODS, ANGULAR = (REFERENCE, 'CORR_FROBENIUS', 'CORR_MAX', 'GAUSSIAN_PAIR_WINDOW_LR'), f'G1_{R.TEST}'
KL_TYPE = 'GAUSSIAN_COVARIANCE_PROXY_NOT_GARCH_KL'
GARCH_FIELDS = (*FIELDS, 'joint_kl_type', 'covariance_proxy_kl_nats')


class Model(NamedTuple):
    """FIT-only affine map to 19 columns, second-moment reference and pair-product mean and sd in that representation."""

    centre: np.ndarray
    w: np.ndarray
    reference: np.ndarray
    product: tuple


def fit_model(fit, arm, rotation=None):
    """Model of a G1 arm's residual columns; an orthogonal rotation is applied to sample and reference alike."""
    w = arm.w[:, 1:] if rotation is None else arm.w[:, 1:] @ rotation
    z = (fit - arm.centre) @ w
    return Model(arm.centre, w, z.T @ z / len(z), G._moments(z[:, I] * z[:, J]))


def window_moments(z):
    """{window: (base, day >= 65, 19, 19)} mean outer products over full trailing windows; each day uses its past only."""
    csum = np.cumsum(z[..., :, None] * z[..., None, :], axis=1)
    csum = np.concatenate([np.zeros_like(csum[:, :1]), csum], axis=1)
    first = D.FIRST_INDEX + 1
    return {w: (csum[:, first:] - csum[:, first - w:-w]) / w for w in WINDOWS}


def _variances(s):
    return np.maximum(np.diagonal(s, axis1=-2, axis2=-1), VAR_FLOOR)


def correlations(s):
    """Pair correlations about the FIT centre; floored variances and clipping keep degenerate windows finite."""
    v = _variances(s)
    return np.clip(s[..., I, J] / np.sqrt(v[..., I] * v[..., J]), -1., 1.)


def _products(s, w, m):
    return np.abs(s[..., I, J] - m.product[0]) / m.product[1] * np.sqrt(w)


def max_product(s, w, m):
    return _products(s, w, m).max(axis=-1)


def topk_product(s, w, m):
    top = np.partition(_products(s, w, m), -TOP_K, axis=-1)[..., -TOP_K:]
    return np.sqrt((top ** 2).mean(axis=-1))


def cov_frobenius(s, w, m):
    return np.sqrt(w * ((s - m.reference) ** 2).sum(axis=(-2, -1)))


def cov_spectral(s, w, m):
    """Largest absolute eigenvalue, so variance or correlation losses count as much as gains."""
    return np.sqrt(w) * np.abs(np.linalg.eigvalsh(s - m.reference)).max(axis=-1)


def corr_frobenius(s, w, m):
    return np.sqrt(2 * w * ((correlations(s) - correlations(m.reference)) ** 2).sum(axis=-1))


def corr_max(s, w, m):
    return np.sqrt(w) * np.abs(correlations(s) - correlations(m.reference)).max(axis=-1)


def pair_lr(s, w, m):
    """Window log LR in nats of N2 at rho0 + grid against N2 at the FIT rho0, both with FIT variances and full quadratics."""
    v, r0 = _variances(m.reference), np.clip(correlations(m.reference), -RHO_CLIP, RHO_CLIP)
    scaled = np.diagonal(s, axis1=-2, axis2=-1) / v
    squares, cross = scaled[..., I] + scaled[..., J], s[..., I, J] / np.sqrt(v[I] * v[J])

    def loglik(r):
        return -.5 * (np.log1p(-r * r) + (squares - 2 * r * cross) / (1 - r * r))

    null = loglik(r0)
    return w * np.max([(loglik(np.clip(r0 + g, -RHO_CLIP, RHO_CLIP)) - null).max(axis=-1) for g in D.LR_RHOS], axis=0)


METHODS = dict(MAX_PRODUCT=max_product, COV_FROBENIUS=cov_frobenius, COV_SPECTRAL=cov_spectral, TOP8_PRODUCT=topk_product,
               CORR_FROBENIUS=corr_frobenius, CORR_MAX=corr_max, GAUSSIAN_PAIR_WINDOW_LR=pair_lr)


def score(model, paths, cost=None, methods=METHODS):
    """{method: (base, day)} causal joint-bank scores, -inf before day 65; cost accumulates seconds per method."""
    cost = {} if cost is None else cost
    out = {p: np.full(paths.shape[:2], -np.inf) for p in methods}

    def tick(name, t0):
        cost[name] = cost.get(name, 0.) + time.perf_counter() - t0

    for lo in range(0, len(paths), CHUNK):
        t0 = time.perf_counter()
        moments = window_moments((paths[lo:lo + CHUNK] - model.centre) @ model.w)
        tick('SHARED_WINDOW_MOMENTS', t0)
        for p, method in methods.items():
            t0 = time.perf_counter()
            view = out[p][lo:lo + CHUNK, D.FIRST_INDEX:]
            for w, s in moments.items():
                np.maximum(view, method(s, w, model), out=view)
            tick(p, t0)
    return out


def calibrate(null, alpha):
    """CAL path-maximum cutoff for strict exceedance: the audited composite over both strata, or the CLEAN boundary alone."""
    if set(null) == set(S.STRATA):
        return D.calibrate_composite(null, alpha)
    (stratum, scores), = null.items()
    boundary, size = D.rank_boundary(scores[:, D.FIRST_INDEX:].max(axis=1), alpha)
    return dict(threshold=boundary, boundaries={stratum: boundary}, rank_bounds={stratum: size}, binding=(stratum,))


def attainable(alpha, n_cal):
    """Whether n_cal path maxima can support a strict rank cutoff at alpha."""
    return Decimal(str(alpha)) * (n_cal + 1) >= 1


def risk_tolerance(alpha):
    """Predeclared half-width of a common attained-risk neighbourhood."""
    return min(.02, alpha / 2)


def agreement(model, rotated, paths):
    """{method: (max absolute, max relative) score gap} between two representations of the same FIT model."""
    a, b = score(model, paths), score(rotated, paths)
    out = {}
    for p in METHODS:
        left, right = (x[p][:, D.FIRST_INDEX:] for x in (a, b))
        gap = float(np.abs(left - right).max())
        out[p] = gap, gap / float(np.abs(left).max())
        if p in INVARIANT and out[p][1] > AGREEMENT_TOL:
            raise FloatingPointError(f'{p} changed by {out[p][1]!r} (relative) under an orthogonal rotation')
    return out


def row(table, meta, **kw):
    d = dict(meta, table=table, **kw)
    fields = GARCH_FIELDS if d['source'] == GARCH else FIELDS
    if set(d) - set(fields):
        raise ValueError(f'unknown fields {sorted(set(d) - set(fields))}')
    return {f: d.get(f) for f in fields}


def design_rows(meta, counts, cells, alphas, historical):
    items = dict(
        counts=counts, default_counts=counts == G.COUNTS, cells=cells, alphas=alphas, exploratory_alphas=EXPLORATORY,
        unattainable_alphas=[a for a in ALPHAS if a not in alphas],
        windows='joint maximum over full trailing windows 16, 32 and 64; days before 65 supply window history only',
        normalization='sqrt(window) on moment contrasts; GAUSSIAN_PAIR_WINDOW_LR is an unscaled window sum in nats',
        structural_axes='axes 1..19 are predeclared; supports, signs and onset are never given to a method',
        top_k=TOP_K, lr_grid=D.LR_RHOS, lr_rho_clip=RHO_CLIP, variance_floor=VAR_FLOOR,
        covariance='second moments about the FIT centre minus the FIT reference, diagonal included',
        correlation='off-diagonal correlations about the FIT centre minus the FIT correlation',
        pairing='ALT base paths are shared by cells, signs, strata and policies; nuisance follows the intervention',
        endpoints='strict score > cutoff; risk days 65..375, useful first hits days 126..250, loss capped at 125 days',
        neighborhood='same nominal alpha and |HOLD risk - MAX_PRODUCT risk| <= min(.02, alpha/2) in every stratum',
        historical_bank='G1 bank on FIT_DIAGONAL' if historical else 'not run; G1 screens it')
    if meta['source'] == GARCH:
        del items['top_k'], items['covariance']
        items.update(
            generator_law=R.law(GARCH),
            historical_bank=f'only {ANGULAR} is kept, on FIT_DIAGONAL; no other geometry arm is scored',
            joint_kl=dict(type=KL_TYPE, proxy_field='covariance_proxy_kl_nats', exact_garch_kl_nats=None),
            method_roles=dict(candidates=GARCH_METHODS[1:], reference=REFERENCE, deployed_reference=ANGULAR),
            working_scores={'GAUSSIAN_PAIR_WINDOW_LR': 'Gaussian working score, not a GARCH LR',
                            ANGULAR: 'elliptical-pair working score, not a GARCH LR'},
            calibration_claim='empirical CAL path-maximum cutoffs; attained risk is the HOLD estimate; not exact')
    return [row('DESIGN', meta, item=k, value=R.canon(v)) for k, v in items.items()]


def run(policy, counts, namespace=None, fit_id=0, weak=False, historical=False, source=G.SOURCE):
    """Aggregate rows for one policy; equal namespace, fit-id and counts give paired bases across policies."""
    started, strata = time.perf_counter(), G.POLICIES[policy]
    garch = source == GARCH
    namespace = NAMESPACES[source] if namespace is None else namespace
    draws = R.Draws(namespace, source, fit_id)
    fit = draws.path('FIT', 0, counts['fit'])
    arm = next(a for a in G.fit_arms(fit) if a.name == 'FIT_DIAGONAL')
    model = fit_model(fit, arm)
    cells = (*CELLS, WEAK) if weak else CELLS
    alphas = [a for a in ALPHAS if attainable(a, counts['cal'])]
    methods = {p: METHODS[p] for p in GARCH_METHODS} if garch else METHODS
    g1 = (R.TEST,) if garch else G.PROCS if historical else ()
    meta = dict(schema=SCHEMAS[source], source=source, namespace=namespace, fit_id=fit_id, policy=policy.upper(),
                calibration=G.BRANCH[policy], label=G.LABEL, arm=arm.name, n_fit=counts['fit'], n_cal=counts['cal'],
                **G.CLOCK)
    rows, cost = design_rows(meta, counts, cells, alphas, historical), {}

    def nuisance(paths, st):
        return np.stack([S.apply_nuisance(x, st) for x in paths])

    def bank(paths, st):
        x = nuisance(paths, st)
        out = score(model, x, cost, methods)
        if g1:
            t0 = time.perf_counter()
            out.update({f'G1_{p}': v for p, v in G.score(arm, x).items() if p in g1})
            cost['G1_HISTORICAL_BANK'] = cost.get('G1_HISTORICAL_BANK', 0.) + time.perf_counter() - t0
        return out

    null = {role: [draws.path(role, b) for b in range(counts[role.lower()])] for role in ('CAL', 'HOLD')}
    cal, hold = ({st: bank(null[role], st) for st in strata} for role in ('CAL', 'HOLD'))
    cuts = {(a, p): calibrate({st: cal[st][p] for st in strata}, a) for a in alphas for p in cal[strata[0]]}

    rotated = fit_model(fit, arm, np.linalg.eigh(model.reference)[1])
    for st in () if garch else strata:
        probe = nuisance(null['HOLD'][:CHUNK], st)
        for p, (gap, relative) in agreement(model, rotated, probe).items():
            rows.append(row('INVARIANCE', meta, procedure=p, stratum=st, expected_invariant=p in INVARIANT,
                            max_abs_diff=gap, max_rel_diff=relative, n_base=len(probe), n_paths=len(probe),
                            unit='SAME_MODEL_IN_FIT_EIGENBASIS'))

    def operating(a, p, st):
        c = cuts[a, p]
        return dict(alpha=a, alpha_role='EXPLORATORY' if a in EXPLORATORY else 'NOMINAL', procedure=p, stratum=st,
                    threshold=c['threshold'], stratum_cutoff=c['boundaries'][st], nominal_bound=c['rank_bounds'][st],
                    binding=','.join(c['binding']), in_risk_neighborhood=near[a, p])

    risk, near = {}, {}
    for a, p in cuts:
        alarm = {st: D.alarm_outcomes(hold[st][p], cuts[a, p]['threshold'])['alarm'] for st in strata}
        risk[a, p] = {st: float(v.mean()) for st, v in alarm.items()}
        gap = {st: risk[a, p][st] - risk[a, REFERENCE][st] for st in strata}
        near[a, p] = max(map(abs, gap.values())) <= risk_tolerance(a) + 1e-12
        for st, v in alarm.items():
            rows.append(row('RISK', meta, **operating(a, p, st), unit='HOLD_BASE', n_base=len(v), n_paths=len(v),
                            n_alarm=int(v.sum()), risk=risk[a, p][st], risk_minus_ref=gap[st]))

    bases = range(counts['alt'])
    raw = [draws.path('ALT', b) for b in bases]
    for family, amp in cells:
        sups = [draws.support('ALT', b, family) for b in bases]
        kl = S.target_kl(sups[0], amp)
        kl_fields = dict(joint_kl_type=KL_TYPE, covariance_proxy_kl_nats=kl) if garch else dict(joint_kl_nats=kl)
        cell = dict(meta, family=family, amplitude=amp, pair_rho=G.pair_rho(sups[0], amp),
                    n_support=len(set(sups)), **kl_fields)
        signed = {s: [S.intervene_covariance(x, sup, s * amp) for x, sup in zip(raw, sups)] for s in R.SIGNS}
        for st in strata:
            scores, ref = {s: bank(signed[s], st) for s in R.SIGNS}, {}
            for a, p in cuts:
                o = R.outcomes({s: scores[s][p] for s in R.SIGNS}, dict.fromkeys(R.SIGNS, cuts[a, p]['threshold']))
                loss, recall = float(o['loss'].mean()), float(o['useful'].mean())
                if p == REFERENCE:
                    ref[a] = loss, recall
                n_useful, delay = D.conditional_delay(o)
                rows.append(row(
                    'ALT', cell, **operating(a, p, st), unit='BASE_X_SIGN', n_base=len(bases), n_paths=o['loss'].size,
                    n_useful=n_useful, recall=recall, useful_delay=delay, capped_loss=loss,
                    n_prealarm=int(o['prealarm'].sum()), n_late=int(o['late'].sum()), n_miss=int(o['no_alarm'].sum()),
                    loss_minus_ref=loss - ref[a][0], recall_minus_ref=recall - ref[a][1]))
    n_paths = len(strata) * (counts['cal'] + counts['hold'] + len(cells) * len(R.SIGNS) * counts['alt'])
    rows += [row('COST', meta, procedure=p, unit='ALL_SCORED_PATHS', n_paths=n_paths, seconds=t) for p, t in cost.items()]
    return rows + [row('COST', meta, unit='RUN_TOTAL', seconds=time.perf_counter() - started)]


def parser():
    p = argparse.ArgumentParser(description='L4-G2 rolling accumulation screen (synthetic only)')
    p.add_argument('--policy', choices=POLICIES, default='clean')
    p.add_argument('--source', choices=S.SOURCES, default=G.SOURCE, help='GARCH11_T7 runs a fixed, smaller method set')
    p.add_argument('--output', required=True, help='new aggregate CSV for this policy, written through the FAIR export')
    p.add_argument('--namespace', help='default is per source; use another for smoke runs to keep the default fresh')
    p.add_argument('--fit-id', type=int, default=0)
    p.add_argument('--weak', action='store_true', help='add the weak ONE/.3 cell')
    p.add_argument('--historical', action='store_true', help='also score the slower G1 bank on FIT_DIAGONAL')
    for k, v in G.COUNTS.items():
        p.add_argument(f'--{k}', type=int, default=v, help=f'{k} count (default {v}; alt is bases per cell)')
    return p


def main(argv=None, saver=None):
    a = parser().parse_args(argv)
    counts = {k: getattr(a, k) for k in G.COUNTS}
    try:
        low = [k for k in counts if counts[k] < G.MINIMUM[k]]
        if low:
            raise R.Refusal(f'counts below the minimum {G.MINIMUM}: {low}')
        if a.namespace == '' or not 0 <= a.fit_id <= S.UINT32_MAX:
            raise R.Refusal('namespace must be nonempty and fit-id a uint32')
        if a.source == GARCH and (a.historical or a.namespace == NAMESPACE):
            raise R.Refusal('GARCH has a fixed method set and its own namespace: no --historical or Gaussian default')
        if os.path.exists(a.output):
            raise R.Refusal('--output already exists')
        saver = saver or R.repo_saver()
    except R.Refusal as e:
        print(f'REFUSED: {e}', file=sys.stderr)
        return 2
    saver(a.output, run(a.policy, counts, a.namespace, a.fit_id, a.weak, a.historical, a.source))
    return 0


if __name__ == '__main__':
    sys.exit(main())
