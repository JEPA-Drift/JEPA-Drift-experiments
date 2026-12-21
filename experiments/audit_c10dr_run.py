"""C10d-R L4-2C runner (synthetic sources only; no loaders, network or figures).

dev      reads FIT and DEV only and seals shifts, grid, the clean ONE/.3 contrast and its decision into --selection.
pilot    consumes that frozen grid, even if negative, on independent CAL/HOLD/ALT bases per cell in both geometries.
evaluate refuses absent, ineligible, tampered, source-mismatched selections and reused DEV/pilot namespaces, then runs
         only the frozen cell and its two deployed arms on fresh cohorts. DEV decisions never enter empirical reports.
Tables go through the repository save_fair_csv(df, path) via a lazy adapter; this code-only snapshot lacks it.
Gaussian KL under GARCH-t7 is a proxy only; no true GARCH KL or exact GARCH LR is claimed.
"""
import argparse
import hashlib
import json
import os
import sys
import time

import numpy as np

from experiments import audit_angular_kernel as K
from experiments import audit_c10dr_detectors as D
from experiments import audit_c10dr_sim as S

SCHEMA = 'c10dr-l4-2c-v1'
PHASES = ('dev', 'pilot', 'evaluate')
SIGNS, ALPHA, ALERT, FALLBACK = (-1, 1), .05, .07, (-.25, .25)
TEST, REF = 'ANGULAR_LR_CUSUM', 'ANGULAR_ROLL32'
ORACLE_ACCESS = 'ORACLE_PRIVILEGED_SUPPORT_SIGN_SHARED_BASES'
GEOMS = ('FIT_ESTIMATED', 'KNOWN')
CELLS = tuple((f, a) for f in S.SUPPORTS for a in D.SPARSE_RHOS)
CLOCK = dict(days=S.DAYS, first_day=K.FIRST_DAY, onset_day=K.ONSET_DAY, last_useful_day=K.ONSET_DAY + K.HORIZON - 1,
             cap=K.HORIZON, inclusive=True)
DEFAULTS = dict(dev=dict(fit=600, dev=128), pilot=dict(fit=600, cal=256, hold=512, alt=128),
                evaluate=dict(fit=600, cal=1024, hold=2048, alt=256))
COUNT_KEYS = ('fit', 'dev', 'cal', 'hold', 'alt')
COMMON = ('source', 'fit_id', 'namespace', 'phase', 'geometry', 'family', 'amplitude', 'stratum')
EXTRA = dict(
    RISK=('procedure', 'sign', 'access', 'n_cal', 'n_hold', 'threshold', 'stratum_boundary', 'nominal_risk', 'binding',
          'attained_risk', 'risk_lo90', 'risk_hi90', 'flag'),
    OUTCOMES=('procedure', 'n_base', 'n_paths', 'recall', 'recall_lo95', 'recall_hi95', 'conditional_delay', 'n_useful',
              'capped_loss', 'loss_lo95', 'loss_hi95', 'n_prealarm', 'n_late', 'n_miss'),
    PAIRED=('contrast', 'metric', 'n_base', 'effect', 'lo', 'hi', 'level', 'label'),
    COST=('bank_paths', 'oracle_paths', 'seconds'),
    DESIGN=('item', 'value'))
COLUMNS = {t: COMMON + e for t, e in EXTRA.items()}
FIELDS = ('table',) + COMMON + tuple(dict.fromkeys(c for e in EXTRA.values() for c in e))
LOCAL = ('source', 'fit_id', 'namespace', 'phase', 'geometry', 'role', 'family', 'amplitude', 'base', 'sign', 'support',
         'stratum', 'procedure', 'first_hit_day')
SELECTION_KEYS = ('schema', 'phase', 'source', 'fit_id', 'namespace', 'geometry', 'access', 'clock', 'counts', 'ranges',
                  'generator_law', 'cell', 'shifts', 'grid', 'report', 'risk_flags', 'effects', 'decision',
                  'training_initiated')
