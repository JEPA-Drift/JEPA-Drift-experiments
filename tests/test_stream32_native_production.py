import shutil
import subprocess
import time

import numpy as np
import pytest

from tools.ops import qualify_stream32_native_vi2 as sealed
from tools.ops import run_stream32_native_production as control
from tools.ops import stream32_native_production_ops as ops
from tools.ops import stream32_native_production_source as reader


FIXTURE = control.ROOT / "logs/stream-32-native/vi2-fixture-20261205"
INTENT = control.ROOT / control.INTENT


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
def test_authority_fails_closed(tmp_path, monkeypatch, target, change):
    root = tmp_path
    directory = root / control.PRIVATE
    directory.mkdir(parents=True, mode=0o700)
    for path in control.FIXED:
        destination = root / path
        destination.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(control.ROOT / path, destination)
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


def fixture_expected():
    fixture_manifest = control.pinned(FIXTURE / "FIXTURE.sha256", sealed.FIXTURE_PIN)
    for name, digest in control.manifest_rows(fixture_manifest).items():
        control.pinned(FIXTURE / name, digest, limit=16 << 20)
    original = control.document(control.pinned(sealed.PREPARATION, sealed.PREPARATION_PIN))["source"]
    config = ops.yaml.safe_load(control.pinned(control.ROOT / control.CONFIG, control.FIXED[control.CONFIG]))["source"]
    return {"physical_spans": [list(span) for span in ops.native._SPAN_ROLES],
            "role_sha256": original["roles"], "pread_calls": original["calls"], "bytes_read": original["bytes"],
            "calendar_prefix_sha256": original["calendar_sha256"], "header_sha256": config["header_sha256"],
            "protocol": config["protocol"], "assets_order_sha256": control.sha((FIXTURE / "assets.json").read_bytes()),
            "splits_sha256": control.sha((FIXTURE / "splits.yaml").read_bytes())}


def test_dual_fences_and_positioned_syscalls():
    expected = fixture_expected()
    native_witness = ops.verify_signed_inputs(control.ROOT, control.document(INTENT.read_bytes()))
    assert native_witness["role_sha256"]["REFERENCE_SPAN"].startswith("cc02b914"), native_witness.keys()
    source, blocks = reader.read_source(FIXTURE, expected, require_readonly=False)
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


def test_backend_and_mini_r_witness(tmp_path):
    descriptor = ops.backend_descriptor()
    ops.verify_backend(descriptor, full=False)
    with pytest.raises(ValueError, match="foreign production backend"):
        ops.verify_backend({**descriptor, "execution_mode": "SYNTHETIC_QUALIFICATION"}, full=False)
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


def test_disk_bounded_scoped_output(tmp_path):
    out = tmp_path / "out"
    out.mkdir(mode=0o700)
    command = ["/usr/bin/unshare", "--user", "--map-root-user", "--mount", "--propagation", "private",
               str(control.PYTHON), "-IB", str(control.ROOT / "tools/ops/run_stream32_native_production.py"),
               "--private-output", str(out), str(tmp_path / "scratch"),
               "/usr/bin/bash", "-ec", 'test "$(stat -f -c %T "$1")" = tmpfs && printf scoped > "$1/result"',
               "witness", str(out)]
    subprocess.run(command, env=control.DETERMINISTIC_ENV, check=True, timeout=5)
    assert (out / "result").read_bytes() == b"scoped", out
    assert not list((tmp_path / "scratch").iterdir()), tmp_path


def test_scoped_chain_resumes_and_publishes(tmp_path):
    intent = control.document(INTENT.read_bytes())
    (tmp_path / control.PRIVATE).mkdir(mode=0o700, parents=True)
    expected = fixture_expected()
    dates = np.load(FIXTURE / "dates.npy", allow_pickle=False, mmap_mode="r")
    fixture_l1 = tmp_path / "fixture-l1.csv"
    fixture_l1.write_text("onset_index,onset_date,end_old_date,as_of\n" + "".join(
        f"{index},{dates[index]},{dates[index - 1]},INHERITED_HISTORY_THROUGH_2025\n" for index in (4710, 4775)))
    calls = []

    def launch(stage, _unit, out, staging, parents):
        started = time.monotonic()
        calls.append(stage)
        if stage.startswith("QP_"):
            trim = stage.split("_")[1]
            fit = "FIT_CAL_AUDIT" if stage.endswith("_AUDIT") else "FIT_CAL_AND_PROJECTIONS"
            raw = ops.legacy.PROBE_ROOT / sealed.PROBES[trim] / "qp-raw.json"
            shutil.copyfile(raw, out / "raw.json")
            control.write(out / "wire.json", {"backend_id": control.BACKEND, "trim": trim,
                                              "frame_sha256": control.sha((staging / fit / "frame.bin").read_bytes()),
                                              "raw_sha256": control.sha(raw.read_bytes())})
        elif stage == "ADMISSION_ENV":
            control.write(out / "control.json", {"stage": stage})
        else:
            command = ops.launch_stage(stage, out, staging, parents, intent, fixture=(FIXTURE, expected, fixture_l1))
            if stage == ops.L0:
                assert not any(str(ops.REFERENCE) in item or "/l1.csv" in item for item in command[:-1]), command
            if stage == "PRE_EVAL":
                assert command.count("--bind") == 1 and str(out) in command, command
                assert not any("/native-source/ret_wide.npy" == item for item in command), command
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
