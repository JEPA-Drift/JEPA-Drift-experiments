import os
import resource
import signal
import tempfile
import time
from contextlib import contextmanager
from math import floor, isfinite
from pathlib import Path

from experiments import jepa_gaussian_state as state

SCHEMA, BLOCKED = "jepa_gaussian/budget/1", "BLOCKED_BUDGET"
NAMESPACE = ("logs", "jepa_gaussian", "budgets")
CGROUP = Path("/sys/fs/cgroup")
COUNTERS = ("cpu_seconds", "wall_seconds", "ram_bytes", "disk_bytes")
STATUSES = ("OPEN", "SUSPENDED", "CLOSED", BLOCKED)
KEYS = {"schema", "design_id", "go_sha256", "budget", "status", "sessions", "phase", "reason", "stamp", *COUNTERS}
Refused = state.AuthorizationRefused


class BudgetExceeded(RuntimeError):
    status = BLOCKED


def ledger_path(worktree, did):
    return Path(worktree).joinpath(*NAMESPACE, f"{did}.json")


def cgroup_dir(proc=Path("/proc/self/cgroup")):
    row = proc.read_text().strip().removeprefix("0::")
    if not row.startswith("/user.slice/") or Path(row).as_posix() != row or ".." in Path(row).parts:
        raise ValueError("the worker does not have a normalized user cgroup v2 path")
    return CGROUP / row.lstrip("/")


def _positive(text):
    text = text.strip()
    if not (text.isascii() and text.isdigit() and int(text) > 0):
        raise ValueError(f"unbounded or malformed counter {text!r}")
    return int(text)


def caps(folder):
    memory = _positive((folder / "memory.max").read_text())
    try:
        quota, period = (folder / "cpu.max").read_text().split()
    except FileNotFoundError as exc:
        if len(os.sched_getaffinity(0)) != 1:
            raise ValueError("without cpu.max the worker must be pinned to exactly one CPU") from exc
        return 1, memory
    return _positive(quota) / _positive(period), memory


def peak(folder):
    path = folder / "memory.peak"
    if path.exists():
        return _positive(path.read_text())
    return max(resource.getrusage(w).ru_maxrss for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)) * 1024


def disk(root):
    total = 0
    def unreadable(exc):
        if not (isinstance(exc, FileNotFoundError) and not Path(root).exists()):
            raise exc

    for top, dirs, files in os.walk(root, onerror=unreadable):
        for name in (*dirs, *files):
            st = os.lstat(os.path.join(top, name))
            total += max(st.st_size, st.st_blocks * 512)
    return total


def over(doc, limits):
    return [k for k in COUNTERS if doc[k] > limits[k] or (k in COUNTERS[:2] and doc[k] == limits[k])]


def _raw(doc):
    return (state.canon(doc) + "\n").encode()


