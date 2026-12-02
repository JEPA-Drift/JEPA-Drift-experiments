"""Stream 32-D6 bounded reader of the sealed pre-2020 D3 panel (lot A2, R1 source slice)."""
import argparse
import ast
import contextlib
import ctypes
import csv
import dataclasses
import datetime
import errno
import hashlib
import io
import itertools
import json
import math
import os
import re
import stat
import struct
import sys
import uuid
import zipfile
from collections.abc import Mapping
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments import pca_drift_benchmark as pdb
from experiments import pca_info_online as pio
from jepadrift import pipelines
from jepadrift.data_loader import sp500
from jepadrift.stats.covariance import eigh_desc, ledoit_wolf

SCHEMA_VERSION = "pca_info_online/d6/1"
DATASET = "d3_239"
DIRECTORY = "data/derived/d3_239"
MANIFEST = "data/derived/MANIFEST.json"
N_ASSETS = 239
HORIZON = 250
EMBARGO = 65
FIRST_DISALLOWED_DATE = "2020-01-01"
FIRST_DISALLOWED_ROW = 5031
ROLES = ("REF", "FIT", "DEV_NULL", "DEV_ALT", "CAL", "HOLD", "ALT_BUNDLE")
PATH_ROLES = frozenset(("DEV_NULL", "DEV_ALT", "CAL", "HOLD", "ALT_BUNDLE"))
SEGMENT_FIRST = {"pretrain": "REF", "calib": "HOLD"}
SIGNED_BLOCKS = {
    "REF": ("pretrain", 1256, 1756, "2005-01-03", "2006-12-26"),
    "FIT": ("pretrain", 1821, 2571, "2007-04-03", "2010-03-24"),
    "DEV_NULL": ("pretrain", 2636, 2936, "2010-06-28", "2011-09-01"),
    "DEV_ALT": ("pretrain", 3001, 3301, "2011-12-06", "2013-02-15"),
    "CAL": ("pretrain", 3366, 3766, "2013-05-22", "2014-12-19"),
    "HOLD": ("calib", 4090, 4490, "2016-04-07", "2017-11-03"),
    "ALT_BUNDLE": ("calib", 4555, 4955, "2018-02-09", "2019-09-12"),
}
ROLE_SIZES = {role: signed[2] - signed[1] for role, signed in SIGNED_BLOCKS.items()}
FILES = {"calendar_file": "dates.npy", "assets_file": "assets.json", "splits_file": "splits.yaml",
         "returns_file": "ret_wide.npy"}
SOURCE_KEYS = frozenset(("directory", "manifest", *FILES, "first_disallowed_date", "first_disallowed_row",
                         "calendar_sha256", "assets_order_sha256", "splits_sha256", "embargo_sessions", "blocks"))
BLOCK_KEYS = frozenset(("segment", "rows", "dates", "n", "n_starts", "dates_sha256"))
NPY_V1 = b"\x93NUMPY\x01\x00"
NPY_KEYS = frozenset(("descr", "fortran_order", "shape"))
METADATA_MAX_BYTES = 1 << 24
DAY = "<M8[D]"
F8 = "<f8"
K = 20
ELIGIBLE = tuple(range(2, 22))
RESIDUAL = slice(1, 21)
FRAME_ROLES = ("REF", "FIT")
EIGENGAP_MIN = 1e-10
RTOL, ATOL = 1e-10, 1e-12
I_STAR = 0.25
WINDOW, GAMMA_M = 128, 504
SCAN_BATCH_MAX = 128
POLICIES = ("ONLINE_INFO_MIX_W128", "ONLINE_PREFIX_MIX_W128", "FULL_K")
SEED_ROLES = {"DEV_NULL": 1, "DEV_ALT": 2, "CAL": 3, "HOLD": 4, "ALT_BUNDLE": 5, "BOOTSTRAP": 6}
SUBDOMAINS = {"START": 1, "SIGN": 2, "DIRECTION": 3, "RESAMPLE": 4}
FAMILY_CODES = {"F0_ISOTROPIC_RESIDUAL": 1, "F1_TAIL_RESIDUAL": 2, "F2_STRUCTURED_RESIDUAL": 3, "F_HEAD_RESIDUAL": 4}
ALPHA = 0.05
COMMON_RULE = "2*ln(H/alpha)/(H*K)"
DEV_MULTIPLIERS = (1, 4, 16, 64)
DEV_TIE_RULE = "EXACT_RMST_NUMERATOR_THEN_SMALLEST_MULTIPLIER"
CAL_RULE = "GE_NEXTAFTER"
RANK_READING = "MARGINAL_RANK_BOUND_SAME_CAL_BLOCK"
DEV_READING = "DEV_SELECTION_ONLY"
TRANSPORT_READING = "CALENDAR_TRANSPORT_DESCRIPTIVE"
STRATA = 4
WITNESS_PATHS = 32
BIT_SHIFTS = np.arange(K, dtype=np.uint32)
PHASES = {
    "DEV_NULL": ("DEV_NULL", "DEV_NULL", "DEV_CANDIDATES", None, False),
    "DEV_ALT": ("DEV_ALT", "DEV_ALT_PER_FAMILY", "DEV_CANDIDATES", "dev_thresholds", False),
    "CAL": ("CAL", "CAL", "EFFECTIVE", None, False),
    "HOLD": ("HOLD", "HOLD", "EFFECTIVE", "cal_thresholds", True),
    "ALT_NULL": ("ALT_BUNDLE", "ALT_NULL", "EFFECTIVE", "cal_thresholds", True),
    "ALT": ("ALT_BUNDLE", "ALT_PER_FAMILY", "EFFECTIVE", "cal_thresholds", True),
}
DIRECTION_PHASES = frozenset(("DEV_ALT", "ALT"))
PURE_PHASES = frozenset(("DEV_NULL", "DEV_ALT", "CAL"))
RECORD_KEYS = frozenset(("schema_version", "phase", "family", "plan_sha256", "calibration_sha256", "indices", "cells",
                         "h", "maxima", "first", "mask_bits", "lineage"))
LINEAGE_KEYS = ("seed_role", "source_block_id", "source_block_sha256", "source_dates_sha256", "fit_sha256", "seed_prefix")
CalibrationFailed, InsufficientCalibration = pdb.CalibrationFailed, pdb.InsufficientCalibration
NULL_PHASES = ("HOLD", "ALT_NULL")
BACKGROUND_PHASES = ("DEV_NULL", "CAL", "HOLD", "ALT_NULL")
NULL_LIMIT, CP_TAIL, TOST_MARGIN = 0.06, 0.05, 0.01
TANGO_TAILS = (("0_025", 0.025), ("0_05", 0.05), ("0_05_3", 0.05 / 3))
CI_PROBS = (Fraction(1, 40), Fraction(39, 40))
HEAD_TAIL = Fraction(1, 60)
HEAD_GEOMETRY_MIN, HEAD_PREFIX_MAX = 0.8, 200
HEAD_SUPPORT = slice(0, 4)
ACF_LAGS = (1, 5, 20)
ABS_LEVELS = (Fraction(19, 20), Fraction(99, 100), Fraction(999, 1000), Fraction(1))
TRIU = np.triu_indices(K)
STATUSES = ("NULL_VALIDATED", "NULL_INCONCLUSIVE", "NULL_FAILED")
COMPARABLE = "DESCRIPTIVE_AT_OBSERVED_COMPARABLE_FPR_IN_BOTH_BLOCKS"
ATTAINED = "DESCRIPTIVE_AT_ATTAINED_FPR_ONLY"
NO_GAIN_CLAIM = "NULL_FAILED_NO_GAIN_CLAIM"
GEOMETRY_STATUS = ("GEOMETRY_ALIGNED", "HEAD_DESCRIPTIVE_NOT_ALIGNED")
PREFIX_STATUS = ("PREFIX_DETECTABLE", "PREFIX_DETECTABILITY_NOT_ESTABLISHED")
_I, _P, _F = POLICIES
SHORT = {_I: "INFO", _P: "PREFIX", _F: "FULL_K"}
LOGICAL_CELLS = tuple((prior, policy) for prior in ("COMMON", "DEV") for policy in POLICIES)
PAIRS = tuple(((a, pa), (b, pb)) for a, pa, b, pb in (
    ("COMMON", _I, "COMMON", _P), ("DEV", _I, "DEV", _P), ("COMMON", _I, "COMMON", _F), ("DEV", _I, "DEV", _F),
    ("DEV", _I, "COMMON", _I), ("DEV", _P, "COMMON", _P), ("DEV", _F, "COMMON", _F),
    ("COMMON", _P, "COMMON", _F), ("DEV", _P, "DEV", _F)))
INTERACTION_PAIRS = (PAIRS[2], PAIRS[3], PAIRS[4], PAIRS[6])
SECONDARY_PAIRS = PAIRS[7:]
INTERACTION = "INTERACTION_DEV_MINUS_COMMON_OF_INFO_MINUS_FULL_K"


class D6SourceError(ValueError):
    """Fail-closed rejection of a D6 source, calendar, header or span."""


def _is_int(value):
    return type(value) is int


def _is_hex(value):
    return type(value) is str and len(value) == 64 and set(value) <= set("0123456789abcdef")


def _iso(value, what):
    if type(value) is not str:
        raise D6SourceError(f"{what}: ISO date type")
    try:
        canonical = datetime.date.fromisoformat(value).isoformat() == value
    except ValueError:
        canonical = False
    if not canonical:
        raise D6SourceError(f"{what}: ISO date {value!r}")
    return value


def _keys(obj, keys, what):
    if type(obj) is not dict or set(obj) != set(keys):
        raise D6SourceError(f"{what}: unexpected keys")
    return obj


