import contextlib
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import socket
import stat
import subprocess
import sys
import time
import uuid


ROOT = Path("/home/m53/JEPA-stream-32-native")
MAIN = Path("/home/m53/JEPA-Drift-experiments")
PRIVATE = Path("logs/stream-32-native/pre2020-vi2")
QUALIFIED = Path("logs/stream-32-native/vi2-qualification-20261205/final-pass")
DESIGN = "1774bb08cb0a7b927b9238a4816c95f93d966ff4d42e6c84988030b11f970579"
BASE = "059a571d416f4f5f2780767e8f7b4da5ca30dc16"
BRANCH = "stream-32-native"
CONFIG = "configs/pca_info_online_native.yaml"
INTENT = "prompts/INTENT-stream-32-native-PRE2020-VI2.json"
GO = "prompts/GO-stream-32-native-PRE2020-VI2.json"
ARGV = ["tools/ops/run_stream32_native.sh", "run-production", "--config", CONFIG, "--intent", INTENT, "--go", GO]
BACKEND = "0b751243441afe8a1704f23aff49441c38b05f2e2d71d60169f64d7c0a44f169"
FIXED = {
    CONFIG: "3c5455d15fa2d193441db1762ca1d9b8c0ee69843c22dd9fcbd3eabadb7b3501",
    INTENT: "71e2574230b063239faa8f1709daff4e418c14c46b753750795e74ebae7b9d2b",
    "prompts/PRODUCTION-stream-32-native-VI2.md": "bdf0a5d7c50c38034af83d392138ca87773c65cb4182b47594088d07596caa8d",
    str(QUALIFIED / "PRODUCTION_ARGV.json"): "77f0ee8545843b232cfbb88a0e9ec4180c58687ba746061f1c65eb328a8424d4",
    str(QUALIFIED / "QUALIFICATION_SEAL.sha256"): "df46ac06a1691434ebad43381b556cf71067803f502fa0609f63c03a25eebc8a",
    str(QUALIFIED / "NATIVE_DESIGN_DESCRIPTOR.json"): DESIGN,
}
GO_FIELDS = {
    "stage": "NATIVE_PRE2020_GO", "stream": "32-native", "decision": "GRANTED", "state": "SIGNED",
    "worktree": str(ROOT), "branch": BRANCH, "base_git": BASE, "design_id": DESIGN, "design_tag": DESIGN[:12],
    "config_sha256": FIXED[CONFIG], "production_intent_sha256": FIXED[INTENT],
    "production_argv_sha256": FIXED[str(QUALIFIED / "PRODUCTION_ARGV.json")],
    "production_contract_sha256": FIXED["prompts/PRODUCTION-stream-32-native-VI2.md"],
    "qualification_seal_sha256": FIXED[str(QUALIFIED / "QUALIFICATION_SEAL.sha256")],
    "backend_id": BACKEND, "max_realizations": 1, "researcher_signature": "JEPA-Drift Lead Researcher",
}
PYTHON = ROOT / ".venv/bin/python"
GIT = Path("/home/m53/miniforge3/envs/Trading/bin/git")
LOCK = MAIN / "logs/.jepa_execution.lock"
CGROUP = Path("/sys/fs/cgroup")
DISK = 2 << 30
MEMORY = 4 << 30
UNIT_OUTPUT = 128 << 20
UNIT_LIMITS = {"memory.max": str(MEMORY), "memory.swap.max": "0", "pids.max": "64"}
COUNTERS = ("cpu.stat", "memory.peak", "memory.events", "cgroup.events")
CONTROLLER_STAGES = {"ADMISSION_ENV", "DRAIN_AND_TERMINAL", "RESUME_REFERENCE_SEAL", "RESUME_FINAL_AUDIT",
                     "ATOMIC_PUBLICATION"}
BOUNDARIES = {"REFERENCE_ASSEMBLY_SEAL": "REFERENCE_SEAL", "FINAL_AUDIT_OUTSIDE_DATING": "FINAL_AUDIT"}
SHORT_AUDITS = {"REFERENCE_ASSEMBLY_SEAL", "PRE_EVAL"}
READY_MOUNT = Path("/worker-ready")
DETERMINISTIC_ENV = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                     "MKL_CBWR": "COMPATIBLE", "PYTHONHASHSEED": "42", "MPLBACKEND": "Agg", "LC_ALL": "C",
                     "TZ": "UTC", "PATH": "/usr/bin:/bin"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() + b"\n"


