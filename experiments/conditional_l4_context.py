"""Exploratory L4-C1 screen: flips of a context-conditional correlation with an unchanged outcome law.

Context c_d is observed at the close of day d. Row t (day t+1) pairs the preceding context c_t with Y_(t+1).
Null: corr(Y1,Y2|c) = rho*h(c), with h = sign(a.c) (linear) or sign(a.c)*sign(b.c), a orthogonal to b (nonlinear).
ALT replaces r by -r from day 126. P(h=1) = 1/2, so the unconditional law of Y is the same before and after.
Fitted forecasters receive only observed contexts and outcomes; the null r(c) is consumed by the ORACLE arm alone.
Laws, strengths and arms share context and innovation streams: cells are paired, not independent replications.
Fitted forecasts are clipped to |r| <= R_MAX < 1, which keeps 1 - r*r >= .0975 and |LR| <= 19.5 |y1*y2|.
"""
import argparse
import hashlib
import json
import math
import os
import sys
import time

import numpy as np

from experiments import audit_angular_kernel as K
from experiments.jepa_cond.audit_metrics import rank_boundary

FAMILY, LABEL = 'l4-conditional-20261224T184815Z-c1', 'COMMON_NOMINAL_ONLY'
ROLES = ('GENERATOR', 'TRAIN', 'DEV', 'CAL', 'HOLD', 'ALT')
PURPOSES = ('DIRECTIONS', 'CONTEXT', 'INNOVATION')
LAWS, STRENGTHS, ALPHAS = ('nonlinear', 'linear'), (.2231435513142, .0471553397356), (.05, .025)
DEFAULTS = dict(train=(512, 2048, 8192), dev=4096, cal=128, hold=256, alt=64)
WIDTH, DAYS, ONSET = 8, 375, K.ONSET_DAY - 1
WINDOW, BANK_WINDOWS, DECAY, LANDMARKS, CHUNK = 32, (8, 32), .94, 256, 8192
PENALTIES = np.logspace(-4, 3, 15)
R_MAX = .95
DEFINITIONS = dict(
    FLIP_LR_CUSUM='S=max(0,S-2*r*y1*y2/(1-r*r)) from day 65, S=0 before',
    WRES_ROLL32='sum32[-r*(y1*y2-r)]/sqrt(sum32[r*r*(1+r*r)]), one-sided, r the forecast made before Y',
    MARGINAL_BANK='daily max over product, angular, sign and windows 8, 32 of |sum_w z|/sqrt(w), z TRAIN-standardized',
    STATIC='TRAIN mean product', EWMA='decay .94 on strictly lagged products, started at the TRAIN mean',
    LINEAR_RIDGE='8 contexts', QUADRATIC_RIDGE='8 contexts and all 36 degree-2 monomials',
    RBF_RIDGE='exp(-d2/median d2) at the first min(256, n//2) TRAIN contexts',
    ridge='standardized features, unpenalized intercept, penalty by GCV on TRAIN only; DEV selects nothing',
    ORACLE='true null r(c) and observed Y; knows the flip family, not the onset')
MOMENT_DEFINITIONS = dict(
    split='directions on the first 3*n//4 TRAIN rows, amplitude on the remaining rows; no selection between arms',
    MOMENT_LINEAR='amplitude*sign(m.c), m=mean[y1*y2*c]',
    MOMENT_PRODUCT='amplitude*sign((v+.c)^2-(v-.c)^2), v+ and v- the extreme eigenvectors of mean[y1*y2*(cc^T-I)]',
    amplitude='signed mean of y1*y2*guide, clipped to the forecast bound')


def stream(namespace, role, base, purpose):
    """Generator keyed by namespace, role, base and purpose; only GENERATOR may draw DIRECTIONS."""
    if (role == 'GENERATOR') != (purpose == 'DIRECTIONS'):
        raise ValueError('DIRECTIONS belong to the GENERATOR role only')
    words = np.frombuffer(hashlib.sha256(namespace.encode()).digest()[:16], '<u4').tolist()
    return np.random.default_rng(np.random.SeedSequence([*words, ROLES.index(role), base, PURPOSES.index(purpose)]))


