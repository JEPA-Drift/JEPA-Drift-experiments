"""L4-G3: predictable physical-scale preconditioning before the FIT residual projection (synthetic Gaussian).

The nuisance is a positive diagonal scale on observed coordinates, applied after the simulator's rotation. Candidate
arms divide each observed row by a scale from strictly earlier rows, then apply a projection and reference fit on FIT.
Rotation, nuisance axis, supports, signs and onset never reach fit_arms or score. ORACLE_NUISANCE_UNDO knows the
nuisance and is an optional diagnostic without any paired comparison to deployable arms.
"""
import argparse
import os
import sys
import time
from types import SimpleNamespace
from typing import NamedTuple, Optional

import numpy as np

from experiments import audit_c10dr_detectors as D
from experiments import audit_c10dr_run as R
from experiments import audit_c10dr_sim as S
from experiments import conditional_l4_accumulation as A
from experiments import conditional_l4_factor as F
from experiments import conditional_l4_geometry as G


SCHEMA, NAMESPACE = 'l4-g3-precondition-v1', 'l4-conditional-20261224T212444Z-g3-precondition'
PRIOR_NAMESPACES = (G.NAMESPACE, *A.NAMESPACES.values(), F.NAMESPACE)
LOOKBACK, FLOOR, MAD_TO_SD = 32, .1, 1.482602218505602
RAW, REFERENCE, ORACLE = 'PHYSICAL_RAW', F.PCA, 'ORACLE_NUISANCE_UNDO'
PRECONDITIONED = dict(PREDICTABLE_RMS_RESIDUAL='RMS', PREDICTABLE_MAD_RESIDUAL='MAD')
METHOD, POLICY_ROLES = 'CORR_FROBENIUS', dict(composite='PRIMARY', clean='DIAGNOSTIC')
MINIMUM = dict(G.MINIMUM, fit=LOOKBACK + S.WIDTH + 1)
FIELDS = (*F.FIELDS, 'access', 'policy_role')


class Preconditioner(NamedTuple):
    """FIT centre, FIT scale and the scale estimator shared by FIT and rolling prefixes."""

    centre: np.ndarray
    scale: np.ndarray
    kind: str


class Arm(NamedTuple):
    """FIT-only scorer; frame is its static whitened 20-column map from physical coordinates, for KL diagnostics."""

    pre: Optional[Preconditioner]
    model: A.Model
    frame: Optional[np.ndarray]


def spread(magnitudes, kind):
    """RMS or normal-consistent MAD of absolute FIT-centred values over the last axis."""
    if kind == 'RMS':
        return np.sqrt((magnitudes ** 2).mean(axis=-1))
    if kind == 'MAD':
        return MAD_TO_SD * np.median(magnitudes, axis=-1)
    raise ValueError(f'unknown scale kind {kind!r}')


def fit_preconditioner(fit, kind):
    """Centre and warmup scale from observed FIT rows only."""
    centre = fit.mean(axis=0)
    scale = spread(np.abs(fit - centre).T, kind)
    if not (np.isfinite(scale) & (scale > 0)).all():
        raise ValueError('FIT scale must be finite and positive in every physical coordinate')
    return Preconditioner(centre, scale, kind)


def prefix_scale(pre, path):
    """(rows, width) scales: FIT scale for the first LOOKBACK rows, then the LOOKBACK rows strictly before each row."""
    magnitudes = np.abs(path - pre.centre)
    scale = np.tile(pre.scale, (len(path), 1))
    if len(path) > LOOKBACK:
        past = np.lib.stride_tricks.sliding_window_view(magnitudes[:-1], LOOKBACK, axis=0)
        scale[LOOKBACK:] = spread(past, pre.kind)
    return np.maximum(scale, FLOOR * pre.scale)


def precondition(pre, path):
    """Causally scaled FIT-centred rows in physical coordinates."""
    return (path - pre.centre) / prefix_scale(pre, path)


def correlation(s):
    """Full correlation matrices of second moments with the accumulation variance floor."""
    sd = np.sqrt(A._variances(s))
    return np.clip(s / (sd[..., :, None] * sd[..., None, :]), -1., 1.)


def physical_corr_frobenius(s, w, m):
    """A.corr_frobenius convention over every physical pair instead of the 19-column residual pairs."""
    return np.sqrt(w * ((correlation(s) - correlation(m.reference)) ** 2).sum(axis=(-2, -1)))


