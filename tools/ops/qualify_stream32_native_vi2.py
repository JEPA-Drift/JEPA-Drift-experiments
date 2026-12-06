import argparse
import ctypes
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
if __package__ in {None, ""}:
    sys.path.insert(0, str(ROOT))

from experiments import native_reference_qp as qp
from experiments import pca_info_online_native as native
from tools.ops import audit_stream32_native as audit
from tools.ops import qualify_stream32_native as legacy
from tools.ops.stream32_native_vi2_exports import export


CONFIG = "configs/pca_info_online_native_vi2_fixture.yaml"
INTENT = "configs/pca_info_online_native_vi2_intent.json"
FIXTURE = ROOT / "logs/stream-32-native/vi2-fixture-20261205"
JOURNAL = ROOT / "logs/stream-32-native/vi2-qualification-20261205"
LOCK = Path("/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock")
GO = ROOT / "prompts/GO-stream-32-native-vi2-qualification-20261205.md"
ADDENDUM = ROOT / "prompts/ADDENDUM-stream-32-native-vi2-fixture-pin-20261205.md"
CGROUP_ADDENDUM = ROOT / "prompts/ADDENDUM-stream-32-native-vi2-cgroup-20261205.md"
LINT_ADDENDUM = ROOT / "prompts/ADDENDUM-stream-32-native-vi2-lint-retry-20261205.md"
GO_PIN = "0b763029b848221bd4a43ff8be9f4309c6565ba63122a0744adfd1c2efa124b2"
FIXTURE_PIN = "3ad5804297388555331b1080c8841c65ecb3bbf4c6953d0e98f0211b4081c0c4"
PREPARATION = legacy.PROBE_ROOT / "b11-qualification.cAcrc8AQ/pre_eval_input.json"
PREPARATION_PIN = "c5e374855f7fbc4f9962b6f52e39a35793d7d309749335df3283d0ed785c5f87"
CRITICALS_PIN = "d195f8e01a45bf5fa3fc9e7d9ff4298d85c9a6639dd802c35af261f036b989f3"
PROBES = {
    "T15": "b10-fit2-t15-93ffdf7d-5b10-432c-9717-decc01455df5",
    "T10": "b10-fit2-t10-305294ef-1de5-41e1-9552-69f13e050082",
}
STAGES = ("REFERENCE_SEAL", "PRE_EVAL", "L0_SEAL", "ASSOCIATIONS", "FINAL_AUDIT")
READINGS = (*legacy.BRIDGE_READINGS, legacy.PRIMARY_READING)
OUTPUT = Path("/vi2-output")
INPUT = Path("/vi2-input")
MAX_BYTES = 100 << 20


def _read(path):
    return audit._read_regular(path, limit=MAX_BYTES)


def _document(path):
    return audit._document(_read(path), "VI2_DOCUMENT")


def _write(path, document):
    with path.open("xb") as stream:
        stream.write(audit._canonical(document) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def _sync_directory(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _publish(source, target):
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(source), -100, os.fsencode(target), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), target)
    _sync_directory(source.parent)
    if source.parent != target.parent:
        _sync_directory(target.parent)


def _inventory(path, *, sync=False):
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"invalid VI.2 stage directory: {path}")
    files = {}
    for item in sorted(path.iterdir()):
        if item.name == "STAGE.json":
            continue
        info = item.lstat()
        if (not audit._FILENAME.fullmatch(item.name) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or not 0 < info.st_size <= MAX_BYTES or len(files) >= 128):
            raise ValueError(f"invalid VI.2 stage file: {item}")
        files[item.name] = {"sha256": audit._sha(_read(item)), "bytes": info.st_size}
        if sync:
            with item.open("rb") as stream:
                os.fsync(stream.fileno())
    if not files or sum(record["bytes"] for record in files.values()) > MAX_BYTES:
        raise ValueError(f"invalid VI.2 stage inventory: {path}")
    return files


def commit_stage(path, identity, parents, *, stage=None):
    """Durably bind an output inventory to its design and exact predecessor seals."""
    manifest = {"stage": path.name if stage is None else stage, "design_id": identity,
                "parents": parents, "files": _inventory(path, sync=True)}
    _write(path / "STAGE.json", manifest)
    _sync_directory(path)


