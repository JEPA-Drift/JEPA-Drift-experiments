"""C10d-R detector audit: FIT-standardised angular bank, support oracles, composite calibration, paired bootstrap.

Bank paths are geometry-standardised (base, 375, 20); axis 0 is PC1 and unused. Support, labels and onset never enter
the bank. Oracle paths are population-frame with privileged support and geometry, but never onset. Scores are -inf
before day 65; evidence and scoring start on day 65 inclusive for every procedure. The raw Gaussian score under GARCH
and FIT-estimated deployed scores are working scores; oracle-versus-bank comparisons include privileged geometry.
"""
from typing import NamedTuple

import numpy as np

from experiments import audit_angular_kernel as K
from experiments import audit_c10dr_sim as S
from experiments.jepa_cond.audit_metrics import rank_boundary


WIDTH, DAYS, ROLL = S.WIDTH, S.DAYS, 32
FIRST_DAY, FIRST_INDEX, ONSET_DAY, HORIZON = K.FIRST_DAY, K.FIRST_INDEX, K.ONSET_DAY, K.HORIZON
PAIRS = S.RESIDUAL_PAIRS
PROCEDURES = ('ANGULAR_ROLL32', 'ANGULAR_GAUSS_CUSUM', 'ANGULAR_LR_CUSUM', 'SIGN_LR_CUSUM')
ORACLES = ('ORACLE_SUPPORT_ANGULAR_LR', 'ORACLE_SUPPORT_RAW_GAUSSIAN_LR')
SPARSE_RHOS = (.3, .6)
RISK_LEVEL, EFFECT_LEVEL = .90, .95


def _equal_kl_rho(rho):
    """Per-pair rho of eight disjoint pairs whose joint Gaussian KL equals one pair at rho."""
    pairs = [(2 * k, 2 * k + 1) for k in range(8)]
    return float(K.disjoint_correlation_target(WIDTH, pairs, rho)[0, 1])


LR_RHOS = tuple(sorted(s * r for r in (*SPARSE_RHOS, *map(_equal_kl_rho, SPARSE_RHOS)) for s in (-1., 1.)))


class Standardizer(NamedTuple):
    """FIT mean and positive sd of the angular statistic, one entry per PAIRS channel."""

    mean: np.ndarray
    sd: np.ndarray


def _paths(x):
    """Finite numeric (base, 375, 20) array, unchanged."""
    a = np.asarray(x)
    if a.ndim != 3 or a.shape[1:] != (DAYS, WIDTH) or a.dtype.kind not in 'iuf' or not np.isfinite(a).all():
        raise ValueError(f'paths must be a finite numeric (base, {DAYS}, {WIDTH}) array')
    return a


def angular_values(paths, pairs=PAIRS):
    """Angular statistic A of shape (base, time, pair) for axis pairs of a (base, 375, 20) array."""
    i, j = np.asarray(pairs, dtype=int).T
    a = _paths(paths)
    return K.angular_pair(a[:, :, i], a[:, :, j]).value


def fit_standardizer(fit):
    """Per-pair mean and positive sd (ddof=1) of A from standardised FIT rows (rows, 20) alone."""
    x = np.asarray(fit)
    if x.ndim != 2 or x.shape[0] < 3 or x.shape[1] != WIDTH or x.dtype.kind not in 'iuf':
        raise ValueError(f'fit must be a numeric (rows >= 3, {WIDTH}) array')
    i, j = np.asarray(PAIRS).T
    a = K.angular_pair(x[:, i], x[:, j]).value
    mean, sd = a.mean(axis=0), a.std(axis=0, ddof=1)
    if not (np.isfinite(mean).all() and (np.isfinite(sd) & (sd > 0)).all()):
        raise ValueError('FIT angular sd must be finite and positive for every pair')
    return Standardizer(mean, sd)


def _block_maxima(a, z, shifts):
    """Per-day maxima over one pair block for each procedure from the shared A and z, shape (base, time, pair)."""
    size, days = a.shape[:2]
    csum = np.cumsum(z, axis=1)
    window = csum.copy()
    window[:, ROLL:] -= csum[:, :-ROLL]
    count = np.minimum(np.arange(1, days + 1), ROLL)[None, :, None]
    lr = np.array(LR_RHOS)

    def cusum_max(increments):
        return K.cusum_from_increments(increments.reshape(size, days, -1), 0).max(axis=2)

    return ((np.abs(window) / np.sqrt(count)).max(axis=2),
            cusum_max(shifts * z[..., None] - shifts ** 2 / 2),
            cusum_max(K.angular_log_ratio(a[..., None], lr)),
            cusum_max(K.sign_log_ratio(np.sign(a)[..., None], lr)))


