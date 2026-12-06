import os
import subprocess
import time
from pathlib import Path

import numpy as np
import pytest

from test_native_reference_qp import qp_fixture
from tools.ops import run_stream32_native_production as control
from tools.ops import stream32_native_production_ops as ops
from tools.ops import stream32_native_production_source as reader


ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv/bin/python"


@pytest.fixture
def private_umask():
    previous = os.umask(0o077)
    try:
        yield
    finally:
        os.umask(previous)


@pytest.fixture
def intent():
    caps = (
        ("ADMISSION_ENV", 6, 8), ("SOURCE_VERIFY", 4, 6), ("FIT_CAL_AND_PROJECTIONS", 11, 11),
        ("QP_T15", 4372, 4394), ("QP_T10", 4796, 4819), (ops.REFERENCE, 4, 6),
        ("SOURCE_VERIFY_AUDIT", 4, 6), ("FIT_CAL_AUDIT", 12, 12),
        ("QP_T15_AUDIT", 4372, 4394), ("QP_T10_AUDIT", 4796, 4819), ("PRE_EVAL", 4, 6),
        (ops.L0, 47, 47), (ops.ASSOCIATIONS, 12, 12), (ops.FINAL, 90, 90),
        ("ATOMIC_PUBLICATION", 5, 8), ("DRAIN_AND_TERMINAL", 4, 6),
        ("RESUME_REFERENCE_SEAL", 4, 6), ("RESUME_FINAL_AUDIT", 4, 6),
    )
    return {
        "execution_mode": "NATIVE_REAL_OBSERVATIONAL",
        "paths": {name: str(control.PRIVATE / path) for name, path in
                  (("staging", "staging"), ("publication", "publication"), ("journal", "journal.jsonl"))},
        "runtime": {"units": [{"stage": stage, "cpu_s": cpu, "wall_s": wall} for stage, cpu, wall in caps]},
        "qp": {"backend_id": control.BACKEND},
    }


def test_native_entrypoint_refuses_without_go():
    result = subprocess.run([
        "tools/ops/run_stream32_native.sh", "run-production", "--config", "configs/pca_info_online_native.yaml",
        "--intent", "prompts/INTENT-stream-32-native-PRE2020-VI2.json", "--go",
        "prompts/GO-stream-32-native-PRE2020-VI2.json",
    ], check=False, capture_output=True, timeout=4)
    assert result.returncode == 78, (result.returncode, result.stderr)
    assert b"PRODUCTION_AUTHORITY" in result.stderr, result.stderr


