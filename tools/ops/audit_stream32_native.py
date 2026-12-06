import argparse
import hashlib
import importlib.util
import io
import json
import math
import os
import re
import stat
import subprocess
import sys
import tempfile
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np


_DIGEST = re.compile(r"[0-9a-f]{64}")
_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_PRE_EVAL_PARENTS = frozenset({"source_id", "fit_id_a", "fit_id_b", "calibration_id_a", "calibration_id_b",
                                "bridge_id", "reference_catalog_id"})
_DESIGN_EXCLUSIONS = _PRE_EVAL_PARENTS | {
    "design_id", "go_sha256", "native_pre2020_go_sha256", "pre_eval_id", "pre_eval_seal", "l0_content_id",
    "l0_seal", "association_id", "association_seal", "realization_id", "manifest_sha256", "final_sha256",
    "qp_dates", "onset_dates", "signed_at_utc",
}
_HISTORY_PINS = {
    "experiments.pca_info_online": "09a88d3c8946ab68d6612735ba93c0c8dd10a80f2c101d07f40f11a4406bc20f",
    "experiments.pca_drift_benchmark": "8324b47b505ca935cd6bbd8ad6757db59bf78795678f4d94af128da0d9c0b373",
}
_MASK_ORDERS = {"ONLINE_INFO_MIX_W128": "INFO", "ONLINE_PREFIX_MIX_W128": "PREFIX"}
_PRIOR = 0.0034068772765664954
_CUT = date(2020, 1, 1)
_READ_FILE = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
_FIXTURE_BUNDLE = {"design.json", "fixture.json", "pre-eval.json", "backend.py"}
_FIXTURE_TRIMS = {"T15": 15, "T10": 10}
_MAX_AUDIT_RECORD = 8 << 20


def _require(condition, code, detail):
    if not condition:
        raise ValueError(f"{code}: {detail}")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _is_digest(value):
    return isinstance(value, str) and _DIGEST.fullmatch(value) is not None


def _canonical(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _document(data, code):
    _require(isinstance(data, bytes), code, "expected exact JSON file bytes")
    try:
        record = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys)
        _canonical(record)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{code}: malformed JSON document") from exc
    _require(isinstance(record, dict), code, "expected a JSON object")
    return record


def _pin(data, digest, code):
    _require(isinstance(data, bytes) and _is_digest(digest) and _sha(data) == digest, code, "bytes differ from the external pin")


def _compare(actual, expected, code, detail):
    try:
        equal = _canonical(actual) == _canonical(expected)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError(f"{code}: noncanonical evidence") from exc
    _require(equal, code, detail)


def verify_go(data, pin_sha256, *, design_id, backend_id, mode):
    """Verify the independently pinned fixture authority and its exact operative scope."""
    code = "AUTHORITY_REFUSED"
    _pin(data, pin_sha256, code)
    _require(mode == "FIXTURE" and _is_digest(design_id) and _is_digest(backend_id), code, "fixture scope required")
    record = _document(data, code)
    expected = {"stage": "FIXTURE_GO", "stream": "32-native", "decision": "GRANTED", "state": "SIGNED",
                "mode": mode, "design_id": design_id, "backend_id": backend_id,
                "event_aligned_diagnostic": record.get("event_aligned_diagnostic")}
    _require(expected["event_aligned_diagnostic"] in ("OFF", "ON"), code, "unsupported Q7 authorization")
    _compare(record, expected, code, "foreign or unsigned authority")
    return record


def _check_design_keys(node):
    if isinstance(node, dict):
        excluded = node.keys() & _DESIGN_EXCLUSIONS
        _require(not excluded, "IDENTITY_CYCLE", f"downstream or authority field {sorted(excluded)} in design")
        for value in node.values():
            _check_design_keys(value)
    elif isinstance(node, (tuple, list)):
        for value in node:
            _check_design_keys(value)


