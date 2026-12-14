import csv
import fcntl
import hashlib
import importlib.metadata
import io
import json
import os
import resource
import shlex
import signal
import stat
import subprocess
import sys
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
WORKSPACE = ROOT.parent
MANDATE = WORKSPACE / "JEPA-mosum-mandat-20261214"
P = WORKSPACE / "JEPA-pca-native-ps-20261208"
MAIN = WORKSPACE / "JEPA-Drift-experiments"
REC = WORKSPACE / "JEPA-recovery-20261214"
STRESS = WORKSPACE / "JEPA-stress-20261214"
SAT = REC / "satellite"
DATA = MAIN / "data/derived/d3_239"
ARCHIVE = WORKSPACE / "JEPA_AUDIT_67d04d62.zip"
P02 = WORKSPACE / "JEPA_Gemini_reprise_20261209/JEPA-pca-native-ps-20261208-P02-mosum.repomix.md"
ATTEST = WORKSPACE / "JEPA-stream-32-native/logs/stream-32-native/a2/b11-qualification.cAcrc8AQ/source-attestation/span-attestation.json"
COORD = MAIN / "logs/coordination/pca-native-ps-v3-20261209"
OFFICIAL = COORD / "technical-p20-p21/run-direct-p/ledger.json"
LOCK = MAIN / "logs/.jepa_execution.lock"
GO = ROOT / "authority/GO_EFFECTIVE.json"
LOCAL = OUT / "LOCAL"
REQUEST = "NATIVE-MOSUM-20261214-M01-P"
THREAD = "01a26b06-2f2d-78c0-b4f2-a82c014101a4"
UNIT = "jepa-native-mosum-m01.scope"
SCIENCE = "EXPLORATORY_NATIVE_MOSUM_UNQUALIFIED_REFERENCE"
START, REF_STOP, CAT_START, STOP, TOTAL, WIDTH = 1256, 2006, 2536, 5031, 6738, 239
T, G, H = STOP - CAT_START, (21, 42, 63), 60
EDGES = (*range(CAT_START, STOP, 250), STOP)
CELLS = tuple((axes, policy) for axes in ("PC1_20", "PC2_21") for policy in ("INFO", "PREFIX", "FULL20")) + (
    ("PC1", "FIXED"),)
SPY = ("SPY", "FIXED")
CAP, FINAL, PREP_RESERVE = 120_000_000, 15_000_000, 5_000_000
FIRST_PREFLIGHT_CPU = 93_423
COMPUTE_CUTOFF, DRAIN_GAP = 102_000_000, 2_000_000
ENV = dict(MPLBACKEND="Agg", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
           MKL_CBWR="COMPATIBLE", PYTHONHASHSEED="42", PYTHONDONTWRITEBYTECODE="1")
COMMAND = ["/usr/bin/systemd-run", "--user", "--scope", "--quiet", f"--unit={UNIT}", "--property=CPUAccounting=yes",
           "--property=MemoryMax=2147483648", "--property=MemorySwapMax=0",
           "/usr/bin/env", "-u", "PYTHONPATH", "-u", "PYTHONHOME", *(f"{k}={v}" for k, v in ENV.items()),
           "/usr/bin/timeout", "--signal=TERM", "--kill-after=5s", "170s", str(P / ".venv/bin/python"),
           "-s", "-B", str(OUT / "native_mosum.py")]
EXCLUDED_LIVE = frozenset(("SUBMISSIONS.jsonl", "CPU_LEDGER.jsonl", "RECOVERY_STATE.json",
                           "ARTIFACT_SHA256SUMS.txt", "ARTIFACT_SHA256SUMS.FROZEN.json", "LIVE_CHANGES.jsonl"))


class GateError(RuntimeError):
    pass


class Cutoff(RuntimeError):
    pass


def require(condition, detail):
    if not condition:
        raise GateError(detail)


def utc():
    return datetime.now(timezone.utc).isoformat()


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write(path, data):
    require(not path.exists(), f"Output already exists: {path.name}")
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("xb") as stream:
        stream.write(data)
    temp.rename(path)


def emit(path, value):
    write(path, canon(value) + b"\n")


def table(path, rows, columns=()):
    import pandas as pd
    from jepadrift.pipelines import save_fair_csv

    fields = columns or tuple(dict.fromkeys(key for row in rows for key in row))
    data = [{key: ("NA" if value is None else format(value, ".17g") if isinstance(value, float) else value)
             for key in fields for value in (row.get(key),)} for row in rows]
    stream = io.StringIO(newline="")
    save_fair_csv(pd.DataFrame(data, columns=fields, dtype=object), stream)
    write(path, stream.getvalue().encode())


def trace(stage, **fields):
    with (OUT / "RUN_TRACE.jsonl").open("ab") as stream:
        stream.write(canon({"utc": utc(), "stage": stage, **fields}) + b"\n")


def git(root, *args):
    return subprocess.check_output(["git", "--no-optional-locks", "-C", str(root), *args])


def jobs():
    output = subprocess.check_output(["systemctl", "--user", "list-units", "--plain", "--no-legend",
                                      "--state=running,activating,deactivating", "jepa-*"], text=True)
    return [line.split()[0] for line in output.splitlines() if line.strip()]


def cpu(group):
    return int(dict(line.split() for line in (group / "cpu.stat").read_text().splitlines())["usage_usec"])


def acquire():
    info = LOCK.lstat()
    require(not Path("/proc/self/fd/9").exists() and stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and (info.st_dev, info.st_ino) == (2305, 8211343), "Unexpected canonical FD9 identity")
    fd = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(os.path.samestat(info, os.fstat(fd)) and os.path.samestat(info, LOCK.lstat()),
                "Canonical FD9 inode changed")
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


def timeout(signum, _frame):
    raise Cutoff(f"Watchdog signal {signal.Signals(signum).name}")


def arm(group, limit, wall):
    used = FIRST_PREFLIGHT_CPU + cpu(group) + PREP_RESERVE
    if used >= limit:
        raise Cutoff(f"CPU watermark {limit} µs reached")
    signal.setitimer(signal.ITIMER_PROF, (limit - used) / 1e6)
    signal.setitimer(signal.ITIMER_REAL, wall)


def scope():
    relative = Path(Path("/proc/self/cgroup").read_text().split("0::", 1)[1].strip())
    group = Path("/sys/fs/cgroup") / relative.relative_to("/")
    require(relative.name == UNIT and cpu(group) >= 0
            and (group / "memory.max").read_text().strip() == "2147483648"
            and (group / "memory.swap.max").read_text().strip() == "0", "Dedicated CPU-accounted scope unavailable")
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    for kind in (signal.SIGPROF, signal.SIGALRM, signal.SIGTERM):
        signal.signal(kind, timeout)
    usage = resource.getrusage(resource.RUSAGE_SELF)
    others = max(0, cpu(group) - int((usage.ru_utime + usage.ru_stime) * 1e6))
    hard = (CAP - PREP_RESERVE - FIRST_PREFLIGHT_CPU - others) // 1_000_000
    resource.setrlimit(resource.RLIMIT_CPU, (hard, hard))
    arm(group, COMPUTE_CUTOFF, 148)
    return group


