import ast
from pathlib import Path

import pytest

from experiments import jepa_gaussian_budget as budget
from experiments import jepa_gaussian_state as state

DID, GO = "a" * 64, "b" * 64
LIMITS = {"cpu_seconds": 100.0, "wall_seconds": 200.0, "ram_bytes": 1 << 30, "disk_bytes": 1 << 20, "cpu_jobs": 1,
          "gpus": 0, "profile_sha256": "c" * 64}


@pytest.fixture
def env(tmp_path):
    folder = tmp_path / "cg"
    folder.mkdir()
    for name, text in (("cpu.max", "100000 100000\n"), ("memory.max", f"{1 << 30}\n"), ("memory.peak", "4096\n")):
        (folder / name).write_text(text)
    (tmp_path / "stage").mkdir()
    return {"t": {"cpu": 1.0, "mono": 10.0, "real": 1000.0}, "folder": folder, "root": tmp_path / "stage", "arms": [],
            "ledger": budget.ledger_path(tmp_path / "wt", DID),
            "grant": {"design_id": DID, "go_sha256": GO, "resume": True, "budget": dict(LIMITS)}}


def enter(e, resume=False, grant=None):
    t = e["t"]
    return budget.pilot_budget(e["root"], e["ledger"], {**e["grant"], **(grant or {})}, resume=resume,
                               folder=e["folder"], clocks=(lambda: t["cpu"], lambda: t["mono"], lambda: t["real"]),
                               arm=lambda cpu, wall: e["arms"].append((cpu, wall)))


def ledger(e):
    return state._loads(e["ledger"].read_bytes())


def seed(e, **kw):
    doc = {"schema": budget.SCHEMA, "design_id": DID, "go_sha256": GO, "budget": LIMITS, "status": "OPEN",
           "sessions": 1, "phase": "TRAIN", "reason": None, "cpu_seconds": 20.0, "wall_seconds": 30.0,
           "ram_bytes": 4096, "disk_bytes": 0, "stamp": 1000.0, **kw}
    e["ledger"].parent.mkdir(parents=True, exist_ok=True)
    e["ledger"].write_bytes((state.canon(doc) + "\n").encode())


def test_positive_budget_accounts_temporary_and_pending_bytes_then_closes(env):
    with enter(env) as guard:
        guard("TRAIN")
        env["t"].update(cpu=6.0, mono=16.0, real=1006.0)
        (env["root"] / ".tmp-ckpt-x").write_bytes(b"x" * 100)
        guard.reserve("EXPORT", 50)
        assert ledger(env)["status"] == "OPEN" and ledger(env)["disk_bytes"] >= 150
    doc = ledger(env)
    assert (doc["status"], doc["sessions"], doc["cpu_seconds"], doc["wall_seconds"]) == ("CLOSED", 1, 6.0, 6.0)
    assert env["arms"] == [(100, 200), (None, 0)]


@pytest.mark.parametrize("name,text", [("cpu.max", "max 100000\n"), ("cpu.max", "200000 100000\n"), ("cpu.max", None),
                                       ("memory.max", "max\n"), ("memory.max", f"{(1 << 30) + 1}\n"),
                                       ("memory.max", "-1\n")])
def test_missing_unbounded_or_loose_caps_refuse_before_any_ledger(env, name, text, monkeypatch):
    monkeypatch.setattr(budget.os, "sched_getaffinity", lambda pid: {0, 1})
    path = env["folder"] / name
    path.unlink() if text is None else path.write_text(text)
    with pytest.raises(state.AuthorizationRefused), enter(env):
        pass
    assert not env["ledger"].exists() and env["arms"] == []


def test_missing_cpu_controller_uses_scheduler_affinity(env, monkeypatch):
    (env["folder"] / "cpu.max").unlink()
    monkeypatch.setattr(budget.os, "sched_getaffinity", lambda pid: {7})
    with enter(env) as guard:
        guard("TRAIN")
    assert ledger(env)["status"] == "CLOSED"


@pytest.mark.parametrize("bad", [{"gpus": 1}, {"cpu_jobs": 2}, {"cpu_seconds": float("inf")}, {"ram_bytes": None}])
def test_unbounded_grant_refused(env, bad):
    with pytest.raises(state.AuthorizationRefused), enter(env, False, {"budget": {**LIMITS, **bad}}):
        pass


@pytest.mark.parametrize("change", [{"peak": "oops\n"}, {"peak": f"{(1 << 30) + 1}\n"}, {"cpu": 100.0},
                                    {"mono": 210.0}, {"cpu": 0.5}, {"real": 999.0}, {"cpu": float("inf")}, {"pending": (1 << 20) + 1}])
