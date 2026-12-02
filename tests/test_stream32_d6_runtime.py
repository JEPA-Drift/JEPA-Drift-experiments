"""Stream 32-D6 · A2/R7 runtime CPU ledger and cgroup v2 helpers on synthetic filesystem fixtures only."""
import contextlib
import dataclasses
import fcntl
import importlib
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

QUAL_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "pca_info_online_d6_qual_synthetic.yaml"
DESIGN, GO = "d" * 64, tuple(f"{i:064x}" for i in range(1, 4))
TOKENS = tuple(str(uuid.UUID(int=i, version=4)) for i in range(41, 45))
SMALL = {"jobs": 1, "cpu_seconds_total": 7, "invocation_cpu_reserve_seconds": 3, "application_wall_seconds": 1,
         "systemd_wall_seconds": 2, "stop_grace_seconds": 1, "memory_max_bytes": 1 << 30,
         "staging_free_min_bytes": 1 << 20}
EVENTS = {"low": 0, "high": 0, "max": 0, "oom": 0, "oom_kill": 0}


@pytest.fixture
def rt():
    return importlib.import_module("tools.ops.stream32_d6_runtime")


def _head(n):
    return {"journal_sha256": DESIGN if n == 0 else f"{n:064x}", "journal_entries": n}


def _snap(rt, cpu, populated, *, removed=False, drop=()):
    values = {"cpu.stat": cpu, "memory.peak": 4096, "memory.events": EVENTS, "cgroup.events": populated}
    return rt.Snapshot(removed, {name: rt.Reading(rt.MISSING) if removed or name in drop
                                 else rt.Reading(rt.PRESENT, value) for name, value in values.items()})


