import ast
import json
import re
import shutil
import struct
from pathlib import Path

import pytest
import yaml

from experiments import jepa_gaussian_data as data
from experiments import jepa_gaussian_eval as ev
from experiments import jepa_gaussian_state as st

REPO = Path(__file__).resolve().parents[1]
CONFIG = REPO / "configs" / "jepa_gaussian.yaml"
ENV = {"python": "3.12.9", "numpy": "2.4.4", "torch": "t", "cuda": False}
BUDGET = {"cpu_seconds": 3600.0, "wall_seconds": 7200.0, "ram_bytes": 2 ** 33, "disk_bytes": 2 ** 31,
          "cpu_jobs": 1, "gpus": 0, "profile_sha256": "a" * 64}
DESC, OTHER = {"schema": "synthetic", "mode": "qualification"}, {"schema": "synthetic", "mode": "pilot"}


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    for rel in [*st.source_inventory(REPO), st.PLAN[0], st.TECHNICAL_GO]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, root / rel)
    return root


def _qual(root, config=CONFIG, env=ENV):
    return st.describe(root, config, "qualification", environment=env)


def test_config_values_match_plan_b1_b3():
    c = st.load_config(CONFIG)
    p, q = c["modes"]["pilot"], c["modes"]["qualification"]
    assert [p[k] for k in st.MODE_KEYS[:7]] == [239, 250, 1, 200, 64, 10, [72, 119]]
    assert [q[k] for k in st.MODE_KEYS[:7]] == [32, 32, 1, 2, 64, 10, [10, 16]]
    assert p["days"] == {"REP_TRAIN": 1000, "REP_VALID": 500, "READOUT_FIT": 1000}
    assert q["days"] == {"REP_TRAIN": 128, "REP_VALID": 64, "READOUT_FIT": 128}
    assert p["paths"] == {"DEV_NULL": 200, "DEV_ALT": 20, "CAL": 199, "HOLD_NULL": 399, "ALT": 50}
    assert q["paths"] == {"DEV_NULL": 4, "DEV_ALT": 2, "CAL": 8, "HOLD_NULL": 8, "ALT": 4}
    assert c["seeds"] == {"root": 2026120902, "fit_ids": [0], "network_seed": 1} and c["d"] == 8
    assert c["pilot_budget"] is None or st.valid_budget(c["pilot_budget"])
    assert c["alt_on_null_failed"] is False
    assert (st.ROLES, st.FAMILIES, c["cells"], st.NAMESPACE) == (data.ROLES, data.FAMILIES, list(ev.CELLS), data.NAMESPACE)
    d = c["detector"]
    assert (d["window"], d["s2"], d["gamma"], d["alpha"], d["lambda_f"]) == (ev.WINDOW, ev.S2, ev.GAMMA, ev.ALPHA, ev.LAMBDA_F)


def test_recipe_is_undated_historical_copy():
    hist = yaml.safe_load((REPO / "configs/ca_tjepa.yaml").read_text())
    recipe = {k: hist[k] for k in ("model", "neutralization", "mask", "loss", "ema", "train")}
    recipe["mask"]["kind"] = "random"
    recipe["train"] = {k: hist["train"][k] for k in ("lr", "weight_decay", "batch_days", "max_epochs", "patience")}
    assert st.load_config(CONFIG)["recipe"] == recipe


@pytest.mark.parametrize("edit", [
    lambda t: t + "schema: again\n", lambda t: t + "extra: 1\n",
    lambda t: t.replace("alpha: 0.05", "alpha: .nan"), lambda t: t.replace("tau: 1", "tau: 2026-12-09", 1),
    lambda t: t.replace("kind: random", "kind: block", 1), lambda t: t.replace("network_seed: 1", "network_seed: true"),
    lambda t: t.replace("DEV_NULL: 4", "DEV_NULL: 40"),
    lambda t: t.replace("horizon: 32", "horizon: 250"),
    lambda t: t.replace("lr: 0.001", "lr: 0.002")])
