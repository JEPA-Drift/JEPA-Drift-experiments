"""Whitened finite-direction onset scores: a start mixture with unstarted capital and a fixed-start comparator."""
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

from experiments.ia_day_design import K20, K97, read_only
from experiments.ia_day_prior_lr import SIZES, TOLERANCE, FinitePrior, make_prior, mixture_log_lr

SOURCE_SIZE, EXTENDED_SIZE = SIZES
NESTED_SIZES, WIDTHS = (16, SOURCE_SIZE), (K20, K97)
START_MIXTURE, FIXED_START = "START_MIXTURE", "FIXED_START"
KNOWN_NULL, FIT_WHITENED = "KNOWN_NULL_WHITENED", "INDEPENDENT_FIT_WHITENED"
ARM_ACCESS = MappingProxyType({
    START_MIXTURE: "ONLINE: DIRECTION AND START PRIORS FIXED IN ADVANCE; NEVER THE TRUE ONSET OR DIRECTION",
    FIXED_START: "COMPARATOR: ONSET-PRIVILEGED WHEN SET TO THE TRUE ONSET; NEVER THE TRUE DIRECTION"})
INPUT_READING = MappingProxyType({
    KNOWN_NULL: "EXACT LOG LR ONLY IF ROWS ARE TRULY IID N(0, I) UNDER THE NULL; THE TAG DOES NOT VERIFY IT",
    FIT_WHITENED: "WORKING SCORE ON ROWS WHITENED BY AN INDEPENDENT FIT; NO MEAN-ONE CLAIM; NEEDS EMPIRICAL CAL"})
CONTRACT = MappingProxyType(dict(
    shapes="ROWS (PATHS, TICKS, DIM); SCORES (PATHS, TICKS); COLUMN T - 1 HOLDS ONE-BASED TICK T",
    start="THE ROW OF TICK S IS THE FIRST ONE SCORED BY START S",
    weights="FIXED PRODUCT WEIGHTS; AN UNOPENED START KEEPS UNIT CAPITAL; WEIGHTS ARE NEVER RENORMALIZED",
    provenance="THE INPUT TAG IS A CALLER DECLARATION; IT NEVER CHANGES A SCORE AND NOTHING IS FITTED HERE",
    historical_max="IA_DAY_INFORMATION_RUN.SCAN_PATH IS A SEPARATE EMPIRICAL DIAGNOSTIC, NOT A CAPITAL"))


@dataclass(frozen=True, eq=False)
class StartPrior:
    """Distinct one-based start ticks (S,) up to a finite horizon with positive weights (S,) that sum to one."""
    ticks: np.ndarray
    weights: np.ndarray
    horizon: int

    def __post_init__(self):
        ticks, weights, horizon = np.array(self.ticks), np.array(self.weights, dtype=float), self.horizon
        if isinstance(horizon, bool) or not isinstance(horizon, (int, np.integer)) or horizon < 1:
            raise ValueError(f"horizon must be a positive integer, got {horizon!r}")
        if ticks.dtype.kind not in "iu" or ticks.ndim != 1 or ticks.size == 0 or weights.shape != ticks.shape:
            raise ValueError("starts need nonempty integer ticks (S,) with one weight each")
        if ticks.min() < 1 or ticks.max() > horizon or len(np.unique(ticks)) != ticks.size:
            raise ValueError(f"start ticks must be distinct and lie in [1, {horizon}]")
        if not (weights > 0.0).all() or not abs(weights.sum() - 1.0) <= TOLERANCE:
            raise ValueError("start weights must be positive and sum to one")
        order = np.argsort(ticks)
        object.__setattr__(self, "ticks", read_only(ticks[order].astype(np.int64)))
        object.__setattr__(self, "weights", read_only(weights[order]))
        object.__setattr__(self, "horizon", int(horizon))

    def unopened_weight(self, count):
        """(count,) total weight of the starts still unopened at ticks 1..count, exactly one before the first."""
        tail = np.minimum(np.append(np.cumsum(self.weights[::-1])[::-1], 0.0), 1.0)
        tail[0] = 1.0
        return tail[np.searchsorted(self.ticks, np.arange(1, count + 1), side="right")]


