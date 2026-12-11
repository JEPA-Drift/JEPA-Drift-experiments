from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from operator import index

import numpy as np

from experiments import pca_info_online as historical
from experiments.native_reference_qp import RankRecord, rank_threshold
from jepadrift.stats.covariance import eigh_desc, ledoit_wolf


GAMMA, WINDOW, HORIZON, S2 = 504, 128, 250, 0.0034068772765664954
LEADING, GAP_MIN, BATCH = 22, 1e-10, 16
LAST_DAY, END = np.datetime64("2019-12-31", "D"), 5031
DIMS = {"INFO": 20, "PREFIX": 20, "FULL_K": 20, "FULL20": 20, "FIXED": 1}
CELLS = {
    "BRIDGE_VI2": tuple(("PC2_21", (1, 21), p) for p in ("INFO", "PREFIX", "FULL_K")),
    "EXPANDED_PRE2020": tuple((u, a, p) for u, a in (("PC1_20", (0, 20)), ("PC2_21", (1, 21)))
                              for p in ("INFO", "PREFIX", "FULL20"))
    + (("PC1", (0, 1), "FIXED"), ("SPY", None, "FIXED")),
}


@dataclass(frozen=True)
class Fold:
    design: str
    fit: tuple[int, int]
    cal: tuple[int, int]
    eval: tuple[int, int]
    epoch_edges: tuple[int, ...]


@dataclass(frozen=True, eq=False)
class Basis:
    mean: np.ndarray
    lam: np.ndarray
    weights: np.ndarray
    shrinkage: float


@dataclass(frozen=True)
class Cell:
    name: str
    axes: tuple[int, int] | None
    policy: str
    rank: RankRecord | None


@dataclass(frozen=True, eq=False)
class FrozenFold:
    fold: Fold
    basis: Basis
    spy: tuple[float, float] | None
    cells: tuple[Cell, ...]


def _finite(values, ndim):
    frame = np.asarray(values)
    if frame.ndim != ndim or frame.dtype != np.dtype("<f8") or not frame.size or not np.isfinite(frame).all():
        raise ValueError(f"expected finite nonempty float64 with {ndim} dimensions")
    return frame


def _section(spec):
    design, rules = spec["design"], spec["monitor"]
    fixed = tuple(rules[key] for key in ("gamma", "mask_window", "horizon", "prior", "cal_alpha",
                                        "alarm_rule", "history_reset"))
    if (design not in CELLS or fixed != (GAMMA, WINDOW, HORIZON, S2, 0.05, "first_per_epoch_and_shadow",
                                         "every_cal_origin_and_eval_epoch")
            or spec["first_excluded_row"] != END or spec["latest_date"] != str(LAST_DAY)
            or spec["index_intervals"] != "half_open"):
        raise ValueError("monitor specification differs from the reviewed design")
    return design, spec[design.lower()]


def _validate_fold(fold, grants, origins):
    edges = fold.epoch_edges
    if (fold.fit[1] - fold.fit[0] != 750 or fold.cal[0] - fold.fit[1] != 65
            or fold.eval[0] - fold.cal[1] != 65 or fold.cal[1] - fold.cal[0] - HORIZON + 1 != origins
            or len(edges) < 2 or (edges[0], edges[-1]) != fold.eval
            or any(not 0 < b - a <= HORIZON for a, b in zip(edges, edges[1:]))
            or fold.eval[1] > END
            or any(not any(lo <= a < b <= hi for lo, hi in grants) for a, b in (fold.fit, fold.cal, fold.eval))):
        raise ValueError(f"inconsistent research fold {fold}")


def build_walkforward(calendar, spec):
    """Resolve cold monitoring folds in absolute signed calendar indices."""
    design, cfg = _section(spec)
    days = np.asarray(calendar)
    if (days.shape != (END,) or days.dtype != np.dtype("datetime64[D]") or np.isnat(days).any()
            or np.any(days[1:] <= days[:-1]) or days[-1] > LAST_DAY):
        raise ValueError("calendar must be a strictly ordered pre-2020 prefix of 5031 sessions")
    if design == "BRIDGE_VI2":
        grants = cfg["source_values"]
        folds = [Fold(design, tuple(cfg["fit"]), tuple(cfg["cal"]), tuple(cfg["eval"]), tuple(cfg["epoch_edges"]))]
    else:
        grants = [cfg["source_rows"]]
        fit, cal, gap, epoch = (cfg[key] for key in ("fit_length", "cal_length", "embargo", "eval_length"))
        folds = []
        for start in range(cfg["first_eval"], grants[0][1], epoch):
            stop = min(start + epoch, grants[0][1])
            cal_end = start - gap
            fit_end = cal_end - cal - gap
            folds.append(Fold(design, (fit_end - fit, fit_end), (cal_end - cal, cal_end),
                              (start, stop), (start, stop)))
        if (not folds or len(folds) != cfg["folds"] or folds[0].fit != tuple(cfg["ref"])
                or (folds[0].eval[0], folds[-1].eval[1]) != tuple(cfg["catalogue"])
                or folds[-1].eval[1] - folds[-1].eval[0] != cfg["final_eval_length"]):
            raise ValueError("expanded folds disagree with the fixed reference or exposure")
    for fold in folds:
        _validate_fold(fold, grants, cfg["cal_origins"])
    return tuple(folds)