def stage_pin(path, identity, parents):
    """Verify a sealed checkpoint against trusted lineage and the current bytes."""
    manifest = _read(path / "STAGE.json")
    expected = {"stage": path.name, "design_id": identity, "parents": parents, "files": _inventory(path)}
    audit._compare(audit._document(manifest, "VI2_STAGE"), expected, "VI2_STAGE", "foreign or altered checkpoint")
    return audit._sha(manifest)


def _authorize(config, intent):
    code = "VI2_AUTHORITY_REFUSED"
    audit._require((ROOT / config).absolute() == ROOT / CONFIG and (ROOT / intent).absolute() == ROOT / INTENT,
                   code, "signed synthetic configuration and intent required")
    audit._pin(_read(ROOT / CONFIG), "0c23f471e30ca0469e8f0f486fca3e8c2fd50f5e1901f41e05c352365a9e940f", code)
    audit._pin(_read(ROOT / INTENT), "a1a19337fe0482ed218a8a6e4e41b45639e07a7e6e380e8734f610a305641d4e", code)
    audit._pin(_read(GO), GO_PIN, code)
    audit._pin(_read(ADDENDUM), native._VI2_FIXTURE_AUTHORITY, code)
    audit._pin(_read(CGROUP_ADDENDUM), "9a7dc21f52eba0e6afe3321fa8447b6d58423697da0ab3d426960f6922273c96", code)
    audit._pin(_read(LINT_ADDENDUM), "a5593e827563defd28f0ce88d6838ccd2d868ec42b79f891b534c78968931b22", code)
    return _document(ROOT / INTENT)


def _admission():
    proof = Path(os.environ["STREAM32_VI2_ADMISSION"])
    admission = _document(proof)
    scratch = Path(os.environ["VI2_SCRATCH"])
    phase = os.environ["VI2_PHASE"]
    own_cgroup = "/sys/fs/cgroup" + Path("/proc/self/cgroup").read_text().strip().removeprefix("0::")
    limits = {"continuous": (150, 165), "resume": (180, 200)}
    if (phase not in limits or str(scratch) != admission["scratch"] or own_cgroup != admission["cgroup"]
            or proof.resolve().parent != JOURNAL / f"admission-{phase}"
            or not os.statvfs(proof).f_flag & os.ST_RDONLY or not (scratch / ".").is_dir()
            or str(scratch) != str(scratch.resolve()) or os.sched_getaffinity(0) != {0}
            or (admission["cpu_cap_s"], admission["wall_cap_s"]) != limits[phase] or admission["fd9"] != "CLOSED"
            or admission["Cpus_allowed_list"] != "0" or set(admission["DelegateControllers"]) != {"memory", "pids"}
            or not 0 < admission["RuntimeMaxSec"] + admission["TimeoutStopSec"] < min(limits[phase])
            or (Path(own_cgroup) / "memory.max").read_text().strip() != "4294967296"):
        raise ValueError("VI2_ADMISSION_REFUSED: foreign or unbounded worker")
    if os.path.lexists("/proc/self/fd/9"):
        raise ValueError("VI2_ADMISSION_REFUSED: FD9 inherited")
    with LOCK.open("rb") as fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            raise ValueError("VI2_ADMISSION_REFUSED: execution lock not held")
    return scratch, phase, admission


def _require_budget(admission, minimum_cpu, minimum_wall):
    cpu_usec = int(dict(line.split() for line in
                       (Path(admission["cgroup"]) / "cpu.stat").read_text().splitlines())["usage_usec"])
    wall_elapsed = (time.monotonic_ns() - admission["worker_started_monotonic_ns"]) / 1e9
    if (admission["cpu_cap_s"] - cpu_usec / 1e6 < minimum_cpu
            or admission["wall_cap_s"] - wall_elapsed < minimum_wall):
        raise ValueError("VI2_ADMISSION_REFUSED: remaining CPU or wall reserve is insufficient")


