import csv
import hashlib
import io
import json
import math
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from itertools import combinations, permutations
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.pca_drift_benchmark import rank_threshold as historical_rank_threshold
from experiments.pca_info_online_native import ReplayRow, first_hit, score_paths
from jepadrift import pipelines


_D6_MANIFEST_SHA256 = "84525d9435f5b4ca6b437d6179937af78022cd3d873455b5b3e2497aa90cd221"
_D6_COMMON_THRESHOLDS = {
    "ONLINE_INFO_MIX_W128": "0x1.47f6522ab5145p-5",
    "ONLINE_PREFIX_MIX_W128": "0x1.d9e08197e9212p-6",
    "FULL_K": "0x1.14402d44a62dfp-5",
}
_D6_COMMON_PRIOR = 0.0034068772765664954
_D6_PUBLICATION = (Path(__file__).resolve().parents[1] / "results/pca_info_online"
                   / "d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00")
_D6_MANIFEST_MAX_BYTES = 65536
_QP_SPAN = (4090, 5031)
_QP_LENGTH = _QP_SPAN[1] - _QP_SPAN[0]
_QP_TRIMS = {"T15": (0.15, 141), "T10": (0.10, 94)}
_QP_HEADER = b'{"dtype":"<f8","order":"C","shape":[941,20]}\n'
_QP_WIRE_FLOAT = re.compile(r"-?0x[0-9a-f]+(?:\.[0-9a-f]+)?p[+-][0-9]+")
_QP_MC_CRITICALS_SHA256 = "d195f8e01a45bf5fa3fc9e7d9ff4298d85c9a6639dd802c35af261f036b989f3"
_QP_BACKENDS = {
    "OFFICIAL": ("1.1.0", "OFFICIAL"),
    "P1": ("1.1.0.9001", "OFFICIAL"),
    "P2": ("1.1.0.9002", "MC"),
    "P1P2": ("1.1.0.9003", "MC"),
}
_QP_SPEC = {
    "n": 20, "q": 20, "bigt": _QP_LENGTH, "m": 5, "robust": "hac", "coef_breaks": "all", "restart": "none",
    "brv": False, "prewhit": False, "hetq": False, "verbose": False, "test_level": 0.05, "ci_level": 0.95,
    "cv_columns": 4, "cv_active_column": 2, "y_names": [f"z{j:02d}" for j in range(1, 21)],
}
_QP_NO_ROOM = "No segment has enough observations to insert an additional break."
_QP_EST_LIMIT = "`est()` reached `max_outer` before break dates converged."
_QP_CI_LIMIT = "`cvg()` reached the iteration limit; CI may be inaccurate."
_QP_NEGATIVE_EIGENVALUES = "`M` has negative eigenvalues; setting them to zero in `sqrm()`."
_QP_FIXED_POINT_LIMIT = re.compile(
    r"[a-zA-Z0-9_() /-]+ did not converge within max_iter = [0-9]+ \(tol = [0-9.eE+-]+\)\."
)
_READING_ROLE = {
    "BRIDGE_D6_THRESH": "A_LONG", "BRIDGE_NATIVE_THRESH": "A_LONG", "NATIVE_FROZEN_REFERENCE": "EVAL_PRE2020",
}
_REPLAY_SPANS = {"A_LONG": _QP_SPAN, "EVAL_PRE2020": (4593, 5031)}
_ASSOCIATION_HORIZON = 60
_WINDOW_HORIZON = 250
_DATE_RADIUS = 20
_AVAILABLE_CATALOGUES = {"AVAILABLE_ZERO", "AVAILABLE_NONEMPTY"}


@dataclass(frozen=True)
class RankRecord:
    n: int
    r: int
    b: float
    h: float
    exceedances: int
    ties: int
    distinct: int


@dataclass(frozen=True)
class BridgeThresholds:
    thresholds: Mapping[str, float]
    manifest_sha256: str
    calibration_sha256: str


class QPIntegrityError(ValueError):
    pass


@dataclass(frozen=True)
class Catalog:
    trim_id: str
    reference_status: str
    k: int | None
    breaks: tuple[int, ...]
    onsets: tuple[int, ...]
    as_of: int
    selection_stop: str | None
    ci_status: str | None
    reasons: tuple[str, ...]
    seq_status: Mapping[int, str]
    critical_domain_status: str
    inference_mode: str = "DESCRIPTIVE_ONLY"
    fixture_only: bool = True


@dataclass(frozen=True)
class StabilityTable:
    status: str
    pairs: tuple[tuple[int, int], ...]
    unmatched_t15: tuple[int, ...] | None
    unmatched_t10: tuple[int, ...] | None


@dataclass(frozen=True)
class EventAssociation:
    policy: str
    reading: str
    event_id: int
    onset: int
    status: str
    epoch_start: int | None
    epoch_stop: int | None
    next_onset: int | None
    end: int | None
    exposure: int | None
    alarm_index: int | None
    lag: int | None
    loss_h60: int | None


@dataclass(frozen=True)
class PolicySummary:
    n_events: int
    n_out_of_scope: int
    n_in_scope: int
    n_matched: int
    n_pretriggered: int
    n_no_hit_full: int
    n_no_hit_truncated: int
    n_h60: int
    n_matched_h60: int
    n_alarms: int
    n_unmatched_alarms: int
    coverage: float | None
    coverage_h60: float | None
    mean_loss_h60: float | None


@dataclass(frozen=True)
class AssociationContrast:
    event_id: int
    left_policy: str
    right_policy: str
    left_status: str
    right_status: str
    loss_h60_difference: int | None
    matched_lag_difference: int | None


@dataclass(frozen=True)
class AssociationTables:
    reference_status: str
    role: str
    events: tuple[EventAssociation, ...]
    summaries: Mapping[str, PolicySummary]
    unmatched_alarms: tuple[tuple[str, int], ...] | None
    contrasts: tuple[AssociationContrast, ...]


@dataclass(frozen=True)
class DateScenario:
    moved_event: int | None
    onset: int | None
    associations: AssociationTables


@dataclass(frozen=True)
class DateSensitivitySummary:
    event_id: int
    policy: str
    match_status: str
    status_unstable: bool
    min_matched_lag: int | None
    max_matched_lag: int | None
    scenarios: int


@dataclass(frozen=True)
class SensitivityTables:
    status: str
    reason: str | None
    scenarios: tuple[DateScenario, ...]
    common_h60: tuple[int, ...]
    common_h60_losses: Mapping[str, tuple[float, float, float]] | None
    event_summaries: tuple[DateSensitivitySummary, ...]


@dataclass(frozen=True)
class QuietWindow:
    role: str
    reading: str
    policy: str
    start: int
    stop: int
    status: str
    n_events_near: int | None
    score_id: str
    first_hit: int


@dataclass(frozen=True)
class QuietCounts:
    n_total: int
    n_out_of_support: int
    n_event_near: int
    n_quiet: int
    n_alarm_quiet: int


@dataclass(frozen=True)
class QuietTables:
    status: str
    reason: str | None
    windows: tuple[QuietWindow, ...]
    counts: Mapping[tuple[str, str, str], QuietCounts]
    fractions: Mapping[tuple[str, str, str], float | None]


@dataclass(frozen=True)
class SegmentDiagnostics:
    covariance_trace: float
    off_diagonal_correlation_rms: float | None
    energy_quantiles: tuple[float, float, float]
    score_lag1: float | None
    energy_lag1: float | None


@dataclass(frozen=True)
class LabelRecord:
    event_id: int
    onset: int
    before_length: int
    after_length: int
    before_norm_sq: float
    after_norm_sq: float
    contrast_norm_sq: float
    covariance_change_norm: float
    before: SegmentDiagnostics
    after: SegmentDiagnostics
    opportunities: Mapping[str, int | None]
    as_of: int


@dataclass(frozen=True)
class LabelQualityTable:
    status: str
    rows: tuple[LabelRecord, ...]

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        return self.rows[index]


@dataclass(frozen=True)
class OnsetAssistedRow:
    event_id: int
    onset: int
    policy: str
    threshold: float
    status: str
    end: int | None
    exposure: int | None
    alarm_index: int | None
    lag: int | None
    loss_h60: int | None