@pytest.mark.parametrize("target,change", [
    ("GO", "missing"), ("GO", "unsigned"), ("GO", "foreign"), ("GO", "modified"),
    ("pin", "missing"), ("pin", "foreign"), ("pin", "modified"),
    ("attestation", "missing"), ("attestation", "unsigned"), ("attestation", "foreign"),
    ("attestation", "modified"), ("executor", "modified"), ("proof", "modified"),
])
def test_authority_fails_closed(tmp_path, monkeypatch, target, change, intent):
    root = tmp_path
    directory = root / control.PRIVATE
    directory.mkdir(parents=True, mode=0o700)
    contents = {name: control.canonical({"synthetic_witness": name}) for name in control.FIXED}
    contents[control.INTENT] = control.canonical(intent)
    contents[str(control.QUALIFIED / "PRODUCTION_ARGV.json")] = control.canonical(control.ARGV)
    pins = {name: control.sha(data) for name, data in contents.items()}
    monkeypatch.setattr(control, "FIXED", pins)
    bound_inputs = {
        "config_sha256": control.CONFIG,
        "production_intent_sha256": control.INTENT,
        "production_argv_sha256": str(control.QUALIFIED / "PRODUCTION_ARGV.json"),
        "qualification_seal_sha256": str(control.QUALIFIED / "QUALIFICATION_SEAL.sha256"),
    }
    monkeypatch.setattr(control, "GO_FIELDS", {**control.GO_FIELDS, **{key: pins[name] for key, name in bound_inputs.items()}})
    for path, data in contents.items():
        destination = root / path
        destination.parent.mkdir(exist_ok=True, parents=True)
        destination.write_bytes(data)
    go = root / control.GO
    pin = directory / "authority.sha256"
    attestation = directory / "EXECUTOR_ATTESTATION.json"
    executor = root / "executor"
    proof = directory / "witness"
    executor.write_bytes(b"synthetic executable")
    proof.write_bytes(b"synthetic verification")
    monkeypatch.setattr(control, "executor_files", lambda _: ["executor"])
    manifest = f"{control.sha(executor.read_bytes())}  executor\n".encode()
    verification = f"{control.sha(proof.read_bytes())}  witness\n".encode()
    (directory / "EXECUTOR.sha256").write_bytes(manifest)
    (directory / "FAKE_VERIFICATION.sha256").write_bytes(verification)
    decision = {**control.GO_FIELDS, "signed_at_utc": "2026-12-05T21:35Z"}
    if target == "GO" and change in ("unsigned", "foreign"):
        decision["state" if change == "unsigned" else "design_id"] = "FOREIGN"
    go.write_bytes(control.canonical(decision))
    digest = control.sha(go.read_bytes())
    report = control.attestation(digest, control.sha(manifest), control.sha(verification))
    if target == "attestation" and change in ("unsigned", "foreign"):
        report["verdict" if change == "unsigned" else "go_sha256"] = "FOREIGN"
    attestation.write_bytes(control.canonical(report))
    pin.write_text(f"{digest}  {control.GO}\n{control.sha(attestation.read_bytes())}  "
                   f"{control.PRIVATE}/EXECUTOR_ATTESTATION.json\n")
    for file in directory.iterdir():
        file.chmod(0o600)
    files = {"GO": go, "pin": pin, "attestation": attestation, "executor": executor, "proof": proof}
    if change == "missing":
        files[target].unlink()
    elif change == "modified":
        files[target].write_bytes(files[target].read_bytes() + b"\n")
    elif target == "pin":
        pin.write_text(pin.read_text().replace(control.GO, "foreign-go.json"))
    if target == "executor":
        executor.write_bytes(b"synthetic executable")
        intent, authority = control.authorize(root, control.ARGV)
        assert intent["qp"]["backend_id"] == control.BACKEND and authority["go_sha256"] == digest, authority
        executor.write_bytes(b"changed")
    with pytest.raises((OSError, ValueError)):
        control.authorize(root, control.ARGV)


@pytest.fixture
def panel_witness(tmp_path):
    fixture = tmp_path / "panel-witness"
    fixture.mkdir()
    ops.legacy._write_source(fixture)
    _, _, observed = ops.legacy._source(fixture)
    with (fixture / "ret_wide.npy").open("rb") as stream:
        header = stream.read(128)
    expected = {"physical_spans": [list(span) for span in ops.native._SPAN_ROLES],
                "role_sha256": observed["roles"], "pread_calls": observed["calls"], "bytes_read": observed["bytes"],
                "calendar_prefix_sha256": observed["calendar_sha256"], "header_sha256": control.sha(header),
                "protocol": reader.PROTOCOL, "assets_order_sha256": control.sha((fixture / "assets.json").read_bytes()),
                "splits_sha256": control.sha((fixture / "splits.yaml").read_bytes())}
    return fixture, expected