def _fixed_inputs():
    manifest = _read(JOURNAL / "VI2_DEPENDENCIES.sha256")
    required = (CONFIG, INTENT, str(GO.relative_to(ROOT)), str(ADDENDUM.relative_to(ROOT)),
                str(CGROUP_ADDENDUM.relative_to(ROOT)), str(LINT_ADDENDUM.relative_to(ROOT)),
                "tools/ops/run_stream32_native.sh", "tools/ops/qualify_stream32_native_vi2.py",
                "tools/ops/audit_stream32_native.py", "tools/ops/stream32_native_vi2_exports.py",
                "experiments/pca_info_online_native.py", "experiments/native_reference_qp.py",
                "tools/ops/qualify_stream32_native.py", "requirements.lock",
                "experiments/pca_info_online.py", "experiments/pca_drift_benchmark.py",
                "configs/pca_info_online_native.yaml", "experiments/native_reference_qp.R",
                "conda-torch.lock", ".venv/bin/python",
                str((qp._D6_PUBLICATION / "manifest.json").relative_to(ROOT)),
                str((qp._D6_PUBLICATION / "calibration.csv").relative_to(ROOT)),
                *(str((JOURNAL / name).relative_to(ROOT)) for name in
                  ("admission.py", "admission.sh", "qualification-phases.sh", "admission-r-interop.sh", "admission-b12.sh")))
    contents = {}
    for line in manifest.decode("utf-8").splitlines():
        pin, name = line.split("  ", 1)
        path = ROOT / name
        if name in contents or name not in required or not audit._is_digest(pin):
            raise ValueError("invalid VI.2 dependency inventory")
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != pin:
            raise ValueError(f"VI2_DEPENDENCY_CHANGED: {name}")
        contents[name] = pin
    if contents.keys() != set(required) or not os.statvfs(JOURNAL).f_flag & os.ST_RDONLY:
        raise ValueError("VI2_DEPENDENCY_CHANGED: incomplete or writable manifest")
    return {"schema": "VI2_SYNTHETIC_QUALIFICATION", "backend_id": legacy.BACKEND_ID,
            "fixture_manifest_sha256": FIXTURE_PIN, "dependency_manifest_sha256": audit._sha(manifest),
            "inputs": contents}


def _fixture_pins():
    manifest = _read(native._VI2_FIXTURE_DIR / "FIXTURE.sha256")
    audit._pin(manifest, FIXTURE_PIN, "VI2_SOURCE_VERIFY")
    files = dict(line.split("  ", 1)[::-1] for line in manifest.decode("ascii").splitlines())
    sizes = dict(zip(legacy.SOURCE_FILES, (12883184, 54032, 4063, 47), strict=True))
    audit._require({entry.name for entry in native._VI2_FIXTURE_DIR.iterdir()} ==
                   sizes.keys() | {"FIXTURE.sha256", "FIXTURE_SEAL.sha256"}, "VI2_SOURCE_VERIFY", "foreign fixture file")
    for name, size in sizes.items():
        data = _read(native._VI2_FIXTURE_DIR / name)
        audit._require(len(data) == size, "VI2_SOURCE_VERIFY", f"wrong file size: {name}")
        audit._pin(data, files[name], "VI2_SOURCE_VERIFY")
    return files


def _catalogues(projected, report, spans):
    projection_pin = native._frame_digest(projected)
    audit._require(projection_pin == report["projection"]["REFERENCE_SPAN"], "VI2_QP_FIXTURE", "foreign projection")
    criticals = _read(legacy.CRITICALS)
    audit._pin(criticals, CRITICALS_PIN, "VI2_QP_FIXTURE")
    raw_outputs, catalogues = {}, {}
    for trim, folder in PROBES.items():
        qp.encode_qp_input(projected, trim_id=trim, test_level=.05)
        data = _read(legacy.PROBE_ROOT / folder / "qp-raw.json")
        audit._pin(data, report["probe_hashes"][trim], "VI2_QP_FIXTURE")
        raw_outputs[trim] = audit._document(data, "VI2_QP_FIXTURE")
        catalogues[trim] = qp.validate_qp(qp.decode_qp_result(data), {
            "trim_id": trim, "backend": "P1P2", "critical_domain_status": "ATTESTED_MC_CRITICALS",
            "criticals_csv": criticals,
        }, spans)
    audit._require(catalogues["T15"].reference_status in {"AVAILABLE_ZERO", "AVAILABLE_NONEMPTY"},
                   "VI2_REFERENCE_STOP", "required T15 unavailable")
    catalogues["L1"] = qp.Catalog("L1", "AVAILABLE_NONEMPTY", 2, (), (4710, 4775), 5030,
                                 None, None, (), {}, "DATE_ONLY")
    catalogues["T15-zero"] = qp.Catalog("T15", "AVAILABLE_ZERO", 0, (), (), 5030,
                                       "WDMAX_NOT_REJECTED", "NOT_APPLICABLE", (), {}, "FIXTURE_ATTESTED")
    catalogues["T15-unavailable"] = qp.Catalog("T15", "UNAVAILABLE", None, (), (), 5030,
                                              None, None, ("FIXTURE_UNAVAILABLE",), {}, "NOT_ATTESTED")
    return catalogues, raw_outputs


