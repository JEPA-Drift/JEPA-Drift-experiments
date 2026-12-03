import fcntl
import hashlib
import importlib.util
import json
import os
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest


MODULE_NAME = "logs/stream-32-t7-p1-p4/t7-p1-p4-supervisor.py"
REPOSITORY = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "stream32_t7_p1_p4"
SOURCE = FIXTURES / "t7-p1-p4-supervisor.py"
BINDING = hashlib.sha256(b"stream-32-t7-p1-p4 qualification binding").hexdigest()
OTHER_BINDING = hashlib.sha256(b"foreign binding").hexdigest()
TOKEN = "0123456789abcdef0123456789abcdef"
OTHER_TOKEN = "fedcba9876543210fedcba9876543210"
BUDGET_USEC = 10000
RESERVE_USEC = 4000
INVENTORY = {"cal_prefix": "b" * 64, "staging": ["CAL.json"], "checkpoints": {"CAL": "c" * 64}}
LEDGER_KEYS = {"binding", "budget_usec", "spent_usec", "pending", "receipts"}
RECEIPT_KEYS = {"binding", "token", "outcome", "drained", "cpu_measured_usec", "cpu_debited_usec",
                "credit_remaining_usec", "memory_peak", "memory_events", "inventory", "reconciliation_required"}


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _ledger(state):
    return json.loads((state / "ledger.json").read_bytes())


def _observation(outcome, cpu_usec, drained=True, memory_peak=48 * 1024 ** 2, memory_events=None):
    return {"drained": drained, "cpu_usec": cpu_usec, "memory_peak": memory_peak, "memory_events": memory_events,
            "outcome": outcome}


def _run(supervisor, state, outcome="COMPLETE", cpu_usec=2500, token=TOKEN, drained=True, inventory=INVENTORY):
    supervisor.reserve(state, BINDING, BUDGET_USEC, RESERVE_USEC, token)
    return supervisor.settle(state, token, _observation(outcome, cpu_usec, drained=drained), inventory)


def _approval(receipt):
    return {"token": receipt["token"], "receipt_sha256": _sha(Path(receipt["path"])), "inventory": receipt["inventory"],
            "cpu_debited_usec": receipt["cpu_debited_usec"], "credit_remaining_usec": receipt["credit_remaining_usec"],
            "reconciled": receipt["reconciliation_required"]}


