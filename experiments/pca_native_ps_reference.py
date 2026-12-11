import numpy as np
from scipy.special import logsumexp


CATALOGUES = ("PS_SPY_MONTHLY", "PS_EW")
CUTOFF = np.datetime64("2020-01-01", "D")
WINDOW, EDGE, MIN_CYCLE, MIN_PHASE = 8, 6, 16, 4


def equal_weight_log_levels(log_returns):
    """Return the cumulative log levels of a daily rebalanced equal-weight portfolio."""
    returns = np.asarray(log_returns, dtype=np.float64)
    if returns.ndim != 2 or returns.shape[1] == 0 or not np.isfinite(returns).all():
        raise ValueError("log_returns must be a finite 2D array with at least one column")
    with np.errstate(over="raise", invalid="raise"):
        return np.cumsum(logsumexp(returns, axis=1) - np.log(returns.shape[1]))


def _validate_ps(price, dates, spec):
    catalogue = spec.get("catalogue")
    if catalogue not in CATALOGUES:
        raise ValueError(f"unsupported catalogue: {catalogue!r}")
    if spec.get("calendar") is None or spec.get("as_of") is None:
        raise ValueError("spec requires calendar and as_of")
    as_of = np.datetime64(spec["as_of"], "D")
    if np.isnat(as_of) or as_of >= CUTOFF:
        raise ValueError("as_of must be a dated session before 2020-01-01")
    calendar = np.asarray(spec["calendar"], dtype="datetime64[D]")
    if (calendar.ndim != 1 or np.isnat(calendar).any() or np.any(calendar >= CUTOFF)
            or np.any(calendar[1:] <= calendar[:-1])):
        raise ValueError("calendar must be a strictly increasing pre-2020 session list")
    days = np.asarray(dates, dtype="datetime64[D]")
    levels = np.asarray(price, dtype=np.float64)
    if days.ndim != 1 or levels.shape != days.shape:
        raise ValueError("price and dates must be aligned 1D arrays")
    if np.isnat(days).any() or np.any(days > as_of):
        raise ValueError("dates must be finite sessions at or before as_of")
    if not np.isfinite(levels).all() or (catalogue == "PS_SPY_MONTHLY" and np.any(levels <= 0)):
        raise ValueError("levels must be finite and price levels strictly positive")
    start = int(np.searchsorted(calendar, days[0])) if days.size else 0
    if days.size and not np.array_equal(calendar[start:start + days.size], days):
        raise ValueError("dates must be a contiguous calendar slice with no missing sessions")
    return levels, days, calendar, start, as_of, catalogue == "PS_EW"


def _complete_months(levels, days, calendar, start):
    calendar_months = calendar.astype("datetime64[M]")
    months = np.unique(days.astype("datetime64[M]"))
    if np.any(np.diff(months.astype(np.int64)) != 1):
        raise ValueError("date span contains a missing month")
    out = []
    for month in months:
        first = int(np.searchsorted(calendar_months, month))
        last = int(np.searchsorted(calendar_months, month, side="right")) - 1
        if first >= start and last < start + days.size:
            out.append((month, calendar[first], calendar[last], levels[last - start]))
    return out


def _alternate(points, levels):
    out = []
    for month, kind in points:
        if out and out[-1][1] == kind:
            if kind * levels[month] > kind * levels[out[-1][0]]:
                out[-1] = (month, kind)
        else:
            out.append((month, kind))
    return out


def _candidates(levels):
    points = []
    border = max(WINDOW, EDGE)
    for month in range(border, len(levels) - border):
        window = levels[month - WINDOW:month + WINDOW + 1]
        if window.max() == window.min():
            continue
        if window.argmax() == WINDOW:
            points.append((month, 1))
        elif window.argmin() == WINDOW:
            points.append((month, -1))
    return points


def _exposed(point, edge, levels):
    month, kind = point
    return kind * levels[month] < kind * edge


def _censor_edges(points, levels):
    while True:
        count = len(points)
        if points and _exposed(points[0], levels[0], levels):
            points = points[1:]
        if points and _exposed(points[-1], levels[-1], levels):
            points = points[:-1]
        points = _alternate(points, levels)
        if len(points) == count:
            return points


def _censor_cycles(points, levels):
    while True:
        index = next((i for i in range(len(points) - 2)
                      if points[i + 2][0] - points[i][0] < MIN_CYCLE), None)
        if index is None:
            return points
        left, right = points[index], points[index + 2]
        keep = right if right[1] * levels[right[0]] > left[1] * levels[left[0]] else left
        points = _alternate(points[:index] + [keep] + points[index + 3:], levels)


