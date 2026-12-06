from collections import defaultdict
import csv
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import yaml


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from experiments import native_reference_qp as qp
from experiments import pca_info_online_native as native
from tools.ops import audit_stream32_native as audit
from tools.ops import qualify_stream32_native as legacy
from tools.ops import qualify_stream32_native_vi2 as sealed
from tools.ops import run_stream32_native_production as control
from tools.ops import stream32_native_vi2_exports as tables


ROOT = control.ROOT
INPUT = Path("/inputs")
OUTPUT = sealed.OUTPUT
SOURCE = Path("/native-source")
R_HOME = control.MAIN / "external/stream-32-native-r"
R_SCRIPT = R_HOME / "env/bin/Rscript"
LIBRARY = R_HOME / "lib-p1p2"
ADAPTER = ROOT / "experiments/native_reference_qp.R"
BACKEND_SEAL = ROOT / "logs/stream-32-native/a2/b10-p2-green-7feb6f80-a2f2-47f5-9967-a9fffe042467/BACKEND_COMBINED_SEAL.sha256"
D6_FIT = Path("/home/m53/JEPA-stream-32-D6/logs/stream-32-d6/runs/D6_REDUCED_DESCRIPTIVE-04e606a47c780a00/SETUP")
D6_PINS = {"FIT.json": "24690bcf7b9f6f1964ff8e92b29aa1f4ff0008a1fc7caff8875f91adcac8344d",
           "FIT.npz": "6f2873ab302b66876e70a699de94fe001b31db81ad8bb0aa19619e64eb650b67"}
SOURCE_STAGES = {"SOURCE_VERIFY", "SOURCE_VERIFY_AUDIT"}
FIT_STAGES = {"FIT_CAL_AND_PROJECTIONS", "FIT_CAL_AUDIT"}
REFERENCE = "REFERENCE_ASSEMBLY_SEAL"
L0 = "BRIDGE_PRIMARY_REPLAY_L0_SEAL"
ASSOCIATIONS = "ASSOCIATIONS_Q5_Q6"
FINAL = "FINAL_AUDIT_OUTSIDE_DATING"
BINDINGS = {
    "FIT_CAL_AND_PROJECTIONS": {"SOURCE_VERIFY": ("dates.bin", "block_0.bin", "block_1.bin", "block_2.bin", "source.json")},
    "FIT_CAL_AUDIT": {"SOURCE_VERIFY_AUDIT": ("dates.bin", "block_0.bin", "block_1.bin", "block_2.bin", "source.json")},
    REFERENCE: {"FIT_CAL_AND_PROJECTIONS": ("monitor.json", "dating.npz"), "QP_T15": ("raw.json",), "QP_T10": ("raw.json",)},
    "PRE_EVAL": {
        "SOURCE_VERIFY": ("source.json",), "SOURCE_VERIFY_AUDIT": ("source.json",),
        "FIT_CAL_AND_PROJECTIONS": ("monitor.json", "dating.npz", "replay_frames.npz", "frame.bin"),
        "FIT_CAL_AUDIT": ("monitor.json", "dating.npz", "replay_frames.npz", "frame.bin"),
        REFERENCE: ("labels.json",), "QP_T15": ("raw.json", "wire.json"), "QP_T10": ("raw.json", "wire.json"),
        "QP_T15_AUDIT": ("raw.json", "wire.json"), "QP_T10_AUDIT": ("raw.json", "wire.json"),
    },
    L0: {"FIT_CAL_AND_PROJECTIONS": ("monitor.json", "replay_frames.npz"), "PRE_EVAL": ("pre_eval.json",)},
    ASSOCIATIONS: {"FIT_CAL_AND_PROJECTIONS": ("monitor.json", "dating.npz", "replay_frames.npz"),
                   REFERENCE: ("labels.json",), L0: ("replay.json", "paths.npz")},
    FINAL: {"FIT_CAL_AUDIT": ("monitor.json", "dating.npz", "replay_frames.npz"),
            REFERENCE: ("labels.json",), L0: ("replay.json", "paths.npz"), ASSOCIATIONS: ()},
    "ATOMIC_PUBLICATION": {ASSOCIATIONS: (), FINAL: ("final_audit.json",)},
}
SOURCE_MEASURES = ("physical_spans", "role_sha256", "pread_calls", "bytes_read", "protocol", "header_sha256",
                   "calendar_prefix_sha256", "assets_order_sha256", "splits_sha256")


