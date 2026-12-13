import csv
import fcntl
import hashlib
import importlib.metadata
import json
import os
import resource
import shlex
import signal
import stat
import subprocess
import sys
import time
import traceback
from dataclasses import asdict
from pathlib import Path

OUT = Path(__file__).resolve().parent
REC = OUT.parent
P = Path("home:JEPA-pca-native-ps-20261208")
MAIN = Path("home:JEPA-Drift-experiments")
DATA = MAIN / "data/derived/d3_239"
COORD = MAIN / "logs/coordination/pca-native-ps-v3-20261209/technical-p20-p21"
LOCK = MAIN / "logs/.jepa_execution.lock"
ATTEST = Path("home:JEPA-stream-32-native/logs/stream-32-native/a2/b11-qualification.cAcrc8AQ/source-attestation/span-attestation.json")
CPU_LEDGER = REC / "state/CPU_LEDGER.jsonl"
LEDGER = COORD / "run-direct-p/ledger.json"
REQUEST = "REC-R03-P-20261213T2326Z"
THREAD = "01a26b06-2f2d-78c0-b4f2-a82c014101a4"
HEAD = "89cb4eaffe6efcc7381502aaa272f505fc23afb5"
MAIN_HEAD = "49ef98eff7201d418b484ef4ba1d16073174495a"
GREEN = "7fccb463-3c14-409a-b38f-6365ace916a7"
UNIT = "jepa-r03-20261213t2326z.scope"
CAP = 480_000_000
SETUP_RESERVE = 5_000_000
RUN_CAP = CAP - SETUP_RESERVE
STOP = RUN_CAP - 20_000_000
FIRST, END, TOTAL, COLUMNS = 1256, 5031, 6738, 239
LAST_DAY = "2019-12-31"
ENV = dict(MPLBACKEND="Agg", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
           MKL_CBWR="COMPATIBLE", PYTHONHASHSEED="42", PYTHONDONTWRITEBYTECODE="1")
SESSION_PYTHON = P / ".venv/bin/python"
KIND = "NATIVE_PS_EW_EXPLORATORY_PRE2020"
AUTHORIZED = {
    REC / "authority/R00_USER.txt": "66e32d573725cef5fc939f93733a9db0569ed5859242abd5ef9d171d1f37c12e",
    REC / "prompts/01_DR_MANDAT_ET_ORCHESTRATION.md": "13929e72f0547c0a9a40640298f91ebca305da8a0b34609bf8ef083a7d180ef0",
    REC / "prompts/03_P_EXPERIENCE_SATELLITE.md": "b1f83dafb824234d1fd33938e9e59de5370306801e1e0ed91a37ada8ebf680a3",
    ATTEST: "0240b367d7c39a15e24c14fd951c2ec28f6d265ad40b1a60cb39c6122e16d8c0",
}
INVOCATION = ["/usr/bin/systemd-run", "--user", "--scope", "--quiet", f"--unit={UNIT}",
              "--property=CPUAccounting=yes",
              "--property=MemoryMax=4294967296", "--property=MemorySwapMax=0",
              "/usr/bin/env", "-u", "PYTHONPATH", "-u", "PYTHONHOME",
              *(f"{name}={value}" for name, value in ENV.items()), str(SESSION_PYTHON),
              "-s", "-B", str(OUT / "native_ps_ew_replay.py")]


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def canon(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
            + "\n").encode()


def read_json(path):
    return json.loads(Path(path).read_bytes())


def atomic(name, value):
    path = OUT / name
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("xb") as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def emit(name, value):
    atomic(name, canon(value))


def table(name, rows, columns):
    import io

    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, restval="NA", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: "NA" if value is None else format(value, ".17g") if isinstance(value, float) else value
                         for key, value in row.items()})
    atomic(name, stream.getvalue().encode("utf-8"))


def git(root, *args):
    return subprocess.check_output(["git", "--no-optional-locks", "-C", str(root), *args], text=True)


def worktree():
    return {"head": git(P, "rev-parse", "HEAD").strip(), "branch": git(P, "branch", "--show-current").strip(),
            "status": git(P, "status", "--porcelain=v1", "--untracked-files=all").splitlines(),
            "diff": git(P, "diff", "--binary"), "index_diff": git(P, "diff", "--cached", "--binary"),
            "main_head": git(MAIN, "rev-parse", "HEAD").strip()}


def checked_files(pins):
    mismatches = [str(path) for path, want in pins.items() if not Path(path).is_file() or file_hash(path) != want]
    require(not mismatches, f"Protected file hash mismatch: {mismatches}")


