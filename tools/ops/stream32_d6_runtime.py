"""Stream 32-D6 runtime accounting, cgroup measurements, verified intent, systemd argv and inner compute driver."""
import collections
import contextlib
import errno
import os
import re
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments import pca_info_online_d6 as d6
from tools.ops import audit_stream32_d6 as audit

LEDGER_SCHEMA, RECEIPT_SCHEMA = "pca_info_online/d6/runtime-ledger/1", "pca_info_online/d6/runtime-receipt/1"
LEDGER_FILE, RECEIPTS, MARKERS = "ledger.json", "receipts", "terminal"
US, NS_PER_US, RECORD_MAX, COUNTER_MAX = 1_000_000, 1_000, d6.FILE_MAX, 1 << 16
RUNNING_KEYS = frozenset(("token", "go_sha256", "seq", "reserved_us", "journal_sha256", "journal_entries"))
SETTLED_KEYS = frozenset(("token", "go_sha256", "receipt_sha256", "debit_us"))
LEDGER_KEYS = frozenset(("schema_version", "object", "design_id", "envelope_sha256", "total_us", "reserve_us",
                         "spent_us", "running", "settled"))
RECEIPT_KEYS = frozenset(("schema_version", "object", "design_id", "envelope_sha256", "previous_receipt_sha256",
                          "reservation", "spent_before_us", "debit_us", "remaining_us", "journal", "observation"))
VERDICT_KEYS = frozenset(("status", "success", "result", "drain", "stops", "killed", "lost", "cpu_usage_usec",
                          "memory_peak_bytes", "memory_events", "affinity_verified", "elapsed_us"))
MEASURED, LOSS = "MEASURED", "MEASUREMENT_LOSS"
PRESENT, MALFORMED, MISSING = "PRESENT", "MALFORMED", "MISSING"
DRAINS = ("POPULATED_0", "CGROUP_REMOVED")
COUNTERS = ("cpu.stat", "memory.peak", "memory.events", "cgroup.events")
EVENT_KEYS = frozenset(("low", "high", "max", "oom", "oom_kill"))
STOP_REASONS = ("MEASUREMENT_LOSS", "OOM", "AFFINITY", "CPU_RESERVE", "MEMORY_LIMIT", "WALL_DEADLINE")
_KEY, _NUM = re.compile(rb"[a-z][a-z0-9_.]{0,63}"), re.compile(rb"[0-9]{1,20}")
_CG_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
Budget = collections.namedtuple("Budget", ("envelope_sha256", "total_us", "reserve_us", "app_wall_us",
                                           "systemd_wall_us", "grace_us", "memory_max_bytes", "free_min_bytes"))
Reading = collections.namedtuple("Reading", ("status", "value"), defaults=(None,))
Snapshot = collections.namedtuple("Snapshot", ("removed", "readings"))
Affinity = collections.namedtuple("Affinity", ("ok", "verified", "vanished", "violations"))
INTENT_SCHEMA, INTENT_OBJECT = "pca_info_online/d6/runtime-intent/1", "runtime_intent"
INTENT_KEYS = frozenset(("schema_version", "object", "stream", "worktree", "base_git", "branch", "stage", "scope",
                         "profile", "design_id", "token", "go", "config", "source_freeze", "resume"))
REF_KEYS = frozenset(("path", "sha256"))
PROOF_KEYS = frozenset(("receipt_sha256", "token", "debit_us", "remaining_us", *d6.RESUME_KEYS))
BRANCH, QUAL_PROFILES = "refs/heads/stream-32-d6", ("qual-smoke", "qual-cal10k")
QUAL_DIR, RUNS_DIR = "logs/stream-32-d6/qualification", "logs/stream-32-d6/runs"
RUNTIME_DIR, RESULTS_DIR = "logs/stream-32-d6/runtime", "results/pca_info_online"
PROTECTED = ("data", "results", "figures", "external", RUNS_DIR, RUNTIME_DIR)
QUAL_PRIVATE = frozenset(("fixture", "runs", "runtime", "results"))
SYSTEMD_RUN, BASH = "/usr/bin/systemd-run", "/usr/bin/bash"
LAUNCHER, PYTHON, MODULE = "tools/ops/run_stream32_d6.sh", ".venv/bin/python", "tools/ops/stream32_d6_runtime.py"
SESSION_KEYS = ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "CODEX_THREAD_ID")
_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}(?:/[A-Za-z0-9][A-Za-z0-9_.-]{0,127}){0,15}")
_SESSION, _PLAIN_DIR = re.compile(r"[A-Za-z0-9_./:=,+@-]{1,512}"), re.compile(r"/[A-Za-z0-9_./-]{1,4095}")
Paths = collections.namedtuple("Paths", ("source", "runs", "ledger", "results"))
Intent = collections.namedtuple("Intent", ("path", "sha256", "body", "authority", "plan", "paths", "config",
                                           "variables", "go_bytes", "source_freeze"))


class D6RuntimeError(d6.D6StagingError):
    """Fail-closed refusal of a runtime envelope, ledger, receipt, resume proof or measurement."""


class DrainPending(D6RuntimeError):
    """Terminal state and cgroup drain are not both proved; the RUNNING reservation stays open."""


def budget(envelope):
    """Convert the signed descriptor envelope to exact integer microseconds bound by its canonical SHA-256."""
    names = ("cpu_seconds_total", "invocation_cpu_reserve_seconds", "application_wall_seconds",
             "systemd_wall_seconds", "stop_grace_seconds", "memory_max_bytes", "staging_free_min_bytes", "jobs")
    if type(envelope) is not dict or not all(type(envelope.get(k)) is int and envelope[k] > 0 for k in names):
        raise D6RuntimeError("envelope: positive integer CPU, wall, memory, disk and jobs bounds required")
    total, reserve, app, wall, grace = (envelope[k] * US for k in names[:5])
    if envelope["jobs"] != 1 or reserve > total or app + grace > wall or reserve < wall + grace:
        raise D6RuntimeError("envelope: jobs 1, reserve <= total, app wall + grace <= systemd wall <= reserve - grace")
    return Budget(d6._staged("envelope", d6.canonical_sha256, envelope), total, reserve, app, wall, grace,
                  envelope["memory_max_bytes"], envelope["staging_free_min_bytes"])


def free_space(path, plan, *, statvfs=os.statvfs):
    """Unprivileged free bytes of the staging filesystem; refuse below the signed floor."""
    st = statvfs(path)
    available = st.f_bavail * st.f_frsize
    if available < plan.free_min_bytes:
        raise D6RuntimeError(f"staging free space is below the signed {plan.free_min_bytes} bytes")
    return available


def _same(a, b):
    try:
        return d6.canonical_json(a) == d6.canonical_json(b)
    except ValueError:
        return False


def _private(dfd, name, what, *, required=True):
    """Bounded bytes of a 0600 single-link regular record opened without following links."""
    try:
        fd = os.open(name, _FILE_FLAGS, dir_fd=dfd)
    except FileNotFoundError:
        if required:
            raise D6RuntimeError(f"{what}: missing") from None
        return None
    except OSError as exc:
        raise D6RuntimeError(f"{what}: {d6._os_reason(exc)}") from exc
    try:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode) != 0o600 or st.st_nlink != 1
                or not 0 < st.st_size < RECORD_MAX):
            raise D6RuntimeError(f"{what}: a private 0600 single-link regular file within bounds is required")
        data = os.pread(fd, st.st_size + 1, 0)
        if len(data) != st.st_size or d6._identity(os.fstat(fd)) != d6._identity(st):
            raise D6RuntimeError(f"{what}: changed while reading")
        return data
    finally:
        os.close(fd)


def _record(data, keys, what):
    body = d6._closed(d6._json_object(data, what, RECORD_MAX), keys, what)
    if d6._staged(what, d6.canonical_json, body) != data:
        raise D6RuntimeError(f"{what}: non-canonical bytes")
    return body


def _store(dfd, name, data, *, replace):
    """Fsynced 0600 scratch, then an atomic rename: replacing for the ledger head, no-clobber for receipts."""
    scratch = f".{name}.tmp"
    with contextlib.suppress(FileNotFoundError):
        os.unlink(scratch, dir_fd=dfd)
    d6._write_new(scratch, data, dir_fd=dfd)
    if replace:
        os.replace(scratch, name, src_dir_fd=dfd, dst_dir_fd=dfd)
        os.fsync(dfd)
    else:
        d6._rename_noreplace(d6._renameat2(name), dfd, scratch, dfd, name, name)


@contextlib.contextmanager
def _opened(root):
    fds = [d6._open_dir(root, "runtime ledger")]
    try:
        fds.append(d6._dir_at(fds[0], RECEIPTS, "runtime receipts"))
        yield fds
    finally:
        for fd in reversed(fds):
            os.close(fd)


def _head(value):
    return dict(zip(("journal_sha256", "journal_entries"), d6._journal_head(value)))


def _extended_head(before, after):
    head = _head(after)
    growth = head["journal_entries"] - before["journal_entries"]
    if growth < 0 or (growth == 0) != (head["journal_sha256"] == before["journal_sha256"]):
        raise D6RuntimeError("settlement journal must extend the reserved boundary")
    return head


def _frame(design_id, plan, previous, reservation, spent, debit):
    return {"schema_version": RECEIPT_SCHEMA, "object": "cpu_receipt", "design_id": design_id,
            "envelope_sha256": plan.envelope_sha256, "previous_receipt_sha256": previous, "reservation": reservation,
            "spent_before_us": spent, "debit_us": debit, "remaining_us": plan.total_us - spent - debit}


def _nonnegative(value):
    return type(value) is int and value >= 0


def _debit(reserved_us, obs):
    """Charge the terminal CPU or the larger of the reservation and observed CPU on measurement loss."""
    d6._closed(obs, VERDICT_KEYS, "observation")
    cpu, peak, events = (obs[key] for key in ("cpu_usage_usec", "memory_peak_bytes", "memory_events"))
    status, drain, stops, lost = (obs[key] for key in ("status", "drain", "stops", "lost"))
    success, result, killed = (obs[key] for key in ("success", "result", "killed"))
    if (status not in (MEASURED, LOSS) or drain not in DRAINS or type(result) is not str or not result
            or type(success) is not bool or type(killed) is not bool
            or not _nonnegative(obs["affinity_verified"]) or not _nonnegative(obs["elapsed_us"])
            or type(stops) is not list or any(reason not in STOP_REASONS for reason in stops)
            or type(lost) is not list or any(type(reason) is not str or not reason for reason in lost)
            or any(value is not None and not _nonnegative(value) for value in (cpu, peak))
            or (events is not None and (type(events) is not dict or not EVENT_KEYS <= events.keys()
                                        or any(not _nonnegative(value) for value in events.values())))):
        raise D6RuntimeError("observation: malformed terminal measurements or guard verdict")
    if status == MEASURED and (drain != "POPULATED_0" or lost or any(value is None for value in (cpu, peak, events))):
        raise D6RuntimeError("observation: measured debit requires all counters at a proven empty boundary")
    if success and (status != MEASURED or result != "success" or stops or killed or not obs["affinity_verified"]
                    or cpu > reserved_us or events["oom"] or events["oom_kill"]):
        raise D6RuntimeError("observation: success differs from the terminal evidence or signed reservation")
    return cpu if status == MEASURED else max(reserved_us, cpu or 0)


