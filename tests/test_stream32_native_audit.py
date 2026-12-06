import fcntl
import hashlib
import json
import math
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest


DESIGN = "1" * 64
BACKEND = "2" * 64
AUDITOR = "3" * 64
PRE_EVAL_PARENTS = {"source_id": "4" * 64, "fit_id_a": "5" * 64, "fit_id_b": "6" * 64,
                    "calibration_id_a": "7" * 64, "calibration_id_b": "8" * 64,
                    "bridge_id": "9" * 64, "reference_catalog_id": "a" * 64}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def fixture_go():
    return {"stage": "FIXTURE_GO", "stream": "32-native", "decision": "GRANTED", "state": "SIGNED",
            "mode": "FIXTURE", "design_id": DESIGN, "backend_id": BACKEND,
            "event_aligned_diagnostic": "OFF"}


def test_native_audit_accepts_exact_fixture_go_bytes():
    from tools.ops import audit_stream32_native as audit

    go = fixture_go()
    payload = canonical(go)
    assert audit.verify_go(payload, sha(payload), design_id=DESIGN, backend_id=BACKEND, mode="FIXTURE") == go


@pytest.mark.parametrize("problem", ("digest", "short_digest", "stage", "design", "backend", "state", "duplicate", "mode"))
def test_native_audit_refuses_foreign_go_and_duplicate_keys(problem):
    from tools.ops import audit_stream32_native as audit

    go = fixture_go()
    if problem in {"stage", "design", "backend", "state", "mode"}:
        field, value = {"stage": ("stage", "TECHNICAL_GO"), "design": ("design_id", "0" * 64),
                        "backend": ("backend_id", "0" * 64), "state": ("state", "DRAFT"),
                        "mode": ("mode", "PRODUCTION")}[problem]
        go[field] = value
    payload = canonical(go)
    if problem == "duplicate":
        payload = payload[:-1] + b',"stream":"32-native"}'
    pin = sha(payload)
    pin = {"digest": "0" * 64, "short_digest": pin[:-1]}.get(problem, pin)
    with pytest.raises(ValueError, match="AUTHORITY_REFUSED"):
        audit.verify_go(payload, pin, design_id=DESIGN, backend_id=BACKEND, mode="FIXTURE")


@pytest.mark.parametrize("field", ("go_sha256", "reference_catalog_id", "pre_eval_id", "realization_id", "manifest_sha256"))
def test_native_audit_rejects_identity_cycle_even_when_nested(field):
    from tools.ops import audit_stream32_native as audit

    descriptor = {"mode": "FIXTURE", "backend_id": BACKEND, "options": {"event_aligned_diagnostic": "OFF"}}
    assert audit.design_identity(descriptor) == sha(canonical(descriptor))
    descriptor["options"][field] = DESIGN
    with pytest.raises(ValueError, match="IDENTITY_CYCLE"):
        audit.design_identity(descriptor)


@pytest.mark.parametrize("problem", (None, "pin", "go", "design", "auditor", "verdict", "cycle"))
def test_native_audit_pre_eval_seal_pins_bytes_and_recomputes_ordered_lineage(problem):
    from tools.ops import audit_stream32_native as audit

    go_sha = sha(canonical(fixture_go()))
    body = {"mode": "FIXTURE", "auditor_sha256": AUDITOR}
    lineage = {"stage": "PRE_EVAL", "design_id": DESIGN, "parents": dict(PRE_EVAL_PARENTS), "body": body}
    identity = sha(canonical(lineage))
    seal = {**lineage, "pre_eval_id": identity, "verdict": "PASS", "go_sha256": go_sha}
    if problem in {"go", "design", "verdict"}:
        field, value = {"go": ("go_sha256", DESIGN), "design": ("design_id", BACKEND),
                        "verdict": ("verdict", "FAIL")}[problem]
        seal[field] = value
    if problem == "auditor":
        body["auditor_sha256"] = BACKEND
    if problem == "cycle":
        lineage["parents"]["pre_eval_id"] = identity
    payload = canonical(seal)
    pin = "0" * 64 if problem == "pin" else sha(payload)
    arguments = {"design_id": DESIGN, "go_sha256": go_sha, "auditor_sha256": AUDITOR, "mode": "FIXTURE"}
    if problem is None:
        assert audit.verify_pre_eval_seal(payload, pin, **arguments) == identity
    else:
        with pytest.raises(ValueError, match="SEAL_REFUSED|IDENTITY_CYCLE"):
            audit.verify_pre_eval_seal(payload, pin, **arguments)