def design_identity(descriptor):
    """Compute the content identity of an upstream-only canonical design descriptor."""
    _require(isinstance(descriptor, dict), "LINEAGE_MISMATCH", "design descriptor must be an object")
    _check_design_keys(descriptor)
    return _sha(_canonical(descriptor))


def verify_pre_eval_seal(data, pin_sha256, *, design_id, go_sha256, auditor_sha256, mode):
    """Verify an externally pinned PRE_EVAL pass and independently recompute its identity."""
    code = "SEAL_REFUSED"
    _pin(data, pin_sha256, code)
    _require(all(_is_digest(pin) for pin in (design_id, go_sha256, auditor_sha256)) and mode == "FIXTURE",
             code, "invalid independent authority or auditor pins")
    record = _document(data, code)
    _require(record.keys() == {"stage", "design_id", "parents", "body", "pre_eval_id", "verdict", "go_sha256"},
             code, "unexpected seal fields")
    parents = record["parents"]
    _require(isinstance(parents, dict) and parents.keys() == _PRE_EVAL_PARENTS and all(map(_is_digest, parents.values())),
             code, "PRE_EVAL predecessor set differs")
    body = {"mode": mode, "auditor_sha256": auditor_sha256}
    logical = {"stage": "PRE_EVAL", "design_id": design_id, "parents": parents, "body": body}
    identity = _sha(_canonical(logical))
    expected = {**logical, "pre_eval_id": identity, "verdict": "PASS", "go_sha256": go_sha256}
    _compare(record, expected, code, "wrong stage, scope, authority, auditor, verdict or lineage")
    return identity


def verify_vi2_pre_eval_seal(data, *, design_id, reference_sha256, go_sha256, auditor_sha256, score_lineage):
    """Verify the auditor-only VI.2 gate against controller-pinned predecessors."""
    code = "VI2_PRE_EVAL_REFUSED"
    expected = {"stage": "PRE_EVAL", "verdict": "PASS", "design_id": design_id,
                "reference_sha256": reference_sha256, "go_sha256": go_sha256, "auditor_sha256": auditor_sha256,
                "score_lineage": score_lineage}
    _require(all(map(_is_digest, (design_id, reference_sha256, go_sha256, auditor_sha256, score_lineage))),
             code, "invalid upstream identity")
    _compare(_document(data, code), expected, code, "invalid independent seal")
    return _sha(data)


def _finite_vector(values, code):
    array = np.asarray(values)
    _require(array.ndim == 1 and array.size and array.dtype.kind in "fiu" and np.isfinite(array).all()
             and not any(isinstance(value, (bool, np.bool_)) for value in values), code, "expected a finite numeric vector")
    return array.astype(np.float64, copy=False)


def audit_rank(maxima, claim):
    """Recompute the signed rank record independently and compare threshold bits."""
    code = "CAL_MISMATCH"
    values = sorted(_finite_vector(maxima, code).tolist())
    n = len(values)
    r = (n + 1) // 20 - 1
    _require(0 <= r < n, code, "insufficient calibration maxima")
    b = values[n - 1 - r]
    h = math.nextafter(b, math.inf)
    exceedances = sum(value >= h for value in values)
    _require(math.isfinite(h) and exceedances <= r, code, "rank exceeds its signed budget")
    expected = {"n": n, "r": r, "b": b.hex(), "h": h.hex(), "exceedances": exceedances,
                "ties": values.count(b), "distinct": len(set(values))}
    _compare(claim, expected, code, "rank statistics or binary64 threshold differ")
    return expected


@lru_cache(maxsize=1)
def _historical_kernels():
    for name, pin in _HISTORY_PINS.items():
        spec = importlib.util.find_spec(name)
        _require(spec is not None and spec.origin is not None, "KERNEL_PIN_MISMATCH", name)
        _pin(Path(spec.origin).read_bytes(), pin, "KERNEL_PIN_MISMATCH")
    from experiments import pca_info_online

    return pca_info_online