def rank_threshold(maxima):
    """Return the signed nextafter threshold and realized empirical rank diagnostics."""
    maxima = np.asarray(maxima, dtype=np.float64)
    h, r, exceedances = historical_rank_threshold(maxima, 0.05, "GE")
    n = int(maxima.size)
    boundary = float(np.sort(maxima)[n - r - 1])
    return RankRecord(n, int(r), boundary, h, exceedances, int(np.count_nonzero(maxima == boundary)),
                      int(np.unique(maxima).size))


def _read_bridge_artifact(path, name, maximum, expected_size=None):
    requested = Path(path).absolute()
    if requested.name != name or ".." in requested.parts:
        raise ValueError(f"unexpected bridge artifact path for {name}")
    try:
        parent = requested.parent.resolve(strict=True)
        if parent != _D6_PUBLICATION and not parent.is_relative_to("/tmp"):
            raise ValueError(f"bridge artifact directory is outside the authorized scope for {name}")
        fd = os.open(parent / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb", buffering=0) as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= maximum
                    or (expected_size is not None and info.st_size != expected_size)):
                raise ValueError(f"unexpected bridge artifact type or size for {name}")
            raw = stream.read(info.st_size + 1)
            if len(raw) != info.st_size:
                raise ValueError(f"bridge artifact size changed while reading {name}")
            return raw
    except OSError as exc:
        raise ValueError(f"cannot read bridge artifact {name}") from exc


def load_bridge_thresholds(manifest_path, csv_path):
    """Verify the signed D6 publication and extract the three effective COMMON thresholds."""
    manifest_raw = _read_bridge_artifact(manifest_path, "manifest.json", _D6_MANIFEST_MAX_BYTES)
    manifest_digest = hashlib.sha256(manifest_raw).hexdigest()
    if manifest_digest != _D6_MANIFEST_SHA256:
        raise ValueError("bridge manifest does not match the signed SHA-256")
    manifest = json.loads(manifest_raw)
    entry, = [table for table in manifest["tables"] if table["name"] == "calibration.csv"]
    calibration_raw = _read_bridge_artifact(csv_path, "calibration.csv", entry["bytes"], entry["bytes"])
    calibration_digest = hashlib.sha256(calibration_raw).hexdigest()
    if calibration_digest != entry["sha256"]:
        raise ValueError("bridge calibration CSV does not match the signed manifest")

    table = pd.read_csv(io.BytesIO(calibration_raw), float_precision="round_trip", keep_default_na=False)
    if len(table) != entry["rows"] or list(table.columns) != entry["columns"]:
        raise ValueError("bridge calibration CSV schema does not match the signed manifest")
    common = table.loc[
        (table["source_block_id"] == "CAL") & (table["kind"] == "CAL_THRESHOLDS") & (table["prior"] == "COMMON")
    ]
    if (len(common) != len(_D6_COMMON_THRESHOLDS) or set(common["policy"]) != _D6_COMMON_THRESHOLDS.keys()
            or not (common["design_id"] == manifest["design_id"]).all()
            or not (common["realization_id"] == manifest["realization_id"]).all()
            or not (common["alias_of"] == "NA").all() or not (common["rule"] == "GE_NEXTAFTER").all()
            or not (common["s2"] == _D6_COMMON_PRIOR).all()):
        raise ValueError("bridge COMMON calibration identity is inconsistent")
    thresholds = {policy: float(value) for policy, value in zip(common["policy"], common["h"], strict=True)}
    if {policy: threshold.hex() for policy, threshold in thresholds.items()} != _D6_COMMON_THRESHOLDS:
        raise ValueError("bridge COMMON thresholds differ from the signed float64 values")
    return BridgeThresholds(MappingProxyType(thresholds), manifest_digest, calibration_digest)


def _qp_record(record, fields, label):
    if not isinstance(record, Mapping) or not record.keys() >= fields:
        raise QPIntegrityError(f"missing or malformed QP {label}")
    return record


def _qp_sequence(value, label):
    if type(value) not in (tuple, list):
        raise QPIntegrityError(f"invalid QP {label}")
    return value


def encode_qp_input(frame, *, trim_id, test_level):
    """Encode a finite T941 by 20 float64 frame in signed C order."""
    if (type(trim_id) is not str or trim_id not in _QP_TRIMS or type(test_level) is not float or test_level != .05
            or type(frame) is not np.ndarray or frame.shape != (_QP_LENGTH, 20) or frame.dtype != np.dtype("<f8")):
        raise QPIntegrityError("QP_MC_CRITICALS_UNSUPPORTED_TUPLE")
    if not np.isfinite(frame).all():
        raise QPIntegrityError("QP input must be entirely finite")
    return _QP_HEADER + frame.tobytes(order="C")


