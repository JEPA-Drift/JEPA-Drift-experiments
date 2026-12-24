"""L4-G2 factor extension: G2 window scores after a FIT-estimated factor and an unknown rotation (synthetic Gaussian).

Simulator: standard latent rows are scaled to one strong factor (variance 7) plus 19 unequal residual variances, then
rotated by a fixed namespace-keyed orthogonal matrix. Interventions act on residual latent axes before that map, so
observed Gaussian KL equals the declared KL. Latent axes, variances, rotation, supports, signs and onset never reach
fit_arms or score, which take observed returns only.

Detector: the leading FIT principal component is split off as a separately calibrated variance control; G2 scores run on
the other 19 FIT components. Whitening inverts only residual FIT eigenvalues, so its conditioning excludes the factor. It
is a diagonal rescaling of those components: products, correlations and pair LR are unchanged by it, hence only
COV_FROBENIUS is scored in both frames. Rotation agreement is a numerical control, not evidence.
"""
import argparse
import hashlib
import os
import sys
import time
from types import SimpleNamespace

import numpy as np

from experiments import audit_angular_kernel as K
from experiments import audit_c10dr_detectors as D
from experiments import audit_c10dr_run as R
from experiments import audit_c10dr_sim as S
from experiments import conditional_l4_accumulation as A
from experiments import conditional_l4_geometry as G


SCHEMA, NAMESPACE = 'l4-g2-factor-v1', 'l4-conditional-20261224T184815Z-g2-factor'
LATENT_VAR = np.r_[7., np.linspace(.7, 1.3, S.WIDTH - 1)]
CELLS = (('ONE', .8), ('EIGHT', .8))
PCA, WHITE, FACTOR = 'FIT_RESIDUAL_PCA', 'FIT_RESIDUAL_WHITENED', 'FIT_FACTOR_VARIANCE'
BANK = ('MAX_PRODUCT', 'CORR_MAX', 'CORR_FROBENIUS', 'GAUSSIAN_PAIR_WINDOW_LR', 'COV_FROBENIUS')
ARMS = {PCA: BANK, WHITE: ('COV_FROBENIUS',), FACTOR: ('COV_FROBENIUS',)}
REFERENCE = PCA, 'MAX_PRODUCT'
GEOMETRY = ('kl_observed_nats', 'kl_retained_nats', 'kl_fraction_projected_out', 'max_abs_offdiag_change')
FIELDS = (*A.FIELDS, 'metric', 'mean', 'min', 'max')


def orthogonal(key, width):
    """Haar orthogonal matrix from its own hashed stream, separate from every path and support stream."""
    seed = int.from_bytes(hashlib.sha256(key.encode()).digest(), 'little')
    q, r = np.linalg.qr(np.random.default_rng(seed).standard_normal((width, width)))
    return q * np.sign(np.diag(r))


def mixing(namespace):
    """Simulator-only map: returns are latent @ mixing; row k is latent sd k times rotated axis k."""
    return np.sqrt(LATENT_VAR)[:, None] * orthogonal(f'{namespace}|rotation', S.WIDTH).T


def fit_arms(fit, rotation=None):
    """{arm: G2 model} from observed FIT rows only; rotation turns the residual frames for the equivalence control."""
    g = S.fit_geometry(fit)
    white = g.basis / np.sqrt(g.values)
    models = {name: A.fit_model(fit, SimpleNamespace(centre=g.centre, w=w), rotation)
              for name, w in ((PCA, g.basis), (WHITE, white))}
    lead = (fit - g.centre) @ white[:, :1]
    models[FACTOR] = A.Model(g.centre, white[:, :1], lead.T @ lead / len(lead), None)
    return models


def score(models, paths, cost=None):
    """{(arm, method): (base, day)} from observed paths; on one column COV_FROBENIUS is a two-sided variance change."""
    cost, out = {} if cost is None else cost, {}
    for arm, names in ARMS.items():
        part = A.score(models[arm], paths, cost.setdefault(arm, {}), {p: A.METHODS[p] for p in names})
        out.update({(arm, p): v for p, v in part.items()})
    return out


def projection(mix, white, sup, rho):
    """Simulator diagnostic: observed joint KL, and the exact KL left in the 19 whitened FIT residual columns."""
    target, declared = S.covariance_target(sup, rho), S.target_kl(sup, rho)
    observed = K.gaussian_covariance_kl(mix.T @ target @ mix, mix.T @ mix)
    if abs(observed - declared) > G.KL_TOL * max(1., declared):
        raise FloatingPointError(f'mixing changed the KL from {declared!r} to {observed!r}')
    frame = SimpleNamespace(name=WHITE, first=1, w=mix @ white)
    return dict(G.geometry(frame, target), kl_observed_nats=observed)