def test_native_audit_rank_recomputes_bit_exact_threshold_and_counts():
    from tools.ops import audit_stream32_native as audit

    maxima = list(reversed(range(39)))
    expected = {"n": 39, "r": 1, "b": (37.0).hex(), "h": math.nextafter(37.0, math.inf).hex(),
                "exceedances": 1, "ties": 1, "distinct": 39}
    assert audit.audit_rank(maxima, expected) == expected
    with pytest.raises(ValueError, match="CAL_MISMATCH"):
        audit.audit_rank(maxima, {**expected, "h": expected["b"], "exceedances": 2})


@pytest.mark.parametrize("policy", ("FULL_K", "ONLINE_INFO_MIX_W128", "ONLINE_PREFIX_MIX_W128"))
def test_native_audit_score_replays_masks_and_detects_one_ulp(policy):
    from experiments import pca_info_online_native as producer
    from tools.ops import audit_stream32_native as audit

    rng = np.random.default_rng(np.random.SeedSequence((32, 5, 0)))
    frame = rng.normal(size=(130, 20)).astype("<f8")
    produced = producer.score_paths(frame[None], policy, 0.0034068772765664954, (130,))
    mask, scores = produced.masks[0], produced.scores[0]
    np.testing.assert_array_equal(audit.audit_score(frame, policy, mask, scores), scores)
    tampered = scores.copy()
    tampered[-1] = np.nextafter(tampered[-1], np.inf)
    with pytest.raises(ValueError, match="SCORE_MISMATCH"):
        audit.audit_score(frame, policy, mask, tampered)


def test_native_audit_inclusive_hit_and_index_to_date_identity():
    from tools.ops import audit_stream32_native as audit

    dates = ("2019-12-27", "2019-12-30", "2019-12-31")
    claim = {"first_hit": 1, "alarm_index": 1, "alarm_date": dates[1], "as_of": dates[2], "max_score": 2.0}
    assert audit.audit_hit((1.0, 2.0), 1.0, dates, 1, 3, claim) == claim
    with pytest.raises(ValueError, match="HIT_MISMATCH"):
        audit.audit_hit((1.0, 2.0), 1.0, dates, 1, 3, {**claim, "alarm_date": dates[0]})
    with pytest.raises(ValueError, match="SOURCE_MISMATCH"):
        audit.audit_hit((1.0, 2.0), 1.0, (*dates[:2], "2020-01-02"), 1, 3, claim)


def test_native_audit_source_counters_are_ordered_and_bounded():
    from tools.ops import audit_stream32_native as audit

    spans = ((1, 3), (4, 6))
    extents = ((136, 16), (200, 16), (160, 16), (224, 16))
    claim = {"pread_calls": 4, "bytes": 64, "extents": [list(extent) for extent in extents]}
    assert audit.audit_source_reads((8, 2), 128, 6, spans, claim) == claim
    for tampered in ({**claim, "bytes": 72}, {**claim, "extents": list(reversed(claim["extents"]))},
                     {**claim, "extents": [*claim["extents"][:-1], [224, 24]]}):
        with pytest.raises(ValueError, match="COUNTER_MISMATCH"):
            audit.audit_source_reads((8, 2), 128, 6, spans, tampered)