def sha256_hex(data):
    """SHA-256 hexadecimal digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def dates_sha256(days):
    """Hash ISO dates with one ASCII line per session and a terminal LF."""
    return sha256_hex("".join(f"{day}\n" for day in days).encode("ascii"))


def calendar_sha256(blocks):
    """Hash the signed role calendar in canonical role order."""
    rows = [[role, block["segment"], block["a"], block["b"], block["start"], block["end"],
             block["n"], block["n_starts"], block["dates_sha256"]] for role, block in blocks.items()]
    return sha256_hex(json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode("ascii"))


def assets_sha256(assets):
    """SHA-256 of the compact ASCII JSON list of assets in file order."""
    return sha256_hex(json.dumps(list(assets), separators=(",", ":"), ensure_ascii=True).encode("ascii"))


def block_sha256(block):
    """SHA-256 of canonical <f8 C-order block bytes."""
    return sha256_hex(np.ascontiguousarray(block, dtype=F8).tobytes())


def _block_spec(role, block):
    _keys(block, BLOCK_KEYS, f"{role} block")
    rows, dates = block["rows"], block["dates"]
    if type(rows) is not list or len(rows) != 2 or not all(_is_int(v) for v in rows) or rows[0] < 0:
        raise D6SourceError(f"{role}: rows type or value")
    if type(dates) is not list or len(dates) != 2:
        raise D6SourceError(f"{role}: dates type")
    a, b = rows
    start, end = _iso(dates[0], f"{role} start"), _iso(dates[1], f"{role} end")
    if not _is_int(block["n"]) or block["n"] != b - a or block["n"] != ROLE_SIZES[role]:
        raise D6SourceError(f"{role}: n type or value")
    if block["segment"] != SIGNED_BLOCKS[role][0]:
        raise D6SourceError(f"{role}: segment")
    if role in PATH_ROLES:
        if b - a < HORIZON:
            raise D6SourceError(f"{role}: disallowed horizon")
        if not _is_int(block["n_starts"]) or block["n_starts"] != b - a - HORIZON + 1:
            raise D6SourceError(f"{role}: n_starts")
    elif block["n_starts"] is not None:
        raise D6SourceError(f"{role}: n_starts")
    if not _is_hex(block["dates_sha256"]):
        raise D6SourceError(f"{role}: dates_sha256 format")
    return {"segment": block["segment"], "a": a, "b": b, "start": start, "end": end, "n": b - a,
            "n_starts": block["n_starts"], "dates_sha256": block["dates_sha256"]}


def _check_layout(blocks):
    spans = sorted((blk["a"], blk["b"], role) for role, blk in blocks.items())
    for (_, b0, r0), (a1, _, r1) in zip(spans, spans[1:]):
        if a1 < b0:
            raise D6SourceError(f"{r0}/{r1}: overlapping roles")
        if blocks[r0]["segment"] == blocks[r1]["segment"] and a1 - b0 < EMBARGO:
            raise D6SourceError(f"{r0}/{r1}: embargo gap")
    if tuple(role for _, _, role in spans) != ROLES:
        raise D6SourceError("role order")
    if spans[-1][1] > FIRST_DISALLOWED_ROW:
        raise D6SourceError("post-2019 row in a role block")


def validate_spec(cfg):
    """Return the signed D6 source specification after strict schema and layout checks."""
    if type(cfg) is not dict or cfg.get("schema_version") != SCHEMA_VERSION:
        raise D6SourceError("schema_version mismatch")
    scope, monitor, source = cfg.get("scope"), cfg.get("monitor"), cfg.get("source")
    if type(scope) is not dict or scope.get("dataset") != DATASET:
        raise D6SourceError("unexpected dataset variant")
    if not _is_int(scope.get("N")) or scope["N"] != N_ASSETS:
        raise D6SourceError("asset count type or value")
    if type(monitor) is not dict or not _is_int(monitor.get("H")) or monitor["H"] != HORIZON:
        raise D6SourceError("disallowed horizon")
    _keys(source, SOURCE_KEYS, "source")
    if source["directory"] != DIRECTORY:
        raise D6SourceError("source.directory: unsafe path or unexpected dataset variant")
    if source["manifest"] != MANIFEST:
        raise D6SourceError("source.manifest: unsafe path")
    for key, name in FILES.items():
        if source[key] != name:
            raise D6SourceError(f"source.{key}: unexpected file name")
    first_date = _iso(source["first_disallowed_date"], "first_disallowed_date")
    if first_date != FIRST_DISALLOWED_DATE or str(sp500.MONITOR_START) != FIRST_DISALLOWED_DATE:
        raise D6SourceError("first_disallowed_date mismatch")
    if not _is_int(source["first_disallowed_row"]) or source["first_disallowed_row"] != FIRST_DISALLOWED_ROW:
        raise D6SourceError("first_disallowed_row type or value")
    if not _is_int(source["embargo_sessions"]) or source["embargo_sessions"] != EMBARGO or sp500.EMBARGO != EMBARGO:
        raise D6SourceError("embargo mismatch")
    for key in ("calendar_sha256", "assets_order_sha256", "splits_sha256"):
        if not _is_hex(source[key]):
            raise D6SourceError(f"source.{key}: sha256 format")
    blocks_cfg = _keys(source["blocks"], ROLES, "source.blocks")
    blocks = {role: _block_spec(role, blocks_cfg[role]) for role in ROLES}
    _check_layout(blocks)
    for role, blk in blocks.items():
        if (blk["segment"], blk["a"], blk["b"], blk["start"], blk["end"]) != SIGNED_BLOCKS[role]:
            raise D6SourceError(f"{role}: differs from the signed calendar")
    return {"directory": DIRECTORY, "manifest": MANIFEST, "first_disallowed_row": FIRST_DISALLOWED_ROW,
            "calendar_sha256": source["calendar_sha256"], "assets_order_sha256": source["assets_order_sha256"],
            "splits_sha256": source["splits_sha256"], "embargo": EMBARGO, "horizon": HORIZON, "blocks": blocks}


def _open_ro(path):
    return os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)


def _pread(fd, size, offset):
    data = os.pread(fd, size, offset)
    if len(data) != size:
        raise D6SourceError("short positioned read")
    return data


def _resolve(base, rel):
    path = base
    for part in rel.split("/"):
        path = path / part
        if path.is_symlink():
            raise D6SourceError(f"{rel}: unsafe path")
    if not path.is_file():
        raise D6SourceError(f"{rel}: missing regular source")
    return path


def _read_meta(path):
    fd = _open_ro(path)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > METADATA_MAX_BYTES:
            raise D6SourceError(f"{path.name}: metadata type or size")
        return _pread(fd, st.st_size, 0)
    finally:
        os.close(fd)


def _npy_header(fd, what):
    prefix = _pread(fd, 10, 0)
    if prefix[:8] != NPY_V1:
        raise D6SourceError(f"{what} header: NPY magic or version")
    size = int.from_bytes(prefix[8:10], "little")
    try:
        head = ast.literal_eval(_pread(fd, size, 10).decode("latin1"))
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        raise D6SourceError(f"{what} header: unparsable")
    if type(head) is not dict or set(head) != NPY_KEYS or type(head["shape"]) is not tuple:
        raise D6SourceError(f"{what} header: keys or shape")
    if not all(_is_int(v) and v >= 0 for v in head["shape"]):
        raise D6SourceError(f"{what} header: keys or shape")
    return head["descr"], head["fortran_order"], head["shape"], 10 + size


def _read_calendar(path):
    fd = _open_ro(path)
    try:
        descr, fortran, shape, offset = _npy_header(fd, "calendar")
        if descr != DAY or fortran is not False or len(shape) != 1 or shape[0] <= FIRST_DISALLOWED_ROW:
            raise D6SourceError("calendar header: dtype, order or shape")
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size != offset + 8 * shape[0]:
            raise D6SourceError("calendar size mismatch")
        days = np.frombuffer(_pread(fd, 8 * FIRST_DISALLOWED_ROW, offset), dtype=DAY).copy()
    finally:
        os.close(fd)
    return days, shape[0]


def _check_calendar(days):
    if np.isnat(days).any() or not (days[1:] > days[:-1]).all():
        raise D6SourceError("calendar is not strictly increasing")
    if days[-1] != np.datetime64("2019-12-31", "D"):
        raise D6SourceError("calendar prefix is not closed on the signed end of 2019")


def _row_of(days, value, what):
    if type(value) is not datetime.date:
        raise D6SourceError(f"splits {what}: date type")
    target = np.datetime64(value.isoformat(), "D")
    row = int(np.searchsorted(days, target))
    if row >= days.size or days[row] != target:
        raise D6SourceError(f"splits {what}: not in the authorized calendar")
    return row


def _check_splits(splits, days):
    if type(splits) is not dict or splits.get("dataset") != DATASET:
        raise D6SourceError("splits dataset mismatch")
    if not _is_int(splits.get("embargo_trading_days")) or splits["embargo_trading_days"] != EMBARGO:
        raise D6SourceError("splits embargo mismatch")
    segments = splits.get("segments")
    if type(segments) is not dict or set(segments) != {"pretrain", "calib", "monitor"}:
        raise D6SourceError("splits segments")
    if type(segments["pretrain"]) is not dict or type(segments["calib"]) is not dict:
        raise D6SourceError("splits segments")
    pre_a = _row_of(days, segments["pretrain"].get("first_day"), "pretrain first_day")
    pre_z = _row_of(days, segments["pretrain"].get("last_day"), "pretrain last_day")
    cal_a = _row_of(days, segments["calib"].get("first_day"), "calib first_day")
    cal_z = _row_of(days, segments["calib"].get("last_day"), "calib last_day")
    if pre_a != int(np.searchsorted(days, sp500.PRETRAIN_START)):
        raise D6SourceError("splits pretrain start differs from the canonical rule")
    if pre_z != int(np.searchsorted(days, sp500.CALIB_START)) - 1:
        raise D6SourceError("splits pretrain end differs from the canonical rule")
    if cal_a != int(np.searchsorted(days, sp500.CALIB_START, side="right")) + EMBARGO:
        raise D6SourceError("splits calib start breaks the single embargo")
    if cal_z != days.size - 1:
        raise D6SourceError("splits calib end differs from the authorized prefix")
    return {"pretrain": (pre_a, pre_z + 1), "calib": (cal_a, cal_z + 1)}


def _check_blocks(spec, days, segments):
    for role, blk in spec["blocks"].items():
        lo, hi = segments[blk["segment"]]
        if blk["a"] < lo or blk["b"] > hi:
            raise D6SourceError(f"{role}: outside the usable {blk['segment']} segment")
        if SEGMENT_FIRST[blk["segment"]] == role and blk["a"] != lo:
            raise D6SourceError(f"{role}: does not start the usable segment")
        if str(days[blk["a"]]) != blk["start"] or str(days[blk["b"] - 1]) != blk["end"]:
            raise D6SourceError(f"{role}: ISO endpoint mismatch")
        if dates_sha256(days[blk["a"]:blk["b"]]) != blk["dates_sha256"]:
            raise D6SourceError(f"{role}: dates_sha256 mismatch")
    if calendar_sha256(spec["blocks"]) != spec["calendar_sha256"]:
        raise D6SourceError("calendar_sha256 mismatch")


def _check_assets(raw, spec):
    try:
        assets = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise D6SourceError("assets.json unparsable")
    if type(assets) is not list or len(assets) != N_ASSETS or not all(type(a) is str and a and "\x00" not in a for a in assets):
        raise D6SourceError("asset count or type")
    if len(set(assets)) != len(assets):
        raise D6SourceError("duplicate asset")
    if assets_sha256(assets) != spec["assets_order_sha256"]:
        raise D6SourceError("noncanonical asset order")
    return assets


def _check_manifest(manifest, spec, days, rows, file_sha):
    try:
        outputs = manifest["datasets"][DATASET]["outputs"]
    except (TypeError, KeyError):
        raise D6SourceError("manifest dataset entry missing")
    if type(outputs) is not list:
        raise D6SourceError("manifest outputs type")
    entries = {}
    for key, name in FILES.items():
        found = [o for o in outputs if type(o) is dict and o.get("path") == f"{spec['directory']}/{name}"]
        if len(found) != 1 or not _is_hex(found[0].get("sha256")):
            raise D6SourceError(f"manifest entry missing or duplicated for {name}")
        entries[key] = found[0]
    for key in ("calendar_file", "returns_file"):
        if not _is_int(entries[key].get("rows")) or entries[key]["rows"] != rows:
            raise D6SourceError(f"manifest rows mismatch for {FILES[key]}")
        if entries[key].get("first_date") != str(days[0]):
            raise D6SourceError(f"manifest first_date mismatch for {FILES[key]}")
    if not _is_int(entries["assets_file"].get("assets")) or entries["assets_file"]["assets"] != N_ASSETS:
        raise D6SourceError("manifest asset count mismatch")
    for key in ("assets_file", "splits_file"):
        if entries[key]["sha256"] != file_sha[key]:
            raise D6SourceError(f"manifest sha256 mismatch for {FILES[key]}")
    return {"returns_manifest_sha256": entries["returns_file"]["sha256"],
            "calendar_manifest_sha256": entries["calendar_file"]["sha256"]}


def inspect_sources(cfg, root):
    """Validate metadata, the calendar prefix and the returns header without reading return payload."""
    spec = validate_spec(cfg)
    base = Path(root).resolve(strict=True)
    raw_manifest = _read_meta(_resolve(base, MANIFEST))
    raw_splits = _read_meta(_resolve(base, f"{DIRECTORY}/splits.yaml"))
    raw_assets = _read_meta(_resolve(base, f"{DIRECTORY}/assets.json"))
    if sha256_hex(raw_splits) != spec["splits_sha256"]:
        raise D6SourceError("splits_sha256 mismatch")
    days, rows = _read_calendar(_resolve(base, f"{DIRECTORY}/dates.npy"))
    _check_calendar(days)
    try:
        splits = yaml.safe_load(raw_splits.decode("utf-8"))
        manifest = json.loads(raw_manifest.decode("utf-8"))
    except (ValueError, yaml.YAMLError):
        raise D6SourceError("metadata unparsable")
    _check_blocks(spec, days, _check_splits(splits, days))
    assets = _check_assets(raw_assets, spec)
    file_sha = {"assets_file": sha256_hex(raw_assets), "splits_file": sha256_hex(raw_splits)}
    provenance = _check_manifest(manifest, spec, days, rows, file_sha)
    returns_path = _resolve(base, f"{DIRECTORY}/ret_wide.npy")
    fd = _open_ro(returns_path)
    try:
        descr, fortran, shape, offset = _npy_header(fd, "returns")
        if descr != F8 or fortran is not True or shape != (rows, N_ASSETS):
            raise D6SourceError("returns header: dtype, order or shape")
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size != offset + 8 * rows * N_ASSETS:
            raise D6SourceError("returns size mismatch")
    finally:
        os.close(fd)
    provenance.update(calendar_sha256=spec["calendar_sha256"], assets_order_sha256=spec["assets_order_sha256"],
                      splits_sha256=spec["splits_sha256"], manifest_sha256=sha256_hex(raw_manifest))
    return {"spec": spec, "returns_path": returns_path, "rows": rows, "offset": offset,
            "identity": _identity(st), "days": days, "assets": assets, "provenance": provenance}


def _identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def _read_block(src, role):
    if type(role) is not str or role not in ROLES:
        raise D6SourceError(f"unapproved role {role!r}")
    blk = src["spec"]["blocks"][role]
    a, b, rows, offset = blk["a"], blk["b"], src["rows"], src["offset"]
    if (a, b) != SIGNED_BLOCKS[role][1:3]:
        raise D6SourceError(f"{role}: unapproved rows")
    block = np.empty((b - a, N_ASSETS, 8), dtype=np.uint8)
    fd = _open_ro(src["returns_path"])
    try:
        st = os.fstat(fd)
        if _identity(st) != src["identity"] or st.st_size != offset + 8 * rows * N_ASSETS:
            raise D6SourceError("returns file changed after inspection")
        for j in range(N_ASSETS):
            raw = _pread(fd, 8 * (b - a), offset + 8 * (j * rows + a))
            block[:, j, :] = np.frombuffer(raw, dtype=np.uint8).reshape(b - a, 8)
        if _identity(os.fstat(fd)) != src["identity"]:
            raise D6SourceError("returns file changed during read")
    finally:
        os.close(fd)
    return block


def _check_numeric(block, role):
    if not np.isfinite(block).all():
        raise D6SourceError(f"{role}: non-finite returns")
    if (block == block[0]).all(axis=0).any():
        raise D6SourceError(f"{role}: constant column")


def block_hashes(src):
    """Hash-only route: SHA-256 of every approved block without numeric checks or summaries."""
    return {role: sha256_hex(_read_block(src, role)) for role in ROLES}


def hash_blocks(cfg, root):
    """Inspect the sources and return the approved block hashes for the local freeze."""
    return block_hashes(inspect_sources(cfg, root))


def _check_request(role, sealed_block_sha256):
    if type(role) is not str or role not in ROLES:
        raise D6SourceError(f"unapproved role {role!r}")
    if not _is_hex(sealed_block_sha256):
        raise D6SourceError("sealed block hash format")


def role_block(src, role, sealed_block_sha256):
    """Scientific route: return one sealed, finite, non-constant role block and its provenance."""
    _check_request(role, sealed_block_sha256)
    raw = _read_block(src, role)
    digest = sha256_hex(raw)
    if digest != sealed_block_sha256:
        raise D6SourceError(f"{role}: sealed block hash mismatch")
    block = raw.view(F8).reshape(-1, N_ASSETS)
    _check_numeric(block, role)
    blk = src["spec"]["blocks"][role]
    provenance = dict(src["provenance"], role=role, rows=[blk["a"], blk["b"]], dates=[blk["start"], blk["end"]],
                      dates_sha256=blk["dates_sha256"], block_sha256=digest)
    return block, provenance


def load_role(cfg, root, role, *, sealed_block_sha256):
    """Inspect the sources and return one sealed role block for scientific use."""
    _check_request(role, sealed_block_sha256)
    return role_block(inspect_sources(cfg, root), role, sealed_block_sha256)


def _check_block(block, provenance, role):
    if type(provenance) is not dict or provenance.get("role") != role:
        raise D6SourceError(f"{role}: provenance role mismatch")
    _, a, b, first, last = SIGNED_BLOCKS[role]
    rows = provenance.get("rows")
    if type(rows) is not list or not all(_is_int(i) for i in rows) or rows != [a, b]:
        raise D6SourceError(f"{role}: unapproved rows")
    if provenance.get("dates") != [first, last] or not _is_hex(provenance.get("dates_sha256")):
        raise D6SourceError(f"{role}: unapproved dates")
    if not (isinstance(block, np.ndarray) and block.dtype == np.float64 and block.shape == (b - a, N_ASSETS)):
        raise D6SourceError(f"{role}: block dtype or shape")
    if provenance.get("block_sha256") != block_sha256(block):
        raise D6SourceError(f"{role}: provenance hash mismatch")
    _check_numeric(block, role)


def fit_frame(block, provenance, role):
    """Fit the sealed REF or FIT block with centered Ledoit–Wolf and zero monitoring center."""
    if type(role) is not str or role not in FRAME_ROLES:
        raise D6SourceError(f"unapproved frame role {role!r}")
    _check_block(block, provenance, role)
    mean = block.mean(axis=0)
    sigma, shrinkage = ledoit_wolf(block)
    if not (np.isfinite(mean).all() and 0 <= shrinkage <= 1 and np.isfinite(sigma).all()
            and np.allclose(sigma, sigma.T, rtol=RTOL, atol=ATOL)):
        raise ValueError(f"{role}: inconsistent centered covariance")
    lam, vectors = eigh_desc(sigma)
    if not (np.isfinite(lam).all() and (lam > 0).all()):
        raise ValueError(f"{role}: covariance is not SPD")
    head = lam[:K + 2]
    if ((head[:-1] - head[1:]) / head[:-1] < EIGENGAP_MIN).any():
        raise ValueError(f"{role}: relative eigengap below {EIGENGAP_MIN} among the first {K + 2} axes (T22)")
    if not (np.allclose(vectors.T @ vectors, np.eye(N_ASSETS), rtol=RTOL, atol=ATOL)
            and np.allclose((vectors * lam) @ vectors.T, sigma, rtol=RTOL, atol=ATOL)
            and (vectors.sum(axis=0) >= 0).all()):
        raise ValueError(f"{role}: invalid eigendecomposition or eigenvector orientation")
    frame = {"role": role, "rows": list(provenance["rows"]), "dates": list(provenance["dates"]),
             "dates_sha256": provenance["dates_sha256"], "block_sha256": provenance["block_sha256"],
             "mean": mean, "center": np.zeros(N_ASSETS), "sigma": sigma, "shrinkage": shrinkage,
             "lam": lam, "V": vectors}
    if role == "FIT":
        frame["W"] = vectors[:, RESIDUAL] / np.sqrt(lam[RESIDUAL])
    for value in frame.values():
        if isinstance(value, np.ndarray):
            value.flags.writeable = False
    return frame


def _seed_caps(cfg, profile):
    try:
        seed, design = cfg["seed"], cfg["profiles"][profile]
        sizes = design["sizes"]
        prefix = (seed["stream"], seed["root"], seed["domain"], design["seed_variant"])
        counts = {"DEV_NULL": sizes["DEV_NULL"], "DEV_ALT": sizes["DEV_ALT_PER_FAMILY"],
                  "CAL": sizes["CAL"], "HOLD": sizes["HOLD"], "ALT_BUNDLE": sizes["ALT_NULL"]}
        n_alt = sizes["ALT_PER_FAMILY"]
        n_boot = cfg["inference"]["bootstrap_replicates"]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"unknown or incomplete seed profile {profile!r}") from exc
    if prefix[0] != 32 or not all(_is_int(word) and 0 < word < 2**32 for word in prefix):
        raise ValueError("invalid seed prefix")
    expected = {"sequence": "SeedSequence", "generator": "PCG64", "zero_family": 0,
                "roles": SEED_ROLES, "subdomains": SUBDOMAINS, "families": FAMILY_CODES}
    for field, value in expected.items():
        if json.dumps(seed.get(field), sort_keys=True) != json.dumps(value, sort_keys=True):
            raise ValueError(f"seed {field} differs from the D6 scheme")
    if not all(_is_int(n) and 1 <= n <= 10_000 for n in (*counts.values(), n_alt, n_boot)):
        raise ValueError("invalid seed cohort size")
    if n_alt > counts["ALT_BUNDLE"]:
        raise ValueError("ALT exceeds the ALT_BUNDLE prefix")
    caps = {(role, sub, None): n for role, n in counts.items() for sub in ("START", "SIGN")}
    for family in FAMILY_CODES:
        caps["DEV_ALT", "DIRECTION", family] = counts["DEV_ALT"]
        caps["ALT_BUNDLE", "DIRECTION", family] = n_alt
        caps["BOOTSTRAP", "RESAMPLE", family] = n_boot
    return prefix, caps


def _key_words(prefix, key, index):
    role, subdomain, family = key
    return (*prefix, SEED_ROLES[role], SUBDOMAINS[subdomain], 0 if family is None else FAMILY_CODES[family], index)


def seed_words(cfg, profile, role, subdomain, family, index):
    """Return the eight planned uint32 words for one D6 random stream."""
    prefix, caps = _seed_caps(cfg, profile)
    key = role, subdomain, family
    if not (all(v is None or type(v) is str for v in key) and _is_int(index) and 0 <= index < caps.get(key, 0)):
        raise ValueError(f"seed key {key!r} replicate {index!r} is outside the {profile} plan")
    return _key_words(prefix, key, index)


def seed_plan(cfg, profile):
    """Enumerate and hash the complete prospective seed plan without drawing."""
    prefix, caps = _seed_caps(cfg, profile)
    keys = sorted(_key_words(prefix, key, index) for key, n in caps.items() for index in range(n))
    text = json.dumps(keys, ensure_ascii=True, separators=(",", ":"))
    return {"keys": keys, "sha256": sha256_hex(text.encode("ascii"))}


def _rng(words):
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(words)))


def _indices(indices):
    try:
        values = tuple(indices)
    except TypeError as exc:
        raise ValueError("replicate indices must be an ordered sequence") from exc
    if not (1 <= len(values) <= SCAN_BATCH_MAX and
            all(isinstance(i, (int, np.integer)) and not isinstance(i, (bool, np.bool_)) and i >= 0 for i in values)
            and all(a < b for a, b in zip(values, values[1:]))):
        raise ValueError("replicate indices must strictly increase within the scan batch limit")
    return tuple(map(int, values))


def _batch_rngs(prefix, caps, key, indices):
    if any(i >= caps.get(key, 0) for i in indices):
        raise ValueError(f"replicate indices are outside the planned key {key!r}")
    return [_rng(_key_words(prefix, key, i)) for i in indices]


def draw_paths(block, provenance, cfg, profile, role, indices):
    """Return relative starts, day signs and contiguous unsigned windows for one path role."""
    if type(role) is not str or role not in PATH_ROLES:
        raise D6SourceError(f"unapproved path role {role!r}")
    _check_block(block, provenance, role)
    prefix, caps = _seed_caps(cfg, profile)
    idx, span = _indices(indices), block.shape[0] - HORIZON + 1
    starts = np.array([rng.integers(0, span, dtype=np.int64)
                       for rng in _batch_rngs(prefix, caps, (role, "START", None), idx)], dtype=np.int64)
    signs = np.stack([rng.choice((-1.0, 1.0), size=HORIZON)
                      for rng in _batch_rngs(prefix, caps, (role, "SIGN", None), idx)])
    return starts, signs, block[starts[:, None] + np.arange(HORIZON)]


def draw_directions(ref, cfg, profile, role, family, indices):
    """Draw independent REF translations and check their Mahalanobis proxy at 0.25."""
    if type(ref) is not dict or ref.get("role") != "REF":
        raise D6SourceError("directions need the sealed REF frame")
    if type(role) is not str or type(family) is not str or family not in FAMILY_CODES:
        raise ValueError("direction needs a planned role and family")
    prefix, caps = _seed_caps(cfg, profile)
    generators = _batch_rngs(prefix, caps, (role, "DIRECTION", family), _indices(indices))
    fixed = pio.DRIFT_FAMILIES[family][1]
    draws = np.stack([rng.standard_normal(K) if fixed is None else rng.choice((-1.0, 1.0), size=len(fixed))
                      for rng in generators])
    delta = pio.population_drift(ref["V"], ref["lam"], "RESIDUAL", list(ELIGIBLE), family, I_STAR, draws)["delta"]
    proxy = 0.5 * np.einsum("bn,nb->b", delta, np.linalg.solve(ref["sigma"], delta.T))
    if not np.allclose(proxy, I_STAR, rtol=RTOL, atol=ATOL):
        raise ValueError("a translation misses the REF Mahalanobis proxy I* = 0.25")
    return delta


def path_scores(X, signs, fit, delta=None, *, witness=False):
    """Project signed noise and an independent translation in the zero-centered FIT frame."""
    if type(fit) is not dict or fit.get("role") != "FIT":
        raise D6SourceError("scores need the sealed FIT frame")
    if not (isinstance(X, np.ndarray) and isinstance(signs, np.ndarray) and X.dtype == signs.dtype == np.float64
            and X.ndim == 3 and 1 <= X.shape[0] <= SCAN_BATCH_MAX and X.shape[1:] == (HORIZON, N_ASSETS)
            and signs.shape == X.shape[:2] and np.isfinite(X).all() and (np.abs(signs) == 1).all()):
        raise ValueError("need finite float64 windows (B, H, N) and day signs (B, H) in {-1, +1}")
    if delta is not None and not (isinstance(delta, np.ndarray) and delta.dtype == np.float64
                                  and delta.shape == (X.shape[0], N_ASSETS) and np.isfinite(delta).all()):
        raise ValueError("delta must be None or a finite float64 (B, N) array")
    W = fit.get("W")
    if not (isinstance(W, np.ndarray) and W.dtype == np.float64 and W.shape == (N_ASSETS, K) and np.isfinite(W).all()):
        raise ValueError("invalid whitening projection")
    Y = signs[:, :, None] * (X @ W)
    if delta is not None:
        Y += (delta @ W)[:, None, :]
    n_witness = X.shape[0] if witness is True else (0 if witness is False else witness)
    if not _is_int(n_witness) or not 0 <= n_witness <= X.shape[0]:
        raise ValueError("invalid projection witness count")
    if n_witness:
        translation = 0.0 if delta is None else delta[:n_witness, None, :]
        direct = (signs[:n_witness, :, None] * X[:n_witness] + translation) @ W
        if not np.allclose(Y[:n_witness], direct, rtol=RTOL, atol=ATOL):
            raise ValueError("pre-projected scores differ from the direct projection witness")
    return _score_array(Y)


def _score_array(Y):
    if not (isinstance(Y, np.ndarray) and Y.dtype == np.float64 and Y.ndim == 3 and 1 <= Y.shape[0] <= SCAN_BATCH_MAX
            and Y.shape[1:] == (HORIZON, K) and np.isfinite(Y).all()):
        raise ValueError("scores must be a finite float64 (B, H, 20) array within the scan batch limit")
    return Y


def policy_masks(Y):
    """Compute the three predictable D6 masks on all H days, independently of the prior."""
    Y, cost = _score_array(Y), pio.cost_vectors(GAMMA_M, K)["MIX"]
    return {POLICIES[0]: pio.online_masks(Y, WINDOW, cost, "INFO"),
            POLICIES[1]: pio.online_masks(Y, WINDOW, cost, "PREFIX"),
            POLICIES[2]: np.ones(Y.shape, dtype=bool)}


def scan_policies(Y, masks, s2, h=None):
    """Return the masked scan and first GE crossing per policy for one positive prior."""
    Y = _score_array(Y)
    if type(masks) is not dict or tuple(masks) != POLICIES:
        raise ValueError(f"masks must map exactly {POLICIES} in order")
    if not isinstance(s2, (float, np.floating)) or not math.isfinite(s2) or s2 <= 0:
        raise ValueError("s2 must be finite and positive")
    if h is not None and (type(h) is not dict or tuple(h) != POLICIES
                          or not all(isinstance(v, (float, np.floating)) and math.isfinite(v) for v in h.values())):
        raise ValueError(f"thresholds must be finite and map exactly {POLICIES} in order")
    return {policy: pio.masked_scan(Y, masks[policy], s2, None if h is None else h[policy]) for policy in POLICIES}


def canonical_json(obj):
    """Encode compact sorted ASCII JSON and replace arrays with their dtype, shape and byte digest."""
    text = json.dumps(_jsonable(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return text.encode("ascii")


def canonical_sha256(obj):
    """Return the SHA-256 of the canonical JSON object."""
    return sha256_hex(canonical_json(obj))


def _jsonable(value):
    if isinstance(value, np.ndarray):
        if value.dtype.kind not in "buif" or (value.dtype.kind == "f" and not np.isfinite(value).all()):
            raise ValueError("canonical arrays must contain only finite bool, integer or floating values")
        data = np.ascontiguousarray(value)
        return {"dtype": data.dtype.str, "shape": list(value.shape), "sha256": sha256_hex(data)}
    if type(value) is dict and all(type(key) is str for key in value):
        return {key: _jsonable(item) for key, item in value.items()}
    if type(value) in (list, tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if value is None or type(value) in (bool, int, float, str):
        return value
    raise ValueError(f"no canonical JSON form for {type(value).__name__}")


def _seal(obj):
    obj.pop("sha256", None)
    obj["sha256"] = canonical_sha256(obj)
    return obj


def _check_sealed(obj, name):
    if type(obj) is not dict or obj.get("object") != name or obj.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"expected a sealed {name} object")
    body = {key: value for key, value in obj.items() if key != "sha256"}
    if not _is_hex(obj.get("sha256")) or canonical_sha256(body) != obj["sha256"]:
        raise ValueError(f"{name} differs from its sealed digest")
    return obj


def _check_science(cfg):
    try:
        monitor = cfg["monitor"]
        declared = (monitor["alpha"], monitor["common_prior_rule"], monitor["dev_multipliers"], monitor["alarm_rule"],
                    monitor["dev_tie_rule"], monitor["priors"], monitor["H"], monitor["K"], monitor["W"],
                    monitor["gamma_M"], monitor["policies"])
    except (KeyError, TypeError) as exc:
        raise ValueError("config lacks the D6 contract calibration fields") from exc
    expected = (ALPHA, COMMON_RULE, list(DEV_MULTIPLIERS), CAL_RULE, DEV_TIE_RULE, ["COMMON", "DEV"],
                HORIZON, K, WINDOW, GAMMA_M, list(POLICIES))
    if json.dumps(declared) != json.dumps(expected):
        raise ValueError("the monitor or calibration parameters differ from the D6 contract")


def _phase(phase):
    if type(phase) is not str or phase not in PHASES:
        raise ValueError(f"unapproved phase {phase!r}")
    return PHASES[phase]


def phase_size(cfg, profile, phase):
    """Return the fixed cohort size of one phase from the signed profile, never an adaptive count."""
    _check_science(cfg)
    _seed_caps(cfg, profile)
    return cfg["profiles"][profile]["sizes"][_phase(phase)[1]]


def common_s2():
    """Return the common prior 2 ln(H/alpha)/(H K) at exact alpha 0.05 through the historical kernel."""
    params = {"H": HORIZON, "alpha": ALPHA, "K": K, "s2_rule": COMMON_RULE}
    return pio.common_prior({"science": {"parameters": params}})


def rank_calibration(maxima):
    """Return the GE rank calibration n, r, b, h = nextafter(b, +inf) and realized count at exact alpha 0.05."""
    if not (isinstance(maxima, np.ndarray) and maxima.dtype == np.float64 and maxima.ndim == 1):
        raise ValueError("calibration maxima must be a 1-D float64 array")
    h, r, alarms = pdb.rank_threshold(maxima, ALPHA, "GE")
    n = int(maxima.size)
    b = float(np.sort(maxima)[n - r - 1])
    count = int(np.count_nonzero(maxima >= h))
    if not (math.isfinite(h) and h > b and h == float(np.nextafter(b, np.inf)) and count == alarms <= r):
        raise ArithmeticError("the rank threshold differs from its GE nextafter witness")
    return {"rule": CAL_RULE, "alpha": ALPHA, "n": n, "r": int(r), "b": b, "h": float(h), "exceedances": count}


def cell_id(policy, s2):
    """Return the deterministic effective cell ID of a policy and prior variance, free of family and prior label."""
    if policy not in POLICIES or type(s2) is not float or not (math.isfinite(s2) and s2 > 0):
        raise ValueError("a cell needs a D6 policy and a finite positive float prior")
    return canonical_sha256({"schema_version": SCHEMA_VERSION, "object": "effective_cell", "policy": policy, "s2": s2,
                             "application": "RESIDUAL", "H": HORIZON, "K": K, "window": WINDOW, "gamma_M": GAMMA_M,
                             "alarm_rule": CAL_RULE})


def _plan(kind, priors, upstream):
    cells = [{"prior": prior, "policy": policy, "s2": s2, "cell_id": cell_id(policy, s2)}
             for prior, s2 in priors.items() for policy in POLICIES]
    aliases = []
    if kind == "EFFECTIVE" and "DEV" not in priors:
        aliases = [{"prior": "DEV", "policy": policy, "alias_of": "COMMON",
                    "cell_id": cell_id(policy, priors["COMMON"])} for policy in POLICIES]
    return _seal({"schema_version": SCHEMA_VERSION, "object": "scan_plan", "kind": kind, "priors": dict(priors),
                  "cells": cells, "aliases": aliases, "upstream_sha256": upstream})


def dev_plan():
    """Return the sealed DEV candidate plan: multipliers 1, 4, 16, 64 of the common prior times each policy."""
    s2 = common_s2()
    return _plan("DEV_CANDIDATES", {f"M{m}": float(m) * s2 for m in DEV_MULTIPLIERS}, None)


def _check_plan(plan):
    _check_sealed(plan, "scan_plan")
    s2, kind, priors, upstream = common_s2(), plan.get("kind"), plan.get("priors"), plan.get("upstream_sha256")
    if kind == "DEV_CANDIDATES" and upstream is None:
        expected = {f"M{m}": float(m) * s2 for m in DEV_MULTIPLIERS}
    elif (kind == "EFFECTIVE" and _is_hex(upstream) and type(priors) is dict
          and tuple(priors) in (("COMMON",), ("COMMON", "DEV"))):
        expected = {"COMMON": s2}
        if "DEV" in priors:
            if priors["DEV"] not in [float(m) * s2 for m in DEV_MULTIPLIERS[1:]]:
                raise ValueError("the DEV prior is not a distinct candidate multiplier of the common prior")
            expected["DEV"] = priors["DEV"]
    else:
        raise ValueError("unknown scan plan kind, prior labels or DEV lineage")
    if priors != expected or _plan(kind, expected, upstream)["sha256"] != plan["sha256"]:
        raise ValueError("scan plan priors or cells differ from the D6 prior rule")
    return plan


def _cell_keys(plan):
    return tuple((cell["prior"], cell["policy"]) for cell in plan["cells"])


def effective_plan(dev):
    """Return the CAL, HOLD and ALT plan sealed after the DEV choice; multiplier 1 aliases DEV to COMMON."""
    _check_sealed(dev, "dev_choice")
    s2, m = common_s2(), dev.get("multiplier")
    if (type(m) is not int or m not in DEV_MULTIPLIERS or dev.get("s2_common") != s2
            or dev.get("s2_dev") != float(m) * s2 or dev.get("alias") is not (m == 1)):
        raise ValueError("the DEV choice is inconsistent with the candidate grid")
    priors = {"COMMON": s2} if m == 1 else {"COMMON": s2, "DEV": dev["s2_dev"]}
    return _check_plan(_plan("EFFECTIVE", priors, dev["sha256"]))


def resolve_cell(plan, prior, policy):
    """Return the effective cell ID of a (prior, policy) pair, resolving the DEV alias to its COMMON cell."""
    _check_plan(plan)
    for cell in (*plan["cells"], *plan["aliases"]):
        if (cell["prior"], cell["policy"]) == (prior, policy):
            return cell["cell_id"]
    raise ValueError(f"no planned cell ({prior!r}, {policy!r})")


def scan_cells(Y, plan, h=None):
    """Scan one score batch on every plan cell with one mask per policy and path shared by all priors."""
    _check_plan(plan)
    Y, cells = _score_array(Y), _cell_keys(plan)
    if h is not None and (type(h) is not tuple or len(h) != len(cells)
                          or not all(type(v) is float and math.isfinite(v) for v in h)):
        raise ValueError("thresholds must be a tuple of finite floats in plan cell order")
    masks, column = policy_masks(Y), {cell: j for j, cell in enumerate(cells)}
    maxima = np.empty((Y.shape[0], len(cells)))
    first = None if h is None else np.empty((Y.shape[0], len(cells)), dtype=np.int16)
    for prior, s2 in plan["priors"].items():
        thresholds = None if h is None else {policy: h[column[prior, policy]] for policy in POLICIES}
        for policy, (W, alarm) in scan_policies(Y, masks, s2, thresholds).items():
            maxima[:, column[prior, policy]] = W.max(axis=1)
            if first is not None:
                first[:, column[prior, policy]] = alarm
    bits = np.stack([(masks[policy].astype(np.uint32) << BIT_SHIFTS).sum(axis=-1, dtype=np.uint32)
                     for policy in POLICIES], axis=-1)
    return {"cells": cells, "h": h, "maxima": maxima, "first": first, "mask_bits": bits}


def _check_calibration(calibration, plan, kind):
    _check_sealed(calibration, kind)
    rows, cells = calibration.get("calibrations"), plan["cells"]
    if calibration.get("plan_sha256") != plan["sha256"] or type(rows) is not list or len(rows) != len(cells):
        raise ValueError(f"{kind} belongs to another scan plan")
    n = calibration.get("n")
    source_id = "DEV_NULL" if kind == "dev_thresholds" else "CAL"
    reading = DEV_READING if kind == "dev_thresholds" else RANK_READING
    if not _is_int(n) or n <= 0 or calibration.get("source_block_id") != source_id or calibration.get("reading") != reading:
        raise ValueError(f"{kind} source, count or reading differs from the plan")
    for row, cell in zip(rows, cells):
        key = (cell["prior"], cell["policy"], cell["cell_id"])
        if type(row) is not dict or (row.get("prior"), row.get("policy"), row.get("cell_id")) != key:
            raise ValueError(f"{kind} cells differ from the scan plan")
        b, h, r, count = (row.get(name) for name in ("b", "h", "r", "exceedances"))
        if not (type(b) is type(h) is float and math.isfinite(h) and math.isfinite(b)
                and h == math.nextafter(b, math.inf) and h > b and _is_int(row.get("n")) and row["n"] == n
                and _is_int(r) and r == pdb.predictive_rank(n, ALPHA) and _is_int(count) and 0 <= count <= r
                and row.get("rule") == CAL_RULE and row.get("alpha") == ALPHA
                and _is_hex(row.get("calibration_id")) and _is_hex(row.get("input_maxima_sha256"))):
            raise ValueError(f"{kind} contains an invalid GE threshold record")
    return tuple(row["h"] for row in rows)


def _planned_calibration(calibration, cfg, profile, kind):
    source = "DEV_NULL" if kind == "dev_thresholds" else "CAL"
    if calibration.get("n") != phase_size(cfg, profile, source):
        raise ValueError(f"{kind} does not cover the planned {source} cohort")


def _phase_thresholds(phase, plan, calibration):
    _, _, plan_kind, cal_kind, _ = _phase(phase)
    _check_plan(plan)
    if plan["kind"] != plan_kind:
        raise ValueError(f"{phase} scans the {plan_kind} plan, not {plan['kind']}")
    if cal_kind is None:
        if calibration is not None:
            raise ValueError(f"{phase} cannot use sealed thresholds")
        return None
    if calibration is None:
        raise ValueError(f"{phase} needs sealed {cal_kind}")
    return _check_calibration(calibration, plan, cal_kind)


def _check_record(record, plan, calibration):
    if type(record) is not dict or set(record) != RECORD_KEYS or record["schema_version"] != SCHEMA_VERSION:
        raise ValueError("batch record keys or schema version")
    phase, family, indices = record["phase"], record["family"], record["indices"]
    seed_role, _, _, _, bits = _phase(phase)
    h = _phase_thresholds(phase, plan, calibration)
    if record["plan_sha256"] != plan["sha256"] or record["cells"] != _cell_keys(plan):
        raise ValueError(f"{phase} record belongs to another scan plan")
    if record["calibration_sha256"] != (None if calibration is None else calibration["sha256"]) or record["h"] != h:
        raise ValueError(f"{phase} thresholds differ from the sealed calibration")
    if (family is None) == (phase in DIRECTION_PHASES) or (family is not None and (
            type(family) is not str or family not in FAMILY_CODES)):
        raise ValueError(f"{phase} record family {family!r} is not allowed")
    if type(indices) is not tuple or _indices(indices) != indices:
        raise ValueError(f"{phase} record indices must be a tuple of increasing ints")
    shape = (len(indices), len(plan["cells"]))
    maxima, first, mask_bits, lineage = record["maxima"], record["first"], record["mask_bits"], record["lineage"]
    if not (isinstance(maxima, np.ndarray) and maxima.dtype == np.float64 and maxima.shape == shape
            and np.isfinite(maxima).all()):
        raise ValueError(f"{phase} maxima must be a finite float64 (replicate, cell) array")
    if (h is None) != (first is None) or (first is not None and not (
            isinstance(first, np.ndarray) and first.dtype == np.int16 and first.shape == shape
            and ((first == -1) | ((first >= 1) & (first <= HORIZON))).all())):
        raise ValueError(f"{phase} first alarm days must be int16 in 1..H, with -1 only for censoring")
    if first is not None and not np.array_equal(first > 0, maxima >= np.asarray(h)):
        raise ValueError(f"{phase} first alarms disagree with the maxima and GE thresholds")
    if bits != (mask_bits is not None) or (mask_bits is not None and not (
            isinstance(mask_bits, np.ndarray) and mask_bits.dtype == np.uint32
            and mask_bits.shape == (shape[0], HORIZON, len(POLICIES))
            and (mask_bits > 0).all() and (mask_bits < 1 << K).all())):
        raise ValueError(f"{phase} mask bits must be nonzero uint32 (replicate, day, policy) words over K axes")
    if lineage is None and phase not in PURE_PHASES:
        raise ValueError(f"{phase} batches must be drawn from their sealed block")
    if lineage is not None:
        _check_lineage(lineage, phase, seed_role, family, indices)


def _check_lineage(lineage, phase, seed_role, family, indices):
    digests = ("source_block_sha256", "source_dates_sha256", "fit_sha256")
    fields = {*LINEAGE_KEYS, "start_abs", "start_stratum", "sign_sha256", "noise_sha256"}
    if phase in DIRECTION_PHASES:
        fields.update(("ref_sha256", "delta", "direction_words", "delta_sha256"))
        digests += ("ref_sha256",)
    if phase == "ALT":
        fields.update(("prefix_sha256", "seal_sha256"))
        digests += ("prefix_sha256", "seal_sha256")
    if not (type(lineage) is dict and lineage.keys() == fields
            and lineage["seed_role"] == lineage["source_block_id"] == seed_role
            and all(_is_hex(lineage[name]) for name in digests)):
        raise ValueError(f"{phase} lineage does not match its seed role or batch")
    n = len(indices)
    prefix = lineage["seed_prefix"]
    starts, strata = lineage["start_abs"], lineage["start_stratum"]
    if not (type(prefix) is tuple and len(prefix) == 4 and prefix[0] == 32
            and all(_is_int(i) and 0 < i < 2**32 for i in prefix)
            and isinstance(starts, np.ndarray) and starts.dtype == np.int64 and starts.shape == (n,)
            and isinstance(strata, np.ndarray) and strata.dtype == np.int8 and strata.shape == (n,)):
        raise ValueError(f"{phase} seed prefix or source starts have the wrong shape or type")
    rel = starts - SIGNED_BLOCKS[seed_role][1]
    if not np.array_equal(strata, start_stratum(rel, ROLE_SIZES[seed_role] - HORIZON + 1)):
        raise ValueError(f"{phase} source strata differ from the start indices")
    names = ("sign_sha256", "noise_sha256")
    if phase in DIRECTION_PHASES:
        names += ("delta_sha256",)
        delta = lineage["delta"]
        expected = tuple(_key_words(prefix, (seed_role, "DIRECTION", family), i) for i in indices)
        if not (lineage["direction_words"] == expected and isinstance(delta, np.ndarray)
                and delta.dtype == np.float64 and delta.shape == (n, N_ASSETS) and np.isfinite(delta).all()):
            raise ValueError(f"{phase} translation or direction seed keys differ from the planned batch")
    for name in names:
        values = lineage[name]
        if type(values) is not tuple or len(values) != n or not all(_is_hex(value) for value in values):
            raise ValueError(f"{phase} {name} must contain one digest per replicate")


def _record(phase, family, plan, calibration, indices, scan, lineage):
    record = {"schema_version": SCHEMA_VERSION, "phase": phase, "family": family, "plan_sha256": plan["sha256"],
              "calibration_sha256": None if calibration is None else calibration["sha256"],
              "indices": tuple(indices), "cells": scan["cells"], "h": scan["h"], "maxima": scan["maxima"],
              "first": scan["first"], "mask_bits": scan["mask_bits"] if _phase(phase)[4] else None,
              "lineage": lineage}
    _check_record(record, plan, calibration)
    return record


def score_record(phase, indices, Y, plan, calibration=None, family=None):
    """Scan provided DEV or CAL scores into a lineage-free batch record (pure input route, at most 128 paths)."""
    if type(phase) is not str or phase not in PURE_PHASES:
        raise ValueError(f"{phase!r} batches must be drawn from their sealed block")
    h = _phase_thresholds(phase, plan, calibration)
    idx, Y = _indices(indices), _score_array(Y)
    if Y.shape[0] != len(idx):
        raise ValueError("one score path per replicate index is required")
    return _record(phase, family, plan, calibration, idx, scan_cells(Y, plan, h), None)


def _gather(records, phase, plan, n, calibration=None, family=None, seed_prefix=None):
    if type(records) not in (list, tuple) or not records:
        raise ValueError(f"{phase} needs a nonempty ordered sequence of batch records")
    count, maxima, first, lineages = 0, [], [], []
    for record in records:
        if type(record) is not dict or record.get("phase") != phase:
            got = record.get("phase") if type(record) is dict else None
            raise ValueError(f"a {got!r} record cannot enter the {phase} interface")
        _check_record(record, plan, calibration)
        if record["family"] != family:
            raise ValueError(f"{phase} record family {record['family']!r} differs from {family!r}")
        if record["indices"] != tuple(range(count, count + len(record["indices"]))):
            raise ValueError(f"{phase} replicate indices are not complete, ordered and unrepeated")
        count += len(record["indices"])
        maxima.append(record["maxima"])
        first.append(record["first"])
        lineages.append(record["lineage"])
    if count != n:
        raise ValueError(f"{phase} holds {count} replicates instead of the planned {n}")
    lineage = _join_lineage(phase, lineages)
    if lineage is not None and lineage["seed_prefix"] != seed_prefix:
        raise ValueError(f"{phase} lineage belongs to another seed profile")
    return np.concatenate(maxima), None if first[0] is None else np.concatenate(first), lineage


def _join_lineage(phase, lineages):
    if all(lineage is None for lineage in lineages):
        return None
    if any(lineage is None for lineage in lineages):
        raise ValueError(f"{phase} mixes drawn and provided batches")
    head = tuple(lineages[0][key] for key in LINEAGE_KEYS)
    if any(tuple(lineage.get(key) for key in LINEAGE_KEYS) != head for lineage in lineages):
        raise ValueError(f"{phase} batches do not share one seed role, source block and fit")
    joined = dict(zip(LINEAGE_KEYS, head))
    for key in ("start_abs", "start_stratum"):
        joined[key] = np.concatenate([lineage[key] for lineage in lineages])
    for key in ("sign_sha256", "noise_sha256"):
        joined[key] = tuple(digest for lineage in lineages for digest in lineage[key])
    return joined


def _pairing_rows(indices, lineage):
    return tuple((int(i), int(start), sign, noise) for i, start, sign, noise
                 in zip(indices, lineage["start_abs"], lineage["sign_sha256"], lineage["noise_sha256"]))


def _calibrations(kind, plan, maxima, lineage):
    source = {"source_block_id": "DEV_NULL" if kind == "dev_thresholds" else "CAL"}
    for name in ("source_block_sha256", "source_dates_sha256", "fit_sha256", "seed_prefix"):
        source[name] = None if lineage is None else lineage[name]
    rows = []
    for j, cell in enumerate(plan["cells"]):
        column = np.ascontiguousarray(maxima[:, j], dtype=F8)
        row = rank_calibration(column)
        row.update(prior=cell["prior"], policy=cell["policy"], cell_id=cell["cell_id"],
                   input_maxima_sha256=sha256_hex(column.tobytes()))
        identity = {key: row[key] for key in ("rule", "alpha", "n", "r", "b", "h", "exceedances", "cell_id",
                                               "input_maxima_sha256")}
        row["calibration_id"] = canonical_sha256({"schema_version": SCHEMA_VERSION, "object": "calibration",
                                                  "kind": kind, "plan_sha256": plan["sha256"],
                                                  **source, **identity})
        rows.append(row)
    return _seal({"schema_version": SCHEMA_VERSION, "object": kind, "plan_sha256": plan["sha256"],
                  **source, "n": int(maxima.shape[0]),
                  "reading": RANK_READING if kind == "cal_thresholds" else DEV_READING, "calibrations": rows})


def dev_thresholds(null_records, cfg, profile):
    """Calibrate every DEV candidate cell once on the complete ordered DEV_NULL cohort."""
    plan = dev_plan()
    maxima, _, lineage = _gather(null_records, "DEV_NULL", plan, phase_size(cfg, profile, "DEV_NULL"),
                                 seed_prefix=_seed_caps(cfg, profile)[0])
    return _calibrations("dev_thresholds", plan, maxima, lineage)


def dev_choice(thresholds, alt_records, cfg, profile):
    """Choose the DEV multiplier by the exact integer sum of its 12 DEV_ALT delays, ties to the smallest."""
    plan = dev_plan()
    _check_calibration(thresholds, plan, "dev_thresholds")
    _planned_calibration(thresholds, cfg, profile, "dev_thresholds")
    n = phase_size(cfg, profile, "DEV_ALT")
    if type(alt_records) is not dict or tuple(alt_records) != tuple(FAMILY_CODES):
        raise ValueError(f"DEV_ALT records must map exactly {tuple(FAMILY_CODES)} in order")
    column, delays, pairings = {cell: j for j, cell in enumerate(_cell_keys(plan))}, {}, []
    for family, records in alt_records.items():
        _, first, lineage = _gather(records, "DEV_ALT", plan, n, calibration=thresholds, family=family,
                                    seed_prefix=_seed_caps(cfg, profile)[0])
        delays[family] = np.where(first < 0, HORIZON, first).astype(np.int64)
        pairings.append(None if lineage is None else _pairing_rows(range(n), lineage))
    if any(pairing != pairings[0] for pairing in pairings):
        raise ValueError("DEV_ALT families do not share the same starts, signs and noise")
    candidates = []
    for m in DEV_MULTIPLIERS:
        prior = f"M{m}"
        rows = [[family, policy, int(delays[family][:, column[prior, policy]].sum())]
                for family in FAMILY_CODES for policy in POLICIES]
        cals = [row for row in thresholds["calibrations"] if row["prior"] == prior]
        numerator = sum(row[2] for row in rows)
        candidates.append({"multiplier": m, "prior": prior, "s2": plan["priors"][prior],
                           "thresholds": [row["h"] for row in cals],
                           "calibration_ids": [row["calibration_id"] for row in cals],
                           "contributions": rows, "numerator": numerator, "J": numerator / (len(rows) * n)})
    best = min(candidates, key=lambda row: (row["numerator"], row["multiplier"]))
    return _seal({"schema_version": SCHEMA_VERSION, "object": "dev_choice", "plan_sha256": plan["sha256"],
                  "thresholds_sha256": thresholds["sha256"], "tie_rule": DEV_TIE_RULE, "n_null": thresholds["n"],
                  "n_alt": n, "pairing_sha256": None if pairings[0] is None else canonical_sha256(pairings[0]),
                  "s2_common": plan["priors"]["M1"], "candidates": candidates, "multiplier": best["multiplier"],
                  "s2_dev": best["s2"], "alias": best["multiplier"] == 1})


def calibrate_cal(records, plan, cfg, profile):
    """Combine every planned CAL batch per effective cell and compute its global GE rank threshold once."""
    _check_plan(plan)
    if plan["kind"] != "EFFECTIVE":
        raise ValueError("CAL needs the effective plan sealed after the DEV choice")
    maxima, _, lineage = _gather(records, "CAL", plan, phase_size(cfg, profile, "CAL"),
                                 seed_prefix=_seed_caps(cfg, profile)[0])
    return _calibrations("cal_thresholds", plan, maxima, lineage)


def cell_calibration(calibration, plan, prior, policy):
    """Return the sealed CAL calibration of a (prior, policy) cell, resolving the DEV alias to its COMMON cell."""
    _check_calibration(calibration, plan, "cal_thresholds")
    target = resolve_cell(plan, prior, policy)
    return next(row for row in calibration["calibrations"] if row["cell_id"] == target)


def start_strata(n_starts):
    """Return the half-open relative start bounds of the four strata floor(4*rel/n_starts)."""
    if not _is_int(n_starts) or n_starts < STRATA:
        raise ValueError("start strata need an integer count of at least four starts")
    return tuple((-(-k * n_starts // STRATA), -(-(k + 1) * n_starts // STRATA)) for k in range(STRATA))


def start_stratum(rel, n_starts):
    """Return the int8 stratum floor(4*rel/n_starts) of relative starts in 0..n_starts-1."""
    start_strata(n_starts)
    rel = np.asarray(rel)
    if rel.dtype.kind not in "iu" or ((rel < 0) | (rel >= n_starts)).any():
        raise ValueError("relative starts must be integers in 0..n_starts-1")
    return (STRATA * rel.astype(np.int64) // n_starts).astype(np.int8)


def _prefix_digest(prefix):
    return canonical_sha256({"seed_role": "ALT_BUNDLE", "source_block_sha256": prefix["source_block_sha256"],
                             "pairing": prefix["pairing"]})


def _alt_null_pairing(null_records, plan, calibration, cfg, profile):
    n_null, n_alt = phase_size(cfg, profile, "ALT_NULL"), phase_size(cfg, profile, "ALT")
    _, _, lineage = _gather(null_records, "ALT_NULL", plan, n_null, calibration=calibration,
                            seed_prefix=_seed_caps(cfg, profile)[0])
    _planned_calibration(calibration, cfg, profile, "cal_thresholds")
    return lineage, n_null, n_alt, _pairing_rows(range(n_alt), lineage)


def alt_null_prefix_sha256(null_records, plan, calibration, cfg, profile):
    """Data-only digest of the first n_alt ALT_NULL pairings; the pre-ALT request binds it before any seal exists."""
    lineage, _, _, pairing = _alt_null_pairing(null_records, plan, calibration, cfg, profile)
    return _prefix_digest({"source_block_sha256": lineage["source_block_sha256"], "pairing": pairing})


def alt_prefix(null_records, plan, calibration, cfg, profile, *, seal_sha256):
    """Validate the complete ALT_NULL cohort and return the sealed pairing prefix that every ALT batch must index."""
    if not _is_hex(seal_sha256):
        raise ValueError("ALT needs the hex SHA-256 of the sealed pre-ALT receipt")
    lineage, n_null, n_alt, pairing = _alt_null_pairing(null_records, plan, calibration, cfg, profile)
    prefix = {"schema_version": SCHEMA_VERSION, "object": "alt_prefix", "plan_sha256": plan["sha256"],
              "calibration_sha256": calibration["sha256"], "source_block_sha256": lineage["source_block_sha256"],
              "source_dates_sha256": lineage["source_dates_sha256"], "fit_sha256": lineage["fit_sha256"],
              "seed_prefix": lineage["seed_prefix"], "n_null": n_null, "n_alt": n_alt, "pairing": pairing,
              "seal_sha256": seal_sha256}
    prefix["prefix_sha256"] = _prefix_digest(prefix)
    return _seal(prefix)


def _check_prefix(prefix, plan, calibration, provenance, fit_sha, cfg, profile, indices):
    _check_sealed(prefix, "alt_prefix")
    if prefix.get("prefix_sha256") != _prefix_digest(prefix):
        raise ValueError("ALT_NULL prefix digest mismatch")
    lineage = (prefix["plan_sha256"], prefix["calibration_sha256"], prefix["source_block_sha256"],
               prefix["source_dates_sha256"], prefix["fit_sha256"], prefix["seed_prefix"])
    if lineage != (plan["sha256"], calibration["sha256"], provenance.get("block_sha256"), provenance.get("dates_sha256"),
                   fit_sha, _seed_caps(cfg, profile)[0]):
        raise ValueError("ALT_NULL prefix belongs to another plan, calibration, block, fit or seed profile")
    pairing = prefix["pairing"]
    if (prefix["n_null"], prefix["n_alt"]) != (phase_size(cfg, profile, "ALT_NULL"), phase_size(cfg, profile, "ALT")):
        raise ValueError("ALT_NULL prefix differs from the planned cohort sizes")
    if len(pairing) != prefix["n_alt"] or indices[-1] >= prefix["n_alt"]:
        raise ValueError("ALT replicate indices are outside the sealed ALT_NULL prefix")
    return tuple(tuple(pairing[i]) for i in indices)


def null_reading(record, calibration):
    """Return the descriptive transport label of a HOLD or ALT_NULL batch; disjoint dates never get the rank bound."""
    if type(record) is not dict or record.get("phase") not in ("HOLD", "ALT_NULL"):
        raise ValueError("only HOLD and ALT_NULL batches carry a null transport reading")
    _check_sealed(calibration, "cal_thresholds")
    lineage = record.get("lineage")
    if record.get("calibration_sha256") != calibration["sha256"] or type(lineage) is not dict:
        raise ValueError("the null batch was not read at this sealed CAL calibration")
    source = PHASES[record["phase"]][0]
    dates_sha = lineage.get("source_dates_sha256")
    cal_dates_sha = calibration.get("source_dates_sha256")
    if (lineage.get("seed_role") != source or lineage.get("source_block_id") != source
            or calibration.get("source_block_id") != "CAL" or not _is_hex(dates_sha) or not _is_hex(cal_dates_sha)
            or dates_sha == cal_dates_sha):
        raise ValueError("a null control must use dates disjoint from the CAL block")
    return TRANSPORT_READING


def pair_label(pair):
    """Return the signed label A-B of a logical pair of (prior, policy) cells."""
    return "-".join(f"{prior}/{SHORT[policy]}" for prior, policy in pair)


def _check_inference(cfg):
    try:
        inference, drift, diagnostics = cfg["inference"], cfg["drift"], cfg["diagnostics"]
        declared = (inference["null_limit"], inference["cp_tail"], inference["tango_tails"], inference["tost_margin"],
                    inference["bootstrap_interval"], inference["secondary_prefix_full_comparison"],
                    drift["head_geometry_min"], drift["head_max_prefix_rmst_fraction"], drift["head_ni_multiplier"],
                    drift["head_tail"], diagnostics["acf_lags"], diagnostics["signed_acf_first_paths_per_null_role"],
                    diagnostics["source_start_bins"], diagnostics["absolute_score_quantiles"])
    except (KeyError, TypeError) as exc:
        raise ValueError("config lacks the D6 inference contract fields") from exc
    expected = (NULL_LIMIT, CP_TAIL, [0.025, 0.05, "0.05/3"], TOST_MARGIN, "PERCENTILE_LINEAR_0_025_0_975", True,
                HEAD_GEOMETRY_MIN, HEAD_PREFIX_MAX / HORIZON, 1.1, "0.05/3", list(ACF_LAGS), WITNESS_PATHS, STRATA,
                [float(level) for level in ABS_LEVELS])
    if json.dumps(declared) != json.dumps(expected):
        raise ValueError("the inference or diagnostic parameters differ from the D6 contract")


def _logical_map(plan):
    columns, out = {cell["cell_id"]: j for j, cell in enumerate(plan["cells"])}, {}
    for prior, policy in LOGICAL_CELLS:
        cell = resolve_cell(plan, prior, policy)
        out[prior, policy] = columns[cell], cell, prior not in plan["priors"]
    return out


def _null_block(role, plan, calibration, lineage, profile, n, hit, selection):
    return _seal({"schema_version": SCHEMA_VERSION, "object": "null_block", "null_role": role,
                  "source_block_id": PHASES[role][0], "source_block_sha256": lineage["source_block_sha256"],
                  "source_dates_sha256": lineage["source_dates_sha256"], "fit_sha256": lineage["fit_sha256"],
                  "plan_sha256": plan["sha256"], "calibration_sha256": calibration["sha256"],
                  "reading": RANK_READING if role == "CAL" else TRANSPORT_READING,
                  "profile": profile, "n": n, "hit": hit,
                  "start_stratum": lineage["start_stratum"], "selection": selection})


def cal_block(records, plan, calibration, cfg, profile):
    """Seal the complete CAL cohort as in-sample GE exceedances of its own sealed calibration."""
    _check_inference(cfg)
    n = phase_size(cfg, profile, "CAL")
    maxima, _, lineage = _gather(records, "CAL", plan, n, seed_prefix=_seed_caps(cfg, profile)[0])
    h = _check_calibration(calibration, plan, "cal_thresholds")
    keys = ("source_block_sha256", "source_dates_sha256", "fit_sha256")
    if lineage is None or calibration["n"] != n or any(calibration[key] != lineage[key] for key in keys):
        raise ValueError("CAL records differ from the source of the sealed CAL calibration")
    hit = maxima >= np.asarray(h)
    if hit.sum(axis=0).tolist() != [row["exceedances"] for row in calibration["calibrations"]]:
        raise ValueError("CAL exceedances differ from the sealed CAL calibration")
    return _null_block("CAL", plan, calibration, lineage, profile, n, hit, None)


def null_block(records, plan, calibration, cfg, profile, phase):
    """Seal one complete HOLD or ALT_NULL cohort with its own source block, dates, transport reading and masks."""
    if phase not in NULL_PHASES:
        raise ValueError("a transported null block is HOLD or ALT_NULL")
    _check_inference(cfg)
    n = phase_size(cfg, profile, phase)
    _, first, lineage = _gather(records, phase, plan, n, calibration=calibration,
                                seed_prefix=_seed_caps(cfg, profile)[0])
    _planned_calibration(calibration, cfg, profile, "cal_thresholds")
    for record in records:
        null_reading(record, calibration)
    source = PHASES[phase][0]
    if (lineage["source_dates_sha256"] != validate_spec(cfg)["blocks"][source]["dates_sha256"]
            or lineage["fit_sha256"] != calibration["fit_sha256"]):
        raise ValueError(f"{phase} lineage is not the signed {source} block under the CAL fit")
    return _null_block(phase, plan, calibration, lineage, profile, n, first > 0, _selection_counters(records))


def _check_null_block(block, plan, calibration):
    _check_sealed(block, "null_block")
    _check_plan(plan)
    _check_calibration(calibration, plan, "cal_thresholds")
    role, n, hit, strata = (block.get(key) for key in ("null_role", "n", "hit", "start_stratum"))
    if (role not in ("CAL", *NULL_PHASES) or block.get("source_block_id") != PHASES[role][0]
            or block.get("reading") != (RANK_READING if role == "CAL" else TRANSPORT_READING)
            or block.get("plan_sha256") != plan["sha256"] or block.get("calibration_sha256") != calibration["sha256"]):
        raise ValueError("null block role, source block, plan, calibration or transport reading mismatch")
    if not (_is_int(n) and n >= 1 and isinstance(hit, np.ndarray) and hit.dtype == np.bool_
            and hit.shape == (n, len(plan["cells"])) and isinstance(strata, np.ndarray) and strata.dtype == np.int8
            and strata.shape == (n,) and ((strata >= 0) & (strata < STRATA)).all()):
        raise ValueError("null block hits or start strata have the wrong shape or type")
    if not (type(block.get("profile")) is str and all(_is_hex(block.get(key))
            for key in ("source_block_sha256", "source_dates_sha256", "fit_sha256"))):
        raise ValueError("null block provenance is incomplete")
    return block


def null_checks(block, plan, calibration):
    """Return the CP rows of a sealed CAL, HOLD or ALT_NULL block: each logical cell whole, then per start stratum."""
    _check_null_block(block, plan, calibration)
    cells, role, source = _logical_map(plan), block["null_role"], block["source_block_id"]
    a, n_starts = SIGNED_BLOCKS[source][1], ROLE_SIZES[source] - HORIZON + 1
    scopes = [(None, 0, n_starts), *((s, lo, hi) for s, (lo, hi) in enumerate(start_strata(n_starts)))]
    rows = []
    for prior, policy in LOGICAL_CELLS:
        j, cell, alias = cells[prior, policy]
        calibration_id = cell_calibration(calibration, plan, prior, policy)["calibration_id"]
        for stratum, lo, hi in scopes:
            hit = block["hit"][:, j] if stratum is None else block["hit"][block["start_stratum"] == stratum, j]
            n, k = int(hit.size), int(np.count_nonzero(hit))
            bounds, status = (None, None), None
            if n and role in NULL_PHASES:
                bounds = tuple(float(v) for v in pio.cp_bounds(k, n, CP_TAIL))
                if stratum is None:
                    status = ("NULL_VALIDATED" if bounds[1] <= NULL_LIMIT else "NULL_FAILED" if bounds[0] > NULL_LIMIT
                              else "NULL_INCONCLUSIVE")
            rows.append({"null_role": role, "source_block_id": source, "reading": block["reading"], "prior": prior,
                         "policy": policy, "cell_id": cell, "alias_of": "COMMON" if alias else None,
                         "calibration_id": calibration_id, "scope": "BLOCK" if stratum is None else "START_STRATUM",
                         "stratum": stratum, "start_row_first": a + lo, "start_row_last": a + hi - 1,
                         "start_levels": hi - lo, "n": n, "k": k, "fpr": k / n if n else None,
                         "cp_lower": bounds[0], "cp_upper": bounds[1],
                         "cp_tail": CP_TAIL if role in NULL_PHASES else None,
                         "null_limit": NULL_LIMIT if role in NULL_PHASES else None, "status": status})
    return rows


def fpr_pairs(hold, alt_null, plan, calibration, cfg):
    """Return the nine signed paired FPR rows of HOLD, then ALT_NULL, on matched replicate rows with Tango readings."""
    _check_inference(cfg)
    blocks = [_check_null_block(block, plan, calibration) for block in (hold, alt_null)]
    if tuple(block["null_role"] for block in blocks) != NULL_PHASES:
        raise ValueError("paired FPR needs the HOLD block, then the ALT_NULL block")
    signed, dates = validate_spec(cfg)["blocks"], [block["source_dates_sha256"] for block in blocks]
    if (dates != [signed[block["source_block_id"]]["dates_sha256"] for block in blocks]
            or len({*dates, calibration["source_dates_sha256"]}) != 3
            or any(block["fit_sha256"] != calibration["fit_sha256"] for block in blocks)):
        raise ValueError("null blocks must keep their signed, mutually disjoint dates apart from CAL under one FIT")
    profile = blocks[0]["profile"]
    if any(block["profile"] != profile or block["n"] != phase_size(cfg, profile, block["null_role"]) for block in blocks):
        raise ValueError("null blocks differ from the planned profile or cohort sizes")
    cells, rows = _logical_map(plan), []
    for block in blocks:
        n = block["n"]
        for pair in PAIRS:
            (ja, cell_a, _), (jb, cell_b, _) = cells[pair[0]], cells[pair[1]]
            a, b = block["hit"][:, ja], block["hit"][:, jb]
            nb, nc = int(np.count_nonzero(a & ~b)), int(np.count_nonzero(~a & b))
            row = {"null_role": block["null_role"], "source_block_id": block["source_block_id"],
                   "pair": pair_label(pair), "secondary": pair in SECONDARY_PAIRS, "prior_a": pair[0][0],
                   "policy_a": pair[0][1], "cell_id_a": cell_a, "prior_b": pair[1][0], "policy_b": pair[1][1],
                   "cell_id_b": cell_b, "n": n, "b": nb, "c": nc, "delta": (nb - nc) / n,
                   "structural_zero": cell_a == cell_b}
            for suffix, tail in TANGO_TAILS:
                lo, hi = pio.tango_interval(nb, nc, n, tail)
                row[f"tango_lo_{suffix}"], row[f"tango_hi_{suffix}"] = float(lo), float(hi)
            row["tost_90"] = row["tango_lo_0_05"] > -TOST_MARGIN and row["tango_hi_0_05"] < TOST_MARGIN
            row["parity_0_05_3"] = -TOST_MARGIN <= row["tango_lo_0_05_3"] and row["tango_hi_0_05_3"] <= TOST_MARGIN
            rows.append(row)
    return rows


def fpr_gate(pair_rows, statuses, pairs):
    """Read logical pairs over HOLD and ALT_NULL: an involved NULL_FAILED blocks gain claims, else both TOSTs decide."""
    labels, found = [pair_label(pair) for pair in pairs], {}
    for row in pair_rows:
        if row["pair"] in labels:
            if (row["null_role"], row["pair"]) in found:
                raise ValueError("the FPR gate input repeats a pair")
            found[row["null_role"], row["pair"]] = row
    if set(found) != {(role, label) for role in NULL_PHASES for label in labels}:
        raise ValueError(f"the FPR gate needs exactly the pairs {labels} in both null blocks")
    involved = [(role, cell) for role in NULL_PHASES for cell in LOGICAL_CELLS if any(cell in pair for pair in pairs)]
    states = {key: statuses.get((key[0], *key[1])) for key in involved}
    if not all(state in STATUSES for state in states.values()):
        raise ValueError("the FPR gate needs a known whole-block status for every involved cell")
    names = {key: f"{key[0]}:{key[1][0]}/{SHORT[key[1][1]]}" for key in involved}
    failed = [names[key] for key in involved if states[key] == "NULL_FAILED"]
    inconclusive = [names[key] for key in involved if states[key] == "NULL_INCONCLUSIVE"]
    still_open = [f"{role}:{label}" for role in NULL_PHASES for label in labels
                  if found[role, label]["tost_90"] is not True]
    if failed:
        reading, reason = NO_GAIN_CLAIM, "NULL_FAILED:" + "|".join(failed)
    elif still_open:
        reading, reason = ATTAINED, "TOST_NOT_PASSED:" + "|".join(still_open)
    else:
        reading, reason = COMPARABLE, None
    return {"fpr_reading": reading, "fpr_reason": reason, "inconclusive_cells": "|".join(inconclusive) or None}


def null_statuses(check_rows):
    """Map (null role, prior, policy) to the whole-block status of HOLD and ALT_NULL, refusing gaps and repeats."""
    statuses = {}
    for row in check_rows:
        if row["scope"] == "BLOCK" and row["null_role"] in NULL_PHASES:
            key = row["null_role"], row["prior"], row["policy"]
            if key in statuses or row["status"] not in STATUSES:
                raise ValueError("null statuses repeat a cell or carry an unknown status")
            statuses[key] = row["status"]
    if set(statuses) != {(role, *cell) for role in NULL_PHASES for cell in LOGICAL_CELLS}:
        raise ValueError("null statuses must cover every logical cell of HOLD and ALT_NULL")
    return statuses


def cohort_batch(block, provenance, fit, cfg, profile, phase, indices, plan, *, calibration=None, ref=None,
                 family=None, prefix=None):
    """Draw, project and scan one bounded phase batch and return its lineage payload without score tensors."""
    seed_role, _, _, cal_kind, _ = _phase(phase)
    idx, n = _indices(indices), phase_size(cfg, profile, phase)
    if idx[-1] >= n:
        raise ValueError(f"{phase} replicate indices are outside the planned size {n}")
    directed = phase in DIRECTION_PHASES
    if directed != (family is not None) or directed != (ref is not None):
        raise ValueError(f"{phase} takes a family and the REF frame exactly when it injects a translation")
    if (phase == "ALT") != (prefix is not None):
        raise ValueError("ALT, and only ALT, must index the sealed ALT_NULL prefix")
    h = _phase_thresholds(phase, plan, calibration)
    if calibration is not None:
        _planned_calibration(calibration, cfg, profile, cal_kind)
    if type(fit) is not dict or fit.get("role") != "FIT" or type(provenance) is not dict:
        raise D6SourceError("cohort batches need the sealed FIT frame and the block provenance")
    fit_sha = canonical_sha256(fit)
    seed_prefix = _seed_caps(cfg, profile)[0]
    if calibration is not None and calibration["fit_sha256"] is not None and (
            calibration["fit_sha256"] != fit_sha or calibration["seed_prefix"] != seed_prefix):
        raise ValueError("threshold calibration belongs to another FIT or seed profile")
    if cal_kind == "cal_thresholds" and calibration["fit_sha256"] is None:
        raise ValueError("null and ALT cohorts require CAL from the sealed source and FIT")
    paired = None if prefix is None else _check_prefix(prefix, plan, calibration, provenance, fit_sha, cfg, profile, idx)
    starts, signs, windows = draw_paths(block, provenance, cfg, profile, seed_role, idx)
    lineage = {"seed_role": seed_role, "source_block_id": seed_role, "source_block_sha256": provenance["block_sha256"],
               "source_dates_sha256": provenance["dates_sha256"], "fit_sha256": fit_sha, "seed_prefix": seed_prefix,
               "start_abs": provenance["rows"][0] + starts,
               "start_stratum": start_stratum(starts, block.shape[0] - HORIZON + 1),
               "sign_sha256": tuple(sha256_hex(np.ascontiguousarray(s, dtype=F8).tobytes()) for s in signs),
               "noise_sha256": tuple(sha256_hex(np.ascontiguousarray(s[:, None] * x, dtype=F8).tobytes())
                                     for s, x in zip(signs, windows))}
    if paired is not None and _pairing_rows(idx, lineage) != paired:
        raise ValueError("ALT starts, signs or noise differ from the sealed ALT_NULL prefix pairing")
    delta = None
    if directed:
        delta = draw_directions(ref, cfg, profile, seed_role, family, idx)
        lineage.update(ref_sha256=canonical_sha256(ref), delta=delta,
                       direction_words=tuple(seed_words(cfg, profile, seed_role, "DIRECTION", family, i) for i in idx),
                       delta_sha256=tuple(sha256_hex(np.ascontiguousarray(row, dtype=F8).tobytes()) for row in delta))
    if prefix is not None:
        lineage.update(prefix_sha256=prefix["prefix_sha256"], seal_sha256=prefix["seal_sha256"])
    scores = path_scores(windows, signs, fit, delta, witness=int(np.searchsorted(idx, WITNESS_PATHS)))
    return _record(phase, family, plan, calibration, idx, scan_cells(scores, plan, h), lineage)


def alt_family(records, plan, calibration, prefix, cfg, profile, family):
    """Seal one complete ALT family indexed on the sealed ALT_NULL prefix: alarms, translations and mask counters."""
    _check_inference(cfg)
    n = phase_size(cfg, profile, "ALT")
    _, first, lineage = _gather(records, "ALT", plan, n, calibration=calibration, family=family,
                                seed_prefix=_seed_caps(cfg, profile)[0])
    _planned_calibration(calibration, cfg, profile, "cal_thresholds")
    _check_sealed(prefix, "alt_prefix")
    refs = {record["lineage"]["ref_sha256"] for record in records}
    links = {(record["lineage"]["prefix_sha256"], record["lineage"]["seal_sha256"]) for record in records}
    if (prefix.get("prefix_sha256") != _prefix_digest(prefix) or len(refs) != 1
            or links != {(prefix["prefix_sha256"], prefix["seal_sha256"])}
            or (prefix["plan_sha256"], prefix["calibration_sha256"], prefix["fit_sha256"])
            != (plan["sha256"], calibration["sha256"], lineage["fit_sha256"])
            or any(prefix[key] != lineage[key] for key in ("source_block_sha256", "source_dates_sha256", "seed_prefix"))
            or (prefix["n_alt"], prefix["n_null"]) != (n, phase_size(cfg, profile, "ALT_NULL"))
            or _pairing_rows(range(n), lineage) != tuple(map(tuple, prefix["pairing"]))):
        raise ValueError(f"{family} ALT does not index the sealed ALT_NULL prefix of this plan, CAL and FIT")
    return _seal({"schema_version": SCHEMA_VERSION, "object": "alt_family", "family": family,
                  "source_block_id": "ALT_BUNDLE", "plan_sha256": plan["sha256"],
                  "calibration_sha256": calibration["sha256"], "prefix_sha256": prefix["prefix_sha256"],
                  "fit_sha256": lineage["fit_sha256"], "ref_sha256": refs.pop(), "n": n, "first": first,
                  "delta": np.concatenate([record["lineage"]["delta"] for record in records]),
                  "selection": _selection_counters(records)})


def bootstrap_sums(values, cfg, profile, family):
    """Column sums of whole ALT replicates resampled once per bootstrap index of a family, shared by every column."""
    n, n_boot = phase_size(cfg, profile, "ALT"), cfg["inference"]["bootstrap_replicates"]
    if not (isinstance(values, np.ndarray) and values.dtype == np.int64 and values.ndim == 2 and values.shape[0] == n
            and values.shape[1] and ((values >= -11 * HORIZON) & (values <= 11 * HORIZON)).all()):
        raise ValueError("bootstrap statistics must be a bounded int64 (n_alt, S) array of whole replicates")
    sums = np.empty((n_boot, values.shape[1]), dtype=np.int64)
    for index in range(n_boot):
        words = seed_words(cfg, profile, "BOOTSTRAP", "RESAMPLE", family, index)
        sums[index] = np.bincount(_rng(words).integers(0, n, size=n, dtype=np.int64), minlength=n) @ values
    return sums


def _percentile(sums, p, scale):
    ordered = np.sort(sums)
    r = (ordered.size - 1) * p
    k = math.floor(r)
    lo, hi = int(ordered[k]), int(ordered[min(k + 1, ordered.size - 1)])
    return float((lo + (r - k) * (hi - lo)) / scale)


def _median(times):
    if not times.size:
        return None
    ordered = np.sort(times)
    return (int(ordered[(times.size - 1) // 2]) + int(ordered[times.size // 2])) / 2


def _sides(cells, pair):
    if pair is None:
        return dict.fromkeys(("prior_a", "policy_a", "cell_id_a", "prior_b", "policy_b", "cell_id_b"))
    (prior_a, policy_a), (prior_b, policy_b) = pair
    return {"prior_a": prior_a, "policy_a": policy_a, "cell_id_a": cells[pair[0]][1], "prior_b": prior_b,
            "policy_b": policy_b, "cell_id_b": cells[pair[1]][1]}


def alt_inference(block, plan, cfg, profile, pair_rows, statuses, geometry=None):
    """Metrics, P(T<=t) curves and paired bootstrap contrasts of one sealed ALT family on common resampled rows."""
    _check_sealed(block, "alt_family")
    _check_plan(plan)
    _check_inference(cfg)
    family, first, n = block.get("family"), block.get("first"), phase_size(cfg, profile, "ALT")
    if not (family in FAMILY_CODES and block.get("plan_sha256") == plan["sha256"] and block.get("n") == n
            and isinstance(first, np.ndarray) and first.dtype == np.int16 and first.shape == (n, len(plan["cells"]))
            and ((first == -1) | ((first >= 1) & (first <= HORIZON))).all()):
        raise ValueError("ALT family block differs from the plan, its planned size or the 1..H / -1 alarm days")
    if (family == "F_HEAD_RESIDUAL") != (geometry is not None):
        raise ValueError("HEAD, and only HEAD, reads the REF/FIT HEAD geometry")
    if geometry is not None:
        _check_sealed(geometry, "head_geometry")
        if (geometry.get("ref_sha256"), geometry.get("fit_sha256")) != (block["ref_sha256"], block["fit_sha256"]):
            raise ValueError("HEAD geometry belongs to another REF or FIT frame")
    cells = _logical_map(plan)
    T = np.where(first < 0, HORIZON, first).astype(np.int64)
    t = {cell: T[:, cells[cell][0]] for cell in LOGICAL_CELLS}
    stats = [("CELL", cell, t[cell]) for cell in LOGICAL_CELLS]
    stats += [("PAIR", pair, t[pair[0]] - t[pair[1]]) for pair in PAIRS]
    interaction = (t["DEV", _I] - t["DEV", _F]) - (t["COMMON", _I] - t["COMMON", _F])
    stats.append(("INTERACTION", INTERACTION_PAIRS, interaction))
    stats += [("NI", prior, 10 * t[prior, _I] - 11 * t[prior, _P]) for prior in ("COMMON", "DEV")]
    values = np.stack([column for _, _, column in stats], axis=1)
    boot, total = bootstrap_sums(values, cfg, profile, family), values.sum(axis=0)
    B = int(boot.shape[0])

    def bound(i, p, scale):
        return _percentile(boot[:, i], p, scale)

    out, curves = {"alt_metrics.csv": [], "alt_contrasts.csv": [], "detection_curves.csv": []}, {}
    for i, (prior, policy) in enumerate(LOGICAL_CELLS):
        j, cell, alias = cells[prior, policy]
        alarms = first[:, j]
        hits = alarms[alarms > 0].astype(np.int64)
        curves[prior, policy] = np.cumsum(np.bincount(hits, minlength=HORIZON + 1)[1:])
        out["alt_metrics.csv"].append({
            "family": family, "prior": prior, "policy": policy, "cell_id": cell, "alias_of": "COMMON" if alias else None,
            "n": n, "B": B, "hits": int(hits.size), "hits_at_horizon": int(np.count_nonzero(alarms == HORIZON)),
            "censored": n - int(hits.size), "detected_fraction": hits.size / n, "censored_fraction": (n - hits.size) / n,
            "restricted_time_sum": int(total[i]), "rmst": int(total[i]) / n, "rmst_lo": bound(i, CI_PROBS[0], n),
            "rmst_hi": bound(i, CI_PROBS[1], n), "median_given_detection": _median(hits)})
    for a, b in [(cell, None) for cell in LOGICAL_CELLS] + list(PAIRS):
        counts = curves[a] if b is None else curves[a] - curves[b]
        out["detection_curves.csv"] += [
            {"family": family, "kind": "CELL" if b is None else "PAIR", "prior_a": a[0], "policy_a": a[1],
             "prior_b": None if b is None else b[0], "policy_b": None if b is None else b[1], "day": day,
             "count": int(count), "n": n, "value": int(count) / n} for day, count in enumerate(counts, start=1)]
    for i, (kind, key, _) in enumerate(stats):
        if kind == "CELL" or (kind == "NI" and geometry is None):
            continue
        if kind == "NI":
            pair = ((key, _I), (key, _P))
            prefix_upper = bound(LOGICAL_CELLS.index((key, _P)), 1 - HEAD_TAIL, n)
            row = {"kind": "NON_INFERIORITY", "contrast": f"{key}/INFO-1.10x{key}/PREFIX", **_sides(cells, pair),
                   "scale": 10 * n, "ci_lo": None, "ci_hi": None, "upper": bound(i, 1 - HEAD_TAIL, 10 * n),
                   "upper_tail": "0.05/3", "structural_zero": False, "priority": False,
                   **fpr_gate(pair_rows, statuses, (PAIRS[0] if key == "COMMON" else PAIRS[1],)),
                   "geometry_status": geometry["status"], "prefix_upper": prefix_upper,
                   "prefix_status": PREFIX_STATUS[0] if prefix_upper <= HEAD_PREFIX_MAX else PREFIX_STATUS[1]}
        else:
            gated = (key,) if kind == "PAIR" else INTERACTION_PAIRS
            aliased = (key,) if kind == "PAIR" else INTERACTION_PAIRS[2:]
            structural = all(cells[a][1] == cells[b][1] for a, b in aliased)
            priority = family == "F2_STRUCTURED_RESIDUAL" and (kind == "INTERACTION" or key in INTERACTION_PAIRS[:2])
            row = {"kind": kind, "contrast": pair_label(key) if kind == "PAIR" else INTERACTION,
                   **_sides(cells, key if kind == "PAIR" else None), "scale": n, "ci_lo": bound(i, CI_PROBS[0], n),
                   "ci_hi": bound(i, CI_PROBS[1], n), "upper": None, "upper_tail": None, "structural_zero": structural,
                   "priority": priority, **fpr_gate(pair_rows, statuses, gated), "geometry_status": None,
                   "prefix_upper": None, "prefix_status": None}
            if structural and (total[i] or boot[:, i].any()):
                raise ArithmeticError(f"{row['contrast']} is aliased but not an exact structural zero")
        row.update(family=family, n=n, B=B, numerator=int(total[i]), estimate=int(total[i]) / row["scale"])
        out["alt_contrasts.csv"].append(row)
    return out


def _frames(ref, fit):
    if type(ref) is not dict or ref.get("role") != "REF" or type(fit) is not dict or fit.get("role") != "FIT":
        raise D6SourceError("projection diagnostics need the sealed REF and FIT frames")


def projection(ref, fit, delta):
    """Monitor image of REF translations: beta, q, C_R, I_joint on E and P4, Euclidean retention and PC1 leakage."""
    _frames(ref, fit)
    if not (isinstance(delta, np.ndarray) and delta.dtype == np.float64 and delta.ndim == 2 and delta.shape[0] >= 1
            and delta.shape[1] == N_ASSETS and np.isfinite(delta).all()):
        raise ValueError("translations must be a finite float64 (B, N) array")
    W, V = fit["W"], fit["V"]
    beta, C, norm2 = delta @ W, W.T @ ref["sigma"] @ W, np.einsum("bn,bn->b", delta, delta)
    if not (norm2 > 0).all():
        raise ValueError("a translation is zero")

    def joint(axes):
        b = beta[:, axes]
        return 0.5 * np.einsum("bk,kb->b", b, np.linalg.solve(C[axes, axes], b.T))

    inside = delta @ V[:, RESIDUAL]
    return {"beta": beta, "q": 0.5 * beta * beta, "C_R": C, "I_E": joint(slice(0, K)), "I_P4": joint(HEAD_SUPPORT),
            "retention": np.einsum("bk,bk->b", inside, inside) / norm2, "pc1": (delta @ V[:, 0]) ** 2 / norm2}


def head_geometry(ref, fit):
    """Seal the 16 REF HEAD sign profiles with monitor I_joint on E and P4, f_E, f_REF and the 0.8 alignment gate."""
    _frames(ref, fit)
    signs = np.array(list(itertools.product((-1.0, 1.0), repeat=4)))
    delta = pio.population_drift(ref["V"], ref["lam"], "RESIDUAL", list(ELIGIBLE), "F_HEAD_RESIDUAL", I_STAR,
                                 signs)["delta"]
    proj = projection(ref, fit, delta)
    I_E, I_P4 = proj["I_E"], proj["I_P4"]
    f_E = [float(p / e) if e > 0 else None for p, e in zip(I_P4, I_E)]
    positive = bool((I_E > 0).all())
    low = min(f_E) if positive else None
    aligned = positive and low >= HEAD_GEOMETRY_MIN
    return _seal({"schema_version": SCHEMA_VERSION, "object": "head_geometry", "ref_sha256": canonical_sha256(ref),
                  "fit_sha256": canonical_sha256(fit), "signs": signs.astype(int).tolist(),
                  "I_E": [float(v) for v in I_E], "I_P4": [float(v) for v in I_P4], "f_E": f_E,
                  "f_REF": [float(v / I_STAR) for v in I_P4], "f_E_min": low, "all_I_E_positive": positive,
                  "status": GEOMETRY_STATUS[0] if aligned else GEOMETRY_STATUS[1]})


def geometry_rows(geometry):
    """Diagnostics rows of the sealed HEAD geometry: four values per REF sign profile, then the minimum of f_E."""
    _check_sealed(geometry, "head_geometry")
    common, rows = {"source_block_id": "REF", "family": "F_HEAD_RESIDUAL"}, []
    for p in range(len(geometry["signs"])):
        for metric, unit, key in (("head_I_joint_E", "PROXY", "I_E"), ("head_I_joint_P4", "PROXY", "I_P4"),
                                  ("head_f_E", "RATIO", "f_E"), ("head_f_REF", "RATIO", "f_REF")):
            rows.append(_diag("REF_FIT", metric, unit, geometry[key][p], index=p, **common))
    return rows + [_diag("REF_FIT", "head_f_E_min", "RATIO", geometry["f_E_min"], statistic="MIN",
                         count=len(geometry["signs"]), **common)]


def projection_rows(ref, fit, block=None):
    """Diagnostics rows of C_R per PC pair without a block, else summaries of one sealed ALT family's translations."""
    _frames(ref, fit)
    if block is None:
        C = fit["W"].T @ ref["sigma"] @ fit["W"]
        return [_diag("REF_FIT", "C_R", "SCORE_SQ", C[i, j], source_block_id="REF", axis_a=i + 2, axis_b=j + 2)
                for i in range(K) for j in range(i, K)]
    _check_sealed(block, "alt_family")
    if (block["ref_sha256"], block["fit_sha256"]) != (canonical_sha256(ref), canonical_sha256(fit)):
        raise ValueError("ALT translations belong to another REF or FIT frame")
    proj = projection(ref, fit, block["delta"])
    common, rows = {"source_block_id": "ALT_BUNDLE", "family": block["family"], "count": block["n"]}, []
    summaries = {"I_joint_E_over_I_star": proj["I_E"] / I_STAR, "I_joint_P4_over_I_star": proj["I_P4"] / I_STAR,
                 "q_sum_over_I_star": proj["q"].sum(axis=1) / I_STAR,
                 "retention_euclidean": proj["retention"], "pc1_leakage": proj["pc1"]}
    for metric, values in summaries.items():
        rows += [_diag("ALT", metric, "RATIO", value, statistic=statistic, **common)
                 for statistic, value in (("MIN", values.min()), ("MEAN", values.mean()), ("MAX", values.max()))]
    for metric, unit, values in (("beta", "SCORE", proj["beta"]), ("q", "PROXY", proj["q"])):
        for statistic, summary in (("MIN", values.min(axis=0)), ("MEAN", values.mean(axis=0)),
                                   ("MAX", values.max(axis=0))):
            rows += [_diag("ALT", metric, unit, summary[k], statistic=statistic, axis_a=k + 2, **common)
                     for k in range(K)]
    return rows


