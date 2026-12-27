"""Exact Bernoulli exponential-tilt log factors with causal fixed-start, start-mixture and Page scores."""
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

PREDICTABLE, FROZEN_ESTIMATE, GENERATOR_TRUTH = "predictable", "frozen_estimate", "generator_truth"
SOURCE_ACCESS = MappingProxyType({
    PREDICTABLE: "declared by the caller as computed from reveals strictly before the label arrives",
    FROZEN_ESTIMATE: "fitted before monitoring, then fixed; an estimated p0 has no automatic mean-one guarantee",
    GENERATOR_TRUTH: "read from the data generator; oracle access even when the formula is exact"})
CONVENTIONS = MappingProxyType(dict(
    shapes="labels, p0 and h are (paths, events); eta is (etas,); scores are (paths, ticks), column t - 1 for tick t",
    clock="event_days and arrival_days are common one-based ticks; a label acts only at its arrival tick",
    null="mean one needs p0 = P(label = 1 | all reveals before its arrival) and h predictable in that filtration",
    provenance="access tags are caller declarations; they neither prove predictability nor change a score",
    fixed_start="uniform eta mixture of products over arrivals at ticks >= start; capital one before start",
    start_mixture="weight 1 / (starts * etas) each; an unopened start keeps capital one; never renormalized",
    page="per eta W = max(0, W + log f) from tick 1, then the maximum over eta; not an e-process, needs joint CAL",
    onset="no score reads a hidden onset or resets there"))


@dataclass(frozen=True, eq=False)
class BernoulliTiltScores:
    """Natural-log scores of shape (paths, ticks), the (ticks,) arrival mask and the declared source access."""
    log_fixed_start: np.ndarray
    log_start_mixture: np.ndarray
    page_max_eta: np.ndarray
    label_arrived: np.ndarray
    p0_access: str
    h_access: str
    oracle_access: bool


def _values(name, values, ndim):
    array = np.asarray(values)
    if array.dtype.kind not in "biuf" or array.ndim != ndim or array.size == 0:
        raise ValueError(f"{name} must be a nonempty real array of dimension {ndim}")
    array = array.astype(np.float64)
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must be finite")
    return array


def _tick(name, value, last=np.inf):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or not 1 <= value <= last:
        raise ValueError(f"{name} must be an integer in [1, {last}]")
    return int(value)


def _clock(name, values, last):
    ticks = np.asarray(values)
    if ticks.dtype.kind not in "iu" or ticks.ndim != 1 or ticks.size == 0:
        raise ValueError(f"{name} must be a nonempty one-dimensional integer vector")
    if ticks.min() < 1 or ticks.max() > last or (ticks[1:] <= ticks[:-1]).any():
        raise ValueError(f"{name} must be strictly increasing in [1, {last}]")
    return ticks.astype(np.int64)


def log_bernoulli_factors(labels, *, p0, h, eta):
    """Return (paths, events, etas) log likelihood increments of the tilt eta * h of a Bernoulli(p0) label."""
    y, p0, h = _values("labels", labels, 2), _values("p0", p0, 2), _values("h", h, 2)
    eta = _values("eta", eta, 1)
    if not y.shape == p0.shape == h.shape:
        raise ValueError("labels, p0 and h must share one (paths, events) shape")
    if not ((y == 0.0) | (y == 1.0)).all():
        raise ValueError("labels must be 0 or 1")
    if not ((p0 > 0.0) & (p0 < 1.0)).all():
        raise ValueError("p0 must lie strictly between 0 and 1")
    y, p0 = y[..., None], p0[..., None]
    with np.errstate(over="ignore", invalid="ignore"):
        tilt = h[..., None] * eta
        log_f = -np.logaddexp(np.log1p(-p0) - tilt * y, np.log(p0) + tilt * (1.0 - y))
    if not np.isfinite(log_f).all():
        raise ValueError("eta * h and the log factors must be finite")
    return log_f


def score_bernoulli_tilt(labels, *, p0, h, eta, event_days, arrival_days, horizon, p0_access, h_access,
                         mixture_starts, start=1):
    """Return the causal calendar scores of delayed binary labels under the rules in CONVENTIONS."""
    for name, tag in (("p0_access", p0_access), ("h_access", h_access)):
        if tag not in tuple(SOURCE_ACCESS):
            raise ValueError(f"{name} must be one of {tuple(SOURCE_ACCESS)}, got {tag!r}")
    horizon = _tick("horizon", horizon)
    start = _tick("start", start, horizon)
    starts = _clock("mixture_starts", mixture_starts, horizon)
    event_days = _clock("event_days", event_days, horizon)
    arrival_days = _clock("arrival_days", arrival_days, horizon)
    log_f = log_bernoulli_factors(labels, p0=p0, h=h, eta=eta)
    paths, events, etas = log_f.shape
    if not event_days.size == arrival_days.size == events:
        raise ValueError("event_days and arrival_days need one tick per event")
    if (arrival_days < event_days).any():
        raise ValueError("a label cannot arrive before its event")
    with np.errstate(over="ignore"):
        if not np.isfinite(np.abs(log_f).sum(axis=1)).all():
            raise ValueError("accumulated log factors must be finite")

    event_at = np.full(horizon + 1, -1, dtype=np.int64)
    event_at[arrival_days] = np.arange(events)
    opens = np.zeros(horizon + 1, dtype=bool)
    opens[starts] = True
    unopened = starts.size
    fixed, page = np.zeros((paths, etas)), np.zeros((paths, etas))
    opened = np.full((paths, etas), -np.inf)
    log_fixed, log_mixture, page_max = (np.empty((paths, horizon)) for _ in range(3))
    for tick in range(1, horizon + 1):
        if opens[tick]:
            opened = np.logaddexp(opened, 0.0)
            unopened -= 1
        event = event_at[tick]
        if event >= 0:
            increment = log_f[:, event]
            opened = opened + increment
            page = np.maximum(page + increment, 0.0)
            if tick >= start:
                fixed = fixed + increment
        total = np.logaddexp.reduce(opened, axis=1)
        if unopened:
            total = np.logaddexp(total, np.log(unopened * etas))
        log_fixed[:, tick - 1] = np.logaddexp.reduce(fixed, axis=1) - np.log(etas)
        log_mixture[:, tick - 1] = total - np.log(starts.size * etas)
        page_max[:, tick - 1] = page.max(axis=1)
    return BernoulliTiltScores(
        log_fixed_start=log_fixed,
        log_start_mixture=log_mixture,
        page_max_eta=page_max,
        label_arrived=event_at[1:] >= 0,
        p0_access=p0_access,
        h_access=h_access,
        oracle_access=GENERATOR_TRUTH in (p0_access, h_access))