def row(table, meta, **kw):
    d = dict(meta, table=table, **kw)
    if set(d) - set(FIELDS):
        raise ValueError(f'unknown fields {sorted(set(d) - set(FIELDS))}')
    return {f: d.get(f) for f in FIELDS}


def design_rows(meta, counts, alphas):
    items = dict(
        counts=counts, default_counts=counts == G.COUNTS, cells=CELLS, alphas=alphas,
        exploratory_alphas=A.EXPLORATORY, unattainable_alphas=[a for a in A.ALPHAS if a not in alphas], arms=ARMS,
        simulator_latent_variance=LATENT_VAR, simulator_rotation='Haar, sha256(namespace|rotation), fixed across fit ids',
        bank='predeclared from exploratory G2 results; G2 windows and LR grid are not retuned for amplitude .8',
        amplitude='residual latent pair rho of ONE; EIGHT has the same joint Gaussian KL',
        whitening='residual FIT eigenvalues only; BANK methods other than COV_FROBENIUS are identical in both frames',
        factor_control='leading FIT component variance, own cutoff; interventions leave the latent factor unchanged',
        scale_stratum='composite only: doubles the last observed coordinate from day 126, after mixing',
        pairing='ALT bases are shared by cells, signs, strata and policies',
        endpoints='strict score > cutoff; risk days 65..375, useful first hits days 126..250, loss capped at 125 days',
        neighborhood='same nominal alpha and |HOLD risk - reference risk| <= min(.02, alpha/2) in every stratum',
        reference=REFERENCE)
    return [row('DESIGN', meta, item=k, value=R.canon(v)) for k, v in items.items()]


