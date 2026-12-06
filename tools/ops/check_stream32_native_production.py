import argparse
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.ops import run_stream32_native_production as control


HISTORICAL = control.ROOT / "logs/stream-32-native/vi2-qualification-20261205"
ROOT = control.ROOT / control.PRIVATE
LINE = "LB1-PROD-IMPL"
CAPS = {"fake": (103, 124), "b12": (60, 75)}


def phase_command(phase, scratch, out):
    if phase == "fake":
        return [str(control.PYTHON), "-B", "-m", "pytest", "-q", "-s", "-x", "-p", "no:cacheprovider",
                "--basetemp", str(scratch / "pytest"), "tests/test_stream32_native_production.py"]
    out.mkdir(mode=0o700)
    command = out / "command.json"
    control.write(command, {"argv": ["/usr/bin/bash", str(HISTORICAL / "admission-b12.sh")]})
    return ["/usr/bin/unshare", "--user", "--map-root-user", "--mount", "--propagation", "private",
            str(control.PYTHON), "-IB", str(HISTORICAL / "admission.py"), "sandbox", "b12-sandbox-retry",
            str(scratch), str(out), str(command)]


def check_phase(phase):
    directory = ROOT / "verification"
    directory.mkdir(mode=0o700, exist_ok=True)
    control.private_directory(directory)
    journal = directory / "ledger.jsonl"
    unit = control.unit_name()
    token = {"line": LINE, "phase": phase, "service": unit}
    prefix = "s32n-b12-prod-impl-" if phase == "b12" else "s32n-prod-impl-"
    with control.locked(), tempfile.TemporaryDirectory(prefix=prefix) as work:
        prior = sorted(directory.glob(f"{phase}-attempt-*"))
        admission = directory / f"{phase}-attempt-{len(prior) + 1}"
        used = [control.document(control.read(path / "unit/usage.json", private=True)) for path in prior]
        control.check(all(record["drained"] for record in used)
                      and not any((path / "terminal.json").exists() for path in prior), "phase already passed or incomplete")
        caps = tuple(limit - math.ceil(sum(record[metric] for record in used))
                     for limit, metric in zip(CAPS[phase], ("cpu_s", "wall_s"), strict=True))
        control.check(min(caps) > 3, "verification reservation exhausted")
        admission.mkdir(mode=0o700)
        scratch = Path(work)
        command = phase_command(phase, scratch, admission / "artefacts")
        control.check(control.tree_bytes(ROOT) + (1 << 30) <= control.DISK, "verification disk cap")
        control.append(journal, {**token, "event": "ADMITTED", "cpu_s": caps[0], "wall_s": caps[1]})
        try:
            usage = control.bounded(unit, admission / "unit", command, caps)
            scratch_bytes = int(subprocess.check_output(["/usr/bin/du", "-sb", str(scratch)]).split()[0])
            private_bytes = control.tree_bytes(ROOT) + scratch_bytes
            control.check(private_bytes <= control.DISK, "verification disk cap")
        except (OSError, ValueError, KeyError) as error:
            control.append(journal, {**token, "event": "TERMINAL", "verdict": "FAIL", "reason": str(error)})
            raise
        outcome = {**token, "event": "TERMINAL", "verdict": "PASS", "usage": usage,
                   "private_bytes": private_bytes}
        control.append(journal, outcome)
        control.write(admission / "terminal.json", outcome)
        if phase == "fake":
            shutil.copyfile(admission / "unit/worker.log", admission / "pytest.log")
    print(control.canonical(outcome).decode().strip())


def seal():
    verification = ROOT / "verification"
    for phase in CAPS:
        receipts = sorted(verification.glob(f"{phase}-attempt-*/terminal.json"))
        control.check(len(receipts) == 1, f"expected one PASS for {phase}")
        report = control.document(control.read(receipts[0], private=True))
        control.check(report["phase"] == phase and report["verdict"] == "PASS", f"missing PASS: {phase}")
    files = sorted(path for path in verification.rglob("*") if path.is_file() and path.stat().st_size)
    dependencies = [(name, control.executor_digest(control.ROOT, name)) for name in control.executor_files(control.ROOT)]
    with (ROOT / "FAKE_VERIFICATION.sha256").open("xb") as manifest:
        for path in files:
            digest = control.sha(control.read(path, private=True, limit=100 << 20))
            manifest.write(f"{digest}  {path.relative_to(ROOT)}\n".encode())
    with (ROOT / "EXECUTOR.sha256").open("xb") as manifest:
        for name, digest in dependencies:
            manifest.write(f"{digest}  {name}\n".encode())
    attestation = control.attestation(
        "REPLACE_WITH_SIGNED_GO_SHA256", control.sha((ROOT / "EXECUTOR.sha256").read_bytes()),
        control.sha((ROOT / "FAKE_VERIFICATION.sha256").read_bytes()))
    control.write(ROOT / "EXECUTOR_ATTESTATION.template.json", attestation)


def main():
    """Run the bounded synthetic and B-12 admissions, or seal their evidence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=(*CAPS, "seal"))
    phase = parser.parse_args().phase
    os.umask(0o077)
    ROOT.mkdir(mode=0o700, exist_ok=True)
    control.private_directory(ROOT)
    if phase == "seal":
        seal()
    else:
        check_phase(phase)


if __name__ == "__main__":
    main()
