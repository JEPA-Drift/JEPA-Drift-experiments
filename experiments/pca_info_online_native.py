import hashlib
import io
import json
import os
import stat
from collections.abc import Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

import numpy as np
import yaml

from experiments import pca_info_online as historical
from jepadrift.stats.covariance import eigh_desc, ledoit_wolf


_PANEL_SHAPE = (6738, 239)
_HEADER_SIZE = 128
_ITEM_SIZE = 8
_FIRST_EXCLUDED_ROW = 5031
_LAST_ALLOWED_DATE = np.datetime64("2019-12-31", "D")
_HORIZON = 250
_QUIET_BUFFER = 20
_PANEL_HEADER_SHA256 = "b912ded578d5347fe8c7eeb345be7f100ac4bc36d8b9eebf01e4fcefbce3e83d"
_A2_AUTHORITY = "cb03e251f04cb047aafeaf56c94e274bf9455065304878c062367dbbcdaf12e4"
_A2_SOURCE_AUTHORITY = "51023ff282556af1d8fdef36078063c245364887eddfeefa6e42e8d5de835fd3"
_A2_SOURCE_DIR = Path(__file__).resolve().parents[2] / "JEPA-Drift-experiments/data/derived/d3_239"
_A2_SOURCE_METADATA = ("15fd5f1210876ee1952b10b15bf7eae965bea48da2a03811765207969b9bfee5",
                       "3f3a65babba2f2cdf11172ab1d9b0665f8559bab05dbb652ae7dd364240d4bd8")
_PROTOCOL = "32-native-hash-only-v1"
_METADATA_MAX_BYTES = 65536
_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_ISSUED_FIXTURE = object()
_ISSUED_A2_SOURCE = object()
_ISSUED_VI2_FIXTURE = object()
_VI2_FIXTURE_DIR = Path("/vi2-fixture")
_VI2_FIXTURE_AUTHORITY = "a35e3059090918a2c7648fdc4da2a9ea1bb9c939ddaa127223a0bc3f4e7cead5"
_SPAN_ROLES = {
    (1821, 2571): {"FIT_OLD": (1821, 2571)},
    (3275, 4025): {"FIT_NATIVE": (3275, 4025), "HISTORICAL_CAL": (3366, 3766)},
    (4090, 5031): {
        "REFERENCE_SPAN": (4090, 5031),
        "A_LONG": (4090, 5031),
        "HISTORICAL_HOLD": (4090, 4490),
        "HISTORICAL_ALT_BUNDLE": (4555, 4955),
        "CAL_NATIVE": (4090, 4528),
        "EMBARGO_2018": (4528, 4593),
        "EVAL_PRE2020": (4593, 5031),
    },
}
_REFERENCE_ROLES = _SPAN_ROLES[(4090, _FIRST_EXCLUDED_ROW)]
_CALENDAR_ENDPOINTS = {
    1821: "2007-04-03",
    2570: "2010-03-24",
    3275: "2013-01-10",
    3366: "2013-05-22",
    3765: "2014-12-19",
    4024: "2015-12-31",
    4090: "2016-04-07",
    4489: "2017-11-03",
    4527: "2017-12-29",
    4528: "2018-01-02",
    4555: "2018-02-09",
    4592: "2018-04-05",
    4593: "2018-04-06",
    4954: "2019-09-12",
    5030: "2019-12-31",
}
_WINDOW_ROLES = ("HISTORICAL_CAL", "HISTORICAL_HOLD", "HISTORICAL_ALT_BUNDLE", "A_LONG", "CAL_NATIVE", "EVAL_PRE2020")
_REPLAY_ROLES = ("A_LONG", "EVAL_PRE2020")
_REPLAY_WINDOWS = {
    "A_LONG": ("HISTORICAL_HOLD", "HISTORICAL_ALT_BUNDLE", "A_LONG"),
    "EVAL_PRE2020": ("EVAL_PRE2020",),
}
_READINGS = {
    "A_LONG": ("BRIDGE_D6_THRESH", "BRIDGE_NATIVE_THRESH"),
    "EVAL_PRE2020": ("NATIVE_FROZEN_REFERENCE",),
}
_FIT_ROLES = {"A_OLD_ZERO_CENTER": "FIT_OLD", "B_NATIVE_FIT_MEAN": "FIT_NATIVE"}
_N_AXES = 20
_RESIDUAL_AXES = slice(1, _N_AXES + 1)
_EIGENGAP_MIN = 1e-10
_MASK_ORDERS = {"ONLINE_INFO_MIX_W128": "INFO", "ONLINE_PREFIX_MIX_W128": "PREFIX"}
_MASK_WINDOW = 128
_GAMMA_M = 504
_SCAN_PRIOR = 0.0034068772765664954
_REPLAY_BATCH = 32