def verify_signed_inputs(root, intent):
    """Verify the sealed hash-only evidence and the scientific configuration."""
    config = yaml.safe_load(control.pinned(root / control.CONFIG, control.FIXED[control.CONFIG]))
    descriptor = control.document(control.pinned(root / control.QUALIFIED / "NATIVE_DESIGN_DESCRIPTOR.json", control.DESIGN))
    control.check(config["authorization"] is None and config["native_pre2020_go"] == "NOT_GRANTED"
                  and intent["source"] == descriptor["source"]
                  and intent["qp"]["backend_id"] == config["backend_id"] == control.BACKEND
                  and config["execution_mode"] == intent["execution_mode"] == "NATIVE_REAL_OBSERVATIONAL"
                  and control.stage_layout(intent), "production design differs")
    source = config["source"]
    snapshot = root / source["attestation"]
    seal = snapshot.parents[1] / "SPAN_ATTESTATION_SEAL.sha256"
    content = control.pinned(seal, intent["source"]["sealed_attestation_sha256"])
    control.check(any(line == f"{source['attestation_sha256']}  {snapshot}"
                      for line in content.decode().splitlines()), "hash-only seal lacks source attestation")
    evidence = control.document(control.pinned(snapshot, source["attestation_sha256"]))
    expected = {"physical_spans": intent["source"]["physical_spans"], "bytes_read": source["value_bytes"],
                **{name: source[name] for name in SOURCE_MEASURES if name not in ("physical_spans", "bytes_read")}}
    control.check(evidence["scope"] == "HASH_ONLY_PRE2020"
                  and {name: evidence[name] for name in expected} == expected, "foreign source attestation")
    control.pinned(root / config["l1"]["source"], config["l1"]["sha256"])
    return expected


def historical_fit(fit, block, dates):
    witness = INPUT / "historical"
    present = {name: control.pinned(witness / name, digest) for name, digest in D6_PINS.items()
               if os.path.lexists(witness / name)}
    if present.keys() != D6_PINS.keys():
        return "BRIDGE_UNAVAILABLE", {"reason": "SEALED_HISTORICAL_FIT_WITNESS_INCOMPLETE", "pins": sorted(present)}
    sidecar = control.document(present["FIT.json"])
    block_sha = control.sha(np.ascontiguousarray(block, dtype="<f8").tobytes())
    dates_sha = control.sha("".join(f"{day}\n" for day in dates).encode("ascii"))
    control.check(block_sha == "71b669ff42c1a2dac747454a99970f264d289235d843ec4bb6ad13244340715e"
                  and dates_sha == sidecar["source_dates_sha256"] and sidecar["npz_sha256"] == D6_PINS["FIT.npz"],
                  "C9: D6 historical FIT source differs")
    expected = {"mean": fit.mean, "center": fit.center, "sigma": fit.sigma, "shrinkage": np.array([fit.shrinkage]),
                "lam": fit.lam, "vectors": fit.V, "whitening": fit.W}
    with np.load(io.BytesIO(present["FIT.npz"]), allow_pickle=False) as arrays:
        control.check(set(arrays.files) == expected.keys() and all(
            np.array_equal(arrays[name], value) for name, value in expected.items()), "C9: D6 FIT state differs")
    return "AVAILABLE", {"fit_sha256": sidecar["fit_sha256"], "pins": D6_PINS}


def calibration_maxima(windows, policy):
    """Reduce H250 cold paths using the historical scan arithmetic and count-indexed constants."""
    kernel = native.historical
    order = native._MASK_ORDERS.get(policy)
    costs = kernel.cost_vectors(native._GAMMA_M, 20)["MIX"] if order is not None else None
    s2 = native._SCAN_PRIOR
    counts = np.arange(251) * s2
    penalty, denominator = -0.5 * np.log1p(counts), 2.0 * (1.0 + counts)
    maxima = []
    for offset in range(0, len(windows), native._REPLAY_BATCH):
        frame = windows[offset:offset + native._REPLAY_BATCH]
        masks = (np.ones_like(frame, dtype=bool) if order is None else
                 kernel.online_masks(frame, native._MASK_WINDOW, costs, order))
        shape = (len(frame), 251, 20)
        n, d = np.zeros(shape, dtype=np.int64), np.zeros(shape)
        np.cumsum(masks, axis=1, out=n[:, 1:])
        np.cumsum(np.where(masks, frame, 0.0), axis=1, out=d[:, 1:])
        maximum = np.full(len(frame), -np.inf)
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            for t in range(1, 251):
                length = n[:, t, None] - n[:, :t]
                score = d[:, t, None] - d[:, :t]
                np.multiply(s2 * score, score, out=score)
                score /= denominator[length]
                score += penalty[length]
                np.maximum(maximum, score.sum(axis=-1).max(axis=1), out=maximum)
        maxima.extend(map(float, maximum))
    return maxima


def fit_and_calibrate(panel, calendar):
    fits, ranks, maxima = {}, {}, {}
    for key, fit_kind, fit_role, cal_role, reading in (
        ("A", "A_OLD_ZERO_CENTER", "FIT_OLD", "HISTORICAL_CAL", legacy.BRIDGE_READINGS[1]),
        ("B", "B_NATIVE_FIT_MEAN", "FIT_NATIVE", "CAL_NATIVE", legacy.PRIMARY_READING),
    ):
        start, stop = calendar.spans[fit_role]
        block = panel[start:stop]
        fits[key] = native.fit_reference(block, fit_kind, {"role": fit_role, "rows": (start, stop),
                                                          "block_sha256": native._frame_digest(block)})
        start, stop = calendar.spans[cal_role]
        frame = native.project(panel[start:stop], fits[key])
        windows = np.stack([frame[day - start:day - start + 250] for day in calendar.starts[cal_role]])
        for policy in legacy.POLICIES:
            values = calibration_maxima(windows, policy)
            ranks[reading, policy], maxima[reading, policy] = vars(qp.rank_threshold(values)), values
    return fits, ranks, maxima