def _score_oracle(frame, mask):
    selected = np.where(mask, frame, 0.0)
    maxima = []
    for stop in range(1, len(frame) + 1):
        counts = np.cumsum(mask[stop - 1::-1], axis=0)
        sums = np.cumsum(selected[stop - 1::-1], axis=0)
        scaled = _PRIOR * counts
        terms = _PRIOR * np.square(sums) / (2 * (1 + scaled)) - np.log1p(scaled) / 2
        maxima.append(terms.sum(axis=1).max())
    return np.array(maxima)


def audit_score(frame, policy, claimed_mask, claimed_scores, *, threshold=None):
    """Rebuild masks and scores from a bounded cold path using the pinned scientific kernels."""
    code = "SCORE_MISMATCH"
    frame = np.asarray(frame)
    _require(frame.ndim == 2 and 1 <= len(frame) <= 250 and frame.shape[1] == 20
             and frame.dtype == np.dtype("<f8") and np.isfinite(frame).all(), code, "invalid cold-path source")
    _require(isinstance(policy, str) and (policy == "FULL_K" or policy in _MASK_ORDERS), code, "unknown policy")
    kernels = _historical_kernels()
    batch = frame[np.newaxis, :, :]
    if policy == "FULL_K":
        masks = np.ones(batch.shape, dtype=bool)
    else:
        costs = kernels.cost_vectors(504, 20)["MIX"]
        masks = kernels.online_masks(batch, 128, costs, _MASK_ORDERS[policy])
    scores = kernels.masked_scan(batch, masks, _PRIOR)[0][0]
    mask = np.asarray(claimed_mask)
    claimed = np.asarray(claimed_scores)
    _require(mask.dtype == bool and np.array_equal(mask, masks[0]) and claimed.dtype == scores.dtype
             and claimed.shape == scores.shape and claimed.tobytes() == scores.tobytes(),
             code, "published masks or numeric score bytes differ")
    oracle = _score_oracle(frame, masks[0])
    _require(np.allclose(oracle, scores, rtol=1e-8, atol=1e-10), code, "independent scan differs from the kernel")
    if threshold is not None:
        level = _finite_vector([threshold], code)[0]
        _require(_hit_index(oracle, level) == _hit_index(scores, level), "NUMERIC_DECISION_BOUNDARY",
                 "independent scan changes the first threshold crossing")
    return scores


def _hit_index(path, threshold):
    return next((offset for offset, score in enumerate(path) if score >= threshold), None)


def _calendar_days(days):
    try:
        parsed = [date.fromisoformat(day) for day in days]
    except (TypeError, ValueError) as exc:
        raise ValueError("SOURCE_MISMATCH: invalid path calendar") from exc
    _require(all(text == value.isoformat() and value < _CUT for text, value in zip(days, parsed, strict=True))
             and all(left < right for left, right in zip(parsed, parsed[1:])),
             "SOURCE_MISMATCH", "path calendar is not strictly increasing and pre-2020")


def audit_hit(scores, threshold, dates, start, stop, claim):
    """Recompute the inclusive crossing and its absolute pre-2020 calendar identity."""
    code = "HIT_MISMATCH"
    values = _finite_vector(scores, code)
    level = _finite_vector([threshold], code)[0]
    _require(type(start) is int and type(stop) is int and 0 <= start < stop <= len(dates)
             and stop - start == len(values) <= 250, "SOURCE_MISMATCH", "path bounds differ from the calendar")
    days = dates[start:stop]
    _calendar_days(days)
    offset = _hit_index(values, level)
    expected = {"first_hit": -1 if offset is None else offset + 1,
                "alarm_index": None if offset is None else start + offset,
                "alarm_date": None if offset is None else days[offset],
                "as_of": days[-1], "max_score": float(max(values))}
    _compare(claim, expected, code, "hit, date, horizon or maximum differs")
    return expected


