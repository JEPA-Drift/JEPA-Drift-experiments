import ast
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from experiments import jepa_gaussian_data as data
from experiments import jepa_gaussian_eval as ev
from experiments import jepa_gaussian_run as run
from experiments import jepa_gaussian_state as state

ROOT = Path(__file__).resolve().parents[1]
CFG = state.load_config(ROOT / "configs" / "jepa_gaussian.yaml")
MODE, SEED = "qualification", CFG["seeds"]["root"]
SPEC = CFG["modes"][MODE]


def draw(role, **kw):
    return data.draw_path(data.population(32), SPEC["days"].get(role, SPEC["horizon"]), seed=SEED, mode=MODE,
                          role=role, **kw)


@pytest.fixture(scope="module")
def ga():
    from jepadrift.jepa import ca_tjepa, gaussian_adapter
    ca_tjepa.configure()
    return gaussian_adapter


@pytest.fixture(scope="module")
def primary(ga):
    return run.fit_model(CFG, MODE, arm="primary")


@pytest.fixture(scope="module")
def readout(primary):
    return run.fit_readouts(CFG, MODE, *primary)


@pytest.fixture(scope="module")
def cal(primary, readout):
    return run.score_role(CFG, MODE, "CAL", *primary, readout)


def test_import_boundary_is_torch_free():
    code = "import sys; from experiments import jepa_gaussian_run as r; r.reports; assert 'torch' not in sys.modules"
    subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, check=True, timeout=30,
                   env={**os.environ, "PYTHONPATH": str(ROOT)})
    tree = ast.parse(Path(run.__file__).read_text())
    top = {a.name for n in tree.body if isinstance(n, ast.Import) for a in n.names}
    top |= {f"{n.module}.{a.name}" for n in tree.body if isinstance(n, ast.ImportFrom) for a in n.names}
    assert top == {"copy", "hashlib", "numpy", "experiments.jepa_gaussian_data", "experiments.jepa_gaussian_eval",
                   "experiments.jepa_gaussian_state"}
    assert {f.name for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)
            for n in ast.walk(f) if isinstance(n, (ast.Import, ast.ImportFrom))} == {"_adapter"}


def test_fit_model_binds_seeds_recipe_and_rows(primary):
    net, rec = primary
    keys = state.model_seed_keys(MODE, 0, 1, "primary")
    assert rec["seeds"] == {k: data.seed_words(SEED, *v) for k, v in keys.items()}
    assert rec["run"] == {"mode": MODE, "arm": "primary", "fit_id": 0, "train_seed": 1,
                          "train_sha256": run.sha(draw("REP_TRAIN")[0]), "valid_sha256": run.sha(draw("REP_VALID")[0])}
    assert rec["config"]["train"] == {**CFG["recipe"]["train"], "max_epochs": 2, "batch_days": 64, "patience": 10}
    assert CFG["recipe"]["train"]["max_epochs"] == 200
    fit = rec["training_metrics"]["fit"]
    assert (fit["train_rows"], fit["valid_rows"], fit["batch_sizes"]) == (128, 64, [64, 64]) and fit["epochs_run"] <= 2
    assert rec["provenance"]["rows"]["train"]["x_sha256"] == rec["run"]["train_sha256"]
    assert len(json.dumps(rec, allow_nan=False)) < 200_000 and not any(p.requires_grad for p in net.parameters())


def test_fit_model_draws_only_its_arm_rows(primary, ga, monkeypatch):
    calls, seen, real = [], {}, (data.draw_path, data.no_coupling_rows)
    monkeypatch.setattr(data, "draw_path", lambda *a, **k: calls.append(("path", k["role"])) or real[0](*a, **k))
    monkeypatch.setattr(data, "no_coupling_rows", lambda *a, **k: calls.append(("nc", k["role"])) or real[1](*a, **k))

    def fake(X, tr, va, *, config, seeds):
        seen.update(X=X, tr=tr, va=va, seeds=seeds)
        record = copy.deepcopy({k: v for k, v in primary[1].items() if k != "run"})
        record["seeds"] = seeds
        for role, indices in (("train", tr), ("valid", va)):
            record["provenance"]["rows"][role]["x_sha256"] = run.sha(X[indices])
        return primary[0], record

    monkeypatch.setattr(ga, "train_gaussian", fake)
    _, rec = run.fit_model(CFG, MODE, arm="no_coupling")
    assert calls == [("nc", "REP_TRAIN"), ("nc", "REP_VALID")] and rec["run"]["arm"] == "no_coupling"
    Z = [real[1](data.population(32), n, seed=SEED, mode=MODE, role=r) for n, r in ((128, "REP_TRAIN"), (64, "REP_VALID"))]
    np.testing.assert_array_equal(seen["X"], np.vstack(Z))
    np.testing.assert_array_equal(np.r_[seen["tr"], seen["va"]], np.arange(192))
    assert seen["tr"].size == 128 and rec["run"]["train_sha256"] == run.sha(Z[0])
    assert not {tuple(w) for w in seen["seeds"].values()} & {tuple(w) for w in primary[1]["seeds"].values()}
    calls.clear()
    run.fit_model(CFG, MODE, arm="primary")
    assert calls == [("path", "REP_TRAIN"), ("path", "REP_VALID")]
    with pytest.raises(ValueError):
        run.fit_model(CFG, MODE, arm="control")


