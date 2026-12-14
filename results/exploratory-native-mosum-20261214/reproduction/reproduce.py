import collections
import fcntl
import hashlib
import importlib.metadata
import io
import json
import math
import os
import re
import signal
import stat
import subprocess
import sys
import time
import traceback
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
WORKSPACE = ROOT.parent
P = WORKSPACE / "JEPA-pca-native-ps-20261208"
MAIN = WORKSPACE / "JEPA-Drift-experiments"
MANDATE = WORKSPACE / "JEPA-mosum-mandat-20261214"
DATA = MAIN / "data/derived/d3_239"
LOCK = MAIN / "logs/.jepa_execution.lock"
OFFICIAL = MAIN / "logs/coordination/pca-native-ps-v3-20261209/technical-p20-p21/run-direct-p/ledger.json"
AUTHORITY = ROOT / "authority"
PROD = ROOT / "production"
THREE = "NATIVE-MOSUM-20261214-M03-P"
FOUR = "NATIVE-MOSUM-20261214-M04-C"
THREAD = "01a26b06-2f2d-78c0-b4f2-a82c014101a4"
UNIT = "jepa-native-mosum-m03.scope"
SCIENCE = "EXPLORATORY_NATIVE_MOSUM_UNQUALIFIED_REFERENCE"
PYTHON = P / ".venv/bin/python"
TRACER = "/usr/bin/strace"
CPU_CEILING, CPU_FINAL, CPU_PREP, CPU_STOP = 90_000_000, 15_000_000, 5_000_000, 72_000_000
WALL_STOP, DRAIN_WALL = 120, 2
FIRST, REF_END, CATALOGUE, END, TOTAL, COLUMNS = 1256, 2006, 2536, 5031, 6738, 239
T, G, SEED = END - CATALOGUE, (21, 42, 63), 2026120902
BOUNDS = (87.60136742596981, 41.52762421106277)
EXPECTED = {
    "panel_span": "a6374aefd109aac63eb7a66f7ea0af116f2e36f64e892fc61c73c2c850485975",
    "ref_basis": "0017bc5a126be74a249622ebe9560120c2db524284a2dd0527eaa56413cf38b9",
    "projection": "9a5fc95a0079f6a2703092d79fc8fa9adfa04930298a499ca47f3d69346a2a63",
    "scores": "4405618d70103cbd8f6983d9e9a66a09f3a0fc6e31c8f65df577417e77b77795",
    "maxima": "af52810448ca71cb29be0f7367f1f865afeca800292e60864a3260d7d4d9326c",
    "catalogue": "dfc40d604301de8bd73558b2bcf8dbe696dfef13fa824b09e8c36f8c4e53a1b9",
}
ENV = dict(MPLBACKEND="Agg", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
           MKL_CBWR="COMPATIBLE", PYTHONHASHSEED="42", PYTHONDONTWRITEBYTECODE="1")
EXPECTED_PANEL = [(0, 128)] + [(128 + 8 * (column * TOTAL + FIRST), 30_200) for column in range(COLUMNS)]
EXPECTED_CALENDAR = [(0, 128), (128, 40_248)]


class GateError(RuntimeError):
    pass


class SourceError(GateError):
    pass


def require(condition, detail):
    if not condition:
        raise GateError(detail)


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write(name, blob):
    path = OUT / name
    require(not path.exists(), f"Output already exists: {name}")
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("xb") as stream:
        stream.write(blob)
    tmp.rename(path)


def emit(name, data):
    write(name, canon(data) + b"\n")


def verify_manifest(root, name):
    pins = {}
    for line in (root / name).read_text().splitlines():
        expected, relative = line.split("  ", 1)
        path = root / relative
        require(path.resolve().is_relative_to(root) and path not in pins and sha(path) == expected,
                f"Sealed file differs: {path.name}")
        pins[path] = expected
    return pins


def unit_list():
    raw = subprocess.check_output(["systemctl", "--user", "list-units", "--plain", "--no-legend",
                                   "--state=running,activating,deactivating", "jepa-*"], text=True)
    return [line.split()[0] for line in raw.splitlines() if line.strip()]


def cgroup():
    path = Path(Path("/proc/self/cgroup").read_text().split("0::", 1)[1].strip())
    group = Path("/sys/fs/cgroup") / path.relative_to("/")
    require(path.name == UNIT and cpu(group) >= 0 and
            (group / "memory.max").read_text().strip() == "2147483648", "Dedicated CPU-accounted scope is missing")
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    return group


def cpu(group):
    return int(dict(line.split() for line in (group / "cpu.stat").read_text().splitlines())["usage_usec"])


def acquire():
    info = LOCK.lstat()
    require(not Path("/proc/self/fd/9").exists() and stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and (info.st_dev, info.st_ino) == (2305, 8211343), "Unexpected canonical FD9 identity")
    fd = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(os.path.samestat(info, os.fstat(fd)) and os.path.samestat(info, LOCK.lstat()), "FD9 inode changed")
        if fd != 9:
            os.dup2(fd, 9, inheritable=False)
        else:
            os.set_inheritable(9, False)
            fd = None
    except BlockingIOError as exc:
        raise GateError("Canonical FD9 is occupied") from exc
    finally:
        if fd is not None:
            os.close(fd)


