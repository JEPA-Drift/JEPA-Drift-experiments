"""C04 secondary scores: adjacent, fixed-reference and bounded-memory arms on frozen codes.

score_arm(arm, fit, codes, reference=None) takes one block of one view, raw frozen codes
(base, sign, tick, dim) with both signs and eight columns, and maps them by the NORM-fitted
DIAGONAL transform of B02. It fits, calibrates and draws nothing and receives no onset.

Window arms, for w in 16, 32, 64 at each one-based tick t >= 128, as in IA C04:
    score = max over w of (w / 2) |mean of rows t - w + 1 .. t  -  comparison mean|^2
ADJACENT compares with rows t - 2w + 1 .. t - w. INDEPENDENT_REFERENCE compares with the first w
of exactly 64 extra rows per signed path, fixed over time. PREFIX_REFERENCE compares with the
first w rows of the same path and takes no extra row. Its recent blocks start at tick 65 or later.
That the extra rows are independent and unshifted is declared by the caller, not checked here.

Page arms, with the increments of DIAGONAL_LR_JS in B03, each from strictly earlier rows:
    PAGE_HISTORICAL      w in 16, 32, 64, 128 from tick 65, the B03 source score itself
    PAGE_MATCHED         w in 16, 32, 64 from tick 65
    PAGE_MATCHED_COMMON  w in 16, 32, 64 with the state at 0 before tick 128
    PAGE_BOUNDED_COMMON  as PAGE_MATCHED_COMMON, but no sum has more than 64 increments
The bounded score at tick t is the largest sum of increments s .. t over w and over the starts
s >= max(128, t - 63), or 0. An increment is estimated from the 64 rows before it, so the score
reads rows t - 127 .. t at most. Through tick 191 it equals PAGE_MATCHED_COMMON.
The last three arms take every mean from its own 64-row block, so no earlier row enters even by
rounding. They agree with the global prefix sums of B03 up to rounding.

Output: path and valid are (base, sign, tick). Before ARMS[arm].first_tick, path is -inf and
valid is False. If the arithmetic overflows, that path alone is NaN and not valid from then on.
monitor.first_alarms reads both conventions. Each arm needs its own calibration, and an equal
alpha does not make two risks equal. The common clock starts two ticks after the first changed
tick, 126, which stays the origin of the outcome accounting.
"""
import time
from types import MappingProxyType
from typing import NamedTuple, Optional

import numpy as np

from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03_scores as kernels

SIGNS, CODE_DIM, REFERENCE_ROWS = 2, 8, 64
WIDTHS, COMMON_TICK, SUFFIX = (16, 32, 64), 128, 64


class Arm(NamedTuple):
    """Widths, first scored one-based tick, extra rows per signed path and longest Page sum."""
    widths: tuple
    first_tick: int
    extra_rows: int = 0
    suffix: Optional[int] = None


WINDOW_ARMS = ADJACENT, INDEPENDENT, PREFIX = (
    "ADJACENT", "INDEPENDENT_REFERENCE", "PREFIX_REFERENCE")
PAGE_ARMS = PAGE_HISTORICAL, PAGE_MATCHED, PAGE_COMMON, PAGE_BOUNDED = (
    "PAGE_HISTORICAL", "PAGE_MATCHED", "PAGE_MATCHED_COMMON", "PAGE_BOUNDED_COMMON")
ARMS = MappingProxyType({
    ADJACENT: Arm(WIDTHS, COMMON_TICK),
    INDEPENDENT: Arm(WIDTHS, COMMON_TICK, extra_rows=REFERENCE_ROWS),
    PREFIX: Arm(WIDTHS, COMMON_TICK),
    PAGE_HISTORICAL: Arm(kernels.WINDOWS, kernels.FIRST_TICK),
    PAGE_MATCHED: Arm(WIDTHS, kernels.FIRST_TICK),
    PAGE_COMMON: Arm(WIDTHS, COMMON_TICK),
    PAGE_BOUNDED: Arm(WIDTHS, COMMON_TICK, suffix=SUFFIX)})


def _mapped(fit, codes):
    """(paths, rows, active) DIAGONAL codes of (base, sign, rows, dim) codes, in row order."""
    mapped = b02.diagonal(fit, codes)
    return mapped.reshape(-1, *mapped.shape[2:])


def _prefix(rows):
    """First 64 rows of every path, refused if a recent block of any scored tick reaches them."""
    spec = ARMS[PREFIX]
    earliest = spec.first_tick - max(spec.widths) + 1
    if earliest <= REFERENCE_ROWS:
        raise ValueError(f"a recent block starts at tick {earliest}, inside the reference prefix")
    return rows[:, :REFERENCE_ROWS]


def _extra(arm, fit, reference, shape):
    """Mapped extra rows of an arm that declares them; every other arm refuses them."""
    rows = ARMS[arm].extra_rows
    expected = (*shape[:2], rows, shape[3]) if rows else None
    found = None if reference is None else np.shape(reference)
    if found != expected:
        raise ValueError(f"{arm} takes reference rows of shape {expected}, got {found}")
    if reference is None:
        return None
    pool = _mapped(fit, reference)
    if not np.isfinite(pool).all():
        raise ValueError("reference rows must be finite")
    return pool