def _first_short_phase(points, levels, log_level):
    for index, ((left, _), (right, _)) in enumerate(zip(points, points[1:])):
        if right - left >= MIN_PHASE:
            continue
        start, end = levels[left], levels[right]
        if log_level:
            large = end - start > np.log(1.2) or end - start < np.log(0.8)
        else:
            large = end > 1.2 * start or end < 0.8 * start
        if not large:
            return index
    return None


def date_phases(price, dates, spec):
    """Return monthly PS turns and calendar onsets from a bounded level series."""
    levels, days, calendar, start, as_of, log_level = _validate_ps(price, dates, spec)
    months = _complete_months(levels, days, calendar, start)
    closes = np.array([row[3] for row in months], dtype=np.float64)
    points = _alternate(_candidates(closes), closes)
    while True:
        points = _censor_cycles(_censor_edges(points, closes), closes)
        index = _first_short_phase(points, closes, log_level)
        if index is None:
            break
        points = _alternate(points[:index] + points[index + 2:], closes)
    rows = []
    for index, kind in points:
        month, first, last, _ = months[index]
        next_session = int(np.searchsorted(calendar, last, side="right"))
        onset = calendar[next_session] if next_session < calendar.size else None
        rows.append({"month": month, "month_first": first, "month_last": last, "onset": onset,
                     "direction": "bear" if kind == 1 else "bull", "as_of": as_of})
    return rows


MOSUM_AXES = 20
MOSUM_CHUNK = 16


def _mosum_integer(value, name, minimum):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)) or value < minimum:
        raise ValueError(f"invalid {name}: {value!r}")
    return int(value)


def _mosum_floor(value):
    if (isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating))
            or not np.isfinite(value) or value <= 0.0):
        raise ValueError("variance_floor must be finite and positive")
    return float(value)


def _mosum_frame(z_ref):
    z = np.asarray(z_ref, dtype=np.float64)
    if z.ndim != 2 or z.shape[1] != MOSUM_AXES or not np.isfinite(z).all():
        raise ValueError("expected a finite [T,20] trajectory")
    return z


def _mosum_widths(bandwidths, length):
    widths = tuple(_mosum_integer(width, "bandwidth", 2) for width in bandwidths)
    if not widths or any(right <= left for left, right in zip(widths, widths[1:])) or 2 * widths[-1] > length:
        raise ValueError(f"invalid bandwidths {widths} for T={length}")
    return widths


def _mosum_prefixes(paths):
    size, length, axes = paths.shape
    centered = paths - paths.mean(axis=1, keepdims=True)
    sums = np.zeros((size, length + 1, axes))
    squares = np.zeros_like(sums)
    np.cumsum(centered, axis=1, out=sums[:, 1:])
    np.cumsum(np.square(centered), axis=1, out=squares[:, 1:])
    return sums, squares


def _mosum_kernel(sums, squares, width, floor):
    span = sums.shape[1] - 2 * width
    middle = slice(width, width + span)
    left = sums[:, middle] - sums[:, :span]
    right = sums[:, 2 * width:] - sums[:, middle]
    left_ss = squares[:, middle] - squares[:, :span] - np.square(left) / width
    right_ss = squares[:, 2 * width:] - squares[:, middle] - np.square(right) / width
    variance = (left_ss + right_ss) / (2 * (width - 1))
    squared = (width / 2) * np.square((right - left) / width) / np.maximum(variance, floor)
    return np.stack((squared.sum(axis=-1), squared.max(axis=-1)), axis=-1)


def mosum_statistics(z_ref, bandwidths, variance_floor):
    """Return dense and sparse scores on the legal support of each bandwidth."""
    z = _mosum_frame(z_ref)
    widths = _mosum_widths(bandwidths, len(z))
    floor = _mosum_floor(variance_floor)
    out = np.full((len(widths), len(z), 2), np.nan)
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        sums, squares = _mosum_prefixes(z[None])
        for row, width in enumerate(widths):
            out[row, width:len(z) - width + 1] = _mosum_kernel(sums, squares, width, floor)[0]
    return out