def fit_arms(fit):
    """{deployable arm: Arm} from observed FIT rows only; preconditioned projections are fit on preconditioned FIT."""
    g, centre = S.fit_geometry(fit), fit.mean(axis=0)
    x = fit - centre
    arms = {RAW: Arm(None, A.Model(centre, np.eye(S.WIDTH), x.T @ x / len(x), None), None),
            REFERENCE: Arm(None, F.fit_arms(fit)[F.PCA], g.basis / np.sqrt(g.values))}
    for name, kind in PRECONDITIONED.items():
        pre = fit_preconditioner(fit, kind)
        z = precondition(pre, fit)[LOOKBACK:]
        g = S.fit_geometry(z)
        model = A.fit_model(z, SimpleNamespace(centre=g.centre, w=g.basis))
        arms[name] = Arm(pre, model, g.basis / np.sqrt(g.values) / pre.scale[:, None])
    return arms


def score(arms, paths, cost=None):
    """{arm: (base, day)} joint-window correlation scores from observed paths, -inf before day 65."""
    cost, out = {} if cost is None else cost, {}
    for name, arm in arms.items():
        spent, x = cost.setdefault(name, {}), paths
        if arm.pre is not None:
            t0 = time.perf_counter()
            x = np.stack([precondition(arm.pre, p) for p in paths])
            spent['PRECONDITION'] = spent.get('PRECONDITION', 0.) + time.perf_counter() - t0
        method = physical_corr_frobenius if name == RAW else A.corr_frobenius
        out[name] = A.score(arm.model, x, spent, {METHOD: method})[METHOD]
    return out


def undo_nuisance(paths, stratum):
    """Privileged inverse of the simulator nuisance, for the ORACLE diagnostic only."""
    out = paths.copy()
    if stratum == S.STRATA[1]:
        out[:, S.ONSET_DAY - 1:, -1] /= S.NUISANCE
    return out


def access(name):
    """Information class of an arm."""
    return 'ORACLE_DIAGNOSTIC' if name == ORACLE else 'DEPLOYABLE'


def row(table, meta, **kw):
    d = dict(meta, table=table, **kw)
    if set(d) - set(FIELDS):
        raise ValueError(f'unknown fields {sorted(set(d) - set(FIELDS))}')
    return {f: d.get(f) for f in FIELDS}


def design_rows(meta, counts, alphas, oracle):
    c = S.NUISANCE
    items = dict(
        counts=counts, default_counts=counts == G.COUNTS, cells=F.CELLS, alphas=alphas,
        exploratory_alphas=A.EXPLORATORY, unattainable_alphas=[a for a in A.ALPHAS if a not in alphas],
        arms={RAW: 'all 190 physical pairs, FIT centre', REFERENCE: 'FIT residual components, no preconditioning',
              **{n: f'prior-row {kind} scale, then FIT residual components' for n, kind in PRECONDITIONED.items()}},
        oracle='run; knows nuisance axis, size and date; no paired comparison' if oracle else 'not run',
        policies={p: dict(role=r, calibration=G.BRANCH[p]) for p, r in POLICY_ROLES.items()},
        clean_only_scope='same CAL, HOLD and ALT bases as the primary; no nominal bound applies to the SCALE stratum',
        nuisance='last physical coordinate times 2 from day 126, after the intervention and mixing',
        preconditioner=dict(lookback=LOOKBACK, warmup='FIT scale for the first 32 rows', lower_bound_x_fit_scale=FLOOR,
                            timing='rows strictly before the scaled row', fit_rows_dropped=LOOKBACK),
        invariance='RAW: fixed positive diagonal scale about the FIT centre over a whole window; preconditioned: scale '
                   'constant over the window and its 32 prior rows, past warmup, with the lower bound inactive',
        within_window_limit=dict(
            raw='a scale change inside a window attenuates pair correlations until the window lies after the change',
            raw_worst_attenuation=2 * np.sqrt(c) / (1 + c), raw_worst_changed_fraction=1 / (1 + c),
            preconditioned='the first changed row is misscaled by the full ratio and the next 31 partly; 64-day windows '
                           'can contain those rows for up to 95 days',
            general='continuously changing scales are not removed by either construction'),
        equal_kl='ONE and EIGHT use the existing equal joint Gaussian KL target; mixing and nuisance are invertible; '
                 'per-cell values are in cell_joint_kl_nats and GEOMETRY',
        geometry='exact KL kept by the 19 residual columns under a static FIT scale; rolling scales are not modelled; '
                 'not reported for RAW, which keeps all 20 coordinates but discards variances',
        pairing='ALT bases are shared by cells, signs, strata, arms and policies; CAL, HOLD and ALT are independent',
        endpoints='strict score > cutoff; risk days 65..375, useful first hits days 126..250, loss capped at 125 days',
        neighborhood='same nominal alpha and |HOLD risk - reference risk| <= min(.02, alpha/2) in both strata',
        reference=REFERENCE)
    return [row('DESIGN', meta, item=k, value=R.canon(v)) for k, v in items.items()]


