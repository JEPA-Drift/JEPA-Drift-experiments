"""L4-G1: conditional geometry screen on the audited C10d-R Gaussian substrate (synthetic only).

Population axis 0 is given as structural metadata, never estimated. Under isotropy the leading axis of the historical
full FIT PCA is arbitrary, so removing it can project out part of an alternative. Every arm is z = (x - centre) @ w in
20 columns; column 0 is kept outside the 19-axis bank, except in the ALL20 diagnostic (different scope, 190 pairs).
Supports, signs and onset never reach fit_arms or score. COMMON_NOMINAL_ONLY: arms share a nominal level, not a
verified attained risk, so every reading here is a screen.
"""
import argparse
import hashlib
import itertools
import os
import sys
import time
from typing import NamedTuple, Optional

import numpy as np

from experiments import audit_angular_kernel as K
from experiments import audit_c10dr_detectors as D
from experiments import audit_c10dr_run as R
from experiments import audit_c10dr_sim as S


SCHEMA, NAMESPACE, SOURCE = 'l4-g1-v1', 'l4-conditional-20261224T184815Z-g1', 'GAUSSIAN'
LABEL, HIST, ALL20 = 'COMMON_NOMINAL_ONLY', 'HIST_FULL_PCA_DROP_FIRST', 'FIT_DIAGONAL_ALL20'
CELLS = (('ONE', .3), ('ONE', .6), ('EIGHT', .6))
POLICIES = dict(clean=('CLEAN',), composite=S.STRATA, geometry=())
BRANCH = dict(clean='CLEAN_ONLY', composite='MAX_OVER_CLEAN_AND_SCALE', geometry='NONE')
COUNTS = dict(fit=600, cal=128, hold=256, alt=64)
MINIMUM = dict(fit=S.WIDTH + 1, cal=20, hold=2, alt=2)
SHIFTS = np.array(R.FALLBACK)
BASELINE = 'PRODUCT_ROLL32_MAX'
PROCS = (*D.PROCEDURES, BASELINE)
AXIS0_PAIRS = tuple((0, j) for j in range(1, S.WIDTH))
ALL_PAIRS = tuple(itertools.combinations(range(S.WIDTH), 2))
CHUNK, KL_TOL = 8, 1e-9
CLOCK = dict(first_day=K.FIRST_DAY, onset_day=K.ONSET_DAY, last_useful_day=K.ONSET_DAY + K.HORIZON - 1, last_day=S.DAYS)
FIELDS = (
    'table', 'schema', 'source', 'namespace', 'fit_id', 'policy', 'calibration', 'label', *CLOCK, 'arm', 'scope',
    'n_pairs', 'family', 'amplitude', 'pair_rho', 'stratum', 'procedure', 'unit', 'n_fit', 'n_cal', 'n_base', 'n_paths',
    'n_support', 'threshold', 'stratum_cutoff', 'nominal_bound', 'binding', 'n_alarm', 'risk', 'risk_lo90', 'risk_hi90',
    'n_useful', 'recall', 'recall_lo95', 'recall_hi95', 'useful_delay', 'capped_loss', 'loss_lo95', 'loss_hi95',
    'n_prealarm', 'n_late', 'n_miss', 'loss_minus_hist', 'loss_minus_hist_lo95', 'loss_minus_hist_hi95',
    'recall_minus_hist', 'metric', 'mean', 'q10', 'median', 'q90', 'min', 'max', 'seconds', 'item', 'value')


class Arm(NamedTuple):
    """Realized affine map and FIT-only score moments; axis0 holds angular moments of pairs (0, j) for ALL20 only."""

    name: str
    scope: str
    centre: np.ndarray
    w: np.ndarray
    pairs: tuple
    angular: D.Standardizer
    product: tuple
    axis0: Optional[tuple]

    @property
    def first(self):
        """First retained column."""
        return 1 if self.axis0 is None else 0


def _moments(values):
    return values.mean(0), values.std(0, ddof=1)