def document(data):
    def unique(pairs):
        result = dict(pairs)
        check(len(result) == len(pairs), "duplicate JSON key")
        return result

    record = json.loads(data, object_pairs_hook=unique)
    canonical(record)
    return record


def sha(data):
    return hashlib.sha256(data).hexdigest()


def info_ok(info, *, private=False):
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
            and not info.st_mode & (0o077 if private else 0o022))


def read(path, *, private=False, limit=8 << 20, allow_empty=False):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC), "rb") as stream:
        info = os.fstat(stream.fileno())
        check(info_ok(info, private=private) and int(not allow_empty) <= info.st_size <= limit,
              f"invalid owned input: {path}")
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        check(len(data) == info.st_size == after.st_size and info.st_ctime_ns == after.st_ctime_ns,
              f"unstable input: {path}")
        return data


def pinned(path, digest, **kwargs):
    data = read(path, **kwargs)
    check(sha(data) == digest, f"changed pinned input: {path}")
    return data


def sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write(path, value):
    with path.open("xb") as stream:
        stream.write(canonical(value))
        stream.flush()
        os.fsync(stream.fileno())
    sync(path.parent)


def private_directory(path):
    info = path.lstat()
    check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077
          and path.resolve(strict=True) == path, f"invalid private directory: {path}")


def manifest_rows(data):
    rows = {}
    for line in data.decode("ascii").splitlines():
        digest, sep, name = line.partition("  ")
        path = Path(name)
        check(sep and len(digest) == 64 and all(char in "0123456789abcdef" for char in digest)
              and not path.is_absolute() and ".." not in path.parts and path.as_posix() == name
              and name not in rows, "invalid manifest entry")
        rows[name] = digest
    check(rows, "empty manifest")
    return rows


def executor_files(root):
    return sorted({
        *FIXED, "requirements.lock", "conda-torch.lock", ".venv/bin/python",
        "prompts/GO-stream-32-native-run-production-impl-20261205.md",
        *("tools/ops/" + name for name in (
            "run_stream32_native.sh", "run_stream32_native_production.py", "stream32_native_production_ops.py",
            "stream32_native_production_source.py",
            "run_stream32_native_vi2_qualified.sh", "audit_stream32_native.py", "qualify_stream32_native.py",
            "qualify_stream32_native_vi2.py", "stream32_native_vi2_exports.py")),
        *("experiments/" + name for name in (
            "pca_info_online.py", "pca_info_online_native.py", "pca_drift_benchmark.py",
            "native_reference_qp.py", "native_reference_qp.R")),
        *(str(path.relative_to(root)) for path in (root / "jepadrift").rglob("*.py")),
    })


def executor_digest(root, name):
    path = root / name
    if name == ".venv/bin/python":
        path = path.resolve(strict=True)
        check(path == Path("/home/m53/miniforge3/envs/Trading/bin/python3.12"),
              "unexpected pinned interpreter target")
        digest = sha(read(path, limit=64 << 20))
        check(digest == "4cad19dbf5a9052667d09fb96388791e751124e751e5d4045b05f3712c08c6a8",
              "pinned interpreter bytes differ")
        return digest
    return sha(read(path, allow_empty=True))


def attestation(go_pin, manifest_pin, verification_pin):
    """Build the exact executor attestation bound to the research decision."""
    return {"stage": "EXECUTOR_VERIFIED", "verdict": "PASS", "design_id": DESIGN,
            "go_sha256": go_pin, "production_argv_sha256": GO_FIELDS["production_argv_sha256"],
            "production_contract_sha256": GO_FIELDS["production_contract_sha256"],
            "executor_manifest_sha256": manifest_pin, "synthetic_verification_seal_sha256": verification_pin}