def _checked_receipt(raw, design_id, plan, previous, reservation, spent, what):
    body = _record(raw, RECEIPT_KEYS, what)
    debit = _debit(plan.reserve_us, body["observation"])
    want = _frame(design_id, plan, previous, reservation, spent, debit)
    if not _same({key: body[key] for key in want}, want):
        raise D6RuntimeError(f"{what}: hash, binding, chain or accounting differs")
    _extended_head(reservation, body["journal"])
    return body


def _check(dfd, rfd, design_id, plan):
    """Revalidate the ledger and every receipt before returning the accounting and journal boundary."""
    if not d6._is_hex(design_id) or type(plan) is not Budget:
        raise D6RuntimeError("runtime ledger: design_id and Budget required")
    led = _record(_private(dfd, LEDGER_FILE, LEDGER_FILE), LEDGER_KEYS, LEDGER_FILE)
    bound = [led[k] for k in ("schema_version", "object", "design_id", "envelope_sha256", "total_us", "reserve_us")]
    if (not _same(bound, [LEDGER_SCHEMA, "cpu_ledger", design_id, plan.envelope_sha256, plan.total_us,
                          plan.reserve_us]) or type(led["settled"]) is not list):
        raise D6RuntimeError("ledger is bound to another design, envelope or budget")
    head, previous, spent, receipts = {"journal_sha256": design_id, "journal_entries": 0}, None, 0, []
    tokens, grants = set(), set()
    for seq, entry in enumerate(led["settled"]):
        what = f"receipt {seq}"
        d6._closed(entry, SETTLED_KEYS, what)
        token, go_sha, debit = entry["token"], entry["go_sha256"], entry["debit_us"]
        name = f"{d6._uuid4(token, what)}.json"
        if (not _nonnegative(debit) or not d6._is_hex(go_sha) or token in tokens or go_sha in grants
                or plan.total_us - spent < plan.reserve_us):
            raise D6RuntimeError(f"{what}: invalid or repeated grant, debit or admission reserve")
        raw = _private(rfd, name, what)
        if d6.sha256_hex(raw) != entry["receipt_sha256"]:
            raise D6RuntimeError(f"{what}: hash, binding or accounting differs")
        reservation = {"token": token, "go_sha256": go_sha, "seq": seq, "reserved_us": plan.reserve_us, **head}
        body = _checked_receipt(raw, design_id, plan, previous, reservation, spent, what)
        if debit != body["debit_us"]:
            raise D6RuntimeError(f"{what}: debit differs from the ledger")
        head, previous, spent = body["journal"], entry["receipt_sha256"], spent + debit
        tokens.add(token)
        grants.add(go_sha)
        receipts.append(body)
    if not _same(led["spent_us"], spent):
        raise D6RuntimeError("ledger spent total differs from the sealed receipts")
    allowed, pending = {f"{token}.json" for token in tokens}, None
    running = led["running"]
    if running is not None:
        d6._closed(running, RUNNING_KEYS, "RUNNING reservation")
        name = f"{d6._uuid4(running['token'], 'RUNNING token')}.json"
        if (running["token"] in tokens or not d6._is_hex(running["go_sha256"]) or running["go_sha256"] in grants
                or plan.total_us - spent < plan.reserve_us
                or not _same(running, {**running, "seq": len(receipts), "reserved_us": plan.reserve_us, **head})):
            raise D6RuntimeError("RUNNING reservation repeats a grant or breaks the sequence, reserve or journal")
        allowed.update((name, f".{name}.tmp"))
        raw = _private(rfd, name, "pending receipt", required=False)
        if raw is not None:
            pending = raw, _checked_receipt(raw, design_id, plan, previous, running, spent, "pending receipt")
    extra = sorted(set(os.listdir(rfd)) - allowed)
    if extra:
        raise D6RuntimeError(f"receipts without a ledger reservation: {extra}")
    return led, receipts, pending, head


def _proof(led, receipts):
    if not led["settled"]:
        return None
    last, body = led["settled"][-1], receipts[-1]
    return {"receipt_sha256": last["receipt_sha256"], "token": last["token"], "debit_us": last["debit_us"],
            "remaining_us": body["remaining_us"], **body["journal"]}


def create_ledger(root, design_id, plan):
    """Bind an empty directory to one design and signed envelope; an existing ledger is never reinitialized."""
    if not d6._is_hex(design_id) or type(plan) is not Budget:
        raise D6RuntimeError("create_ledger: design_id and Budget required")
    dfd = d6._open_dir(root, "runtime ledger")
    try:
        names = set(os.listdir(dfd))
        if names - {RECEIPTS, MARKERS, f".{LEDGER_FILE}.tmp"}:
            raise D6RuntimeError("runtime ledger: a new ledger needs an empty directory")
        if RECEIPTS in names:
            rfd = d6._dir_at(dfd, RECEIPTS, "runtime receipts")
            try:
                if os.listdir(rfd):
                    raise D6RuntimeError("runtime ledger: incomplete initialization has receipts")
            finally:
                os.close(rfd)
        else:
            os.mkdir(RECEIPTS, 0o700, dir_fd=dfd)
        _store(dfd, LEDGER_FILE, d6.canonical_json({
            "schema_version": LEDGER_SCHEMA, "object": "cpu_ledger", "design_id": design_id,
            "envelope_sha256": plan.envelope_sha256, "total_us": plan.total_us, "reserve_us": plan.reserve_us,
            "spent_us": 0, "running": None, "settled": []}), replace=False)
    finally:
        os.close(dfd)


def ledger_status(root, design_id, plan):
    """Read-only reopen for check-status: revalidated totals, RUNNING reservation, receipt gap and resume proof."""
    with _opened(root) as (dfd, rfd):
        led, receipts, pending, head = _check(dfd, rfd, design_id, plan)
    return {"spent_us": led["spent_us"], "remaining_us": plan.total_us - led["spent_us"], "running": led["running"],
            "receipt_gap": pending is not None, "pending_receipt": None if pending is None else pending[1],
            "journal": head, "resume": _proof(led, receipts)}


def reserve(root, design_id, plan, *, go_sha256, token, journal, resume=None):
    """Durably record the single RUNNING reservation before computation; continuation needs the exact proof."""
    head = _head(journal)
    if not d6._is_hex(go_sha256):
        raise D6RuntimeError("reservation: raw GO SHA-256 required")
    with _opened(root) as (dfd, rfd):
        led, receipts, _, expected = _check(dfd, rfd, design_id, plan)
        if led["running"] is not None:
            raise D6RuntimeError("a RUNNING reservation is open; settle it or reconcile it in writing first")
        if any(e["token"] == token or e["go_sha256"] == go_sha256 for e in led["settled"]):
            raise D6RuntimeError("repeated grant: this token or GO already settled a reservation")
        if not _same(resume, _proof(led, receipts)):
            raise D6RuntimeError("resume proof differs from the last receipt SHA, debit, remaining credit or journal")
        if not _same(head, expected):
            raise D6RuntimeError("staging journal head differs from the last settled boundary")
        if plan.total_us - led["spent_us"] < plan.reserve_us:
            raise D6RuntimeError(f"under budget: {plan.total_us - led['spent_us']} us remain below the "
                                 f"{plan.reserve_us} us admission reserve")
        running = {"token": d6._uuid4(token, "reservation token"), "go_sha256": go_sha256,
                   "seq": len(led["settled"]), "reserved_us": plan.reserve_us, **head}
        _store(dfd, LEDGER_FILE, d6.canonical_json({**led, "running": running}), replace=True)
    return running


def settle(root, design_id, plan, *, go_sha256, token, journal, observation):
    """Seal the immutable 0600 receipt, then debit once; a same-token, same-boundary retry compares exact bytes."""
    if type(observation) is not dict or observation.get("drain") not in DRAINS or observation.get("result") is None:
        raise DrainPending("terminal state and cgroup drain are not both proved; the reservation stays RUNNING")
    with _opened(root) as (dfd, rfd):
        led, receipts, pending, _ = _check(dfd, rfd, design_id, plan)
        done = next((body for body in receipts if body["reservation"]["token"] == token), None)
        if done is not None:
            running, spent, previous = done["reservation"], done["spent_before_us"], done["previous_receipt_sha256"]
        elif led["running"] is not None and led["running"]["token"] == token:
            running, spent = led["running"], led["spent_us"]
            previous = led["settled"][-1]["receipt_sha256"] if led["settled"] else None
        else:
            raise D6RuntimeError("settlement token holds no reservation in this ledger")
        if running["go_sha256"] != go_sha256:
            raise D6RuntimeError("settlement GO differs from the reserved grant")
        head = _extended_head(running, journal)
        debit = _debit(running["reserved_us"], observation)
        body = {**_frame(design_id, plan, previous, running, spent, debit), "journal": head, "observation": observation}
        data, name = d6._staged("receipt", d6.canonical_json, body), f"{token}.json"
        existing = _private(rfd, name, name) if done is not None else None if pending is None else pending[0]
        if existing is not None and existing != data:
            raise D6RuntimeError("the durable receipt of this token differs; a retry repeats the same boundary "
                                 "and measurement")
        if done is None:
            entry = {"token": token, "go_sha256": go_sha256, "receipt_sha256": d6.sha256_hex(data), "debit_us": debit}
            next_ledger = d6.canonical_json({**led, "spent_us": spent + debit, "running": None,
                                              "settled": [*led["settled"], entry]})
            if len(next_ledger) >= RECORD_MAX:
                raise D6RuntimeError("settlement would exceed the runtime ledger file bound")
            if existing is None:
                _store(rfd, name, data, replace=False)
            else:
                os.fsync(rfd)
            _store(dfd, LEDGER_FILE, next_ledger, replace=True)
    return body, d6.sha256_hex(data)