RULE = ('d_cell = max(0, median over grid bases and both signs of [max over the 171 scorer-frame pairs of '
        '|mean z on days >= 126| for the intervened path minus the same for the untouched path]); '
        'candidates are +-d for d > 0, else FALLBACK')


class Refusal(Exception):
    """A guard refused the request before any simulation draw."""


class Draws:
    """Role-logging view of the simulation draws; the only way this runner touches a random stream."""

    def __init__(self, namespace, source, fit_id):
        self.key, self.roles = (namespace, source, fit_id), set()

    def path(self, role, base, rows=S.DAYS):
        self.roles.add(role)
        return S.draw_path(*self.key, role, base, rows)

    def support(self, role, base, size):
        self.roles.add(role)
        return S.draw_support(*self.key, role, base, size)


class Run:
    """Counts, row metadata, role-logged draws and a local uncertainty Generator that never touches simulation streams."""

    def __init__(self, a, counts):
        self.counts, self.draws = counts, Draws(a.namespace, a.source, a.fit_id)
        self.meta = dict(source=a.source, fit_id=a.fit_id, namespace=a.namespace, phase=a.phase)
        seed = hashlib.sha256('|'.join(map(str, (*self.meta.values(), 'uncertainty'))).encode()).digest()
        self.rng = np.random.default_rng(int.from_bytes(seed[:8], 'little'))


def _py(o):
    if isinstance(o, (np.generic, np.ndarray)):
        return o.tolist()
    raise TypeError(type(o).__name__)


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False, default=_py)


def digest(body):
    return hashlib.sha256(canon(body).encode()).hexdigest()


def write_selection(path, body):
    """Seal body with its SHA-256 digest and write it to a new file only."""
    if set(body) != set(SELECTION_KEYS):
        raise ValueError('selection body keys differ from SELECTION_KEYS')
    with open(path, 'x') as f:
        f.write(canon(dict(body=body, digest=digest(body))))


def load_selection(path):
    if not path or not os.path.isfile(path):
        raise Refusal('selection file is absent')
    try:
        with open(path) as f:
            doc = json.load(f)
        body, seen = doc['body'], doc['digest']
    except (ValueError, KeyError, TypeError):
        raise Refusal('selection is not a sealed document') from None
    if not isinstance(body, dict) or set(body) != set(SELECTION_KEYS) or digest(body) != seen:
        raise Refusal('selection digest mismatch or schema drift (tampered)')
    return body


def ledger_read(selection):
    path = selection + '.ledger'
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [tuple(line.split('\t', 1)) for line in f.read().splitlines() if line]


def gate(a, sel):
    """Refuse a selection that is not DEV-sealed, source-matched, namespace-fresh and (for evaluate) eligible."""
    if sel['schema'] != SCHEMA or sel['phase'] != 'dev':
        raise Refusal('selection is not a DEV selection of this schema')
    if sel['source'] != a.source:
        raise Refusal('selection source differs from --source')
    if a.namespace in {sel['namespace']} | {ns for _, ns in ledger_read(a.selection)}:
        raise Refusal('namespace was already used by DEV or a prior empirical run')
    cell = sel['cell']
    if a.phase == 'evaluate':
        if sel['decision'].get('eligible') is not True or sel['source'] != 'GAUSSIAN':
            raise Refusal('selection is ineligible for fresh evaluation (Gaussian FIT_ESTIMATED primary gate only)')
        if ((cell['family'], cell['amplitude']) not in CELLS or sorted(cell['arms']) != sorted((TEST, REF))
                or cell['stratum'] not in S.STRATA or not set(GEOMS) <= set(sel['shifts'])):
            raise Refusal('selection cell is not a declared frozen cell')
    return sel


def fit_geoms(draws, rows):
    """FIT-only geometries: (Geometry, angular Standardizer) for FIT_ESTIMATED and the explicit KNOWN identity."""
    fit = draws.path('FIT', 0, rows)
    gs = (S.fit_geometry(fit), S.known_identity_geometry())
    return {n: (g, D.fit_standardizer(S.to_coordinates(fit, g))) for n, g in zip(GEOMS, gs)}