def record_digest(record):
    """Return the canonical SHA-256 of a batch record and its arrays, the staging hook R6 seals and verifies."""
    if type(record) is not dict or set(record) != RECORD_KEYS:
        raise ValueError("batch record keys")
    return canonical_sha256(record)


def _selection_counters(records):
    dims = np.zeros((len(POLICIES), K + 1), dtype=np.int64)
    axes = np.zeros((len(POLICIES), K), dtype=np.int64)
    switches, days = np.zeros(len(POLICIES), dtype=np.int64), 0
    for record in records:
        words = record["mask_bits"]
        bits = ((words[..., None] >> BIT_SHIFTS) & np.uint32(1)).astype(np.int64)
        for p in range(len(POLICIES)):
            dims[p] += np.bincount(bits[:, :, p].sum(axis=-1).ravel(), minlength=K + 1)
            axes[p] += bits[:, :, p].sum(axis=(0, 1))
            switches[p] += np.count_nonzero(words[:, 1:, p] != words[:, :-1, p])
        days += words.shape[0] * HORIZON
    if dims[:, 0].any():
        raise ValueError("a mask word selects no axis")
    return {"dims": dims[:, 1:], "axes": axes, "switches": switches, "path_days": days,
            "transitions": days - days // HORIZON}


DIAG_FIELDS = ("source_block_id", "family", "policy", "stratum", "statistic", "axis_a", "axis_b", "lag", "level",
               "index", "count", "denominator")


def _diag(role, metric, unit, value=None, **fields):
    if not set(fields) <= set(DIAG_FIELDS):
        raise ValueError(f"unknown diagnostics fields {sorted(set(fields) - set(DIAG_FIELDS))}")
    row = dict.fromkeys(DIAG_FIELDS)
    row.update(fields)
    row.update(role=role, metric=metric, unit=unit, value=None if value is None else float(value))
    return row


def selection_rows(block):
    """Diagnostics rows of the exact whole-horizon mask counters of a sealed HOLD, ALT_NULL or ALT family block."""
    kind = block.get("object") if type(block) is dict else None
    _check_sealed(block, "alt_family" if kind == "alt_family" else "null_block")
    selection = block.get("selection")
    if type(selection) is not dict:
        raise ValueError("only HOLD, ALT_NULL and ALT family blocks carry mask counters")
    role = "ALT" if kind == "alt_family" else block["null_role"]
    days, transitions, rows = selection["path_days"], selection["transitions"], []
    for p, policy in enumerate(POLICIES):
        common = {"source_block_id": block["source_block_id"], "family": block.get("family"), "policy": policy}
        for d in range(K):
            count = int(selection["dims"][p, d])
            rows.append(_diag(role, "selection_dimension", "PATH_DAYS", count / days, index=d + 1, count=count,
                              denominator=days, **common))
        for k in range(K):
            count = int(selection["axes"][p, k])
            rows.append(_diag(role, "selection_axis", "PATH_DAYS", count / days, axis_a=k + 2, count=count,
                              denominator=days, **common))
        count = int(selection["switches"][p])
        rows.append(_diag(role, "mask_switches", "TRANSITIONS", count / transitions, count=count,
                          denominator=transitions, **common))
    return rows


def series_stats(e):
    """Per-path statistics of contiguous length-H series (P, H[, K]): min, max, sum, squares, then lagged sums."""
    if not (isinstance(e, np.ndarray) and e.dtype == np.float64 and e.ndim in (2, 3) and e.shape[1] == HORIZON):
        raise ValueError("series must be float64 (paths, H[, axes]) arrays of contiguous days")
    parts = [e.min(axis=1), e.max(axis=1), e.sum(axis=1), (e * e).sum(axis=1)]
    for lag in ACF_LAGS:
        parts += [(e[:, :-lag] * e[:, lag:]).sum(axis=1), e[:, :-lag].sum(axis=1), e[:, lag:].sum(axis=1)]
    return np.stack(parts, axis=-1)


def pooled_acf(stats):
    """ACF at lags 1, 5 and 20 pooled over whole paths without crossing path ends; NaN where all values are equal."""
    paths = stats.shape[0]
    if not paths:
        raise ValueError("a pooled ACF needs at least one path")
    lo, hi, total = stats[..., 0].min(axis=0), stats[..., 1].max(axis=0), stats[..., 2:].sum(axis=0)
    mean = total[..., 0] / (paths * HORIZON)
    var = total[..., 1] / (paths * HORIZON) - mean * mean
    acf = []
    for i, lag in enumerate(ACF_LAGS):
        cross, head, tail = total[..., 2 + 3 * i], total[..., 3 + 3 * i], total[..., 4 + 3 * i]
        cov = (cross - mean * (head + tail)) / (paths * (HORIZON - lag)) + mean * mean
        varying = (hi > lo) & (var > 0)
        acf.append(np.where(varying, cov / np.where(varying, var, 1.0), np.nan))
    return np.stack(acf, axis=-1)


def _tail_keep(total):
    return total - (total - 1) * ABS_LEVELS[0].numerator // ABS_LEVELS[0].denominator


def abs_tail(values, keep):
    """Return the `keep` largest values in descending order, enough for every planned |score| quantile."""
    values = np.asarray(values, dtype=np.float64).ravel()
    if values.size > keep:
        values = np.partition(values, values.size - keep)[values.size - keep:]
    return np.sort(values)[::-1].copy()


def abs_quantiles(tail, total):
    """Linear quantiles at (total-1)p of all |scores|, p = .95, .99, .999 and 1, read from their descending tail."""
    if not (_is_int(total) and total >= 1 and tail.ndim == 1 and tail.size == min(total, _tail_keep(total))):
        raise ValueError("the |score| tail does not cover the planned quantiles")
    out = []
    for level in ABS_LEVELS:
        r = (total - 1) * level
        k = math.floor(r)
        lo, hi = float(tail[total - 1 - k]), float(tail[total - 1 - min(k + 1, total - 1)])
        out.append(lo + float(r - k) * (hi - lo))
    return out


def _qhat_bias(Y):
    t = np.arange(1, HORIZON)
    m = np.minimum(WINDOW, t)
    sums = []
    for values in (Y, Y * Y):
        C = np.zeros((Y.shape[0], HORIZON + 1, K))
        np.cumsum(values, axis=1, out=C[:, 1:])
        sums.append(C[:, t] - C[:, t - m])
    w = m[None, :, None].astype(np.float64)
    return {"qhat_gap": (sums[1] / (w * w) - 1.0 / w).sum(axis=1),
            "qhat_preclip": (0.5 * ((sums[0] / w) ** 2 - 1.0 / w)).sum(axis=1)}


def background_batch(record, plan, calibration, block, provenance, fit, cfg, profile):
    """Redraw one null batch, bind it to the record lineage and return its local per-path background statistics."""
    phase = record.get("phase") if type(record) is dict else None
    if phase not in BACKGROUND_PHASES:
        raise ValueError("background diagnostics read DEV_NULL, CAL, HOLD or ALT_NULL null batches only")
    _check_inference(cfg)
    _check_record(record, plan, calibration)
    lineage, idx = record["lineage"], record["indices"]
    if type(lineage) is not dict or lineage["fit_sha256"] != canonical_sha256(fit):
        raise ValueError(f"{phase} background needs a batch drawn under this FIT frame")
    starts, signs, windows = draw_paths(block, provenance, cfg, profile, PHASES[phase][0], idx)
    noise = tuple(sha256_hex(np.ascontiguousarray(s[:, None] * x, dtype=F8).tobytes()) for s, x in zip(signs, windows))
    sign_hashes = tuple(sha256_hex(s) for s in signs)
    if (provenance["block_sha256"] != lineage["source_block_sha256"]
            or provenance["dates_sha256"] != lineage["source_dates_sha256"]
            or _seed_caps(cfg, profile)[0] != lineage["seed_prefix"]
            or noise != lineage["noise_sha256"] or sign_hashes != lineage["sign_sha256"]
            or not np.array_equal(provenance["rows"][0] + starts, lineage["start_abs"])):
        raise ValueError(f"{phase} background paths differ from the record lineage")
    Y = path_scores(windows, signs, fit)
    U, inside = signs[:, :, None] * Y, windows @ fit["V"][:, RESIDUAL]
    paths = {"score_lo": Y.min(axis=1), "score_hi": Y.max(axis=1), "score_sum": Y.sum(axis=1),
             "score_cross": np.einsum("bti,btj->bij", Y, Y)[:, TRIU[0], TRIU[1]],
             "raw": series_stats(np.einsum("btn,btn->bt", windows, windows)),
             "res": series_stats(np.einsum("btk,btk->bt", inside, inside))}
    w = int(np.searchsorted(idx, WITNESS_PATHS))
    outer = np.einsum("bti,btj->btij", Y[:w], Y[:w]) != np.einsum("bti,btj->btij", U[:w], U[:w])
    witness = {"signed": series_stats(Y[:w]), "unsigned": series_stats(U[:w]),
               "outer_mismatch": outer.sum(axis=(1, 2, 3)).astype(np.int64),
               "raw_outer_mismatch": (signs[:w] ** 2 != 1).sum(axis=1), **_qhat_bias(Y[:w])}
    keep = _tail_keep(phase_size(cfg, profile, phase) * HORIZON * K)
    return {"object": "background_batch", "phase": phase, "indices": idx, "noise_sha256": noise,
            "start_stratum": lineage["start_stratum"], "paths": paths, "witness": witness,
            "abs_tail": abs_tail(np.abs(Y), keep)}


def _finite(value):
    return float(value) if math.isfinite(value) else None


def _moment_rows(role, source, stratum, paths):
    count = int(paths["score_sum"].shape[0])
    rows = [_diag(role, "paths", "PATHS", source_block_id=source, stratum=stratum, count=count)]
    if not count:
        return rows
    days = count * HORIZON
    cross = np.zeros((K, K))
    cross[TRIU] = paths["score_cross"].sum(axis=0)
    cross = np.triu(cross) + np.triu(cross, 1).T
    mean = paths["score_sum"].sum(axis=0) / days
    cov = cross / days - np.outer(mean, mean)
    varying = paths["score_hi"].max(axis=0) > paths["score_lo"].min(axis=0)
    var = np.where(varying, np.maximum(np.diag(cov), 0.0), 0.0)
    common = {"source_block_id": source, "stratum": stratum, "count": days}
    for k in range(K):
        rows.append(_diag(role, "score_second_moment", "SCORE_SQ", cross[k, k] / days, axis_a=k + 2, **common))
        rows.append(_diag(role, "score_variance", "SCORE_SQ", var[k], axis_a=k + 2, **common))
    for i, j in zip(*np.triu_indices(K, 1)):
        value = cov[i, j] / math.sqrt(var[i] * var[j]) if var[i] > 0 and var[j] > 0 else None
        rows.append(_diag(role, "score_correlation", "RATIO", value, axis_a=int(i) + 2, axis_b=int(j) + 2, **common))
    for name, metric in (("raw", "acf_raw_energy"), ("res", "acf_residual_energy")):
        acf = pooled_acf(paths[name])
        rows += [_diag(role, metric, "RATIO", _finite(acf[i]), lag=lag, **common) for i, lag in enumerate(ACF_LAGS)]
    return rows


def _witness_rows(role, source, witness):
    count = int(witness["signed"].shape[0])
    rows = [_diag(role, "witness_paths", "PATHS", source_block_id=source, count=count)]
    if not count:
        return rows
    for name in ("unsigned", "signed"):
        acf = pooled_acf(witness[name])
        rows += [_diag(role, f"acf_score_{name}", "RATIO", _finite(acf[k, i]), source_block_id=source, axis_a=k + 2,
                       lag=lag, count=count) for k in range(K) for i, lag in enumerate(ACF_LAGS)]
    cells = count * HORIZON * K * K
    mismatch = int(witness["outer_mismatch"].sum())
    rows.append(_diag(role, "outer_product_mismatch", "CELLS", mismatch / cells, source_block_id=source,
                      count=mismatch, denominator=cells))
    raw_mismatch = int(witness["raw_outer_mismatch"].sum())
    rows.append(_diag(role, "raw_outer_product_mismatch", "DAYS", raw_mismatch / (count * HORIZON),
                      source_block_id=source, count=raw_mismatch, denominator=count * HORIZON))
    days = count * (HORIZON - 1)
    for name, metric in (("qhat_gap", "qhat_variance_gap_mean"), ("qhat_preclip", "qhat_preclip_mean")):
        sums = witness[name].sum(axis=0)
        rows += [_diag(role, metric, "PROXY", sums[k] / days, source_block_id=source, statistic="MEAN",
                       axis_a=k + 2, denominator=days) for k in range(K)]
    return rows


def background_summary(batches, cfg, profile, phase):
    """Merge the ordered background batches of one complete null cohort into block and start-stratum rows."""
    if phase not in BACKGROUND_PHASES or type(batches) not in (list, tuple) or not batches:
        raise ValueError("background summaries need a nonempty ordered batch sequence of one null phase")
    n, count = phase_size(cfg, profile, phase), 0
    for batch in batches:
        if (type(batch) is not dict or batch.get("object") != "background_batch" or batch.get("phase") != phase
                or batch["indices"] != tuple(range(count, count + len(batch["indices"])))):
            raise ValueError(f"{phase} background batches are not complete, ordered and unrepeated")
        count += len(batch["indices"])
    if count != n:
        raise ValueError(f"{phase} background holds {count} paths instead of the planned {n}")
    paths = {key: np.concatenate([batch["paths"][key] for batch in batches]) for key in batches[0]["paths"]}
    witness = {key: np.concatenate([batch["witness"][key] for batch in batches]) for key in batches[0]["witness"]}
    if witness["signed"].shape[0] != min(n, WITNESS_PATHS):
        raise ValueError(f"{phase} background witnesses are not its first {WITNESS_PATHS} paths")
    strata, total = np.concatenate([batch["start_stratum"] for batch in batches]), n * HORIZON * K
    source, rows = PHASES[phase][0], []
    for stratum in (None, *range(STRATA)):
        chosen = slice(None) if stratum is None else strata == stratum
        rows += _moment_rows(phase, source, stratum, {key: value[chosen] for key, value in paths.items()})
    tail = abs_tail(np.concatenate([batch["abs_tail"] for batch in batches]), _tail_keep(total))
    rows += [_diag(phase, "abs_score_quantile", "SCORE", value, source_block_id=source, level=float(level), count=total)
             for level, value in zip(ABS_LEVELS, abs_quantiles(tail, total))]
    return rows + _witness_rows(phase, source, witness)


def _calibration_row(calibration, row, s2, prior, alias_of):
    return {"source_block_id": calibration["source_block_id"], "kind": calibration["object"].upper(),
            "reading": calibration["reading"], "prior": prior, "policy": row["policy"], "cell_id": row["cell_id"],
            "alias_of": alias_of, "calibration_id": row["calibration_id"], "s2": s2,
            **{key: row[key] for key in ("n", "r", "b", "h", "exceedances", "rule")}}


def calibration_rows(dev_thresholds, plan, cal):
    """Rows of calibration.csv: the DEV_NULL candidate cells, the effective CAL cells, then the CAL alias rows."""
    rows = []
    for kind, source, calibration in (("dev_thresholds", dev_plan(), dev_thresholds), ("cal_thresholds", plan, cal)):
        _check_calibration(calibration, source, kind)
        rows += [_calibration_row(calibration, row, cell["s2"], cell["prior"], None)
                 for row, cell in zip(calibration["calibrations"], source["cells"])]
    for alias in plan["aliases"]:
        row = cell_calibration(cal, plan, alias["prior"], alias["policy"])
        rows.append(_calibration_row(cal, row, plan["priors"][alias["alias_of"]], alias["prior"], alias["alias_of"]))
    return rows


def dev_summary_rows(dev, thresholds):
    """Rows of dev_summary.csv: per candidate multiplier, its 12 family-policy delay sums, thresholds and choice."""
    _check_sealed(dev, "dev_choice")
    _check_calibration(thresholds, dev_plan(), "dev_thresholds")
    if dev.get("thresholds_sha256") != thresholds["sha256"]:
        raise ValueError("the DEV choice was not made on these DEV_NULL thresholds")
    cals = {(row["prior"], row["policy"]): row for row in thresholds["calibrations"]}
    return [{"multiplier": cand["multiplier"], "prior": cand["prior"], "s2": cand["s2"], "family": family,
             "policy": policy, "contribution": contribution, "numerator": cand["numerator"], "j_dev": cand["J"],
             "h": cals[cand["prior"], policy]["h"], "calibration_id": cals[cand["prior"], policy]["calibration_id"],
             "chosen": cand["multiplier"] == dev["multiplier"], "alias": dev["alias"], "n_null": dev["n_null"],
             "n_alt": dev["n_alt"], "tie_rule": dev["tie_rule"]}
            for cand in dev["candidates"] for family, policy, contribution in cand["contributions"]]


def inference_tables(*, dev_thresholds, dev, plan, cal, null_blocks, alt_blocks, ref, fit, cfg, profile,
                     background=()):
    """Compose the ordered rows of every FAIR table from sealed phase artifacts; R6 renders, hashes and publishes."""
    _check_sealed(dev, "dev_choice")
    _check_plan(plan)
    if (type(dev_thresholds) is not dict or plan.get("upstream_sha256") != dev["sha256"]
            or dev.get("thresholds_sha256") != dev_thresholds.get("sha256")):
        raise ValueError("the effective plan, DEV choice and DEV thresholds are not one lineage")
    if (type(null_blocks) is not tuple or len(null_blocks) != 3
            or tuple(block.get("null_role") for block in null_blocks) != ("CAL", *NULL_PHASES)):
        raise ValueError("null blocks must be the CAL, HOLD and ALT_NULL blocks in this order")
    if type(alt_blocks) is not dict or tuple(alt_blocks) != tuple(FAMILY_CODES):
        raise ValueError(f"ALT blocks must map exactly {tuple(FAMILY_CODES)} in order")
    checks = [row for block in null_blocks for row in null_checks(block, plan, cal)]
    pairs, statuses = fpr_pairs(*null_blocks[1:], plan, cal, cfg), null_statuses(checks)
    geometry = head_geometry(ref, fit)
    tables = {"calibration.csv": calibration_rows(dev_thresholds, plan, cal),
              "dev_summary.csv": dev_summary_rows(dev, dev_thresholds), "null_checks.csv": checks,
              "null_pairs.csv": pairs, "alt_metrics.csv": [], "alt_contrasts.csv": [], "detection_curves.csv": [],
              "diagnostics.csv": projection_rows(ref, fit) + geometry_rows(geometry)}
    for family, block in alt_blocks.items():
        if type(block) is not dict or block.get("family") != family or block.get("calibration_sha256") != cal["sha256"]:
            raise ValueError(f"the {family} slot holds another ALT family or calibration")
        out = alt_inference(block, plan, cfg, profile, pairs, statuses, geometry if family == "F_HEAD_RESIDUAL" else None)
        for name, rows in out.items():
            tables[name] += rows
        tables["diagnostics.csv"] += projection_rows(ref, fit, block) + selection_rows(block)
    for block in null_blocks[1:]:
        tables["diagnostics.csv"] += selection_rows(block)
    for rows in background:
        tables["diagnostics.csv"] += list(rows)
    return tables


def _schema(columns):
    out = []
    for item in ("schema_version:str design_id:hex realization_id:hex " + columns).split():
        name, kind = item.rstrip("?").split(":")
        out.append((name, kind, item.endswith("?")))
    return tuple(out)


TABLES = {
    "calibration.csv": _schema(
        "source_block_id:str kind:str reading:str prior:str policy:str cell_id:hex alias_of:str? calibration_id:hex "
        "s2:float n:int r:int b:float h:float exceedances:int rule:str"),
    "dev_summary.csv": _schema(
        "multiplier:int prior:str s2:float family:str policy:str contribution:int numerator:int j_dev:float h:float "
        "calibration_id:hex chosen:bool alias:bool n_null:int n_alt:int tie_rule:str"),
    "null_checks.csv": _schema(
        "null_role:str source_block_id:str reading:str prior:str policy:str cell_id:hex alias_of:str? "
        "calibration_id:hex scope:str stratum:int? start_row_first:int start_row_last:int start_levels:int n:int k:int "
        "fpr:float? cp_lower:float? cp_upper:float? cp_tail:float? null_limit:float? status:str?"),
    "null_pairs.csv": _schema(
        "null_role:str source_block_id:str pair:str secondary:bool prior_a:str policy_a:str cell_id_a:hex prior_b:str "
        "policy_b:str cell_id_b:hex n:int b:int c:int delta:float structural_zero:bool tango_lo_0_025:float "
        "tango_hi_0_025:float tango_lo_0_05:float tango_hi_0_05:float tango_lo_0_05_3:float tango_hi_0_05_3:float "
        "tost_90:bool parity_0_05_3:bool"),
    "alt_metrics.csv": _schema(
        "family:str prior:str policy:str cell_id:hex alias_of:str? n:int B:int hits:int hits_at_horizon:int "
        "censored:int detected_fraction:float censored_fraction:float restricted_time_sum:int rmst:float "
        "rmst_lo:float rmst_hi:float median_given_detection:float?"),
    "alt_contrasts.csv": _schema(
        "family:str kind:str contrast:str prior_a:str? policy_a:str? cell_id_a:hex? prior_b:str? policy_b:str? "
        "cell_id_b:hex? n:int B:int numerator:int scale:int estimate:float ci_lo:float? ci_hi:float? upper:float? "
        "upper_tail:str? structural_zero:bool priority:bool fpr_reading:str fpr_reason:str? inconclusive_cells:str? "
        "geometry_status:str? prefix_upper:float? prefix_status:str?"),
    "detection_curves.csv": _schema(
        "family:str kind:str prior_a:str policy_a:str prior_b:str? policy_b:str? day:int count:int n:int value:float"),
    "diagnostics.csv": _schema(
        "role:str source_block_id:str? family:str? policy:str? stratum:int? metric:str statistic:str? axis_a:int? "
        "axis_b:int? lag:int? level:float? index:int? unit:str value:float? count:int? denominator:int?"),
}
_DTYPES = {"str": object, "hex": object, "int": "int64", "float": "float64", "bool": "bool"}
FAIR_MAX_BYTES = 52_428_800
_LABEL, _INT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:|+-]{0,511}"), re.compile(r"-?(0|[1-9][0-9]*)")