def bundle():
    manifest = MANDATE / "SHA256SUMS.txt"
    pins = {manifest: sha(manifest)}
    for line in manifest.read_text().splitlines():
        expected, relative = line.split("  ", 1)
        path = MANDATE / relative
        require(path.resolve().is_relative_to(MANDATE) and sha(path) == expected, f"Mandate file differs: {relative}")
        pins[path] = expected
    require(len(pins) == 9, "Mandate package file count differs")
    setup = ROOT / "setup-attempt-01"
    setup_manifest = setup / "SHA256SUMS.txt"
    for line in setup_manifest.read_text().splitlines():
        expected, relative = line.split("  ", 1)
        path = setup / relative
        require(path.resolve().is_relative_to(setup) and sha(path) == expected, f"Archived preflight differs: {relative}")
        pins[path] = expected
    pins[setup_manifest] = sha(setup_manifest)
    previous = load(setup / "RUN_RECEIPT.json")
    require(previous["request_id"] == REQUEST and previous["status"] == "BLOCKED" and not previous["reader_started"]
            and previous["dater_calls"] == 0 and previous["cpu"]["tree_measured_usec"] == FIRST_PREFLIGHT_CPU,
            "Prior setup CPU cannot be retained or scientific work already started")
    return pins


def administration(pins, ref, st):
    go = load(GO)
    go_sha = sha(GO)
    signature = ROOT / "authority/GO_EFFECTIVE.sha256"
    require(signature.read_text().split() == [go_sha, GO.name] and go["route"] == "DR"
            and go["request_id"] == "NATIVE-MOSUM-20261214-M00-DR"
            and go["scientific_authorization"]["native_read_authorized"] is True
            and go["sealed_before_any_scientific_read"] is True and go["lock"]["path"] == str(LOCK)
            and go["lock"]["fd"] == 9, "No effective M00 authority for this execution")
    for path, expected in {
        ROOT / go["authority"]["message_path"]: go["authority"]["message_sha256"],
        ROOT / "authority/PREFLIGHT.json": go["preflight_sha256"],
        ROOT / "state/dispatch/M01_P_sent_payload.txt": pins[MANDATE / "prompts/M01_P_PRODUCTION.md"],
        MANDATE / "SHA256SUMS.txt": go["package"]["sha256sums_sha256"],
        P02: ref["p02_repomix_sha256"],
        ARCHIVE: ref["parent_archive_sha256"],
    }.items():
        require(sha(path) == expected, f"Authority or source digest differs: {path.name}")
        pins[path] = expected
    pins.update({GO: go_sha, signature: sha(signature)})
    counts = go["counting"]
    n0, c0, reserved, m = (counts[k] for k in ("N0", "C0", "R", "m"))
    require(n0 + reserved <= c0 and counts["C1"] == max(c0, n0 + reserved + m) and m == 3,
            "Campaign counter amendment differs")
    entries = [row for row in lines(ROOT / "state/SUBMISSIONS.jsonl") if row["counted_campaign"]]
    require([(r["request_id"], r["counted_cumulative"]) for r in entries] ==
            [(go["request_id"], n0 + 1), (REQUEST, n0 + 2)] and entries[-1]["recipient"] == THREAD
            and all(row["go_effective_sha256"] == go_sha for row in entries)
            and counts["C1"] - entries[-1]["counted_cumulative"] - reserved >= 1,
            "M01 already used or C reception slot unavailable")
    st["counting"] = {"N0": n0, "C0": c0, "C1": counts["C1"], "consumed_including_M01": n0 + 2,
                      "campaign_remaining_for_C": m - len(entries),
                      "official_slots_reserved": counts["reserved_official_slots"]}
    running = jobs()
    st["jepa_units_before"] = running
    require(not (set(running) - {UNIT}), f"Other JEPA units active: {running}")
    official = load(OFFICIAL)
    st["official_pending"] = [job for job, row in official.items() if row["state"] == "PENDING"]
    require(not st["official_pending"], "Direct P has pending jobs")
    for job, row in official.items():
        path = OFFICIAL.parent / job / "receipt.json"
        receipt = load(path)
        require(sha(path) == row["receipt_sha256"] and receipt["workload_drained"] is True
                and receipt["charged_usec"] == row["charged_usec"], f"Undrained or inconsistent Direct P job {job}")
    credit = COORD / "authorizations/GO_V3_TECHNICAL_DIRECT_P_B_RED_FD9_RESTITUTION.signed.json"
    credit_sha = "1c5c151e87c630b7078efc8f3258099f7f17da5e02f7b5962a24bbc14cd65ff8"
    require(sha(credit) == credit_sha
            and official["b63442e8-20c4-4513-9c42-bf3a97f27838"]["charged_usec"] == 1_200_000_000,
            "Signed FD9 restitution cannot be verified")
    pins.update({credit: credit_sha, OFFICIAL: sha(OFFICIAL)})
    r09_path = STRESS / "review/R09_RECEIPT.json"
    published_r09 = json.loads(git(MAIN, "show", ref["stress_commit"] +
                                   ":results/exploratory-ps-ew-stress-20261214/review/R09_RECEIPT.json"))
    r09 = load(r09_path)
    require(r09["cpu"] == published_r09["cpu"] and r09["submissions_cumulative"] ==
            published_r09["submissions_cumulative"] == n0 and r09["submissions_ceiling"] == c0
            and len(r09["official_slots_reserved"]) == reserved, "R09 published budget or count differs")
    r08_path = STRESS / "rl2/CPU_RECEIPT.json"
    require(sha(r08_path) == r09["r08_receipt_sha256"], "R08 receipt digest differs")
    pins.update({r09_path: sha(r09_path), r08_path: sha(r08_path)})
    debits = [(row["request_id"], row["amount"]) for row in lines(REC / "state/CPU_LEDGER.jsonl")
              if row["entry"] == "DEBIT"]
    expected_debits = {"R02": 1_354_443, "R03": 55_206_835, "R04": 416_594,
                       "R08": load(r08_path)["cpu_usec"], "R09": r09["cpu"]["R09_measured_usec"]}
    require(len(debits) == len(expected_debits) and dict(debits) == expected_debits,
            "Recovery debits absent, duplicated or different from the receipts")
    measured = sum(cost for _, cost in debits)
    provision = r09["cpu"]["prior_unmeasured_setup_provision_usec"]
    gross = sum(row["charged_usec"] for row in official.values() if row["kind"] == "LOCAL")
    balance = 1_800_000_000 + 1_200_000_000 - gross - measured - provision
    reserve_rows = lines(ROOT / "state/CPU_LEDGER.jsonl")
    cpu_go = go["cpu"]
    splits = {"DR": 20_000_000, "P": CAP, "C": 40_000_000}
    require(len(reserve_rows) == 1 and reserve_rows[0]["entry"] == "RESERVE"
            and reserve_rows[0]["breakdown"] == cpu_go["split_usec"] == splits
            and reserve_rows[0]["amount"] == cpu_go["reservation_exclusive_usec"] == sum(splits.values())
            and measured == cpu_go["measured_recovery_usec"] and provision == cpu_go["prior_unmeasured_provision_usec"]
            and balance == cpu_go["declared_balance_after_all_debts_usec"] == reserve_rows[0]["balance_before_usec"]
            and balance - sum(splits.values()) == cpu_go["balance_after_full_reservation_usec"] ==
            reserve_rows[0]["balance_after_reservation_usec"] >= 0, "Exclusive CPU reservation cannot be attested")
    st["reservation"] = {"prior_measured_usec": measured, "prior_unmeasured_provision_usec": provision,
                         "effective_balance_before_campaign_reserve_usec": balance,
                         "free_balance_after_campaign_reserve_usec": balance - sum(splits.values()),
                         "allocations_usec": splits, "official_gross_cpu_usec": gross, "unique_recovery_debits": dict(debits),
                         "official_ledger_updated": False, "admitted_under_fd9": True}
    return go_sha