def test_native_audit_backend_runs_a_fresh_pinned_child(tmp_path):
    from tools.ops import audit_stream32_native as audit

    child = tmp_path / "fixture_backend.py"
    child.write_bytes(b"import sys\nassert sys.stdin.buffer.read() == b'fixture'\nsys.stdout.buffer.write(b'catalogue')\n")
    pin = sha(child.read_bytes())
    assert audit.replay_backend((sys.executable, "-I", str(child)), child, pin, b"fixture", b"catalogue") == b"catalogue"
    with pytest.raises(ValueError, match="BACKEND_REPLAY_MISMATCH"):
        audit.replay_backend((sys.executable, "-I", str(child)), child, pin, b"fixture", b"other")
    child.write_bytes(b"raise SystemExit(123)\n")
    with pytest.raises(ValueError, match="BACKEND_PIN_MISMATCH"):
        audit.replay_backend((sys.executable, "-I", str(child)), child, pin, b"fixture", b"catalogue")


@pytest.mark.parametrize("problem", (None, "bytes", "order", "extra", "own_manifest", "final_cycle"))
def test_native_audit_export_checks_actual_ordered_bytes_and_uncycled_manifest(tmp_path, problem):
    from tools.ops import audit_stream32_native as audit

    expected = {"rows.csv": b"event,lag\n0,2\n1,0\n"}
    path = tmp_path / "rows.csv"
    actual = {"bytes": b"", "order": b"event,lag\n1,0\n0,2\n"}.get(problem, expected[path.name])
    path.write_bytes(actual)
    files = {path.name: {"bytes": len(actual), "sha256": sha(actual)}}
    realized = "e" * 64
    manifest = {"design_id": DESIGN, "realization_id": realized, "files": files}
    if problem == "extra":
        (tmp_path / "reference_onset_assisted.csv").write_bytes(b"event,lag\n")
    if problem in {"own_manifest", "final_cycle"}:
        files["manifest.json" if problem == "own_manifest" else "FINAL.json"] = files[path.name]
    payload = canonical(manifest) + b"\n"
    if problem is None:
        assert audit.verify_exports(tmp_path, expected, payload, design_id=DESIGN, realization_id=realized) == sha(payload)
    else:
        with pytest.raises(ValueError, match="EXPORT_MISMATCH|EVIDENCE_SET|IDENTITY_CYCLE"):
            audit.verify_exports(tmp_path, expected, payload, design_id=DESIGN, realization_id=realized)


def write_record(path, value):
    data = canonical(value) + b"\n"
    path.write_bytes(data)
    return sha(data)


def fixture_rank(value):
    return {"b": value.hex(), "h": math.nextafter(value, math.inf).hex(), "n": 19, "r": 0,
            "exceedances": 0, "ties": 19, "distinct": 1}


@pytest.fixture
def isolated_fixture(tmp_path):
    root = tmp_path / "bundle"
    root.mkdir()
    backend = (
        b"import json,sys\n"
        b"data=json.load(sys.stdin)\n"
        b"if set(data)!={'start','stop','scores','trim_id'}: raise SystemExit(4)\n"
        b"if len(data['scores'])!=20 or any(len(row)!=20 for row in data['scores']): raise SystemExit(5)\n"
        b"trim=data['trim_id']\n"
        b"print(json.dumps({'breaks':[10 if trim=='T15' else 11],'n':20,'trim_id':trim},"
        b"sort_keys=True,separators=(',',':')))\n"
    )
    (root / "backend.py").write_bytes(backend)
    fixture = {"dates": [(date(2019, 1, 1) + timedelta(days=day)).isoformat() for day in range(20)],
               "source": {"shape": [24, 2], "header_bytes": 128, "row_cut": 20, "spans": [[0, 10], [10, 20]]},
               "calibration": {"A": [-1.0] * 19, "B": [-2.0] * 19},
               "projected": {"A": [[0.0] * 20 for _ in range(20)], "B": [[0.0] * 20 for _ in range(20)]}}
    fixture_sha = write_record(root / "fixture.json", fixture)
    entrypoint = Path(__file__).resolve().parents[1] / "tools/ops/audit_stream32_native.py"
    design = {"mode": "FIXTURE", "fixture_sha256": fixture_sha, "auditor_sha256": sha(entrypoint.read_bytes()),
              "backend_id": sha(backend), "options": {"event_aligned_diagnostic": "OFF"}}
    write_record(root / "design.json", design)
    design_id = sha(canonical(design))
    go = {**fixture_go(), "design_id": design_id, "backend_id": design["backend_id"]}
    go_path = tmp_path / "fixture-go.json"
    go_sha = write_record(go_path, go)
    stages = {"source_reads": {"pread_calls": 4, "bytes": 320,
                              "extents": [[128, 80], [320, 80], [208, 80], [400, 80]]},
              "calibration": {"A": fixture_rank(-1.0), "B": fixture_rank(-2.0)},
              "bridge_status": "BRIDGE_UNAVAILABLE",
              "catalogues": {"T15": {"breaks": [10], "n": 20, "trim_id": "T15"},
                             "T10": {"breaks": [11], "n": 20, "trim_id": "T10"}}}
    write_record(root / "pre-eval.json", stages)
    command = [sys.executable, "-I", str(entrypoint)]
    authority = ["--bundle", str(root), "--go", str(go_path), "--go-sha256", go_sha]
    return root, design_id, fixture, stages, command, authority