def verify_state():
    c_path = REC / "state/C_EVIDENCE_RECEIPT.json"
    c = read_json(c_path)
    require((c["status"], c["source_level"], c["thread_p"]) == ("EVIDENCE_READY", "VERIFIED_COHORTS", THREAD),
            "C receipt does not admit R03")
    d_path = REC / "state/D_STOP_RECEIPT.json"
    d = read_json(d_path)
    require(d["status"] == "QUIESCENT" and not d["jobs"]["pending"] and not d["jobs"]["active_units"],
            "Director handoff does not attest quiescence")
    c_artifacts = {Path(v["path"]): v["sha256"] for v in c["artifacts"].values()}
    checked_files(c_artifacts)
    evidence = read_json(REC / "evidence/SOURCES.json")
    pins = dict(AUTHORIZED) | c_artifacts | {c_path: file_hash(c_path), d_path: file_hash(d_path)}
    dispatch = REC / "state/dispatch/R03_P_payload.txt"
    message = dispatch.read_text()
    require(REQUEST in message and AUTHORIZED[REC / "prompts/03_P_EXPERIENCE_SATELLITE.md"] in message,
            "The archived R03 dispatch differs from this assignment")
    pins[dispatch] = file_hash(dispatch)
    chosen = ("configs/pca_native_ps_v2.yaml", "experiments/pca_native_ps.py",
              "experiments/pca_native_ps_reference.py", "experiments/pca_native_ps_source.py",
              "p02_checkpoint", "p02_receipt", "direct_ledger", "direct_p_request",
              "fd9_credit_grant", "fd9_credit_request")
    for key in chosen:
        item = evidence["sources"][key]
        pins[Path(item["path"])] = item["sha256"]
    ledger = read_json(LEDGER)
    require(not any(row["state"] == "PENDING" for row in ledger.values()), "Direct P has pending jobs")
    units = subprocess.check_output(["systemctl", "--user", "list-units", "jepa-direct-p-*", "jepa-c01-*",
                                     "--state=running,activating,deactivating", "--no-legend", "--no-pager"],
                                    text=True).strip()
    require(not units, f"Direct P or C01 active units: {units}")
    job_index = []
    for token, row in sorted(ledger.items(), key=lambda item: item[1]["sequence"]):
        folder = LEDGER.parent / token
        descriptor, receipt = folder / "job.json", folder / "receipt.json"
        pins[descriptor], pins[receipt] = row["descriptor_sha256"], row["receipt_sha256"]
        result = read_json(receipt)
        require(result["job"] == token and result["state"] == row["state"] and result["workload_drained"] is True,
                f"Direct P job lacks sealed terminal drainage: {token}")
        job_index.append({"job": token, "label": row["label"], "state": row["state"],
                          "sequence": row["sequence"], "receipt_sha256": row["receipt_sha256"]})
    green_dir = LEDGER.parent / GREEN
    require(ledger[GREEN]["phase"] == "B.GREEN" and read_json(green_dir / "receipt.json")["result"]["child_exit"] == 0,
            "B.GREEN pin unavailable")
    for name, sha in read_json(green_dir / "job.json")["files"].items():
        path = P / name
        require(not name.startswith("data/") and path.is_relative_to(P), f"Unexpected protected path: {name}")
        require(pins.get(path, sha) == sha, f"Contradictory source pins: {name}")
        pins[path] = sha
    checked_files(pins)
    tree = worktree()
    baseline = evidence["checks"]["coordination"]["worktrees"][P.name]
    require(tree["head"] == HEAD and tree["main_head"] == MAIN_HEAD and tree["branch"] == baseline["branch"]
            and tree["status"] == baseline["porcelain_status"] and not tree["diff"] and not tree["index_diff"],
            "Worktree differs from the C handoff")
    return pins, tree, job_index


def environment():
    direct = read_json(COORD / "GO_V3_TECHNICAL_DIRECT_P_REQUEST.json")
    expected = direct["normative_bindings"]["environment"]
    versions = {name: importlib.metadata.version(name) for name in expected["packages"]}
    require(Path(sys.executable) == SESSION_PYTHON and file_hash(SESSION_PYTHON) == expected["executable_sha256"]
            and sys.version.split()[0] == expected["python"] and versions == expected["packages"]
            and sys.dont_write_bytecode and all(os.environ.get(k) == v for k, v in ENV.items()),
            "Interpreter, packages or frozen environment differs")
    return {"python": sys.version.split()[0], "interpreter": str(SESSION_PYTHON),
            "interpreter_sha256": expected["executable_sha256"], "packages": versions, "variables": ENV}


def budget():
    rows = [json.loads(line) for line in CPU_LEDGER.read_text(encoding="utf-8").splitlines()]
    reserves = [r for r in rows if r["entry"] == "RESERVE"]
    r03 = [r for r in reserves if r["request_id"] == "R03"]
    require(len(r03) == 1 and (r03[0]["amount"], r03[0]["unit"], r03[0]["status"]) == (CAP, "usec", "RESERVED")
            and sum(r["amount"] for r in reserves) == 600_000_000
            and not any(row.get("allocation_id") == "R03" or row["request_id"] == REQUEST for row in rows),
            "R03 budget absent, inconsistent or already used")
    c = read_json(REC / "state/C_EVIDENCE_RECEIPT.json")["cpu"]
    require(c["official_fd9_remaining_at_snapshot_usec"] >= 600_000_000 and Path(c["canonical_lock"]) == LOCK,
            "C budget and canonical lock differ")
    return {"ledger": str(CPU_LEDGER), "snapshot_sha256": file_hash(CPU_LEDGER), "reservation": r03[0],
            "recovery_envelope_usec": 600_000_000, "mission_ceiling_usec": CAP}