def is_live(path):
    return path.is_relative_to(REC / "state") and (path.name in EXCLUDED_LIVE
                                                   or path.is_relative_to(REC / "state/dispatch"))


def parent_metadata(pins, ref):
    prefix = ref["parent_path"]
    commit = ref["parent_commit"]
    with ZipFile(ARCHIVE) as archive:
        blob = archive.read(prefix + "EXPORT_MANIFEST.json")
        require(blob == git(MAIN, "show", f"{commit}:{prefix}EXPORT_MANIFEST.json"), "Parent manifest differs from commit")
        manifest = json.loads(blob)
        require(len(manifest["files"]) == 61
                and manifest["identity"]["exploratory_id"] == ref["parent_exploratory_id"]
                and manifest["identity"]["realization_id"] == ref["parent_realization_id"], "Parent manifest identity differs")
        entries = {item["source"]: item for item in manifest["files"]}

        def metadata(name):
            relative = f"satellite/{name}"
            item = entries[relative]
            local = SAT / name
            require(digest(archive.read(prefix + item["exported"])) == item["sha256_exported"]
                    and sha(local) == item["sha256_source"], f"Parent metadata differs: {name}")
            pins[local] = item["sha256_source"]
            return load(local)

        parent = metadata("RUN_RECEIPT.json")
        protocol = metadata("PROTOCOL.json")
        source = metadata("SOURCES.json")
        read = metadata("SOURCE_READS.json")
    require(parent["status"] == "COMPLETE" and parent["exploratory_id"] == ref["parent_exploratory_id"]
            and parent["realization_id"] == ref["parent_realization_id"]
            and protocol["geometry"] == ref["geometry"] and read["panel_span_sha256"] == ref["parent_panel_span_sha256"],
            "Parent numeric anchors differ")
    for name, expected in source["protected_sha256"].items():
        path = Path(name)
        if is_live(path):
            continue
        require(not (path.parent == SAT and (path.name.startswith("fold-") or path.name in
                    {"alarms.csv", "event_matches.csv", "ELIGIBILITY_BEFORE_REPLAY.json"})),
                "Parent alarm content cannot be opened before the catalogue seal")
        require(not path.is_relative_to(DATA) or path in (DATA / "assets.json", DATA / "splits.yaml"),
                f"Unexpected protected data path: {path.name}")
        require(sha(path) == expected, f"Protected parent file differs: {path.name}")
        pins[path] = expected
    return entries, digest(blob), parent, source["native_metadata"], protocol["environment"]


def kernels(pins, ref, env):
    for relative, expected in ref["source_pins_v2"].items():
        require(sha(P / relative) == expected, f"v2 source differs: {relative}")
        pins[P / relative] = expected
    require(Path(sys.executable) == P / ".venv/bin/python" and sys.dont_write_bytecode
            and sha(Path(sys.executable)) == env["interpreter_sha256"]
            and sys.version.split()[0] == ref["environment"]["python"]
            and env["packages"] == ref["environment"]["packages"]
            and env["variables"] == ref["environment"]["variables"] == ENV
            and all(importlib.metadata.version(k) == v for k, v in env["packages"].items() if k != "pytest")
            and all(os.environ.get(k) == v for k, v in ENV.items()), "Historical runtime differs")
    sys.path.insert(0, str(P))
    import numpy as np
    import yaml
    from experiments import pca_native_ps as monitor, pca_native_ps_reference as ref_module, pca_native_ps_source as source

    modules = {}
    for name, module in tuple(sys.modules.items()):
        filename = getattr(module, "__file__", None)
        if filename and name.startswith(("experiments.", "jepadrift")):
            path = Path(filename).resolve()
            require(path.is_relative_to(P) and pins.get(path) == sha(path), f"Import not pinned by parent: {name}")
            modules[name] = {"worktree_relative": str(path.relative_to(P)), "sha256": pins[path]}
    cfg = yaml.safe_load((P / "configs/pca_native_ps_v2.yaml").read_text())
    section = cfg["reference"]
    require(cfg["allow_real_input"] is False and
            tuple(section[k] for k in ("mosum_bandwidths", "variance_floor", "surrogates", "block",
                                       "strict_sorted_index", "exclusion_radius", "native_seed"))
            == (list(G), 0.1, 399, 10, 389, 20, 2026120902)
            and cfg["admission"]["horizon"] == H and cfg["admission"]["min_events"] == 6, "v2 parameters differ")
    return np, monitor, ref_module, source, cfg, modules


def freeze(ref, pins, go_sha, manifest_sha, env, modules, cfg, st):
    worktree = {"P_HEAD": git(P, "rev-parse", "HEAD").decode().strip(),
                "main_HEAD": git(MAIN, "rev-parse", "HEAD").decode().strip(),
                "P_status_sha256": digest(git(P, "status", "--porcelain=v1", "-b")),
                "main_status_sha256": digest(git(MAIN, "status", "--porcelain=v1", "-b"))}
    st["worktree"] = worktree
    emit(OUT / "SOURCE_PINS.json", {
        "pinned_reference": ref, "runtime_modules": modules, "parent_manifest_sha256": manifest_sha,
        "worktrees": worktree, "protected_sha256": {str(path): pin for path, pin in pins.items()},
        "archive_policy": "Verify source and normalized export separately. Open fold partitions after catalogue seal.",
    })
    write(OUT / "COMMAND.txt", (shlex.join(COMMAND) + "\n").encode())
    design = {
        "kind": SCIENCE, "canonicalization": "UTF-8, sorted keys, compact separators, no NaN, no final newline in hash input",
        "source_pins_sha256": sha(OUT / "SOURCE_PINS.json"), "effective_go_sha256": go_sha,
        "adapter_sha256": sha(Path(__file__)), "command_sha256": sha(OUT / "COMMAND.txt"),
        "parent_commit": ref["parent_commit"], "parent_exploratory_id": ref["parent_exploratory_id"],
        "parent_realization_id": ref["parent_realization_id"], "environment": env,
        "geometry": {"native_span": [START, STOP], "calendar_prefix": [0, STOP],
                     "REF": [START, REF_STOP], "CATALOGUE": [CAT_START, STOP], "axes": [1, 21],
                     "epochs": EDGES, "first_excluded_date": "2020-01-01"},
        "reference_v2": cfg["reference"], "seed": ref["seed"], "admission": cfg["admission"],
        "capacity": "Maximum-cardinality matching of eligible H60 windows to intersecting epochs. "
                    "One alarm per epoch, independent of alarm observations.",
        "date_match": "MOSUM strict >; parent first crossing >=; matching only first recorded alarms within [u,u+60).",
        "budget": {**st["reservation"], "P_ceiling_usec": CAP, "P_finalization_reserve_usec": FINAL,
                   "P_unmetered_preparation_provision_usec": PREP_RESERVE, "compute_cutoff_usec": COMPUTE_CUTOFF,
                   "prior_pre_read_scope_measured_usec": FIRST_PREFLIGHT_CPU,
                   "tree_cpu": "Dedicated cgroup v2 usage_usec, one CPU affinity, conservative process hard limit",
                   "watchdog_wall_s": 148, "external_wall_s": 170},
        "scope": "One v2 run on native data. Sign surrogates only for thresholds. No monitor fit/calibration/replay.",
        "freeze_context": "Prospective for this calculation after historical PS_EW and stress observations.",
    }
    identity = digest(canon(design))
    emit(OUT / "PROTOCOL.json", {**design, "native_mosum_design_id": identity})
    emit(OUT / "AUTHORIZATION.json", {"request_id": REQUEST, "route": "DR", "effective_go_sha256": go_sha,
                                      "native_mosum_design_id": identity, "local_sealed_utc": utc(),
                                      "counts": st["counting"], "budget": design["budget"]})
    shell = {name: sha(OUT / name) for name in
             ("PROTOCOL.json", "SOURCE_PINS.json", "AUTHORIZATION.json", "COMMAND.txt", "native_mosum.py")}
    emit(OUT / "PRE_READ_SEAL.json", {"local_utc": utc(), "sha256": shell, "order": "before any native reader"})
    require(all(sha(OUT / name) == pin for name, pin in shell.items()), "Pre-read seal changed")
    trace("PROTOCOL_SEALED", design_id=identity, seal_sha256=sha(OUT / "PRE_READ_SEAL.json"))
    return identity


