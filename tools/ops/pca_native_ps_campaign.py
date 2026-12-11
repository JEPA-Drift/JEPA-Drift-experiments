import argparse
import hashlib
import importlib.metadata
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from experiments import pca_native_ps as monitor
from experiments import pca_native_ps_reference as reference
from jepadrift.pipelines import save_fair_csv
from tools.ops import pca_native_ps_qualify as qualify
from tools.ops.pca_native_ps_stage import _read_bounded, canonical, read_stage, seal_stage


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "logs/pca_native_ps/qualification"
CONFIG = ROOT / "configs/pca_native_ps_v2.yaml"
NUMERIC_ENV = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
               "MKL_CBWR": "COMPATIBLE", "PYTHONHASHSEED": "42", "MPLBACKEND": "Agg"}
OUTPUT_LIMIT = 128 * 1024 * 1024
BASE = "754a14c37831f7ef380fe45fd7506236e5fb60ab"
AMENDMENT = "prompts/GO-stream-pca-native-ps-20261208-amendement-budget-signed.md"
AMENDMENT_SHA = "7fa2b5d7cff93d7346b6d83fe8e736856c6de5c9dff8498b3b9b17e6f2d77571"
PROFILE_SHA = "729cf475796d419ca6dc9998f72514095960d063f394f5eb75b28a262db04894"
PROFILE_DESIGN = "dea26284f80afd9255493118f19344d917de1ad9828275d94080283ec590055b"
PROFILE_RECEIPT_SHA = "13289c72d341a6f7cd02366efdd97785a0be3acedcffba3ff90e086a320de82b"
PROFILE_JOB = "29983401-64e9-4457-9b22-08c3f76cdefa"
MONITOR_PREFIX_SHA = "d7869ca2aff1696b83ab1e17d48f57db89d0ef1a5c6fa6bbd38e33ae6555b911"
REVIEWED_CHANGES = {"experiments/pca_native_ps.py", "tests/test_pca_native_ps.py",
                    "tools/ops/run_pca_native_ps_p02.sh", "tools/ops/pca_native_ps_campaign.py"}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _file_sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _room(path, extra):
    if extra + sum(item.stat().st_size for item in OUTPUT.rglob("*") if item.is_file()) > OUTPUT_LIMIT:
        raise ValueError(f"BLOCKED_BUDGET: artifact exceeds output envelope: {path.name}")


