import ast
import io
import json
from pathlib import Path

import pandas as pd
import pytest

from experiments import jepa_gaussian as cli
from experiments import jepa_gaussian_export as ex
from experiments import jepa_gaussian_state as state

CELL, OTHER, PAIR, FAM = "JEPA_ODD8_FULL", "PCA_COMMON8_FULL", "JEPA_PCA_FULL", "F0_ISOTROPIC_RESIDUAL"
UP = {"checkpoint": "a" * 64, "readout_sha256": "c" * 64}
IDS = {CELL: "d" * 64, OTHER: "e" * 64}
PROFILE = b'{"cpu_seconds":1,"schema":"jepa_gaussian/resource_profile/1"}\n'


def _desc(mode="qualification", budget=None):
    return {"schema": state.DESIGN, "mode": mode, "config": {"pilot_budget": budget}}


def _paths(n, fam=None):
    return {"paths": [{"family": fam, "path_id": i, "traj_sha": f"{i:064x}"} for i in range(n)]}


def _docs(degenerate=False):
    null = {"n": 19, "k": 0, "fpr": 0.0, "cp_lo": 0.0, "cp_hi": 0.14, "tail": 0.05, "limit": 0.06, "status": "NULL_VALIDATED"}
    alt = {"n": 4, "horizon": 2, "hits": 2, "censored": 2, "detection_rate": 0.5, "rmst": 1.5, "curve": [0.25, 0.5]}
    contrast = {"n": 1, "horizon": 2, "mean_diff": 0.0, "sd_diff": None, "ci_lo": None, "ci_hi": None, "ci_defined": False}
    docs = {
        "TRAIN": {"status": "COMPLETE", "checkpoints": {a: a[0] * 64 for a in ("primary", "no_coupling")},
                  "runs": {a: {"arm": a, "stopped_epoch": 2} for a in cli.ARMS},
                  "controls": {a: {"latent": {"gain": 0.5}, "odd_even": {"rank": [3, 2]}, "mkt": None} for a in cli.ARMS},
                  "training_metrics": {a: {"history": [{"epoch": 1, "loss": 1.0, "valid": []},
                                                          {"epoch": 2, "loss": 0.5, "valid": 1.5}]}
                                       for a in cli.ARMS},
                  "coupling_readable": False},
        "READOUT": {"status": "COMPLETE", "readout": {
            "readout_sha256": "c" * 64, "diagnostics": {"JEPA_ODD8": {"rankme": None, "std": [1.0, 2.0]}}}},
        "DEV": {"status": "COMPLETE", "roles": {"DEV_NULL": _paths(2), "DEV_ALT": _paths(4, FAM)}},
        "CAL": {"status": "RANKED", "record": _paths(19), "calibration_ids": IDS,
                "calibration": {c: {"h": 1.25, "r": 0, "n": 19, "k": 1, "alpha": 0.05, "rule": "GE", "calibration_id": i}
                                for c, i in IDS.items()}},
        "HOLD": {"status": "NULL_VALIDATED", "record": _paths(19), "calibration_ids": IDS,
                 "reports": {"NULL": {"cells": {c: null for c in IDS}, "pairs": {PAIR: {"n": 19, "b10": 0, "b01": 0, "diff": 0.0}}}}},
        "ALT": {"status": "COMPLETE", "null_status": "NULL_VALIDATED", "record": _paths(4, FAM), "calibration_ids": IDS,
                "reports": {FAM: {"cells": {c: alt for c in IDS}, "pairs": {PAIR: contrast}}}},
    }
    if degenerate:
        docs["READOUT"] = {"status": "MODEL_DEGENERATE", "reason": "flat readout"}
        docs.update({p: {"status": "SKIPPED", "reason": "blocked by READOUT MODEL_DEGENERATE"} for p in cli.RUN_PHASES[2:]})
    return docs


def _stage(root, desc, docs):
    state.open_stage(root, desc, resume=False)
    for phase in cli.RUN_PHASES:
        doc = docs[phase] if phase == "TRAIN" else {**docs[phase], "upstream": UP}
        state.commit_phase(root, desc, phase, {"phase.json": cli._blob(doc)}, meta=cli._meta(doc))
    return cli.summary(root, desc)


def _read(root, desc, name):
    raw = state.read_phase(root, desc, "EXPORT", [name])[2][name]
    if name.endswith(".json"):
        return json.loads(raw)
    return pd.read_csv(io.BytesIO(raw), float_precision="round_trip", keep_default_na=False, na_values=["NaN"])


def _stop(phase):
    raise RuntimeError("budget")