def scope():
    name = Path(Path("/proc/self/cgroup").read_text().split("0::", 1)[1].strip())
    require(name.name == UNIT, "Process is outside the dedicated R03 cgroup")
    group = Path("/sys/fs/cgroup") / str(name).lstrip("/")
    require(cpu_used(group) >= 0 and (group / "memory.max").read_text().strip() == "4294967296"
            and (group / "memory.swap.max").read_text().strip() == "0",
            "Dedicated cgroup lacks CPU usage accounting or the declared memory limits")
    return group


def cpu_used(group):
    return int(dict(line.split() for line in (group / "cpu.stat").read_text().splitlines())["usage_usec"])


def own_lock():
    require(not Path("/proc/self/fd/9").exists(), "Supervisor FD9 is already in use")
    before = LOCK.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, "Canonical FD9 inode is not a single regular file")
    fd = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(os.path.samestat(before, os.fstat(fd)) and os.path.samestat(LOCK.lstat(), os.fstat(fd)),
                "Canonical FD9 inode changed")
        if fd != 9:
            os.dup2(fd, 9, inheritable=False)
        return {"path": str(LOCK), "device": before.st_dev, "inode": before.st_ino,
                "mode": "exclusive", "owner": os.getpid(), "fd": 9}
    finally:
        if fd != 9:
            os.close(fd)


def kernels():
    sys.path.insert(0, str(P))
    import yaml
    from experiments import pca_info_online_native as bounded
    from experiments import pca_native_ps as monitor
    from experiments import pca_native_ps_reference as reference
    from experiments import pca_native_ps_source as source

    return yaml, bounded, monitor, reference, source


def source_metadata(bounded, source):
    import numpy as np

    att = read_json(ATTEST)
    require((att["scope"], att["protocol"]) == ("HASH_ONLY_PRE2020", "32-native-hash-only-v1"),
            "Unexpected historical source attestation")
    meta = {"assets.json": att["assets_order_sha256"], "splits.yaml": att["splits_sha256"]}
    checked_files({DATA / name: sha for name, sha in meta.items()})
    assets = read_json(DATA / "assets.json")
    require(type(assets) is list and len(set(assets)) == len(assets) == COLUMNS
            and all(isinstance(asset, str) and asset for asset in assets), "Wrong D3-239 asset order or identity")
    order_hash = digest(json.dumps(assets, separators=(",", ":"), ensure_ascii=True).encode())
    require(order_hash == "13bc71b904f763e9397bab660d9890777bd78eadb23ce6e0dcdce1b18d0ca123",
            "D3-239 canonical asset order differs from the archival receipt")
    with bounded._bound_file(DATA / "dates.npy", DATA) as (fd, parent, name, info):
        header = bounded._pread_exact(fd, 128, 0)
        prefix = bounded._pread_exact(fd, END * 8, 128)
        calendar_identity = bounded._identity(info)
        bounded._verify_source(fd, parent, name, calendar_identity)
    require(digest(header + prefix) == att["calendar_prefix_sha256"], "Attested calendar header plus prefix changed")
    dates, reads = source.read_calendar_prefix(DATA / "dates.npy", DATA, total_rows=TOTAL, cutoff=END,
                                               header_sha256=digest(header), prefix_sha256=digest(prefix),
                                               last_date=LAST_DAY)
    with bounded._bound_file(DATA / "ret_wide.npy", DATA) as (fd, parent, name, info):
        header_reads = []
        source._header(fd, att["header_sha256"], (TOTAL, COLUMNS), True, "<f8", header_reads)
        panel_identity = bounded._identity(info)
        bounded._verify_source(fd, parent, name, panel_identity)
        require(info.st_size == 128 + TOTAL * COLUMNS * 8, "Unexpected panel size")
    require(dates[FIRST] == np.datetime64("2005-01-03", "D") and dates[-1] == np.datetime64(LAST_DAY, "D"),
            "Authorized span endpoints disagree with the attested calendar")
    return dates, {
        "root": str(DATA), "panel": "ret_wide.npy", "calendar": "dates.npy", "panel_shape": [TOTAL, COLUMNS],
        "panel_span": [FIRST, END], "header_bytes": 128, "panel_dtype": "<f8", "panel_order": "F",
        "panel_header_sha256": att["header_sha256"], "calendar_header_sha256": digest(header),
        "calendar_prefix_sha256": digest(prefix), "calendar_header_and_prefix_sha256": att["calendar_prefix_sha256"],
        "assets_canonical_order_sha256": order_hash, "metadata_sha256": meta,
        "panel_identity": panel_identity, "calendar_identity": calendar_identity,
        "preflight_reads": {"calendar_attestation": [[0, 128], [128, END * 8]], "calendar_reader": reads,
                            "panel_header": header_reads}}