def _small(dfd, name):
    fd = os.open(name, _FILE_FLAGS, dir_fd=dfd)
    try:
        data = b""
        while chunk := os.read(fd, COUNTER_MAX):
            data += chunk
            if len(data) >= COUNTER_MAX:
                raise ValueError(f"{name} exceeds {COUNTER_MAX} bytes")
        return data
    finally:
        os.close(fd)


def _keyed(data, required):
    lines, out = data.split(b"\n"), {}
    if lines.pop() != b"":
        raise ValueError("unterminated keyed file")
    for key, _, value in (line.partition(b" ") for line in lines):
        if not _KEY.fullmatch(key) or not _NUM.fullmatch(value) or key.decode() in out:
            raise ValueError("malformed or repeated keyed line")
        out[key.decode()] = int(value)
    if not required <= set(out):
        raise ValueError("required key missing")
    return out


def _peak(data):
    match = re.fullmatch(rb"([0-9]{1,20})\n", data)
    if match is None:
        raise ValueError("memory.peak is one decimal line")
    return int(match[1])


def _populated(data):
    value = _keyed(data, {"populated"})["populated"]
    if value not in (0, 1):
        raise ValueError("cgroup.events populated is 0 or 1")
    return value


PARSERS = {"cpu.stat": lambda data: _keyed(data, {"usage_usec"})["usage_usec"], "memory.peak": _peak,
           "memory.events": lambda data: _keyed(data, EVENT_KEYS), "cgroup.events": _populated}


def read_cgroup(path):
    """Snapshot the four counters through one pinned directory; a removed cgroup reads MISSING everywhere."""
    try:
        cg = os.open(path, _CG_FLAGS)
    except OSError as exc:
        return Snapshot(isinstance(exc, FileNotFoundError), {name: Reading(MISSING) for name in COUNTERS})
    readings = {}
    try:
        for name in COUNTERS:
            try:
                readings[name] = Reading(PRESENT, PARSERS[name](_small(cg, name)))
            except OSError:
                readings[name] = Reading(MISSING)
            except ValueError:
                readings[name] = Reading(MALFORMED)
    finally:
        os.close(cg)
    return Snapshot(False, readings)


def _members(dfd, ids):
    for name in ("cgroup.procs", "cgroup.threads"):
        lines = _small(dfd, name).split(b"\n")
        if lines.pop() != b"" or not all(_NUM.fullmatch(line) and 0 < int(line) < (1 << 31) for line in lines):
            raise ValueError(f"{name} member list")
        ids.update(map(int, lines))
    with os.scandir(dfd) as entries:
        children = [entry.name for entry in entries if entry.is_dir(follow_symlinks=False)]
    for name in children:
        child = os.open(name, _CG_FLAGS, dir_fd=dfd)
        try:
            _members(child, ids)
        finally:
            os.close(child)


def check_affinity(path, cpu, *, affinity=os.sched_getaffinity):
    """Require exactly {cpu} on every process and thread of the cgroup and of its descendant cgroups."""
    ids, verified, vanished, violations = set(), 0, 0, []
    try:
        cg = os.open(path, _CG_FLAGS)
        try:
            _members(cg, ids)
        finally:
            os.close(cg)
    except (OSError, ValueError):
        return Affinity(False, 0, 0, ("MEMBERS_UNREADABLE",))
    for tid in sorted(ids):
        try:
            cpus = set(affinity(tid))
        except ProcessLookupError:
            vanished += 1
            continue
        except OSError:
            cpus = None
        verified += cpus is not None
        if cpus != {cpu}:
            violations.append(tid)
    return Affinity(not violations, verified, vanished, tuple(violations))


class Guard:
    """Pure deadline/grace/drain machine; removal proves drain because cgroup v2 cannot rmdir a populated cgroup."""

    def __init__(self, plan, started_ns):
        self.plan, self.started_ns, self.values, self.lost, self.stops = plan, started_ns, {}, set(), []
        self.stop_ns = self.terminal_ns = self.result = self.drain = None
        self.complete = self.killed = False
        self.verified = self.elapsed_us = 0

    def _fold(self, name, value):
        old = self.values.get(name)
        if old is not None and (any(value.get(k, -1) < v for k, v in old.items()) if type(old) is dict
                                else value < old):
            self.lost.add(f"{name}:REGRESSED")
        else:
            self.values[name] = value

    def observe(self, now_ns, snap, result=None, affinity=None):
        """Fold one sample read after the unit result; return CONTINUE, STOP, WAIT, KILL or DONE."""
        elapsed = (now_ns - self.started_ns) // NS_PER_US
        if elapsed < self.elapsed_us:
            self.lost.add("MONOTONIC_CLOCK:REGRESSED")
        self.elapsed_us = max(self.elapsed_us, elapsed)
        if result is not None and self.result is None:
            self.result, self.terminal_ns = result, now_ns
        terminal = self.result is not None
        for name, reading in snap.readings.items():
            if reading.status == PRESENT and name != "cgroup.events":
                self._fold(name, reading.value)
            elif reading.status != PRESENT and not (snap.removed and terminal):
                self.lost.add(f"{name}:{reading.status}")
        if terminal and self.drain is None and snap.readings["cgroup.events"] == Reading(PRESENT, 0):
            self.drain, self.complete = DRAINS[0], all(r.status == PRESENT for r in snap.readings.values())
        elif terminal and self.drain is None and snap.removed:
            self.drain = DRAINS[1]
        if not terminal and affinity is not None:
            self.verified += affinity.verified
        events, cpu, peak = (self.values.get(name) for name in ("memory.events", "cpu.stat", "memory.peak"))
        app_end_ns = self.terminal_ns if terminal else now_ns
        app_wall_us = (app_end_ns - self.started_ns) // NS_PER_US
        for reason, hit in (("MEASUREMENT_LOSS", bool(self.lost)),
                            ("OOM", events is not None and (events["oom"] or events["oom_kill"])),
                            ("AFFINITY", not terminal and (affinity is None or not affinity.ok or not affinity.verified)),
                            ("CPU_RESERVE", cpu is not None and (cpu > self.plan.reserve_us
                                                               or (not terminal and cpu == self.plan.reserve_us))),
                            ("MEMORY_LIMIT", peak is not None and peak > self.plan.memory_max_bytes),
                            ("WALL_DEADLINE", app_wall_us >= self.plan.app_wall_us)):
            if hit and reason not in self.stops:
                self.stops.append(reason)
        fresh = not terminal and self.stop_ns is None and bool(self.stops)
        self.stop_ns = now_ns if fresh else self.stop_ns
        if self.drain is not None or fresh:
            return "DONE" if self.drain is not None else "STOP"
        anchor = self.terminal_ns if self.stop_ns is None else self.stop_ns
        if anchor is not None and not self.killed and now_ns - anchor >= self.plan.grace_us * NS_PER_US:
            self.killed = True
            return "KILL"
        return "CONTINUE" if anchor is None else "WAIT"

    def verdict(self):
        """Receipt observation: usable values are retained; incomplete or undrained runs never succeed."""
        complete = self.complete and not self.lost
        lost = self.lost | ({"TERMINAL_SNAPSHOT"} if self.drain is not None and not self.complete else set())
        return {"status": MEASURED if complete else LOSS, "result": self.result, "drain": self.drain,
                "success": complete and self.result == "success" and not self.stops and not self.killed
                and self.verified > 0, "stops": list(self.stops), "killed": self.killed, "lost": sorted(lost),
                "cpu_usage_usec": self.values.get("cpu.stat"), "memory_peak_bytes": self.values.get("memory.peak"),
                "memory_events": self.values.get("memory.events"), "affinity_verified": self.verified,
                "elapsed_us": self.elapsed_us}


def wait_for_unit(guard, *, result, sample, affinity, stop, kill, clock=time.monotonic_ns, sleep=time.sleep,
                  poll_s=1.0):
    """Read the unit result before each sample; return at drain or after systemd wall + two graces (pending)."""
    horizon = guard.started_ns + (guard.plan.systemd_wall_us + 2 * guard.plan.grace_us) * NS_PER_US
    while True:
        unit, snapshot = result(), sample()
        cpus = affinity() if unit is None else None
        now = clock()
        action = guard.observe(now, snapshot, unit, cpus)
        if action == "STOP":
            stop()
        elif action == "KILL":
            kill()
        if action == "DONE" or now >= horizon:
            return guard.verdict()
        sleep(poll_s)


def git_head():
    """Read-only live checkout probe: (symbolic HEAD ref, HEAD commit), None where git refuses or fails."""
    env = {"PATH": f"{ROOT}/.venv/bin:/usr/bin:/bin", "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0"}
    out = []
    for args in (("symbolic-ref", "--quiet", "HEAD"), ("rev-parse", "--verify", "--quiet", "HEAD^{commit}")):
        try:
            done = subprocess.run(["git", "-C", str(ROOT), *args], env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.SubprocessError):
            done = None
        ok = done is not None and done.returncode == 0
        out.append(done.stdout.decode("ascii", "replace").strip() if ok else None)
    return tuple(out)


def _ref(rel, what, suffix):
    """Canonical repository-relative reference outside the protected data, staging, ledger and results trees."""
    parts = rel.split("/") if type(rel) is str and _REF.fullmatch(rel) else []
    if not parts or not rel.endswith(suffix):
        raise D6RuntimeError(f"{what}: canonical repository-relative {suffix} reference required")
    if (any(rel.startswith(f"{prefix}/") for prefix in PROTECTED)
            or (rel.startswith(f"{QUAL_DIR}/") and len(parts) > 5 and parts[4] in QUAL_PRIVATE)):
        raise D6RuntimeError(f"{what}: protected data, staging, ledger or results path refused")
    return rel


def _pinned(ref, what):
    """Bounded nofollow bytes of a checked {path, sha256} reference; the raw SHA-256 must equal the intent pin."""
    data = d6._read_regular(ROOT / ref["path"], what, d6.AUTHORITY_MAX_BYTES)
    if d6.sha256_hex(data) != ref["sha256"]:
        raise D6RuntimeError(f"{what}: raw SHA-256 differs from the intent pin")
    return data


