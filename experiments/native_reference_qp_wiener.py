import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

import numpy as np

from experiments.pca_info_online import cp_bounds


_TRIMS = ("T15", "T10")
_CRITICAL_WIDTHS = {"cvlr": 5, "cvwd": 1, "supseq": 4}


def _integer(value, name, minimum=1):
    if not isinstance(value, (int, np.integer)) or isinstance(value, (bool, np.bool_)) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return int(value)


def _array(values, rank, name):
    array = np.asarray(values)
    if (array.ndim != rank or not array.size or array.dtype.kind not in "fiu" or not np.isfinite(array).all()):
        raise ValueError(f"{name} must be a nonempty finite rank-{rank} numeric array")
    return array.astype(np.float64, copy=False)


def _path(values):
    path = _array(values, 2, "Wiener path")
    if len(path) < 2:
        raise ValueError("a Wiener path requires at least one increment")
    return path


def wiener_path(key, n_grid, q):
    """Draw one float64 Wiener path from its signed phase, family and replicate key."""
    key = tuple(key)
    n_grid, q = _integer(n_grid, "n_grid"), _integer(q, "q")
    if len(key) not in (3, 4) or any(type(word) is not int or not 0 <= word < 2**32 for word in key):
        raise ValueError("Wiener entropy requires three or four uint32 key words")
    phase, family, _ = key[:3]
    supported = {1, 2, 3} if q == 20 else set()
    if q in (1, 5, 10) or (phase == 4 and q == 2):
        supported.update((100 + q, 200 + q))
    copy_family = family in (2, 200 + q)
    if phase > 4 or family not in supported or (len(key) == 4) != copy_family or (copy_family and key[3] > 4):
        raise ValueError("unknown Wiener phase or family, or wrong copy slot")
    generator = np.random.Generator(np.random.PCG64(np.random.SeedSequence((42, 32, 22, *key))))
    path = np.empty((n_grid + 1, q), dtype=np.float64)
    path[0] = 0
    np.cumsum(generator.standard_normal((n_grid, q)), axis=0, out=path[1:])
    path /= math.sqrt(n_grid)
    return path


@dataclass(frozen=True)
class SegmentGains:
    values: np.ndarray
    min_gap: int

    def restrict(self, min_gap):
        """Reuse a gain matrix on a nested grid of admissible segment lengths."""
        gap = _integer(min_gap, "min_gap", self.min_gap)
        if gap >= len(self.values):
            raise ValueError("minimum gap exceeds the path")
        return SegmentGains(self.values, gap)


def segment_gains(path, min_gap):
    """Compute additive squared-increment gains with an inclusive minimum gap."""
    path = _path(path)
    n = len(path) - 1
    gap = _integer(min_gap, "min_gap")
    if gap > n:
        raise ValueError("minimum gap exceeds the path")
    endpoints = np.arange(n + 1)
    values = np.full((n + 1, n + 1), -np.inf)
    with np.errstate(over="raise", invalid="raise"):
        for start in range(n - gap + 1):
            ends = slice(start + gap, None)
            delta = path[ends] - path[start]
            values[start, ends] = n * np.square(delta).sum(axis=1) / (endpoints[ends] - start)
    values.flags.writeable = False
    return SegmentGains(values, gap)


def sup_by_k(gains, k_max):
    """Maximize additive gains over k+1 segments and subtract the no-break baseline once."""
    k_max = _integer(k_max, "k_max")
    values, gap = gains.values, gains.min_gap
    n = len(values) - 1
    if (k_max + 1) * gap > n:
        raise ValueError("the requested number of breaks cannot fit the minimum gap")
    previous = values[0]
    suprema = np.empty(k_max)
    with np.errstate(over="raise", invalid="raise"):
        for k in range(1, k_max + 1):
            first = k * gap
            current = np.full(n + 1, -np.inf)
            for end in range(first + gap, n + 1):
                starts = slice(first, end - gap + 1)
                current[end] = np.max(previous[starts] + values[starts, end])
            suprema[k - 1] = current[n] - values[0, n]
            previous = current
    return suprema


def _bridge_sup(path, gap, clock_grid):
    length = len(path) - 1
    offsets = np.arange(gap, length - gap + 1, dtype=np.intp)
    distances = offsets.astype(np.float64)
    with np.errstate(over="raise", invalid="raise"):
        centered = path[offsets] - path[0] - (distances / length)[:, None] * (path[-1] - path[0])
        scale = (clock_grid * length) / (distances * (length - distances))
        return float(np.max(np.square(centered).sum(axis=1) * scale))


