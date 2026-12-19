"""Causal scores and offline evaluation for timestamped recording features."""
from dataclasses import dataclass
from fractions import Fraction
import math

import numpy as np

from experiments.pca_ia_real_next import S2, _sum_windows


CLOCKS = {
    "HAPT": (5, 10, 50, (2, 5, 10)),
    "PAMAP2": (5, 10, 50, (2, 5, 10)),
    "HAI": (1, 30, 120, (30, 60, 120)),
}
ALPHAS = (0.01, 0.05, 0.10)
STATISTICS = ("TWO_WINDOW_MEAN", "TWO_WINDOW_ENERGY", "MIXTURE")


@dataclass(frozen=True)
class ScoredStream:
    """Feature availability times, scores, support, contiguous run IDs and reset offsets."""
    times: np.ndarray
    score: np.ndarray
    supported: np.ndarray
    run: np.ndarray
    offset: np.ndarray


@dataclass(frozen=True)
class AlarmPolicy:
    """Alarm rearming and minimum spacing, fixed before CAL."""
    name: str
    rearm_on_downcross: bool
    cooldown_s: float = 0.0

    def __post_init__(self):
        if not (math.isfinite(self.cooldown_s) and self.cooldown_s >= 0) or (
                self.cooldown_s and not self.rearm_on_downcross):
            raise ValueError("cooldown_s must be finite, nonnegative and paired with downcross rearming")


REPEATED_CROSSING = AlarmPolicy("REPEATED_CROSSING", False)
DOWNCROSS_REARMED = AlarmPolicy("DOWNCROSS_REARMED", True)


def _positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return int(value)


def _ratio(a, b):
    return a / b if b else math.nan


def _ordered_times(values):
    times = np.asarray(values, dtype=float)
    if times.ndim != 1 or not np.isfinite(times).all() or (np.diff(times) < 0).any():
        raise ValueError("times must be finite and sorted")
    return times


def _closed_intervals(values):
    intervals = np.asarray(values, dtype=float).reshape(-1, 2)
    if not np.isfinite(intervals).all() or (intervals[:, 1] < intervals[:, 0]).any():
        raise ValueError("exposure needs finite closed intervals with start <= end")
    return intervals


def _run_bounds(run):
    return np.r_[0, np.flatnonzero(run[1:] != run[:-1]) + 1, len(run)]


def _runs(segments, period):
    last = -np.inf
    for times, y in segments:
        times, y = np.asarray(times, dtype=float), np.asarray(y, dtype=float)
        if (times.ndim != 1 or y.ndim != 2 or len(times) != len(y) or not np.isfinite(times).all()
                or not np.isfinite(y).all() or (np.diff(times) <= 0).any()
                or (len(times) and times[0] <= last)):
            raise ValueError("segments need finite increasing times and finite (rows, axes) features")
        if len(times):
            last = times[-1]
            cuts = np.flatnonzero(np.diff(times) > 1.5 * period) + 1
            yield from zip(np.split(times, cuts), np.split(y, cuts))


def _trailing_mixture(y, memory, s2):
    best, total = np.full(len(y), -np.inf), np.zeros_like(y)
    for lag in range(1, min(memory, len(y)) + 1):
        total[lag - 1:] += y[:len(y) - lag + 1]
        tail = total[lag - 1:]
        value = (-0.5 * np.log1p(lag * s2) + s2 * tail * tail / (2 * (1 + lag * s2))).sum(axis=1)
        np.maximum(best[lag - 1:], value, out=best[lag - 1:])
    return best


def _block(y, statistic, window, memory, s2):
    burn = 2 * window - 1
    out = np.full(len(y), -np.inf)
    if statistic == "MIXTURE":
        out[burn:] = _trailing_mixture(y, memory or len(y), s2)[burn:]
    elif len(y) > burn:
        z = np.clip(y, -5, 5)
        z = z if statistic == "TWO_WINDOW_MEAN" else z ** 2
        out[burn:] = (_sum_windows(z[None], window)[0] ** 2).sum(axis=1)
    return out