def _load_supervisor():
    assert SOURCE.is_file(), f"stream-32 supervisor fixture is absent: {SOURCE.name}"
    spec = importlib.util.spec_from_file_location("t7_p1_p4_supervisor_fixture", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ROOT = REPOSITORY
    return module


@pytest.fixture
def state(tmp_path):
    root = tmp_path / "state"
    root.mkdir()
    return root


@pytest.fixture
def supervisor():
    return _load_supervisor()


def test_runtime_entry_points_are_exposed():
    supervisor = _load_supervisor()
    for name in ("atomic_json", "reserve", "settle", "require_resume"):
        assert callable(getattr(supervisor, name, None)), f"missing entry point: {name}"


def test_atomic_json_publishes_canonical_lf_bytes_by_same_directory_rename(supervisor, tmp_path, monkeypatch):
    events = []
    sync, rename = os.fsync, os.replace

    def recording_sync(fd):
        events.append("dir" if stat.S_ISDIR(os.fstat(fd).st_mode) else "file")
        return sync(fd)

    def recording_rename(src, dst):
        events.append(("replace", Path(src).parent == Path(dst).parent))
        return rename(src, dst)

    monkeypatch.setattr(supervisor.os, "fsync", recording_sync)
    monkeypatch.setattr(supervisor.os, "replace", recording_rename)
    target = tmp_path / "ledger.json"
    supervisor.atomic_json(target, {"state": "RUNNING", "credit_usec": 6000})
    supervisor.atomic_json(tmp_path / "mirror.json", {"credit_usec": 6000, "state": "RUNNING"})
    assert events == ["file", ("replace", True), "dir"] * 2
    payload = target.read_bytes()
    assert payload == (tmp_path / "mirror.json").read_bytes()
    assert payload.endswith(b"\n") and not payload.endswith(b"\n\n")
    assert json.loads(payload) == {"credit_usec": 6000, "state": "RUNNING"}
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["ledger.json", "mirror.json"]


def test_atomic_json_failure_before_replace_preserves_old_bytes_and_leaves_no_temp(supervisor, tmp_path, monkeypatch):
    target = tmp_path / "ledger.json"
    target.write_bytes(b'{"state":"PREVIOUS"}\n')
    sync = os.fsync

    def failing_sync(fd):
        if stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("controlled file fsync failure")
        return sync(fd)

    monkeypatch.setattr(supervisor.os, "fsync", failing_sync)
    with pytest.raises(OSError, match="controlled file fsync failure"):
        supervisor.atomic_json(target, {"state": "RUNNING"})
    assert target.read_bytes() == b'{"state":"PREVIOUS"}\n'
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["ledger.json"]


def test_reserve_is_durable_and_refuses_while_a_reservation_is_pending(supervisor, state):
    ledger = supervisor.reserve(state, BINDING, BUDGET_USEC, RESERVE_USEC, TOKEN)
    assert set(ledger) == LEDGER_KEYS
    assert ledger == {"binding": BINDING, "budget_usec": BUDGET_USEC, "spent_usec": 0,
                      "pending": {"token": TOKEN, "reserve_usec": RESERVE_USEC}, "receipts": []}
    assert _ledger(state) == ledger
    with pytest.raises(ValueError):
        supervisor.reserve(state, BINDING, BUDGET_USEC, RESERVE_USEC, TOKEN)
    with pytest.raises(ValueError):
        supervisor.reserve(state, BINDING, BUDGET_USEC, RESERVE_USEC, OTHER_TOKEN)
    assert _ledger(state) == ledger


def test_reserve_refuses_binding_budget_mismatch_and_inadequate_credit(supervisor, state):
    _run(supervisor, state)
    ledger = _ledger(state)
    for binding, budget, reserve in ((OTHER_BINDING, BUDGET_USEC, RESERVE_USEC),
                                     (BINDING, BUDGET_USEC + 1, RESERVE_USEC),
                                     (BINDING, BUDGET_USEC, BUDGET_USEC)):
        with pytest.raises(ValueError):
            supervisor.reserve(state, binding, budget, reserve, OTHER_TOKEN)
    assert _ledger(state) == ledger


def test_first_reservation_cannot_exceed_budget(supervisor, state):
    with pytest.raises(ValueError):
        supervisor.reserve(state, BINDING, BUDGET_USEC, BUDGET_USEC + 1, TOKEN)
    assert not (state / "ledger.json").exists()


def test_a_settled_token_cannot_be_reserved_again(supervisor, state):
    _run(supervisor, state)
    with pytest.raises(ValueError):
        supervisor.reserve(state, BINDING, BUDGET_USEC, RESERVE_USEC, TOKEN)
    assert _ledger(state)["pending"] is None


@pytest.mark.parametrize("outcome, cpu_usec, debit, reconciliation", [
    ("COMPLETE", 2500, 2500, False),
    ("CAL_COMPLETE", 1200, 1200, False),
    ("STOPPED", 1500, 1500, False),
    ("COMPLETE", None, RESERVE_USEC, True),
    ("CAL_COMPLETE", None, RESERVE_USEC, True),
    ("KILLED", None, RESERVE_USEC, True),
    ("PUBLISHED_WITHOUT_FINAL", 900, RESERVE_USEC, True),
    ("COMPLETE", 9000, 9000, False),
])
def test_settle_charges_the_measurement_or_the_full_reserve(supervisor, state, outcome, cpu_usec, debit, reconciliation):
    receipt = _run(supervisor, state, outcome=outcome, cpu_usec=cpu_usec)
    assert set(receipt) >= RECEIPT_KEYS
    assert receipt["binding"] == BINDING and receipt["token"] == TOKEN
    assert receipt["outcome"] == outcome and receipt["drained"] is True
    assert receipt["cpu_measured_usec"] == cpu_usec
    assert receipt["cpu_debited_usec"] == debit
    assert receipt["credit_remaining_usec"] == BUDGET_USEC - debit
    assert receipt["reconciliation_required"] is reconciliation
    assert receipt["inventory"] == INVENTORY
    path = state / "receipts" / f"{TOKEN}.json"
    assert json.loads(path.read_bytes()) == receipt
    ledger = _ledger(state)
    assert ledger["pending"] is None and ledger["spent_usec"] == debit
    assert ledger["receipts"] == [{"token": TOKEN, "sha256": _sha(path)}]


@pytest.mark.parametrize("change", ["token", "drained", "missing_key", "extra_key", "outcome"])
def test_settle_refuses_false_drainage_foreign_token_or_inexact_observation(supervisor, state, change):
    supervisor.reserve(state, BINDING, BUDGET_USEC, RESERVE_USEC, TOKEN)
    ledger = _ledger(state)
    token = TOKEN
    observation = _observation("COMPLETE", 2500)
    if change == "token":
        token = OTHER_TOKEN
    elif change == "drained":
        observation["drained"] = False
    elif change == "missing_key":
        observation.pop("memory_events")
    elif change == "extra_key":
        observation["exit_status"] = 0
    else:
        observation["outcome"] = "SUCCEEDED"
    with pytest.raises(ValueError):
        supervisor.settle(state, token, observation, INVENTORY)
    assert _ledger(state) == ledger
    assert not (state / "receipts").exists() or not list((state / "receipts").iterdir())


def test_a_settled_receipt_is_never_rewritten_by_a_later_token(supervisor, state):
    _run(supervisor, state)
    digest = _sha(state / "receipts" / f"{TOKEN}.json")
    supervisor.reserve(state, BINDING, BUDGET_USEC, RESERVE_USEC, OTHER_TOKEN)
    with pytest.raises(ValueError):
        supervisor.settle(state, TOKEN, _observation("COMPLETE", 2500), INVENTORY)
    assert _sha(state / "receipts" / f"{TOKEN}.json") == digest
    assert not (state / "receipts" / f"{OTHER_TOKEN}.json").exists()
    assert _ledger(state)["pending"] == {"token": OTHER_TOKEN, "reserve_usec": RESERVE_USEC}


@pytest.mark.parametrize("outcome, cpu_usec", [("KILLED", None), ("PUBLISHED_WITHOUT_FINAL", 900)])
def test_forced_stop_keeps_inventory_and_noncomplete_outcome(supervisor, state, outcome, cpu_usec):
    inventory = {"publication": "e" * 64, "FINAL": None, "phases": ["DEV", "CAL", "HOLD"]}
    receipt = _run(supervisor, state, outcome=outcome, cpu_usec=cpu_usec, inventory=inventory)
    assert receipt["outcome"] == outcome and receipt["inventory"] == inventory
    assert receipt["reconciliation_required"] is True
    assert receipt["cpu_debited_usec"] >= RESERVE_USEC
    assert json.loads((state / "receipts" / f"{TOKEN}.json").read_bytes()) == receipt
    assert _ledger(state)["receipts"][0]["token"] == TOKEN


def test_receipt_is_durable_before_the_ledger_leaves_running(supervisor, state, monkeypatch):
    supervisor.reserve(state, BINDING, BUDGET_USEC, RESERVE_USEC, TOKEN)
    running = _ledger(state)
    atomic = supervisor.atomic_json
    observed = []

    def guarded(path, payload):
        if Path(path).name == "ledger.json":
            observed.append((_ledger(state), (state / "receipts" / f"{TOKEN}.json").is_file()))
        return atomic(path, payload)

    monkeypatch.setattr(supervisor, "atomic_json", guarded)
    observation = {"drained": True, "cpu_usec": None, "memory_peak": None, "memory_events": None, "outcome": "KILLED"}
    receipt = supervisor.settle(state, TOKEN, observation, INVENTORY)
    assert observed == [(running, True)]
    assert running["pending"] == {"token": TOKEN, "reserve_usec": RESERVE_USEC} and running["receipts"] == []
    assert receipt["cpu_measured_usec"] is None and receipt["cpu_debited_usec"] == RESERVE_USEC
    assert receipt["memory_peak"] is None and receipt["memory_events"] is None
    settled = _ledger(state)
    assert settled["pending"] is None
    assert settled["receipts"] == [{"token": TOKEN, "sha256": _sha(state / "receipts" / f"{TOKEN}.json")}]


def test_settlement_retries_after_a_durable_receipt_without_debiting_twice(supervisor, state, monkeypatch):
    supervisor.reserve(state, BINDING, BUDGET_USEC, RESERVE_USEC, TOKEN)
    observation = _observation("KILLED", None)
    atomic = supervisor.atomic_json

    def interrupt(path, payload):
        if path.name == "ledger.json":
            raise OSError("controlled interruption before ledger commit")
        atomic(path, payload)

    with monkeypatch.context() as patch:
        patch.setattr(supervisor, "atomic_json", interrupt)
        with pytest.raises(OSError, match="controlled interruption"):
            supervisor.settle(state, TOKEN, observation, INVENTORY)
    receipt_path = state / "receipts" / f"{TOKEN}.json"
    original = receipt_path.stat().st_ino, receipt_path.read_bytes()
    receipt = supervisor.settle(state, TOKEN, observation, INVENTORY)
    assert (receipt_path.stat().st_ino, receipt_path.read_bytes()) == original
    assert _ledger(state)["spent_usec"] == receipt["cpu_debited_usec"] == RESERVE_USEC


def test_resume_refuses_a_changed_older_receipt(supervisor, state):
    _run(supervisor, state)
    receipt = _run(supervisor, state, token=OTHER_TOKEN)
    receipt["path"] = state / "receipts" / f"{OTHER_TOKEN}.json"
    approval = _approval(receipt)
    (state / "receipts" / f"{TOKEN}.json").write_text("{}\n")
    with pytest.raises(ValueError):
        supervisor.require_resume(state, INVENTORY, approval)


def test_require_resume_demands_an_approval_matching_the_settled_receipt(supervisor, state):
    receipt = _run(supervisor, state)
    receipt["path"] = state / "receipts" / f"{TOKEN}.json"
    ledger = _ledger(state)
    with pytest.raises(ValueError):
        supervisor.require_resume(state, INVENTORY, None)
    assert _ledger(state) == ledger
    assert supervisor.require_resume(state, INVENTORY, _approval(receipt)) is None
    assert _ledger(state) == ledger


@pytest.mark.parametrize("field, value", [
    ("token", OTHER_TOKEN),
    ("receipt_sha256", "0" * 64),
    ("inventory", {"cal_prefix": "f" * 64}),
    ("cpu_debited_usec", 2499),
    ("credit_remaining_usec", 1),
    ("reconciled", True),
])
def test_require_resume_refuses_a_foreign_approval_and_preserves_the_ledger(supervisor, state, field, value):
    receipt = _run(supervisor, state)
    receipt["path"] = state / "receipts" / f"{TOKEN}.json"
    ledger = _ledger(state)
    approval = _approval(receipt)
    approval[field] = value
    with pytest.raises(ValueError):
        supervisor.require_resume(state, INVENTORY, approval)
    assert _ledger(state) == ledger


def test_require_resume_accepts_the_exact_approval_after_a_lost_measurement(supervisor, state):
    receipt = _run(supervisor, state, outcome="KILLED", cpu_usec=None)
    receipt["path"] = state / "receipts" / f"{TOKEN}.json"
    approval = _approval(receipt)
    assert receipt["reconciliation_required"] is True and approval["reconciled"] is True
    assert supervisor.require_resume(state, INVENTORY, approval) is None
    approval["reconciled"] = False
    with pytest.raises(ValueError):
        supervisor.require_resume(state, INVENTORY, approval)


def test_require_resume_compares_the_current_inventory_independently(supervisor, state):
    receipt = _run(supervisor, state)
    receipt["path"] = state / "receipts" / f"{TOKEN}.json"
    approval = _approval(receipt)
    changed = {"cal_prefix": "d" * 64, "staging": ["CAL.json"], "checkpoints": {"CAL": "c" * 64}}
    assert changed != INVENTORY
    with pytest.raises(ValueError):
        supervisor.require_resume(state, changed, approval)
    assert _ledger(state)["receipts"][0]["token"] == TOKEN


def _write_inventory(root, files):
    for name, payload in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)