def select_mosum_events(statistics, bandwidths, bounds, exclusion_radius):
    """Select strict crossings by severity and return distinct onsets in date order."""
    stats = np.asarray(statistics, dtype=np.float64)
    if stats.ndim != 3 or stats.shape[2] != 2 or np.isinf(stats).any():
        raise ValueError("statistics must be [G,T,2] with finite scores or NaN")
    widths = _mosum_widths(bandwidths, stats.shape[1])
    if stats.shape[0] != len(widths):
        raise ValueError("statistics/bandwidths mismatch")
    thresholds = np.asarray(bounds, dtype=np.float64)
    if thresholds.shape != (2,) or not np.isfinite(thresholds).all() or np.any(thresholds <= 0):
        raise ValueError("MODEL_DEGENERATE: bounds must be finite and positive")
    radius = _mosum_integer(exclusion_radius, "exclusion_radius", 0)
    best = {}
    for scale, onset, family in zip(*np.nonzero(stats > thresholds), strict=True):
        width, onset, family = widths[scale], int(onset), int(family)
        if not width <= onset <= stats.shape[1] - width:
            raise ValueError("crossing outside the bandwidth support")
        score = float(stats[scale, onset, family])
        threshold = float(thresholds[family])
        severity = score / threshold
        if not np.isfinite(severity):
            raise ValueError("MODEL_DEGENERATE: non-finite crossing severity")
        key = (-severity, onset, width, family)
        if onset not in best or key < best[onset][0]:
            row = {"index": onset, "bandwidth": width, "statistic": "DS"[family], "score": score,
                   "threshold": threshold, "severity": severity}
            best[onset] = (key, row)
    keep = []
    blocked = np.zeros(stats.shape[1], dtype=bool)
    for _, row in sorted(best.values(), key=lambda item: item[0]):
        onset = row["index"]
        if not blocked[onset]:
            keep.append(row)
            blocked[max(0, onset - radius):onset + radius + 1] = True
    return sorted(keep, key=lambda row: row["index"])


def date_mean_mosum(z_ref, dates, spec, seed):
    """Calibrate the two block-surrogate maxima and date retrospective changes in mean."""
    z = _mosum_frame(z_ref)
    days = np.asarray(dates)
    if (days.shape != (len(z),) or days.dtype != np.dtype("datetime64[D]") or np.isnat(days).any()
            or np.any(days[1:] <= days[:-1]) or np.any(days >= CUTOFF)):
        raise ValueError("dates must be strictly increasing pre-2020 sessions of dtype datetime64[D]")
    widths = _mosum_widths(spec["mosum_bandwidths"], len(z))
    floor = _mosum_floor(spec["variance_floor"])
    count = _mosum_integer(spec["surrogates"], "surrogates", 39)
    block = _mosum_integer(spec["block"], "block", 1)
    radius = _mosum_integer(spec["exclusion_radius"], "exclusion_radius", 0)
    rank = count - (count + 1) // 40
    if _mosum_integer(spec["strict_sorted_index"], "strict_sorted_index", 0) != rank:
        raise ValueError(f"strict_sorted_index must equal {rank}")
    generator = np.random.Generator(np.random.PCG64(seed))
    block_ids = np.arange(len(z)) // min(block, len(z))
    signs = 2 * generator.integers(0, 2, size=(count, block_ids[-1] + 1), dtype=np.int8) - 1
    maxima = np.full((count, 2), -np.inf)
    try:
        observed = mosum_statistics(z, widths, floor)
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            centered = z - z.mean(axis=0)
            for start in range(0, count, MOSUM_CHUNK):
                stop = min(start + MOSUM_CHUNK, count)
                batch = signs[start:stop, block_ids, None] * centered[None]
                sums, squares = _mosum_prefixes(batch)
                for width in widths:
                    scores = _mosum_kernel(sums, squares, width, floor)
                    np.maximum(maxima[start:stop], scores.max(axis=1), out=maxima[start:stop])
    except FloatingPointError as error:
        raise ValueError("MODEL_DEGENERATE: non-finite MOSUM arithmetic") from error
    if not np.isfinite(maxima).all():
        raise ValueError("MODEL_DEGENERATE: non-finite surrogate maxima")
    bounds = np.sort(maxima, axis=0)[rank]
    events = select_mosum_events(observed, widths, bounds, radius)
    for row in events:
        onset, width = row["index"], row["bandwidth"]
        row.update(date=days[onset], as_of=days[-1], support=(onset - width, onset + width))
    return {"events": events, "maxima": maxima, "bounds": bounds, "rank": rank}