def _qp_wire_object(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate key")
    for key, value in pairs:
        if type(value) is str and _QP_WIRE_FLOAT.fullmatch(value):
            record[key] = float.fromhex(value)
        elif type(value) is str and value in {"Inf", "-Inf"}:
            record[key] = float(value)
    return record


def _qp_wire_constant(token):
    raise ValueError(f"invalid JSON numeric constant {token}")


def decode_qp_result(payload):
    """Decode an R response while preserving exact hexadecimal test statistics."""
    if type(payload) is not bytes or not 0 < len(payload) <= 1 << 20:
        raise QPIntegrityError("invalid QP wire response size")
    try:
        result = json.loads(payload.decode("utf-8"), object_pairs_hook=_qp_wire_object,
                            parse_float=_qp_wire_constant, parse_constant=_qp_wire_constant)
    except (ValueError, OverflowError, RecursionError) as exc:
        raise QPIntegrityError("invalid QP wire response") from exc
    if type(result) is not dict:
        raise QPIntegrityError("invalid QP wire response envelope")
    return result


def _qp_number(raw):
    if raw is None or (type(raw) is str and raw == "NA"):
        return math.nan
    if type(raw) not in (float, int):
        raise QPIntegrityError("invalid QP numeric field encoding")
    try:
        return float(raw)
    except OverflowError as exc:
        raise QPIntegrityError("QP numeric field is outside float64") from exc


def _qp_same_number(raw, echo):
    if raw is None or type(raw) is str or echo is None or type(echo) is str:
        return type(raw) is type(echo) and raw == echo
    return _qp_number(raw).hex() == _qp_number(echo).hex()


def _qp_test(record, label):
    record = _qp_record(record, {"stat", "cv"}, label)
    return _qp_number(record["stat"]), _qp_number(record["cv"])


def _qp_gaps(partition):
    bounds = (0, *partition, _QP_LENGTH)
    return tuple(b - a for a, b in zip(bounds, bounds[1:]))


def _qp_check_spec(spec, trim, h):
    expected = {**_QP_SPEC, "trim": trim, "h": h}
    spec = _qp_record(spec, expected.keys() | {"y_rows"}, "specification")
    if any(type(spec[key]) is not type(value) or spec[key] != value for key, value in expected.items()):
        raise QPIntegrityError("QP specification does not match the signed options")
    rows = _qp_sequence(spec["y_rows"], "row map")
    if len(rows) != _QP_LENGTH or any(type(row) is not int or row != i for i, row in enumerate(rows, start=1)):
        raise QPIntegrityError("QP row map is not the signed identity map")


def _qp_partitions(raw, h, reasons):
    raw = _qp_sequence(raw, "candidate partitions")
    if len(raw) != _QP_SPEC["m"]:
        raise QPIntegrityError("wrong number of QP candidate partitions")
    partitions = {}
    for k, partition in enumerate(raw, start=1):
        if partition is None or (type(partition) is str and partition == "NA"):
            reasons.append(f"PARTITION_UNAVAILABLE_{k}")
            continue
        partition = _qp_sequence(partition, f"partition {k}")
        if len(partition) != k or any(type(bound) is not int for bound in partition) or min(_qp_gaps(partition)) < h:
            raise QPIntegrityError(f"QP partition {k} violates signed trimming or order")
        partitions[k] = tuple(partition)
    return partitions


def _qp_conditions(raw, computed, partitions, h, reasons):
    conditions = _qp_sequence(raw, "conditions")
    no_room = {l for l in computed if l in partitions and max(_qp_gaps(partitions[l])) < 2 * h}
    seen_no_room = set()
    ci_warning = False
    last_seq = 0
    for index, item in enumerate(conditions, start=1):
        condition = _qp_record(item, {"ordinal", "class", "call", "stage", "l", "message"}, "condition")
        call, stage, l, message = (condition[key] for key in ("call", "stage", "l", "message"))
        if type(condition["ordinal"]) is not int or condition["ordinal"] != index or any(
            type(value) is not str for value in (condition["class"], call, stage, message)
        ):
            raise QPIntegrityError("invalid QP condition order or fields")
        if stage == "SEQ":
            if type(l) is not int or l not in computed or l < last_seq:
                raise QPIntegrityError("invalid QP sequential condition attribution")
            last_seq = l
        elif l is not None:
            raise QPIntegrityError("QP condition has a sequential index outside SEQ")
        if condition["class"] != "simpleWarning":
            reasons.append("UNKNOWN_CONDITION")
        elif (call, stage, message) == ("seqf", "SEQ", _QP_NO_ROOM):
            if l not in no_room or l in seen_no_room or computed[l][1][0] != 0.0:
                raise QPIntegrityError("QP no-room warning contradicts the partition or statistic")
            seen_no_room.add(l)
        elif (call, stage, message) == ("cvg", "CI", _QP_CI_LIMIT):
            ci_warning = True
        elif ((call, message) == ("est", _QP_EST_LIMIT)
              or (call == "fixed_point" and _QP_FIXED_POINT_LIMIT.fullmatch(message))):
            reasons.append("NONCONVERGED")
        elif (call, message) == ("sqrm", _QP_NEGATIVE_EIGENVALUES):
            reasons.append("NEGATIVE_EIGENVALUES")
        else:
            reasons.append("UNKNOWN_CONDITION")
    if seen_no_room != no_room:
        raise QPIntegrityError("QP structural zero is missing its no-room warning")
    return no_room, ci_warning


def _qp_test_reasons(stat, cv, label, reasons):
    if not math.isfinite(stat) or stat < 0:
        reasons.append(f"{label}_INVALID")
    if not math.isfinite(cv) or cv <= 0:
        reasons.append(f"{label}_CV_INVALID")


def _qp_gt(stat, cv):
    return math.isfinite(stat) and math.isfinite(cv) and stat > cv


def _qp_selection(report, wdmax, wd_pair, computed, no_room, reasons):
    report = _qp_record(report, {"breaks", "level", "m", "wdmax", "wdmax_cv", "wdmax_sig", "sequential"}, "selection")
    reported, stat, cv = report["breaks"], *wd_pair
    if (type(report["m"]) is not int or report["m"] != _QP_SPEC["m"]
            or type(report["level"]) is not float or report["level"] != _QP_SPEC["test_level"]
            or not _qp_same_number(report["wdmax"], wdmax["stat"])
            or not _qp_same_number(report["wdmax_cv"], wdmax["cv"])):
        raise QPIntegrityError("QP selection WDmax echo differs from active output")
    significant = _qp_gt(stat, cv) if math.isfinite(stat) else "NA"
    if type(report["wdmax_sig"]) is not type(significant) or report["wdmax_sig"] != significant:
        raise QPIntegrityError("QP WDmax decision differs from the strict replay")

    selected = None if significant == "NA" else int(significant)
    stop = "WDMAX_UNAVAILABLE" if selected is None else "WDMAX_NOT_REJECTED"
    seq_status = {l: "NO_ADMISSIBLE_INSERTION" if l in no_room else "NOT_REACHED" for l in computed}
    expected_trail = []
    if selected == 1:
        for l in range(1, _QP_SPEC["m"]):
            if l not in computed:
                stop = "REACHED_SEQ_MISSING"
                reasons.append(stop)
                break
            record, (stat, cv) = computed[l]
            _qp_test_reasons(stat, cv, f"REACHED_SEQ_{l}", reasons)
            reject = _qp_gt(stat, cv)
            expected_trail.append((l, record, reject))
            if not reject:
                stop = "NO_ADMISSIBLE_INSERTION" if l in no_room else "SEQ_NOT_REJECTED"
                if not (math.isfinite(stat) and stat >= 0 and math.isfinite(cv) and cv > 0):
                    stop = "REACHED_SEQ_UNAVAILABLE"
                seq_status[l] = stop
                break
            seq_status[l] = "REJECTED"
            selected = l + 1
        else:
            stop = "M_REACHED"

    trail = _qp_sequence(report["sequential"], "selection trail")
    if len(trail) != len(expected_trail):
        raise QPIntegrityError("QP sequential trail length differs from the replay")
    for item, (l, record, reject) in zip(trail, expected_trail, strict=True):
        step = _qp_record(item, {"l", "stat", "cv", "sig"}, "selection step")
        if (type(step["l"]) is not int or step["l"] != l or step["sig"] is not reject
                or not _qp_same_number(step["stat"], record["stat"]) or not _qp_same_number(step["cv"], record["cv"])):
            raise QPIntegrityError("QP sequential trail differs from the strict replay")
    expected = "NA" if selected is None else selected
    if type(reported) is not type(expected) or reported != expected:
        raise QPIntegrityError("QP selected break count differs from the strict replay")
    return selected, stop, MappingProxyType(seq_status)


def _qp_estimation(raw, selected, partitions, ci_warning):
    if not selected:
        if raw is not None:
            raise QPIntegrityError("QP zero or missing selection cannot have a fitted partition")
        return (), "NOT_APPLICABLE"
    estimation = _qp_record(raw, {"breaks", "ci"}, "selected estimation")
    breaks = tuple(_qp_sequence(estimation["breaks"], "selected breaks"))
    if any(type(bound) is not int for bound in breaks) or len(breaks) != selected:
        raise QPIntegrityError("QP estimate has the wrong number or type of break boundaries")
    if selected in partitions and breaks != partitions[selected]:
        raise QPIntegrityError("QP estimate differs from its selected candidate partition")
    ci = estimation["ci"]
    missing_ci = ci is None
    if ci is not None:
        intervals = _qp_sequence(ci, "date intervals")
        if len(intervals) != selected:
            raise QPIntegrityError("QP confidence interval count differs from the selected breaks")
        for interval, bound in zip(intervals, breaks, strict=True):
            pair = _qp_record(interval, {"lower", "upper"}, "date interval")
            lower, upper = _qp_number(pair["lower"]), _qp_number(pair["upper"])
            if not (math.isfinite(lower) and math.isfinite(upper)):
                missing_ci = True
            elif not 1 <= lower <= bound <= upper <= _QP_LENGTH:
                raise QPIntegrityError("QP confidence bounds contradict the selected break")
    ci_status = "UNAVAILABLE_NONCONVERGED" if ci_warning else "MISSING" if missing_ci else "UNQUALIFIED"
    return breaks, ci_status


def _qp_mc_criticals(data, trim_id):
    if type(data) is not bytes or hashlib.sha256(data).hexdigest() != _QP_MC_CRITICALS_SHA256:
        raise QPIntegrityError("QP domain requires the sealed MC criticals")
    table = {(row["test"], int(row["index"])): float(row["critical"])
             for row in csv.DictReader(io.StringIO(data.decode("ascii"))) if row["trim"] == trim_id}
    weights = {index: table.pop((test, index)) for test, index in tuple(table) if test == "weights"}
    expected = {("cvlr", k) for k in range(1, 6)} | {("cvwd", 1)} | {("supseq", l) for l in range(1, 5)}
    if table.keys() != expected or any(not math.isfinite(cv) or cv <= 0. for cv in table.values()):
        raise QPIntegrityError("QP sealed MC criticals have an invalid active-column layout")
    if weights.keys() != set(range(1, 6)) or any(
        weight.hex() != (table["cvlr", 1] / table["cvlr", k]).hex() for k, weight in weights.items()
    ):
        raise QPIntegrityError("QP sealed MC weights differ from the exact SupF ratios")
    return table, weights


def _qp_check_mc_criticals(critical_table, supf, wd_pair, computed):
    table, weights = critical_table
    supf_pairs = tuple(_qp_test(record, "SupF") for record in supf)
    test_criticals = {("cvlr", k): cv for k, (_, cv) in enumerate(supf_pairs, 1)}
    test_criticals["cvwd", 1] = wd_pair[1]
    test_criticals.update({("supseq", l): cv for l, (_, (_, cv)) in computed.items()})
    if test_criticals.keys() != table.keys() or any(cv.hex() != table[key].hex() for key, cv in test_criticals.items()):
        raise QPIntegrityError("QP active column differs from the sealed MC criticals")
    if math.isfinite(wd_pair[0]) and all(math.isfinite(stat) for stat, _ in supf_pairs):
        wdmax = max(stat * weights[k] for k, (stat, _) in enumerate(supf_pairs, 1))
        if wdmax.hex() != wd_pair[0].hex():
            raise QPIntegrityError("QP weighted maximum differs from the sealed MC weights")


def validate_qp(raw, config, calendar):
    """Apply the R2.1 guard to decoded output before releasing any labels."""
    config = _qp_record(config, {"trim_id", "backend", "critical_domain_status"}, "validation config")
    trim_id, backend, domain = (config[key] for key in ("trim_id", "backend", "critical_domain_status"))
    if (any(type(item) is not str for item in (trim_id, backend, domain)) or trim_id not in _QP_TRIMS
            or backend not in _QP_BACKENDS or domain not in {"FIXTURE_ATTESTED", "NOT_ATTESTED", "ATTESTED_MC_CRITICALS"}
            or (domain == "ATTESTED_MC_CRITICALS" and backend != "P1P2")
            or (domain == "FIXTURE_ATTESTED" and backend == "P1P2")):
        raise QPIntegrityError("unsigned QP validation configuration")
    criticals = _qp_mc_criticals(config.get("criticals_csv"), trim_id) if domain == "ATTESTED_MC_CRITICALS" else None
    calendar = _qp_record(calendar, {"REFERENCE_SPAN"}, "reference calendar")
    span = _qp_sequence(calendar["REFERENCE_SPAN"], "reference span")
    if tuple(span) != _QP_SPAN or any(type(row) is not int for row in span):
        raise QPIntegrityError("QP reference span differs from the signed calendar")
    raw = _qp_record(raw, {"backend", "version", "critical_set", "error"}, "backend envelope")
    if (raw["backend"], raw["version"], raw["critical_set"]) != (backend, *_QP_BACKENDS[backend]):
        raise QPIntegrityError("QP backend identity differs from the selected configuration")
    as_of = _QP_SPAN[1] - 1
    if raw["error"] is not None:
        if "QP_MC_CRITICALS_UNSUPPORTED_TUPLE" in str(raw["error"]):
            raise QPIntegrityError("QP backend reported an unsupported signed tuple")
        return Catalog(trim_id, "NUMERICAL_FAILURE", None, (), (), as_of, None, None, ("R_ERROR",),
                       MappingProxyType({}), domain)
    raw = _qp_record(raw, {"spec", "breaks_by_m", "supf", "wdmax", "seq_tests", "br_selected", "estimation",
                           "conditions", "conditions_complete"}, "testing output")
    trim, h = _QP_TRIMS[trim_id]
    _qp_check_spec(raw["spec"], trim, h)
    if raw["conditions_complete"] is not True:
        raise QPIntegrityError("QP condition capture is incomplete")
    reasons = []
    partitions = _qp_partitions(raw["breaks_by_m"], h, reasons)
    supf = _qp_sequence(raw["supf"], "SupF tests")
    if len(supf) != _QP_SPEC["m"]:
        raise QPIntegrityError("wrong number of QP SupF tests")
    for k, record in enumerate(supf, start=1):
        item = _qp_record(record, {"k"}, "SupF index")
        if type(item["k"]) is not int or item["k"] != k:
            raise QPIntegrityError("QP SupF tests are out of order")
        _qp_test_reasons(*_qp_test(item, "SupF"), f"SUPF_{k}", reasons)
    wd_pair = _qp_test(raw["wdmax"], "WDmax")
    _qp_test_reasons(*wd_pair, "WDMAX", reasons)

    computed = {}
    last_l = 0
    for record in _qp_sequence(raw["seq_tests"], "computed sequential tests"):
        item = _qp_record(record, {"l"}, "sequential index")
        l = item["l"]
        if type(l) is not int or not last_l < l < _QP_SPEC["m"]:
            raise QPIntegrityError("QP computed sequential tests are out of order")
        computed[l] = (item, _qp_test(item, "SEQ"))
        last_l = l
    if criticals is not None:
        _qp_check_mc_criticals(criticals, supf, wd_pair, computed)
    no_room, ci_warning = _qp_conditions(raw["conditions"], computed, partitions, h, reasons)
    selected, stop, seq_status = _qp_selection(raw["br_selected"], raw["wdmax"], wd_pair, computed, no_room, reasons)
    breaks, ci_status = _qp_estimation(raw["estimation"], selected, partitions, ci_warning)
    if reasons or domain == "NOT_ATTESTED":
        status = "NUMERICAL_FAILURE" if reasons else "UNAVAILABLE"
        if domain == "NOT_ATTESTED":
            reasons.append("DOMAIN_NOT_ATTESTED")
        return Catalog(trim_id, status, None, (), (), as_of, None, None, tuple(dict.fromkeys(reasons)), seq_status, domain)
    status = "AVAILABLE_NONEMPTY" if selected else "AVAILABLE_ZERO"
    return Catalog(trim_id, status, selected, breaks, tuple(_QP_SPAN[0] + b for b in breaks), as_of, stop,
                   ci_status, (), seq_status, domain)


def _catalogue_events(catalog, *, check_geometry=False):
    if type(catalog) is not Catalog or catalog.trim_id not in {"L1", *_QP_TRIMS}:
        raise QPIntegrityError("invalid reference catalogue type or trim")
    if catalog.reference_status not in _AVAILABLE_CATALOGUES:
        if catalog.reference_status not in {"UNAVAILABLE", "NUMERICAL_FAILURE"} or catalog.k is not None or catalog.onsets:
            raise QPIntegrityError("unavailable catalogue contains a selection or onsets")
        return None
    onsets = catalog.onsets
    if (type(onsets) is not tuple or type(catalog.k) is not int or catalog.k != len(onsets)
            or bool(onsets) != (catalog.reference_status == "AVAILABLE_NONEMPTY")
            or any(type(onset) is not int or not _QP_SPAN[0] <= onset < _QP_SPAN[1] for onset in onsets)
            or any(a >= b for a, b in zip(onsets, onsets[1:]))):
        raise QPIntegrityError("catalogue count, order or calendar is inconsistent")
    if catalog.trim_id in _QP_TRIMS:
        if len(onsets) > _QP_SPEC["m"] or catalog.as_of != _QP_SPAN[1] - 1:
            raise QPIntegrityError("QP catalogue exceeds its signed count or calendar")
        if check_geometry and min(_qp_gaps([onset - _QP_SPAN[0] for onset in onsets])) < _QP_TRIMS[catalog.trim_id][1]:
            raise QPIntegrityError("QP catalogue violates signed trimming")
    return onsets


def resolution_stability(cat_t15, cat_t10):
    """Match the two trim catalogues without changing either event set."""
    left = _catalogue_events(cat_t15)
    right = _catalogue_events(cat_t10)
    if (cat_t15.trim_id, cat_t10.trim_id) != ("T15", "T10"):
        raise QPIntegrityError("resolution comparison requires T15 followed by T10")
    if left is None or right is None:
        status = ("BOTH_UNAVAILABLE" if left is None and right is None else
                  "PRIMARY_UNAVAILABLE" if left is None else "SENSITIVITY_UNAVAILABLE")
        return StabilityTable(status, (), None, None)

    pairs = ()
    for size in range(min(len(left), len(right)), 0, -1):
        candidates = (tuple(zip(a, b, strict=True)) for a in combinations(left, size) for b in permutations(right, size))
        pairs = min((pairing for pairing in candidates if all(abs(a - b) <= _DATE_RADIUS for a, b in pairing)),
                    key=lambda pairing: (sum(abs(a - b) for a, b in pairing), pairing), default=())
        if pairs:
            break
    matched_left = {a for a, _ in pairs}
    matched_right = {b for _, b in pairs}
    return StabilityTable("AVAILABLE", pairs, tuple(a for a in left if a not in matched_left),
                          tuple(b for b in right if b not in matched_right))


def _replay_epoch_bounds(role):
    start, stop = _REPLAY_SPANS[role]
    return tuple((a, min(a + _WINDOW_HORIZON, stop)) for a in range(start, stop, _WINDOW_HORIZON))


def _check_alarm_identity(row):
    if type(row.first_hit) is not int:
        raise QPIntegrityError("L0 first hit must be an integer")
    if row.alarm_index is None:
        if row.first_hit != -1:
            raise QPIntegrityError("L0 first hit has no absolute alarm index")
    elif (type(row.alarm_index) is not int or not row.start <= row.alarm_index < row.stop
          or row.first_hit != row.alarm_index - row.start + 1):
        raise QPIntegrityError("L0 alarm and first-hit offset disagree")


def _epoch_hits(rows, reading):
    if type(reading) is not str or reading not in _READING_ROLE:
        raise QPIntegrityError("unknown signed replay reading")
    role = _READING_ROLE[reading]
    epochs = _replay_epoch_bounds(role)
    grouped = {}
    for row in rows:
        if type(row) is not ReplayRow or row.reading not in _READING_ROLE or _READING_ROLE[row.reading] != role:
            raise QPIntegrityError("L0 epoch does not belong to the requested replay")
        if row.reading == reading:
            if row.role != role or row.policy not in _D6_COMMON_THRESHOLDS:
                raise QPIntegrityError("L0 epoch role or policy does not match the reading")
            _check_alarm_identity(row)
            grouped.setdefault(row.policy, []).append(row)
    if not grouped:
        raise QPIntegrityError("L0 replay has no epochs for the requested reading")
    ordered = {}
    for policy in _D6_COMMON_THRESHOLDS:
        if policy in grouped:
            policy_rows = tuple(sorted(grouped[policy], key=lambda row: row.start))
            if tuple((row.start, row.stop) for row in policy_rows) != epochs:
                raise QPIntegrityError("L0 epochs do not match the signed replay tiling")
            ordered[policy] = policy_rows
    return role, ordered


def _next_onset(onsets, index):
    return onsets[index + 1] if index + 1 < len(onsets) else None


def _opportunity(onset, next_onset, stop):
    end = min(onset + _ASSOCIATION_HORIZON - 1, stop - 1)
    if next_onset is not None:
        end = min(end, next_onset - 1)
    return end, end - onset + 1


def _is_full(exposure):
    return exposure == _ASSOCIATION_HORIZON


def _no_hit(exposure):
    return "NO_HIT_FULL_WINDOW" if _is_full(exposure) else "NO_HIT_TRUNCATED"


def _association_rows(onsets, epochs, reading, policy):
    records = []
    for index, onset in enumerate(onsets):
        next_onset = _next_onset(onsets, index)
        epoch = next((row for row in epochs if row.start <= onset < row.stop), None)
        if epoch is None:
            records.append(EventAssociation(policy, reading, index + 1, onset, "OUT_OF_SCOPE", None, None,
                                            next_onset, None, None, None, None, None))
            continue
        end, exposure = _opportunity(onset, next_onset, epoch.stop)
        alarm = epoch.alarm_index
        lag = None
        if alarm is not None and alarm < onset:
            status = "PRETRIGGERED"
        elif alarm is not None and alarm <= end:
            status, lag = "MATCHED", alarm - onset
        else:
            status = _no_hit(exposure)
        loss = (lag if lag is not None else _ASSOCIATION_HORIZON) if _is_full(exposure) else None
        records.append(EventAssociation(policy, reading, index + 1, onset, status, epoch.start, epoch.stop,
                                        next_onset, end, exposure, alarm, lag, loss))
    return tuple(records)


def _optional_difference(a, b):
    return a - b if a is not None and b is not None else None


def associate(catalog, epoch_hits, reading):
    """Associate catalogue events with one operational first hit per cold epoch."""
    onsets = _catalogue_events(catalog)
    role, grouped = _epoch_hits(epoch_hits, reading)
    if onsets is None:
        return AssociationTables(catalog.reference_status, role, (), MappingProxyType({}), None, ())
    by_policy = {policy: _association_rows(onsets, epochs, reading, policy) for policy, epochs in grouped.items()}
    summaries = {}
    unmatched = []
    for policy, events in by_policy.items():
        matched = {row.alarm_index for row in events if row.status == "MATCHED"}
        alarms = [row.alarm_index for row in grouped[policy] if row.alarm_index is not None]
        unmatched.extend((policy, alarm) for alarm in alarms if alarm not in matched)
        outside = sum(row.status == "OUT_OF_SCOPE" for row in events)
        in_scope = len(events) - outside
        full = [row for row in events if _is_full(row.exposure)]
        matched_h60 = sum(row.status == "MATCHED" for row in full)
        summaries[policy] = PolicySummary(
            len(events), outside, in_scope, len(matched), sum(row.status == "PRETRIGGERED" for row in events),
            sum(row.status == "NO_HIT_FULL_WINDOW" for row in events),
            sum(row.status == "NO_HIT_TRUNCATED" for row in events), len(full), matched_h60,
            len(alarms), len(alarms) - len(matched), len(matched) / in_scope if in_scope else None,
            matched_h60 / len(full) if full else None, sum(row.loss_h60 for row in full) / len(full) if full else None,
        )
    contrasts = tuple(
        AssociationContrast(a.event_id, left, right, a.status, b.status,
                            _optional_difference(a.loss_h60, b.loss_h60), _optional_difference(a.lag, b.lag))
        for left, right in combinations(by_policy, 2)
        for a, b in zip(by_policy[left], by_policy[right], strict=True)
    )
    return AssociationTables(catalog.reference_status, role, tuple(row for rows in by_policy.values() for row in rows),
                             MappingProxyType(summaries), tuple(unmatched), contrasts)


def _onset_support(trim_id):
    gap = _QP_TRIMS[trim_id][1] if trim_id in _QP_TRIMS else 0
    return (_QP_SPAN[0] + gap, _QP_SPAN[1] - gap if gap else _QP_SPAN[1] - 1)


def _date_moves(onsets, index, trim_id):
    onset = onsets[index]
    gap = _QP_TRIMS[trim_id][1]
    first, last = _onset_support(trim_id)
    lower = max(first, onset - _DATE_RADIUS, onsets[index - 1] + gap if index else first)
    upper = min(last, onset + _DATE_RADIUS, onsets[index + 1] - gap if index + 1 < len(onsets) else last)
    return range(lower, upper + 1)


def _model_ci_reason(catalog):
    return {"MISSING": "CI_MISSING", "UNQUALIFIED": "CI_NOT_QUALIFIED",
            "UNAVAILABLE_NONCONVERGED": "CI_NONCONVERGED"}.get(catalog.ci_status, "DESCRIPTIVE_ONLY")


def _date_summaries(scenarios):
    rows = []
    for baseline in scenarios[0].associations.events:
        alternatives = [baseline]
        for scenario in scenarios[1:]:
            if scenario.moved_event == baseline.event_id:
                alternatives.extend(row for row in scenario.associations.events
                                    if row.event_id == baseline.event_id and row.policy == baseline.policy)
        matched = [row for row in alternatives if row.status == "MATCHED"]
        outcomes = {(row.status, row.alarm_index if row.lag is not None else None) for row in alternatives}
        if not matched:
            status = "NEVER_MATCHED"
        elif len(outcomes) == 1:
            status = "ALWAYS_MATCHED_SAME_ALARM"
        else:
            status = "SOMETIMES_MATCHED"
        lags = [row.lag for row in matched]
        rows.append(DateSensitivitySummary(baseline.event_id, baseline.policy, status, len(outcomes) > 1,
                                           min(lags, default=None), max(lags, default=None), len(alternatives)))
    return tuple(rows)


def date_sensitivity(catalog, epoch_hits, reading, variant):
    """Reassociate the complete catalogue for each admissible single-onset move."""
    onsets = _catalogue_events(catalog, check_geometry=True)
    if catalog.trim_id not in _QP_TRIMS:
        raise QPIntegrityError("date sensitivity requires a QP trim catalogue")
    if variant not in {"FIXED_DATE_RADIUS20", "MODEL_DATE_INTERVAL"}:
        raise QPIntegrityError("unknown signed date sensitivity variant")
    if onsets is None or variant == "MODEL_DATE_INTERVAL":
        reason = catalog.reference_status if onsets is None else _model_ci_reason(catalog)
        return SensitivityTables("UNAVAILABLE", reason, (), (), None, ())
    epochs = tuple(epoch_hits)
    scenarios = [DateScenario(None, None, associate(catalog, epochs, reading))]
    for index, current in enumerate(onsets):
        for moved in _date_moves(onsets, index, catalog.trim_id):
            if moved != current:
                altered = (*onsets[:index], moved, *onsets[index + 1:])
                candidate = replace(catalog, onsets=altered, breaks=tuple(onset - _QP_SPAN[0] for onset in altered))
                scenarios.append(DateScenario(index + 1, moved, associate(candidate, epochs, reading)))

    opportunities = [{row.event_id for row in scenario.associations.events if _is_full(row.exposure)}
                     for scenario in scenarios]
    common = set.intersection(*opportunities)
    common_losses = None
    if common:
        losses = {}
        for policy in scenarios[0].associations.summaries:
            values = [sum(row.loss_h60 for row in scenario.associations.events
                          if row.policy == policy and row.event_id in common) / len(common) for scenario in scenarios]
            losses[policy] = (values[0], min(values), max(values))
        common_losses = MappingProxyType(losses)
    return SensitivityTables("AVAILABLE", None, tuple(scenarios), tuple(sorted(common)), common_losses,
                             _date_summaries(scenarios))


def quiet(catalog, window_hits, variant):
    """Count event-free eligible cold windows without rerunning the monitor."""
    onsets = _catalogue_events(catalog, check_geometry=True)
    if variant not in {"POINT_QUIET", "FIXED_DATE_RADIUS20", "MODEL_DATE_INTERVAL"}:
        raise QPIntegrityError("unknown signed quiet-window variant")
    if onsets is None or variant == "MODEL_DATE_INTERVAL" or (catalog.trim_id == "L1" and variant != "POINT_QUIET"):
        reason = (catalog.reference_status if onsets is None else
                  "L1_POINT_ONLY" if catalog.trim_id == "L1" else _model_ci_reason(catalog))
        return QuietTables("UNAVAILABLE", reason, (), MappingProxyType({}), MappingProxyType({}))
    first, last = _onset_support(catalog.trim_id)
    envelopes = ([(onset, onset) for onset in onsets] if variant == "POINT_QUIET" else
                 [(dates.start, dates.stop - 1) for i in range(len(onsets)) if (dates := _date_moves(onsets, i, catalog.trim_id))])
    windows, groups, keys = [], {}, set()
    for row in window_hits:
        if (type(row) is not ReplayRow or row.role not in _REPLAY_SPANS or _READING_ROLE.get(row.reading) != row.role
                or row.policy not in _D6_COMMON_THRESHOLDS):
            raise QPIntegrityError("quiet windows require signed long or EVAL replay roles")
        start, stop = _REPLAY_SPANS[row.role]
        if not start <= row.start < row.stop <= stop or row.stop - row.start != _WINDOW_HORIZON:
            raise QPIntegrityError("quiet windows require complete H250 paths within the replay")
        key = (row.role, row.reading, row.policy)
        if (*key, row.start) in keys:
            raise QPIntegrityError("duplicate cold quiet window")
        keys.add((*key, row.start))
        _check_alarm_identity(row)
        lo, hi = row.start - _DATE_RADIUS, row.stop - 1 + _DATE_RADIUS
        if lo < first or hi > last:
            status, nearby = "OUT_OF_SUPPORT", None
        else:
            nearby = sum(a <= hi and b >= lo for a, b in envelopes)
            status = "EVENT_NEAR_WINDOW" if nearby else "QUIET"
        window = QuietWindow(*key, row.start, row.stop, status, nearby, row.score_id, row.first_hit)
        windows.append(window)
        groups.setdefault(key, []).append(window)

    counts, fractions = {}, {}
    for key, records in groups.items():
        eligible = [row for row in records if row.status == "QUIET"]
        alarms = sum(row.first_hit != -1 for row in eligible)
        counts[key] = QuietCounts(len(records), sum(row.status == "OUT_OF_SUPPORT" for row in records),
                                  sum(row.status == "EVENT_NEAR_WINDOW" for row in records), len(eligible), alarms)
        fractions[key] = alarms / len(eligible) if eligible else None
    return QuietTables("AVAILABLE", None, tuple(windows), MappingProxyType(counts), MappingProxyType(fractions))


def _lag1(centered):
    energy = float(np.sum(centered**2))
    return float(np.sum(centered[:-1] * centered[1:])) / energy if energy > 0 else None


def _segment_diagnostics(frame):
    mean = frame.mean(axis=0)
    centered = frame - mean
    covariance = centered.T @ centered / len(frame)
    diagonal = np.diag(covariance)
    nonconstant = diagonal > 0
    rms = None
    if np.count_nonzero(nonconstant) > 1:
        spread = np.sqrt(diagonal[nonconstant])
        correlation = covariance[np.ix_(nonconstant, nonconstant)] / spread[:, None] / spread[None, :]
        off_diagonal = correlation[np.triu_indices(len(spread), 1)]
        rms = float(np.sqrt(np.mean(off_diagonal**2)))
    energy = np.sum(frame**2, axis=1)
    quantiles = tuple(float(value) for value in np.quantile(energy, (0.1, 0.5, 0.9)))
    diagnostics = SegmentDiagnostics(float(np.trace(covariance)), rms, quantiles, _lag1(centered),
                                     _lag1(energy - energy.mean()))
    return mean, covariance, diagnostics


def label_quality(catalog, z_diagnostics):
    """Summarize retrospective adjacent regimes and calendar-only opportunity."""
    onsets = _catalogue_events(catalog, check_geometry=True)
    if catalog.trim_id not in _QP_TRIMS:
        raise QPIntegrityError("reference-score diagnostics require a QP catalogue")
    if not onsets:
        return LabelQualityTable(catalog.reference_status, ())
    frame = np.asarray(z_diagnostics)
    if (frame.shape != (_QP_LENGTH, _QP_SPEC["q"]) or frame.dtype != np.dtype("<f8")
            or not np.isfinite(frame).all()):
        raise QPIntegrityError("label diagnostics require the signed finite reference score frame")
    boundaries = (_QP_SPAN[0], *onsets, _QP_SPAN[1])
    segments = [_segment_diagnostics(frame[a - _QP_SPAN[0]:b - _QP_SPAN[0]])
                for a, b in zip(boundaries, boundaries[1:])]
    labels = []
    for index, onset in enumerate(onsets):
        mean_before, covariance_before, before = segments[index]
        mean_after, covariance_after, after = segments[index + 1]
        contrast = mean_after - mean_before
        opportunities = {}
        for role in _REPLAY_SPANS:
            stop = next((b for a, b in _replay_epoch_bounds(role) if a <= onset < b), None)
            opportunities[role] = None if stop is None else _opportunity(onset, _next_onset(onsets, index), stop)[1]
        labels.append(LabelRecord(index + 1, onset, onset - boundaries[index], boundaries[index + 2] - onset,
                                  float(mean_before @ mean_before), float(mean_after @ mean_after),
                                  float(contrast @ contrast), float(np.linalg.norm(covariance_after - covariance_before)),
                                  before, after, MappingProxyType(opportunities), catalog.as_of))
    return LabelQualityTable(catalog.reference_status, tuple(labels))


def onset_assisted(catalog, frame, thresholds, *, enabled=False):
    """Run the explicitly enabled fixture-only Q7 restart without touching L0."""
    if enabled is False:
        return ()
    onsets = _catalogue_events(catalog, check_geometry=True)
    if enabled is not True or catalog.trim_id != "T15" or not catalog.fixture_only or onsets is None:
        raise QPIntegrityError("onset-assisted replay requires an available T15 fixture catalogue")
    start, stop = _REPLAY_SPANS["EVAL_PRE2020"]
    frame = np.asarray(frame)
    if frame.shape != (stop - start, _QP_SPEC["q"]) or frame.dtype != np.dtype("<f8") or not np.isfinite(frame).all():
        raise QPIntegrityError("onset-assisted replay requires the finite B EVAL score frame")
    if not isinstance(thresholds, Mapping) or not thresholds or not thresholds.keys() <= _D6_COMMON_THRESHOLDS.keys():
        raise QPIntegrityError("onset-assisted replay requires signed policy thresholds")
    rows = []
    for index, onset in enumerate(onsets):
        for policy in _D6_COMMON_THRESHOLDS:
            if policy not in thresholds:
                continue
            threshold = thresholds[policy]
            if not start <= onset < stop:
                rows.append(OnsetAssistedRow(index + 1, onset, policy, threshold, "OUT_OF_SCOPE", None, None,
                                             None, None, None))
                continue
            end, exposure = _opportunity(onset, _next_onset(onsets, index), stop)
            path = score_paths(frame[None, onset - start:end - start + 1], policy, _D6_COMMON_PRIOR, (exposure,)).scores[0]
            hit = first_hit(path, threshold)
            lag = None if hit == -1 else hit - 1
            status = _no_hit(exposure) if lag is None else "MATCHED"
            loss = (lag if lag is not None else _ASSOCIATION_HORIZON) if _is_full(exposure) else None
            rows.append(OnsetAssistedRow(index + 1, onset, policy, threshold, status, end, exposure,
                                         None if lag is None else onset + lag, lag, loss))
    return tuple(rows)


_PATH_EXPORT_FIELDS = ("reading:text policy:text role:text start:index stop:index first_hit:hit alarm_index:index? "
                       "alarm_date:date? as_of:date score_id:digest max_score:float threshold:float")
_ASSOCIATION_EXPORT_FIELDS = ("reading:text policy:text event_id:index onset:index status:text epoch_start:index? "
                              "epoch_stop:index? next_onset:index? end:index? exposure:index? alarm_index:index? "
                              "lag:index? loss_h60:index?")
_QUIET_EXPORT_FIELDS = ("role:text reading:text policy:text start:index stop:index status:text "
                       "n_events_near:index? score_id:digest first_hit:hit")
_REFERENCE_ID_FIELDS = "catalogue_id:text backend_id:digest? qualification:text "
_NATIVE_CSV_SCHEMAS = {
    "calendar.csv": (("role", "index_abs"), "role:text index_abs:index date:date"),
    "reference_thresholds.csv": (
        ("reading", "policy"), "reading:text policy:text n:index r:index b:float h:float exceedances:index "
        "ties:index distinct:index rule:text",
    ),
    "window_metrics.csv": (("reading", "role", "start", "policy"), _PATH_EXPORT_FIELDS),
    "epoch_results.csv": (("reading", "start", "policy"), _PATH_EXPORT_FIELDS),
    "daily_monitor.csv": (
        ("reading", "epoch_start", "policy", "index_abs"),
        "reading:text epoch_start:index policy:text index_abs:index as_of:date score_id:digest score:float "
        "threshold:float dimension:index first_alarm:bool shadow:bool",
    ),
    "selection_summary.csv": (
        ("reading", "role", "policy", "axis"), "reading:text role:text policy:text axis:index selected_days:index "
        "eligible_days:index switches:index selected_fraction:float?",
    ),
    "background_diagnostics.csv": (
        ("role", "frame_id", "metric"), "role:text frame_id:digest metric:text n:index value:float? as_of:date",
    ),
    "policy_contrasts.csv": (
        ("reading", "role", "left_policy", "right_policy", "metric"),
        "reading:text role:text left_policy:text right_policy:text metric:text n:index difference:float?",
    ),
    "issues.csv": (("issue_id",), "issue_id:text stage:text status:text reason:text"),
}
_REFERENCE_CSV_SCHEMAS = {
    "reference_catalog_status.csv": (
        (), "reference_status:text trim_id:text inference_mode:text n_selected:index? support_start:index? support_end:index? "
        "reason:text? seal:digest? as_of:date",
    ),
    "reference_tests.csv": (
        ("test", "step"), "test:text step:index statistic:float? critical_value:float? decision:text reached:bool warning:text?",
    ),
    "reference_changepoints.csv": (
        ("event_id",), "event_id:index end_old_date:date onset_date:date index_abs:index backend_break_index:index "
        "ci_lower:index? ci_upper:index? as_of:date",
    ),
    "reference_segments.csv": (
        ("segment_id",), "segment_id:index start:index stop:index length:index covariance_trace:float? "
        "off_diagonal_correlation_rms:float? energy_p10:float? energy_p50:float? energy_p90:float? score_lag1:float? energy_lag1:float?",
    ),
    "reference_event_diagnostics.csv": (
        ("event_id",), "event_id:index onset:index before_length:index after_length:index before_norm_sq:float "
        "after_norm_sq:float contrast_norm_sq:float covariance_change_norm:float as_of:date",
    ),
    "reference_detection_lags.csv": (
        ("reading", "policy", "event_id"), _ASSOCIATION_EXPORT_FIELDS + " ci_lag_lower:integer? ci_lag_upper:integer?",
    ),
    "reference_unmatched_alarms.csv": (
        ("reading", "policy", "alarm_index"), "reading:text policy:text alarm_index:index alarm_date:date? status:text",
    ),
    "reference_quiet_windows.csv": (("role", "reading", "policy", "start"), _QUIET_EXPORT_FIELDS),
    "reference_alarm_fractions.csv": (
        ("role", "reading", "policy", "variant"), "role:text reading:text policy:text variant:text n_total:index "
        "n_out_of_support:index n_event_near:index n_quiet:index n_alarm_quiet:index fraction:float?",
    ),
    "reference_contrasts.csv": (
        ("reading", "left_policy", "right_policy", "event_id"), "reading:text left_policy:text right_policy:text "
        "event_id:index left_status:text right_status:text loss_h60_difference:integer? matched_lag_difference:integer?",
    ),
    "reference_resolution_stability.csv": (
        ("sensitivity_catalogue_id", "pair_id"), "sensitivity_catalogue_id:text pair_id:index onset_t15:index? onset_t10:index? "
        "distance:index? status:text n_t15:index? n_t10:index?",
    ),
    "reference_label_quality.csv": (
        ("event_id",), "event_id:index onset:index before_length:index after_length:index before_norm_sq:float "
        "after_norm_sq:float contrast_norm_sq:float covariance_change_norm:float exposure_a:index? exposure_b:index? "
        "n_selected:index m_max:index trim:float h:index support_start:index support_end:index ci_status:text "
        "stability_status:text as_of:date",
    ),
    "reference_date_sensitivity.csv": (
        ("variant", "scenario_id", "reading", "policy", "event_id"),
        "variant:text scenario_id:index moved_event:index? candidate_onset:index? common_h60:bool " + _ASSOCIATION_EXPORT_FIELDS,
    ),
    "reference_match_stability.csv": (
        ("variant", "reading", "policy", "event_id"), "variant:text reading:text policy:text event_id:index match_status:text "
        "status_unstable:bool min_matched_lag:index? max_matched_lag:index? scenarios:index",
    ),
    "reference_quiet_uncertainty.csv": (("variant", "role", "reading", "policy", "start"), "variant:text " + _QUIET_EXPORT_FIELDS),
    "reference_onset_assisted.csv": (
        ("policy", "event_id"), "event_id:index onset:index policy:text threshold:float status:text end:index? "
        "exposure:index? alarm_index:index? lag:index? loss_h60:index?",
    ),
}
_EXPORT_DTYPES = {"index": "Int64", "integer": "Int64", "hit": "Int64", "float": "float64", "bool": "boolean"}
_EXPORT_ENUMS = {
    "policy": _D6_COMMON_THRESHOLDS.keys(),
    "reading": _READING_ROLE.keys(),
    "reference_status": _AVAILABLE_CATALOGUES | {"UNAVAILABLE", "NUMERICAL_FAILURE"},
    "trim_id": {"L1", *_QP_TRIMS},
    "inference_mode": {"DESCRIPTIVE_ONLY", "MODEL_CONDITIONAL"},
}
_BENCHMARK_STATUSES = {
    "REFERENCE_BENCHMARK_AVAILABLE", "REFERENCE_ZERO_BREAKS", "NO_IN_SCOPE_REFERENCE_EVENT",
    "INSUFFICIENT_COMMON_OPPORTUNITY", "PARTIAL_REFERENCE_UNAVAILABLE", "BLOCKED_INTEGRITY",
}


def _export_field(name, kind, value):
    if kind.endswith("?") and value is None:
        return None
    kind = kind.removesuffix("?")
    if kind in {"index", "integer", "hit"}:
        if not isinstance(value, (int, np.integer)) or isinstance(value, (bool, np.bool_)):
            raise ValueError(f"{name} requires an integer")
        number = int(value)
        if (not -(2**63) <= number < 2**63 or kind == "index" and number < 0
                or kind == "hit" and (number < -1 or number == 0)):
            raise ValueError(f"{name} has an invalid integer value or sentinel")
        return number
    if kind == "float":
        if not isinstance(value, (int, float, np.integer, np.floating)) or isinstance(value, (bool, np.bool_)):
            raise ValueError(f"{name} requires a finite number")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"{name} requires a finite number or an allowed null")
        return number
    if kind == "bool":
        if not isinstance(value, (bool, np.bool_)):
            raise ValueError(f"{name} requires a boolean")
        return bool(value)
    if not isinstance(value, str) or not value.strip() or value in {"NaN", "NA"} or any(ord(char) < 32 for char in value):
        raise ValueError(f"{name} requires an explicit text value")
    if kind == "digest" and not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError(f"{name} requires a SHA-256 digest")
    if kind == "date":
        day = date.fromisoformat(value)
        if day.isoformat() != value or day >= date(2020, 1, 1):
            raise ValueError(f"{name} must be an ISO pre-2020 date")
    if name in _EXPORT_ENUMS and value not in _EXPORT_ENUMS[name]:
        raise ValueError(f"{name} is outside the signed vocabulary")
    return value