def _invoke(supervisor, state, launch, observe, *, token=TOKEN, **kwargs):
    assert callable(getattr(supervisor, "invoke", None)), "missing runtime transaction entry point: invoke"
    return supervisor.invoke(
        state, BINDING, BUDGET_USEC, RESERVE_USEC, token, state / "staging", state / "output", launch, observe,
        **kwargs,
    )


@pytest.mark.parametrize("outcome, rc, cpu, drained", [
    ("KILLED", -9, None, True),
    ("PUBLISHED_WITHOUT_FINAL", -9, 900, True),
    ("CAL_COMPLETE", 0, 1730, True),
    ("STOPPED", 2, 2500, True),
    ("KILLED", -9, None, False),
])
def test_invoke_reserves_then_launches_and_only_settles_after_drain(supervisor, state, outcome, rc, cpu, drained):
    cal_only = outcome == "CAL_COMPLETE"
    stage_names = (["design.json", "resources.json", "partitions/group.json",
                    "phases/SETUP.json", "phases/DEV.json", "phases/CAL.json"] if cal_only
                   else ["partitions/group.json"])
    published = {"manifest.json": b'{"status":"COMPLETE"}\n'} if outcome == "PUBLISHED_WITHOUT_FINAL" else {}
    calls = []

    def launch(token):
        assert token == TOKEN
        assert _ledger(state)["pending"] == {"token": TOKEN, "reserve_usec": RESERVE_USEC}
        assert _ledger(state)["receipts"] == []
        _write_inventory(state / "staging", dict.fromkeys(stage_names, b"{}\n"))
        _write_inventory(state / "output", published)
        calls.append("launch")
        return "fixture-handle"

    def observe(handle):
        assert handle == "fixture-handle"
        assert not (state / "receipts" / f"{TOKEN}.json").exists()
        calls.append("observe")
        return {"drained": drained, "cpu_usec": cpu, "memory_peak": None, "memory_events": None,
                "returncode": rc, "clean_stop": outcome == "STOPPED"}

    if not drained:
        with pytest.raises(ValueError, match="drain"):
            _invoke(supervisor, state, launch, observe)
        assert _ledger(state)["pending"]["token"] == TOKEN and not (state / "receipts").exists()
    else:
        receipt = _invoke(supervisor, state, launch, observe, cal_only=cal_only)
        assert receipt["outcome"] == outcome and receipt["cpu_measured_usec"] == cpu
        expected_debit = RESERVE_USEC if rc < 0 else cpu
        assert receipt["cpu_debited_usec"] == expected_debit
        for root, names in (("staging", stage_names), ("output", published)):
            assert receipt["inventory"][root] == {name: _sha(state / root / name) for name in names}
        path = state / "receipts" / f"{TOKEN}.json"
        assert _ledger(state)["receipts"] == [{"token": TOKEN, "sha256": _sha(path)}]
    assert calls == ["launch", "observe"]