def test_nonempty_closure_exports_labeled_tables(tmp_path):
    desc, root = _desc(), tmp_path / "s"
    digest = ex.publish(root, desc, _stage(root, desc, _docs()))
    _, manifest, _ = state.read_phase(root, desc, "EXPORT", ())
    assert set(manifest["files"]) == {*ex.TABLES, "resource_profile.json", "audit.json"}
    assert manifest["meta"]["conclusion"] == "TECHNICAL_QUALIFICATION:COMPLETE_UNDER_NULL_VALIDATED"
    tm = _read(root, desc, "training_metrics.csv")
    assert set(tm[tm.arm == "no_coupling"]["kind"]) == {"epoch", "control", "run"}
    assert tm[(tm.metric == "valid") & (tm.epoch == 1)]["value_type"].tolist() == ["empty_list"] * 2
    assert tm[tm.metric == "mkt"]["value_type"].tolist() == ["null"] * 2
    assert tm[tm.metric == "odd_even.rank"]["coord"].tolist() == [0, 1, 0, 1]
    assert tm[tm.kind == "contrast"]["value_json"].tolist() == ["false"]
    diag = _read(root, desc, "representation_diagnostics.csv")
    assert diag["value_type"].tolist() == ["null", "number", "number"] and set(diag.repr_id) == {"JEPA_ODD8"}
    cal = _read(root, desc, "calibration.csv")
    assert cal["calibration_id"].tolist() == [IDS[CELL], IDS[OTHER]] and cal["order_index"].isna().all()
    nulls, pairs = _read(root, desc, "null_checks.csv"), _read(root, desc, "null_pairs.csv")
    assert nulls["policy_id"].tolist() == ["FULL", "FULL"] and pairs["right_cell"].tolist() == [OTHER]
    assert pairs["tango_lo"].isna().all()
    con, curves = _read(root, desc, "alt_contrasts.csv"), _read(root, desc, "detection_curves.csv")
    assert con["family"].tolist() == [FAM] and con["sd_diff"].isna().all() and not con["ci_defined"][0]
    assert curves.groupby("cell")["day"].apply(list).to_dict() == {CELL: [1, 2], OTHER: [1, 2]}
    assert _read(root, desc, "alt_metrics.csv")["censored"].tolist() == [2, 2]
    assert _read(root, desc, "issues.csv")["issue_id"].tolist() == ["EXPORT:" + ex.NOT_MEASURED]
    audit = _read(root, desc, "audit.json")
    assert audit["path_counts"]["ALT"] == {FAM: 4} and audit["upstream"]["calibration_ids"] == IDS
    assert audit["tables"]["null_pairs.csv"]["cells"] == len(ex.TABLES["null_pairs.csv"])
    assert digest == cli.summary(root, desc)["phases"][-1]["digest"]


def test_terminal_exports_empty_schemas_and_reasons(tmp_path):
    desc, root = _desc(), tmp_path / "t"
    ex.publish(root, desc, _stage(root, desc, _docs(degenerate=True)))
    for name in ex.TABLES:
        if name not in ("training_metrics.csv", "issues.csv"):
            frame = _read(root, desc, name)
            assert list(frame.columns) == ex.TABLES[name] and frame.empty
    issues = _read(root, desc, "issues.csv")
    assert issues["status"].tolist() == ["MODEL_DEGENERATE", *["SKIPPED"] * 4, ex.NOT_MEASURED]
    assert issues["reason"][0] == "flat readout" and issues["kind"][1] == "skipped"
    assert _read(root, desc, "audit.json")["technical_conclusion"] == "TECHNICAL_QUALIFICATION:BLOCKED_MODEL_DEGENERATE"
    assert set(cli.ARMS) <= set(_read(root, desc, "training_metrics.csv")["arm"])


def test_pilot_profile_is_bound_to_the_budget(tmp_path):
    budget = {"cpu_seconds": 1, "wall_seconds": 1, "ram_bytes": 1, "disk_bytes": 1, "cpu_jobs": 1, "gpus": 0,
              "profile_sha256": state.sha256(PROFILE)}
    desc, root = _desc("pilot", budget), tmp_path / "p"
    out = _stage(root, desc, _docs())
    for bad in (None, PROFILE + b" ", b"[]"):
        with pytest.raises(cli.Refused):
            ex.publish(root, desc, out, profile_bytes=bad)
    assert sorted(p.name for p in root.iterdir()) == sorted([*cli.RUN_PHASES, "design.json"])
    ex.publish(root, desc, out, profile_bytes=PROFILE)
    assert state.read_phase(root, desc, "EXPORT", ["resource_profile.json"])[2]["resource_profile.json"] == PROFILE
    qual, qroot = _desc(), tmp_path / "q"
    with pytest.raises(cli.Refused):
        ex.publish(qroot, qual, _stage(qroot, qual, _docs()), profile_bytes=PROFILE)


def test_resume_is_byte_identical_and_corruption_or_drift_fails(monkeypatch, tmp_path):
    desc, root = _desc(), tmp_path / "r"
    out = _stage(root, desc, _docs())
    with pytest.raises(RuntimeError, match="budget"):
        ex.publish(root, desc, out, guard=_stop)
    assert not (root / "EXPORT").exists()
    first = ex.publish(root, desc, out)
    assert not [p for p in root.iterdir() if p.name.startswith(".tmp-")]
    again = cli.summary(root, desc)
    assert ex.publish(root, desc, again, guard=_stop) == first
    with pytest.raises(state.StageGap):
        ex.publish(root, desc, out)
    monkeypatch.setattr(ex, "NOT_MEASURED", "OTHER_MARKER")
    with pytest.raises(state.StageCorrupt):
        ex.publish(root, desc, again)
    monkeypatch.undo()
    audit = root / "EXPORT" / "audit.json"
    audit.write_bytes(audit.read_bytes().replace(b"TECHNICAL", b"TECHNICAX"))
    with pytest.raises(state.StageCorrupt):
        ex.publish(root, desc, again)


def test_export_requires_alt_marker_and_imports_no_torch(tmp_path):
    desc, root = _desc(), tmp_path / "m"
    state.open_stage(root, desc, resume=False)
    with pytest.raises(state.StageGap):
        ex.publish(root, desc, cli.summary(root, desc))
    assert [p.name for p in root.iterdir()] == ["design.json"]
    tree = ast.parse(Path(ex.__file__).read_text())
    mods = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    mods |= {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not any("torch" in m for m in mods)