def fit_stage(source, arrays, bridge_dir):
    calendar = sealed._monitor_calendar(arrays["dates"])
    panel = np.full(native._PANEL_SHAPE, np.nan, dtype="<f8", order="C")
    for index, span in enumerate(native._SPAN_ROLES):
        panel[slice(*span)] = arrays[f"block_{index}"]
    fits, ranks, maxima = fit_and_calibrate(panel, calendar)
    fit_ids = {key: legacy._digest([fit.block_sha256, native._frame_digest(fit.W), native._frame_digest(fit.center)])
               for key, fit in fits.items()}
    records = [{"reading": reading, "policy": policy, **value} for (reading, policy), value in ranks.items()]
    for rank in records:
        claim = {key: value for key, value in rank.items() if key not in {"reading", "policy"}}
        for key in ("b", "h"):
            claim[key] = claim[key].hex()
        reading, policy = rank["reading"], rank["policy"]
        audit.audit_rank(maxima[reading, policy], claim)
        control.check((rank["n"], rank["r"]) == ((189, 8) if reading == legacy.PRIMARY_READING else (151, 6)),
                      "C9: unexpected calibration rank")
    bridge = qp.load_bridge_thresholds(bridge_dir / "manifest.json", bridge_dir / "calibration.csv")
    start, stop = calendar.spans["FIT_OLD"]
    status, historical = historical_fit(fits["A"], panel[start:stop], calendar.dates[start:stop])
    a = native.project(panel[slice(*calendar.spans["A_LONG"])], fits["A"])
    reference = native.project(panel[slice(*calendar.spans["REFERENCE_SPAN"])], fits["B"])
    b = reference[calendar.spans["EVAL_PRE2020"][0] - calendar.spans["REFERENCE_SPAN"][0]:]
    monitor = {"source": source, "fits": fit_ids, "rank_records": records,
               "calibration_id": legacy._digest([fit_ids, records, list(maxima.values())]),
               "maxima": list(maxima.values()), "bridge_status": status,
               "bridge": {"thresholds": dict(bridge.thresholds), "manifest": bridge.manifest_sha256,
                          "calibration": bridge.calibration_sha256,
                          **historical},
               "projection": {"A_LONG": native._frame_digest(a), "EVAL_PRE2020": native._frame_digest(b),
                              "REFERENCE_SPAN": native._frame_digest(reference)}}
    return monitor, {"a": a, "b": b, "dates": calendar.dates}, reference


def backend_descriptor(root=ROOT):
    return control.document(control.pinned(root / control.QUALIFIED / "NATIVE_DESIGN_DESCRIPTOR.json", control.DESIGN))


def verify_r_environment_tree():
    tree = R_HOME / "attest/destination.tree"
    payload = control.pinned(tree, "22923d7710b7b125c41f3435fbf0a9fa7d12bef2a6e80fec73451c865a3983eb")
    hashes = []
    links = set()
    for row in payload.splitlines():
        if row.startswith(b"LINK "):
            name, marker, target = row[5:].decode("utf-8").partition(" -> ")
            relative = Path(name)
            control.check(marker and name.startswith("env/") and ".." not in relative.parts and name not in links
                          and os.readlink(R_HOME / relative) == target, "pinned R environment symlink differs")
            links.add(name)
        else:
            hashes.append(row)
    entries = control.manifest_rows(b"\n".join(hashes))
    control.check(not entries.keys() & links and all(name.startswith(("env/", "lib-official/"))
                  and not (R_HOME / name).is_symlink() for name in entries), "pinned R environment file layout differs")
    subprocess.run(["/usr/bin/sha256sum", "--quiet", "--strict", "-c", "-"], cwd=R_HOME, check=True,
                   input=b"\n".join(hashes) + b"\n")


def verify_backend(descriptor, *, full=True):
    backend = descriptor["backend"]
    components = backend["backend_components"]
    control.check(backend["backend_id"] == control.BACKEND and descriptor["execution_mode"] == "NATIVE_REAL_OBSERVATIONAL",
                  "foreign production backend identity")
    control.pinned(BACKEND_SEAL, backend["backend_combined_seal_sha256"])
    control.pinned(R_HOME / "locks/environment.explicit", components["r_environment_lock_sha256"])
    control.pinned(R_HOME / "attest/ENV_SEAL.sha256", descriptor["environment"]["env_seal_sha256"])
    audit._pin(sealed._read(R_SCRIPT), descriptor["rscript_sha256"], "PRODUCTION_RSCRIPT")
    control.pinned(ADAPTER, descriptor["r_adapter_sha256"])
    control.pinned(legacy.CRITICALS, components["tables_sha256"]["csv"])
    control.pinned(BACKEND_SEAL.parent / "inputs/criticals.R", components["tables_sha256"]["R"])
    tree = R_HOME / "attest/p1p2/p1p2.tree.sha256"
    entries = control.manifest_rows(control.pinned(tree, components["combined_tree_sha256"]))
    control.check({str(path.relative_to(LIBRARY)) for path in LIBRARY.rglob("*") if path.is_file()} == entries.keys(),
                  "foreign installed P1+P2 tree")
    subprocess.run(["/usr/bin/sha256sum", "--quiet", "--strict", "-c", str(tree)], cwd=LIBRARY, check=True)
    if full:
        verify_r_environment_tree()


