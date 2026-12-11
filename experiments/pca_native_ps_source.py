import hashlib
import io
import os
import re

import numpy as np
import pandas as pd

from experiments.pca_info_online_native import (
    _FIRST_EXCLUDED_ROW,
    _HEADER_SIZE,
    _ITEM_SIZE,
    _LAST_ALLOWED_DATE,
    _PANEL_SHAPE,
    _bound_file,
    _identity,
    _pread_exact,
    _value_extents,
    _verify_source,
)


_SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)
_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
_PRICE = re.compile(r"\+?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", re.ASCII)
_CSV_HEADER = "Date,AdjustedClose"
_MAX_CSV_BYTES = 2 ** 21


def _integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"invalid {name}")
    return value


def _pin(value, name):
    if not isinstance(value, str) or _SHA.fullmatch(value) is None:
        raise ValueError(f"{name} must be lowercase SHA-256 hex")
    return value


def _day(value):
    if not isinstance(value, str) or _ISO.fullmatch(value) is None:
        raise ValueError("expected ASCII ISO date")
    day = np.datetime64(value, "D")
    if day > _LAST_ALLOWED_DATE:
        raise ValueError("date exceeds the last allowed session")
    return day


def _root(root):
    root = os.fspath(root)
    if not isinstance(root, str) or root == "/" or not os.path.isabs(root) or os.path.normpath(root) != root:
        raise ValueError("explicit absolute source root required")
    return root


def _spans(spans, cutoff):
    if not isinstance(spans, tuple) or not spans:
        raise ValueError("spans must be a nonempty tuple")
    out, previous = [], 0
    for pair in spans:
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise ValueError("span must be an (a, b) tuple")
        a = _integer(pair[0], previous, cutoff - 1, "span start")
        b = _integer(pair[1], a + 1, cutoff, "span stop")
        out.append((a, b))
        previous = b
    return tuple(out)


def _read(fd, offset, size, reads):
    raw = _pread_exact(fd, size, offset)
    reads.append((offset, size))
    return raw


def _header(fd, digest, shape, fortran_order, dtype, reads):
    raw = _read(fd, 0, _HEADER_SIZE, reads)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("NPY header digest mismatch")
    stream = io.BytesIO(raw)
    if np.lib.format.read_magic(stream) != (1, 0):
        raise ValueError("NPY version must be 1.0")
    found_shape, found_order, found_dtype = np.lib.format.read_array_header_1_0(stream, max_header_size=_HEADER_SIZE)
    if ((found_shape, found_order, found_dtype.str) != (shape, fortran_order, dtype)
            or stream.tell() != _HEADER_SIZE):
        raise ValueError("NPY header layout mismatch")


def read_panel(path, root, *, shape, cutoff, spans, header_sha256):
    """Materialize approved Fortran spans and hash only the returned column bytes."""
    root, digest = _root(root), _pin(header_sha256, "header_sha256")
    if not isinstance(shape, tuple) or len(shape) != 2:
        raise ValueError("shape must be a 2-tuple")
    rows = _integer(shape[0], 1, _PANEL_SHAPE[0], "rows")
    columns = _integer(shape[1], 1, _PANEL_SHAPE[1], "columns")
    cutoff = _integer(cutoff, 1, min(rows, _FIRST_EXCLUDED_ROW), "cutoff")
    spans = _spans(spans, cutoff)
    reads, blocks, digests = [], [], {}
    with _bound_file(path, root) as (fd, parent, name, info):
        if info.st_size != _HEADER_SIZE + _ITEM_SIZE * rows * columns:
            raise ValueError("panel size mismatch")
        identity = _identity(info)
        _header(fd, digest, (rows, columns), True, "<f8", reads)
        _verify_source(fd, parent, name, identity)
        for a, b in spans:
            values = np.empty((b - a, columns), dtype="<f8", order="F")
            span_hash = hashlib.sha256()
            for column, (offset, size) in enumerate(_value_extents((rows, columns), True, a, b)):
                raw = _read(fd, offset, size, reads)
                span_hash.update(raw)
                values[:, column] = np.frombuffer(raw, dtype="<f8")
            _verify_source(fd, parent, name, identity)
            if not np.isfinite(values).all():
                raise ValueError("nonfinite value inside approved span")
            blocks.append(values)
            digests[(a, b)] = span_hash.hexdigest()
    return blocks, {"reads": tuple(reads), "span_sha256": digests, "header_sha256": digest, "identity": identity}