def invoke_audit(command, stage, authority, report, *options):
    return subprocess.run([*command, stage, *authority, "--report", str(report), *options],
                          capture_output=True, check=False, timeout=10)


def test_native_audit_pre_eval_refuses_replay_artifacts_and_counter_falsification(isolated_fixture, tmp_path):
    root, _, _, stages, command, authority = isolated_fixture
    report = tmp_path / "pre-eval-seal.json"
    (root / "final.json").write_bytes(b"{}\n")
    refused = invoke_audit(command, "pre-eval", authority, report)
    assert (refused.returncode, refused.stderr, report.exists()) == (2, b"EVIDENCE_SET: bundle inventory differs\n", False)
    (root / "final.json").unlink()
    stages["source_reads"]["pread_calls"] += 1
    write_record(root / "pre-eval.json", stages)
    refused = invoke_audit(command, "pre-eval", authority, report)
    assert refused.returncode == 2 and b"COUNTER_MISMATCH" in refused.stderr and not report.exists(), refused


def test_native_audit_isolated_pre_eval_to_final_with_foreign_seal_and_tampered_association(isolated_fixture, tmp_path):
    from experiments import pca_info_online_native as producer

    root, design_id, fixture, _, command, authority = isolated_fixture
    seal_path = tmp_path / "pre-eval-seal.json"
    result = invoke_audit(command, "pre-eval", authority, seal_path)
    assert result.returncode == 0 and seal_path.is_file(), result
    seal_sha = sha(seal_path.read_bytes())
    seal = json.loads(seal_path.read_bytes())
    assert seal["stage"] == "PRE_EVAL" and seal["verdict"] == "PASS"
    frame = np.array(fixture["projected"]["B"], dtype="<f8")
    prior = 0.0034068772765664954
    frame_sha = sha(canonical({"dtype": "<f8", "order": "C", "shape": [20, 20]}) + b"\x00" + frame.tobytes())
    frame_id = sha(canonical({"fit_id": seal["parents"]["fit_id_b"], "kind": "B", "span": [0, 20], "array_sha256": frame_sha}))
    score_id = sha(canonical([frame_id, "FULL_K", 0, 20, "cold", prior, frame_sha]))
    scores = producer.score_paths(frame[None], "FULL_K", prior, (20,))
    paths = [{"start": 0, "stop": 20, "policy": "FULL_K", "score_id": score_id,
              "mask": scores.masks[0].tolist(), "scores": scores.scores[0].tolist()}]
    hit = {"first_hit": 1, "alarm_index": 0, "alarm_date": fixture["dates"][0], "as_of": fixture["dates"][-1],
           "max_score": float(scores.scores[0].max()), "score_id": score_id, "threshold": fixture_rank(-2.0)["h"]}
    rows = [{"trim_id": trim, "onset": index, "alarm_index": 0, "lag": None, "status": "PRETRIGGERED", "exposure": 20 - index}
            for trim, index in (("T15", 10), ("T10", 11))]
    l0_id = sha(canonical({"paths": paths, "hits": [hit]}))
    l0 = {"stage": "L0", "design_id": design_id, "parents": {"pre_eval_id": seal["pre_eval_id"]},
          "body": {"l0_content_id": l0_id}}
    l0_seal = sha(canonical(l0))
    association = {"stage": "ASSOCIATIONS", "design_id": design_id,
                   "parents": {"l0_seal": l0_seal, "reference_catalog_id": seal["parents"]["reference_catalog_id"]},
                   "body": {"rows": rows}}
    association_seal = sha(canonical(association))
    final = {"paths": paths, "hits": [hit], "associations": rows, "l0_content_id": l0_id,
             "l0_seal": l0_seal, "association_seal": association_seal}
    write_record(root / "final.json", final)

    publication = tmp_path / "publication"
    publication.mkdir()
    files = {
        "epoch_results.csv": ("first_hit,alarm_index,alarm_date,as_of,max_score,score_id,threshold\n"
                              f"1,0,{hit['alarm_date']},{hit['as_of']},{hit['max_score']:.17g},{score_id},{hit['threshold']}\n").encode(),
        "reference_detection_lags.csv": (b"trim_id,onset,alarm_index,lag,status,exposure\n"
                                         b"T15,10,0,NaN,PRETRIGGERED,10\nT10,11,0,NaN,PRETRIGGERED,9\n"),
    }
    for name, data in files.items():
        (publication / name).write_bytes(data)
    inventory = {name: {"bytes": len(data), "sha256": sha(data)} for name, data in files.items()}
    identity = {"design_id": design_id, "pre_eval_id": seal["pre_eval_id"], "l0_seal": l0_seal,
                "association_seal": association_seal, "files": inventory}
    realization = sha(canonical(identity))
    manifest_path = tmp_path / "manifest.json"
    manifest_sha = write_record(manifest_path, {"design_id": design_id, "realization_id": realization, "files": inventory})
    args = ["--publication", str(publication), "--manifest", str(manifest_path), "--pre-eval", str(seal_path)]
    report = tmp_path / "final-seal.json"
    result = invoke_audit(command, "final", authority, report, *args, "--pre-eval-sha256", seal_sha)
    assert result.returncode == 0 and report.is_file(), result
    final_report = json.loads(report.read_bytes())
    assert (final_report["stage"], final_report["verdict"], final_report["manifest_sha256"], final_report["realization_id"]) == (
        "FINAL", "PASS", manifest_sha, realization,
    )
    rejected = tmp_path / "rejected.json"
    result = invoke_audit(command, "final", authority, rejected, *args, "--pre-eval-sha256", "0" * 64)
    assert result.returncode == 2 and b"SEAL_REFUSED" in result.stderr and not rejected.exists(), result
    final["associations"][0]["status"] = "MATCHED"
    write_record(root / "final.json", final)
    result = invoke_audit(command, "final", authority, rejected, *args, "--pre-eval-sha256", seal_sha)
    assert result.returncode == 2 and b"ASSOCIATION_MISMATCH" in result.stderr and not rejected.exists(), result