def sandbox(out):
    return ["/usr/bin/bwrap", "--die-with-parent", "--unshare-net", "--unshare-pid", "--unshare-ipc",
            "--new-session", "--proc", "/proc", "--dev", "/dev", "--ro-bind", "/usr", "/usr",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--ro-bind-try", "/etc/ld.so.cache", "/etc/ld.so.cache", "--bind", str(out), str(OUTPUT),
            "--dir", str(INPUT), "--dir", str(SOURCE), "--chdir", str(OUTPUT),
            "--setenv", "HOME", str(OUTPUT), "--setenv", "TMPDIR", str(OUTPUT)]


def ro(path, target):
    return ["--ro-bind", str(path), str(target)]


def r_command(out, frame, trim):
    control.check(trim in ("T15", "T10"), "unsigned trim")
    return [*sandbox(out), *ro(R_HOME / "env", R_HOME / "env"), *ro(LIBRARY, LIBRARY),
            *ro(frame, INPUT / "frame.bin"), *ro(ADAPTER, INPUT / ADAPTER.name),
            "--setenv", "R_LIBS_USER", str(LIBRARY), "--setenv", "R_LIBS_SITE", "",
            "--remount-ro", "/", "--", "/usr/bin/bash", "-ec",
            'exec "$@" > /vi2-output/raw.json 2> /vi2-output/r.stderr',
            "r", str(R_SCRIPT), "--vanilla", str(INPUT / ADAPTER.name), "fit-p1p2", trim, ".05"]


def execute_r(out, frame, trim):
    descriptor = backend_descriptor()
    verify_backend(descriptor)
    subprocess.run(r_command(out, frame, trim), env=control.DETERMINISTIC_ENV, check=True)
    stderr = out / "r.stderr"
    if stderr.stat().st_size == 0:
        stderr.unlink()
    raw = sealed._read(out / "raw.json")
    validated = catalog(raw, trim, legacy.CRITICALS.read_bytes())
    control.write(out / "wire.json", {"backend_id": control.BACKEND, "trim": trim, "status": validated.reference_status,
                                     "reasons": list(validated.reasons), "frame_sha256": control.sha(frame.read_bytes()),
                                     "raw_sha256": control.sha(raw), "stderr_sha256": control.sha(stderr.read_bytes())
                                     if stderr.exists() else control.sha(b"")})
    control.check(trim == "T10" or validated.reference_status in qp._AVAILABLE_CATALOGUES, "C9: required T15 unavailable")


def catalog(raw, trim, criticals):
    return qp.validate_qp(qp.decode_qp_result(raw), {"trim_id": trim, "backend": "P1P2",
                          "critical_domain_status": "ATTESTED_MC_CRITICALS", "criticals_csv": criticals},
                          {"REFERENCE_SPAN": qp._QP_SPAN})


def l1_catalog(path, dates):
    digest = os.environ.get("STREAM32_NATIVE_FIXTURE_L1_SHA256",
                            "81be7bfb71535e6fd95b92fe50baa484748a16e7279898c6568f3c4774ea0f1d")
    raw = control.pinned(path, digest)
    rows = list(csv.DictReader(io.StringIO(raw.decode())))
    onsets = tuple(int(row["onset_index"]) for row in rows)
    control.check(onsets == (4710, 4775) and all(
        row["onset_date"] == str(dates[index]) and row["end_old_date"] == str(dates[index - 1])
        and row["as_of"] == "INHERITED_HISTORY_THROUGH_2025" for index, row in zip(onsets, rows, strict=True)),
        "C9: L1 geometry, dates or provenance differ")
    return qp.Catalog("L1", "AVAILABLE_NONEMPTY", len(onsets), (), onsets, 5030, None, None, (), {}, "DATE_ONLY")


def reference_labels(fit, qp_paths):
    arrays = sealed._get_arrays(fit / "dating.npz")
    frame = arrays["reference"]
    criticals = control.pinned(INPUT / "criticals.csv", qp._QP_MC_CRITICALS_SHA256)
    raws = {trim: sealed._read(path) for trim, path in qp_paths.items()}
    catalogues = {trim: catalog(raw, trim, criticals) for trim, raw in raws.items()}
    control.check(catalogues["T15"].reference_status in qp._AVAILABLE_CATALOGUES, "C9: required T15 unavailable")
    catalogues["L1"] = l1_catalog(INPUT / "l1.csv", arrays["dates"])
    quality = qp.label_quality(catalogues["T15"], frame)
    stability = qp.resolution_stability(catalogues["T15"], catalogues["T10"])
    labels = {"qp_raw": {trim: control.document(raw) for trim, raw in raws.items()},
              "catalogues": {trim: {"status": item.reference_status, "onsets": list(item.onsets),
                                    "k": item.k, "reasons": list(item.reasons)} for trim, item in catalogues.items()},
              "projection_sha256": native._frame_digest(frame), "resolution_status": stability.status,
              "stability_pairs": list(stability.pairs), "label_status": quality.status, "backend_id": control.BACKEND}
    return labels


