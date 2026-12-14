import csv
import fcntl
import hashlib
import importlib.metadata
import itertools
import json
import os
import resource
import shlex
import signal
import stat
import statistics
import subprocess
import sys
import traceback
from dataclasses import asdict
from pathlib import Path
from zipfile import ZipFile

OUT = Path(__file__).resolve().parent
WORKSPACE = OUT.parents[1]
P = WORKSPACE / "JEPA-pca-native-ps-20261208"
MAIN = WORKSPACE / "JEPA-Drift-experiments"
REC = WORKSPACE / "JEPA-recovery-20261214"
SAT = REC / "satellite"
AUDIT = WORKSPACE / "JEPA-audit-resultats-20261214"
DATA = MAIN / "data/derived/d3_239"
LOCK = MAIN / "logs/.jepa_execution.lock"
ATTEST = WORKSPACE / "JEPA-stream-32-native/logs/stream-32-native/a2/b11-qualification.cAcrc8AQ/source-attestation/span-attestation.json"
ZIP = AUDIT / "inputs/JEPA_AUDIT_67d04d62.zip"
COMMIT = "67d04d62c9c3cdd38289a465e7ad7c6d975725cd"
EXPORT = "results/exploratory-pca-native-ps-20261214/"
PARENT = "710ae28ff98d83c881d52b7b0e30041a6126c3faf870d2e724cec079563a30e7"
REALIZATION = "12d5738a1880e673560c196e3bcf423dd9bd7d0000adf0d18cc0ba20864dab1f"
REQUEST = "REC-R08-P-STRESS-20261214-RL2"
UNIT = "jepa-r08-rl2.scope"
KIND = "EXPLORATORY_SEMI_NATIVE_MEAN_SHIFT_ONLY"
CAP, FINAL, R09_CAP = 240_000_000, 20_000_000, 60_000_000
RL1_CPU = 96_703
MUTABLE = frozenset(f"state/{name}" for name in (
    "SUBMISSIONS.jsonl", "CPU_LEDGER.jsonl", "RECOVERY_STATE.json", "ARTIFACT_SHA256SUMS.txt",
    "LIVE_CHANGES.jsonl", "ARTIFACT_SHA256SUMS.FROZEN.json"))
FIRST, END, TOTAL, WIDTH = 1256, 5031, 6738, 239
ONSET, HORIZONS, TOL = 64, (125, 60), 5e-13
SUPPORT = {"MARKET": (0,), "HEAD": tuple(range(1, 5)), "TAIL": tuple(range(17, 21)),
           "DIFFUSE": tuple(range(1, 21))}
LEVELS, SIGNS = (0.125, 0.25), (-1, 1)
GRID = tuple(itertools.product(SUPPORT, LEVELS, SIGNS))
CONTROL = ("CONTROL", 0.0, 0)
ENV = dict(MPLBACKEND="Agg", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
           MKL_CBWR="COMPATIBLE", PYTHONHASHSEED="42", PYTHONDONTWRITEBYTECODE="1")
COMMAND = ["/usr/bin/systemd-run", "--user", "--scope", "--quiet", f"--unit={UNIT}",
           "--property=CPUAccounting=yes", "--property=MemoryMax=4294967296",
           "--property=MemorySwapMax=0", "/usr/bin/env", "-u", "PYTHONPATH", "-u", "PYTHONHOME",
           *(f"{key}={value}" for key, value in ENV.items()), str(P / ".venv/bin/python"),
           "-s", "-B", str(OUT / "stress.py")]


class GateError(RuntimeError):
    pass


class BudgetStop(RuntimeError):
    pass


def require(condition, detail):
    if not condition:
        raise GateError(detail)