def monitor_spec(yaml):
    spec = yaml.safe_load((P / "configs/pca_native_ps_v2.yaml").read_text())
    return {**spec, "design": "EXPANDED_PRE2020"}


def folds_checked(monitor, dates, spec):
    folds = monitor.build_walkforward(dates, spec)
    require(len(folds) == 10 and folds[0].fit == (FIRST, 2006) and folds[0].eval[0] == 2536
            and folds[-1].eval == (4786, END) and sum(b - a for a, b in (fold.eval for fold in folds)) == 2495,
            "Walk-forward exposure differs from the signed R03 geometry")
    return folds


def as_date(values, index):
    return str(values[index]) if index is not None else None


def catalogue_rows(reference, panel, dates):
    vals = reference.equal_weight_log_levels(panel)
    result = reference.date_phases(vals, dates[FIRST:END], {"catalogue": "PS_EW", "calendar": dates,
                                                           "as_of": LAST_DAY})
    import numpy as np

    return [{**{name: str(value) if value is not None else None for name, value in event.items()},
             "index": int(np.searchsorted(dates, event["onset"])) if event["onset"] is not None else None}
            for event in result]


def admission(monitor, catalogue, edges, spec):
    valid = [row for row in catalogue if row["index"] is not None]
    return monitor.eligible_events({"catalogue": "PS_EW", "status": "AVAILABLE", "events": valid}, edges, spec)


def worker():
    import numpy as np

    require(not Path("/proc/self/fd/9").exists(), "Child inherited FD9")
    protocol = read_json(OUT / "PROTOCOL.json")
    sources = read_json(OUT / "SOURCES.json")
    check = dict(protocol)
    identity = check.pop("exploratory_id")
    require(digest(canon(check)) == identity and file_hash(OUT / "SOURCES.json") == check["sources_sha256"]
            and file_hash(OUT / "COMMAND.txt") == check["command_sha256"], "Exploratory identity differs")
    checked_files(sources["protected_sha256"])
    yaml, _, monitor, reference, source = kernels()
    spec = monitor_spec(yaml)
    meta = sources["native_metadata"]
    dates, calendar_read = source.read_calendar_prefix(DATA / meta["calendar"], DATA, total_rows=TOTAL,
                                                       cutoff=END, header_sha256=meta["calendar_header_sha256"],
                                                       prefix_sha256=meta["calendar_prefix_sha256"], last_date=LAST_DAY)
    require(list(calendar_read["identity"]) == meta["calendar_identity"], "Calendar identity changed after protocol seal")
    folds = folds_checked(monitor, dates, spec)
    expected = [(0, 128)] + [(128 + 8 * (column * TOTAL + FIRST), (END - FIRST) * 8)
                            for column in range(COLUMNS)]
    for column, (offset, number) in enumerate(expected[1:]):
        require(offset + number == 128 + 8 * (column * TOTAL + END), "Approved byte extent crosses the cut")
    blocks, panel_read = source.read_panel(DATA / meta["panel"], DATA, shape=(TOTAL, COLUMNS), cutoff=END,
                                           spans=((FIRST, END),), header_sha256=meta["panel_header_sha256"])
    require(panel_read["reads"] == tuple(expected) and list(panel_read["identity"]) == meta["panel_identity"],
            "Positioned reads or panel identity differ from the sealed plan")
    panel, = blocks
    panel.flags.writeable = False
    emit("SOURCE_READS.json", {"exploratory_id": identity, "calendar_reads": calendar_read,
                               "preflight_metadata_reads": meta["preflight_reads"], "panel_reads": expected,
                               "panel_span_sha256": panel_read["span_sha256"][(FIRST, END)],
                               "panel_identity": panel_read["identity"], "panel_value_bytes": (END-FIRST)*8*COLUMNS,
                               "last_panel_row_read": END - 1})
    events = catalogue_rows(reference, panel, dates)
    emit("CATALOGUE.json", {"exploratory_id": identity, "events": events})
    edges = [fold.eval[0] for fold in folds] + [folds[-1].eval[1]]
    admitted = admission(monitor, events, edges, spec)
    require(admitted["status"] in {"REFERENCE_SMALL", "REFERENCE_ZERO", "REFERENCE_ADMITTED_DESCRIPTIVE"},
            f"Unexpected PS_EW catalogue admission {admitted['status']}")
    emit("ELIGIBILITY_BEFORE_REPLAY.json", admitted)

    def frame(span):
        a, b = span
        require(FIRST <= a < b <= END, f"Fold slices outside authorized rows: {span}")
        return {"panel": panel[a - FIRST:b - FIRST]}

    for index, fold in enumerate(folds):
        local = {**spec, "fold": fold}
        frozen = monitor.fit_calibrate_fold(frame(fold.fit), frame(fold.cal), local)
        thresholds = []
        for cell in frozen.cells:
            rank = None if cell.rank is None else asdict(cell.rank)
            if cell.name == "SPY":
                require(rank is None, "SPY must be unavailable under this authority")
            else:
                require(rank is not None and (rank["n"], rank["n"] - rank["r"] - 1) == (151, 144),
                        f"Unexpected CAL rank for {cell.name} {cell.policy}")
            thresholds.append({"cell": cell.name, "policy": cell.policy, "rank": rank})
        basis_sha = digest(b"".join(array.tobytes() for array in (frozen.basis.mean, frozen.basis.lam,
                                                                 frozen.basis.weights)))
        frozen_sha = digest(canon({"basis_sha256": basis_sha, "thresholds": thresholds}))
        replay = monitor.replay_fold(frozen, frame(fold.eval), local)
        expected_cells = {(cell, policy) for cell, _, policy in monitor.CELLS[spec["design"]]}
        require(len(replay) == 8 and {(row["cell"], row["policy"]) for row in replay} == expected_cells,
                "Replayed fold does not cover all eight declared cells")
        rows = []
        for row in replay:
            shadow = [float(score) for score in row["shadow"]]
            require(tuple(row["epoch"]) == fold.eval and
                    (row["status"], len(shadow)) == (("UNAVAILABLE", 0) if row["cell"] == "SPY"
                                                     else ("BOUND", fold.eval[1] - fold.eval[0])),
                    "Replay status, epoch or shadow length does not match the fold")
            rows.append({**row, "shadow": shadow})
        spans = {role: {"rows": getattr(fold, role),
                         "first_date": as_date(dates, getattr(fold, role)[0]),
                         "last_date": as_date(dates, getattr(fold, role)[1] - 1)} for role in ("fit", "cal", "eval")}
        name = f"fold-{index:02}.json"
        data = canon({"exploratory_id": identity, "fold": index, "spans": spans, "basis_sha256": basis_sha,
                      "frozen_sha256": frozen_sha, "thresholds": thresholds, "cells": rows})
        atomic(name, data)
        atomic(f"{name}.sha256", f"{digest(data)}  {name}\n".encode())
        print(f"Sealed fold {index + 1}/{len(folds)} through row {fold.eval[1]}", flush=True)