def test_readouts_regenerate_train_and_readout_fit_only(primary, readout, ga, monkeypatch):
    Xt, Xr = draw("REP_TRAIN")[0], draw("READOUT_FIT")[0]
    s, b = ga.fit_preprocessor(Xt)
    comp = ev.fit_comparators(Xt, s, b, words=data.seed_words(SEED, *state.comparator_seed_key(MODE, 0)))
    o = ga.extract(primary[0], Xr, s, b)[0]
    norm = ev.fit_readouts({"JEPA_ODD8": o, **ev.linear_readouts(Xr, comp)})
    assert readout["readouts"] == {r: {k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in n.items()}
                                   for r, n in norm.items()}
    assert readout["comparators"]["random_axes"] == comp["random_axes"].tolist()
    assert np.shape(readout["comparators"]["hist_axes"]) == (32, 20) and readout["readout_sha256"] == run.sha(Xr)
    assert {"even", "market", "joint", *ev.REPR_DIMS} == set(readout["diagnostics"])
    json.dumps(readout, allow_nan=False)
    roles, real = [], data.draw_path

    def spy(*a, **k):
        roles.append(k["role"])
        X, d = real(*a, **k)
        return (X if k["role"] in ("REP_TRAIN", "READOUT_FIT") else X * np.nan), d

    monkeypatch.setattr(data, "draw_path", spy)
    again = run.fit_readouts(CFG, MODE, *primary)
    assert roles == ["REP_TRAIN", "READOUT_FIT"] and json.dumps(again, sort_keys=True) == json.dumps(readout, sort_keys=True)


def test_lineage_refusals(primary, readout):
    net, rec = primary
    for bad in ({"arm": "no_coupling"}, {"train_seed": 2}, {"fit_id": 1}, {"mode": "pilot"}, {"train_sha256": "0" * 64}):
        with pytest.raises(run.LineageError):
            run.fit_readouts(CFG, MODE, net, {**rec, "run": {**rec["run"], **bad}})
    with pytest.raises(run.LineageError):
        run.fit_readouts(CFG, MODE, net, {**rec, "seeds": {}})
    comps = {**readout["comparators"], "s": readout["comparators"]["b"]}
    for ro in ({**readout, "train_sha256": "0" * 64}, {**readout, "mode": "pilot"}, {**readout, "comparators": comps}):
        with pytest.raises(run.LineageError):
            run.score_role(CFG, MODE, "DEV_NULL", net, rec, ro)


def test_role_streams_one_x_per_path_shared_by_cells(primary, readout, cal, ga, monkeypatch):
    real_x, real_l, seen = ga.extract, ev.linear_readouts, []
    monkeypatch.setattr(ga, "extract", lambda n, X, s, b, **k: seen.append(("x", run.sha(X), k["batch_size"]))
                        or real_x(n, X, s, b, **k))
    monkeypatch.setattr(ev, "linear_readouts", lambda X, c: seen.append(("l", run.sha(X), 0)) or real_l(X, c))
    assert run.score_role(CFG, MODE, "CAL", *primary, readout) == cal
    hashes = [p["x_sha256"] for p in cal["paths"]]
    assert seen == [t for h in hashes for t in (("x", h, 64), ("l", h, 0))]
    X = draw("CAL", path_id=0)[0]
    comp, norm = run.restore(readout)
    Y = {"JEPA_ODD8": real_x(primary[0], X, comp["s"], comp["b"])[0], **real_l(X, comp)}
    for c, (r, pol) in ev.CELLS.items():
        W, _ = ev.scan_scores(ev.apply_readout(Y[r], norm[r])[None], pol)
        assert cal["paths"][0]["max"][c] == W.max()
    assert [(p["family"], p["path_id"]) for p in cal["paths"]] == [(None, i) for i in range(8)] and hashes[0] == run.sha(X)
    assert all(p["first"] is None and p["delta_sha256"] is None for p in cal["paths"])
    assert (cal["thresholds"], cal["calibration_id"], cal["outer_fit_id"], cal["train_seed"]) == (None, None, 0, 1)
    assert cal["cells"] == [[c, *v] for c, v in ev.CELLS.items()]


def test_role_and_threshold_guards(primary, readout):
    net, rec, th = *primary, dict.fromkeys(ev.CELLS, 1.0)
    bad = [("REP_TRAIN", None), ("READOUT_FIT", None), ("HOLD", th), ("CAL", th), ("DEV_NULL", th), ("DEV_ALT", th),
           ("HOLD_NULL", None), ("ALT", None), ("HOLD_NULL", {**th, "JEPA_ODD8_FULL": float("nan")}),
           ("ALT", {**th, "PCA_HIST20_FULL": True}), ("HOLD_NULL", dict(list(th.items())[1:])),
           ("HOLD_NULL", {**th, "EXTRA": 1.0})]
    for role, t in bad:
        with pytest.raises(ValueError):
            run.score_role(CFG, MODE, role, net, rec, readout, thresholds=t)
    calls = []

    def guard():
        calls.append(1)
        if len(calls) == 3:
            raise RuntimeError("budget")

    with pytest.raises(RuntimeError):
        run.score_role(CFG, MODE, "DEV_NULL", net, rec, readout, guard=guard)
    assert len(calls) == 3