def canon(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def write(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("xb") as stream:
        stream.write(data)
    temp.rename(path)


def emit(path, value):
    write(path, canon(value))


def table(path, rows):
    import pandas as pd
    from jepadrift.pipelines import save_fair_csv

    fields = (*dict.fromkeys(key for row in rows for key in row),)
    data = [{key: ("NA" if value is None else format(value, ".17g") if isinstance(value, float) else value)
             for key in fields for value in (row.get(key),)} for row in rows]
    temp = path.with_suffix(".csv.tmp")
    save_fair_csv(pd.DataFrame(data, columns=fields, dtype=object), temp)
    temp.rename(path)


def seal(root, paths):
    return "".join(f"{sha(path)}  {path.relative_to(root).as_posix()}\n" for path in sorted(paths)).encode()


def verify_manifest(root, name):
    manifest = root / name
    require(manifest.is_file(), f"Missing manifest {manifest}")
    files = {}
    for line in manifest.read_text().splitlines():
        expected, relative = line.split("  ", 1)
        path = root / relative
        require(path.resolve().is_relative_to(root) and path not in files and sha(path) == expected,
                f"Manifest mismatch {path}")
        files[path] = expected
    return {manifest: sha(manifest), **files}


def cgroup_usage(group):
    return int(dict(line.split() for line in (group / "cpu.stat").read_text().splitlines())["usage_usec"])


def cpu_deadline(_signum, _frame):
    raise BudgetStop("CPU watchdog reached the active budget watermark")


class Budget:
    def __init__(self, group):
        self.group = group
        self.profile = []
        signal.signal(signal.SIGPROF, cpu_deadline)
        usage = resource.getrusage(resource.RUSAGE_SELF)
        outside_self = max(0, cgroup_usage(group) - int((usage.ru_utime + usage.ru_stime) * 1_000_000))
        hard_seconds = (CAP - RL1_CPU - outside_self) // 1_000_000
        resource.setrlimit(resource.RLIMIT_CPU, (hard_seconds, hard_seconds))
        self.arm(CAP - FINAL)

    def used(self):
        return RL1_CPU + cgroup_usage(self.group)

    def arm(self, limit):
        margin = limit - self.used()
        if margin <= 0:
            raise BudgetStop(f"CPU watermark {limit} µs already reached")
        signal.setitimer(signal.ITIMER_PROF, margin / 1_000_000)

    def start_fold(self, phase, fold, allowance):
        self.arm(CAP - FINAL)
        now = self.used()
        if now + allowance > CAP - FINAL:
            raise BudgetStop(f"{phase} fold {fold} requires {allowance} µs; "
                             f"{CAP - FINAL - now} µs available before the finalization reserve")
        return now

    def finish_fold(self, phase, fold, started, allowance):
        elapsed = self.used() - started
        self.profile.append(dict(phase=phase, fold=fold, estimated_usec=allowance, measured_usec=elapsed))
        return elapsed


def scope():
    path = Path(Path("/proc/self/cgroup").read_text().split("0::", 1)[1].strip())
    group = Path("/sys/fs/cgroup") / path.relative_to("/")
    require(path.name == UNIT and cgroup_usage(group) >= 0
            and (group / "memory.max").read_text().strip() == "4294967296"
            and (group / "memory.swap.max").read_text().strip() == "0",
            "Dedicated CPU-accounted scope with declared memory limits is unavailable")
    return group


def lock_fd9():
    require(not Path("/proc/self/fd/9").exists(), "FD 9 already open in R08 scope")
    info = LOCK.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and (info.st_dev, info.st_ino) == (2305, 8211343), "Canonical lock identity differs")
    fd = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(os.path.samestat(info, os.fstat(fd)) and os.path.samestat(info, LOCK.lstat()),
                "Canonical lock changed during acquisition")
        if fd != 9:
            os.dup2(fd, 9, inheritable=False)
        else:
            fd = None
    except BlockingIOError as exc:
        raise GateError("Canonical FD 9 is occupied") from exc
    finally:
        if fd is not None:
            os.close(fd)


def mutable_register(relative):
    return relative in MUTABLE or relative.startswith("state/dispatch/")


def verify_parent():
    pins = verify_manifest(AUDIT, "PACKAGE_SHA256SUMS.txt")
    require(pins[ZIP] == "ed1120d13fdda80c848ab5662089aff51d7dfc0dee52c0a49e854f918a2e3fc9",
            "Audit archive hash differs from R08")
    pins.update(verify_manifest(OUT.parent, "SHA256SUMS.txt"))
    pins.update(verify_manifest(OUT.parent / "rl1", "SHA256SUMS.txt"))
    prior = load(OUT.parent / "rl1/CPU_RECEIPT.json")
    require(prior["cpu_usec"] == RL1_CPU and prior["status"] == "BLOCKED" and not prior["injection_started"],
            "RL1 CPU and execution history differs")
    parent = load(SAT / "RUN_RECEIPT.json")
    require((parent["status"], parent["exploratory_id"], parent["realization_id"]) ==
            ("COMPLETE", PARENT, REALIZATION), "Parent realization identity differs")
    protocol = load(SAT / "PROTOCOL.json")
    parent_id = protocol.pop("exploratory_id")
    require(parent_id == PARENT == digest(canon(protocol)), "Parent protocol identity differs")
    exported = {}
    with ZipFile(ZIP) as archive:
        manifest_name = EXPORT + "EXPORT_MANIFEST.json"
        manifest_bytes = archive.read(manifest_name)
        manifest_commit = subprocess.check_output(
            ["git", "--no-optional-locks", "-C", str(MAIN), "show", f"{COMMIT}:{manifest_name}"])
        require(manifest_bytes == manifest_commit, "Export manifest differs from the fixed commit")
        manifest = json.loads(manifest_bytes)
        require((manifest["identity"]["exploratory_id"], manifest["identity"]["realization_id"]) ==
                (PARENT, REALIZATION), "Archive parent identity differs")
        require(len(manifest["files"]) == 61, "Parent export inventory size differs")
        for item in manifest["files"]:
            local = REC / item["source"]
            mutable = mutable_register(item["source"])
            exported[item["source"]] = {"source_sha256": item["sha256_source"],
                                         "export_sha256": item["sha256_exported"], "mutable_excluded": mutable}
            if not mutable:
                require(local.resolve().is_relative_to(REC)
                        and digest(archive.read(EXPORT + item["exported"])) == item["sha256_exported"]
                        and sha(local) == item["sha256_source"], f"Parent source/export mapping differs: {local}")
                pins[local] = item["sha256_source"]
    source = load(SAT / "SOURCES.json")
    for filename, pin in source["protected_sha256"].items():
        path = Path(filename)
        if path.is_relative_to(REC) and mutable_register(path.relative_to(REC).as_posix()):
            continue
        require(not path.is_relative_to(DATA) or path in (DATA / "assets.json", DATA / "splits.yaml"),
                f"Unexpected protected data path {path}")
        require(sha(path) == pin, f"Protected parent source differs: {path}")
        pins[path] = pin
    for i in range(10):
        fold = SAT / f"fold-{i:02}.json"
        sidecar = fold.with_suffix(".json.sha256")
        require(pins[sidecar] == parent["fold_seals"][sidecar.name]
                and sidecar.read_text() == f"{pins[fold]}  {fold.name}\n", f"Parent fold seal differs: {fold}")
    ledger = [json.loads(line) for line in (REC / "state/CPU_LEDGER.jsonl").read_text().splitlines()]
    charges = [(row["request_id"], row["amount"]) for row in ledger if row["entry"] == "DEBIT"]
    closes = [row for row in ledger if row["entry"] == "CLOSE" and "measured_total_usec" in row]
    require(sorted(charges) == [("R02", 1354443), ("R03", 55206835), ("R04", 416594)]
            and len(closes) == 1 and closes[0]["unmeasured_open_reservation_usec"] == 5000000
            and closes[0]["corrected_balance_after_setup_reserve_usec"] == 1407714538,
            "Exploratory ledger values differ")
    return pins, protocol, source["native_metadata"], exported, closes[0], parent["cpu_usec"]


def load_kernels(pins, environment):
    require(Path(sys.executable) == Path(environment["interpreter"]) and sys.dont_write_bytecode
            and sha(Path(sys.executable)) == environment["interpreter_sha256"]
            and sys.version.split()[0] == environment["python"]
            and all(importlib.metadata.version(k) == v for k, v in environment["packages"].items())
            and environment["variables"] == ENV
            and all(os.environ.get(k) == v for k, v in ENV.items()), "Contractual environment differs")
    sys.path.insert(0, str(P))
    import numpy as np
    import yaml
    from experiments import pca_native_ps as monitor
    from experiments import pca_native_ps_source as source

    modules = {}
    for name, imported in tuple(sys.modules.items()):
        filename = getattr(imported, "__file__", None)
        if not filename or not name.startswith(("experiments.", "jepadrift")):
            continue
        path = Path(filename).resolve()
        require(path.is_relative_to(P) and pins.get(path) == sha(path), f"Unpinned imported module {name}: {path}")
        modules[name] = {"path": str(path), "sha256": pins[path]}
    return np, yaml, monitor, source, modules


def freeze(protocol, meta, exports, pins, modules, ledger):
    command = (shlex.join(COMMAND) + "\n").encode()
    write(OUT / "COMMAND.txt", command)
    emit(OUT / "SOURCE_PINS.json", {
        "parent_commit": COMMIT, "parent_exploratory_id": PARENT, "parent_realization_id": REALIZATION,
        "archive_export_mapping": exports, "runtime_project_modules": modules,
        "mutable_paths_excluded_from_identity": sorted(MUTABLE) + ["state/dispatch/*"],
        "inventory_freeze_declaration": load(REC / "state/ARTIFACT_SHA256SUMS.FROZEN.json"),
        "protected_sha256": {str(path): pin for path, pin in pins.items()},
        "data": {key: value for key, value in meta.items() if key != "preflight_reads"},
        "native_span_attestation": str(ATTEST), "native_span_attestation_sha256": pins[ATTEST],
        "adapter_sha256": sha(Path(__file__)),
    })
    design = {
        "kind": KIND, "parent": [COMMIT, PARENT, REALIZATION], "geometry": protocol["geometry"],
        "environment": protocol["environment"], "monitor": protocol["monitor"], "grid": GRID,
        "support_zero_based": SUPPORT, "onset_offset": ONSET, "horizons": HORIZONS,
        "cal_rank": {"n": 151, "r": 6, "sorted_index_zero_based": 144, "threshold": "nextafter(b,+inf)"},
        "delta": "FIT weights[:,k] times lambda[k] times sign*sqrt(2*J/d), summed over the support",
        "J": "FIT Mahalanobis intensity; Gaussian proxy",
        "numerics": {"projection_atol": TOL, "norm_atol": TOL,
                     "reason": "5e-13 absolute exceeds double-precision accumulation for 239 terms; "
                               "the orthogonal residual contribution is bounded using the FIT eigenvalue extrema"},
        "epochs": "reset at EVAL start only; history strictly before the current observation",
        "detection": "first score >= frozen h per epoch; pretriggered and censored loss H, detected loss lag",
        "aggregation": "sign average within each fold; common risk set determined by control first alarms before u",
        "contrast_target": ["TAIL", 0.25, "PC2_21", "INFO-PREFIX", "INFO-FULL20", 125],
        "timing": "Protocol chosen after observing PS_EW; frozen prospectively for R08 injected outputs",
        "budget": {"limit_usec": CAP, "finalization_reserve_usec": FINAL, "extra_credit": 0,
                   "prior_RL1_usec": RL1_CPU, "combined_R08_R09_envelope_usec": CAP + R09_CAP,
                   "R09_allocation_usec": R09_CAP,
                   "stop_rule": "Start only complete chronological blocks that fit the cgroup CPU watermark. "
                                "Forecast from the historical replay and observed blocks; preserve 20 seconds to close.",
                   "meter": "dedicated cgroup v2 cpu.stat usage_usec including descendants",
                   "memory_max_bytes": 4294967296, "memory_swap_max_bytes": 0,
                   "historical_ledger": str(REC / "state/CPU_LEDGER.jsonl"),
                   "documentary_balance_usec": ledger["corrected_balance_after_setup_reserve_usec"],
                   "official_reconciliation_applies_to_R08": False},
        "data": {"panel_span": [FIRST, END], "calendar_prefix": [0, END], "last_date": "2019-12-31"},
        "lock": {"path": str(LOCK), "device": 2305, "inode": 8211343},
        "adapter_sha256": sha(Path(__file__)), "command_sha256": digest(command),
        "source_pins_sha256": sha(OUT / "SOURCE_PINS.json"),
    }
    identity = digest(canon(design))
    emit(OUT / "PROTOCOL.json", {**design, "stress_design_id": identity})
    emit(OUT / "AUTHORIZATION.json", {"request_id": REQUEST, "original_dispatch": "REC-R08-P-STRESS-20261214",
                                      "stress_design_id": identity, "scope": "R08 RL2 GO relayed by D_R.",
                                      "prior_RL1_receipt_sha256": sha(OUT.parent / "rl1/CPU_RECEIPT.json"),
                                      "prior_terminal_manifest_sha256": sha(OUT.parent / "SHA256SUMS.txt")})
    return identity


def read_native(meta, source, identity):
    att = load(ATTEST)
    require((att["scope"], att["protocol"]) == ("HASH_ONLY_PRE2020", "32-native-hash-only-v1")
            and att["header_sha256"] == meta["panel_header_sha256"]
            and att["calendar_prefix_sha256"] == meta["calendar_header_and_prefix_sha256"]
            and att["assets_order_sha256"] == meta["metadata_sha256"]["assets.json"]
            and att["splits_sha256"] == meta["metadata_sha256"]["splits.yaml"], "Historical native authority differs")
    require(meta["panel_span"] == [FIRST, END] and meta["panel_shape"] == [TOTAL, WIDTH]
            and meta["panel_order"] == "F" and meta["panel_dtype"] == "<f8" and meta["header_bytes"] == 128
            and meta["root"] == str(DATA) and (meta["panel"], meta["calendar"]) == ("ret_wide.npy", "dates.npy"),
            "Historical panel geometry differs")
    assets = load(DATA / "assets.json")
    require(len(assets) == len(set(assets)) == WIDTH and all(isinstance(asset, str) and asset for asset in assets)
            and digest(json.dumps(assets, separators=(",", ":"), ensure_ascii=True).encode()) ==
            meta["assets_canonical_order_sha256"], "Asset order differs")
    dates, dates_read = source.read_calendar_prefix(
        DATA / "dates.npy", DATA, total_rows=TOTAL, cutoff=END, header_sha256=meta["calendar_header_sha256"],
        prefix_sha256=meta["calendar_prefix_sha256"], last_date="2019-12-31")
    require(dates_read["reads"] == ((0, 128), (128, END * 8))
            and list(dates_read["identity"]) == meta["calendar_identity"], "Calendar read identity or range differs")
    blocks, panel_read = source.read_panel(DATA / "ret_wide.npy", DATA, shape=(TOTAL, WIDTH), cutoff=END,
                                          spans=((FIRST, END),), header_sha256=meta["panel_header_sha256"])
    expected = ((0, 128),) + tuple((128 + (col * TOTAL + FIRST) * 8, (END - FIRST) * 8)
                                   for col in range(WIDTH))
    span_sha = panel_read["span_sha256"][(FIRST, END)]
    emit(OUT / "SOURCE_READS.json", {
        "stress_design_id": identity, "calendar_reads": dates_read, "panel_reads": panel_read["reads"],
        "panel_span": [FIRST, END], "panel_span_sha256": span_sha, "panel_identity": panel_read["identity"],
        "attestation_method": "Instrumented positioned readers; no independent historical syscall trace",
        "last_date": str(dates[-1]),
    })
    require(panel_read["reads"] == expected and list(panel_read["identity"]) == meta["panel_identity"]
            and span_sha == load(SAT / "SOURCE_READS.json")["panel_span_sha256"], "Native read identity or span differs")
    panel, = blocks
    panel.flags.writeable = False
    return dates, panel


def scan(np, monitor, frame, frozen):
    projections, result = {}, {}
    for cell in frozen.cells:
        if cell.axes is None:
            require(cell.name == "SPY" and cell.rank is None, "Unexpected unavailable cell")
            continue
        if cell.axes not in projections:
            projections[cell.axes] = monitor.project_pca(frame, frozen.basis, cell.axes)[None, :, :]
        masks, shadow = monitor.scan_paths(projections[cell.axes], cell.policy)
        hits = np.flatnonzero(shadow[0] >= cell.rank.h)
        first = int(frozen.fold.eval[0] + hits[0]) if hits.size else None
        result[cell.name, cell.policy] = (masks[0], shadow[0], first)
    return result


def reconstruct(np, monitor, fold_id, fold, panel, dates, archived_alarms, budget):
    def frame(span):
        return panel[span[0] - FIRST:span[1] - FIRST]

    parent = load(SAT / f"fold-{fold_id:02}.json")
    require(parent["fold"] == fold_id and parent["exploratory_id"] == PARENT, f"Parent fold identity {fold_id}")
    for name in ("fit", "cal", "eval"):
        start, end = getattr(fold, name)
        require(parent["spans"][name] == {"rows": [start, end], "first_date": str(dates[start]),
                                         "last_date": str(dates[end - 1])}, f"Parent {name} dates for fold {fold_id}")
    basis = monitor.fit_pca(frame(fold.fit))
    basis_hash = digest(b"".join(arr.tobytes() for arr in (basis.mean, basis.lam, basis.weights)))
    require(basis_hash == parent["basis_sha256"], f"FIT basis hash differs at fold {fold_id}: {basis_hash}")
    cells, maxima_rows, ranks = [], [], []
    projections = {}
    for cell, axes, policy in monitor.CELLS[fold.design]:
        rank = None
        if axes is not None:
            if axes not in projections:
                projections[axes] = monitor.project_pca(frame(fold.cal), basis, axes)
            maxima = monitor.calibration_maxima(projections[axes], policy)
            rank = monitor.calibration_threshold(maxima)
            order = np.argsort(maxima, kind="stable")
            require((rank.n, rank.r, rank.n - rank.r - 1) == (151, 6, 144)
                    and maxima[order[144]] == rank.b and np.nextafter(rank.b, np.inf) == rank.h,
                    f"CAL rank or successor differs at fold {fold_id} {cell} {policy}")
            maxima_rows.append({"cell": cell, "policy": policy, "maxima_by_origin": maxima.tolist(),
                                "sorted_origin_positions": order.tolist(), "first_cal_origin": fold.cal[0]})
        ranks.append({"cell": cell, "policy": policy, "rank": asdict(rank) if rank is not None else None})
        cells.append(monitor.Cell(cell, axes, policy, rank))
    frozen_hash = digest(canon({"basis_sha256": basis_hash, "thresholds": ranks}))
    require(ranks == parent["thresholds"] and frozen_hash == parent["frozen_sha256"],
            f"CAL or frozen hash differs at fold {fold_id}: {frozen_hash}")
    frozen = monitor.FrozenFold(fold, basis, None, tuple(cells))
    scan_start = budget.used()
    baseline = scan(np, monitor, frame(fold.eval), frozen)
    scan_usec = budget.used() - scan_start
    parity, calendar = [], []
    for saved in parent["cells"]:
        key = saved["cell"], saved["policy"]
        archival_alarm = archived_alarms[(fold_id, *key)]
        require(tuple(saved["epoch"]) == fold.eval and archival_alarm["status"] == saved["status"]
                and archival_alarm["first_alarm"] == (str(saved["first_alarm"]) if saved["first_alarm"] is not None else "NA"),
                f"Parent reporting mismatch {fold_id} {key}")
        if key in baseline:
            _, scores, first = baseline[key]
            require(saved["status"] == "BOUND" and first == saved["first_alarm"]
                    and scores.tobytes() == np.asarray(saved["shadow"], dtype=np.float64).tobytes(),
                    f"Baseline scores or first alarm differ {fold_id} {key}")
            if first is not None:
                require(fold.eval[0] <= first < fold.eval[1], f"First alarm calendar index outside fold {fold_id} {key}")
                calendar.append(dict(item="FIRST_ALARM", fold=fold_id, cell=key[0], policy=key[1],
                                     index=first, date=str(dates[first]), expected_index=archival_alarm["first_alarm"]))
        else:
            require(key == ("SPY", "FIXED") and saved["status"] == "UNAVAILABLE" and not saved["shadow"]
                    and saved["first_alarm"] is None, "Parent SPY absence differs")
        parity.append(dict(fold=fold_id, cell=key[0], policy=key[1], status=saved["status"],
                           fit_hash_match=True, frozen_hash_match=True, rank_match=key in baseline or None,
                           score_bytes_match=key in baseline or None, first_alarm_match=key in baseline or None,
                           basis_sha256=basis_hash, frozen_sha256=frozen_hash))
    require(len(baseline) == 7 and len(parity) == 8, f"Wrong cell coverage in fold {fold_id}")
    return frozen, baseline, ranks, maxima_rows, parity, calendar, scan_usec


def translation(np, basis, family, J, sign):
    support = np.array(SUPPORT[family])
    lam = basis.lam[:basis.weights.shape[1]]
    theta = np.zeros(len(lam))
    theta[support] = sign * np.sqrt(2 * J / len(support))
    delta = basis.weights[:, support] @ (lam[support] * theta[support])
    projection = delta @ basis.weights
    vectors = basis.weights * np.sqrt(lam)
    orthogonal = delta - vectors @ (vectors.T @ delta)
    upper = float(0.5 * (orthogonal @ orthogonal) / basis.lam[-1])
    quadratic = float(0.5 * (projection @ projection))
    error = float(np.max(np.abs(projection - theta)))
    require(error <= TOL and abs(quadratic - J) + upper <= TOL,
            f"FIT shift normalization differs: {family} {J} {sign} projection {error} quadratic {quadratic} bound {upper}")
    return delta, {"J_projected": quadratic, "max_projection_error": error, "orthogonal_J_upper": upper}


def observation(first, onset, horizon):
    if first is not None and first < onset:
        return "pretriggered", None, horizon
    if first is not None and first < onset + horizon:
        return "detected", first - onset, first - onset
    return "censored", None, horizon


def scenario(fold_id, dates, onset, condition, key, first, control_first, diagnostics):
    family, J, sign = condition
    base = dict(fold=fold_id, family=family, J=J, sign=sign, cell=key[0], policy=key[1], onset=onset)
    alarm = {**base, "availability": "AVAILABLE", "onset_date": str(dates[onset]),
             "first_alarm": first, "first_alarm_date": str(dates[first]) if first is not None else None,
             "pretriggered": first is not None and first < onset}
    rows = []
    for H in HORIZONS:
        cause, lag, loss = observation(first, onset, H)
        control_cause, _, control_loss = observation(control_first, onset, H)
        rows.append({**base, **diagnostics, "H": H, "first_alarm": first, "cause": cause, "lag": lag,
                     "loss": loss, "control_first_alarm": control_first, "control_cause": control_cause,
                     "control_loss": control_loss, "delta_loss_vs_control": loss - control_loss,
                     "delta_detection_vs_control": int(cause == "detected") - int(control_cause == "detected")})
    return alarm, rows


def save_fold(np, monitor, fold_id, dates, panel, reconstruction):
    frozen, baseline, ranks, maxima, _, _, _ = reconstruction
    start, stop = frozen.fold.eval
    onset = start + ONSET
    require(onset + max(HORIZONS) <= stop, f"Horizon exceeds EVAL on fold {fold_id}")
    frame = panel[start - FIRST:stop - FIRST]
    scores, alarms, scenarios, deltas = [], [], [], []
    prepared = [(condition, *translation(np, frozen.basis, *condition)) for condition in GRID]
    trajectories = [(CONTROL, None, {})] + prepared
    for condition, delta, diagnostics in trajectories:
        if delta is None:
            result = baseline
        else:
            shifted = frame.copy(order="F")
            shifted[ONSET:] += delta
            require(shifted[:ONSET].tobytes() == frame[:ONSET].tobytes(), f"Raw pre-onset mismatch fold {fold_id}")
            result = scan(np, monitor, shifted, frozen)
            deltas.append({"family": condition[0], "J": condition[1], "sign": condition[2], **diagnostics})
        scores.append(np.stack([result[key][1] for key in baseline]))
        for key in baseline:
            masks, shadow, first = result[key]
            control_masks, control_shadow, control_first = baseline[key]
            require(masks[:ONSET].tobytes() == control_masks[:ONSET].tobytes()
                    and shadow[:ONSET].tobytes() == control_shadow[:ONSET].tobytes(),
                    f"Pre-onset score or mask mismatch fold {fold_id} {condition} {key}")
            alarm, outcomes = scenario(fold_id, dates, onset, condition, key, first, control_first, diagnostics)
            alarms.append(alarm)
            scenarios.extend(outcomes)
        alarms.append(dict(fold=fold_id, family=condition[0], J=condition[1], sign=condition[2],
                           cell="SPY", policy="FIXED", availability="UNAVAILABLE", onset=onset,
                           onset_date=str(dates[onset]), first_alarm=None, first_alarm_date=None, pretriggered=None))
    require(len(scenarios) == 17 * 7 * 2 and len(alarms) == 17 * 8, f"Incomplete stress grid fold {fold_id}")
    stage = OUT / f".fold-{fold_id:02}.staging"
    stage.mkdir(mode=0o700)
    with (stage / "SCORES.npy").open("xb") as stream:
        np.save(stream, np.stack(scores), allow_pickle=False)
    emit(stage / "INDEX.json", {"epoch": [start, stop], "onset": onset, "scores_axes": ["condition", "cell", "day"],
                               "conditions": [CONTROL, *GRID], "cells": list(baseline),
                               "preonset_masks_match_control": True, "preonset_scores_match_control": True,
                               "translations": deltas})
    emit(stage / "CAL_MAXIMA.json", {"fold": fold_id, "cells": maxima})
    table(stage / "SCENARIO_RESULTS.csv", scenarios)
    table(stage / "FIRST_ALARMS.csv", alarms)
    write(stage / "SHA256SUMS.txt", seal(stage, list(stage.iterdir())))
    final = OUT / f"fold-{fold_id:02}"
    stage.rename(final)
    return scenarios, alarms, [
        {"fold": fold_id, "cell": row["cell"], "policy": row["policy"],
         "status": "BOUND" if row["rank"] is not None else "UNAVAILABLE",
         "sorted_index": 144 if row["rank"] is not None else None, **(row["rank"] or {})} for row in ranks
    ]


def mean_stats(row, values, field):
    row.update({f"{field}_{key}": func(values) if values else None for key, func in
                (("mean", statistics.mean), ("median", statistics.median), ("min", min), ("max", max))})


def summaries(scenarios):
    cells = tuple(dict.fromkeys((row["cell"], row["policy"]) for row in scenarios))
    folds = tuple(dict.fromkeys(row["fold"] for row in scenarios))
    indexed = {(x["fold"], x["family"], x["J"], x["sign"], x["cell"], x["policy"], x["H"]): x for x in scenarios}
    require(len(indexed) == len(scenarios) == len(folds) * 17 * 7 * 2, "Scenario index incomplete")
    response, contrasts = [], []
    for family, J, (cell, policy), H in itertools.product(SUPPORT, LEVELS, cells, HORIZONS):
        context = dict(family=family, J=J, cell=cell, policy=policy, H=H)
        pairs = [[indexed[(fold, family, J, sign, cell, policy, H)] for sign in SIGNS] for fold in folds]
        summary = {**context, "n_folds": len(folds), "n_signed_trajectories": 2 * len(folds)}
        for cause in ("pretriggered", "detected", "censored"):
            summary[f"n_{cause}"] = sum(row["cause"] == cause for pair in pairs for row in pair)
        for field in ("loss", "control_loss", "delta_loss_vs_control", "delta_detection_vs_control"):
            mean_stats(summary, [statistics.mean(row[field] for row in pair) for pair in pairs], field)
        response.append(summary)

        comparators = [(policy, "CONTROL")]
        if cell in ("PC1_20", "PC2_21") and policy == "INFO":
            comparators.extend((policy, other) for other in ("PREFIX", "FULL20"))
        for left, right in comparators:
            context2 = {**context, "left": left, "right": right}
            pair_rows = []
            for fold in folds:
                signed = []
                for sign in SIGNS:
                    a = indexed[(fold, family, J, sign, cell, left, H)]
                    b = (indexed[(fold, *CONTROL, cell, left, H)] if right == "CONTROL"
                         else indexed[(fold, family, J, sign, cell, right, H)])
                    common = a["control_cause"] != "pretriggered" and b["control_cause"] != "pretriggered"
                    signed.append({**context2, "level": "SIGN", "fold": fold, "sign": sign,
                                   "common_at_risk": common, "loss_left": a["loss"], "loss_right": b["loss"],
                                   "cause_left": a["cause"], "cause_right": b["cause"],
                                   "loss_difference": a["loss"] - b["loss"],
                                   "detection_difference": int(a["cause"] == "detected") - int(b["cause"] == "detected")})
                require(signed[0]["common_at_risk"] == signed[1]["common_at_risk"], "Risk set depends on injection sign")
                contrasts.extend(signed)
                pair = {**context2, "level": "FOLD_SIGN_MEAN", "fold": fold, "common_at_risk": signed[0]["common_at_risk"],
                        **{field: statistics.mean(x[field] for x in signed) for field in
                           ("loss_left", "loss_right", "loss_difference", "detection_difference")}}
                pair_rows.append(pair)
                contrasts.append(pair)
            for population, selected in (("ALL_FOLDS", pair_rows),
                                         ("COMMON_RISK", [x for x in pair_rows if x["common_at_risk"]])):
                summary = {**context2, "level": population, "n_folds": len(selected)}
                for field in ("loss_left", "loss_right", "loss_difference", "detection_difference"):
                    mean_stats(summary, [x[field] for x in selected], field)
                contrasts.append(summary)
    return response, contrasts


def protected_state(pins):
    return [str(path) for path, pin in pins.items() if not path.is_file() or sha(path) != pin]


def run(st, budget):
    pins, parent_protocol, meta, exports, ledger, parent_cpu = verify_parent()
    st["pins"] = pins
    go_pin = load(OUT.parent / "SOURCE_PINS.json")["official_accounting"]
    for relative, expected in go_pin["sha256"].items():
        path = Path(go_pin["root"]) / relative
        require(sha(path) == expected, f"Protected Direct P file differs: {path}")
        pins[path] = expected
    np, yaml, monitor, source, modules = load_kernels(pins, parent_protocol["environment"])
    st["design_id"] = identity = freeze(parent_protocol, meta, exports, pins, modules, ledger)
    dates, panel = read_native(meta, source, identity)
    config = yaml.safe_load((P / "configs/pca_native_ps_v2.yaml").read_text())
    folds = monitor.build_walkforward(dates, {**config, "design": "EXPANDED_PRE2020"})
    require(len(folds) == 10 and canon([asdict(fold) for fold in folds]) == canon(parent_protocol["geometry"])
            and sum(f.eval[1] - f.eval[0] for f in folds) == 2495, "EVAL geometry differs")
    with (SAT / "eligibility.csv").open(newline="") as stream:
        events = [row for row in csv.DictReader(stream) if row["eligible"] == "True"]
    require([(row["index"], row["onset"]) for row in events] == [("2849", "2011-05-02"), ("2956", "2011-10-03")],
            "The two eligible archive events differ")
    for event in events:
        event_index = int(event["index"])
        require(str(dates[event_index]) == event["onset"], f"Published event date differs at {event_index}")
        st["calendar"].append(dict(item="PS_EW_EVENT", index=event_index, date=str(dates[event_index]),
                                   expected_index=event["index"], expected_date=event["onset"]))
    with (SAT / "alarms.csv").open(newline="") as stream:
        parent_alarms = {(int(row["fold"]), row["cell"], row["policy"]): row for row in csv.DictReader(stream)}
    require(len(parent_alarms) == 80, "Published alarm coverage differs")
    private = OUT / "LOCAL"
    private.mkdir(mode=0o700)
    reconstructions = []
    baseline_floor = 2 * ((parent_cpu + len(folds) - 1) // len(folds))
    baseline_times = []
    for i, fold in enumerate(folds):
        allowance = max(baseline_floor, 2 * max(baseline_times, default=0))
        started = budget.start_fold("RECONSTRUCT", i, allowance)
        result = reconstruct(np, monitor, i, fold, panel, dates, parent_alarms, budget)
        basis = result[0].basis
        with (private / f"basis-{i:02}.npz").open("xb") as stream:
            np.savez(stream, mean=basis.mean, lam=basis.lam, weights=basis.weights, shrinkage=basis.shrinkage)
        st["parity"].extend(result[4])
        st["calendar"].extend(result[5])
        reconstructions.append(result)
        baseline_times.append(budget.finish_fold("RECONSTRUCT", i, started, allowance))
        print(f"Parent reconstruction matched for fold {i + 1}/10", flush=True)
    write(private / "SHA256SUMS.txt", seal(private, list(private.iterdir())))
    table(OUT / "BASELINE_PARITY.csv", st["parity"])
    table(OUT / "CALENDAR_CHECKS.csv", st["calendar"])
    st["baseline_complete"] = True
    protocol = load(OUT / "PROTOCOL.json")
    require(protocol.pop("stress_design_id") == identity == digest(canon(protocol))
            and protocol["adapter_sha256"] == sha(Path(__file__))
            and protocol["source_pins_sha256"] == sha(OUT / "SOURCE_PINS.json")
            and protocol["command_sha256"] == sha(OUT / "COMMAND.txt"), "Stress protocol seal differs")
    require(not (changed := protected_state(pins)), f"Protected input changed before injection: {changed}")
    stress_floor = 24 * max(result[6] for result in reconstructions) + 1_000_000
    stress_times = []
    for i, reconstruction in enumerate(reconstructions):
        allowance = max(stress_floor, 2 * max(stress_times, default=0))
        started = budget.start_fold("INJECT", i, allowance)
        st["injection_started"] = True
        outcomes, alarms, ranks = save_fold(np, monitor, i, dates, panel, reconstruction)
        st["scenarios"].extend(outcomes)
        st["alarms"].extend(alarms)
        st["ranks"].extend(ranks)
        st["complete"].append(i)
        stress_times.append(budget.finish_fold("INJECT", i, started, allowance))
        print(f"Sealed complete stress fold {i + 1}/10", flush=True)


def outputs(st):
    if not st["baseline_complete"] and st["parity"]:
        table(OUT / "BASELINE_PARITY.csv", st["parity"])
    if not st["baseline_complete"] and st["calendar"]:
        table(OUT / "CALENDAR_CHECKS.csv", st["calendar"])
    if not st["complete"]:
        return []
    rows = st["scenarios"]
    response, contrasts = summaries(rows)
    table(OUT / "SCENARIO_RESULTS.csv", rows)
    table(OUT / "SCENARIO_SUMMARY.csv", response)
    table(OUT / "FIRST_ALARMS.csv", st["alarms"])
    table(OUT / "RANK_AUDIT.csv", st["ranks"])
    table(OUT / "PAIRED_CONTRASTS.csv", contrasts)
    return [row for row in contrasts if (row["family"], row["J"], row["cell"], row["left"], row["H"]) ==
            ("TAIL", 0.25, "PC2_21", "INFO", 125) and row["right"] in ("PREFIX", "FULL20")
            and row["level"] in ("ALL_FOLDS", "COMMON_RISK")]


def report(st, status, detail, target):
    n = len(st["complete"])
    text = [
        status, "", KIND, "",
        f"R08 RL2. {n} of 10 empirical backgrounds completed in chronological order. "
        f"{16*n} distinct injected trajectories and {16*7*n} injected cell-trajectory pairs. "
        f"The {n} controls add {7*n} usable control cell-trajectories. SPY remains UNAVAILABLE.",
        "", f"Stress design ID: {st['design_id'] or 'NA'}. {detail}",
    ]
    if target:
        text.extend(["", "## Target contrast", "", "TAIL, J = 0.25, PC2_21, H = 125 sessions.",
                     "Differences are INFO loss minus comparator loss. Sign means are taken within folds.", "",
                     "| Comparator | Population | Folds | Mean | Median | Min | Max |",
                     "|---|---|---:|---:|---:|---:|---:|"])
        for row in target:
            values = [row[f"loss_difference_{field}"] for field in ("mean", "median", "min", "max")]
            rendered = " | ".join("NA" if value is None else format(value, ".8g") for value in values)
            text.append(f"| {row['right']} | {row['level']} | {row['n_folds']} | {rendered} |")
        text.extend(["", "SCENARIO_RESULTS.csv records both signs, horizons 125 and 60, pretriggers, censoring, "
                     "detection lag and differences from the no-shift control. SCENARIO_SUMMARY.csv covers every "
                     "family, intensity, cell and horizon. PAIRED_CONTRASTS.csv contains sign, fold and summary "
                     "rows for the control and within-PC-set contrasts. Common-risk summaries use only the "
                     "control first alarms before each pseudo-onset. Each complete fold contains the binary "
                     "score cube, its index, CAL maxima and seals. LOCAL contains private FIT bases.",
                     "", "The ten native backgrounds are reused and may depend on one another. The intensity J "
                     "is a FIT Mahalanobis quantity and a Gaussian proxy. Results are descriptive and conditional "
                     "on the backgrounds and their FITs. They estimate operational loss following a known "
                     "translation in this stress. They give no native FPR, no supervised concept-drift evidence, "
                     "no causal gain on real turning points and no official qualification. "
                     "No p-values or independence-based confidence intervals were calculated."])
    write(OUT / "RESULTS.md", ("\n".join(text) + "\n").encode())


def main():
    require(not (OUT / "CPU_RECEIPT.json").exists(), "RL2 already has a terminal receipt")
    require({path.name for path in OUT.iterdir()} == {"stress.py"}, "RL2 directory contains a prior attempt")
    st = dict(pins={}, design_id=None, baseline_complete=False, injection_started=False,
              complete=[], calendar=[], parity=[], scenarios=[], alarms=[], ranks=[])
    group, budget, held = None, None, False
    status, detail, target = "COMPLETE", "All 70 usable controls matched the parent scores and first alarms.", []
    try:
        group = scope()
        lock_fd9()
        held = True
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
        budget = Budget(group)
        run(st, budget)
        require(st["complete"] == list(range(10)), "Incomplete fold coverage at natural closure")
    except BudgetStop as exc:
        status, detail = "PARTIAL_BUDGET", str(exc)
    except Exception as exc:
        status = "BLOCKED" if isinstance(exc, GateError) else "FAILED"
        detail = f"{type(exc).__name__}: {exc}"
        write(OUT / "FAILURE_TRACE.txt", traceback.format_exc().encode())
    try:
        if budget is not None:
            budget.arm(CAP - 1_000_000)
            emit(OUT / "CPU_PROFILE.json", {"prior_RL1_usec": RL1_CPU, "ceiling_usec": CAP,
                                           "finalization_reserve_usec": FINAL, "completed_blocks": budget.profile})
        target = outputs(st)
        changes = protected_state(st["pins"])
        if changes:
            status, detail = "BLOCKED", f"Protected inputs differ at closure: {changes}"
    except Exception as exc:
        changes = None
        status, detail = "FAILED", f"Output verification: {type(exc).__name__}: {exc}"
        write(OUT / "OUTPUT_FAILURE_TRACE.txt", traceback.format_exc().encode())
    try:
        report(st, status, detail, target)
        public = [path for path in OUT.rglob("*") if path.is_file()
                  and not any(part.startswith(".") for part in path.relative_to(OUT).parts)
                  and not path.name.endswith(".tmp")
                  and (path.parent.name != "LOCAL" or path.name == "SHA256SUMS.txt")]
        inventory = seal(OUT, public)
    finally:
        if held:
            os.close(9)
    exit_code = 0 if status == "COMPLETE" else 74
    sampled = cgroup_usage(group) if group is not None else None
    charged = RL1_CPU + sampled if sampled is not None else None
    receipt = {"request_id": REQUEST, "original_dispatch": "REC-R08-P-STRESS-20261214", "status": status,
               "scope": KIND, "detail": detail, "stress_design_id": st["design_id"], "exit_code": exit_code,
               "completed_folds": st["complete"], "missing_folds": sorted(set(range(10)) - set(st["complete"])),
               "baseline_complete": st["baseline_complete"], "injection_started": st["injection_started"],
               "injected_trajectories": len(st["complete"]) * 16,
               "injected_cell_trajectory_pairs": len(st["complete"]) * 16 * 7,
               "cpu_usec": charged, "RL2_cgroup_cpu_usec": sampled, "prior_RL1_cpu_usec": RL1_CPU,
               "cpu_limit_usec": CAP, "finalization_reserve_usec": FINAL,
               "cpu_remaining_R08_usec": CAP - charged if charged is not None else None,
               "R09_allocation_usec": R09_CAP, "combined_R08_R09_envelope_usec": CAP + R09_CAP,
               "outside_subscription_usd": 0,
               "cpu_meter": "Cumulative RL1 plus RL2 dedicated cgroup v2 cpu.stat usage_usec through output "
                            "sealing and FD9 close. Final receipt and outer inventory writes follow the reading.",
               "fd9_acquired": held, "fd9_released": held and not Path("/proc/self/fd/9").exists(),
               "protected_pin_count": len(st["pins"]), "protected_changes": changes,
               "official_ledger_updated": False, "r09_dispatched": False}
    emit(OUT / "CPU_RECEIPT.json", receipt)
    write(OUT / "SHA256SUMS.txt", inventory + seal(OUT, [OUT / "CPU_RECEIPT.json"]))
    print(canon(receipt).decode(), end="", flush=True)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