def collect(protocol):
    yaml, _, monitor, _, _ = kernels()
    spec = monitor_spec(yaml)
    catalogue = read_json(OUT / "CATALOGUE.json")["events"]
    identity = protocol["exploratory_id"]
    partitions = []
    for index in range(10):
        name = f"fold-{index:02}.json"
        path, seal = OUT / name, OUT / f"{name}.sha256"
        if not path.is_file() or not seal.is_file():
            break
        sha = file_hash(path)
        require(seal.read_text() == f"{sha}  {name}\n", f"Partition hash mismatch: {name}")
        doc = read_json(path)
        require((doc["fold"], doc["exploratory_id"]) == (index, identity), f"Foreign fold {name}")
        partitions.append(doc)
    other_seals = sorted(path.name for path in OUT.glob("fold-*.json.sha256"))
    require(other_seals == [f"fold-{i:02}.json.sha256" for i in range(len(partitions))],
            "Sealed fold partitions are not a contiguous prefix")
    catalogue_cols = ["index", "month", "month_first", "month_last", "onset", "direction", "as_of"]
    table("catalogue.csv", catalogue, catalogue_cols)
    if not partitions:
        return [], None, []
    edges = [part["spans"]["eval"]["rows"][0] for part in partitions] + [partitions[-1]["spans"]["eval"]["rows"][1]]
    require(edges[0] == 2536 and all(left["spans"]["eval"]["rows"][1] == right["spans"]["eval"]["rows"][0]
                                   for left, right in zip(partitions, partitions[1:])), "Noncontiguous completed exposure")
    eligible = admission(monitor, catalogue, edges, spec)
    ecols = ["index", "direction", "exclusion", "epoch_start", "epoch_stop", "eligible", "crossing_epoch"]
    reference_by_index = {event["index"]: event for event in catalogue if event["index"] is not None}

    def event_row(row):
        epoch = row.get("epoch")
        result = {key: value for key, value in row.items() if key != "epoch"}
        return {**result, "epoch_start": None if epoch is None else epoch[0],
                "epoch_stop": None if epoch is None else epoch[1]}

    missing_onsets = [{**row, "eligible": False, "exclusion": "NO_ONSET_IN_CALENDAR", "crossing_epoch": False}
                      for row in catalogue if row["index"] is None]
    erows = [{**reference_by_index[row["index"]], **event_row(row)} for row in eligible["events"]]
    table("eligibility.csv", erows + missing_onsets, catalogue_cols + [key for key in ecols if key not in catalogue_cols])
    alarm_rows, rank_rows, matches, summary = [], [], [], []
    for part in partitions:
        start, stop = part["spans"]["eval"]["rows"]
        for row, threshold in zip(part["cells"], part["thresholds"], strict=True):
            require((row["cell"], row["policy"]) == (threshold["cell"], threshold["policy"]), "Cell threshold order changed")
            alarm_rows.append({"fold": part["fold"], "cell": row["cell"], "policy": row["policy"],
                               "status": row["status"], "epoch_start": start, "epoch_stop": stop,
                               "first_alarm": row["first_alarm"], "exposure": stop - start})
            rank_rows.append({"fold": part["fold"], "cell": row["cell"], "policy": row["policy"],
                              "status": row["status"], "basis_sha256": part["basis_sha256"],
                              "frozen_sha256": part["frozen_sha256"], **(threshold["rank"] or {})})
    for cell, _, policy in monitor.CELLS[spec["design"]]:
        if cell == "SPY":
            continue
        rows = [row for part in partitions for row in part["cells"] if (row["cell"], row["policy"]) == (cell, policy)]
        score = monitor.match_alarms(eligible, rows, spec)
        require(score["exposure_days"] == edges[-1] - edges[0] and score["matched"] <= score["max_matches"],
                "Association exposure or maximum match count failed")
        first = sum(row["first_alarm"] is not None for row in rows)
        require(first == score["matched"] + score["n_unassociated_alarms"], "First-alarm accounting mismatch")
        for row in score.pop("events"):
            require(row["lag"] is None or 0 <= row["lag"] < 60, "Matched lag outside H60")
            matches.append({"cell": cell, "policy": policy, **event_row(row)})
        summary.append({"cell": cell, "policy": policy, "n_first_alarms": first, **score})
    table("fold_thresholds.csv", rank_rows, ["fold", "cell", "policy", "status", "basis_sha256", "frozen_sha256",
                                             "n", "r", "b", "h", "exceedances", "ties", "distinct"])
    table("alarms.csv", alarm_rows, ["fold", "cell", "policy", "status", "epoch_start", "epoch_stop",
                                     "first_alarm", "exposure"])
    table("event_matches.csv", matches, ["cell", "policy", *ecols, "alarm_index", "lag", "loss60", "pretriggered"])
    table("comparison.csv", summary, ["cell", "policy", "catalogue", "status", "n", "matched", "coverage", "mean_lag",
                                      "mean_loss60", "n_unassociated_alarms", "exposure_days", "unassociated_per_250_days",
                                      "n_first_alarms", "max_matches", "n_crossing", "n_pretriggered"])
    return partitions, eligible, summary


