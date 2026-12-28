"""Past-reveal logistic alternative to a Bernoulli(p0) null, scored by the pinned tilt start mixture."""
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

from jepadrift.monitors.bernoulli_tilt import (
    GENERATOR_TRUTH, PREDICTABLE, SOURCE_ACCESS, _clock, _tick, _values, score_bernoulli_tilt)

ARTIFACT_TYPE = "PREQUENTIAL_READY"
TRUE_P0_CONDITIONAL_NULL, EMPIRICAL_EPOCH_ONLY = "TRUE_P0_CONDITIONAL_NULL", "EMPIRICAL_EPOCH_ONLY"
FEATURE_DIM, CONTEXT_LIMIT = 8, 1.0
L2_VALUES, STEP_SIZE = (0.01, 0.1), 0.25
Q_FLOOR = 1e-6
LOG_ODDS_LIMIT = float(np.log1p(-Q_FLOOR) - np.log(Q_FLOOR))
NOT_REVEALED = 0
CONVENTIONS = MappingProxyType(dict(
    shapes="labels and p0 are (paths, events), features (paths, events, 8); all paths share one clock",
    reveal="strictly increasing one-based arrivals; arrival 0 or after the horizon is unrevealed and never read",
    features="fixed before their label is revealed, each coordinate in [-1, 1]; out-of-range values are rejected",
    prediction="log-odds logit(p0) + x @ w, clipped to +-logit(1 - 1e-6); stored before its label is consumed",
    update="w = 0 at first, then w <- (1 - 0.25 * l2) * w + 0.25 * (y - q) * x once per reveal, with no tuning",
    stability="step 0.25 is below 1 / (2 + l2), the inverse curvature bound for |x|^2 <= 8, and |w_i| <= 1 / l2",
    capital="equal weights over l2 in (0.01, 0.1) and over starts; an unopened start keeps capital one",
    sharing="one learner per l2 runs from the first reveal and serves every start; no score reads an onset",
    null="mean one needs p0 = P(label = 1 | prior reveals, features and clock); clipping q never alters p0",
    claim="only p0 declared as generator truth is exact; any other p0 is EMPIRICAL_EPOCH_ONLY, no lifetime claim"))


@dataclass(frozen=True, eq=False)
class PrequentialScores:
    """Natural-log capitals (paths, ticks), also per l2, and clipped q (l2s, paths, events), NaN if unrevealed."""
    log_start_mixture: np.ndarray
    log_mixture_by_l2: np.ndarray
    q: np.ndarray
    label_arrived: np.ndarray
    p0_access: str
    claim: str


def _revealed_events(event_days, arrival_days, events, horizon):
    """Validate the common clock and return it as integers with the indices of events revealed by the horizon."""
    event_days, arrival_days = np.asarray(event_days), np.asarray(arrival_days)
    if not event_days.shape == arrival_days.shape == (events,):
        raise ValueError("event_days and arrival_days need one tick per event")
    if events == 0:
        empty = np.zeros(0, dtype=np.int64)
        return empty, empty, empty
    last = np.iinfo(np.int64).max
    event_days = _clock("event_days", event_days, last)
    if arrival_days.dtype.kind not in "iu":
        raise ValueError("arrival_days must be integers")
    scheduled = arrival_days != NOT_REVEALED
    if scheduled.any():
        ticks = _clock("arrival_days", arrival_days[scheduled], last)
        if (ticks < event_days[scheduled]).any():
            raise ValueError("a label cannot arrive before its event")
    return event_days, arrival_days, np.flatnonzero(scheduled & (arrival_days <= horizon))


def _probability(log_odds):
    return 1.0 / (1.0 + np.exp(-log_odds))


def _predict_then_update(y, offset, x):
    """Return clipped log-odds (l2s, paths, reveals); column n depends on y only through columns before n."""
    decay = 1.0 - STEP_SIZE * np.array(L2_VALUES)[:, None, None]
    coefficients = np.zeros((len(L2_VALUES), y.shape[0], FEATURE_DIM))
    log_odds = np.empty((len(L2_VALUES),) + y.shape)
    for n in range(y.shape[1]):
        raw = offset[:, n] + (coefficients * x[:, n]).sum(axis=-1)
        log_odds[:, :, n] = np.clip(raw, -LOG_ODDS_LIMIT, LOG_ODDS_LIMIT)
        residual = y[:, n] - _probability(log_odds[:, :, n])
        coefficients = decay * coefficients + STEP_SIZE * residual[..., None] * x[:, n]
    return log_odds


def score_prequential_logistic(labels, *, p0, features, event_days, arrival_days, horizon, mixture_starts, p0_access):
    """Return the start-mixture capital of the past-reveal logistic predictors under the rules in CONVENTIONS."""
    if p0_access not in tuple(SOURCE_ACCESS):
        raise ValueError(f"p0_access must be one of {tuple(SOURCE_ACCESS)}, got {p0_access!r}")
    horizon = _tick("horizon", horizon)
    starts = _clock("mixture_starts", mixture_starts, horizon)
    labels, p0, features = np.asarray(labels), np.asarray(p0), np.asarray(features)
    if labels.ndim != 2 or labels.shape[0] == 0 or p0.shape != labels.shape:
        raise ValueError("labels and p0 must share one (paths, events) shape with at least one path")
    if features.shape != labels.shape + (FEATURE_DIM,):
        raise ValueError(f"features must have shape (paths, events, {FEATURE_DIM})")
    paths, events = labels.shape
    event_days, arrival_days, seen = _revealed_events(event_days, arrival_days, events, horizon)

    q = np.full((len(L2_VALUES), paths, events), np.nan)
    by_l2 = np.zeros((len(L2_VALUES), paths, horizon))
    label_arrived = np.zeros(horizon, dtype=bool)
    if seen.size:
        y = _values("revealed labels", labels[:, seen], 2)
        null = _values("revealed p0", p0[:, seen], 2)
        x = _values("revealed features", features[:, seen], 3)
        if not ((y == 0.0) | (y == 1.0)).all():
            raise ValueError("revealed labels must be 0 or 1")
        if not ((null > 0.0) & (null < 1.0)).all():
            raise ValueError("p0 must lie strictly between 0 and 1")
        if (np.abs(x) > CONTEXT_LIMIT).any():
            raise ValueError(f"features must lie in [-{CONTEXT_LIMIT}, {CONTEXT_LIMIT}]")
        offset = np.log(null) - np.log1p(-null)
        log_odds = _predict_then_update(y, offset, x)
        q[:, :, seen] = _probability(log_odds)
        for index, tilt in enumerate(log_odds - offset):
            scores = score_bernoulli_tilt(
                y, p0=null, h=tilt, eta=[1.0], event_days=event_days[seen], arrival_days=arrival_days[seen],
                horizon=horizon, p0_access=p0_access, h_access=PREDICTABLE, mixture_starts=starts)
            by_l2[index] = scores.log_start_mixture
        label_arrived[arrival_days[seen] - 1] = True
        mixture = np.logaddexp.reduce(by_l2, axis=0) - np.log(len(L2_VALUES))
    else:
        mixture = np.zeros((paths, horizon))
    return PrequentialScores(
        log_start_mixture=mixture,
        log_mixture_by_l2=by_l2,
        q=q,
        label_arrived=label_arrived,
        p0_access=p0_access,
        claim=TRUE_P0_CONDITIONAL_NULL if p0_access == GENERATOR_TRUTH else EMPIRICAL_EPOCH_ONLY)