class NativeSourceError(ValueError):
    pass


@dataclass(frozen=True, eq=False)
class PanelMetadata:
    dates: np.ndarray
    assets: tuple[str, ...]
    calendar_sha256: str
    assets_order_sha256: str
    splits_sha256: str
    _source: ExitStack = field(repr=False)
    _fd: int = field(repr=False)
    _parent: int = field(repr=False)
    _name: str = field(repr=False)
    _identity: tuple[int, ...] = field(repr=False)
    _issuer: object = field(repr=False)
    _read_spans: set[tuple[int, int]] = field(default_factory=set, repr=False, compare=False)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        """Close the inspected fixture descriptors."""
        self._read_spans.update(_SPAN_ROLES)
        self._source.close()


@dataclass(frozen=True)
class SpanAttestation:
    span: tuple[int, int]
    role_digests: Mapping[str, str]
    bytes_read: int
    pread_calls: int
    extents: tuple[tuple[int, int], ...]
    protocol: str
    header_sha256: str
    calendar_sha256: str
    assets_order_sha256: str


@dataclass(frozen=True, eq=False)
class Calendar:
    dates: np.ndarray
    spans: Mapping[str, tuple[int, int]]
    starts: Mapping[str, range]
    epochs: Mapping[str, tuple[tuple[int, int], ...]]
    onset_support: Mapping[str, range]
    quiet_starts: Mapping[str, Mapping[str, range]]


@dataclass(frozen=True, eq=False)
class FitState:
    kind: str
    role: str
    rows: tuple[int, int]
    block_sha256: str
    mean: np.ndarray
    center: np.ndarray
    sigma: np.ndarray
    shrinkage: float
    lam: np.ndarray
    V: np.ndarray
    W: np.ndarray


@dataclass(frozen=True, eq=False)
class ScorePaths:
    masks: tuple[np.ndarray, ...]
    scores: tuple[np.ndarray, ...]


@dataclass(frozen=True, eq=False)
class ScoreCache:
    frame_id: str
    role: str
    projected: np.ndarray = field(repr=False)
    _paths: dict = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self):
        if type(self.frame_id) is not str or not self.frame_id or type(self.role) is not str or self.role not in _READINGS:
            raise ValueError("a frame identity and supported replay role are required")
        a, b = _REFERENCE_ROLES[self.role]
        projected = np.asarray(self.projected)
        if projected.shape != (b - a, _N_AXES) or projected.dtype != np.dtype("<f8"):
            raise ValueError("projected frame does not match the signed replay span")
        snapshot = np.frombuffer(projected.tobytes(order="C"), dtype="<f8").reshape(projected.shape)
        object.__setattr__(self, "projected", snapshot)


@dataclass(frozen=True)
class ReplayRow:
    role: str
    start: int
    stop: int
    policy: str
    reading: str
    threshold: float
    score_id: str
    max_score: float
    first_hit: int
    alarm_index: int | None
    alarm_date: np.datetime64 | None
    as_of: np.datetime64


@dataclass(frozen=True, eq=False)
class ReplayPath:
    dates: np.ndarray
    masks: np.ndarray
    scores: np.ndarray


@dataclass(frozen=True)
class ReplayTables:
    epochs: tuple[ReplayRow, ...]
    windows: tuple[ReplayRow, ...]
    paths: Mapping[str, ReplayPath]


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_nlink)


