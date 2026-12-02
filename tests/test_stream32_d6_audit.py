"""Stream 32-D6 · A2/R6 independent PRE_ALT auditor on a tiny synthetic qualification fixture (no D3 data)."""
import ast
import contextlib
import hashlib
import importlib
import io
import json
import os
import shutil
import uuid
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
AUDITOR_REL = "tools/ops/audit_stream32_d6.py"
QUAL_CONFIG = REPO / "configs" / "pca_info_online_d6_qual_synthetic.yaml"
ENV = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_CBWR": "COMPATIBLE",
       "PYTHONHASHSEED": "42", "MPLBACKEND": "Agg"}
TOKENS = tuple(str(uuid.UUID(int=i, version=4)) for i in range(31, 35))
SIZES = {"DEV_NULL": 20, "DEV_ALT_PER_FAMILY": 3, "CAL": 20, "HOLD": 6, "ALT_NULL": 6, "ALT_PER_FAMILY": 3}
PRE_ALT = ("SETUP", "DEV", "CAL", "HOLD", "ALT_NULL")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _deny(*args, **kwargs):
    raise AssertionError("source, payload, input or replay access before the early refusal")


def _qual_bytes():
    cfg = yaml.safe_load(QUAL_CONFIG.read_text())
    cfg["profiles"] = {"qual-tiny": {"seed_variant": 3, "seed_plan_sha256": None, "last_phase": "FINAL",
                                     "sizes": dict(SIZES)}}
    cfg["inference"]["bootstrap_replicates"] = 8
    cfg["runtime"]["partition_rows_max"] = 8
    return yaml.safe_dump(cfg, sort_keys=False).encode("ascii")


def _go(d6, descriptor, stage, phases, token, **over):
    body = {"schema_version": "pca_info_online/d6/authority/1", "stage": stage, "decision": "GRANTED",
            "state": "SIGNED", "stream": "32-d6", "worktree": str(REPO), "base_git": d6.BASE_GIT,
            "scope": "SYNTHETIC_QUALIFICATION", "profile": descriptor["profile"],
            "design_id": d6.canonical_sha256(descriptor), "envelope_sha256": d6.canonical_sha256(descriptor["envelope"]),
            "input_sha256": d6.canonical_sha256(descriptor["input_block_sha256"]),
            "seed_plan_sha256": descriptor["seed_plan_sha256"], "phases": list(phases), "resume": None, "token": token,
            "researcher_signature": "JEPA-Drift Lead Researcher", "signed_at_utc": "2026-12-01T09:00Z"}
    body.update(over)
    return json.dumps(body, indent=2, sort_keys=True).encode("ascii")


def _tree(base):
    return {str(path.relative_to(base)): path.is_file() and _sha(path.read_bytes()) for path in sorted(base.rglob("*"))}


def _replace(path, data):
    path.unlink()
    path.write_bytes(data)


@pytest.fixture(scope="module")
def pre(tmp_path_factory):
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    audit = importlib.import_module("tools.ops.audit_stream32_d6")
    top = tmp_path_factory.mktemp("audit6")
    raw = _qual_bytes()
    capsule = d6.write_fixture(raw, top / "fixture")
    descriptor, design = d6.describe(raw, "qual-tiny", capsule)
    go = _go(d6, descriptor, "RUNTIME_GO", d6.STAGES, TOKENS[0])
    runs = top / "a" / "runs"
    runs.mkdir(parents=True)
    authority = d6.verify_authority(go, go_sha256=_sha(go), descriptor=descriptor, token=TOKENS[0], environ=ENV)
    staging = d6.open_staging(runs, authority, raw)
    for phase in PRE_ALT:
        d6.run_phase(staging, phase, top / "fixture")
    shutil.copytree(top / "a", top / "pristine", symlinks=True)
    return SimpleNamespace(d6=d6, audit=audit, top=top, raw=raw, capsule=capsule, descriptor=descriptor, design=design,
                           go=go, runs=runs, root=top / "fixture", tag=d6.design_tag(descriptor),
                           staging=staging, pristine=top / "pristine")


def _audit(ns, *, runs=None, go=None, go_sha256=None, token=TOKENS[0], config=None, environ=ENV):
    go = ns.go if go is None else go
    return ns.audit.audit_pre_alt(go=go, go_sha256=_sha(go) if go_sha256 is None else go_sha256, token=token,
                                  runs=ns.runs if runs is None else runs, config=ns.raw if config is None else config,
                                  source_freeze=ns.capsule, source_root=ns.root, environ=environ)


def _copy(ns, target):
    return shutil.copytree(ns.pristine, target, symlinks=True) / "runs"