def test_invoke_rejects_mutated_partition_before_launching_a_new_token(supervisor, state):
    def launch(token):
        _write_inventory(state / "staging", {"partitions/group.json": b'{"group":1}\n'})
        return token

    def observe(handle):
        assert handle == TOKEN
        return {"drained": True, "cpu_usec": 1730, "memory_peak": None, "memory_events": None,
                "returncode": 2, "clean_stop": True}

    def refuse_launch(token):
        pytest.fail(f"relaunched {token} with mutable inventory")

    receipt = _invoke(supervisor, state, launch, observe)
    approval = _approval({**receipt, "path": state / "receipts" / f"{TOKEN}.json"})
    _write_inventory(state / "staging", {"partitions/group.json": b'{"group":2}\n'})
    with pytest.raises(ValueError, match="inventory"):
        _invoke(supervisor, state, refuse_launch, observe, token=OTHER_TOKEN, approval=approval)
    assert _ledger(state)["pending"] is None and len(_ledger(state)["receipts"]) == 1


def test_worker_with_lock_guards_fd_nine_and_returns_75(tmp_path):
    worker = SOURCE.with_name("t7-p1-p4-worker.sh")
    assert worker.is_file(), worker
    lock = tmp_path / "worker.lock"
    marker = tmp_path / "child-ran"
    command = (
        'test ! -e "/proc/$$/fd/9" || exit 91\n'
        '/usr/bin/flock -n -E 75 "$1" true\n'
        'test "$?" -eq 75 || exit 92\n'
        'touch "$2"'
    )
    argv = ["/usr/bin/bash", "-c", '. "$1" && worker_with_lock "$2" /usr/bin/bash -c "$3" _ "$2" "$4"',
            "_", str(worker), str(lock), command, str(marker)]
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        blocked = subprocess.run(argv, capture_output=True, text=True, timeout=5)
        assert blocked.returncode == 75 and not marker.exists(), blocked
    held = subprocess.run(argv, capture_output=True, text=True, timeout=5)
    assert held.returncode == 0 and marker.is_file(), held
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_wall_guard_read_cgroup_separates_drain_from_cpu_loss(tmp_path):
    guard = SOURCE.with_name("t7-p1-p4-wall-guard.py")
    assert guard.is_file(), guard
    spec = importlib.util.spec_from_file_location("_stream32_wall_guard", guard)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _write_inventory(tmp_path, {
        "cpu.stat": b"usage_usec 17300\nuser_usec 10000\nsystem_usec 7300\n",
        "memory.peak": b"20480\n", "memory.events": b"oom 0\noom_kill 0\n",
        "cgroup.events": b"populated 1\nfrozen 0\n",
    })
    assert module.read_cgroup(tmp_path) == {"drained": False, "cpu_usec": 17300,
                                           "memory_peak": 20480, "memory_events": {"oom": 0, "oom_kill": 0}}
    (tmp_path / "cgroup.events").write_text("populated 0\n")
    (tmp_path / "cpu.stat").unlink()
    lost = module.read_cgroup(tmp_path)
    assert lost["drained"] is True and lost["cpu_usec"] is None
    (tmp_path / "cgroup.events").unlink()
    assert module.read_cgroup(tmp_path)["drained"] is False