def _table(name):
    if type(name) is not str or name not in TABLES:
        raise ValueError(f"unknown FAIR table {name!r}")
    return TABLES[name]


def _fair_value(value, kind, optional, where):
    if value is None:
        if optional:
            return None
        raise ValueError(f"{where} is a required closed column")
    if kind == "hex" and _is_hex(value):
        return value
    if kind == "str" and type(value) is str and value.casefold() not in ("na", "nan") and _LABEL.fullmatch(value):
        return value
    if kind == "int" and isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)):
        return int(value)
    if kind == "float" and isinstance(value, (float, np.floating)) and math.isfinite(value):
        return float(value)
    if kind == "bool" and isinstance(value, (bool, np.bool_)):
        return bool(value)
    raise ValueError(f"{where} holds a value outside its closed {kind} type")


def fair_bytes(name, rows, *, design_id, realization_id):
    """Render one closed FAIR table through save_fair_csv into deterministic ASCII bytes, in the given row order."""
    schema = _table(name)
    if not (_is_hex(design_id) and _is_hex(realization_id)):
        raise ValueError("FAIR exports bind hex design and realization IDs")
    lineage = {"schema_version": SCHEMA_VERSION, "design_id": design_id, "realization_id": realization_id}
    body, data = {column for column, _, _ in schema} - set(lineage), {column: [] for column, _, _ in schema}
    for row in rows:
        if type(row) is not dict or set(row) != body:
            raise ValueError(f"{name} row columns differ from its closed schema")
        for column, kind, optional in schema:
            value = lineage[column] if column in lineage else row[column]
            value = _fair_value(value, kind, optional, f"{name}.{column}")
            if optional:
                value = "NA" if value is None else ("%.17g" % value if kind == "float" else str(value))
            data[column].append(value)
    frame = pd.DataFrame({column: pd.Series(data[column], dtype=object if optional else _DTYPES[kind])
                          for column, kind, optional in schema})
    buffer = io.StringIO()
    pipelines.save_fair_csv(frame, buffer)
    result = buffer.getvalue().encode("ascii")
    if len(result) >= FAIR_MAX_BYTES:
        raise ValueError("FAIR table exceeds the exclusive file size limit")
    return result


def _parsed(value, kind, optional, where):
    if isinstance(value, float) and math.isnan(value):
        if optional:
            return None
        raise ValueError(f"{where} is missing outside an optional closed column")
    if kind == "float" and isinstance(value, (float, np.floating)):
        return _fair_value(float(value), kind, optional, where)
    if type(value) is str:
        if kind == "int" and _INT.fullmatch(value):
            return int(value)
        if kind == "bool" and value in ("True", "False"):
            return value == "True"
        if kind in ("str", "hex"):
            return _fair_value(value, kind, optional, where)
    raise ValueError(f"{where} cannot be parsed as a closed {kind} value")


def read_fair(name, data):
    """Parse bounded FAIR CSV bytes with round-trip floats and typed optional fields."""
    schema = _table(name)
    if type(data) is not bytes or len(data) >= FAIR_MAX_BYTES:
        raise ValueError("FAIR tables are parsed from bytes below the exclusive file size limit")
    expected = tuple(column for column, _, _ in schema)
    reader = csv.reader(io.StringIO(data.decode("ascii")), strict=True)
    try:
        if tuple(next(reader, ())) != expected:
            raise ValueError(f"{name} columns differ from its closed schema")
        for row in reader:
            if len(row) != len(expected):
                raise ValueError(f"{name} row width differs from its closed schema")
            if any(token.casefold() in ("nan", "+nan", "-nan", "<na>") for token in row):
                raise ValueError(f"{name} optional missing values require NA or an empty field")
    except csv.Error as exc:
        raise ValueError(f"{name} violates CSV syntax") from exc
    frame = pd.read_csv(io.BytesIO(data), dtype={c: "float64" if k == "float" else str for c, k, _ in schema},
                        keep_default_na=False, na_values={c: ["NA", ""] for c, _, optional in schema if optional},
                        float_precision="round_trip")
    if tuple(frame.columns) != expected:
        raise ValueError(f"{name} columns differ from its closed schema")
    return [{column: _parsed(record[column], kind, optional, f"{name}.{column}") for column, kind, optional in schema}
            for record in frame.to_dict("records")]


def export_manifest(tables):
    """Seal the deterministic scientific manifest of rendered FAIR tables; runtime telemetry stays outside it."""
    if type(tables) is not dict or set(tables) != set(TABLES):
        raise ValueError(f"the FAIR export needs exactly {tuple(TABLES)}")
    entries, identities = [], set()
    for name, schema in TABLES.items():
        rows = read_fair(name, tables[name])
        identities.update((row["schema_version"], row["design_id"], row["realization_id"]) for row in rows)
        entries.append({"name": name, "sha256": sha256_hex(tables[name]), "bytes": len(tables[name]),
                        "rows": len(rows), "columns": [column for column, _, _ in schema]})
    if len(identities) != 1:
        raise ValueError("FAIR tables must bind one schema, design and realization")
    schema_version, design_id, realization_id = identities.pop()
    if schema_version != SCHEMA_VERSION:
        raise ValueError("FAIR table schema does not match D6")
    return _seal({"schema_version": SCHEMA_VERSION, "object": "fair_manifest", "design_id": design_id,
                  "realization_id": realization_id, "tables": entries})


REPO = Path(__file__).resolve().parents[1]
BASE_GIT = "519eaf5f3e229e0ca02e951955e58c804571f10d"
SIGNED_CONFIG_SHA256 = "425fbd19a8e9893dd97737acbf29f17bb662206116214343afc583dbccaea101"
DESIGN_SCHEMA = SCHEMA_VERSION
FREEZE_SCHEMA = "pca_info_online/d6/source-freeze/1"
AUTHORITY_SCHEMA = "pca_info_online/d6/authority/1"
STREAM = "32-d6"
D3_PANEL, SYNTHETIC_PANEL = "D3_239", "SYNTHETIC_FIXTURE"
D3_SCOPE = "HASH_ONLY_SEVEN_PRE2020_D3_239_BLOCKS_AFTER_READER_FIXTURE"
FIXTURE_SCOPE = "SYNTHETIC_QUALIFICATION_FIXTURE"
CANONICAL_BYTES = "<f8 C-order"
QUALIFICATION_PURPOSE = "RUNTIME_GO_QUALIFICATION_ONLY"
FIXTURE_RECIPE = "pca_info_online/d6/synthetic-fixture/1"
FIXTURE_RETURNS = "GAUSSIAN_DIAGONAL_GEOMETRIC_VOL"
FIXTURE_CAPSULE = "source_freeze.json"
STAGES = ("SETUP", "DEV", "CAL", "HOLD", "ALT_NULL", "ALT", "FINAL")
EXECUTION_SCOPES = {"RUNTIME_GO": "SYNTHETIC_QUALIFICATION", "D6_RUN_GO": "D6_CAMPAIGN"}
REAL_PROFILES = ("D6_PRIMARY_DESCRIPTIVE", "D6_REDUCED_DESCRIPTIVE")
SIZE_KEYS = frozenset(size for _, size, _, _, _ in PHASES.values())
FILE_MAX = FAIR_MAX_BYTES
PARTITION_ROWS_MAX = 1000
CELLS_MAX = len(DEV_MULTIPLIERS) * len(POLICIES)
NPY_HEADER_MAX, NPZ_MEMBERS_MAX, NPZ_MEMBER_OVERHEAD, NPZ_ARCHIVE_OVERHEAD = 1024, 16, 2048, 64
NPZ_EPOCH = (1980, 1, 1, 0, 0, 0)
AUTHORITY_MAX_BYTES = 1 << 16
THREAD_KEYS = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")
ENV_KEYS = frozenset((*THREAD_KEYS, "MKL_CBWR", "PYTHONHASHSEED", "MPLBACKEND"))
CODE_DEPENDENCIES = (
    "experiments/pca_info_online_d6.py", "experiments/pca_info_online.py", "experiments/pca_drift_benchmark.py",
    "jepadrift/__init__.py", "jepadrift/pipelines.py", "jepadrift/data_loader/__init__.py",
    "jepadrift/data_loader/sp500.py", "jepadrift/stats/__init__.py", "jepadrift/stats/covariance.py",
    "tools/ops/stream32_d6_runtime.py", "tools/ops/run_stream32_d6.sh")
AUDITOR_REL = "tools/ops/audit_stream32_d6.py"
AUDITOR = REPO / AUDITOR_REL
_CONFIG_KEYS = ("schema_version", "status", "authorization", "design_id", "base_git", "scope", "monitor", "drift",
                "profiles", "seed", "inference", "diagnostics", "runtime")
D3_CONFIG_KEYS = frozenset((*_CONFIG_KEYS, "source"))
QUAL_CONFIG_KEYS = frozenset((*_CONFIG_KEYS, "qualification"))
RUNTIME_KEYS = frozenset((
    "jobs", "cpu_seconds_total", "systemd_wall_seconds", "application_wall_seconds", "stop_grace_seconds",
    "invocation_cpu_reserve_seconds", "qualification_margin_factor", "memory_max_bytes",
    "qualification_memory_headroom_min_fraction", "staging_free_min_bytes", "max_file_bytes_exclusive",
    "partition_rows_max", "scan_batch_rows_max", "environment"))
REAL_PROFILE_KEYS = frozenset(("seed_variant", "seed_plan_sha256", "sizes"))
QUAL_PROFILE_KEYS = REAL_PROFILE_KEYS | {"last_phase"}
QUALIFICATION_KEYS = frozenset(("panel", "purpose", "fixture"))
FIXTURE_KEYS = frozenset(("recipe", "rows", "calendar_anchors", "assets_prefix", "returns", "vol_first", "vol_last",
                          "entropy"))
D3_FREEZE_KEYS = frozenset(("schema_version", "base_git", "scope", "canonical_bytes", "config_sha256",
                            "technical_go_sha256", "reader_fixture_log_sha256", "reader_source_sha256",
                            "input_block_sha256", "source"))
FIXTURE_FREEZE_KEYS = frozenset(("schema_version", "panel", "base_git", "scope", "canonical_bytes",
                                 "fixture_recipe_sha256", "input_block_sha256", "source"))
SIGNED_SOURCE_KEYS = ("calendar_sha256", "assets_order_sha256", "splits_sha256")
MANIFEST_SOURCE_KEYS = ("manifest_sha256", "calendar_manifest_sha256", "returns_manifest_sha256")
D3_SOURCE_KEYS = frozenset((*SIGNED_SOURCE_KEYS, *MANIFEST_SOURCE_KEYS))
FIXTURE_SOURCE_KEYS = D3_SOURCE_KEYS | {"dates_sha256"}
DESCRIPTOR_KEYS = frozenset(("schema_version", "profile", "base_git", "source_hashes", "environment", "calendar_sha256",
                             "assets_sha256", "splits_sha256", "input_block_sha256", "seed_plan_sha256", "science",
                             "envelope"))
AUTHORITY_KEYS = frozenset(("schema_version", "stage", "decision", "state", "stream", "worktree", "base_git", "scope",
                            "profile", "design_id", "envelope_sha256", "input_sha256", "seed_plan_sha256", "phases",
                            "resume", "token", "researcher_signature", "signed_at_utc"))
SCIENCE_SECTIONS = ("scope", "monitor", "drift", "seed", "inference", "diagnostics")
_QUAL_PROFILE = re.compile(r"qual-[a-z0-9]+(?:-[a-z0-9]+)*")
_NPZ_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
_SIGNED_AT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?Z")
_SIGNATURE = re.compile(r"[!-~](?:[ -~]{0,254}[!-~])?")
_ASSET_PREFIX = re.compile(r"[A-Z]{1,8}")
JOURNAL_KINDS = ("partition", "phase")
JOURNAL_KEYS = frozenset(("schema_version", "object", "design_id", "index", "previous_sha256", "stage", "kind",
                          "files", "authority_sha256"))
MARKER_KEYS = frozenset(("stage", "kind", "files"))
FILE_DIGEST_KEYS = frozenset(("sha256", "bytes"))
RESUME_KEYS = frozenset(("journal_sha256", "journal_entries"))
JOURNAL_ENTRIES_MAX = 1_000_000
JOURNAL_MAX_BYTES = AUTHORITY_MAX_BYTES
STAGE_PARTITIONS = {"SETUP": FRAME_ROLES, "DEV": ("DEV_NULL", "DEV_ALT"), "CAL": ("CAL",), "HOLD": ("HOLD",),
                    "ALT_NULL": ("ALT_NULL",), "ALT": ("ALT",), "FINAL": ()}
PHASE_FILE = "PHASE.json"
DERIVED_FILE = "DERIVED.json"
DERIVED_STAGES = frozenset(("DEV", "CAL"))
PARTITION_EXTS = ("json", "npz")
PRE_ALT_DIR = "PRE_ALT"
PRE_ALT_REQUEST = "request.json"
PRE_ALT_OBJECT = "pre_alt_request"
PRE_ALT_STAGES = STAGES[:5]
PRE_ALT_REQUEST_KEYS = frozenset(("schema_version", "object", "design_id", "profile", "phases", "journal_sha256",
                                  "journal_entries", "alt_null_prefix_sha256", "n_alt"))