def authorize(root, argv):
    """Verify controller-owned authority before admitting any unit."""
    check(argv == ARGV, "argv differs from the signed contract")
    directory = root / PRIVATE
    pin_rows = manifest_rows(read(directory / "authority.sha256", private=True, limit=1024))
    expected_names = {GO, str(PRIVATE / "EXECUTOR_ATTESTATION.json")}
    check(pin_rows.keys() == expected_names, "GO and executor attestation require independent controller pins")
    go_pin = pin_rows[GO]
    decision = document(pinned(root / GO, go_pin, limit=8192))
    signed_at = decision.pop("signed_at_utc")
    check(canonical(decision) == canonical(GO_FIELDS) and isinstance(signed_at, str) and signed_at.endswith("Z"),
          "unsigned or foreign research decision")
    datetime.fromisoformat(signed_at)
    proof = document(pinned(directory / "EXECUTOR_ATTESTATION.json",
                            pin_rows[str(PRIVATE / "EXECUTOR_ATTESTATION.json")], private=True, limit=8192))
    manifest = read(directory / "EXECUTOR.sha256", private=True)
    verification = read(directory / "FAKE_VERIFICATION.sha256", private=True)
    check(canonical(proof) == canonical(attestation(go_pin, sha(manifest), sha(verification))),
          "foreign executor attestation")
    for name, digest in manifest_rows(verification).items():
        pinned(directory / name, digest, private=True, limit=100 << 20)
    inventory = manifest_rows(manifest)
    check(set(inventory) == set(executor_files(root)), "incomplete executor manifest")
    for name, digest in inventory.items():
        check(executor_digest(root, name) == digest, f"changed executor member: {name}")
    sealed = {name: pinned(root / name, digest) for name, digest in FIXED.items()}
    check(document(sealed[str(QUALIFIED / "PRODUCTION_ARGV.json")]) == argv, "sealed argv differs")
    return document(sealed[INTENT]), {"go_sha256": go_pin, "executor_sha256": sha(manifest),
                                     "attestation_sha256": pin_rows[str(PRIVATE / "EXECUTOR_ATTESTATION.json")]}


@contextlib.contextmanager
def locked():
    fd = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        check(info_ok(os.fstat(fd)), "foreign canonical lock")
        if fd != 9:
            check(not os.path.lexists("/proc/self/fd/9"), "FD 9 already open")
            os.dup2(fd, 9, inheritable=False)
            os.close(fd)
            fd = 9
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def own_group():
    membership = Path("/proc/self/cgroup").read_text().strip().removeprefix("0::")
    check(membership.startswith(f"/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service/")
          and "//" not in membership and ".." not in membership.split("/") and "\n" not in membership,
          "invalid systemd user cgroup")
    group = CGROUP / membership.removeprefix("/")
    check(group.resolve() == group and group.name.endswith(".service"), "unnormalized systemd cgroup")
    return group


def metrics(group):
    return {name: (group / name).read_text() for name in COUNTERS}


def cpu_usec(snapshot):
    return int(dict(line.split() for line in snapshot["cpu.stat"].splitlines())["usage_usec"])


def verify_worker(unit):
    group = own_group()
    check(group.name == unit and os.sched_getaffinity(0) == {0} and not os.path.lexists("/proc/self/fd/9"),
          "foreign worker, affine CPU or FD 9")
    affinity = next(line.split()[1] for line in Path("/proc/self/status").read_text().splitlines()
                    if line.startswith("Cpus_allowed_list:"))
    check(affinity == "0", "CPU 0 proc affinity required")
    check(set((group.parent / "cgroup.subtree_control").read_text().split()) >= {"memory", "pids"}
          and all((group / name).read_text().strip() == value for name, value in UNIT_LIMITS.items()),
          "cgroup controllers or caps differ")
    for ancestor in (group, *group.parents):
        if not ancestor.is_relative_to(CGROUP):
            break
        cap = ancestor / "cpu.max"
        check(not cap.exists() or cap.read_text().split()[0] == "max", "unexpected CPU quota")
    return group


def tree_bytes(path):
    total = 0
    for directory, dirs, files in os.walk(path, followlinks=False):
        for name in [*dirs, *files]:
            info = (Path(directory) / name).lstat()
            check(stat.S_ISDIR(info.st_mode) or info_ok(info, private=True), "unsafe private output entry")
            total += info.st_size
    return total