def _write(path, doc):
    with tempfile.NamedTemporaryFile(prefix=".tmp-budget-", dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(_raw(doc))
            handle.flush()
            os.fsync(handle.fileno())
            os.replace(tmp, path)
            state._fsync_dir(path.parent)
        finally:
            tmp.unlink(missing_ok=True)


def read_ledger(path, grant):
    raw = None if path.is_symlink() or not path.is_file() else path.read_bytes()
    doc = state._loads(raw) if raw else None
    if not (isinstance(doc, dict) and set(doc) == KEYS and doc["schema"] == SCHEMA and doc["status"] in STATUSES
            and type(doc["sessions"]) is int and doc["sessions"] > 0
            and all(type(doc[k]) in (int, float) and isfinite(doc[k]) and doc[k] >= 0 for k in (*COUNTERS, "stamp"))
            and state.valid_budget(doc["budget"]) and raw == _raw(doc)):
        raise state.StageCorrupt(f"budget ledger {path.name} is missing, corrupt or not canonical")
    if state.canon([doc["design_id"], doc["go_sha256"], doc["budget"]]) != state.canon(
            [grant["design_id"], grant["go_sha256"], grant["budget"]]):
        raise Refused("the budget ledger belongs to another design, GO or envelope")
    return doc


def _limit_signal(signum, frame):
    raise BudgetExceeded(f"worker reached its {signal.Signals(signum).name} limit")


def arm(cpu_seconds, wall_seconds):
    if cpu_seconds is not None:
        hard = resource.getrlimit(resource.RLIMIT_CPU)[1]
        cap = cpu_seconds if hard == resource.RLIM_INFINITY else min(cpu_seconds, hard)
        signal.signal(signal.SIGXCPU, _limit_signal)
        signal.signal(signal.SIGALRM, _limit_signal)
        resource.setrlimit(resource.RLIMIT_CPU, (max(0, cap - 1), cap))
    signal.alarm(wall_seconds)


@contextmanager
def pilot_budget(root, ledger, grant, *, resume, folder=None, clocks=None, arm=arm):
    """Charge a pilot session to its authenticated, cumulative resource envelope."""
    root, ledger = Path(root), Path(ledger)
    if not isinstance(grant, dict):
        raise Refused("the budget controller requires an authenticated grant")
    limits, did, go = grant.get("budget"), grant.get("design_id"), grant.get("go_sha256")
    if not (state.valid_budget(limits) and all(isinstance(v, str) and state._SHA.fullmatch(v) for v in (did, go))
            and ledger.absolute() == ledger.resolve() and len(ledger.parents) > 3
            and ledger == ledger_path(ledger.parents[3], did)):
        raise Refused("the budget controller needs a measured grant and its fixed ledger path")
    if resume and grant.get("resume") is not True:
        raise Refused("the registered GO does not permit resume")
    cpu, mono, real = clocks or (time.process_time, time.monotonic, time.time)
    try:
        folder = cgroup_dir() if folder is None else Path(folder)
        quota, memory = caps(folder)
    except (OSError, ValueError) as exc:
        raise Refused(f"the worker lacks enforceable CPU and memory bounds: {exc}") from exc
    if quota > limits["cpu_jobs"] or memory > limits["ram_bytes"]:
        raise Refused("the worker cgroup caps exceed the granted CPU jobs or RAM")
    now = real()
    if not isfinite(now) or now < 0:
        raise Refused("the budget controller needs a valid wall clock")
    if resume:
        doc = read_ledger(ledger, grant)
        gap = now - doc["stamp"]
        if doc["status"] not in STATUSES[:2] or not (isfinite(gap) and gap >= 0):
            raise Refused(f"the budget ledger is {doc['status']} or the clock precedes its last checkpoint")
        if doc["status"] == "OPEN":
            doc.update(cpu_seconds=doc["cpu_seconds"] + gap, wall_seconds=doc["wall_seconds"] + gap)
        doc.update(status="OPEN", sessions=doc["sessions"] + 1)
    elif os.path.lexists(ledger):
        raise Refused("a budget ledger exists; only an authorized resume may continue it")
    else:
        ledger.parent.mkdir(parents=True, exist_ok=True)
        doc = {"schema": SCHEMA, "design_id": did, "go_sha256": go, "budget": limits, "status": "OPEN",
               "sessions": 1, "phase": None, "reason": None, **dict.fromkeys(COUNTERS, 0)}
    doc["stamp"], base, start = now, (doc["cpu_seconds"], doc["wall_seconds"]), mono()

    def sample(phase, pending):
        c, w, r = base[0] + cpu(), base[1] + mono() - start, real()
        if (not all(isfinite(v) for v in (c, w, r)) or c < doc["cpu_seconds"] or w < doc["wall_seconds"]
                or r < doc["stamp"]):
            raise ValueError("a clock or counter is non-finite or decreased")
        doc.update(phase=phase, cpu_seconds=c, wall_seconds=w, stamp=r, disk_bytes=disk(root) + pending,
                   ram_bytes=max(doc["ram_bytes"], peak(folder)))

    def check(phase, pending=0, status="OPEN"):
        try:
            sample(phase, pending)
            bad = over(doc, limits)
        except (OSError, ValueError) as exc:
            bad = [repr(exc)]
        doc.update(status=BLOCKED if bad else status, reason=f"{phase}: {', '.join(bad)}" if bad else None)
        _write(ledger, doc)
        if bad:
            raise BudgetExceeded(doc["reason"])

    def guard(phase, pending_bytes=0):
        if phase not in state.PHASES or type(pending_bytes) is not int or pending_bytes < 0:
            raise ValueError("the budget guard needs a J phase and non-negative pending bytes")
        check(phase, pending_bytes)

    guard.reserve = guard
    cap, wall = floor(limits["cpu_seconds"] - base[0]), floor(limits["wall_seconds"] - base[1])
    bad = over(doc, limits) + (["cpu_seconds"] if cap <= cpu() else []) + (["wall_seconds"] if wall < 1 else [])
    doc.update(status=BLOCKED if bad else "OPEN", reason=f"ENTRY: {', '.join(bad)}" if bad else None)
    _write(ledger, doc)
    if bad:
        raise BudgetExceeded(doc["reason"])
    arm(cap, wall)
    status = "SUSPENDED"
    try:
        yield guard
        status = "CLOSED"
    except BudgetExceeded as exc:
        if doc["status"] == "OPEN":
            doc.update(status=BLOCKED, reason=str(exc))
            _write(ledger, doc)
        raise
    finally:
        arm(None, 0)
        if doc["status"] == "OPEN":
            check(doc["phase"] or "ENTRY", 0, status)