@contextmanager
def _bound_file(path, root):
    path = os.fspath(path)
    if not isinstance(path, str) or not path.startswith(os.fspath(root) + "/"):
        raise NativeSourceError("A2 input must be a temporary fixture")
    parts = path.removeprefix("/").split("/")
    if any(part in {"", ".", ".."} or "\0" in part for part in parts):
        raise NativeSourceError("invalid fixture path")
    try:
        with ExitStack() as stack:
            parent = os.open("/", _DIR_FLAGS)
            stack.callback(os.close, parent)
            for part in parts[:-1]:
                parent = os.open(part, _DIR_FLAGS, dir_fd=parent)
                stack.callback(os.close, parent)
            fd = os.open(parts[-1], _FILE_FLAGS, dir_fd=parent)
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise NativeSourceError("fixture must be a regular file with one link")
            yield fd, parent, parts[-1], info
    except OSError as exc:
        raise NativeSourceError("cannot access fixture") from exc


def _fixture_file(path):
    return _bound_file(path, "/tmp")


def _a2_source_file(path):
    return _bound_file(path, _A2_SOURCE_DIR)


def _pread_exact(fd, size, offset):
    data = os.pread(fd, size, offset)
    if len(data) != size:
        del data
        raise NativeSourceError("short positioned read")
    return data


def _verify_source(fd, parent, name, identity):
    try:
        open_identity = _identity(os.fstat(fd))
        path_identity = _identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
    except OSError as exc:
        raise NativeSourceError("fixture descriptor or directory entry is unavailable") from exc
    if open_identity != identity or path_identity != identity:
        raise NativeSourceError("fixture identity changed")


def _read_metadata(path, opener):
    with opener(path) as (fd, parent, name, info):
        if not 0 < info.st_size <= _METADATA_MAX_BYTES:
            raise NativeSourceError("invalid fixture metadata size")
        raw = _pread_exact(fd, info.st_size, 0)
        _verify_source(fd, parent, name, _identity(info))
    return raw


def _read_dates(path, opener):
    with opener(path) as (fd, parent, name, info):
        header = _pread_exact(fd, _HEADER_SIZE, 0)
        stream = io.BytesIO(header)
        try:
            if np.lib.format.read_magic(stream) != (1, 0):
                raise NativeSourceError("invalid fixture calendar header version")
            shape, fortran_order, dtype = np.lib.format.read_array_header_1_0(stream, max_header_size=_HEADER_SIZE)
        except (ValueError, EOFError) as exc:
            raise NativeSourceError("invalid fixture calendar header") from exc
        if (shape != (_PANEL_SHAPE[0],) or fortran_order or dtype.str != "<M8[D]"
                or stream.tell() != _HEADER_SIZE or info.st_size != _HEADER_SIZE + _ITEM_SIZE * shape[0]):
            raise NativeSourceError("invalid fixture calendar layout")
        prefix = _pread_exact(fd, _FIRST_EXCLUDED_ROW * _ITEM_SIZE, _HEADER_SIZE)
        _verify_source(fd, parent, name, _identity(info))
    days = np.frombuffer(prefix, dtype="<M8[D]")
    if (np.isnat(days).any() or days[-1] != _LAST_ALLOWED_DATE or not (days[1:] > days[:-1]).all()):
        raise NativeSourceError("fixture calendar does not end at the signed date cut")
    return days, hashlib.sha256(header + prefix).hexdigest()