def report(status, detail, partitions, eligible, summary, charged):
    if status == "BLOCKED":
        atomic("BLOCKED.md", f"# R03 — BLOCKED\n\n{detail}\n".encode())
    n = len(partitions)
    exposure = summary[0]["exposure_days"] if summary else 0
    lines = ["# NATIVE_PS_EW_EXPLORATORY_PRE2020", "", f"Terminal status **{status}**. {detail}",
             "", "Scientific status **EXPLORATORY_PENDING_VALIDATION**.",
             "", f"Completed folds {n}/10. Common exposure {exposure} trading sessions. "
                 f"Measured cgroup CPU {charged / 1e6:.6f} s."]
    if summary:
        first, last = partitions[0]["spans"]["eval"]["first_date"], partitions[-1]["spans"]["eval"]["last_date"]
        planned_dates = f"{first} through {last}"
        lines += [f"EVAL dates {planned_dates}. Reference status **{eligible['status']}**, "
                  f"{eligible['n']} eligible onsets and {eligible['n_crossing']} crossing an epoch boundary. "
                  "SPY rows are UNAVAILABLE.", "", "| Cell | Policy | Matched / eligible | Coverage | Mean matched lag | "
                  "Mean H60 loss | Unassociated first alarms | Per 250 sessions |",
                  "|---|---|---:|---:|---:|---:|---:|---:|"]
        for row in summary:
            label = lambda value: "NA" if value is None else f"{value:.6g}"
            lines.append(f"| {row['cell']} | {row['policy']} | {row['matched']} / {row['n']} | "
                         f"{label(row['coverage'])} | {label(row['mean_lag'])} | {label(row['mean_loss60'])} | "
                         f"{row['n_unassociated_alarms']} | {label(row['unassociated_per_250_days'])} |")
    lines += ["", "PS_EW is retrospective, uses future observations within the permitted span, and shares D3-239 "
              "with the monitors. It is not independent ground truth for residual-mean changes. Calibration windows "
              "overlap. The descriptive comparison establishes no native FPR, Lorden ADD, RMST from a known change "
              "or confirmatory gain. The source universe comprises current-constituent survivors.",
              "", "Catalogue and exclusions, frozen per-fold thresholds, first alarms, matches and hashed shadow-score "
              "partitions accompany this report. The official P21→P22 pipeline remains blocked."]
    atomic("RESULTS.md", ("\n".join(lines) + "\n").encode())


