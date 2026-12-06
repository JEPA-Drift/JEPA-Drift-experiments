import os
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_vi2_native_configuration_refused_before_admission():
    command = [
        "/usr/bin/bash", str(ROOT / "tools/ops/run_stream32_native.sh"),
        "qualify-production", "--config", str(ROOT / "configs/pca_info_online_native.yaml"),
        "--intent", str(ROOT / "configs/pca_info_online_native_vi2_intent.json"),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
    assert result.returncode == 78
    assert "VI2_AUTHORITY_REFUSED" in result.stderr


def test_vi2_fixture_refused_outside_signed_checkout(tmp_path):
    launcher = tmp_path / "tools/ops/run_stream32_native.sh"
    launcher.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "tools/ops/run_stream32_native.sh", launcher)
    result = subprocess.run([
        "/usr/bin/bash", str(launcher), "qualify-production",
        "--config", "configs/pca_info_online_native_vi2_fixture.yaml",
        "--intent", "configs/pca_info_online_native_vi2_intent.json",
    ], capture_output=True, text=True, timeout=5, check=False)
    assert result.returncode == 78
    assert "VI2_AUTHORITY_REFUSED: signed qualification checkout required" in result.stderr
    assert set(tmp_path.iterdir()) == {tmp_path / "tools"}


def test_vi2_checkpoint_and_auditor_pin(tmp_path):
    from tools.ops import audit_stream32_native as audit
    from tools.ops import qualify_stream32_native_vi2 as vi2

    identity = "a" * 64
    parents = {"REFERENCE_SEAL": "b" * 64}
    path = tmp_path / "PRE_EVAL"
    with pytest.raises((OSError, ValueError)):
        vi2.stage_pin(path, identity, parents)
    path.mkdir()
    (path / "pre_eval.json").write_text('{"stage":"PRE_EVAL","verdict":"PASS"}')
    with pytest.raises((OSError, ValueError)):
        vi2.stage_pin(path, identity, parents)
    vi2.commit_stage(path, identity, parents)
    pin = vi2.stage_pin(path, identity, parents)
    with pytest.raises(ValueError):
        vi2.stage_pin(path, identity, {"REFERENCE_SEAL": "c" * 64})
    os.unlink(path / "pre_eval.json")
    (path / "pre_eval.json").write_text('{"stage":"PRE_EVAL","verdict":"FAIL"}')
    with pytest.raises(ValueError):
        vi2.stage_pin(path, identity, parents)
    assert len(pin) == 64

    parent = {"design_id": identity, "reference_sha256": parents["REFERENCE_SEAL"],
              "go_sha256": "c" * 64, "auditor_sha256": "d" * 64, "score_lineage": "e" * 64}
    sealed = {"stage": "PRE_EVAL", "verdict": "PASS", **parent}
    assert audit.verify_vi2_pre_eval_seal(audit._canonical(sealed), **parent)
    for forged in ({**sealed, "design_id": "f" * 64}, {**sealed, "score_lineage": "a" * 64}, {}):
        with pytest.raises(ValueError, match="VI2_PRE_EVAL_REFUSED"):
            audit.verify_vi2_pre_eval_seal(audit._canonical(forged), **parent)


def test_vi2_publication_does_not_replace(tmp_path):
    from tools.ops import qualify_stream32_native_vi2 as vi2

    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    target.mkdir()
    (target / "proof").write_text("original")
    with pytest.raises(FileExistsError):
        vi2._publish(source, target)
    assert (target / "proof").read_text() == "original"


def test_vi2_bridge_unavailable_only_calls_primary(monkeypatch):
    import numpy as np

    from tools.ops import qualify_stream32_native_vi2 as vi2

    a = np.zeros((941, 20))
    b = np.zeros((438, 20))
    frame_pins = {"A_LONG": vi2.native._frame_digest(a), "EVAL_PRE2020": vi2.native._frame_digest(b)}
    dates = np.array([], dtype="datetime64[D]")
    calendar = SimpleNamespace(spans={"A_LONG": (4090, 5031), "EVAL_PRE2020": (4593, 5031)},
                               starts={"CAL_NATIVE": range(189)})
    calls = []

    def replay(_calendar, _frame_id, _policies, _levels, cache):
        calls.append(cache.role)
        return SimpleNamespace(epochs=(), windows=(), paths={})

    monkeypatch.setattr(vi2, "_monitor_calendar", lambda _: calendar)
    monkeypatch.setattr(vi2.native, "replay", replay)
    monitor = {"projection": frame_pins, "fits": {"B": "synthetic-b"}, "rank_records": []}
    vi2._replay(monitor, {"a": a, "b": b, "dates": dates}, bridge_available=False)
    assert calls == ["EVAL_PRE2020"]


def test_vi2_budget_exhaustion_refused(tmp_path, monkeypatch):
    from tools.ops import qualify_stream32_native_vi2 as vi2

    (tmp_path / "cpu.stat").write_text("usage_usec 29999999\n")
    monkeypatch.setattr(vi2.time, "monotonic_ns", lambda: 5_000_000_000)
    admission = {"cgroup": str(tmp_path), "wall_cap_s": 40, "cpu_cap_s": 30, "worker_started_monotonic_ns": 0}
    with pytest.raises(ValueError, match="remaining CPU or wall reserve"):
        vi2._require_budget(admission, 1, 2)