def _check_intent(body):
    """Closed operational intent: checkout identity, one stage/scope/profile, pinned references and resume proof."""
    fixed = {"schema_version": INTENT_SCHEMA, "object": INTENT_OBJECT, "stream": d6.STREAM, "worktree": str(d6.REPO),
             "base_git": d6.BASE_GIT, "branch": BRANCH}
    if not all(_same(body[key], value) for key, value in fixed.items()):
        raise D6RuntimeError("runtime intent: schema, stream, worktree, base or branch differs from this checkout")
    stage, scope, profile, proof = (body[key] for key in ("stage", "scope", "profile", "resume"))
    if (type(stage) is not str or scope not in d6.EXECUTION_SCOPES.values()
            or (stage != "RESUME_GO" and d6.EXECUTION_SCOPES.get(stage) != scope)):
        raise D6RuntimeError("runtime intent: stage must be RUNTIME_GO, D6_RUN_GO or a RESUME_GO of the same scope")
    synthetic = scope == d6.EXECUTION_SCOPES["RUNTIME_GO"]
    if profile not in (QUAL_PROFILES if synthetic else d6.REAL_PROFILES):
        raise D6RuntimeError(f"runtime intent: profile {profile!r} is not a {scope} profile")
    if not d6._is_hex(body["design_id"]):
        raise D6RuntimeError("runtime intent: design_id SHA-256 required")
    d6._uuid4(body["token"], "runtime intent token")
    capsule = f"{QUAL_DIR}/{profile}/fixture/{d6.FIXTURE_CAPSULE}"
    for key, suffix in (("go", ".json"), ("config", ".yaml"), ("source_freeze", ".json")):
        what = f"intent {key}"
        ref = d6._closed(body[key], REF_KEYS, what)
        if not d6._is_hex(ref["sha256"]):
            raise D6RuntimeError(f"{what}: raw SHA-256 pin required")
        if synthetic and key == "source_freeze":
            if ref["path"] != capsule:
                raise D6RuntimeError(f"{what}: the synthetic scope reads only {capsule}")
        elif _ref(ref["path"], what, suffix).startswith(f"{QUAL_DIR}/") and not synthetic:
            raise D6RuntimeError(f"{what}: a campaign never reads the synthetic qualification tree")
    if (proof is None) != (stage != "RESUME_GO"):
        raise D6RuntimeError("runtime intent: a prior receipt proof is required exactly for RESUME_GO")
    if proof is not None:
        d6._closed(proof, PROOF_KEYS, "resume proof")
        d6._journal_head({key: proof[key] for key in d6.RESUME_KEYS})
        if (not d6._is_hex(proof["receipt_sha256"]) or d6._uuid4(proof["token"], "resume proof") == body["token"]
                or not _nonnegative(proof["debit_us"]) or not _nonnegative(proof["remaining_us"])):
            raise D6RuntimeError("resume proof: receipt SHA-256, prior token or microsecond accounting")
    return synthetic


def _precheck_go(data, body):
    """Raw GO checks before config or capsule is opened: signed GRANTED stage and the intent's exact bindings."""
    go = d6._closed(d6._json_object(data, "authority", d6.AUTHORITY_MAX_BYTES), d6.AUTHORITY_KEYS, "authority")
    proof = body["resume"]
    want = {"schema_version": d6.AUTHORITY_SCHEMA, "decision": "GRANTED", "state": "SIGNED", "stream": d6.STREAM,
            "worktree": str(d6.REPO), "base_git": d6.BASE_GIT,
            **{key: body[key] for key in ("stage", "scope", "profile", "design_id", "token")},
            "resume": None if proof is None else {key: proof[key] for key in d6.RESUME_KEYS}}
    differ = sorted(key for key, value in want.items() if not _same(go[key], value))
    if differ:
        raise D6RuntimeError(f"authority: {differ} differ from the intent; config and capsule stay unopened")
    signature = go["researcher_signature"]
    if type(signature) is not str or d6._SIGNATURE.fullmatch(signature) is None or not d6._utc(go["signed_at_utc"]):
        raise D6RuntimeError("authority: researcher signature and UTC timestamp required")
    if not all(d6._is_hex(go[key]) for key in ("envelope_sha256", "input_sha256", "seed_plan_sha256")):
        raise D6RuntimeError("authority: envelope, input and seed plan digests must be SHA-256")
    phases = tuple(go["phases"]) if type(go["phases"]) is list else ()
    d6._execution_phases(phases, go["stage"], "CAL" if body["profile"] == "qual-cal10k" else d6.STAGES[-1])
    return go


def _runtime_paths(descriptor):
    tag = d6.design_tag(descriptor)
    if descriptor["source_hashes"]["panel"] == d6.SYNTHETIC_PANEL:
        top = ROOT / QUAL_DIR / descriptor["profile"]
        return Paths(top / "fixture", top / "runs", top / "runtime" / tag, top / "results")
    return Paths(ROOT, ROOT / RUNS_DIR, ROOT / RUNTIME_DIR / tag, ROOT / RESULTS_DIR)


def load_intent(path, *, intent_sha256=None, environ=os.environ, probe=git_head):
    """Verify the runtime intent, its admitted SHA-256 and signed metadata without opening panel data."""
    raw_path = os.fspath(path) if isinstance(path, (str, os.PathLike)) else None
    target = Path(raw_path) if type(raw_path) is str else None
    if target is None or not target.is_absolute() or str(target) != raw_path or ROOT not in target.parents:
        raise D6RuntimeError("runtime intent: an absolute canonical path inside this checkout is required")
    _ref(target.relative_to(ROOT).as_posix(), "runtime intent", ".json")
    raw = d6._read_regular(target, "runtime intent", d6.AUTHORITY_MAX_BYTES)
    sha = d6.sha256_hex(raw)
    if intent_sha256 is not None and intent_sha256 != sha:
        raise D6RuntimeError("runtime intent: raw SHA-256 differs from the admitted intent")
    body = _record(raw, INTENT_KEYS, "runtime intent")
    _check_intent(body)
    if probe() != (BRANCH, d6.BASE_GIT):
        raise D6RuntimeError("live checkout: HEAD is not the signed branch at the signed base")
    go = _pinned(body["go"], "authority")
    _precheck_go(go, body)
    config, capsule = _pinned(body["config"], "config"), _pinned(body["source_freeze"], "source-freeze")
    descriptor, design_id = d6.describe(config, body["profile"], capsule)
    if design_id != body["design_id"]:
        raise D6RuntimeError("runtime intent: design_id differs from the described config and capsule")
    authority = d6.verify_authority(go, go_sha256=body["go"]["sha256"], descriptor=descriptor, token=body["token"],
                                    environ=environ)
    return Intent(str(target), sha, body, authority, budget(descriptor["envelope"]), _runtime_paths(descriptor), config,
                  dict(descriptor["environment"]["variables"]), go, capsule)


def _session(environ):
    values = {key: environ.get(key) for key in SESSION_KEYS[:2]}
    if (not all(type(value) is str and _SESSION.fullmatch(value) for value in values.values())
            or values["XDG_RUNTIME_DIR"] != f"/run/user/{os.getuid()}"):
        raise D6RuntimeError(f"session: explicit {', '.join(SESSION_KEYS[:2])} of this user session required")
    thread = environ.get("CODEX_THREAD_ID")
    return {**values, "CODEX_THREAD_ID": thread if type(thread) is str and _SESSION.fullmatch(thread) else ""}


def _unit_name(intent, role):
    return f"stream32-d6-{role}-{intent.authority.token}.service"


def _compute_slice(intent):
    return f"app-d6run{intent.authority.token.replace('-', '')}.slice"


def _unit(intent, role):
    """systemd-run prefix: UUID-bound unit name, this worktree, explicit PATH and the signed runtime variables."""
    if (type(intent) is not Intent or type(intent.authority) is not d6.Authority or type(intent.plan) is not Budget
            or not _PLAIN_DIR.fullmatch(str(ROOT))):
        raise D6RuntimeError("argv: a verified Intent from load_intent and a plain worktree path are required")
    env = {"PATH": f"{ROOT}/.venv/bin:/usr/bin:/bin", **dict(sorted(intent.variables.items()))}
    return [SYSTEMD_RUN, "--user", f"--unit={_unit_name(intent, role)}", "--quiet",
            "--property=Type=exec", f"--working-directory={ROOT}", *(f"--setenv={k}={v}" for k, v in env.items())]


def worker_argv(intent, *, environ=os.environ):
    """Detached user worker: pinned Bash launcher in internal worker mode, bound to the absolute intent and SHA."""
    unit, session = _unit(intent, "worker"), _session(environ)
    return [*unit, "--no-block", "--collect", *(f"--setenv={key}={value}" for key, value in session.items()), "--", BASH,
            str(ROOT / LAUNCHER), "internal-worker", "--intent", intent.path, "--intent-sha256", intent.sha256]