def preflight():
    go = AUTHORITY / "GO_EFFECTIVE.json"
    adoption = AUTHORITY / "AMENDMENT_02_ADOPTED.json"
    dispatch_path = ROOT / "state/dispatch/M03_P_sent_payload.txt"
    request_path = AUTHORITY / "AMENDMENT_REQUEST_02.md"
    mandate_pins = verify_manifest(MANDATE, "SHA256SUMS.txt")
    original = load(go)
    require((AUTHORITY / "GO_EFFECTIVE.sha256").read_text().split() == [sha(go), go.name]
            and original["package"]["sha256sums_sha256"] == sha(MANDATE / "SHA256SUMS.txt")
            and sha(AUTHORITY / "RESEARCHER_MESSAGE.txt") == original["authority"]["message_sha256"]
            and original["lock"]["path"] == str(LOCK), "Existing authority or mandate digest differs")
    amendment = load(adoption)
    require(amendment["adopted_by"] == "researcher" and amendment["option"] == "A"
            and amendment["missions"] == [THREE, FOUR]
            and not any(amendment["scientific_scope"][k] for k in ("new_catalogue", "new_injection", "new_threshold")),
            "Amendment does not authorize this reproduction")
    registry = records(ROOT / "state/SUBMISSIONS.jsonl")
    counted = [row for row in registry if row.get("counted_campaign")]
    dispatch = [row for row in registry if row.get("counted_amendment_02")]
    require([row["counted_cumulative"] for row in counted if not row.get("counted_amendment_02")] == [35, 36, 37]
            and len(dispatch) == 1 and dispatch[0]["request_id"] == THREE
            and dispatch[0]["recipient"] == THREAD and dispatch[0]["counted_cumulative"] == 38
            and dispatch[0]["retries"] == 0 and dispatch[0]["cpu_reserved_usec"] == CPU_CEILING
            and dispatch[0]["amendment_sha256"] == sha(adoption)
            and dispatch[0]["payload_sha256"] == sha(dispatch_path) == amendment["prompts"]["M03"],
            "M03 dispatch is missing, duplicated or uses different authority")
    state = load(ROOT / "state/STATE.json")
    count = amendment["counting"]
    require((count["C1_previous_ceiling"], count["N1_basis"], count["reserved_official"], count["m_prime"]) ==
            (41, 37, 4, 2) and count["C2"] == max(41, 37 + 4 + 2) == 43
            and state["submissions"]["consumed"] == 38 and state["submissions"]["remaining"] == 1,
            "C capacity or reserved official slots cannot be attested")
    closes = [row for row in records(ROOT / "state/CPU_LEDGER.jsonl") if row["entry"] == "CLOSE_CAMPAIGN"]
    budget = amendment["cpu"]
    require(len(closes) == 1 and closes[0]["submissions_consumed_after_campaign"] == 37
            and closes[0]["reserved_official_slots_intact"] == 4
            and closes[0]["balance_before_usec"] - closes[0]["campaign_total_usec"] ==
            closes[0]["balance_after_usec"] == budget["balance_before_usec"] == 1_326_038_550
            and budget["split_usec"] == {"C": 30_000_000, "DR": 20_000_000, "P": CPU_CEILING}
            and budget["envelope_usec"] == sum(budget["split_usec"].values())
            and budget["balance_before_usec"] - budget["envelope_usec"] ==
            budget["balance_after_full_reservation_usec"] == state["amendment_02"]["balance_after_full_reservation_usec"],
            "Amendment 02 CPU reservation cannot be attested")
    active = unit_list()
    pending = [job for job, row in load(OFFICIAL).items() if row["state"] == "PENDING"]
    require(set(active) <= {UNIT} and not pending, f"Conflicting activity: {active}, Direct P pending: {pending}")
    return {"authority_sha256": {path.name: sha(path) for path in (go, adoption, dispatch_path, request_path)},
            "mandate_sha256": {str(path.relative_to(MANDATE)): pin for path, pin in mandate_pins.items()},
            "amendment_reservation": budget, "spent_before_dispatch": 37, "spent_including_M03": 38,
            "ceiling": 43, "C_slots_remaining": 1, "official_slots_reserved": 4,
            "active_units_on_admission": active, "official_pending": pending}


def protected_snapshot():
    folders = {}
    for name in ("production", "review", "meeting", "state"):
        root = ROOT / name
        manifest = {}
        for path in sorted(root.rglob("*")):
            require(not path.is_symlink(), f"Protected artifact is a symlink: {path.name}")
            if path.is_file():
                manifest[str(path.relative_to(root))] = {"sha256": sha(path), "bytes": path.stat().st_size}
        folders[name] = manifest
    return folders