def _inspect_panel(npy_path, dates_path, assets_path, splits_path, opener, issuer):
    with ExitStack() as stack:
        fd, parent, name, info = stack.enter_context(opener(npy_path))
        identity = _identity(info)
        if info.st_size != _HEADER_SIZE + _ITEM_SIZE * _PANEL_SHAPE[0] * _PANEL_SHAPE[1]:
            raise NativeSourceError("unexpected fixture panel size")
        header = _pread_exact(fd, _HEADER_SIZE, 0)
        if hashlib.sha256(header).hexdigest() != _PANEL_HEADER_SHA256:
            raise NativeSourceError("unexpected fixture panel header")
        dates, calendar_digest = _read_dates(dates_path, opener)
        assets_raw, splits_raw = _read_metadata(assets_path, opener), _read_metadata(splits_path, opener)
        try:
            assets = json.loads(assets_raw.decode("utf-8"))
            splits = yaml.safe_load(splits_raw.decode("utf-8"))
        except (ValueError, yaml.YAMLError) as exc:
            raise NativeSourceError("invalid fixture metadata") from exc
        if (type(assets) is not list or len(assets) != _PANEL_SHAPE[1]
                or any(type(asset) is not str or not asset or "\0" in asset for asset in assets)
                or len(set(assets)) != len(assets)):
            raise NativeSourceError("invalid fixture asset order")
        if (type(splits) is not dict or splits.get("dataset") != "d3_239"
                or type(splits.get("embargo_trading_days")) is not int or splits["embargo_trading_days"] != 65):
            raise NativeSourceError("invalid fixture split metadata")
        _verify_source(fd, parent, name, identity)
        return PanelMetadata(
            dates, tuple(assets), calendar_digest, hashlib.sha256(assets_raw).hexdigest(),
            hashlib.sha256(splits_raw).hexdigest(), stack.pop_all(), fd, parent, name, identity, issuer,
        )


def inspect_panel(npy_path, dates_path, assets_path, splits_path):
    """Inspect an A2 fixture without reading any return payload."""
    return _inspect_panel(npy_path, dates_path, assets_path, splits_path, _fixture_file, _ISSUED_FIXTURE)


def inspect_a2_hash_source(authority):
    """Inspect the canonical pre-2020 A2 source for hash-only attestation."""
    if type(authority) is not str or authority != _A2_SOURCE_AUTHORITY:
        raise NativeSourceError("canonical source authority refused")
    paths = tuple(_A2_SOURCE_DIR / name for name in ("ret_wide.npy", "dates.npy", "assets.json", "splits.yaml"))
    source = _inspect_panel(*paths, _a2_source_file, _ISSUED_A2_SOURCE)
    if (source.assets_order_sha256, source.splits_sha256) != _A2_SOURCE_METADATA:
        source.close()
        raise NativeSourceError("canonical source metadata differs from the A1 witnesses")
    return source


def inspect_vi2_fixture(authority):
    """Open the authenticated fixture mount under the VI.2 technical decision."""
    if (type(authority) is not str or authority != _VI2_FIXTURE_AUTHORITY
            or not os.statvfs(_VI2_FIXTURE_DIR).f_flag & os.ST_RDONLY):
        raise NativeSourceError("VI.2 fixture authority or read-only mount refused")
    paths = tuple(_VI2_FIXTURE_DIR / name for name in ("ret_wide.npy", "dates.npy", "assets.json", "splits.yaml"))
    return _inspect_panel(*paths, lambda path: _bound_file(path, _VI2_FIXTURE_DIR), _ISSUED_VI2_FIXTURE)


def _cold_epochs(a, b, horizon):
    return tuple((start, min(start + horizon, b)) for start in range(a, b, horizon))


def build_calendar(metadata, design):
    """Derive cold starts, epochs and reference support from the signed calendar."""
    horizon = design.get("horizon") if isinstance(design, Mapping) else None
    if type(horizon) is not int or horizon != _HORIZON:
        raise NativeSourceError("calendar horizon differs from the signed design")
    if type(metadata) is not PanelMetadata or metadata._issuer not in (_ISSUED_FIXTURE, _ISSUED_A2_SOURCE, _ISSUED_VI2_FIXTURE):
        raise NativeSourceError("calendar requires inspected fixture metadata")
    return _calendar_from_dates(metadata.dates, horizon)