def geometry_info(geoms, rows):
    g = geoms[GEOMS[0]][0]
    return dict(names=list(GEOMS), fit_rows=rows, fit_eig_min=float(g.values.min()), fit_eig_max=float(g.values.max()),
                known='zero centre, identity basis, unit eigenvalues', oracle_frame='raw population coordinates',
                deployed_frame='geometry eigencoordinates')


def law(source):
    if source == 'GAUSSIAN':
        return 'iid N(0, I20) rows, 375 days; alternatives apply x[day>=126] @ chol(target).T before the nuisance stage'
    return (f'coordinatewise GARCH(1,1) a={S.GARCH_A} b={S.GARCH_B}, unit-variance t{S.T_DF:g}, burn {S.BURN}; same observed-path '
            'Cholesky map; Gaussian KL is a proxy only, no true GARCH KL or exact LR')


def null_make(draws, role):
    def make(base):
        raw = draws.path(role, base)
        return {st: S.apply_nuisance(raw, st) for st in S.STRATA}
    return make


def realized(x, sup):
    """Mean empirical pair correlation of the intervened rows from onset on."""
    p, (i, j) = x[K.ONSET_DAY - 1:], np.asarray(sup).T
    return float(np.mean((p[:, i] * p[:, j]).sum(0) / np.sqrt((p[:, i] ** 2).sum(0) * (p[:, j] ** 2).sum(0))))


def alt_make(draws, role, family, amp, strata, taps):
    """Both signs share one base path and support; intervention is staged before nuisance."""
    def make(base):
        raw, sup = draws.path(role, base), draws.support(role, base, family)
        out = {}
        for s in SIGNS:
            x = S.intervene_covariance(raw, sup, s * amp)
            taps[s].append(realized(x, sup))
            out.update({(s, st): S.apply_nuisance(x, st) for st in strata})
        return out
    return make


def bank_scores(make, bases, geom, shifts, chunk=16):
    """{key: {procedure: (base, 375)}} for batches of population paths mapped to geometry eigencoordinates."""
    out = {}
    for lo in range(0, len(bases), chunk):
        paths = [make(b) for b in bases[lo:lo + chunk]]
        for key in paths[0]:
            x = np.stack([S.to_coordinates(p[key], geom[0]) for p in paths])
            for proc, sc in D.bank_maxima(x, geom[1], shifts).items():
                out.setdefault(key, {}).setdefault(proc, []).append(sc)
    return {k: {p: np.concatenate(v) for p, v in d.items()} for k, d in out.items()}


def oracle_scores(draws, role, bases, family, amp, strata, alt):
    """{(sign, stratum, oracle): (base, 375)} in raw population coordinates; one score per base and sign."""
    out = {}
    for b in bases:
        raw, sup = draws.path(role, b), draws.support(role, b, family)
        for s in SIGNS:
            x = S.intervene_covariance(raw, sup, s * amp) if alt else raw
            for st in strata:
                sc = D.oracle_support_scores(S.apply_nuisance(x, st)[None], sup, s * amp)
                for o in D.ORACLES:
                    out.setdefault((s, st, o), []).append(sc[o][0])
    return {k: np.array(v) for k, v in out.items()}


def outcomes(scores, thr):
    """First-hit outcomes stacked as (base, sign); thr maps sign to threshold."""
    per = [D.alarm_outcomes(scores[s], thr[s]) for s in SIGNS]
    return {k: np.stack([o[k] for o in per], 1) for k in per[0]}


def grid_shifts(draws, geom, bases):
    """Positive working mean-shift magnitudes from DEV alternatives in the scorer frame; no population axis labels used."""
    g, (mean, sd) = geom
    i, j = np.asarray(D.PAIRS).T

    def stat(x):
        c = S.to_coordinates(x, g)
        z = (K.angular_pair(c[:, i], c[:, j]).value - mean) / sd
        return float(np.abs(z[K.ONSET_DAY - 1:].mean(0)).max())

    mags = {}
    for fam, amp in CELLS:
        diffs = []
        for b in bases:
            raw, sup = draws.path('DEV', b), draws.support('DEV', b, fam)
            base = stat(raw)
            diffs += [stat(S.intervene_covariance(raw, sup, s * amp)) - base for s in SIGNS]
        mags[f'{fam}/{amp}'] = max(0., float(np.median(diffs)))
    d = sorted({v for v in mags.values() if v > 0})
    shifts = sorted({-v for v in d} | set(d)) if d else list(FALLBACK)
    return shifts, dict(magnitudes=mags, rule=RULE, fallback=not d)