def _window_scores(arm, rows, pool):
    """(paths, scored ticks) joint maximum of one window arm."""
    spec, members = ARMS[arm], []
    for width in spec.widths:
        means = np.lib.stride_tricks.sliding_window_view(rows, width, axis=1).mean(axis=-1)
        recent = means[:, spec.first_tick - width:]
        if arm == ADJACENT:
            other = means[:, spec.first_tick - 2 * width:-width]
        else:
            other = pool[:, :width].mean(axis=1, keepdims=True)
        members.append(width / 2 * np.sum((recent - other) ** 2, axis=-1))
    return np.maximum.reduce(members)


def _bank_increments(rows, widths):
    """(widths, ticks - 64) B03 increments of one path, each from its own row and the 64 before."""
    blocks = np.lib.stride_tricks.sliding_window_view(rows, kernels.MEMORY + 1, axis=0)
    blocks = blocks.transpose(0, 2, 1)
    prefix = np.zeros(blocks.shape)
    np.cumsum(blocks[:, :-1], axis=1, out=prefix[:, 1:])
    variance = kernels._past_variance(rows)[:, None]
    return np.stack([kernels._increments(blocks, prefix, variance, width)[:, 0]
                     for width in widths])


def _bounded_page(increments, longest):
    """Largest sum of the last 1 to longest increments up to each tick, or 0 if none is above."""
    total, best = np.zeros_like(increments), np.zeros_like(increments)
    ticks = increments.shape[1]
    for lag in range(min(longest, ticks)):
        total[:, lag:] += increments[:, :ticks - lag]
        best[:, lag:] = np.maximum(best[:, lag:], total[:, lag:])
    return best


def _page_scores(arm, rows):
    """(scored ticks,) joint Page score of one path, from state 0 before the first tick."""
    spec = ARMS[arm]
    increments = _bank_increments(rows, spec.widths)[:, spec.first_tick - kernels.FIRST_TICK:]
    if spec.suffix is None:
        return kernels._page(increments).max(axis=0)
    return _bounded_page(increments, spec.suffix).max(axis=0)


def score_arm(arm, fit, codes, reference=None):
    """ArmScore (base, sign, tick) of one arm on raw codes (base, sign, tick, dim) of one view.

    reference holds the raw (base, sign, 64, dim) codes of INDEPENDENT_REFERENCE, mapped by the
    same fit. It is required there and refused everywhere else.
    """
    if arm not in ARMS:
        raise ValueError(f"arm must be one of {tuple(ARMS)}, got {arm!r}")
    spec, shape = ARMS[arm], np.shape(codes)
    if (len(shape) != 4 or shape[1] != SIGNS or shape[2] < COMMON_TICK
            or shape[3] != CODE_DIM):
        raise ValueError(f"codes must be (base, {SIGNS}, at least {COMMON_TICK} ticks, "
                         f"{CODE_DIM}), got {shape}")
    pool = _extra(arm, fit, reference, shape)
    rows = kernels._checked(kernels.DIAGONAL, _mapped(fit, codes))
    path, start = np.full(rows.shape[:2], -np.inf), spec.first_tick - 1
    with np.errstate(over="ignore", invalid="ignore"):
        if arm in WINDOW_ARMS:
            pool = _prefix(rows) if arm == PREFIX else pool
            path[:, start:] = _window_scores(arm, rows, pool)
        elif arm == PAGE_HISTORICAL:
            path[:, start:] = kernels.score_arm(kernels.DIAGONAL, rows).path[:, start:]
        else:
            path[:, start:] = np.stack([_page_scores(arm, one) for one in rows])
    failed = np.logical_or.accumulate(~np.isfinite(path[:, start:]), axis=1)
    path[:, start:][failed] = np.nan
    valid = np.zeros(path.shape, dtype=bool)
    valid[:, start:] = ~failed
    return kernels.ArmScore(path.reshape(shape[:3]), valid.reshape(shape[:3]))


def profile(fit, codes, reference):
    """Wall seconds of every arm on one DEV or synthetic block; no score is kept."""
    timings = []
    for arm, spec in ARMS.items():
        started = time.perf_counter()
        score_arm(arm, fit, codes, reference if spec.extra_rows else None)
        timings.append({
            "arm": arm, "n_base": len(codes), "n_path": len(codes) * SIGNS,
            "ticks": np.shape(codes)[2], "first_tick": spec.first_tick,
            "extra_reference_rows": spec.extra_rows, "seconds": time.perf_counter() - started})
    return timings


def projected_seconds(timings, n_base):
    """Seconds of all arms on n_base bases of one view and condition, at the profiled rate."""
    return sum(row["seconds"] / row["n_base"] for row in timings) * n_base


def attained_clock(scores):
    """(base, sign) first valid one-based tick of an ArmScore, 0 for a path without any."""
    return np.where(scores.valid.any(axis=-1), scores.valid.argmax(axis=-1) + 1, 0)


def monitor_rows_read(arm, tick):
    """(first, last) one-based monitor ticks that may enter the score of one arm at one tick.

    The prefix control also reads ticks 1 to 64, which are its fixed reference.
    """
    spec = ARMS[arm]
    if tick < spec.first_tick:
        raise ValueError(f"{arm} has no score before tick {spec.first_tick}, got {tick}")
    if arm in WINDOW_ARMS:
        reach = max(spec.widths) * (2 if arm == ADJACENT else 1)
        return tick - reach + 1, tick
    memory = max(kernels.MEMORY, *spec.widths)
    oldest = spec.first_tick if spec.suffix is None else max(
        spec.first_tick, tick - spec.suffix + 1)
    return max(1, oldest - memory), tick