def pre_claim(monitor, parents):
    return {"stage": "PRE_EVAL", "verdict": "PASS", "design_id": control.DESIGN,
            "reference_sha256": parents[REFERENCE], "go_sha256": parents["go_sha256"],
            "auditor_sha256": control.sha(Path(__file__).read_bytes()), "score_lineage": legacy._digest(monitor)}


def verify_pre_eval(path, monitor, parents):
    claim = pre_claim(monitor, parents)
    return audit.verify_vi2_pre_eval_seal(sealed._read(path), **{
        key: value for key, value in claim.items() if key not in ("stage", "verdict")})


def manifest_replay(fit, parents, *, independent=False):
    monitor = sealed._document(fit / "monitor.json")
    arrays = sealed._get_arrays(fit / "replay_frames.npz")
    if not independent:
        verify_pre_eval(INPUT / "PRE_EVAL/pre_eval.json", monitor, parents)
    record, paths = sealed._replay(monitor, arrays, independent=independent,
                                   bridge_available=monitor["bridge_status"] == "AVAILABLE")
    record.update(pre_eval_sha256=parents["PRE_EVAL"], reference_sha256=parents[REFERENCE],
                  calibration_id=monitor["calibration_id"])
    return record, paths


def export_native(directory, monitor, labels, projected, dates, epochs, windows, paths):
    criticals = control.pinned(INPUT / "criticals.csv", qp._QP_MC_CRITICALS_SHA256)
    catalogues = {trim: catalog(control.canonical(raw), trim, criticals) for trim, raw in labels["qp_raw"].items()}
    catalogues["L1"] = l1_catalog(INPUT / "l1.csv", dates)
    result = defaultdict(list)
    result["reference_thresholds.csv"] = [{**rank, "rule": "GE_NEXTAFTER"} for rank in monitor["rank_records"]]
    result["epoch_results.csv"] = [tables._path_row(row) for row in epochs]
    result["window_metrics.csv"] = [tables._path_row(row) for row in windows]
    spans = sealed._monitor_calendar(dates).spans
    date_strings = dates.astype(str).tolist()
    result["calendar.csv"] = [{"role": role, "index_abs": index, "date": date_strings[index]}
                              for role, (start, stop) in spans.items() for index in range(start, stop)]
    tables._l0_details(result, epochs, paths, date_strings)
    stability = qp.resolution_stability(catalogues["T15"], catalogues["T10"])
    readings = tuple(dict.fromkeys(row.reading for row in epochs))
    grouped = {reading: tuple(row for row in epochs if row.reading == reading) for reading in readings}
    long_windows = tuple(row for row in windows if row.role in qp._REPLAY_SPANS)
    diagnostics = {}
    catalogue_pin = legacy._digest(labels)
    for key, item in catalogues.items():
        identity = {"catalogue_id": key, "backend_id": control.BACKEND if key != "L1" else None,
                    "qualification": "DESCRIPTIVE_ONLY" if key != "L1" else "DATE_ONLY"}
        start, stop = qp._onset_support(item.trim_id)
        result["reference_catalog_status.csv"].append({
            **identity, "reference_status": item.reference_status, "trim_id": item.trim_id,
            "inference_mode": item.inference_mode, "n_selected": item.k, "support_start": start, "support_end": stop,
            "reason": ",".join(item.reasons) or None, "seal": catalogue_pin, "as_of": tables.AS_OF,
        })
        if item.reference_status not in qp._AVAILABLE_CATALOGUES:
            diagnostics[key] = {"reference_status": item.reference_status, "reasons": list(item.reasons)}
            continue
        tables._reference_rows(result, identity, item, labels["qp_raw"].get(key, {}), projected,
                               date_strings, stability.status)
        diagnostics[key] = {"reference_status": item.reference_status,
                            "readings": {reading: tables._association_rows(result, identity, item, rows, reading)
                                         for reading, rows in grouped.items()},
                            "quiet": tables._quiet_rows(result, identity, item, long_windows)}
    pairs = [*stability.pairs, *((a, None) for a in stability.unmatched_t15 or ()),
             *((None, b) for b in stability.unmatched_t10 or ())]
    result["reference_resolution_stability.csv"] = [
        {"catalogue_id": "T15", "backend_id": control.BACKEND, "qualification": "DESCRIPTIVE_ONLY",
         "sensitivity_catalogue_id": "T10", "pair_id": index, "onset_t15": a, "onset_t10": b,
         "distance": abs(a - b) if a is not None and b is not None else None,
         "status": "MATCHED" if a is not None and b is not None else "UNMATCHED",
         "n_t15": catalogues["T15"].k, "n_t10": catalogues["T10"].k}
        for index, (a, b) in enumerate(pairs, 1)]
    primary = catalogues["T15"]
    main = diagnostics["T15"]["readings"][legacy.PRIMARY_READING]
    summaries = tuple(main["summaries"].values())
    in_scope = any(row["n_in_scope"] for row in summaries)
    common = bool(main["sensitivity"]["FIXED_DATE_RADIUS20"]["common_h60"]) and all(row["n_h60"] for row in summaries)
    status = ("REFERENCE_ZERO_BREAKS" if primary.k == 0 else "NO_IN_SCOPE_REFERENCE_EVENT" if not in_scope else
              "REFERENCE_BENCHMARK_AVAILABLE" if common else "INSUFFICIENT_COMMON_OPPORTUNITY")
    return qp.export_native_tables(
        directory, control.DESIGN, result,
        backend_provenance={"backend_id": control.BACKEND, "backend_status": "AVAILABLE",
                            "mechanical_status": "QUALIFIED", "screen_status": "NOT_RUN_R3_OFF",
                            "critical_domain_status": "ATTESTED_MC_CRITICALS", "inference_mode": "DESCRIPTIVE_ONLY",
                            "native_assumptions_status": "NOT_ESTABLISHED", "bridge_status": monitor["bridge_status"]},
        benchmark={"benchmark_status": status, "reference_status": primary.reference_status,
                   "execution_status": "COMPLETE", "primary": ["QP_B_T15", legacy.PRIMARY_READING],
                   "resolution_status": stability.status, "catalogue_diagnostics": diagnostics,
                   "point_metrics_available": in_scope, "loss60_available": common,
                   "fpr_claim": "DESCRIPTIVE_NO_FPR_CLAIM", "post2020_status": "POST2020_BLOCKED"},
    )