def source_pins():
    parent = verify_manifest(PROD, "SHA256SUMS.txt")
    receipt = load(PROD / "RUN_RECEIPT.json")
    ref = load(MANDATE / "REFERENCE_PINS.json")
    cat = load(PROD / "LOCAL/CATALOGUE.json")
    reads = load(PROD / "LOCAL/SOURCE_READS.json")
    require(receipt["status"] == "COMPLETE" and receipt["catalogue_sha256"] == EXPECTED["catalogue"]
            and EXPECTED["panel_span"] == reads["panel_span_sha256"] == ref["parent_panel_span_sha256"]
            and EXPECTED["ref_basis"] == cat["ref_basis_sha256"] == ref["ref_basis_sha256"]
            and EXPECTED["projection"] == cat["projection_sha256"]
            and tuple(cat["thresholds"]["bounds"]) == BOUNDS, "M01 sealed anchors differ from M03 request")
    for name, file in (("scores", "MOSUM_SCORES.npy"), ("maxima", "SURROGATE_MAXIMA.npy"), ("catalogue", "CATALOGUE.json")):
        require(parent[PROD / "LOCAL" / file] == EXPECTED[name], f"Sealed {name} differs from M03 request")
    runtime = load(PROD / "SOURCE_PINS.json")["runtime_modules"]
    verified = {P / item["worktree_relative"]: item["sha256"] for item in runtime.values()}
    verified.update({P / path: pin for path, pin in ref["source_pins_v2"].items()})
    require(all(sha(path) == expected for path, expected in verified.items()), "Historical v2 or transitive sources differ")
    return ref, verified, receipt["native_mosum_design_id"]


def comparison(actual, sealed, error=None, detail=None):
    equal = actual == sealed
    return {"recomputed_sha256": actual, "sealed_sha256": sealed, "bitwise_equal": equal,
            "max_abs_difference": 0.0 if equal else error, "verdict": "PASS" if equal else "DIVERGENT",
            "difference_detail": detail if not equal else None}


def array_bytes(np, array):
    buffer = io.BytesIO()
    np.save(buffer, array, allow_pickle=False)
    return buffer.getvalue()


def compare_array(np, array, path, expected):
    old = np.load(path, allow_pickle=False)
    error, detail = None, None
    if old.shape == array.shape and np.array_equal(np.isnan(old), np.isnan(array)):
        finite = np.isfinite(old) & np.isfinite(array)
        error = float(np.max(np.abs(old[finite] - array[finite]), initial=0))
    else:
        detail = "Shape or NaN support differs, so no complete numeric comparison is defined."
    return comparison(digest(array_bytes(np, array)), expected, error, detail)


def catalogue_bytes(np, z, dates, result, stats, cfg, basis_sha, z_sha, design_id):
    bounds = result["bounds"]
    cross = stats > bounds
    events, invalid_axes = [], 0
    for row in result["events"]:
        u, width = row["index"], row["bandwidth"]
        left, right = z[u - width:u], z[u:u + width]
        diff = right.mean(axis=0) - left.mean(axis=0)
        variance = (left.var(axis=0, ddof=1) + right.var(axis=0, ddof=1)) / 2
        squared = np.square(np.sqrt(width / 2) * diff / np.sqrt(np.maximum(variance, 0.1)))
        invalid_axes += int(not np.allclose([squared.sum(), squared.max()], stats[G.index(width), u],
                                           rtol=1e-10, atol=1e-10))
        events.append({**{key: row[key] for key in ("bandwidth", "statistic", "score", "threshold", "severity")},
                       "index_local": u, "index_abs": CATALOGUE + u,
                       "date": str(row["date"]), "as_of": str(row["as_of"]),
                       "support_abs": [CATALOGUE + u - width, CATALOGUE + u + width], "direction": None})
    detail = [{"bandwidth": width, "statistic": family, "tested": T - 2 * width + 1,
               "crossings": int(cross[i, :, j].sum()),
               "retained": sum((row["bandwidth"], row["statistic"]) == (width, family) for row in events)}
              for i, width in enumerate(G) for j, family in enumerate(("D", "S"))]
    return {
        "catalogue": "MOSUM_RES_MEAN", "status": "AVAILABLE", "historical_qualification": "INCONCLUSIVE",
        "scientific_status": SCIENCE, "native_mosum_design_id": design_id, "as_of": str(dates[-1]),
        "REF": [FIRST, REF_END], "CATALOGUE": [CATALOGUE, END], "ref_basis_sha256": basis_sha,
        "projection_sha256": z_sha, "thresholds": {
            "rank_zero_based": result["rank"], "surrogates": cfg["surrogates"], "statistics_order": ["D", "S"],
            "bounds": bounds.tolist(), "bandwidths": G, "block": cfg["block"], "variance_floor": cfg["variance_floor"],
            "exclusion_radius": cfg["exclusion_radius"], "seed": {"entropy": SEED, "spawn_key": [1, T, 0]},
            "crossing_rule": "strict_greater_than",
        }, "tested_date_bandwidth_statistic": sum(row["tested"] for row in detail),
        "crossing_date_bandwidth_statistic": int(cross.sum()), "distinct_crossing_dates": int(cross.any(axis=(0, 2)).sum()),
        "n_retained": len(events), "by_bandwidth_and_family": detail, "axis_diagnostic_invalid": invalid_axes,
        "events": events,
    }