def read_calendar_prefix(path, root, *, total_rows, cutoff, header_sha256, prefix_sha256, last_date):
    """Read an attested calendar prefix without emitting any observation after the cut."""
    root, header_digest = _root(root), _pin(header_sha256, "header_sha256")
    prefix_digest, last = _pin(prefix_sha256, "prefix_sha256"), _day(last_date)
    total_rows = _integer(total_rows, 1, _PANEL_SHAPE[0], "total_rows")
    cutoff = _integer(cutoff, 1, min(total_rows, _FIRST_EXCLUDED_ROW), "cutoff")
    reads = []
    with _bound_file(path, root) as (fd, parent, name, info):
        if info.st_size != _HEADER_SIZE + _ITEM_SIZE * total_rows:
            raise ValueError("calendar size mismatch")
        identity = _identity(info)
        _header(fd, header_digest, (total_rows,), False, "<M8[D]", reads)
        _verify_source(fd, parent, name, identity)
        raw = _read(fd, _HEADER_SIZE, _ITEM_SIZE * cutoff, reads)
        _verify_source(fd, parent, name, identity)
    if hashlib.sha256(raw).hexdigest() != prefix_digest:
        raise ValueError("calendar prefix digest mismatch")
    days = np.frombuffer(raw, dtype="<M8[D]")
    if np.isnat(days).any() or days[-1] != last or np.any(days[1:] <= days[:-1]):
        raise ValueError("calendar prefix does not end at the signed date with strictly ordered sessions")
    return days, {"reads": tuple(reads), "header_sha256": header_digest, "prefix_sha256": prefix_digest,
                  "identity": identity}


def read_price_prefix(path, root, *, prefix_bytes, prefix_sha256, rows, first_date, last_date):
    """Read the signed row-aligned prefix of a Date,AdjustedClose CSV."""
    root, digest = _root(root), _pin(prefix_sha256, "prefix_sha256")
    prefix_bytes = _integer(prefix_bytes, len(_CSV_HEADER) + 1, _MAX_CSV_BYTES, "prefix_bytes")
    rows = _integer(rows, 1, _FIRST_EXCLUDED_ROW, "rows")
    first, last = _day(first_date), _day(last_date)
    if first > last or (rows == 1) != (first == last):
        raise ValueError("inconsistent signed date range")
    reads = []
    with _bound_file(path, root) as (fd, parent, name, info):
        if info.st_size < prefix_bytes:
            raise ValueError("price file shorter than signed prefix")
        identity = _identity(info)
        raw = _read(fd, 0, prefix_bytes, reads)
        _verify_source(fd, parent, name, identity)
    if hashlib.sha256(raw).hexdigest() != digest or not raw.endswith(b"\n"):
        raise ValueError("price prefix digest or row terminator mismatch")
    lines = raw.decode("ascii")[:-1].split("\n")
    if lines[0] != _CSV_HEADER or len(lines) != rows + 1:
        raise ValueError("price prefix schema or row count mismatch")
    fields = [line.split(",") for line in lines[1:]]
    if any(len(field) != 2 or _PRICE.fullmatch(field[1]) is None for field in fields):
        raise ValueError("malformed price row")
    days = np.array([_day(date) for date, _ in fields], dtype="datetime64[D]")
    if days[0] != first or days[-1] != last or np.any(days[1:] <= days[:-1]):
        raise ValueError("price dates differ from signed bounds or are not strictly ordered")
    frame = pd.read_csv(io.BytesIO(raw), dtype={"Date": str, "AdjustedClose": np.float64},
                        float_precision="round_trip", na_filter=False)
    prices = frame["AdjustedClose"].to_numpy(dtype=np.float64, copy=True)
    if not np.isfinite(prices).all() or np.any(prices <= 0):
        raise ValueError("adjusted prices must be finite and positive")
    return days, prices, {"reads": tuple(reads), "prefix_sha256": digest, "identity": identity}