def test_record_notification_reports_manual_fallback_without_runtime_work(supervisor, state):
    receipt = _run(supervisor, state, outcome="KILLED", cpu_usec=None)
    assert callable(getattr(supervisor, "record_notification", None)), "missing notification entry point"
    assert supervisor.record_notification(state, TOKEN, False) == "MANUAL_FALLBACK"
    notification = json.loads((state / "notification.json").read_bytes())
    assert notification == {"token": TOKEN, "notification": "MANUAL_FALLBACK"}
    status = supervisor.manual_status(state)
    assert status["notification"] == "MANUAL_FALLBACK" and status["receipt"] == receipt


@pytest.mark.parametrize("case", [
    "coherent", "technical_go", "unpinned_go", "edited_go", "authorized_science", "scientific_bytes",
    "code_bytes", "tool_bytes", "seed", "design", "stage", "workers", "reserve", "deadline", "envelope",
    "output_alias", "output_symlink", "log_symlink", "protected_output",
])
def test_verify_launch_intent_binds_authority_and_refuses_drift(supervisor, tmp_path, case):
    root = tmp_path / "repo"
    paths = {
        "go": root / "prompts/GO-fixture.json", "intent": root / "prompts/intent.json",
        "science": root / "configs/science.yaml", "authorized": root / "configs/authorized.yaml",
        "code": root / "experiments/producer.py", "tool": root / "logs/stream-32-t7-p1-p4/worker.sh",
    }

    def write(name, document):
        path = paths[name]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode())
        return {"path": path.relative_to(root).as_posix(), "sha256": _sha(path)}

    code, tool = write("code", {}), write("tool", {})
    campaign = "T7_P1_P4_QUAL_SMOKE"
    schema = "pca_info_online/t7_p1_p4/1"
    envelope = {"memory_max_gib": 8, "cpu_hours_max": 2.0, "wall_seconds_per_invocation": 2700, "jobs_max": 1}
    cal_key = ["CAL_NULL", campaign, "FITTED_LW_T7", 239, 0, "RESIDUAL", "COMMON"]
    cal_name = json.dumps(cal_key, separators=(",", ":"))
    science = {"campaign": campaign, "replicates": 4, "authorization": None}
    scope = {
        "mode": "smoke", "design_id": BINDING, "seed_plan_sha256": OTHER_BINDING,
        "scientific_yaml": write("science", science), "files": {ref["path"]: ref["sha256"] for ref in (code, tool)},
        "output_dir": "results/pca_info_online/t7-p1-p4-fixture",
        "log_dir": "logs/stream-32-t7-p1-p4/runs/fixture", "jobs": 1,
        "envelope": envelope, "application_wall_seconds": 2000,
        "cal_reserves": {cal_name: {"cpu_seconds": 100, "wall_seconds": 120}},
    }
    producer = SimpleNamespace(
        T7_P1_P4_SCHEMA=schema, load_config=lambda p: json.loads(p.read_bytes()),
        design_descriptor=lambda cfg, mode: {"schema_version": schema, "mode": mode, "campaign": cfg["campaign"],
                                             "code": {code["path"]: code["sha256"]},
                                             "seed_plan_sha256": OTHER_BINDING, "envelope": envelope},
        design_id=lambda desc: BINDING, authorize=lambda mode, cfg, desc, jobs: cfg["authorization"],
        partition_plan=lambda desc: {"CAL": [cal_key]},
        _positive_reserve=lambda r: (isinstance(r, dict) and set(r) == {"cpu_seconds", "wall_seconds"}
                                     and all(type(value) in (int, float) and value > 0 for value in r.values())),
    )
    changes = {
        "seed": {"seed_plan_sha256": "0" * 64}, "design": {"design_id": "0" * 64}, "stage": {"mode": "pilot"},
        "workers": {"jobs": 2}, "reserve": {"cal_reserves": {cal_name: {"cpu_seconds": 0, "wall_seconds": 120}}},
        "deadline": {"application_wall_seconds": 2701},
        "envelope": {"envelope": {**envelope, "memory_max_gib": 9}},
        "output_alias": {"output_dir": "results/pca_info_online/../pca_info_online/t7-p1-p4-fixture"},
        "protected_output": {"output_dir": "results/pca_info_online/t7-full"},
    }
    scope.update(changes.get(case, {}))
    go = {"decision": "TECHNICAL_GO" if case == "technical_go" else "RUNTIME_GO"}
    if case != "unpinned_go":
        go["scope"] = scope
    ref = write("go", go)
    auth = {"stage": scope["mode"], "design_id": scope["design_id"], "go_reference": ref}
    authorized = {**science, "authorization": auth}
    if case == "authorized_science":
        authorized["replicates"] = 5
    write("intent", {"go_reference": ref, "scope": scope, "authorized_yaml": write("authorized", authorized)})
    changed = {"edited_go": "go", "scientific_bytes": "science", "code_bytes": "code", "tool_bytes": "tool"}
    if case in changed:
        paths[changed[case]].write_bytes(b'{"altered":true}\n')
    output, log_dir = root / scope["output_dir"], root / scope["log_dir"]
    if case in ("output_symlink", "log_symlink"):
        alias = output.parent if case == "output_symlink" else log_dir
        alias.parent.mkdir(parents=True, exist_ok=True)
        target = tmp_path / "foreign"
        target.mkdir()
        alias.symlink_to(target, target_is_directory=True)

    before = {p.relative_to(root) for p in root.rglob("*")}
    assert callable(getattr(supervisor, "verify_launch_intent", None)), "missing launch-intent preflight"
    args = (root, paths["intent"], producer, (tool["path"],))
    if case == "coherent":
        verified = supervisor.verify_launch_intent(*args)
        assert len(verified["binding"]) == 64 and int(verified["binding"], 16) >= 0
        assert verified["scope"] == scope and verified["output"] == output
        assert verified["state"] == log_dir / "invocations"
        assert verified["staging"] == log_dir / "staging" / BINDING[:16]
    else:
        with pytest.raises(ValueError):
            supervisor.verify_launch_intent(*args)
    assert {p.relative_to(root) for p in root.rglob("*")} == before