def test_config_is_strict(edit):
    with pytest.raises(st.ConfigError):
        st.load_config(edit(CONFIG.read_text()).encode())


def test_descriptor_is_stable_and_path_free(repo, tmp_path):
    shutil.copytree(repo, tmp_path / "elsewhere")
    a, b = _qual(repo), _qual(tmp_path / "elsewhere", CONFIG.read_bytes())
    assert st.design_id(a) == st.design_id(b) and re.fullmatch("[0-9a-f]{64}", st.design_id(a))
    assert str(tmp_path) not in st.canon(a) and "GO-stream" not in st.canon(a)
    assert {*st.ENTRIES, *st.OPS, *st.DECLARED, "experiments/pca_info_online.py",
            "experiments/pca_drift_benchmark.py", "jepadrift/pipelines.py"} <= set(a["sources"])
    assert a["calibration"] == {"n": 8, "alpha": 0.05, "rank": None, "status": "insufficient_calibration"}
    assert a["seeds"]["count"] == 82 and a["roles"] == list(data.ROLES)


@pytest.mark.parametrize("rel", ["experiments/pca_drift_benchmark.py", "jepadrift/pipelines.py",
                                 "configs/pca_info_online.yaml", "conda-torch.lock", *st.OPS])
def test_source_byte_changes_design(repo, rel):
    before = st.design_id(_qual(repo))
    with open(repo / rel, "ab") as handle:
        handle.write(b"\n")
    assert st.design_id(_qual(repo)) != before


def test_raw_config_and_environment_change_design(repo):
    before = st.design_id(_qual(repo))
    assert st.design_id(_qual(repo, CONFIG.read_bytes() + b"\n")) != before
    assert st.design_id(_qual(repo, env={**ENV, "torch": "u"})) != before


@pytest.mark.parametrize("damage", ["plan", "spec", "unpinned", "unresolved", "pilot_without_cli"])
def test_incomplete_sources_refused(repo, damage):
    if damage == "plan":
        (repo / st.PLAN[0]).write_bytes((repo / st.PLAN[0]).read_bytes() + b" ")
    if damage == "spec":
        path = repo / st.SPEC
        path.write_bytes(path.read_bytes().replace(b"Pilote N=239", b"Pilote N=238"))
    if damage == "unpinned":
        (repo / "experiments/jepa_gaussian_extra.py").write_text("")
    if damage == "unresolved":
        with open(repo / st.ENTRIES[0], "a") as handle:
            handle.write("\nfrom experiments import missing_module\n")
    if damage == "pilot_without_cli":
        (repo / st.CLI).unlink(missing_ok=True)
    with pytest.raises(st.SourceError):
        st.describe(repo, CONFIG, "pilot" if damage == "pilot_without_cli" else "qualification", environment=ENV)


def test_pins_cited_by_technical_go_and_state_is_light():
    go = (REPO / st.TECHNICAL_GO).read_bytes()
    assert all(h.encode() in go for h in (st.PLAN[1], st.SPEC_SHA256, st.BASE))
    tree = ast.parse((REPO / "experiments/jepa_gaussian_state.py").read_bytes())
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert mods <= {"ast", "hashlib", "json", "os", "re", "tempfile", "datetime", "fractions", "math", "pathlib", "yaml"}


def test_seed_registry_matches_b1_and_calibration_rank():
    reg = st.seed_registry(st.load_config(CONFIG), "pilot")
    assert reg["count"] == 1372
    assert reg["purposes"] == ["comparators", "delta", "network", "no_coupling", "path"]
    primary = st.model_seed_keys("pilot", 0, 1, "primary")
    control = st.model_seed_keys("pilot", 0, 1, "no_coupling")
    assert set(primary) == set(control) == {"init", "batches", "train_masks", "eval_masks"}
    keys = [*primary.values(), *control.values(), ["pilot", "path", "CAL", 0, 198],
            ["pilot", "delta", "ALT", data.FAMILIES[3], 0, 49]]
    assert len({tuple(key) for key in keys}) == len(keys)
    for key in keys:
        assert st._entropy(2026120902, key) == struct.pack("<8I", *data.seed_words(2026120902, *key)[2:]).hex()
    assert (st.calibration_rank(199, .05), st.calibration_rank(19, .05), st.calibration_rank(8, .05)) == (9, 0, None)