def compute_argv(intent, cpu, *, affinity=os.sched_getaffinity):
    """Compute unit: pinned venv Python in internal compute mode under the signed CPU, memory, wall and grace."""
    unit, plan = _unit(intent, "compute"), intent.plan
    if type(cpu) is not int or cpu not in affinity(0):
        raise D6RuntimeError("compute: one CPU from the controller's own affinity set is required")
    props = {"CPUAccounting": "yes", "MemoryAccounting": "yes", "CPUAffinity": cpu, "CPUQuota": "100%",
             "MemoryMax": plan.memory_max_bytes, "OOMPolicy": "stop", "RuntimeMaxSec": plan.systemd_wall_us // US,
             "TimeoutStopSec": plan.grace_us // US, "KillMode": "control-group", "RemainAfterExit": "yes"}
    return [*unit, f"--slice={_compute_slice(intent)}", *(f"--property={key}={value}" for key, value in props.items()),
            "--", str(ROOT / PYTHON), "-B",
            str(ROOT / MODULE), "internal-compute", "--intent", intent.path, "--intent-sha256", intent.sha256,
            "--cpu", str(cpu)]


EXECUTION_STAGES, PAUSED, DONE = (*d6.EXECUTION_SCOPES, "RESUME_GO"), "PAUSED", "DONE"
STEP_KEYS = ("status", "stage", "unit", "journal_sha256", "journal_entries")


def _execution(intent):
    """Re-bind a loaded Intent to its raw GO before any read: a TECHNICAL_GO or unsigned draft never computes."""
    authority = intent.authority if type(intent) is Intent else None
    if type(authority) is not d6.Authority or type(intent.plan) is not Budget or type(intent.paths) is not Paths:
        raise D6RuntimeError("compute: a verified Intent from load_intent is required")
    body = d6._closed(intent.body, INTENT_KEYS, "runtime intent")
    if (authority.stage not in EXECUTION_STAGES or type(intent.go_bytes) is not bytes
            or d6.sha256_hex(intent.go_bytes) != authority.go_sha256):
        raise D6RuntimeError("compute: execution GO required. A TECHNICAL_GO or unsigned draft is refused.")
    _check_intent(body)
    go = _precheck_go(intent.go_bytes, body)
    descriptor = d6._authority_descriptor(authority)
    raw_head = None if go["resume"] is None else d6._journal_head(go["resume"])
    if ((go["stage"], go["scope"], go["profile"], go["token"], go["design_id"], tuple(go["phases"]), raw_head,
         body["go"]["sha256"], go["envelope_sha256"], go["input_sha256"], go["seed_plan_sha256"])
            != (authority.stage, authority.scope, authority.profile, authority.token, authority.design_id,
                authority.phases, authority.resume, authority.go_sha256, authority.envelope_sha256,
                authority.input_sha256, authority.seed_plan_sha256)
            or intent.plan != budget(descriptor["envelope"])):
        raise D6RuntimeError("compute: raw GO, authority or signed envelope differs from the verified intent")
    if intent.paths != _runtime_paths(descriptor):
        raise D6RuntimeError("compute: scope paths differ from the verified descriptor")
    source_hashes = descriptor["source_hashes"]
    if (type(intent.config) is not bytes or type(intent.source_freeze) is not bytes
            or (d6.sha256_hex(intent.config), d6.sha256_hex(intent.source_freeze))
            != (source_hashes["config_sha256"], source_hashes["source_freeze_sha256"])):
        raise D6RuntimeError("compute: input bytes differ from the verified configuration and source-freeze")
    return authority, descriptor


def _reserved(intent, authority):
    """Read-only ledger check: the durable RUNNING reservation holds this GO's token, digest, proof and prefix."""
    status = ledger_status(intent.paths.ledger, authority.design_id, intent.plan)
    running = status["running"] or {}
    prefix = (authority.design_id, 0) if authority.resume is None else authority.resume
    if (status["receipt_gap"] or not _same(status["resume"], intent.body["resume"])
            or tuple(running.get(key) for key in ("token", "go_sha256", "journal_sha256", "journal_entries"))
            != (authority.token, authority.go_sha256, *prefix)):
        raise D6RuntimeError("compute: the durable RUNNING reservation is not this GO's token, digest, resume proof "
                             "and reserved journal prefix")
    return dict(zip(("journal_sha256", "journal_entries"), prefix))


def _open_compute(intent, authority, descriptor):
    runs = intent.paths.runs
    if authority.resume == (authority.design_id, 0) and authority.phases[0] == d6.STAGES[0]:
        tag = d6.design_tag(descriptor)
        directory = d6._open_dir(runs, "staging runs")
        try:
            missing = tag not in os.listdir(directory)
        finally:
            os.close(directory)
        if missing:
            d6._create_staging(runs, tag, authority)
    return d6.open_staging(runs, authority, intent.config)


def _pre_alt_names(staging):
    """PRE_ALT names of the pinned tag; the producer re-validates request and seal bytes before each use."""
    with d6._StageIO(staging) as io:
        if d6.PRE_ALT_DIR not in os.listdir(io.fds[1]):
            return frozenset()
        directory = d6._dir_at(io.fds[1], d6.PRE_ALT_DIR, f"{staging.tag}/{d6.PRE_ALT_DIR}")
        try:
            return frozenset(os.listdir(directory))
        finally:
            os.close(directory)


def _recover_request(staging, root):
    """The producer's own bounded PRE_ALT request recovery, the prelude of run_phase(ALT), with no ALT partition."""
    d6._refresh(staging)
    run = d6._run_context(staging, root)
    with d6._StageIO(staging) as io:
        d6._write_pre_alt_request(run, io)


def _audited(check, intent, authority):
    """One read-only independent auditor pass bound to the intent's raw GO, config and source-freeze capsule."""
    return check(go=intent.go_bytes, go_sha256=authority.go_sha256, token=authority.token, runs=intent.paths.runs,
                 config=intent.config, source_freeze=intent.source_freeze, source_root=intent.paths.source,
                 environ=os.environ)


def run_compute(intent, cpu, *, admit, affinity=os.sched_getaffinity):
    """Drive the signed phases after a durable reservation, admitting each new operation before effect."""
    authority, descriptor = _execution(intent)
    if not callable(admit):
        raise D6RuntimeError("compute: one (stage, unit) admission callable is required")
    if type(cpu) is not int or cpu < 0 or set(affinity(0)) != {cpu}:
        raise D6RuntimeError(f"compute: the process affinity must be exactly the selected CPU {cpu!r}")
    head, staging = _reserved(intent, authority), None
    root, results = intent.paths.source, intent.paths.results

    def record(status, stage, unit):
        sha, entries = ((head["journal_sha256"], head["journal_entries"]) if staging is None
                        else (staging.journal_sha256, staging.journal_entries))
        return dict(zip(STEP_KEYS, (status, stage, unit, sha, entries)))

    def denied(stage, unit):
        return admit(stage, unit) is not True

    if denied(authority.phases[0], "STAGING"):
        return record(PAUSED, authority.phases[0], "STAGING")
    staging = _open_compute(intent, authority, descriptor)
    for phase in authority.phases:
        if len(staging.stages) == len(d6.STAGES) or phase != d6.STAGES[len(staging.stages)]:
            raise D6RuntimeError(f"compute: signed phase {phase} is not the next open stage after {staging.stages}")
        if phase == "ALT":
            names = _pre_alt_names(staging)
            if d6.PRE_ALT_SEAL in names:
                d6.verify_pre_alt_seal(staging)
            else:
                if any(rel.startswith("ALT/") for rel in (*staging.committed, *staging.orphans)):
                    raise D6RuntimeError("compute: ALT partitions exist without an accepted PRE_ALT seal")
                if d6.PRE_ALT_REQUEST not in names:
                    if denied(phase, "PRE_ALT_REQUEST"):
                        return record(PAUSED, phase, "PRE_ALT_REQUEST")
                    _recover_request(staging, root)
                if denied(phase, "PRE_ALT_AUDIT"):
                    return record(PAUSED, phase, "PRE_ALT_AUDIT")
                seal = _audited(audit.audit_pre_alt, intent, authority).seal
                if denied(phase, "PRE_ALT_SEAL"):
                    return record(PAUSED, phase, "PRE_ALT_SEAL")
                d6.accept_pre_alt_seal(staging, seal)
        elif phase == "FINAL":
            state = d6._refresh(staging, with_candidate=True)
            if state["publication"] is not None:
                if denied(phase, "RECONCILE"):
                    return record(PAUSED, phase, "RECONCILE")
                d6.reconcile_publication(staging, results)
                continue
            if state["candidate"] is None:
                if denied(phase, "CANDIDATE"):
                    return record(PAUSED, phase, "CANDIDATE")
                d6.write_candidate(staging, root)
            if denied(phase, "ALT_AUDIT"):
                return record(PAUSED, phase, "ALT_AUDIT")
            receipt = _audited(audit.audit_alt, intent, authority).receipt
            if denied(phase, "PUBLISH"):
                return record(PAUSED, phase, "PUBLISH")
            d6.publish(staging, results, receipt)
            continue
        if denied(phase, "PHASE"):
            return record(PAUSED, phase, "PHASE")
        result = d6.run_phase(staging, phase, root, admit=admit)
        if not result["closed"]:
            return record(PAUSED, phase, result["next"])
    done = len(staging.stages)
    return record(DONE, d6.STAGES[done] if done < len(d6.STAGES) else None, None)


SYSTEMCTL, CGROOT = "/usr/bin/systemctl", "/sys/fs/cgroup"
LOCK_PATH, LOCK_FD = "/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock", 9
MANAGER = "/user.slice/user-{0}.slice/user@{0}.service"
SHOW_KEYS = ("Id", "InvocationID", "LoadState", "ActiveState", "SubState", "Result", "ControlGroup", "MainPID",
             "ExecMainCode", "ExecMainStatus")
TERMINAL = frozenset((("active", "exited"), ("failed", "failed"), ("inactive", "dead")))
EXIT_CODES = {"CLOSED": 0, "STOPPED": 1, "REFUSED": 2, "UNSETTLED": 3, "NOT_LAUNCHED": 4, "PAUSED": 5}
WORKER_SIGNALS = (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)
CLIENT_S, LAUNCH_S, POLL_S, FALLBACK_S = 30, 120, 1.0, 10.0
_WORD, _INVOCATION = re.compile(r"[a-z][a-z-]{0,31}"), re.compile(r"(?:[0-9a-f]{32})?")
_CGROUP = re.compile(r"(?:/[A-Za-z0-9_.:@-]{1,255}){1,32}")
Host = collections.namedtuple("Host", ("run", "read", "fstat", "stat", "ppid", "affinity", "statvfs", "clock",
                                       "sleep", "cgroot", "log", "callback"))


def _call(argv, *, timeout, env):
    """Bounded systemd client; close_fds keeps FD9 and every other non-stdio descriptor out of all descendants."""
    return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, close_fds=True, pass_fds=(),
                          env=env, timeout=timeout, check=False)


def _read(path):
    with open(path, "rb", buffering=0) as handle:
        return handle.read(COUNTER_MAX)


def _log(event, fields):
    """One fixed-key canonical metadata line on stdout; a closed stream never interrupts supervision."""
    with contextlib.suppress(OSError, ValueError):
        sys.stdout.write(d6.canonical_json({"event": event, **fields}).decode("ascii") + "\n")
        sys.stdout.flush()


def _callback(argv, *, timeout, env):
    """Run the bounded notification client and capture its combined response."""
    return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          close_fds=True, pass_fds=(), env=env, timeout=timeout, check=False)


HOST = Host(_call, _read, os.fstat, os.stat, os.getppid, os.sched_getaffinity, os.statvfs, time.monotonic_ns,
            time.sleep, CGROOT, _log, _callback)


def host_lock(host):
    """Prove the worker shell owns the exclusive host lock and this Python child has closed FD9."""
    pid = host.ppid()
    parent_fd = f"/proc/{pid}/fd/{LOCK_FD}"
    try:
        try:
            host.fstat(LOCK_FD)
        except OSError as exc:
            if exc.errno != errno.EBADF:
                raise
        else:
            raise D6RuntimeError("host lock: FD9 must be closed in the Python child")
        path = host.stat(LOCK_PATH, follow_symlinks=False)
        parent = host.stat(parent_fd)
        info = host.read(f"/proc/{pid}/fdinfo/{LOCK_FD}")
    except OSError as exc:
        raise D6RuntimeError(f"host lock: worker shell has no FD{LOCK_FD} on {LOCK_PATH}") from exc
    node = (path.st_dev, path.st_ino)
    mark = [b"FLOCK", b"ADVISORY", b"WRITE", b"%02x:%02x:%d" % (os.major(node[0]), os.minor(node[0]), node[1])]
    locks = [line.split()[2:5] + line.split()[6:7] for line in info.splitlines() if line.startswith(b"lock:")]
    if (pid <= 1 or not stat.S_ISREG(path.st_mode) or (parent.st_dev, parent.st_ino) != node or locks != [mark]):
        raise D6RuntimeError("host lock: the worker shell must hold the exclusive flock on FD9")


