import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
if __package__ in {None, ""}:
    sys.path.insert(0, str(ROOT))

from experiments import native_reference_qp as qp
from experiments import pca_info_online_native as native
from tools.ops import audit_stream32_native as audit


POLICIES = (*native._MASK_ORDERS, "FULL_K")
PROBE_ROOT = ROOT / "logs/stream-32-native/a2"
BACKEND_ID = "0b751243441afe8a1704f23aff49441c38b05f2e2d71d60169f64d7c0a44f169"
CRITICALS = PROBE_ROOT / "r22-d-1a-b9754f64-a020-4884-b097-b99cef98436f/output/criticals.csv"
PREPARATION = "pre_eval_input.json"
PRE_EVAL = "pre_eval_seal.json"
L0 = "l0.json"
SOURCE_FILES = ("ret_wide.npy", "dates.npy", "assets.json", "splits.yaml")
PRIMARY_READING = "NATIVE_FROZEN_REFERENCE"
BRIDGE_READINGS = native._READINGS["A_LONG"]


def _read(path):
    return audit._read_regular(path, limit=audit._MAX_AUDIT_RECORD)


def _record(path):
    return audit._document(_read(path), "EVIDENCE_SET")


def _write(path, record):
    audit._write_seal(path, record)


def _digest(record):
    return audit._sha(audit._canonical(record))


def _check(condition, detail):
    if not condition:
        raise ValueError(detail)


def pre_eval_record(work, nonce=None):
    """Bind the immutable preparation to the independent auditor invocation."""
    return {"stage": "PRE_EVAL", "verdict": "PASS", "preparation_sha256": audit._sha(_read(work / PREPARATION)),
            "auditor_sha256": audit._sha(Path(__file__).read_bytes()),
            "audit_nonce": secrets.token_hex(16) if nonce is None else nonce}


def require_pre_eval(work):
    """Refuse replay before a PASS on the exact prepared bytes."""
    path = work / PRE_EVAL
    if not path.is_file() or path.is_symlink():
        raise ValueError("PRE_EVAL authorization is absent")
    observed = _record(path)
    nonce = observed.get("audit_nonce")
    _check(isinstance(nonce, str) and re.fullmatch(r"[0-9a-f]{32}", nonce), "PRE_EVAL nonce is invalid")
    _check(observed == pre_eval_record(work, nonce), "PRE_EVAL preparation or auditor digest changed")
    return _record(work / PREPARATION)


def _synthetic_panel():
    rng = np.random.default_rng(np.random.SeedSequence([42, 32, 11]))
    panel = np.asfortranarray(rng.standard_normal(native._PANEL_SHAPE) * np.linspace(.35, 2.2, native._PANEL_SHAPE[1]))
    panel[native._FIRST_EXCLUDED_ROW:] = np.nan
    anchors = {0: "2000-01-03", **native._CALENDAR_ENDPOINTS, native._PANEL_SHAPE[0] - 1: "2026-10-16"}
    days = np.array(tuple(anchors.values()), dtype="datetime64[D]").astype(np.int64)
    calendar = np.interp(np.arange(len(panel)), tuple(anchors), days).astype("datetime64[D]")
    return panel, calendar


def _write_source(work):
    panel, calendar = _synthetic_panel()
    for name, values in zip(SOURCE_FILES[:2], (panel, calendar), strict=True):
        with (work / name).open("xb") as stream:
            np.save(stream, values, allow_pickle=False)
    with (work / SOURCE_FILES[2]).open("x") as stream:
        json.dump([f"synthetic_{i:03d}" for i in range(panel.shape[1])], stream)
    _write(work / SOURCE_FILES[3], {"dataset": "d3_239", "embargo_trading_days": 65})