def row(table, meta, **kw):
    d = {**meta, **kw}
    if set(d) != set(COLUMNS[table]):
        raise ValueError(f'{table} row keys differ from the schema')
    return dict(table=table, **d)


def design(meta, item, value):
    return row('DESIGN', meta, item=item, value=canon(value))


def cov_proxy(source, sup, amp, taps):
    """Declared and Cholesky-induced Gaussian covariance proxy; finite-sample pair correlations are labelled separately."""
    target, lower = S.covariance_target(sup, amp), S.intervention_map(sup, amp)
    induced, garch = lower @ lower.T, source != 'GAUSSIAN'
    return dict(declared_kl=S.target_kl(sup, amp), induced_kl=K.gaussian_covariance_kl(induced, np.eye(S.WIDTH)),
                induced_max_abs_err=float(np.abs(induced - target).max()), declared_pair_rho=abs(float(target[sup[0]])),
                kl_label='GAUSSIAN_PROXY_ONLY_NOT_GARCH_KL' if garch else 'GAUSSIAN_JOINT_KL',
                finite_sample_label='GARCH_FINITE_SAMPLE_PAIR_CORR_SUMMARY' if garch else 'GAUSSIAN_FINITE_SAMPLE_PAIR_CORR',
                finite_sample_pair_corr={str(s): float(np.mean(taps[s])) for s in SIGNS})