def _calendar_from_dates(dates, horizon):
    indices = list(_CALENDAR_ENDPOINTS)
    expected_dates = np.array(list(_CALENDAR_ENDPOINTS.values()), dtype="datetime64[D]")
    if (dates.shape != (_FIRST_EXCLUDED_ROW,) or dates.dtype != np.dtype("<M8[D]")
            or np.isnat(dates).any() or not (dates[1:] > dates[:-1]).all()
            or not np.array_equal(dates[indices], expected_dates)):
        raise NativeSourceError("calendar endpoint differs from the signed design")

    spans = {role: bounds for roles in _SPAN_ROLES.values() for role, bounds in roles.items()}
    spans["EMBARGO_2016"] = (spans["FIT_NATIVE"][1], spans["CAL_NATIVE"][0])
    starts = {}
    for role in _WINDOW_ROLES:
        a, b = spans[role]
        starts[role] = range(a, b - horizon + 1)

    epochs = {}
    for role in _REPLAY_ROLES:
        a, b = spans[role]
        epochs[role] = _cold_epochs(a, b, horizon)

    a, b = spans["REFERENCE_SPAN"]
    onset_support = {"L1": range(a, b)}
    for catalogue, trim in (("T15", 0.15), ("T10", 0.10)):
        gap = round(trim * (b - a))
        onset_support[catalogue] = range(a + gap, b - gap + 1)

    quiet_starts = {}
    for role in _REPLAY_ROLES:
        windows = starts[role]
        quiet_starts[role] = MappingProxyType({
            catalogue: range(
                max(windows.start, support.start + _QUIET_BUFFER),
                min(windows.stop, support.stop - _QUIET_BUFFER - horizon + 1),
            )
            for catalogue, support in onset_support.items()
        })

    return Calendar(
        dates, MappingProxyType(spans), MappingProxyType(starts), MappingProxyType(epochs),
        MappingProxyType(onset_support), MappingProxyType(quiet_starts),
    )


def _frame_digest(frame):
    header = {"dtype": "<f8", "order": "C", "shape": frame.shape}
    encoded = json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(encoded + b"\x00")
    digest.update(memoryview(np.ascontiguousarray(frame)).cast("B"))
    return digest.hexdigest()


def fit_reference(frame, fit_kind, provenance):
    """Fit and freeze the signed Ledoit-Wolf PCA reference on its FIT block."""
    role = _FIT_ROLES.get(fit_kind) if type(fit_kind) is str else None
    if role is None or not isinstance(provenance, Mapping):
        raise NativeSourceError("unknown FIT kind or invalid provenance")
    a, b = next(roles[role] for roles in _SPAN_ROLES.values() if role in roles)
    rows = provenance.get("rows")
    if (provenance.get("role") != role or type(rows) not in (tuple, list)
            or any(type(row) is not int for row in rows) or tuple(rows) != (a, b)):
        raise NativeSourceError("FIT provenance role or rows do not match the signed span")

    frame = np.asarray(frame)
    if frame.shape != (b - a, _PANEL_SHAPE[1]) or frame.dtype != np.dtype("<f8") or not np.isfinite(frame).all():
        raise NativeSourceError("FIT requires a finite float64 block of the signed shape")
    block_sha256 = _frame_digest(frame)
    if provenance.get("block_sha256") != block_sha256:
        raise NativeSourceError("FIT block digest does not match provenance")

    try:
        with np.errstate(over="raise", invalid="raise"):
            mean = frame.mean(axis=0)
            sigma, shrinkage = ledoit_wolf(frame)
            if not (np.isfinite(mean).all() and np.isfinite(sigma).all() and 0 <= shrinkage <= 1):
                raise NativeSourceError("invalid FIT covariance or shrinkage")
            if not np.allclose(sigma, sigma.T, rtol=1e-10, atol=1e-12):
                raise NativeSourceError("FIT covariance is not symmetric")
            lam, vectors = eigh_desc(sigma)
    except (FloatingPointError, np.linalg.LinAlgError) as exc:
        raise NativeSourceError("FIT covariance or eigendecomposition failed") from exc

    if not (np.isfinite(lam).all() and (lam > 0).all()):
        raise NativeSourceError("FIT covariance is not SPD")
    leading = lam[:_RESIDUAL_AXES.stop + 1]
    if ((leading[:-1] - leading[1:]) / leading[:-1] < _EIGENGAP_MIN).any():
        raise NativeSourceError("FIT relative eigengap below 1e-10 among the first 22 axes")
    if not (np.allclose(vectors.T @ vectors, np.eye(frame.shape[1]), rtol=1e-10, atol=1e-12)
            and np.allclose((vectors * lam) @ vectors.T, sigma, rtol=1e-10, atol=1e-12)
            and (vectors.sum(axis=0) >= 0).all()):
        raise NativeSourceError("invalid FIT eigendecomposition or orientation")

    center = np.zeros_like(mean) if fit_kind == "A_OLD_ZERO_CENTER" else mean
    weights = vectors[:, _RESIDUAL_AXES] / np.sqrt(lam[_RESIDUAL_AXES])
    for array in (mean, center, sigma, lam, vectors, weights):
        array.flags.writeable = False
    return FitState(fit_kind, role, (a, b), block_sha256, mean, center, sigma, shrinkage, lam, vectors, weights)