def read_native(np, source, ref, meta, st):
    att = load(ATTEST)
    require((att["scope"], att["protocol"]) == ("HASH_ONLY_PRE2020", "32-native-hash-only-v1")
            and att["header_sha256"] == ref["panel_header_sha256"] == meta["panel_header_sha256"]
            and att["calendar_prefix_sha256"] == meta["calendar_header_and_prefix_sha256"]
            and meta["calendar_header_sha256"] == ref["calendar_header_sha256"]
            and meta["calendar_prefix_sha256"] == ref["calendar_prefix_sha256"]
            and meta["metadata_sha256"] == ref["asset_metadata_sha256"], "Historic bounded-read attestation differs")
    assets = load(DATA / "assets.json")
    require(len(assets) == len(set(assets)) == WIDTH and all(isinstance(asset, str) and asset for asset in assets)
            and digest(json.dumps(assets, separators=(",", ":"), ensure_ascii=True).encode()) ==
            ref["assets_canonical_order_sha256"], "Canonical D3 asset order differs")
    st["reader_started"] = True
    trace("NATIVE_READ_STARTED", span=[START, STOP])
    dates, date_info = source.read_calendar_prefix(DATA / "dates.npy", DATA, total_rows=TOTAL, cutoff=STOP,
                                                   header_sha256=ref["calendar_header_sha256"],
                                                   prefix_sha256=ref["calendar_prefix_sha256"], last_date="2019-12-31")
    require(list(date_info["identity"]) == ref["historical_calendar_identity"] == meta["calendar_identity"]
            and date_info["reads"] == ((0, 128), (128, 40_248)), "Calendar identity or range differs")
    blocks, panel_info = source.read_panel(DATA / "ret_wide.npy", DATA, shape=(TOTAL, WIDTH), cutoff=STOP,
                                          spans=((START, STOP),), header_sha256=ref["panel_header_sha256"])
    expected = ((0, 128),) + tuple((128 + 8 * (column * TOTAL + START), 30_200) for column in range(WIDTH))
    span_sha = panel_info["span_sha256"][(START, STOP)]
    emit(LOCAL / "SOURCE_READS.json", {
        "panel_span": [START, STOP], "panel_reads": panel_info["reads"], "panel_value_bytes": 7_217_800,
        "panel_identity": panel_info["identity"], "panel_header_sha256": panel_info["header_sha256"],
        "panel_span_sha256": span_sha, "calendar_reads": date_info,
        "last_date": str(dates[-1]), "asset_order_sha256": ref["assets_canonical_order_sha256"],
        "trace_method": "Attestations from the bounded positioned readers; no exhaustive syscall trace",
    })
    require(panel_info["reads"] == expected and list(panel_info["identity"]) ==
            ref["historical_panel_identity"] == meta["panel_identity"]
            and span_sha == ref["parent_panel_span_sha256"] and dates.shape == (STOP,)
            and str(dates[CAT_START]) == "2010-02-03" and str(dates[-1]) == "2019-12-31",
            "Native value span, file identity, or calendar differs")
    panel, = blocks
    require(panel.shape == (STOP - START, WIDTH) and np.isfinite(panel).all(), "Bounded panel shape or finitude differs")
    panel.flags.writeable = False
    return panel, dates


def save_array(np, name, array):
    buffer = io.BytesIO()
    np.save(buffer, array, allow_pickle=False)
    write(LOCAL / name, buffer.getvalue())