def fit_pca(frame):
    """Fit the VI2-oriented Ledoit-Wolf basis and freeze the leading whitening weights."""
    frame = _finite(frame, 2)
    if frame.shape[1] < LEADING or len(frame) < 2:
        raise ValueError("FIT requires at least 22 columns and two rows")
    with np.errstate(over="raise", invalid="raise"):
        mean = frame.mean(axis=0)
        sigma, shrinkage = ledoit_wolf(frame)
        if not (np.isfinite(sigma).all() and np.allclose(sigma, sigma.T, rtol=1e-10, atol=1e-12)
                and 0 <= shrinkage <= 1):
            raise ValueError("invalid Ledoit-Wolf covariance")
        lam, vectors = eigh_desc(sigma)
    if (not np.isfinite(lam).all() or np.any(lam <= 0)
            or np.any((lam[:LEADING - 1] - lam[1:LEADING]) / lam[:LEADING - 1] < GAP_MIN)):
        raise ValueError("FIT spectral guard rejected SPD or leading eigengaps")
    if (np.any(vectors.sum(axis=0) < 0)
            or not np.allclose(vectors.T @ vectors, np.eye(frame.shape[1]), rtol=1e-10, atol=1e-12)
            or not np.allclose((vectors * lam) @ vectors.T, sigma, rtol=1e-10, atol=1e-12)):
        raise ValueError("FIT eigenvectors do not satisfy the VI2 guard")
    weights = vectors[:, :LEADING] / np.sqrt(lam[:LEADING])
    for array in (mean, lam, weights):
        array.flags.writeable = False
    return Basis(mean, lam, weights, shrinkage)


def project_pca(frame, basis, axes=None):
    """Use a previously frozen FIT mean and whitening weights on finite rows."""
    frame = _finite(frame, 2)
    if type(basis) is not Basis or frame.shape[1] != len(basis.mean):
        raise ValueError("projection requires matching frozen FIT width")
    weights = basis.weights if axes is None else np.ascontiguousarray(basis.weights[:, slice(*axes)])
    with np.errstate(over="raise", invalid="raise"):
        result = (frame - basis.mean) @ weights
    return _finite(result, 2)


@cache
def _cost():
    costs = historical.cost_vectors(GAMMA, 20)["MIX"]
    costs.flags.writeable = False
    return costs


def scan_paths(paths, policy):
    """Return predictable masks and historical scores for cold paths of at most 250 days."""
    paths = _finite(paths, 3)
    if policy not in DIMS or paths.shape[2] != DIMS[policy] or paths.shape[1] > HORIZON:
        raise ValueError("unknown scan policy or incompatible path shape")
    if policy in ("INFO", "PREFIX"):
        masks = historical.online_masks(paths, WINDOW, _cost(), policy)
    else:
        masks = np.ones(paths.shape, dtype=bool)
    return masks, historical.masked_scan(paths, masks, S2)[0]


def calibration_threshold(maxima):
    """Apply the historical strict native threshold to maxima of cold calibration paths."""
    return rank_threshold(_finite(maxima, 1))


def calibration_maxima(scores, policy):
    """Reduce all contiguous cold H250 calibration paths in bounded batches."""
    scores = _finite(scores, 2)
    count = len(scores) - HORIZON + 1
    if count < 1:
        raise ValueError("CAL is shorter than H250")
    maxima = np.empty(count)
    for offset in range(0, count, BATCH):
        starts = np.arange(offset, min(offset + BATCH, count))
        paths = scores[starts[:, None] + np.arange(HORIZON)]
        maxima[starts] = scan_paths(paths, policy)[1].max(axis=1)
    return maxima


def _rows(frame, span):
    if not isinstance(frame, Mapping) or "panel" not in frame or not set(frame) <= {"panel", "spy"}:
        raise ValueError("causal frame must carry only panel and optional spy input")
    panel = _finite(frame["panel"], 2)
    spy = _finite(frame["spy"], 1) if "spy" in frame else None
    if len(panel) != span[1] - span[0] or (spy is not None and len(spy) != len(panel)):
        raise ValueError(f"frame length does not match fold span {span}")
    return panel, spy