def project(frame, state):
    """Project a finite frame with the frozen FIT weights and monitoring center."""
    frame = np.asarray(frame)
    if (type(state) is not FitState or frame.ndim != 2 or frame.shape[1] != _PANEL_SHAPE[1]
            or frame.dtype != np.dtype("<f8") or not np.isfinite(frame).all()):
        raise NativeSourceError("projection requires a finite float64 frame and a frozen FIT state")
    try:
        with np.errstate(over="raise", invalid="raise"):
            source = frame if state.kind == "A_OLD_ZERO_CENTER" else frame - state.center
            scores = source @ state.W
    except FloatingPointError as exc:
        raise NativeSourceError("projection produced nonfinite scores") from exc
    if not np.isfinite(scores).all():
        raise NativeSourceError("projection produced nonfinite scores")
    return scores


def score_paths(y, policy, s2, horizons):
    """Score each cold path through its declared horizon with the signed prior."""
    if type(policy) is not str or (policy != "FULL_K" and policy not in _MASK_ORDERS):
        raise ValueError("unknown native monitoring policy")
    if not isinstance(s2, (float, np.floating)) or s2 != _SCAN_PRIOR:
        raise ValueError("scan prior differs from the signed H250 prior")
    y = np.asarray(y)
    if y.ndim != 3 or not y.shape[0] or y.shape[2] != _N_AXES or y.dtype != np.dtype("<f8"):
        raise ValueError("score paths require a nonempty float64 batch of 20-axis paths")
    try:
        horizons = tuple(horizons)
    except TypeError as exc:
        raise ValueError("a horizon is required for every path") from exc
    maximum = min(_HORIZON, y.shape[1])
    if len(horizons) != len(y) or any(
        isinstance(h, bool) or not isinstance(h, (int, np.integer)) or not 1 <= h <= maximum for h in horizons
    ):
        raise ValueError("path horizons must be positive and within the observed and signed limits")

    order = _MASK_ORDERS.get(policy)
    costs = historical.cost_vectors(_GAMMA_M, _N_AXES)["MIX"] if order is not None else None
    masks = [None] * len(y)
    scores = [None] * len(y)
    indices_by_horizon = {}
    for index, horizon in enumerate(horizons):
        indices_by_horizon.setdefault(int(horizon), []).append(index)
    for horizon, indices in indices_by_horizon.items():
        paths = y[indices, :horizon]
        selected = (np.ones_like(paths, dtype=bool) if order is None
                    else historical.online_masks(paths, _MASK_WINDOW, costs, order))
        scanned, _ = historical.masked_scan(paths, selected, s2)
        selected.flags.writeable = False
        scanned.flags.writeable = False
        for index, mask, score in zip(indices, selected, scanned, strict=True):
            masks[index], scores[index] = mask, score
    return ScorePaths(tuple(masks), tuple(scores))


def _finite_threshold(threshold):
    value = np.asarray(threshold)
    if value.ndim != 0 or value.dtype.kind not in "fiu" or not np.isfinite(float(value)):
        raise ValueError("threshold must be a finite number")
    return float(value)


def first_hit(scores, threshold):
    """Return the first day at or above the threshold, or -1."""
    scores = np.asarray(scores)
    if scores.ndim != 1 or not scores.size or scores.dtype.kind not in "fiu" or not np.isfinite(scores).all():
        raise ValueError("first hit requires a nonempty finite score path")
    days = np.flatnonzero(scores >= _finite_threshold(threshold))
    return int(days[0]) + 1 if days.size else -1