def numeric_differences(a, b):
    if type(a) is not type(b):
        return None
    if isinstance(a, dict):
        children = [(a[key], b[key]) for key in a] if a.keys() == b.keys() else None
    elif isinstance(a, list):
        children = list(zip(a, b)) if len(a) == len(b) else None
    elif type(a) in (float, int):
        return [abs(a - b)]
    else:
        return []
    if children is None:
        return None
    values = [numeric_differences(x, y) for x, y in children]
    return None if any(value is None for value in values) else [diff for row in values for diff in row]


def worker():
    protocol = load(OUT / "PROTOCOL_REPRO.json")
    owner = protocol["fd9"]["supervisor_pid"]
    tracer = next(line for line in Path("/proc/self/status").read_text().splitlines() if line.startswith("TracerPid:"))
    require(int(tracer.split()[1]) > 0 and not Path("/proc/self/fd/9").exists()
            and os.path.samestat(LOCK.stat(), Path(f"/proc/{owner}/fd/9").stat())
            and sha(Path(__file__)) == protocol["adapter_sha256"], "Worker trace, lock or adapter binding differs")
    env = protocol["environment"]
    require(Path(sys.executable) == PYTHON and sys.dont_write_bytecode and sha(PYTHON) == env["interpreter_sha256"]
            and sys.version.split()[0] == env["python"] and env["variables"] == ENV
            and all(os.environ.get(k) == v for k, v in ENV.items())
            and all(importlib.metadata.version(k) == v for k, v in env["packages"].items() if k != "pytest"),
            "Historical environment differs")
    sys.path.insert(0, str(P))
    import numpy as np
    import yaml
    from experiments import pca_native_ps as monitor, pca_native_ps_reference as ref_module, pca_native_ps_source as source

    pins = protocol["runtime_source_sha256"]
    for name, module in tuple(sys.modules.items()):
        filename = getattr(module, "__file__", None)
        if filename and name.startswith(("experiments.", "jepadrift")):
            path = Path(filename).resolve()
            require(path.is_relative_to(P) and pins.get(str(path.relative_to(P))) == sha(path), f"Unpinned import {name}")
    cfg = yaml.safe_load((P / "configs/pca_native_ps_v2.yaml").read_text())
    section = cfg["reference"]
    require(cfg["allow_real_input"] is False and protocol["reference_v2"] == section
            and (section["mosum_bandwidths"], section["variance_floor"], section["surrogates"],
                 section["block"], section["strict_sorted_index"], section["exclusion_radius"], section["native_seed"])
            == (list(G), 0.1, 399, 10, 389, 20, SEED), "v2 parameters differ")
    ref = protocol["data_headers_and_identity"]
    compared, calls = {}, 0
    status, detail = "BITWISE_EQUAL", "All reproduced artifacts agree with the sealed M01 objects."
    try:
        dates, actual_calendar = source.read_calendar_prefix(
            DATA / "dates.npy", DATA, total_rows=TOTAL, cutoff=END,
            header_sha256=ref["calendar_header_sha256"], prefix_sha256=ref["calendar_prefix_sha256"],
            last_date="2019-12-31")
        if list(actual_calendar["identity"]) != ref["historical_calendar_identity"] or list(
                actual_calendar["reads"]) != EXPECTED_CALENDAR:
            raise SourceError("Calendar identity or byte ranges differ")
        blocks, panel = source.read_panel(DATA / "ret_wide.npy", DATA, shape=(TOTAL, COLUMNS), cutoff=END,
                                          spans=((FIRST, END),), header_sha256=ref["panel_header_sha256"])
        span_sha = panel["span_sha256"][(FIRST, END)]
        emit("SOURCE_READS_REPRO.json", {
            "panel": {"span": [FIRST, END], "header_sha256": panel["header_sha256"], "span_sha256": span_sha,
                      "identity": panel["identity"], "offset_size_pairs": panel["reads"]},
            "calendar": {"span": [0, END], **actual_calendar},
            "trace": "See TRACE_OPEN.txt and TRACE_AUDIT.json for the scoped syscall evidence.",
        })
        compared["panel_span"] = comparison(span_sha, EXPECTED["panel_span"],
                                           detail="Only the sealed digest is retained.")
        if (list(panel["reads"]) != EXPECTED_PANEL or list(panel["identity"]) != ref["historical_panel_identity"]
                or not compared["panel_span"]["bitwise_equal"]):
            raise SourceError("Panel identity, byte ranges or sealed span SHA differs; FIT was not called")
    except (ValueError, OSError, SourceError) as exc:
        status, detail = "BLOCKED_SOURCE", str(exc)
    if status == "BITWISE_EQUAL":
        frame, = blocks
        frame.flags.writeable = False
        basis = monitor.fit_pca(frame[:REF_END - FIRST])
        basis_sha = digest(b"".join(arr.tobytes() for arr in (basis.mean, basis.lam, basis.weights)))
        compared["ref_basis"] = comparison(basis_sha, EXPECTED["ref_basis"],
                                           detail="The distinct sealed REF basis is represented by its digest.")
        if not compared["ref_basis"]["bitwise_equal"]:
            status, detail = "DIVERGENT", "REF basis differs; projection and dater were not called."
    if status == "BITWISE_EQUAL":
        z = monitor.project_pca(frame[CATALOGUE - FIRST:], basis, axes=(1, 21))
        require(z.shape == (T, 20), "Unexpected projection shape")
        z_sha = digest(z.tobytes())
        write("Z_REF.sha256", f"{z_sha}\n".encode())
        compared["projection"] = comparison(z_sha, EXPECTED["projection"],
                                            detail="Only the sealed projection digest is available.")
        if not compared["projection"]["bitwise_equal"]:
            status, detail = "DIVERGENT", "Residual projection differs; dater was not called."
    if status == "BITWISE_EQUAL":
        z.flags.writeable = False
        calls += 1
        result = ref_module.date_mean_mosum(z, dates[CATALOGUE:END], section,
                                           np.random.SeedSequence(SEED, spawn_key=(1, T, 0)))
        observed = ref_module.mosum_statistics(z, G, 0.1)
        sealed = PROD / "LOCAL"
        compared["scores"] = compare_array(np, observed, sealed / "MOSUM_SCORES.npy", EXPECTED["scores"])
        compared["maxima"] = compare_array(np, result["maxima"], sealed / "SURROGATE_MAXIMA.npy", EXPECTED["maxima"])
        for i, family in enumerate(("D", "S")):
            actual, expected = float(result["bounds"][i]), BOUNDS[i]
            binary = lambda value: digest(np.asarray(value, dtype="<f8").tobytes())
            compared[f"bound_{family}"] = comparison(binary(actual), binary(expected), abs(actual - expected))
        obj = catalogue_bytes(np, z, dates, result, observed, section, basis_sha, z_sha, protocol["original_design_id"])
        blob = canon(obj) + b"\n"
        diffs = numeric_differences(json.loads(blob), load(sealed / "CATALOGUE.json"))
        compared["catalogue"] = comparison(digest(blob), EXPECTED["catalogue"],
                                           max(diffs, default=0.0) if diffs is not None else None,
                                           "No common full numeric layout." if diffs is None else None)
        if not all(row["bitwise_equal"] for row in compared.values()):
            status, detail = "DIVERGENT", "At least one reproduced artifact differs at the bit level."
    emit("WORKER_RESULT.json", {"status": status, "detail": detail, "dater_calls": calls, "artifacts": compared})
    return 74 if status == "BLOCKED_SOURCE" else 0


