import fcntl
import hashlib
import importlib.util
import io
import os
import runpy
import signal
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
import torch

from experiments import jr_gaussian as authority
from experiments import jr_gaussian_data as data
from experiments import jr_gaussian_eval as ev
from experiments import jr_gaussian_export as export
from experiments import jr_gaussian_runtime as rt
from experiments import jr_gaussian_state as st
from jepadrift.jepa.jr_gaussian import Selection

DESIGN = "1" * 64
BUDGET = {
    "cpu_jobs": 32, "cpu_seconds_total": 300, "wall_seconds_total": 300,
    "wall_seconds_per_unit": 100, "ram_bytes": 2**30, "disk_bytes_total": 2**27, "gpus": 0,
}
COST = {
    "cpu_jobs": 1, "cpu_seconds_total": 4, "wall_seconds_total": 4,
    "wall_seconds_per_unit": 4, "ram_bytes": 2**26, "disk_bytes_total": 2**20, "gpus": 0,
}


@pytest.fixture
def make_run(tmp_path):
    opened = []

    def fixture(name, *, budget=None, resume=True):
        base = tmp_path / name
        base.mkdir()
        cgroup = base / "cg"
        cgroup.mkdir()
        (cgroup / "cgroup.procs").write_text(f"{os.getpid()}\n")
        (cgroup / "cpu.stat").write_text("usage_usec 0\n")
        (cgroup / "memory.peak").write_text("0\n")
        fd = os.open(base / "fixture.lock", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        info = os.fstat(fd)
        cg_fd, root_fd = st.open_root(str(cgroup)), st.open_root(str(base))
        opened.extend((fd, cg_fd, root_fd))
        owner = rt.Owner(fd, f"{info.st_dev}:{info.st_ino}", cg_fd)
        grant = rt.RunGrant(DESIGN, "2" * 64, dict(budget or BUDGET), tuple(sorted(authority.QUAL_ROLES)),
                            root_fd, "logs/jepa-gaussian-repair/qual/fixture/run", owner, resume)
        return grant, base

    yield fixture
    for fd in reversed(opened):
        os.close(fd)


def _records(base):
    root = base / "logs/jepa-gaussian-repair/qual/fixture/run"
    return [st.loads(p.read_bytes()) for p in sorted((root / "ledger").glob("*.json"))]


def test_jr_checkpoint_restore(tmp_path):
    tensor = torch.arange(6, dtype=torch.float32).reshape(2, 3)
    rng = np.random.default_rng(np.random.SeedSequence([7, 11, 12]))
    payload = {
        "phase": "EPOCH_SEALED", "epoch": 1, "step": 2, "identity": DESIGN,
        "model": {"W": tensor, "ema": tensor / 3},
        "optimizer": {"state": {0: {"exp_avg": tensor / 7}}, "param_groups": [{"params": [0]}]},
        "rng": {"batches": rng.bit_generator.state}, "history": [{"geometry": float("nan")}],
        "selection": Selection(), "best": None, "stopped": False,
    }
    fd = st.open_root(str(tmp_path))
    try:
        checkpoint = rt.NpyJsonCheckpoint(fd)
        checkpoint.save(payload)
        restored = rt.NpyJsonCheckpoint(fd).load()
        assert restored is not None, "sealed epoch checkpoint is missing"
        assert list(restored) == list(payload)
        assert restored["selection"] == payload["selection"] and type(restored["selection"]) is Selection
        assert np.isnan(restored["history"][0]["geometry"])
        assert torch.equal(restored["model"]["ema"], tensor / 3)
        assert torch.equal(restored["optimizer"]["state"][0]["exp_avg"], tensor / 7)
        other = np.random.default_rng(np.random.SeedSequence([0]))
        other.bit_generator.state = restored["rng"]["batches"]
        np.testing.assert_array_equal(other.integers(10, size=32), rng.integers(10, size=32))
        assert {p.suffix for p in tmp_path.rglob("*") if p.is_file()} == {".npy", ".json"}
        victim = next(tmp_path.rglob("*.npy"))
        raw = victim.read_bytes()
        victim.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        with pytest.raises(st.StageCorrupt):
            checkpoint.load()
    finally:
        os.close(fd)


@pytest.mark.parametrize("reason", ("unlocked", "live_member"))
def test_jr_single_owner_and_drain(make_run, reason):
    grant, base = make_run(reason)
    assert not base.is_relative_to(Path(authority.__file__).resolve().parents[1])
    if reason == "unlocked":
        fcntl.flock(grant.owner.fd, fcntl.LOCK_UN)
        error = st.NotGranted
    else:
        (base / "cg/cgroup.procs").write_text(f"{os.getpid()}\n1\n")
        error = st.StageCorrupt
    with pytest.raises(error):
        rt.run_tasks(grant, rt.qual_descriptors("rows", COST), workers=1, device="cpu", resume=False)
    assert not (base / grant.rel).exists()


def test_jr_ledger_single_writer(make_run):
    grant, _ = make_run("owner")
    fd = st.open_qual(grant.root_fd, grant.rel, create=True)
    try:
        first, stale = rt.Ledger(fd, grant), rt.Ledger(fd, grant)
        first.append("OPEN", phase="QUAL", cpu_usec=0)
        with pytest.raises(st.StageGap):
            stale.append("OPEN", phase="QUAL", cpu_usec=0)
    finally:
        os.close(fd)


def test_jr_restart_after_commit(make_run):
    grant, base = make_run("interrupted")
    tasks = rt.qual_descriptors("rows", COST)
    with pytest.raises(rt.Interrupted):
        rt.run_tasks(grant, rt.qual_descriptors("rows", COST, inject="after_commit"),
                     workers=2, device="cpu", resume=False)
    before = [rec for rec in _records(base) if rec["kind"] == "RESERVE"]
    assert before
    recovered = rt.run_tasks(grant, tasks, workers=2, device="cpu", resume=True)
    assert recovered["status"] == "COMPLETE"
    reserves = [rec["task_id"] for rec in _records(base) if rec["kind"] == "RESERVE"]
    assert len(reserves) == len(set(reserves))
    assert rt.run_tasks(grant, tasks, workers=2, device="cpu", resume=True)["listing_sha256"] == recovered["listing_sha256"]
    victim = next((base / grant.rel).glob("_shards/QUAL/*/a0001/*.npy"))
    raw = victim.read_bytes()
    victim.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    with pytest.raises(st.StageCorrupt):
        rt.run_tasks(grant, tasks, workers=2, device="cpu", resume=True)


def test_jr_shard_refuses_unsafe_payload(make_run):
    grant, base = make_run("path")
    stage = rt.Stage(grant.root_fd, grant.rel, grant.design_id)
    expected = {"phase": "QUAL", "task_id": "4" * 64, "attempt": 1, "role": "QUAL_CHECK"}
    buf = io.BytesIO()
    np.save(buf, np.array([3.], dtype=np.float64), allow_pickle=False)
    with pytest.raises(st.PathRefused):
        rt.commit_shard(stage, expected, {"../escape.npy": ("jr/fixture/1", buf.getvalue())})
    assert not (base / grant.rel).exists()


def test_jr_budget_callback_and_signal(make_run):
    budget = {**BUDGET, "cpu_jobs": 1, "disk_bytes_total": COST["disk_bytes_total"] - 1}
    grant, base = make_run("budget", budget=budget)
    fd = st.open_qual(grant.root_fd, grant.rel, create=True)
    try:
        ledger = rt.Ledger(fd, grant)
        task = rt.qual_descriptors("rows", COST)[0]
        with pytest.raises(st.NotGranted, match="BUDGET_EXHAUSTED"):
            rt.reserve_task(ledger, budget, task)
        assert all(rec["kind"] != "RESERVE" for rec in _records(base))
    finally:
        os.close(fd)


@pytest.mark.parametrize("exitcode,drained,frames", [
    (0, False, (b"{}",)), (-9, True, ()), (0, True, ()),
    (0, True, (b'{"token":"wrong"}\n',)),
])
def test_jr_receipt_refuses_unaccountable_worker(exitcode, drained, frames):
    reservation = {"task_id": "4" * 64, "attempt": 1, "nonce": "8" * 32, "cost": COST}
    with pytest.raises(rt.ReceiptRefused):
        rt.collect_receipt(reservation, rt.WorkerResult(exitcode, drained, frames, 1))


def test_jr_cpu_partition_numeric(make_run):
    digests = set()
    for pool in rt.POOLS:
        grant, _ = make_run(f"pool{pool}")
        output = rt.run_tasks(grant, rt.qual_descriptors("rows", COST), workers=pool, device="cpu", resume=False)
        assert output["status"] == "COMPLETE"
        assert len(output["shards"]) == 8
        digests.add(output["listing_sha256"])
    assert len(digests) == 1


def test_jr_precision_small_signals():
    h = 1.0
    ref = {"W": np.array([[h, h + 2e-10, .5]]), "first": np.array([1])}
    clone = {"W": np.array([[h - 5e-11, h + 2e-10, .5]]), "first": np.array([2])}
    report = rt.compare_scan(ref, clone, h)
    assert report["near_threshold_paths"] == report["flagged_splits"] == 1
    with pytest.raises(data.NumericUnsafe):
        rt.compare_scan({"W": np.array([[2., 0.]]), "first": np.array([1])},
                        {"W": np.zeros((1, 2)), "first": np.array([-1])}, h)


@pytest.mark.parametrize("device", ("cuda:0", "meta", "CPU", None))
def test_jr_device_route_is_explicit(make_run, device):
    grant, base = make_run("route")
    with pytest.raises(st.NotGranted):
        rt.run_tasks(grant, rt.qual_descriptors("rows", COST), workers=1, device=device, resume=False)
    assert not (base / grant.rel).exists()


def test_remediation_shards_attest_the_draw_coordinates(make_run):
    grant, base = make_run("role-binding")
    tasks = rt.qual_descriptors("draw", COST)
    result = rt.run_tasks(grant, tasks, workers=2, device="cpu", resume=False)
    coordinates = {(role, ordinal, days, tau, family) for task in tasks
                   for role, ordinal, days, tau, family in task["parts"]}
    observed = [part for shard in result["shards"] for part in shard.get("coordinates", [])]
    assert observed, "sealed shards omit the workers' seed coordinates"
    assert {(part["role"], part["ordinal"], part["days"], part["tau"], part["family"])
            for part in observed} == coordinates
    assert len(observed) == len(coordinates)
    assert all(part["stage"] == "QUAL" and part["root"] == 2026121001 and part["fit"] == 900
               and part["network"] == 0 for part in observed)
    assert all("rows" in part["seed_key_sha256"] for part in observed)

    shard = result["shards"][0]
    path = (base / grant.rel / rt._shard_path(shard["phase"], shard["task_id"], shard["attempt"]))
    manifest_path = path / "manifest.json"
    manifest = st.loads(manifest_path.read_bytes())
    manifest["coordinates"][0]["ordinal"] += 1
    manifest_path.write_bytes(st.dumps(manifest))
    with pytest.raises(st.StageCorrupt, match="coordinate"):
        rt.run_tasks(grant, tasks, workers=1, device="cpu", resume=True)


def test_remediation_scan_refuses_signed_tolerance_violation():
    reference = {"W": np.array([[1., 3.]]), "first": np.array([2])}
    perturbed = {**reference, "W": np.array([[1. + 2e-9, 3.]])}
    with pytest.raises(data.NumericUnsafe, match="tolerance"):
        rt.compare_scan(reference, perturbed, 2.)


def test_remediation_both_policy_witnesses_use_their_own_ranks(make_run):
    grant, _ = make_run("policy-calibration")
    fd = st.open_qual(grant.root_fd, grant.rel, create=True)
    try:
        rt._seal_description(fd, grant, {"fixture": "policy-specific-ranks"})
    finally:
        os.close(fd)
    rv = rt.qual_campaign(grant, workers=2, resume=False, cost=COST)
    full, info = (rv["scans"][key] for key in ("FULL", "INFO"))
    assert full.get("rank") and info.get("rank"), "each policy requires its own calibrated null rank"
    assert full["rank"]["threshold"] != info["rank"]["threshold"]
    assert all(result["witness"] == "MATCH" and result["witness_paths"] == 16 for result in (full, info))


_DISK_FIT = r'''
import hashlib
import os
import runpy
import sys
from pathlib import Path

from experiments import jr_gaussian_runtime as rt
from experiments import jr_gaussian_state as st
from jepadrift.jepa import gaussian_adapter as legacy
from jepadrift.jepa import jr_gaussian as model

fixture = runpy.run_path("tests/test_jr_gaussian_models.py")
train, valid = fixture["panel"](64, 71), fixture["panel"](64, 72)
seeds = fixture["fixture_seeds"]("G1")
initial = model.build("G1", 32, seeds["init"], device="cpu")
anchors = model.fit_anchors(initial, train, fixture["bank"](len(train)), legacy.fit_preprocessor(train))
root, mode = Path(sys.argv[1]), sys.argv[2]
fd = st.open_root(str(root))

class CrashAfterMkdir(rt.NpyJsonCheckpoint):
    def save(self, payload):
        if payload["epoch"] == 2:
            pending = root / "epoch-00000002"
            pending.mkdir()
            (pending / ("a" * 64 + ".npy")).write_bytes(b"unfinished")
            os.fsync(fd)
            os._exit(79)
        super().save(payload)

checkpoint = (CrashAfterMkdir if mode == "crash" else rt.NpyJsonCheckpoint)(fd)
_, report = model.fit(train, valid, recipe="G1", anchors=anchors, cfg=fixture["CONFIG"],
                      seeds=seeds, device="cpu", checkpoint=checkpoint)
payload = checkpoint.load()
model_sha = {name: hashlib.sha256(tensor.numpy().tobytes()).hexdigest()
             for name, tensor in payload["model"].items()}
optimizer_sha = [{key: hashlib.sha256(value.numpy().tobytes()).hexdigest() for key, value in item.items()}
                 for item in payload["optimizer"]["state"].values()]
os.close(fd)
print(st.dumps({"model": model_sha, "optimizer": optimizer_sha, "rng": payload["rng"],
                "status": report["status"], "step": payload["step"], "epoch": payload["epoch"]}).decode(), end="")
'''


def test_remediation_fit_resumes_last_complete_disk_epoch_in_new_process(tmp_path):
    def fit(root, action):
        return subprocess.run([sys.executable, "-B", "-c", _DISK_FIT, str(root), action],
                              capture_output=True, timeout=60)

    complete, restart = tmp_path / "complete", tmp_path / "restart"
    complete.mkdir()
    restart.mkdir()
    reference = fit(complete, "reference")
    assert reference.returncode == 0, reference.stderr.decode()
    lost = fit(restart, "crash")
    assert lost.returncode == 79, lost.stderr.decode()
    assert list((restart / "epoch-00000002").iterdir()) and not (restart / "epoch-00000002/checkpoint.json").exists()
    resumed = fit(restart, "resume")
    assert resumed.returncode == 0, resumed.stderr.decode()
    assert st.loads(resumed.stdout) == st.loads(reference.stdout)


def test_remediation_checkpoint_retention_and_sealed_inventory(tmp_path):
    fd = st.open_root(str(tmp_path))
    try:
        checkpoint = rt.NpyJsonCheckpoint(fd)
        for epoch in range(1, 8):
            checkpoint.save({"phase": "EPOCH_SEALED", "epoch": epoch, "step": epoch, "identity": DESIGN,
                             "selection": Selection(), "best": None, "model": {"w": torch.tensor([epoch])}})
        assert checkpoint.load()["epoch"] == 7
        assert len(list(tmp_path.glob("epoch-*"))) <= 3, "checkpoint retains every epoch"
        current = tmp_path / "epoch-00000007"
        (current / "foreign.npy").write_bytes(b"unexpected")
        with pytest.raises(st.StageCorrupt):
            checkpoint.load()
    finally:
        os.close(fd)


def test_remediation_intermediate_directories_are_durable(tmp_path, monkeypatch):
    synced = set()
    fsync = os.fsync

    def record(fd):
        fsync(fd)
        synced.add(Path(os.readlink(f"/proc/self/fd/{fd}")))

    monkeypatch.setattr(os, "fsync", record)
    fd = st.open_root(str(tmp_path))
    stage_fd = st.open_qual(fd, "logs/jepa-gaussian-repair/qual/review/run", create=True)
    try:
        st.commit_phase(stage_fd, "JR02", "DESCRIBE", {"x.json": ("fixture", b"{}\n")},
                        design_id=DESIGN, upstream={"parent_sha256": None})
        leaf = tmp_path / "logs/jepa-gaussian-repair/qual/review/run/DESCRIBE"
        required = {leaf, leaf.parent, *[parent for parent in leaf.parents if tmp_path in parent.parents], tmp_path}
        assert required <= synced, required - synced
        assert leaf / "x.json" in synced
        (leaf / "foreign.json").write_bytes(b"{}\n")
        with pytest.raises(st.StageCorrupt):
            st.sealed_chain(stage_fd, "JR02", DESIGN)
    finally:
        os.close(stage_fd)
        os.close(fd)


def test_remediation_model_checks_cross_batch_precision_and_rejects_bad_batch(monkeypatch):
    from jepadrift.jepa import gaussian_adapter as legacy
    from jepadrift.jepa import jr_gaussian as model

    fixture = runpy.run_path("tests/test_jr_gaussian_models.py")
    train, check = fixture["panel"](64, 71), fixture["panel"](64, 72)
    seeds = fixture["fixture_seeds"]("G2")
    initial = model.build("G2", 32, seeds["init"], device="cpu")
    anchors = model.fit_anchors(initial, train, fixture["bank"](len(train)), legacy.fit_preprocessor(train))
    cfg = fixture["CONFIG"]
    cfg["train"]["max_epochs"] = 1
    params = dict(recipe="G2", anchors=anchors, cfg=cfg, seeds=seeds, device="cpu", checkpoint=None)
    extract = model.extract

    def corrupted(net, rows, prep, **kwargs):
        outputs = extract(net, rows, prep, **kwargs)
        if kwargs.get("batch_days") == 1 and next(net.parameters()).dtype == torch.float32:
            outputs["odd"][1, 0] += .1
        return outputs

    with monkeypatch.context() as patch:
        patch.setattr(model, "extract", corrupted)
        with pytest.raises(model.BlockedIntegrity, match="NUMERIC_READOUT_UNSAFE"):
            model.fit(train, check, **params)
    _, report = model.fit(train, check, **params)
    precision = report["history"][0]["precision"]
    for channel in ("odd", "even"):
        assert {item["size"] for item in precision[channel]["batches"]} >= {1, 64}
        assert not all(precision[channel]["degenerate"])


@pytest.mark.parametrize("corrupt", (False, True))
def test_remediation_export_recounts_metrics_from_sealed_typed_audit(tmp_path, corrupt):
    stage_path = "logs/jepa-gaussian-repair/qual/review/run"
    fd = st.open_root(str(tmp_path))
    stage_fd = st.open_qual(fd, stage_path, create=True)
    common = {"design_id": DESIGN, "phase_id": "AUDIT"}
    tables = {
        "alt_metrics.csv": [{**common, "family": "F2", "cell": "TECHNICAL", "n": 3, "hits": 2,
                             "censored": 1, "rmst": 26. if corrupt else 24., "rate": 2 / 3,
                             "status": "COMPUTED", "null_qualification": "FIXTURE"}],
        "candidate_selection.csv": [{**common, "selection_stage": "FIXTURE", "candidate": "G2",
                                     "order": 9007199254740993, "score": None, "chosen": False,
                                     "status": "NOT_EVALUABLE", "reason": "FIXTURE"}],
    }
    inputs = {"alt_metrics.csv": {"first": [8, 32, -1], "horizon": 32, "null_qualification": "FIXTURE"},
              "candidate_selection.csv": {"observations": {col: tables["candidate_selection.csv"][0][col]
                                                            for col in export.TABLES["candidate_selection.csv"][1]}}}
    audited = {"tables": tables, "sources": {}}
    qual = {}
    for name, (row,) in tables.items():
        key = [row.get(col) for col in export.COMMON + export.TABLES[name][0]]
        path = f"{name[:-4]}.json"
        qual[path] = (f"jr02/recount/{name}/1", st.dumps({"key": key, "inputs": inputs[name]}))
        audited["sources"][name] = [{"key": key, "path": f"QUAL/{path}"}]
    spending = []

    class Guard:
        def __call__(self, phase):
            assert phase == "EXPORT"

        def reserve(self, phase, size):
            spending.append((phase, size))

    try:
        parent = None
        for phase, payloads in (("DESCRIBE", {"descriptor.json": ("fixture", b"{}\n")}), ("QUAL", qual),
                                ("PROFILE", {"profile.json": ("fixture", b"{}\n")}),
                                ("AUDIT", {"audit.json": ("fixture", st.dumps(audited))})):
            parent = st.commit_phase(stage_fd, "JR02", phase, payloads, design_id=DESIGN,
                                     upstream={"parent_sha256": parent})
        destination = export.QualStage(fd, stage_path, DESIGN)
        if corrupt:
            with pytest.raises(st.StageCorrupt, match="sealed source"):
                export.export(destination, Guard())
            assert not (tmp_path / stage_path / "EXPORT").exists() and not spending
        else:
            digest = export.export(destination, Guard())
            _, sha, manifest = st.sealed_chain(stage_fd, "JR02", DESIGN)[-1]
            assert sha == digest and manifest["upstream"]["parent_sha256"] == parent
            assert manifest["counts"]["alt_metrics.csv"] == manifest["counts"]["candidate_selection.csv"] == 1
            assert spending == [("EXPORT", sum(f["size"] for f in manifest["files"]))]
            import pandas as pd

            for name in tables:
                record = next(f for f in manifest["files"] if f["path"] == name)
                raw = st.read_regular(stage_fd, f"EXPORT/{name}", record["size"])
                assert hashlib.sha256(raw).hexdigest() == record["sha256"]
                data_frame = pd.read_csv(io.BytesIO(raw), float_precision="round_trip",
                                         dtype={"order": "Int64", "chosen": "boolean"})
                if name == "alt_metrics.csv":
                    assert data_frame.loc[0, "rmst"] == 24. and data_frame.loc[0, "rate"] == 2 / 3
                else:
                    assert data_frame.loc[0, "order"] == 9007199254740993
                    assert not data_frame.loc[0, "chosen"] and np.isnan(data_frame.loc[0, "score"])
    finally:
        os.close(stage_fd)
        os.close(fd)


def test_remediation_pre_alt_positive_agrees_with_independent_witness(monkeypatch, tmp_path):
    from tools.ops import jr_audit

    fixture = runpy.run_path("tests/test_jr_gaussian_eval.py")
    grant = ev.AltGrant(frozenset())
    fd = st.open_root(str(tmp_path))
    try:
        frozen = fixture["calibration_fixture"](fd)
        hold = fixture["attach_calibration"](fixture["paired_records"]("HOLD", 40, 40, 37), frozen)
        actual = ev.pre_alt(hold, grant)
    finally:
        os.close(fd)
    with monkeypatch.context() as patch:
        for name in ("pre_alt", "_hit_rows", "_cp_status", "tango_interval"):
            patch.setattr(ev, name, fixture["blocked_io"])
        independent = jr_audit.pre_alt_witness(hold, grant.permissions)
    assert actual["alt"] and actual["status"] == independent["status"] == "AT_ATTAINED_COMPARABLE_FPR"
    assert {cell: unit["status"] for cell, unit in actual["unit"].items()} == independent["unit"]
    pair = actual["pairs"][fixture["PRIMARY"]]
    assert (pair["b10"], pair["b01"], pair["equiv"]) == (3, 3, True)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


@pytest.mark.parametrize("expiry", ("tomorrow", 20261211))
def test_remediation_malformed_expiry_is_typed(expiry):
    fixture = runpy.run_path("tests/test_jr_gaussian_eval.py")
    desc = fixture["description"]()
    raw, registry = fixture["authority"](desc, expires=expiry)
    with pytest.raises(st.NotGranted, match="expir"):
        authority.authorize(desc, raw, registry)


@pytest.mark.parametrize("mutation", (None, "source-and-config", "superseded", "spec-off-scope"))
def test_remediation_production_entry_requires_c_frozen_inputs(tmp_path, monkeypatch, mutation):
    fixture = runpy.run_path("tests/test_jr_gaussian_eval.py")
    coord = tmp_path / "coord"
    coord.mkdir()
    base_spec = f"Historical specification. {rt._BASE_FD9}\n".encode()
    effective_spec = base_spec.replace(rt._BASE_FD9.encode(), rt._AUDIT_FD9.encode())
    if mutation == "spec-off-scope":
        effective_spec += b"An extra change outside the permitted clause.\n"
    files = {
        "experiments/jr_gaussian_runtime.py": b"fixture = 1\n",
        "configs/jr_gaussian.yaml": b"scope: QUAL_ONLY\n",
        "configs/pca_info_online.yaml": b"fixture: population\n",
        "tools/ops/run_jr_qual.sh": b"exit 1\n",
        "prompts/SPEC-jepa-gaussian-repair.md": effective_spec,
        "prompts/plans/plan-jepa-gaussian-repair.md": b"fixture plan\n",
    }
    for path, raw in files.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    spec, plan = (sha256(files[path]) for path in ("prompts/SPEC-jepa-gaussian-repair.md",
                                                   "prompts/plans/plan-jepa-gaussian-repair.md"))
    sources = {path: sha256(raw) for path, raw in files.items()}
    desc = fixture["description"](sources)
    signed, record = fixture["authority"](desc, spec_sha256=sha256(base_spec), plan_sha256=plan, resume={"enabled": True})
    thread, registrar = str(uuid4()), str(uuid4())
    previous = {"c": record["writer_thread"], "jr": str(uuid4())}
    threads = {"c": registrar, "jr": thread}
    rotation = {"previous": previous, "current": threads, "previous_coordination_sha256": "a" * 64}
    legacy = st.dumps({"thread_rotation": rotation})
    old = {"path": str(coord / "GO-JR02-TECHNICAL-AMENDMENT-9.json"), "sha256": sha256(legacy)}
    spec_link = {"path": rt._SPEC, "base_go_spec_sha256": sha256(base_spec),
                 "baseline_copy": {"path": str(coord / "historical-spec.md"), "sha256": sha256(base_spec)}}
    amend = {"decision": "GO", "sequence": 10, "kind": "JR02_TECHNICAL_GO_AUDIT_REMEDIATION_AMENDMENT",
             "design_id": DESIGN, "base_go_sha256": record["go_sha256"], "writer_thread": registrar,
             "authorized_thread": thread, "predecessor_amendment": old, "source_binding": {"spec": spec_link},
             "budget": desc["budget"],
             "scope": {"worktree": str(tmp_path)}}
    amended = st.dumps(amend)
    manifest = "".join(f"{digest}  {path}\n" for path, digest in sorted(sources.items())).encode()
    pins = {"design_id": DESIGN, "base_go_sha256": record["go_sha256"], "descriptor_sha256": DESIGN,
            "audit_remediation_amendment_sha256": sha256(amended), "source_manifest_sha256": st.digest(sources),
            "config_sha256": sources["configs/jr_gaussian.yaml"], "wrapper_sha256": sources["tools/ops/run_jr_qual.sh"],
            "wrapper_manifest_sha256": sha256(manifest), "plan_sha256": plan, "spec_sha256": spec}
    expectation = st.dumps({"schema": "jepa_gaussian_repair/source_seal/1", "sources": sources, **pins})
    record.update(remediation_amendment=old, active_technical_amendment="audit_remediation_amendment",
                  audit_remediation_amendment={"path": str(coord / "GO-JR02-TECHNICAL-AMENDMENT-10.json"),
                                         "sha256": sha256(amended), "writer_thread": registrar,
                                         "authorized_thread": thread, "sequence": 10,
                                         "source_binding": {"state": "REGISTERED", "qual_profile_launch_authorized": True,
                                                            "registrar_thread": registrar, "path": str(coord / "seal.json"),
                                                            "base_go_spec_sha256": sha256(base_spec), "spec_sha256": spec,
                                                            "sha256": sha256(expectation)}})
    registry = st.dumps({"worktree": str(tmp_path), "threads": threads, "scientific_gos": {DESIGN: record},
                         "thread_rotation_history": [rotation], "base_commit": authority.BASE})
    for name, raw in (("coordination.json", registry), ("GO-JR02-TECHNICAL.json", signed),
                      ("GO-JR02-TECHNICAL-AMENDMENT-9.json", legacy), ("historical-spec.md", base_spec),
                      ("GO-JR02-TECHNICAL-AMENDMENT-10.json", amended), ("seal.json", expectation)):
        (coord / name).write_bytes(raw)
    sid = str(uuid4())
    rel = f"logs/jepa-gaussian-repair/qual/{DESIGN}/{sid}"
    job = tmp_path / rel
    job.mkdir(parents=True)
    (job / "sources.sha256").write_bytes(manifest)
    reservation = st.dumps({**pins, "session": sid, "phase": "QUAL", "state": "RESERVED", "thread": thread,
                            "design_id": DESIGN, "go_sha256": record["go_sha256"], "roles": sorted(desc["roles"]),
                            "coordination_sha256": sha256(registry), "source_seal_sha256": sha256(expectation),
                            "audit_remediation_amendment_sha256": sha256(amended) if mutation != "superseded" else sha256(legacy),
                            "runtime_budget": desc["budget"], "task_cost": COST, "workers": 1})
    (job / "reservation.json").write_bytes(reservation)
    if mutation == "source-and-config":
        (tmp_path / "experiments/jr_gaussian_runtime.py").write_bytes(b"fixture = 2\n")
        (tmp_path / "configs/jr_gaussian.yaml").write_bytes(b"scope: QUAL_ONLY\nchanged: true\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(rt, "_COORDINATION", str(coord))
    monkeypatch.setenv("JR_WRAPPER_PID", str(os.getppid()))
    monkeypatch.setenv("THREAD_ID", thread)
    monkeypatch.setenv("CODEX_THREAD_ID", thread)
    monkeypatch.setattr(signal, "signal", lambda *_: None)

    def use_fixture_os(desc, raw, registered):
        granted = authority.authorize(desc, raw, registered)
        root = st.open_root(str(tmp_path))
        return rt.RunGrant(DESIGN, granted["run_sha256"], granted["budget"], granted["roles"], root, rel,
                           rt.Owner(-1, "fixture", os.dup(root)), True)

    monkeypatch.setattr(rt, "open_run", use_fixture_os)
    monkeypatch.setattr(rt, "qual_campaign", lambda *_, **__: {"fixture": True})
    args = ["QUAL", "--job", rel, "--reservation-sha", sha256(reservation)]
    if mutation is None:
        rt.main(args)
        assert (job / "DESCRIBE/manifest.json").is_file()
    else:
        with pytest.raises((st.AuthorityRefused, st.StageCorrupt)):
            rt.main(args)
        assert sorted(path.name for path in job.iterdir()) == ["reservation.json", "sources.sha256"]


def _isolated_service(unit, cwd, command, **extra_env):
    assert str(cwd).startswith("/var/tmp/"), cwd
    environment = {**rt.ENV, "PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1",
                   "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), **extra_env}
    return subprocess.Popen(["systemd-run", "--user", "--wait", "--pipe", "--quiet", "--collect",
                             f"--unit={unit}", f"--working-directory={cwd}", "-p", "RuntimeMaxSec=40s",
                             "-p", "TimeoutStopSec=5s", "-p", "KillMode=control-group", "-p", "MemoryMax=2G",
                             "-p", "CPUAccounting=yes", "-p", "MemoryAccounting=yes",
                             *[f"--setenv={key}={value}" for key, value in environment.items()], *command],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _wait_for_marker(path, process):
    deadline = time.monotonic() + 20
    while not path.exists():
        if process.poll() is not None:
            pytest.fail(f"unit stopped before {path.name}: {process.communicate()!r}")
        if time.monotonic() >= deadline:
            pytest.fail(f"unit did not reach {path.name}")
        time.sleep(.025)
    return path.read_text().splitlines()


def _finish_isolated(unit, process):
    if process.poll() is None:
        subprocess.run(["systemctl", "--user", "stop", unit], capture_output=True, timeout=10)
    return process.communicate(timeout=10)


def _lock_held(path):
    with path.open("rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


_LIVE_TASK = r'''
import fcntl
import os
import runpy
import signal
import sys
from pathlib import Path

from experiments import jr_gaussian_runtime as rt
from experiments import jr_gaussian_state as st

fixture = runpy.run_path(sys.argv[2])
root, mode = Path.cwd(), sys.argv[1]
cg = "/sys/fs/cgroup" + Path("/proc/self/cgroup").read_text().strip().removeprefix("0::")
lock = os.open(root / "isolated.lock", os.O_RDONLY)
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
info = os.fstat(lock)
owner = rt.Owner(lock, f"{info.st_dev}:{info.st_ino}", st.open_root(cg))
grant = rt.RunGrant(fixture["DESIGN"], "2" * 64, fixture["BUDGET"], ("QUAL_CHECK",),
                    st.open_root(str(root)), "logs/jepa-gaussian-repair/qual/fixture/run", owner, True)
tasks = rt.qual_descriptors("rows", fixture["COST"], inject="after_commit" if mode == "term" else None)

def boundary():
    cpu_usec = rt._cpu_usec(owner)
    (root / "marker.tmp").write_text(f"{os.getpid()}\n{cg}\n{cpu_usec}\n")
    (root / "marker.tmp").rename(root / "ready")
    while True:
        signal.pause()

if mode == "term":
    commit = rt.commit_shard
    def at_commit(*args):
        result = commit(*args)
        if not (root / "ready").exists():
            boundary()
        return result
    rt.commit_shard = at_commit
    signal.signal(signal.SIGTERM, rt._stop)
elif mode == "kill":
    start = rt._start
    def before_receipt(*args):
        result = start(*args)
        boundary()
        return result
    rt._start = before_receipt

try:
    rt._execute_tasks(grant, tasks, 1, "cpu", mode == "restart", mode == "term")
except st.StageGap as error:
    if mode != "restart" or "unreceipted" not in str(error):
        raise
    print("REFUSED_UNRECEIPTED")
else:
    (root / "completed").touch()
finally:
    (root / "final-cpu").write_text(str(rt._cpu_usec(owner)))
'''


@pytest.mark.parametrize("external_signal", (signal.SIGTERM, signal.SIGKILL))
def test_remediation_real_signal_and_unreceipted_restart(tmp_path, external_signal):
    unit = f"jepa-jr-fixture-{uuid4()}.service"
    path = tmp_path / "isolated.lock"
    path.touch()
    source = str(Path(__file__).absolute())
    env = {"PYTHONPATH": str(Path(source).parents[1])}
    cmd = [sys.executable, "-B", "-c", _LIVE_TASK]
    process = _isolated_service(unit, tmp_path, [*cmd, "term" if external_signal == signal.SIGTERM else "kill", source], **env)
    try:
        pid, cgroup, cpu_usec = _wait_for_marker(tmp_path / "ready", process)
        assert cgroup.endswith("/" + unit) and pid in Path(cgroup, "cgroup.procs").read_text().split()
        assert int(cpu_usec) > 0 and _lock_held(path)
        os.kill(int(pid), external_signal)
        output = process.communicate(timeout=25)
        assert process.returncode != 0, output
    finally:
        _finish_isolated(unit, process)
    assert not Path(cgroup).exists() and not _lock_held(path)
    assert not (tmp_path / "completed").exists()
    records = _records(tmp_path)
    assert [row["kind"] for row in records].count("RESERVE") == 1
    if external_signal == signal.SIGTERM:
        assert records[-1]["kind"] == "INTERRUPT" and records[-1]["cpu_usec"] >= int(cpu_usec)
        assert all(row["kind"] not in ("INJECTION", "CLOSE") for row in records)
        assert int((tmp_path / "final-cpu").read_text()) >= records[-1]["cpu_usec"]
    else:
        assert records[-1]["kind"] == "RESERVE" and not (tmp_path / "final-cpu").exists()
        retry_unit = f"jepa-jr-fixture-{uuid4()}.service"
        retry = _isolated_service(retry_unit, tmp_path, [*cmd, "restart", source], **env)
        try:
            out, err = retry.communicate(timeout=25)
            assert (retry.returncode, out.strip()) == (0, b"REFUSED_UNRECEIPTED"), err.decode()
        finally:
            _finish_isolated(retry_unit, retry)
        assert _records(tmp_path) == records and not (tmp_path / "completed").exists()
        assert not _lock_held(path)


@pytest.mark.parametrize("scenario", ("replaced-manifest", "callback-failed", "residual-member"))
def test_remediation_wrapper_integrity_drain_and_callback(tmp_path, scenario):
    sid, thread, token = (str(uuid4()) for _ in range(3))
    unit = f"jepa-jr-qual-{sid}.service"
    design = "0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be"
    job = tmp_path / f"logs/jepa-gaussian-repair/qual/{design}/{sid}"
    job.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    path = tmp_path / "isolated.lock"
    path.touch()
    (tmp_path / ".venv").symlink_to(Path(sys.executable).absolute().parent.parent, target_is_directory=True)
    (tmp_path / "tests").mkdir()
    fixture = tmp_path / "tests/test_jr_gaussian_runtime.py"
    fixture.write_text("def test_fixture():\n    pass\n")
    if scenario == "residual-member":
        fixture.write_text(r"""import subprocess
import sys

def test_fixture():
    code = '''import os, time
from pathlib import Path
cg = '/sys/fs/cgroup' + Path('/proc/self/cgroup').read_text().strip().removeprefix('0::')
Path('ready.tmp').write_text(f'{os.getpid()}\\n{cg}\\n')
Path('ready.tmp').rename('ready')
while not Path('release').exists():
    time.sleep(.05)
'''
    with open('residual.log', 'wb') as log:
        subprocess.Popen([sys.executable, '-B', '-c', code], stdout=log, stderr=log)
""")
    wrapper = Path(__file__).absolute().parents[1] / "tools/ops/run_jr_qual.sh"
    manifest = f"{sha256(fixture.read_bytes())}  tests/test_jr_gaussian_runtime.py\n".encode()
    reserved = st.dumps({"schema": 1, "phase": "LOT4_RED", "state": "RESERVED", "session": sid,
                         "thread": thread, "unit": unit, "token": token, "design_id": design,
                         "wrapper_manifest_sha256": sha256(manifest), "wrapper_sha256": sha256(wrapper.read_bytes())})
    (job / "reservation.json").write_bytes(reserved)
    if scenario == "replaced-manifest":
        fixture.write_text("def test_fixture():\n    pass\n\n")
        manifest = f"{sha256(fixture.read_bytes())}  tests/test_jr_gaussian_runtime.py\n".encode()
    (job / "sources.sha256").write_bytes(manifest)
    isolated_bin = tmp_path / "bin"
    isolated_bin.mkdir()
    callback = isolated_bin / "codex"
    callback.write_text('''#!/usr/bin/bash
set -eu
flock -xn "$JR_T08_LOCK" -c true
[[ $(<"$JR_T08_JOB/job.exit") == 0 ]]
jq -e '.ledger=="CLOSED" and .drained' "$JR_T08_JOB/job.receipt.json" >/dev/null
sha256sum "$JR_T08_JOB/job.receipt.json" > "$JR_T08_JOB/callback-saw.sha256"
exit 42
''')
    callback.chmod(0o700)
    process = _isolated_service(unit, tmp_path,
                                ["/usr/bin/bash", str(wrapper), str(job), thread, unit, str(path), sha256(reserved), "LOT4_RED"],
                                PATH=f"{isolated_bin}:{os.environ['PATH']}", JR_T08_JOB=str(job),
                                JR_T08_LOCK=str(path), THREAD_ID=thread)
    try:
        if scenario == "residual-member":
            pid, cgroup = _wait_for_marker(tmp_path / "ready", process)
            assert cgroup.endswith("/" + unit)
            deadline = time.monotonic() + 4.5
            while time.monotonic() < deadline:
                assert _lock_held(path) and not (job / "job.exit").exists()
                assert pid in Path(cgroup, "cgroup.procs").read_text().split()
                time.sleep(.1)
            (tmp_path / "release").touch()
        out, err = process.communicate(timeout=25)
        if scenario == "replaced-manifest":
            assert process.returncode != 0 and not (job / "job.started").exists(), (out, err)
            assert not (job / "job.receipt.json").exists() and not _lock_held(path)
            return
        assert process.returncode == 0, (out, err)
    finally:
        (tmp_path / "release").touch()
        _finish_isolated(unit, process)
    receipt_raw = (job / "job.receipt.json").read_bytes()
    receipt = rt._read_registry(receipt_raw)
    notice = rt._read_registry((job / "job.notification").read_bytes())
    assert receipt["ledger"] == "CLOSED" and receipt["drained"] and receipt["cpu_usage_us"] > 0
    assert (job / "job.exit").read_text().strip() == "0" and not _lock_held(path)
    assert notice["status"] == "MANUAL_FALLBACK" and notice["queue_exit"] == 42
    assert (job / "callback-saw.sha256").read_text().split()[0] == sha256(receipt_raw)


def test_audit10_spec_matches_the_fd9_notification_boundary():
    spec = Path("prompts/SPEC-jepa-gaussian-repair.md").read_text()
    section = spec.split("## 6. Autorité, état et reprise", 1)[1].split("## 7.", 1)[0]
    assert "pendant toute la durée du cgroup" not in section, "SPEC still includes notification in the FD9 interval"
    boundary = next(line for line in section.splitlines() if "codex queue --resume" in line)
    order = [boundary.index(term) for term in ("drainage attesté", "scellement durable", "libération de FD9", "codex queue --resume")]
    assert order == sorted(order) and "Aucun calcul" in boundary


def _audit10_worker(writer, request, mode, fixture):
    if mode == "lazy":
        produce = rt._rows

        def late_import(task):
            name = "experiments.jr_unpinned_test_fixture"
            spec = importlib.util.spec_from_file_location(name, fixture)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            return produce(task)

        rt._rows = late_import
    rt._worker(writer, request)


@pytest.mark.parametrize("mode", ("clean", "lazy", "changed"))
def test_audit10_pool_reports_pinned_modules_and_refuses_mismatches(tmp_path, mode):
    repo = Path(rt.__file__).resolve().parents[1]
    root = st.open_root(str(repo))
    try:
        pins = authority.source_manifest(root, ["experiments/jr_gaussian_runtime.py", "tests/test_jr_gaussian_runtime.py"])
    finally:
        os.close(root)
    source = "experiments/jr_gaussian_runtime.py"
    if mode == "changed":
        pins[source] = "0" * 64
    fixture = tmp_path / "jr_unpinned_test_fixture.py"
    fixture.write_text("value = 1\n")
    task = rt.qual_descriptors("rows", COST)[0]
    reservation = {"task_id": "4" * 64, "attempt": 1, "nonce": "8" * 32}
    request = st.dumps({"task": task, "binding": reservation, "source_view": {"root": str(repo), "sources": pins}})
    context = rt.mp.get_context("spawn")
    reader, writer = context.Pipe(duplex=False)
    process = context.Process(target=_audit10_worker, args=(writer, request, mode, str(fixture)))
    process.start()
    writer.close()
    try:
        assert reader.poll(20), "pool worker did not reach the receipt boundary"
        if mode == "clean":
            header = st.loads(reader.recv_bytes())
            assert header.get("modules", {}).get("experiments.jr_gaussian_runtime") == {"path": source, "sha256": pins[source]}
            assert "experiments.jr_gaussian_data" in header["modules"]
        else:
            with pytest.raises(EOFError):
                reader.recv_bytes()
        process.join(20)
        assert process.exitcode == 0 if mode == "clean" else process.exitcode not in (0, None)
    finally:
        reader.close()
        if process.is_alive():
            process.kill()
            process.join(10)
        process.close()