def _source(work):
    panel, _ = _synthetic_panel()
    with native.inspect_panel(*(work / name for name in SOURCE_FILES)) as metadata:
        calendar = native.build_calendar(metadata, {"horizon": 250})
        observed = [native.read_span(metadata, span, "hash_only", native._A2_AUTHORITY) for span in native._SPAN_ROLES]
    extents = [list(extent) for item in observed for extent in item.extents]
    counters = {"pread_calls": sum(item.pread_calls for item in observed), "bytes": sum(item.bytes_read for item in observed),
                "extents": extents}
    audit.audit_source_reads(native._PANEL_SHAPE, native._HEADER_SIZE, 5031, list(native._SPAN_ROLES), counters)
    roles = {}
    for item in observed:
        for role, digest in item.role_digests.items():
            a, b = calendar.spans[role]
            descriptor = {"a": a, "b": b, "role": role, "protocol": item.protocol,
                          "header_sha256": item.header_sha256, "calendar_sha256": item.calendar_sha256,
                          "assets_order_sha256": item.assets_order_sha256}
            expected = hashlib.sha256(audit._canonical(descriptor) + b"\x00" + panel[a:b].tobytes(order="F")).hexdigest()
            _check(expected == digest, f"SOURCE_VERIFY synthetic role bytes differ: {role}")
            roles[role] = digest
    return panel, calendar, {"calls": counters["pread_calls"], "bytes": counters["bytes"], "roles": roles,
                             "calendar_sha256": observed[0].calendar_sha256}


def _verified_probe(path, pin, trim):
    _check(path.parent == PROBE_ROOT and path == path.resolve() and
           re.fullmatch(rf"b10-fit2-{trim.lower()}-[a-f0-9-]{{36}}", path.name), "FIT2 path is outside the authorized logs")
    manifest = _read(path / "PROBE_SEAL_FIT2.sha256")
    audit._pin(manifest, pin, "FIT2_SEAL")
    raw_hash = [line.split()[0] for line in manifest.decode("ascii").splitlines() if line.endswith("  qp-raw.json")]
    _check(len(raw_hash) == 1, "FIT2 raw output is absent from the seal")
    raw = _read(path / "qp-raw.json")
    audit._pin(raw, raw_hash[0], "FIT2_RAW")
    return raw


def _catalogues(work, calendar):
    probes = {}
    criticals = _read(work / "criticals.csv")
    for trim in ("T15", "T10"):
        raw = qp.decode_qp_result(_read(work / f"probe-{trim}.json"))
        config = {"trim_id": trim, "backend": "P1P2", "critical_domain_status": "ATTESTED_MC_CRITICALS",
                  "criticals_csv": criticals}
        candidate = qp.validate_qp(raw, config, calendar.spans)
        _check(candidate.reference_status in {"AVAILABLE_ZERO", "AVAILABLE_NONEMPTY"}, "FIT2 catalogue guard failed")
        probes[trim] = candidate
    probes["L1"] = qp.Catalog("L1", "AVAILABLE_NONEMPTY", 2, (), (4710, 4775), 5030,
                             None, None, (), {}, "DATE_ONLY")
    probes["T15-zero"] = qp.Catalog("T15", "AVAILABLE_ZERO", 0, (), (), 5030,
                                   "WDMAX_NOT_REJECTED", "NOT_APPLICABLE", (), {}, "FIXTURE_ATTESTED")
    probes["T15-unavailable"] = qp.Catalog("T15", "UNAVAILABLE", None, (), (), 5030,
                                          None, None, ("FIXTURE_UNAVAILABLE",), {}, "NOT_ATTESTED")
    return probes


def _fit_and_calibrate(panel, calendar):
    fits, ranks, maxima = {}, {}, {}
    for key, fit_kind, fit_role, cal_role, reading in (
        ("A", "A_OLD_ZERO_CENTER", "FIT_OLD", "HISTORICAL_CAL", BRIDGE_READINGS[1]),
        ("B", "B_NATIVE_FIT_MEAN", "FIT_NATIVE", "CAL_NATIVE", PRIMARY_READING),
    ):
        a, b = calendar.spans[fit_role]
        block = panel[a:b]
        fits[key] = native.fit_reference(block, fit_kind, {"role": fit_role, "rows": (a, b),
                                                         "block_sha256": native._frame_digest(block)})
        a, b = calendar.spans[cal_role]
        cal = native.project(panel[a:b], fits[key])
        windows = np.stack([cal[start - a:start - a + 250] for start in calendar.starts[cal_role]])
        for policy in POLICIES:
            paths = native.score_paths(windows, policy, native._SCAN_PRIOR, (250,) * len(windows))
            values = [float(path.max()) for path in paths.scores]
            rank = vars(qp.rank_threshold(values))
            ranks[reading, policy], maxima[reading, policy] = rank, values
    return fits, ranks, maxima


