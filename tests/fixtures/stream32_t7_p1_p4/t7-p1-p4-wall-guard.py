import math
import subprocess
import sys
from pathlib import Path, PurePosixPath


CGROUP_ROOT = Path("/sys/fs/cgroup")


def _text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="ascii")
    except (OSError, UnicodeDecodeError):
        return None


def _integer(raw: str) -> int | None:
    return int(raw) if 0 < len(raw) <= 20 and raw.isascii() and raw.isdecimal() else None


def _pairs(text: str | None) -> dict | None:
    if not text:
        return None
    values = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 2 or fields[0] in values:
            return None
        value = _integer(fields[1])
        if value is None:
            return None
        values[fields[0]] = value
    return values


def read_cgroup(path: Path) -> dict:
    cpu = _pairs(_text(path / "cpu.stat"))
    events = _pairs(_text(path / "memory.events"))
    control = _pairs(_text(path / "cgroup.events"))
    peak = _text(path / "memory.peak")
    return {"drained": control is not None and control.get("populated") == 0,
            "cpu_usec": None if cpu is None else cpu.get("usage_usec"),
            "memory_peak": None if peak is None else _integer(peak.strip()), "memory_events": events}


def wait_for_unit(unit, wall_seconds, *, sample, request_stop, monotonic, pause, stop_grace=20):
    if not all(type(n) in (int, float) and math.isfinite(n) and n >= 0 for n in (wall_seconds, stop_grace)):
        raise ValueError("invalid wall or drain interval")
    deadline = monotonic() + wall_seconds
    stopped_at = None
    while True:
        snapshot = sample(unit)
        if snapshot["terminal"] is True and snapshot["drained"] is True:
            return snapshot
        now = monotonic()
        if stopped_at is None and now >= deadline:
            request_stop(unit)
            stopped_at = monotonic()
        if stopped_at is not None and now >= stopped_at + stop_grace:
            raise TimeoutError(f"cgroup drain is unproven for {unit}")
        pause(1)


def _unit_properties(unit: str) -> dict:
    properties = ("LoadState", "ActiveState", "SubState", "ControlGroup", "RemainAfterExit",
                  "ExecMainCode", "ExecMainStatus", "Result", "CPUUsageNSec")
    try:
        result = subprocess.run(
            ["/usr/bin/systemctl", "--user", "show", unit, "--property=" + ",".join(properties)],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    facts = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    return facts if result.returncode == 0 or facts.get("LoadState") == "not-found" else {}


def _cgroup_directory(name: str) -> Path:
    path = PurePosixPath(name)
    if not path.is_absolute() or path.root != "/" or ".." in path.parts or path.as_posix() != name or len(path.parts) < 2:
        raise ValueError(f"unsafe systemd cgroup: {name!r}")
    return CGROUP_ROOT.joinpath(*path.parts[1:])


def native_sample(unit: str) -> dict:
    facts = _unit_properties(unit)
    absent = facts.get("LoadState") == "not-found"
    terminal = (absent or facts.get("ActiveState") in {"failed", "inactive"}
                or (facts.get("ActiveState"), facts.get("SubState"), facts.get("RemainAfterExit"))
                == ("active", "exited", "yes"))
    name = facts.get("ControlGroup")
    counters = {"drained": terminal and (name == "" or absent), "cpu_usec": None,
                "memory_peak": None, "memory_events": None}
    if name:
        directory = _cgroup_directory(name)
        try:
            directory.stat()
        except FileNotFoundError:
            counters["drained"] = terminal
        except OSError:
            pass
        else:
            counters = read_cgroup(directory)
    if terminal and counters["drained"] and counters["cpu_usec"] is None and not absent:
        ns = _integer(facts.get("CPUUsageNSec", ""))
        counters["cpu_usec"] = ns // 1000 if ns is not None and ns < (1 << 64) - 1 else None
    code, status = facts.get("ExecMainCode"), _integer(facts.get("ExecMainStatus", ""))
    rc = -1
    if code == "1" and status is not None and (status != 0 or facts.get("Result") == "success"):
        rc = status
    elif code in ("2", "3") and status:
        rc = -status
    return {"terminal": terminal, **counters, "returncode": rc if terminal else None}


def native_stop(unit: str) -> None:
    try:
        subprocess.run(["/usr/bin/systemctl", "--user", "stop", "--no-block", unit], timeout=10, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"systemd stop request failed for {unit}: {exc}", file=sys.stderr)