def test_dual_fences_and_positioned_syscalls(tmp_path, monkeypatch, intent, panel_witness):
    config = ops.yaml.safe_load(control.pinned(ROOT / control.CONFIG, control.FIXED[control.CONFIG]))
    source = config["source"]
    snapshot = tmp_path / "attested" / "proof" / "source.json"
    snapshot.parent.mkdir(parents=True)
    source.update(attestation=str(snapshot.relative_to(tmp_path)))
    geometry = [list(span) for span in ops.native._SPAN_ROLES]
    evidence = {"scope": "HASH_ONLY_PRE2020", "physical_spans": geometry, "bytes_read": source["value_bytes"],
                **{name: source[name] for name in ops.SOURCE_MEASURES if name not in ("physical_spans", "bytes_read")}}
    control.write(snapshot, evidence)
    source["attestation_sha256"] = control.sha(snapshot.read_bytes())
    seal = snapshot.parents[1] / "SPAN_ATTESTATION_SEAL.sha256"
    seal.write_text(f"{source['attestation_sha256']}  {snapshot}\n")
    intent["source"] = {"physical_spans": geometry, "sealed_attestation_sha256": control.sha(seal.read_bytes())}
    l1 = tmp_path / "l1.csv"
    l1.write_bytes(b"synthetic date-only witness\n")
    config["l1"].update(source=l1.name, sha256=control.sha(l1.read_bytes()))
    config_path = tmp_path / control.CONFIG
    config_path.parent.mkdir()
    config_path.write_text(ops.yaml.safe_dump(config))
    design = tmp_path / control.QUALIFIED / "NATIVE_DESIGN_DESCRIPTOR.json"
    design.parent.mkdir(parents=True)
    control.write(design, {"source": intent["source"]})
    monkeypatch.setitem(control.FIXED, control.CONFIG, control.sha(config_path.read_bytes()))
    monkeypatch.setattr(control, "DESIGN", control.sha(design.read_bytes()))
    native_witness = ops.verify_signed_inputs(tmp_path, intent)
    assert native_witness["role_sha256"]["REFERENCE_SPAN"].startswith("cc02b914"), native_witness.keys()
    snapshot.write_bytes(snapshot.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="changed pinned input"):
        ops.verify_signed_inputs(tmp_path, intent)
    fixture, expected = panel_witness
    source, blocks = reader.read_source(fixture, expected, require_readonly=False)
    assert (source["pread_calls"], source["bytes_read"], len(source["role_sha256"])) == (717, 4667192, 10), source.keys()
    dates = np.frombuffer(blocks["dates.bin"], dtype="<i8").copy()
    assert dates[-1] == reader.DAY_CUT - 1, dates[-1]
    with pytest.raises(ValueError, match="independent row fence"):
        reader.check_span((4090, 5032), dates.tolist() + [reader.DAY_CUT - 1])
    with pytest.raises(ValueError, match="unapproved physical span"):
        reader.check_span((1822, 2571), dates)
    dates[-1] = reader.DAY_CUT
    with pytest.raises(ValueError, match="independent date fence"):
        reader.check_span((4090, 5031), dates)
    values, trace = reader.bounded_pread(17, reader.SPANS)
    with pytest.raises(ValueError, match="outside the signed positioned reads"):
        values(17, 8, 128)
    assert trace == [], trace


def test_backend_and_mini_r_witness(tmp_path, monkeypatch):
    with monkeypatch.context() as pins:
        def artifact(name, data=b"synthetic backend witness\n"):
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return control.sha(data)

        library_pin = artifact("lib-p1p2/sysbreak/DESCRIPTION")
        tree_pin = artifact("attest/p1p2/p1p2.tree.sha256", f"{library_pin}  sysbreak/DESCRIPTION\n".encode())
        seal_pin = artifact("backend.sha256")
        descriptor = {
            "execution_mode": "NATIVE_REAL_OBSERVATIONAL",
            "backend": {"backend_id": control.BACKEND, "backend_combined_seal_sha256": seal_pin,
                        "backend_components": {"r_environment_lock_sha256": artifact("locks/environment.explicit"),
                                               "tables_sha256": {"csv": artifact("criticals.csv"),
                                                                 "R": artifact("inputs/criticals.R")},
                                               "combined_tree_sha256": tree_pin}},
            "environment": {"env_seal_sha256": artifact("attest/ENV_SEAL.sha256")},
            "rscript_sha256": artifact("env/bin/Rscript"), "r_adapter_sha256": artifact("adapter.R"),
        }
        design = str(control.QUALIFIED / "NATIVE_DESIGN_DESCRIPTOR.json")
        pins.setattr(control, "DESIGN", artifact(design, control.canonical(descriptor)))
        pins.setattr(ops, "R_HOME", tmp_path)
        pins.setattr(ops, "R_SCRIPT", tmp_path / "env/bin/Rscript")
        pins.setattr(ops, "LIBRARY", tmp_path / "lib-p1p2")
        pins.setattr(ops, "ADAPTER", tmp_path / "adapter.R")
        pins.setattr(ops, "BACKEND_SEAL", tmp_path / "backend.sha256")
        pins.setattr(ops.legacy, "CRITICALS", tmp_path / "criticals.csv")
        verified = ops.backend_descriptor(tmp_path)
        ops.verify_backend(verified, full=False)
        with pytest.raises(ValueError, match="foreign production backend"):
            ops.verify_backend({**verified, "execution_mode": "SYNTHETIC_QUALIFICATION"}, full=False)
        (tmp_path / "criticals.csv").write_bytes(b"foreign criticals\n")
        with pytest.raises(ValueError, match="changed pinned input"):
            ops.verify_backend(verified, full=False)
    monkeypatch.setattr(ops, "ADAPTER", ROOT / "experiments/native_reference_qp.R")
    frame = tmp_path / "mini-frame.bin"
    frame.write_bytes(ops.qp._QP_HEADER + np.zeros((3, 20), dtype="<f8").tobytes())
    out = tmp_path / "r"
    out.mkdir()
    command = ops.r_command(out, frame, "T15")
    assert command[-6:] == [str(ops.R_SCRIPT), "--vanilla", "/inputs/native_reference_qp.R", "fit-p1p2", "T15", ".05"], command
    result = subprocess.run(command, env=control.DETERMINISTIC_ENV, check=False, timeout=5)
    assert result.returncode != 0 and b"QP_MC_CRITICALS_UNSUPPORTED_TUPLE" in (out / "r.stderr").read_bytes(), result
    assert (out / "raw.json").read_bytes() == b"", "R emitted a catalogue for a truncated frame"