def bank_maxima(paths, standardizer, shifts, *, base_batch=8, pair_block=19):
    """Daily whole-bank maxima {procedure: (base, 375)} over all 171 residual pairs and candidates; -inf before day 65.

    The angular statistic is shared by every procedure. `shifts` are caller-supplied frozen nonzero DEV-derived signed
    mean shifts; the LR grid is the module constant LR_RHOS. Bases and pairs are blocked to bound memory.
    """
    x = _paths(paths)
    mean, sd = (np.asarray(v, dtype=np.float64) for v in standardizer)
    d = np.asarray(shifts, dtype=np.float64)
    if mean.shape != (len(PAIRS),) or sd.shape != mean.shape or not (
            np.isfinite(mean).all() and (np.isfinite(sd) & (sd > 0)).all()):
        raise ValueError('standardizer must hold finite means and positive sds for every pair')
    if d.ndim != 1 or d.size == 0 or not np.isfinite(d).all() or (d == 0).any():
        raise ValueError('shifts must be a non-empty vector of finite nonzero values')
    if min(base_batch, pair_block) < 1:
        raise ValueError('base_batch and pair_block must be positive')
    out = {name: np.full((len(x), DAYS), -np.inf) for name in PROCEDURES}
    for lo in range(0, len(x), base_batch):
        rows = slice(lo, lo + base_batch)
        for start in range(0, len(PAIRS), pair_block):
            cols = slice(start, start + pair_block)
            a = angular_values(x[rows], PAIRS[cols])[:, FIRST_INDEX:]
            z = (a - mean[cols]) / sd[cols]
            for name, block in zip(PROCEDURES, _block_maxima(a, z, d)):
                view = out[name][rows, FIRST_INDEX:]
                np.maximum(view, block, out=view)
    return out


def oracle_angular_log_ratio(paths, support, rho):
    """Daily log LR (base, time) summing only the known disjoint support pairs at their signed per-pair rho."""
    target = S.covariance_target(support, rho)
    i, j = np.asarray(support, dtype=int).T
    return K.angular_log_ratio(angular_values(paths, np.stack([i, j], 1)), target[i, j]).sum(axis=2)


def raw_gaussian_log_ratio(paths, support, rho):
    """Daily full Gaussian log N(0, target) / N(0, I) (base, time); a working score under GARCH."""
    x = _paths(paths).astype(np.float64)
    target = S.covariance_target(support, rho)
    excess = np.linalg.inv(target) - np.eye(WIDTH)
    return -.5 * (np.linalg.slogdet(target)[1] + ((x @ excess) * x).sum(axis=2))


def oracle_support_scores(paths, support, rho):
    """{oracle: (base, 375) CUSUM} for one known support and signed sparse rho; no onset enters.

    Calibrate each on synthetic-null paths with supports drawn under the same assignment law before use.
    """
    return {name: K.cusum_from_increments(log_ratio(paths, support, rho)[..., None])[..., 0]
            for name, log_ratio in zip(ORACLES, (oracle_angular_log_ratio, raw_gaussian_log_ratio))}


def alarm_outcomes(scores, threshold):
    """Strict first alarm from day 65 and inclusive useful hit in days 126..250, shared with the runner."""
    return K.first_hit_outcomes(scores, threshold, ONSET_DAY, HORIZON, FIRST_DAY)


def conditional_delay(outcomes):
    """(useful hits, mean inclusive delay among them or None); descriptive only, never a substitute for capped loss."""
    useful = outcomes['useful']
    return int(useful.sum()), (float(outcomes['delay'][useful].mean()) if useful.any() else None)


def calibrate_composite(null_scores, alpha=.05):
    """Threshold of one whole-bank score: max over strata of each stratum's rank boundary on trajectory maxima.

    `null_scores` maps each stratum in S.STRATA to (trajectory, 375) null daily scores; maxima use days 65 onward.
    Returns threshold, per-stratum boundaries and rank bounds, binding stratum(s) and the nominal rank bound.
    """
    if not isinstance(null_scores, dict) or set(null_scores) != set(S.STRATA):
        raise ValueError(f'null_scores must be a dict with exactly the strata {S.STRATA}')
    boundary, size = {}, {}
    for stratum in S.STRATA:
        scores = np.asarray(null_scores[stratum])
        if scores.ndim != 2 or scores.shape[1] != DAYS or scores.dtype.kind not in 'iuf':
            raise ValueError(f'{stratum} scores must be a numeric (trajectory, {DAYS}) array')
        boundary[stratum], size[stratum] = rank_boundary(scores[:, FIRST_INDEX:].max(axis=1), alpha)
    threshold = max(boundary.values())
    return dict(threshold=threshold, boundaries=boundary, rank_bounds=size, rank_bound=max(size.values()),
                binding=tuple(s for s in S.STRATA if boundary[s] == threshold))


def paired_bootstrap(left, right, rng, level, draws=2000):
    """Percentile bootstrap of mean(left - right) over independent bases; both signed paths of a base stay together.

    Arrays are equally ordered (base,) or (base, sign). Use RISK_LEVEL for paired risk, EFFECT_LEVEL for recall/loss.
    """
    a, b = np.asarray(left, dtype=np.float64), np.asarray(right, dtype=np.float64)
    if (a.shape != b.shape or a.ndim not in (1, 2) or len(a) < 2 or not (np.isfinite(a).all() and np.isfinite(b).all())
            or not isinstance(rng, np.random.Generator) or isinstance(level, bool) or not 0 < level < 1 or draws < 1):
        raise ValueError('need equally shaped finite (base[, sign]) arrays, a Generator, level in (0, 1) and draws >= 1')
    base = (a - b).reshape(len(a), -1).mean(axis=1)
    boot = base[rng.integers(0, len(base), size=(draws, len(base)))].mean(axis=1)
    lo, hi = np.quantile(boot, [(1 - level) / 2, (1 + level) / 2])
    return dict(n_bases=len(base), effect=float(base.mean()), lo=float(lo), hi=float(hi), level=level, draws=draws)