def audit_source_reads(shape, header_bytes, row_cut, spans, claim):
    """Recompute the physically ordered read trace for pre-2020 column-major spans."""
    code = "COUNTER_MISMATCH"
    rows, columns = shape
    _require(all(type(value) is int for value in (rows, columns, header_bytes, row_cut))
             and 0 < row_cut <= rows and columns > 0 and header_bytes > 0, code, "invalid source geometry")
    previous_stop = 0
    extents = []
    for start, stop in spans:
        _require(type(start) is int and type(stop) is int and previous_stop <= start < stop <= row_cut,
                 code, "source spans repeat, overlap, are unordered, or exceed the row cut")
        extent_size = 8 * (stop - start)
        extents.extend([header_bytes + 8 * (column * rows + start), extent_size] for column in range(columns))
        previous_stop = stop
    _require(bool(extents), code, "empty source evidence")
    expected = {"pread_calls": len(extents), "bytes": sum(size for _, size in extents), "extents": extents}
    _compare(claim, expected, code, "read count, byte count, extents or ordering differs")
    return expected


def _read_regular(path, *, limit, dir_fd=None):
    with os.fdopen(os.open(path, _READ_FILE, dir_fd=dir_fd), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise OSError("expected a bounded regular file")
        data = stream.read(limit + 1)
        if len(data) != info.st_size:
            raise OSError("file length changed while reading")
        return data


def replay_backend(argv, source, pin_sha256, payload, expected, *, timeout=10):
    """Run the trusted fixture interpreter on a private copy of the exact pinned script."""
    code = "BACKEND_PIN_MISMATCH"
    source = Path(source)
    _require(len(argv) == 3 and Path(argv[0]).is_absolute() and argv[1] == "-I"
             and Path(argv[2]) == source and source.suffix == ".py", code, "invalid isolated fixture command")
    try:
        script = _read_regular(source, limit=1 << 20)
    except OSError as exc:
        raise ValueError(f"{code}: fixture script read failed") from exc
    _pin(script, pin_sha256, code)
    code = "BACKEND_REPLAY_MISMATCH"
    _require(isinstance(payload, bytes) and isinstance(expected, bytes), code, "expected exact input and output bytes")
    try:
        with tempfile.TemporaryDirectory(prefix="s32n-audit-") as temporary:
            snapshot = Path(temporary) / source.name
            snapshot.write_bytes(script)
            result = subprocess.run([*argv[:2], str(snapshot)], input=payload, capture_output=True, check=True,
                                    cwd=temporary, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"{code}: pinned fixture process did not complete successfully") from exc
    _require(result.stdout == expected and not result.stderr, code, "fresh process envelope or stderr differs")
    return result.stdout


def verify_exports(publication, expected_files, manifest_bytes, *, design_id, realization_id):
    """Compare a staging directory with independently rendered file bytes and a canonical manifest."""
    _require(_is_digest(design_id) and _is_digest(realization_id), "LINEAGE_MISMATCH", "invalid publication identity")
    manifest = _document(manifest_bytes, "EXPORT_MISMATCH")
    actual_inventory = manifest.get("files")
    _require(isinstance(actual_inventory, dict), "EVIDENCE_SET", "manifest file inventory is missing")
    reserved = {"manifest.json", "FINAL.json"}
    _require(not (reserved & (expected_files.keys() | actual_inventory.keys())), "IDENTITY_CYCLE",
             "manifest refers to itself or FINAL")
    _require(actual_inventory.keys() == expected_files.keys() and bool(expected_files), "EVIDENCE_SET",
             "unexpected or missing files in the manifest")
    inventory = {}
    try:
        directory = os.open(publication, _READ_FILE | os.O_DIRECTORY)
        try:
            _require(set(os.listdir(directory)) == expected_files.keys(), "EVIDENCE_SET", "publication inventory differs")
            for name, expected in expected_files.items():
                _require(_FILENAME.fullmatch(name) and isinstance(expected, bytes), "EVIDENCE_SET", "invalid staged file")
                actual = _read_regular(name, limit=len(expected), dir_fd=directory)
                _require(actual == expected, "EXPORT_MISMATCH", f"ordered bytes differ in {name}")
                inventory[name] = {"bytes": len(actual), "sha256": _sha(actual)}
        finally:
            os.close(directory)
    except OSError as exc:
        raise ValueError("EXPORT_MISMATCH: staged files are unreadable or have a different size") from exc
    expected_manifest = {"design_id": design_id, "realization_id": realization_id, "files": inventory}
    _require(manifest_bytes == _canonical(expected_manifest) + b"\n", "EXPORT_MISMATCH",
             "canonical manifest bytes or file identities differ")
    return _sha(manifest_bytes)


def _fields(record, expected, code="EVIDENCE_SET"):
    _require(isinstance(record, dict) and record.keys() == set(expected.split()), code, f"expected fields {expected}")
    return record


def _read_record(path, code="EVIDENCE_SET"):
    return _document(_read_regular(path, limit=_MAX_AUDIT_RECORD), code)


def _lineage(stage, design_id, parents, body):
    return {"stage": stage, "design_id": design_id, "parents": parents, "body": body}


def _content_id(document):
    return _sha(_canonical(document))


def _array_id(frame):
    metadata = {"dtype": "<f8", "order": "C", "shape": frame.shape}
    return _sha(_canonical(metadata) + b"\x00" + frame.tobytes(order="C"))


def _fixture_scope(bundle, go_path, go_sha256, *, final):
    expected_names = _FIXTURE_BUNDLE | ({"final.json"} if final else set())
    _require(set(os.listdir(bundle)) == expected_names, "EVIDENCE_SET", "bundle inventory differs")
    design = _fields(_read_record(bundle / "design.json"), "mode fixture_sha256 auditor_sha256 backend_id options")
    design_id = design_identity(design)
    mode, backend_id = design["mode"], design["backend_id"]
    go = verify_go(_read_regular(go_path, limit=_MAX_AUDIT_RECORD), go_sha256,
                   mode=mode, design_id=design_id, backend_id=backend_id)
    _compare(design["options"], {"event_aligned_diagnostic": "OFF"}, "AUTHORITY_REFUSED", "fixture Q7 is closed")
    _require(go["event_aligned_diagnostic"] == "OFF", "AUTHORITY_REFUSED", "fixture Q7 is closed")
    _pin(_read_regular(Path(__file__), limit=_MAX_AUDIT_RECORD), design["auditor_sha256"], "SEAL_REFUSED")
    fixture_bytes = _read_regular(bundle / "fixture.json", limit=_MAX_AUDIT_RECORD)
    _pin(fixture_bytes, design["fixture_sha256"], "SOURCE_MISMATCH")
    fixture = _fields(_document(fixture_bytes, "SOURCE_MISMATCH"), "dates source calibration projected")
    dates = fixture["dates"]
    _require(isinstance(dates, list) and 1 <= len(dates) <= 250, "SOURCE_MISMATCH", "fixture horizon differs")
    _calendar_days(dates)
    source = _fields(fixture["source"], "shape header_bytes row_cut spans")
    _require(source["row_cut"] == len(dates), "SOURCE_MISMATCH", "source cut differs from calendar")
    _fields(fixture["calibration"], "A B", "CAL_MISMATCH")
    projected = _fields(fixture["projected"], "A B", "SOURCE_MISMATCH")
    frames = {role: np.asarray(projected[role], dtype="<f8") for role in ("A", "B")}
    _require(all(frame.shape == (len(dates), 20) and np.isfinite(frame).all() for frame in frames.values()),
             "SOURCE_MISMATCH", "fixture projections differ from the calendar or axis count")
    return design, design_id, fixture, frames


def _fixture_catalogues(bundle, projected, backend_id, claims, *, fresh):
    _fields(claims, "T15 T10", "CATALOGUE_MISMATCH")
    n = len(projected)
    backend = bundle / "backend.py"
    if not fresh:
        _pin(_read_regular(backend, limit=1 << 20), backend_id, "BACKEND_PIN_MISMATCH")
    for trim, percent in _FIXTURE_TRIMS.items():
        claim = _fields(claims[trim], "breaks n trim_id", "CATALOGUE_MISMATCH")
        stops = claim["breaks"]
        _require(type(claim["n"]) is int and claim["n"] == n and claim["trim_id"] == trim
                 and isinstance(stops, list) and len(stops) <= 5 and all(type(value) is int for value in stops),
                 "CATALOGUE_MISMATCH", "partition geometry or trim differs")
        boundaries = (0, *stops, n)
        h = max(1, n * percent // 100)
        _require(all(right - left >= h for left, right in zip(boundaries, boundaries[1:])),
                 "CATALOGUE_MISMATCH", "partition violates its trim")
        if fresh:
            request = {"start": 0, "stop": n, "scores": projected.tolist(), "trim_id": trim}
            replay_backend((sys.executable, "-I", str(backend)), backend, backend_id, _canonical(request), _canonical(claim) + b"\n")
    return claims


def _pre_eval_record(bundle, design, design_id, fixture, frames, go_sha256, *, fresh):
    state = _fields(_read_record(bundle / "pre-eval.json"), "source_reads calibration bridge_status catalogues")
    source_reads = audit_source_reads(**fixture["source"], claim=state["source_reads"])
    _require(state["bridge_status"] == "BRIDGE_UNAVAILABLE", "BRIDGE_MISMATCH", "isolated fixture uses native readings")
    cal = _fields(state["calibration"], "A B", "CAL_MISMATCH")
    source_id = _content_id({"dates": fixture["dates"], "geometry": fixture["source"], "source_reads": source_reads})
    parents = {"source_id": source_id, "bridge_id": _content_id({"status": state["bridge_status"]})}
    for role, frame in frames.items():
        fit_id = _content_id({"role": role, "source_id": source_id, "array_sha256": _array_id(frame)})
        maxima = fixture["calibration"][role]
        rank = audit_rank(maxima, cal[role])
        parents[f"fit_id_{role.lower()}"] = fit_id
        parents[f"calibration_id_{role.lower()}"] = _content_id({"fit_id": fit_id, "maxima": maxima, "rank": rank})
    catalogues = _fixture_catalogues(bundle, frames["B"], design["backend_id"], state["catalogues"], fresh=fresh)
    reference = _lineage("REFERENCE_SEAL", design_id, {**parents, "backend_id": design["backend_id"]}, catalogues)
    parents["reference_catalog_id"] = _content_id(reference)
    lineage = _lineage("PRE_EVAL", design_id, parents, {"mode": design["mode"], "auditor_sha256": design["auditor_sha256"]})
    record = {**lineage, "pre_eval_id": _content_id(lineage), "verdict": "PASS", "go_sha256": go_sha256}
    return record, cal["B"]["h"], catalogues


def audit_pre_eval(bundle, go_path, go_sha256):
    """Audit the pre-evaluation fixture without opening any replay artifact."""
    design, design_id, fixture, frames = _fixture_scope(bundle, go_path, go_sha256, final=False)
    return _pre_eval_record(bundle, design, design_id, fixture, frames, go_sha256, fresh=True)[0]


def _fixture_epoch(frame, dates, threshold_hex, fit_id, state):
    n = len(dates)
    paths, hits = state["paths"], state["hits"]
    _require(isinstance(paths, list) and isinstance(hits, list) and len(paths) == len(hits) == 1,
             "EVIDENCE_SET", "fixture requires exactly one path and one hit record")
    path = _fields(paths[0], "start stop policy score_id mask scores")
    hit = _fields(hits[0], "first_hit alarm_index alarm_date as_of max_score score_id threshold")
    input_sha = _array_id(frame)
    frame_id = _content_id({"kind": "B", "fit_id": fit_id, "span": [0, n], "array_sha256": input_sha})
    policy = "FULL_K"
    score_id = _content_id([frame_id, policy, 0, n, "cold", _PRIOR, input_sha])
    key = {"start": 0, "stop": n, "policy": policy, "score_id": score_id}
    _compare({field: path[field] for field in key}, key, "IDENTITY_MISMATCH", "cold path identity differs")
    _compare({"score_id": hit["score_id"], "threshold": hit["threshold"]},
             {"score_id": score_id, "threshold": threshold_hex}, "HIT_MISMATCH", "score id or threshold differs")
    threshold = float.fromhex(threshold_hex)
    scores = audit_score(frame, policy, path["mask"], path["scores"], threshold=threshold)
    hit_claim = {key: value for key, value in hit.items() if key not in {"score_id", "threshold"}}
    reduced = audit_hit(scores, threshold, dates, 0, n, hit_claim)
    checked_path = {**key, "mask": np.ones(frame.shape, dtype=bool).tolist(), "scores": scores.tolist()}
    return checked_path, {**reduced, "score_id": score_id, "threshold": threshold_hex}


def _fixture_associations(catalogues, alarm, stop):
    rows = []
    for trim in _FIXTURE_TRIMS:
        onsets = catalogues[trim]["breaks"]
        for onset, next_event in zip(onsets, (*onsets[1:], stop)):
            end = min(onset + 60, next_event, stop)
            exposure = end - onset
            lag = None
            if alarm is not None and alarm < onset:
                status = "PRETRIGGERED"
            elif alarm is not None and alarm < end:
                status, lag = "MATCHED", alarm - onset
            else:
                status = "NO_HIT_FULL_WINDOW" if exposure == 60 else "NO_HIT_TRUNCATED"
            rows.append({"trim_id": trim, "onset": onset, "alarm_index": alarm, "lag": lag, "status": status,
                         "exposure": exposure})
    return rows


def _fixture_exports(hit, rows):
    import pandas as pd

    from jepadrift import pipelines

    exports = {}
    tables = {
        "epoch_results.csv": ([hit], "first_hit alarm_index alarm_date as_of max_score score_id threshold"),
        "reference_detection_lags.csv": (rows, "trim_id onset alarm_index lag status exposure"),
    }
    for name, (records, columns) in tables.items():
        buffer = io.StringIO(newline="")
        pipelines.save_fair_csv(pd.DataFrame.from_records(records, columns=columns.split()), buffer)
        exports[name] = buffer.getvalue().encode("utf-8")
    return exports


def audit_final(bundle, go_path, go_sha256, pre_eval_path, pre_eval_sha256, publication, manifest_path):
    """Rebuild the fixture replay and labels, then verify the exact staged publication bytes."""
    design, design_id, fixture, frames = _fixture_scope(bundle, go_path, go_sha256, final=True)
    seal = _read_regular(pre_eval_path, limit=_MAX_AUDIT_RECORD)
    pre_id = verify_pre_eval_seal(seal, pre_eval_sha256, design_id=design_id, go_sha256=go_sha256,
                                  auditor_sha256=design["auditor_sha256"], mode=design["mode"])
    pre_eval, threshold, catalogues = _pre_eval_record(bundle, design, design_id, fixture, frames, go_sha256, fresh=False)
    _compare(_document(seal, "SEAL_REFUSED"), pre_eval, "SEAL_REFUSED", "PRE_EVAL ancestors differ on independent reduction")
    state = _fields(_read_record(bundle / "final.json"), "paths hits associations l0_content_id l0_seal association_seal")
    path, hit = _fixture_epoch(frames["B"], fixture["dates"], threshold, pre_eval["parents"]["fit_id_b"], state)
    rows = _fixture_associations(catalogues, hit["alarm_index"], len(fixture["dates"]))
    _compare(state["associations"], rows, "ASSOCIATION_MISMATCH", "event associations differ")
    content_id = _content_id({"paths": [path], "hits": [hit]})
    l0 = _content_id(_lineage("L0", design_id, {"pre_eval_id": pre_id}, {"l0_content_id": content_id}))
    association = _content_id(_lineage("ASSOCIATIONS", design_id,
                                      {"l0_seal": l0, "reference_catalog_id": pre_eval["parents"]["reference_catalog_id"]},
                                      {"rows": rows}))
    lineage = {"l0_content_id": content_id, "l0_seal": l0, "association_seal": association}
    _compare({name: state[name] for name in lineage}, lineage, "LINEAGE_MISMATCH", "FINAL predecessors differ")
    files = _fixture_exports(hit, rows)
    inventory = {name: {"bytes": len(data), "sha256": _sha(data)} for name, data in files.items()}
    parents = {"pre_eval_id": pre_id, "l0_seal": l0, "association_seal": association}
    realization = _content_id({"design_id": design_id, **parents, "files": inventory})
    manifest_sha = verify_exports(publication, files, _read_regular(manifest_path, limit=_MAX_AUDIT_RECORD),
                                  design_id=design_id, realization_id=realization)
    return {"stage": "FINAL", "verdict": "PASS", "design_id": design_id, "parents": parents,
            "l0_content_id": content_id, "realization_id": realization, "manifest_sha256": manifest_sha,
            "go_sha256": go_sha256}


def _fixture_path(path, *, strict=True):
    absolute = path.absolute()
    _require(absolute == absolute.resolve(strict=strict) and absolute.is_relative_to(Path("/tmp")),
             "EVIDENCE_SET", "fixture paths must be canonical and under /tmp")
    return absolute


def _write_seal(report, record):
    with tempfile.NamedTemporaryFile(dir=report.parent, prefix=f".{report.name}.") as temporary:
        temporary.write(_canonical(record) + b"\n")
        temporary.flush()
        os.fsync(temporary.fileno())
        os.link(temporary.name, report, follow_symlinks=False)


def main(argv=None):
    """Run a fixture audit in an isolated interpreter and atomically seal a successful result."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    pre_eval = commands.add_parser("pre-eval")
    final = commands.add_parser("final")
    for command in (pre_eval, final):
        command.add_argument("--bundle", type=Path, required=True)
        command.add_argument("--go", type=Path, required=True)
        command.add_argument("--go-sha256", required=True)
        command.add_argument("--report", type=Path, required=True)
    final.add_argument("--publication", type=Path, required=True)
    final.add_argument("--manifest", type=Path, required=True)
    final.add_argument("--pre-eval", type=Path, required=True)
    final.add_argument("--pre-eval-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        _require(sys.flags.isolated and not any(name in sys.modules for name in (
            "experiments.pca_info_online_native", "experiments.native_reference_qp", "experiments.native_reference_qp_wiener",
        )), "NOT_ISOLATED", "use a fresh interpreter with -I")
        bundle, go = _fixture_path(args.bundle), _fixture_path(args.go)
        report = _fixture_path(args.report, strict=False)
        _require(not (go.is_relative_to(bundle) or report.is_relative_to(bundle)), "EVIDENCE_SET",
                 "authority and report must be outside the producer bundle")
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        if args.stage == "pre-eval":
            result = audit_pre_eval(bundle, go, args.go_sha256)
        else:
            publication, manifest, seal = (_fixture_path(path) for path in (args.publication, args.manifest, args.pre_eval))
            _require(not (seal.is_relative_to(bundle) or seal.is_relative_to(publication)
                          or report.is_relative_to(publication)), "EVIDENCE_SET",
                     "seals must be outside producer and publication directories")
            result = audit_final(bundle, go, args.go_sha256, seal, args.pre_eval_sha256, publication, manifest)
        _write_seal(report, result)
    except (OSError, ValueError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