def directions(namespace):
    """Orthonormal (a, b) rows from the dedicated generator stream."""
    a, b = stream(namespace, 'GENERATOR', 0, 'DIRECTIONS').standard_normal((2, WIDTH))
    a = a / np.linalg.norm(a)
    b = b - (a @ b) * a
    return np.stack([a, b / np.linalg.norm(b)])


def null_correlation(x, law, rho, axes):
    """True null r(c) = rho*h(c); generator and oracle use only."""
    signs = np.where(x @ axes.T >= 0, 1., -1.)
    return rho * (signs[..., 0] if law == 'linear' else signs[..., 0] * signs[..., 1])


def draw(namespace, role, base, days=DAYS):
    """Preceding contexts c_0..c_(days-1) aligned with the innovations of days 1..days; prefixes are stable."""
    observed = stream(namespace, role, base, 'CONTEXT').standard_normal((days + 1, WIDTH))
    return observed[:-1], stream(namespace, role, base, 'INNOVATION').standard_normal((days, 2))


def cohort(namespace, role, count, law, rho, axes, days=DAYS, flip=False):
    """Observed contexts and outcomes, plus the null r(c), which never reflects the flip."""
    if flip and role != 'ALT':
        raise ValueError('only ALT may be flipped')
    x, e = (np.stack(v) for v in zip(*(draw(namespace, role, base, days) for base in range(count))))
    null_r = null_correlation(x, law, rho, axes)
    r = null_r.copy()
    if flip:
        r[:, ONSET:] *= -1
    return x, np.stack([e[..., 0], r * e[..., 0] + np.sqrt(1 - r * r) * e[..., 1]], -1), null_r


def law_checks(law, strength, rho, axes):
    """Analytic balance and Gaussian KL(R(-r)||R(r)); the KL helper rejects matrices that are not SPD."""
    def corr(r):
        return np.array([[1., r], [r, 1.]])
    balance = .5 if law == 'linear' else .5 + math.asin(float(axes[0] @ axes[1])) / math.pi
    kl = [K.gaussian_covariance_kl(corr(-r), corr(r)) for r in (rho, -rho)]
    if abs(balance - .5) > 1e-12 or max(abs(v - strength) for v in kl) > 1e-10:
        raise ValueError('generator law failed the balance or KL check')
    return dict(prob_h_positive=balance, kl_flip=kl, min_eigenvalue=1 - rho)


def balance_summary(y, null_r, rho):
    """Sample balance before and from day 126: means of h, y1*y2, h*y1*y2 and the outcome second moments."""
    h, p = null_r / rho, y.prod(-1)
    return {name: dict(h=float(h[:, s].mean()), product=float(p[:, s].mean()), h_product=float((h * p)[:, s].mean()),
                       second_moments=(y[:, s] ** 2).mean((0, 1)).tolist(), n=int(h[:, s].size))
            for name, s in (('before', slice(0, ONSET)), ('after', slice(ONSET, None)))}


def ridge(features, x, target):
    """Ridge forecaster of y1*y2 with a GCV penalty; returns the bounded predictor and the penalty per row."""
    f, n, centre = features(x), len(x), target.mean()
    mean, sd = f.mean(0), f.std(0)
    u, s, vt = np.linalg.svd((f - mean) / sd, full_matrices=False)
    uy, best = u.T @ (target - centre), (np.inf, None, None)
    outside = max(float(((target - centre) ** 2).sum() - uy @ uy), 0.)
    for penalty in PENALTIES:
        shrink = s * s / (s * s + n * penalty)
        gcv = (outside + (((1 - shrink) * uy) ** 2).sum()) / (1 - (1 + shrink.sum()) / n) ** 2
        if gcv < best[0]:
            best = gcv, penalty, vt.T @ (s / (s * s + n * penalty) * uy)
    coef = best[2]

    def predict(query, _=None):
        flat = query.reshape(-1, WIDTH)
        parts = [(features(flat[i:i + CHUNK]) - mean) / sd @ coef for i in range(0, len(flat), CHUNK)]
        return np.clip(centre + np.concatenate(parts), -R_MAX, R_MAX).reshape(query.shape[:-1])
    return predict, float(best[1])