def _cgroup_of(data, unit):
    """Unified cgroup v2 path of a /proc/<pid>/cgroup record, inside this user's manager and ending in `unit`."""
    match = re.fullmatch(rb"0::(/[!-~]{1,4095})\n", data) if type(data) is bytes else None
    path = match[1].decode("ascii") if match else ""
    if (not _CGROUP.fullmatch(path) or {".", ".."} & set(path.split("/")) or not path.endswith(f"/{unit}")
            or not path.startswith(MANAGER.format(os.getuid()) + "/")):
        raise D6RuntimeError(f"cgroup: {unit} must run in its own unit of this user's systemd manager")
    return path


def _controllers(host):
    try:
        delegated = host.read(f"{host.cgroot}{MANAGER.format(os.getuid())}/cgroup.controllers").split()
    except OSError as exc:
        raise D6RuntimeError("cgroup: user manager controllers must be readable") from exc
    if b"memory" not in delegated:
        raise D6RuntimeError("cgroup: the user manager must be delegated the memory controller")
    return delegated


def _limits(root, plan, *, cpu_controller):
    """Check the signed memory limit and one-CPU quota where the manager delegates the CPU controller."""
    try:
        fd = os.open(root, _CG_FLAGS)
        try:
            memory = _small(fd, "memory.max")
            cpu = _small(fd, "cpu.max") if cpu_controller else None
        finally:
            os.close(fd)
    except (OSError, ValueError) as exc:
        raise D6RuntimeError("cgroup limits: memory.max and delegated cpu.max must be readable") from exc
    if memory != b"%d\n" % plan.memory_max_bytes or (cpu is not None and not re.fullmatch(rb"([1-9][0-9]{0,19}) \1\n", cpu)):
        raise D6RuntimeError("cgroup limits differ from the signed memory or delegated CPU quota")


def parse_show(data, name):
    """Closed `systemctl show` record of one unit: each requested key once, lower-case words, decimal integers."""
    lines = data.decode("ascii").split("\n")
    if lines.pop() != "":
        raise ValueError("systemctl show output is unterminated")
    fields = dict(line.split("=", 1) for line in lines)
    if len(fields) != len(lines) or set(fields) != set(SHOW_KEYS) or fields["Id"] != name:
        raise ValueError("systemctl show keys or unit Id differ")
    if (not all(_NUM.fullmatch(fields[key].encode()) for key in SHOW_KEYS[7:])
            or not all(_WORD.fullmatch(fields[key]) for key in SHOW_KEYS[2:6])
            or not _INVOCATION.fullmatch(fields["InvocationID"])
            or fields["ControlGroup"] and not _CGROUP.fullmatch(fields["ControlGroup"])):
        raise ValueError("systemctl show values are malformed")
    return {**fields, **{key: int(fields[key]) for key in SHOW_KEYS[7:]}}


def _terminal(fields):
    """Result once the main process is gone in a settled unit state; None while the unit may still run."""
    if fields["MainPID"] or (fields["ActiveState"], fields["SubState"]) not in TERMINAL:
        return None
    code, status, result = fields["ExecMainCode"], fields["ExecMainStatus"], fields["Result"]
    return "success" if (code, status, result) == (1, 0, "success") else f"{result}:{code}:{status}"


class _Unit:
    """Bind the leaf invocation and retain aggregate measurements in its dedicated parent slice."""

    def __init__(self, intent, host, env, cpu_controller):
        self.name, self.slice = _unit_name(intent, "compute"), _compute_slice(intent)
        self.plan, self.host, self.env = intent.plan, host, env
        group = MANAGER.format(os.getuid()) + f"/app.slice/{self.slice}"
        self.cgroup, self.root = f"{group}/{self.name}", host.cgroot + group
        self.cpu_controller = cpu_controller
        self.invocation, self.guard, self.sample_ok = None, None, False

    def ctl(self, *args, name=None):
        try:
            return self.host.run([SYSTEMCTL, "--user", *args, "--", name or self.name], timeout=CLIENT_S, env=self.env)
        except (OSError, subprocess.SubprocessError):
            return None

    def show(self):
        done = self.ctl("show", f"--property={','.join(SHOW_KEYS)}")
        try:
            return None if done is None or done.returncode else parse_show(done.stdout, self.name)
        except ValueError:
            return None

    def result(self):
        """Read a terminal result from the specific invocation and validate its cgroup path."""
        self.sample_ok = False
        fields = self.show()
        if fields is None or fields["LoadState"] != "loaded" or not fields["InvocationID"]:
            self.guard.lost.add("UNIT:UNREADABLE")
            return None
        terminal = _terminal(fields)
        if ((self.invocation is not None and fields["InvocationID"] != self.invocation)
                or (fields["ControlGroup"] != self.cgroup and not (terminal and not fields["ControlGroup"]))):
            self.guard.lost.add("UNIT:IDENTITY")
            return None
        if self.invocation is None:
            self.invocation = fields["InvocationID"]
            if fields["ControlGroup"]:
                try:
                    _limits(self.host.cgroot + self.cgroup, self.plan, cpu_controller=self.cpu_controller)
                except D6RuntimeError:
                    self.guard.lost.add("UNIT:LIMITS")
        self.sample_ok = True
        return terminal

    def sample(self):
        if not self.sample_ok:
            return Snapshot(False, {name: Reading(MISSING) for name in COUNTERS})
        return read_cgroup(self.root)

    def signal(self, who, signum):
        fields = self.show()
        if fields and fields["InvocationID"] == self.invocation and fields["ControlGroup"] == self.cgroup:
            self.ctl("kill", f"--kill-who={who}", f"--signal={signum}")


def _names(path, what):
    fd = d6._open_dir(path, what)
    try:
        return frozenset(os.listdir(fd))
    finally:
        os.close(fd)


def _private_roots(paths, *, include_runs=True):
    """Create this scope's private roots one nofollow same-filesystem part at a time."""
    for target in (paths.runs, paths.ledger) if include_runs else (paths.ledger,):
        parts = Path(target).relative_to(ROOT).parts
        if parts[:2] != ("logs", "stream-32-d6") or {".", ".."} & set(parts):
            raise D6RuntimeError("private roots: only this scope's staging and ledger roots are created")
        fd = d6._open_dir(ROOT, "worktree")
        try:
            for name in parts:
                try:
                    os.mkdir(name, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                else:
                    os.fsync(fd)
                child = d6._dir_at(fd, name, f"private root {name}")
                os.close(fd)
                fd = child
            st = os.fstat(fd)
            if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o077:
                raise D6RuntimeError(f"private roots: {target} must be a 0700 directory of this user")
        finally:
            os.close(fd)


def _staged(intent, descriptor):
    """Read-only live staging head, closed stages and tag presence; an absent tag is only {design_id, 0}."""
    if d6.design_tag(descriptor) not in _names(intent.paths.runs, "staging runs"):
        return {"journal_sha256": intent.authority.design_id, "journal_entries": 0}, (), False
    state = d6.inspect_staging(intent.paths.runs, descriptor)
    return {key: state[key] for key in ("journal_sha256", "journal_entries")}, tuple(state["stages"]), True


def _settle_gap(intent, status, live):
    """Finish a verified receipt gap from its own private bytes once the signed proof and live boundary match."""
    pending = status["pending_receipt"]
    if pending is None:
        raise D6RuntimeError("an unreconciled RUNNING reservation is open; no new compute is launched")
    held = pending["reservation"]
    proof = {"receipt_sha256": d6.sha256_hex(d6.canonical_json(pending)), "token": held["token"],
             "debit_us": pending["debit_us"], "remaining_us": pending["remaining_us"], **pending["journal"]}
    if not _same(proof, intent.body["resume"]) or not _same(pending["journal"], live):
        raise D6RuntimeError("receipt gap: the signed resume proof or the live staging boundary differs")
    settle(intent.paths.ledger, intent.authority.design_id, intent.plan, go_sha256=held["go_sha256"],
           token=held["token"], journal=pending["journal"], observation=pending["observation"])


def run_worker(path, intent_sha256, *, cpu=None, environ=os.environ, probe=git_head, host=HOST):
    """Native worker under the launcher's FD9: verify, reserve, launch once, hold until drained, settle once."""
    intent = load_intent(path, intent_sha256=intent_sha256, environ=environ, probe=probe)
    authority, descriptor = _execution(intent)
    plan, paths, design = intent.plan, intent.paths, authority.design_id
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C",
           **{key: value for key, value in _session(environ).items() if key != "CODEX_THREAD_ID"}}
    host_lock(host)
    _unused(intent)
    delegated = _controllers(host)
    _cgroup_of(host.read("/proc/self/cgroup"), _unit_name(intent, "worker"))
    unit = _Unit(intent, host, env, cpu_controller=b"cpu" in delegated)
    cpu = min(host.affinity(0)) if cpu is None else cpu
    argv = compute_argv(intent, cpu, affinity=host.affinity)
    before = unit.show()
    if before is None or before["LoadState"] != "not-found" or not read_cgroup(unit.root).removed:
        raise D6RuntimeError("compute unit: this token's service and accounting slice must be absent")
    _private_roots(paths)
    free_space(paths.runs, plan, statvfs=host.statvfs)
    if authority.resume is None and LEDGER_FILE not in _names(paths.ledger, "runtime ledger"):
        create_ledger(paths.ledger, design, plan)
    status, (live, stages, present) = ledger_status(paths.ledger, design, plan), _staged(intent, descriptor)
    signed = dict(zip(("journal_sha256", "journal_entries"), authority.resume or (design, 0)))
    if (not _same(live, signed) or (present and authority.resume is None) or len(stages) == len(d6.STAGES)
            or authority.phases[0] != d6.STAGES[len(stages)]):
        raise D6RuntimeError("live staging head differs from the signed fresh or resume journal")
    if status["running"] is not None:
        _settle_gap(intent, status, live)
    saved = {signum: signal.signal(signum, signal.SIG_IGN) for signum in WORKER_SIGNALS}
    try:
        running = reserve(paths.ledger, design, plan, go_sha256=authority.go_sha256, token=authority.token,
                          journal=live, resume=intent.body["resume"])
        host.log("RESERVED", {"token": authority.token, "seq": running["seq"], "cpu": cpu})
        return _supervise(intent, descriptor, unit, argv, cpu)
    finally:
        for signum, handler in saved.items():
            signal.signal(signum, handler)