def score_stream(segments, indices, statistic, window, period, reset_rows=None, memory_rows=None, s2=S2):
    """Causally score ``(times, features)`` segments, e.g. FIT-PCA scores of feature_segments output.

    Runs reset at each segment (recording) boundary and at timestamp steps above 1.5 * period;
    nothing else, in particular no annotation, resets them. ``reset_rows=None`` trails
    continuously; an integer restarts the clock every ``reset_rows`` rows of a run (50 bins for
    HAPT/PAMAP2, 120 rows for HAI). A row is supported once 2 * window - 1 rows precede it since
    the latest reset. Two-window statistics read the trailing 2 * window rows exactly as
    score_epochs does; MIXTURE scans starts since the reset, limited to ``memory_rows`` (required
    when continuous), so each score has bounded state: 2 * window, memory_rows or reset_rows rows.
    """
    window = _positive(window, "window")
    indices = np.asarray(indices)
    if (statistic not in STATISTICS or indices.ndim != 1 or not len(indices)
            or not np.issubdtype(indices.dtype, np.integer) or (indices < 0).any()
            or len(np.unique(indices)) != len(indices) or not (math.isfinite(period) and period > 0)
            or not (math.isfinite(s2) and s2 > 0)):
        raise ValueError("need a known statistic, unique channel indices, positive period and positive s2")
    reset_rows = None if reset_rows is None else _positive(reset_rows, "reset_rows")
    memory_rows = None if memory_rows is None else _positive(memory_rows, "memory_rows")
    if statistic != "MIXTURE" and memory_rows is not None:
        raise ValueError("memory_rows applies to MIXTURE only")
    if statistic == "MIXTURE" and reset_rows is None and memory_rows is None:
        raise ValueError("continuous MIXTURE requires bounded memory_rows")
    burn, parts = 2 * window - 1, []
    for run, (times, y) in enumerate(_runs(segments, period)):
        if indices.max() >= y.shape[1]:
            raise ValueError("axis index exceeds feature dimension")
        step = reset_rows or len(times)
        offset = np.arange(len(times)) % step
        score = np.concatenate([_block(y[a:a + step, indices], statistic, window, memory_rows, s2)
                                for a in range(0, len(times), step)])
        parts.append((times, score, offset >= burn, np.full(len(times), run), offset))
    if not parts:
        return ScoredStream(*(np.empty(0, dtype=dtype) for dtype in (float, float, bool, int, int)))
    return ScoredStream(*(np.concatenate(column) for column in zip(*parts)))


def policy_alarms(stream, cutoff, policy):
    """Emit strict upcrossings, optionally rearming only at supported downcrossings between gaps."""
    if math.isnan(cutoff):
        raise ValueError("cutoff cannot be NaN")
    over = stream.supported & (stream.score > cutoff)
    starts = _run_bounds(stream.run)[:-1]
    if not policy.rearm_on_downcross:
        previous = np.r_[False, over[:-1]][:len(over)]
        if len(over):
            previous[starts] = False
        return stream.times[over & ~previous]
    bounds = _run_bounds(stream.run)
    alarms = []
    for lo, hi in zip(bounds[:-1], bounds[1:]):
        armed, last = True, -np.inf
        for i in np.flatnonzero(stream.supported[lo:hi]) + lo:
            if not over[i]:
                armed = True
            elif armed and stream.times[i] - last >= policy.cooldown_s:
                alarms.append(stream.times[i])
                armed, last = False, stream.times[i]
    return np.array(alarms, dtype=float)


def exposure_maxima(times, score, exposure):
    """Maxima and supported row counts over explicitly supplied closed quiet intervals [start, end].

    Exposure comes from the caller's quiet proxy, outside scoring. CAL maxima only fit cutoffs;
    HOLD block risk is conditional on the proxy exposure, and overlapping or serially dependent
    blocks of one recording carry no independent guarantee.
    """
    times, score = _ordered_times(times), np.asarray(score, dtype=float)
    exposure = _closed_intervals(exposure)
    if score.shape != times.shape or np.isnan(score).any() or np.isposinf(score).any():
        raise ValueError("score must align with times and can use -inf for unsupported rows")
    lo = np.searchsorted(times, exposure[:, 0], "left")
    hi = np.searchsorted(times, exposure[:, 1], "right")
    blocks = [score[a:b] for a, b in zip(lo, hi)]
    return (np.array([b.max(initial=-np.inf) for b in blocks], dtype=float),
            np.array([np.isfinite(b).sum() for b in blocks], dtype=int))


def strict_cutoff(maxima, alpha):
    """(cutoff, rank k) for alarms iff score > cutoff, fitted on CAL maxima only.

    k = ceil((n + 1)(1 - alpha)) with exact decimal alpha; the cutoff is the k-th smallest maximum,
    or +inf when k > n. For exchangeable CAL and new block maxima P(new > cutoff) <= alpha, ties
    conservative. Where attainable it equals pca_drift_benchmark.rank_threshold(..., "GT").
    """
    m, a = np.asarray(maxima, dtype=float), Fraction(str(alpha))
    if m.ndim != 1 or not np.isfinite(m).all() or not 0 < a < 1:
        raise ValueError("maxima must be finite and 1-D, alpha in (0, 1)")
    k = math.ceil((len(m) + 1) * (1 - a))
    return (math.inf if k > len(m) else float(np.sort(m)[k - 1])), k


def quiet_risk(maxima, cutoff):
    """(affected blocks, blocks) at a frozen strict cutoff; conditional, not an independent-block bound."""
    maxima = np.asarray(maxima, dtype=float)
    return int((maxima > cutoff).sum()), len(maxima)