def test_verify_launch_intent_accepts_native_yaml_and_descriptor(supervisor, tmp_path, monkeypatch):
    import yaml

    from experiments import pca_info_online as producer

    source = producer.CODE_ROOT / "configs/pca_info_online_t7_p1_p4_qual_cal10k.yaml"
    science = producer.load_config(source)
    desc = producer.design_descriptor(science, "smoke")
    did = producer.design_id(desc)

    def write(path, data):
        _write_inventory(tmp_path, {path: data})
        return {"path": path, "sha256": _sha(tmp_path / path)}

    tool = write("logs/stream-32-t7-p1-p4/worker.sh", b"fixture worker\n")
    for name in desc["code"]:
        write(name, (producer.CODE_ROOT / name).read_bytes())
    scope = {
        "mode": "smoke", "design_id": did, "seed_plan_sha256": desc["seed_plan_sha256"], "jobs": 1,
        "scientific_yaml": write("configs/science.yaml", source.read_bytes()),
        "files": {**desc["code"], tool["path"]: tool["sha256"]}, "envelope": desc["envelope"],
        "output_dir": "results/pca_info_online/t7-p1-p4-native", "log_dir": "logs/stream-32-t7-p1-p4/runs/native",
        "application_wall_seconds": 2000, "cal_reserves": {
            producer.pdb.canon(key): {"cpu_seconds": 250.5, "wall_seconds": 300}
            for key in producer.partition_plan(desc)["CAL"]
        },
    }
    go = write("prompts/GO-fixture.json", supervisor._canonical({"decision": "RUNTIME_GO", "scope": scope}))
    auth = {"stage": "smoke", "design_id": did, "go_reference": go}
    authorized = write("configs/authorized.yaml", yaml.safe_dump({**science, "authorization": auth}).encode())
    intent = write("prompts/intent.json", supervisor._canonical({
        "scope": scope, "go_reference": go, "authorized_yaml": authorized,
    }))
    monkeypatch.setattr(producer, "REPO_ROOT", tmp_path)
    assert callable(getattr(supervisor, "verify_launch_intent", None)), "missing launch-intent preflight"
    verified = supervisor.verify_launch_intent(tmp_path, tmp_path / intent["path"], producer, (tool["path"],))
    assert verified["binding"] == intent["sha256"] and verified["authorized_path"] == tmp_path / authorized["path"]
    assert not verified["log_dir"].exists() and not verified["output"].exists()