def reduction(stage, fit, parents):
    monitor = sealed._document(fit / "monitor.json")
    labels = sealed._document(INPUT / REFERENCE / "labels.json")
    arrays = sealed._get_arrays(fit / "dating.npz")
    replay = sealed._document(INPUT / L0 / "replay.json")
    control.check(replay["pre_eval_sha256"] == parents["PRE_EVAL"] and replay["reference_sha256"] == parents[REFERENCE]
                  and replay["calibration_id"] == monitor["calibration_id"], "C9: L0 lineage differs")
    stored = sealed._get_arrays(INPUT / L0 / "paths.npz")
    if stage == FINAL:
        rebuilt, fresh = manifest_replay(fit, parents, independent=True)
        audit._compare(replay, rebuilt, "FINAL_AUDIT", "independent replay differs")
        control.check(np.array_equal(stored["scores"], np.concatenate([path.scores for path in fresh.values()]))
                      and np.array_equal(stored["masks"], np.concatenate([path.masks for path in fresh.values()]))
                      and list(stored["sizes"]) == [len(path.scores) for path in fresh.values()],
                      "C9: independently replayed paths differ")
    epochs, windows = [tuple(native.ReplayRow(**row) for row in replay[name]) for name in ("epochs", "windows")]
    positions = {row.score_id: row.start for row in (*epochs, *windows)}
    paths = {}
    offset = 0
    for key, size in zip(replay["score_ids"], stored["sizes"], strict=True):
        start = positions[key]
        end = offset + size
        paths[key] = native.ReplayPath(arrays["dates"][start:start + size], stored["masks"][offset:end],
                                       stored["scores"][offset:end])
        offset = end
    control.check(offset == len(stored["scores"]) == len(stored["masks"]), "C9: L0 path length differs")
    target = OUTPUT / "table-build"
    files = export_native(target, monitor, labels, arrays["reference"], arrays["dates"], epochs, windows, paths)
    if stage == ASSOCIATIONS:
        for name in files:
            sealed._publish(target / name, OUTPUT / name)
        control.write(OUTPUT / "inventory.json", files)
    else:
        observed = sealed._inventory(INPUT / ASSOCIATIONS)
        control.check(all(observed[name] == {key: item[key] for key in ("sha256", "bytes")}
                          for name, item in files.items()), "C9: final FAIR exports differ")
        audit._compare(sealed._document(INPUT / ASSOCIATIONS / "inventory.json"), files,
                       "FINAL_AUDIT", "export inventory differs")
        journal = [control.document(line) for line in sealed._read(INPUT / "journal.jsonl").splitlines()]
        caps = control.stage_layout(control.document(sealed._read(INPUT / "intent.json")))
        current = journal.pop()
        control.check(current["event"] == "ADMITTED" and current["unit_stage"] == FINAL
                      and current["parents"] == parents and len(journal) % 2 == 0, "C9: final audit journal differs")
        usage = {}
        for admitted, terminal in zip(journal[::2], journal[1::2], strict=True):
            name = admitted["unit_stage"]
            control.check(admitted["event"] == "ADMITTED" and terminal["event"] == "TERMINAL"
                          and terminal["verdict"] == "PASS" and terminal["unit_stage"] == name
                          and admitted["realization_id"] == terminal["realization_id"] == parents["realization_id"]
                          and terminal["pin"] == parents[name] and name not in usage
                          and control.within_reservation(terminal["usage"], caps[name]),
                          "C9: final audit reservation or checkpoint differs")
            usage[name] = terminal["usage"]
        control.write(OUTPUT / "final_audit.json", {"stage": "FINAL_AUDIT", "verdict": "PASS",
                                                   "design_id": control.DESIGN, "parents": parents, "files": files,
                                                   "completed_unit_usage": usage})
        shutil.rmtree(target)
    if target.exists():
        target.rmdir()


