import argparse
import hashlib
import io
import math
import multiprocessing as mp
import os
import re
import resource
import secrets
import signal
import stat
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

import numpy as np

from experiments import jepa_gaussian_state as json_codec
from experiments import jr_gaussian as authority
from experiments import jr_gaussian_state as st

POOLS = (1, 2, 4, 8)
ENV = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
       "MKL_CBWR": "COMPATIBLE", "PYTHONHASHSEED": "42", "MPLBACKEND": "Agg", "CUDA_VISIBLE_DEVICES": ""}
ADDITIVE = ("cpu_jobs", "cpu_seconds_total", "wall_seconds_total", "disk_bytes_total")
PART_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
LEDGER_NAME = re.compile(r"[0-9]{6}\.json\Z")
PROFILE_FIXTURE = {"n": 239, "max_train_days": 128, "max_train_steps": 2, "max_extract_days": 64,
                   "max_paths": 8, "path_horizon": 250, "batch_days": [64, 128, 256]}
CUTS = (None, "after_commit")


class Interrupted(RuntimeError):
    """Stop at a recoverable boundary after the active children have exited."""


class ExternalSignal(RuntimeError):
    def __init__(self, signum):
        super().__init__(f"received signal {signum}")
        self.signum = signum


class ReceiptRefused(st.StageCorrupt):
    """Indicate that the reservation lacks a trustworthy closing receipt."""


class Owner(NamedTuple):
    fd: int
    ident: str
    cgroup_fd: int
    pid: int | None = None


class RunGrant(NamedTuple):
    design_id: str
    run_sha256: str
    budget: dict
    roles: tuple
    root_fd: int
    rel: str
    owner: Owner
    resume_ok: bool
    source_view: dict | None = None


class Stage(NamedTuple):
    root_fd: int
    rel: str
    design_id: str


class WorkerResult(NamedTuple):
    exitcode: int | None
    drained: bool
    frames: tuple
    wall_ns: int


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


@contextmanager
def _directory(fd, path, *, create=False):
    child = st.open_dir(fd, path, create=create)
    try:
        yield child
    finally:
        os.close(child)