def _check_export_row(table, row):
    if table == "reference_catalog_status.csv":
        status, n = row["reference_status"], row["n_selected"]
        if (status == "AVAILABLE_ZERO" and n != 0 or status == "AVAILABLE_NONEMPTY" and not n
                or status not in _AVAILABLE_CATALOGUES and (n is not None or not row["reason"])):
            raise ValueError("reference status and selected count disagree")
    if table in {"epoch_results.csv", "window_metrics.csv"}:
        first_hit, start, stop, alarm = (row[key] for key in ("first_hit", "start", "stop", "alarm_index"))
        if not 0 < stop - start <= _WINDOW_HORIZON or (table == "window_metrics.csv" and stop - start != _WINDOW_HORIZON):
            raise ValueError("exported path length differs from its replay role")
        if (first_hit == -1 and (alarm is not None or row["alarm_date"] is not None)
                or first_hit != -1 and (alarm != start + first_hit - 1 or alarm >= stop or row["alarm_date"] is None)):
            raise ValueError("exported first hit and alarm identity disagree")
    if table == "reference_thresholds.csv" and row["rule"] == "GE_NEXTAFTER":
        if (row["r"] != (row["n"] + 1) // 20 - 1 or row["exceedances"] > row["r"]
                or row["h"] != math.nextafter(row["b"], math.inf)):
            raise ValueError("exported reference threshold differs from the signed rank rule")