def _measured(rt, plan, cpu):
    guard = rt.Guard(plan, 0)
    assert guard.observe(1_000, _snap(rt, cpu // 2, 1), None, rt.Affinity(True, 2, 0, ())) == "CONTINUE"
    assert guard.observe(2_000, _snap(rt, cpu, 0), "success") == "DONE"
    verdict = guard.verdict()
    assert (verdict["status"], verdict["success"], verdict["cpu_usage_usec"]) == (rt.MEASURED, True, cpu)
    return verdict


def _ledger(rt, root):
    plan = rt.budget(SMALL)
    rt.create_ledger(root, DESIGN, plan)
    rt.reserve(root, DESIGN, plan, go_sha256=GO[0], token=TOKENS[0], journal=_head(0))
    return plan


def _settle(rt, root, plan, i, verdict, journal=None):
    return rt.settle(root, DESIGN, plan, go_sha256=GO[i], token=TOKENS[i], journal=journal or _head(i + 1),
                     observation=verdict)


def _reserve(rt, root, plan, i, journal, resume):
    return rt.reserve(root, DESIGN, plan, go_sha256=GO[i], token=TOKENS[i], journal=_head(journal), resume=resume)


def test_r7_signed_envelope_converts_to_exact_microseconds_and_disk_floor(rt):
    envelope, _ = rt.d6._envelope(yaml.safe_load(QUAL_CONFIG.read_text())["runtime"])
    plan = rt.budget(envelope)
    assert plan[:6] == (rt.d6.canonical_sha256(envelope), 21_600_000_000, 2_722_000_000, 2_000_000_000,
                        2_700_000_000, 20_000_000)
    for bad in ({**envelope, "invocation_cpu_reserve_seconds": 2719}, {**envelope, "jobs": 2},
                {**envelope, "cpu_seconds_total": 21600.0}, {**envelope, "stop_grace_seconds": True}):
        with pytest.raises(ValueError, match="envelope"):
            rt.budget(bad)
    assert rt.free_space("/s", plan, statvfs=lambda path: SimpleNamespace(f_bavail=2, f_frsize=1 << 30)) == 1 << 31
    with pytest.raises(ValueError, match="free space"):
        rt.free_space("/s", plan, statvfs=lambda path: SimpleNamespace(f_bavail=1, f_frsize=(1 << 31) - 1))


def test_r7_one_running_reservation_refuses_foreign_repeated_and_under_budget(rt, tmp_path):
    plan = _ledger(rt, tmp_path)
    with pytest.raises(ValueError, match="empty directory"):
        rt.create_ledger(tmp_path, DESIGN, plan)
    with pytest.raises(ValueError, match="RUNNING reservation is open"):
        _reserve(rt, tmp_path, plan, 1, 0, None)
    with pytest.raises(ValueError, match="another design"):
        rt.ledger_status(tmp_path, "e" * 64, plan)
    with pytest.raises(ValueError, match="settlement GO differs"):
        rt.settle(tmp_path, DESIGN, plan, go_sha256=GO[1], token=TOKENS[0], journal=_head(1),
                  observation=_measured(rt, plan, 2_500_000))
    _settle(rt, tmp_path, plan, 0, _measured(rt, plan, 2_500_000))
    proof = rt.ledger_status(tmp_path, DESIGN, plan)["resume"]
    with pytest.raises(ValueError, match="repeated grant"):
        rt.reserve(tmp_path, DESIGN, plan, go_sha256=GO[0], token=TOKENS[1], journal=_head(1), resume=proof)
    _reserve(rt, tmp_path, plan, 1, 1, proof)
    _settle(rt, tmp_path, plan, 1, _measured(rt, plan, 2_500_000))
    status = rt.ledger_status(tmp_path, DESIGN, plan)
    assert (status["spent_us"], status["remaining_us"], status["running"]) == (5_000_000, 2_000_000, None)
    with pytest.raises(ValueError, match="under budget"):
        _reserve(rt, tmp_path, plan, 2, 2, status["resume"])


def test_r7_receipt_gap_retry_debits_once_and_resume_needs_the_exact_proof(rt, tmp_path, monkeypatch):
    plan, store = _ledger(rt, tmp_path), rt._store
    verdict = _measured(rt, plan, 2_000_000)

    def crash(dfd, name, data, *, replace):
        if replace:
            raise OSError("interrupted after the durable receipt, before the ledger update")
        return store(dfd, name, data, replace=replace)

    monkeypatch.setattr(rt, "_store", crash)
    with pytest.raises(OSError, match="interrupted"):
        _settle(rt, tmp_path, plan, 0, verdict)
    monkeypatch.setattr(rt, "_store", store)
    gap = rt.ledger_status(tmp_path, DESIGN, plan)
    assert (gap["receipt_gap"], gap["running"]["token"], gap["spent_us"]) == (True, TOKENS[0], 0)
    assert gap["pending_receipt"]["observation"] == verdict
    with pytest.raises(ValueError, match="durable receipt of this token differs"):
        _settle(rt, tmp_path, plan, 0, verdict, journal=_head(2))
    sha = _settle(rt, tmp_path, plan, 0, verdict)[1]
    assert _settle(rt, tmp_path, plan, 0, verdict)[1] == sha
    proof = rt.ledger_status(tmp_path, DESIGN, plan)["resume"]
    assert proof == {"receipt_sha256": sha, "token": TOKENS[0], "debit_us": 2_000_000, "remaining_us": 5_000_000,
                     **_head(1)}
    for bad in (None, {**proof, "debit_us": 2_000_001}, {**proof, "remaining_us": 5_000_001},
                {**proof, "receipt_sha256": GO[2]}, {**proof, "journal_entries": 2}):
        with pytest.raises(ValueError, match="resume proof"):
            _reserve(rt, tmp_path, plan, 1, 1, bad)
    with pytest.raises(ValueError, match="journal head"):
        _reserve(rt, tmp_path, plan, 1, 2, proof)
    receipt = tmp_path / "receipts" / f"{TOKENS[0]}.json"
    receipt.chmod(0o644)
    with pytest.raises(ValueError, match="0600"):
        rt.ledger_status(tmp_path, DESIGN, plan)
    receipt.chmod(0o600)
    receipt.write_bytes(receipt.read_bytes().replace(b'"debit_us":2000000', b'"debit_us":2000001'))
    with pytest.raises(ValueError, match="hash, binding"):
        rt.ledger_status(tmp_path, DESIGN, plan)


@pytest.mark.parametrize("name", ["cpu.stat", "memory.peak", "memory.events"])
def test_r7_missing_metric_requests_stop_and_debits_conservatively(rt, tmp_path, name):
    plan = _ledger(rt, tmp_path)
    guard = rt.Guard(plan, 0)
    assert guard.observe(1_000, _snap(rt, 1_000_000, 1), None, rt.Affinity(True, 1, 0, ())) == "CONTINUE"
    assert guard.observe(2_000, _snap(rt, 1_500_000, 1, drop=(name,)), None, rt.Affinity(True, 1, 0, ())) == "STOP"
    assert guard.observe(3_000, _snap(rt, 3_500_000, 0), "success") == "DONE"
    verdict = guard.verdict()
    assert (verdict["status"], verdict["success"], verdict["stops"], verdict["lost"]) == (
        rt.LOSS, False, ["MEASUREMENT_LOSS", "CPU_RESERVE"], [f"{name}:MISSING"])
    body = _settle(rt, tmp_path, plan, 0, verdict)[0]
    assert body["debit_us"] == 3_500_000 > plan.reserve_us and body["observation"]["memory_peak_bytes"] == 4096


def test_r7_terminal_but_still_populated_cgroup_stays_pending(rt, tmp_path):
    plan = _ledger(rt, tmp_path)
    guard = rt.Guard(plan, 0)
    assert guard.observe(1_000, _snap(rt, 10, 1), None, rt.Affinity(True, 1, 0, ())) == "CONTINUE"
    assert guard.observe(2_000, _snap(rt, 20, 1), "success") == "WAIT"
    assert guard.observe(2_000 + plan.grace_us * 1_000, _snap(rt, 20, 1), "success") == "KILL"
    verdict = guard.verdict()
    assert (verdict["drain"], verdict["killed"], verdict["success"]) == (None, True, False)
    with pytest.raises(rt.DrainPending):
        _settle(rt, tmp_path, plan, 0, verdict)
    status = rt.ledger_status(tmp_path, DESIGN, plan)
    assert (status["running"]["token"], status["spent_us"], status["receipt_gap"]) == (TOKENS[0], 0, False)


def test_r7_wait_for_unit_wall_deadline_stop_grace_and_removed_cgroup(rt):
    plan, ticks, calls, n = rt.budget(SMALL), iter(range(0, 10 ** 10, 5 * 10 ** 8)), [], [0]

    def result():
        n[0] += 1
        return "signal" if n[0] == 6 else None

    verdict = rt.wait_for_unit(
        rt.Guard(plan, 0), result=result, sample=lambda: _snap(rt, 100 * n[0], 1, removed=n[0] == 6),
        affinity=lambda: rt.Affinity(True, 1, 0, ()), stop=lambda: calls.append("STOP"),
        kill=lambda: calls.append("KILL"), clock=lambda: next(ticks), sleep=lambda seconds: None)
    assert (calls, verdict["stops"], verdict["drain"], verdict["cpu_usage_usec"]) == (
        ["STOP", "KILL"], ["WALL_DEADLINE"], "CGROUP_REMOVED", 500)
    assert (verdict["status"], verdict["success"], verdict["lost"]) == (rt.LOSS, False, ["TERMINAL_SNAPSHOT"])
    assert rt._debit(plan.reserve_us, verdict) == plan.reserve_us


def test_r7_cgroup_counters_oom_and_singleton_affinity_on_descendant_threads(rt, tmp_path):
    cg = tmp_path / "compute.service"
    (cg / "child").mkdir(parents=True)
    files = {"cpu.stat": b"usage_usec 1234\nuser_usec 1000\ncore_sched.force_idle_usec 0\n", "memory.peak": b"12x\n",
             "cgroup.events": b"populated 1\nfrozen 0\n", "cgroup.procs": b"100\n", "cgroup.threads": b"100\n101\n",
             "child/cgroup.procs": b"200\n", "child/cgroup.threads": b"200\n201\n202\n"}
    for rel, data in files.items():
        (cg / rel).write_bytes(data)
    snap = rt.read_cgroup(cg)
    assert (snap.removed, [snap.readings[n] for n in rt.COUNTERS]) == (
        False, [(rt.PRESENT, 1234), (rt.MALFORMED, None), (rt.MISSING, None), (rt.PRESENT, 1)])
    assert rt.read_cgroup(tmp_path / "removed").removed
    (cg / "memory.events").write_bytes(b"low 0\nhigh 0\nmax 3\noom 1\noom 1\noom_kill 1\n")
    assert rt.read_cgroup(cg).readings["memory.events"] == (rt.MALFORMED, None)
    (cg / "memory.peak").write_bytes(b"8192\n")
    (cg / "memory.events").write_bytes(b"low 0\nhigh 0\nmax 3\noom 1\noom_kill 1\n")
    cpus = {100: {3}, 101: {3}, 200: {3}, 201: {3}}

    def reader(tid):
        if tid not in cpus:
            raise ProcessLookupError(tid)
        return cpus[tid]

    assert rt.check_affinity(cg, 3, affinity=reader) == (True, 4, 1, ())
    cpus[201] = {3, 4}
    guard = rt.Guard(rt.budget(SMALL), 0)
    assert guard.observe(0, rt.read_cgroup(cg), None, rt.check_affinity(cg, 3, affinity=reader)) == "STOP"
    assert (guard.stops, guard.verdict()["success"]) == (["OOM", "AFFINITY"], False)
    assert rt.check_affinity(cg, 3, affinity=reader) == (False, 4, 1, (201,))
    for data in (b"20x\n", b"0\n", b"99999999999999999999\n"):
        (cg / "child" / "cgroup.threads").write_bytes(data)
        assert rt.check_affinity(cg, 3, affinity=reader) == (False, 0, 0, ("MEMBERS_UNREADABLE",))
    (cg / "cgroup.events").write_bytes(b"populated 2\n")
    assert rt.read_cgroup(cg).readings["cgroup.events"] == (rt.MALFORMED, None)


def test_r7_ledger_initialization_recovers_after_creating_receipts(rt, tmp_path, monkeypatch):
    plan, store = rt.budget(SMALL), rt._store

    def crash_initialization(*args, **kwargs):
        raise OSError("interrupted ledger initialization")

    with monkeypatch.context() as m:
        m.setattr(rt, "_store", crash_initialization)
        with pytest.raises(OSError, match="interrupted ledger initialization"):
            rt.create_ledger(tmp_path, DESIGN, plan)
    assert list((tmp_path / "receipts").iterdir()) == []
    assert rt._store is store
    rt.create_ledger(tmp_path, DESIGN, plan)
    assert rt.ledger_status(tmp_path, DESIGN, plan)["journal"] == _head(0)


def test_r7_refuses_regressed_or_replaced_journal_boundary(rt, tmp_path):
    plan = _ledger(rt, tmp_path)
    verdict = _measured(rt, plan, 2_000_000)
    _settle(rt, tmp_path, plan, 0, verdict)
    proof = rt.ledger_status(tmp_path, DESIGN, plan)["resume"]
    _reserve(rt, tmp_path, plan, 1, 1, proof)
    for bad in (_head(0), {**_head(1), "journal_sha256": "a" * 64}, {**_head(2), "journal_sha256": GO[0]}):
        with pytest.raises(ValueError, match="journal.*extend"):
            _settle(rt, tmp_path, plan, 1, verdict, journal=bad)
    status = rt.ledger_status(tmp_path, DESIGN, plan)
    assert status["running"]["token"] == TOKENS[1] and status["spent_us"] == 2_000_000
    assert not status["receipt_gap"]


@pytest.mark.parametrize("key, value", [("memory_peak_bytes", None), ("memory_events", {"oom": 0}),
                                       ("affinity_verified", 0), ("elapsed_us", -1)])
def test_r7_refuses_incomplete_or_inconsistent_measured_receipt(rt, tmp_path, key, value):
    plan = _ledger(rt, tmp_path)
    with pytest.raises(ValueError, match="observation"):
        _settle(rt, tmp_path, plan, 0, {**_measured(rt, plan, 1_000), key: value})
    assert rt.ledger_status(tmp_path, DESIGN, plan)["running"]["token"] == TOKENS[0]


def test_r7_terminal_cpu_and_affinity_still_gate_success(rt):
    plan = rt.budget(SMALL)
    guard = rt.Guard(plan, 0)
    assert guard.observe(1_000, _snap(rt, 1_000, 1)) == "STOP"
    assert guard.observe(2_000, _snap(rt, plan.reserve_us + 1, 0), "success") == "DONE"
    verdict = guard.verdict()
    assert (verdict["status"], verdict["success"], verdict["stops"]) == (rt.MEASURED, False, ["AFFINITY", "CPU_RESERVE"])
    assert rt._debit(plan.reserve_us, verdict) == plan.reserve_us + 1


QUAL = "logs/stream-32-d6/qualification/qual-smoke"
LIVE = ("refs/heads/stream-32-d6", "519eaf5f3e229e0ca02e951955e58c804571f10d")
SESSION = {"XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}",
           "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{os.getuid()}/bus", "CODEX_THREAD_ID": TOKENS[2]}


@pytest.fixture
def q(rt, tmp_path, monkeypatch):
    d6, raw, reads = rt.d6, QUAL_CONFIG.read_bytes(), []
    dates = {role: f"{i:064x}" for i, role in enumerate(d6.ROLES, 1)}
    blocks = {role: d6._block_spec(role, block) for role, block in d6._fixture_blocks(dates).items()}
    source = dict(zip(("assets_order_sha256", "splits_sha256", *d6.MANIFEST_SOURCE_KEYS), (c * 64 for c in "abcde")),
                  calendar_sha256=d6.calendar_sha256(blocks), dates_sha256=dates)
    capsule = d6.canonical_json({"schema_version": d6.FREEZE_SCHEMA, "panel": d6.SYNTHETIC_PANEL, "source": source,
                                 "scope": d6.FIXTURE_SCOPE, "canonical_bytes": d6.CANONICAL_BYTES,
                                 "fixture_recipe_sha256": d6._qualification(yaml.safe_load(raw))[1],
                                 "input_block_sha256": dict.fromkeys(d6.ROLES, "f" * 64), "base_git": d6.BASE_GIT})
    descriptor, design = d6.describe(raw, "qual-smoke", capsule)
    monkeypatch.setattr(rt, "ROOT", tmp_path)
    monkeypatch.setattr(d6, "_read_regular", lambda p, w, n, read=d6._read_regular: reads.append(w) or read(p, w, n))
    return SimpleNamespace(rt=rt, d6=d6, root=tmp_path, raw=raw, capsule=capsule, descriptor=descriptor, design=design,
                           env=dict(descriptor["environment"]["variables"]), reads=reads)


def _load(q, go=(), intent=(), probe=lambda: LIVE, sha=None, path=f"{QUAL}/intent.json"):
    d6, desc = q.d6, q.descriptor
    common = {"stream": "32-d6", "worktree": str(d6.REPO), "base_git": d6.BASE_GIT, "stage": "RUNTIME_GO",
              "scope": "SYNTHETIC_QUALIFICATION", "profile": "qual-smoke", "design_id": q.design, "token": TOKENS[0]}
    signed = {**common, "schema_version": d6.AUTHORITY_SCHEMA, "decision": "GRANTED", "state": "SIGNED", "resume": None,
              "phases": list(d6.STAGES), "seed_plan_sha256": desc["seed_plan_sha256"],
              "envelope_sha256": d6.canonical_sha256(desc["envelope"]),
              "input_sha256": d6.canonical_sha256(desc["input_block_sha256"]),
              "researcher_signature": "JEPA-Drift Lead Researcher", "signed_at_utc": "2026-12-01T09:00Z", **dict(go)}
    files = {"configs/qual.yaml": q.raw, f"{QUAL}/fixture/source_freeze.json": q.capsule,
             f"{QUAL}/go.json": d6.canonical_json(signed)}
    refs = {key: {"path": rel, "sha256": d6.sha256_hex(data)}
            for key, (rel, data) in zip(("config", "source_freeze", "go"), files.items())}
    intent = {**common, "schema_version": "pca_info_online/d6/runtime-intent/1", "object": "runtime_intent",
              "branch": LIVE[0], "resume": None, **refs, **dict(intent)}
    files[f"{QUAL}/intent.json"] = d6.canonical_json(intent)
    for rel, data in files.items():
        (q.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (q.root / rel).write_bytes(data)
    q.reads.clear()
    return q.rt.load_intent(f"{q.root}/{path}", intent_sha256=sha, environ=q.env, probe=probe)


def test_r7_metadata_only_synthetic_intent_and_exact_worker_and_compute_argv(q):
    it, top, root, rt = _load(q), q.root / QUAL, str(q.root), q.rt
    assert (it.authority.stage, it.authority.resume, it.plan.reserve_us) == ("RUNTIME_GO", None, 2_722_000_000)
    assert q.reads[:4] == ["runtime intent", "authority", "config", "source-freeze"]
    assert set(q.reads[4:]) <= {*q.d6.CODE_DEPENDENCIES, q.d6.AUDITOR_REL}
    assert (it.go_bytes, it.source_freeze) == ((top / "go.json").read_bytes(), q.capsule)
    assert it.paths == rt.Paths(top / "fixture", top / "runs", top / "runtime" / q.d6.design_tag(q.descriptor),
                                top / "results")
    assert sorted(path.name for path in top.iterdir()) == ["fixture", "go.json", "intent.json"]
    with pytest.raises(ValueError, match="admitted intent"):
        _load(q, sha="0" * 64)
    pre = ["--quiet", "--property=Type=exec", f"--working-directory={root}",
           f"--setenv=PATH={root}/.venv/bin:/usr/bin:/bin", *(f"--setenv={k}={q.env[k]}" for k in sorted(q.env))]
    tail = ["--intent", f"{root}/{QUAL}/intent.json", "--intent-sha256", it.sha256]
    assert rt.worker_argv(it, environ={**SESSION, "HOME": "/elsewhere"}) == [
        "/usr/bin/systemd-run", "--user", f"--unit=stream32-d6-worker-{TOKENS[0]}.service", *pre, "--no-block", "--collect",
        *(f"--setenv={k}={v}" for k, v in SESSION.items()), "--", "/usr/bin/bash",
        f"{root}/tools/ops/run_stream32_d6.sh", "internal-worker", *tail]
    assert rt.compute_argv(it, 3, affinity=lambda pid: {2, 3}) == [
        "/usr/bin/systemd-run", "--user", f"--unit=stream32-d6-compute-{TOKENS[0]}.service", *pre,
        f"--slice=app-d6run{TOKENS[0].replace('-', '')}.slice",
        *(f"--property={p}" for p in ("CPUAccounting=yes", "MemoryAccounting=yes", "CPUAffinity=3",
                                      "CPUQuota=100%", "MemoryMax=8589934592", "OOMPolicy=stop", "RuntimeMaxSec=2700",
                                      "TimeoutStopSec=20", "KillMode=control-group", "RemainAfterExit=yes")),
        "--", f"{root}/.venv/bin/python", "-B", f"{root}/tools/ops/stream32_d6_runtime.py", "internal-compute", *tail,
        "--cpu", "3"]
    missing_thread = {key: value for key, value in SESSION.items() if key != "CODEX_THREAD_ID"}
    for session in (missing_thread, {**SESSION, "CODEX_THREAD_ID": "$stale"}):
        argv = rt.worker_argv(it, environ=session)
        assert [arg for arg in argv if arg.startswith("--setenv=CODEX_THREAD_ID=")] == ["--setenv=CODEX_THREAD_ID="]
    for call in (lambda: rt.compute_argv(it, 4, affinity=lambda pid: {2, 3}), lambda: rt.worker_argv(tuple(it)),
                 lambda: rt.worker_argv(it, environ={**SESSION, "XDG_RUNTIME_DIR": "/tmp"})):
        with pytest.raises(ValueError, match="affinity|session|verified Intent"):
            call()


def test_r7_native_git_probe_matches_the_live_checkout(rt):
    env = {"PATH": f"{rt.ROOT}/.venv/bin:/usr/bin:/bin", "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"}
    done = subprocess.run(["git", "-C", str(rt.ROOT), "status", "--porcelain=v2", "--branch", "-uno"],
                          env=env, stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=30, text=True)
    prefixes = dict(line.split(" ", 2)[1:] for line in done.stdout.splitlines() if line.startswith("# branch."))
    ref = prefixes["branch.head"]
    expected = (None if ref == "(detached)" else f"refs/heads/{ref}", prefixes["branch.oid"])
    assert rt.git_head() == expected


def test_r7_go_base_stage_profile_resume_and_reference_refusals_precede_config(q):
    head = {"journal_sha256": "9" * 64, "journal_entries": 4}
    proof = {"receipt_sha256": "8" * 64, "token": TOKENS[1], "debit_us": 5, "remaining_us": 7, **head}
    resume = {"stage": "RESUME_GO", "resume": proof}
    it = _load(q, go={**resume, "resume": head, "phases": list(q.d6.STAGES[3:])}, intent=resume)
    assert (it.authority.resume, it.body["resume"]) == (("9" * 64, 4), proof)
    cases = [({"intent": {"go": {"path": f"{QUAL}/go.json", "sha256": "0" * 64}}}, "intent pin"),
             ({"go": {"decision": "DENIED", "stage": "TECHNICAL_GO"}}, r"\['decision', 'stage'\]"),
             ({"go": {"researcher_signature": ""}}, "signature"),
             ({"go": {"signed_at_utc": "2026-02-31T12:00Z"}}, "UTC"),
             ({"go": {"envelope_sha256": "short"}}, "digest"),
             ({"go": {"phases": ["CAL"]}}, "ordered prefix"),
             ({"go": {"profile": "qual-cal10k", "token": TOKENS[1], "worktree": "/x"}}, "profile', 'token', 'worktree"),
             ({"go": {**resume, "resume": {**head, "journal_entries": 5}}, "intent": resume}, r"\['resume'\]"),
             ({"probe": lambda: ("refs/heads/main", LIVE[1])}, "live checkout"),
             ({"probe": lambda: (LIVE[0], "0" * 40)}, "live checkout"),
             ({"intent": {"stage": "D6_RUN_GO"}}, "stage must"), ({"intent": {"profile": "qual-tiny"}}, "profile"),
             ({"intent": {"resume": proof}}, "proof is required"), ({"path": f"{QUAL}/./intent.json"}, "canonical"),
             ({"intent": {**resume, "resume": {**proof, "token": TOKENS[0]}}}, "prior token")]
    cases += [({"intent": {k: {"path": p, "sha256": "0" * 64}}}, "reference required|protected|reads only") for k, p in (
        ("config", "../configs/qual.yaml"), ("config", "data/derived/d3_239/qual.yaml"), ("go", f"{QUAL}/runs/go.json"),
        ("go", ".git/go.json"), ("source_freeze", f"{QUAL.replace('smoke', 'cal10k')}/fixture/source_freeze.json"))]
    for kwargs, match in cases:
        with pytest.raises(ValueError, match=match):
            _load(q, **kwargs)
        assert "config" not in q.reads and "source-freeze" not in q.reads
    (q.root / "linked").symlink_to(q.root / "configs")
    with pytest.raises(ValueError, match="config: symlink"):
        _load(q, intent={"config": {"path": "linked/qual.yaml", "sha256": q.d6.sha256_hex(q.raw)}})


def _run(rt, it, deny=()):
    return rt.run_compute(it, 3, admit=lambda *gate: gate not in deny, affinity=lambda pid: {3})


def _compute(q):
    it, zero = _load(q), {"journal_sha256": q.design, "journal_entries": 0}
    for path in (it.paths.runs, it.paths.ledger):
        path.mkdir(parents=True)
    q.rt.create_ledger(it.paths.ledger, q.design, it.plan)
    q.rt.reserve(it.paths.ledger, q.design, it.plan, go_sha256=it.authority.go_sha256, token=TOKENS[0], journal=zero)
    q.reads.clear()
    return it


def _resume(q, it, step, n, phases):
    rt, head = q.rt, {key: step[key] for key in ("journal_sha256", "journal_entries")}
    rt.settle(it.paths.ledger, q.design, it.plan, go_sha256=it.authority.go_sha256, token=it.authority.token,
              journal=head, observation=_measured(rt, it.plan, 1_000))
    proof = rt.ledger_status(it.paths.ledger, q.design, it.plan)["resume"]
    signed = {"stage": "RESUME_GO", "token": TOKENS[n], "resume": proof}
    nxt = _load(q, go={**signed, "resume": head, "phases": list(phases)}, intent=signed)
    rt.reserve(nxt.paths.ledger, q.design, nxt.plan, go_sha256=nxt.authority.go_sha256, token=TOKENS[n],
               journal=head, resume=proof)
    q.reads.clear()
    return nxt


def _fake(q, monkeypatch, closed=0, names=(), final=None):
    d6, audit, calls, names = q.d6, q.rt.audit, [], set(names)
    st = SimpleNamespace(stages=list(d6.STAGES[:closed]), committed={}, orphans=(), **_head(3 * closed))

    def run_phase(staging, phase, root, *, admit):
        for unit in (f"{phase}-0", f"{phase}-1")[st.journal_entries - 3 * len(st.stages):]:
            if admit(phase, unit) is not True:
                return {"closed": False, "next": unit}
            calls.append(unit)
            vars(st).update(_head(st.journal_entries + 1))
        st.stages.append(phase)
        vars(st).update(_head(st.journal_entries + 1))
        return {"closed": True, "next": None}

    def close_final(event):
        calls.append(event)
        st.stages.append("FINAL")
        vars(st).update(_head(st.journal_entries + 1))

    stubs = {(d6, "open_staging"): lambda runs, authority, config: st, (d6, "run_phase"): run_phase,
             (q.rt, "_pre_alt_names"): lambda staging: frozenset(names),
             (q.rt, "_recover_request"): lambda staging, root: calls.append("request") or names.add("request.json"),
             (audit, "audit_pre_alt"): lambda **kw: calls.append("audit_pre_alt") or SimpleNamespace(seal=b"seal"),
             (d6, "accept_pre_alt_seal"): lambda staging, raw: calls.append(raw) or names.add("seal.json"),
             (d6, "verify_pre_alt_seal"): lambda staging: calls.append("verify"),
             (d6, "_refresh"): lambda staging, with_candidate: final or {"candidate": None, "publication": None},
             (d6, "write_candidate"): lambda staging, root: calls.append("candidate"),
             (audit, "audit_alt"): lambda **kw: calls.append("audit_alt") or SimpleNamespace(receipt=b"receipt"),
             (d6, "publish"): lambda staging, results, raw: close_final(raw),
             (d6, "reconcile_publication"): lambda *args: close_final("reconcile")}
    for (owner, name), stub in stubs.items():
        monkeypatch.setattr(owner, name, stub)
    return st, calls


def test_r7_compute_refuses_read_only_before_staging_effects_or_source_reads(q, monkeypatch):
    rt, d6, it = q.rt, q.d6, _compute(q)
    foreign = it._replace(paths=it.paths._replace(ledger=q.root / "foreign"))
    rebound_config = it._replace(config=it.config + b"\n")
    rebound_capsule = it._replace(source_freeze=it.source_freeze + b"\n")
    draft = it._replace(go_bytes=it.go_bytes.replace(b'"SIGNED"', b'"DRAFT_UNSIGNED"'))
    technical = it._replace(authority=dataclasses.replace(it.authority, stage="TECHNICAL_GO"))
    cases = [(tuple(it), {3}, "verified Intent"), (draft, {3}, "draft"), (technical, {3}, "draft"),
             (it, {2, 3}, "affinity"), (it, {4}, "affinity"), (foreign, {3}, "scope paths"),
             (rebound_config, {3}, "input bytes"), (rebound_capsule, {3}, "input bytes")]
    for intent, cpus, match in cases:
        with pytest.raises(ValueError, match=match):
            rt.run_compute(intent, 3, admit=lambda *gate: True, affinity=lambda pid, cpus=cpus: cpus)
    wrong_slot = rt.ledger_status(it.paths.ledger, q.design, it.plan)
    wrong_slot["running"]["token"] = TOKENS[1]
    with monkeypatch.context() as m:
        m.setattr(rt, "ledger_status", lambda *args: wrong_slot)
        with pytest.raises(ValueError, match="RUNNING reservation"):
            _run(rt, it)
    assert q.reads == [] and list(it.paths.runs.iterdir()) == []
    d6.open_staging(it.paths.runs, it.authority, it.config)
    tree = sorted(it.paths.runs.rglob("*"))
    with pytest.raises(ValueError, match="never reopens"):
        _run(rt, it)
    with pytest.raises(ValueError, match="resume journal head differs"):
        _run(rt, _resume(q, it, _head(4), 1, d6.STAGES[1:]))
    assert q.reads == [] and sorted(it.paths.runs.rglob("*")) == tree


def test_r7_compute_pauses_at_boundaries_and_resumes_request_seal_alt_final_without_rewrites(q, monkeypatch):
    rt, d6, it = q.rt, q.d6, _compute(q)
    st, calls = _fake(q, monkeypatch)
    step = _run(rt, it, {("DEV", "DEV-1")})
    assert step == {"status": "PAUSED", "stage": "DEV", "unit": "DEV-1", **_head(4)}
    it = _resume(q, it, step, 1, d6.STAGES[1:])
    step = _run(rt, it, {("ALT", "PRE_ALT_AUDIT")})
    assert step == {"status": "PAUSED", "stage": "ALT", "unit": "PRE_ALT_AUDIT", **_head(15)}
    it = _resume(q, it, step, 2, d6.STAGES[5:])
    with monkeypatch.context() as m:
        m.setattr(d6, "accept_pre_alt_seal", lambda *args: (_ for _ in ()).throw(d6.D6StagingError("seal verdict")))
        with pytest.raises(ValueError, match="seal verdict"):
            _run(rt, it)
    assert _run(rt, it, {("ALT", "PRE_ALT_SEAL")}) == {**step, "unit": "PRE_ALT_SEAL"}
    assert b"seal" not in calls
    assert _run(rt, it, {("ALT", "PHASE")}) == {**step, "unit": "PHASE"}
    done = _run(rt, _resume(q, it, step, 3, d6.STAGES[5:]))
    assert done == {"status": "DONE", "stage": None, "unit": None, **_head(19)} and st.stages == list(d6.STAGES)
    units = [f"{phase}-{i}" for phase in d6.STAGES[:6] for i in (0, 1)]
    assert calls == [*units[:10], "request", "audit_pre_alt", "audit_pre_alt", "audit_pre_alt", b"seal", "verify", *units[10:],
                     "candidate", "audit_alt", b"receipt"]


@pytest.mark.parametrize("published", [False, True])
def test_r7_compute_final_publishes_only_an_admitted_receipt_or_reconciles_the_gap(q, monkeypatch, published):
    rt, d6, gate = q.rt, q.d6, "RECONCILE" if published else "ALT_AUDIT"
    it = _resume(q, _compute(q), _head(18), 1, d6.STAGES[6:])
    final = {"candidate": None, "publication": {}} if published else {"candidate": {}, "publication": None}
    calls = _fake(q, monkeypatch, closed=6, final=final)[1]
    assert _run(rt, it, {("FINAL", gate)}) == {"status": "PAUSED", "stage": "FINAL", "unit": gate, **_head(18)}
    assert calls == []
    if not published:
        step = _run(rt, it, {("FINAL", "PUBLISH")})
        assert step == {"status": "PAUSED", "stage": "FINAL", "unit": "PUBLISH", **_head(18)}
        assert calls == ["audit_alt"]
    assert _run(rt, it) == {"status": "DONE", "stage": None, "unit": None, **_head(19)}
    assert calls == (["reconcile"] if published else ["audit_alt", "audit_alt", b"receipt"])


def test_r7_compute_refusal_before_tag_creation_resumes_at_the_signed_empty_head(q):
    rt, d6, it = q.rt, q.d6, _compute(q)
    zero = {"journal_sha256": q.design, "journal_entries": 0}
    step = _run(rt, it, {("SETUP", "STAGING")})
    assert step == {"status": "PAUSED", "stage": "SETUP", "unit": "STAGING", **zero}
    assert list(it.paths.runs.iterdir()) == []
    it = _resume(q, it, step, 1, d6.STAGES)
    assert _run(rt, it, {("SETUP", "PHASE")}) == {**step, "unit": "PHASE"}
    assert d6.inspect_staging(it.paths.runs, q.descriptor) == {**zero, "stages": [], "orphans": []}


MANAGER = "/user.slice/user-{0}.slice/user@{0}.service".format(os.getuid())
FDINFO = b"pos:\t0\nflags:\t0102001\nlock:\t1: FLOCK  ADVISORY  WRITE 4321 fd:00:4242 0 EOF\n"
NODE = SimpleNamespace(st_mode=0o100600, st_dev=os.makedev(0xFD, 0), st_ino=4242)
CG = {"cpu.stat": b"usage_usec 1000\n", "memory.peak": b"4096\n", "cgroup.events": b"populated 1\n",
      "memory.events": b"low 0\nhigh 0\nmax 0\noom 0\noom_kill 0\n", "cgroup.procs": b"900\n",
      "cgroup.threads": b"900\n", "cpu.max": b"100000 100000\n", "memory.max": b"8589934592\n"}
SHOW = "Id InvocationID LoadState ActiveState SubState Result ControlGroup MainPID ExecMainCode ExecMainStatus".split()


def _show(unit, cg="", state="active running", pid=900, code=0, status=0, result="success", inv="a" * 32):
    values = (unit, inv, "loaded" if inv else "not-found", *state.split(), result, cg, pid, code, status)
    return SimpleNamespace(returncode=0, stdout="".join(f"{k}={v}\n" for k, v in zip(SHOW, values)).encode())


def _host(q, it, on_call):
    rt, t = q.rt, [0]
    slice_path = f"{MANAGER}/app.slice/app-d6run{it.authority.token.replace('-', '')}.slice"
    cgroup = f"{slice_path}/{rt._unit_name(it, 'compute')}"
    cg = q.root / "cg" / cgroup[1:]
    proc = {"/proc/77/fdinfo/9": FDINFO,
            f"{q.root}/cg{MANAGER}/cgroup.controllers": b"memory pids\n",
            "/proc/self/cgroup": f"0::{MANAGER}/app.slice/{rt._unit_name(it, 'worker')}\n".encode()}
    host = rt.HOST._replace(
        run=lambda a, timeout, env: on_call(a, env), read=proc.__getitem__, fstat=_closed_fd, ppid=lambda: 77,
        stat=lambda path, follow_symlinks=True: NODE, affinity=lambda pid: {2, 3} if pid == 0 else {2},
        statvfs=lambda path: SimpleNamespace(f_bavail=1 << 30, f_frsize=1 << 12), clock=lambda: t[0],
        sleep=lambda seconds: t.__setitem__(0, t[0] + max(seconds, 500) * 10 ** 9), cgroot=str(q.root / "cg"),
        log=lambda event, fields: None)
    work = lambda h=host: rt.run_worker(it.path, it.sha256, environ={**q.env, **SESSION}, probe=lambda: LIVE, host=h)
    return host, cg, cgroup, work


def _closed_fd(fd):
    raise OSError(9, "Bad file descriptor")


def _make_cgroup(path):
    path.mkdir(parents=True)
    for name, data in CG.items():
        (path / name).write_bytes(data)


def test_r7_worker_reads_systemctl_show_the_shared_fd9_flock_and_closes_client_descriptors(rt, monkeypatch):
    running = _show(unit := "stream32-d6-compute-x.service", f"{MANAGER}/app.slice/{unit}").stdout
    cases = {running: None, _show(unit, "", "active exited", 0, 1).stdout: "success",
             _show(unit, "", "failed failed", 0, 2, 9, "signal").stdout: "signal:2:9"}
    assert [rt._terminal(rt.parse_show(data, unit)) for data in cases] == list(cases.values())
    for bad in (running[:-1], running.replace(b"Id=s", b"Id=x"), running.replace(b"PID=900", b"PID=-9"),
                running + b"MainPID=1\n", running.replace(b"Group=/", b"Group="), running.replace(b"ID=a", b"ID=A")):
        with pytest.raises(ValueError, match="systemctl show"):
            rt.parse_show(bad, unit)
    files = {"/proc/77/fdinfo/9": FDINFO}
    host = rt.HOST._replace(read=files.__getitem__, fstat=_closed_fd, ppid=lambda: 77,
                            stat=lambda path, follow_symlinks=True: NODE)
    rt.host_lock(host)
    for bad in (b"pos:\t0\n", FDINFO.replace(b"WRITE", b"READ"), FDINFO.replace(b":4242", b":4243"), FDINFO * 2):
        change = {"/proc/77/fdinfo/9": bad}
        with pytest.raises(ValueError, match="host lock"):
            rt.host_lock(host._replace(read={**files, **change}.__getitem__))
    with pytest.raises(ValueError, match="host lock"):
        rt.host_lock(host._replace(fstat=lambda fd: NODE))
    monkeypatch.setattr(rt.subprocess, "run", lambda argv, **kwargs: (kwargs["close_fds"], kwargs["pass_fds"]))
    assert rt._call([rt.SYSTEMCTL], timeout=1, env={}) == (True, ())


def test_r7_worker_refuses_missing_fd9_live_unit_and_open_reservation_before_any_launch(q):
    it, rt, calls = _load(q), q.rt, []
    host, *_, work = _host(q, it, lambda a, e: calls.append(a[0]) or _show(a[-1], "", "inactive dead", 0, inv=""))
    with pytest.raises(ValueError, match="host lock"):
        work(host._replace(read=lambda path: (_ for _ in ()).throw(FileNotFoundError(path))))
    with pytest.raises(ValueError, match="compute unit"):
        work(host._replace(run=lambda argv, timeout, env: _show(argv[-1], f"{MANAGER}/app.slice/{argv[-1]}")))
    assert calls == [] and not it.paths.runs.exists()
    rt._private_roots(it.paths)
    rt.create_ledger(it.paths.ledger, q.design, it.plan)
    rt.reserve(it.paths.ledger, q.design, it.plan, go_sha256=GO[1], token=TOKENS[1],
               journal={"journal_sha256": q.design, "journal_entries": 0})
    with pytest.raises(ValueError, match="unreconciled RUNNING"):
        work()
    assert calls == [rt.SYSTEMCTL] and rt.ledger_status(it.paths.ledger, q.design, it.plan)["running"]["go_sha256"] == GO[1]


@pytest.mark.parametrize("outcome", ["measured", "stuck", "not-launched"])
def test_r7_worker_reserves_launches_once_holds_fd9_until_drained_and_settles_once(q, outcome):
    it, rt, calls = _load(q), q.rt, []
    shows, kills = 0, 0

    def on_call(argv, env):
        nonlocal shows, kills
        last = "launch" if argv[0] == rt.SYSTEMD_RUN else argv[3] if argv[2] == "kill" else argv[2]
        calls.append(last)
        if last in ("launch", "--kill-who=all"):
            assert rt.ledger_status(it.paths.ledger, q.design, it.plan)["running"]["token"] == TOKENS[0]
        if last == "launch":
            assert argv == rt.compute_argv(it, 2, affinity=lambda pid: {2, 3})
            if outcome == "not-launched":
                raise FileNotFoundError(2, "systemd-run")
            _make_cgroup(cg.parent)
            _make_cgroup(cg)
            (cg / "cpu.max").unlink()
        if last == "--kill-who=all":
            kills += 1
            if kills == 3:
                shutil.rmtree(cg.parent)
        if last == "show":
            shows += 1
            if shows == 1:
                return _show(argv[-1], "", "inactive dead", 0, inv="")
            if outcome == "stuck" and kills == 3:
                return _show(argv[-1], "", "failed failed", 0, 2, 9, "signal")
            if outcome == "measured" and shows >= 3:
                if cg.exists():
                    shutil.rmtree(cg)
                    (cg.parent / "cgroup.events").write_bytes(b"populated 0\n")
                    (cg.parent / "cpu.stat").write_bytes(b"usage_usec 2000\n")
                return _show(argv[-1], "", "active exited", 0, 1)
            return _show(argv[-1], cgroup)
        return SimpleNamespace(returncode=0)

    _, cg, cgroup, work = _host(q, it, on_call)
    done, status = work(), rt.ledger_status(it.paths.ledger, q.design, it.plan)
    expected = {"measured": ("PAUSED", "POPULATED_0", rt.MEASURED, 2000, (0, 0, 2)),
                "stuck": ("STOPPED", "CGROUP_REMOVED", rt.LOSS, it.plan.reserve_us, (1, 3, 2)),
                "not-launched": ("NOT_LAUNCHED", "CGROUP_REMOVED", rt.LOSS, it.plan.reserve_us, (0, 0, 0))}
    state, drain, kind, debit, messages = expected[outcome]
    assert calls.count("launch") == 1
    assert tuple(calls.count(cmd) for cmd in ("--kill-who=main", "--kill-who=all", "stop")) == messages
    assert (done["status"], done["drain"], done["measurement"]) == (state, drain, kind)
    assert done["debit_us"] == status["spent_us"] == debit
    assert status["running"] is None and status["resume"]["receipt_sha256"] == done["receipt_sha256"]


def test_r7_compute_unit_proves_cgroup_and_limits_then_denies_counters_disk_sigterm_and_deadline(q, monkeypatch):
    it, rt, handlers = _load(q), q.rt, {}
    host, cg, cgroup, _ = _host(q, it, None)
    _make_cgroup(cg)
    signals = SimpleNamespace(SIGTERM=15, signal=lambda signum, handler: handlers.update({signum: handler}))
    monkeypatch.setattr(rt, "run_compute", lambda intent, cpu, *, admit, affinity: admit if cpu == 2 else None)
    def start(own=cgroup):
        unit = host._replace(read={"/proc/self/cgroup": f"0::{own}\n".encode(),
                                  f"{host.cgroot}{MANAGER}/cgroup.controllers": b"memory pids\n"}.__getitem__)
        return rt.run_compute_unit(it.path, it.sha256, 2, environ=q.env, probe=lambda: LIVE, host=unit, signals=signals)
    (cg / "cpu.max").unlink()
    (cg / "memory.max").unlink()
    for own, match in ((cgroup.replace("compute", "worker"), "cgroup"), (cgroup, "limits")):
        with pytest.raises(ValueError, match=match):
            start(own)
    (cg / "memory.max").write_bytes(CG["memory.max"])
    admit = start()
    assert admit("CAL", "CAL-0") is True and set(handlers) == {15}
    for name, data in (("cpu.stat", b"usage_usec %d\n" % it.plan.reserve_us), ("memory.peak", b"12x\n"),
                       ("memory.events", CG["memory.events"].replace(b"oom_kill 0", b"oom_kill 1"))):
        (cg / name).write_bytes(data)
        assert admit("CAL", "CAL-1") is False
        (cg / name).write_bytes(CG[name])
    with monkeypatch.context() as m:
        m.setattr(rt, "free_space", lambda *args, **kwargs: (_ for _ in ()).throw(rt.D6RuntimeError("floor")))
        assert admit("CAL", "CAL-1") is False
    handlers[15](15, None)
    assert admit("CAL", "CAL-1") is False
    assert (admit := start())("HOLD", "HOLD-0") is True
    host.sleep(2000)
    assert admit("HOLD", "HOLD-1") is False


LAUNCHER = Path(__file__).resolve().parents[1] / "tools" / "ops" / "run_stream32_d6.sh"
SHA = "a" * 64
FAKE_PYTHON = r"""#!/usr/bin/bash
[[ -e /proc/$$/fd/9 ]] && fd=fd9 || fd=closed
lock=none
if [[ -f $FAKE_LOCK ]]; then /usr/bin/flock -n -x "$FAKE_LOCK" true && lock=free || lock=held; fi
printf '%s %s %s %s\n' "$3" "$fd" "$lock" "${*:4}" >>"$FAKE_LOG"
if [[ $3 == internal-run && -n ${FAKE_SIGNAL-} ]]; then kill -HUP "$PPID"; kill -INT "$PPID"; kill -TERM "$PPID"; fi
rc=FAKE_RC_${3//-/_}
exit "${!rc:-0}"
"""


def _tree(root):
    return sorted((str(path.relative_to(root)), path.is_dir() or path.read_bytes()) for path in root.rglob("*"))


def _intent(q, n):
    return _load(q, go={"token": TOKENS[n]}, intent={"token": TOKENS[n]})


def _finish(q, it, rc, host):
    return q.rt.finish(it.path, it.sha256, rc, environ={**q.env, **SESSION}, probe=lambda: LIVE, host=host)


def test_r7_cli_routes_exact_shapes_and_maps_worker_status_to_exit_codes(rt, monkeypatch):
    seen, path, host = [], "/x/intent.json", rt.HOST._replace(log=lambda event, fields: None)
    for name, fake in (("submit", lambda p, **kw: seen.append(("run", p)) or 4),
                       ("check_status", lambda p, **kw: seen.append(("status", p)) or {}),
                       ("prepare", lambda p, s, **kw: seen.append(("prepare", s))),
                       ("finish", lambda p, s, rc, **kw: seen.append(("finish", rc)) or {"marker": "WRITTEN"}),
                       ("notify", lambda p, s, rc, **kw: seen.append(("notify", rc)) or {}),
                       ("run_compute_unit", lambda p, s, cpu, **kw: seen.append(("compute", cpu)) or {})):
        monkeypatch.setattr(rt, name, fake)
    results = iter([{"status": status} for status in rt.EXIT_CODES])
    monkeypatch.setattr(rt, "run_worker", lambda p, s, **kw: next(results))

    def main(*argv):
        return rt.main(list(argv), environ={}, probe=lambda: LIVE, host=host)

    pair = ("--intent", path, "--intent-sha256", SHA)
    assert (main("run", "--intent", path), main("check-status", "--intent", path)) == (4, 0)
    assert [main("internal-run", *pair) for _ in rt.EXIT_CODES] == list(rt.EXIT_CODES.values())
    assert [main("internal-prepare", *pair), main("internal-finish", *pair, "--rc", "137"),
            main("internal-notify", *pair, "--rc", "3"), main("internal-compute", *pair, "--cpu", "2")] == [0] * 4
    assert seen == [("run", path), ("status", path), ("prepare", SHA), ("finish", 137), ("notify", 3), ("compute", 2)]
    bad = [(), ("run",), ("run", "--intent"), ("run", "--int", path), ("run", f"--intent={path}"),
           ("run", "--intent", path, "--intent", path), ("internal-worker", *pair),
           ("internal-run", *pair[2:], *pair[:2]), ("internal-run", *pair[:3], SHA.upper()),
           ("internal-finish", *pair, "--rc", "256"), ("internal-finish", *pair, "--rc", "-1"),
           ("internal-compute", *pair, "--cpu", "02"), ("internal-compute", *pair)]
    assert [main(*argv) for argv in bad] == [rt.EXIT_CODES["REFUSED"]] * len(bad) and len(seen) == 6
    monkeypatch.setattr(rt, "run_worker", lambda p, s, **kw: (_ for _ in ()).throw(rt.D6RuntimeError("refused")))
    assert main("internal-run", *pair) == rt.EXIT_CODES["REFUSED"]
    monkeypatch.setattr(rt, "run_worker", lambda p, s, **kw: 1 // 0)
    assert main("internal-run", *pair) == rt.INTERNAL_ERROR


def test_r7_public_run_submits_worker_argv_once_and_refuses_drafts_scope_paths_and_used_tokens(q):
    rt, env, calls = q.rt, {**q.env, **SESSION}, []
    host = rt.HOST._replace(run=lambda argv, timeout, env: calls.append((argv, env)) or SimpleNamespace(returncode=0),
                            log=lambda event, fields: None)

    def main(mode="run", target=f"{q.root}/{QUAL}/intent.json", h=host):
        sha = q.d6.sha256_hex((q.root / QUAL / "intent.json").read_bytes())
        extra = ("--intent-sha256", sha) if mode == "internal-prepare" else ()
        return rt.main([mode, "--intent", target, *extra], environ=env, probe=lambda: LIVE, host=h)

    def failing(fail):
        def run(argv, timeout, env):
            if fail is None:
                return SimpleNamespace(returncode=1)
            raise fail
        return host._replace(run=run)

    it, before = _load(q), _tree(q.root)
    assert (main(), main("internal-prepare")) == (0, 0) and _tree(q.root) == before
    session = {key: SESSION[key] for key in rt.SESSION_KEYS[:2]}
    assert calls == [(rt.worker_argv(it, environ=env), {"PATH": "/usr/bin:/bin", "LC_ALL": "C", **session})]
    failures = (FileNotFoundError(2, "systemd-run"), subprocess.TimeoutExpired("systemd-run", 1), None)
    assert [main(h=failing(fail)) for fail in failures] == [4, 3, 3]
    calls.clear()
    for kwargs in ({"go": {"state": "DRAFT"}}, {"go": {"scope": "D6_CAMPAIGN"}},
                   {"go": {"stage": "TECHNICAL_GO"}, "intent": {"stage": "TECHNICAL_GO"}}):
        with contextlib.suppress(ValueError):
            _load(q, **kwargs)
        before = _tree(q.root)
        assert (main(), main("internal-prepare"), calls) == (2, 2, []) and _tree(q.root) == before
    _load(q)
    (q.root / "alias").symlink_to(q.root / QUAL)
    targets = (f"{q.root}/{QUAL}/../qual-smoke/intent.json", f"{QUAL}/intent.json", f"{q.root}/alias/intent.json")
    assert [main(target=target) for target in targets] == [2, 2, 2]
    (it.paths.ledger / rt.MARKERS).mkdir(parents=True, mode=0o700)
    (it.paths.ledger / rt.MARKERS / f"{TOKENS[0]}.exit").write_bytes(b"{}")
    assert (main(), main("internal-prepare"), calls) == (2, 2, [])


def test_r7_exit_marker_needs_fd9_and_a_ledger_proven_safe_point_and_never_replaces_bytes(q):
    rt, zero = q.rt, {"journal_sha256": q.design, "journal_entries": 0}
    it = _intent(q, 0)
    host, marks = _host(q, it, None)[0], it.paths.ledger / rt.MARKERS
    with pytest.raises(ValueError, match="host lock"):
        _finish(q, it, 2, host._replace(fstat=lambda fd: NODE))
    assert not it.paths.ledger.exists()
    assert _finish(q, it, 2, host) == {"token": TOKENS[0], "rc": 2, "status": "REFUSED", "marker": "WRITTEN"}
    first = (marks / f"{TOKENS[0]}.exit").read_bytes()
    assert os.listdir(it.paths.ledger) == [rt.MARKERS]
    assert (marks / f"{TOKENS[0]}.exit").stat().st_mode & 0o777 == 0o600
    assert [_finish(q, it, rc, host)["marker"] for rc in (2, 0, 137)] == ["KEPT", "UNSAFE", "UNSAFE"]
    rt.create_ledger(it.paths.ledger, q.design, it.plan)
    it = _intent(q, 1)
    rt.reserve(it.paths.ledger, q.design, it.plan, go_sha256=it.authority.go_sha256, token=TOKENS[1], journal=zero)
    assert [_finish(q, it, rc, host)["marker"] for rc in (0, 1, 2, 4, 5, 70)] == ["UNSAFE"] * 6
    assert _finish(q, it, 3, host)["status"] == "UNSETTLED"
    failed = {**_measured(rt, it.plan, 1_000), "success": False}
    rt.settle(it.paths.ledger, q.design, it.plan, go_sha256=it.authority.go_sha256, token=TOKENS[1], journal=zero,
              observation=failed)
    assert [_finish(q, it, rc, host)["marker"] for rc in (0, 1)] == ["UNSAFE", "DIFFERS"]
    proof = rt.ledger_status(it.paths.ledger, q.design, it.plan)["resume"]
    it = _intent(q, 2)
    rt.reserve(it.paths.ledger, q.design, it.plan, go_sha256=it.authority.go_sha256, token=TOKENS[2], journal=zero,
               resume=proof)
    rt.settle(it.paths.ledger, q.design, it.plan, go_sha256=it.authority.go_sha256, token=TOKENS[2], journal=zero,
              observation=_measured(rt, it.plan, 1_000))
    assert [_finish(q, it, rc, host)["marker"] for rc in (1, 2, 3, 4)] == ["UNSAFE"] * 4
    assert _finish(q, it, 0, host)["marker"] == "UNSAFE"
    assert _finish(q, it, 5, host)["status"] == "PAUSED"
    marker = marks / f"{TOKENS[2]}.exit"
    good = marker.read_bytes()
    marker.write_bytes(good.replace(b'"rc":5', b'"rc":0').replace(b'"PAUSED"', b'"CLOSED"'))
    assert rt.check_status(it.path, environ=q.env, probe=lambda: LIVE)["status"] == "INVALID_MARKER"
    marker.write_bytes(good)
    assert _finish(q, it, 5, host)["marker"] == "KEPT" and marker.read_bytes() == good
    assert (marks / f"{TOKENS[0]}.exit").read_bytes() == first and b'"receipt_sha256":null' not in good
    it = _resume(q, it, zero, 3, q.d6.STAGES)
    closed = q.d6.canonical_json({"schema_version": q.d6.SCHEMA_VERSION, "object": "journal_entry",
                                  "design_id": q.design, "index": 0, "previous_sha256": q.design, "stage": "FINAL",
                                  "kind": "phase", "files": {}, "authority_sha256": it.authority.go_sha256})
    journal = it.paths.runs / q.d6.design_tag(q.descriptor) / "journal" / "000000.json"
    journal.parent.mkdir(parents=True)
    journal.write_bytes(closed)
    rt.settle(it.paths.ledger, q.design, it.plan, go_sha256=it.authority.go_sha256, token=TOKENS[3],
              journal={"journal_sha256": q.d6.sha256_hex(closed), "journal_entries": 1},
              observation=_measured(rt, it.plan, 2_000))
    assert _finish(q, it, 0, host)["status"] == "CLOSED"
    journal.write_bytes(closed.replace(b'"FINAL"', b'"SETUP"'))
    assert rt.check_status(it.path, environ=q.env, probe=lambda: LIVE)["status"] == "INVALID_MARKER"


def test_r7_notification_after_release_and_read_only_status_report_manual_fallback(q):
    rt, env, calls = q.rt, {**q.env, **SESSION, "HOME": "/home/codex"}, []
    queued = f"Queued message {TOKENS[3]} for thread {SESSION['CODEX_THREAD_ID']}.\n".encode()
    replies = [SimpleNamespace(returncode=0, stdout=b"WARNING: queue request was rejected\n"),
               SimpleNamespace(returncode=0, stdout=queued), OSError(2, "codex")]

    def callback(argv, timeout, env):
        calls.append((argv, env))
        if isinstance(replies[0], OSError):
            raise replies.pop(0)
        return replies.pop(0)

    def status(it):
        before = _tree(q.root)
        out = rt.check_status(it.path, environ=env, probe=lambda: LIVE)
        assert _tree(q.root) == before
        return out["status"], out["rc"], out["notification"], out["fallback"]

    def note(it, environ=env):
        return rt.notify(it.path, it.sha256, 2, environ=environ, probe=lambda: LIVE, host=host)

    it = _intent(q, 0)
    host = _host(q, it, None)[0]._replace(callback=callback)
    record = it.paths.ledger / rt.MARKERS / f"{TOKENS[0]}.notify"
    message = f"Stream 32-D6 worker terminal token={TOKENS[0]} rc=2"
    assert status(it) == ("NO_MARKER", None, None, "MANUAL_FALLBACK") and not it.paths.ledger.exists()
    _finish(q, it, 2, host)
    assert note(it)["reason"] == "CALLBACK_REJECTED" and calls == [(
        [rt.CODEX, "queue", "--resume", "--thread", TOKENS[2], "--message", message],
        {"PATH": "/home/m53/.local/bin:/usr/bin:/bin", "LC_ALL": "C", "HOME": "/home/codex",
         **{key: SESSION[key] for key in rt.SESSION_KEYS[:2]}})]
    data = record.read_bytes()
    assert note(it)["record"] == "KEPT" and len(calls) == 1 and record.read_bytes() == data
    assert status(it) == ("REFUSED", 2, "MANUAL_FALLBACK", "MANUAL_FALLBACK")
    it = _intent(q, 1)
    _finish(q, it, 2, host)
    assert note(it)["outcome"] == "QUEUE_REQUESTED" and status(it) == ("REFUSED", 2, "QUEUE_REQUESTED", None)
    other = it.paths.ledger / rt.MARKERS / f"{TOKENS[1]}.notify"
    other.chmod(0o644)
    assert status(it) == ("REFUSED", 2, "INVALID", "MANUAL_FALLBACK")
    it = _intent(q, 2)
    _finish(q, it, 2, host)
    assert note(it, {k: v for k, v in env.items() if k != "CODEX_THREAD_ID"})["reason"] == "NO_THREAD"
    marker = it.paths.ledger / rt.MARKERS / f"{TOKENS[2]}.exit"
    marker.write_bytes(marker.read_bytes().replace(b'"rc":2', b'"rc":0'))
    assert status(it) == ("INVALID_MARKER", None, "MANUAL_FALLBACK", "MANUAL_FALLBACK") and len(calls) == 2
    it = _intent(q, 3)
    _finish(q, it, 2, host)
    assert note(it)["reason"] == "CALLBACK_ERROR" and status(it)[2:] == ("MANUAL_FALLBACK", "MANUAL_FALLBACK")


@pytest.fixture
def sh(rt, tmp_path):
    tree, lock, log = tmp_path / "tree", tmp_path / "host.lock", tmp_path / "calls.log"
    script = LAUNCHER.read_text().replace(rt.LOCK_PATH, str(lock))
    for rel, data in ((rt.LAUNCHER, script), (rt.PYTHON, FAKE_PYTHON)):
        (tree / rel).parent.mkdir(parents=True, exist_ok=True)
        (tree / rel).write_text(data)
    (tree / rt.PYTHON).chmod(0o700)
    lock.write_bytes(b"")

    def call(*argv, script=None, **env):
        log.unlink(missing_ok=True)
        done = subprocess.run(["/usr/bin/bash", script or str(tree / rt.LAUNCHER), *argv], cwd=tree, timeout=60,
                              stdin=subprocess.DEVNULL, capture_output=True,
                              env={"PATH": "/usr/bin:/bin", "FAKE_LOG": str(log), "FAKE_LOCK": str(lock), **env})
        return done.returncode, log.read_text().splitlines() if log.exists() else []

    return SimpleNamespace(call=call, lock=lock, intent=tree / QUAL / "intent.json")


def test_r7_launcher_static_composition_pins_fd9_children_and_the_host_lock(rt):
    text = LAUNCHER.read_text()
    lines = [line.strip() for line in text.splitlines()]
    assert text.startswith("#!/usr/bin/bash\n") and "$(" not in text and "`" not in text
    assert f"readonly LOCK={rt.LOCK_PATH}" in lines and text.count(rt.LOCK_PATH) == 1
    assert sum('"$PY"' in line for line in lines) == 5
    assert [line for line in lines if '"$PY"' in line and not line.endswith("9>&-")] == []
    assert [line for line in lines if '"$FLOCK"' in line] == ['"$FLOCK" -n -x 9 || exit 2']
    assert sorted(line for line in lines if line.startswith("exec ")) == ['exec 9<"$LOCK" || exit 2', "exec 9<&-"]


def test_r7_launcher_worker_holds_fd9_for_the_marker_releases_it_for_the_callback_and_keeps_rc(sh):
    worker = ("internal-worker", "--intent", str(sh.intent), "--intent-sha256", SHA)
    tail = f"--intent {sh.intent} --intent-sha256 {SHA}"
    prep, run = (lambda lock: f"internal-prepare closed {lock} {tail}"), f"internal-run closed held {tail}"
    for rc in (0, 3, 137):
        end = [f"internal-finish closed held {tail} --rc {rc}", f"internal-notify closed free {tail} --rc {rc}"]
        assert sh.call(*worker, FAKE_RC_internal_run=str(rc),
                       FAKE_RC_internal_notify="9", FAKE_SIGNAL="1") == (rc, [prep("free"), run, *end])
    assert sh.call(*worker, FAKE_RC_internal_run="137", FAKE_RC_internal_finish="7") == (
        137, [prep("free"), run, f"internal-finish closed held {tail} --rc 137"])
    assert sh.call(*worker, FAKE_RC_internal_prepare="2") == (2, [prep("free")])
    with open(sh.lock, "rb") as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert sh.call(*worker) == (2, [prep("held")])
    real = sh.lock.rename(sh.lock.with_name("real.lock"))
    assert sh.call(*worker) == (2, [prep("none")]) and not sh.lock.exists()
    sh.lock.symlink_to(real)
    assert sh.call(*worker) == (2, [prep("free")])


def test_r7_launcher_routes_public_modes_and_refuses_malformed_arguments_before_any_child(sh):
    rel, path = f"{QUAL}/intent.json", str(sh.intent)
    assert sh.call("run", "--intent", rel, FAKE_RC_run="4") == (4, [f"run closed free --intent {path}"])
    assert sh.call("check-status", "--intent", path) == (0, [f"check-status closed free --intent {path}"])
    for launcher in ("tools/ops/run_stream32_d6.sh", "./tools/ops/run_stream32_d6.sh"):
        assert sh.call("check-status", "--intent", rel, script=launcher)[0] == 0
    worker = ("internal-worker", "--intent", path, "--intent-sha256", SHA)
    bad = [(), ("run",), ("run", "--intent"), ("run", f"--intent={rel}"), ("run", "--intent", rel, "extra"),
           ("run", "--intent", f"../{rel}"), ("run", "--intent", f"{QUAL}/../qual-smoke/intent.json"),
           ("run", "--intent", "/etc/intent.json"), ("check-status", "--intent", f"{QUAL}/intent.yaml"),
           ("internal-run", *worker[1:]), ("internal-worker", "--intent", rel, "--intent-sha256", SHA),
           (*worker[:4], SHA.upper()), (*worker, "--cpu"), (worker[0], *worker[3:], *worker[1:3])]
    assert [sh.call(*argv) for argv in bad] == [(2, [])] * len(bad)