def _fold(spec):
    design, cfg = _section(spec)
    fold = spec["fold"]
    if type(fold) is not Fold or fold.design != design:
        raise ValueError("fold design mismatch")
    grants = cfg["source_values"] if design == "BRIDGE_VI2" else [cfg["source_rows"]]
    _validate_fold(fold, grants, cfg["cal_origins"])
    return fold, cfg


def fit_calibrate_fold(fit, cal, spec):
    """Fit on FIT rows and calibrate every declared cell using only CAL rows."""
    fold, cfg = _fold(spec)
    fit_panel, fit_spy = _rows(fit, fold.fit)
    cal_panel, cal_spy = _rows(cal, fold.cal)
    basis = fit_pca(fit_panel)
    spy = None
    if fold.design == "EXPANDED_PRE2020" and fit_spy is not None and cal_spy is not None:
        center, scale = float(fit_spy.mean()), float(fit_spy.std(ddof=0))
        if np.isfinite(center) and np.isfinite(scale) and scale > 0:
            spy = (center, scale)
    projections = {}
    cells = []
    for name, axes, policy in CELLS[fold.design]:
        rank = None
        if axes is not None or spy is not None:
            if axes not in projections:
                projections[axes] = (project_pca(cal_panel, basis, axes) if axes is not None
                                     else ((cal_spy - spy[0]) / spy[1])[:, None])
            rank = calibration_threshold(calibration_maxima(projections[axes], policy))
            if (rank.n, rank.n - rank.r - 1) != (cfg["cal_origins"], cfg["cal_sorted_index"]):
                raise ValueError("CAL rank disagrees with the reviewed origin count and index")
        cells.append(Cell(name, axes, policy, rank))
    return FrozenFold(fold, basis, spy, tuple(cells))


def replay_fold(frozen, eval, spec):
    """Use only frozen state and EVAL rows to emit first alarms and shadow scores."""
    fold, _ = _fold(spec)
    if type(frozen) is not FrozenFold or frozen.fold != fold:
        raise ValueError("frozen state belongs to another fold")
    panel, spy = _rows(eval, fold.eval)
    projections, rows = {}, []
    for cell in frozen.cells:
        available = cell.rank is not None and (cell.axes is not None or spy is not None)
        if available and cell.axes not in projections:
            projections[cell.axes] = (project_pca(panel, frozen.basis, cell.axes) if cell.axes is not None
                                      else ((spy - frozen.spy[0]) / frozen.spy[1])[:, None])
        for a, b in zip(fold.epoch_edges, fold.epoch_edges[1:]):
            row = {"cell": cell.name, "policy": cell.policy, "epoch": (a, b),
                   "first_alarm": None, "shadow": (), "status": "UNAVAILABLE"}
            if available:
                source = projections[cell.axes][None, a - fold.eval[0]:b - fold.eval[0]]
                shadow = scan_paths(source, cell.policy)[1][0]
                shadow.flags.writeable = False
                hits = np.flatnonzero(shadow >= cell.rank.h)
                row.update(first_alarm=int(a + hits[0]) if hits.size else None, shadow=shadow, status="BOUND")
            rows.append(row)
    return tuple(rows)


PS_CATALOGUES = frozenset({"PS_SPY_MONTHLY", "PS_EW"})
PS_DIRECTIONS = ("bull", "bear")


def _session_index(value):
    if not isinstance(value, (bool, np.bool_)):
        try:
            return index(value)
        except TypeError:
            pass
    raise ValueError(f"session index must be an integer: {value!r}")


def _admission_rules(spec):
    rules = spec["admission"]
    values = tuple(_session_index(rules[key]) for key in ("horizon", "min_events", "ps_min_per_direction"))
    if (values != (60, 6, 2) or rules["crossing_epoch"] != "flag_included_if_full_and_isolated"
            or rules["associable_alarms"] != "first_per_epoch_only" or rules["association_order"] != "onset_ascending"):
        raise ValueError("admission spec differs from the reviewed H60 rule")
    return values