PREAD = re.compile(r'\bpread64\(\d+<(?P<path>[^>]+)>,\s+(?P<buffer>.*),\s+(?P<n>\d+),\s+(?P<offset>\d+)\)\s+=\s+(?P<ret>-?\d+)')
OPEN = re.compile(r'\b(?:openat\((?P<dir>[^,]+),\s*|open\()(?P<name>"(?:[^"\\]|\\.)*")\s*,')
FD_PATH = re.compile(r'=\s+\d+<([^>]+)>')
SENSITIVE = re.compile(r'eurofidai|d4_|(?:^|[^a-z])spy(?:[^a-z]|$)|(?:^|[^a-z])prices?(?:[^a-z]|$)|prix', re.I)
FUTURE_DATA = re.compile(r'(?:^|[^0-9])20(?:2[0-9]|[3-9][0-9])(?:[-_]?\d{2}){0,2}(?:[^0-9]|$)')


def path_class(path, protocol):
    if path == DATA or path.parent == DATA and path.name in ("ret_wide.npy", "dates.npy"):
        return "approved_data"
    if path.is_relative_to("/proc"):
        return "proc"
    if path.is_relative_to("/sys"):
        return "sys"
    if path.is_relative_to("/dev"):
        return "dev"
    if "site-packages" in path.parts or "dist-packages" in path.parts:
        return "site_packages"
    if path.is_relative_to(WORKSPACE / "miniforge3/envs/Trading") or any(
            path.is_relative_to(root) for root in ("/usr/lib", "/usr/lib64", "/lib", "/lib64")):
        return "stdlib_and_dynamic_runtime"
    pinned = protocol["runtime_source_sha256"]
    if path.is_relative_to(P):
        relative = path.relative_to(P)
        if str(relative) in pinned or ".venv" in relative.parts or relative.parts[:2] == ("configs", "pca_native_ps_v2.yaml"):
            return "tool"
        if "__pycache__" in relative.parts:
            parent = relative.parent.parent
            source = str(parent / (relative.name.split(".", 1)[0] + ".py"))
            if source in pinned:
                return "tool"
    if (path in DATA.parents or path in (P, P / "experiments", P / "jepadrift")
            or path.is_relative_to(OUT) or path.is_relative_to(PROD)
            or path in {Path("/etc/ld.so.cache"), Path("/etc/ld.so.preload"),
                        Path("/etc/localtime"), Path("/etc/passwd"), Path("/etc/nsswitch.conf"), Path("/usr/bin/strace")}
            or path.is_relative_to("/usr/share/zoneinfo")):
        return "tool"
    return "outside_classes"