OPS = Path(__file__).resolve().parents[1] / "tools/ops"
RUNTIME = OPS / "run_stream32_native.sh"
PROVISION = OPS / "provision_stream32_native_r.sh"


def shell(*args):
    return subprocess.run(["/usr/bin/bash", *map(str, args)], capture_output=True, check=False, timeout=10)


def runtime_function(script, *args):
    return shell("-c", 'set -euo pipefail; source "$1"; shift; ' + script, "fixture", RUNTIME, *args)


def test_native_runtime_lock_contention_and_fd9_closed_in_child(tmp_path):
    lock = tmp_path / "execution.lock"
    lock.touch()
    with lock.open("rb") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        refused = runtime_function('acquire_execution_lock "$1"', lock)
        assert refused.returncode == 75, refused

    script = ('acquire_execution_lock "$1"; '
              '/usr/bin/bash -ec \'test ! -e /proc/$$/fd/9; '
              'if flock -n -E 75 "$1" true; then exit 90; else test "$?" -eq 75; fi\' child "$1" 9>&-')
    released = runtime_function(script, lock)
    assert released.returncode == 0, released


def test_native_runtime_receipt_can_be_resumed_only_against_all_sealed_bytes(tmp_path):
    session = "5a44bd91-a57c-4306-95e5-cf50df1e3ba5"
    stem = tmp_path / "job"
    payloads = {"preflight": b"RUNNING\n", "log": b"test log\n", "usage": b"resource usage\n"}
    for kind, data in payloads.items():
        stem.with_suffix(f".{kind}").write_bytes(data)
    stem.with_suffix(".exit").write_bytes(b"0\n")
    receipt = {"step": "b06", "phase": "green", "session": session, "exit": 0,
               "sha256": {kind: sha(data) for kind, data in payloads.items()}}
    write_record(stem.with_suffix(".receipt.json"), receipt)
    arguments = ('sealed_exit "$@"', stem, "b06", "green", session)
    valid = runtime_function(*arguments)
    assert (valid.returncode, valid.stdout) == (0, b"0\n"), valid
    stem.with_suffix(".log").write_bytes(b"changed\n")
    invalid = runtime_function(*arguments)
    assert invalid.returncode == 78 and invalid.stdout == b"", invalid