def _supervise(intent, descriptor, unit, argv, cpu):
    """Launch once, retain FD9 and RUNNING until terminal and drained, then settle on the staged journal."""
    authority, host, token = intent.authority, unit.host, intent.authority.token
    unit.guard = guard = Guard(intent.plan, host.clock())
    not_launched = False
    try:
        launch_rc = host.run(argv, timeout=LAUNCH_S, env=unit.env).returncode
    except subprocess.SubprocessError:
        launch_rc = None
    except OSError:
        launch_rc, not_launched = None, True
    host.log("LAUNCH_RESULT", {"token": token, "returncode": launch_rc, "not_launched": not_launched})
    if not_launched:
        guard.lost.add("UNIT:NOT_LAUNCHED")
        guard.observe(host.clock(), read_cgroup(unit.root), "not-launched")
        verdict = guard.verdict()
        if verdict["drain"] is None:
            return {"status": "UNSETTLED", "token": token, "observation": verdict}
    else:
        if launch_rc != 0:
            guard.lost.add("UNIT:LAUNCH_UNCONFIRMED")

        def watch():
            return wait_for_unit(guard, result=unit.result, sample=unit.sample,
                                 affinity=lambda: check_affinity(unit.root, cpu, affinity=host.affinity),
                                 stop=lambda: unit.signal("main", "SIGTERM"), kill=lambda: unit.signal("all", "SIGKILL"),
                                 clock=host.clock, sleep=host.sleep, poll_s=POLL_S)

        verdict = watch()
        if verdict["drain"] is None:
            host.log("DRAIN_PENDING", {"token": token, "lost": verdict["lost"]})
        while verdict["drain"] is None:
            # ponytail: retain the lock while drain is unproven, require written reconciliation after operator recovery
            unit.signal("all", "SIGKILL")
            host.sleep(FALLBACK_S)
            verdict = watch()
    try:
        head, stages, _ = _staged(intent, descriptor)
        body, sha = settle(intent.paths.ledger, authority.design_id, intent.plan, go_sha256=authority.go_sha256,
                           token=token, journal=head, observation=verdict)
    except (d6.D6StagingError, OSError) as exc:
        return {"status": "UNSETTLED", "token": token, "reason": type(exc).__name__, "observation": verdict}
    if not not_launched:
        unit.ctl("stop")
        unit.ctl("stop", name=unit.slice)
    status = "NOT_LAUNCHED" if not_launched else "STOPPED"
    if verdict["success"]:
        status = "CLOSED" if authority.phases[-1] in stages else "PAUSED"
    return {"status": status, "token": token, "receipt_sha256": sha, "debit_us": body["debit_us"],
            "remaining_us": body["remaining_us"], **head, "measurement": verdict["status"], "drain": verdict["drain"]}


def run_compute_unit(path, intent_sha256, cpu, *, environ=os.environ, probe=git_head, host=HOST, signals=signal):
    """In-unit driver: prove this unit's cgroup and signed limits, then admit every gate and partition."""
    intent = load_intent(path, intent_sha256=intent_sha256, environ=environ, probe=probe)
    group = _cgroup_of(host.read("/proc/self/cgroup"), _unit_name(intent, "compute"))
    if Path(group).parent.name != _compute_slice(intent):
        raise D6RuntimeError("cgroup: compute must run below its dedicated accounting slice")
    plan, root = intent.plan, host.cgroot + group
    _limits(root, plan, cpu_controller=b"cpu" in _controllers(host))
    started, term = host.clock(), []
    signals.signal(signals.SIGTERM, lambda signum, frame: term.append(signum))

    def admit(stage, unit):
        """Deny on SIGTERM, the application deadline, any unreadable counter, CPU reserve, memory, OOM or disk."""
        readings = read_cgroup(root).readings
        if (term or host.clock() - started >= plan.app_wall_us * NS_PER_US
                or any(reading.status != PRESENT for reading in readings.values())):
            return False
        events = readings["memory.events"].value
        if (readings["cpu.stat"].value >= plan.reserve_us or readings["memory.peak"].value >= plan.memory_max_bytes
                or events["oom"] or events["oom_kill"]):
            return False
        try:
            free_space(intent.paths.runs, plan, statvfs=host.statvfs)
        except D6RuntimeError:
            return False
        return True

    return run_compute(intent, cpu, admit=admit, affinity=host.affinity)


CODEX, INTERNAL_ERROR = "/home/m53/.local/bin/codex", 70
EXIT_SCHEMA, NOTE_SCHEMA = "pca_info_online/d6/runtime-exit/1", "pca_info_online/d6/runtime-notification/1"
EXIT_KEYS = frozenset(("schema_version", "object", "token", "intent_sha256", "go_sha256", "design_id", "rc", "status",
                       "receipt_sha256"))
NOTE_KEYS = frozenset(("schema_version", "object", "token", "intent_sha256", "rc", "outcome", "reason", "codex_rc"))
EMPTY = {"running": None, "settled": [], "spent_us": 0}
NOTIFIED, FALLBACK = "QUEUE_REQUESTED", "MANUAL_FALLBACK"
NOTE_REASONS = ("NO_THREAD", "CALLBACK_TIMEOUT", "CALLBACK_ERROR", "CALLBACK_RC", "CALLBACK_REJECTED")
MODES = {"run": ("intent",), "check-status": ("intent",), "internal-prepare": ("intent", "intent-sha256"),
         "internal-run": ("intent", "intent-sha256"), "internal-finish": ("intent", "intent-sha256", "rc"),
         "internal-notify": ("intent", "intent-sha256", "rc"), "internal-compute": ("intent", "intent-sha256", "cpu")}
_INT, _REJECTED = re.compile(r"0|[1-9][0-9]{0,3}"), re.compile(rb"\b(?:warning|failed|rejected)\b", re.IGNORECASE)


def _client_env(environ):
    """Minimal systemd client environment of this user session, without the Codex thread."""
    session = _session(environ)
    return {"PATH": "/usr/bin:/bin", "LC_ALL": "C", **{key: session[key] for key in SESSION_KEYS[:2]}}


def _ledger_state(intent):
    """Revalidated ledger, receipts, pending receipt and head of this scope; None before the ledger file exists."""
    if not os.path.lexists(intent.paths.ledger / LEDGER_FILE):
        return None
    with _opened(intent.paths.ledger) as (dfd, rfd):
        return _check(dfd, rfd, intent.authority.design_id, intent.plan)


def _markers(intent, *, create):
    """Private 0700 terminal directory beside the ledger; only the EXIT step under FD9 creates it."""
    if create:
        _private_roots(intent.paths, include_runs=False)
    elif not os.path.lexists(intent.paths.ledger / MARKERS):
        return None
    root = d6._open_dir(intent.paths.ledger, "runtime ledger")
    try:
        if create:
            try:
                os.mkdir(MARKERS, 0o700, dir_fd=root)
            except FileExistsError:
                pass
            else:
                os.fsync(root)
        fd = d6._dir_at(root, MARKERS, "terminal markers")
    finally:
        os.close(root)
    st = os.fstat(fd)
    if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o077:
        os.close(fd)
        raise D6RuntimeError("terminal markers: a private 0700 directory of this user is required")
    return fd


def _commit(fd, name, data):
    """No-clobber 0600 record; the prior bytes of a token are kept and compared, never replaced."""
    prior = _private(fd, name, name, required=False)
    if prior is None:
        _store(fd, name, data, replace=False)
    return "WRITTEN" if prior is None else "KEPT" if prior == data else "DIFFERS"


def _unused(intent):
    """Refuse a token that already owns a terminal marker, a settled receipt or the RUNNING reservation."""
    token, state, fd, marked = intent.authority.token, _ledger_state(intent), _markers(intent, create=False), False
    if fd is not None:
        try:
            marked = f"{token}.exit" in os.listdir(fd)
        finally:
            os.close(fd)
    led = EMPTY if state is None else state[0]
    if marked or (led["running"] or {}).get("token") == token or any(e["token"] == token for e in led["settled"]):
        raise D6RuntimeError("repeated submission: this token already owns a terminal marker or ledger entry")


def submit(path, *, environ=os.environ, probe=git_head, host=HOST):
    """Public run: verified execution GO and unused token, then one bounded detached worker submission."""
    intent = load_intent(path, environ=environ, probe=probe)
    authority, _ = _execution(intent)
    _unused(intent)
    argv, env, not_launched = worker_argv(intent, environ=environ), _client_env(environ), False
    try:
        returncode = host.run(argv, timeout=LAUNCH_S, env=env).returncode
    except subprocess.SubprocessError:
        returncode = None
    except OSError:
        returncode, not_launched = None, True
    host.log("SUBMITTED", {"token": authority.token, "intent_sha256": intent.sha256, "returncode": returncode,
                           "not_launched": not_launched})
    if not_launched:
        return EXIT_CODES["NOT_LAUNCHED"]
    return 0 if returncode == 0 else EXIT_CODES["UNSETTLED"]


def prepare(path, intent_sha256, *, environ=os.environ, probe=git_head):
    """Read-only worker preflight before FD9: admitted intent, execution GO, session and an unused token."""
    intent = load_intent(path, intent_sha256=intent_sha256, environ=environ, probe=probe)
    _execution(intent)
    _session(environ)
    _unused(intent)
    return intent.authority.token


def _closed_phase(intent, descriptor, head):
    entries = head["journal_entries"]
    if entries == 0:
        return False
    directory = d6._open_dir(intent.paths.runs / d6.design_tag(descriptor) / "journal", "terminal journal")
    try:
        index = entries - 1
        data = d6._read_at(directory, f"{index:06d}.json", "terminal journal entry", d6.JOURNAL_MAX_BYTES)
    finally:
        os.close(directory)
    entry = _record(data, d6.JOURNAL_KEYS, "terminal journal entry")
    authority = intent.authority
    if (d6.sha256_hex(data) != head["journal_sha256"] or entry["design_id"] != authority.design_id
            or type(entry["index"]) is not int or entry["index"] != index or entry["stage"] not in d6.STAGES
            or entry["kind"] not in d6.JOURNAL_KINDS):
        raise D6RuntimeError("terminal journal entry: digest, index or lineage differs from the sealed receipt")
    return (entry["kind"], entry["stage"], entry["authority_sha256"]) == (
        "phase", authority.phases[-1], authority.go_sha256)


