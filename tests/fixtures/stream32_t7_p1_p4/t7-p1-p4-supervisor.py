import argparse
import fcntl
import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path, PurePosixPath


LEDGER_KEYS = {"binding", "budget_usec", "spent_usec", "pending", "receipts"}
OBSERVATION_KEYS = {"drained", "cpu_usec", "memory_peak", "memory_events", "outcome"}
RECEIPT_KEYS = {
    "binding", "token", "outcome", "drained", "cpu_measured_usec", "cpu_debited_usec", "credit_remaining_usec",
    "memory_peak", "memory_events", "inventory", "reconciliation_required",
}
FORCED_OUTCOMES = {"KILLED", "PUBLISHED_WITHOUT_FINAL"}
OUTCOMES = {"COMPLETE", "CAL_COMPLETE", "STOPPED"} | FORCED_OUTCOMES


def _canonical(payload: dict) -> bytes:
    return (json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_json(path: Path, payload: dict) -> None:
    data = _canonical(payload)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        _sync_directory(path.parent)
    finally:
        temp.unlink(missing_ok=True)


def _hex(value, size: int) -> bool:
    return isinstance(value, str) and re.fullmatch(rf"[0-9a-f]{{{size}}}", value) is not None


def _amount(value, minimum: int = 0) -> bool:
    return type(value) is int and value >= minimum


def _keys(value, expected: set) -> bool:
    return isinstance(value, dict) and value.keys() == expected


def _read_record(path: Path, fields: set) -> tuple[dict, bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or invalid record: {path}")
    data = path.read_bytes()
    record = json.loads(data)
    if not _keys(record, fields) or _canonical(record) != data:
        raise ValueError(f"invalid canonical record: {path}")
    return record, data


def _measurement(values: dict, cpu_key: str) -> tuple:
    cpu, peak, events, outcome = (values[key] for key in (cpu_key, "memory_peak", "memory_events", "outcome"))
    if not (values["drained"] is True and isinstance(outcome, str) and outcome in OUTCOMES
            and (cpu is None or _amount(cpu)) and (peak is None or _amount(peak))
            and (events is None or isinstance(events, dict) and all(
                isinstance(key, str) and _amount(n) for key, n in events.items()))):
        raise ValueError("invalid terminal observation or cgroup is not drained")
    return cpu, peak, events, outcome


def _read_ledger(state: Path) -> tuple[dict, dict | None]:
    path, directory = state / "ledger.json", state / "receipts"
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError(f"invalid receipt directory: {directory}")
    files = {item.name for item in directory.glob("*.json")}
    if not os.path.lexists(path):
        if files:
            raise ValueError("receipts without a ledger")
        return {}, None
    ledger, _ = _read_record(path, LEDGER_KEYS)
    binding, budget, spent = ledger["binding"], ledger["budget_usec"], ledger["spent_usec"]
    pending, entries = ledger["pending"], ledger["receipts"]
    if not (_hex(binding, 64) and _amount(budget, 1) and _amount(spent) and isinstance(entries, list)):
        raise ValueError("invalid ledger accounting")
    if pending is not None and not (
        _keys(pending, {"token", "reserve_usec"}) and _hex(pending["token"], 32)
        and _amount(pending["reserve_usec"], 1) and pending["reserve_usec"] <= budget - spent
    ):
        raise ValueError("invalid pending reservation")
    names, balance, last = set(), budget, None
    for entry in entries:
        if not (_keys(entry, {"token", "sha256"}) and _hex(entry["token"], 32) and _hex(entry["sha256"], 64)):
            raise ValueError("invalid ledger receipt reference")
        token = entry["token"]
        name = f"{token}.json"
        if name in names:
            raise ValueError(f"duplicate receipt: {name}")
        receipt, data = _read_record(directory / name, RECEIPT_KEYS)
        cpu, _, _, outcome = _measurement(receipt, "cpu_measured_usec")
        debit = receipt["cpu_debited_usec"]
        reconcile = cpu is None or outcome in FORCED_OUTCOMES
        if not (
            hashlib.sha256(data).hexdigest() == entry["sha256"]
            and receipt["binding"] == binding and receipt["token"] == token and isinstance(receipt["inventory"], dict)
            and receipt["reconciliation_required"] is reconcile and _amount(debit, int(reconcile))
            and (cpu is None or (debit >= cpu if reconcile else debit == cpu))
            and type(receipt["credit_remaining_usec"]) is int and receipt["credit_remaining_usec"] == balance - debit
        ):
            raise ValueError(f"receipt does not match accounting: {name}")
        names.add(name)
        balance -= debit
        last = receipt
    if pending is not None:
        pending_name = f"{pending['token']}.json"
        if pending_name in names:
            raise ValueError("pending token has already been debited")
        files.discard(pending_name)
    if files != names or balance != budget - spent:
        raise ValueError("receipt inventory or debits do not match the ledger")
    return ledger, last


def reserve(state: Path, binding: str, budget_usec: int, reserve_usec: int, token: str) -> dict:
    if not (_hex(binding, 64) and _hex(token, 32) and _amount(budget_usec, 1) and _amount(reserve_usec, 1)):
        raise ValueError("invalid binding, token, budget or reservation")
    ledger, _ = _read_ledger(state)
    if not ledger:
        ledger = {"binding": binding, "budget_usec": budget_usec, "spent_usec": 0, "pending": None, "receipts": []}
    if ledger["binding"] != binding or ledger["budget_usec"] != budget_usec:
        raise ValueError("ledger binding or budget mismatch")
    if ledger["pending"] is not None or any(entry["token"] == token for entry in ledger["receipts"]):
        raise ValueError("an invocation is pending or the token has already been used")
    if reserve_usec > budget_usec - ledger["spent_usec"]:
        raise ValueError("reservation exceeds available CPU credit")
    ledger["pending"] = {"token": token, "reserve_usec": reserve_usec}
    atomic_json(state / "ledger.json", ledger)
    return ledger


def settle(state: Path, token: str, observation: dict, inventory: dict) -> dict:
    ledger, _ = _read_ledger(state)
    pending = ledger.get("pending")
    if pending is None or pending["token"] != token:
        raise ValueError("no matching pending reservation")
    if not _keys(observation, OBSERVATION_KEYS) or not isinstance(inventory, dict):
        raise ValueError("invalid observation or inventory")
    cpu, peak, events, outcome = _measurement(observation, "cpu_usec")
    reconcile = cpu is None or outcome in FORCED_OUTCOMES
    debit = max(pending["reserve_usec"], cpu or 0) if reconcile else cpu
    receipt = {
        "binding": ledger["binding"], "token": token, "outcome": outcome, "drained": True,
        "cpu_measured_usec": cpu, "cpu_debited_usec": debit, "credit_remaining_usec": ledger["budget_usec"]
        - ledger["spent_usec"] - debit, "memory_peak": peak, "memory_events": events, "inventory": inventory,
        "reconciliation_required": reconcile,
    }
    data = _canonical(receipt)
    directory = state / "receipts"
    directory.mkdir(exist_ok=True)
    _sync_directory(state)
    path = directory / f"{token}.json"
    if os.path.lexists(path):
        if path.is_symlink() or not path.is_file() or path.read_bytes() != data:
            raise ValueError(f"conflicting receipt: {path}")
        _sync_directory(directory)
    else:
        atomic_json(path, receipt)
    ledger["receipts"].append({"token": token, "sha256": hashlib.sha256(data).hexdigest()})
    ledger["spent_usec"] += debit
    ledger["pending"] = None
    atomic_json(state / "ledger.json", ledger)
    return receipt


def require_resume(state: Path, inventory: dict, approval: dict | None) -> None:
    ledger, receipt = _read_ledger(state)
    if not ledger and approval is None:
        return
    if not ledger or ledger["pending"] is not None or receipt is None:
        raise ValueError("a prior invocation is absent or not settled")
    expected = {
        "token": receipt["token"], "receipt_sha256": ledger["receipts"][-1]["sha256"], "inventory": receipt["inventory"],
        "cpu_debited_usec": receipt["cpu_debited_usec"], "credit_remaining_usec": receipt["credit_remaining_usec"],
        "reconciled": receipt["reconciliation_required"],
    }
    if _canonical(inventory) != _canonical(receipt["inventory"]) or _canonical(approval) != _canonical(expected):
        raise ValueError("current inventory or resume approval does not match the terminal receipt")


_FINAL = "phases/FINAL.json"
_MANIFEST = "manifest.json"
_CAL_PHASES = {"phases/SETUP.json", "phases/DEV.json", "phases/CAL.json"}
_FINAL_FIELDS = {"status", "design_id", "realization_id", "manifest_sha256"}
_ENDING_FIELDS = (OBSERVATION_KEYS - {"outcome"}) | {"returncode", "clean_stop"}
_NOTIFICATIONS = {"MANUAL_FALLBACK", "QUEUE_REQUESTED"}


def _inventory_files(root: Path) -> dict:
    if not root.is_absolute() or ".." in root.parts:
        raise ValueError(f"unsafe inventory root: {root}")
    for path in (*reversed(root.parents), root):
        if path.is_symlink():
            raise ValueError(f"symlink in inventory root: {path}")
    if not root.exists():
        return {}
    files = {}
    pending = [(root, "")]
    while pending:
        directory, prefix = pending.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                name = prefix + entry.name
                if entry.is_dir(follow_symlinks=False):
                    pending.append((Path(entry.path), name + "/"))
                elif entry.is_file(follow_symlinks=False):
                    with open(entry.path, "rb") as stream:
                        files[name] = hashlib.file_digest(stream, "sha256").hexdigest()
                else:
                    raise ValueError(f"symlink or special file in inventory: {name}")
    return files


def capture_inventory(staging: Path, output: Path) -> dict:
    return {"staging": _inventory_files(staging), "output": _inventory_files(output)}


def _verified_final(staging: Path, output: Path, manifest_sha: str) -> bool:
    try:
        final, _ = _read_record(staging / _FINAL, _FINAL_FIELDS)
        manifest = json.loads((output / _MANIFEST).read_bytes())
    except (OSError, ValueError):
        return False
    return (isinstance(manifest, dict) and manifest.get("status") == "COMPLETE"
            and final["status"] == "PUBLISHED" and final["manifest_sha256"] == manifest_sha
            and all(_hex(final[key], 64) and manifest.get(key) == final[key] for key in ("design_id", "realization_id")))


def _decide_outcome(ending: dict, inventory: dict, staging: Path, output: Path, cal_only: bool) -> str:
    staged, emitted = inventory["staging"], inventory["output"]
    manifest, final = emitted.get(_MANIFEST), _FINAL in staged
    if manifest is not None and not final:
        return "PUBLISHED_WITHOUT_FINAL"
    if ending["returncode"] == 2 and ending["clean_stop"] and not emitted and not final:
        return "STOPPED"
    if ending["returncode"] == 0:
        if cal_only and not emitted and {name for name in staged if name.startswith("phases/")} == _CAL_PHASES:
            return "CAL_COMPLETE"
        if not cal_only and manifest is not None and final and _verified_final(staging, output, manifest):
            return "COMPLETE"
    return "KILLED"


def invoke(state, binding, budget_usec, reserve_usec, token, staging, output, launch, observe, *,
           cal_only=False, approval=None):
    inventory = capture_inventory(staging, output)
    require_resume(state, inventory, approval)
    if approval is None and any(inventory.values()):
        raise ValueError("the first reservation requires empty staging and output inventories")
    reserve(state, binding, budget_usec, reserve_usec, token)
    ending = observe(launch(token))
    if not (_keys(ending, _ENDING_FIELDS) and type(ending["clean_stop"]) is bool and type(ending["returncode"]) is int):
        raise ValueError("invalid observer result")
    if ending["drained"] is not True:
        raise ValueError("cgroup drain is unproven")
    inventory = capture_inventory(staging, output)
    observation = {**{key: ending[key] for key in OBSERVATION_KEYS - {"outcome"}},
                   "outcome": _decide_outcome(ending, inventory, staging, output, cal_only)}
    return settle(state, token, observation, inventory)


def _notification_token(ledger: dict, receipt: dict | None) -> str | None:
    pending = ledger.get("pending")
    return pending["token"] if pending else receipt["token"] if receipt else None


def record_notification(state: Path, token: str, requested: bool) -> str:
    ledger, receipt = _read_ledger(state)
    if not _hex(token, 32) or token != _notification_token(ledger, receipt) or type(requested) is not bool:
        raise ValueError("invalid notification for the current invocation token")
    label = "QUEUE_REQUESTED" if requested else "MANUAL_FALLBACK"
    atomic_json(state / "notification.json", {"token": token, "notification": label})
    return label


def manual_status(state: Path) -> dict:
    ledger, receipt = _read_ledger(state)
    label = "MANUAL_FALLBACK"
    try:
        stored, _ = _read_record(state / "notification.json", {"token", "notification"})
    except (OSError, ValueError):
        stored = {}
    candidate = stored.get("notification")
    if (isinstance(candidate, str) and candidate in _NOTIFICATIONS
            and stored["token"] == _notification_token(ledger, receipt)):
        label = candidate
    return {"notification": label, "pending": ledger.get("pending"), "receipt": receipt}


GO_DECISIONS = {"smoke": "RUNTIME_GO", "pilot": "PILOT_GO", "full": "FULL_GO"}
CAMPAIGNS = {
    "smoke": {"T7_P1_P4_QUAL_SMOKE", "T7_P1_P4_QUAL_CAL10K"},
    "pilot": {"T7_P1_P4_PILOT"}, "full": {"T7_P1_P4_FULL"},
}
SCOPE_FIELDS = {
    "mode", "design_id", "seed_plan_sha256", "scientific_yaml", "files", "output_dir", "log_dir", "jobs",
    "envelope", "application_wall_seconds", "cal_reserves",
}
LOG_PREFIX = "logs/stream-32-t7-p1-p4/runs/"
RESULT_PREFIX = "results/pca_info_online/t7-p1-p4-"


def _repo_path(root: Path, relative: str, prefix: str = "") -> Path:
    if not isinstance(relative, str) or "\x00" in relative or "\\" in relative or not relative.startswith(prefix):
        raise ValueError(f"invalid repository path: {relative!r}")
    path = PurePosixPath(relative)
    if path.is_absolute() or not path.parts or ".." in path.parts or path.as_posix() != relative:
        raise ValueError(f"noncanonical repository path: {relative!r}")
    target = root
    for part in path.parts:
        target /= part
        if target.is_symlink():
            raise ValueError(f"symlink in repository path: {target}")
    return target


def _verified_file(root: Path, ref: dict, prefix: str = "") -> Path:
    if not _keys(ref, {"path", "sha256"}) or not _hex(ref["sha256"], 64):
        raise ValueError("invalid file reference")
    path = _repo_path(root, ref["path"], prefix)
    if not path.is_file():
        raise ValueError(f"missing or invalid file: {path}")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ref["sha256"]:
            raise ValueError(f"SHA-256 mismatch: {path}")
    return path


def _positive_finite(value) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value) and value > 0
    except OverflowError:
        return False


def verify_launch_intent(root: Path, intent_path: Path, producer, required_tools: tuple[str, ...]) -> dict:
    if root != root.resolve() or not root.is_dir() or not intent_path.is_relative_to(root):
        raise ValueError("intent must be inside the canonical repository root")
    path = _repo_path(root, intent_path.relative_to(root).as_posix(), "prompts/")
    intent, raw = _read_record(path, {"go_reference", "scope", "authorized_yaml"})
    scope = intent["scope"]
    if not _keys(scope, SCOPE_FIELDS):
        raise ValueError("invalid authorization scope")
    mode, did, seed_sha = scope["mode"], scope["design_id"], scope["seed_plan_sha256"]
    if not isinstance(mode, str) or mode not in GO_DECISIONS or not _hex(did, 64) or not _hex(seed_sha, 64):
        raise ValueError("invalid mode, design or seed plan SHA-256")
    go_ref = intent["go_reference"]
    go, _ = _read_record(_verified_file(root, go_ref, "prompts/"), {"decision", "scope"})
    if go["decision"] != GO_DECISIONS[mode] or _canonical(go["scope"]) != _canonical(scope):
        raise ValueError("written GO does not authorize the complete scope and stage")

    envelope, deadline = scope["envelope"], scope["application_wall_seconds"]
    if not (
        _keys(envelope, {"memory_max_gib", "cpu_hours_max", "wall_seconds_per_invocation", "jobs_max"})
        and all(_positive_finite(envelope[key]) for key in ("memory_max_gib", "cpu_hours_max"))
        and _positive_finite(envelope["memory_max_gib"] * (1 << 30))
        and _positive_finite(envelope["cpu_hours_max"] * 3_600_000_000)
        and type(envelope["jobs_max"]) is int and envelope["jobs_max"] == 1
        and type(scope["jobs"]) is int and scope["jobs"] == 1
        and _amount(deadline, 1) and _amount(envelope["wall_seconds_per_invocation"], deadline + 1)
    ):
        raise ValueError("invalid one-worker envelope or application wall deadline")

    log_name = scope["log_dir"]
    if not isinstance(log_name, str) or not log_name.startswith(LOG_PREFIX):
        raise ValueError("log destination outside the allocated stream")
    label = log_name[len(LOG_PREFIX):]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", label) or scope["output_dir"] != RESULT_PREFIX + label:
        raise ValueError("log and output destinations must share an approved run label")
    log_dir = _repo_path(root, log_name)
    output = _repo_path(root, scope["output_dir"])
    state = _repo_path(root, f"{log_name}/invocations")
    staging = _repo_path(root, f"{log_name}/staging/{did[:16]}")
    if any(directory.exists() and not directory.is_dir() for directory in (log_dir, output, state, staging)):
        raise ValueError("run destinations must be plain directories")

    scientific_path = _verified_file(root, scope["scientific_yaml"], "configs/")
    authorized_path = _verified_file(root, intent["authorized_yaml"], "configs/")
    scientific, authorized = (producer.load_config(p) for p in (scientific_path, authorized_path))
    auth = {"stage": mode, "design_id": did, "go_reference": go_ref}
    if not (isinstance(scientific, dict) and "authorization" in scientific and scientific["authorization"] is None
            and _canonical(authorized) == _canonical({**scientific, "authorization": auth})):
        raise ValueError("authorized YAML differs from the scientific YAML or the approved GO")
    desc = producer.design_descriptor(scientific, mode)
    if not (desc["schema_version"] == producer.T7_P1_P4_SCHEMA and desc["mode"] == mode
            and desc["campaign"] in CAMPAIGNS[mode] and producer.design_id(desc) == did
            and desc["seed_plan_sha256"] == seed_sha and _canonical(desc["envelope"]) == _canonical(envelope)):
        raise ValueError("the descriptor, seed plan or envelope differs from the GO")

    files = scope["files"]
    if not (_keys(files, set(desc["code"]) | set(required_tools))
            and all(files[key] == sha for key, sha in desc["code"].items())):
        raise ValueError("the pinned file list does not match the producer and tools")
    for name, sha in files.items():
        _verified_file(root, {"path": name, "sha256": sha})
    expected_cal = {_canonical(key).decode().rstrip("\n") for key in producer.partition_plan(desc)["CAL"]}
    reserves = scope["cal_reserves"]
    if not (_keys(reserves, expected_cal) and all(
        producer._positive_reserve(r) and r["wall_seconds"] <= deadline
        and r["cpu_seconds"] <= min(envelope["cpu_hours_max"] * 3600, deadline)
        for r in reserves.values()
    )):
        raise ValueError("CAL reservations do not fit the approved partition plan and envelope")
    if _canonical(producer.authorize(mode, authorized, desc, scope["jobs"])) != _canonical(auth):
        raise ValueError("native authorization differs from the approved GO")
    return {"scope": scope, "binding": hashlib.sha256(raw).hexdigest(), "state": state, "staging": staging,
            "output": output, "authorized_path": authorized_path, "log_dir": log_dir, "campaign": desc["campaign"]}


STREAM_DIR = "logs/stream-32-t7-p1-p4"
SUPERVISOR = f"{STREAM_DIR}/t7-p1-p4-supervisor.py"
RUNTIME_ENV = ("OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
               "MKL_CBWR=COMPATIBLE", "PYTHONHASHSEED=42", "MPLBACKEND=Agg")
STOP_GRACE = 20
ROOT = Path(__file__).resolve().parents[2]
WORKER = f"{STREAM_DIR}/t7-p1-p4-worker.sh"
WALL_GUARD = f"{STREAM_DIR}/t7-p1-p4-wall-guard.py"
REQUIRED_TOOLS = (
    SUPERVISOR, WORKER, WALL_GUARD, f"{STREAM_DIR}/run-t7-p1-p4.sh",
    f"{STREAM_DIR}/check-t7-p1-p4-status.sh", "tools/ops/audit_stream32_t7_p1_p4.py", "tools/ops/audit_stream32_t7.py",
)
LOCK_PATH = Path("/__REDACTED_REPO_ROOT__/logs/.jepa_execution.lock")


def compute_unit(token: str) -> str:
    return f"jepa-t7-p1-p4-run-{token}.service"


def build_compute_command(root, intent_path, verified, token, cpu, deadline, *, resume=False):
    envelope, state = verified["scope"]["envelope"], verified["state"]
    return [
        "/usr/bin/systemd-run", "--user", f"--unit={compute_unit(token)}", "--service-type=exec",
        f"--working-directory={root}", *(f"--setenv={value}" for value in RUNTIME_ENV),
        "--property=CPUAccounting=yes", "--property=MemoryAccounting=yes", "--property=CPUQuota=100%",
        f"--property=CPUAffinity={cpu}", f"--property=MemoryMax={int(envelope['memory_max_gib'] * (1 << 30))}",
        f"--property=RuntimeMaxSec={envelope['wall_seconds_per_invocation']}",
        "--property=KillMode=control-group", "--property=RemainAfterExit=yes", f"--property=TimeoutStopSec={STOP_GRACE}",
        f"--property=StandardOutput=append:{state / (token + '.stdout.log')}",
        f"--property=StandardError=append:{state / (token + '.stderr.log')}",
        "--", str(root / ".venv/bin/python"), "-B", str(root / SUPERVISOR), "compute",
        str(intent_path), token, str(cpu), str(deadline), *(["--resume"] if resume else []),
    ]


def _load_producer():
    sys.path.insert(0, str(ROOT))
    from experiments import pca_info_online

    return pca_info_online


def _load_wall_guard():
    spec = importlib.util.spec_from_file_location("t7_p1_p4_wall_guard", ROOT / WALL_GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _resume_approval(verified: dict, path: str | None, sha: str | None) -> dict | None:
    if path is None and sha is None:
        return None
    reference = _verified_file(ROOT, {"path": path, "sha256": sha}, "prompts/")
    go, _ = _read_record(reference, {"decision", "binding", "approval"})
    approval = go["approval"]
    if not isinstance(approval, dict) or type(approval.get("reconciled")) is not bool:
        raise ValueError("written resume approval must specify reconciliation")
    decision = "RECONCILIATION_GO" if approval["reconciled"] else "RESUME_GO"
    if go["decision"] != decision or go["binding"] != verified["binding"]:
        raise ValueError("written resume authority does not match the invocation")
    return approval


def _admission(verified: dict, approval: dict | None) -> None:
    inventory = capture_inventory(verified["staging"], verified["output"])
    require_resume(verified["state"], inventory, approval)
    if approval is None and any(inventory.values()):
        raise ValueError("the first invocation requires empty staging and output")
    _, receipt = _read_ledger(verified["state"])
    if receipt is not None and receipt["outcome"] in {"COMPLETE", "CAL_COMPLETE"}:
        raise ValueError("the invocation already reached its terminal result")


def _require_worker_lock() -> None:
    parent_fd = Path(f"/proc/{os.getppid()}/fd/9")
    if os.readlink(parent_fd) != str(LOCK_PATH):
        raise ValueError("worker parent does not own the shared descriptor")
    with LOCK_PATH.open("rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
    raise ValueError("worker parent did not acquire the shared lock")


def _run(intent: Path, args, verified: dict, approval: dict | None) -> int:
    _admission(verified, approval)
    token = uuid.uuid4().hex
    thread = os.environ.get("CODEX_THREAD_ID")
    flags = [] if approval is None else ["--resume-go", args.resume_go, "--resume-sha256", args.resume_sha256]
    argv = [
        "/usr/bin/systemd-run", "--user", "--service-type=exec", f"--unit=jepa-t7-p1-p4-worker-{token}.service",
        f"--working-directory={ROOT}", *(f"--setenv={entry}" for entry in RUNTIME_ENV),
        *([f"--setenv=CODEX_THREAD_ID={thread}"] if thread else []),
        "--", "/usr/bin/bash", str(ROOT / WORKER), str(intent), token, verified["log_dir"].name, *flags,
    ]
    subprocess.run(argv, check=True, timeout=20)
    return 0


def _clean_stop(state: Path, token: str, returncode: int) -> bool:
    if returncode != 2:
        return False
    marker = state / f"{token}.stop.json"
    if not marker.is_file():
        return False
    record, _ = _read_record(marker, {"token", "status"})
    return record == {"token": token, "status": "BLOCKED_RESOURCE"}


def _held(intent: Path, args, verified: dict, approval: dict | None) -> int:
    if not _hex(args.token, 32) or args.label != verified["log_dir"].name:
        raise ValueError("worker token or label does not match the authorized run")
    _admission(verified, approval)
    wall_guard = _load_wall_guard()
    state, scope = verified["state"], verified["scope"]
    envelope = scope["envelope"]
    wall = envelope["wall_seconds_per_invocation"]
    budget_usec = int(envelope["cpu_hours_max"] * 3_600_000_000)
    reserve_usec = (wall + STOP_GRACE + 2) * 1_000_000
    if reserve_usec > budget_usec:
        raise ValueError("a bounded invocation exceeds the total CPU envelope")
    cpu = min(os.sched_getaffinity(0))
    state.mkdir(parents=True, exist_ok=True)
    for path in tuple(state.parents)[:3]:
        _sync_directory(path)

    def launch(token):
        deadline = time.monotonic() + scope["application_wall_seconds"]
        argv = build_compute_command(ROOT, intent, verified, token, cpu, deadline, resume=approval is not None)
        try:
            subprocess.run(argv, check=True, timeout=20)
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"uncertain compute startup for {token}: {exc}", file=sys.stderr)
        return compute_unit(token)

    def observe(unit):
        try:
            ending = wall_guard.wait_for_unit(unit, wall, sample=wall_guard.native_sample,
                                              request_stop=wall_guard.native_stop, monotonic=time.monotonic,
                                              pause=time.sleep, stop_grace=STOP_GRACE)
        except (OSError, ValueError) as exc:
            print(f"drain unresolved for {unit}; shared lock retained: {exc}", file=sys.stderr)
            wall_guard.native_stop(unit)
            while True:
                ending = wall_guard.native_sample(unit)
                if ending["terminal"] and ending["drained"]:
                    break
                time.sleep(2)
        ending.pop("terminal")
        ending["clean_stop"] = _clean_stop(state, args.token, ending["returncode"])
        return ending

    receipt = invoke(state, verified["binding"], budget_usec, reserve_usec, args.token, verified["staging"],
                     verified["output"], launch, observe, cal_only=verified["campaign"] == "T7_P1_P4_QUAL_CAL10K",
                     approval=approval)
    wall_guard.native_stop(compute_unit(args.token))
    print(_canonical(receipt).decode().rstrip("\n"))
    return 0 if receipt["outcome"] in {"COMPLETE", "CAL_COMPLETE", "STOPPED"} else 2


def _compute(args, verified: dict, producer) -> int:
    if not _hex(args.token, 32):
        raise ValueError("invalid compute token")
    state, scope = verified["state"], verified["scope"]
    ledger, _ = _read_ledger(state)
    if ledger.get("binding") != verified["binding"] or (ledger.get("pending") or {}).get("token") != args.token:
        raise ValueError("compute requires the matching durable reservation")
    group = next((line[3:] for line in Path("/proc/self/cgroup").read_text().splitlines() if line.startswith("0::")), "")
    if PurePosixPath(group).name != compute_unit(args.token) or os.sched_getaffinity(0) != {args.cpu}:
        raise ValueError("compute requires its assigned systemd cgroup and one-core affinity")
    cgroup = Path("/sys/fs/cgroup") / group.lstrip("/")
    threads = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")
    if any(os.environ.get(name) != "1" for name in threads):
        raise ValueError("compute requires single-threaded BLAS")
    if "usage_usec" not in (cgroup / "cpu.stat").read_text():
        raise ValueError("compute requires the delegated cpu.stat accounting")
    if "cpu" in (cgroup / "cgroup.controllers").read_text().split():
        quota, period = (cgroup / "cpu.max").read_text().split()
        if quota == "max" or not 0 < int(quota) <= int(period):
            raise ValueError("systemd did not enforce the approved CPU quota")
    memory = (cgroup / "memory.max").read_text().strip()
    if memory == "max" or not 0 < int(memory) <= int(scope["envelope"]["memory_max_gib"] * (1 << 30)):
        raise ValueError("systemd did not enforce the approved memory bound")
    argv = ["--config", str(verified["authorized_path"]), "--mode", scope["mode"], "--jobs", "1",
            "--output-dir", str(verified["output"]), "--log-dir", str(verified["log_dir"])]
    if args.resume:
        argv.append("--resume")
    runtime = {"token": args.token, "cal_reserves": scope["cal_reserves"], "deadline": args.deadline}
    try:
        return producer.main(argv, runtime=runtime)
    except producer.ResourceBlocked:
        _sync_directory(verified["staging"])
        atomic_json(state / f"{args.token}.stop.json", {"token": args.token, "status": "BLOCKED_RESOURCE"})
        return 2


def _state_for_label(label: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", label):
        raise ValueError("invalid run label")
    return _repo_path(ROOT, f"{LOG_PREFIX}{label}/invocations")


def _notify(args) -> int:
    state = _state_for_label(args.label)
    ledger, receipt = _read_ledger(state)
    if not _hex(args.token, 32) or _notification_token(ledger, receipt) != args.token:
        raise ValueError("notification has no matching current token")
    thread = os.environ.get("CODEX_THREAD_ID")
    requested = False
    if thread:
        try:
            result = subprocess.run(
                ["/__REDACTED_HOME__/.local/bin/codex", "queue", "--resume", "--thread", thread, "--message",
                 f"Stream 32 P1+P4 worker {args.label} token {args.token} returned {args.rc}. Check the local receipt."],
                capture_output=True, text=True, timeout=12,
            )
            requested = result.returncode == 0 and not re.search(r"warning|failed", result.stdout + result.stderr, re.I)
        except (OSError, subprocess.SubprocessError):
            pass
    record_notification(state, args.token, requested)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for action in ("run", "held", "compute"):
        command = commands.add_parser(action)
        command.add_argument("intent", type=Path)
        if action != "run":
            command.add_argument("token")
        if action == "held":
            command.add_argument("label")
        if action == "compute":
            command.add_argument("cpu", type=int)
            command.add_argument("deadline", type=float)
            command.add_argument("--resume", action="store_true")
        else:
            command.add_argument("--resume-go")
            command.add_argument("--resume-sha256")
    commands.add_parser("status").add_argument("label")
    notify = commands.add_parser("notify")
    notify.add_argument("label")
    notify.add_argument("token")
    notify.add_argument("rc", type=int)
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            print(_canonical(manual_status(_state_for_label(args.label))).decode().rstrip("\n"))
            return 0
        if args.command == "notify":
            return _notify(args)
        if args.command == "held":
            _require_worker_lock()
        intent = ROOT / args.intent
        producer = _load_producer()
        verified = verify_launch_intent(ROOT, intent, producer, REQUIRED_TOOLS)
        if args.command == "compute":
            return _compute(args, verified, producer)
        approval = _resume_approval(verified, args.resume_go, args.resume_sha256)
        return _run(intent, args, verified, approval) if args.command == "run" else _held(intent, args, verified, approval)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"{args.command} refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