def single_break_sup(path, trims):
    """Evaluate the single-break bridge supremum for each integer minimum gap."""
    path = _path(path)
    n = len(path) - 1
    gaps = tuple(_integer(gap, "minimum gap") for gap in trims)
    if not gaps or 2 * max(gaps) > n:
        raise ValueError("a requested single-break gap leaves no admissible position")
    return np.array([_bridge_sup(path, gap, n) for gap in gaps])


def finite_seq_stat(path_t941, geometry, h, dof_factor):
    """Compute the finite SEQ maximum with optional explicit q-star, or None without an insertion."""
    path = _path(path_t941)
    n = len(path) - 1
    h = _integer(h, "h")
    lengths = tuple(_integer(length, "segment length", h) for length in geometry)
    if sum(lengths) != n:
        raise ValueError("the geometry must partition the whole finite path")
    qstar = None if dof_factor is None else _integer(dof_factor, "q-star")
    statistics = []
    end = 0
    for length in lengths:
        start, end = end, end + length
        if length < 2 * h:
            continue
        if qstar is not None and length <= 2 * qstar:
            raise ValueError("eligible segment has a nonpositive degree-of-freedom factor")
        scale = 1.0 if qstar is None else (length - 2 * qstar) / length
        statistics.append(scale * _bridge_sup(path[start:end + 1], h, n))
    return max(statistics, default=None)


def order_statistic(sample, *, copies=1):
    """Select the exact ceiling rank for the 0.95**(1/copies) quantile."""
    values = _array(sample, 1, "order-statistic sample")
    copies = _integer(copies, "copies")
    if copies > 5:
        raise ValueError("critical level supports at most five independent copies")
    n = len(values)
    lower, upper = 1, n
    target = 19 * n**copies
    while lower < upper:
        middle = (lower + upper) // 2
        if 20 * middle**copies >= target:
            upper = middle
        else:
            lower = middle + 1
    return float(np.partition(values, lower - 1)[lower - 1])


def _fields(record, fields, name):
    if not isinstance(record, Mapping) or record.keys() != set(fields.split()):
        raise ValueError(f"{name} requires exactly these fields: {fields}")
    return record


def _seal(body):
    data = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")
    return hashlib.sha256(data).hexdigest()


def build_criticals(stats, spec):
    """Freeze MC critical values and row-wise WDmax weights from separate construction blocks."""
    _fields(stats, "T15 T10", "construction trims")
    _fields(spec, "joint_n single_n", "construction specification")
    joint_n = _integer(spec["joint_n"], "joint_n")
    single_n = _integer(spec["single_n"], "single_n")
    body = {"joint_n": joint_n, "single_n": single_n, "trims": {}}
    for trim in _TRIMS:
        samples = _fields(stats[trim], "joint single", f"{trim} construction")
        joint = _array(samples["joint"], 2, "joint sample")
        single = _array(samples["single"], 1, "single-break sample")
        if joint.shape != (joint_n, 5) or single.shape != (single_n,):
            raise ValueError("construction sizes differ from the frozen specification")
        cvlr = tuple(order_statistic(column) for column in joint.T)
        if min(cvlr) <= 0:
            raise ValueError("SUPF critical values must be positive")
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            weights = cvlr[0] / np.array(cvlr)
            cvwd = order_statistic((joint * weights).max(axis=1))
        supseq = tuple(order_statistic(single, copies=copies) for copies in range(2, 6))
        if cvwd <= 0 or min(supseq) <= 0:
            raise ValueError("WDMAX and SEQ critical values must be positive")
        body["trims"][trim] = {"cvlr": cvlr, "cvwd": cvwd, "supseq": supseq, "weights": tuple(weights.tolist())}
    return {**body, "sha256": _seal(body)}


def _sealed_criticals(table):
    _fields(table, "joint_n single_n trims sha256", "critical table")
    body = {name: table[name] for name in ("joint_n", "single_n", "trims")}
    if _seal(body) != table["sha256"]:
        raise ValueError("critical table seal does not match its values")
    _integer(body["joint_n"], "joint_n")
    _integer(body["single_n"], "single_n")
    trims = _fields(body["trims"], "T15 T10", "critical table trims")
    for trim in _TRIMS:
        row = _fields(trims[trim], "cvlr cvwd supseq weights", f"{trim} critical table")
        shapes = {"cvlr": 5, "cvwd": 1, "supseq": 4, "weights": 5}
        for field, width in shapes.items():
            raw = (row[field],) if field == "cvwd" else row[field]
            values = _array(raw, 1, field)
            if len(values) != width or np.any(values <= 0):
                raise ValueError(f"{trim} {field} has invalid shape or nonpositive values")
    return trims