PRE_ALT_MAX_BYTES = 1 << 12
PRE_ALT_SEAL = "seal.json"
PRE_ALT_NAMES = frozenset((PRE_ALT_REQUEST, PRE_ALT_SEAL))
PRE_ALT_SEAL_OBJECT = "pre_alt_seal"
PRE_ALT_VERDICT = "PASS"
PRE_ALT_SEAL_KEYS = frozenset(("schema_version", "object", "design_id", "request_sha256", "phases", "journal_sha256",
                               "alt_null_prefix_sha256", "verdict", "auditor_sha256", "checks"))
PRE_ALT_CHECKS = ("CALENDAR_RECONSTRUCTED", "SEED_DOMAINS_RECONSTRUCTED", "FITS_RECONSTRUCTED", "NOISE_RECONSTRUCTED",
                  "DEV_AND_ALIASES_INDEPENDENT", "CAL_GLOBAL", "NULLS_AND_PAIRINGS", "NULL_STATUSES",
                  "RESOURCE_LIMITS", "UPSTREAM_INVENTORY")
ALT_NULL_PARTITION_KEYS = ("name", "first", "count", "npz_sha256", "json_sha256")
CANDIDATE_DIR, CANDIDATE_FILE = "candidate", "candidate.json"
CANDIDATE_NAMES = frozenset((CANDIDATE_DIR, CANDIDATE_FILE))
MANIFEST_FILE, REALIZATION_FILE = "manifest.json", "realization.json"
CANDIDATE_FILES = (*TABLES, MANIFEST_FILE, REALIZATION_FILE)
CANDIDATE_OBJECT, REALIZATION_OBJECT = "fair_candidate", "realization"
CANDIDATE_KEYS = frozenset(("schema_version", "object", "design_id", "realization_id", "manifest_sha256", "files"))
CANDIDATE_MAX_BYTES = 1 << 12
ALT_AUDIT_OBJECT, ALT_AUDIT_VERDICT, ALT_AUDIT_MAX_BYTES = "alt_audit_receipt", PRE_ALT_VERDICT, 1 << 12
ALT_AUDIT_KEYS = frozenset(("schema_version", "object", "design_id", "realization_id", "candidate_sha256",
                            "pre_alt_seal_sha256", "manifest_sha256", "files", "verdict", "auditor_sha256", "checks"))
ALT_CHECKS = ("PRE_ALT_SEAL_REVALIDATED", "ALT_REPLAYED", "PREFIX_IDENTITY", "GEOMETRY", "CENSORING", "CONTRASTS",
              "BOOTSTRAP", "DIAGNOSTICS", "CSV_ROUND_TRIP", "PUBLIC_PAYLOADS_CLOSED", "FILE_HASHES",
              "REALIZATION_RECONSTRUCTED")
PUBLICATION_FILE, PUBLICATION_OBJECT, PUBLICATION_MAX_BYTES = "publication.json", "publication_intent", 1 << 13
PUBLICATION_KEYS = frozenset(("schema_version", "object", "design_id", "destination", "results_root",
                              "candidate_sha256", "audit_sha256", "audit", "authority_sha256", "token"))
FINAL_PRIVATE_NAMES = CANDIDATE_NAMES | {PUBLICATION_FILE}
FINAL_MOVED_NAMES = frozenset((CANDIDATE_FILE, PUBLICATION_FILE))
FINAL_FILE, FINAL_OBJECT, FINAL_MAX_BYTES = "FINAL.json", "final_record", CANDIDATE_MAX_BYTES
PUBLISHED_PREFIX, RENAME_NOREPLACE = "d6-", 1
PHASE_RECORD_KEYS = frozenset(("schema_version", "design_id", "phase", "upstream_sha256", "partitions",
                               "derived_sha256"))
PARTITION_RECORD_KEYS = frozenset(("name", "phase", "family", "first", "count", "npz_sha256", "json_sha256"))
FAIR_LINEAGE = ("schema_version", "design_id", "realization_id")
_PARTITION_STEM = re.compile(r"([A-Z][A-Z_]*)-([0-4])-([0-9]{5})-([0-9]{4})")
_DIR_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY | os.O_CLOEXEC


class D6StagingError(ValueError):
    """Fail-closed refusal of a D6 design identity, authority, synthetic fixture, staged partition or journal."""


@dataclasses.dataclass(frozen=True)
class Authority:
    """A verified signed GO with canonical descriptor bytes; resume is the RESUME_GO journal head, None when fresh."""
    stage: str
    scope: str
    profile: str
    design_id: str
    phases: tuple[str, ...]
    token: str
    go_sha256: str
    envelope_sha256: str
    input_sha256: str
    seed_plan_sha256: str
    base_git: str
    worktree: str
    signed_at_utc: str
    descriptor: bytes = dataclasses.field(repr=False)
    resume: tuple[str, int] | None = None


class _StrictLoader(yaml.SafeLoader):
    """Safe YAML loader that refuses duplicate mapping keys."""


def _unique_mapping(loader, node):
    loader.flatten_mapping(node)
    mapping = {}
    for key, value in loader.construct_pairs(node, deep=True):
        try:
            duplicate = key in mapping
        except TypeError:
            raise D6StagingError("config: unhashable YAML key") from None
        if duplicate:
            raise D6StagingError(f"config: duplicate YAML key {key!r}")
        mapping[key] = value
    return mapping


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def _closed(obj, keys, what):
    if type(obj) is not dict or set(obj) != set(keys):
        raise D6StagingError(f"{what}: unexpected keys")
    return obj


def _staged(what, function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except D6StagingError:
        raise
    except ValueError as exc:
        raise D6StagingError(f"{what}: {exc}") from exc


def _unique_pairs(pairs):
    body = {}
    for key, value in pairs:
        if key in body:
            raise D6StagingError(f"duplicate JSON key {key!r}")
        body[key] = value
    return body


def _no_constant(name):
    raise D6StagingError(f"non-finite JSON constant {name}")


def _json_object(data, what, limit):
    if type(data) is not bytes or not data or len(data) > limit:
        raise D6StagingError(f"{what}: JSON bytes type or size")
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError as exc:
        raise D6StagingError(f"{what}: JSON must be ASCII") from exc
    try:
        body = json.loads(text, object_pairs_hook=_unique_pairs, parse_constant=_no_constant)
    except D6StagingError as exc:
        raise D6StagingError(f"{what}: {exc}") from exc
    except (ValueError, RecursionError) as exc:
        raise D6StagingError(f"{what}: invalid JSON ({exc})") from exc
    if type(body) is not dict:
        raise D6StagingError(f"{what}: JSON object required")
    return body


def _config(data):
    if type(data) is not bytes or not data or len(data) > METADATA_MAX_BYTES:
        raise D6StagingError("config: YAML bytes type or size")
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError as exc:
        raise D6StagingError("config: YAML must be ASCII") from exc
    try:
        cfg = yaml.load(text, Loader=_StrictLoader)
    except (yaml.YAMLError, RecursionError) as exc:
        raise D6StagingError(f"config: unparsable YAML ({exc})") from exc
    if type(cfg) is not dict:
        raise D6StagingError("config: YAML mapping required")
    return cfg


def _os_reason(exc):
    return "symlink or non-directory path refused" if exc.errno in (errno.ELOOP, errno.ENOTDIR) else exc.strerror


def _open_dir(path, what):
    if not isinstance(path, (str, os.PathLike)):
        raise D6StagingError(f"{what}: explicit path required")
    target = Path(path).absolute()
    if ".." in target.parts:
        raise D6StagingError(f"{what}: noncanonical path")
    directory = os.open(target.anchor, _DIR_FLAGS)
    try:
        for name in target.parts[1:]:
            opened = os.open(name, _DIR_FLAGS, dir_fd=directory)
            os.close(directory)
            directory = opened
    except OSError as exc:
        os.close(directory)
        raise D6StagingError(f"{what}: {_os_reason(exc)}") from exc
    return directory


def _dir_at(directory, name, what):
    try:
        fd = os.open(name, _DIR_FLAGS, dir_fd=directory)
    except OSError as exc:
        raise D6StagingError(f"{what}: {_os_reason(exc)}") from exc
    if os.fstat(fd).st_dev != os.fstat(directory).st_dev:
        os.close(fd)
        raise D6StagingError(f"{what}: staging must stay on one filesystem")
    return fd


def _read_at(directory, name, what, limit, *, single_link=False):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory)
    except OSError as exc:
        raise D6StagingError(f"{what}: {_os_reason(exc)}") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size >= limit:
            raise D6StagingError(f"{what}: regular file type or size")
        if single_link and st.st_nlink != 1:
            raise D6StagingError(f"{what}: exactly one filesystem link is required")
        data = os.pread(fd, st.st_size + 1, 0)
        if len(data) != st.st_size or _identity(os.fstat(fd)) != _identity(st):
            raise D6StagingError(f"{what}: changed while reading")
        return data
    finally:
        os.close(fd)


def _read_regular(path, what, limit):
    target = Path(path).absolute()
    if not target.name or ".." in target.parts:
        raise D6StagingError(f"{what}: noncanonical file path")
    directory = _open_dir(target.parent, what)
    try:
        return _read_at(directory, target.name, what, limit)
    finally:
        os.close(directory)


def _code_hashes():
    hashes = {}
    for rel in CODE_DEPENDENCIES:
        hashes[rel] = sha256_hex(_read_regular(REPO / rel, rel, METADATA_MAX_BYTES))
    auditor = Path(AUDITOR)
    if not os.path.lexists(auditor):
        if auditor == REPO / AUDITOR_REL:
            return hashes
        raise D6StagingError(f"{AUDITOR_REL}: the independent auditor to pin is missing at {auditor}")
    digest = sha256_hex(_read_regular(auditor, AUDITOR_REL, METADATA_MAX_BYTES))
    if digest in hashes.values():
        raise D6StagingError(f"{AUDITOR_REL}: the pinned auditor must be independent of the producer code")
    hashes[AUDITOR_REL] = digest
    return hashes


def _environment(variables):
    return {"variables": dict(variables), "python": "%d.%d.%d" % sys.version_info[:3], "numpy": np.__version__,
            "pandas": pd.__version__, "pyyaml": yaml.__version__, "scipy": pio.scipy.__version__,
            "statsmodels": pio.statsmodels.__version__}


def _envelope(runtime):
    _closed(runtime, RUNTIME_KEYS, "runtime")
    env, rows = runtime["environment"], runtime["partition_rows_max"]
    variables = {**dict.fromkeys(THREAD_KEYS, "1"), "MKL_CBWR": "COMPATIBLE", "PYTHONHASHSEED": "42", "MPLBACKEND": "Agg"}
    if type(env) is not dict or env != variables:
        raise D6StagingError("runtime.environment must pin the closed single-thread variables")
    fixed = {"jobs": 1, "cpu_seconds_total": 21600, "systemd_wall_seconds": 2700, "application_wall_seconds": 2000,
             "stop_grace_seconds": 20, "invocation_cpu_reserve_seconds": 2722, "qualification_margin_factor": 1.30,
             "memory_max_bytes": 8589934592, "qualification_memory_headroom_min_fraction": 0.20,
             "staging_free_min_bytes": 2147483648, "max_file_bytes_exclusive": FILE_MAX,
             "scan_batch_rows_max": SCAN_BATCH_MAX}
    if (not all(type(runtime[key]) is type(value) and runtime[key] == value for key, value in fixed.items())
            or not (_is_int(rows) and 1 <= rows <= PARTITION_ROWS_MAX)):
        raise D6StagingError("runtime envelope differs from the signed bounds")
    return {key: value for key, value in runtime.items() if key != "environment"}, dict(env)


def _check_config(cfg):
    synthetic = "qualification" in cfg
    _closed(cfg, QUAL_CONFIG_KEYS if synthetic else D3_CONFIG_KEYS, "config")
    if cfg["schema_version"] != SCHEMA_VERSION:
        raise D6StagingError("config schema_version")
    if cfg["authorization"] is not None or cfg["design_id"] is not None:
        raise D6StagingError("config authorization and design_id stay null; authority lives in a separate signed GO")
    if cfg["base_git"] != BASE_GIT:
        raise D6StagingError("config base_git differs from the signed base")
    spec = None if synthetic else _staged("config", validate_spec, cfg)
    _staged("config", _check_science, cfg)
    _staged("config", _check_inference, cfg)
    envelope, variables = _envelope(cfg["runtime"])
    return synthetic, spec, envelope, variables


def _profile(cfg, profile, synthetic):
    profiles = cfg["profiles"]
    if synthetic:
        if (type(profiles) is not dict or not profiles
                or not all(type(name) is str and _QUAL_PROFILE.fullmatch(name) for name in profiles)):
            raise D6StagingError("profiles: qualification profile names must match qual-*")
        known, keys = tuple(profiles), QUAL_PROFILE_KEYS
    else:
        if (type(profiles) is not dict or set(profiles) != {"proposed", *REAL_PROFILES}
                or profiles["proposed"] not in REAL_PROFILES):
            raise D6StagingError("profiles: the D6 config carries the primary and reduced profiles only")
        known, keys = REAL_PROFILES, REAL_PROFILE_KEYS
    if type(profile) is not str or profile not in known:
        raise D6StagingError(f"unknown {'qualification' if synthetic else 'D6'} profile {profile!r}")
    design = _closed(profiles[profile], keys, f"profile {profile}")
    if type(design["sizes"]) is not dict or set(design["sizes"]) != SIZE_KEYS:
        raise D6StagingError(f"profile {profile}: sizes keys")
    last_phase = design["last_phase"] if synthetic else STAGES[-1]
    if type(last_phase) is not str or last_phase not in STAGES:
        raise D6StagingError(f"profile {profile}: last_phase outside {STAGES}")
    computed = _staged("seed plan", seed_plan, cfg, profile)["sha256"]
    declared = design["seed_plan_sha256"]
    if declared != computed and not (synthetic and declared is None):
        raise D6StagingError(f"profile {profile}: seed_plan_sha256 differs from the enumerated seed plan")
    return {"seed_variant": design["seed_variant"], "sizes": dict(design["sizes"]), "last_phase": last_phase}, computed


def _qualification(cfg):
    """Return the closed synthetic fixture recipe and its SHA-256; there is no D3 fallback."""
    section = _closed(cfg["qualification"], QUALIFICATION_KEYS, "qualification")
    if section["panel"] != SYNTHETIC_PANEL or section["purpose"] != QUALIFICATION_PURPOSE:
        raise D6StagingError("qualification panel or purpose is not the synthetic qualification")
    fixture = _closed(section["fixture"], FIXTURE_KEYS, "qualification.fixture")
    rows, entropy, anchors = fixture["rows"], fixture["entropy"], fixture["calendar_anchors"]
    vols, seed = (fixture["vol_first"], fixture["vol_last"]), cfg["seed"] if type(cfg["seed"]) is dict else {}
    if fixture["recipe"] != FIXTURE_RECIPE or fixture["returns"] != FIXTURE_RETURNS:
        raise D6StagingError("qualification.fixture recipe or returns law")
    if not _is_int(rows) or rows <= FIRST_DISALLOWED_ROW or 8 * rows * N_ASSETS + NPY_HEADER_MAX >= FILE_MAX:
        raise D6StagingError("qualification.fixture rows")
    if not all(type(v) is float and math.isfinite(v) and v > 0 for v in vols) or vols[0] == vols[1]:
        raise D6StagingError("qualification.fixture volatilities")
    if type(fixture["assets_prefix"]) is not str or not _ASSET_PREFIX.fullmatch(fixture["assets_prefix"]):
        raise D6StagingError("qualification.fixture assets_prefix")
    if (type(entropy) is not list or len(entropy) != 3 or not all(_is_int(w) and 0 < w < 2**32 for w in entropy)
            or entropy[0] != seed.get("stream") or entropy[2] in (seed.get("domain"), 0x44360001)
            or seed.get("domain") == 0x44360001):
        raise D6StagingError("qualification.fixture entropy must be [stream, root, domain] in its own PRNG domain")
    if type(anchors) is not list or not all(type(a) is list and len(a) == 2 and _is_int(a[0]) and 0 <= a[0] < rows
                                            for a in anchors):
        raise D6StagingError("qualification.fixture calendar_anchors")
    for _, day in anchors:
        _staged("qualification.fixture calendar_anchors", _iso, day, "anchor")
    return fixture, canonical_sha256(section)


def _fixture_blocks(dates):
    if type(dates) is not dict or set(dates) != set(ROLES) or not all(_is_hex(value) for value in dates.values()):
        raise D6StagingError("synthetic dates_sha256 must map the seven roles")
    return {role: {"segment": segment, "rows": [a, b], "dates": [start, end], "n": b - a,
                   "n_starts": b - a - HORIZON + 1 if role in PATH_ROLES else None, "dates_sha256": dates[role]}
            for role, (segment, a, b, start, end) in SIGNED_BLOCKS.items()}


def _fixture_cfg(cfg, provenance):
    source = {"directory": DIRECTORY, "manifest": MANIFEST, **FILES, "first_disallowed_date": FIRST_DISALLOWED_DATE,
              "first_disallowed_row": FIRST_DISALLOWED_ROW, "embargo_sessions": EMBARGO,
              "blocks": _fixture_blocks(provenance["dates_sha256"]),
              **{key: provenance[key] for key in SIGNED_SOURCE_KEYS}}
    fixture_cfg = {**cfg, "source": source}
    return fixture_cfg, _staged("synthetic fixture source", validate_spec, fixture_cfg)


def _freeze(body, cfg, synthetic, spec, recipe_sha, config_sha):
    if "panel" in body:
        if body["panel"] != SYNTHETIC_PANEL:
            raise D6StagingError("source-freeze panel")
        if not synthetic:
            raise D6StagingError("a synthetic fixture capsule cannot describe the D3 config")
    elif synthetic:
        raise D6StagingError("the synthetic qualification config needs a synthetic fixture capsule")
    if body.get("schema_version") != FREEZE_SCHEMA:
        raise D6StagingError("source-freeze schema_version")
    if body.get("base_git") != BASE_GIT:
        raise D6StagingError("source-freeze base_git differs from the signed base")
    _closed(body, FIXTURE_FREEZE_KEYS if synthetic else D3_FREEZE_KEYS, "source-freeze")
    if body["scope"] != (FIXTURE_SCOPE if synthetic else D3_SCOPE) or body["canonical_bytes"] != CANONICAL_BYTES:
        raise D6StagingError("source-freeze scope or canonical bytes")
    blocks, source = body["input_block_sha256"], body["source"]
    if type(blocks) is not dict or set(blocks) != set(ROLES) or not all(_is_hex(v) for v in blocks.values()):
        raise D6StagingError("source-freeze input_block_sha256 must hash the seven roles")
    if type(source) is not dict:
        raise D6StagingError("source-freeze source")
    if synthetic:
        if body["fixture_recipe_sha256"] != recipe_sha:
            raise D6StagingError("source-freeze fixture_recipe_sha256 differs from the qualification recipe")
        _, spec = _fixture_cfg(cfg, _closed(source, FIXTURE_SOURCE_KEYS, "source-freeze source"))
    else:
        if not all(_is_hex(body[key]) for key in ("technical_go_sha256", "reader_fixture_log_sha256",
                                                  "reader_source_sha256")):
            raise D6StagingError("source-freeze GO, reader log or reader source sha256 format")
        for key in SIGNED_SOURCE_KEYS:
            if source.get(key) != spec[key]:
                raise D6StagingError(f"source-freeze source.{key} differs from the signed config")
        _closed(source, D3_SOURCE_KEYS, "source-freeze source")
        if body["config_sha256"] != config_sha:
            raise D6StagingError("source-freeze config_sha256 does not bind these config bytes")
        if config_sha != SIGNED_CONFIG_SHA256:
            raise D6StagingError("config bytes differ from the signed draft")
    if not all(_is_hex(source[key]) for key in MANIFEST_SOURCE_KEYS):
        raise D6StagingError("source-freeze manifest sha256 format")
    if calendar_sha256(spec["blocks"]) != spec["calendar_sha256"]:
        raise D6StagingError("calendar_sha256 does not hash the signed role calendar")
    return spec


def describe(config_bytes, profile, source_freeze):
    """Return the descriptor and its SHA-256 without reading panel payload, fitting or drawing."""
    cfg = _config(config_bytes)
    synthetic, spec, envelope, variables = _check_config(cfg)
    recipe_sha = _qualification(cfg)[1] if synthetic else None
    design, seed_sha = _profile(cfg, profile, synthetic)
    capsule = _json_object(source_freeze, "source-freeze", METADATA_MAX_BYTES)
    config_sha = sha256_hex(config_bytes)
    spec = _freeze(capsule, cfg, synthetic, spec, recipe_sha, config_sha)
    descriptor = {
        "schema_version": DESIGN_SCHEMA, "profile": profile, "base_git": BASE_GIT,
        "source_hashes": {"config_sha256": config_sha, "source_freeze_sha256": sha256_hex(source_freeze),
                          "panel": SYNTHETIC_PANEL if synthetic else D3_PANEL, "fixture_recipe_sha256": recipe_sha,
                          "code": _code_hashes()},
        "environment": _environment(variables), "calendar_sha256": spec["calendar_sha256"],
        "assets_sha256": spec["assets_order_sha256"], "splits_sha256": spec["splits_sha256"],
        "input_block_sha256": capsule["input_block_sha256"], "seed_plan_sha256": seed_sha,
        "science": {**{key: cfg[key] for key in SCIENCE_SECTIONS}, "design": design}, "envelope": envelope}
    text = _staged("descriptor", canonical_json, descriptor)
    return json.loads(text), sha256_hex(text)


def _descriptor(descriptor):
    if (type(descriptor) is not dict or set(descriptor) != DESCRIPTOR_KEYS
            or descriptor["schema_version"] != DESIGN_SCHEMA or type(descriptor["profile"]) is not str):
        raise D6StagingError("descriptor keys, schema_version or profile")
    try:
        design_id = canonical_sha256(descriptor)
        panel, last_phase = descriptor["source_hashes"]["panel"], descriptor["science"]["design"]["last_phase"]
        variables = descriptor["environment"]["variables"]
    except (ValueError, KeyError, TypeError) as exc:
        raise D6StagingError("descriptor is not a canonical D6 design") from exc
    if (panel not in (D3_PANEL, SYNTHETIC_PANEL) or type(last_phase) is not str or last_phase not in STAGES
            or type(variables) is not dict or set(variables) != ENV_KEYS):
        raise D6StagingError("descriptor panel, last_phase or environment")
    return design_id, panel, last_phase, variables


def _utc(value):
    if type(value) is not str or not _SIGNED_AT.fullmatch(value):
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ" if len(value) == 20 else "%Y-%m-%dT%H:%MZ")
    except ValueError:
        return False
    return True


def _uuid4(value, what):
    if type(value) is not str:
        raise D6StagingError(f"{what}: canonical UUID4 token required")
    try:
        parsed = uuid.UUID(value)
    except ValueError:
        parsed = None
    if parsed is None or parsed.version != 4 or str(parsed) != value:
        raise D6StagingError(f"{what}: canonical UUID4 token required")
    return value


def _journal_head(value):
    if (type(value) is not dict or set(value) != RESUME_KEYS or not _is_hex(value["journal_sha256"])
            or not _is_int(value["journal_entries"]) or not 0 <= value["journal_entries"] <= JOURNAL_ENTRIES_MAX):
        raise D6StagingError("resume: RESUME_GO binds a closed {journal_sha256, journal_entries} head with an exact "
                             "SHA-256 and a non-negative integer entry count")
    return value["journal_sha256"], value["journal_entries"]


def _execution_scope(stage, panel):
    if type(stage) is not str or (stage != "RESUME_GO" and stage not in EXECUTION_SCOPES):
        raise D6StagingError(f"unsupported authority stage {stage!r}")
    scope = EXECUTION_SCOPES["RUNTIME_GO" if panel == SYNTHETIC_PANEL else "D6_RUN_GO"]
    if stage != "RESUME_GO" and EXECUTION_SCOPES[stage] != scope:
        raise D6StagingError(f"authority scope differs from stage {stage} or the descriptor panel")
    return scope


def _execution_phases(phases, stage, last_phase):
    first = phases[0] if phases else None
    if (type(first) is not str or first not in STAGES
            or phases != STAGES[STAGES.index(first):STAGES.index(first) + len(phases)]):
        raise D6StagingError(f"authority phases must be a non-empty contiguous run of {STAGES}")
    if stage != "RESUME_GO" and first != STAGES[0]:
        raise D6StagingError(f"authority phases of a fresh GO must be an ordered prefix of {STAGES}")
    if STAGES.index(phases[-1]) > STAGES.index(last_phase):
        raise D6StagingError(f"authority phases run past the profile last_phase {last_phase}")



def verify_authority(data, *, go_sha256, descriptor, token, environ):
    """Verify a fresh or RESUME_GO execution GO against its raw SHA, descriptor, token and live environment."""
    if type(data) is not bytes or not data or len(data) > AUTHORITY_MAX_BYTES:
        raise D6StagingError("authority: raw signed GO bytes required within the size bound")
    if not _is_hex(go_sha256) or sha256_hex(data) != go_sha256:
        raise D6StagingError("authority sha256 differs from the raw GO digest")
    body = _closed(_json_object(data, "authority", AUTHORITY_MAX_BYTES), AUTHORITY_KEYS, "authority")
    if body["schema_version"] != AUTHORITY_SCHEMA:
        raise D6StagingError("authority schema_version")
    signature = body["researcher_signature"]
    if (body["decision"] != "GRANTED" or body["state"] != "SIGNED" or type(signature) is not str
            or not _SIGNATURE.fullmatch(signature) or not _utc(body["signed_at_utc"])):
        raise D6StagingError("authority is not a signed GRANTED decision with signature and UTC time")
    stage, resume = body["stage"], body["resume"]
    if stage == "TECHNICAL_GO":
        raise D6StagingError("TECHNICAL_GO covers code and fixtures only and never authorizes an execution")
    if stage == "RESUME_GO":
        resume = _journal_head(resume)
    elif resume is not None:
        raise D6StagingError("resume binding needs RESUME_GO; a fresh GO carries resume null")
    design_id, panel, last_phase, variables = _descriptor(descriptor)
    scope = _execution_scope(stage, panel)
    if body["scope"] != scope:
        raise D6StagingError(f"authority scope differs from stage {stage} or the descriptor's execution scope")
    if body["stream"] != STREAM:
        raise D6StagingError("authority stream")
    if body["worktree"] != str(REPO):
        raise D6StagingError("authority worktree differs from this checkout")
    if body["base_git"] != BASE_GIT or descriptor["base_git"] != BASE_GIT:
        raise D6StagingError("authority base_git differs from the signed base")
    if body["design_id"] != design_id:
        raise D6StagingError("authority design_id differs from the descriptor")
    if body["profile"] != descriptor["profile"]:
        raise D6StagingError("authority profile differs from the descriptor")
    if body["envelope_sha256"] != canonical_sha256(descriptor["envelope"]):
        raise D6StagingError("authority envelope_sha256 differs from the descriptor envelope")
    if body["input_sha256"] != canonical_sha256(descriptor["input_block_sha256"]):
        raise D6StagingError("authority input_sha256 differs from the sealed input blocks")
    if body["seed_plan_sha256"] != descriptor["seed_plan_sha256"]:
        raise D6StagingError("authority seed_plan_sha256 differs from the descriptor")
    phases = tuple(body["phases"]) if type(body["phases"]) is list else ()
    _execution_phases(phases, stage, last_phase)
    if body["token"] != _uuid4(token, "invocation token"):
        raise D6StagingError("authority token differs from the invocation token")
    if not isinstance(environ, Mapping) or any(environ.get(key) != value for key, value in variables.items()):
        raise D6StagingError("environment differs from the signed runtime variables")
    if descriptor["environment"] != _environment(variables):
        raise D6StagingError("environment: interpreter or library versions differ from the descriptor")
    return Authority(stage=stage, scope=scope, profile=descriptor["profile"], design_id=design_id,
                     phases=tuple(phases), token=token, go_sha256=go_sha256,
                     envelope_sha256=body["envelope_sha256"], input_sha256=body["input_sha256"],
                     seed_plan_sha256=body["seed_plan_sha256"], base_git=BASE_GIT, worktree=str(REPO),
                     signed_at_utc=body["signed_at_utc"], descriptor=canonical_json(descriptor), resume=resume)


def _npy_bytes(array):
    buffer = io.BytesIO()
    np.lib.format.write_array(buffer, array, version=(1, 0), allow_pickle=False)
    return buffer.getvalue()


def _npz_values(array, name):
    if array.dtype.kind == "f" and not np.isfinite(array).all():
        raise D6StagingError(f"NPZ {name}: values must be finite")
    if array.dtype.kind == "b" and array.size and array.view(np.uint8).max() > 1:
        raise D6StagingError(f"NPZ {name}: bool bytes outside 0/1")


def _npz_spec(spec):
    if type(spec) is not dict or not 1 <= len(spec) <= NPZ_MEMBERS_MAX:
        raise D6StagingError("NPZ spec members")
    members = []
    for name, item in spec.items():
        if type(name) is not str or not _NPZ_NAME.fullmatch(name):
            raise D6StagingError(f"NPZ member name {name!r}")
        try:
            descr, shape = item
            dtype, shape = (np.dtype(descr) if type(descr) is str else None), tuple(shape)
        except (TypeError, ValueError) as exc:
            raise D6StagingError(f"NPZ spec {name}: dtype and shape pair") from exc
        if dtype is None or dtype.str != descr or dtype.kind not in "biuf" or descr[0] == ">":
            raise D6StagingError(f"NPZ spec {name}: dtype {descr!r}")
        if not shape or not all(_is_int(n) and n >= 1 for n in shape):
            raise D6StagingError(f"NPZ spec {name}: shape {shape!r}")
        members.append((name, descr, shape, math.prod(shape) * dtype.itemsize))
    return members


def _npz_bound(members):
    return sum(size for *_, size in members) + len(members) * NPZ_MEMBER_OVERHEAD + NPZ_ARCHIVE_OVERHEAD


def _partition_spec(rows, cells, directed, masked):
    spec = {"maxima": ("<f8", (rows, cells)), "first": ("<i2", (rows, cells))}
    if masked:
        spec["mask_bits"] = ("<u4", (rows, HORIZON, len(POLICIES)))
    spec.update(start_abs=("<i8", (rows,)), start_stratum=("|i1", (rows,)), sign_sha256=("|u1", (rows, 32)),
                noise_sha256=("|u1", (rows, 32)))
    if directed:
        spec.update(delta=("<f8", (rows, N_ASSETS)), delta_sha256=("|u1", (rows, 32)))
    return spec


def partition_bytes_bound(rows, cells, *, directed, masked):
    """Calculate the canonical NPZ upper bound, strictly below FILE_MAX for at most 1000 rows."""
    if not _is_int(rows) or not 1 <= rows <= PARTITION_ROWS_MAX:
        raise D6StagingError(f"partition rows {rows!r} outside 1..{PARTITION_ROWS_MAX}")
    if not _is_int(cells) or not 1 <= cells <= CELLS_MAX:
        raise D6StagingError(f"partition cells {cells!r} outside 1..{CELLS_MAX}")
    if type(directed) is not bool or type(masked) is not bool:
        raise D6StagingError("partition directed and masked flags must be bool")
    bound = _npz_bound(_npz_spec(_partition_spec(rows, cells, directed, masked)))
    if bound >= FILE_MAX:
        raise D6StagingError("partition bound reaches FILE_MAX")
    return bound


def npz_bytes(arrays):
    """Encode ordered named arrays as a deterministic stored NPZ: C order, finite values, no pickle, < FILE_MAX."""
    if type(arrays) is not dict or not 1 <= len(arrays) <= NPZ_MEMBERS_MAX:
        raise D6StagingError(f"NPZ members: 1..{NPZ_MEMBERS_MAX} named arrays")
    total = NPZ_ARCHIVE_OVERHEAD
    for name, array in arrays.items():
        if type(name) is not str or not _NPZ_NAME.fullmatch(name):
            raise D6StagingError(f"NPZ member name {name!r}")
        if type(array) is not np.ndarray or array.dtype.kind not in "biuf" or array.dtype.str[0] == ">":
            raise D6StagingError(f"NPZ {name}: dtype must be little-endian bool, integer or float (no object)")
        if array.ndim == 0:
            raise D6StagingError(f"NPZ {name}: shape must have at least one axis")
        _npz_values(array, name)
        total += array.nbytes + NPZ_MEMBER_OVERHEAD
    if total >= FILE_MAX:
        raise D6StagingError("NPZ archive would reach FILE_MAX")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED, allowZip64=False) as archive:
        for name, array in arrays.items():
            member = _npy_bytes(array.copy(order="C"))
            if len(member) - array.nbytes > NPY_HEADER_MAX:
                raise D6StagingError(f"NPZ {name}: NPY header size")
            info = zipfile.ZipInfo(f"{name}.npy", date_time=NPZ_EPOCH)
            info.compress_type, info.create_system, info.external_attr = zipfile.ZIP_STORED, 3, 0o600 << 16
            archive.writestr(info, member)
    data = buffer.getvalue()
    if len(data) >= FILE_MAX:
        raise D6StagingError("NPZ archive at or above FILE_MAX")
    return data


def _npz_directory(data, count):
    if len(data) < 22 or data[-22:-18] != b"PK\x05\x06":
        raise D6StagingError("NPZ archive: missing end-of-central-directory record")
    disk, first, here, total, size, offset, comment = struct.unpack("<HHHHIIH", data[-18:])
    if total != count:
        raise D6StagingError(f"NPZ members: {total} archived for {count} planned")
    if disk or first or comment or here != total or offset + size != len(data) - 22 or size > count * 512:
        raise D6StagingError("NPZ archive: central directory layout")