def _native_csv_frame(name, rows, design_id, keys, specification):
    fields = dict(field.split(":", 1) for field in specification.split())
    checked, seen = [], set()
    for row in rows:
        if not isinstance(row, Mapping) or row.keys() != fields.keys():
            raise ValueError(f"unexpected or missing columns for {name}")
        values = {field: _export_field(field, kind, row[field]) for field, kind in fields.items()}
        _check_export_row(name, values)
        key = tuple(values[field] for field in keys)
        if None in key or key in seen:
            raise ValueError(f"missing or duplicate primary key for {name}")
        seen.add(key)
        checked.append(values)
    checked.sort(key=lambda row: tuple(row[field] for field in keys))
    frame = pd.DataFrame({
        field: pd.array([row[field] for row in checked], dtype=_EXPORT_DTYPES.get(kind.removesuffix("?"), "string"))
        for field, kind in fields.items()
    })
    frame.insert(0, "design_id", design_id)
    return frame


def _check_export_catalogues(frames):
    catalogue = frames["reference_catalog_status.csv"]
    available = {row.catalogue_id: (row.backend_id, row.qualification)
                 for row in catalogue.itertuples(index=False) if row.reference_status in _AVAILABLE_CATALOGUES}
    for name in _REFERENCE_CSV_SCHEMAS.keys() & frames.keys():
        if name == "reference_catalog_status.csv":
            continue
        for row in frames[name].itertuples(index=False):
            identity = available.get(row.catalogue_id)
            if identity is None or any(
                not (pd.isna(a) and pd.isna(b)) and (pd.isna(a) or pd.isna(b) or a != b)
                for a, b in zip(identity, (row.backend_id, row.qualification), strict=True)
            ):
                raise ValueError(f"{name} has a missing, unavailable or inconsistent catalogue identity")