def catalogue(np, monitor, ref_module, cfg, panel, dates, ref, st):
    basis = monitor.fit_pca(panel[:REF_STOP - START])
    basis_sha = digest(b"".join(arr.tobytes() for arr in (basis.mean, basis.lam, basis.weights)))
    require(basis_sha == ref["ref_basis_sha256"], f"REF FIT basis digest differs: {basis_sha}")
    segment = dates[CAT_START:STOP]
    z = monitor.project_pca(panel[CAT_START - START:], basis, axes=(1, 21))
    require(z.shape == (T, 20) and segment.shape == (T,), "Catalogue projection geometry differs")
    projection_sha = digest(z.tobytes())
    z.flags.writeable = False
    spawn = ref["seed"]
    require(spawn == {"entropy": 2026120902, "spawn_key": [1, 2495, 0]}, "Historical seed differs")
    seed = np.random.SeedSequence(spawn["entropy"], spawn_key=tuple(spawn["spawn_key"]))
    st["dater_calls"] = 1
    trace("DATER_CALLED", seed=spawn, rows=T)
    try:
        result = ref_module.date_mean_mosum(z, segment, cfg["reference"], seed)
        scores = ref_module.mosum_statistics(z, G, 0.1)
        maxima, bounds = result["maxima"], result["bounds"]
        if (maxima.shape != (399, 2) or not np.isfinite(maxima).all() or bounds.shape != (2,)
                or not np.isfinite(bounds).all() or not (bounds > 0).all()):
            raise ValueError("Invalid maxima or bounds")
        for i, width in enumerate(G):
            inside = np.arange(T)
            support = (inside >= width) & (inside <= T - width)
            if not np.isfinite(scores[i, support]).all() or not np.isnan(scores[i, ~support]).all():
                raise ValueError(f"Invalid observed score support for bandwidth {width}")
    except (ValueError, FloatingPointError, OverflowError) as exc:
        raise ArithmeticError(f"MODEL_DEGENERATE: {exc}") from exc
    require(digest(z.tobytes()) == projection_sha
            and scores.shape == (len(G), T, 2) and result["rank"] == 389
            and np.array_equal(np.sort(maxima, axis=0)[389], bounds), "Observed trajectory or rank parity differs")
    crossing = scores > bounds
    audited = ref_module.select_mosum_events(scores, G, bounds, 20)
    keys = ("index", "bandwidth", "statistic", "score", "threshold", "severity")
    expected = [{key: row[key] for key in keys} for row in result["events"]]
    require(audited == expected, "Deterministic re-selection differs from dater output")
    event_rows, axes_rows = [], []
    for row in result["events"]:
        u, width = row["index"], row["bandwidth"]
        require(width <= u <= T - width and row["support"] == (u - width, u + width)
                and row["date"] == segment[u] and row["as_of"] == dates[-1], "Dater index/date support differs")
        absolute = CAT_START + u
        event_rows.append({**{key: row[key] for key in keys if key != "index"}, "index_local": u,
                           "index_abs": absolute, "date": str(row["date"]), "as_of": str(row["as_of"]),
                           "support_abs": [absolute - width, absolute + width], "direction": None})
        left, right = z[u - width:u], z[u:u + width]
        diff = right.mean(axis=0) - left.mean(axis=0)
        variance = (left.var(axis=0, ddof=1) + right.var(axis=0, ddof=1)) / 2
        contrast = np.sqrt(width / 2) * diff / np.sqrt(np.maximum(variance, 0.1))
        squared = np.square(contrast)
        d, s = float(squared.sum()), float(squared.max())
        scores_at_u = scores[G.index(width), u]
        agrees = bool(np.allclose([d, s], scores_at_u, rtol=1e-10, atol=1e-10))
        for rank, axis in enumerate(np.argsort(-squared, kind="stable"), 1):
            axes_rows.append(dict(index_abs=absolute, bandwidth=width, statistic=row["statistic"],
                                  axis_python=int(axis + 1), rank=rank, mean_difference=float(diff[axis]),
                                  sample_variance=float(variance[axis]), signed_contrast=float(contrast[axis]),
                                  square=float(squared[axis]), reconstructed_D=d, reconstructed_S=s,
                                  D=float(scores_at_u[0]), S=float(scores_at_u[1]),
                                  diagnostic_status="VALID" if agrees else "SUM_MAX_DIVERGENCE"))
    require(all(b["index_abs"] - a["index_abs"] > 20 for a, b in zip(event_rows, event_rows[1:])),
            "Retained onsets violate the exclusion radius")
    detail = [{"bandwidth": width, "statistic": stat, "tested": T - 2 * width + 1,
               "crossings": int(crossing[gi, :, si].sum()),
               "retained": sum((row["bandwidth"], row["statistic"]) == (width, stat) for row in event_rows)}
              for gi, width in enumerate(G) for si, stat in enumerate(("D", "S"))]
    cross_count, distinct = int(crossing.sum()), int(crossing.any(axis=(0, 2)).sum())
    require(sum(row["crossings"] for row in detail) == cross_count and len(event_rows) <= distinct <= cross_count,
            "Candidate counts inconsistent")
    thresholds = {"rank_zero_based": 389, "surrogates": 399, "statistics_order": ["D", "S"],
                  "bounds": bounds.tolist(), "bandwidths": G, "block": 10, "variance_floor": 0.1,
                  "exclusion_radius": 20, "seed": spawn, "crossing_rule": "strict_greater_than"}
    save_array(np, "MOSUM_SCORES.npy", scores)
    save_array(np, "SURROGATE_MAXIMA.npy", maxima)
    emit(LOCAL / "THRESHOLDS.json", thresholds)
    table(LOCAL / "AXIS_DIAGNOSTICS.csv", axes_rows,
          ("index_abs", "bandwidth", "statistic", "axis_python", "rank", "mean_difference", "sample_variance",
           "signed_contrast", "square", "reconstructed_D", "reconstructed_S", "D", "S", "diagnostic_status"))
    invalid_axes = len({row["index_abs"] for row in axes_rows if row["diagnostic_status"] != "VALID"})
    cat = {"catalogue": "MOSUM_RES_MEAN", "status": "AVAILABLE", "historical_qualification": "INCONCLUSIVE",
           "scientific_status": SCIENCE, "native_mosum_design_id": st["design_id"], "as_of": str(dates[-1]),
           "REF": [START, REF_STOP], "CATALOGUE": [CAT_START, STOP], "ref_basis_sha256": basis_sha,
           "projection_sha256": projection_sha, "thresholds": thresholds,
           "tested_date_bandwidth_statistic": sum(row["tested"] for row in detail),
           "crossing_date_bandwidth_statistic": cross_count, "distinct_crossing_dates": distinct,
           "n_retained": len(event_rows), "by_bandwidth_and_family": detail, "axis_diagnostic_invalid": invalid_axes,
           "events": event_rows}
    path = LOCAL / "CATALOGUE.json"
    emit(path, cat)
    seal = sha(path)
    write(LOCAL / "CATALOGUE.sha256", f"{seal}  CATALOGUE.json\n".encode())
    st["catalogue_sha256"] = seal
    st["catalogue"] = cat
    trace("CATALOGUE_SEALED", sha256=seal, events=len(event_rows), crossing_dates=distinct)
    return cat


def capacity(admission):
    epochs = tuple(zip(EDGES[:-1], EDGES[1:]))
    eligible = [row["index"] for row in admission["events"] if row["eligible"]]
    graph = {u: [i for i, (start, stop) in enumerate(epochs) if max(u, start) < min(u + H, stop)]
             for u in eligible}
    owners = {}

    def augment(u, seen):
        for epoch in graph[u]:
            if epoch in seen:
                continue
            seen.add(epoch)
            if epoch not in owners or augment(owners[epoch], seen):
                owners[epoch] = u
                return True
        return False

    for onset in eligible:
        augment(onset, set())
    n, cap = len(eligible), len(owners)
    legacy = admission["max_matches"]
    require(n == admission["n"] and len(set(owners.values())) == cap and all(
        epoch in graph[u] for epoch, u in owners.items()) and cap <= legacy == min(n, len(epochs)),
        "Capacity witness or bound is incompatible with admission")
    return {"n": n, "M_cap": cap, "max_matches_legacy_upper": legacy, "cap_over_n": cap / n if n else None,
            "n_epochs_concerned": len({i for neighbors in graph.values() for i in neighbors}),
            "epoch_index_base": 0, "epochs": epochs, "edges": [{"onset_index": u, "epochs": graph[u]} for u in eligible],
            "witness": [{"epoch": i, "onset_index": u} for i, u in sorted(owners.items())]}