def _npz_member_header(member, name, descr, shape):
    prefix = member.read(10)
    if len(prefix) != 10 or prefix[:8] != NPY_V1:
        raise D6StagingError(f"NPZ {name}: NPY magic or version")
    length = int.from_bytes(prefix[8:10], "little")
    raw = member.read(length) if 10 + length <= NPY_HEADER_MAX else b""
    if len(raw) != length:
        raise D6StagingError(f"NPZ {name}: NPY header size")
    try:
        head = ast.literal_eval(raw.decode("latin1"))
    except (ValueError, SyntaxError, MemoryError, RecursionError) as exc:
        raise D6StagingError(f"NPZ {name}: NPY header unparsable") from exc
    if type(head) is not dict or set(head) != NPY_KEYS or type(head["descr"]) is not str:
        raise D6StagingError(f"NPZ {name}: NPY header keys or dtype")
    try:
        found = np.dtype(head["descr"])
    except (TypeError, ValueError) as exc:
        raise D6StagingError(f"NPZ {name}: dtype {head['descr']!r}") from exc
    if found.hasobject:
        raise D6StagingError(f"NPZ {name}: object dtype refused (no pickle)")
    if head["descr"] != descr:
        raise D6StagingError(f"NPZ {name}: dtype {head['descr']!r} differs from {descr!r}")
    if type(head["shape"]) is not tuple or not all(_is_int(n) for n in head["shape"]) or head["shape"] != shape:
        raise D6StagingError(f"NPZ {name}: shape {head['shape']!r} differs from {shape!r}")
    if head["fortran_order"] is not False:
        raise D6StagingError(f"NPZ {name}: Fortran order refused")
    return 10 + length


def npz_arrays(data, spec):
    """Decode a bounded canonical stored NPZ against an ordered dtype and shape spec."""
    members = _npz_spec(spec)
    if type(data) is not bytes or len(data) >= FILE_MAX:
        raise D6StagingError("NPZ archive must be bytes below FILE_MAX")
    if _npz_bound(members) >= FILE_MAX:
        raise D6StagingError("NPZ spec reaches FILE_MAX")
    _npz_directory(data, len(members))
    arrays = {}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if [info.filename for info in infos] != [f"{name}.npy" for name, *_ in members]:
                raise D6StagingError("NPZ members differ from the closed ordered spec")
            for info, (name, descr, shape, size) in zip(infos, members):
                if info.compress_type != zipfile.ZIP_STORED or info.compress_size != info.file_size:
                    raise D6StagingError(f"NPZ {name}: must be stored uncompressed")
                if info.file_size > len(data):
                    raise D6StagingError(f"NPZ {name}: archive member size")
                with archive.open(info) as member:
                    if _npz_member_header(member, name, descr, shape) + size != info.file_size:
                        raise D6StagingError(f"NPZ {name}: archive member size differs from its header")
                    payload = member.read(size)
                    if len(payload) != size or member.read(1):
                        raise D6StagingError(f"NPZ {name}: archive payload size")
                array = np.frombuffer(payload, dtype=np.dtype(descr)).reshape(shape)
                _npz_values(array, name)
                arrays[name] = array
    except D6StagingError:
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, OSError, ValueError, struct.error,
            NotImplementedError) as exc:
        raise D6StagingError(f"NPZ archive unreadable ({exc})") from exc
    if npz_bytes(arrays) != data:
        raise D6StagingError("NPZ archive is not the canonical D6 encoding")
    return arrays


def _fixture_root(root):
    if not isinstance(root, (str, os.PathLike)):
        raise D6StagingError("fixture root must be an explicit path")
    path = Path(root)
    if not path.is_absolute() or path.name in ("", ".", ".."):
        raise D6StagingError("fixture root must be an explicit absolute directory name")
    try:
        parent = path.parent.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise D6StagingError(f"fixture root parent is missing or looping ({exc})") from exc
    target = parent / path.name
    allowed = (Path("/tmp"), REPO / "logs" / "stream-32-d6" / "qualification")
    if not parent.is_dir() or not any(base in target.parents for base in allowed):
        raise D6StagingError("fixture root must be a new temporary or D6 qualification directory")
    if os.path.lexists(target):
        raise D6StagingError(f"fixture root {target} exists; fixtures are never overwritten")
    return target


def _fixture_panel(fixture):
    rows, first, last = fixture["rows"], fixture["vol_first"], fixture["vol_last"]
    anchors = {}
    signed = [(a, start) for _, a, _, start, _ in SIGNED_BLOCKS.values()]
    signed += [(b - 1, end) for _, _, b, _, end in SIGNED_BLOCKS.values()]
    for row, day in [*map(tuple, fixture["calendar_anchors"]), *signed]:
        if anchors.setdefault(row, day) != day:
            raise D6StagingError(f"fixture calendar anchor {row} conflicts with the signed calendar")
    points = sorted(anchors.items())
    if points[0][0] != 0 or points[-1][0] != rows - 1:
        raise D6StagingError("fixture calendar anchors must span every row")
    days = np.empty(rows, dtype=DAY)
    for (r0, d0), (r1, d1) in zip(points, points[1:]):
        x0, x1 = (int(np.datetime64(day, "D").astype(np.int64)) for day in (d0, d1))
        if x1 - x0 < r1 - r0:
            raise D6StagingError("fixture calendar anchors leave fewer days than sessions")
        steps = np.arange(r1 - r0 + 1, dtype=np.int64)
        days[r0:r1 + 1] = (x0 + steps * (x1 - x0) // (r1 - r0)).astype(DAY)
    vols = first * (last / first) ** (np.arange(N_ASSETS) / (N_ASSETS - 1))
    ret = _rng(fixture["entropy"]).standard_normal((rows, N_ASSETS)) * vols
    return days, ret, [f"{fixture['assets_prefix']}{j:03d}" for j in range(N_ASSETS)]


def _write_new(path, data, dir_fd=None):
    if type(data) is not bytes or len(data) >= FILE_MAX:
        raise D6StagingError(f"{Path(path).name}: file at or above FILE_MAX")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=dir_fd)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    finally:
        os.close(fd)


def _fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_tree(target, files):
    try:
        os.mkdir(target, 0o700)
    except FileExistsError as exc:
        raise D6StagingError(f"fixture root {target} exists; fixtures are never overwritten") from exc
    parts = DIRECTORY.split("/")
    folders = [target.joinpath(*parts[:i]) for i in range(1, len(parts) + 1)]
    for folder in folders:
        os.mkdir(folder, 0o700)
    for rel, data in files.items():
        _write_new(target / rel, data)
    for folder in (*reversed(folders), target):
        _fsync_dir(folder)


def write_fixture(config_bytes, root):
    """Write a synthetic qualification panel and return its sealed pre-input capsule."""
    cfg = _config(config_bytes)
    if "qualification" not in cfg:
        raise D6StagingError("write_fixture accepts only the synthetic qualification config")
    _check_config(cfg)
    fixture, recipe_sha = _qualification(cfg)
    target = _fixture_root(root)
    days, ret, assets = _fixture_panel(fixture)
    prefix = days[:FIRST_DISALLOWED_ROW]
    splits = {"dataset": DATASET, "embargo_trading_days": EMBARGO, "convention": "synthetic qualification fixture",
              "segments": sp500._realize_segments(days)}
    files = {FILES["calendar_file"]: _npy_bytes(days), FILES["returns_file"]: _npy_bytes(np.asfortranarray(ret)),
             FILES["assets_file"]: json.dumps(assets, separators=(",", ":"), ensure_ascii=True).encode("ascii") + b"\n",
             FILES["splits_file"]: yaml.safe_dump(splits, sort_keys=False).encode("ascii")}
    dates = {role: dates_sha256(days[a:b]) for role, (_, a, b, _, _) in SIGNED_BLOCKS.items()}
    blocks = {role: _staged("fixture calendar", _block_spec, role, block)
              for role, block in _fixture_blocks(dates).items()}
    provenance = {"calendar_sha256": calendar_sha256(blocks), "assets_order_sha256": assets_sha256(assets),
                  "splits_sha256": sha256_hex(files[FILES["splits_file"]]),
                  "calendar_manifest_sha256": sha256_hex(files[FILES["calendar_file"]]),
                  "returns_manifest_sha256": sha256_hex(files[FILES["returns_file"]]), "dates_sha256": dates}
    fixture_cfg, spec = _fixture_cfg(cfg, provenance)
    _staged("fixture calendar", _check_calendar, prefix)
    segments = _staged("fixture splits", _check_splits, yaml.safe_load(files[FILES["splits_file"]]), prefix)
    _staged("fixture calendar", _check_blocks, spec, prefix, segments)
    _staged("fixture assets", _check_assets, files[FILES["assets_file"]], spec)
    span = {"first_date": str(days[0]), "last_date": str(days[-1])}
    outputs = [
        {"path": f"{DIRECTORY}/{FILES['returns_file']}", "sha256": provenance["returns_manifest_sha256"],
         "rows": int(days.size), **span},
        {"path": f"{DIRECTORY}/{FILES['calendar_file']}", "sha256": provenance["calendar_manifest_sha256"],
         "rows": int(days.size), **span},
        {"path": f"{DIRECTORY}/{FILES['assets_file']}", "sha256": sha256_hex(files[FILES["assets_file"]]),
         "assets": N_ASSETS},
        {"path": f"{DIRECTORY}/{FILES['splits_file']}", "sha256": provenance["splits_sha256"]}]
    manifest = canonical_json({"datasets": {DATASET: {"inputs": [], "outputs": outputs}},
                               "synthetic_fixture": {"panel": SYNTHETIC_PANEL, "recipe_sha256": recipe_sha}})
    provenance["manifest_sha256"] = sha256_hex(manifest)
    body = {"schema_version": FREEZE_SCHEMA, "panel": SYNTHETIC_PANEL, "base_git": BASE_GIT, "scope": FIXTURE_SCOPE,
            "canonical_bytes": CANONICAL_BYTES, "fixture_recipe_sha256": recipe_sha,
            "input_block_sha256": {role: block_sha256(ret[a:b]) for role, (_, a, b, _, _) in SIGNED_BLOCKS.items()},
            "source": provenance}
    capsule = canonical_json(body)
    _write_tree(target, {**{f"{DIRECTORY}/{name}": data for name, data in files.items()}, MANIFEST: manifest})
    if _staged("fixture reader", hash_blocks, fixture_cfg, target) != body["input_block_sha256"]:
        raise D6StagingError("fixture reader hashes differ from the generated role blocks")
    _write_new(target / FIXTURE_CAPSULE, capsule)
    _fsync_dir(target)
    _fsync_dir(target.parent)
    return capsule


@dataclasses.dataclass(eq=False)
class Staging:
    """An opened runs/<design_tag> tree: authority, pinned directory, verified journal head and config bytes."""
    authority: Authority
    runs: Path
    tag: str
    pin: tuple[int, int]
    journal_sha256: str
    journal_entries: int
    stages: list
    phase_heads: dict = dataclasses.field(repr=False)
    config: bytes = dataclasses.field(repr=False)
    committed: dict = dataclasses.field(repr=False)
    orphans: tuple = ()


def design_tag(descriptor):
    """Path-safe staging name '<profile>-<first 16 hex of design_id>' of a canonical D6 descriptor."""
    design_id, profile = _descriptor(descriptor)[0], descriptor["profile"]
    if profile not in REAL_PROFILES and not _QUAL_PROFILE.fullmatch(profile):
        raise D6StagingError(f"descriptor profile {profile!r} is not a D6 profile name")
    return f"{profile}-{design_id[:16]}"


def _pin(fd):
    st = os.fstat(fd)
    return st.st_dev, st.st_ino


def _partition_stem(stage, stem):
    if stage == "SETUP":
        return stem in FRAME_ROLES
    match = _PARTITION_STEM.fullmatch(stem)
    return (match is not None and match[1] in STAGE_PARTITIONS[stage] and 1 <= int(match[4]) <= PARTITION_ROWS_MAX
            and (match[2] != "0") == (match[1] in DIRECTION_PHASES))


def _staged_file(rel):
    stage, _, name = rel.partition("/") if type(rel) is str else ("", "", "")
    if stage in STAGE_PARTITIONS:
        if name == PHASE_FILE or (name == DERIVED_FILE and stage in DERIVED_STAGES):
            return stage, None
        stem, dot, ext = name.rpartition(".")
        if dot and ext in PARTITION_EXTS and _partition_stem(stage, stem):
            return stage, stem
    raise D6StagingError(f"staging path {rel!r} is unexpected")


def _check_marker(stages, committed, stage, kind, files, what):
    if len(stages) == len(STAGES) or stage != STAGES[len(stages)]:
        raise D6StagingError(f"{what}: stage {stage!r} is out of order after the completed stages {stages}")
    if type(kind) is not str or kind not in JOURNAL_KINDS:
        raise D6StagingError(f"{what}: unsupported journal kind {kind!r}")
    if type(files) is not dict or not files:
        raise D6StagingError(f"{what}: files must map staging paths to digests")
    for rel, item in files.items():
        _closed(item, FILE_DIGEST_KEYS, f"{what} {rel!r}")
        if not _is_hex(item["sha256"]) or not _is_int(item["bytes"]) or not 0 < item["bytes"] < FILE_MAX:
            raise D6StagingError(f"{what} {rel!r}: sha256 or byte count")
        if rel in committed:
            raise D6StagingError(f"{what} {rel!r}: duplicate of a committed file")
    owners = {_staged_file(rel) for rel in files}
    stem = next(iter(owners))[1] if len(owners) == 1 else None
    if kind == "phase":
        expected = {f"{stage}/{PHASE_FILE}"}
        if stage in DERIVED_STAGES:
            expected.add(f"{stage}/{DERIVED_FILE}")
    else:
        expected = set() if stem is None else {f"{stage}/{stem}.{ext}" for ext in PARTITION_EXTS}
    if set(files) != expected:
        raise D6StagingError(f"{what}: files do not form one {kind} of stage {stage}")


def _advance(stages, committed, stage, kind, files, what):
    _check_marker(stages, committed, stage, kind, files, what)
    committed.update((rel, (item["sha256"], item["bytes"])) for rel, item in files.items())
    if kind == "phase":
        stages.append(stage)


def _check_file(directory, name, rel, digest, against):
    data = _read_at(directory, name, rel, FILE_MAX)
    if (sha256_hex(data), len(data)) != digest:
        raise D6StagingError(f"{rel}: sha256 or size differs from {against}")


def _publish(runs_fd, scratch, directory, name, data):
    try:
        _write_new(scratch, data, dir_fd=runs_fd)
    except FileExistsError as exc:
        raise D6StagingError(f"scratch {scratch} exists; a crashed or concurrent writer holds this token") from exc
    try:
        os.link(scratch, name, src_dir_fd=runs_fd, dst_dir_fd=directory, follow_symlinks=False)
    except FileExistsError as exc:
        raise D6StagingError(f"{name} exists; staged files and journal entries are never overwritten") from exc
    finally:
        os.unlink(scratch, dir_fd=runs_fd)
    os.fsync(directory)
    os.fsync(runs_fd)


def _authority_descriptor(authority):
    if type(authority) is not Authority or (authority.resume is None) == (authority.stage == "RESUME_GO"):
        raise D6StagingError("authority: a verified Authority from verify_authority is required")
    data = authority.descriptor
    if type(data) is not bytes or sha256_hex(data) != authority.design_id:
        raise D6StagingError("authority descriptor bytes differ from its design_id")
    descriptor = _json_object(data, "authority descriptor", METADATA_MAX_BYTES)
    _, panel, last_phase, _ = _descriptor(descriptor)
    _uuid4(authority.token, "authority token")
    if (authority.scope != _execution_scope(authority.stage, panel)
            or type(authority.phases) is not tuple or not _is_hex(authority.go_sha256)
            or authority.worktree != str(REPO) or authority.base_git != BASE_GIT):
        raise D6StagingError("authority scope, phases, sha256 or checkout")
    _execution_phases(authority.phases, authority.stage, last_phase)
    hashes = descriptor["source_hashes"]
    if (canonical_json(descriptor) != data or not _is_hex(hashes.get("config_sha256"))
            or (descriptor["profile"], descriptor["base_git"], descriptor["seed_plan_sha256"],
                canonical_sha256(descriptor["envelope"]), canonical_sha256(descriptor["input_block_sha256"]))
            != (authority.profile, authority.base_git, authority.seed_plan_sha256, authority.envelope_sha256,
                authority.input_sha256)):
        raise D6StagingError("authority design identity differs from its canonical descriptor")
    return descriptor