def run(counts, namespace=NAMESPACE, fit_id=0, oracle=False):
    """Aggregate rows for both cutoff policies on the same CAL, HOLD and ALT cohorts."""
    started, strata = time.perf_counter(), S.STRATA
    draws, mix = R.Draws(namespace, G.SOURCE, fit_id), F.mixing(namespace)
    arms, cost = fit_arms(draws.path('FIT', 0, counts['fit']) @ mix), {}
    alphas = [a for a in A.ALPHAS if A.attainable(a, counts['cal'])]
    meta = dict(schema=SCHEMA, source=G.SOURCE, namespace=namespace, fit_id=fit_id, label=G.LABEL,
                n_fit=counts['fit'], n_cal=counts['cal'], **G.CLOCK)
    rows = design_rows(meta, counts, alphas, oracle)

    def observe(latent, st):
        return np.stack([S.apply_nuisance(z @ mix, st) for z in latent])

    def bank(latent, st):
        x = observe(latent, st)
        out = score(arms, x, cost)
        if oracle:
            out.update(score({ORACLE: arms[REFERENCE]}, undo_nuisance(x, st), cost))
        return out

    null = {role: [draws.path(role, b) for b in range(counts[role.lower()])] for role in ('CAL', 'HOLD')}
    cal, hold = ({st: bank(null[role], st) for st in strata} for role in ('CAL', 'HOLD'))
    names = tuple(cal[strata[0]])
    cuts = {(p, a, n): A.calibrate({st: cal[st][n] for st in G.POLICIES[p]}, a)
            for p in POLICY_ROLES for a in alphas for n in names}
    for st in strata:
        probe = observe(null['HOLD'][:A.CHUNK], st)
        for n in PRECONDITIONED:
            pre = arms[n].pre
            hit = float(np.mean([prefix_scale(pre, x) <= FLOOR * pre.scale for x in probe]))
            rows.append(row('SCALE_DIAGNOSTIC', meta, arm=n, access=access(n), stratum=st, n_paths=len(probe),
                            unit='HOLD_PROBE_ROW_X_COORDINATE', item='lower_bound_fraction', value=R.canon(hit)))

    alarms = {(*key, st): D.alarm_outcomes(hold[st][key[2]], c['threshold'])['alarm']
              for key, c in cuts.items() for st in strata}
    risk = {key: float(v.mean()) for key, v in alarms.items()}
    gaps = {(p, a, n, st): None if n == ORACLE else risk[p, a, n, st] - risk[p, a, REFERENCE, st]
            for p, a, n, st in risk}

    def operating(p, a, n, st):
        c = cuts[p, a, n]
        near = None if n == ORACLE else max(abs(gaps[p, a, n, s]) for s in strata) <= A.risk_tolerance(a) + 1e-12
        return dict(policy=p.upper(), policy_role=POLICY_ROLES[p], calibration=G.BRANCH[p], alpha=a,
                    alpha_role='EXPLORATORY' if a in A.EXPLORATORY else 'NOMINAL', arm=n, access=access(n),
                    procedure=METHOD, stratum=st, threshold=c['threshold'], stratum_cutoff=c['boundaries'].get(st),
                    nominal_bound=c['rank_bounds'].get(st), binding=','.join(c['binding']), in_risk_neighborhood=near)

    for key, v in alarms.items():
        rows.append(row('RISK', meta, **operating(*key), unit='HOLD_BASE', n_base=len(v), n_paths=len(v),
                        n_alarm=int(v.sum()), risk=risk[key], risk_minus_ref=gaps[key]))

    bases, kls = range(counts['alt']), {}
    raw = [draws.path('ALT', b) for b in bases]
    for family, amp in F.CELLS:
        sups = [draws.support('ALT', b, family) for b in bases]
        kls[f'{family}/{amp}'] = kl = S.target_kl(sups[0], amp)
        cell = dict(meta, family=family, amplitude=amp, pair_rho=G.pair_rho(sups[0], amp), joint_kl_nats=kl,
                    n_support=len(set(sups)))
        for n, arm in arms.items():
            if arm.frame is None:
                continue
            kept = [[F.projection(mix, arm.frame, sup, s * amp) for s in R.SIGNS] for sup in sups]
            for metric in F.GEOMETRY:
                v = np.array([[k[metric] for k in pair] for pair in kept])
                rows.append(row('GEOMETRY', cell, arm=n, access=access(n), stratum='CLEAN',
                                unit='BASE_X_SIGN_STATIC_FIT_SCALE', n_base=len(v), n_paths=v.size, metric=metric,
                                mean=float(v.mean()), min=float(v.min()), max=float(v.max())))
        signed = {s: [S.intervene_covariance(z, sup, s * amp) for z, sup in zip(raw, sups)] for s in R.SIGNS}
        for st in strata:
            scores = {s: bank(signed[s], st) for s in R.SIGNS}
            found = {key: R.outcomes({s: scores[s][key[2]] for s in R.SIGNS}, dict.fromkeys(R.SIGNS, c['threshold']))
                     for key, c in cuts.items()}
            for (p, a, n), o in found.items():
                loss, recall = float(o['loss'].mean()), float(o['useful'].mean())
                ref, paired = found[p, a, REFERENCE], {}
                if n != ORACLE:
                    paired = dict(loss_minus_ref=loss - float(ref['loss'].mean()),
                                  recall_minus_ref=recall - float(ref['useful'].mean()))
                n_useful, delay = D.conditional_delay(o)
                rows.append(row(
                    'ALT', cell, **operating(p, a, n, st), **paired, unit='BASE_X_SIGN', n_base=len(bases),
                    n_paths=o['loss'].size, n_useful=n_useful, recall=recall, useful_delay=delay, capped_loss=loss,
                    n_prealarm=int(o['prealarm'].sum()), n_late=int(o['late'].sum()),
                    n_miss=int(o['no_alarm'].sum())))
    rows.append(row('DESIGN', meta, item='cell_joint_kl_nats',
                    value=R.canon(dict(cells=kls, max_gap=max(kls.values()) - min(kls.values())))))
    n_paths = len(strata) * (counts['cal'] + counts['hold'] + len(F.CELLS) * len(R.SIGNS) * counts['alt'])
    rows += [row('COST', meta, arm=n, access=access(n), procedure=k, unit='ALL_SCORED_PATHS', n_paths=n_paths, seconds=t)
             for n, spent in cost.items() for k, t in spent.items()]
    return rows + [row('COST', meta, unit='RUN_TOTAL', seconds=time.perf_counter() - started)]


def parser():
    p = argparse.ArgumentParser(description='L4-G3 predictable preconditioning screen (synthetic Gaussian only)')
    p.add_argument('--output', required=True, help='new aggregate CSV for both policies, written through the FAIR export')
    p.add_argument('--namespace', default=NAMESPACE, help='use another namespace for smoke runs to keep the default fresh')
    p.add_argument('--fit-id', type=int, default=0)
    p.add_argument('--oracle', action='store_true', help='add the privileged nuisance-undo diagnostic')
    for k, v in G.COUNTS.items():
        p.add_argument(f'--{k}', type=int, default=v, help=f'{k} count (default {v}; alt is bases shared by both cells)')
    return p


def main(argv=None, saver=None):
    a = parser().parse_args(argv)
    counts = {k: getattr(a, k) for k in G.COUNTS}
    try:
        low = [k for k in counts if counts[k] < MINIMUM[k]]
        if low:
            raise R.Refusal(f'counts below the minimum {MINIMUM}: {low}')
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
    saver(a.output, run(counts, a.namespace, a.fit_id, a.oracle))
    return 0


if __name__ == '__main__':
    sys.exit(main())