def inspect_trace(protocol, policy):
    file = OUT / "TRACE_OPEN.txt"
    if not file.is_file():
        return {"status": "TRACE_INVALID", "detail": "Tracer produced no file."}
    classes = collections.defaultdict(collections.Counter)
    unique_paths = collections.defaultdict(set)
    outside, sensitive_code, forbidden, unparsed = set(), set(), set(), []
    preads = collections.defaultdict(list)
    openings = collections.Counter()
    audited = {str(DATA / "ret_wide.npy"), str(DATA / "dates.npy")}
    cwd = OUT
    for number, line in enumerate(file.read_text(errors="replace").splitlines(), 1):
        found = PREAD.search(line)
        if found:
            name, size, offset, result = found["path"], int(found["n"]), int(found["offset"]), int(found["ret"])
            if name in audited:
                preads[name].append((offset, size, result, found["buffer"] == '""...'))
            continue
        match = OPEN.search(line)
        if match is None:
            if re.search(r'\b(openat|open|pread64)\(', line) or 'resumed>' in line:
                unparsed.append(number)
            continue
        try:
            parsed = Path(json.loads(match["name"]))
        except ValueError:
            unparsed.append(number)
            continue
        if not parsed.is_absolute():
            dir_match = re.search(r'<([^>]+)>', match["dir"] or "")
            parsed = (Path(dir_match[1]) if dir_match is not None else cwd) / parsed
        path = Path(os.path.normpath(parsed))
        physical = FD_PATH.search(line)
        success = physical is not None
        observed = {path, Path(physical[1])} if success else {path}
        category = path_class(path, protocol)
        classes[category]["attempts"] += 1
        classes[category]["successful"] += int(success)
        unique_paths[category].add(str(path))
        if success:
            canonical = Path(physical[1])
            if str(canonical) in audited:
                openings[str(canonical)] += 1
        for name in observed:
            kind = path_class(name, protocol)
            if kind == "outside_classes":
                outside.add(str(name))
            code = name.suffix in (".py", ".pyc") and kind in ("site_packages", "tool", "stdlib_and_dynamic_runtime")
            sensitive = bool(SENSITIVE.search(name.name))
            data_like = name.suffix.lower() in (".csv", ".parquet", ".npy", ".npz", ".feather", ".h5", ".pkl")
            if sensitive and code:
                sensitive_code.add(str(name))
            elif sensitive or (data_like and (FUTURE_DATA.search(name.name) or (kind == "outside_classes"))):
                forbidden.add(str(name))
    panel = preads[str(DATA / "ret_wide.npy")]
    calendar = preads[str(DATA / "dates.npy")]
    exact = ([(offset, size) for offset, size, _, _ in panel] == EXPECTED_PANEL
             and [(offset, size) for offset, size, _, _ in calendar] == EXPECTED_CALENDAR
             and all(size == returned and hidden for _, size, returned, hidden in panel + calendar)
             and dict(openings) == {str(DATA / "ret_wide.npy"): 1, str(DATA / "dates.npy"): 1})
    literal_payload_count = sum(size == 30_200 for _, size, _, _ in panel)
    literal = literal_payload_count == 240 and len(calendar) == 2 and not sensitive_code
    reasons = []
    if not exact:
        reasons.append("Positioned reads do not match the authorized offsets, sizes, return counts or open counts.")
    if forbidden:
        reasons.append("A forbidden path was observed.")
    if outside:
        reasons.append("Some paths remain outside the declared trace classes.")
    if unparsed:
        reasons.append("Some traced calls could not be decoded.")
    if policy == "literal" and not literal:
        reasons.append("The literal payload-read or keyword criterion is unmet.")
    return {
        "status": "TRACE_INVALID" if reasons else "TRACE_VALID", "validation_policy": policy,
        "scope": "The observed open, openat and pread64 syscalls of the worker and its descendants.",
        "historical_trace_reconstructed": False, "sha256": sha(file), "bytes": file.stat().st_size,
        "classes": {key: {**count, "distinct_requested_paths": len(unique_paths[key])}
                    for key, count in sorted(classes.items())},
        "outside_classes": sorted(outside), "forbidden_path_hits": sorted(forbidden),
        "sensitive_named_code_paths": sorted(sensitive_code), "unparsed_lines": unparsed,
        "panel_pread64_total": len(panel), "panel_header_reads_128_bytes": sum(n == 128 for _, n, _, _ in panel),
        "panel_value_reads_30200_bytes": literal_payload_count, "calendar_pread64_total": len(calendar),
        "exact_authorized_read_layout": exact, "literal_request_criteria": literal, "reasons": reasons,
    }