def test_alt_family_order_deltas_and_alarm_semantics(primary, readout):
    net, rec = primary
    never = run.score_role(CFG, MODE, "ALT", net, rec, readout, thresholds=dict.fromkeys(ev.CELLS, 1e300))
    assert [(p["family"], p["path_id"]) for p in never["paths"]] == [(f, i) for f in data.FAMILIES for i in range(4)]
    for p in never["paths"][::4]:
        X, d = draw("ALT", family=p["family"], path_id=p["path_id"])
        assert (p["x_sha256"], p["delta_sha256"]) == (run.sha(X), run.sha(d))
    assert all(v == -1 for p in never["paths"] for v in p["first"].values())
    low = {c: float(np.nextafter(min(p["max"][c] for p in never["paths"]), -np.inf)) for c in ev.CELLS}
    hit = run.score_role(CFG, MODE, "ALT", net, rec, readout, thresholds=low)
    assert all(1 <= v <= SPEC["horizon"] for p in hit["paths"] for v in p["first"].values())
    rep = run.reports(hit)
    assert list(rep) == list(data.FAMILIES) and rep[data.FAMILIES[0]]["cells"]["JEPA_ODD8_FULL"]["hits"] == 4
    assert hit["diagnostics"]["oracle"] and set(hit["diagnostics"]["moments"]) == set(data.FAMILIES)


def test_dev_diagnostics_and_serialized_readout(primary, readout):
    net, rec = primary
    dev = run.score_role(CFG, MODE, "DEV_NULL", net, rec, readout)
    assert dev == run.score_role(CFG, MODE, "DEV_NULL", net, json.loads(json.dumps(rec)), json.loads(json.dumps(readout)))
    m = dev["diagnostics"]["moments"]
    assert not dev["diagnostics"]["oracle"] and set(m) == {"DEV_NULL"} and {"even", "market"} <= set(m["DEV_NULL"])
    assert m["DEV_NULL"]["JEPA_ODD8"]["n"] == 4 * SPEC["horizon"] and len(m["DEV_NULL"]["PCA_HIST20"]["kurtosis_excess"]) == 20
    alt = run.score_role(CFG, MODE, "DEV_ALT", net, rec, readout)
    assert alt["diagnostics"]["oracle"] and len(alt["paths"]) == 8 and all(p["first"] is None for p in alt["paths"])
    for p in alt["paths"]:
        capture = p["oracle_linear_kl_fraction"]
        assert set(capture) == {"PCA_COMMON8", "RANDOM_RES8", "PCA_HIST20"}
        assert all(0 <= v <= 1 + 1e-10 for v in capture.values())
    json.dumps([dev, alt], allow_nan=False)


def fake(role, maxima, firsts=None, families=(None,)):
    rows = [{"family": f, "path_id": i, "max": dict.fromkeys(ev.CELLS, float(m)),
             "first": None if firsts is None else dict.fromkeys(ev.CELLS, int(firsts[i]))}
            for f in families for i, m in enumerate(maxima)]
    return {"role": role, "horizon": 32, "thresholds": None if firsts is None else dict.fromkeys(ev.CELLS, 1.0),
            "paths": rows}


def test_reductions_are_exact_eval_calls():
    m = np.arange(19.0)[::-1]
    assert run.calibrate_cells(fake("CAL", m)) == {c: ev.calibrate(m) for c in ev.CELLS}
    with pytest.raises(ev.IncompleteCell):
        run.calibrate_cells(fake("CAL", m[:8]))
    with pytest.raises(ValueError):
        run.calibrate_cells(fake("HOLD_NULL", m, np.full(19, -1)))
    first = np.array([-1, 3, 32, -1])
    vec = dict.fromkeys(ev.CELLS, first)
    assert run.reports(fake("HOLD_NULL", range(4), first)) == {
        "NULL": {"cells": {c: ev.null_check(first, 32) for c in ev.CELLS}, "pairs": ev.pair_reports(vec, 32, "NULL")}}
    alt = run.reports(fake("ALT", range(4), first, data.FAMILIES))
    assert alt[data.FAMILIES[2]] == {"cells": {c: ev.alt_summary(first, 32) for c in ev.CELLS},
                                     "pairs": ev.pair_reports(vec, 32, "ALT")}
    with pytest.raises(ValueError):
        run.reports(fake("CAL", range(4)))
    duplicated = fake("HOLD_NULL", range(4), first)
    duplicated["paths"][1]["path_id"] = 0
    with pytest.raises(ev.IncompleteCell):
        run.reports(duplicated)
