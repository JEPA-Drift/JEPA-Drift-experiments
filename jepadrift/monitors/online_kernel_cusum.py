"""NumPy port of the SongWei-GT online kernel CUSUM scan statistic (MIT, Copyright (c) 2023 SongWei-GT).

Source: https://github.com/SongWei-GT/online_kernel_cusum/tree/8883604962821fde7b8af1da7de2585ef1c1dcfc
Ported: online_kernel_cusum.m, Eh_square.m, Covariance_h.m and EuDist2.m (squared distances, by direct differences).
Notice: online_kernel_cusum.LICENSE, beside this module. Not upstream: the FIT median bandwidth and the refusals."""
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

FIT_MEDIAN = "median pairwise Euclidean distance of the FIT rows (campaign choice, not upstream)"
CONVENTIONS = MappingProxyType(dict(
    clock="score t reads the last B = max(block_sizes) rows of FIT then monitor up to monitored row t, no later row",
    reference="with M FIT rows and N blocks: FIT[M - (N + 1)B + 1 : M - B + 1] in order, N blocks of B rows",
    warm_start="the last B - 1 FIT rows; the first B - 1 scores therefore still contain clean FIT rows",
    feasibility="M >= max(6, (N + 1)B - 1); block sizes are integers >= 2 in any order",
    statistic="per size b, trailing b by b sub-blocks, off-diagonal U-statistic, mean over N, over sqrt(variance)",
    outputs="the maximum over block sizes, then the statistic of the last supplied block size",
    variance="(Eh2 / N + (1 - 1 / N) Covh) / C(b, 2); contiguous FIT quarters and sixths, means over n, no shuffle",
    refusal="Covh is a signed sample moment, so the variance can be nonpositive: ValueError, never a floor or ridge",
    access="every fitted quantity comes from the caller's independent clean FIT; no label, onset or monitor row",
    calibration="no alarm threshold and no average run length claim; calibrate empirically"))


@dataclass(frozen=True, eq=False)
class KernelCusumFit:
    """FIT-only state: (sizes,) variances, (N, B, d) reference blocks, (B - 1, d) warm start, declared bandwidth."""
    block_sizes: tuple
    bandwidth: float
    bandwidth_source: str
    variance: np.ndarray
    blocks: np.ndarray
    warm_start: np.ndarray


def _rows(name, values):
    array = np.asarray(values)
    if array.dtype.kind not in "iuf" or array.ndim != 2 or array.size == 0:
        raise ValueError(f"{name} must be a nonempty real (rows, dimensions) array")
    array = array.astype(np.float64)
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must be finite")
    return array


def _count(name, value, least):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < least:
        raise ValueError(f"{name} must be an integer >= {least}, got {value!r}")
    return int(value)


def _bandwidth(fit, value, provenance):
    if value is None:
        if provenance is not None:
            raise ValueError("bandwidth_provenance describes a fixed bandwidth only")
        # ponytail: all M(M - 1)/2 FIT pairs are held at once; subsample FIT if M outgrows a few thousand rows
        with np.errstate(over="ignore"):
            gaps = [np.sqrt(np.sum((fit[i + 1:] - fit[i]) ** 2, axis=-1)) for i in range(len(fit) - 1)]
        value, source = np.median(np.concatenate(gaps)), FIT_MEDIAN
    elif not isinstance(provenance, str) or not provenance.strip():
        raise ValueError("a fixed bandwidth needs a nonblank bandwidth_provenance")
    else:
        source = f"fixed: {provenance}"
    number = isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool)
    if not number or not 0.0 < value < np.inf:
        raise ValueError(f"bandwidth must be a strictly positive finite number, got {value!r}")
    return float(value), source


def _kernel(a, b, bandwidth):
    try:
        with np.errstate(over="raise", divide="raise", invalid="raise"):
            return np.exp(-np.sum((a - b) ** 2, axis=-1) / (2.0 * bandwidth * bandwidth))
    except FloatingPointError as error:
        raise ValueError("rows and bandwidth must give finite scaled squared distances") from error


def _core(x, x_p, y, y_p, bandwidth):
    agree = _kernel(x, x_p, bandwidth) + _kernel(y, y_p, bandwidth)
    return agree - _kernel(x, y_p, bandwidth) - _kernel(x_p, y, bandwidth)


def _moments(fit, bandwidth):
    quarter, sixth = len(fit) // 4, len(fit) // 6
    squared = np.mean(_core(*fit[:4 * quarter].reshape(4, quarter, -1), bandwidth) ** 2)
    x, x_p, y, y_p, x_pp, x_ppp = fit[:6 * sixth].reshape(6, sixth, -1)
    first, second = _core(x, x_p, y, y_p, bandwidth), _core(x_pp, x_ppp, y, y_p, bandwidth)
    return squared, np.mean(first * second) - np.mean(first) * np.mean(second)


def fit_kernel_cusum(fit, *, block_sizes, reference_blocks, bandwidth=None, bandwidth_provenance=None):
    """Return the FIT-only blocks, bandwidth and author variances, or raise ValueError under CONVENTIONS."""
    fit = _rows("fit", fit)
    sizes = tuple(_count("block size", size, 2) for size in block_sizes)
    if not sizes:
        raise ValueError("block_sizes must not be empty")
    count, width = _count("reference_blocks", reference_blocks, 1), max(sizes)
    needed = max(6, (count + 1) * width - 1)
    if len(fit) < needed:
        raise ValueError(f"fit needs at least {needed} rows, got {len(fit)}")
    bandwidth, source = _bandwidth(fit, bandwidth, bandwidth_provenance)
    squared, covariance = _moments(fit, bandwidth)
    pairs = np.array([size * (size - 1) / 2 for size in sizes])
    variance = (squared / count + (1.0 - 1.0 / count) * covariance) / pairs
    if not (variance > 0.0).all():
        raise ValueError("the author variance estimate is not strictly positive on this FIT")
    end = len(fit) - width + 1
    blocks = fit[end - count * width:end].reshape(count, width, -1)
    return KernelCusumFit(sizes, bandwidth, source, variance, blocks, fit[end:])


def score_kernel_cusum(state, monitor):
    """Return the (ticks,) maximum over block sizes and the (ticks,) statistic of the last supplied block size."""
    rows = _rows("monitor", monitor)
    count, width, dimension = state.blocks.shape
    if rows.shape[1] != dimension:
        raise ValueError(f"monitor must have the FIT dimension {dimension}, got {rows.shape[1]}")
    history = np.concatenate([state.warm_start, rows])
    within = _kernel(state.blocks[:, :, None], state.blocks[:, None], state.bandwidth)
    recent = np.zeros((width, width))
    cross = np.zeros((count, width, width))
    scores = np.empty((len(rows), len(state.block_sizes)))
    for step, row in enumerate(history):
        past = history[max(0, step - width + 1):step + 1]
        recent[:-1, :-1] = recent[1:, 1:]
        recent[-1, -len(past):] = recent[-len(past):, -1] = _kernel(past, row, state.bandwidth)
        cross[:, :-1] = cross[:, 1:]
        cross[:, -1] = _kernel(state.blocks, row, state.bandwidth)
        tick = step - width + 1
        if tick < 0:
            continue
        h = recent + within - cross - cross.transpose(0, 2, 1)
        for column, size in enumerate(state.block_sizes):
            lower = np.tril(h[:, -size:, -size:], -1)
            scores[tick, column] = 2.0 * lower.sum() / (count * size * (size - 1))
    scores /= np.sqrt(state.variance)
    return scores.max(axis=1), scores[:, -1]