@dataclass(frozen=True, eq=False)
class OnsetScores:
    """Natural-log capital (paths, ticks), unopened start weight (ticks,), arm and declared input tag."""
    log_capital: np.ndarray
    unopened_weight: np.ndarray
    arm: str
    input_tag: str

    @property
    def access(self):
        """What the arm may read."""
        return ARM_ACCESS[self.arm]

    @property
    def reading(self):
        """How to interpret the score given its declared input tag."""
        return INPUT_READING[self.input_tag]


def _checked_rows(rows, directions, horizon, input_tag):
    if input_tag not in tuple(INPUT_READING):
        raise ValueError(f"input_tag must be one of {tuple(INPUT_READING)}, got {input_tag!r}")
    rows = np.asarray(rows)
    if rows.dtype.kind not in "iuf" or rows.ndim != 3 or rows.size == 0:
        raise ValueError("rows must be a nonempty real array (paths, ticks, dim)")
    if rows.shape[1] > horizon or rows.shape[2] != directions.shifts.shape[1]:
        raise ValueError(f"rows {rows.shape} need at most {horizon} ticks and width {directions.shifts.shape[1]}")
    rows = rows.astype(float)
    with np.errstate(over="ignore", invalid="ignore"):
        bound = np.abs(rows).sum(axis=1) @ np.abs(directions.shifts).T + rows.shape[1] * directions.j
    if not np.isfinite(rows).all() or not np.isfinite(bound).all():
        raise ValueError("rows and their accumulated log factors must be finite")
    return rows


def start_mixture_score(rows, directions, starts, *, input_tag):
    """Online log capital of the product start and direction mixture, with unit capital for every unopened start."""
    rows = _checked_rows(rows, directions, starts.horizon, input_tag)
    paths, count, _ = rows.shape
    shifts, log_prior = directions.shifts, np.log(directions.weights)
    drift = 0.5 * np.sum(shifts * shifts, axis=1)
    opening = dict(zip(starts.ticks.tolist(), np.log(starts.weights).tolist()))
    unopened = starts.unopened_weight(count)
    opened, path = np.full((paths, len(shifts)), -np.inf), np.empty((paths, count))
    for tick in range(1, count + 1):
        if tick in opening:
            opened = np.logaddexp(opened, opening[tick])
        opened = opened + (rows[:, tick - 1] @ shifts.T - drift)
        total = np.logaddexp.reduce(opened + log_prior, axis=1)
        if unopened[tick - 1] > 0.0:
            total = np.logaddexp(total, np.log(unopened[tick - 1]))
        path[:, tick - 1] = total
    return OnsetScores(read_only(path), read_only(unopened), START_MIXTURE, input_tag)


def fixed_start_score(rows, directions, start, horizon, *, input_tag):
    """Log capital of the direction mixture from one supplied one-based start, zero before it."""
    starts = StartPrior([start], [1.0], horizon)
    rows = _checked_rows(rows, directions, starts.horizon, input_tag)
    first, path = int(starts.ticks[0]) - 1, np.zeros(rows.shape[:2])
    days = np.arange(1, rows.shape[1] - first + 1)
    if days.size:
        path[:, first:] = mixture_log_lr(np.cumsum(rows[:, first:], axis=1), days, directions)
    unopened = starts.unopened_weight(rows.shape[1])
    return OnsetScores(read_only(path), read_only(unopened), FIXED_START, input_tag)


def _check_width(width):
    if width not in WIDTHS:
        raise ValueError(f"width must be one of {WIDTHS}, got {width!r}")


def nested_prior(width, j, size):
    """Uniform prior on the first 16 or all 64 directions of the historical 64-entry source at common J."""
    _check_width(width)
    if size not in NESTED_SIZES:
        raise ValueError(f"size must be one of {NESTED_SIZES}, got {size!r}")
    return FinitePrior(make_prior(width, j, SOURCE_SIZE).shifts[:size], np.full(size, 1.0 / size))


def held_out_shifts(width, j):
    """Read-only (192, K) same-J shifts at entries 65..256 of the historical construction, outside the 64."""
    _check_width(width)
    source = make_prior(width, j, SOURCE_SIZE).shifts
    held_out = make_prior(width, j, EXTENDED_SIZE).shifts[SOURCE_SIZE:]
    cosine = held_out @ source.T / (2.0 * j)
    if not cosine.max() < 1.0 - 1e-6:
        raise ValueError("a held-out direction coincides with a dictionary direction")
    return held_out