def _reference(*, seal=False):
    started = time.monotonic_ns(), time.process_time_ns()
    pinned = _read(PREPARATION)
    audit._pin(pinned, PREPARATION_PIN, "VI2_SOURCE_VERIFY")
    preparation = audit._document(pinned, "VI2_SOURCE_VERIFY")
    file_pins = _fixture_pins()
    panel = np.full(native._PANEL_SHAPE, np.nan, dtype="<f8", order="F")
    attestations = []
    with native.inspect_vi2_fixture(native._VI2_FIXTURE_AUTHORITY) as metadata:
        calendar = native.build_calendar(metadata, {"horizon": 250})
        for span in native._SPAN_ROLES:
            attestation, block = native.read_vi2_fixture_span(metadata, span, native._VI2_FIXTURE_AUTHORITY)
            attestations.append(attestation)
            panel[slice(*span)] = block
    source = {"calls": sum(item.pread_calls for item in attestations), "bytes": sum(item.bytes_read for item in attestations),
              "roles": {role: digest for item in attestations for role, digest in item.role_digests.items()},
              "calendar_sha256": attestations[0].calendar_sha256}
    audit._compare(source, preparation["source"], "VI2_SOURCE_VERIFY", "bounded source witness mismatch")
    trace = {"pread_calls": source["calls"], "bytes": source["bytes"],
             "extents": [list(extent) for item in attestations for extent in item.extents]}
    audit.audit_source_reads(native._PANEL_SHAPE, native._HEADER_SIZE, 5031, list(native._SPAN_ROLES), trace)
    if seal:
        _write(OUTPUT / "source_verify.json", {"stage": "SOURCE_VERIFY", "source": source, "file_pins": file_pins,
                                               "trace": trace, "cut": [5031, "2020-01-01"]})
    print(f"VI2_COST SOURCE_VERIFY wall_ns={time.monotonic_ns() - started[0]} cpu_ns={time.process_time_ns() - started[1]}", flush=True)
    started = time.monotonic_ns(), time.process_time_ns()
    fits, ranks, maxima = legacy._fit_and_calibrate(panel, calendar)
    fit_ids = {key: legacy._digest([fit.block_sha256, native._frame_digest(fit.W), native._frame_digest(fit.center)])
               for key, fit in fits.items()}
    records = [{"reading": reading, "policy": policy, **value} for (reading, policy), value in ranks.items()]
    audit._compare(fit_ids, preparation["fits"], "VI2_FIT", "sealed fixture fit differs")
    audit._compare(records, preparation["rank_records"], "VI2_CAL", "sealed fixture ranks differ")
    for rank in records:
        claim = {key: value for key, value in rank.items() if key not in {"reading", "policy"}}
        for key in ("b", "h"):
            claim[key] = claim[key].hex()
        audit.audit_rank(maxima[rank["reading"], rank["policy"]], claim)
    calibration = {"stage": "FIT_CAL_SEAL", "fits": fit_ids, "source_id": legacy._digest(source),
                   "ranks": records, "maxima": [maxima[reading, policy] for reading, policy in ranks]}
    calibration_id = legacy._digest(calibration)
    if seal:
        _write(OUTPUT / "fit_cal.json", {**calibration, "calibration_id": calibration_id})
    print(f"VI2_COST FIT_CAL wall_ns={time.monotonic_ns() - started[0]} cpu_ns={time.process_time_ns() - started[1]}", flush=True)
    started = time.monotonic_ns(), time.process_time_ns()
    bridge = qp.load_bridge_thresholds(qp._D6_PUBLICATION / "manifest.json", qp._D6_PUBLICATION / "calibration.csv")
    audit._compare({"manifest": bridge.manifest_sha256, "calibration": bridge.calibration_sha256,
                    "thresholds": dict(bridge.thresholds)}, preparation["bridge"],
                   "VI2_BRIDGE", "historical threshold identity differs")
    a = native.project(panel[slice(*calendar.spans["A_LONG"])], fits["A"])
    reference = native.project(panel[slice(*calendar.spans["REFERENCE_SPAN"])], fits["B"])
    b = reference[calendar.spans["EVAL_PRE2020"][0] - calendar.spans["REFERENCE_SPAN"][0]:]
    monitor = {"source": source, "file_pins": file_pins, "trace": trace, "fits": fit_ids,
               "rank_records": records, "bridge_status": "AVAILABLE_FIXTURE", "bridge": preparation["bridge"],
               "calibration_id": calibration_id,
               "projection": {"A_LONG": native._frame_digest(a), "EVAL_PRE2020": native._frame_digest(b),
                              "REFERENCE_SPAN": native._frame_digest(reference)}}
    labels = {"probe_hashes": preparation["probe_hashes"], "projection": monitor["projection"],
              "calibration_id": calibration_id}
    catalogues, outputs = _catalogues(reference, labels, calendar.spans)
    summary = {key: {"status": item.reference_status, "onsets": list(item.onsets), "k": item.k}
               for key, item in catalogues.items()}
    stability = qp.resolution_stability(catalogues["T15"], catalogues["T10"])
    label_quality = qp.label_quality(catalogues["T15"], reference)
    audit._compare(summary, preparation["reference"], "VI2_REFERENCE", "catalogue witness differs")
    audit._compare({"status": stability.status, "pairs": list(map(list, stability.pairs))},
                   preparation["stability"], "VI2_REFERENCE", "resolution stability differs")
    labels.update(reference=summary, qp_raw=outputs, label_status=label_quality.status,
                  stability=preparation["stability"])
    print(f"VI2_COST REFERENCE_FIXTURE wall_ns={time.monotonic_ns() - started[0]} cpu_ns={time.process_time_ns() - started[1]}", flush=True)
    return monitor, labels, {"a": a, "b": b, "reference": reference, "dates": calendar.dates}