def match_onsets(onsets, alarms, horizon):
    """Alarm index per sorted onset (-1 if missed), one-to-one in closed [onset, onset + horizon].
    Overlaps resolve deterministically: earlier onsets, then input order for equal onsets, take the
    earliest unused alarm."""
    onsets, alarms = _ordered_times(onsets), _ordered_times(alarms)
    if not math.isfinite(horizon) or horizon < 0:
        raise ValueError("horizon must be finite and nonnegative")
    hit, free = np.full(len(onsets), -1), 0
    for i, onset in enumerate(onsets):
        j = max(free, int(np.searchsorted(alarms, onset, "left")))
        if j < len(alarms) and alarms[j] <= onset + horizon:
            hit[i], free = j, j + 1
    return hit


def covered_onsets(stream, onsets, horizon):
    """Exposure censoring: an onset is covered when [onset, onset + horizon] lies in one run, starts
    at or after that run's first supported row, and contains a supported row."""
    onsets = _ordered_times(onsets)
    covered = np.zeros(len(onsets), dtype=bool)
    bounds = _run_bounds(stream.run)
    for lo, hi in zip(bounds[:-1], bounds[1:]):
        t = stream.times[lo:hi]
        ts = t[stream.supported[lo:hi]]
        if len(ts):
            inside = np.searchsorted(ts, onsets + horizon, "right") > np.searchsorted(ts, onsets, "left")
            covered |= (ts[0] <= onsets) & (onsets + horizon <= t[-1]) & inside
    return covered


def evaluate_recording(stream, alarms, onsets, horizon, period, elapsed_s, quiet=()):
    """Match covered onsets first, then associate spare alarms with censored onsets for precision."""
    alarms, onsets, quiet = _ordered_times(alarms), _ordered_times(onsets), _closed_intervals(quiet)
    if not (math.isfinite(period) and period > 0 and math.isfinite(elapsed_s) and elapsed_s >= 0):
        raise ValueError("period must be positive and elapsed exposure nonnegative")
    if not np.isin(alarms, stream.times[stream.supported]).all():
        raise ValueError("alarms must occur on supported timestamps")
    covered = covered_onsets(stream, onsets, horizon)
    hit = match_onsets(onsets[covered], alarms, horizon)
    covered_hits = hit[hit >= 0]
    delays = np.full(len(onsets), float(horizon))
    delays[np.flatnonzero(covered)[hit >= 0]] = alarms[covered_hits] - onsets[covered][hit >= 0]
    free = np.ones(len(alarms), dtype=bool)
    free[covered_hits] = False
    late_match = match_onsets(onsets[~covered], alarms[free], horizon)
    free[np.flatnonzero(free)[late_match[late_match >= 0]]] = False
    k = np.searchsorted(onsets, alarms, "right")
    duplicate = free & (alarms - np.r_[-np.inf, onsets][k] <= horizon)
    early = free & ~duplicate & (np.r_[onsets, np.inf][k] - alarms <= horizon)

    quiet = quiet[np.argsort(quiet[:, 0])]
    quiet_end = np.r_[-np.inf, np.maximum.accumulate(quiet[:, 1])]

    def in_quiet(t):
        return t <= quiet_end[np.searchsorted(quiet[:, 0], t, "right")]

    return dict(horizon_s=horizon, annotated=len(onsets), covered=int(covered.sum()),
                matched=int((~free).sum()), matched_covered=len(covered_hits),
                capped_delay_sum=float(delays.sum()), capped_delay_sum_covered=float(delays[covered].sum()),
                alarms=len(alarms), unmatched=int(free.sum()), duplicates=int(duplicate.sum()),
                early=int(early.sum()), other=int((free & ~duplicate & ~early).sum()),
                quiet_alarms=int(in_quiet(alarms).sum()),
                quiet_supported_s=float((stream.supported & in_quiet(stream.times)).sum() * period),
                supported_s=float(stream.supported.sum() * period), elapsed_s=float(elapsed_s))


def summarize(rows):
    """Pool additive rows of one horizon, cutoff and policy into recall, capped-delay and rate statistics."""
    if not rows or len({row["horizon_s"] for row in rows}) != 1:
        raise ValueError("summarize needs rows of one horizon")
    total = {key: sum(row[key] for row in rows) for key in rows[0] if key != "horizon_s"}
    return dict(total, horizon_s=rows[0]["horizon_s"], recordings=len(rows),
                precision=_ratio(total["matched"], total["alarms"]),
                recall_all_annotated=_ratio(total["matched_covered"], total["annotated"]),
                recall_covered=_ratio(total["matched_covered"], total["covered"]),
                capped_mean_delay_s=_ratio(total["capped_delay_sum"], total["annotated"]),
                capped_mean_delay_covered_s=_ratio(total["capped_delay_sum_covered"], total["covered"]),
                unmatched_per_supported_hour=_ratio(total["unmatched"], total["supported_s"] / 3600),
                unmatched_per_elapsed_hour=_ratio(total["unmatched"], total["elapsed_s"] / 3600),
                quiet_alarms_per_quiet_hour=_ratio(total["quiet_alarms"], total["quiet_supported_s"] / 3600))