def run_cell(run, gname, geom, shifts, family, amp, roles, ranges, strata, arms, oracle):
    """One geometry x (family, amplitude) cell: CAL thresholds, HOLD risk and paired ALT outcomes, as table and local rows."""
    t0, rng, draws = time.perf_counter(), run.rng, run.draws
    (cal_r, hold_r, alt_r), (cal_b, hold_b, alt_b) = roles, ranges
    m = dict(run.meta, geometry=gname, family=family, amplitude=amp, stratum='')
    cal = bank_scores(null_make(draws, cal_r), cal_b, geom, shifts)
    hold = bank_scores(null_make(draws, hold_r), hold_b, geom, shifts)
    taps = {s: [] for s in SIGNS}
    alt = bank_scores(alt_make(draws, alt_r, family, amp, strata, taps), alt_b, geom, shifts)
    sup = {b: draws.support(alt_r, b, family) for b in alt_b}
    thr = {p: D.calibrate_composite({st: cal[st][p] for st in S.STRATA}) for p in arms}
    rows, local, res, risks, orisk, summary, othr = [], [], {}, {}, {}, {}, {}

    def lrow(role, base, sign, support, st, proc, day):
        local.append(dict(run.meta, geometry=gname, role=role, family=family, amplitude=amp, base=base, sign=sign,
                          support=support, stratum=st, procedure=proc, first_hit_day=int(day)))

    def prow(st, contrast, metric, b, label=''):
        rows.append(row('PAIRED', m, stratum=st, contrast=contrast, metric=metric, n_base=b['n_bases'], effect=b['effect'],
                        lo=b['lo'], hi=b['hi'], level=b['level'], label=label))

    def risk_row(st, proc, sign, access, t, a):
        b = D.paired_bootstrap(a, np.zeros_like(a), rng, D.RISK_LEVEL)
        rows.append(row('RISK', m, stratum=st, procedure=proc, sign=sign, access=access, n_cal=len(cal_b),
                        n_hold=len(a), threshold=t['threshold'], stratum_boundary=t['boundaries'][st],
                        nominal_risk=t['rank_bounds'][st], binding=','.join(t['binding']),
                        attained_risk=float(a.mean()), risk_lo90=b['lo'], risk_hi90=b['hi'],
                        flag='RISK_ALERT' if a.mean() > ALERT else 'OK'))

    for p in arms:
        for st in S.STRATA:
            o = D.alarm_outcomes(hold[st][p], thr[p]['threshold'])
            a = o['alarm'].astype(float)
            risks[p, st] = a
            risk_row(st, p, None, 'DEPLOYED_BLINDED', thr[p], a)
            for i, base in enumerate(hold_b):
                lrow(hold_r, base, '', '', st, p, o['alarm_day'][i])
    for p in arms:
        for st in strata:
            res[p, st] = outcomes({s: alt[s, st][p] for s in SIGNS}, {s: thr[p]['threshold'] for s in SIGNS})
    if oracle:
        null = oracle_scores(draws, cal_r, cal_b, family, amp, S.STRATA, False)
        oalt = oracle_scores(draws, alt_r, alt_b, family, amp, strata, True)
        for name in D.ORACLES:
            for s in SIGNS:
                othr[name, s] = D.calibrate_composite({st: null[s, st, name] for st in S.STRATA})
            for st in strata:
                res[name, st] = outcomes({s: oalt[s, st, name] for s in SIGNS},
                                         {s: othr[name, s]['threshold'] for s in SIGNS})
        ohold = oracle_scores(draws, hold_r, hold_b, family, amp, S.STRATA, False)
        osup = {b: ';'.join(f'{u}-{v}' for u, v in draws.support(hold_r, b, family)) for b in hold_b}
        for name in D.ORACLES:
            for s in SIGNS:
                for st in S.STRATA:
                    o = D.alarm_outcomes(ohold[s, st, name], othr[name, s]['threshold'])
                    orisk[name, s, st] = o['alarm'].astype(float)
                    risk_row(st, name, s, ORACLE_ACCESS, othr[name, s], orisk[name, s, st])
                    for i, base in enumerate(hold_b):
                        lrow(hold_r, base, s, osup[base], st, name, o['alarm_day'][i])
    for (arm, st), o in res.items():
        useful, loss = o['useful'].astype(float), o['loss'].astype(float)
        r, l = (D.paired_bootstrap(v, np.zeros_like(v), rng, D.EFFECT_LEVEL) for v in (useful, loss))
        n_use, delay = D.conditional_delay(o)
        summary[arm, st] = dict(loss=float(loss.mean()), recall=float(useful.mean()))
        rows.append(row('OUTCOMES', m, stratum=st, procedure=arm, n_base=len(useful), n_paths=useful.size,
                        recall=r['effect'], recall_lo95=r['lo'], recall_hi95=r['hi'], conditional_delay=delay,
                        n_useful=n_use, capped_loss=l['effect'], loss_lo95=l['lo'], loss_hi95=l['hi'],
                        n_prealarm=int(o['prealarm'].sum()), n_late=int(o['late'].sum()), n_miss=int(o['no_alarm'].sum())))
        for i, base in enumerate(alt_b):
            for k, s in enumerate(SIGNS):
                lrow(alt_r, base, s, ';'.join(f'{u}-{v}' for u, v in sup[base]), st, arm, o['alarm_day'][i, k])
    pairs = [(p, REF) for p in arms if p != REF and REF in arms]
    for p, q in pairs:
        bs = {st: D.paired_bootstrap(risks[p, st], risks[q, st], rng, D.RISK_LEVEL) for st in S.STRATA}
        label = ('' if run.meta['phase'] == 'evaluate' else 'INFORMATIONAL_') + (
            'AT_ATTAINED_COMPARABLE_RISK' if all(-.01 <= b['lo'] and b['hi'] <= .01 for b in bs.values())
            else 'COMMON_NOMINAL_ONLY')
        for st, b in bs.items():
            prow(st, f'{p}-{q}', 'HOLD_RISK', b, label)
        for st in strata:
            for metric, key in (('CAPPED_LOSS', 'loss'), ('RECALL', 'useful')):
                prow(st, f'{p}-{q}', metric, D.paired_bootstrap(
                    res[p, st][key].astype(float), res[q, st][key].astype(float), rng, D.EFFECT_LEVEL))
    for st in (strata if oracle else ()):
        for name in D.ORACLES:
            prow(st, f'{TEST}-{name}', 'ORACLE_HEADROOM_LOSS', D.paired_bootstrap(
                res[TEST, st]['loss'].astype(float), res[name, st]['loss'].astype(float), rng, D.EFFECT_LEVEL))
    if oracle and REF in arms:
        for name in D.ORACLES:
            for st in S.STRATA:
                left = np.stack([orisk[name, s, st] for s in SIGNS], 1)
                prow(st, f'{name}-{REF}', 'HOLD_RISK', D.paired_bootstrap(
                    left, np.repeat(risks[REF, st][:, None], len(SIGNS), 1), rng, D.RISK_LEVEL),
                    'INFORMATIONAL_ORACLE_SIGNS_POOLED_WITHIN_BASE')
    span = {n: [rg.start, rg.stop] for n, rg in zip(('cal', 'hold', 'alt'), ranges)}
    othr_info = {f'{n}/{s}': dict(threshold=t['threshold'], binding=t['binding'], boundaries=t['boundaries'])
                 for (n, s), t in othr.items()}
    for item, value in (('roles_ranges', dict(roles=list(roles), **span)),
                        ('covariance_proxy', cov_proxy(run.meta['source'], sup[alt_b[0]], amp, taps)),
                        ('oracle_thresholds', othr_info), ('shifts', shifts), ('primary_geometry', gname == GEOMS[0])):
        rows.append(design(m, item, value))
    n_oracle = ((len(cal_b) + len(hold_b)) * len(S.STRATA) + len(alt_b) * len(strata)) * len(SIGNS) if oracle else 0
    rows.append(row('COST', m, bank_paths=(len(cal_b) + len(hold_b)) * len(S.STRATA) + len(alt_b) * len(SIGNS) * len(strata),
                    oracle_paths=n_oracle, seconds=time.perf_counter() - t0))
    return dict(rows=rows, local=local, summary=summary)