def _validate_cell(cell, trims, alpha, alpha_grid):
    if not isinstance(cell, Mapping):
        raise ValueError("validation cell must be a mapping")
    _fields(cell, "family trim statistic index samples" + (" grid" if "grid" in cell else ""), "validation cell")
    family, trim, statistic = (cell[field] for field in ("family", "trim", "statistic"))
    index = _integer(cell["index"], "critical index")
    if (family not in ("N", "C") or trim not in _TRIMS or statistic not in _CRITICAL_WIDTHS
            or index > _CRITICAL_WIDTHS[statistic] or (family == "C" and (statistic != "supseq" or "grid" in cell))):
        raise ValueError("validation cell is outside the frozen statistical family")
    values = trims[trim][statistic]
    critical = values if statistic == "cvwd" else values[index - 1]
    samples = _array(cell["samples"], 1, "validation sample")
    exceedances = int(np.count_nonzero(samples > critical))
    tail = alpha / 2 if family == "N" else alpha
    lower, upper = cp_bounds(exceedances, len(samples), tail)
    if family == "C":
        lower = None
        passed = upper <= 0.05
    else:
        passed = lower >= 0.04 and upper <= 0.06
    row = {"critical": critical, "exceedances": exceedances, "n": len(samples), "lower": lower, "upper": upper,
           "status": "PASS" if passed else "FAIL"}
    if "grid" in cell:
        coarse, fine = (_array(values, 1, "paired grid scores") for values in cell["grid"])
        if coarse.shape != fine.shape or coarse.size > samples.size or np.any(fine < coarse):
            raise ValueError("grid evidence violates paired nesting or validation sample bounds")
        flips = int(np.count_nonzero((coarse <= critical) & (fine > critical)))
        flip_upper = cp_bounds(flips, len(coarse), alpha_grid)[1]
        fine_upper = upper + flip_upper
        row.update(flips=flips, grid_n=len(coarse), flip_upper=flip_upper, fine_upper=fine_upper)
        if passed and fine_upper > 0.06:
            row["status"] = "SUSPEND_GRID"
    return row


def validate_criticals(stats, table, spec):
    """Compare a sealed critical table with the prespecified N/C cells and fine-grid envelope."""
    trims = _sealed_criticals(table)
    _fields(spec, "alpha_main alpha_grid family_size grid_family_size", "validation specification")
    family_size = _integer(spec["family_size"], "family_size")
    grid_size = _integer(spec["grid_family_size"], "grid_family_size", 0)
    alpha_main = Fraction(str(spec["alpha_main"]))
    alpha_grid = Fraction(str(spec["alpha_grid"]))
    if not (alpha_main > 0 and alpha_grid >= 0 and alpha_main + alpha_grid <= Fraction(1, 20)
            and bool(grid_size) == bool(alpha_grid)):
        raise ValueError("invalid allocation of the simultaneous validation budget")
    if (not isinstance(stats, Mapping) or len(stats) != family_size or not all(isinstance(cell, Mapping) for cell in stats.values())
            or sum("grid" in cell for cell in stats.values()) != grid_size):
        raise ValueError("validation evidence differs from the frozen cell counts")
    main_tail = float(alpha_main / family_size)
    grid_tail = float(alpha_grid / grid_size) if grid_size else None
    return {name: _validate_cell(cell, trims, main_tail, grid_tail) for name, cell in stats.items()}


def render_r_criticals(table):
    """Render deterministic R matrices with the active 95 percent column and explicit NA elsewhere."""
    trims = _sealed_criticals(table)
    expressions = []
    for trim in _TRIMS:
        for field, width in _CRITICAL_WIDTHS.items():
            values = trims[trim][field]
            if field == "cvwd":
                values = (values,)
            literals = ["NA_real_"] * width + [format(value, ".17g") for value in values] + ["NA_real_"] * (2 * width)
            name = f"s32n_{trim.lower()}_{field}"
            expressions.append(f"{name} <- matrix(c({', '.join(literals)}), nrow={width}L, ncol=4L)\n")
    return "".join(expressions)
