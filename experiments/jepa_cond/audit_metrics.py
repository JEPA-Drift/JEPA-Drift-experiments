import math
from decimal import Decimal

import numpy as np


def rank_boundary(maxima, alpha=.05):
    """Return the strict boundary and discrete finite-horizon rank size bound."""
    values = np.asarray(maxima)
    if (values.ndim != 1 or values.dtype.kind not in 'iuf' or not np.isfinite(values).all()
            or isinstance(alpha, (bool, np.bool_)) or not 0 < alpha < 1):
        raise ValueError('rank calibration requires a finite numeric vector and alpha in (0,1)')
    n = len(values)
    rank = int(Decimal(str(alpha)) * (n + 1))
    if not 1 <= rank <= n:
        raise ValueError('rank calibration has too few maxima')
    return float(np.partition(values, n - rank)[n - rank]), rank / (n + 1)


def first_hits(scores, boundary):
    """Return first strict threshold exceedances as one-based days, or -1."""
    a = np.asarray(scores)
    if (a.ndim < 1 or a.size == 0 or a.dtype.kind not in 'iuf' or np.isnan(a).any()
            or np.isposinf(a).any() or not math.isfinite(boundary)):
        raise ValueError('invalid scan scores or boundary')
    crossed = a > boundary
    return np.where(crossed.any(axis=-1), crossed.argmax(axis=-1) + 1, -1)


def event_outcomes(first, *, trajectory_days=375, onset=126, horizon=125):
    """Partition first hits and form lag-zero capped loss for each signed path."""
    hits = np.asarray(first)
    if (not 1 <= onset <= onset + horizon - 1 <= trajectory_days or hits.ndim not in (1, 2)
            or hits.size == 0 or hits.dtype.kind not in 'iuf'
            or not np.all((hits == -1) | ((hits >= 1) & (hits <= trajectory_days) & (hits == np.floor(hits))))):
        raise ValueError('invalid first hits or event window')
    day = hits.astype(np.int64)
    prealarm = (day > 0) & (day < onset)
    hit = (day >= onset) & (day < onset + horizon)
    return dict(prealarm=prealarm, hit=hit, late=day >= onset + horizon, no_alarm=day == -1,
                alarm=day > 0, loss=np.where(hit, day - onset, horizon), lag=np.where(hit, day - onset, np.nan))


def paired_contrast(values, reference, *, binary=False):
    """Return a conditional paired mean difference with one row per independent base."""
    left = np.asarray(values, dtype=float)
    right = np.asarray(reference, dtype=float)
    if (left.shape != right.shape or left.ndim != 1 or len(left) < 2
            or not np.isfinite(left).all() or not np.isfinite(right).all()):
        raise ValueError('paired arrays require equally ordered finite one-dimensional base units')
    if binary and not (np.isin(left, (0, 1)).all() and np.isin(right, (0, 1)).all()):
        raise ValueError('binary risk requires genuine 0/1 indicators for each arm')
    difference = left - right
    delta = float(difference.mean())
    se = float(difference.std(ddof=1) / math.sqrt(len(difference)))
    offset = 1.959963984540054 * se
    return dict(n_pairs=len(difference), delta=delta, se=se or None,
                lo95=delta - offset if se else None, hi95=delta + offset if se else None,
                discordant_up=int((difference > 0).sum()) if binary else None,
                discordant_down=int((difference < 0).sum()) if binary else None,
                interval='ASYMPTOTIC_WALD_CONDITIONAL_ON_FIT_CAL_AND_BANK' if se else 'DEGENERATE_NO_INTERVAL')


def risk_eligible(fpr, reference_fpr, *, alpha=.05, tolerance=.02):
    """Apply the same DEV attained-risk tolerance to both arms and their paired contrast."""
    if not all(math.isfinite(x) and 0 <= x <= 1 for x in (fpr, reference_fpr, alpha, tolerance)):
        raise ValueError('risk inputs must be finite probabilities')
    return max(abs(fpr - alpha), abs(reference_fpr - alpha), abs(fpr - reference_fpr)) <= tolerance + 1e-14