def supervise(policy):
    require({path.name for path in OUT.iterdir()} == {"reproduce.py"}, "M03 directory already contains prior execution")
    os.umask(0o077)
    group, held, before, worker_rc = None, False, None, None
    adm, protocol, pins, reason = None, None, {}, None
    trace_result, after_units = None, None
    worker_result = {"status": "NOT_RUN", "dater_calls": 0, "artifacts": {}}
    invariance = None
    status, detail = "BLOCKED_PREFLIGHT", "Preflight did not finish."
    started = time.monotonic()
    try:
        group = cgroup()
        acquire()
        held = True
        adm = preflight()
        before = protected_snapshot()
        ref, pins, original_id = source_pins()
        version = subprocess.check_output([TRACER, "-V"], text=True).splitlines()[0]
        require(version == "strace -- version 6.12", f"Unexpected tracer version: {version}")
        argv = [TRACER, "-f", "-qq", "-y", "-s", "0", "--kill-on-exit", "-e", "trace=openat,open,pread64",
                "-o", str(OUT / "TRACE_OPEN.txt"), "--", str(PYTHON), "-s", "-B", str(OUT / "reproduce.py"), "--worker"]
        import yaml

        config = yaml.safe_load((P / "configs/pca_native_ps_v2.yaml").read_text())
        protocol = {
            "request_id": THREE, "scientific_status": SCIENCE, "original_design_id": original_id,
            "adapter_sha256": sha(Path(__file__)), "sealed_expected_sha256": EXPECTED,
            "sealed_bounds": BOUNDS, "bitwise_wires": {"bound_scalar": "little-endian float64", "catalogue": "M01 JSON UTF-8"},
            "environment": ref["environment"], "reference_v2": config["reference"],
            "data_headers_and_identity": {k: ref[k] for k in (
                "panel_header_sha256", "calendar_header_sha256", "calendar_prefix_sha256",
                "historical_panel_identity", "historical_calendar_identity")},
            "ranges": {"panel": [FIRST, END], "calendar": [0, END], "REF": [FIRST, REF_END],
                       "catalogue": [CATALOGUE, END], "axes": [1, 21]},
            "seed": {"entropy": SEED, "spawn_key": [1, T, 0]}, "cutoff_row": END, "tracer_argv": argv,
            "trace_string_limit": 0, "trace_validation_policy": policy,
            "runtime_source_sha256": {str(path.relative_to(P)): pin for path, pin in pins.items()},
            "fd9": {"path": str(LOCK), "device": 2305, "inode": 8211343, "supervisor_pid": os.getpid()},
            "meter": {"ceiling_usec": CPU_CEILING, "finalization_reserve_usec": CPU_FINAL,
                      "preparation_provision_usec": CPU_PREP, "stop_usec_including_provision": CPU_STOP,
                      "wall_stop_s": WALL_STOP, "drain_wall_s": DRAIN_WALL},
            "authority": adm, "trace_version": version, "no_new_scientific_outputs": True,
            "worktree_head": subprocess.check_output(["git", "--no-optional-locks", "-C", str(P), "rev-parse", "HEAD"],
                                                    text=True).strip(),
        }
        emit("PROTOCOL_REPRO.json", protocol)
        with (OUT / "WORKER_LOG.txt").open("xb") as log:
            child = subprocess.Popen(argv, cwd=OUT, close_fds=True, start_new_session=True, stdout=log, stderr=log)
            while child.poll() is None:
                if cpu(group) + CPU_PREP >= CPU_STOP or time.monotonic() - started >= WALL_STOP:
                    reason = "CPU or wall watchdog reached"
                    try:
                        os.killpg(child.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        child.wait(timeout=DRAIN_WALL)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait(timeout=DRAIN_WALL)
                    break
                time.sleep(0.05)
            worker_rc = child.wait()
        trace_result = inspect_trace(protocol, policy)
        emit("TRACE_AUDIT.json", trace_result)
        if trace_result.get("sha256"):
            write("TRACE_OPEN.sha256", f"{trace_result['sha256']}  TRACE_OPEN.txt\n".encode())
        if (OUT / "WORKER_RESULT.json").exists():
            worker_result = load(OUT / "WORKER_RESULT.json")
        result = worker_result["status"]
        if result == "BLOCKED_SOURCE":
            status, detail = result, worker_result["detail"]
        elif result == "DIVERGENT":
            status, detail = "COMPLETE_DIVERGENT", worker_result["detail"]
        elif worker_rc == 0 and result == "BITWISE_EQUAL":
            status = "COMPLETE_REPRODUCED" if trace_result["status"] == "TRACE_VALID" else "PARTIAL"
            detail = worker_result["detail"]
        else:
            status = "PARTIAL" if (OUT / "SOURCE_READS_REPRO.json").exists() else "FAILED_WORKER"
            detail = reason or f"Worker exited with code {worker_rc} without a complete result."
    except Exception as exc:
        status = "FAILED_RUN" if protocol is not None else "BLOCKED_PREFLIGHT"
        detail = f"{type(exc).__name__}: {exc}"
        write("FAILURE_TRACE.txt", traceback.format_exc().encode())
    try:
        if before is not None:
            after = protected_snapshot()
            invariance = {}
            for name in before:
                old, new = before[name], after[name]
                changed = sorted(key for key in old.keys() | new.keys() if old.get(key) != new.get(key))
                invariance[name] = {"before_sha256": digest(canon(old)), "after_sha256": digest(canon(new)),
                                    "files_before": len(old), "files_after": len(new), "changed_paths": changed}
            invariance["verified_v2_source_changes"] = [str(path.relative_to(P)) for path, expected in pins.items()
                                                        if not path.is_file() or sha(path) != expected]
            if any(invariance[name]["changed_paths"] for name in before) or invariance["verified_v2_source_changes"]:
                status, detail = "FAILED_PROTECTED_INVARIANCE", "Protected source or artifact paths differ at closure."
        after_units = unit_list() if held else None
        if after_units is not None and set(after_units) - {UNIT}:
            status, detail = "FAILED_CONFLICT", "Another JEPA unit appeared before the lock was released."
        emit("SEALED_INVARIANCE.json", invariance)
        emit("REPRODUCTION.json", {"request_id": THREE, "status": status, "detail": detail, **{
            key: worker_result[key] for key in ("dater_calls", "artifacts")},
            "trace_status": trace_result["status"] if trace_result else "NOT_RUN"})
        summary = [status, "", SCIENCE, "", detail, "",
                   f"Dater calls {worker_result['dater_calls']}. No alternative catalogue or projection was saved.",
                   f"Trace {trace_result['status'] if trace_result else 'NOT_RUN'}."]
        if trace_result and "panel_pread64_total" in trace_result:
            summary.extend([
                f"Panel {trace_result['panel_pread64_total']} positioned reads, including "
                f"{trace_result['panel_value_reads_30200_bytes']} value reads and "
                f"{trace_result['panel_header_reads_128_bytes']} header read. "
                f"Calendar {trace_result['calendar_pread64_total']} positioned reads. "
                f"Reporting policy {policy}.",
                *trace_result["reasons"],
                "The trace covers this reproduction and the selected syscalls. It leaves the original execution's "
                "system-level read history unverified.",
            ])
        write("RESULTS_REPRODUCTION.md", ("\n".join(summary) + "\n").encode())
        sealed = {path.name: {"sha256": sha(path), "bytes": path.stat().st_size}
                  for path in OUT.iterdir() if path.is_file() and not path.name.endswith(".tmp")}
    finally:
        if held:
            os.close(9)
    measured = cpu(group) if group is not None else None
    rc = 0 if status in ("COMPLETE_REPRODUCED", "COMPLETE_DIVERGENT") else 74
    receipt = {"request_id": THREE, "status": status, "detail": detail, "scientific_status": SCIENCE,
               "tree_cpu_usec": measured, "ceiling_usec": CPU_CEILING, "finalization_reserve_usec": CPU_FINAL,
               "unmeasured_preparation_provision_usec": CPU_PREP,
               "remaining_after_measurement_and_provision_usec": CPU_CEILING - CPU_PREP - measured if measured else None,
               "cpu_meter": "Dedicated cgroup v2 usage_usec including strace and its descendants, through FD9 close",
               "worker_exit_code": worker_rc, "exit_code": rc, "dater_calls": worker_result["dater_calls"],
               "trace_status": trace_result["status"] if trace_result else "NOT_RUN", "trace": trace_result,
               "sealed_invariance": invariance, "artifacts": sealed, "administration": adm,
               "fd9_acquired": held, "fd9_released": held and not Path("/proc/self/fd/9").exists(),
               "units_before_fd9_release": after_units, "M04_dispatched": False, "model_calls": 0}
    emit("RUN_RECEIPT.json", receipt)
    sealed["RUN_RECEIPT.json"] = {"sha256": sha(OUT / "RUN_RECEIPT.json")}
    write("SHA256SUMS.txt", "".join(f"{row['sha256']}  {name}\n" for name, row in sorted(sealed.items())).encode())
    print(canon({k: receipt[k] for k in ("status", "detail", "tree_cpu_usec", "worker_exit_code",
                                         "trace_status", "fd9_released")}).decode(), flush=True)
    return rc


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        sys.exit(worker())
    require(sys.argv[1:] in (["literal"], ["bounded_io_and_data_files"]), "Missing trace scoring policy")
    sys.exit(supervise(sys.argv[1]))