def _preparation(work):
    panel, calendar, source = _source(work)
    fits, ranks, maxima = _fit_and_calibrate(panel, calendar)
    bridge_dir = qp._D6_PUBLICATION
    bridge = qp.load_bridge_thresholds(bridge_dir / "manifest.json", bridge_dir / "calibration.csv")
    catalogues = _catalogues(work, calendar)
    a, b = calendar.spans["REFERENCE_SPAN"]
    projected_ref = native.project(panel[a:b], fits["B"])
    labels = qp.label_quality(catalogues["T15"], projected_ref)
    stability = qp.resolution_stability(catalogues["T15"], catalogues["T10"])
    report = {"mode": "SYNTHETIC_QUALIFICATION", "source": source, "bridge_status": "AVAILABLE_FIXTURE",
              "fits": {key: _digest([fit.block_sha256, native._frame_digest(fit.W), native._frame_digest(fit.center)])
                       for key, fit in fits.items()},
              "rank_records": [{"reading": reading, "policy": policy, **value}
                               for (reading, policy), value in ranks.items()],
              "bridge": {"manifest": bridge.manifest_sha256, "calibration": bridge.calibration_sha256,
                         "thresholds": dict(bridge.thresholds)},
              "reference": {key: {"status": item.reference_status, "onsets": list(item.onsets), "k": item.k}
                            for key, item in catalogues.items()},
              "label_status": labels.status, "stability": {"status": stability.status, "pairs": list(map(list, stability.pairs))},
              "probe_hashes": {trim: audit._sha(_read(work / f"probe-{trim}.json")) for trim in ("T15", "T10")}}
    return report, panel, calendar, fits, ranks, maxima, bridge, catalogues


def _audit_pre(work):
    _check(sys.flags.isolated and not (work / L0).exists(), "PRE_EVAL requires a fresh auditor before L0")
    observed = _record(work / PREPARATION)
    report, _, _, _, _, maxima, _, _ = _preparation(work)
    _check(report == observed, "PRE_EVAL independent preparation differs")
    for rank in observed["rank_records"]:
        claim = {key: value for key, value in rank.items() if key not in {"reading", "policy"}}
        for key in ("b", "h"):
            claim[key] = claim[key].hex()
        audit.audit_rank(maxima[rank["reading"], rank["policy"]], claim)
    _write(work / PRE_EVAL, pre_eval_record(work))


def _csv_path(row):
    normalized = dict(vars(row))
    normalized["as_of"] = str(row.as_of)
    normalized["alarm_date"] = None if row.alarm_date is None else str(row.alarm_date)
    return normalized


def _reductions(catalogues, epochs, windows):
    statuses, lags, quiet_rows = [], [], []
    epochs_by_reading = {reading: [row for row in epochs if row.reading == reading]
                         for reading in (*BRIDGE_READINGS, PRIMARY_READING)}
    long_windows = [row for row in windows if row.role in native._REPLAY_ROLES]
    for key, catalog in catalogues.items():
        ident = {"catalogue_id": key, "backend_id": BACKEND_ID if key != "L1" else None, "qualification": "FIXTURE_ONLY"}
        support = qp._onset_support(catalog.trim_id)
        statuses.append({**ident, "reference_status": catalog.reference_status, "trim_id": catalog.trim_id,
                         "inference_mode": catalog.inference_mode, "n_selected": catalog.k, "support_start": support[0],
                         "support_end": support[1], "reason": ",".join(catalog.reasons) or None, "seal": None,
                         "as_of": "2019-12-31"})
        for reading, reading_epochs in epochs_by_reading.items():
            associations = qp.associate(catalog, reading_epochs, reading)
            lags.extend({**ident, **vars(item), "ci_lag_lower": None, "ci_lag_upper": None}
                        for item in associations.events)
            if catalog.trim_id != "L1":
                qp.date_sensitivity(catalog, reading_epochs, reading, "FIXED_DATE_RADIUS20")
        for variant in ("POINT_QUIET", "FIXED_DATE_RADIUS20", "MODEL_DATE_INTERVAL"):
            quiet = qp.quiet(catalog, long_windows, variant)
            if variant == "POINT_QUIET":
                quiet_rows.extend({**ident, **vars(item)} for item in quiet.windows)
    return {"reference_catalog_status.csv": statuses, "reference_detection_lags.csv": lags,
            "reference_quiet_windows.csv": quiet_rows}