def fit_arms(fit):
    """All arms from FIT rows only; the historical arm comes first because it is the paired reference."""
    g = S.fit_geometry(fit)
    cov = np.cov(fit, rowvar=False)
    diag = np.diag(1 / np.sqrt(np.diag(cov)))
    values, vectors = np.linalg.eigh(cov[1:, 1:])
    pca = vectors[:, ::-1] / np.sqrt(values[::-1])
    zca = (vectors / np.sqrt(values)) @ vectors.T

    def embed(block):
        w = diag.copy()
        w[1:, 1:] = block
        return w

    def arm(name, scope, centre, w, all20=False):
        z = (fit - centre) @ w
        pairs = ALL_PAIRS if all20 else D.PAIRS
        i, j = np.asarray(pairs).T
        axis0 = _moments(K.angular_pair(z[:, :1], z[:, 1:]).value) if all20 else None
        return Arm(name, scope, centre, w, pairs, D.fit_standardizer(z), _moments(z[:, i] * z[:, j]), axis0)

    residual = 'RESIDUAL19_GIVEN_AXIS0'
    return (arm(HIST, 'FULL20_PCA_DROP_ARBITRARY_LEADING_AXIS', g.centre, g.basis / np.sqrt(g.values)),
            arm('FIT_DIAGONAL', residual, g.centre, diag),
            arm('FIT_RESIDUAL_ZCA', residual, g.centre, embed(zca)),
            arm('FIT_RESIDUAL_PCA', residual, g.centre, embed(pca)),
            arm('POPULATION_IDENTITY', 'RESIDUAL19_POPULATION_DIAGNOSTIC', np.zeros(S.WIDTH), np.eye(S.WIDTH)),
            arm(ALL20, 'ALL20_DIFFERENT_SCOPE_AND_MULTIPLICITY', g.centre, diag, True))


def geometry(arm, target):
    """Clean Gaussian geometry of target versus I under the realized map; energies sum both triangles."""
    s0, s1 = (.5 * (m + m.T) for m in (arm.w.T @ arm.w, arm.w.T @ target @ arm.w))
    keep = slice(arm.first, None)
    r0, r1 = s0[keep, keep], s1[keep, keep]
    population = K.gaussian_covariance_kl(target, np.eye(S.WIDTH))
    full = K.gaussian_covariance_kl(s1, s0)
    retained = K.gaussian_covariance_kl(r1, r0)
    tol = KL_TOL * max(1., population)
    if abs(full - population) > tol:
        raise FloatingPointError(f'{arm.name}: invertible map changed the KL from {population!r} to {full!r}')
    if retained > full + tol:
        raise FloatingPointError(f'{arm.name}: retained KL {retained!r} exceeds full KL {full!r}')
    change = r1 - r0
    diagonal = np.diag(change)
    off = change - np.diag(diagonal)
    return dict(kl_full_nats=full, kl_retained_nats=retained, kl_fraction_projected_out=max(0., 1 - retained / full),
                max_abs_offdiag_change=float(np.abs(off).max()), offdiag_change_energy=float((off ** 2).sum()),
                diag_change_energy=float((diagonal ** 2).sum()),
                energy_fraction_projected_out=float(1 - (change ** 2).sum() / ((s1 - s0) ** 2).sum()),
                condition_map=float(np.linalg.cond(arm.w)), condition_retained_null=float(np.linalg.cond(r0)),
                condition_retained_alt=float(np.linalg.cond(r1)))


def product_window(z, arm):
    """Daily max |standardized trailing 32-day window| of FIT-centred pair products; evidence starts on day 65."""
    i, j = np.asarray(arm.pairs).T
    y = z[:, D.FIRST_INDEX:]
    csum = np.cumsum((y[:, :, i] * y[:, :, j] - arm.product[0]) / arm.product[1], axis=1)
    window = csum.copy()
    window[:, D.ROLL:] -= csum[:, :-D.ROLL]
    count = np.minimum(np.arange(1, y.shape[1] + 1), D.ROLL)[None, :, None]
    out = np.full(z.shape[:2], -np.inf)
    out[:, D.FIRST_INDEX:] = (np.abs(window) / np.sqrt(count)).max(axis=2)
    return out


def score(arm, paths):
    """{procedure: (base, 375)} causal daily scores from population paths and the FIT-only arm; -inf before day 65."""
    parts = []
    for lo in range(0, len(paths), CHUNK):
        z = (paths[lo:lo + CHUNK] - arm.centre) @ arm.w
        part = D.bank_maxima(z, arm.angular, SHIFTS)
        if arm.axis0 is not None:
            a = D.angular_values(z, AXIS0_PAIRS)[:, D.FIRST_INDEX:]
            blocks = D._block_maxima(a, (a - arm.axis0[0]) / arm.axis0[1], SHIFTS)
            for name, block in zip(D.PROCEDURES, blocks):
                view = part[name][:, D.FIRST_INDEX:]
                np.maximum(view, block, out=view)
        part[BASELINE] = product_window(z, arm)
        parts.append(part)
    return {p: np.concatenate([part[p] for part in parts]) for p in PROCS}


def calibrate(null):
    """CAL path-max cutoff for strict exceedance: the audited composite over both strata, or its single CLEAN boundary."""
    if set(null) == set(S.STRATA):
        return D.calibrate_composite(null, R.ALPHA)
    (stratum, scores), = null.items()
    boundary, size = D.rank_boundary(scores[:, D.FIRST_INDEX:].max(axis=1), R.ALPHA)
    return dict(threshold=boundary, boundaries={stratum: boundary}, rank_bounds={stratum: size}, binding=(stratum,))


