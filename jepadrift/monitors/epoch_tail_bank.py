"""NumPy-only joint calibration of channel score paths in empirical null-epoch tail units (ticks are one-based).

Map: the running maximum x of a channel gets survival (1 + #{its SCORE_FIT epoch maxima >= x}) / (m + 1).
Statistic: the maximum over channels of -log survival. It saturates at log(m + 1) and is never extrapolated.
Scope: the joint cutoff is marginal over exchangeable CAL and new null epochs, given an independent SCORE_FIT.
No channel independence is used. Neither a survival nor the statistic is an e-value or an anytime boundary.
"""
import hashlib
import json
import math
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType

import numpy as np

AXES = ("paths", "ticks", "channels")
SEQUENCE = (
    "fit_tail_map on SCORE_FIT", "fit_joint_threshold or fit_member_thresholds on fresh CAL",
    "seal the map and every cutoff", "first_crossings or first_member_crossings on new epochs")
OPERATORS = MappingProxyType(dict(
    survival_count=">=", joint_crossing=">", member_crossing="> in any channel"))
WARM_UP = "ticks before the first scored tick are never read; returned paths hold 0.0 there and cannot cross"


@dataclass(frozen=True)
class ScoringClock:
    """One-based inclusive scored ticks; a complete path has exactly `last` ticks, a prefix at least `first`."""
    first: int
    last: int

    def __post_init__(self):
        if type(self.first) is not int or type(self.last) is not int or not 1 <= self.first <= self.last:
            raise ValueError("the clock needs integers 1 <= first <= last")


@dataclass(frozen=True, eq=False)
class EpochTailMap:
    """Sorted SCORE_FIT epoch maxima, shaped (fit epochs, channels), with their clock and channel order."""
    clock: ScoringClock
    channels: tuple[str, ...]
    sorted_maxima: np.ndarray

    @property
    def fit_epochs(self):
        """Number m of independent SCORE_FIT epochs."""
        return len(self.sorted_maxima)

    @property
    def levels(self):
        """(m + 1,) tail unit of 0..m fitted maxima at or above the score: log(m + 1) first, exactly 0 last."""
        return np.log((self.fit_epochs + 1.0) / np.arange(1.0, self.fit_epochs + 2.0))

    def raw_cutoffs(self, cutoff):
        """(channels,) raw scores to exceed strictly for a unit above cutoff >= 0; inf where saturation forbids it."""
        if not cutoff >= 0.0:
            raise ValueError("a tail-unit cutoff must be nonnegative")
        reachable = int((self.levels > cutoff).sum())
        if reachable == 0:
            return np.full(len(self.channels), np.inf)
        return self.sorted_maxima[self.fit_epochs - reachable].copy()

    def sha256(self):
        """Digest of the clock, the channel order and the fitted maxima."""
        head = json.dumps([self.clock.first, self.clock.last, *self.channels])
        return hashlib.sha256(head.encode() + self.sorted_maxima.astype("<f8").tobytes()).hexdigest()


@dataclass(frozen=True)
class StrictThreshold:
    """Cutoff of the rule score > cutoff: the rank-th smallest of n_cal epoch maxima, inf when rank > n_cal."""
    cutoff: float
    rank: int
    n_cal: int
    level: Fraction

    @property
    def attainable(self):
        """Whether the strict rank exists among the CAL epochs."""
        return self.rank <= self.n_cal


def _scored(values, clock, ndim, complete=False):
    array = np.asarray(values)
    if array.dtype.kind not in "iuf" or array.ndim != ndim or array.size == 0:
        raise ValueError(f"need a nonempty real array with axes {AXES[:ndim]}, got {array.dtype} {array.shape}")
    least = clock.last if complete else clock.first
    if not least <= array.shape[1] <= clock.last:
        raise ValueError(f"the tick axis must have {least}..{clock.last} entries, got {array.shape[1]}")
    scored = array[:, clock.first - 1:].astype(np.float64)
    if not np.isfinite(scored).all():
        raise ValueError("scored ticks must be finite")
    return scored