def read_alarms(np, ref, entries, parent, dates, pins, st):
    require(sha(LOCAL / "CATALOGUE.json") == st["catalogue_sha256"]
            and (LOCAL / "CATALOGUE.sha256").read_text() == f"{st['catalogue_sha256']}  CATALOGUE.json\n",
            "Catalogue seal missing before opening parent alarms")
    trace("PARENT_ALARMS_OPEN_STARTED")
    alarms = {key: [] for key in CELLS}
    checks = []
    prefix = ref["parent_path"]
    with ZipFile(ARCHIVE) as archive:
        def artifact(name):
            item = entries[f"satellite/{name}"]
            path = SAT / name
            data = path.read_bytes()
            require(digest(data) == item["sha256_source"]
                    and digest(archive.read(prefix + item["exported"])) == item["sha256_exported"],
                    f"Published parent artifact differs: {name}")
            pins[path] = item["sha256_source"]
            return data

        old = json.loads(artifact("ELIGIBILITY_BEFORE_REPLAY.json"))
        csv_alarms = list(csv.DictReader(io.StringIO(artifact("alarms.csv").decode())))
        by_row = {(int(row["fold"]), row["cell"], row["policy"]): row for row in csv_alarms}
        require(len(csv_alarms) == len(by_row) == 80, "Published alarm summary coverage differs")
        for i, (start, stop) in enumerate(zip(EDGES[:-1], EDGES[1:])):
            name = f"fold-{i:02}.json"
            body, sidecar = artifact(name), artifact(name + ".sha256")
            require(digest(sidecar) == parent["fold_seals"][name + ".sha256"]
                    and sidecar == f"{digest(body)}  {name}\n".encode(), f"Parent fold {i} sidecar differs")
            fold = json.loads(body)
            frozen = {"basis_sha256": fold["basis_sha256"], "thresholds": fold["thresholds"]}
            require(fold["fold"] == i and fold["exploratory_id"] == ref["parent_exploratory_id"]
                    and fold["spans"]["eval"]["rows"] == [start, stop]
                    and fold["spans"]["eval"]["first_date"] == str(dates[start])
                    and fold["spans"]["eval"]["last_date"] == str(dates[stop - 1])
                    and digest(json.dumps(frozen, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                                          allow_nan=False).encode() + b"\n") == fold["frozen_sha256"],
                    f"Parent fold {i} identity differs")
            thresholds = {(row["cell"], row["policy"]): row["rank"] for row in fold["thresholds"]}
            keys = {(row["cell"], row["policy"]) for row in fold["cells"]}
            require(keys == set(CELLS) | {SPY} == set(thresholds) and
                    len(fold["cells"]) == len(fold["thresholds"]) == 8, f"Parent cells differ on fold {i}")
            for row in fold["cells"]:
                key = row["cell"], row["policy"]
                rank = thresholds[key]
                saved = by_row[i, *key]
                require(row["epoch"] == [start, stop] and saved["status"] == row["status"]
                        and (int(saved["epoch_start"]), int(saved["epoch_stop"])) == (start, stop),
                        f"Parent row epoch differs on fold {i} {key}")
                h, first = None, None
                if key == SPY:
                    require(rank is None and row["status"] == "UNAVAILABLE" and row["shadow"] == [],
                            f"SPY unexpectedly available on fold {i}")
                else:
                    h = rank["h"]
                    scores = np.asarray(row["shadow"])
                    require(row["status"] == "BOUND" and scores.shape == (stop - start,)
                            and np.isfinite(scores).all() and (rank["n"], rank["r"]) == (151, 6)
                            and h == np.nextafter(rank["b"], np.inf), f"Invalid parent threshold/score fold {i} {key}")
                    crossings = np.flatnonzero(scores >= h)
                    first = start + int(crossings[0]) if len(crossings) else None
                    alarms[key].append({"epoch": (start, stop), "first_alarm": first, "status": "BOUND",
                                        "h": h, "shadow": scores})
                require(first == row["first_alarm"] and saved["first_alarm"] == ("NA" if first is None else str(first)),
                        f"First >= h disagrees on fold {i} {key}")
                checks.append(dict(fold=i, cell=key[0], policy=key[1], status=row["status"], epoch_start=start,
                                   epoch_stop=stop, h=h, archived_first=row["first_alarm"], recomputed_first=first,
                                   first_date=str(dates[first]) if first is not None else None, concordant=True,
                                   partition_source_sha256=digest(body)))
    require(old["catalogue"] == "PS_EW" and old["n"] == 2 and old["epochs"] == list(EDGES)
            and all(len(rows) == 10 for rows in alarms.values()), "Parent PS_EW or alarm coverage differs")
    require(capacity(old)["M_cap"] == 1, "Parent PS_EW structural capacity differs")
    table(LOCAL / "FIRST_ALARMS_CHECK.csv", checks)
    return alarms, old


def count_rows(cat, admit, caps):
    rows = []

    def count(metric, value, **fields):
        rows.append({"metric": metric, "value": value, **fields})

    count("tested_date_bandwidth_statistic", cat["tested_date_bandwidth_statistic"])
    count("strict_crossings_date_bandwidth_statistic", cat["crossing_date_bandwidth_statistic"])
    count("distinct_crossing_dates", cat["distinct_crossing_dates"])
    count("n_retained", cat["n_retained"])
    count("status_historical_synthetic", "INCONCLUSIVE")
    for row in cat["by_bandwidth_and_family"]:
        for key in ("tested", "crossings", "retained"):
            count(key, row[key], bandwidth=row["bandwidth"], statistic=row["statistic"])
    if admit is not None:
        count("n_eligible", admit["n"])
        count("n_crossing_eligible", admit["n_crossing"])
        count("reference_status", admit["status"])
        count("n_excluded", cat["n_retained"] - admit["n"])
        excludes = Counter(row["exclusion"] for row in admit["events"])
        for reason in ("OUTSIDE_EXPOSURE", "TRUNCATED", "NEARBY_ONSET"):
            count("n_excluded_by_reason", excludes[reason], reason=reason)
        for i, (start, stop) in enumerate(zip(EDGES[:-1], EDGES[1:])):
            cohort = [row for row in admit["events"] if start <= row["index"] < stop]
            count("n_retained_by_epoch", len(cohort), epoch=i)
            count("n_eligible_by_epoch", sum(row["eligible"] for row in cohort), epoch=i)
    else:
        for key in ("n_eligible", "n_crossing_eligible", "n_excluded"):
            count(key, None)
        count("reference_status", "NOT_COMPUTED")
    if caps is not None:
        for label, detail in caps.items():
            for key in ("n", "M_cap", "max_matches_legacy_upper", "cap_over_n", "n_epochs_concerned"):
                count(key, detail[key], catalogue=label)
    else:
        count("M_cap", None)
    return rows


def comparisons(monitor, cfg, admit, alarms, caps, st):
    limit = caps["MOSUM_RES_MEAN"]
    fields = ("n", "matched", "coverage", "mean_lag", "mean_loss60", "n_pretriggered", "n_crossing",
              "n_unassociated_alarms", "exposure_days", "unassociated_per_250_days")
    match_rows, summary, matches = [], [], {}
    for cell, policy in CELLS:
        rows = alarms[cell, policy]
        result = monitor.match_alarms(admit, rows, cfg)
        first_count = sum(row["first_alarm"] is not None for row in rows)
        require(result["matched"] <= limit["M_cap"] <= min(result["n"], 10)
                and result["exposure_days"] == T and result["max_matches"] == limit["max_matches_legacy_upper"]
                and first_count - result["matched"] == result["n_unassociated_alarms"],
                f"Matching metrics or capacity inconsistent for {cell} {policy}")
        data = {field: result[field] for field in fields}
        summary.append({"cell": cell, "policy": policy, "availability": "AVAILABLE",
                        "catalogue": admit["catalogue"], "reference_status": admit["status"], **data,
                        "n_first_alarms": first_count, "M_cap": limit["M_cap"], "cap_over_n": limit["cap_over_n"],
                        "max_matches_legacy_upper": limit["max_matches_legacy_upper"],
                        "matched_over_M_cap": result["matched"] / limit["M_cap"] if limit["M_cap"] else None})
        for row in result["events"]:
            match_rows.append({"cell": cell, "policy": policy, "index_abs": row["index"],
                               "epoch_start": row["epoch"][0] if row["epoch"] else None,
                               "epoch_stop": row["epoch"][1] if row["epoch"] else None,
                               **{k: row[k] for k in ("exclusion", "eligible", "crossing_epoch", "alarm_index",
                                                     "lag", "loss60", "pretriggered")}})
        matches[cell, policy] = result["events"]
    summary.append({"cell": "SPY", "policy": "FIXED", "availability": "UNAVAILABLE",
                    "catalogue": admit["catalogue"], "reference_status": "UNAVAILABLE"})
    table(LOCAL / "EVENT_MATCHES.csv", match_rows,
          ("cell", "policy", "index_abs", "epoch_start", "epoch_stop", "exclusion", "eligible",
           "crossing_epoch", "alarm_index", "lag", "loss60", "pretriggered"))
    table(OUT / "COMPARISON.csv", summary)
    st["comparison"] = summary
    trace("COMPARISON_COMPLETE", available_cells=7, admission=admit["status"], M_cap=limit["M_cap"])
    return matches