def _publish(fd, name, raw):
    temp = ".partial-" + secrets.token_hex(12)
    st.write_new(fd, temp, raw)
    try:
        os.link(temp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        os.fsync(fd)
    finally:
        os.unlink(temp, dir_fd=fd)
    os.fsync(fd)


def _pseudo(fd, name):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise st.StageCorrupt("cgroup metadata exceeds read cap")
    return raw.decode("ascii")


def _owner_valid(owner):
    if type(owner) is not Owner or type(owner.fd) is not int:
        raise st.NotGranted("owner lock is missing")
    try:
        pid = owner.pid if owner.pid is not None else os.getpid()
        if owner.pid is not None and owner.pid != os.getppid():
            raise st.NotGranted("FD9 owner is not the active parent wrapper")
        info = os.stat(f"/proc/{pid}/fd/{owner.fd}")
        with open(f"/proc/{pid}/fdinfo/{owner.fd}", encoding="ascii") as stream:
            lock = any(re.search(r"\bFLOCK\s+ADVISORY\s+WRITE\b", line) for line in stream if line.startswith("lock:"))
        if not stat.S_ISREG(info.st_mode) or owner.ident != f"{info.st_dev}:{info.st_ino}" or not lock:
            raise st.NotGranted("owner does not hold the granted exclusive lock")
    except OSError as error:
        raise st.NotGranted("owner lock is unavailable") from error


def _members(owner):
    return {int(pid) for pid in _pseudo(owner.cgroup_fd, "cgroup.procs").split()}


def _entry_drained(owner):
    expected = {os.getpid()}
    if owner.pid is not None:
        expected.add(owner.pid)
    if _members(owner) != expected:
        raise st.StageCorrupt("unit cgroup contains unaccounted members")


def _cpu_usec(owner):
    fields = dict(line.split() for line in _pseudo(owner.cgroup_fd, "cpu.stat").splitlines())
    value = int(fields["usage_usec"])
    if value < 0:
        raise st.StageCorrupt("invalid cgroup CPU counter")
    return value


def open_run(desc, signed_go, registration):
    """Validate the signed technical route and the wrapper's exclusive FD9."""
    granted = authority.authorize(desc, signed_go, registration)
    if any(os.environ.get(key) != value for key, value in ENV.items()):
        raise st.NotGranted("numerical worker environment differs from the technical route")
    cgroup = Path("/proc/self/cgroup").read_text(encoding="ascii").strip().removeprefix("0::")
    if not re.fullmatch(r"/user\.slice/.+/jepa-jr-qual-[0-9a-f-]{36}\.service", cgroup):
        raise st.NotGranted("technical execution requires the authorized systemd cgroup")
    view = f"/var/tmp/jepa-jr-{desc['run_id']}/sources"
    if os.environ.get("JR_SOURCE_VIEW") != view or not Path(__file__).resolve().is_relative_to(view):
        raise st.NotGranted("runtime must import from the verified private source view")
    cgroup_fd = st.open_root("/sys/fs/cgroup" + cgroup)
    try:
        if Path("/proc/self/fd/9").exists():
            raise st.NotGranted("the numerical supervisor must not inherit FD9")
        owner = Owner(9, os.environ.get("JR_FD9_ID", ""), cgroup_fd, os.getppid())
        _owner_valid(owner)
        _entry_drained(owner)
        root_fd = st.open_root(registration["worktree"])
    except BaseException:
        os.close(cgroup_fd)
        raise
    rel = f"logs/jepa-gaussian-repair/qual/{desc['review_id']}/{desc['run_id']}"
    return RunGrant(granted["design_id"], granted["run_sha256"], granted["budget"], granted["roles"],
                    root_fd, rel, owner, desc["resume"], {"root": view, "sources": desc["sources"]})


def _attest_modules(view):
    root = Path(view["root"])
    expected = view["sources"]
    fd = st.open_root(str(root))
    attested = {}
    try:
        for resident, module in tuple(sys.modules.items()):
            spec = getattr(module, "__spec__", None)
            name = getattr(spec, "name", None) if resident in ("__main__", "__mp_main__") else resident
            if name is None or name.split(".", 1)[0] not in authority.LOCAL_PACKAGES:
                continue
            path = name.replace(".", "/")
            origin = getattr(spec, "origin", None)
            if origin is None:
                paths = getattr(module, "__path__", None)
                if (paths is None or not any(source.startswith(path + "/") for source in expected)
                        or {Path(item).resolve(strict=True) for item in paths} != {root / path}):
                    raise st.StageCorrupt(f"unexpected namespace origin for {name}")
                continue
            file = Path(origin).resolve(strict=True)
            if (not file.is_relative_to(root) or file != Path(origin)
                    or getattr(module, "__file__", None) != origin):
                raise st.StageCorrupt(f"project module {name} has an origin outside its pinned view")
            rel = file.relative_to(root).as_posix()
            if rel not in (path + ".py", path + "/__init__.py") or rel not in expected:
                raise st.StageCorrupt(f"project module {name} is absent from the source seal")
            digest = _sha(st.read_regular(fd, rel, 4 * 2**20))
            if digest != expected[rel]:
                raise st.StageCorrupt(f"project module {name} differs from its pinned source")
            attested[name] = {"path": rel, "sha256": digest}
    except (OSError, RuntimeError) as error:
        raise st.StageCorrupt("project module origin could not be attested") from error
    finally:
        os.close(fd)
    return attested


def _verified_worker_modules(view, modules):
    if view is None:
        if modules is not None:
            raise ReceiptRefused("unexpected module attestation")
        return
    if type(modules) is not dict or not {"experiments.jr_gaussian_runtime", "experiments.jr_gaussian_data"} <= modules.keys():
        raise ReceiptRefused("worker omitted required project modules")
    for name, item in modules.items():
        path = name.replace(".", "/")
        rel = item.get("path") if type(item) is dict else None
        if (name.split(".", 1)[0] not in authority.LOCAL_PACKAGES or rel not in (path + ".py", path + "/__init__.py")
                or rel not in view["sources"] or item != {"path": rel, "sha256": view["sources"][rel]}):
            raise ReceiptRefused("worker reported a project module outside the source seal")


class Ledger:
    def __init__(self, fd, grant):
        _owner_valid(grant.owner)
        self.fd = fd
        self.grant = grant
        self.records = []
        self.head = None
        with _directory(fd, "ledger", create=True) as log:
            entries = sorted(name for name in os.listdir(log) if not name.startswith(".partial-"))
            for sequence, name in enumerate(entries, 1):
                if not LEDGER_NAME.fullmatch(name) or name != f"{sequence:06}.json":
                    raise st.StageCorrupt("ledger file sequence is not canonical")
                raw = st.read_regular(log, name, 65536)
                entry = st.loads(raw)
                if (entry["sequence"] != sequence or entry["previous"] != self.head
                        or entry["run_sha256"] != grant.run_sha256):
                    raise st.StageCorrupt("ledger chain mismatch")
                self.records.append(entry)
                self.head = _sha(raw)

    def append(self, kind, **fields):
        _owner_valid(self.grant.owner)
        sequence = len(self.records) + 1
        entry = {**fields, "kind": kind, "sequence": sequence, "previous": self.head,
                 "run_sha256": self.grant.run_sha256}
        raw = st.dumps(entry)
        with _directory(self.fd, "ledger") as log:
            try:
                _publish(log, f"{sequence:06}.json", raw)
            except FileExistsError as error:
                raise st.StageGap("another writer advanced the ledger") from error
        self.records.append(entry)
        self.head = _sha(raw)
        return entry

    def __call__(self, phase):
        _owner_valid(self.grant.owner)
        if phase not in st.PHASES:
            raise st.AuthorityRefused("phase outside the technical route")
        if any(task not in self.closed() for task in self.reserved()):
            raise st.StageGap("unit has unclosed reservations")

    def reserved(self):
        return {r["task_id"]: r for r in self.records if r["kind"] == "RESERVE"}

    def closed(self):
        return {r["task_id"]: r for r in self.records if r["kind"] == "CLOSE"}

    def reserve(self, phase, size):
        self(phase)
        if type(size) is not int or size < 0:
            raise st.StageCorrupt("invalid disk reservation")
        used = sum(r["cost"]["disk_bytes_total"] for r in self.reserved().values())
        used += sum(r["bytes"] for r in self.records if r["kind"] == "DISK")
        if used + size > self.grant.budget["disk_bytes_total"] or size > _disk_free(self.fd):
            raise st.NotGranted("DISK_SATURATED")
        self.append("DISK", phase=phase, bytes=size)


def _disk_free(fd):
    space = os.fstatvfs(fd)
    return space.f_frsize * space.f_bavail


def _limits(budget):
    if (type(budget) is not dict or set(budget) != authority.BUDGET
            or any(type(v) is not int or v < 0 for v in budget.values()) or budget["gpus"] != 0):
        raise st.NotGranted("invalid technical budget")
    return budget


def _task_id(task):
    return st.digest({k: v for k, v in task.items() if k not in ("cost", "inject")})


def reserve_task(ledger, limits, task):
    """Record a conservative reservation before starting a worker."""
    limits, cost = _limits(limits), _limits(task["cost"])
    if not all(cost[k] > 0 for k in authority.BUDGET - {"gpus"}) or cost["cpu_jobs"] != 1:
        raise st.NotGranted("invalid worker reservation")
    limits = {k: min(v, ledger.grant.budget[k]) for k, v in limits.items()}
    active, closed = ledger.reserved(), ledger.closed()
    task_id = _task_id(task)
    if task_id in active:
        raise st.StageGap("task already reserved")
    held = {k: sum(item["cost"][k] for item in active.values()) for k in ADDITIVE}
    held["disk_bytes_total"] += sum(r["bytes"] for r in ledger.records if r["kind"] == "DISK")
    memory = sum(item["cost"]["ram_bytes"] for key, item in active.items() if key not in closed)
    if (any(held[k] + cost[k] > limits[k] for k in ADDITIVE)
            or memory + cost["ram_bytes"] > limits["ram_bytes"]
            or cost["wall_seconds_per_unit"] > limits["wall_seconds_per_unit"]):
        raise st.NotGranted("BUDGET_EXHAUSTED")
    if cost["disk_bytes_total"] > _disk_free(ledger.fd):
        raise st.NotGranted("DISK_SATURATED")
    for key in ("phase", "role"):
        if key not in task:
            raise st.StageCorrupt("task misses phase or role")
    authority.phase_grant(task["phase"], task["role"])
    if task["role"] not in ledger.grant.roles:
        raise st.NotGranted("role is missing from grant")
    return ledger.append("RESERVE", task_id=task_id, attempt=1, nonce=secrets.token_hex(16),
                         phase=task["phase"], role=task["role"], cost=cost, coordinates=_coordinates(task))


def _file_entry(name, schema, raw):
    if (type(name) is not str or not PART_NAME.fullmatch(name) or name == "manifest.json"
            or not name.endswith((".npy", ".json"))):
        raise st.PathRefused("invalid relative shard filename")
    if type(schema) is not str or not schema or type(raw) is not bytes or len(raw) > st.PARTITION_CAP:
        raise st.StageCorrupt("invalid shard payload")
    return {"path": name, "schema": schema, "size": len(raw), "sha256": _sha(raw)}


def collect_receipt(reservation, result, source_view=None):
    """Verify a byte-framed worker result and its reservation identity."""
    if type(result) is not WorkerResult or result.exitcode != 0 or result.drained is not True or not result.frames:
        raise ReceiptRefused("worker failed, left live members, or produced no receipt")
    try:
        header = st.loads(result.frames[0])
        files = header["files"]
        expected = ("task_id", "attempt", "nonce")
        if any(header[k] != reservation[k] for k in expected):
            raise ReceiptRefused("worker receipt does not bind reservation")
        if header["coordinates"] != reservation["coordinates"]:
            raise ReceiptRefused("worker seed coordinates differ from the reservation")
        modules = header.get("modules")
        _verified_worker_modules(source_view, modules)
        if type(files) is not list or not 1 <= len(files) <= 16 or len(files) != len(result.frames) - 1:
            raise ReceiptRefused("worker receipt partition count mismatch")
        if (type(header["cpu_ns"]) is not int or header["cpu_ns"] < 0 or result.wall_ns < 0
                or result.wall_ns > reservation["cost"]["wall_seconds_per_unit"] * 10**9
                or header["cpu_ns"] > reservation["cost"]["cpu_seconds_total"] * 10**9):
            raise ReceiptRefused("worker time exceeds its reservation")
        payloads = {}
        previous = ""
        for entry, payload in zip(files, result.frames[1:], strict=True):
            path, schema = entry["path"], entry["schema"]
            if path <= previous or entry != _file_entry(path, schema, payload):
                raise ReceiptRefused("worker bytes or ordering differ from receipt")
            payloads[path] = schema, payload
            previous = path
        if sum(len(raw) for _, raw in payloads.values()) > min(reservation["cost"]["disk_bytes_total"], st.PARTITION_CAP):
            raise ReceiptRefused("worker partition exceeds its byte reservation")
    except (KeyError, TypeError, st.PathRefused, st.StageCorrupt) as error:
        if isinstance(error, ReceiptRefused):
            raise
        raise ReceiptRefused("invalid worker receipt schema") from error
    return {"payloads": payloads, "cpu_ns": header["cpu_ns"], "wall_ns": result.wall_ns, "modules": modules}


def _shard_path(phase, task_id, attempt):
    if (phase not in ("QUAL", "PROFILE") or type(task_id) is not str or not st.SHA256.fullmatch(task_id)
            or type(attempt) is not int or not 1 <= attempt <= 9999):
        raise st.StageCorrupt("invalid shard identity")
    return f"_shards/{phase}/{task_id}/a{attempt:04}"


def _read_shard(fd, phase, task_id, attempt, design_id, coordinates, source_view=None):
    path = _shard_path(phase, task_id, attempt)
    raw = st.read_regular(fd, f"{path}/manifest.json", 65536)
    manifest = st.loads(raw)
    if ((manifest["phase"], manifest["task_id"], manifest["attempt"], manifest["design_id"])
            != (phase, task_id, attempt, design_id)):
        raise st.StageCorrupt("sealed shard identity differs")
    if manifest.get("coordinates") != coordinates:
        raise st.StageCorrupt("sealed shard seed coordinates differ from the reservation")
    _verified_worker_modules(source_view, manifest.get("modules"))
    previous, size = "", 0
    for entry in manifest["files"]:
        name = entry["path"]
        if not PART_NAME.fullmatch(name) or name <= previous or name == "manifest.json":
            raise st.StageCorrupt("sealed shard paths are invalid")
        payload = st.read_regular(fd, f"{path}/{name}", entry["size"])
        if entry != _file_entry(name, entry["schema"], payload):
            raise st.StageCorrupt("sealed shard bytes differ")
        previous, size = name, size + len(payload)
    if not manifest["files"] or size > st.PARTITION_CAP:
        raise st.StageCorrupt("invalid sealed shard size")
    with _directory(fd, path) as folder:
        if set(os.listdir(folder)) != {"manifest.json", *(entry["path"] for entry in manifest["files"])}:
            raise st.StageCorrupt("sealed shard contains an unlisted entry")
    return {**manifest, "manifest_sha256": _sha(raw)}


def commit_shard(stage, expected, payloads, *, source_view=None, modules=None):
    """Publish a complete immutable shard inside an attested QUAL root."""
    if type(stage) is not Stage or not st.in_qual(stage.rel):
        raise st.PathRefused("shard path is outside the technical root")
    files = [_file_entry(name, *parts) for name, parts in sorted(payloads.items())]
    if not files or sum(entry["size"] for entry in files) > st.PARTITION_CAP:
        raise st.StageCorrupt("invalid shard size")
    phase, task_id, attempt = (expected[k] for k in ("phase", "task_id", "attempt"))
    authority.phase_grant(phase, expected["role"])
    path = _shard_path(phase, task_id, attempt)
    doc = {"phase": phase, "role": expected["role"], "task_id": task_id, "attempt": attempt,
           "design_id": stage.design_id, "files": files, "coordinates": expected["coordinates"]}
    _verified_worker_modules(source_view, modules)
    if modules is not None:
        doc["modules"] = modules
    raw = st.dumps(doc)
    fd = st.open_qual(stage.root_fd, stage.rel)
    try:
        directory, _, leaf = path.rpartition("/")
        with _directory(fd, directory, create=True) as parent:
            try:
                os.mkdir(leaf, mode=0o700, dir_fd=parent)
            except FileExistsError as error:
                raise st.StageGap("shard attempt already exists") from error
            with _directory(parent, leaf) as child:
                for name, (_, payload) in sorted(payloads.items()):
                    st.write_new(child, name, payload)
                _publish(child, "manifest.json", raw)
            os.fsync(parent)
        return _read_shard(fd, phase, task_id, attempt, stage.design_id, expected["coordinates"], source_view)
    finally:
        os.close(fd)


def _npy(array):
    buffer = io.BytesIO()
    np.lib.format.write_array(buffer, np.ascontiguousarray(array), version=(1, 0), allow_pickle=False)
    return buffer.getvalue()


def _seed_keys(task, part):
    from experiments import jr_gaussian_data as data

    role, ordinal, _, _, family = part
    network = 901 if task["kind"] == "rows" else 0
    prefix = [data.TAG, data.QUAL_ROOT, task["phase"], role, data.QUAL_FIT, network, family or "NONE", ordinal]
    return [prefix + [purpose] for purpose in (("rows", "shift") if family else ("rows",))]


def _coordinate(part, keys):
    _, root, stage, role, fit, network, family, ordinal, _ = keys[0]
    return {"stage": stage, "root": root, "role": role, "fit": fit, "network": network,
            "family": None if family == "NONE" else family, "ordinal": ordinal, "days": part[2], "tau": part[3],
            "seed_key_sha256": {key[-1]: _sha(st.dumps(key)[:-1]) for key in keys}}


def _coordinates(task):
    return [_coordinate(part, _seed_keys(task, part)) for part in task["parts"]]


def _rows(task):
    from experiments import jr_gaussian_data as data

    part, = task["parts"]
    keys = _seed_keys(task, part)
    rows = data._rng(data.seed_words(keys[0])).standard_normal((part[2], 32))
    return {"x.npy": ("jepa_gaussian_repair/qual_rows/1", _npy(rows.reshape(-1)))}, [_coordinate(part, keys)]


def _draw(task):
    from experiments import jr_gaussian_data as data

    payloads, coordinates = {}, []
    for i, part in enumerate(task["parts"]):
        role, ordinal, days, tau, family = part
        fixture = data.QualGrant("QUAL", data.QUAL_ROOT, role, days, tau)
        keys = []
        rows, shift = data.draw(fixture, data.QUAL_FIT, family, ordinal, seed_trace=keys)
        coordinates.append(_coordinate(part, keys))
        payloads[f"x{i:02}.npy"] = ("jepa_gaussian_repair/qual_rows/1", _npy(rows.reshape(-1)))
        if shift is not None:
            payloads[f"delta{i:02}.npy"] = ("jepa_gaussian_repair/qual_delta/1", _npy(shift))
    return payloads, coordinates


def qual_descriptors(kind, cost, *, inject=None):
    """Make deterministic task descriptors over the bounded technical fixtures."""
    if inject not in CUTS:
        raise st.NotGranted("interruption hook outside the technical exercise")
    if kind == "rows":
        descriptors = [("QUAL_CHECK", i, 16, 1, None) for i in range(8)]
    elif kind == "draw":
        from experiments import jr_gaussian_data as data

        descriptors = [(role, 0, days, 1, None) for role, days in data.QUAL_DAYS.items()]
        descriptors += [("QUAL_SCAN_NULL", i, 32, 1, None) for i in range(data.QUAL_SCAN["QUAL_SCAN_NULL"])]
        descriptors += [("QUAL_SCAN_SHIFT", i, 32, 16, family) for family in data.historical.FAMILIES
                        for i in range(data.QUAL_SCAN["QUAL_SCAN_SHIFT"])]
    else:
        raise st.NotGranted("unknown QUAL workload")
    return [{"kind": kind, "phase": "QUAL", "role": "QUAL_CHECK", "ordinal": i,
             "parts": [list(part) for part in descriptors[i::8]], "cost": dict(cost),
             "inject": inject if i == 0 else None} for i in range(8)]


def _validate_task(task, grant):
    if type(task) is not dict or set(task) != {"kind", "phase", "role", "ordinal", "parts", "cost", "inject"}:
        raise st.NotGranted("invalid task descriptor")
    kind, phase, role = (task[k] for k in ("kind", "phase", "role"))
    authority.phase_grant(phase, role)
    if (phase != "QUAL" or role != "QUAL_CHECK" or role not in grant.roles or task["inject"] not in CUTS
            or type(task["ordinal"]) is not int or not 0 <= task["ordinal"] < 8):
        raise st.NotGranted("task exceeds technical role or phase")
    if kind == "rows":
        if task["parts"] != [[role, task["ordinal"], 16, 1, None]]:
            raise st.NotGranted("row partition exceeds the QUAL fixture")
    elif kind == "draw":
        from experiments import jr_gaussian_data as data

        if task["parts"] != qual_descriptors(kind, task["cost"])[task["ordinal"]]["parts"]:
            raise st.NotGranted("draw parts differ from the frozen fixture partition")
        for part_role, ordinal, days, tau, family in task["parts"]:
            authority.phase_grant(phase, part_role)
            if part_role not in grant.roles:
                raise st.NotGranted("draw role is outside the grant")
            fixture = data.QualGrant("QUAL", data.QUAL_ROOT, part_role, days, tau)
            data._scope(fixture, data.QUAL_FIT, family, ordinal)
    else:
        raise st.NotGranted("worker kernel is not a technical fixture")
    _limits(task["cost"])


def _worker(connection, request):
    start = time.process_time_ns()
    with connection:
        doc = st.loads(request)
        task = doc["task"]
        view = doc.get("source_view")
        if view is not None:
            _attest_modules(view)
        payloads, coordinates = {"rows": _rows, "draw": _draw}[task["kind"]](task)
        entries = [_file_entry(name, *item) for name, item in sorted(payloads.items())]
        header = {**doc["binding"], "files": entries, "coordinates": coordinates,
                  "cpu_ns": time.process_time_ns() - start}
        if view is not None:
            header["modules"] = _attest_modules(view)
            header["cpu_ns"] = time.process_time_ns() - start
        connection.send_bytes(st.dumps(header))
        for name in sorted(payloads):
            connection.send_bytes(payloads[name][1])


def _start(context, task, reservation, source_view=None):
    reader, writer = context.Pipe(duplex=False)
    binding = {key: reservation[key] for key in ("nonce", "task_id", "attempt")}
    request = st.dumps({"task": task, "binding": binding, "source_view": source_view})
    process = context.Process(target=_worker, args=(writer, request))
    start = time.monotonic_ns()
    try:
        process.start()
    except BaseException:
        reader.close()
        raise
    finally:
        writer.close()
    return process, reader, start, reservation


def _receive(slot):
    process, reader, start, reservation = slot
    deadline = start + reservation["cost"]["wall_seconds_per_unit"] * 10**9
    cap = min(reservation["cost"]["disk_bytes_total"], st.PARTITION_CAP)
    frames, remaining = [], cap
    while len(frames) <= 16 and reader.poll(max(0, deadline - time.monotonic_ns()) / 10**9):
        try:
            frame = reader.recv_bytes(maxlength=max(1, remaining) if frames else 65536)
        except EOFError:
            break
        except OSError as error:
            raise ReceiptRefused("worker frame exceeds its budget") from error
        if frames:
            remaining -= len(frame)
        frames.append(frame)
    process.join(max(0, deadline - time.monotonic_ns()) / 10**9)
    return WorkerResult(process.exitcode, not process.is_alive(), tuple(frames), time.monotonic_ns() - start)


def _reap(slots):
    for process, _, _, _ in slots:
        if process.is_alive():
            process.terminate()
    for process, reader, _, _ in slots:
        reader.close()
        process.join(1)
        if process.is_alive():
            process.kill()
            process.join()
        process.close()


def _close_verified(ledger, reservation, shard, *, reconciled, receipt=None):
    ledger.append("CLOSE", task_id=reservation["task_id"], attempt=reservation["attempt"],
                  manifest_sha256=shard["manifest_sha256"], reconciled=reconciled,
                  worker_cpu_ns=receipt["cpu_ns"] if receipt else None,
                  worker_wall_ns=receipt["wall_ns"] if receipt else None)


def _recover(ledger, stage, planned):
    known, closed = ledger.reserved(), ledger.closed()
    done = {}
    for task_id, r in known.items():
        if task_id not in planned and task_id not in closed:
            raise st.StageGap("a previous unresolved reservation belongs to another task set")
        if task_id not in planned:
            continue
        if planned[task_id]["cost"] != r["cost"]:
            raise st.StageCorrupt("reserved task budget changed")
        if r.get("coordinates") != _coordinates(planned[task_id]):
            raise st.StageCorrupt("reserved seed coordinates changed")
        args = (ledger.fd, r["phase"], task_id, r["attempt"], stage.design_id, r["coordinates"], ledger.grant.source_view)
        try:
            shard = _read_shard(*args)
        except FileNotFoundError as error:
            if task_id in closed:
                raise st.StageCorrupt("closed shard is missing") from error
            raise st.StageGap("unreceipted reservation requires reconciliation") from error
        if task_id in closed:
            if closed[task_id]["manifest_sha256"] != shard["manifest_sha256"]:
                raise st.StageCorrupt("shard digest conflicts with the closure")
        else:
            _close_verified(ledger, r, shard, reconciled=True)
        done[task_id] = shard
    return done


def _run_waves(grant, ledger, stage, pending, done, workers):
    context = mp.get_context("spawn")
    while pending:
        split = next((i for i, t in enumerate(pending[:workers]) if t["inject"]), workers)
        size = max(1, split)
        wave, pending = pending[:size], pending[size:]
        slots = []
        try:
            for task in wave:
                reservation = reserve_task(ledger, grant.budget, task)
                slots.append(_start(context, task, reservation, grant.source_view))
            for task, slot in zip(wave, slots, strict=True):
                r = slot[3]
                result = _receive(slot)
                receipt = collect_receipt(r, result, grant.source_view)
                _owner_valid(grant.owner)
                if grant.source_view is None:
                    shard = commit_shard(stage, r, receipt["payloads"])
                else:
                    _attest_modules(grant.source_view)
                    shard = commit_shard(stage, r, receipt["payloads"], source_view=grant.source_view,
                                         modules=receipt["modules"])
                if task["inject"] == "after_commit":
                    raise Interrupted("injected boundary after shard commit")
                _close_verified(ledger, r, shard, reconciled=False, receipt=receipt)
                done[r["task_id"]] = shard
        finally:
            _reap(slots)


def _execute_tasks(grant, descriptors, workers, device, resume, exercise):
    if (type(grant) is not RunGrant or type(device) is not str or device != "cpu"
            or type(workers) is not int or workers not in POOLS or type(resume) is not bool
            or (resume and not grant.resume_ok)):
        raise st.NotGranted("CPU route, worker count or resume outside the authorized scope")
    if not st.in_qual(grant.rel) or not st.SHA256.fullmatch(grant.design_id):
        raise st.NotGranted("technical output root or design is invalid")
    _owner_valid(grant.owner)
    _entry_drained(grant.owner)
    planned = {}
    for task in descriptors:
        _validate_task(task, grant)
        key = _task_id(task)
        if key in planned:
            raise st.StageCorrupt("duplicate task coordinate")
        planned[key] = task
    if not planned:
        raise st.NotGranted("empty task set")
    stage = Stage(grant.root_fd, grant.rel, grant.design_id)
    fd = st.open_qual(grant.root_fd, grant.rel, create=True)
    try:
        ledger = Ledger(fd, grant)
        if ledger.records and not resume:
            raise st.StageGap("task state already exists without a resume request")
        done = _recover(ledger, stage, planned) if resume else {}
        start = _cpu_usec(grant.owner)
        if len(done) != len(planned):
            ledger.append("OPEN", phase="QUAL", cpu_usec=start, start_ns=time.monotonic_ns(), workers=workers)
            operation = "BOOK"
            try:
                pending = [t for key, t in planned.items() if key not in done]
                try:
                    _run_waves(grant, ledger, stage, pending, done, workers)
                except Interrupted:
                    if not exercise or not grant.resume_ok:
                        raise
                    ledger.append("INJECTION", phase="QUAL", boundary="after_commit", cpu_usec=_cpu_usec(grant.owner))
                    done = _recover(ledger, stage, planned)
                    _run_waves(grant, ledger, stage,
                               [t for key, t in planned.items() if key not in done], done, workers)
            except BaseException:
                operation = "INTERRUPT"
                raise
            finally:
                end = _cpu_usec(grant.owner)
                if end < start:
                    raise st.StageCorrupt("cgroup CPU counter moved backwards")
                ledger.append(operation, phase="QUAL", cpu_usec=end, cpu_delta_us=end - start)
        shards = [done[key] for key in sorted(done)]
        return {"status": "COMPLETE", "listing_sha256": st.digest(shards), "shards": shards,
                "reconciled": sum(r["reconciled"] for r in ledger.closed().values())}
    finally:
        os.close(fd)


def run_tasks(grant, descriptors, *, workers, device, resume):
    """Run deterministic, parent-accounted technical shards in a bounded CPU pool."""
    return _execute_tasks(grant, descriptors, workers, device, resume, exercise=False)


def compare_scan(reference, candidate, threshold):
    """Require numerical agreement and classify genuine near-threshold splits."""
    from experiments.jr_gaussian_data import NumericUnsafe

    a, b = np.asarray(reference["W"]), np.asarray(candidate["W"])
    if (a.ndim != 2 or a.shape != b.shape or min(a.shape) < 1 or a.dtype != np.float64 or b.dtype != np.float64
            or not math.isfinite(threshold) or not np.isfinite(a).all() or not np.isfinite(b).all()):
        raise NumericUnsafe("invalid finite float64 scan")
    near = np.minimum(np.abs(a - threshold), np.abs(b - threshold)) <= max(1e-10, 1e-8 * abs(threshold))
    if np.any(~np.isclose(a, b, atol=1e-10, rtol=1e-10)):
        raise NumericUnsafe("scan difference outside numerical tolerance")
    hits = []
    for scores, claimed in ((a, reference["first"]), (b, candidate["first"])):
        ge = scores >= threshold
        first = np.where(ge.any(axis=1), ge.argmax(axis=1) + 1, -1)
        if not np.array_equal(first, claimed):
            raise NumericUnsafe("first crossing does not follow the GE rule")
        hits.append(first)
    splits = hits[0] != hits[1]
    changed = (a >= threshold) != (b >= threshold)
    if np.any(splits & np.any(changed & ~near, axis=1)):
        raise NumericUnsafe("first crossing changed outside the threshold guard")
    return {"near_threshold_paths": int(np.count_nonzero(near.any(axis=1))),
            "flagged_splits": int(np.count_nonzero(splits)), "max_abs": float(np.max(np.abs(a - b)))}


_EPOCH = re.compile(r"epoch-([0-9]{8})\Z")
_CHECKPOINT_ARRAY = re.compile(r"[a-f0-9]{64}\.npy\Z")
_CHECKPOINT_TEMP = re.compile(r"\.partial-[a-f0-9]{24}\Z")


class NpyJsonCheckpoint:
    def __init__(self, fd):
        self.fd = fd

    def _epochs(self):
        sealed, pending, retired = [], [], []
        for name in sorted(os.listdir(self.fd)):
            if name.startswith(".retired-") and _EPOCH.fullmatch(name.removeprefix(".retired-")):
                retired.append(name)
                continue
            if not _EPOCH.fullmatch(name):
                raise st.StageCorrupt("checkpoint root contains an unexpected entry")
            with _directory(self.fd, name) as folder:
                entries = set(os.listdir(folder))
                if "checkpoint.json" in entries:
                    doc = st.loads(st.read_regular(folder, "checkpoint.json", 16 * 2**20))
                    files = doc.get("files") if type(doc) is dict else None
                    if (type(files) is not dict or any(not _CHECKPOINT_ARRAY.fullmatch(key) for key in files)
                            or entries != {"checkpoint.json", *files}):
                        raise st.StageCorrupt("sealed checkpoint has an unexpected file inventory")
                    sealed.append(name)
                else:
                    pending.append(name)
        names = sealed + pending
        for earlier, later in zip(names, names[1:]):
            if int(later[-8:]) != int(earlier[-8:]) + 1:
                raise st.StageGap("checkpoint epoch sequence contains a gap")
        if len(pending) > 1:
            raise st.StageGap("checkpoint has multiple unsealed epochs")
        return sealed, pending, retired

    def _remove_incomplete(self, name):
        with _directory(self.fd, name) as folder:
            entries = os.listdir(folder)
            if any(not (_CHECKPOINT_ARRAY.fullmatch(item) or _CHECKPOINT_TEMP.fullmatch(item)
                        or (name.startswith(".retired-") and item == "checkpoint.json"))
                   or not stat.S_ISREG(os.stat(item, dir_fd=folder, follow_symlinks=False).st_mode)
                   for item in entries):
                raise st.StageCorrupt("unfinished checkpoint contains an unlisted entry")
            for item in entries:
                os.unlink(item, dir_fd=folder)
            os.fsync(folder)
        os.rmdir(name, dir_fd=self.fd)
        os.fsync(self.fd)

    def save(self, payload):
        from collections.abc import Mapping

        import torch

        from jepadrift.jepa.jr_gaussian import Selection

        files = {}

        def encode(value):
            if isinstance(value, (np.ndarray, torch.Tensor)):
                kind = "tensor" if isinstance(value, torch.Tensor) else "array"
                a = value.detach().cpu().contiguous().numpy() if kind == "tensor" else np.asarray(value)
                if a.dtype.kind not in "biuf" or not np.isfinite(a).all():
                    raise st.StageCorrupt("checkpoint requires finite numeric arrays")
                raw = _npy(a.reshape(-1))
                name = _sha(raw) + ".npy"
                files[name] = raw
                return [kind, name, a.dtype.str, list(a.shape)]
            if isinstance(value, np.generic):
                return encode(value.item())
            if type(value) is Selection:
                return ["selection", [encode(item) for item in value]]
            if isinstance(value, Mapping):
                return ["mapping", [[encode(key), encode(item)] for key, item in value.items()]]
            if type(value) in (tuple, list):
                return ["tuple" if type(value) is tuple else "list", [encode(item) for item in value]]
            if type(value) is float and not math.isfinite(value):
                return ["nonfinite_metric", "nan" if math.isnan(value) else "inf" if value > 0 else "-inf"]
            if value is None or type(value) in (int, float, str, bool):
                return ["scalar", value]
            raise st.StageCorrupt("unsupported checkpoint value")

        if (type(payload) is not dict or payload.get("phase") not in ("L0_SEALED", "EPOCH_SEALED")
                or not st.SHA256.fullmatch(payload.get("identity", ""))):
            raise st.StageCorrupt("checkpoint payload identity is invalid")
        epoch = 0 if payload["phase"] == "L0_SEALED" else payload.get("epoch")
        if type(epoch) is not int or not 0 <= epoch < 10**8:
            raise st.StageCorrupt("checkpoint epoch is invalid")
        name = f"epoch-{epoch:08}"
        previous, pending, retired = self._epochs()
        if previous and epoch != int(previous[-1][-8:]) + 1:
            raise st.StageGap("checkpoint is out of order or already sealed")
        if pending and pending != [name]:
            raise st.StageGap("checkpoint retry differs from the unsealed epoch")
        tree = encode(payload)
        if sum(len(raw) for raw in files.values()) > st.PARTITION_CAP:
            raise st.PathRefused("checkpoint exceeds partition cap")
        header = st.dumps({"schema": 1, "epoch": epoch, "tree": tree,
                           "files": {key: len(raw) for key, raw in sorted(files.items())}})
        for item in retired + pending:
            self._remove_incomplete(item)
        os.mkdir(name, 0o700, dir_fd=self.fd)
        os.fsync(self.fd)
        with _directory(self.fd, name) as folder:
            for key, raw in sorted(files.items()):
                st.write_new(folder, key, raw)
            temp = ".partial-" + secrets.token_hex(12)
            st.write_new(folder, temp, header)
            os.fsync(folder)
            os.rename(temp, "checkpoint.json", src_dir_fd=folder, dst_dir_fd=folder)
            os.fsync(folder)
        for item in previous:
            obsolete = ".retired-" + item
            os.rename(item, obsolete, src_dir_fd=self.fd, dst_dir_fd=self.fd)
            os.fsync(self.fd)
            self._remove_incomplete(obsolete)

    def load(self):
        import torch

        from jepadrift.jepa.jr_gaussian import Selection

        epochs, _, _ = self._epochs()
        if not epochs:
            return None
        current = epochs[-1]
        with _directory(self.fd, current) as folder:
            try:
                doc = st.loads(st.read_regular(folder, "checkpoint.json", 16 * 2**20))
            except FileNotFoundError as error:
                raise st.StageGap("latest checkpoint epoch is unsealed") from error
            if doc["schema"] != 1 or doc["epoch"] != int(current[-8:]):
                raise st.StageCorrupt("checkpoint header differs from epoch")
            files = doc["files"]
            if (type(files) is not dict or any(type(size) is not int or size < 1 for size in files.values())
                    or sum(files.values()) > st.PARTITION_CAP):
                raise st.StageCorrupt("checkpoint file inventory exceeds its cap")

            def decode(node):
                kind, item = node[:2]
                if kind in ("tensor", "array"):
                    _, name, dtype, shape = node
                    if (not re.fullmatch(r"[a-f0-9]{64}\.npy", name) or name not in files
                            or len(shape) > 8 or any(type(n) is not int or n < 0 for n in shape)):
                        raise st.StageCorrupt("checkpoint array metadata is invalid")
                    raw = st.read_regular(folder, name, files[name])
                    if len(raw) != files[name] or _sha(raw) != name[:-4]:
                        raise st.StageCorrupt("checkpoint array digest mismatch")
                    array = st.read_npy(folder, name, dtype, math.prod(shape)).reshape(shape)
                    return torch.from_numpy(array.copy()) if kind == "tensor" else array.copy()
                if kind == "mapping":
                    out = {}
                    for key, value in item:
                        key = decode(key)
                        if key in out:
                            raise st.StageCorrupt("checkpoint repeats a mapping key")
                        out[key] = decode(value)
                    return out
                if kind == "selection":
                    return Selection(*map(decode, item))
                if kind == "tuple":
                    return tuple(map(decode, item))
                if kind == "list":
                    return list(map(decode, item))
                if kind == "nonfinite_metric":
                    return {"nan": math.nan, "inf": math.inf, "-inf": -math.inf}[item]
                if kind == "scalar" and (item is None or type(item) in (int, float, str, bool)):
                    return item
                raise st.StageCorrupt("checkpoint value is outside its schema")

            try:
                payload = decode(doc["tree"])
                if (type(payload) is not dict or not st.SHA256.fullmatch(payload["identity"])
                        or (payload.get("epoch", 0), payload["phase"]) !=
                        (doc["epoch"], "EPOCH_SEALED" if doc["epoch"] else "L0_SEALED")):
                    raise st.StageCorrupt("restored checkpoint identity differs")
                return payload
            except (IndexError, KeyError, TypeError) as error:
                raise st.StageCorrupt("checkpoint payload violates its schema") from error


def _seal_description(fd, grant, description):
    chain = st.sealed_chain(fd, "JR02", grant.design_id)
    if not chain:
        st.commit_phase(fd, "JR02", "DESCRIBE", {"descriptor.json": ("jr02/descriptor/1", st.dumps(description))},
                        design_id=grant.design_id, upstream={"parent_sha256": None})
    elif st.read_regular(fd, "DESCRIBE/descriptor.json", 4 * 2**20) != st.dumps(description):
        raise st.StageCorrupt("sealed execution description differs")


def qual_campaign(grant, *, workers, resume, cost, exercise=False):
    """Qualify Gaussian fixtures and check a scalar scan within the technical root."""
    from experiments import jr_gaussian_diagnostics as diag
    from experiments import jr_gaussian_eval as ev
    from tools.ops import jr_audit

    tasks = qual_descriptors("draw", cost, inject="after_commit" if exercise else None)
    listing = _execute_tasks(grant, tasks, workers, "cpu", resume, exercise)
    task_index = {_task_id(task): task for task in tasks}
    fd = st.open_qual(grant.root_fd, grant.rel)
    try:
        values = {}
        for shard in listing["shards"]:
            path = _shard_path(shard["phase"], shard["task_id"], shard["attempt"])
            for i, (role, ordinal, days, _, family) in enumerate(task_index[shard["task_id"]]["parts"]):
                values[role, family or "", ordinal] = st.read_npy(fd, f"{path}/x{i:02}.npy", "<f8",
                                                                  days * 32).reshape(days, 32)
        train = values["QUAL_TRAIN", "", 0]
        check = values["QUAL_CHECK", "", 0]
        readout = ev.fit_readout(train[:, :8].copy(), "D1", floor=1e-12)
        check_report = ev.check_readout(readout, check[:, :8].copy())
        moments = diag.merge_canonical([(i, diag.central_block(chunk)) for i, chunk in enumerate(np.split(train, 8))])
        null = np.stack([value[:, :8] for key, value in sorted(values.items()) if key[0] == "QUAL_SCAN_NULL"])
        shift = np.stack([value[:, :8] for key, value in sorted(values.items()) if key[0] == "QUAL_SCAN_SHIFT"])
        tested = {}
        for policy in ("FULL", "INFO"):
            raw = ev.scan(null, readout, policy, threshold=None)
            oracle_null = jr_audit.scan_witness([jr_audit.readout_witness(readout["center"], readout["W"], path)
                                                for path in null], raw["cost"], window=ev.WINDOW, s2=ev.S2,
                                               policy=policy, threshold=None)
            rank = ev.calibrate(raw["maxima"], .05)
            witness_rank = jr_audit.rank_witness([max(path["W"]) for path in oracle_null])
            if (rank["status"] != "CALIBRATED" or rank["r"] != witness_rank[0]
                    or rank["order_index"] != witness_rank[1]
                    or not math.isclose(rank["order_stat"], witness_rank[2], rel_tol=1e-10, abs_tol=1e-10)
                    or rank["threshold"] != math.nextafter(rank["order_stat"], math.inf)):
                raise st.StageCorrupt("scalar calibration witness disagrees")
            threshold = rank["threshold"]
            result = ev.scan(shift, readout, policy, threshold=threshold)
            transformed = [jr_audit.readout_witness(readout["center"], readout["W"], path) for path in shift]
            oracle = jr_audit.scan_witness(transformed, result["cost"], window=ev.WINDOW, s2=ev.S2,
                                           policy=policy, threshold=threshold)
            if not np.array_equal([path["mask"] for path in oracle], result["mask"]):
                raise st.StageCorrupt("independent scalar scan witness disagrees")
            witness = compare_scan(result, {key: np.asarray([path[key] for path in oracle])
                                            for key in ("first", "W")}, threshold)
            parts = [ev.scan(chunk, readout, policy, threshold=threshold) for chunk in np.split(shift, 2)]
            reference = compare_scan(result, {key: np.concatenate([p[key] for p in parts])
                                              for key in ("first", "W")}, threshold)
            tested[policy] = {"fixture_hit_count": int(np.count_nonzero(result["first"] != -1)),
                              "partition": reference, "witness": "MATCH", "witness_agreement": witness,
                              "witness_paths": len(oracle), "rank": rank}
        ledger = Ledger(fd, grant)
        ledger("QUAL")
        parent = st.require_next(fd, "JR02", grant.design_id, "QUAL")
        summary = {"status": "QUALIFIED_TECHNICAL_FIXTURE", "n": 32, "workers": workers,
                   "listing_sha256": listing["listing_sha256"], "reconciled": listing["reconciled"],
                   "input_counts": {role: sum(key[0] == role for key in values) for role in sorted({k[0] for k in values})},
                   "fit_moments_sha256": st.digest({k: getattr(moments, k).tolist() for k in ("mu", "M2", "M3", "M4")}),
                   "rank": tested["FULL"]["rank"], "scans": tested, "check": check_report, "checkpoint": None}
        payloads = {"qualification.json": ("jr02/qualification/1", st.dumps(summary)),
                    "shards.json": ("jr02/shards/1", st.dumps(listing))}
        if grant.source_view is not None:
            payloads["module-origins.json"] = ("jr02/project-module-origins/1", st.dumps(_attest_modules(grant.source_view)))
        ledger.reserve("QUAL", sum(len(raw) for _, raw in payloads.values()))
        st.commit_phase(fd, "JR02", "QUAL", payloads, design_id=grant.design_id, upstream={"parent_sha256": parent},
                        counts={"shards": len(listing["shards"])})
        return summary
    finally:
        os.close(fd)


def _profile_config():
    return {
        "model": {"d_model": 64, "heads": 4, "layers": 3, "ffn": 256, "d": 8, "pred_hidden": 128},
        "neutralization": {"factors": 1, "weights": "identity", "lambda_f": .001},
        "mask": {"kind": "random", "ratio": [.30, .50], "min_present": 4},
        "loss": {"lambda_var": 1., "lambda_cov": .04, "lambda_market": 0., "var_eps": .0001},
        "ema": {"m0": .996, "m1": .9995},
        "train": {"lr": .001, "weight_decay": .01, "batch_days": 64, "max_epochs": 1, "patience": 10},
    }


def _run_profile(ram_limit):
    import torch

    from experiments import jr_gaussian_data as data
    from experiments import jr_gaussian_eval as ev
    from jepadrift.jepa import gaussian_adapter as legacy
    from jepadrift.jepa import jr_gaussian as model

    def word(purpose):
        stage = "QUAL:L0_T1" if purpose == "init" else "QUAL"
        return data.seed_words([data.TAG, data.QUAL_ROOT, stage, "QUAL_PROFILE", data.QUAL_FIT, 901, "NONE", 0, purpose])

    def draw(part, days, i=0):
        fixture = data.QualGrant("QUAL", data.QUAL_ROOT, "QUAL_PROFILE", days, 1, part)
        return data.draw(fixture, data.QUAL_FIT, None, i)[0]

    timings = {}

    def measure(key, action):
        cpu, wall = time.process_time_ns(), time.monotonic_ns()
        result = action()
        timings[key] = {"cpu_ns": time.process_time_ns() - cpu, "wall_ns": time.monotonic_ns() - wall,
                        "rss_peak_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024}
        return result

    if torch.get_num_threads() != 1 or torch.cuda.is_available():
        raise st.NotGranted("profile is restricted to the reference CPU runtime")
    recipe = "T1"
    seed_purposes = (("init", "init"), ("batches", "batches"), ("train_masks", "mask_train"), ("eval_masks", "mask_eval"))
    seeds = {key: word(purpose) for key, purpose in seed_purposes}
    train = measure("draw_train", lambda: draw("train", 128))
    check = measure("draw_extract", lambda: draw("extract", 64))
    prep = legacy.fit_preprocessor(train)
    bank = data.mask_bank(239, word("mask_bank"))
    reference = model.build(recipe, 239, seeds["init"], device="cpu")
    anchors = measure("anchors", lambda: model.fit_anchors(reference, train, model.Bank(bank, np.arange(128) % len(bank)), prep))
    _, fit = measure("train", lambda: model.fit(train, check, recipe=recipe, anchors=anchors,
                                                cfg=_profile_config(), seeds=seeds, device="cpu", checkpoint=None))
    if not 0 <= fit["steps"] <= 2:
        raise st.StageCorrupt("technical training exceeded the signed step cap")
    reference.eval().requires_grad_(False)
    context = measure("extract64", lambda: model.extract(reference, check, prep, mode="full", batch_days=64))
    readout = ev.fit_readout(context["odd"], "D0", floor=1e-12)
    paths = measure("draw_paths", lambda: [draw("path", 250, i) for i in range(8)])
    stats, reference_rows = [], None
    for batch in PROFILE_FIXTURE["batch_days"]:
        if batch != 64:
            lifetime_peak = timings["paths64"]["rss_peak_bytes"]
            projection = lifetime_peak * batch // 64
            if projection > ram_limit:
                stats.append({"batch": batch, "status": "NOT_MEASURED", "reason": "CUMULATIVE_RSS_HEURISTIC_GUARD",
                              "reference_batch": 64, "reference_lifetime_peak_rss_bytes": lifetime_peak,
                              "heuristic_projection_bytes": projection, "ram_cap_bytes": ram_limit})
                continue
        rows = measure(f"paths{batch}", lambda: np.stack([
            model.extract(reference, path, prep, mode="full", batch_days=batch)["odd"] for path in paths]))
        if reference_rows is None:
            reference_rows = rows
        error = float(np.max(np.abs(rows - reference_rows)))
        if not np.allclose(rows, reference_rows, atol=1e-6, rtol=1e-4):
            raise st.StageCorrupt("CPU extraction differs beyond the batch tolerance")
        scores = measure(f"scan{batch}", lambda: ev.scan(rows, readout, "FULL", threshold=None))
        stats.append({"batch": batch, "status": "MEASURED", "max_batch_abs_error": error,
                      "paths": len(paths), "horizon": paths[0].shape[0],
                      "scores_sha256": _sha(_npy(scores["W"]))})
    return {"status": "PROFILED_TECHNICAL_CPU", "threads": 1, "recipe": recipe,
            "train_status": fit["status"], "train_steps": fit["steps"], "n": 239,
            "train_days": 128, "extract_days": 64, "readout_id": readout["readout_id"],
            "extract_weights": "FROZEN_INIT_FIXTURE", "timings": timings, "batches": stats}


def profile_qual(grant, fixture, limits):
    """Measure a bounded N=239 reference-CPU workload after technical qualification."""
    if type(grant) is not RunGrant or fixture != PROFILE_FIXTURE or "QUAL_PROFILE" not in grant.roles:
        raise st.NotGranted("invalid technical profile grant or fixture")
    if authority.phase_grant("PROFILE", "QUAL_PROFILE") != ("QUAL", "QUAL_PROFILE"):
        raise st.NotGranted("profile is outside the technical output root")
    _owner_valid(grant.owner)
    _entry_drained(grant.owner)
    ram = min(_limits(limits)["ram_bytes"], grant.budget["ram_bytes"])
    if not ram:
        raise st.NotGranted("profile RAM reservation is missing")
    fd = st.open_qual(grant.root_fd, grant.rel)
    try:
        parent = st.require_next(fd, "JR02", grant.design_id, "PROFILE")
        ledger = Ledger(fd, grant)
        ledger("PROFILE")
        cpu, wall = _cpu_usec(grant.owner), time.monotonic_ns()
        summary = _run_profile(ram)
        summary.update(cpu_usage_us=_cpu_usec(grant.owner) - cpu, total_wall_ns=time.monotonic_ns() - wall)
        payloads = {"resource_profile.json": ("jr02/profile/1", st.dumps(summary))}
        if grant.source_view is not None:
            payloads["module-origins.json"] = ("jr02/project-module-origins/1", st.dumps(_attest_modules(grant.source_view)))
        ledger.reserve("PROFILE", sum(len(raw) for _, raw in payloads.values()))
        st.commit_phase(fd, "JR02", "PROFILE", payloads,
                        design_id=grant.design_id, role="QUAL_PROFILE", upstream={"parent_sha256": parent},
                        counts={"batches": len(summary["batches"])})
        return summary
    finally:
        os.close(fd)


_COORDINATION = "/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209"
_GO = "GO-JR02-TECHNICAL.json"
_AMENDMENT = "GO-JR02-TECHNICAL-AMENDMENT-10.json"
_CONFIG = "configs/jr_gaussian.yaml"
_WRAPPER = "tools/ops/run_jr_qual.sh"
_PLAN = "prompts/plans/plan-jepa-gaussian-repair.md"
_SPEC = "prompts/SPEC-jepa-gaussian-repair.md"
SOURCE_ROOTS = (_CONFIG, _WRAPPER, _PLAN, _SPEC, "configs/pca_info_online.yaml", "experiments/jr_gaussian_runtime.py")
_BASE_FD9 = "Les campagnes CPU locales tiennent le FD9 pendant toute la durée du cgroup, y compris les enfants."
_AUDIT_FD9 = ("Selon le §0.3 du contrat commun JR, les campagnes CPU locales tiennent FD9 du début du calcul jusqu’au "
              "drainage attesté des enfants de calcul et au scellement durable du reçu, du ledger et du marqueur terminal. "
              "La libération de FD9 précède `codex queue --resume`. Seule la notification et son reçu distinct suivent la "
              "libération. Aucun calcul scientifique ne suit la libération.")


def _read_bound(fd, name, digest, cap):
    raw = st.read_regular(fd, name, cap)
    if _sha(raw) != digest:
        raise st.StageCorrupt(f"sealed input changed: {name}")
    return raw


def _read_registry(raw):
    doc = json_codec._loads(raw)
    if type(doc) is not dict:
        raise st.StageCorrupt("registry or reservation is not a strict JSON object")
    st.dumps(doc)
    return doc


def _read_authority(reservation, worktree):
    coord_fd = st.open_root(_COORDINATION)
    try:
        registry = _read_registry(_read_bound(coord_fd, "coordination.json", reservation["coordination_sha256"], 2**20))
        design = reservation["design_id"]
        record = registry["scientific_gos"][design]
        active = record["audit_remediation_amendment"]
        binding = active["source_binding"]
        threads = registry["threads"]
        if (registry["worktree"] != worktree or threads["jr"] != reservation["thread"]
                or record["go_sha256"] != reservation["go_sha256"]
                or record["active_technical_amendment"] != "audit_remediation_amendment" or active["sequence"] != 10
                or active["authorized_thread"] != threads["jr"] or active["writer_thread"] != threads["c"]
                or active["path"] != f"{_COORDINATION}/{_AMENDMENT}"
                or active["sha256"] != reservation["audit_remediation_amendment_sha256"]
                or binding["state"] != "REGISTERED" or binding["qual_profile_launch_authorized"] is not True
                or binding["registrar_thread"] != threads["c"]
                or binding["sha256"] != reservation["source_seal_sha256"]):
            raise st.NotGranted("registration does not authorize this technical job")
        signed = _read_bound(coord_fd, _GO, reservation["go_sha256"], 2**20)
        amended = _read_bound(coord_fd, _AMENDMENT, active["sha256"], 2**20)
        amendment = _read_registry(amended)
        recorded = registry["thread_rotation_history"][-1]
        previous = amendment["predecessor_amendment"]
        old = record["remediation_amendment"]
        prefix = _COORDINATION + "/"
        if (previous != {"path": old["path"], "sha256": old["sha256"]} or not old["path"].startswith(prefix)):
            raise st.NotGranted("amendment predecessor differs from the registry")
        old_raw = _read_bound(coord_fd, old["path"][len(prefix):], old["sha256"], 2**20)
        rotation = _read_registry(old_raw)["thread_rotation"]
        if (amendment["decision"] != "GO" or amendment["sequence"] != 10 or amendment["design_id"] != design
                or amendment["writer_thread"] != threads["c"] or amendment["authorized_thread"] != threads["jr"]
                or amendment["scope"]["worktree"] != worktree or amendment["base_go_sha256"] != record["go_sha256"]
                or rotation["current"] != threads or record["writer_thread"] != rotation["previous"]["c"]
                or any(recorded[key] != value for key, value in rotation.items())):
            raise st.NotGranted("amendment does not match the registered thread rotation")
        if not binding["path"].startswith(prefix):
            raise st.NotGranted("source seal must be provided by the coordination registry")
        seal = st.loads(_read_bound(coord_fd, binding["path"][len(prefix):], binding["sha256"], 2**20))
        spec = amendment["source_binding"]["spec"]
        baseline = spec["baseline_copy"]
        if (spec["path"] != _SPEC or baseline["sha256"] != spec["base_go_spec_sha256"]
                or binding["base_go_spec_sha256"] != baseline["sha256"]
                or binding["spec_sha256"] != seal["spec_sha256"] or not baseline["path"].startswith(prefix)):
            raise st.NotGranted("historical and effective SPEC pins do not agree")
        historical_spec = _read_bound(coord_fd, baseline["path"][len(prefix):], baseline["sha256"], 2**20)
        return signed, amended, record, seal, historical_spec
    except (AttributeError, IndexError, KeyError, TypeError) as error:
        raise st.NotGranted("invalid source binding or registration schema") from error
    finally:
        os.close(coord_fd)


def _launch_inputs(root_fd, reservation, worktree):
    signed, amended, record, seal, historical_spec = _read_authority(reservation, worktree)
    design = reservation["design_id"]
    go = st.loads(signed)
    sources = seal.get("sources") if type(seal) is dict else None
    if type(sources) is not dict or not set(SOURCE_ROOTS) <= sources.keys():
        raise st.NotGranted("source seal lacks the complete execution roots")
    for path, digest in sources.items():
        authority._source_path(path)
        if not authority._sha(digest):
            raise st.NotGranted("invalid frozen source digest")
    manifest = "".join(f"{digest}  {path}\n" for path, digest in sorted(sources.items())).encode("ascii")
    expected = {"schema": "jepa_gaussian_repair/source_seal/1", "sources": sources, "design_id": design,
                "base_go_sha256": _sha(signed), "audit_remediation_amendment_sha256": _sha(amended),
                "descriptor_sha256": go["descriptor_sha256"], "plan_sha256": go["plan_sha256"],
                "spec_sha256": sources[_SPEC], "source_manifest_sha256": st.digest(sources),
                "config_sha256": sources[_CONFIG], "wrapper_sha256": sources[_WRAPPER],
                "wrapper_manifest_sha256": _sha(manifest)}
    if (seal != expected or sources[_PLAN] != go["plan_sha256"] or _sha(historical_spec) != go["spec_sha256"]
            or any(reservation.get(pin) != seal[pin] for pin in set(expected) - {"schema", "sources"})):
        raise st.NotGranted("the reservation does not match the reviewed source pins")
    rel = f"logs/jepa-gaussian-repair/qual/{design}/{reservation['session']}"
    _read_bound(root_fd, f"{rel}/sources.sha256", seal["wrapper_manifest_sha256"], 128 * 1024)
    view = os.environ.get("JR_SOURCE_VIEW", worktree)
    view_fd = st.open_root(view)
    try:
        if (authority.source_manifest(view_fd, sources) != sources
                or (view != worktree and authority.source_manifest(root_fd, sources) != sources)):
            raise st.StageCorrupt("frozen execution source closure differs")
        config = _read_bound(view_fd, _CONFIG, seal["config_sha256"], 65536)
        spec = _read_bound(view_fd, _SPEC, seal["spec_sha256"], 2**20)
        original, revised = _BASE_FD9.encode(), _AUDIT_FD9.encode()
        if historical_spec.count(original) != 1 or spec != historical_spec.replace(original, revised, 1):
            raise st.NotGranted("effective SPEC differs outside the authorized F2 clause")
    finally:
        os.close(view_fd)
    bound_roles = go["scope"]["allowed_roles"]
    roles = sorted(set(bound_roles) - {"QUAL_PROFILE"}) if reservation["phase"] == "QUAL" else ["QUAL_PROFILE"]
    if reservation.get("roles") != roles or not set(roles) <= set(bound_roles):
        raise st.NotGranted("reservation role coordinates are outside the authorized phase")
    cap = _limits(reservation["runtime_budget"])
    scope = {"base": authority.BASE, "technical_design_id": design, "plan_sha256": go["plan_sha256"],
             "spec_sha256": seal["spec_sha256"], "sources": sources, "roles": roles, "budget": cap,
             "parent": reservation.get("qual_manifest_sha256"), "resume": go["resume"]["enabled"],
             "review_id": design, "run_id": reservation["session"]}
    description = authority.describe(config, scope, {"device": "cpu", "route": "C00_JR_LOCAL_CPU", "threads": 1})
    registration = {**record, "design_id": design, "worktree": worktree, "technical_amendment": amended,
                    "technical_amendment_sha256": _sha(amended), "effective_spec_sha256": seal["spec_sha256"],
                    "base_spec_sha256": go["spec_sha256"]}
    return description, signed, registration


def _import_qual(fd, grant, reservation):
    rel = reservation["qual_root"]
    if not st.in_qual(rel) or rel == grant.rel:
        raise st.PathRefused("invalid prior technical qualification root")
    other = st.open_qual(grant.root_fd, rel)
    try:
        chain = st.sealed_chain(other, "JR02", grant.design_id)
        if len(chain) != 2 or chain[-1][1] != reservation["qual_manifest_sha256"]:
            raise st.StageCorrupt("profile lacks an attested qualification predecessor")
        received = _read_registry(_read_bound(other, "job.receipt.json", reservation["qual_receipt_sha256"], 65536))
        prior = st.loads(st.read_regular(other, "DESCRIBE/descriptor.json", 4 * 2**20))
        description = st.loads(st.read_regular(fd, "DESCRIBE/descriptor.json", 4 * 2**20))
        if (received.get("phase") != "QUAL" or received.get("exit") != 0 or received.get("ledger") != "CLOSED"
                or received.get("drained") is not True or received.get("session") != rel.rsplit("/", 1)[-1]
                or received.get("sha256", {}).get("QUAL/manifest.json") != chain[-1][1]
                or prior["sources"] != description["sources"]):
            raise st.StageCorrupt("profile predecessor receipt or reviewed sources differ")
        proof = st.read_regular(other, "QUAL/qualification.json", 2**20)
    finally:
        os.close(other)
    parent = st.require_next(fd, "JR02", grant.design_id, "QUAL")
    st.commit_phase(fd, "JR02", "QUAL", {"qualification.json": ("jr02/qualification/1", proof)},
                    design_id=grant.design_id, upstream={"parent_sha256": parent, "qual_source_sha256": chain[-1][1]})


def _stop(signum, _frame):
    signal.signal(signum, signal.SIG_IGN)
    raise ExternalSignal(signum)


def main(argv=None):
    """Run a registered qualification or profile job inside the locked wrapper."""
    cli = argparse.ArgumentParser()
    cli.add_argument("phase", choices=("QUAL", "PROFILE"))
    cli.add_argument("--job", required=True)
    cli.add_argument("--reservation-sha", required=True)
    args = cli.parse_args(argv)
    worktree = os.getcwd()
    if os.environ.get("JR_WRAPPER_PID") != str(os.getppid()) or not st.in_qual(args.job):
        raise st.NotGranted("missing technical launch wrapper")
    signal.signal(signal.SIGTERM, _stop)
    root_fd = st.open_root(worktree)
    try:
        reservation = _read_registry(_read_bound(root_fd, f"{args.job}/reservation.json", args.reservation_sha, 65536))
        if (reservation["session"] != args.job.rsplit("/", 1)[-1] or reservation["phase"] != args.phase
                or reservation["state"] != "RESERVED" or reservation["thread"] != os.environ.get("THREAD_ID")):
            raise st.NotGranted("reservation does not match the technical job")
        description, signed, registration = _launch_inputs(root_fd, reservation, worktree)
        grant = open_run(description, signed, registration)
        try:
            if grant.source_view is not None:
                _attest_modules(grant.source_view)
            fd = st.open_qual(grant.root_fd, grant.rel, create=True)
            try:
                _seal_description(fd, grant, description)
                if args.phase == "PROFILE":
                    _import_qual(fd, grant, reservation)
            finally:
                os.close(fd)
            if args.phase == "QUAL":
                result = qual_campaign(grant, workers=reservation["workers"], resume=reservation.get("resume", False),
                                       cost=reservation["task_cost"], exercise=reservation.get("exercise", False))
            else:
                result = profile_qual(grant, PROFILE_FIXTURE, grant.budget)
            print(st.dumps(result).decode("ascii"), end="")
        finally:
            os.close(grant.root_fd)
            os.close(grant.owner.cgroup_fd)
    finally:
        os.close(root_fd)


if __name__ == "__main__":
    try:
        main()
    except ExternalSignal as error:
        raise SystemExit(128 + error.signum) from error