def dev_effects(summary):
    """Clean ONE/.3 contrast LR-CUSUM minus ROLL32 on capped loss and recall. Headroom and the recall band use the one
    best deployed procedure by capped loss; raw-oracle recall and loss are reported explicitly."""
    g = lambda arm, key: summary[arm, 'CLEAN'][key]
    dl, dr = g(TEST, 'loss') - g(REF, 'loss'), g(TEST, 'recall') - g(REF, 'recall')
    best = min(D.PROCEDURES, key=lambda p: (g(p, 'loss'), -g(p, 'recall')))
    head = g(best, 'loss') - min(g(o, 'loss') for o in D.ORACLES)
    recall = g(best, 'recall')
    return dict(loss_diff=dl, recall_diff=dr, useful_effect=bool(dl <= 0 and (dl <= -5 or dr >= .10 - 1e-12)),
                oracle_headroom=head, headroom_ge_5=bool(head >= 5), best_deployed_procedure=best,
                best_deployed_loss=g(best, 'loss'), best_deployed_recall=recall,
                oracle_recall={o: g(o, 'recall') for o in D.ORACLES}, oracle_loss={o: g(o, 'loss') for o in D.ORACLES},
                best_recall_in_band=bool(.2 <= recall <= .8),
                oracle_useful=bool(head >= 5 and .2 <= recall <= .8))