def run(policy, counts, namespace=NAMESPACE, fit_id=0):
    """Aggregate rows for one policy; equal namespace, fit-id and counts give paired bases across policies."""
    started, strata = time.perf_counter(), G.POLICIES[policy]
    draws, mix = R.Draws(namespace, G.SOURCE, fit_id), mixing(namespace)
    fit = draws.path('FIT', 0, counts['fit']) @ mix
    models, cost = fit_arms(fit), {}
    alphas = [a for a in A.ALPHAS if A.attainable(a, counts['cal'])]
    meta = dict(schema=SCHEMA, source=G.SOURCE, namespace=namespace, fit_id=fit_id, policy=policy.upper(),
                calibration=G.BRANCH[policy], label=G.LABEL, n_fit=counts['fit'], n_cal=counts['cal'], **G.CLOCK)
    rows = design_rows(meta, counts, alphas)
    g = S.fit_geometry(fit)
    for k, v in dict(factor_alignment=abs(mix[0] @ g.basis[:, 0]) / np.linalg.norm(mix[0]),
                     leading_eigen_ratio=g.values[0] / g.values[1], condition_full=g.values[0] / g.values[-1],
                     condition_residual=g.values[1] / g.values[-1]).items():
        rows.append(row('FIT_DIAGNOSTIC', meta, item=k, value=R.canon(v)))

    def observe(latent, st):
        return np.stack([S.apply_nuisance(z @ mix, st) for z in latent])

    null = {role: [draws.path(role, b) for b in range(counts[role.lower()])] for role in ('CAL', 'HOLD')}
    cal, hold = ({st: score(models, observe(null[role], st), cost) for st in strata} for role in ('CAL', 'HOLD'))
    cuts = {(a, key): A.calibrate({st: cal[st][key] for st in strata}, a) for a in alphas for key in cal[strata[0]]}

    turned = fit_arms(fit, orthogonal(f'{namespace}|control', S.WIDTH - 1))
    for st in strata:
        probe = observe(null['HOLD'][:A.CHUNK], st)
        for arm in (PCA, WHITE):
            for p, (gap, relative) in A.agreement(models[arm], turned[arm], probe).items():
                if p in ARMS[arm]:
                    rows.append(row('INVARIANCE', meta, arm=arm, procedure=p, stratum=st, max_abs_diff=gap,
                                    max_rel_diff=relative, expected_invariant=p in A.INVARIANT, n_base=len(probe),
                                    n_paths=len(probe), unit='SAME_FIT_FRAME_ROTATED_CONTROL'))

    risk, near = {}, {}

    def operating(a, key, st):
        c = cuts[a, key]
        return dict(alpha=a, alpha_role='EXPLORATORY' if a in A.EXPLORATORY else 'NOMINAL', arm=key[0],
                    procedure=key[1], stratum=st, threshold=c['threshold'], stratum_cutoff=c['boundaries'][st],
                    nominal_bound=c['rank_bounds'][st], binding=','.join(c['binding']),
                    in_risk_neighborhood=near[a, key])

    for a, key in cuts:
        alarm = {st: D.alarm_outcomes(hold[st][key], cuts[a, key]['threshold'])['alarm'] for st in strata}
        risk[a, key] = {st: float(v.mean()) for st, v in alarm.items()}
        gap = {st: risk[a, key][st] - risk[a, REFERENCE][st] for st in strata}
        near[a, key] = max(map(abs, gap.values())) <= A.risk_tolerance(a) + 1e-12
        for st, v in alarm.items():
            rows.append(row('RISK', meta, **operating(a, key, st), unit='HOLD_BASE', n_base=len(v), n_paths=len(v),
                            n_alarm=int(v.sum()), risk=risk[a, key][st], risk_minus_ref=gap[st]))

    bases = range(counts['alt'])
    raw, white = [draws.path('ALT', b) for b in bases], g.basis / np.sqrt(g.values)
    for family, amp in CELLS:
        sups = [draws.support('ALT', b, family) for b in bases]
        cell = dict(meta, family=family, amplitude=amp, pair_rho=G.pair_rho(sups[0], amp),
                    joint_kl_nats=S.target_kl(sups[0], amp), n_support=len(set(sups)))
        kept = [[projection(mix, white, sup, s * amp) for s in R.SIGNS] for sup in sups]
        for metric in GEOMETRY:
            v = np.array([[k[metric] for k in pair] for pair in kept])
            rows.append(row('GEOMETRY', cell, arm=WHITE, stratum='CLEAN', unit='BASE_X_SIGN', n_base=len(v),
                            n_paths=v.size, metric=metric, mean=float(v.mean()), min=float(v.min()), max=float(v.max())))
        signed = {s: [S.intervene_covariance(z, sup, s * amp) for z, sup in zip(raw, sups)] for s in R.SIGNS}
        for st in strata:
            scores, ref = {s: score(models, observe(signed[s], st), cost) for s in R.SIGNS}, {}
            for a, key in cuts:
                o = R.outcomes({s: scores[s][key] for s in R.SIGNS}, dict.fromkeys(R.SIGNS, cuts[a, key]['threshold']))
                loss, recall = float(o['loss'].mean()), float(o['useful'].mean())
                if key == REFERENCE:
                    ref[a] = loss, recall
                n_useful, delay = D.conditional_delay(o)
                rows.append(row(
                    'ALT', cell, **operating(a, key, st), unit='BASE_X_SIGN', n_base=len(bases), n_paths=o['loss'].size,
                    n_useful=n_useful, recall=recall, useful_delay=delay, capped_loss=loss,
                    n_prealarm=int(o['prealarm'].sum()), n_late=int(o['late'].sum()), n_miss=int(o['no_alarm'].sum()),
                    loss_minus_ref=loss - ref[a][0], recall_minus_ref=recall - ref[a][1]))
    n_paths = len(strata) * (counts['cal'] + counts['hold'] + len(CELLS) * len(R.SIGNS) * counts['alt'])
    rows += [row('COST', meta, arm=arm, procedure=p, unit='ALL_SCORED_PATHS', n_paths=n_paths, seconds=t)
             for arm, spent in cost.items() for p, t in spent.items()]
    return rows + [row('COST', meta, unit='RUN_TOTAL', seconds=time.perf_counter() - started)]


def parser():
    p = argparse.ArgumentParser(description='L4-G2 factor and unknown-rotation screen (synthetic Gaussian only)')
    p.add_argument('--policy', choices=A.POLICIES, default='clean')
    p.add_argument('--output', required=True, help='new aggregate CSV for this policy, written through the FAIR export')
    p.add_argument('--namespace', default=NAMESPACE, help='use another namespace for smoke runs to keep the default fresh')
    p.add_argument('--fit-id', type=int, default=0)
    for k, v in G.COUNTS.items():
        p.add_argument(f'--{k}', type=int, default=v, help=f'{k} count (default {v}; alt is bases shared by both cells)')
    return p


def main(argv=None, saver=None):
    a = parser().parse_args(argv)
    counts = {k: getattr(a, k) for k in G.COUNTS}
    try:
        low = [k for k in counts if counts[k] < G.MINIMUM[k]]
        if low:
            raise R.Refusal(f'counts below the minimum {G.MINIMUM}: {low}')
        if not a.namespace or not 0 <= a.fit_id <= S.UINT32_MAX:
            raise R.Refusal('namespace must be nonempty and fit-id a uint32')
        if os.path.exists(a.output):
            raise R.Refusal('--output already exists')
        saver = saver or R.repo_saver()
    except R.Refusal as e:
        print(f'REFUSED: {e}', file=sys.stderr)
        return 2
    saver(a.output, run(a.policy, counts, a.namespace, a.fit_id))
    return 0


if __name__ == '__main__':
    sys.exit(main())