def stage_worker(stage, parents):
    control.check(os.statvfs("/").f_flag & os.ST_RDONLY and not os.statvfs(OUTPUT).f_flag & os.ST_RDONLY
                  and not os.path.lexists("/proc/self/fd/9"), "C9: worker lacks scoped mounts")
    if stage in control.SHORT_AUDITS and control.READY_MOUNT.exists():
        control.READY_MOUNT.write_bytes(b"READY\n")
    fit = INPUT / "FIT_CAL_AND_PROJECTIONS"
    audit_fit = INPUT / "FIT_CAL_AUDIT"
    if stage in FIT_STAGES:
        source = INPUT / ("SOURCE_VERIFY" if stage == "FIT_CAL_AND_PROJECTIONS" else "SOURCE_VERIFY_AUDIT")
        blocks = {"dates": np.frombuffer(sealed._read(source / "dates.bin"), dtype="<M8[D]")}
        for index, (start, stop) in enumerate(native._SPAN_ROLES):
            block = sealed._read(source / f"block_{index}.bin")
            blocks[f"block_{index}"] = np.frombuffer(block, dtype="<f8").reshape((stop - start, 239), order="F")
        monitor, frames, dating = fit_stage(sealed._document(source / "source.json"),
                                           blocks, qp._D6_PUBLICATION)
        control.write(OUTPUT / "monitor.json", monitor)
        np.savez(OUTPUT / "replay_frames.npz", **frames)
        np.savez(OUTPUT / "dating.npz", reference=dating, dates=frames["dates"])
        (OUTPUT / "frame.bin").write_bytes(qp.encode_qp_input(dating, trim_id="T15", test_level=.05))
    elif stage == REFERENCE:
        labels = reference_labels(fit, {trim: INPUT / f"QP_{trim}/raw.json" for trim in qp._QP_TRIMS})
        control.write(OUTPUT / "labels.json", labels)
    elif stage == "PRE_EVAL":
        for name in ("monitor.json", "dating.npz", "replay_frames.npz", "frame.bin"):
            control.check(sealed._read(fit / name) == sealed._read(audit_fit / name), "C9: independent FIT/CAL differs")
        control.check(sealed._read(INPUT / "SOURCE_VERIFY/source.json") ==
                      sealed._read(INPUT / "SOURCE_VERIFY_AUDIT/source.json"), "C9: independent source differs")
        dating = sealed._get_arrays(audit_fit / "dating.npz")["reference"]
        frame = qp.encode_qp_input(dating, trim_id="T15", test_level=.05)
        control.check(frame == sealed._read(audit_fit / "frame.bin"), "C9: QP frame differs from audited projection")
        for trim in qp._QP_TRIMS:
            for suffix in ("", "_AUDIT"):
                slot = INPUT / f"QP_{trim}{suffix}"
                raw, wire = sealed._read(slot / "raw.json"), sealed._document(slot / "wire.json")
                control.check(wire["backend_id"] == control.BACKEND and wire["trim"] == trim
                              and wire["frame_sha256"] == control.sha(frame)
                              and wire["raw_sha256"] == control.sha(raw), "C9: QP frame or result lineage differs")
            control.check(raw == sealed._read(INPUT / f"QP_{trim}/raw.json"), "C9: independent QP wire result differs")
        labels = reference_labels(audit_fit, {trim: INPUT / f"QP_{trim}_AUDIT/raw.json" for trim in qp._QP_TRIMS})
        audit._compare(labels, sealed._document(INPUT / REFERENCE / "labels.json"), "PRE_EVAL", "catalogue differs")
        control.write(OUTPUT / "pre_eval.json", pre_claim(sealed._document(fit / "monitor.json"), parents))
    elif stage == L0:
        control.check(not (INPUT / REFERENCE).exists() and not (INPUT / "l1.csv").exists(),
                      "C9: catalogue exposed to score producer")
        sealed._save_replay(*manifest_replay(fit, parents))
    elif stage in (ASSOCIATIONS, FINAL):
        reduction(stage, fit if stage == ASSOCIATIONS else audit_fit, parents)
    else:
        raise ValueError(f"unrecognized scientific stage {stage}")