def shadow_diagnostic(np, alarms, matches):
    rows = []
    for key, events in matches.items():
        consumed = {row["alarm_index"]: row["index"] for row in events if row["alarm_index"] is not None}
        for event in events:
            if not event["eligible"]:
                continue
            onset = event["index"]
            crossing_epochs, causes = [], []
            for i, epoch in enumerate(alarms[key]):
                a, b = epoch["epoch"]
                lo, hi = max(a, onset), min(b, onset + H)
                if lo >= hi or not np.any(epoch["shadow"][lo - a:hi - a] >= epoch["h"]):
                    continue
                crossing_epochs.append(i)
                first = epoch["first_alarm"]
                require(first is not None and first < hi, "Shadow crossing is incompatible with first alarm")
                if first < lo:
                    causes.append("FIRST_BEFORE_WINDOW")
                elif consumed.get(first, onset) < onset:
                    causes.append("FIRST_ALREADY_USED")
                else:
                    require(event["alarm_index"] is not None, "Unmatched event has an unconsumed first alarm")
            label = ("MATCHED" if event["alarm_index"] is not None else
                     "SHADOW_ONLY_FIRST_UNAVAILABLE" if crossing_epochs else "NO_SHADOW_CROSSING")
            require(label != "MATCHED" or crossing_epochs, "Matched alarm lacks a recorded crossing")
            rows.append(dict(cell=key[0], policy=key[1], index_abs=onset, classification=label,
                             shadow_epochs=",".join(map(str, crossing_epochs)),
                             shadow_first_unavailable_causes=",".join(causes), alarm_index=event["alarm_index"]))
    table(LOCAL / "SHADOW_DIAGNOSTIC.csv", rows,
          ("cell", "policy", "index_abs", "classification", "shadow_epochs",
           "shadow_first_unavailable_causes", "alarm_index"))
    return dict(Counter(row["classification"] for row in rows))


def verify_admission(monitor, cfg, cat):
    events = [{"index": row["index_abs"], "direction": None} for row in cat["events"]]
    admit = monitor.eligible_events({"catalogue": "MOSUM_RES_MEAN", "status": "AVAILABLE", "events": events}, EDGES, cfg)
    require(len(admit["events"]) == cat["n_retained"]
            and admit["status"] in {"REFERENCE_ZERO", "REFERENCE_SMALL", "REFERENCE_ADMITTED_DESCRIPTIVE"},
            "Unavailable or incomplete MOSUM admission")
    for i, row in enumerate(admit["events"]):
        u = row["index"]
        next_onset = events[i + 1]["index"] if i + 1 < len(events) else None
        reason = ("TRUNCATED" if u + H > STOP else "NEARBY_ONSET" if next_onset is not None and next_onset < u + H else None)
        require(u == events[i]["index"] and row["exclusion"] == reason
                and row["eligible"] == (reason is None)
                and row["crossing_epoch"] == any(u < edge < u + H for edge in EDGES[1:-1]),
                f"Admission does not follow complete-catalogue H60 at index {u}")
    emit(LOCAL / "ELIGIBILITY.json", admit)
    return admit


def run(st, group):
    pins = st["pins"] = bundle()
    ref = load(MANDATE / "REFERENCE_PINS.json")
    go_sha = administration(pins, ref, st)
    entries, manifest_sha, parent, meta, env = parent_metadata(pins, ref)
    np, monitor, ref_module, source, cfg, modules = kernels(pins, ref, env)
    st["design_id"] = freeze(ref, pins, go_sha, manifest_sha, env, modules, cfg, st)
    arm(group, COMPUTE_CUTOFF, 135)
    panel, dates = read_native(np, source, ref, meta, st)
    cat = catalogue(np, monitor, ref_module, cfg, panel, dates, ref, st)
    st["admission"] = admit = verify_admission(monitor, cfg, cat)
    st["caps"] = {"MOSUM_RES_MEAN": capacity(admit)}
    alarms, old = read_alarms(np, ref, entries, parent, dates, pins, st)
    st["caps"]["PS_EW_PARENT"] = capacity(old)
    emit(LOCAL / "CAPACITY.json", st["caps"])
    matches = comparisons(monitor, cfg, admit, alarms, st["caps"], st)
    if FIRST_PREFLIGHT_CPU + cpu(group) + PREP_RESERVE + 1_000_000 < COMPUTE_CUTOFF:
        try:
            st["shadow"] = {"status": "COMPLETE", "counts": shadow_diagnostic(np, alarms, matches)}
        except Cutoff:
            st["shadow"] = {"status": "NOT_RUN", "reason": "Watchdog expired before diagnostic completed"}
    else:
        st["shadow"] = {"status": "NOT_RUN", "reason": "Insufficient CPU margin after comparison"}
    emit(OUT / "SHADOW_STATUS.json", st["shadow"])


def report(st, status, detail):
    cat, admit, caps = st["catalogue"], st["admission"], st["caps"]
    text = [status, "", SCIENCE, "", detail, "",
            "Données réelles non modifiées pour les scores observés. Surrogates de signes seulement pour les seuils "
            "du dateur. Aucun nouveau moniteur.", "",
            "The bounded source was D3-239, a survivorship-biased panel of 239 current constituents. "
            "The dater uses a single FIT on 750 sessions and evaluates 2,495 sessions from 2010-02-03 to 2019-12-31. "
            "Rows between REF and CATALOGUE serve only to attest the span. "
            "The native catalogue is retrospective, conditional on this residual subspace and end-of-sample data. "
            "Synthetic qualification remains INCONCLUSIVE. Neither an association nor its absence establishes a "
            "true change in mean. Unassociated alarm frequency is descriptive. No native FPR, causal comparison, "
            "supervised concept drift, or p-value is inferred.", ""]
    if not st["reader_started"]:
        text.extend(["Native readers did not run.", ""])
    if cat is not None:
        text.extend([f"{cat['tested_date_bandwidth_statistic']} tested date-bandwidth-statistic boundaries, "
                     f"{cat['crossing_date_bandwidth_statistic']} strict crossings, "
                     f"{cat['distinct_crossing_dates']} distinct crossing dates, and {cat['n_retained']} selected onsets.", ""])
    if admit is not None:
        text.extend([f"{admit['status']} with {admit['n']} H60-eligible onsets and "
                     f"{admit['n_crossing']} eligible windows crossing an epoch boundary. "
                     f"Structural capacity {caps['MOSUM_RES_MEAN']['M_cap'] if caps else 'NA'}.", ""])
    if st["comparison"]:
        text.extend(["| Cell | Policy | Matched | First alarms | Mean H60 loss |",
                     "|---|---|---:|---:|---:|"])
        for row in st["comparison"]:
            loss = row.get("mean_loss60")
            text.append(f"| {row['cell']} | {row['policy']} | {row.get('matched', 'NA')} | "
                        f"{row.get('n_first_alarms', 'NA')} | {'NA' if loss is None else format(loss, '.8g')} |")
        text.extend(["", "The parent PS_EW has two eligible onsets and structural capacity one. "
                     "The MOSUM catalogue and its capacity are reported separately. SPY remains UNAVAILABLE.", ""])
    text.append(f"Shadow diagnostic status {st['shadow']['status']}.")
    write(OUT / "RESULTS.md", ("\n".join(text) + "\n").encode())