def _replay_rows(specs, calendar, levels, paths, score_ids):
    rows = []
    for role, a, b in specs:
        for reading, policy, threshold in levels:
            score_id = score_ids[(policy, a, b)]
            scores = paths[score_id].scores
            hit = first_hit(scores, threshold)
            index = None if hit == -1 else a + hit - 1
            date = None if index is None else calendar.dates[index]
            rows.append(ReplayRow(role, a, b, policy, reading, threshold, score_id, float(scores.max()),
                                  hit, index, date, calendar.dates[b - 1]))
    return tuple(rows)


def replay(calendar, frame_id, policies, thresholds, score_cache):
    """Replay evaluation epochs and windows from cold starts with shared score paths."""
    if (type(calendar) is not Calendar or type(score_cache) is not ScoreCache
            or type(frame_id) is not str or frame_id != score_cache.frame_id):
        raise ValueError("replay calendar and score cache must match the frame identity")
    policies = tuple(policies)
    if (not policies or any(type(policy) is not str or (policy != "FULL_K" and policy not in _MASK_ORDERS)
                            for policy in policies) or len(set(policies)) != len(policies)):
        raise ValueError("replay requires distinct signed policies")
    role = score_cache.role
    readings = _READINGS[role]
    if not isinstance(thresholds, Mapping) or set(thresholds) != set(readings):
        raise ValueError("threshold readings do not match the replay role")
    for reading in readings:
        if not isinstance(thresholds[reading], Mapping) or not thresholds[reading].keys() >= set(policies):
            raise ValueError("threshold policy set is incomplete")
    levels = [(reading, policy, _finite_threshold(thresholds[reading][policy]))
              for policy in policies for reading in readings]

    frame_start, frame_stop = _REFERENCE_ROLES[role]
    if calendar.spans.get(role) != (frame_start, frame_stop) or len(calendar.dates) < frame_stop:
        raise ValueError("calendar does not cover the signed replay span")
    signed_epochs = _cold_epochs(frame_start, frame_stop, _HORIZON)
    if calendar.epochs.get(role) != signed_epochs:
        raise ValueError("calendar epochs differ from the signed replay boundaries")
    epochs = [(role, a, b) for a, b in signed_epochs]
    windows = []
    for window_role in _REPLAY_WINDOWS[role]:
        start, stop = _REFERENCE_ROLES[window_role]
        candidates = calendar.starts.get(window_role)
        if (type(candidates) is not range or not candidates or candidates.step != 1
                or candidates.start < start or candidates.stop > stop - _HORIZON + 1):
            raise ValueError("calendar window starts lie outside the signed role")
        windows.extend((window_role, a, a + _HORIZON) for a in candidates)
    bounds = tuple(dict.fromkeys((a, b) for _, a, b in (*epochs, *windows)))
    inputs = {(a, b): score_cache.projected[a - frame_start:b - frame_start] for a, b in bounds}
    input_digests = {(a, b): _frame_digest(path) for (a, b), path in inputs.items()}

    cache = score_cache._paths
    paths, score_ids = {}, {}
    for policy in policies:
        missing_by_horizon = {}
        for a, b in bounds:
            if (policy, a, b) not in cache:
                missing_by_horizon.setdefault(b - a, []).append((a, b))
        for horizon, missing in missing_by_horizon.items():
            for offset in range(0, len(missing), _REPLAY_BATCH):
                batch = missing[offset:offset + _REPLAY_BATCH]
                projected = np.stack([inputs[span] for span in batch])
                scored = score_paths(projected, policy, _SCAN_PRIOR, (horizon,) * len(batch))
                for (a, b), mask, scores in zip(batch, scored.masks, scored.scores, strict=True):
                    cache[policy, a, b] = (mask, scores)

        for a, b in bounds:
            identity = (frame_id, policy, a, b, "cold", _SCAN_PRIOR, input_digests[a, b])
            encoded = json.dumps(identity, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            score_id = hashlib.sha256(encoded).hexdigest()
            score_ids[policy, a, b] = score_id
            mask, scores = cache[policy, a, b]
            paths[score_id] = ReplayPath(calendar.dates[a:b], mask, scores)
    return ReplayTables(_replay_rows(epochs, calendar, levels, paths, score_ids),
                        _replay_rows(windows, calendar, levels, paths, score_ids), MappingProxyType(paths))


def _value_extents(shape, fortran_order, a, b):
    rows, columns = shape
    if not 0 <= a < b <= min(rows, _FIRST_EXCLUDED_ROW):
        raise NativeSourceError("span exceeds the row cut")
    if fortran_order:
        return tuple((_HEADER_SIZE + _ITEM_SIZE * (j * rows + a), _ITEM_SIZE * (b - a)) for j in range(columns))
    return ((_HEADER_SIZE + _ITEM_SIZE * a * columns, _ITEM_SIZE * (b - a) * columns),)


def read_span(handle, span, mode, authority):
    """Hash a single authorized physical span without exposing return values."""
    issuer = handle._issuer if type(handle) is PanelMetadata else None
    expected_authority = _A2_SOURCE_AUTHORITY if issuer is _ISSUED_A2_SOURCE else _A2_AUTHORITY
    if type(mode) is not str or mode != "hash_only" or type(authority) is not str or authority != expected_authority:
        raise NativeSourceError("fixture read authority refused")
    if issuer not in (_ISSUED_FIXTURE, _ISSUED_A2_SOURCE):
        raise NativeSourceError("invalid fixture handle")
    return _read_span(handle, span)[0]


def read_vi2_fixture_span(handle, span, authority):
    """Materialize one authenticated fixture span with its positioned-read attestation."""
    if (type(handle) is not PanelMetadata or handle._issuer is not _ISSUED_VI2_FIXTURE
            or type(authority) is not str or authority != _VI2_FIXTURE_AUTHORITY):
        raise NativeSourceError("VI.2 value read authority refused")
    return _read_span(handle, span, materialize=True)


def _read_span(handle, span, *, materialize=False):
    if (type(span) is not tuple or len(span) != 2 or any(type(row) is not int for row in span)
            or span not in _SPAN_ROLES):
        raise NativeSourceError("unapproved physical span")
    if span in handle._read_spans:
        raise NativeSourceError("invalid fixture handle or repeated physical span")
    a, b = span
    if b > min(len(handle.dates), _FIRST_EXCLUDED_ROW) or handle.dates[b - 1] > _LAST_ALLOWED_DATE:
        raise NativeSourceError("span exceeds the row or date cut")
    _verify_source(handle._fd, handle._parent, handle._name, handle._identity)
    extents = _value_extents(_PANEL_SHAPE, True, a, b)
    roles = _SPAN_ROLES[span]
    digests = {}
    for role, (lo, hi) in roles.items():
        descriptor = {
            "a": lo, "b": hi, "protocol": _PROTOCOL, "role": role,
            "header_sha256": _PANEL_HEADER_SHA256, "calendar_sha256": handle.calendar_sha256,
            "assets_order_sha256": handle.assets_order_sha256,
        }
        encoded = json.dumps(descriptor, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        digests[role] = hashlib.sha256(encoded + b"\x00")

    values = np.empty((b - a, _PANEL_SHAPE[1]), dtype="<f8", order="F") if materialize else None
    handle._read_spans.add(span)
    try:
        for column, (offset, size) in enumerate(extents):
            base = _HEADER_SIZE + _ITEM_SIZE * column * _PANEL_SHAPE[0]
            if offset < base or offset + size > base + _ITEM_SIZE * _FIRST_EXCLUDED_ROW:
                raise NativeSourceError("positioned read exceeds the column cut")
            data = _pread_exact(handle._fd, size, offset)
            try:
                if values is not None:
                    values[:, column] = np.frombuffer(data, dtype="<f8")
                for role, (lo, hi) in roles.items():
                    digests[role].update(data[_ITEM_SIZE * (lo - a):_ITEM_SIZE * (hi - a)])
            finally:
                del data
        _verify_source(handle._fd, handle._parent, handle._name, handle._identity)
        role_digests = MappingProxyType({role: digest.hexdigest() for role, digest in digests.items()})
    except OSError as exc:
        raise NativeSourceError("fixture positioned read failed") from exc
    finally:
        digests.clear()
    return (SpanAttestation(span, role_digests, sum(size for _, size in extents), len(extents), extents,
                            _PROTOCOL, _PANEL_HEADER_SHA256, handle.calendar_sha256, handle.assets_order_sha256),
            values)