def scoped_output(out, scratch, command):
    scratch.mkdir(mode=0o700)
    subprocess.run(["/usr/bin/mount", "-t", "tmpfs", "-o",
                    f"size={UNIT_OUTPUT},mode=0700,nosuid,nodev,noexec", "tmpfs", str(scratch)], check=True)
    result = subprocess.run([str(scratch) if arg == str(out) else arg for arg in command],
                            env=DETERMINISTIC_ENV, check=False)
    check(tree_bytes(scratch) <= UNIT_OUTPUT, "worker scratch exceeds disk bound")
    for path in scratch.iterdir():
        check(info_ok(path.lstat(), private=True), "nonregular worker output")
        with (out / path.name).open("xb") as target, path.open("rb") as source:
            shutil.copyfileobj(source, target)
    return result.returncode


def worker(unit, proof, command):
    os.umask(0o077)
    group = verify_worker(unit)
    private_directory(proof)
    write(proof / "cgroup.json", {"group": str(group), "before": metrics(group)})
    resource.setrlimit(resource.RLIMIT_FSIZE, (100 << 20, 100 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with (proof / "worker.log").open("xb") as log:
        ready = proof / "ready"
        with subprocess.Popen(command, env=DETERMINISTIC_ENV, stdout=log, stderr=subprocess.STDOUT) as child:
            if ready.exists():
                address = os.environ["NOTIFY_SOCKET"]
                while not ready.stat().st_size and child.poll() is None:
                    time.sleep(.005)
                if ready.read_bytes() == b"READY\n":
                    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
                        sender.sendto(b"READY=1", "\0" + address[1:] if address.startswith("@") else address)
            status = child.wait()
    write(proof / "exit.json", {"exit": status, "after": metrics(group)})
    return status


def bounded(unit, proof, command, caps, *, controller=None, output=None, notify=False):
    cpu_s, wall_s = caps
    proof.mkdir(mode=0o700)
    run = ["/usr/bin/systemd-run", "--user", "--wait", "--collect", "--pipe", "--quiet", f"--unit={unit}",
           f"--property=Type={'notify' if notify else 'exec'}",
           f"--property=RuntimeMaxSec={min(caps) - 3}s", "--property=TimeoutStopSec=1s",
           "--property=KillMode=control-group", "--property=SendSIGKILL=yes", "--property=CPUAffinity=0",
           "--property=MemoryMax=4G", "--property=MemorySwapMax=0", "--property=TasksMax=64",
           f"--working-directory={ROOT}"]
    if notify:
        ready = proof / "ready"
        ready.touch(mode=0o600, exist_ok=False)
        index = command.index("--remount-ro")
        command = [*command[:index], "--bind", str(ready), str(READY_MOUNT), *command[index:]]
        run += ["--property=TimeoutStartSec=2s", "--property=NotifyAccess=main"]
    if controller:
        run += [f"--property=BindsTo={controller}", f"--property=After={controller}"]
    if output is not None:
        command = ["/usr/bin/unshare", "--user", "--map-root-user", "--mount", "--propagation", "private",
                   str(PYTHON), "-IB", str(Path(__file__)), "--private-output", str(output),
                   str(proof / "scratch"), *command]
    start = time.monotonic_ns()
    call = [*run, str(PYTHON), "-IB", str(Path(__file__)), "--unit-worker", unit, str(proof), *command]
    try:
        with (proof / "systemd.log").open("xb") as log:
            result = subprocess.run(call, check=False, stdin=subprocess.DEVNULL, stdout=log,
                                    stderr=subprocess.STDOUT, timeout=wall_s)
    finally:
        subprocess.run(["/usr/bin/systemctl", "--user", "stop", unit], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
    wall = (time.monotonic_ns() - start) / 1e9
    started = document(read(proof / "cgroup.json", private=True))
    ended = document(read(proof / "exit.json", private=True))
    group = Path(started["group"])
    events = group / "cgroup.events"
    drained = not group.exists() or (events.exists() and "populated 0" in events.read_text().splitlines())
    check(group.is_relative_to(CGROUP / "user.slice") and group.name == unit and drained, "worker not drained")
    captured = ended["after"]
    elapsed_cpu = cpu_usec(captured) / 1e6
    before_events = dict(line.split() for line in started["before"]["memory.events"].splitlines())
    after_events = dict(line.split() for line in captured["memory.events"].splitlines())
    peak = int(captured["memory.peak"])
    record = {"exit": result.returncode, "cpu_s": elapsed_cpu, "wall_s": wall, "memory_peak": peak,
              "drained": drained}
    write(proof / "usage.json", record)
    check(result.returncode == ended["exit"] == 0 and wall <= wall_s and elapsed_cpu <= cpu_s
          and 0 < peak <= MEMORY and all(before_events[key] == after_events[key]
                                         for key in ("max", "oom", "oom_kill", "oom_group_kill")),
          f"unit failed or exceeded its reservation: {unit}")
    return record


def unit_name():
    return f"jepa-native32-{uuid.uuid4().hex}.service"


def stage_layout(intent):
    rows = intent["runtime"]["units"]
    caps = {row["stage"]: (row["cpu_s"], row["wall_s"]) for row in rows}
    check(len(caps) == len(rows) and tuple(map(sum, zip(*caps.values(), strict=True))) == (18547, 18656),
          "invalid production reservations")
    return caps


def append(journal, record):
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    with os.fdopen(os.open(journal, flags, 0o600), "ab") as stream:
        check(info_ok(os.fstat(stream.fileno()), private=True), "invalid private journal")
        stream.write(canonical(record))
        stream.flush()
        os.fsync(stream.fileno())
    sync(journal.parent)


def journal_rows(journal):
    if not os.path.lexists(journal):
        return []
    return [document(line) for line in read(journal, private=True).splitlines()]


def within_reservation(usage, caps):
    return (usage["drained"] is True and usage["exit"] == 0 and 0 <= usage["cpu_s"] <= caps[0]
            and 0 <= usage["wall_s"] <= caps[1] and 0 < usage["memory_peak"] <= MEMORY)


def controller(root, intent, authority, launch, *, pause=None):
    from tools.ops import qualify_stream32_native_vi2 as sealed

    directory = root / PRIVATE
    staging, journal, publication = (root / intent["paths"][name] for name in ("staging", "journal", "publication"))
    reservations = stage_layout(intent)
    sequence = [stage for stage in reservations if not stage.startswith("RESUME_")]
    realization = sha(canonical([DESIGN, authority]))
    parents = {**authority, "realization_id": realization}
    rows = journal_rows(journal)
    check(len(rows) % 2 == 0, "C9: previous unit incomplete")
    staging.mkdir(mode=0o700, exist_ok=True)
    private_directory(staging)
    completed, resumed = [], []
    for admission, terminal in zip(rows[::2], rows[1::2], strict=True):
        stage = admission["unit_stage"]
        allowed = reservations[stage]
        check(admission["event"] == "ADMITTED" and terminal["event"] == "TERMINAL"
              and admission["realization_id"] == terminal["realization_id"] == realization
              and admission["unit_stage"] == terminal["unit_stage"] and terminal["verdict"] == "PASS"
              and admission["cap"] == list(allowed) and admission["parents"] == parents
              and terminal["service"] == admission["service"] and within_reservation(terminal["usage"], allowed),
              "C9: foreign, failed or unbounded unit")
        if stage.startswith("RESUME_"):
            check(completed and stage == "RESUME_" + BOUNDARIES.get(completed[-1], "")
                  and stage not in resumed, "C9: foreign or repeated resume")
            resumed.append(stage)
        else:
            check(stage == sequence[len(completed)], "C9: non-sequential journal")
            completed.append(stage)
        path = publication if stage == "ATOMIC_PUBLICATION" else staging / stage
        pin = sealed.stage_pin(path, DESIGN, parents)
        check(pin == terminal["pin"], "C9: checkpoint differs from journal")
        parents[stage] = pin
    check(not any(item.name.endswith(".pending") for item in staging.iterdir()), "C9: incomplete output")
    if completed == sequence:
        return 0
    if completed:
        remaining = sequence[len(completed):]
        if completed[-1] != "ATOMIC_PUBLICATION":
            checkpoint = BOUNDARIES.get(completed[-1])
            check(checkpoint is not None, "C9: restart outside a sealed boundary")
            resume = "RESUME_" + checkpoint
            if resume not in resumed:
                remaining.insert(0, resume)
    else:
        remaining = sequence
    for stage in remaining:
        caps = reservations[stage]
        start = time.monotonic()
        cpu_start = time.process_time()
        unit = unit_name()
        out = staging / f"{stage}.pending"
        check(tree_bytes(directory) <= DISK - (384 << 20), "C9: private disk reservation refused")
        out.mkdir(mode=0o700)
        origin = {"unit_stage": stage, "realization_id": realization, "service": unit}
        append(journal, {**origin, "event": "ADMITTED", "cap": list(caps), "parents": parents,
                         "remaining": remaining[remaining.index(stage) + 1:],
                         "checkpoint": next((label for key, label in reversed(BOUNDARIES.items()) if key in parents), None)})
        try:
            usage = launch(stage, unit, out, staging, parents)
            check(within_reservation(usage, caps), "C9: invalid worker usage")
            target = publication if stage == "ATOMIC_PUBLICATION" else staging / stage
            sealed.commit_stage(out, DESIGN, parents, stage=target.name)
            pin = sha(sealed._read(out / "STAGE.json"))
            check(tree_bytes(directory) <= DISK and usage["cpu_s"] + time.process_time() - cpu_start <= caps[0]
                  and time.monotonic() - start <= caps[1], "C9: controller and worker exceeded reservation")
            if stage == "ATOMIC_PUBLICATION" and os.path.lexists(target):
                check(sealed.stage_pin(target, DESIGN, parents) == pin, "C9: incompatible existing publication")
                shutil.rmtree(out)
                sync(out.parent)
            else:
                sealed._publish(out, target)
            check(sealed.stage_pin(target, DESIGN, parents) == pin, "C9: published inventory changed")
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            append(journal, {**origin, "event": "TERMINAL", "verdict": "FAIL", "reason": str(error)})
            raise
        append(journal, {**origin, "event": "TERMINAL", "verdict": "PASS", "pin": pin, "usage": usage})
        parents[stage] = pin
        if pause == BOUNDARIES.get(stage) and pause is not None:
            return 76
    return 0


def run(argv):
    check(Path.cwd() == ROOT and Path(__file__).resolve().parents[2] == ROOT, "foreign worktree")
    pinned(GIT, "fedf43eba535cf17afd4cc47a2c97442bd2489d24ff4aa50c402a4fb7a577124")
    for args, expected in ((["branch", "--show-current"], BRANCH), (["rev-parse", "HEAD"], BASE)):
        check(subprocess.check_output([str(GIT), *args], text=True, env=DETERMINISTIC_ENV).strip()
              == expected, "foreign branch or base")
    with locked():
        private_directory(ROOT / PRIVATE)
        intent, authority = authorize(ROOT, argv)
        supervisor = own_group().name
        check(supervisor == "jepa-native32-production.service", "detached production controller required")
        os.umask(0o077)
        os.environ.update(DETERMINISTIC_ENV)
        from tools.ops.stream32_native_production_ops import launch_stage, verify_signed_inputs

        verify_signed_inputs(ROOT, intent)
        evidence = ROOT / PRIVATE / "units"
        evidence.mkdir(mode=0o700, exist_ok=True)
        private_directory(evidence)

        def launch(stage, unit, out, staging, parents):
            command = launch_stage(stage, out, staging, parents, intent)
            return bounded(unit, evidence / unit, command, stage_layout(intent)[stage], controller=supervisor,
                           output=out if stage not in CONTROLLER_STAGES else None, notify=stage in SHORT_AUDITS)

        def interrupt(signum, _frame):
            raise InterruptedError(f"controller interrupted by signal {signum}")

        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(signum, interrupt)
        return controller(ROOT, intent, authority, launch)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    try:
        args = sys.argv[1:]
        if len(args) >= 4 and args[0] == "--unit-worker":
            raise SystemExit(worker(args[1], Path(args[2]), args[3:]))
        if len(args) >= 4 and args[0] == "--private-output":
            raise SystemExit(scoped_output(Path(args[1]), Path(args[2]), args[3:]))
        raise SystemExit(run(ARGV[:2] + args))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"PRODUCTION_AUTHORITY_OR_C9: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(78) from exc