def run_dev(run):
    """DEV decision from FIT and DEV draws only, on disjoint grid, null (calibration | risk halves) and alternative ranges."""
    c = run.counts
    n = c['dev']
    h = n // 2
    grid_b, null_b, alt_b = (range(k * n, (k + 1) * n) for k in range(3))
    geoms = fit_geoms(run.draws, c['fit'])
    shifts, grid, report, effects = {}, {}, {}, {}
    for gname, geom in geoms.items():
        shifts[gname], grid[gname] = grid_shifts(run.draws, geom, grid_b)
        r = run_cell(run, gname, geom, shifts[gname], 'ONE', .3, ('DEV',) * 3, (null_b[:h], null_b[h:], alt_b),
                     ('CLEAN',), D.PROCEDURES, True)
        effects[gname] = dev_effects(r['summary'])
        report[gname] = [x for x in r['rows'] if x['table'] in ('RISK', 'OUTCOMES', 'PAIRED')]
    if run.draws.roles - {'FIT', 'DEV'}:
        raise Refusal('DEV touched a role other than FIT and DEV')
    prim = effects[GEOMS[0]]
    flags = [dict(geometry=x['geometry'], procedure=x['procedure'], sign=x['sign'], access=x['access'],
                  stratum=x['stratum'], attained_risk=x['attained_risk'])
             for rep in report.values() for x in rep if x['table'] == 'RISK' and x['flag'] == 'RISK_ALERT']
    gaussian = run.meta['source'] == 'GAUSSIAN'
    reason = ('GARCH DEV freezes shifts and reports diagnostics only: ineligible for fresh evaluation' if not gaussian
              else 'primary FIT_ESTIMATED contrast shows a useful effect' if prim['useful_effect']
              else 'primary FIT_ESTIMATED contrast shows no useful effect: fresh reevaluation ineligible')
    return dict(
        schema=SCHEMA, phase='dev', source=run.meta['source'], fit_id=run.meta['fit_id'], namespace=run.meta['namespace'],
        geometry=geometry_info(geoms, c['fit']), access=sorted(run.draws.roles), clock=CLOCK, counts=c,
        ranges=dict(grid=[0, n], null_calibration=[n, n + h], null_risk=[n + h, 2 * n], alternative=[2 * n, 3 * n]),
        generator_law=law(run.meta['source']),
        cell=dict(family='ONE', amplitude=.3, stratum='CLEAN', arms=[TEST, REF], contrast=f'{TEST}-{REF}',
                  primary_geometry=GEOMS[0], diagnostic_geometry=GEOMS[1]),
        shifts=shifts, grid=grid, report=report, risk_flags=flags, effects=effects,
        decision=dict(eligible=bool(gaussian and prim['useful_effect']), reason=reason,
                      criterion='Gaussian FIT_ESTIMATED primary contrast only: capped loss <= -5 days, or '
                                'recall >= +.10 with no increased capped loss'),
        training_initiated=False)


def run_empirical(run, sel):
    """Pilot (all cells, all arms, oracles) or evaluate (frozen cell, two arms); independent bases per cell."""
    c, ev = run.counts, run.meta['phase'] == 'evaluate'
    geoms = fit_geoms(run.draws, c['fit'])
    cells = [(sel['cell']['family'], sel['cell']['amplitude'])] if ev else CELLS
    arms = tuple(sel['cell']['arms']) if ev else D.PROCEDURES
    strata = (sel['cell']['stratum'],) if ev else S.STRATA
    rows, local = [], []
    for gname, geom in geoms.items():
        for fam, amp in cells:
            k = CELLS.index((fam, amp))
            ranges = tuple(range(k * c[n], (k + 1) * c[n]) for n in ('cal', 'hold', 'alt'))
            r = run_cell(run, gname, geom, sel['shifts'][gname], fam, amp, ('CAL', 'HOLD', 'ALT'), ranges, strata, arms, not ev)
            rows += r['rows']
            local += r['local']
    m = dict(run.meta, geometry='', family='', amplitude='', stratum='')
    for item, value in (('clock', CLOCK), ('counts', c), ('access', sorted(run.draws.roles)),
                        ('geometry', geometry_info(geoms, c['fit'])), ('generator_law', law(run.meta['source'])),
                        ('selection_digest', digest(sel)), ('selection_namespace', sel['namespace']),
                        ('nominal_alpha', ALPHA), ('primary_geometry', GEOMS[0]), ('arms', list(arms)),
                        ('uncertainty', dict(risk_level=D.RISK_LEVEL, effect_level=D.EFFECT_LEVEL, rng='local seeded Generator'))):
        rows.append(design(m, item, value))
    return rows, local