def _with_warm_up(scored, clock):
    return np.pad(scored, ((0, 0), (clock.first - 1, 0), *((0, 0),) * (scored.ndim - 2)))


def _level(alpha):
    level = Fraction(str(alpha))
    if not 0 < level < 1:
        raise ValueError("alpha must lie strictly between 0 and 1")
    return level


def _strict_threshold(maxima, level):
    n = len(maxima)
    rank = math.ceil((n + 1) * (1 - level))
    return StrictThreshold(math.inf if rank > n else float(np.sort(maxima)[rank - 1]), rank, n, level)


def epoch_maxima(scores, clock):
    """(paths, channels) raw maxima of complete (paths, ticks, channels) score paths over the scored ticks."""
    return _scored(scores, clock, 3, complete=True).max(axis=1)


def fit_tail_map(score_fit, clock, channels):
    """Fit one sorted null-epoch maximum distribution per named channel on complete SCORE_FIT paths only."""
    maxima, channels = np.sort(epoch_maxima(score_fit, clock), axis=0), tuple(channels)
    if len(channels) != maxima.shape[1] or len(set(channels)) != len(channels):
        raise ValueError("channels must give one distinct name per entry of the channel axis")
    maxima.setflags(write=False)
    return EpochTailMap(clock, channels, maxima)


def tail_units(scores, tail_map):
    """(paths, ticks, channels) -log survival of each causal running maximum; complete paths or prefixes."""
    running = np.maximum.accumulate(_scored(scores, tail_map.clock, 3), axis=1)
    if running.shape[2] != len(tail_map.channels):
        raise ValueError(f"the channel axis must follow {tail_map.channels}")
    at_or_above = np.stack([
        tail_map.fit_epochs - np.searchsorted(fitted, running[..., j], side="left")
        for j, fitted in enumerate(tail_map.sorted_maxima.T)], axis=-1)
    return _with_warm_up(tail_map.levels[at_or_above], tail_map.clock)


def joint_path(scores, tail_map):
    """(paths, ticks) maximum over channels of the tail units, nondecreasing within each path."""
    return tail_units(scores, tail_map).max(axis=2)


def scaled_path(scores, multipliers, clock):
    """(paths, ticks) running maximum over channels of raw scores times fixed positive multipliers; a control."""
    scored, factors = _scored(scores, clock, 3), np.asarray(multipliers, dtype=np.float64)
    if factors.shape != scored.shape[2:] or not (np.isfinite(factors) & (factors > 0.0)).all():
        raise ValueError("multipliers must give one positive finite value per channel")
    return _with_warm_up(np.maximum.accumulate((scored * factors).max(axis=2), axis=1), clock)


def fit_joint_threshold(path, clock, alpha):
    """One strict cutoff at level alpha from the maxima of complete (paths, ticks) CAL statistics."""
    return _strict_threshold(_scored(path, clock, 2, complete=True).max(axis=1), _level(alpha))


def fit_member_thresholds(scores, clock, alpha):
    """One strict raw cutoff per channel at level alpha / J; a union bound covers the J members together."""
    maxima = epoch_maxima(scores, clock)
    level = _level(alpha) / maxima.shape[1]
    return tuple(_strict_threshold(values, level) for values in maxima.T)


def _first_ticks(crossed, clock):
    return np.where(crossed.any(axis=1), crossed.argmax(axis=1) + clock.first, -1)


def first_crossings(path, threshold, clock):
    """(paths,) first scored one-based tick with path > cutoff strictly, else -1."""
    return _first_ticks(_scored(path, clock, 2) > threshold.cutoff, clock)


def first_member_crossings(scores, thresholds, clock):
    """(paths,) first scored one-based tick at which any channel strictly exceeds its own cutoff, else -1."""
    scored, cutoffs = _scored(scores, clock, 3), np.array([threshold.cutoff for threshold in thresholds])
    if cutoffs.shape != scored.shape[2:]:
        raise ValueError("need one threshold per channel")
    return _first_ticks((scored > cutoffs).any(axis=2), clock)