def _pilot(repo, budget=BUDGET):
    desc = _qual(repo)
    config = {**desc["config"], "pilot_budget": budget}
    return {**desc, "mode": "pilot", "config": config, "sizes": config["modes"]["pilot"]}


def _go(desc, **change):
    go = {"schema": st.GO, "decision": "GO", "design_id": st.design_id(desc), "budget": desc["config"]["pilot_budget"],
          "alt_on_null_failed": False, "signatory": "researcher", "date": "2026-12-10", "proof": "sig:abc",
          "resume": True, **{k: desc[k] for k in st.BOUND}, **change}
    return (st.canon(go) + "\n").encode()


def _reg(desc, raw):
    return {"design_id": st.design_id(desc), "sha256": st.sha256(raw)}


def test_registered_go_authorizes(repo):
    desc = _pilot(repo)
    raw = _go(desc)
    grant = st.authorize_pilot(desc, raw, _reg(desc, raw))
    assert grant == {"design_id": st.design_id(desc), "go_sha256": st.sha256(raw), "resume": True,
                     "alt_on_null_failed": False, "budget": BUDGET}


@pytest.mark.parametrize("change", [
    {"decision": "NO_GO"}, {"signatory": "Codex"}, {"signatory": ""}, {"proof": " "}, {"date": "today"}, {"date": "2026-02-31"},
    {"resume": "yes"}, {"alt_on_null_failed": True}, {"plan_sha256": "0" * 64}, {"environment_id": "0" * 64},
    {"sources_sha256": "0" * 64}, {"budget": {**BUDGET, "gpus": 1}}, {"design_id": "f" * 64}, {"extra": 1}])
def test_forged_go_refused(repo, change):
    desc = _pilot(repo)
    raw = _go(desc, **change)
    with pytest.raises(st.AuthorizationRefused):
        st.authorize_pilot(desc, raw, _reg(desc, raw))


def test_unregistered_noncanonical_or_unbudgeted_refused(repo):
    desc, did = _pilot(repo), st.design_id(_pilot(repo))
    raw, nulls = _go(desc), _pilot(repo, None)
    spaced = raw.replace(b"\n", b" \n")
    nan = raw.replace(b'"cpu_seconds":3600.0', b'"cpu_seconds":NaN')
    for d, r, reg in [(desc, raw, None), (desc, raw, {"design_id": did, "sha256": "0" * 64}),
                      (desc, raw, {"design_id": "0" * 64, "sha256": st.sha256(raw)}), (desc, spaced, _reg(desc, spaced)),
                      (desc, nan, _reg(desc, nan)), (nulls, _go(nulls), _reg(nulls, _go(nulls))),
                      (_qual(repo), raw, _reg(_qual(repo), raw))]:
        with pytest.raises(st.AuthorizationRefused):
            st.authorize_pilot(d, r, reg)


def test_coordination_entry_contract():
    doc = {"schema": "jepa-coordination/1", "status": "COORD_READY", "base_commit": st.BASE,
           "j_worktree": "/w", "j_branch": "b", "data_permissions": {"scientific_go_j": None, "J_real_inputs": False}}
    with pytest.raises(st.AuthorizationRefused):
        st.registered_go(json.dumps(doc).encode(), worktree="/w", branch="b")
    doc["data_permissions"]["scientific_go_j"] = entry = {"design_id": "a" * 64, "sha256": "b" * 64}
    assert st.registered_go(json.dumps(doc).encode(), worktree="/w", branch="b") == entry
    with pytest.raises(st.AuthorizationRefused):
        st.registered_go(json.dumps(doc).encode(), worktree="/x", branch="b")
    doc["data_permissions"]["J_real_inputs"] = True
    with pytest.raises(st.AuthorizationRefused):
        st.registered_go(json.dumps(doc).encode(), worktree="/w", branch="b")