def test_calibration_maxima_preserve_historical_float64_arithmetic():
    rng = np.random.default_rng(np.random.SeedSequence(32))
    windows = rng.normal(size=(5, 250, 20))
    windows[0] = 0.0
    for policy in ops.legacy.POLICIES:
        historical = ops.native.score_paths(windows, policy, ops.native._SCAN_PRIOR, (250,) * len(windows))
        expected = [float(path.max()).hex() for path in historical.scores]
        observed = [value.hex() for value in ops.calibration_maxima(windows, policy)]
        assert observed == expected, (policy, observed, expected)


def test_disk_bounded_scoped_output(tmp_path, private_umask):
    out = tmp_path / "out"
    out.mkdir(mode=0o700)
    command = ["/usr/bin/unshare", "--user", "--map-root-user", "--mount", "--propagation", "private",
               str(PYTHON), "-IB", str(ROOT / "tools/ops/run_stream32_native_production.py"),
               "--private-output", str(out), str(tmp_path / "scratch"),
               "/usr/bin/bash", "-ec", 'test "$(stat -f -c %T "$1")" = tmpfs && printf scoped > "$1/result"',
               "witness", str(out)]
    subprocess.run(command, env=control.DETERMINISTIC_ENV, check=True, timeout=5)
    assert (out / "result").read_bytes() == b"scoped", out
    assert not list((tmp_path / "scratch").iterdir()), tmp_path


def qp_wire(value):
    if isinstance(value, dict):
        return {key: qp_wire(item) for key, item in value.items()}
    if isinstance(value, list):
        return [qp_wire(item) for item in value]
    return value.hex() if isinstance(value, float) else value