def test_malformed_over_limit_decayed_or_projected_counters_block(env, change):
    with pytest.raises(budget.BudgetExceeded), enter(env) as guard:
        guard("TRAIN")
        if "peak" in change:
            (env["folder"] / "memory.peak").write_text(change["peak"])
        env["t"].update({k: v for k, v in change.items() if k in env["t"]})
        guard.reserve("CAL", change.get("pending", 0))
    doc = ledger(env)
    assert doc["status"] == budget.BLOCKED and doc["reason"].startswith("CAL:") and env["arms"][-1] == (None, 0)


def test_resume_denied_without_go_permission(env):
    seed(env)
    with pytest.raises(state.AuthorizationRefused), enter(env, True, {"resume": False}):
        pass
    assert ledger(env)["sessions"] == 1


def test_interrupted_resume_charges_elapsed_wall_then_accumulates(env):
    seed(env, stamp=950.0)
    env["t"]["cpu"] = 2.0
    with enter(env, True) as guard:
        assert (ledger(env)["cpu_seconds"], ledger(env)["wall_seconds"], ledger(env)["sessions"]) == (70.0, 80.0, 2)
        env["t"].update(mono=15.0, real=1005.0)
        guard("HOLD")
    doc = ledger(env)
    assert (doc["status"], doc["cpu_seconds"], doc["wall_seconds"]) == ("CLOSED", 72.0, 85.0)
    assert env["arms"][0] == (30, 120)


def test_exception_suspends_and_resume_charges_no_gap(env):
    with pytest.raises(RuntimeError), enter(env) as guard:
        guard("TRAIN")
        raise RuntimeError("stop")
    assert ledger(env)["status"] == "SUSPENDED"
    env["t"]["real"] = 5000.0
    with enter(env, True):
        assert (ledger(env)["cpu_seconds"], ledger(env)["sessions"]) == (1.0, 2)
    assert ledger(env)["status"] == "CLOSED"


@pytest.mark.parametrize("kw,grant,error", [
    ({"stamp": 900.0}, None, budget.BudgetExceeded), ({"stamp": 2000.0}, None, state.AuthorizationRefused),
    ({"status": "CLOSED"}, None, state.AuthorizationRefused),
    ({"status": budget.BLOCKED}, None, state.AuthorizationRefused),
    ({}, {"go_sha256": "d" * 64}, state.AuthorizationRefused),
    ({"design_id": "e" * 64}, None, state.AuthorizationRefused)])
def test_resume_needs_same_grant_open_ledger_monotone_clock_and_remaining_budget(env, kw, grant, error):
    seed(env, **kw)
    with pytest.raises(error), enter(env, True, grant):
        pass
    assert env["arms"] == []
    assert ledger(env)["status"] == (budget.BLOCKED if error is budget.BudgetExceeded else kw.get("status", "OPEN"))


@pytest.mark.parametrize("damage", ["missing", "empty", "noncanonical", "extra", "negative", "overflow"])
def test_missing_or_corrupt_ledger_is_integrity_failure(env, damage):
    if damage != "missing":
        seed(env, **({"extra": 1} if damage == "extra" else {"cpu_seconds": -1.0} if damage == "negative" else {}))
    if damage == "empty":
        env["ledger"].write_bytes(b"")
    if damage == "noncanonical":
        env["ledger"].write_bytes(env["ledger"].read_bytes().replace(b",", b", ", 1))
    if damage == "overflow":
        env["ledger"].write_bytes(env["ledger"].read_bytes().replace(b'"cpu_seconds":20.0', b'"cpu_seconds":1e999'))
    with pytest.raises(state.StageCorrupt), enter(env, True):
        pass


def test_fresh_run_never_overwrites_a_ledger_or_accepts_a_free_path(env, tmp_path):
    seed(env)
    before = env["ledger"].read_bytes()
    with pytest.raises(state.AuthorizationRefused), enter(env):
        pass
    assert env["ledger"].read_bytes() == before
    env["ledger"] = tmp_path / "elsewhere" / f"{DID}.json"
    with pytest.raises(state.AuthorizationRefused), enter(env):
        pass


def test_controller_is_pure_python_without_torch_lock_or_spawn():
    tree = ast.parse(Path(budget.__file__).read_text())
    mods = {n.module if isinstance(n, ast.ImportFrom) else a.name for n in ast.walk(tree)
            if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert mods <= {"os", "resource", "signal", "tempfile", "time", "contextlib", "math", "pathlib", "experiments"}


def test_os_limit_exception_seals_terminal_budget_state(env):
    with pytest.raises(budget.BudgetExceeded, match="wall limit"), enter(env) as guard:
        guard("TRAIN")
        raise budget.BudgetExceeded("wall limit")
    assert ledger(env)["status"] == budget.BLOCKED and ledger(env)["reason"] == "wall limit"