def eligible_events(catalogue, calendar, spec):
    """Admit one retrospective catalogue against complete H60 opportunities before replay."""
    horizon, min_events, min_direction = _admission_rules(spec)
    kind, source_status = catalogue["catalogue"], catalogue["status"]
    if kind not in PS_CATALOGUES | {"MOSUM_RES_MEAN"} or source_status not in {"AVAILABLE", "REFERENCE_UNAVAILABLE"}:
        raise ValueError("unknown catalogue or source status")
    edges = tuple(map(_session_index, calendar))
    if len(edges) < 2 or edges[0] < 0 or any(not 0 < b - a <= HORIZON for a, b in zip(edges, edges[1:])):
        raise ValueError("calendar must hold ordered epoch edges of at most 250 sessions")
    parsed = [(_session_index(event["index"]), event.get("direction")) for event in catalogue["events"]]
    is_ps = kind in PS_CATALOGUES
    directions = PS_DIRECTIONS if is_ps else (None,)
    if any(direction not in directions for _, direction in parsed):
        raise ValueError(f"invalid direction for {kind}")
    if len({u for u, _ in parsed}) != len(parsed) or (source_status == "REFERENCE_UNAVAILABLE" and parsed):
        raise ValueError("duplicate events or event rows for an unavailable catalogue")
    parsed.sort(key=lambda event: event[0])
    rows = []
    for pos, (onset, direction) in enumerate(parsed):
        stop = onset + horizon
        nearby = pos + 1 < len(parsed) and parsed[pos + 1][0] < stop
        exclusion = ("OUTSIDE_EXPOSURE" if not edges[0] <= onset < edges[-1]
                     else "TRUNCATED" if stop > edges[-1] else "NEARBY_ONSET" if nearby else None)
        epoch = next(((a, b) for a, b in zip(edges, edges[1:]) if a <= onset < b), None)
        rows.append({"index": onset, "direction": direction, "exclusion": exclusion, "epoch": epoch,
                     "eligible": exclusion is None, "crossing_epoch": any(onset < edge < stop for edge in edges[1:-1])})
    eligible = [row for row in rows if row["eligible"]]
    count = len(eligible)
    small = count < min_events or (is_ps and any(sum(row["direction"] == direction for row in eligible) < min_direction
                                                for direction in PS_DIRECTIONS))
    status = (source_status if source_status == "REFERENCE_UNAVAILABLE" else "REFERENCE_ZERO" if count == 0
              else "REFERENCE_SMALL" if small else "REFERENCE_ADMITTED_DESCRIPTIVE")
    return {"catalogue": kind, "status": status, "n": count, "epochs": edges, "max_matches": min(count, len(edges) - 1),
            "n_crossing": sum(row["crossing_epoch"] for row in eligible), "events": rows}


def match_alarms(admission, alarms, spec):
    """Associate one cell's first alarms by chronological onset on the frozen H60 cohort."""
    horizon, _, _ = _admission_rules(spec)
    edges = admission["epochs"]
    valid, first = set(zip(edges, edges[1:])), {}
    for alarm in alarms:
        epoch = tuple(map(_session_index, alarm["epoch"]))
        if epoch not in valid or epoch in first or alarm.get("status") == "UNAVAILABLE":
            raise ValueError(f"alarm epoch {epoch} is unknown, duplicated or unavailable")
        hit = alarm["first_alarm"]
        if hit is not None and not epoch[0] <= (hit := _session_index(hit)) < epoch[1]:
            raise ValueError(f"first alarm {hit} lies outside epoch {epoch}")
        first[epoch] = hit
    if first.keys() != valid:
        raise ValueError(f"incomplete epoch coverage: {sorted(valid - first.keys())}")
    free = sorted(hit for hit in first.values() if hit is not None)
    rows = []
    for row in sorted(admission["events"], key=lambda event: event["index"]):
        outcome = dict(row, alarm_index=None, lag=None, loss60=None, pretriggered=None)
        if row["eligible"]:
            onset = row["index"]
            own = first.get(tuple(row["epoch"]))
            hit = next((day for day in free if onset <= day < onset + horizon), None)
            if hit is not None:
                free.remove(hit)
            lag = None if hit is None else hit - onset
            outcome.update(alarm_index=hit, pretriggered=own is not None and own < onset,
                           lag=lag, loss60=horizon if lag is None else lag)
        rows.append(outcome)
    count = admission["n"]
    lags = [row["lag"] for row in rows if row["lag"] is not None]
    exposure = edges[-1] - edges[0]
    return {"catalogue": admission["catalogue"], "status": admission["status"], "n": count,
            "n_crossing": admission["n_crossing"], "max_matches": admission["max_matches"],
            "matched": len(lags), "coverage": len(lags) / count if count else None,
            "mean_lag": sum(lags) / len(lags) if lags else None,
            "mean_loss60": sum(row["loss60"] for row in rows if row["eligible"]) / count if count else None,
            "n_pretriggered": sum(bool(row["pretriggered"]) for row in rows),
            "n_unassociated_alarms": len(free), "exposure_days": exposure,
            "unassociated_per_250_days": HORIZON * len(free) / exposure, "events": rows}