def repo_saver():
    """Lazy adapter from the runner's (path, rows) calls to the repository save_fair_csv(df: DataFrame, path: Path)."""
    try:
        import pandas as pd
        from pathlib import Path
        from jepadrift.pipelines import save_fair_csv
    except ImportError:
        raise Refusal('jepadrift.pipelines.save_fair_csv is not available') from None
    return lambda path, rows: save_fair_csv(pd.DataFrame(rows), Path(path))


def resolve_counts(a):
    counts = dict(DEFAULTS[a.phase])
    for k in COUNT_KEYS:
        v = getattr(a, k)
        if v is not None:
            if k not in counts or v < 2:
                raise Refusal(f'--{k} is not a count of phase {a.phase} or is below 2')
            counts[k] = v
    return counts


def describe():
    return dict(schema=SCHEMA, phases=PHASES, sources=S.SOURCES, defaults=DEFAULTS, clock=CLOCK, strata=S.STRATA,
                cells=[f'{f}/{a}' for f, a in CELLS], geometries=GEOMS, contrast=f'{TEST}-{REF}',
                tables={t: COLUMNS[t] for t in COLUMNS}, local_columns=LOCAL, selection_keys=SELECTION_KEYS,
                rules=dict(grid=RULE, useful_effect='capped loss <= -5 days, or recall >= +.10 with no increased loss',
                           risk_alert=ALERT, comparability='paired 90% risk interval within +-.01 in both strata'))


def parser():
    p = argparse.ArgumentParser(description='C10d-R L4-2C runner (synthetic sources only)')
    p.add_argument('--describe', action='store_true', help='print the frozen design; consumes no RNG or data')
    p.add_argument('--phase', choices=PHASES)
    p.add_argument('--source', choices=S.SOURCES)
    p.add_argument('--namespace')
    p.add_argument('--fit-id', type=int)
    for flag in ('output', 'local-output', 'selection'):
        p.add_argument(f'--{flag}')
    for k in COUNT_KEYS:
        p.add_argument(f'--{k}', type=int)
    return p


def execute(a, saver):
    for k in ('phase', 'source', 'namespace', 'fit_id', 'selection'):
        if getattr(a, k) in (None, ''):
            raise Refusal(f'--{k.replace("_", "-")} is required')
    if not 0 <= a.fit_id <= S.UINT32_MAX or (a.phase == 'evaluate' and a.fit_id not in (0, 1)):
        raise Refusal('fit-id must be a uint32, and 0 or 1 for evaluate')
    counts, sel = resolve_counts(a), None
    if a.phase == 'dev':
        if a.output or a.local_output or os.path.exists(a.selection) or os.path.exists(a.selection + '.ledger'):
            raise Refusal('dev only writes a new --selection; --output and --local-output belong to pilot/evaluate')
    else:
        sel = gate(a, load_selection(a.selection))
        paths = [os.path.realpath(p) for p in (a.output, a.local_output, a.selection, a.selection + '.ledger') if p]
        if len(set(paths)) != len(paths):
            raise Refusal('--output, --local-output and --selection paths must be distinct')
        if not a.output or any(p and os.path.exists(p) for p in (a.output, a.local_output)):
            raise Refusal('--output is required and outputs must not already exist')
        saver = saver or repo_saver()
    run = Run(a, counts)
    if a.phase == 'dev':
        write_selection(a.selection, run_dev(run))
        return 0
    rows, local = run_empirical(run, sel)
    saver(a.output, [{f: r.get(f) for f in FIELDS} for r in rows])
    if a.local_output:
        saver(a.local_output, [{f: r[f] for f in LOCAL} for r in local])
    with open(a.selection + '.ledger', 'a') as f:
        f.write(f'{a.phase}\t{a.namespace}\n')
    return 0


def main(argv=None, saver=None):
    a = parser().parse_args(argv)
    if a.describe:
        print(canon(describe()))
        return 0
    try:
        return execute(a, saver)
    except Refusal as e:
        print(f'REFUSED: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