def row(table, meta, **kw):
    d = dict(meta, table=table, **kw)
    if set(d) - set(FIELDS):
        raise ValueError(f'unknown fields {sorted(set(d) - set(FIELDS))}')
    return {f: d.get(f) for f in FIELDS}


def geometry_rows(arms, meta, supports):
    """Base-level distributions (signs averaged within base); min and max cover every base x sign realization."""
    rows = []
    for arm in arms:
        for family, amp in CELLS:
            sups = supports[family]
            cells = [[geometry(arm, S.covariance_target(sup, s * amp)) for s in R.SIGNS] for sup in sups]
            for metric in cells[0][0]:
                v = np.array([[c[metric] for c in pair] for pair in cells])
                base = v.mean(axis=1)
                q10, median, q90 = np.quantile(base, (.1, .5, .9))
                rows.append(row(
                    'GEOMETRY', meta, arm=arm.name, scope=arm.scope, n_pairs=len(arm.pairs), family=family, amplitude=amp,
                    pair_rho=pair_rho(sups[0], amp), stratum='CLEAN', unit='BASE_SIGN_MEAN;MINMAX_BASE_X_SIGN',
                    n_base=len(v), n_paths=v.size, n_support=len(set(sups)), metric=metric, mean=float(base.mean()),
                    q10=float(q10), median=float(median), q90=float(q90), min=float(v.min()), max=float(v.max())))
    return rows


def pair_rho(sup, amp):
    """Realized per-pair |rho|; EIGHT is smaller than its amplitude label because joint KL is matched to ONE."""
    return abs(float(S.covariance_target(sup, amp)[sup[0]]))


def design_rows(meta, policy, counts, ranges):
    items = dict(
        counts=counts, default_counts=counts == COUNTS, strata=POLICIES[policy], alpha=R.ALPHA,
        structural_axis='population axis 0 is given as structural metadata; supports are uniform on axes 1..19',
        historical_axis='leading axis of the full FIT PCA is arbitrary under isotropy',
        alt_ranges={f: [r.start, r.stop] for f, r in ranges.items()},
        pairing='bases shared across arms, policies, signs, strata and ONE amplitudes; families use disjoint bases',
        amplitude='sparse one-pair rho; EIGHT/.6 has the joint Gaussian KL of ONE/.6',
        geometry_scope='CLEAN population covariance; energies are squared covariance change in arm coordinates',
        fixed_grids=dict(mean_shift=SHIFTS, angular_and_sign_rho=D.LR_RHOS, window_days=D.ROLL),
        endpoints='strict score > threshold; risk days 65..375, useful days 126..250, loss capped at 125 days',
        intervals='percentile bootstrap over bases, risk 90%, recall and loss 95%, conditional on this one FIT and CAL')
    return [row('DESIGN', meta, item=k, value=R.canon(v)) for k, v in items.items()]