def _evaluate(work, publications, *, independent=False):
    observed = require_pre_eval(work)
    report, panel, calendar, fits, ranks, _, bridge, catalogues = _preparation(work)
    _check(report == observed, "PRE_EVAL fixture changed before replay")
    epochs, windows, path_pins = [], [], {}
    for key, role, readings in (("A", "A_LONG", BRIDGE_READINGS), ("B", "EVAL_PRE2020", (PRIMARY_READING,))):
        a, b = calendar.spans[role]
        projected = native.project(panel[a:b], fits[key])
        frame_id = _digest([report["fits"][key], role, native._frame_digest(projected)])
        levels = {reading: (dict(bridge.thresholds) if reading == BRIDGE_READINGS[0] else
                            {policy: ranks[reading, policy]["h"] for policy in POLICIES}) for reading in readings}
        replay = native.replay(calendar, frame_id, POLICIES, levels, native.ScoreCache(frame_id, role, projected))
        for row in replay.epochs:
            path = replay.paths[row.score_id]
            if independent:
                audit.audit_score(projected[row.start - a:row.stop - a], row.policy, path.masks, path.scores,
                                  threshold=row.threshold)
        if key == "A":
            first = {(row.start, row.stop, row.policy): row.score_id for row in (*replay.epochs, *replay.windows)
                     if row.reading == BRIDGE_READINGS[0]}
            second = {(row.start, row.stop, row.policy): row.score_id for row in (*replay.epochs, *replay.windows)
                      if row.reading == BRIDGE_READINGS[1]}
            _check(first == second, "bridge readings do not share the identical cold paths")
        epochs.extend(replay.epochs)
        windows.extend(replay.windows)
        path_pins.update({score_id: _digest([native._frame_digest(path.masks.astype("<f8")),
                                           native._frame_digest(path.scores)]) for score_id, path in replay.paths.items()})
    export = {"reference_thresholds.csv": [{**rank, "rule": "GE_NEXTAFTER"} for rank in report["rank_records"]],
              "epoch_results.csv": [_csv_path(row) for row in epochs], "window_metrics.csv": [_csv_path(row) for row in windows]}
    export.update(_reductions(catalogues, epochs, windows))
    inventory = qp.export_native_tables(publications, _digest(report), export,
                                        backend_provenance={"backend_id": BACKEND_ID, "backend_status": "AVAILABLE_FIXTURE"},
                                        benchmark={"benchmark_status": "REFERENCE_BENCHMARK_AVAILABLE",
                                                   "reference_status": catalogues["T15"].reference_status})
    return {"stage": "L0", "pre_eval_sha256": audit._sha(_read(work / PRE_EVAL)), "epochs": len(epochs),
            "windows": len(windows), "unique_paths": len(path_pins), "path_inventory_sha256": _digest(path_pins),
            "export_inventory": inventory, "catalogue_statuses": report["reference"], "q7": "OFF"}


def main(argv=None):
    """Qualify the full synthetic chain in separate prepare, audit and replay invocations."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "pre-eval", "replay", "final"))
    parser.add_argument("work", type=Path)
    parser.add_argument("--probe-t15", type=Path)
    parser.add_argument("--probe-t10", type=Path)
    parser.add_argument("--t15-pin")
    parser.add_argument("--t10-pin")
    args = parser.parse_args(argv)
    work = audit._fixture_path(args.work)
    _check(work.is_dir() and work.stat().st_uid == os.getuid() and work.stat().st_mode & 0o077 == 0,
           "fixture directory must be private and owned by the operator")
    if args.stage == "prepare":
        for trim, path, pin in (("T15", args.probe_t15, args.t15_pin), ("T10", args.probe_t10, args.t10_pin)):
            _check(path is not None and audit._is_digest(pin), "prepare requires both FIT2 pins")
            with (work / f"probe-{trim}.json").open("xb") as stream:
                stream.write(_verified_probe(path, pin, trim))
        with (work / "criticals.csv").open("xb") as stream:
            stream.write(_read(CRITICALS))
        _write_source(work)
        _write(work / PREPARATION, _preparation(work)[0])
    elif args.stage == "pre-eval":
        _audit_pre(work)
    elif args.stage == "replay":
        result = _evaluate(work, work / "candidate")
        _write(work / L0, result)
    else:
        _check(sys.flags.isolated, "FINAL requires a fresh isolated auditor")
        result = _evaluate(work, work / "independent", independent=True)
        _check(result == _record(work / L0), "FINAL independent replay or export bytes differ")
        for name, record in result["export_inventory"].items():
            audit._pin(_read(work / "candidate" / name), record["sha256"], "FINAL_EXPORT")
        _write(work / "final_seal.json", {**result, "stage": "FINAL", "verdict": "PASS"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