def launch_stage(stage, out, staging, parents, intent, *, fixture=None):
    """Construct explicit mounts for one scientific or trusted-controller unit."""
    unit_caps = control.stage_layout(intent)
    control.check(stage in unit_caps, "unsigned stage")
    if stage.startswith("QP_"):
        kind = "FIT_CAL_AUDIT" if stage.endswith("_AUDIT") else "FIT_CAL_AND_PROJECTIONS"
        pin_parent(staging, parents, kind)
        return [str(control.PYTHON), "-IB", str(Path(__file__)), "--r", str(out),
                str(staging / kind / "frame.bin"), stage.split("_")[1]]
    if stage in control.CONTROLLER_STAGES:
        if stage == "ATOMIC_PUBLICATION":
            report = sealed._document(staging / FINAL / "final_audit.json")
            control.check(report["verdict"] == "PASS" and report["design_id"] == control.DESIGN
                          and report["parents"] == {key: value for key, value in parents.items()
                                                   if key != FINAL and not key.startswith("RESUME_FINAL_")},
                          "C9: missing or foreign final audit")
            for name in report["files"]:
                control.check(audit._FILENAME.fullmatch(name) and
                              control.sha(sealed._read(staging / ASSOCIATIONS / name)) == report["files"][name]["sha256"],
                              "C9: publication differs from final audit")
                shutil.copyfile(staging / ASSOCIATIONS / name, out / name)
            for key, names in {
                "SOURCE_VERIFY": ("source.json",),
                "FIT_CAL_AND_PROJECTIONS": ("monitor.json",),
                REFERENCE: ("labels.json",), "PRE_EVAL": ("pre_eval.json",),
                L0: ("replay.json", "paths.npz"), FINAL: ("final_audit.json",),
            }.items():
                pin_parent(staging, parents, key)
                for name in names:
                    shutil.copyfile(staging / key / name, out / name)
                shutil.copyfile(staging / key / "STAGE.json", out / f"{key}.json")
            shutil.copyfile(ROOT / control.QUALIFIED / "NATIVE_DESIGN_DESCRIPTOR.json", out / "DESIGN_DESCRIPTOR.json")
        control.write(out / "control.json", {"stage": stage, "parents": parents})
        return ([str(control.PYTHON), "-IB", str(Path(__file__)), "--verify-backend"] if stage == "ADMISSION_ENV" else
                ["/usr/bin/true"])
    args = sandbox(out)
    for directory in ("experiments", "jepadrift", "tools/ops"):
        args += ro(ROOT / directory, ROOT / directory)
    args += [*ro(control.MAIN / ".venv", control.MAIN / ".venv"),
             "--symlink", str(control.MAIN / ".venv"), str(ROOT / ".venv")]
    trading = Path("/home/m53/miniforge3/envs/Trading")
    args += ro(trading, trading)
    if stage in SOURCE_STAGES:
        expected = verify_signed_inputs(ROOT, intent) if fixture is None else fixture[1]
        source_dir = Path(intent["source"]["root"]) if fixture is None else fixture[0]
        expected_file = staging / f"{stage}.expected.json"
        control.write(expected_file, expected)
        args += ro(expected_file, INPUT / "expected.json")
        for name in legacy.SOURCE_FILES:
            path = source_dir / name
            control.check(path.resolve(strict=True) == path and control.info_ok(path.lstat()), "foreign source file")
            args += ro(path, SOURCE / name)
        return [*args, "--remount-ro", "/", "--", str(control.PYTHON), "-IB",
                str(ROOT / "tools/ops/stream32_native_production_source.py")]
    if stage in FIT_STAGES:
        for name in ("manifest.json", "calibration.csv"):
            args += ro(qp._D6_PUBLICATION / name, qp._D6_PUBLICATION / name)
        if fixture is None:
            for name in D6_PINS:
                if os.path.lexists(D6_FIT / name):
                    args += ro(D6_FIT / name, INPUT / "historical" / name)
    if stage in (REFERENCE, "PRE_EVAL", ASSOCIATIONS, FINAL):
        args += ro(legacy.CRITICALS, INPUT / "criticals.csv")
        if fixture is None:
            args += ro(ROOT / "logs/stream-32-native/a0/spy-turns.csv", INPUT / "l1.csv")
        else:
            args += [*ro(fixture[2], INPUT / "l1.csv"), "--setenv", "STREAM32_NATIVE_FIXTURE_L1_SHA256",
                     control.sha(fixture[2].read_bytes())]
    if stage == FINAL:
        args += [*ro(staging.parent / "journal.jsonl", INPUT / "journal.jsonl"),
                 *ro(ROOT / control.INTENT, INPUT / "intent.json")]
    for parent, files in BINDINGS.get(stage, {}).items():
        pin_parent(staging, parents, parent)
        if files:
            for name in files:
                args += ro(staging / parent / name, INPUT / parent / name)
        else:
            args += ro(staging / parent, INPUT / parent)
    if stage == L0:
        monitor = sealed._document(staging / "FIT_CAL_AND_PROJECTIONS/monitor.json")
        verify_pre_eval(staging / "PRE_EVAL/pre_eval.json", monitor, parents)
    return [*args, "--remount-ro", "/", "--", str(control.PYTHON), "-IB", str(Path(__file__)),
            "--worker", stage, control.canonical(parents).decode()]


def pin_parent(staging, parents, stage):
    before = {}
    for key, digest in parents.items():
        if key == stage:
            control.check(sealed.stage_pin(staging / stage, control.DESIGN, before) == digest,
                          f"C9: altered sealed prerequisite {stage}")
            return
        before[key] = digest
    raise ValueError(f"C9: missing sealed prerequisite {stage}")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        stage_worker(sys.argv[2], control.document(sys.argv[3]))
    elif len(sys.argv) == 5 and sys.argv[1] == "--r":
        execute_r(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
    elif sys.argv[1:] == ["--verify-backend"]:
        verify_backend(backend_descriptor(), full=False)
    else:
        raise SystemExit(2)