def run(policy, counts, namespace=NAMESPACE, fit_id=0):
    """Aggregate rows for one policy; the same namespace and counts give paired bases across policies."""
    started, strata = time.perf_counter(), POLICIES[policy]
    draws = R.Draws(namespace, SOURCE, fit_id)
    arms = fit_arms(draws.path('FIT', 0, counts['fit']))
    meta = dict(schema=SCHEMA, source=SOURCE, namespace=namespace, fit_id=fit_id, policy=policy.upper(),
                calibration=BRANCH[policy], label=LABEL, n_fit=counts['fit'], **CLOCK)
    n = counts['alt']
    ranges = {f: range(k * n, (k + 1) * n) for k, f in enumerate(S.SUPPORTS)}
    supports = {f: [draws.support('ALT', b, f) for b in r] for f, r in ranges.items()}
    rows = design_rows(meta, policy, counts, ranges) + geometry_rows(arms, meta, supports)
    if not strata:
        return rows + [row('COST', meta, unit='RUN_TOTAL', seconds=time.perf_counter() - started)]

    def stack(paths, stratum):
        return np.stack([S.apply_nuisance(x, stratum) for x in paths])

    null, alt = {}, {}
    for role in ('CAL', 'HOLD'):
        raw = [draws.path(role, b) for b in range(counts[role.lower()])]
        null.update({(role, st): stack(raw, st) for st in strata})
    alt_raw = {f: [draws.path('ALT', b) for b in r] for f, r in ranges.items()}
    for (family, amp), s in itertools.product(CELLS, R.SIGNS):
        x = [S.intervene_covariance(p, sup, s * amp) for p, sup in zip(alt_raw[family], supports[family])]
        alt.update({(family, amp, s, st): stack(x, st) for st in strata})

    seed = int.from_bytes(hashlib.sha256(f'{namespace}|{fit_id}|uncertainty'.encode()).digest()[:8], 'little')

    def boot(left, level, right=None):
        left = left.astype(float)
        right = np.zeros_like(left) if right is None else right.astype(float)
        return D.paired_bootstrap(left, right, np.random.default_rng(seed), level)

    reference = {}
    for arm in arms:
        t0 = time.perf_counter()
        m = dict(meta, arm=arm.name, scope=arm.scope, n_pairs=len(arm.pairs), n_cal=counts['cal'])
        cal, hold = ({st: score(arm, null[role, st]) for st in strata} for role in ('CAL', 'HOLD'))
        cuts = {p: calibrate({st: cal[st][p] for st in strata}) for p in PROCS}

        def cut_fields(p, st):
            c = cuts[p]
            return dict(stratum=st, procedure=p, threshold=float(c['threshold']), stratum_cutoff=float(c['boundaries'][st]),
                        nominal_bound=float(c['rank_bounds'][st]), binding=','.join(c['binding']))

        for p, st in itertools.product(PROCS, strata):
            alarm = D.alarm_outcomes(hold[st][p], float(cuts[p]['threshold']))['alarm']
            b = boot(alarm, D.RISK_LEVEL)
            rows.append(row('RISK', m, **cut_fields(p, st), unit='HOLD_BASE', n_base=len(alarm), n_paths=len(alarm),
                            n_alarm=int(alarm.sum()), risk=b['effect'], risk_lo90=b['lo'], risk_hi90=b['hi']))
        rows.append(row('COST', m, unit='CAL_AND_HOLD', n_paths=(counts['cal'] + counts['hold']) * len(strata),
                        seconds=time.perf_counter() - t0))
        for family, amp in CELLS:
            t0 = time.perf_counter()
            cell = dict(m, family=family, amplitude=amp, pair_rho=pair_rho(supports[family][0], amp))
            for st in strata:
                scores = {s: score(arm, alt[family, amp, s, st]) for s in R.SIGNS}
                for p in PROCS:
                    o = R.outcomes({s: scores[s][p] for s in R.SIGNS},
                                   dict.fromkeys(R.SIGNS, float(cuts[p]['threshold'])))
                    loss, useful = o['loss'], o['useful']
                    n_useful, delay = D.conditional_delay(o)
                    lb, rb, paired = boot(loss, D.EFFECT_LEVEL), boot(useful, D.EFFECT_LEVEL), {}
                    key = (family, amp, st, p)
                    if arm.name == HIST:
                        reference[key] = loss, useful
                    else:
                        d = boot(loss, D.EFFECT_LEVEL, reference[key][0])
                        paired = dict(loss_minus_hist=d['effect'], loss_minus_hist_lo95=d['lo'],
                                      loss_minus_hist_hi95=d['hi'],
                                      recall_minus_hist=float(useful.mean() - reference[key][1].mean()))
                    rows.append(row(
                        'ALT', cell, **cut_fields(p, st), **paired, unit='BASE_X_SIGN', n_base=len(loss),
                        n_paths=loss.size, n_support=len(set(supports[family])), n_useful=n_useful, recall=rb['effect'],
                        recall_lo95=rb['lo'], recall_hi95=rb['hi'], useful_delay=delay, capped_loss=lb['effect'],
                        loss_lo95=lb['lo'], loss_hi95=lb['hi'], n_prealarm=int(o['prealarm'].sum()),
                        n_late=int(o['late'].sum()), n_miss=int(o['no_alarm'].sum())))
            rows.append(row('COST', cell, unit='ALT', n_paths=n * len(R.SIGNS) * len(strata),
                            seconds=time.perf_counter() - t0))
    return rows + [row('COST', meta, unit='RUN_TOTAL', seconds=time.perf_counter() - started)]


def parser():
    p = argparse.ArgumentParser(description='L4-G1 conditional geometry screen (synthetic Gaussian only)')
    p.add_argument('--policy', choices=tuple(POLICIES), default='clean')
    p.add_argument('--output', required=True, help='new aggregate CSV written through the repository FAIR export')
    p.add_argument('--namespace', default=NAMESPACE, help='use another namespace for smoke runs to keep the default fresh')
    p.add_argument('--fit-id', type=int, default=0)
    for k, v in COUNTS.items():
        p.add_argument(f'--{k}', type=int, default=v, help=f'{k} count (default {v}; alt is bases per family)')
    return p


def main(argv=None, saver=None):
    a = parser().parse_args(argv)
    counts = {k: getattr(a, k) for k in COUNTS}
    try:
        low = [k for k in COUNTS if counts[k] < MINIMUM[k]]
        if low:
            raise R.Refusal(f'counts below the minimum {MINIMUM}: {low}')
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