def inventory(root, files):
    return {str(path.relative_to(root)): {"sha256": sha(path), "bytes": path.stat().st_size} for path in sorted(files)}


def main():
    require({path.name for path in OUT.iterdir()} == {"native_mosum.py"}, "Production already contains a receipt or attempt")
    os.umask(0o077)
    LOCAL.mkdir(mode=0o700)
    st = dict(pins={}, design_id=None, catalogue=None, catalogue_sha256=None, reader_started=False, dater_calls=0,
              admission=None, caps=None, comparison=None, shadow={"status": "NOT_RUN", "reason": "Phase not reached"},
              reservation=None, counting=None, jepa_units_before=None, official_pending=None, worktree=None)
    group, held, final_jobs, changes = None, False, None, None
    status, detail = "COMPLETE", "Catalogue and all seven descriptive comparisons sealed."
    try:
        group = scope()
        acquire()
        held = True
        trace("FD9_ACQUIRED", inode=8211343, scope=UNIT)
        run(st, group)
    except Exception as exc:
        status = ("PARTIAL_DOCUMENTARY" if st["catalogue"] is not None and not st["comparison"] else
                  "BLOCKED" if not st["dater_calls"] else "FAILED")
        detail = f"{type(exc).__name__}: {exc}"
        write(LOCAL / "FAILURE_TRACE.txt", traceback.format_exc().encode())
        if st["shadow"]["status"] == "NOT_RUN":
            st["shadow"]["reason"] = detail
    try:
        if group is not None:
            arm(group, CAP - DRAIN_GAP, 15)
        if st["catalogue"] is not None:
            table(OUT / "CATALOGUE_COUNTS.csv", count_rows(st["catalogue"], st["admission"], st["caps"]))
            if st["caps"] is not None and not (LOCAL / "CAPACITY.json").exists():
                emit(LOCAL / "CAPACITY.json", st["caps"])
        if not (OUT / "SHADOW_STATUS.json").exists():
            emit(OUT / "SHADOW_STATUS.json", st["shadow"])
        changes = [str(path) for path, digest in st["pins"].items() if not path.is_file() or sha(path) != digest]
        if st["reader_started"] and (LOCAL / "SOURCE_READS.json").exists():
            read = load(LOCAL / "SOURCE_READS.json")
            for name, expected in (("ret_wide.npy", read["panel_identity"]),
                                   ("dates.npy", read["calendar_reads"]["identity"])):
                info = (DATA / name).stat()
                if [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_nlink] != expected:
                    changes.append(name)
        final_jobs = jobs() if held else None
        if changes:
            status, detail = "FAILED", "Protected source files differ at closure."
        if final_jobs is not None and set(final_jobs) - {UNIT}:
            status, detail = "FAILED", "A competing JEPA unit appeared before closure."
        report(st, status, detail)
        trace("TERMINAL_RESULTS_RENDERED", status=status, cpu_scope_usec=cpu(group) if group is not None else None)
        local_index = inventory(LOCAL, [path for path in LOCAL.iterdir() if not path.name.endswith(".tmp")])
        emit(LOCAL / "MANIFEST.json", local_index)
        sealed = inventory(OUT, [path for path in OUT.rglob("*") if path.is_file() and not path.name.endswith(".tmp")])
        realization = digest(canon({"native_mosum_design_id": st["design_id"], "artifacts": sealed})) if st["design_id"] else None
    finally:
        if held:
            os.close(9)
    current_scope = cpu(group) if group is not None else None
    measured = FIRST_PREFLIGHT_CPU + current_scope if current_scope is not None else None
    spent_ceiling = measured + PREP_RESERVE if measured is not None else None
    rc = 0 if status == "COMPLETE" else 74
    receipt = {
        "request_id": REQUEST, "status": status, "scientific_status": SCIENCE, "exit_code": rc, "detail": detail,
        "native_mosum_design_id": st["design_id"], "realization_id": realization,
        "catalogue_sha256": st["catalogue_sha256"], "reader_started": st["reader_started"], "dater_calls": st["dater_calls"],
        "catalogue_retained": st["catalogue"]["n_retained"] if st["catalogue"] is not None else None,
        "admission_status": st["admission"]["status"] if st["admission"] is not None else None,
        "eligible": st["admission"]["n"] if st["admission"] is not None else None,
        "capacity": st["caps"]["MOSUM_RES_MEAN"]["M_cap"] if st["caps"] else None,
        "usable_comparisons": 7 if st["comparison"] else 0,
        "shadow_diagnostic": st["shadow"], "protected_count": len(st["pins"]), "protected_changes": changes,
        "cpu": {"tree_measured_usec": measured, "ceiling_usec": CAP, "finalization_reserve_usec": FINAL,
                "production_scope_measured_usec": current_scope, "prior_pre_read_scope_measured_usec": FIRST_PREFLIGHT_CPU,
                "P_unmetered_preparation_provision_usec": PREP_RESERVE,
                "remaining_P_after_measurement_and_provision_usec": CAP - spent_ceiling if spent_ceiling is not None else None,
                "meter": "Sum of both scope cpu.stat usage_usec readings through FD9 close, before each receipt and outer SHA256SUMS",
                "reservation": st["reservation"]},
        "counting": st["counting"], "official_pending_jobs": st["official_pending"],
        "jepa_units_on_admission": st["jepa_units_before"], "jepa_units_before_fd9_release": final_jobs,
        "fd9_acquired": held, "fd9_released": held and not Path("/proc/self/fd/9").exists(),
        "missing_artifacts": sorted(set((
            "PROTOCOL.json", "SOURCE_PINS.json", "AUTHORIZATION.json", "COMMAND.txt", "CATALOGUE_COUNTS.csv",
            "COMPARISON.csv", "LOCAL/SOURCE_READS.json", "LOCAL/MOSUM_SCORES.npy", "LOCAL/SURROGATE_MAXIMA.npy",
            "LOCAL/THRESHOLDS.json", "LOCAL/CATALOGUE.json", "LOCAL/CATALOGUE.sha256", "LOCAL/AXIS_DIAGNOSTICS.csv",
            "LOCAL/ELIGIBILITY.json", "LOCAL/CAPACITY.json", "LOCAL/FIRST_ALARMS_CHECK.csv", "LOCAL/EVENT_MATCHES.csv",
            "LOCAL/SHADOW_DIAGNOSTIC.csv")) - sealed.keys()),
        "artifacts": sealed, "new_jobs_outside_this_scope": 0, "models_called": 0, "M02_dispatched": False,
        "outside_subscription_usd": 0,
    }
    emit(OUT / "RUN_RECEIPT.json", receipt)
    sealed.update(inventory(OUT, [OUT / "RUN_RECEIPT.json"]))
    write(OUT / "SHA256SUMS.txt", "".join(f"{row['sha256']}  {name}\n" for name, row in sorted(sealed.items())).encode())
    print(canon({k: receipt[k] for k in ("request_id", "status", "detail", "native_mosum_design_id",
                                         "catalogue_retained", "eligible", "capacity", "cpu", "fd9_released")}).decode(),
          flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