def _pre_claim(identity, reference_pin, monitor):
    return {"stage": "PRE_EVAL", "verdict": "PASS", "design_id": identity, "reference_sha256": reference_pin,
            "go_sha256": GO_PIN, "auditor_sha256": audit._sha(_read(Path(audit.__file__))),
            "score_lineage": legacy._digest({key: monitor[key] for key in
                                            ("source", "fits", "calibration_id", "projection", "bridge")})}


def _get_arrays(path):
    with np.load(path, allow_pickle=False) as arrays:
        return {key: arrays[key] for key in arrays.files}


def _monitor_calendar(dates):
    dates.flags.writeable = False
    return native._calendar_from_dates(dates, native._HORIZON)


def _replay(monitor, arrays, *, independent=False, bridge_available=True):
    calendar = _monitor_calendar(arrays["dates"])
    epochs, windows, paths = [], [], {}
    geometries = set()
    for key, role, readings in (("A", "A_LONG", READINGS[:2]), ("B", "EVAL_PRE2020", READINGS[2:])):
        a, _ = calendar.spans[role]
        frame = arrays[key.lower()]
        frame_pin = native._frame_digest(frame)
        audit._require(frame_pin == monitor["projection"][role], "VI2_REPLAY", "projected frame altered")
        if key == "A" and not bridge_available:
            continue
        frame_id = legacy._digest([monitor["fits"][key], role, frame_pin])
        levels = {reading: (monitor["bridge"]["thresholds"] if reading == READINGS[0] else
                            {item["policy"]: item["h"] for item in monitor["rank_records"] if item["reading"] == reading})
                  for reading in readings}
        replay = native.replay(calendar, frame_id, legacy.POLICIES, levels, native.ScoreCache(frame_id, role, frame))
        epochs.extend(replay.epochs)
        windows.extend(replay.windows)
        geometries.update((key, row.start, row.stop) for row in replay.windows)
        paths.update(replay.paths)
        if independent:
            witnesses = (*replay.epochs, replay.windows[0], replay.windows[-1])
            for row in witnesses:
                path = replay.paths[row.score_id]
                audit.audit_score(frame[row.start - a:row.stop - a], row.policy, path.masks, path.scores,
                                  threshold=row.threshold)
                audit._require(native.first_hit(path.scores, row.threshold) == row.first_hit,
                               "VI2_FINAL_REPLAY", "scalar first hit differs")
        if key == "A":
            by_reading = [{(row.start, row.stop, row.policy): row.score_id for row in (*replay.epochs, *replay.windows)
                           if row.reading == reading} for reading in readings]
            audit._require(by_reading[0] == by_reading[1], "VI2_REPLAY", "bridge readings did not share score IDs")
    cal_roles = ("HISTORICAL_CAL", "CAL_NATIVE") if bridge_available else ("CAL_NATIVE",)
    geometry = len(geometries) + sum(len(calendar.starts[role]) for role in cal_roles)
    if bridge_available:
        audit._require(geometry == 1221 and len(epochs) == 30 and len(paths) == 2649, "VI2_REPLAY", "geometry differs")
    ids = list(paths)
    document = {"epochs": list(map(legacy._csv_path, epochs)), "windows": list(map(legacy._csv_path, windows)),
                "score_ids": ids, "path_inventory_sha256": legacy._digest({
                    key: [native._frame_digest(path.masks.astype("<f8")), native._frame_digest(path.scores)]
                    for key, path in paths.items()}), "unique_windows_with_cal": geometry}
    return document, paths