def test_native_runtime_budget_refuses_residual_overdraw_and_unsealed_work(tmp_path):
    ledger = tmp_path / "budget-ledger.jsonl"
    admitted = {"line": "LB1", "session": "prior", "event": "ADMITTED", "cpu_s": 1790, "wall_s": 2390}
    terminal = {**admitted, "event": "TERMINAL", "cpu_s": 0, "wall_s": 0}
    ledger.write_bytes(canonical(admitted) + b"\n" + canonical(terminal) + b"\n")
    base = ('check_budget "$@"', ledger, "LB1")
    allowed = runtime_function(*base, 10, 10)
    cpu_refused = runtime_function(*base, 11, 10)
    wall_refused = runtime_function(*base, 10, 11)
    assert (allowed.returncode, cpu_refused.returncode, wall_refused.returncode) == (0, 78, 78)
    ledger.write_bytes(canonical(admitted) + b"\n")
    refused = runtime_function(*base, 1, 1)
    assert refused.returncode == 78, refused


def test_native_runtime_drains_a_term_resistant_child(tmp_path):
    pid_file = tmp_path / "pid"
    command = 'run_limited 1 1 5 4096 /usr/bin/bash -c \'trap "" TERM; printf "%s\\n" "$$" >"$1"; exec /usr/bin/sleep 30\' child "$1"'
    result = runtime_function(command, pid_file)
    assert result.returncode in (137, -9) and pid_file.is_file(), result
    proc = Path("/proc") / pid_file.read_text().strip() / "stat"
    try:
        status = proc.read_text().rsplit(")", 1)[1].split()[0]
    except FileNotFoundError:
        status = None
    assert status in (None, "Z"), status


def test_native_runtime_refuses_tuning_before_launch():
    result = shell(RUNTIME, "tdd", "--lot", "A", "--step", "a01", "--phase", "green", "--threshold", "0.01")
    assert result.returncode == 2 and b"unexpected or invalid runtime arguments" in result.stderr, result


def test_native_r_provision_dry_run_reports_the_bounded_plan_without_installation(tmp_path):
    workspace = tmp_path / "p0"
    workspace.mkdir()
    result = shell(PROVISION, "--dry-run", "--workspace", workspace)
    assert result.returncode == 0, result
    report = json.loads(result.stdout)
    expected = {"stage": "P0_DRY_RUN", "state": "PLANNED", "channel": "https://conda.anaconda.org/conda-forge",
                "network": "OFF", "install": "OFF", "prefix": str(workspace / "stream-32-native-r"),
                "budget": {"cpu_s": 1200, "wall_s": 2400, "memory_bytes": 4294967296,
                           "disk_bytes": 4294967296, "download_bytes": 1610612736}}
    assert {key: report[key] for key in expected} == expected
    assert report["directories"] == ["env", "pkgs", "lib-official", "lib-p1", "lib-p2", "lib-p1p2", "src", "locks", "attest", "tmp"]
    assert not list(workspace.iterdir())
    refused = shell(PROVISION, "--install", "--workspace", workspace)
    assert refused.returncode == 2 and b"P0_INSTALL_NOT_AUTHORIZED" in refused.stderr and not list(workspace.iterdir()), refused