def finish(group, charged, status, detail, checks, lock, protocol, partitions, eligible, summary, exit_code,
           worker_exit, changes):
    report(status, detail, partitions, eligible, summary, charged)
    fold_seals = {path.name: file_hash(path) for path in sorted(OUT.glob("fold-*.json.sha256"))}
    realization = digest(canon({"fold_seals": fold_seals, "reads": file_hash(OUT / "SOURCE_READS.json")
                                if (OUT / "SOURCE_READS.json").exists() else None})) if protocol else None
    charged = cpu_used(group) if group is not None else charged
    outputs = {"request_id": REQUEST, "status": status, "detail": detail, "exposure_days": summary[0]["exposure_days"]
               if summary else 0, "exploratory_id": None if protocol is None else protocol["exploratory_id"],
               "realization_id": realization, "reference_status": eligible["status"] if eligible else None,
               "completed_folds": list(range(len(partitions))), "missing_folds": list(range(len(partitions), 10)),
               "exit_code": exit_code, "worker_exit_code": worker_exit, "cpu_usec": charged, "cpu_budget_usec": CAP,
               "pre_run_setup_conservative_reserve_usec": SETUP_RESERVE,
               "remaining_after_measurement_and_setup_reserve_usec": max(0, RUN_CAP - charged),
               "cpu_meter": "Dedicated user-scope cgroup v2 cpu.stat usage_usec after rendering, before receipt sealing",
               "scientific_status": "EXPLORATORY_PENDING_VALIDATION", "fd9": lock, "gates": checks,
               "protected_changes": changes, "new_model_submissions": 0, "new_fixtures": 0,
               "official_pipeline": "BLOCKED_CONTRACT_INCOMPATIBILITY", "fold_seals": fold_seals,
               "unsealed_files": sorted(path.name for path in OUT.glob("*.tmp"))}
    emit("RUN_RECEIPT.json", outputs)
    paths = sorted(path for path in OUT.rglob("*") if path.is_file() and path != OUT / "SHA256SUMS.txt"
                   and not path.name.endswith(".tmp"))
    atomic("SHA256SUMS.txt", "".join(f"{file_hash(path)}  {path.relative_to(OUT)}\n" for path in paths).encode())