def test_scoped_chain_resumes_and_publishes(tmp_path, monkeypatch, intent, panel_witness, private_umask):
    (tmp_path / control.PRIVATE).mkdir(mode=0o700, parents=True)
    fixture, expected = panel_witness
    dates = np.load(fixture / "dates.npy", allow_pickle=False, mmap_mode="r")
    fixture_l1 = tmp_path / "fixture-l1.csv"
    fixture_l1.write_text("onset_index,onset_date,end_old_date,as_of\n" + "".join(
        f"{index},{dates[index]},{dates[index - 1]},INHERITED_HISTORY_THROUGH_2025\n" for index in (4710, 4775)))
    criticals = tmp_path / "criticals.csv"
    rows = (f"{trim},{test},{index},1.0\n" for trim in ("T15", "T10")
            for test, count in (("cvlr", 5), ("cvwd", 1), ("supseq", 4), ("weights", 5))
            for index in range(1, count + 1))
    criticals.write_text("trim,test,index,critical\n" + "".join(rows), encoding="ascii")
    criticals_pin = control.sha(criticals.read_bytes())
    descriptor = tmp_path / "NATIVE_DESIGN_DESCRIPTOR.json"
    control.write(descriptor, {"scope": "synthetic production chain"})
    intent_path = tmp_path / "intent.json"
    control.write(intent_path, intent)
    monkeypatch.setattr(ops, "ROOT", ROOT)
    monkeypatch.setattr(control, "PYTHON", PYTHON)
    monkeypatch.setattr(control, "QUALIFIED", tmp_path)
    monkeypatch.setattr(control, "INTENT", intent_path)
    monkeypatch.setattr(ops.legacy, "CRITICALS", criticals)
    worker = (
        "import runpy, sys; from pathlib import Path; "
        "script, pin = sys.argv[1:3]; sys.argv = [script, *sys.argv[3:]]; "
        "sys.path.insert(0, str(Path(script).parents[2])); "
        "from experiments import native_reference_qp as qp; "
        "qp._QP_MC_CRITICALS_SHA256 = pin; runpy.run_path(script, run_name='__main__')"
    )
    calls = []

    def launch(stage, _unit, out, staging, parents):
        started = time.monotonic()
        calls.append(stage)
        if stage.startswith("QP_"):
            trim = stage.split("_")[1]
            fit = "FIT_CAL_AUDIT" if stage.endswith("_AUDIT") else "FIT_CAL_AND_PROJECTIONS"
            raw, _, _ = qp_fixture(trim)
            raw.update(backend="P1P2", version="1.1.0.9003", critical_set="MC")
            raw_bytes = control.canonical(qp_wire(raw))
            (out / "raw.json").write_bytes(raw_bytes)
            control.write(out / "wire.json", {"backend_id": control.BACKEND, "trim": trim,
                                              "frame_sha256": control.sha((staging / fit / "frame.bin").read_bytes()),
                                              "raw_sha256": control.sha(raw_bytes)})
        elif stage == "ADMISSION_ENV":
            control.write(out / "control.json", {"stage": stage})
        else:
            command = ops.launch_stage(stage, out, staging, parents, intent, fixture=(fixture, expected, fixture_l1))
            if stage == ops.L0:
                assert not any(str(ops.REFERENCE) in item or "/l1.csv" in item for item in command[:-1]), command
            if stage == "PRE_EVAL":
                assert command.count("--bind") == 1 and str(out) in command, command
                assert not any("/native-source/ret_wide.npy" == item for item in command), command
            if "--worker" in command:
                worker_script = command.index("--worker") - 1
                command[worker_script:worker_script] = ["-c", worker]
                command.insert(worker_script + 3, criticals_pin)
            runtime = min(control.stage_layout(intent)[stage]) - 3
            if stage in control.SHORT_AUDITS:
                marker = tmp_path / f"{stage}.ready"
                marker.touch(mode=0o600, exist_ok=False)
                offset = command.index("--remount-ro")
                command[offset:offset] = ["--bind", str(marker), str(control.READY_MOUNT)]
                with subprocess.Popen(command, env=control.DETERMINISTIC_ENV) as child:
                    deadline = time.monotonic() + 2.0
                    while not marker.stat().st_size and child.poll() is None and time.monotonic() < deadline:
                        time.sleep(.005)
                    assert marker.read_bytes() == b"READY\n", stage
                    assert child.wait(timeout=runtime) == 0, stage
            else:
                subprocess.run(command, check=True, env=control.DETERMINISTIC_ENV, timeout=runtime)
        print(f"{stage} synthetic worker wall_s={time.monotonic() - started:.3f}", flush=True)
        return {"cpu_s": 0.0, "wall_s": 0.0, "drained": True, "exit": 0, "memory_peak": 1}

    identity = {"go_sha256": "a" * 64, "executor_sha256": "b" * 64, "attestation_sha256": "c" * 64}
    for boundary in ("REFERENCE_SEAL", "FINAL_AUDIT"):
        result = control.controller(tmp_path, intent, identity, launch, pause=boundary)
        assert result == 76 and not (tmp_path / intent["paths"]["publication"]).exists(), (result, calls)
    assert control.controller(tmp_path, intent, identity, launch) == 0, calls
    first = calls.copy()
    assert control.controller(tmp_path, intent, identity, launch) == 0 and first == calls, calls
    assert len(calls) == len(set(calls)) == 18, calls
    assert calls.index("PRE_EVAL") < calls.index(ops.L0) < calls.index(ops.ASSOCIATIONS) < calls.index(ops.FINAL), calls
    product = tmp_path / intent["paths"]["publication"]
    verdict = control.document((product / "final_audit.json").read_bytes())
    assert verdict["verdict"] == "PASS", verdict.keys()
    audited = product / "reference_thresholds.csv"
    audited.write_bytes(audited.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="checkpoint"):
        control.controller(tmp_path, intent, identity, launch)