def _save_replay(document, paths):
    lengths = [len(path.scores) for path in paths.values()]
    _write(OUTPUT / "replay.json", document)
    np.savez(OUTPUT / "paths.npz", sizes=lengths, masks=np.concatenate([path.masks for path in paths.values()]),
             scores=np.concatenate([path.scores for path in paths.values()]))


def _export(path, identity, reference_dir, l0_dir, *, independent=False):
    monitor = _document(reference_dir / "monitor.json")
    labels = _document(reference_dir / "labels.json")
    arrays = _get_arrays(reference_dir / "frame.npz")
    calendar = _monitor_calendar(arrays["dates"])
    catalogues, _ = _catalogues(arrays["reference"], labels, calendar.spans)
    document = _document(l0_dir / "replay.json")
    stored = _get_arrays(l0_dir / "paths.npz")
    if independent:
        recomputed, fresh = _replay(monitor, arrays, independent=True)
        audit._compare(recomputed, document, "VI2_FINAL_REPLAY", "independent replay differs")
        audit._require(np.array_equal(stored["scores"], np.concatenate([path.scores for path in fresh.values()]))
                       and np.array_equal(stored["masks"], np.concatenate([path.masks for path in fresh.values()])),
                       "VI2_FINAL_REPLAY", "mask or score bytes differ")
    epochs, windows = [tuple(native.ReplayRow(**row) for row in document[name]) for name in ("epochs", "windows")]
    positions = {row.score_id: row.start for row in (*epochs, *windows)}
    paths = {}
    offset = 0
    for key, length in zip(document["score_ids"], stored["sizes"], strict=True):
        start = positions[key]
        stop = offset + length
        paths[key] = native.ReplayPath(calendar.dates[start:start + length],
                                       stored["masks"][offset:stop], stored["scores"][offset:stop])
        offset = stop
    report = {**monitor, **labels, "reference_catalog_id": legacy._digest(labels),
              "calendar_dates": calendar.dates.astype(str).tolist(), "l0_paths": paths}
    return export(path, identity, report, catalogues, epochs, windows, arrays["reference"])