@pytest.mark.parametrize("resume", [False, True])
def test_build_compute_command_targets_transient_user_unit(tmp_path, supervisor, resume):
    root, intent = tmp_path / "repo", tmp_path / "repo/prompts/intent.json"
    verified = {"scope": {"envelope": {"memory_max_gib": 8, "wall_seconds_per_invocation": 2700}},
                "state": root / "logs/state", "binding": BINDING}
    assert callable(getattr(supervisor, "build_compute_command", None)), "missing systemd compute command builder"
    argv = supervisor.build_compute_command(root, intent, verified, TOKEN, 7, 2700, resume=resume)
    assert argv[0] == "/usr/bin/systemd-run"
    assert {"--user", f"--unit=jepa-t7-p1-p4-run-{TOKEN}.service"} <= set(argv)
    props = {
        "CPUAccounting=yes", "MemoryAccounting=yes", "CPUQuota=100%", "CPUAffinity=7", "MemoryMax=8589934592",
        "RuntimeMaxSec=2700", "KillMode=control-group", "RemainAfterExit=yes",
    }
    assert {f"--property={prop}" for prop in props} <= set(argv)
    variables = {"OMP_NUM_THREADS=1", "MKL_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
                 "MKL_CBWR=COMPATIBLE", "PYTHONHASHSEED=42", "MPLBACKEND=Agg"}
    assert {f"--setenv={entry}" for entry in variables} <= set(argv)
    tail = argv[argv.index("--") + 1:]
    assert tail[:4] == [str(root / ".venv/bin/python"), "-B", str(root / MODULE_NAME), "compute"]
    assert str(intent) in tail and TOKEN in tail
    assert tail.count("--resume") == int(resume)


_THREAD_VARIABLES = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")
MEMORY_MAX_BYTES = 8589934592


def _compute_fixture(supervisor, monkeypatch, tmp_path, *, foreign=False, controllers="cpu memory pids",
                     cpu_max="10000 100000", memory_max=str(MEMORY_MAX_BYTES), cpu_stat="usage_usec 0\n",
                     affinity=(7,), threads=("1", "1", "1")):
    state = tmp_path / "state"
    state.mkdir()
    supervisor.reserve(state, BINDING, BUDGET_USEC, RESERVE_USEC, TOKEN)
    token = OTHER_TOKEN if foreign else TOKEN
    group = f"/app.slice/{supervisor.compute_unit(token)}"
    cgroup_root = tmp_path / "sys/fs/cgroup"
    unit = cgroup_root / group.lstrip("/")
    unit.mkdir(parents=True)
    (unit / "cgroup.controllers").write_text(f"{controllers}\n")
    if cpu_max is not None:
        (unit / "cpu.max").write_text(f"{cpu_max}\n")
    if memory_max is not None:
        (unit / "memory.max").write_text(f"{memory_max}\n")
    if cpu_stat is not None:
        (unit / "cpu.stat").write_text(cpu_stat)
    proc = tmp_path / "proc/self/cgroup"
    proc.parent.mkdir(parents=True)
    proc.write_text(f"0::{group}\n")
    remap = {"/proc/self/cgroup": proc, "/sys/fs/cgroup": cgroup_root}
    monkeypatch.setattr(supervisor, "Path", lambda value: remap.get(str(value), Path(value)))
    monkeypatch.setattr(supervisor.os, "sched_getaffinity", lambda _pid: set(affinity))
    for name, value in zip(_THREAD_VARIABLES, threads):
        monkeypatch.setenv(name, value)
    verified = {
        "state": state, "binding": BINDING, "staging": tmp_path / "staging",
        "authorized_path": tmp_path / "authorized.yaml", "output": tmp_path / "results",
        "log_dir": tmp_path / "logs",
        "scope": {"mode": "smoke", "cal_reserves": {},
                  "envelope": {"memory_max_gib": 8, "wall_seconds_per_invocation": 2700}},
    }
    calls = []

    def main(argv, runtime=None):
        calls.append((argv, runtime))
        return 0

    producer = SimpleNamespace(main=main, ResourceBlocked=RuntimeError)
    args = SimpleNamespace(token=TOKEN, cpu=7, resume=False, deadline=2700)
    return args, verified, producer, calls


@pytest.mark.parametrize("controllers,cpu_max", [("memory pids", None), ("cpu memory pids", "10000 100000")],
                         ids=["memory-pids", "cpu-bounded"])
def test_compute_accepts_delegated_cgroup(tmp_path, supervisor, monkeypatch, controllers, cpu_max):
    args, verified, producer, calls = _compute_fixture(supervisor, monkeypatch, tmp_path,
                                                       controllers=controllers, cpu_max=cpu_max)
    assert supervisor._compute(args, verified, producer) == 0
    assert len(calls) == 1
    argv, runtime = calls[0]
    assert argv[:4] == ["--config", str(verified["authorized_path"]), "--mode", "smoke"]
    assert argv[argv.index("--jobs") + 1] == "1"
    assert str(verified["output"]) in argv and str(verified["log_dir"]) in argv
    assert runtime == {"token": TOKEN, "cal_reserves": verified["scope"]["cal_reserves"], "deadline": 2700}