def _three(root):
    st.open_stage(root, DESC, resume=False)
    return [st.commit_phase(root, DESC, p, {"a.bin": p.encode(), "b.json": b"{}"}, meta={"i": i})
            for i, p in enumerate(st.PHASES[:3])]


def test_phase_chain_is_run_independent_and_replayable(tmp_path):
    a = _three(tmp_path / "a")
    assert a == _three(tmp_path / "b") and len(set(a)) == 3
    assert st.open_stage(tmp_path / "a", DESC, resume=True) == list(zip(st.PHASES[:3], a))
    digest, manifest, files = st.read_phase(tmp_path / "a", DESC, "READOUT", ["a.bin"])
    assert (digest, manifest["previous"], files) == (a[1], a[0], {"a.bin": b"READOUT"})


def test_collisions_and_order(tmp_path):
    root = tmp_path / "s"
    _three(root)
    for call, error in [(lambda: st.open_stage(root, DESC, resume=False), st.StageCollision),
                        (lambda: st.open_stage(root, OTHER, resume=True), st.StageCollision),
                        (lambda: st.commit_phase(root, DESC, "TRAIN", {"a.bin": b""}), st.StageCollision),
                        (lambda: st.commit_phase(root, DESC, "HOLD", {"a.bin": b""}), st.StageGap),
                        (lambda: st.read_phase(root, DESC, "TRAIN", ["../a.bin"]), ValueError)]:
        with pytest.raises(error):
            call()
    with pytest.raises(st.StageCollision):
        st.open_stage(tmp_path / "missing", DESC, resume=True)
    (tmp_path / "foreign").mkdir()
    (tmp_path / "foreign" / "x").write_bytes(b"")
    with pytest.raises(st.StageCollision):
        st.open_stage(tmp_path / "foreign", DESC, resume=True)


@pytest.mark.parametrize("name", ["../x", "a/b", "manifest.json", ".hidden", ""])
def test_unsafe_names_refused(tmp_path, name):
    st.open_stage(tmp_path / "s", DESC, resume=False)
    with pytest.raises(ValueError):
        st.commit_phase(tmp_path / "s", DESC, "TRAIN", {name: b"x"})
    assert not (tmp_path / "s" / "TRAIN").exists()


@pytest.mark.parametrize("damage", ["payload", "manifest", "extra", "missing", "symlink", "design", "gap", "foreign"])
def test_corruption_halts(tmp_path, damage):
    root = tmp_path / "s"
    _three(root)
    phase = root / "READOUT"
    if damage == "payload":
        (phase / "a.bin").write_bytes(b"READOUX")
    elif damage == "manifest":
        (phase / "manifest.json").write_bytes((phase / "manifest.json").read_bytes()[:-2])
    elif damage == "extra":
        (phase / "c.bin").write_bytes(b"")
    elif damage == "missing":
        (phase / "b.json").unlink()
    elif damage == "symlink":
        (phase / "a.bin").unlink()
        (phase / "a.bin").symlink_to(tmp_path / "elsewhere")
    elif damage == "design":
        (root / "design.json").write_bytes(b"{")
    elif damage == "gap":
        shutil.rmtree(root / "TRAIN")
    else:
        (root / "notes.txt").write_bytes(b"")
    with pytest.raises(st.StageCorrupt):
        st.open_stage(root, DESC, resume=True)


def test_crash_never_publishes_and_trailing_phase_resumes(tmp_path, monkeypatch):
    root = tmp_path / "s"
    _three(root)

    def crash(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(st.os, "rename", crash)
    with pytest.raises(KeyboardInterrupt):
        st.commit_phase(root, DESC, "CAL", {"a.bin": b"CAL"})
    monkeypatch.undo()
    assert [p for p, _ in st.open_stage(root, DESC, resume=True)] == list(st.PHASES[:3])
    digest = st.commit_phase(root, DESC, "CAL", {"a.bin": b"CAL"})
    assert st.open_stage(root, DESC, resume=True)[-1] == ("CAL", digest)