def supervise():
    require(Path.cwd() == OUT and OUT == REC / "satellite" and not (OUT / "RUN_RECEIPT.json").exists()
            and not (OUT / "PROTOCOL.json").exists(), "R03 requires a fresh satellite run directory")
    checks = {gate: "NOT_RUN" for gate in "ABCDE"}
    status, detail, worker_exit, started_child, stop_budget = "BLOCKED", "", None, False, False
    pins, protocol, group, lock, gate, tree = {}, None, None, None, "A", None
    partitions, eligible, summary, changes = [], None, [], []
    held = False
    try:
        gate = "D"
        group = scope()
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
        require(len(os.sched_getaffinity(0)) == 1, "Supervisor did not bind one logical CPU")
        resource.setrlimit(resource.RLIMIT_CPU, (470, 472))
        budget_record = budget()
        require(os.environ.get("CODEX_THREAD_ID") == THREAD, "Invocation is outside the authorized P thread")
        lock = own_lock()
        held = True
        gate = "A"
        pins, tree, jobs = verify_state()
        env = environment()
        checks["A"] = "PASS"
        gate = "B"
        yaml, bounded, monitor, reference, source = kernels()
        require(all(Path(mod.__file__).is_relative_to(P) for mod in (bounded, monitor, reference, source)),
                "Effective native imports differ from the pinned P worktree")
        checks["B"] = "PASS"
        gate = "C"
        dates, meta = source_metadata(bounded, source)
        pins.update({DATA / name: sha for name, sha in meta["metadata_sha256"].items()})
        spec = monitor_spec(yaml)
        folds = folds_checked(monitor, dates, spec)
        checks["C"] = "PASS"
        gate = "D"
        require(cpu_used(group) < STOP and not os.get_inheritable(9), "CPU ceiling or FD9 inheritance mismatch")
        checks["D"] = "PASS"
        gate = "E"
        pins[Path(__file__).resolve()] = file_hash(__file__)
        emit("SOURCES.json", {"request_id": REQUEST, "protected_sha256": {str(k): v for k, v in pins.items()},
                              "worktree_before": tree, "terminal_direct_jobs": jobs, "native_metadata": meta,
                              "historical_consultations": [
                                  "P02 was a synthetic qualification. The official P21/P22 chain is blocked.",
                                  "The stream 32 source attestation historically read the calendar prefix and bounded "
                                  "D3-239 spans [1821,2571), [3275,4025), [4090,5031). The latter includes overlapping "
                                  "EVAL sessions. The R03 dispatch supplies the separate read authority."],
                              "source_read_authority": [str(REC / "authority/R00_USER.txt"),
                                                        str(REC / "prompts/01_DR_MANDAT_ET_ORCHESTRATION.md"),
                                                        str(REC / "prompts/03_P_EXPERIENCE_SATELLITE.md")]})
        atomic("COMMAND.txt", f"cd {shlex.quote(str(OUT))}\n{shlex.join(INVOCATION)}\n".encode())
        design = {"request_id": REQUEST, "analysis": KIND, "scientific_status": "EXPLORATORY_PENDING_VALIDATION",
                  "sources_sha256": file_hash(OUT / "SOURCES.json"), "command_sha256": file_hash(OUT / "COMMAND.txt"),
                  "environment": env, "budget": budget_record,
                  "lock": {key: value for key, value in lock.items() if key != "owner"}, "panel_span": [FIRST, END],
                  "calendar_prefix": [0, END], "as_of": LAST_DAY, "geometry": [asdict(fold) for fold in folds],
                  "monitor": spec["monitor"], "admission": spec["admission"], "cal_origins": 151,
                  "cal_sorted_index": 144, "comparison": "Descriptive, paired exposure across all cells",
                  "catalogue": "PS_EW on the full authorized span, fixed before monitor fits",
                  "roles_overlap_across_folds": True, "within_fold_causality": "FIT, embargo, CAL, embargo, EVAL",
                  "decision": "Continue with REFERENCE_SMALL or REFERENCE_ZERO without editing admission thresholds",
                  "budget_stop": {"worker_cutoff_usec": STOP, "hard_cgroup_kill_usec": RUN_CAP - 12_000_000,
                                  "pre_run_setup_conservative_reserve_usec": SETUP_RESERVE,
                                  "retain": "Contiguous prefix of complete sealed all-cell folds",
                                  "finalization_reserve_usec": RUN_CAP - STOP}}
        protocol = {**design, "exploratory_id": digest(canon(design))}
        emit("PROTOCOL.json", protocol)
        require(read_json(OUT / "PROTOCOL.json")["exploratory_id"] == protocol["exploratory_id"],
                "Exploratory protocol failed to seal")
        checks["E"] = "PASS"
        gate = "RUN"
        with (OUT / "execution.log").open("xb") as logfile:
            child = subprocess.Popen([str(SESSION_PYTHON), "-s", "-B", __file__, "--worker"],
                                     stdin=subprocess.DEVNULL, stdout=logfile, stderr=subprocess.STDOUT,
                                     close_fds=True, start_new_session=True)
            started_child = True
            try:
                while child.poll() is None:
                    used = cpu_used(group)
                    if used >= RUN_CAP - 12_000_000:
                        stop_budget = True
                        os.killpg(child.pid, signal.SIGKILL)
                        break
                    if used >= STOP and not stop_budget:
                        stop_budget = True
                        os.killpg(child.pid, signal.SIGTERM)
                    time.sleep(0.05)
            finally:
                if child.poll() is None and not stop_budget:
                    os.killpg(child.pid, signal.SIGKILL)
                worker_exit = child.wait(timeout=10)
        if (OUT / "CATALOGUE.json").is_file():
            partitions, eligible, summary = collect(protocol)
        if stop_budget:
            status, detail = "PARTIAL", "CPU cutoff preserved the complete common prefix."
        elif worker_exit == 0 and len(partitions) == 10:
            status, detail = "COMPLETE", "All ten walk-forward folds completed."
        else:
            detail = f"Execution stopped after the protocol seal; child exit {worker_exit}. See execution.log."
    except (Exception, KeyboardInterrupt) as err:
        if gate in checks:
            checks[gate] = "FAIL"
        detail = f"{gate}: {type(err).__name__}: {err}"
        atomic("FAILURE_TRACE.txt", traceback.format_exc().encode())
    finally:
        if tree is not None:
            now = worktree()
            if now != tree:
                changes.append("P worktree or main HEAD")
        for path, pin in pins.items():
            if not path.is_file() or file_hash(path) != pin:
                changes.append(str(path))
        if changes:
            status, detail = "BLOCKED", f"Protected state changed: {changes}"
        if held:
            os.close(9)
            lock["released"] = True
        charged = cpu_used(group) if group is not None else 0
        if charged >= RUN_CAP:
            status, detail = "BLOCKED", f"CPU budget exceeded: {charged} µs"
        exit_code = 0 if status == "COMPLETE" else 77 if status == "PARTIAL" else 74
        finish(group, charged, status, detail, checks, lock, protocol, partitions, eligible, summary, exit_code,
               worker_exit if started_child else None, changes)
    return exit_code


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        worker()
    elif not sys.argv[1:]:
        sys.exit(supervise())
    else:
        sys.exit("Unexpected R03 launch arguments")