@pytest.mark.parametrize("overrides,error", [
    pytest.param({"cpu_max": None}, (ValueError, OSError), id="cpu-max-missing"),
    pytest.param({"cpu_max": "max 100000"}, ValueError, id="cpu-max-unlimited"),
    pytest.param({"cpu_max": "100001 100000"}, ValueError, id="cpu-max-over-one-core"),
    pytest.param({"memory_max": None}, (ValueError, OSError), id="memory-max-missing"),
    pytest.param({"memory_max": "max"}, ValueError, id="memory-max-unlimited"),
    pytest.param({"memory_max": "0"}, ValueError, id="memory-max-zero"),
    pytest.param({"memory_max": str(MEMORY_MAX_BYTES + 4096)}, ValueError, id="memory-max-excessive"),
    pytest.param({"cpu_stat": None}, (ValueError, OSError), id="cpu-stat-missing"),
    pytest.param({"affinity": (7, 8)}, ValueError, id="affinity-multicore"),
    pytest.param({"foreign": True}, ValueError, id="foreign-unit"),
    pytest.param({"threads": ("2", "1", "1")}, ValueError, id="omp-threads-not-one"),
    pytest.param({"threads": ("1", "2", "1")}, ValueError, id="mkl-threads-not-one"),
    pytest.param({"threads": ("1", "1", "2")}, ValueError, id="openblas-threads-not-one"),
])
def test_compute_refuses_out_of_contract_cgroup(tmp_path, supervisor, monkeypatch, overrides, error):
    args, verified, producer, calls = _compute_fixture(supervisor, monkeypatch, tmp_path, **overrides)
    with pytest.raises(error):
        supervisor._compute(args, verified, producer)
    assert calls == []


@pytest.mark.parametrize("wall_stop", [False, True])
def test_wait_for_unit_uses_terminal_cpu_only_after_drain(wall_stop):
    source = SOURCE.with_name("t7-p1-p4-wall-guard.py")
    spec = importlib.util.spec_from_file_location("_stream32_wall_guard", source)
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    assert callable(getattr(guard, "wait_for_unit", None)), "missing wall/drain wait helper"
    clock, seen, stops = [0.0], [], []
    unit = f"jepa-t7-p1-p4-run-{TOKEN}.service"
    active = {"terminal": False, "drained": False, "cpu_usec": 1000, "memory_peak": 4096,
              "memory_events": {"oom": 0}, "returncode": None}
    draining = {**active, "terminal": True, "cpu_usec": 1200}
    final = {**draining, "drained": True, "cpu_usec": 900 if wall_stop else None,
             "returncode": -15 if wall_stop else 0}
    after = iter((draining, final) if wall_stop else (active, draining, final))

    def sample(name):
        seen.append(name)
        assert len(seen) <= 64, seen
        return active if wall_stop and not stops else next(after)

    def pause(seconds):
        clock[0] += seconds

    result = guard.wait_for_unit(unit, 2 if wall_stop else 600, sample=sample, request_stop=stops.append,
                                 monotonic=lambda: clock[0], pause=pause, stop_grace=5)
    assert stops == ([unit] if wall_stop else [])
    assert len(seen) >= 3 and set(seen) == {unit}
    assert result["drained"] is True and result["cpu_usec"] == final["cpu_usec"]
    assert result["returncode"] == final["returncode"] and result["memory_events"] == final["memory_events"]


def test_launcher_cli_refuses_missing_intent_without_systemd(supervisor, tmp_path, monkeypatch, capsys):
    def unexpected_systemd(*args, **kwargs):
        pytest.fail(f"systemd called without written authorization: {args}")

    monkeypatch.setattr(supervisor, "ROOT", tmp_path, raising=False)
    monkeypatch.setattr(supervisor, "_load_producer", lambda: None, raising=False)
    monkeypatch.setattr(subprocess, "run", unexpected_systemd)
    assert callable(getattr(supervisor, "main", None)), "missing public runtime launcher CLI"
    assert supervisor.main(["run", str(tmp_path / "prompts/missing.json")]) == 2
    assert capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_status_cli_reads_manual_fallback_without_systemd(supervisor, tmp_path, monkeypatch, capsys):
    state = tmp_path / "logs/stream-32-t7-p1-p4/runs/fixture/invocations"
    state.mkdir(parents=True)
    receipt = _run(supervisor, state, outcome="KILLED", cpu_usec=None)
    supervisor.record_notification(state, TOKEN, False)

    def unexpected_systemd(*args, **kwargs):
        pytest.fail(f"status unexpectedly called subprocess: {args}")

    monkeypatch.setattr(supervisor, "ROOT", tmp_path, raising=False)
    monkeypatch.setattr(subprocess, "run", unexpected_systemd)
    assert callable(getattr(supervisor, "main", None)), "missing public runtime launcher CLI"
    assert supervisor.main(["status", "fixture"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["notification"] == "MANUAL_FALLBACK" and status["receipt"] == receipt