def export_native_tables(directory, design_id, tables, *, backend_provenance, benchmark, event_aligned_diagnostic="OFF"):
    """Export validated FAIR tables into a fresh staging directory and return byte identities."""
    directory = Path(directory)
    if directory.exists() or directory.is_symlink():
        raise FileExistsError(directory)
    _export_field("design_id", "digest", design_id)
    if event_aligned_diagnostic not in {"OFF", "ON"}:
        raise ValueError("unknown onset-assisted diagnostic setting")
    schemas = dict(_NATIVE_CSV_SCHEMAS)
    schemas.update({name: (("catalogue_id", *keys), _REFERENCE_ID_FIELDS + columns)
                    for name, (keys, columns) in _REFERENCE_CSV_SCHEMAS.items()
                    if name != "reference_onset_assisted.csv" or event_aligned_diagnostic == "ON"})
    if not isinstance(tables, Mapping) or tables.keys() - schemas.keys():
        raise ValueError("unknown table or onset-assisted table supplied while OFF")
    frames = {name: _native_csv_frame(name, tables.get(name, ()), design_id, keys, columns)
              for name, (keys, columns) in schemas.items()}
    if frames["reference_catalog_status.csv"].empty:
        raise ValueError("the reference status table must identify at least one catalogue")
    _check_export_catalogues(frames)
    if (not isinstance(backend_provenance, Mapping) or not {"backend_id", "backend_status"} <= backend_provenance.keys()
            or not isinstance(benchmark, Mapping) or benchmark.get("benchmark_status") not in _BENCHMARK_STATUSES
            or benchmark.get("reference_status") not in _EXPORT_ENUMS["reference_status"]):
        raise ValueError("invalid reference provenance or benchmark status")
    _export_field("backend_id", "digest?", backend_provenance["backend_id"])
    _export_field("backend_status", "text", backend_provenance["backend_status"])

    payloads, inventory = {}, {}
    for name, frame in frames.items():
        buffer = io.StringIO(newline="")
        pipelines.save_fair_csv(frame, buffer)
        payloads[name] = buffer.getvalue().encode("utf-8")
        inventory[name] = {"rows": len(frame), "columns": list(frame.columns)}
    for name, content in (("reference_backend_provenance.json", backend_provenance),
                          ("benchmark_completeness.json", benchmark)):
        if {"design_id", "event_aligned_diagnostic"} & content.keys():
            raise ValueError(f"duplicate export identity in {name}")
        document = {**content, "design_id": design_id, "event_aligned_diagnostic": event_aligned_diagnostic}
        encoded = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        payloads[name] = (encoded + "\n").encode("utf-8")
        inventory[name] = {}

    directory.mkdir()
    created = []
    try:
        for name, payload in payloads.items():
            target = directory / name
            with target.open("xb") as stream:
                created.append(target)
                stream.write(payload)
            inventory[name].update(bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest())
    except OSError:
        for target in created:
            target.unlink(missing_ok=True)
        directory.rmdir()
        raise
    return inventory