def _worker(stage, identity, reference_pin):
    reference_dir = INPUT / "reference"
    if stage == "REFERENCE_SEAL":
        monitor, labels, arrays = _reference(seal=True)
        _write(OUTPUT / "monitor.json", monitor)
        _write(OUTPUT / "labels.json", labels)
        np.savez(OUTPUT / "frame.npz", **arrays)
        np.savez(OUTPUT / "replay_frames.npz", **{key: arrays[key] for key in ("a", "b", "dates")})
    elif stage == "PRE_EVAL":
        monitor, labels, arrays = _reference()
        audit._compare(monitor, _document(reference_dir / "monitor.json"), "VI2_PRE_EVAL", "source, FIT or CAL differ")
        audit._compare(labels, _document(reference_dir / "labels.json"), "VI2_PRE_EVAL", "catalogue or labels differ")
        sealed = _get_arrays(reference_dir / "frame.npz")
        audit._require(all(np.array_equal(array, sealed[key]) for key, array in arrays.items()),
                       "VI2_PRE_EVAL", "projection differs")
        audit._require(os.statvfs(reference_dir).f_flag & os.ST_RDONLY, "VI2_PRE_EVAL", "producer inputs writable")
        _write(OUTPUT / "pre_eval.json", _pre_claim(identity, reference_pin, monitor))
    elif stage == "L0_SEAL":
        monitor = _document(reference_dir / "monitor.json")
        arrays = _get_arrays(reference_dir / "replay_frames.npz")
        audit._require(not (reference_dir / "labels.json").exists(), "VI2_REPLAY", "catalogue visible to replay")
        document, paths = _replay(monitor, arrays)
        _save_replay(document, paths)
    else:
        target = OUTPUT / "table-build"
        independent = stage == "FINAL_AUDIT"
        files = _export(target, identity, reference_dir, INPUT / "l0", independent=independent)
        if independent:
            observed = _inventory(INPUT / "tables")
            for name, metadata in files.items():
                audit._require(observed.get(name) == {key: metadata[key] for key in ("sha256", "bytes")},
                               "VI2_FINAL_EXPORT", f"independent export differs: {name}")
            audit._compare(_document(INPUT / "tables" / "inventory.json"), files, "VI2_FINAL_EXPORT", "inventory differs")
            _write(OUTPUT / "final_audit.json", {"stage": stage, "verdict": "PASS", "design_id": identity,
                                                "scope": ["epochs", "windows", "paths", "R7", "Q8"], "files": files})
            shutil.rmtree(target)
        else:
            for name in files:
                _publish(target / name, OUTPUT / name)
            target.rmdir()
            _write(OUTPUT / "inventory.json", files)


def _run_stage(stage, out, staging, identity, parents):
    parent = LOCK.parents[1]
    trading = "/home/m53/miniforge3/envs/Trading"
    args = ["/usr/bin/bwrap", "--die-with-parent", "--unshare-pid", "--proc", "/proc", "--dev", "/dev",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib64", "/lib64", "--ro-bind", str(ROOT), str(ROOT),
            "--ro-bind", str(parent / ".venv"), str(parent / ".venv"), "--ro-bind", trading, trading,
            "--tmpfs", str(ROOT / "logs"), "--tmpfs", str(ROOT / "data"), "--remount-ro", str(ROOT / "data"),
            "--bind", str(out), str(OUTPUT)]
    if stage != "L0_SEAL":
        paths = (legacy.CRITICALS, *(legacy.PROBE_ROOT / name / "qp-raw.json" for name in PROBES.values()))
        if stage in ("REFERENCE_SEAL", "PRE_EVAL"):
            paths += (PREPARATION,)
        for path in paths:
            args += ["--ro-bind", str(path), str(path)]
    args += ["--remount-ro", str(ROOT / "logs")]
    reference = staging / "REFERENCE_SEAL"
    if stage in ("REFERENCE_SEAL", "PRE_EVAL"):
        args += ["--ro-bind", str(FIXTURE), str(native._VI2_FIXTURE_DIR)]
    if stage == "L0_SEAL":
        for name in ("monitor.json", "replay_frames.npz"):
            args += ["--ro-bind", str(reference / name), str(INPUT / "reference" / name)]
    elif stage != "REFERENCE_SEAL":
        args += ["--ro-bind", str(reference), str(INPUT / "reference")]
    if stage in ("ASSOCIATIONS", "FINAL_AUDIT"):
        args += ["--ro-bind", str(staging / "L0_SEAL"), str(INPUT / "l0")]
    if stage == "FINAL_AUDIT":
        args += ["--ro-bind", str(staging / "ASSOCIATIONS"), str(INPUT / "tables")]
    args += ["--remount-ro", "/", "--chdir", str(ROOT),
             "--", str(ROOT / ".venv/bin/python"), "-IB", str(Path(__file__)), "--worker", stage, identity,
             parents.get("REFERENCE_SEAL", "-")]
    subprocess.run(args, check=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "HOME": str(OUTPUT),
                                        "TMPDIR": str(OUTPUT), "XDG_CACHE_HOME": str(OUTPUT)})