def _safe_status(intent, descriptor, rc, state, *, historical=False):
    """Match the exact token and GO to its reservation, or to the sealed receipt and terminal journal boundary."""
    authority = intent.authority
    status = next((name for name, code in EXIT_CODES.items() if code == rc), None)
    led, receipts = (EMPTY, []) if state is None else state[:2]
    owner = (authority.token, authority.go_sha256)
    current = led["running"] or {}
    running = (current.get("token"), current.get("go_sha256")) == owner
    sealed = next(((entry, body) for entry, body in zip(led["settled"], receipts) if entry["token"] == owner[0]), None)
    if status == "REFUSED" and current.get("token") != owner[0] and sealed is None:
        return status, None
    if (status == "UNSETTLED" and running
            or status == "UNSETTLED" and historical and sealed and sealed[0]["go_sha256"] == owner[1]):
        return status, None
    if sealed is None or sealed[0]["go_sha256"] != owner[1]:
        return None, None
    entry, body = sealed
    observed = body["observation"]
    if observed["result"] == "not-launched":
        expected = "NOT_LAUNCHED"
    elif observed["success"] and observed["status"] == MEASURED:
        expected = "CLOSED" if _closed_phase(intent, descriptor, body["journal"]) else "PAUSED"
    else:
        expected = "STOPPED"
    return (status, entry["receipt_sha256"]) if status == expected else (None, None)


def _exit_fields(intent):
    authority = intent.authority
    return {"schema_version": EXIT_SCHEMA, "object": "terminal_exit", "token": authority.token,
            "intent_sha256": intent.sha256, "go_sha256": authority.go_sha256, "design_id": authority.design_id}


def _exit_record(intent, descriptor, marker_fd, state):
    raw = _private(marker_fd, f"{intent.authority.token}.exit", "terminal marker", required=False)
    if raw is None:
        return None
    body = _record(raw, EXIT_KEYS, "terminal marker")
    rc = body["rc"]
    status, receipt = _safe_status(intent, descriptor, rc, state, historical=True) if type(rc) is int else (None, None)
    if status is None or not _same(body, {**_exit_fields(intent), "rc": rc, "status": status, "receipt_sha256": receipt}):
        raise D6RuntimeError("terminal marker: binding, status, rc or receipt differs")
    return body


def finish(path, intent_sha256, rc, *, environ=os.environ, probe=git_head, host=HOST):
    """Under the shell's FD9, publish the terminal record only when the ledger and journal justify the exit."""
    intent = load_intent(path, intent_sha256=intent_sha256, environ=environ, probe=probe)
    authority, descriptor = _execution(intent)
    host_lock(host)
    status, receipt = _safe_status(intent, descriptor, rc, _ledger_state(intent))
    marker = "UNSAFE"
    if status is not None:
        body = {**_exit_fields(intent), "rc": rc, "status": status, "receipt_sha256": receipt}
        fd = _markers(intent, create=True)
        try:
            marker = _commit(fd, f"{authority.token}.exit", d6.canonical_json(body))
        finally:
            os.close(fd)
    return {"token": authority.token, "rc": rc, "status": status, "marker": marker}


def notify(path, intent_sha256, rc, *, environ=os.environ, probe=git_head, host=HOST):
    """After FD9 release, request the fixed callback for a checked terminal record and store its outcome."""
    intent = load_intent(path, intent_sha256=intent_sha256, environ=environ, probe=probe)
    authority, descriptor = _execution(intent)
    token, thread = authority.token, environ.get("CODEX_THREAD_ID")
    name, fd = f"{token}.notify", _markers(intent, create=False)
    if fd is None:
        raise D6RuntimeError("notification requires a durable terminal marker")
    try:
        terminal = _exit_record(intent, descriptor, fd, _ledger_state(intent))
        if terminal is None or terminal["rc"] != rc:
            raise D6RuntimeError("notification requires this token's durable terminal marker and exact exit code")
        if _private(fd, name, name, required=False) is not None:
            return {"token": token, "rc": rc, "outcome": None, "reason": None, "record": "KEPT"}
        reason, codex_rc = "NO_THREAD", None
        if type(thread) is str and _SESSION.fullmatch(thread):
            argv = [CODEX, "queue", "--resume", "--thread", thread, "--message",
                    f"Stream 32-D6 worker terminal token={token} rc={rc}"]
            env = {"PATH": f"{os.path.dirname(CODEX)}:/usr/bin:/bin", "LC_ALL": "C",
                   **{key: environ[key] for key in ("HOME", *SESSION_KEYS[:2]) if type(environ.get(key)) is str}}
            try:
                done = host.callback(argv, timeout=CLIENT_S, env=env)
            except subprocess.TimeoutExpired:
                reason = "CALLBACK_TIMEOUT"
            except (OSError, subprocess.SubprocessError):
                reason = "CALLBACK_ERROR"
            else:
                codex_rc, output = done.returncode, done.stdout or b""
                ack = rb"(?m)^Queued message [0-9a-f-]{36} for thread " + re.escape(thread.encode()) + rb"\.$"
                reason = ("CALLBACK_RC" if codex_rc else "CALLBACK_REJECTED"
                          if _REJECTED.search(output) or not re.search(ack, output) else None)
        outcome = FALLBACK if reason else NOTIFIED
        body = {"schema_version": NOTE_SCHEMA, "object": "terminal_notification", "token": token,
                "intent_sha256": intent.sha256, "rc": rc, "outcome": outcome, "reason": reason, "codex_rc": codex_rc}
        record = _commit(fd, name, d6.canonical_json(body))
    finally:
        os.close(fd)
    return {"token": token, "rc": rc, "outcome": outcome, "reason": reason, "record": record}


def check_status(path, *, environ=os.environ, probe=git_head):
    """Read-only scoped state, with a verified exit record, ledger proof and callback fallback."""
    intent = load_intent(path, environ=environ, probe=probe)
    authority, descriptor = _execution(intent)
    token, state = authority.token, _ledger_state(intent)
    led, receipts, pending, _ = state or (EMPTY, [], None, None)
    status, rc, note = "NO_MARKER", None, None
    fd = _markers(intent, create=False)
    if fd is not None:
        try:
            try:
                terminal = _exit_record(intent, descriptor, fd, state)
                if terminal is not None:
                    status, rc = terminal["status"], terminal["rc"]
            except d6.D6StagingError:
                status = "INVALID_MARKER"
            try:
                raw = _private(fd, f"{token}.notify", "notification", required=False)
                if raw is not None:
                    body = _record(raw, NOTE_KEYS, "notification")
                    want = {"schema_version": NOTE_SCHEMA, "object": "terminal_notification", "token": token,
                            "intent_sha256": intent.sha256}
                    outcome, reason, codex_rc = body["outcome"], body["reason"], body["codex_rc"]
                    if (not _same({key: body[key] for key in want}, want)
                            or type(body["rc"]) is not int or not 0 <= body["rc"] <= 255
                            or (rc is not None and body["rc"] != rc)
                            or (codex_rc is not None and type(codex_rc) is not int)
                            or (outcome, reason, codex_rc) != (NOTIFIED, None, 0)
                            and not (outcome == FALLBACK and reason in NOTE_REASONS)):
                        raise D6RuntimeError("notification: binding, outcome or rc differs")
                    note = outcome
            except d6.D6StagingError:
                note = "INVALID"
        finally:
            os.close(fd)
    fallback = None if note == NOTIFIED and rc is not None else FALLBACK
    return {"token": token, "intent_sha256": intent.sha256, "status": status, "rc": rc,
            "running": None if led["running"] is None else led["running"]["token"],
            "receipt_gap": pending is not None, "proof": _proof(led, receipts), "notification": note,
            "remaining_us": intent.plan.total_us - led["spent_us"], "fallback": fallback}


def main(argv=None, *, environ=os.environ, probe=git_head, host=HOST):
    """Launcher CLI: exact `--flag value` shapes, one fixed-key stdout record and an EXIT_CODES return value."""
    argv = sys.argv[1:] if argv is None else list(argv)
    mode = argv[0] if argv and argv[0] in MODES else None
    try:
        flags, values = MODES.get(mode, ()), argv[1:]
        if mode is None or len(values) != 2 * len(flags) or values[::2] != [f"--{flag}" for flag in flags]:
            raise D6RuntimeError(f"usage: {' | '.join(MODES)} with exact --flag value pairs")
        args = dict(zip(flags, values[1::2]))
        sha, numbers = args.get("intent-sha256"), {key: args[key] for key in ("rc", "cpu") if key in args}
        if ((sha is not None and not d6._is_hex(sha)) or not all(map(_INT.fullmatch, numbers.values()))
                or int(numbers.get("rc", "0")) > 255):
            raise D6RuntimeError("usage: lower-case SHA-256 and a decimal rc 0..255 or CPU are required")
        path, rc, cpu = args["intent"], *(int(numbers[key]) if key in numbers else None for key in ("rc", "cpu"))
        kw = {"environ": environ, "probe": probe}
        if mode == "run":
            return submit(path, host=host, **kw)
        if mode == "check-status":
            host.log("STATUS", check_status(path, **kw))
        elif mode == "internal-prepare":
            host.log("PREFLIGHT", {"token": prepare(path, sha, **kw)})
        elif mode == "internal-run":
            result = run_worker(path, sha, host=host, **kw)
            host.log("RESULT", result)
            return EXIT_CODES[result["status"]]
        elif mode == "internal-finish":
            terminal = finish(path, sha, rc, host=host, **kw)
            host.log("TERMINAL", terminal)
            return 0 if terminal["marker"] == "WRITTEN" else EXIT_CODES["UNSETTLED"]
        elif mode == "internal-notify":
            host.log("NOTIFIED", notify(path, sha, rc, host=host, **kw))
        else:
            host.log("COMPUTE", run_compute_unit(path, sha, cpu, host=host, **kw))
        return 0
    except d6.D6StagingError as exc:
        host.log("REFUSED", {"mode": mode, "reason": str(exc)})
        return EXIT_CODES["REFUSED"]
    except Exception as exc:
        host.log("ERROR", {"mode": mode, "type": type(exc).__name__})
        return INTERNAL_ERROR


if __name__ == "__main__":
    sys.exit(main())