def _save(path, value):
    body = canonical(value)
    raw = canonical({"sha256": _sha(body), "value": value}) + b"\n"
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"sealed artifact differs: {path.name}")
        return
    _room(path, len(raw))
    temp = path.with_suffix(".part")
    with temp.open("wb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def _load(path):
    raw = _read_bounded(path)
    record = json.loads(raw)
    if canonical(record) + b"\n" != raw or record["sha256"] != _sha(canonical(record["value"])):
        raise ValueError(f"artifact digest mismatch: {path.name}")
    return record["value"]


def _load_bound(path, design_id, parent_sha256):
    record = _load(path)
    if (record.get("design_id"), record.get("parent_sha256")) != (design_id, parent_sha256):
        raise ValueError(f"artifact lineage mismatch: {path.name}")
    return record


def _identity(config):
    environment = {"python": sys.version.split()[0], "variables": NUMERIC_ENV,
                   "dependencies": {package: importlib.metadata.version(package)
                                    for package in ("numpy", "scipy", "pandas", "statsmodels", "PyYAML", "pytest")},
                   "requirements_lock": _file_sha(ROOT / "requirements.lock")}
    if sys.version_info[:3] != (3, 12, 9) or any(os.environ.get(key) != value for key, value in NUMERIC_ENV.items()):
        raise ValueError("scientific environment differs from C00")
    if environment["dependencies"]["numpy"] != "2.4.4" or environment["dependencies"]["scipy"] != "1.17.1":
        raise ValueError("NumPy or SciPy differs from C00")
    paths = {Path(module.__file__).resolve().relative_to(ROOT) for module in tuple(sys.modules.values())
             if getattr(module, "__file__", None) and Path(module.__file__).resolve().is_relative_to(ROOT)}
    paths.update(map(Path, ("tests/test_pca_native_ps.py", "tests/test_pca_native_ps_reference.py", "conftest.py",
                            "prompts/DATING_SPEC_PS.md", "prompts/DATING_SPEC_MOSUM.md",
                            "prompts/plans/plan-pca-native-ps-20261208.md", "prompts/GO-stream-pca-native-ps-20261208.md",
                            "prompts/REVIEW-pca-native-ps-20261208.md", "configs/pca_native_ps_v2.yaml",
                            "experiments/pca_native_ps_source.py", "tools/ops/run_pca_native_ps_p02.sh",
                            "tools/ops/run_stream32_native_vi2_qualified.sh")))
    files = {path.as_posix(): _file_sha(ROOT / path) for path in sorted(paths)}
    descriptor = {"base": BASE, "config": json.loads(json.dumps(config)), "environment_id": _sha(canonical(environment)),
                  "code_and_contracts": files, "data": "synthetic_only"}
    return {"design_id": _sha(canonical(descriptor)), "descriptor": descriptor, "environment": environment}


def _frames(panel, spy, span):
    a, b = span
    return {"panel": panel[a:b], "spy": spy[a:b]}


def _profile_replay(cfg, design, case, mosum_profile, identity):
    origin_cpu, origin_wall = time.process_time(), time.perf_counter()
    rng = np.random.default_rng(np.random.SeedSequence(qualify.ENTROPY, spawn_key=(2, monitor.END, case, 0)))
    days = np.busday_offset(np.datetime64("2019-12-31"), np.arange(1 - monitor.END, 1))
    panel = rng.normal(size=(monitor.END, 239)) * np.linspace(0.005, 0.03, 239)
    spy = rng.normal(scale=0.01, size=monitor.END)
    spec = dict(cfg, design=design)
    folds = monitor.build_walkforward(days, spec)
    section = cfg[design.lower()]
    catalogue_span = section["catalogue"]
    profile_dir = OUTPUT / design
    profile_dir.mkdir(exist_ok=True)

    def seal(stage, payload):
        return seal_stage(profile_dir, identity, stage, payload)

    seal("SOURCE", {"synthetic": True, "shape": list(panel.shape), "panel_sha256": _sha(panel.tobytes()),
                    "seed": [qualify.ENTROPY, 2, monitor.END, case, 0]})
    states = [monitor.fit_calibrate_fold(_frames(panel, spy, fold.fit), _frames(panel, spy, fold.cal),
                                        dict(spec, fold=fold)) for fold in folds]
    rank_rows = [{"fold": index, "cell": cell.name, "policy": cell.policy, "rank": vars(cell.rank)}
                 for index, state in enumerate(states) for cell in state.cells if cell.rank is not None]
    seal("FIT_CAL", {"ranks": rank_rows})
    first, last = catalogue_span
    z_ref = monitor.project_pca(panel[first:last], states[0].basis, (1, 21))
    if len(z_ref) != mosum_profile["length"]:
        raise ValueError("profile length disagrees with catalogue calendar")
    market_start = first if design == "BRIDGE_VI2" else section["source_rows"][0]
    dated = [{"catalogue": "MOSUM_RES_MEAN", "status": "AVAILABLE",
              "events": [{"index": first + i} for i in mosum_profile["onsets"]]}]
    for kind, prices in (("PS_SPY_MONTHLY", np.exp(spy[market_start:last].cumsum())),
                         ("PS_EW", reference.equal_weight_log_levels(panel[market_start:last]))):
        dates = reference.date_phases(prices, days[market_start:last],
                                      {"catalogue": kind, "calendar": days, "as_of": days[last - 1]})
        dated.append({"catalogue": kind, "status": "AVAILABLE",
                      "events": [{"index": int(np.searchsorted(days, event["onset"])), "direction": event["direction"]}
                                 for event in dates if event["onset"] is not None]})
    seal("CATALOGUE", {"fixture_z_ref_sha256": _sha(z_ref.tobytes()), "catalogues": dated,
                       "mosum_provenance": "separate synthetic profile path"})
    edges = [folds[0].eval[0]] + [edge for fold in folds for edge in fold.epoch_edges[1:]]
    admissions = [monitor.eligible_events(item, edges, spec) for item in dated]
    seal("ADMISSION", {"catalogues": admissions})
    seal("PRE_EVAL", {"folds": [vars(fold) for fold in folds], "fixture_only": True})
    read_stage(profile_dir, identity, "PRE_EVAL")
    alarms = []
    for fold, state in zip(folds, states, strict=True):
        for row in monitor.replay_fold(state, _frames(panel, spy, fold.eval), dict(spec, fold=fold)):
            alarms.append({key: value for key, value in row.items() if key != "shadow"})
    seal("REPLAY", {"alarms": alarms})
    cells = {(row["cell"], row["policy"]) for row in alarms if row["status"] == "BOUND"}
    matches = [{"cell": cell, "policy": policy, **monitor.match_alarms(
        admission, [row for row in alarms if (row["cell"], row["policy"]) == (cell, policy)], spec)}
        for cell, policy in sorted(cells) for admission in admissions]
    seal("ASSOCIATIONS", {"matches": matches})
    seal("AUDIT", {"catalogues": len(admissions), "cells": len(cells), "fit_cal_cells": len(rank_rows),
                   "epoch_rows": len(alarms), "design": design, "fixture_only": True})
    return {"design": design, "cells": len(cells), "fit_cal_cells": len(rank_rows), "epoch_rows": len(alarms),
            "cpu_s": time.process_time() - origin_cpu, "wall_s": time.perf_counter() - origin_wall,
            "audit_sha256": read_stage(profile_dir, identity, "AUDIT")["sha256"]}


def _profile(cfg, design_id):
    mosum_path = OUTPUT / "profile_mosum.json"
    if not mosum_path.exists():
        _save(mosum_path, {"design_id": design_id, "parent_sha256": design_id,
                           "payload": qualify.profile_campaign(cfg)})
    mosum = _load_bound(mosum_path, design_id, design_id)["payload"]
    parent = _file_sha(mosum_path)
    replay = []
    for case, (design, record) in enumerate(zip(monitor.CELLS, mosum["per_length"], strict=True)):
        path = OUTPUT / f"profile_{design}.json"
        if not path.exists():
            _save(path, {"design_id": design_id, "parent_sha256": parent,
                         "payload": _profile_replay(cfg, design, case, record, design_id)})
        replay.append(_load_bound(path, design_id, parent)["payload"])
    return {"design_id": design_id, "mosum": mosum, "replay": replay}


def _signed_profile(identity):
    receipt = OUTPUT / "jobs" / PROFILE_JOB / "job.receipt.json"
    profile_path = OUTPUT / "profile.json"
    if (_file_sha(ROOT / AMENDMENT), _file_sha(receipt), _file_sha(profile_path)) != (
            AMENDMENT_SHA, PROFILE_RECEIPT_SHA, PROFILE_SHA):
        raise ValueError("signed qualification authority or profile lineage mismatch")
    profile, old_identity = _load(profile_path), _load(OUTPUT / "design.json")
    old, current = old_identity["descriptor"], identity["descriptor"]
    if (profile["design_id"], old_identity["design_id"], _sha(canonical(old))) != (PROFILE_DESIGN,) * 3:
        raise ValueError("profile design lineage mismatch")
    if any(old[key] != current[key] for key in ("base", "config", "environment_id", "data")):
        raise ValueError("profile environment or scientific recipe differs")
    saved_code, code = old["code_and_contracts"], current["code_and_contracts"]
    if set(saved_code) != set(code) or any(saved_code[path] != code[path] for path in saved_code.keys() - REVIEWED_CHANGES):
        raise ValueError("profile code lineage differs outside the reviewed fixes")
    monitor_source = (ROOT / "experiments/pca_native_ps.py").read_bytes()
    if _sha(monitor_source.split(b"\ndef match_alarms(", 1)[0]) != MONITOR_PREFIX_SHA:
        raise ValueError("profile replay code differs before the reviewed association guard")
    current.update(profile_design_id=PROFILE_DESIGN, profile_sha256=PROFILE_SHA, budget_amendment_sha256=AMENDMENT_SHA)
    identity["design_id"] = _sha(canonical(current))
    return profile


def _qualification(cfg, identity, profile):
    output = OUTPUT / "amended"
    design_id = identity["design_id"]
    parent = _file_sha(output / "design.json")
    cohorts = {(length, code): output / f"cohort-{length}-{code:02}.json"
               for length in (941, 2495) for code in range(len(qualify.CASE_NAMES))}
    existing = {key: _load_bound(path, design_id, parent) for key, path in cohorts.items() if path.exists()}
    missing = {length: sum((320 if code in qualify.NULL_CODES else 12) for t, code in cohorts
                           if t == length and (t, code) not in existing) for length in (941, 2495)}
    timings = profile["mosum"]["per_length"]
    for metric, ceiling in (("cpu", "PCA_NATIVE_PS_CPU_REMAINING"), ("wall", "PCA_NATIVE_PS_CHILD_WALL")):
        projected = 1.5 * sum(row[f"path_{metric}_s"] * missing[row["length"]] for row in timings)
        if projected > int(os.environ[ceiling]):
            raise ValueError(f"BLOCKED_BUDGET: missing cohorts need {projected:.3f} {metric} seconds with margin")
    summaries = []
    for (length, code), path in cohorts.items():
        if (length, code) in existing:
            payload = existing[length, code]
            recomputed = qualify.reduce_cohort(cfg, length, code, payload["rows"])
            if recomputed != payload["summary"]:
                raise ValueError("cohort reduction disagrees with sealed rows")
        else:
            rows = list(qualify.run_cohort(cfg, length, code))
            recomputed = qualify.reduce_cohort(cfg, length, code, rows)
            _save(path, {"design_id": design_id, "parent_sha256": parent, "rows": rows, "summary": recomputed})
        summaries.append(recomputed)
        print(f"T={length} model={qualify.CASE_NAMES[code]} status={recomputed['status']}", flush=True)
    csv_path = output / "reference_qualification.csv"
    _room(csv_path, 2 * 1024 * 1024)
    temporary = csv_path.with_suffix(".part")
    save_fair_csv(pd.DataFrame(summaries), temporary)
    os.replace(temporary, csv_path)
    statuses = {}
    for length in (941, 2495):
        model_states = {record["status"] for record in summaries if record["length"] == length and record["code"] < 6}
        statuses[str(length)] = next(status for status in ("FAIL", "INCONCLUSIVE", "PASS") if status in model_states)
    return {"design_id": design_id, "profile_design_id": PROFILE_DESIGN, "parent_sha256": parent, "statuses": statuses,
            "rows": sum(record["size"] for record in summaries), "csv_sha256": _file_sha(csv_path),
            "cohort_sha256": {path.name: _file_sha(path) for path in cohorts.values()}}


def main(argv=None):
    """Execute a profile or the frozen synthetic qualification inside the P02 worker."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("profile", "qualification"))
    mode = parser.parse_args(argv).mode
    if os.environ.get("PCA_NATIVE_PS_SYNTHETIC_GUARD") != "C00_LOCKED" or (ROOT / "data").exists():
        raise SystemExit("P02 requires the detached synthetic view with no data mount")
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    identity = _identity(cfg)
    if mode == "profile":
        _save(OUTPUT / "design.json", identity)
        result = _profile(cfg, identity["design_id"])
        _save(OUTPUT / "profile.json", result)
    else:
        profile = _signed_profile(identity)
        output = OUTPUT / "amended"
        output.mkdir(exist_ok=True)
        _save(output / "design.json", identity)
        result = _qualification(cfg, identity, profile)
        _save(output / "qualification.json", result)
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
