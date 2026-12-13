import hashlib
import io
import json
import math
import os
import subprocess
import sys
from fractions import Fraction

import numpy as np
import pandas as pd
import pytest
from scipy.linalg import hadamard
from scipy.stats import norm

from experiments import jr_gaussian as jr
from experiments import jr_gaussian_eval as ev
from experiments import jr_gaussian_export as ex
from experiments import jr_gaussian_state as st
from tools.ops import jr_audit as audit


BASE = "49ef98eff7201d418b484ef4ba1d16073174495a"
DESIGN = "1" * 64
ALPHA = Fraction(1, 20)
PRIMARY = ("JEPA_REPAIRED8_FULL", "PCA_COMMON8_FULL")


def canonical(doc):
    return (json.dumps(doc, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def blocked_io(*args, **kwargs):
    raise AssertionError("authority refusal or independent witness reached the guarded implementation")


def description(sources=None):
    scope = {
        "base": BASE, "technical_design_id": DESIGN, "plan_sha256": "2" * 64, "spec_sha256": "3" * 64,
        "sources": sources or {"experiments/fixture.py": "4" * 64}, "roles": ["QUAL_TRAIN", "QUAL_CHECK"],
        "budget": {"cpu_jobs": 1, "cpu_seconds_total": 60, "wall_seconds_total": 60, "wall_seconds_per_unit": 60,
                   "ram_bytes": 2**30, "disk_bytes_total": 2**30, "gpus": 0},
        "parent": None, "resume": False, "review_id": "jr02-fixture", "run_id": "r1",
    }
    return jr.describe(b"scope: QUAL_ONLY\n", scope, {"device": "cpu", "route": "C00_JR_LOCAL_CPU", "threads": 1})


def authority(desc, **overrides):
    go = {
        "schema": "jepa_gaussian_repair/go/1", "kind": "JR02_TECHNICAL_GO", "decision": "GO",
        "identity_class": "TECHNICAL_QUAL_ONLY", "design_id": DESIGN, "descriptor_sha256": DESIGN,
        "base_commit": BASE, "authority": "Written technical fixture authorization", "plan_sha256": "2" * 64,
        "spec_sha256": "3" * 64, "host_and_device": {"device": "cpu", "route": "C00_JR_LOCAL_CPU", "threads_per_worker": 1},
        "scope": {"allowed_roles": ["QUAL_TRAIN", "QUAL_CHECK"]}, "budget": desc["budget"], **overrides,
    }
    raw = canonical(go)
    return raw, {
        "status": "REGISTERED_JR02_TECHNICAL_GO", "go_sha256": hashlib.sha256(raw).hexdigest(),
        "design_id": DESIGN, "writer_thread": "C", "worktree": None,
    }


@pytest.mark.parametrize("case", ("absent", "unsigned", "wrong_design", "gpu", "scientific_role", "unregistered"))
def test_jr_go_refusal_before_io(case, monkeypatch):
    desc = description()
    options = {
        "unsigned": {"decision": "PROPOSED_NOT_GRANTED", "authority": ""},
        "wrong_design": {"design_id": "0" * 64},
        "gpu": {"host_and_device": {"device": "cuda:0", "route": "C00_JR_LOCAL_CPU", "threads_per_worker": 1}},
        "scientific_role": {"scope": {"allowed_roles": ["CAL"]}},
    }.get(case, {})
    raw, registry = authority(desc, **options)
    if case == "absent":
        raw = None
    if case == "unregistered":
        registry["status"] = "PROPOSED_NOT_GRANTED"
    monkeypatch.setattr(os, "open", blocked_io)
    monkeypatch.setattr(os, "mkdir", blocked_io)
    with pytest.raises(st.AuthorityRefused):
        jr.authorize(desc, raw, registry)


def test_jr_role_and_source_inventory():
    assert jr.phase_grant("QUAL", "QUAL_TRAIN") == ("QUAL", "QUAL_TRAIN")
    assert jr.phase_grant("PROFILE", "QUAL_PROFILE") == ("QUAL", "QUAL_PROFILE")
    for pair in (("QUAL", "HOLD"), ("PROFILE", "QUAL_TRAIN"), ("CAL", "QUAL_CHECK"), ("QUAL", "QUAL_PROFILE")):
        with pytest.raises(st.AuthorityRefused):
            jr.phase_grant(*pair)
    desc = description()
    assert canonical(description()) == canonical(desc)
    assert desc["technical_design_id"] == DESIGN
    assert not {"go_sha256", "authority", "realization_id"} & set(desc)
    with pytest.raises(st.AuthorityRefused):
        description({"results/jr_gaussian/archive/foreign.py": "5" * 64})
    subprocess.run([sys.executable, "-B", "-c",
                    "import sys, experiments.jr_gaussian; assert 'torch' not in sys.modules"],
                   check=True)


def test_jr_verified_source_drift(tmp_path, monkeypatch):
    src = tmp_path / "experiments" / "fixture.py"
    src.parent.mkdir()
    src.write_bytes(b"fixture = 1\n")
    desc = description({"experiments/fixture.py": hashlib.sha256(src.read_bytes()).hexdigest()})
    raw, registry = authority(desc)
    registry["worktree"] = str(tmp_path)
    monkeypatch.setattr(os, "mkdir", blocked_io)
    jr.authorize(desc, raw, registry)
    src.write_bytes(b"fixture = 2\n")
    with pytest.raises(st.AuthorityRefused, match="drift"):
        jr.authorize(desc, raw, registry)


def covariance_rows(eigen, center=1024.):
    basis = hadamard(4).astype(float) / 2
    directions = hadamard(8)[:, 1:5].astype(float)
    return center + (directions * np.sqrt(7 * np.array(eigen) / 8)) @ basis.T


def identity_readout(d=8):
    axes = np.eye(d) * math.sqrt((2*d - 1) / 2)
    return ev.fit_readout(np.vstack((axes, -axes)), "D0", floor=1e-8)


def test_jr_readout_spectrum_and_rotation():
    rows = covariance_rows([8, 4, 2, 1])
    p = ev.fit_readout(rows, "D1", floor=1e-8)
    np.testing.assert_allclose(p["report"]["lambda_C"], [8, 4, 2, 1], atol=1e-9, rtol=0)
    np.testing.assert_allclose(p["report"]["lambda_R"], np.array([8., 4., 2., 1.])/3.75, atol=1e-9, rtol=0)
    np.testing.assert_allclose(p["center"], 1024., atol=1e-12, rtol=0)
    zca = p["W"] * np.asarray(p["report"]["sd"])
    np.testing.assert_allclose(zca, zca.T, atol=1e-12, rtol=0)
    assert ev.check_readout(p, rows)["status"] == "PASS"
    assert ev.check_readout(p, rows + .5)["status"] == "FAIL"
    adverse = covariance_rows([1., 1., 1., 1e-5])
    with pytest.raises(ev.NumericUnsafe):
        ev.fit_readout(adverse, "D1", floor=1e-8)
    assert ev.fit_readout(adverse, "D2", floor=1e-8)["eta"] == .01
    low_rank = ev.fit_readout(covariance_rows([8., 4., 0., 0.]), "D3", floor=1e-8)
    assert low_rank["k"] == 2 and low_rank["W"].shape == (2, 4)
    p0 = ev.fit_readout(rows, "D0", floor=1e-8)
    assert p["fit_rows_sha256"] == p0["fit_rows_sha256"] and p["readout_id"] != p0["readout_id"]
    y = np.zeros((1, 32, 8))
    y[0, 3:, 0] = 2.
    rotation = hadamard(8) / math.sqrt(8)
    ref = identity_readout()
    full = [ev.scan(scores, ref, "FULL", threshold=None)["W"] for scores in (y, y @ rotation)]
    np.testing.assert_allclose(full[0], full[1], rtol=1e-10, atol=1e-10)
    info = [ev.scan(scores, ref, "INFO", threshold=None)["W"] for scores in (y, y @ rotation)]
    assert np.abs(info[0] - info[1]).max() > 1e-3


def test_jr_daily_loss_and_paired_bootstrap():
    assert ev._day_mean([1., 1., 1., 4.], np.array([0, 0, 0, 1])) == (2.5, "COMPUTED")
    value, status = ev._day_mean([], np.array([], dtype=np.int64))
    assert math.isnan(value) and status != "COMPUTED"
    left = np.array([3, -1, 32, 7, -1, 12])
    right = np.array([5, -1, -1, 7, 30, 12])
    words = [2026121001, 900, 901]
    outcome = ev._paired_bootstrap(left, right, 32, words, B=128)
    again = ev._paired_bootstrap(left, right, 32, words, B=128)
    want = np.mean(np.where(left == -1, 32, left) - np.where(right == -1, 32, right))
    assert outcome["estimate"] == want
    assert np.array_equal(outcome["reps"], again["reps"])
    assert np.all(ev._paired_bootstrap(left, left, 32, words, B=128)["reps"] == 0.)
    assert ev._alt_cell(np.array([32]), 32)["censored"] == 0
    assert ev._alt_cell(np.array([-1]), 32)["censored"] == 1


def test_jr_rank_cp_tango_boundaries():
    assert ev.calibrate(np.arange(18, dtype=np.float64), ALPHA)["status"] == "INSUFFICIENT_CALIBRATION"
    for n, r, index in ((19, 0, 18), (199, 9, 189), (10000, 499, 9500)):
        scores = np.arange(n, dtype=np.float64)
        report = ev.calibrate(scores, ALPHA)
        assert report["status"] == "CALIBRATED"
        assert (report["r"], report["order_index"], report["order_stat"]) == (r, index, float(index))
        assert report["threshold"] == np.nextafter(float(index), np.inf)
        assert audit.rank_witness(scores.tolist()) == (r, index, float(index), report["threshold"])
    assert ev.calibrate(np.ones(19), ALPHA)["alarms"] == 0
    assert ev._k_bounds(399) == (15, 33)
    statuses = ("NULL_VALIDATED", "NULL_INCONCLUSIVE", "NULL_INCONCLUSIVE", "NULL_FAILED")
    assert tuple(ev._cp_status(k, 399)[2] for k in (15, 16, 32, 33)) == statuses
    width = norm.isf(.05)**2 / (399 + norm.isf(.05)**2)
    np.testing.assert_allclose(ev.tango_interval(0, 0, 399, .05), (-width, width), atol=1e-13)


def paired_records(phase, left, right, overlap):
    n = 2000
    hits = (np.arange(n) < left, (np.arange(n) < overlap)
            | ((np.arange(n) >= left) & (np.arange(n) < left + right - overlap)))
    cells = {
        cell: {"first": np.where(hit, 32, -1).astype(np.int64), "maxima": np.where(hit, 2., 0.),
               "threshold": 1.5, "calibration_id": cell.lower()}
        for cell, hit in zip(PRIMARY, hits, strict=True)
    }
    return {"phase": phase, "n": n, "cells": cells, "pairs": [PRIMARY],
            "plan": {"n_hold": n, "stop": False, "confirmatory": True}}


def attach_calibration(records, frozen):
    records["frozen_calibration"] = frozen
    for cell, record in records["cells"].items():
        record["calibration_id"] = frozen["calibration"][cell]["calibration_id"]
    return records


def test_jr_null_plan_and_pre_alt(tmp_path):
    fd = st.open_root(str(tmp_path))
    try:
        frozen = calibration_fixture(fd)
        for counts, status in (((40, 40, 40), "PLANNED"), ((60, 40, 40), "NULL_PLAN_INFEASIBLE"),
                               ((110, 110, 60), "PLAN_CAPPED_EXPECT_INCONCLUSIVE")):
            records = attach_calibration(paired_records("NULL_PLAN", *counts), frozen)
            plan = ev.plan_hold(records, frozen)
            expected = audit.plan_witness(*(records["cells"][cell]["first"] for cell in PRIMARY))
            assert (plan["status"], plan["n_hold"]) == expected and plan["status"] == status
        with pytest.raises(st.AuthorityRefused):
            ev.plan_hold(paired_records("HOLD", 40, 40, 40), frozen)
        hold = attach_calibration(paired_records("HOLD", 200, 1, 0), frozen)
        allowed = ev.AltGrant(frozenset({"DESCRIPTIVE_ONLY_UNDER_NULL_INCONCLUSIVE", "COMMON_NOMINAL_ALPHA_ONLY"}))
        assert ev.pre_alt(hold, allowed)["status"] == "BLOCKED_NULL_FAILED"
        assert audit.pre_alt_witness(hold, allowed.permissions)["status"] == "BLOCKED_NULL_FAILED"
        hold["cells"][PRIMARY[0]]["maxima"][0] = 0.
        with pytest.raises(st.StageCorrupt):
            ev.pre_alt(hold, allowed)
    finally:
        os.close(fd)


@pytest.mark.parametrize("policy", ("FULL", "INFO"))
def test_jr_scan_scalar_and_predictable(policy, monkeypatch):
    x = np.zeros((2, 130, 8))
    x[0, 15:, 0], x[1, 80:, 2] = 1.4, 2.
    p = identity_readout()
    got = ev.scan(x, p, policy, threshold=1.5)
    transformed = (x - p["center"]) @ p["W"].T
    with monkeypatch.context() as patch:
        patch.setattr(ev, "scan", blocked_io)
        oracle = audit.scan_witness(transformed.tolist(), got["cost"], window=128, s2=ev.S2,
                                    policy=policy, threshold=1.5)
    np.testing.assert_allclose([row["W"] for row in oracle], got["W"], rtol=1e-10, atol=1e-10)
    np.testing.assert_array_equal([row["mask"] for row in oracle], got["mask"])
    np.testing.assert_array_equal([row["first"] for row in oracle], got["first"])
    poisoned = x.copy()
    poisoned[:, 65:, 3] += 50.
    result = ev.scan(poisoned, p, policy, threshold=1.5)
    np.testing.assert_array_equal(got["mask"][:, :66], result["mask"][:, :66])
    np.testing.assert_array_equal(got["W"][:, :65], result["W"][:, :65])
    if policy == "INFO":
        assert (got["mask"][:, 66:] != result["mask"][:, 66:]).any()


@pytest.mark.parametrize("policy", ("FULL", "INFO"))
def test_jr_scan_partition_and_last_hit(policy):
    p = identity_readout()
    x = np.zeros((2, 32, 8))
    x[0, -1, 0] = 40.
    got = ev.scan(x, p, policy, threshold=None)
    h = float(got["W"][0, -1])
    assert np.max(got["W"][0, :-1]) < h
    assert ev.scan(x, p, policy, threshold=h)["first"].tolist() == [32, -1]
    assert ev.scan(x, p, policy, threshold=float(np.nextafter(h, np.inf)))["first"].tolist() == [-1, -1]
    split = np.concatenate([ev.scan(part, p, policy, threshold=None)["W"] for part in np.split(x, 2)])
    np.testing.assert_allclose(split, got["W"], rtol=1e-10, atol=1e-10)


def test_jr_export_schema_roundtrip():
    name = "issues.csv"
    common = {"design_id": DESIGN, "phase_id": "QUAL", "stage": "QUAL", "unit": "u", "severity": "info"}
    rows = [{**common, "code": "B", "detail": "second"}, {**common, "code": "A", "detail": "first"}]
    payload = ex.table_bytes(name, rows)
    assert payload == ex.table_bytes(name, rows[::-1])
    assert payload.decode().splitlines()[0] == ",".join(ex.columns(name))
    frame = pd.read_csv(io.BytesIO(payload), float_precision="round_trip", keep_default_na=False)
    assert frame["code"].tolist() == ["A", "B"]
    with pytest.raises(ValueError):
        ex.table_bytes(name, rows + rows[:1])
    for raw in (b'{"x":1,"x":2}\n', b'{"x":NaN}\n', b'{"x":1e400}\n', b'{"x": 1}\n'):
        with pytest.raises(st.StageCorrupt):
            st.loads(raw)


def test_jr_publish_path_caps_and_lineage(tmp_path, monkeypatch):
    (tmp_path / "solo").write_bytes(b"safe")
    (tmp_path / "alias").symlink_to("solo")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "item").write_bytes(b"data")
    (tmp_path / "dirlink").symlink_to("sub", target_is_directory=True)
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        assert st.read_regular(fd, "solo", 4) == b"safe"
        for path in ("alias", "dirlink/item", "../solo", "/etc/hosts", "sub//item"):
            with pytest.raises(st.PathRefused):
                st.read_regular(fd, path, 4)
        with pytest.raises(st.PathRefused):
            st.read_regular(fd, "solo", 3)
        with pytest.raises(st.StageGap):
            st.commit_phase(fd, "JR02", "PROFILE", {"profile.json": ("json", canonical({"profile": True}))},
                            design_id=DESIGN, upstream={"parent_sha256": None})
    finally:
        os.close(fd)
    assert st.in_qual("logs/jepa-gaussian-repair/qual/review/run")
    assert not st.in_qual("results/jr_gaussian/review/run")
    rows = [{"design_id": DESIGN, "phase_id": "QUAL", "stage": "QUAL", "unit": "u",
             "severity": "info", "code": "A", "detail": "checked"}]
    content = ex.table_bytes("issues.csv", rows)
    monkeypatch.setattr(st, "PUBLISH_CAP", len(content))
    with pytest.raises(st.PathRefused):
        ex.table_bytes("issues.csv", rows)


def _export_fixture(tmp_path, tables, files, sources):
    rel = "logs/jepa-gaussian-repair/qual/review/run"
    root = st.open_root(str(tmp_path))
    stage = st.open_qual(root, rel, create=True)
    try:
        parent = None
        for phase, payloads in (
            ("DESCRIBE", {"descriptor.json": ("fixture", b"{}\n")}),
            ("QUAL", files),
            ("PROFILE", {"profile.json": ("fixture", b"{}\n")}),
            ("AUDIT", {"audit.json": ("fixture", canonical({"tables": tables, "sources": sources}))}),
        ):
            parent = st.commit_phase(stage, "JR02", phase, payloads, design_id=DESIGN,
                                     upstream={"parent_sha256": parent})

        class Guard:
            def __call__(self, phase):
                assert phase == "EXPORT"

            def reserve(self, phase, size):
                assert phase == "EXPORT" and size > 0

        ex.export(ex.QualStage(root, rel, DESIGN), Guard())
        return tmp_path / rel / "EXPORT"
    finally:
        os.close(stage)
        os.close(root)


@pytest.mark.parametrize("case", ("family-alias", "source-schema", "null-status", "null-interval", "null-pair", "unbound-issue"))
def test_audit10_export_refuses_unbound_or_false_recounts(tmp_path, case):
    common = {"design_id": DESIGN, "phase_id": "AUDIT"}
    inputs = {"first": [4, -1, 8], "horizon": 8, "null_qualification": "FIXTURE"}
    name = "alt_metrics.csv"
    row = {**common, "family": "F0", "cell": "C", "n": 3, "hits": 2, "censored": 1,
           "rmst": 20 / 3, "rate": 2 / 3, "status": "COMPUTED", "null_qualification": "FIXTURE"}
    rows = [row]
    if case == "family-alias":
        rows.append({**row, "family": "F2"})
    if case in ("null-status", "null-interval"):
        name = "null_checks.csv"
        lo, hi, status = ev._cp_status(2, 3)
        rows = [{**common, "cell": "C", "n": 3, "k": 2, "fpr": 2 / 3, "cp_lo": lo,
                 "cp_hi": .01 if case == "null-interval" else hi, "limit": .06,
                 "status": "NULL_VALIDATED" if case == "null-status" else status}]
    if case == "null-pair":
        name = "null_pairs.csv"
        rows = [{**common, "left_cell": "A", "right_cell": "B", "left_calibration_id": "A1",
                 "right_calibration_id": "B1", "n": 3, "b10": 0, "b01": 0, "diff": 0.,
                 "lo": -.001, "hi": .001, "margin": .01, "equiv": True, "status": "COMPUTED"}]
        inputs = {"left_first": [4, -1, 8], "right_first": [-1, 2, 8], "horizon": 8}
    if case == "unbound-issue":
        name = "issues.csv"
        rows = [{**common, "stage": "QUAL", "unit": "C", "code": "U", "severity": "INFO", "detail": "fixture"}]
    files, bindings = {}, []
    key = [rows[0].get(col) for col in ex.COMMON + ex.TABLES[name][0]]
    schema = "wrong-schema" if case == "source-schema" else f"jr02/recount/{name}/1"
    files = {"first.json": (schema, canonical({"key": key, "inputs": inputs}))}
    if case != "unbound-issue":
        bindings = [{"key": [row.get(col) for col in ex.COMMON + ex.TABLES[name][0]], "path": "QUAL/first.json"}
                    for row in rows]
    with pytest.raises(st.StageCorrupt):
        _export_fixture(tmp_path, {name: rows}, files, {name: bindings})


def test_audit10_export_recounts_two_families_and_two_null_tables(tmp_path):
    from scipy.stats import beta

    common = {"design_id": DESIGN, "phase_id": "AUDIT"}
    left, right = [4, -1, 8], [-1, 2, 8]
    alt = [{**common, "family": family, "cell": "C", "n": 3, "hits": 2, "censored": 1,
            "rmst": average, "rate": 2 / 3, "status": "COMPUTED", "null_qualification": "FIXTURE"}
           for family, average in (("F0", 20 / 3), ("F2", 4.))]
    cp_lo, cp_hi = float(beta.ppf(.05, 2, 2)), float(beta.ppf(.95, 3, 1))
    null = {**common, "cell": "C", "n": 3, "k": 2, "fpr": 2 / 3, "cp_lo": cp_lo,
            "cp_hi": cp_hi, "limit": .06, "status": "NULL_FAILED"}
    lo, hi = ev.tango_interval(1, 1, 3, .05)
    pair = {**common, "left_cell": "A", "right_cell": "B", "left_calibration_id": "A1",
            "right_calibration_id": "B1", "n": 3, "b10": 1, "b01": 1, "diff": 0.,
            "lo": lo, "hi": hi, "margin": .01, "equiv": False, "status": "COMPUTED"}
    tables = {"alt_metrics.csv": alt, "null_checks.csv": [null], "null_pairs.csv": [pair]}
    inputs = {
        "alt_metrics.csv": [{"first": first, "horizon": 8, "null_qualification": "FIXTURE"} for first in (left, [2, 2, -1])],
        "null_checks.csv": [{"first": left, "horizon": 8}],
        "null_pairs.csv": [{"left_first": left, "right_first": right, "horizon": 8}],
    }
    sources, files = {}, {}
    for name, rows in tables.items():
        sources[name] = []
        for index, (row, inputs_) in enumerate(zip(rows, inputs[name], strict=True)):
            key = [row.get(column) for column in ex.COMMON + ex.TABLES[name][0]]
            filename = f"{name[:-4]}-{index}.json"
            files[filename] = (f"jr02/recount/{name}/1", canonical({"key": key, "inputs": inputs_}))
            sources[name].append({"key": key, "path": f"QUAL/{filename}"})
    output = _export_fixture(tmp_path, tables, files, sources)
    assert pd.read_csv(output / "alt_metrics.csv", float_precision="round_trip")["rmst"].tolist() == [20 / 3, 4.]
    assert pd.read_csv(output / "null_pairs.csv", float_precision="round_trip")["b10"].tolist() == [1]


def calibration_fixture(root_fd, *, mutation=None):
    maxima = np.r_[np.zeros(18), np.nextafter(1.5, -np.inf)]
    rank = ev.calibrate(maxima, ALPHA)
    files, entries = {}, {}
    for cell in PRIMARY:
        readout_id = "a" * 64 if cell == PRIMARY[0] else "b" * 64
        params = {"design_id": DESIGN, "cell": cell, "readout_id": readout_id, "alpha": [1, 20]}
        identity = st.digest({**params, **{key: rank[key] for key in ("maxima_sha256", "n", "r", "order_index", "threshold")}})
        filename = f"{cell}.json"
        values = maxima.copy()
        if mutation == "maxima" and cell == PRIMARY[0]:
            values[0] = .125
        if mutation == "identity" and cell == PRIMARY[0]:
            identity = "0" * 64
        files[filename] = ("jr02/fixture/calibration/1", canonical({**params, "path_ids": list(range(19)),
                                                                  "maxima": values.tolist()}))
        entries[cell] = {"path": f"QUAL/{filename}", "readout_id": readout_id, "calibration_id": identity,
                         "threshold": rank["threshold"], "alpha": [1, 20]}
    parent = st.commit_phase(root_fd, "JR02", "DESCRIBE", {"descriptor.json": ("fixture", b"{}\n")},
                             design_id=DESIGN, upstream={"parent_sha256": None})
    digest = st.commit_phase(root_fd, "JR02", "QUAL", files, design_id=DESIGN, upstream={"parent_sha256": parent})
    return {"phase": "CAL", "calibration": entries, "permissions": frozenset(),
            "source": {"stage_fd": root_fd, "design_id": DESIGN, "manifest_sha256": digest}}


@pytest.mark.parametrize("mutation", (None, "maxima", "identity", "hold-witness"))
def test_audit10_hold_plan_verifies_sealed_calibration_and_witness(tmp_path, monkeypatch, mutation):
    fd = st.open_root(str(tmp_path))
    try:
        frozen = calibration_fixture(fd, mutation=mutation)
        plan = paired_records("NULL_PLAN", 40, 40, 37)
        hold = paired_records("HOLD", 40, 40, 37)
        hold["frozen_calibration"] = frozen
        for records in (plan, hold):
            for cell, record in records["cells"].items():
                record["calibration_id"] = frozen["calibration"][cell]["calibration_id"]
        expected = audit.plan_witness(*(plan["cells"][cell]["first"] for cell in PRIMARY))
        if mutation == "hold-witness":
            monkeypatch.setattr(audit, "plan_witness", lambda *_: (expected[0], expected[1] + 250))
        if mutation is None:
            observed = ev.plan_hold(plan, frozen)
            assert (observed["status"], observed["n_hold"]) == expected
            assert observed.get("verified_calibration_ids") == {cell: frozen["calibration"][cell]["calibration_id"]
                                                                 for cell in PRIMARY}
            assert ev.pre_alt(hold, ev.AltGrant(frozenset()))["alt"]
        else:
            with pytest.raises(st.StageCorrupt):
                ev.plan_hold(plan, frozen)
            if mutation in ("maxima", "identity"):
                with pytest.raises(st.StageCorrupt):
                    ev.pre_alt(hold, ev.AltGrant(frozenset()))
    finally:
        os.close(fd)