def _create_staging(runs, tag, authority):
    what = f"staging of descriptor {tag}"
    fds = [_open_dir(runs, what)]
    scratch = f".{tag}.{uuid.uuid4().hex}.init"
    try:
        try:
            os.stat(tag, dir_fd=fds[0], follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise D6StagingError(f"{what} exists; a fresh GO never reopens a design tag")
        os.mkdir(scratch, 0o700, dir_fd=fds[0])
        try:
            fds.append(_dir_at(fds[0], scratch, what))
            _write_new("descriptor.json", authority.descriptor, dir_fd=fds[1])
            os.mkdir("journal", 0o700, dir_fd=fds[1])
            os.fsync(fds[1])
            os.rename(scratch, tag, src_dir_fd=fds[0], dst_dir_fd=fds[0])
        except (OSError, D6StagingError):
            if len(fds) == 2:
                with contextlib.suppress(FileNotFoundError):
                    os.rmdir("journal", dir_fd=fds[1])
                with contextlib.suppress(FileNotFoundError):
                    os.unlink("descriptor.json", dir_fd=fds[1])
            os.rmdir(scratch, dir_fd=fds[0])
            raise
        os.fsync(fds[0])
        return _pin(fds[1])
    finally:
        for fd in reversed(fds):
            os.close(fd)



def _read_journal(journal, design_id):
    names = sorted(os.listdir(journal))
    if len(names) > JOURNAL_ENTRIES_MAX or names != [f"{index:06d}.json" for index in range(len(names))]:
        raise D6StagingError("journal entries must be the contiguous files 000000.json, 000001.json, ...")
    head, stages, committed, phase_heads = design_id, [], {}, {}
    for index, name in enumerate(names):
        what = f"journal/{name}"
        data = _read_at(journal, name, what, JOURNAL_MAX_BYTES)
        entry = _closed(_json_object(data, what, JOURNAL_MAX_BYTES), JOURNAL_KEYS, what)
        if _staged(what, canonical_json, entry) != data:
            raise D6StagingError(f"{what}: non-canonical entry bytes")
        envelope = (entry["schema_version"], entry["object"], entry["design_id"], _is_hex(entry["authority_sha256"]))
        if envelope != (SCHEMA_VERSION, "journal_entry", design_id, True):
            raise D6StagingError(f"{what}: journal envelope differs from this design")
        if not _is_int(entry["index"]) or entry["index"] != index or entry["previous_sha256"] != head:
            raise D6StagingError(f"{what}: index or predecessor hash breaks the journal chain")
        _advance(stages, committed, entry["stage"], entry["kind"], entry["files"], what)
        head = sha256_hex(data)
        if entry["kind"] == "phase":
            phase_heads[entry["stage"]] = (head, index + 1)
    return head, len(names), stages, committed, phase_heads


def _inspect(runs, tag, descriptor_bytes, design_id, *, with_candidate=False):
    what = f"staging of descriptor {tag}"
    fds = [_open_dir(runs, what)]
    try:
        fds.append(_dir_at(fds[0], tag, what))
        root, names = fds[1], set(os.listdir(fds[1]))
        extra = sorted(names - {"descriptor.json", "journal", *STAGES, PRE_ALT_DIR})
        if extra:
            raise D6StagingError(f"{what}: unexpected path {extra[0]!r}")
        if _read_at(root, "descriptor.json", f"{what}: descriptor.json", METADATA_MAX_BYTES) != descriptor_bytes:
            raise D6StagingError(f"{what}: descriptor.json differs from the authorized descriptor")
        fds.append(_dir_at(root, "journal", f"{what}: journal"))
        head, entries, stages, committed, phase_heads = _read_journal(fds[2], design_id)
        current = STAGES[len(stages)] if len(stages) < len(STAGES) else None
        pre_alt_seal = binding = None
        if PRE_ALT_DIR in names:
            if len(stages) < len(PRE_ALT_STAGES):
                raise D6StagingError(f"{what}: unexpected path {PRE_ALT_DIR!r} before the five pre-ALT phases closed")
            fds.append(_dir_at(root, PRE_ALT_DIR, f"{what}: {PRE_ALT_DIR}"))
            descriptor = _json_object(descriptor_bytes, "descriptor", METADATA_MAX_BYTES)
            binding = _pre_alt_binding(descriptor, design_id, committed, phase_heads["ALT_NULL"])
            _, pre_alt_seal = _check_pre_alt(fds[-1], f"{what}: {PRE_ALT_DIR}", binding)
        seen, orphans, final = set(), [], None
        for stage in [stage for stage in STAGES if stage in names]:
            if stage not in stages and stage != current:
                raise D6StagingError(f"{what}: unexpected path {stage!r} past the open stage {current}")
            fds.append(_dir_at(root, stage, f"{what}: {stage}"))
            listed = sorted(os.listdir(fds[-1]))
            if stage == STAGES[-1]:
                final = fds[-1], FINAL_PRIVATE_NAMES.intersection(listed)
                listed = [name for name in listed if name not in FINAL_PRIVATE_NAMES]
            for name in listed:
                rel = f"{stage}/{name}"
                _staged_file(rel)
                if rel in committed:
                    _check_file(fds[-1], name, rel, committed[rel], "the journal")
                    seen.add(rel)
                    continue
                st = os.stat(name, dir_fd=fds[-1], follow_symlinks=False)
                if stage != current or not stat.S_ISREG(st.st_mode) or not 0 < st.st_size < FILE_MAX:
                    raise D6StagingError(f"{rel}: not a regular in-flight orphan of the open stage (symlink or size)")
                orphans.append(rel)
        missing = sorted(set(committed) - seen)
        if missing:
            raise D6StagingError(f"{what}: missing committed file {missing[0]}")
        if len({_staged_file(rel)[1] for rel in orphans}) > 1:
            raise D6StagingError(f"{what}: more than one in-flight orphan unit {orphans}")
        candidate = publication = None
        if final is not None and final[1]:
            if pre_alt_seal is None:
                raise D6StagingError(f"{what}: a FINAL candidate requires its verified PRE_ALT seal")
            candidate, publication = _staged_candidate(
                root, final[0], f"{what}: {STAGES[-1]}", design_id, committed, final[1],
                sealed=(sha256_hex(pre_alt_seal), binding["seal"]), destination=PUBLISHED_PREFIX + tag)
        closing = f"{STAGES[-1]}/{PHASE_FILE}"
        if closing in committed or closing in orphans:
            if publication is None or not publication["moved"]:
                raise D6StagingError(f"{what}: {closing} follows only the published candidate and its persisted "
                                     f"{PUBLICATION_FILE} intent")
            if closing in committed and committed[closing] != (sha256_hex(publication["phase"]),
                                                               len(publication["phase"])):
                raise D6StagingError(f"{closing}: differs from the FINAL phase of the published candidate")
        state = {"pin": _pin(root), "journal_sha256": head, "journal_entries": entries, "stages": stages,
                 "committed": committed, "phase_heads": phase_heads, "orphans": tuple(orphans)}
        if with_candidate:
            state["candidate"], state["publication"] = candidate, publication
        return state
    finally:
        for fd in reversed(fds):
            os.close(fd)


def _pre_alt_binding(descriptor, design_id, committed, completion):
    try:
        n_alt = descriptor["science"]["design"]["sizes"]["ALT_PER_FAMILY"]
    except (KeyError, TypeError) as exc:
        raise D6StagingError("PRE_ALT: descriptor has no signed n_alt") from exc
    if not _is_int(n_alt) or n_alt <= 0:
        raise D6StagingError("PRE_ALT: descriptor n_alt must be a positive integer")
    try:
        code = descriptor["source_hashes"]["code"]
    except (KeyError, TypeError) as exc:
        raise D6StagingError("PRE_ALT: descriptor has no pinned code digests") from exc
    if type(code) is not dict or not code or not all(type(key) is str and _is_hex(digest)
                                                    for key, digest in code.items()):
        raise D6StagingError("PRE_ALT: descriptor code digests are not hex SHA-256")
    pin = code.get(AUDITOR_REL)
    phases = {stage: committed[f"{stage}/{PHASE_FILE}"][0] for stage in PRE_ALT_STAGES}
    request = {"schema_version": SCHEMA_VERSION, "object": PRE_ALT_OBJECT, "design_id": design_id,
               "profile": descriptor["profile"], "phases": phases,
               "journal_sha256": completion[0], "journal_entries": completion[1], "n_alt": n_alt}
    return {"request": request, "seal": {"auditor_sha256": pin,
                                          "producer_sha256": frozenset(v for k, v in code.items() if k != AUDITOR_REL)}}


def _check_pre_alt_request(data, rel, binding):
    if type(data) is not bytes:
        raise D6StagingError(f"{rel}: the request is checked as raw bytes only")
    request = _closed(_json_object(data, rel, PRE_ALT_MAX_BYTES), PRE_ALT_REQUEST_KEYS, rel)
    if canonical_json(request) != data:
        raise D6StagingError(f"{rel}: not the canonical JSON of its request")
    labels = {"phases": "phase hashes", "journal_entries": "completion head count",
              "journal_sha256": "completion head digest"}
    for key, value in binding.items():
        if type(request[key]) is not type(value) or request[key] != value:
            raise D6StagingError(f"{rel}: {labels.get(key, key)} differs from the verified ALT_NULL checkpoint")
    if not _is_hex(request["alt_null_prefix_sha256"]):
        raise D6StagingError(f"{rel}: invalid ALT_NULL prefix sha256")
    return request


def _check_auditor(digest, pin, what):
    if not _is_hex(digest):
        raise D6StagingError(f"{what}: auditor_sha256 is not a hex SHA-256")
    if digest in pin["producer_sha256"]:
        raise D6StagingError(f"{what}: auditor_sha256 is a producer code digest, not the independent auditor")
    if pin["auditor_sha256"] is None or pin["auditor_sha256"] in pin["producer_sha256"]:
        raise D6StagingError(f"{what}: no independent auditor was pinned under {AUDITOR_REL} at describe time")
    if digest != pin["auditor_sha256"]:
        raise D6StagingError(f"{what}: auditor_sha256 differs from the independent auditor pinned at describe time")


def check_pre_alt_seal(data, request, binding, what=f"{PRE_ALT_DIR}/{PRE_ALT_SEAL}"):
    """Validate a canonical PRE_ALT seal against the exact request and the pinned independent auditor."""
    expected = _check_pre_alt_request(request, f"{PRE_ALT_DIR}/{PRE_ALT_REQUEST}", binding["request"])
    if type(data) is not bytes or not 0 < len(data) < PRE_ALT_MAX_BYTES:
        raise D6StagingError(f"{what}: a seal is non-empty raw bytes below {PRE_ALT_MAX_BYTES}")
    seal = _json_object(data, what, PRE_ALT_MAX_BYTES)
    if canonical_json(seal) != data:
        raise D6StagingError(f"{what}: not the canonical JSON of its seal")
    if set(seal) != PRE_ALT_SEAL_KEYS:
        raise D6StagingError(f"{what}: keys differ from the closed pre-ALT seal schema")
    if (seal["schema_version"], seal["object"]) != (SCHEMA_VERSION, PRE_ALT_SEAL_OBJECT):
        raise D6StagingError(f"{what}: schema_version or object is not the D6 pre-ALT seal")
    if seal["design_id"] != expected["design_id"]:
        raise D6StagingError(f"{what}: design_id differs from this staging design")
    if seal["verdict"] != PRE_ALT_VERDICT:
        raise D6StagingError(f"{what}: verdict is not {PRE_ALT_VERDICT}")
    if seal["request_sha256"] != sha256_hex(request):
        raise D6StagingError(f"{what}: request_sha256 differs from the raw SHA-256 of {PRE_ALT_DIR}/{PRE_ALT_REQUEST}")
    if seal["phases"] != expected["phases"]:
        raise D6StagingError(f"{what}: phases differ from the five immutable SETUP..ALT_NULL phase hashes")
    if seal["journal_sha256"] != expected["journal_sha256"]:
        raise D6StagingError(f"{what}: journal_sha256 differs from the ALT_NULL completion head")
    if seal["alt_null_prefix_sha256"] != expected["alt_null_prefix_sha256"]:
        raise D6StagingError(f"{what}: alt_null_prefix_sha256 differs from the data-only prefix of the request")
    _check_auditor(seal["auditor_sha256"], binding["seal"], what)
    if seal["checks"] != list(PRE_ALT_CHECKS):
        raise D6StagingError(f"{what}: checks differ from the ordered PRE_ALT_CHECKS")
    return seal


def _check_pre_alt(directory, what, binding):
    names = sorted(os.listdir(directory))
    stray = [name for name in names if name not in PRE_ALT_NAMES]
    if stray:
        raise D6StagingError(f"{what}: unexpected path {stray[0]!r}")
    if not names:
        raise D6StagingError(f"{what}: unexpected empty directory; PRE_ALT is only published with its request")
    if PRE_ALT_REQUEST not in names:
        raise D6StagingError(f"{what}: {PRE_ALT_SEAL} without its {PRE_ALT_REQUEST}")
    rel = f"{PRE_ALT_DIR}/{PRE_ALT_REQUEST}"
    data = _read_at(directory, PRE_ALT_REQUEST, rel, PRE_ALT_MAX_BYTES)
    _check_pre_alt_request(data, rel, binding["request"])
    if PRE_ALT_SEAL not in names:
        return data, None
    rel = f"{PRE_ALT_DIR}/{PRE_ALT_SEAL}"
    seal = _read_at(directory, PRE_ALT_SEAL, rel, PRE_ALT_MAX_BYTES)
    check_pre_alt_seal(seal, data, binding, rel)
    return data, seal



def inspect_staging(runs, descriptor):
    """Read-only head of runs/<design_tag>: journal_sha256, journal_entries, completed stages and sorted orphans."""
    design_id = _descriptor(descriptor)[0]
    state = _inspect(runs, design_tag(descriptor), canonical_json(descriptor), design_id)
    return {"journal_sha256": state["journal_sha256"], "journal_entries": state["journal_entries"],
            "stages": list(state["stages"]), "orphans": list(state["orphans"])}


def open_staging(runs, authority, config_bytes):
    """Open runs/<design_tag>: a fresh GO creates the private tree; RESUME_GO reloads its exact prefix read-only."""
    descriptor = _authority_descriptor(authority)
    if type(config_bytes) is not bytes or sha256_hex(config_bytes) != descriptor["source_hashes"]["config_sha256"]:
        raise D6StagingError("config bytes differ from the descriptor config_sha256")
    if not isinstance(runs, (str, os.PathLike)):
        raise D6StagingError("staging runs must be an explicit path")
    runs, tag = Path(runs).absolute(), design_tag(descriptor)
    if authority.resume is None:
        state = {"pin": _create_staging(runs, tag, authority), "journal_sha256": authority.design_id,
                 "journal_entries": 0, "stages": [], "committed": {}, "phase_heads": {}, "orphans": ()}
    else:
        state = _inspect(runs, tag, authority.descriptor, authority.design_id)
        if (state["journal_sha256"], state["journal_entries"]) != authority.resume:
            raise D6StagingError("resume journal head differs from the committed staging journal")
        done = len(state["stages"])
        if done == len(STAGES) or authority.phases[0] != STAGES[done]:
            raise D6StagingError(f"resume phases {list(authority.phases)} must start at the first uncommitted phase "
                                 f"after {state['stages']}")
    return Staging(authority=authority, runs=runs, tag=tag, config=config_bytes, **state)


def _write_marker(staging, marker):
    if type(staging) is not Staging:
        raise D6StagingError("journal marker: an opened Staging is required")
    authority = staging.authority
    _closed(marker, MARKER_KEYS, "journal marker")
    stage, kind, files = marker["stage"], marker["kind"], marker["files"]
    if type(stage) is not str or stage not in authority.phases:
        raise D6StagingError(f"journal marker: authority does not cover stage {stage!r}")
    index, stages, committed = staging.journal_entries, list(staging.stages), dict(staging.committed)
    if index >= JOURNAL_ENTRIES_MAX:
        raise D6StagingError("journal marker: the journal is full")
    _advance(stages, committed, stage, kind, files, "journal marker")
    body = {"schema_version": SCHEMA_VERSION, "object": "journal_entry", "design_id": authority.design_id,
            "index": index, "previous_sha256": staging.journal_sha256, "stage": stage, "kind": kind, "files": files,
            "authority_sha256": authority.go_sha256}
    entry = canonical_json(body)
    what = f"staging of descriptor {staging.tag}"
    fds = [_open_dir(staging.runs, what)]
    try:
        fds.append(_dir_at(fds[0], staging.tag, what))
        if _pin(fds[1]) != staging.pin:
            raise D6StagingError(f"{what}: the tag directory changed since it was opened")
        fds.append(_dir_at(fds[1], stage, f"{what}: {stage}"))
        listed = set(os.listdir(fds[2]))
        if stage == STAGES[-1]:
            if CANDIDATE_DIR in listed or not FINAL_MOVED_NAMES <= listed:
                raise D6StagingError(f"journal marker: {stage} closes only after its audited candidate was published "
                                     f"under a persisted {PUBLICATION_FILE} intent")
            listed -= FINAL_MOVED_NAMES
        stray = sorted(rel for rel in (f"{stage}/{name}" for name in listed) if rel not in committed)
        if stray:
            raise D6StagingError(f"{stray[0]}: an uncommitted in-flight orphan must be matched byte for byte and "
                                 "committed before any other marker")
        for rel in sorted(files):
            _check_file(fds[2], rel.partition("/")[2], rel, committed[rel],
                        "the regenerated bytes; an in-flight orphan is never accepted or overwritten"
                        if rel in staging.orphans else "the marker")
        fds.append(_dir_at(fds[1], "journal", f"{what}: journal"))
        if index:
            previous = _read_at(fds[3], f"{index - 1:06d}.json", "journal predecessor", JOURNAL_MAX_BYTES)
            if sha256_hex(previous) != staging.journal_sha256:
                raise D6StagingError("journal predecessor differs from the opened prefix")
        _publish(fds[0], f".{staging.tag}.{authority.token}.tmp", fds[3], f"{index:06d}.json", entry)
    finally:
        for fd in reversed(fds):
            os.close(fd)
    staging.journal_sha256, staging.journal_entries = sha256_hex(entry), index + 1
    staging.stages, staging.committed = stages, committed
    if kind == "phase":
        staging.phase_heads[stage] = (staging.journal_sha256, staging.journal_entries)
    staging.orphans = tuple(rel for rel in staging.orphans if rel not in files)
    return staging.journal_sha256


RUN_STAGES = (*PRE_ALT_STAGES, "ALT")
RECORD_ARRAYS = tuple(_partition_spec(1, 1, True, True))
FRAME_ARRAYS = (("mean", "mean"), ("center", "center"), ("sigma", "sigma"), ("shrinkage", "shrinkage"),
                ("lam", "lam"), ("vectors", "V"), ("whitening", "W"))
SIDECAR_KEYS = frozenset(("schema_version", "design_id", "phase", "source_block_id", "source_dates_sha256",
                          "seed_role", "family_code", "first_replicate", "count", "fit_sha256", "ref_sha256",
                          "upstream_sha256", "effective_cell_ids", "calibration_ids", "npz_sha256", "arrays",
                          "pairing_sha256"))


@dataclasses.dataclass(eq=False)
class _Run:
    staging: Staging
    root: Path
    cfg: dict
    profile: str
    design_id: str
    descriptor: dict
    spec: dict
    src_cfg: dict
    capsule: dict | None
    prefix: tuple
    rows: int
    src: dict | None = None
    blocks: dict = dataclasses.field(default_factory=dict)
    loaded: dict = dataclasses.field(default_factory=dict)


def _run_context(staging, root):
    authority = staging.authority
    descriptor = _authority_descriptor(authority)
    hashes = descriptor["source_hashes"]
    if type(staging.config) is not bytes or sha256_hex(staging.config) != hashes["config_sha256"]:
        raise D6StagingError("run: retained config bytes differ from the descriptor config_sha256")
    if not isinstance(root, (str, os.PathLike)):
        raise D6StagingError("run: the source root must be an explicit path")
    cfg = _config(staging.config)
    synthetic, spec, envelope, _ = _check_config(cfg)
    profile = descriptor["profile"]
    design, seed_sha = _profile(cfg, profile, synthetic)
    if (synthetic != (hashes["panel"] == SYNTHETIC_PANEL) or envelope != descriptor["envelope"]
            or seed_sha != descriptor["seed_plan_sha256"] or design != descriptor["science"]["design"]):
        raise D6StagingError("run: config differs from the authorized descriptor")
    root, capsule, src_cfg = Path(root).absolute(), None, cfg
    if synthetic:
        data = _read_regular(root / FIXTURE_CAPSULE, "source-freeze capsule", METADATA_MAX_BYTES)
        if sha256_hex(data) != hashes["source_freeze_sha256"]:
            raise D6StagingError("run: source-freeze capsule differs from the descriptor source_freeze_sha256")
        capsule = _json_object(data, "source-freeze", METADATA_MAX_BYTES)
        recipe_sha = _qualification(cfg)[1]
        if hashes["fixture_recipe_sha256"] != recipe_sha:
            raise D6StagingError("run: qualification recipe differs from the descriptor")
        spec = _freeze(capsule, cfg, True, None, recipe_sha, hashes["config_sha256"])
        src_cfg = _fixture_cfg(cfg, capsule["source"])[0]
    metadata = (spec["calendar_sha256"], spec["assets_order_sha256"], spec["splits_sha256"])
    if (metadata != (descriptor["calendar_sha256"], descriptor["assets_sha256"], descriptor["splits_sha256"])
            or (capsule is not None and capsule["input_block_sha256"] != descriptor["input_block_sha256"])):
        raise D6StagingError("run: sealed source metadata or input blocks differ from the descriptor")
    return _Run(staging=staging, root=root, cfg=cfg, profile=profile, design_id=authority.design_id,
                descriptor=descriptor, spec=spec, src_cfg=src_cfg, capsule=capsule,
                prefix=_staged("seed plan", _seed_caps, cfg, profile)[0],
                rows=min(envelope["partition_rows_max"], envelope["scan_batch_rows_max"]))


def _role_block(run, role):
    if role not in run.blocks:
        if run.src is None:
            src, keys = inspect_sources(run.src_cfg, run.root), (*SIGNED_SOURCE_KEYS, *MANIFEST_SOURCE_KEYS)
            if run.capsule is not None and any(src["provenance"][key] != run.capsule["source"][key] for key in keys):
                raise D6StagingError("run: inspected sources differ from the sealed source-freeze capsule")
            run.src = src
        run.blocks[role] = role_block(run.src, role, run.descriptor["input_block_sha256"][role])
    return run.blocks[role]


def _refresh(staging, with_candidate=False):
    state = _inspect(staging.runs, staging.tag, staging.authority.descriptor, staging.authority.design_id,
                     with_candidate=with_candidate)
    keys = ("pin", "journal_sha256", "journal_entries", "stages", "committed", "phase_heads")
    if any(state[key] != getattr(staging, key) for key in keys):
        raise D6StagingError(f"staging of descriptor {staging.tag}: the journal changed since it was opened")
    staging.orphans = state["orphans"]
    return state


class _StageIO:
    def __init__(self, staging):
        what = f"staging of descriptor {staging.tag}"
        self.staging, self.fds, self.dirs = staging, [_open_dir(staging.runs, what)], {}
        try:
            self.fds.append(_dir_at(self.fds[0], staging.tag, what))
            if _pin(self.fds[1]) != staging.pin:
                raise D6StagingError(f"{what}: the tag directory changed since it was opened")
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        for fd in reversed(self.fds):
            os.close(fd)
        self.fds = []

    def _dir(self, stage, create=False):
        if stage not in self.dirs:
            if create:
                with contextlib.suppress(FileExistsError):
                    os.mkdir(stage, 0o700, dir_fd=self.fds[1])
                    os.fsync(self.fds[1])
            self.dirs[stage] = _dir_at(self.fds[1], stage, f"staging of descriptor {self.staging.tag}: {stage}")
            self.fds.append(self.dirs[stage])
        return self.dirs[stage]

    def read(self, rel):
        stage, _ = _staged_file(rel)
        data = _read_at(self._dir(stage), rel.partition("/")[2], rel, FILE_MAX)
        digest = self.staging.committed.get(rel)
        if digest is not None and (sha256_hex(data), len(data)) != digest:
            raise D6StagingError(f"{rel}: sha256 or size differs from the journal")
        return data

    def commit(self, stage, kind, files):
        staging = self.staging
        if stage not in staging.authority.phases:
            raise D6StagingError(f"staging: authority does not cover stage {stage!r}")
        digests = {rel: {"sha256": sha256_hex(data), "bytes": len(data)} for rel, data in files.items()}
        _check_marker(staging.stages, staging.committed, stage, kind, digests, "staging")
        directory = self._dir(stage, create=True)
        held = sorted(rel for rel in files if rel in staging.orphans)
        for rel in held:
            if self.read(rel) != files[rel]:
                raise D6StagingError(f"{rel}: in-flight orphan differs from the regenerated bytes; it is never "
                                     "accepted or overwritten")
        for rel in sorted(set(files) - set(held)):
            _publish(self.fds[0], f".{staging.tag}.{staging.authority.token}.part", directory,
                     rel.partition("/")[2], files[rel])
        return _write_marker(staging, {"stage": stage, "kind": kind, "files": digests})


def _upstream(staging, stage):
    index = STAGES.index(stage)
    return staging.authority.design_id if index == 0 else staging.committed[f"{STAGES[index - 1]}/{PHASE_FILE}"][0]


def _schedule(run, stage):
    if stage == "SETUP":
        return [{"name": role, "phase": stage, "family": None, "first": None, "count": None} for role in FRAME_ROLES]
    units = []
    for sub in STAGE_PARTITIONS[stage]:
        n = _staged(f"{stage} schedule", phase_size, run.cfg, run.profile, sub)
        for family in tuple(FAMILY_CODES) if sub in DIRECTION_PHASES else (None,):
            code = 0 if family is None else FAMILY_CODES[family]
            for first in range(0, n, run.rows):
                count = min(run.rows, n - first)
                units.append({"name": f"{sub}-{code}-{first:05d}-{count:04d}", "phase": sub, "family": family,
                              "first": first, "count": count})
    return units


def _resume_point(staging, stage, units):
    names = [unit["name"] for unit in units]
    sidecars = (rel for rel in staging.committed if rel.startswith(f"{stage}/") and rel.endswith(".json"))
    done = [stem for _, stem in map(_staged_file, sidecars) if stem is not None]
    if done != names[:len(done)]:
        raise D6StagingError(f"{stage}: committed partitions are not a prefix of the deterministic schedule")
    if stage in staging.stages:
        if len(done) != len(names):
            raise D6StagingError(f"{stage}: a closed phase lacks scheduled partitions")
        return len(done)
    pending = {_staged_file(rel)[1] for rel in staging.orphans}
    if pending and pending != {names[len(done)] if len(done) < len(names) else None}:
        raise D6StagingError(f"{sorted(staging.orphans)[0]}: in-flight orphan is not the next scheduled unit")
    return len(done)


def _hex_rows(values):
    return np.frombuffer(bytes.fromhex("".join(values)), dtype=np.uint8).reshape(len(values), 32)


def _hex_tuple(array):
    return tuple(row.tobytes().hex() for row in array)


def _typed(arrays, spec, what):
    if [(name, (array.dtype.str, array.shape)) for name, array in arrays.items()] != list(spec.items()):
        raise D6StagingError(f"{what}: arrays differ from the typed partition spec")
    return npz_bytes(arrays)


def _record_spec(sub, count, cells):
    spec = _partition_spec(count, cells, sub in DIRECTION_PHASES, _phase(sub)[4])
    if _phase(sub)[3] is None:
        del spec["first"]
    return spec


def _frame_spec(role):
    shapes = {"mean": (N_ASSETS,), "center": (N_ASSETS,), "sigma": (N_ASSETS, N_ASSETS), "shrinkage": (1,),
              "lam": (N_ASSETS,), "vectors": (N_ASSETS, N_ASSETS), "whitening": (N_ASSETS, K)}
    return {name: (F8, shapes[name]) for name, key in FRAME_ARRAYS if key != "W" or role == "FIT"}


def _sidecar(run, upstream, npz, spec, names, **fields):
    side = {"schema_version": SCHEMA_VERSION, "design_id": run.design_id, "upstream_sha256": upstream,
            "npz_sha256": sha256_hex(npz), **fields,
            "arrays": {name: [spec[name][0], list(spec[name][1])] if name in spec else None for name in names}}
    return canonical_json(_closed(side, SIDECAR_KEYS, "partition sidecar"))


def _encode_frame(run, role, frame, upstream):
    expected = role, run.descriptor["input_block_sha256"][role], run.spec["blocks"][role]["dates_sha256"]
    if type(frame) is not dict or (frame.get("role"), frame.get("block_sha256"), frame.get("dates_sha256")) != expected:
        raise D6StagingError(f"SETUP/{role}: frame role or block differs from the sealed input")
    spec = _frame_spec(role)
    npz = _typed({name: np.array([frame[key]], dtype=F8) if key == "shrinkage" else frame[key]
                  for name, key in FRAME_ARRAYS if key in frame}, spec, f"SETUP/{role}")
    digest = canonical_sha256(frame)
    return npz, _sidecar(run, upstream, npz, spec, [name for name, _ in FRAME_ARRAYS], phase="SETUP",
                         source_block_id=role, source_dates_sha256=frame["dates_sha256"], seed_role=None,
                         family_code=None, first_replicate=None, count=None,
                         fit_sha256=digest if role == "FIT" else None, ref_sha256=digest if role == "REF" else None,
                         effective_cell_ids=None, calibration_ids=None, pairing_sha256=None)


def _reload_frame(run, role, npz):
    arrays = npz_arrays(npz, _frame_spec(role))
    _, a, b, start, end = SIGNED_BLOCKS[role]
    frame = {"role": role, "rows": [a, b], "dates": [start, end],
             "dates_sha256": run.spec["blocks"][role]["dates_sha256"],
             "block_sha256": run.descriptor["input_block_sha256"][role], "mean": arrays["mean"],
             "center": arrays["center"], "sigma": arrays["sigma"], "shrinkage": float(arrays["shrinkage"][0]),
             "lam": arrays["lam"], "V": arrays["vectors"]}
    if not (frame["lam"] > 0).all():
        raise ValueError(f"{role}: frame spectrum is not positive")
    if role == "FIT":
        frame["W"] = arrays["whitening"]
        if not np.array_equal(frame["W"], frame["V"][:, RESIDUAL] / np.sqrt(frame["lam"][RESIDUAL])):
            raise ValueError("FIT whitening differs from its sealed spectrum")
    if frame["center"].any() or not 0 <= frame["shrinkage"] <= 1:
        raise ValueError(f"{role}: monitoring center or shrinkage outside the D6 frame contract")
    return frame


def _record_arrays(record):
    lineage = record["lineage"]
    arrays = {"maxima": record["maxima"], "first": record["first"], "mask_bits": record["mask_bits"],
              "start_abs": lineage["start_abs"], "start_stratum": lineage["start_stratum"],
              "sign_sha256": _hex_rows(lineage["sign_sha256"]), "noise_sha256": _hex_rows(lineage["noise_sha256"]),
              "delta": lineage.get("delta")}
    if "delta" in lineage:
        arrays["delta_sha256"] = _hex_rows(lineage["delta_sha256"])
    return {name: array for name, array in arrays.items() if array is not None}


def _encode_record(run, unit, record, plan, calibration, upstream, alt=None):
    sub, family, first, count = (unit[key] for key in ("phase", "family", "first", "count"))
    seed_role, lineage, directed = _phase(sub)[0], record["lineage"], sub in DIRECTION_PHASES
    if lineage is None or (record["phase"], record["family"], record["indices"]) != (
            sub, family, tuple(range(first, first + count))):
        raise D6StagingError(f"{unit['name']}: record phase, family or replicate slice differs from the schedule")
    if (sub == "ALT") != (alt is not None):
        raise D6StagingError(f"{unit['name']}: ALT, and only ALT, is encoded on the verified seal and prefix")
    spec = _record_spec(sub, count, len(plan["cells"]))
    npz = _typed(_record_arrays(record), spec, unit["name"])
    calibration_ids = None if calibration is None else [row["calibration_id"] for row in calibration["calibrations"]]
    if alt is not None:
        pairing = _alt_pairing_sha256(unit, record, alt)
    else:
        pairing = canonical_sha256(_pairing_rows(record["indices"], lineage)) if directed else None
    return npz, _sidecar(
        run, upstream, npz, spec, RECORD_ARRAYS, phase=sub, source_block_id=seed_role,
        source_dates_sha256=lineage["source_dates_sha256"], seed_role=seed_role,
        family_code=0 if family is None else FAMILY_CODES[family], first_replicate=first, count=count,
        fit_sha256=lineage["fit_sha256"], ref_sha256=lineage["ref_sha256"] if directed else None,
        effective_cell_ids=[cell["cell_id"] for cell in plan["cells"]], calibration_ids=calibration_ids,
        pairing_sha256=pairing)


def _reload_record(run, unit, npz, plan, calibration, frames, alt=None):
    sub, family, first, count = (unit[key] for key in ("phase", "family", "first", "count"))
    seed_role, indices = _phase(sub)[0], tuple(range(first, first + count))
    if (sub == "ALT") != (alt is not None):
        raise D6StagingError(f"{unit['name']}: ALT, and only ALT, is reloaded on the verified seal and prefix")
    arrays = npz_arrays(npz, _record_spec(sub, count, len(plan["cells"])))
    lineage = {"seed_role": seed_role, "source_block_id": seed_role,
               "source_block_sha256": run.descriptor["input_block_sha256"][seed_role],
               "source_dates_sha256": run.spec["blocks"][seed_role]["dates_sha256"],
               "fit_sha256": canonical_sha256(frames["fit"]), "seed_prefix": run.prefix,
               "start_abs": arrays["start_abs"], "start_stratum": arrays["start_stratum"],
               "sign_sha256": _hex_tuple(arrays["sign_sha256"]), "noise_sha256": _hex_tuple(arrays["noise_sha256"])}
    if sub in DIRECTION_PHASES:
        delta, digests = arrays["delta"], _hex_tuple(arrays["delta_sha256"])
        if digests != tuple(sha256_hex(np.ascontiguousarray(row, dtype=F8).tobytes()) for row in delta):
            raise ValueError(f"{unit['name']}: translation digests differ from the stored translations")
        lineage.update(ref_sha256=canonical_sha256(frames["ref"]), delta=delta, delta_sha256=digests,
                       direction_words=tuple(_key_words(run.prefix, (seed_role, "DIRECTION", family), i)
                                             for i in indices))
    if alt is not None:
        prefix = alt["prefix"]
        provenance = {"block_sha256": lineage["source_block_sha256"], "dates_sha256": lineage["source_dates_sha256"]}
        paired = _check_prefix(prefix, plan, calibration, provenance, lineage["fit_sha256"], run.cfg, run.profile,
                               indices)
        if _pairing_rows(indices, lineage) != paired:
            raise ValueError(f"{unit['name']}: ALT starts, signs or noise differ from the sealed ALT_NULL prefix")
        lineage.update(prefix_sha256=prefix["prefix_sha256"], seal_sha256=prefix["seal_sha256"])
    record = {"schema_version": SCHEMA_VERSION, "phase": sub, "family": family, "plan_sha256": plan["sha256"],
              "calibration_sha256": None if calibration is None else calibration["sha256"], "indices": indices,
              "cells": _cell_keys(plan), "h": _phase_thresholds(sub, plan, calibration),
              "maxima": arrays["maxima"], "first": arrays.get("first"), "mask_bits": arrays.get("mask_bits"),
              "lineage": lineage}
    _check_record(record, plan, calibration)
    return record


def _produce(run, unit, plan, calibration, frames, alt=None):
    if unit["phase"] == "SETUP":
        return fit_frame(*_role_block(run, unit["name"]), unit["name"])
    sub, indices = unit["phase"], tuple(range(unit["first"], unit["first"] + unit["count"]))
    if (sub == "ALT") != (alt is not None):
        raise D6StagingError(f"{unit['name']}: ALT, and only ALT, draws after the verified seal and prefix")
    block, provenance = _role_block(run, _phase(sub)[0])
    return cohort_batch(block, provenance, frames["fit"], run.cfg, run.profile, sub, indices, plan,
                        calibration=calibration, ref=frames["ref"] if sub in DIRECTION_PHASES else None,
                        family=unit["family"], prefix=None if alt is None else alt["prefix"])


def _encode(run, unit, item, plan, calibration, upstream, alt=None):
    if unit["phase"] == "SETUP":
        return _encode_frame(run, unit["name"], item, upstream)
    return _encode_record(run, unit, item, plan, calibration, upstream, alt)


def _derive(run, stage, found, plan, thresholds):
    if stage == "SETUP":
        return {"ref": found["SETUP"]["REF"], "fit": found["SETUP"]["FIT"]}, None
    if stage == "DEV":
        choice = dev_choice(thresholds, found["DEV_ALT"], run.cfg, run.profile)
        body = {"thresholds": thresholds, "choice": choice, "plan": effective_plan(choice)}
        result = {"records": {"DEV_NULL": found["DEV_NULL"], "DEV_ALT": found["DEV_ALT"]}, **body}
    else:
        body = {"plan": plan, "calibration": calibrate_cal(found["CAL"], plan, run.cfg, run.profile)}
        result = {"records": found["CAL"], **body}
    derived = canonical_json({"schema_version": SCHEMA_VERSION, "object": f"{stage.lower()}_derived",
                              "design_id": run.design_id, **body})
    return result, derived


def _drive(run, io, stage, admit=None):
    alt = _alt_context(run, io) if stage == "ALT" else None
    staging, units = run.staging, _schedule(run, stage)
    done, closed = _resume_point(staging, stage, units), stage in staging.stages
    frames = None if stage == "SETUP" else _load(run, io, "SETUP")
    plan = None if stage == "SETUP" else dev_plan() if stage == "DEV" else _load(run, io, "DEV")["plan"]
    cal = _load(run, io, "CAL")["calibration"] if stage in NULL_PHASES or alt is not None else None
    chain, entries, thresholds = _upstream(staging, stage), [], None
    found = {"SETUP": {}, "DEV_NULL": [], "DEV_ALT": {family: [] for family in FAMILY_CODES}, "CAL": [],
             **{phase: [] for phase in NULL_PHASES}, "ALT": {family: [] for family in FAMILY_CODES}}
    for index, unit in enumerate(units):
        sub, family = unit["phase"], unit["family"]
        if sub == "DEV_ALT" and thresholds is None:
            thresholds = dev_thresholds(found["DEV_NULL"], run.cfg, run.profile)
        calibration = thresholds if sub == "DEV_ALT" else cal
        rels = [f"{stage}/{unit['name']}.{ext}" for ext in PARTITION_EXTS]
        if index < done:
            side, npz = (io.read(rel) for rel in rels)
            item = (_staged(rels[1], _reload_frame, run, unit["name"], npz) if sub == "SETUP"
                    else _staged(rels[1], _reload_record, run, unit, npz, plan, calibration, frames, alt))
            if _encode(run, unit, item, plan, calibration, chain, alt) != (npz, side):
                raise D6StagingError(f"{rels[0]}: committed partition differs from its canonical lineage re-encoding")
        else:
            if admit is not None and admit(stage, unit["name"]) is not True:
                return {"closed": False, "next": unit["name"]}
            item = _produce(run, unit, plan, calibration, frames, alt)
            npz, side = _encode(run, unit, item, plan, calibration, chain, alt)
            io.commit(stage, "partition", {rels[0]: side, rels[1]: npz})
        if sub == "SETUP":
            found[sub][unit["name"]] = item
        else:
            (found[sub] if family is None else found[sub][family]).append(item)
        entries.append({**{key: unit[key] for key in ("name", "phase", "family", "first", "count")},
                        "npz_sha256": sha256_hex(npz), "json_sha256": sha256_hex(side)})
        chain = sha256_hex(side)
    if alt is not None:
        result, derived = _derive_alt(run, found["ALT"], plan, cal, alt)
    else:
        result, derived = (_derive_null(run, stage, found[stage], plan, cal) if stage in NULL_PHASES
                           else _derive(run, stage, found, plan, thresholds))
    phase = canonical_json({"schema_version": SCHEMA_VERSION, "design_id": run.design_id, "phase": stage,
                            "upstream_sha256": _upstream(staging, stage), "partitions": entries,
                            "derived_sha256": None if derived is None else sha256_hex(derived)})
    files = {f"{stage}/{PHASE_FILE}": phase}
    if derived is not None:
        files[f"{stage}/{DERIVED_FILE}"] = derived
    if not closed:
        io.commit(stage, "phase", files)
    elif any(io.read(rel) != data for rel, data in files.items()):
        raise D6StagingError(f"{stage}: closed phase files differ from the replayed partitions and derived objects")
    return {**result, "closed": True, "next": None, "phase_sha256": sha256_hex(phase)}


def _load(run, io, stage):
    if stage not in run.loaded:
        if stage not in run.staging.stages:
            raise D6StagingError(f"{stage} is not a closed phase of this staging")
        run.loaded[stage] = _drive(run, io, stage)
    return run.loaded[stage]


def _derive_null(run, stage, records, plan, calibration):
    records = tuple(records)
    result = {"records": records,
              "block": null_block(records, plan, calibration, run.src_cfg, run.profile, stage)}
    if stage == "ALT_NULL":
        digest = alt_null_prefix_sha256(records, plan, calibration, run.cfg, run.profile)
        result.update(alt_null_prefix_sha256=digest, n_alt=phase_size(run.cfg, run.profile, "ALT"))
    return result, None


def _stored_seal(io, staging, descriptor, design_id):
    what = f"staging of descriptor {staging.tag}: {PRE_ALT_DIR}"
    if tuple(staging.stages[:len(PRE_ALT_STAGES)]) != PRE_ALT_STAGES:
        raise D6StagingError(f"{what}: a pre-ALT seal needs the five closed pre-ALT phases")
    binding = _pre_alt_binding(descriptor, design_id, staging.committed, staging.phase_heads["ALT_NULL"])
    request = seal = None
    try:
        os.stat(PRE_ALT_DIR, dir_fd=io.fds[1], follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        directory = _dir_at(io.fds[1], PRE_ALT_DIR, what)
        try:
            request, seal = _check_pre_alt(directory, what, binding)
        finally:
            os.close(directory)
    if seal is None:
        raise D6StagingError(f"{what}: ALT needs the accepted pre-ALT seal of the five closed phases; none is "
                             "committed")
    return {"seal_sha256": sha256_hex(seal), "request_sha256": sha256_hex(request),
            "request": json.loads(request), "seal": json.loads(seal)}


def _alt_context(run, io):
    stored = _stored_seal(io, run.staging, run.descriptor, run.design_id)
    request, alt_null = stored["request"], _load(run, io, "ALT_NULL")
    plan, calibration = _load(run, io, "DEV")["plan"], _load(run, io, "CAL")["calibration"]
    prefix = alt_prefix(alt_null["records"], plan, calibration, run.cfg, run.profile,
                        seal_sha256=stored["seal_sha256"])
    if not prefix["prefix_sha256"] == alt_null["alt_null_prefix_sha256"] == request["alt_null_prefix_sha256"]:
        raise D6StagingError("ALT: the sealed data-only ALT_NULL prefix differs from the verified ALT_NULL records")
    data = io.read(f"ALT_NULL/{PHASE_FILE}")
    if not sha256_hex(data) == alt_null["phase_sha256"] == request["phases"]["ALT_NULL"]:
        raise D6StagingError("ALT: the ALT_NULL phase differs from the phase hash bound by the seal")
    partitions = {entry["first"]: {key: entry[key] for key in ALT_NULL_PARTITION_KEYS}
                  for entry in json.loads(data)["partitions"]}
    return {"prefix": prefix, "partitions": partitions, "seal_sha256": stored["seal_sha256"]}


def _alt_null_partition(unit, alt):
    part, end = alt["partitions"].get(unit["first"]), unit["first"] + unit["count"]
    if part is None or not (unit["count"] == part["count"]
                            or (end == alt["prefix"]["n_alt"] and unit["count"] < part["count"])):
        raise D6StagingError(f"{unit['name']}: ALT slice is not aligned on one sealed ALT_NULL partition")
    return part


def _alt_pairing_sha256(unit, record, alt):
    prefix, lineage = alt["prefix"], record["lineage"]
    linked = (lineage.get("prefix_sha256"), lineage.get("seal_sha256"))
    if linked != (prefix["prefix_sha256"], prefix["seal_sha256"]):
        raise D6StagingError(f"{unit['name']}: ALT record is not linked to the verified seal and data-only prefix")
    return canonical_sha256({"alt_null_partition": _alt_null_partition(unit, alt),
                             "prefix_sha256": prefix["prefix_sha256"],
                             "delta_sha256": canonical_sha256(lineage["delta_sha256"]),
                             "pairing_sha256": canonical_sha256(_pairing_rows(record["indices"], lineage))})


def _derive_alt(run, found, plan, calibration, alt):
    records = {family: tuple(found[family]) for family in FAMILY_CODES}
    families = {family: alt_family(records[family], plan, calibration, alt["prefix"], run.src_cfg, run.profile,
                                   family) for family in FAMILY_CODES}
    return {"prefix": alt["prefix"], "seal_sha256": alt["seal_sha256"], "records": records,
            "families": families}, None


def _publish_pre_alt(io, scratch, data, what):
    os.mkdir(scratch, 0o700, dir_fd=io.fds[0])
    directory = None
    try:
        directory = _dir_at(io.fds[0], scratch, what)
        _write_new(PRE_ALT_REQUEST, data, dir_fd=directory)
        os.fsync(directory)
        os.rename(scratch, PRE_ALT_DIR, src_dir_fd=io.fds[0], dst_dir_fd=io.fds[1])
    except Exception:
        if directory is not None:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(PRE_ALT_REQUEST, dir_fd=directory)
        with contextlib.suppress(FileNotFoundError):
            os.rmdir(scratch, dir_fd=io.fds[0])
        raise
    finally:
        if directory is not None:
            os.close(directory)
    os.fsync(io.fds[1])
    os.fsync(io.fds[0])


def _write_pre_alt_request(run, io):
    staging = run.staging
    for stage in PRE_ALT_STAGES:
        _load(run, io, stage)
    alt_null = run.loaded["ALT_NULL"]
    binding = _pre_alt_binding(run.descriptor, run.design_id, staging.committed, staging.phase_heads["ALT_NULL"])
    data = canonical_json({**binding["request"], "alt_null_prefix_sha256": alt_null["alt_null_prefix_sha256"]})
    if len(data) >= PRE_ALT_MAX_BYTES:
        raise D6StagingError("PRE_ALT request reaches its size bound")
    what = f"staging of descriptor {staging.tag}: {PRE_ALT_DIR}"
    try:
        os.stat(PRE_ALT_DIR, dir_fd=io.fds[1], follow_symlinks=False)
    except FileNotFoundError:
        _publish_pre_alt(io, f".{staging.tag}.{uuid.uuid4().hex}.pre_alt", data, what)
        return sha256_hex(data)
    directory = _dir_at(io.fds[1], PRE_ALT_DIR, what)
    try:
        if _check_pre_alt(directory, what, binding)[0] != data:
            raise D6StagingError(f"{what}/{PRE_ALT_REQUEST}: request differs from the five closed phases and the "
                                 "ALT_NULL completion head; it is never overwritten")
    finally:
        os.close(directory)
    return sha256_hex(data)


def accept_pre_alt_seal(staging, raw_bytes):
    """Commit the independent auditor's exact PRE_ALT seal before any ALT partition is staged."""
    if type(staging) is not Staging:
        raise D6StagingError("accept_pre_alt_seal: an opened Staging is required")
    if "ALT" not in staging.authority.phases:
        raise D6StagingError("accept_pre_alt_seal: authority does not cover stage ALT")
    if type(raw_bytes) is not bytes:
        raise D6StagingError("accept_pre_alt_seal: the seal is accepted as raw bytes only")
    _refresh(staging)
    if tuple(staging.stages) != PRE_ALT_STAGES:
        raise D6StagingError(f"accept_pre_alt_seal: a seal follows the five closed pre-ALT phases and precedes the "
                             f"ALT phase marker, not {tuple(staging.stages)}")
    if any(rel.startswith("ALT/") for rel in itertools.chain(staging.committed, staging.orphans)):
        raise D6StagingError("accept_pre_alt_seal: a seal precedes any ALT partition")
    descriptor = _authority_descriptor(staging.authority)
    binding = _pre_alt_binding(descriptor, staging.authority.design_id, staging.committed,
                               staging.phase_heads["ALT_NULL"])
    if binding["seal"]["auditor_sha256"] is None:
        raise D6StagingError(f"accept_pre_alt_seal: no independent auditor was pinned under {AUDITOR_REL} at "
                             "describe time; a seal is never accepted without that pin")
    what = f"staging of descriptor {staging.tag}: {PRE_ALT_DIR}"
    with _StageIO(staging) as io:
        try:
            os.stat(PRE_ALT_DIR, dir_fd=io.fds[1], follow_symlinks=False)
        except FileNotFoundError as exc:
            raise D6StagingError(f"{what}: no pre-ALT request to seal; rerun ALT_NULL or ALT to recover it") from exc
        directory = _dir_at(io.fds[1], PRE_ALT_DIR, what)
        try:
            request, stored = _check_pre_alt(directory, what, binding)
            rel = f"{what}/{PRE_ALT_SEAL}"
            if stored is not None:
                raise D6StagingError(f"{rel}: a seal is already committed; it is never replaced")
            check_pre_alt_seal(raw_bytes, request, binding, rel)
            _publish(io.fds[0], f".{staging.tag}.{uuid.uuid4().hex}.pre_alt_seal", directory,
                     PRE_ALT_SEAL, raw_bytes)
            if _check_pre_alt(directory, what, binding)[1] != raw_bytes:
                raise D6StagingError(f"{rel}: the committed seal differs from the accepted bytes")
        finally:
            os.close(directory)
    _refresh(staging)
    return sha256_hex(raw_bytes)


def verify_pre_alt_seal(staging):
    """Read-only re-verification of the committed pre-ALT seal; returns its raw SHA-256 and the verified objects."""
    if type(staging) is not Staging:
        raise D6StagingError("verify_pre_alt_seal: an opened Staging is required")
    _refresh(staging)
    with _StageIO(staging) as io:
        return _stored_seal(io, staging, _authority_descriptor(staging.authority), staging.authority.design_id)



def run_phase(staging, phase, root, *, admit=None):
    """Run an authorized phase, skipping verified partitions and admitting each new unit individually."""
    if type(staging) is not Staging:
        raise D6StagingError("run_phase: an opened Staging is required")
    if type(phase) is not str or phase not in STAGES:
        raise D6StagingError(f"run_phase: unsupported stage {phase!r}")
    if phase not in staging.authority.phases:
        raise D6StagingError(f"run_phase: authority does not cover stage {phase}")
    reentry = phase == PRE_ALT_STAGES[-1] and tuple(staging.stages) == PRE_ALT_STAGES
    if not reentry and (len(staging.stages) >= len(STAGES) or phase != STAGES[len(staging.stages)]):
        raise D6StagingError(f"run_phase: stage {phase} is out of order after the completed stages {staging.stages}")
    if admit is not None and not callable(admit):
        raise D6StagingError("run_phase: admit must be None or a partition-boundary admission callable")
    if phase not in RUN_STAGES:
        raise D6StagingError(f"run_phase: stage {phase} belongs to a follow-on controller slice")
    _refresh(staging)
    run = _run_context(staging, root)
    with _StageIO(staging) as io:
        if phase == "ALT":
            _write_pre_alt_request(run, io)
        result = _drive(run, io, phase, admit)
        if result["closed"] and phase == PRE_ALT_STAGES[-1]:
            run.loaded[phase] = result
            _write_pre_alt_request(run, io)
    return {"stage": phase, "closed": result["closed"], "next": result["next"],
            "phase_sha256": result.get("phase_sha256"), "journal_sha256": staging.journal_sha256,
            "journal_entries": staging.journal_entries}


def load_phase(staging, phase, root):
    """Load a closed phase and reconstruct its scientific objects from the committed partitions."""
    if type(staging) is not Staging:
        raise D6StagingError("load_phase: an opened Staging is required")
    if type(phase) is not str or phase not in RUN_STAGES:
        raise D6StagingError(f"load_phase: unsupported stage {phase!r}")
    if phase not in staging.stages:
        raise D6StagingError(f"load_phase: {phase} is not a closed phase of this staging")
    _refresh(staging)
    run = _run_context(staging, root)
    with _StageIO(staging) as io:
        return _load(run, io, phase)


def _candidate_tree(final, what):
    rel = f"{what}/{CANDIDATE_DIR}"
    directory = _dir_at(final, CANDIDATE_DIR, rel)
    try:
        names = set(os.listdir(directory))
        extra, missing = sorted(names - set(CANDIDATE_FILES)), sorted(set(CANDIDATE_FILES) - names)
        if extra:
            raise D6StagingError(f"{rel}: unexpected path {extra[0]!r}")
        if missing:
            raise D6StagingError(f"{rel}: missing candidate file {missing[0]!r}")
        files = {name: _read_at(directory, name, f"{rel}/{name}", FILE_MAX, single_link=True)
                 for name in CANDIDATE_FILES}
        if any(not data for data in files.values()):
            raise D6StagingError(f"{rel}: candidate files must be nonempty")
        return files
    finally:
        os.close(directory)


def _phase_files(root, committed, what):
    phases = {}
    for stage in RUN_STAGES:
        rel = f"{stage}/{PHASE_FILE}"
        if rel not in committed:
            raise D6StagingError(f"{what}: {rel} is not a committed phase record")
        directory = _dir_at(root, stage, f"{what}: {stage}")
        try:
            phases[stage] = _read_at(directory, PHASE_FILE, rel, FILE_MAX)
        finally:
            os.close(directory)
        if (sha256_hex(phases[stage]), len(phases[stage])) != committed[rel]:
            raise D6StagingError(f"{rel}: sha256 or size differs from the journal")
    return phases


def _realization_bytes(design_id, phases):
    if not _is_hex(design_id) or type(phases) is not dict or tuple(phases) != RUN_STAGES:
        raise D6StagingError(f"realization: the design_id and the raw {PHASE_FILE} bytes of {list(RUN_STAGES)} "
                             "are required in order")
    items, upstream = [], design_id
    for stage, data in phases.items():
        rel = f"{stage}/{PHASE_FILE}"
        body = _closed(_json_object(data, rel, FILE_MAX), PHASE_RECORD_KEYS, rel)
        parts, derived = body["partitions"], body["derived_sha256"]
        if canonical_json(body) != data:
            raise D6StagingError(f"{rel}: not the canonical JSON of its phase record")
        if (body["schema_version"], body["design_id"], body["phase"], body["upstream_sha256"]) != (
                SCHEMA_VERSION, design_id, stage, upstream):
            raise D6StagingError(f"{rel}: schema, design, phase or upstream link breaks the SETUP..ALT chain")
        if (type(parts) is not list or not parts
                or not all(type(part) is dict and set(part) == PARTITION_RECORD_KEYS
                           and type(part["name"]) is str and _partition_stem(stage, part["name"])
                           and _is_hex(part["npz_sha256"]) and _is_hex(part["json_sha256"]) for part in parts)
                or len({part["name"] for part in parts}) != len(parts)
                or (derived is not None) != (stage in DERIVED_STAGES) or not (derived is None or _is_hex(derived))):
            raise D6StagingError(f"{rel}: payload or derived digests are malformed")
        upstream = sha256_hex(data)
        items.append({"phase": stage, "phase_sha256": upstream,
                      "payload_sha256": [part["npz_sha256"] for part in parts], "derived_sha256": derived})
    return canonical_json({"schema_version": SCHEMA_VERSION, "object": REALIZATION_OBJECT, "design_id": design_id,
                           "phases": items})


def _file_digests(files):
    return {name: {"sha256": sha256_hex(files[name]), "bytes": len(files[name])} for name in CANDIDATE_FILES}


def _candidate_body(candidate, design_id, what):
    if not _is_hex(design_id):
        raise D6StagingError(f"{what}: the expected design_id is a hex SHA-256")
    body = _closed(_json_object(candidate, what, CANDIDATE_MAX_BYTES), CANDIDATE_KEYS, what)
    if canonical_json(body) != candidate:
        raise D6StagingError(f"{what}: not the canonical JSON of its candidate binding")
    if (body["schema_version"], body["object"], body["design_id"]) != (SCHEMA_VERSION, CANDIDATE_OBJECT, design_id):
        raise D6StagingError(f"{what}: schema_version, object or design_id differs from this D6 design")
    return body


def check_candidate(candidate, files, *, design_id, phases):
    """Verify a canonical candidate against its exact files and journaled scientific phases."""
    what = f"{STAGES[-1]}/{CANDIDATE_FILE}"
    body = _candidate_body(candidate, design_id, what)
    if (type(files) is not dict or set(files) != set(CANDIDATE_FILES)
            or not all(type(data) is bytes and 0 < len(data) < FILE_MAX for data in files.values())):
        raise D6StagingError(f"{what}: the candidate tree holds exactly {list(CANDIDATE_FILES)} as bounded bytes")
    if canonical_json(body["files"]) != canonical_json(_file_digests(files)):
        raise D6StagingError(f"{what}: files differ from the exact sha256 digests and sizes of the candidate tree")
    realization_id = body["realization_id"]
    if files[REALIZATION_FILE] != _realization_bytes(design_id, phases):
        raise D6StagingError(f"{what}: {REALIZATION_FILE} differs from the canonical realization of SETUP..ALT")
    if realization_id != sha256_hex(files[REALIZATION_FILE]):
        raise D6StagingError(f"{what}: realization_id differs from the SHA-256 of {REALIZATION_FILE}")
    for name in TABLES:
        rel = f"{CANDIDATE_DIR}/{name}"
        rows = _staged(rel, read_fair, name, files[name])
        if not rows or {tuple(row[key] for key in FAIR_LINEAGE) for row in rows} != {
                (SCHEMA_VERSION, design_id, realization_id)}:
            raise D6StagingError(f"{rel}: a FAIR table is nonempty and binds this design and realization only")
        rest = [{key: value for key, value in row.items() if key not in FAIR_LINEAGE} for row in rows]
        if _staged(rel, fair_bytes, name, rest, design_id=design_id, realization_id=realization_id) != files[name]:
            raise D6StagingError(f"{rel}: not the canonical FAIR rendering of its own rows")
    manifest = _staged(MANIFEST_FILE, export_manifest, {name: files[name] for name in TABLES})
    if canonical_json(manifest) != files[MANIFEST_FILE]:
        raise D6StagingError(f"{what}: {MANIFEST_FILE} differs from the sealed manifest of the FAIR tables")
    if body["manifest_sha256"] != sha256_hex(files[MANIFEST_FILE]):
        raise D6StagingError(f"{what}: manifest_sha256 differs from the SHA-256 of {MANIFEST_FILE}")
    return body


def _staged_candidate(root, final, what, design_id, committed, present, *, sealed=None, destination=None):
    if not present:
        return None, None
    intent = PUBLICATION_FILE in present
    if intent and CANDIDATE_FILE not in present:
        raise D6StagingError(f"{what}/{PUBLICATION_FILE}: a publication intent without its {CANDIDATE_FILE} binding")
    if CANDIDATE_DIR not in present and not intent:
        raise D6StagingError(f"{what}/{CANDIDATE_FILE}: a candidate binding without its {CANDIDATE_DIR} tree")
    files = _candidate_tree(final, what) if CANDIDATE_DIR in present else None
    if CANDIDATE_FILE not in present:
        return None, None
    data = _read_at(final, CANDIDATE_FILE, f"{what}/{CANDIDATE_FILE}", CANDIDATE_MAX_BYTES)
    phases = _phase_files(root, committed, what)
    if files is None:
        body = _published_candidate(data, design_id, phases)
    else:
        body = check_candidate(data, files, design_id=design_id, phases=phases)
    candidate = {"candidate_sha256": sha256_hex(data), "candidate": body, "files": files}
    if not intent:
        return candidate, None
    rel = f"{what}/{PUBLICATION_FILE}"
    if sealed is None:
        raise D6StagingError(f"{rel}: a publication intent requires the verified PRE_ALT seal")
    publication = _check_publication(_read_at(final, PUBLICATION_FILE, rel, PUBLICATION_MAX_BYTES), data,
                                     design_id, destination, *sealed, what=rel)
    publication.update(candidate=data, body=body, moved=files is None)
    if files is not None:
        return candidate, publication
    upstream = committed[f"{RUN_STAGES[-1]}/{PHASE_FILE}"][0]
    publication["phase"] = _final_phase(design_id, upstream, _final_bytes(body))
    return None, publication


def _background_rows(run, loaded, phase):
    plan, calibration = loaded["DEV"]["plan"], loaded["CAL"]["calibration"]
    if phase == "DEV_NULL":
        records, plan, calibration = loaded["DEV"]["records"]["DEV_NULL"], dev_plan(), None
    elif phase == "CAL":
        records, calibration = loaded["CAL"]["records"], None
    else:
        records = loaded[phase]["records"]
    what, cfg, fit = f"{phase} background", run.src_cfg, loaded["SETUP"]["fit"]
    block, provenance = _staged(what, _role_block, run, PHASES[phase][0])
    keep = _tail_keep(_staged(what, phase_size, cfg, run.profile, phase) * HORIZON * K)
    batches, tail = [], np.empty(0, dtype=np.float64)
    for record in records:
        batch = _staged(what, background_batch, record, plan, calibration, block, provenance, fit, cfg, run.profile)
        tail = abs_tail(np.concatenate([tail, batch["abs_tail"]]), keep)
        batches.append({**batch, "abs_tail": np.empty(0, dtype=np.float64)})
    if batches:
        batches[-1]["abs_tail"] = tail
    return _staged(what, background_summary, batches, cfg, run.profile, phase)


def _compose_candidate(run, io):
    loaded = {stage: _load(run, io, stage) for stage in RUN_STAGES}
    phases = {stage: io.read(f"{stage}/{PHASE_FILE}") for stage in RUN_STAGES}
    if any(sha256_hex(phases[stage]) != loaded[stage]["phase_sha256"] for stage in RUN_STAGES):
        raise D6StagingError("FINAL: a journaled phase record differs from its replayed science")
    realization = _realization_bytes(run.design_id, phases)
    realization_id = sha256_hex(realization)
    setup, dev, cal = loaded["SETUP"], loaded["DEV"], loaded["CAL"]
    plan, calibration, cfg, profile = dev["plan"], cal["calibration"], run.src_cfg, run.profile

    def compose(background):
        nulls = (cal_block(cal["records"], plan, calibration, cfg, profile), loaded["HOLD"]["block"],
                 loaded["ALT_NULL"]["block"])
        return inference_tables(dev_thresholds=dev["thresholds"], dev=dev["choice"], plan=plan, cal=calibration,
                                null_blocks=nulls, alt_blocks=loaded["ALT"]["families"], ref=setup["ref"],
                                fit=setup["fit"], cfg=cfg, profile=profile, background=background)

    background = tuple(_background_rows(run, loaded, phase) for phase in BACKGROUND_PHASES)
    tables = _staged("FINAL tables", compose, background)
    if tuple(tables) != tuple(TABLES):
        raise D6StagingError(f"FINAL tables must be exactly {list(TABLES)} in order")
    files = {name: _staged(f"{CANDIDATE_DIR}/{name}", fair_bytes, name, tables[name], design_id=run.design_id,
                           realization_id=realization_id) for name in TABLES}
    files[MANIFEST_FILE] = canonical_json(_staged(MANIFEST_FILE, export_manifest, dict(files)))
    files[REALIZATION_FILE] = realization
    body = {"schema_version": SCHEMA_VERSION, "object": CANDIDATE_OBJECT, "design_id": run.design_id,
            "realization_id": realization_id, "manifest_sha256": sha256_hex(files[MANIFEST_FILE]),
            "files": _file_digests(files)}
    return canonical_json(body), files, phases


def _publish_candidate(io, final, files, what):
    scratch = f".{io.staging.tag}.{uuid.uuid4().hex}.candidate"
    os.mkdir(scratch, 0o700, dir_fd=io.fds[0])
    directory = None
    try:
        directory = _dir_at(io.fds[0], scratch, what)
        for name in CANDIDATE_FILES:
            _write_new(name, files[name], dir_fd=directory)
        os.fsync(directory)
        try:
            os.stat(CANDIDATE_DIR, dir_fd=final, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise D6StagingError(f"{what}/{CANDIDATE_DIR} exists; a candidate is never overwritten")
        os.rename(scratch, CANDIDATE_DIR, src_dir_fd=io.fds[0], dst_dir_fd=final)
    except Exception:
        if directory is not None:
            for name in CANDIDATE_FILES:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(name, dir_fd=directory)
        with contextlib.suppress(OSError):
            os.rmdir(scratch, dir_fd=io.fds[0])
        raise
    finally:
        if directory is not None:
            os.close(directory)
    os.fsync(final)
    os.fsync(io.fds[0])


def _stage_candidate(io, candidate, files):
    staging = io.staging
    what = f"staging of descriptor {staging.tag}: {STAGES[-1]}"
    final = io._dir(STAGES[-1], create=True)
    present = set(os.listdir(final))
    stray = sorted(present - CANDIDATE_NAMES)
    if stray:
        raise D6StagingError(f"{what}: unexpected path {stray[0]!r}; the candidate precedes every FINAL file")
    if CANDIDATE_DIR not in present:
        if CANDIDATE_FILE in present:
            raise D6StagingError(f"{what}/{CANDIDATE_FILE}: a candidate binding without its {CANDIDATE_DIR} tree")
        _publish_candidate(io, final, files, what)
    if _candidate_tree(final, what) != files:
        raise D6StagingError(f"{what}/{CANDIDATE_DIR}: staged bytes differ from the regenerated candidate; a "
                             "candidate is never overwritten")
    if CANDIDATE_FILE not in present:
        _publish(io.fds[0], f".{staging.tag}.{uuid.uuid4().hex}.candidate_json", final, CANDIDATE_FILE, candidate)
    rel = f"{what}/{CANDIDATE_FILE}"
    if _read_at(final, CANDIDATE_FILE, rel, CANDIDATE_MAX_BYTES) != candidate:
        raise D6StagingError(f"{rel}: the committed binding differs from the regenerated bytes; it is never "
                             "overwritten")


def write_candidate(staging, root):
    """Stage the deterministic FAIR candidate after the six sealed phases under FINAL authority."""
    _final_handle(staging, "write_candidate")
    if any(rel.startswith(f"{STAGES[-1]}/") for rel in itertools.chain(staging.committed, staging.orphans)):
        raise D6StagingError(f"write_candidate: the candidate precedes every {STAGES[-1]} journal file")
    if _refresh(staging, with_candidate=True)["publication"] is not None:
        raise D6StagingError(f"write_candidate: a {PUBLICATION_FILE} intent is persisted; the published candidate "
                             "is never rebuilt")
    run = _run_context(staging, root)
    with _StageIO(staging) as io:
        _stored_seal(io, staging, run.descriptor, run.design_id)
        candidate, files, phases = _compose_candidate(run, io)
        body = check_candidate(candidate, files, design_id=run.design_id, phases=phases)
        _stage_candidate(io, candidate, files)
    return body


def inspect_candidate(runs, descriptor):
    """Read the exact bound candidate and files from a verified staging snapshot."""
    design_id, tag = _descriptor(descriptor)[0], design_tag(descriptor)
    state = _inspect(runs, tag, canonical_json(descriptor), design_id, with_candidate=True)
    what = f"staging of descriptor {tag}: {STAGES[-1]}"
    if tuple(state["stages"]) != RUN_STAGES or any(
            rel.startswith(f"{STAGES[-1]}/") for rel in itertools.chain(state["committed"], state["orphans"])):
        raise D6StagingError(f"{what}: a candidate needs the six closed scientific phases and no FINAL marker")
    if state["candidate"] is None:
        raise D6StagingError(f"{what}: no bound candidate; {CANDIDATE_FILE} and its {CANDIDATE_DIR} are required")
    return state["candidate"]


def check_alt_audit(data, candidate, *, pre_alt_seal_sha256, pin, what="ALT audit receipt"):
    """Validate a canonical ALT audit receipt against the exact candidate, PRE_ALT seal and auditor pin."""
    if type(data) is not bytes or not 0 < len(data) < ALT_AUDIT_MAX_BYTES:
        raise D6StagingError(f"{what}: a receipt is non-empty raw bytes below {ALT_AUDIT_MAX_BYTES}")
    if (type(candidate) is not bytes or not _is_hex(pre_alt_seal_sha256) or type(pin) is not dict
            or set(pin) != {"auditor_sha256", "producer_sha256"}):
        raise D6StagingError(f"{what}: the raw {CANDIDATE_FILE} bytes, the PRE_ALT seal SHA-256 and the auditor "
                             "pin are required")
    rel = f"{STAGES[-1]}/{CANDIDATE_FILE}"
    body = _closed(_json_object(candidate, rel, CANDIDATE_MAX_BYTES), CANDIDATE_KEYS, rel)
    receipt = _json_object(data, what, ALT_AUDIT_MAX_BYTES)
    if canonical_json(receipt) != data:
        raise D6StagingError(f"{what}: not the canonical JSON of its receipt")
    if set(receipt) != ALT_AUDIT_KEYS:
        raise D6StagingError(f"{what}: keys differ from the closed ALT audit receipt schema")
    if (receipt["schema_version"], receipt["object"]) != (SCHEMA_VERSION, ALT_AUDIT_OBJECT):
        raise D6StagingError(f"{what}: schema_version or object is not the D6 ALT audit receipt")
    if receipt["design_id"] != body["design_id"]:
        raise D6StagingError(f"{what}: design_id differs from the bound candidate")
    if receipt["verdict"] != ALT_AUDIT_VERDICT:
        raise D6StagingError(f"{what}: verdict is not {ALT_AUDIT_VERDICT}")
    if receipt["candidate_sha256"] != sha256_hex(candidate):
        raise D6StagingError(f"{what}: candidate_sha256 differs from the raw SHA-256 of {rel}")
    if receipt["pre_alt_seal_sha256"] != pre_alt_seal_sha256:
        raise D6StagingError(f"{what}: pre_alt_seal_sha256 differs from the raw SHA-256 of the committed "
                             f"{PRE_ALT_DIR}/{PRE_ALT_SEAL}")
    if receipt["realization_id"] != body["realization_id"]:
        raise D6StagingError(f"{what}: realization_id differs from the bound candidate")
    if receipt["manifest_sha256"] != body["manifest_sha256"]:
        raise D6StagingError(f"{what}: manifest_sha256 differs from the bound candidate")
    if type(receipt["files"]) is not dict or canonical_json(receipt["files"]) != canonical_json(body["files"]):
        raise D6StagingError(f"{what}: files differ from the exact digest and size of every candidate file")
    _check_auditor(receipt["auditor_sha256"], pin, what)
    if receipt["checks"] != list(ALT_CHECKS):
        raise D6StagingError(f"{what}: checks differ from the ordered ALT_CHECKS")
    return receipt


def _published_candidate(candidate, design_id, phases):
    what = f"{STAGES[-1]}/{CANDIDATE_FILE}"
    body = _candidate_body(candidate, design_id, what)
    files = body["files"]
    if type(files) is not dict or set(files) != set(CANDIDATE_FILES) or not all(
            type(item) is dict and set(item) == FILE_DIGEST_KEYS and _is_hex(item["sha256"])
            and _is_int(item["bytes"]) and 0 < item["bytes"] < FILE_MAX for item in files.values()):
        raise D6StagingError(f"{what}: files must map exactly {list(CANDIDATE_FILES)} to sha256 digests and sizes")
    realization = _realization_bytes(design_id, phases)
    if (body["realization_id"] != sha256_hex(realization)
            or files[REALIZATION_FILE] != {"sha256": sha256_hex(realization), "bytes": len(realization)}):
        raise D6StagingError(f"{what}: realization_id or the {REALIZATION_FILE} digest differs from the canonical "
                             "realization of SETUP..ALT")
    if body["manifest_sha256"] != files[MANIFEST_FILE]["sha256"]:
        raise D6StagingError(f"{what}: manifest_sha256 differs from the {MANIFEST_FILE} digest")
    return body


def _check_publication(data, candidate, design_id, destination, seal_sha256, pin, *, what):
    intent = _closed(_json_object(data, what, PUBLICATION_MAX_BYTES), PUBLICATION_KEYS, what)
    if canonical_json(intent) != data:
        raise D6StagingError(f"{what}: not the canonical JSON of its publication intent")
    if (intent["schema_version"], intent["object"], intent["design_id"], intent["destination"]) != (
            SCHEMA_VERSION, PUBLICATION_OBJECT, design_id, destination):
        raise D6StagingError(f"{what}: schema_version, object, design_id or destination differs from this staging")
    root = intent["results_root"]
    if (type(root) is not list or len(root) != 2 or not all(_is_int(value) for value in root)
            or root[0] < 0 or root[1] <= 0):
        raise D6StagingError(f"{what}: malformed results root identity")
    if intent["candidate_sha256"] != sha256_hex(candidate):
        raise D6StagingError(f"{what}: candidate_sha256 differs from the raw {CANDIDATE_FILE} digest")
    if not _is_hex(intent["authority_sha256"]):
        raise D6StagingError(f"{what}: the publishing authority_sha256 is not a hex SHA-256")
    _uuid4(intent["token"], f"{what}: publishing token")
    audit = _staged(what, canonical_json, intent["audit"])
    if sha256_hex(audit) != intent["audit_sha256"]:
        raise D6StagingError(f"{what}: audit_sha256 differs from the persisted audit receipt")
    check_alt_audit(audit, candidate, pre_alt_seal_sha256=seal_sha256, pin=pin, what=f"{what}: audit")
    return {"intent": intent, "audit": audit}


def _final_bytes(candidate):
    data = canonical_json({"schema_version": SCHEMA_VERSION, "object": FINAL_OBJECT,
                           "design_id": candidate["design_id"], "realization_id": candidate["realization_id"],
                           "manifest_sha256": candidate["manifest_sha256"], "files": candidate["files"]})
    if len(data) >= FINAL_MAX_BYTES:
        raise D6StagingError(f"{FINAL_FILE}: the public FINAL record reaches its size bound")
    return data


def _final_phase(design_id, upstream, final):
    return canonical_json({"schema_version": SCHEMA_VERSION, "design_id": design_id, "phase": STAGES[-1],
                           "upstream_sha256": upstream, "partitions": [], "derived_sha256": sha256_hex(final)})


def _final_handle(staging, what):
    if type(staging) is not Staging:
        raise D6StagingError(f"{what}: an opened Staging is required")
    if type(staging.authority) is not Authority or STAGES[-1] not in staging.authority.phases:
        raise D6StagingError(f"{what}: authority does not cover stage {STAGES[-1]}")
    if tuple(staging.stages) != RUN_STAGES:
        raise D6StagingError(f"{what}: publication needs the six closed scientific phases with {STAGES[-1]} open, "
                             f"not {list(staging.stages)}")


def _auditor_pin(staging, descriptor):
    return _pre_alt_binding(descriptor, staging.authority.design_id, staging.committed,
                            staging.phase_heads["ALT_NULL"])["seal"]


def _final_listing(final, expected, what):
    names = set(os.listdir(final))
    if names != expected:
        raise D6StagingError(f"{what}: {STAGES[-1]} holds {sorted(names)}, not the closed state {sorted(expected)}")
    if not stat.S_ISDIR(os.stat(CANDIDATE_DIR, dir_fd=final, follow_symlinks=False).st_mode):
        raise D6StagingError(f"{what}: {STAGES[-1]}/{CANDIDATE_DIR} is a symlink or non-directory")


def _open_results(io, results, what, *, expected_root=None):
    path = Path(results).absolute()
    if path == io.staging.runs or io.staging.runs in path.parents:
        raise D6StagingError(f"{what}: results must be a directory outside the staging tree")
    directory = _open_dir(path, f"{what}: results")
    try:
        if os.fstat(directory).st_dev != os.fstat(io.fds[0]).st_dev:
            raise D6StagingError(f"{what}: results and staging must share one filesystem; a cross-filesystem "
                                 "publication is refused")
        inside = {_pin(fd) for fd in io.fds}
        for name in os.listdir(io.fds[1]):
            st = os.stat(name, dir_fd=io.fds[1], follow_symlinks=False)
            inside.add((st.st_dev, st.st_ino))
        if _pin(directory) in inside:
            raise D6StagingError(f"{what}: results must be a directory outside the staging tree")
        if expected_root is not None and _pin(directory) != tuple(expected_root):
            raise D6StagingError(f"{what}: results root differs from the persisted publication intent")
    except BaseException:
        os.close(directory)
        raise
    return directory


def _absent(directory, name, what):
    try:
        os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise D6StagingError(f"{what}: destination {name} exists; a publication is never overwritten")


def _renameat2(what):
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except (OSError, AttributeError) as exc:
        raise D6StagingError(f"{what}: renameat2 is unavailable; publication needs an atomic no-overwrite "
                             "rename") from exc
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    return rename


def _rename_noreplace(rename, src_dir, src, dst_dir, dst, what):
    if rename(src_dir, os.fsencode(src), dst_dir, os.fsencode(dst), RENAME_NOREPLACE) != 0:
        code = ctypes.get_errno()
        if code == errno.EEXIST:
            raise D6StagingError(f"{what}: destination {dst} exists; a publication is never overwritten")
        if code == errno.EXDEV:
            raise D6StagingError(f"{what}: a cross-filesystem rename is refused")
        raise D6StagingError(f"{what}: no-overwrite rename failed ({os.strerror(code)})")
    os.fsync(dst_dir)
    os.fsync(src_dir)


def _bind_renaming_authority(io, final, intent):
    authority = io.staging.authority
    expected = canonical_json(intent)
    if _read_at(final, PUBLICATION_FILE, PUBLICATION_FILE, PUBLICATION_MAX_BYTES) != expected:
        raise D6StagingError("publication intent changed before the resumed rename")
    data = canonical_json({**intent, "authority_sha256": authority.go_sha256, "token": authority.token})
    if len(data) >= PUBLICATION_MAX_BYTES:
        raise D6StagingError("publication intent reaches its size bound")
    scratch = f".{io.staging.tag}.{uuid.uuid4().hex}.publication"
    _write_new(scratch, data, dir_fd=io.fds[0])
    try:
        os.replace(scratch, PUBLICATION_FILE, src_dir_fd=io.fds[0], dst_dir_fd=final)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(scratch, dir_fd=io.fds[0])
    os.fsync(final)
    os.fsync(io.fds[0])


def _check_published(io, results, dest, candidate, body):
    what = f"published {dest}"
    directory = _dir_at(results, dest, what)
    try:
        names = set(os.listdir(directory))
        extra, missing = sorted(names - {*CANDIDATE_FILES, FINAL_FILE}), sorted(set(CANDIDATE_FILES) - names)
        if extra:
            raise D6StagingError(f"{what}: unexpected path {extra[0]!r}")
        if missing:
            raise D6StagingError(f"{what}: missing published file {missing[0]!r}")
        files = {name: _read_at(directory, name, f"{what}/{name}", FILE_MAX, single_link=True)
                 for name in CANDIDATE_FILES}
        public = (_read_at(directory, FINAL_FILE, f"{what}/{FINAL_FILE}", FINAL_MAX_BYTES)
                  if FINAL_FILE in names else None)
    finally:
        os.close(directory)
    phases = {stage: io.read(f"{stage}/{PHASE_FILE}") for stage in RUN_STAGES}
    try:
        check_candidate(candidate, files, design_id=io.staging.authority.design_id, phases=phases)
    except D6StagingError as exc:
        raise D6StagingError(f"{what}: the published tree differs from the bound candidate ({exc})") from exc
    if public is not None and public != _final_bytes(body):
        raise D6StagingError(f"{what}/{FINAL_FILE}: differs from the deterministic FINAL record; accepted public "
                             "bytes are never rewritten")


def _write_final(io, results, dest, candidate):
    staging, what = io.staging, f"published {dest}"
    final = _final_bytes(candidate)
    directory = _dir_at(results, dest, what)
    try:
        try:
            os.stat(FINAL_FILE, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            _publish(io.fds[0], f".{staging.tag}.{uuid.uuid4().hex}.final", directory, FINAL_FILE, final)
        if _read_at(directory, FINAL_FILE, f"{what}/{FINAL_FILE}", FINAL_MAX_BYTES) != final:
            raise D6StagingError(f"{what}/{FINAL_FILE}: differs from the deterministic FINAL record; it is never "
                                 "rewritten")
    finally:
        os.close(directory)
    upstream = staging.committed[f"{RUN_STAGES[-1]}/{PHASE_FILE}"][0]
    phase = _final_phase(staging.authority.design_id, upstream, final)
    io.commit(STAGES[-1], "phase", {f"{STAGES[-1]}/{PHASE_FILE}": phase})
    return final


def publish(staging, results, raw_receipt):
    """Persist the audited intent, rename FINAL/candidate once to results/d6-<tag>, then write FINAL."""
    _final_handle(staging, "publish")
    if type(raw_receipt) is not bytes:
        raise D6StagingError("publish: the ALT audit receipt is accepted as raw bytes only")
    if not isinstance(results, (str, os.PathLike)):
        raise D6StagingError("publish: results must be an explicit path")
    state = _refresh(staging, with_candidate=True)
    if state["publication"] is not None:
        raise D6StagingError("publish: a persisted publication intent is never replaced; recover it with "
                             "reconcile_publication under a distinct signed RESUME_GO")
    bound = state["candidate"]
    if bound is None:
        raise D6StagingError(f"publish: no bound candidate; write_candidate stages {CANDIDATE_FILE} and its "
                             f"{CANDIDATE_DIR} first")
    authority, dest, what = staging.authority, PUBLISHED_PREFIX + staging.tag, "publish"
    candidate = canonical_json(bound["candidate"])
    if sha256_hex(candidate) != bound["candidate_sha256"]:
        raise D6StagingError(f"publish: {CANDIDATE_FILE} is not the canonical form of its verified binding")
    descriptor = _authority_descriptor(authority)
    pin = _auditor_pin(staging, descriptor)
    with _StageIO(staging) as io:
        seal = _stored_seal(io, staging, descriptor, authority.design_id)
        audit = check_alt_audit(raw_receipt, candidate, pre_alt_seal_sha256=seal["seal_sha256"], pin=pin)
        final = io._dir(STAGES[-1])
        _final_listing(final, CANDIDATE_NAMES, what)
        rename = _renameat2(what)
        out = _open_results(io, results, what)
        try:
            _absent(out, dest, what)
            intent = canonical_json({"schema_version": SCHEMA_VERSION, "object": PUBLICATION_OBJECT,
                                     "design_id": authority.design_id, "destination": dest,
                                     "results_root": list(_pin(out)), "candidate_sha256": bound["candidate_sha256"],
                                     "audit_sha256": sha256_hex(raw_receipt), "audit": audit,
                                     "authority_sha256": authority.go_sha256, "token": authority.token})
            if len(intent) >= PUBLICATION_MAX_BYTES:
                raise D6StagingError(f"publish: {PUBLICATION_FILE} reaches its size bound")
            _publish(io.fds[0], f".{staging.tag}.{uuid.uuid4().hex}.publication", final, PUBLICATION_FILE, intent)
            _rename_noreplace(rename, final, CANDIDATE_DIR, out, dest, what)
            _write_final(io, out, dest, bound["candidate"])
        finally:
            os.close(out)
    return Path(results).absolute() / dest


def reconcile_publication(staging, results):
    """Recover a persisted publication under a distinct signed RESUME_GO: rename the intact tree or repair FINAL."""
    _final_handle(staging, "reconcile_publication")
    authority, what = staging.authority, "reconcile_publication"
    if authority.stage != "RESUME_GO":
        raise D6StagingError(f"{what}: recovery needs a signed RESUME_GO for {STAGES[-1]}")
    if not isinstance(results, (str, os.PathLike)):
        raise D6StagingError(f"{what}: results must be an explicit path")
    publication = _refresh(staging, with_candidate=True)["publication"]
    if publication is None:
        raise D6StagingError(f"{what}: no persisted publication intent; recovery only follows publish")
    intent = publication["intent"]
    if authority.go_sha256 == intent["authority_sha256"] or authority.token == intent["token"]:
        raise D6StagingError(f"{what}: recovery needs a signed RESUME_GO distinct from the authority and token that "
                             "persisted the publication intent")
    dest, descriptor = intent["destination"], _authority_descriptor(authority)
    pin = _auditor_pin(staging, descriptor)
    with _StageIO(staging) as io:
        seal = _stored_seal(io, staging, descriptor, authority.design_id)
        check_alt_audit(publication["audit"], publication["candidate"], pre_alt_seal_sha256=seal["seal_sha256"],
                        pin=pin, what=f"{what}: persisted audit")
        rename = None
        if not publication["moved"]:
            _final_listing(io._dir(STAGES[-1]), FINAL_PRIVATE_NAMES, what)
            rename = _renameat2(what)
        out = _open_results(io, results, what, expected_root=intent["results_root"])
        try:
            if rename is None:
                _check_published(io, out, dest, publication["candidate"], publication["body"])
            else:
                _absent(out, dest, what)
                final = io._dir(STAGES[-1])
                _bind_renaming_authority(io, final, intent)
                _rename_noreplace(rename, final, CANDIDATE_DIR, out, dest, what)
            _write_final(io, out, dest, publication["body"])
        finally:
            os.close(out)
    return Path(results).absolute() / dest


def main(argv=None):
    """CLI: --describe prints one canonical {design_id, descriptor} line; this slice has no execution path."""
    parser = argparse.ArgumentParser(prog="pca_info_online_d6", allow_abbrev=False,
                                     description="Numerical-free D6 design identity.")
    parser.add_argument("--describe", action="store_true", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--source-freeze", required=True)
    args = parser.parse_args(argv)
    try:
        config_path, capsule_path = Path(args.config), Path(args.source_freeze)
        if config_path.suffix not in (".yaml", ".yml") or capsule_path.suffix != ".json":
            raise D6StagingError("describe needs a YAML config and a JSON source-freeze")
        config = _read_regular(config_path, "config", AUTHORITY_MAX_BYTES)
        capsule = _read_regular(capsule_path, "source-freeze", AUTHORITY_MAX_BYTES)
        descriptor, design_id = describe(config, args.profile, capsule)
    except D6StagingError as exc:
        print(f"pca_info_online_d6: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(canonical_json({"design_id": design_id, "descriptor": descriptor}).decode("ascii") + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