def test_pre_alt_auditor_reaches_only_declared_producer_primitives():
    audit = importlib.import_module("tools.ops.audit_stream32_d6")
    tree = ast.parse(Path(audit.__file__).read_text())
    used = {node.attr for node in ast.walk(tree)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "d6"}
    declared = {name for names in audit.REPLAY_PRIMITIVES.values() for name in names} | set(audit.PARITY_CONSTANTS)
    producers = [(node.module, alias.name, alias.asname) for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                 and (node.module or "").split(".")[0] in ("experiments", "jepadrift") for alias in node.names]
    modules = [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
    assert used <= declared and used.isdisjoint(audit.NEVER_CALLED)
    assert {"fit_frame", "cohort_batch", "inspect_sources", "role_block"} <= used
    assert producers == [("experiments", "pca_info_online_d6", "d6"),
                         *(("experiments.pca_info_online", name, None) for name in audit.HISTORICAL_PRIMITIVES)]
    assert audit.HISTORICAL_PRIMITIVES == ("tango_interval",)
    assert not [name for name in modules if name.split(".")[0] in ("experiments", "jepadrift")]


def test_pre_alt_valid_seal_is_exact_read_only_and_accepted_by_the_producer(pre, tmp_path, monkeypatch, capsys):
    d6, audit = pre.d6, pre.audit
    pin = pre.descriptor["source_hashes"]["code"][AUDITOR_REL]
    assert pin == _sha(Path(audit.__file__).read_bytes())
    result = _audit(pre)
    request_raw = (pre.runs / pre.tag / "PRE_ALT" / "request.json").read_bytes()
    request = json.loads(request_raw)
    assert result.seal == d6.canonical_json({
        "schema_version": d6.SCHEMA_VERSION, "object": "pre_alt_seal", "design_id": pre.design,
        "request_sha256": _sha(request_raw), "phases": request["phases"], "journal_sha256": request["journal_sha256"],
        "alt_null_prefix_sha256": request["alt_null_prefix_sha256"], "verdict": "PASS", "auditor_sha256": pin,
        "checks": list(d6.PRE_ALT_CHECKS)})
    assert set(json.loads(result.seal)) == d6.PRE_ALT_SEAL_KEYS
    assert (result.seal_sha256, result.request_sha256) == (_sha(result.seal), _sha(request_raw))
    assert _tree(pre.top / "a") == _tree(pre.pristine)

    evidence = json.loads(result.evidence)
    derived = json.loads((pre.runs / pre.tag / "DEV" / "DERIVED.json").read_bytes())
    assert evidence["seal_sha256"] == result.seal_sha256
    assert evidence["alt_null_prefix_sha256"] == request["alt_null_prefix_sha256"]
    setup = d6.load_phase(pre.staging, "SETUP", pre.root)
    geometry = d6.head_geometry(setup["ref"], setup["fit"])
    for key in ("signs", "all_I_E_positive", "status"):
        assert evidence["geometry"][key] == geometry[key]
    for key in ("I_E", "I_P4", "f_E", "f_REF", "f_E_min"):
        np.testing.assert_allclose(evidence["geometry"][key], geometry[key], rtol=1e-10, atol=1e-12)
    assert evidence["dev"]["ranking"][0] == evidence["dev"]["multiplier"] == derived["choice"]["multiplier"]
    assert evidence["dev"]["alias"] is (evidence["dev"]["multiplier"] == 1)
    assert {role: [row["status"] in audit.STATUSES for row in rows]
            for role, rows in evidence["null_statuses"].items()} == {"HOLD": [True] * 6, "ALT_NULL": [True] * 6}
    assert all(row["b"] == row["c"] == 0 for rows in evidence["null_pairs"].values() for row in rows
               if row["structural_zero"])

    out = tmp_path / "api" / "pre_alt_seal.json"
    out.parent.mkdir()
    assert audit.write_seal(out, result.seal, runs=pre.runs, source_root=pre.root) == result.seal_sha256
    assert out.read_bytes() == result.seal and [path.name for path in out.parent.iterdir()] == [out.name]
    for target in (out, pre.runs / "seal.json", pre.root / "data" / "seal.json"):
        with pytest.raises(audit.PreAltAuditError) as caught:
            audit.write_seal(target, result.seal, runs=pre.runs, source_root=pre.root)
        assert caught.value.check == "OUTPUT"
    with pytest.raises(audit.PreAltAuditError, match="OUTPUT"):
        audit.write_seal(tmp_path / "api" / "other.json", result.seal.replace(b"PASS", b"FAIL"), runs=pre.runs)

    runs = _copy(pre, tmp_path / "resume")
    head = d6.inspect_staging(runs, pre.descriptor)
    resume = {"journal_sha256": head["journal_sha256"], "journal_entries": head["journal_entries"]}
    go = _go(d6, pre.descriptor, "RESUME_GO", d6.STAGES[5:], TOKENS[1], resume=resume)
    (tmp_path / "go.json").write_bytes(go)
    (tmp_path / "config.yaml").write_bytes(pre.raw)
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    cli = tmp_path / "cli" / "pre_alt_seal.json"
    cli.parent.mkdir()
    argv = ["--pre-alt", "--go", str(tmp_path / "go.json"), "--go-sha256", _sha(go), "--token", TOKENS[1],
            "--runs", str(runs), "--config", str(tmp_path / "config.yaml"),
            "--source-freeze", str(pre.root / "source_freeze.json"), "--source-root", str(pre.root),
            "--output", str(cli)]
    assert audit.main(argv) == 0
    assert cli.read_bytes() == result.seal
    assert json.loads(capsys.readouterr().out)["seal_sha256"] == result.seal_sha256
    authority = d6.verify_authority(go, go_sha256=_sha(go), descriptor=pre.descriptor, token=TOKENS[1], environ=ENV)
    assert d6.accept_pre_alt_seal(d6.open_staging(runs, authority, pre.raw), cli.read_bytes()) == result.seal_sha256


EARLY = (("token", "AUTHORITY"), ("go_digest", "AUTHORITY"), ("no_alt", "AUTHORITY"), ("foreign_resume", "AUTHORITY"),
         ("environment", "AUTHORITY"), ("config", "IDENTITY"), ("request", "UPSTREAM_INVENTORY"),
         ("sealed", "UPSTREAM_INVENTORY"), ("alt_scope", "UPSTREAM_INVENTORY"))


@pytest.mark.parametrize("case, check", EARLY)
def test_pre_alt_refuses_before_any_source_payload_or_replay_access(pre, tmp_path, monkeypatch, case, check):
    d6, kwargs = pre.d6, {}
    if case == "token":
        kwargs["token"] = TOKENS[2]
    elif case == "go_digest":
        kwargs["go_sha256"] = _sha(b"another signed GO")
    elif case == "no_alt":
        kwargs["go"] = _go(d6, pre.descriptor, "RUNTIME_GO", PRE_ALT, TOKENS[0])
    elif case == "foreign_resume":
        kwargs["go"] = _go(d6, pre.descriptor, "RESUME_GO", d6.STAGES[5:], TOKENS[0],
                           resume={"journal_sha256": "0" * 64, "journal_entries": 3})
    elif case == "environment":
        kwargs["environ"] = {**ENV, "OMP_NUM_THREADS": "8"}
    elif case == "config":
        kwargs["config"] = pre.raw + b"# unsigned edit\n"
    else:
        runs = kwargs["runs"] = _copy(pre, tmp_path / "copy")
        tag = runs / pre.tag
        if case == "request":
            path = tag / "PRE_ALT" / "request.json"
            request = json.loads(path.read_bytes())
            request["journal_entries"] += 1
            _replace(path, d6.canonical_json(request))
        elif case == "sealed":
            (tag / "PRE_ALT" / "seal.json").write_bytes(b"{}")
        else:
            (tag / "ALT").mkdir()
    for owner, name in ((d6, "_open_ro"), (d6, "inspect_sources"), (d6, "role_block"), (d6, "npz_arrays"),
                        (d6, "fit_frame"), (d6, "cohort_batch"), (pre.audit, "_stage_reader"),
                        (pre.audit, "_replay")):
        monkeypatch.setattr(owner, name, _deny)
    with pytest.raises(pre.audit.PreAltAuditError) as caught:
        _audit(pre, **kwargs)
    assert caught.value.check == check


def _nudge_maxima(arrays):
    first, maxima = arrays["first"], arrays["maxima"]
    maxima[0, 0] = np.nextafter(maxima[0, 0], np.inf if first[0, 0] > 0 else -np.inf)


def _shift_stratum(arrays):
    arrays["start_stratum"][0] = (arrays["start_stratum"][0] + 1) % 4


def _rehash_alt_null(d6, tag, mutate):
    """Tamper one value of the last ALT_NULL partition and rehash sidecar, PHASE, journal chain and request."""
    phase = json.loads((tag / "ALT_NULL" / "PHASE.json").read_bytes())
    last = phase["partitions"][-1]
    stem = f"ALT_NULL/{last['name']}"
    with np.load(io.BytesIO((tag / f"{stem}.npz").read_bytes()), allow_pickle=False) as archive:
        arrays = {name: np.array(archive[name]) for name in archive.files}
    mutate(arrays)
    npz = d6.npz_bytes(arrays)
    side = json.loads((tag / f"{stem}.json").read_bytes())
    side["npz_sha256"] = _sha(npz)
    side = d6.canonical_json(side)
    last.update(npz_sha256=_sha(npz), json_sha256=_sha(side))
    files = {f"{stem}.npz": npz, f"{stem}.json": side, "ALT_NULL/PHASE.json": d6.canonical_json(phase)}
    for rel, data in files.items():
        _replace(tag / rel, data)
    previous = None
    for path in sorted((tag / "journal").iterdir()):
        entry = json.loads(path.read_bytes())
        if previous is not None:
            entry["previous_sha256"] = previous
        for rel in set(entry["files"]) & set(files):
            entry["files"][rel] = {"sha256": _sha(files[rel]), "bytes": len(files[rel])}
        data = d6.canonical_json(entry)
        _replace(path, data)
        previous = _sha(data)
    path = tag / "PRE_ALT" / "request.json"
    request = json.loads(path.read_bytes())
    request["phases"]["ALT_NULL"], request["journal_sha256"] = _sha(files["ALT_NULL/PHASE.json"]), previous
    _replace(path, d6.canonical_json(request))
    return previous


@pytest.mark.parametrize("mutate, check", ((_nudge_maxima, "NULLS_AND_PAIRINGS"),
                                           (_shift_stratum, "NOISE_RECONSTRUCTED")))
def test_pre_alt_refuses_a_coherently_rehashed_scientific_tamper(pre, tmp_path, mutate, check):
    runs = _copy(pre, tmp_path / "tamper")
    head = _rehash_alt_null(pre.d6, runs / pre.tag, mutate)
    assert pre.d6.inspect_staging(runs, pre.descriptor)["journal_sha256"] == head
    with pytest.raises(pre.audit.PreAltAuditError) as caught:
        _audit(pre, runs=runs)
    assert caught.value.check == check


def test_pre_alt_cli_refuses_a_protected_output_before_reading_any_input(pre, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pre.d6, "_read_regular", _deny)
    targets = (pre.runs / "seal.json", pre.root / "data" / "seal.json", tmp_path / "relative" / ".." / "seal.json")
    for target in targets:
        argv = ["--pre-alt", "--go", str(tmp_path / "go.json"), "--go-sha256", "0" * 64, "--token", TOKENS[0],
                "--runs", str(pre.runs), "--config", str(tmp_path / "c.yaml"),
                "--source-freeze", str(tmp_path / "s.json"), "--source-root", str(pre.root), "--output", str(target)]
        assert pre.audit.main(argv) == 2 and not target.exists()
    assert capsys.readouterr().err.count("OUTPUT:") == len(targets)

def test_array_replay_compares_float_encoding():
    audit = importlib.import_module("tools.ops.audit_stream32_d6")
    with pytest.raises(audit.PreAltAuditError, match="encoding"):
        audit._same_arrays({"values": np.array([-0.0])}, {"values": np.array([0.0])}, "REPLAY", "encoding")


def test_pre_alt_cli_validates_go_before_opening_config_or_capsule(tmp_path, monkeypatch, capsys):
    audit = importlib.import_module("tools.ops.audit_stream32_d6")
    invalid_go = b"{}"

    def read_go(path, what, limit):
        if what != "GO":
            _deny(what)
        return invalid_go

    monkeypatch.setattr(audit.d6, "_read_regular", read_go)
    target = tmp_path / "seal.json"
    argv = ["--pre-alt", "--go", str(tmp_path / "go.json"), "--go-sha256", _sha(invalid_go),
            "--token", TOKENS[0], "--runs", str(tmp_path / "runs"), "--config", str(tmp_path / "c.yaml"),
            "--source-freeze", str(tmp_path / "s.json"), "--source-root", str(tmp_path / "fixture"),
            "--output", str(target)]
    assert audit.main(argv) == 2 and not target.exists()
    assert "AUTHORITY:" in capsys.readouterr().err


@pytest.fixture(scope="module")
def alt(pre, tmp_path_factory):
    """Synthetic ALT staged once on a pristine copy after the producer accepted the exact PRE_ALT seal."""
    d6, top = pre.d6, tmp_path_factory.mktemp("audit6alt")
    runs = _copy(pre, top / "a")
    head = d6.inspect_staging(runs, pre.descriptor)
    resume = {key: head[key] for key in ("journal_sha256", "journal_entries")}
    go = _go(d6, pre.descriptor, "RESUME_GO", d6.STAGES[5:], TOKENS[1], resume=resume)
    authority = d6.verify_authority(go, go_sha256=_sha(go), descriptor=pre.descriptor, token=TOKENS[1], environ=ENV)
    staging, seal = d6.open_staging(runs, authority, pre.raw), _audit(pre).seal
    d6.accept_pre_alt_seal(staging, seal)
    d6.run_phase(staging, "ALT", pre.root)
    shutil.copytree(top / "a", top / "pristine", symlinks=True)
    return SimpleNamespace(go=go, runs=runs, seal=seal, staging=staging, top=top, pristine=top / "pristine",
                           pre_head=resume)


def _alt_replay(ns, *, go, token, runs):
    return ns.audit._alt_replay(go=go, go_sha256=_sha(go), token=token, runs=runs, config=ns.raw,
                                source_freeze=ns.capsule, source_root=ns.root, environ=ENV)


def _copy_alt(alt, target):
    return shutil.copytree(alt.pristine, target, symlinks=True) / "runs"


def test_alt_replay_rebuilds_alt_after_the_exact_seal_under_both_final_authorities(pre, alt, tmp_path):
    d6, families = pre.d6, tuple(pre.d6.FAMILY_CODES)
    assert {"alt_prefix", "_alt_null_partition", "_check_prefix", "alt_family"} <= set(pre.audit.NEVER_CALLED)
    final = _copy_alt(alt, tmp_path / "final")
    (final / pre.tag / "FINAL").mkdir()
    head = d6.inspect_staging(final, pre.descriptor)
    final_go = _go(d6, pre.descriptor, "RESUME_GO", ("FINAL",), TOKENS[2],
                   resume={key: head[key] for key in ("journal_sha256", "journal_entries")})
    loaded = d6.load_phase(alt.staging, "ALT", pre.root)
    request = (alt.runs / pre.tag / "PRE_ALT" / "request.json").read_bytes()
    pairing = json.loads(d6.canonical_json(loaded["prefix"]["pairing"]))
    for go, token, runs in ((alt.go, TOKENS[1], alt.runs), (final_go, TOKENS[2], final)):
        with _alt_replay(pre, go=go, token=token, runs=runs) as replay:
            phases = {stage: (runs / pre.tag / stage / "PHASE.json").read_bytes() for stage in d6.STAGES[:6]}
            assert replay.seal == alt.seal == (runs / pre.tag / "PRE_ALT" / "seal.json").read_bytes()
            assert (replay.seal_sha256, replay.request) == (_sha(alt.seal), request)
            assert replay.journal_sha256 == head["journal_sha256"]
            assert replay.phases == {stage: (_sha(data), data) for stage, data in phases.items()}
            assert replay.sample == {f"ALT-{code}-00000-0003": (0, 2) for code in (1, 2, 3, 4)}
            digest = json.loads(request)["alt_null_prefix_sha256"]
            assert replay.prefix["prefix_sha256"] == loaded["prefix"]["prefix_sha256"] == digest
            assert all(replay.alt[family]["pairing"] == replay.prefix["pairing"] == pairing for family in families)
            assert len({replay.alt[family]["delta"].tobytes() for family in families}) == len(families)
            for family in families:
                rows, records = replay.alt[family], loaded["records"][family]
                for name in ("first", "delta"):
                    assert np.array_equal(rows[name], loaded["families"][family][name])
                for name in ("maxima", "mask_bits"):
                    assert np.array_equal(rows[name], np.concatenate([record[name] for record in records]))
    assert _tree(alt.top / "a") == _tree(alt.pristine)


ALT_EARLY = (("pretty", "PRE_ALT_SEAL_REVALIDATED"), ("auditor", "PRE_ALT_SEAL_REVALIDATED"),
             ("absent", "UPSTREAM_INVENTORY"), ("alt_only", "AUTHORITY"), ("stale_final", "AUTHORITY"))


@pytest.mark.parametrize("case, check", ALT_EARLY)
def test_alt_replay_refuses_a_bad_seal_or_authority_before_any_alt_payload(pre, alt, tmp_path, monkeypatch, case,
                                                                           check):
    d6, go, token = pre.d6, alt.go, TOKENS[1]
    runs = _copy_alt(alt, tmp_path / "copy")
    path, seal = runs / pre.tag / "PRE_ALT" / "seal.json", json.loads(alt.seal)
    if case == "pretty":
        _replace(path, json.dumps(seal, indent=1).encode("ascii"))
    elif case == "auditor":
        producer = pre.descriptor["source_hashes"]["code"]["experiments/pca_info_online_d6.py"]
        _replace(path, d6.canonical_json({**seal, "auditor_sha256": producer}))
    elif case == "absent":
        path.unlink()
    else:
        phases = ("ALT",) if case == "alt_only" else ("FINAL",)
        go, token = _go(d6, pre.descriptor, "RESUME_GO", phases, TOKENS[3], resume=alt.pre_head), TOKENS[3]
    open_dir = d6._dir_at

    def deny_alt(directory, name, what):
        if name == "ALT":
            _deny(what)
        return open_dir(directory, name, what)

    monkeypatch.setattr(d6, "_dir_at", deny_alt)
    for owner, name in ((d6, "_open_ro"), (d6, "inspect_sources"), (d6, "role_block"), (d6, "npz_arrays"),
                        (d6, "fit_frame"), (d6, "cohort_batch"), (pre.audit, "_stage_reader"),
                        (pre.audit, "_replay")):
        monkeypatch.setattr(owner, name, _deny)
    with pytest.raises(pre.audit.PreAltAuditError) as caught:
        with _alt_replay(pre, go=go, token=token, runs=runs):
            pass
    assert caught.value.check == check


def _nudge_delta(arrays):
    arrays["delta"][1, 0] = np.nextafter(arrays["delta"][1, 0], np.inf)
    arrays["delta_sha256"][1] = np.frombuffer(hashlib.sha256(arrays["delta"][1].tobytes()).digest(), dtype=np.uint8)


def _rehash_alt(d6, tag, mutate):
    """Tamper the last ALT partition; rehash its npz digest, ALT PHASE and journal (pairing digest kept as staged).
    The PRE_ALT request and seal keep binding the untouched ALT_NULL head."""
    phase = json.loads((tag / "ALT" / "PHASE.json").read_bytes())
    last = phase["partitions"][-1]
    stem = f"ALT/{last['name']}"
    with np.load(io.BytesIO((tag / f"{stem}.npz").read_bytes()), allow_pickle=False) as archive:
        arrays = {name: np.array(archive[name]) for name in archive.files}
    mutate(arrays)
    npz = d6.npz_bytes(arrays)
    side = d6.canonical_json({**json.loads((tag / f"{stem}.json").read_bytes()), "npz_sha256": _sha(npz)})
    last.update(npz_sha256=_sha(npz), json_sha256=_sha(side))
    files = {f"{stem}.npz": npz, f"{stem}.json": side, "ALT/PHASE.json": d6.canonical_json(phase)}
    for rel, data in files.items():
        _replace(tag / rel, data)
    previous = None
    for path in sorted((tag / "journal").iterdir()):
        entry = json.loads(path.read_bytes())
        entry["previous_sha256"] = entry["previous_sha256"] if previous is None else previous
        entry["files"].update({rel: {"sha256": _sha(files[rel]), "bytes": len(files[rel])}
                               for rel in set(entry["files"]) & set(files)})
        _replace(path, d6.canonical_json(entry))
        previous = _sha(path.read_bytes())
    return previous


@pytest.mark.parametrize("mutate, check", ((_nudge_maxima, "ALT_REPLAYED"), (_nudge_delta, "GEOMETRY")))
def test_alt_replay_refuses_a_coherently_rehashed_alt_tamper(pre, alt, tmp_path, mutate, check):
    runs = _copy_alt(alt, tmp_path / "tamper")
    head = _rehash_alt(pre.d6, runs / pre.tag, mutate)
    assert pre.d6.inspect_staging(runs, pre.descriptor)["journal_sha256"] == head
    with pytest.raises(pre.audit.PreAltAuditError) as caught:
        with _alt_replay(pre, go=alt.go, token=TOKENS[1], runs=runs):
            pass
    assert caught.value.check == check


def test_alt_rechecks_bound_pre_alt_payload_before_opening_alt(pre, alt, tmp_path, monkeypatch):
    runs = _copy_alt(alt, tmp_path / "input")
    path = next((runs / pre.tag / "CAL").glob("*.npz"))
    data = path.read_bytes()
    _replace(path, data[:-1] + bytes([data[-1] ^ 1]))
    open_dir = pre.d6._dir_at

    def deny_alt(directory, name, what):
        if name == "ALT":
            _deny(what)
        return open_dir(directory, name, what)

    monkeypatch.setattr(pre.d6, "_dir_at", deny_alt)
    with pytest.raises(pre.audit.PreAltAuditError, match="sha256 or size differs from the journal"):
        with _alt_replay(pre, go=alt.go, token=TOKENS[1], runs=runs):
            pass


def test_alt_partition_provenance_accepts_only_a_short_last_partition():
    audit = importlib.import_module("tools.ops.audit_stream32_d6")
    entry = {"name": "ALT_NULL-0-00008-0008", "first": 8, "count": 8,
             "npz_sha256": "1" * 64, "json_sha256": "2" * 64}
    ctx = SimpleNamespace(phases={"ALT_NULL": (b"", [entry])})
    unit = {"name": "ALT-1-00008-0003", "first": 8, "count": 3}
    assert audit._alt_null_part(ctx, unit, 11) == entry
    with pytest.raises(audit.PreAltAuditError, match="PREFIX_IDENTITY"):
        audit._alt_null_part(ctx, unit, 12)


LINEAGE = ("schema_version", "design_id", "realization_id")


def _final_candidate(pre, alt, target):
    """Test-only producer candidate written on a pristine ALT copy under a FINAL RESUME_GO."""
    d6, runs = pre.d6, _copy_alt(alt, target)
    head = d6.inspect_staging(runs, pre.descriptor)
    go = _go(d6, pre.descriptor, "RESUME_GO", ("FINAL",), TOKENS[2],
             resume={key: head[key] for key in ("journal_sha256", "journal_entries")})
    authority = d6.verify_authority(go, go_sha256=_sha(go), descriptor=pre.descriptor, token=TOKENS[2], environ=ENV)
    body = d6.write_candidate(d6.open_staging(runs, authority, pre.raw), pre.root)
    return runs, go, body, runs / pre.tag / "FINAL" / "candidate"


def test_inference_rows_reproduce_the_reread_producer_candidate_tables(pre, alt, tmp_path):
    d6, audit = pre.d6, pre.audit
    assert {"inference_tables", "calibration_rows", "dev_summary_rows", "_percentile"} <= set(audit.NEVER_CALLED)
    assert audit.tango_interval is importlib.import_module("experiments.pca_info_online").tango_interval
    runs, go, body, folder = _final_candidate(pre, alt, tmp_path / "final")
    before = _tree(runs.parent)
    with _alt_replay(pre, go=go, token=TOKENS[2], runs=runs) as replay:
        rows = audit._inference_rows(replay)
        assert audit._inference_rows(replay) == rows
        alias, geometry = replay.evidence["dev"]["alias"], replay.evidence["geometry"]["status"]
    assert _tree(runs.parent) == before and tuple(rows) == tuple(d6.TABLES)[:7]
    for name, table in rows.items():
        data = (folder / name).read_bytes()
        assert audit.INFERENCE_COLUMNS[name] == tuple(column for column, _, _ in d6.TABLES[name])[3:]
        assert d6.fair_bytes(name, table, design_id=body["design_id"], realization_id=body["realization_id"]) == data
        assert [{k: v for k, v in row.items() if k not in LINEAGE} for row in d6.read_fair(name, data)] == table
    contrasts, metrics = rows["alt_contrasts.csv"], rows["alt_metrics.csv"]
    cross = {audit._pair_label(pair) for pair in audit.PAIRS[4:7]} | {audit.INTERACTION}
    assert {row["contrast"] for row in contrasts if row["structural_zero"]} == (cross if alias else set())
    assert all(row["numerator"] == 0 and row["ci_lo"] == row["ci_hi"] == 0.0
               for row in contrasts if row["structural_zero"])
    assert [row["geometry_status"] for row in contrasts if row["kind"] == "NON_INFERIORITY"] == [geometry] * 2
    assert all(row["hits"] + row["censored"] == row["n"] and row["hits_at_horizon"] <= row["hits"] for row in metrics)


def test_inference_fpr_gate_reads_an_involved_null_failed_before_open_tosts():
    audit = importlib.import_module("tools.ops.audit_stream32_d6")
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    info, _, full = audit.POLICIES
    statuses = {(role, *cell): "NULL_VALIDATED" for role in audit.NULL_SUBS for cell in audit.LOGICAL_CELLS}
    rows = [{"null_role": role, "pair": audit._pair_label(pair), "tost_90": True}
            for role in audit.NULL_SUBS for pair in audit.PAIRS]
    steps = (({}, {}, ("DESCRIPTIVE_AT_OBSERVED_COMPARABLE_FPR_IN_BOTH_BLOCKS", None, None)),
             ({("ALT_NULL", "DEV/INFO-COMMON/INFO"): False}, {("HOLD", "DEV", full): "NULL_INCONCLUSIVE"},
              ("DESCRIPTIVE_AT_ATTAINED_FPR_ONLY", "TOST_NOT_PASSED:ALT_NULL:DEV/INFO-COMMON/INFO",
               "HOLD:DEV/FULL_K")),
             ({}, {("ALT_NULL", "DEV", info): "NULL_FAILED", ("HOLD", "COMMON", info): "NULL_FAILED"},
              ("NULL_FAILED_NO_GAIN_CLAIM", "NULL_FAILED:HOLD:COMMON/INFO|ALT_NULL:DEV/INFO", "HOLD:DEV/FULL_K")))
    for tosts, changes, expected in steps:
        for row in rows:
            row["tost_90"] = tosts.get((row["null_role"], row["pair"]), row["tost_90"])
        statuses.update(changes)
        gate = audit._fpr_gate(rows, statuses, audit.INTERACTION_PAIRS)
        assert (gate["fpr_reading"], gate["fpr_reason"], gate["inconclusive_cells"]) == expected
        for gated in (audit.INTERACTION_PAIRS, audit.PAIRS[:1], audit.PAIRS[7:8]):
            assert audit._fpr_gate(rows, statuses, gated) == d6.fpr_gate(rows, statuses, gated)


def test_inference_percentile_interpolates_integer_sums_before_the_float_cast():
    audit = importlib.import_module("tools.ops.audit_stream32_d6")
    ordered = np.array([-300] + [-298] * 7, dtype=np.int64)
    assert audit._percentile(ordered, audit.CI_PROBS[0], 3) == -99.88333333333334


DIAGNOSTIC_WRITERS = ("projection_rows", "geometry_rows", "selection_rows", "_selection_counters", "background_batch",
                      "_background_rows", "background_summary", "_moment_rows", "_witness_rows", "inference_tables")


def test_diagnostics_rows_reproduce_the_reread_producer_candidate_aggregates(pre, alt, tmp_path, monkeypatch):
    d6, audit, name = pre.d6, pre.audit, "diagnostics.csv"
    assert set(DIAGNOSTIC_WRITERS) <= set(audit.NEVER_CALLED)
    runs, go, body, folder = _final_candidate(pre, alt, tmp_path / "final")
    data, before = (folder / name).read_bytes(), _tree(runs.parent)
    with _alt_replay(pre, go=go, token=TOKENS[2], runs=runs) as replay:
        for producer in (*DIAGNOSTIC_WRITERS, "head_geometry", "draw_paths", "load_phase"):
            monkeypatch.setattr(d6, producer, _deny)
        rows = audit._diagnostics_rows(replay)
        assert audit._diagnostics_rows(replay) == rows
    assert _tree(runs.parent) == before
    assert audit.DIAGNOSTIC_COLUMNS == tuple(column for column, _, _ in d6.TABLES[name])[3:]
    assert d6.fair_bytes(name, rows, design_id=body["design_id"], realization_id=body["realization_id"]) == data
    assert [{k: v for k, v in row.items() if k not in LINEAGE} for row in d6.read_fair(name, data)] == rows
    nulls = {role: SIZES[role] for role in ("DEV_NULL", "CAL", "HOLD", "ALT_NULL")}
    witness = {row["role"]: row["count"] for row in rows if row["metric"] == "witness_paths"}
    assert witness == {role: min(n, 32) for role, n in nulls.items()}
    for role, n in nulls.items():
        counts = [row["count"] for row in rows if (row["role"], row["metric"]) == (role, "paths")]
        assert len(counts) == 5 and counts[0] == sum(counts[1:]) == n
    assert all(row["count"] == 0 for row in rows if row["metric"].endswith("outer_product_mismatch"))
    assert [row["level"] for row in rows if row["metric"] == "abs_score_quantile"] == [0.95, 0.99, 0.999, 1.0] * 4
    dims, totals = [row for row in rows if row["metric"] == "selection_dimension"], {}
    for row in dims:
        key = (row["role"], row["family"], row["policy"])
        totals[key] = totals.get(key, 0) + row["count"]
    assert len(totals) == 18 and all(totals[r["role"], r["family"], r["policy"]] == r["denominator"] for r in dims)
    assert all(row["count"] == (row["denominator"] if row["index"] == 20 else 0)
               for row in dims if row["policy"] == "FULL_K")


def test_diagnostics_mask_switches_never_cross_path_boundaries():
    audit = importlib.import_module("tools.ops.audit_stream32_d6")
    words = np.ones((2, audit.HORIZON, len(audit.POLICIES)), dtype=np.uint32)
    words[:, :, 2] = (1 << audit.K) - 1
    words[0, -1, 0] = 3
    rows = audit._selection_diag("HOLD", "HOLD", None, (words,), 2)
    switches = [row for row in rows if row["metric"] == "mask_switches"]
    assert [row["count"] for row in switches] == [1, 0, 0]
    assert [row["denominator"] for row in switches] == [2 * (audit.HORIZON - 1)] * 3


@pytest.fixture(scope="module")
def cand(pre, alt, tmp_path_factory):
    top = tmp_path_factory.mktemp("audit6cand")
    _, go, body, _ = _final_candidate(pre, alt, top / "a")
    shutil.copytree(top / "a", top / "pristine", symlinks=True)
    return SimpleNamespace(go=go, body=body, pristine=top / "pristine")


def _alt_argv(ns, cand, tmp_path, runs, output, monkeypatch):
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    (tmp_path / "go.json").write_bytes(cand.go)
    (tmp_path / "config.yaml").write_bytes(ns.raw)
    return ["--alt", "--go", str(tmp_path / "go.json"), "--go-sha256", _sha(cand.go), "--token", TOKENS[2],
            "--runs", str(runs), "--config", str(tmp_path / "config.yaml"), "--source-freeze",
            str(ns.root / "source_freeze.json"), "--source-root", str(ns.root), "--output", str(output)]


def test_alt_receipt_is_exact_read_only_accepted_by_the_producer_and_publishable(pre, alt, cand, tmp_path,
                                                                                 monkeypatch, capsys):
    d6, audit = pre.d6, pre.audit
    runs = _copy_alt(cand, tmp_path / "final")
    tag, before = runs / pre.tag, _tree(runs.parent)
    result = audit.audit_alt(go=cand.go, go_sha256=_sha(cand.go), token=TOKENS[2], runs=runs, config=pre.raw,
                             source_freeze=pre.capsule, source_root=pre.root, environ=ENV)
    assert {"_realization_bytes", "export_manifest", "_candidate_tree", "check_candidate"} <= set(audit.NEVER_CALLED)
    assert {"read_fair", "fair_bytes"} <= set(audit.REPLAY_PRIMITIVES["codecs"])
    candidate, code = (tag / "FINAL" / "candidate.json").read_bytes(), pre.descriptor["source_hashes"]["code"]
    pin = {"auditor_sha256": code[AUDITOR_REL], "producer_sha256": frozenset(code.values()) - {code[AUDITOR_REL]}}
    receipt = d6.check_alt_audit(result.receipt, candidate, pre_alt_seal_sha256=_sha(alt.seal), pin=pin)
    assert d6.canonical_json(receipt) == result.receipt and receipt["files"] == cand.body["files"]
    assert (result.receipt_sha256, result.candidate_sha256, result.realization_id) == (
        _sha(result.receipt), _sha(candidate), cand.body["realization_id"])
    request = (tag / "PRE_ALT" / "request.json").read_bytes()
    public = candidate + b"".join((tag / "FINAL" / "candidate" / name).read_bytes() for name in d6.CANDIDATE_FILES)
    private = {TOKENS[2], _sha(cand.go), _sha(alt.seal), _sha(request), json.loads(request)["alt_null_prefix_sha256"],
               *pre.descriptor["input_block_sha256"].values(),
               *(_sha(path.read_bytes()) for path in (tag / "journal").iterdir())}
    assert not [secret for secret in private if secret.encode("ascii") in public]
    out = tmp_path / "alt_receipt.json"
    assert audit.main(_alt_argv(pre, cand, tmp_path, runs, out, monkeypatch)) == 0
    assert out.read_bytes() == result.receipt and out.stat().st_mode & 0o777 == 0o600
    assert json.loads(capsys.readouterr().out) == {"receipt": str(out), "receipt_sha256": result.receipt_sha256,
                                                   "candidate_sha256": result.candidate_sha256,
                                                   "realization_id": result.realization_id}
    assert _tree(runs.parent) == before
    authority = d6.verify_authority(cand.go, go_sha256=_sha(cand.go), descriptor=pre.descriptor, token=TOKENS[2],
                                    environ=ENV)
    published = d6.publish(d6.open_staging(runs, authority, pre.raw), tmp_path, out.read_bytes())
    assert sorted(path.name for path in published.iterdir()) == sorted((*d6.CANDIDATE_FILES, "FINAL.json"))
    again = tmp_path / "again.json"
    assert audit.main(_alt_argv(pre, cand, tmp_path, runs, again, monkeypatch)) == 2 and not again.exists()


def test_alt_refuses_a_rehashed_false_label_that_the_producer_structural_check_accepts(pre, cand, tmp_path):
    d6, name, body = pre.d6, "alt_contrasts.csv", cand.body
    runs = _copy_alt(cand, tmp_path / "label")
    final = runs / pre.tag / "FINAL"
    files = {n: (final / "candidate" / n).read_bytes() for n in d6.CANDIDATE_FILES}
    rows = [{k: v for k, v in row.items() if k not in LINEAGE} for row in d6.read_fair(name, files[name])]
    rows[0]["fpr_reading"] = next(r for r in pre.audit.FPR_READINGS if r != rows[0]["fpr_reading"])
    files[name] = d6.fair_bytes(name, rows, design_id=body["design_id"], realization_id=body["realization_id"])
    files["manifest.json"] = d6.canonical_json(d6.export_manifest({n: files[n] for n in d6.TABLES}))
    candidate = d6.canonical_json({**body, "manifest_sha256": _sha(files["manifest.json"]), "files": {
        n: {"sha256": _sha(data), "bytes": len(data)} for n, data in files.items()}})
    for n in (name, "manifest.json"):
        _replace(final / "candidate" / n, files[n])
    _replace(final / "candidate.json", candidate)
    phases = {stage: (runs / pre.tag / stage / "PHASE.json").read_bytes() for stage in d6.STAGES[:6]}
    assert d6.check_candidate(candidate, files, design_id=body["design_id"], phases=phases) == json.loads(candidate)
    with pytest.raises(pre.audit.PreAltAuditError, match="fpr_reading") as caught:
        pre.audit.audit_alt(go=cand.go, go_sha256=_sha(cand.go), token=TOKENS[2], runs=runs, config=pre.raw,
                            source_freeze=pre.capsule, source_root=pre.root, environ=ENV)
    assert caught.value.check == "CONTRASTS"


ALT_FINAL = {
    "missing": (lambda tree: (tree / "diagnostics.csv").unlink(), "PUBLIC_PAYLOADS_CLOSED"),
    "extra": (lambda tree: (tree / "scores.csv").write_bytes(b"day,score\n1,0.5\n"), "PUBLIC_PAYLOADS_CLOSED"),
    "column": (lambda tree: _replace(tree / "null_pairs.csv", (tree / "null_pairs.csv").read_bytes().replace(
        b"\n", b",score\n", 1)), "PUBLIC_PAYLOADS_CLOSED"),
    "linked": (lambda tree: (tree.parents[3] / "metrics.link").hardlink_to(tree / "alt_metrics.csv"),
               "PUBLIC_PAYLOADS_CLOSED"),
    "published": (lambda tree: (tree.parent / "publication.json").write_bytes(b"{}"), "UPSTREAM_INVENTORY"),
    "manifest": (lambda tree: _replace(tree / "manifest.json", (tree / "manifest.json").read_bytes().replace(
        b"fair_manifest", b"false_manifest", 1)), "FILE_HASHES")}


@pytest.mark.parametrize("case", ("extra", "linked", "published"))
def test_alt_candidate_inventory_refuses_unexpected_or_linked_files(pre, cand, tmp_path, case):
    mutate, check = ALT_FINAL[case]
    runs = _copy_alt(cand, tmp_path / "copy")
    tag = runs / pre.tag
    mutate(tag / "FINAL" / "candidate")
    before = _tree(tmp_path / "copy")
    with contextlib.ExitStack() as stack:
        fd = pre.d6._open_dir(tag, "synthetic staged candidate")
        stack.callback(os.close, fd)
        with pytest.raises(pre.audit.PreAltAuditError) as caught:
            pre.audit._read_candidate(fd, stack)
    assert caught.value.check == check and _tree(tmp_path / "copy") == before


@pytest.mark.parametrize("case", ("missing", "column", "manifest"))
def test_alt_cli_refuses_a_final_inventory_or_payload_leak_without_a_receipt(pre, cand, tmp_path, monkeypatch, capsys,
                                                                             case):
    mutate, check = ALT_FINAL[case]
    runs = _copy_alt(cand, tmp_path / "copy")
    mutate(runs / pre.tag / "FINAL" / "candidate")
    before, out = _tree(tmp_path / "copy"), tmp_path / "receipt.json"
    assert pre.audit.main(_alt_argv(pre, cand, tmp_path, runs, out, monkeypatch)) == 2 and not out.exists()
    assert f"audit_stream32_d6: {check}:" in capsys.readouterr().err and _tree(tmp_path / "copy") == before


def test_alt_cli_refuses_its_output_or_a_go_without_final_before_reading_inputs(pre, alt, cand, tmp_path, monkeypatch,
                                                                                capsys):
    d6, runs, kept = pre.d6, _copy_alt(cand, tmp_path / "copy"), tmp_path / "kept.json"
    kept.write_bytes(b"prior private bytes")
    alt_only = _go(d6, pre.descriptor, "RESUME_GO", ("ALT",), TOKENS[2], resume=alt.pre_head)
    argv, reads = _alt_argv(pre, cand, tmp_path, runs, kept, monkeypatch)[:-1], []
    argv[argv.index("--go-sha256") + 1] = _sha(alt_only)

    def read_go(path, what, limit):
        reads.append(what)
        return alt_only if what == "GO" else _deny(what)

    monkeypatch.setattr(d6, "_read_regular", read_go)
    targets = (kept, runs / "receipt.json", pre.root / "data" / "receipt.json", tmp_path / "fresh.json")
    assert [pre.audit.main([*argv, str(target)]) for target in targets] == [2] * len(targets)
    err = capsys.readouterr().err
    assert reads == ["GO"] and err.count("OUTPUT:") == 3 and "the pending FINAL execution" in err
    assert kept.read_bytes() == b"prior private bytes" and not any(path.exists() for path in targets[1:])