def quadratic(x):
    i, j = np.triu_indices(WIDTH)
    return np.concatenate([x, x[:, i] * x[:, j]], 1)


def fit_forecasters(x, y):
    """Fit on observed null TRAIN rows; each forecaster maps (contexts, outcomes) to r, reading only past outcomes."""
    target = y.prod(-1)
    centre = float(np.clip(target.mean(), -R_MAX, R_MAX))
    marks = x[:min(LANDMARKS, len(x) // 2)]

    def distance(q):
        return np.maximum((q * q).sum(1)[:, None] + (marks * marks).sum(1) - 2 * q @ marks.T, 0)
    spread = distance(marks)
    scale = float(np.median(spread[np.triu_indices(len(marks), 1)]))

    def ewma(_, outcomes):
        products, state = outcomes.prod(-1), np.full(outcomes.shape[:-2], centre)
        out = np.empty_like(products)
        for t in range(products.shape[-1]):
            out[..., t] = state
            state = DECAY * state + (1 - DECAY) * products[..., t]
        return np.clip(out, -R_MAX, R_MAX)
    models = dict(STATIC=lambda _, outcomes: np.full(outcomes.shape[:-1], centre), EWMA=ewma)
    penalties = {}
    for name, features in (('LINEAR_RIDGE', lambda q: q), ('QUADRATIC_RIDGE', quadratic),
                           ('RBF_RIDGE', lambda q: np.exp(-distance(q) / scale))):
        models[name], penalties[name] = ridge(features, x, target)
    return models, penalties


def fit_moments(x, y):
    """Fit both sign guides on the first 3/4 of TRAIN rows and their signed amplitudes on the last 1/4.

    Neither guide is told the law, and each forecast reads the preceding context only. Returns models and a fit record.
    """
    p, split = y.prod(-1), 3 * len(x) // 4
    head, q = x[:split], p[:split]
    direction = q @ head / split
    values, vectors = np.linalg.eigh((head * q[:, None]).T @ head / split - q.mean() * np.eye(WIDTH))
    pair = vectors[:, [-1, 0]]
    guides = dict(MOMENT_LINEAR=lambda c: np.where(c @ direction >= 0, 1., -1.),
                  MOMENT_PRODUCT=lambda c: np.where((c @ pair) ** 2 @ np.array([1., -1.]) >= 0, 1., -1.))
    amplitudes = {arm: float(np.clip((p[split:] * guide(x[split:])).mean(), -R_MAX, R_MAX))
                  for arm, guide in guides.items()}
    models = {arm: lambda c, _=None, arm=arm: amplitudes[arm] * guides[arm](c) for arm in guides}
    return models, dict(direction_rows=[0, split], amplitude_rows=[split, len(x)], amplitudes=amplitudes,
                        linear_moment=direction.tolist(), eigenvalues=values[[-1, 0]].tolist(),
                        eigenvectors=pair.T.tolist())


def rolling(values, window):
    """Trailing sums over at most window days on the last axis."""
    total = np.cumsum(values, -1)
    total[..., window:] = total[..., window:] - total[..., :-window]
    return total


def warm(scores):
    """Mask the days before the common clock starts at day 65."""
    scores[..., :K.FIRST_INDEX] = -np.inf
    return scores


def flip_cusum(y, r):
    """CUSUM of log N(0,R(-r))/N(0,R(r)) at the predictable correlation r."""
    return K.cusum_from_increments((-2 * r * y.prod(-1) / (1 - r * r))[..., None])[..., 0]


def weighted_residual(y, r):
    """Rolling residual product weighted by -r and scaled by its predictable Gaussian variance r^2(1+r^2)."""
    variance = rolling(r * r * (1 + r * r), WINDOW)
    return warm(rolling(-r * (y.prod(-1) - r), WINDOW) / np.sqrt(np.maximum(variance, 1e-300)))


def channels(y):
    """Context-free product, angular and sign channels, channel axis first."""
    p = y.prod(-1)
    return np.stack([p, K.angular_pair(y[..., 0], y[..., 1]).value, np.sign(p)])


def marginal_bank(y, mean, sd):
    """Two-sided daily maximum over the standardized channels and BANK_WINDOWS."""
    z = (channels(y) - mean[:, None, None]) / sd[:, None, None]
    return warm(np.max([np.abs(rolling(z, w)).max(0) / math.sqrt(w) for w in BANK_WINDOWS], 0))


READOUTS = dict(FLIP_LR_CUSUM=flip_cusum, WRES_ROLL32=weighted_residual)


def qml(y, r):
    """Bivariate Gaussian loss per row without the 2*pi constant."""
    return .5 * (np.log1p(-r * r) + ((y * y).sum(-1) - 2 * r * y.prod(-1)) / (1 - r * r))


def policy_rows(scores, alphas):
    """CAL-only strict path-max cutoffs applied unchanged to HOLD, ALT and TWIN (ALT bases without the flip)."""
    maxima, rows = scores['CAL'][:, K.FIRST_INDEX:].max(1), []
    for alpha in alphas:
        cutoff, size = rank_boundary(maxima, alpha)
        hold, alt, twin = (K.first_hit_outcomes(scores[c], cutoff) for c in ('HOLD', 'ALT', 'TWIN'))
        useful, loss = alt['useful'], alt['loss']
        rows.append(dict(
            alpha=alpha, rank_size=size, cutoff=cutoff, n_cal=len(maxima), n_hold=len(hold['loss']), n_alt=len(loss),
            hold_risk=float(hold['alarm'].mean()), hold_risk_to_day250=float((hold['prealarm'] | hold['useful']).mean()),
            recall=float(useful.mean()), n_useful=int(useful.sum()), n_prealarm=int(alt['prealarm'].sum()),
            n_late=int(alt['late'].sum()), n_miss=int(alt['no_alarm'].sum()),
            delay=float(loss[useful].mean()) if useful.any() else None, capped_loss=float(loss.mean()),
            capped_loss_se=float(loss.std(ddof=1) / math.sqrt(len(loss))),
            twin_recall=float(twin['useful'].mean()), twin_capped_loss=float(twin['loss'].mean()), label=LABEL))
    return rows


def run(law, strength, counts, alphas, namespace, moments=False):
    """One law and strength: aggregate DESIGN, FORECAST and POLICY rows; moments adds the two MOMENT arms."""
    start, rho, axes = time.perf_counter(), math.sqrt(strength / (strength + 2)), directions(namespace)
    checks, rows = law_checks(law, strength, rho, axes), []
    sizes = sorted(counts['train'])
    plan = dict(TRAIN=('TRAIN', 1, sizes[-1], False), DEV=('DEV', 1, counts['dev'], False),
                CAL=('CAL', counts['cal'], DAYS, False), HOLD=('HOLD', counts['hold'], DAYS, False),
                ALT=('ALT', counts['alt'], DAYS, True), TWIN=('ALT', counts['alt'], DAYS, False))
    observed, oracle, sample = {}, {}, {}
    for name, (role, count, days, flip) in plan.items():
        x, y, oracle[name] = cohort(namespace, role, count, law, rho, axes, days, flip)
        observed[name], sample[name] = (x, y), balance_summary(y, oracle[name], rho)
    evaluated = ('CAL', 'HOLD', 'ALT', 'TWIN')
    dev_y = observed['DEV'][1]
    independent = qml(dev_y, np.zeros(dev_y.shape[:-1]))

    def add(table, size, arm, **values):
        rows.append(dict(table=table, namespace=namespace, law=law, strength=strength, train_size=size, arm=arm, **values))

    def add_policies(size, arm, readout, scores):
        for values in policy_rows(scores, alphas):
            add('POLICY', size, arm, readout=readout, **values)

    def add_arm(size, arm, forecasts, penalty=None):
        r = forecasts['DEV']
        loss = qml(dev_y, r)
        gain = independent - loss
        add('FORECAST', size, arm, n_dev=gain.size, dev_qml=float(loss.mean()), dev_qml_gain=float(gain.mean()),
            dev_qml_gain_se=float(gain.std(ddof=1) / math.sqrt(gain.size)),
            dev_product_mse=float(((dev_y.prod(-1) - r) ** 2).mean()),
            dev_clip_rate=float((np.abs(r) >= R_MAX).mean()), penalty=penalty)
        for readout, score in READOUTS.items():
            add_policies(size, arm, readout, {c: score(observed[c][1], forecasts[c]) for c in evaluated})

    add_arm(0, 'ORACLE', oracle)
    x, y = (v[0] for v in observed['TRAIN'])
    seconds, fits = {}, {}
    extras = dict(variant=dict(name='moments', definitions=MOMENT_DEFINITIONS, fits=fits)) if moments else {}
    for n in sizes:
        begin = time.perf_counter()
        models, penalties = fit_forecasters(x[:n], y[:n])
        if moments:
            moment_models, fits[n] = fit_moments(x[:n], y[:n])
            models.update(moment_models)
        for arm, model in models.items():
            forecasts = {c: model(*observed[c]) for c in ('DEV', *evaluated)}
            add_arm(n, arm, forecasts, penalties.get(arm))
        bank = channels(y[:n])
        mean, sd = bank.mean(1), bank.std(1)
        add_policies(n, 'MARGINAL_ONLY', 'MARGINAL_BANK',
                     {c: marginal_bank(observed[c][1], mean, sd) for c in evaluated})
        seconds[n] = time.perf_counter() - begin
    clock = dict(days=DAYS, first_day=K.FIRST_DAY, onset_day=K.ONSET_DAY, last_useful_day=K.ONSET_DAY + K.HORIZON - 1,
                 cap=K.HORIZON, inclusive=True)
    for item, value in dict(
            counts=counts, clock=clock, generator=dict(rho=rho, directions=axes.tolist(), **checks), sample_balance=sample,
            definitions=DEFINITIONS, clip=R_MAX, status='EXPLORATORY_SCREEN_NO_HOLD_OR_ALT_SELECTION',
            numpy=np.__version__, seconds=dict(total=time.perf_counter() - start, by_train_size=seconds),
            **extras).items():
        add('DESIGN', 0, '', item=item, value=json.dumps(value, sort_keys=True))
    return rows


def parser():
    p = argparse.ArgumentParser(description='L4-C1 conditional-context screen (synthetic, exploratory)')
    p.add_argument('--law', choices=LAWS, default=LAWS[0])
    p.add_argument('--strength', type=float, choices=STRENGTHS, default=STRENGTHS[0])
    p.add_argument('--alpha', type=float, nargs='+', choices=ALPHAS, default=[ALPHAS[0]])
    p.add_argument('--train', type=int, nargs='+', default=list(DEFAULTS['train']), help='nested TRAIN row counts')
    for name in ('dev', 'cal', 'hold', 'alt'):
        p.add_argument(f'--{name}', type=int, default=DEFAULTS[name])
    p.add_argument('--moments', action='store_true', help='add the MOMENT arms on fresh -moments cohorts')
    p.add_argument('--output', required=True, help='new CSV; changed counts use a separate -override namespace')
    return p


def main(argv=None, saver=None):
    p = parser()
    a = p.parse_args(argv)
    counts = dict(train=tuple(sorted(set(a.train))), dev=a.dev, cal=a.cal, hold=a.hold, alt=a.alt)
    if min(*counts['train'], a.dev) < 128 or min(a.hold, a.alt) < 2 or os.path.exists(a.output):
        p.error('need train and dev >= 128, hold and alt >= 2, and an output path that does not exist')
    try:
        for alpha in a.alpha:
            rank_boundary(np.zeros(a.cal), alpha)
    except ValueError as error:
        p.error(f'--cal {a.cal}: {error}')
    if saver is None:
        from experiments.audit_c10dr_run import repo_saver
        saver = repo_saver()
    namespace = FAMILY + '-moments' * a.moments + '-override' * (counts != DEFAULTS)
    rows = run(a.law, a.strength, counts, sorted(set(a.alpha), reverse=True), namespace, a.moments)
    fields = dict.fromkeys(k for row in rows for k in row)
    saver(a.output, [{k: row.get(k) for k in fields} for row in rows])
    return 0


if __name__ == '__main__':
    sys.exit(main())