def _check_pre_eval(staging, identity, parents):
    monitor = _document(staging / "REFERENCE_SEAL/monitor.json")
    expected = _pre_claim(identity, parents["REFERENCE_SEAL"], monitor)
    return audit.verify_vi2_pre_eval_seal(_read(staging / "PRE_EVAL/pre_eval.json"),
                                         design_id=identity, reference_sha256=parents["REFERENCE_SEAL"],
                                         go_sha256=GO_PIN, auditor_sha256=expected["auditor_sha256"],
                                         score_lineage=expected["score_lineage"])


def _finish(scratch, staging, descriptor, identity, pins, publication):
    if publication.exists():
        stage_pin(publication, identity, pins)
        print("VI2_ALREADY_PUBLISHED", flush=True)
        return
    pending = scratch / "publish-pending"
    pending.mkdir()
    for stage, names in {
        "REFERENCE_SEAL": ("source_verify.json", "fit_cal.json", "monitor.json", "labels.json"),
        "PRE_EVAL": ("pre_eval.json",),
        "L0_SEAL": ("replay.json", "paths.npz"),
        "ASSOCIATIONS": tuple(name for name in _inventory(staging / "ASSOCIATIONS")),
        "FINAL_AUDIT": ("final_audit.json",),
    }.items():
        for name in names:
            shutil.copyfile(staging / stage / name, pending / name)
        shutil.copyfile(staging / stage / "STAGE.json", pending / f"{stage}.json")
    _write(pending / "DESIGN_DESCRIPTOR.json", descriptor)
    commit_stage(pending, identity, pins, stage=publication.name)
    publication.parent.mkdir(exist_ok=True)
    _publish(pending, publication)
    stage_pin(publication, identity, pins)
    print(f"VI2_PUBLISHED design_id={identity}", flush=True)


def run(config, intent):
    """Drive the existing operators through the sealed synthetic qualification chain."""
    instructions = _authorize(config, intent)
    scratch, phase, admission = _admission()
    descriptor = _fixed_inputs()
    descriptor["inputs"] = [[key, value] for key, value in sorted(descriptor["inputs"].items())]
    identity = audit.design_identity(descriptor)
    staging = scratch / instructions["staging"]
    staging.mkdir(exist_ok=True)
    journal = scratch / "phase.log"
    pins = {}
    for stage in STAGES:
        slot = staging / stage
        if slot.exists() or slot.is_symlink():
            pins[stage] = stage_pin(slot, identity, pins)
            print(f"VI2_REUSED {stage} {pins[stage]}", flush=True)
            continue
        if stage == "L0_SEAL":
            _check_pre_eval(staging, identity, pins)
        minimum = {"REFERENCE_SEAL": 4, "PRE_EVAL": 4, "L0_SEAL": 12, "ASSOCIATIONS": 4, "FINAL_AUDIT": 12}[stage]
        _require_budget(admission, minimum, minimum + 1)
        started = time.monotonic_ns()
        out = staging / f"{stage}.pending"
        out.mkdir()
        with journal.open("a") as stream:
            stream.write(f"START {stage}\n")
            stream.flush()
            os.fsync(stream.fileno())
        _run_stage(stage, out, staging, identity, pins)
        commit_stage(out, identity, pins, stage=stage)
        _publish(out, slot)
        pins[stage] = stage_pin(slot, identity, pins)
        print(f"VI2_SEALED {stage} {pins[stage]} wall_ns={time.monotonic_ns() - started}", flush=True)
        if phase == "resume" and stage in instructions["resume_boundaries"]:
            print(f"VI2_PLANNED_PAUSE {stage}", flush=True)
            return 76
    _check_pre_eval(staging, identity, pins)
    _require_budget(admission, 1, 2)
    _finish(scratch, staging, descriptor, identity, pins, scratch / instructions["publication"])
    return 0


def main(argv=None):
    """Validate authority before entering the qualification controller."""
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 4 and argv[0] == "--worker" and argv[1] in STAGES:
        if not OUTPUT.is_dir() or not os.statvfs(ROOT).f_flag & os.ST_RDONLY:
            raise ValueError("VI2_ADMISSION_REFUSED: worker requires scoped mounts")
        _worker(*argv[1:])
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--intent", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        return run(args.config, args.intent)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"{error}", file=sys.stderr, flush=True)
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
