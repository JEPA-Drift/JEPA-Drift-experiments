import argparse
import os
import platform
import stat
import sys
import tempfile
import traceback
from importlib import metadata
from pathlib import Path

from experiments import jepa_gaussian_budget as budgets
from experiments import jepa_gaussian_state as state

ROOT = Path(__file__).resolve().parents[1]
WORKTREE = Path("/home/m53/JEPA-jepa-gaussian-20261208")
BRANCH = "stream-jepa-gaussian-20261208"
COORDINATION = Path("/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-20261209/coordination.json")
LOCK = Path("/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock")
LOCK_FD = 9
CONFIG = ROOT / "configs" / "jepa_gaussian.yaml"
QUALIFICATION = ROOT / "logs" / "jepa_gaussian"
RESULTS = WORKTREE / "results" / "jepa_gaussian"
PROFILE = WORKTREE / "logs" / "jepa_gaussian" / "resource_profile.json"
PROFILE_SCHEMA = "jepa_gaussian/resource_profile/1"
PACKAGES = ("numpy", "scipy", "pandas", "statsmodels", "PyYAML", "torch")
NUMERIC_ENV = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
               "MKL_CBWR": "COMPATIBLE", "PYTHONHASHSEED": "42", "MPLBACKEND": "Agg"}
RUN_PHASES, ARMS = state.PHASES[:6], ("primary", "no_coupling")
CALIBRATION = "jepa_gaussian/calibration/1"
NULL_STATES = ("NULL_FAILED", "NULL_INCONCLUSIVE", "NULL_VALIDATED")
TERMINAL = ("MODEL_DEGENERATE", "INCOMPLETE", "INSUFFICIENT_CALIBRATION", "BLOCKED_NULL_FAILED")
BLOCKING = (*TERMINAL[:3], "SKIPPED")
REFUSED, INTEGRITY, FAILED, BUDGET = 2, 3, 4, 5
Refused = state.AuthorizationRefused


def _version(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def environment():
    return {"python": platform.python_version(), "implementation": platform.python_implementation(),
            "system": platform.system(), "machine": platform.machine(), "byteorder": sys.byteorder,
            "packages": {p: _version(p) for p in PACKAGES}, "numeric_environment": {k: os.environ.get(k) for k in NUMERIC_ENV},
            "device": "cpu"}


def describe(mode, config=None):
    path = Path(CONFIG if config is None else config).absolute()
    if path.resolve() != path or ROOT / "configs" not in path.parents or path.suffix != ".yaml" or not path.is_file():
        raise Refused("configuration must be a regular YAML file under the J worktree configs")
    return state.describe(ROOT, path.read_bytes(), mode, environment=environment())


def read_coordination():
    if COORDINATION.resolve() != COORDINATION or not COORDINATION.is_file():
        raise Refused("the fixed C00 coordination record is unavailable")
    return COORDINATION.read_bytes()


def _registration():
    return state.registered_go(read_coordination(), worktree=str(WORKTREE), branch=BRANCH)


def authorize(desc, go):
    try:
        if desc.get("mode") != "pilot" or go is None or ROOT != WORKTREE:
            raise Refused("a pilot needs --go from the fixed J worktree")
        if not state.valid_budget(desc["config"]["pilot_budget"]):
            raise Refused("the pilot needs a measured and bounded resource envelope")
        registered = _registration()
        path = Path(go).absolute()
        if path.resolve() != path or ROOT / "prompts" not in path.parents or path.suffix != ".json" or not path.is_file():
            raise Refused("GO must be a regular JSON file under the J worktree prompts")
        return state.authorize_pilot(desc, path.read_bytes(), registered)
    except Refused:
        raise
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise Refused(f"pilot authority could not be verified: {exc!r}") from exc


def measured_profile(limits):
    raw = b"" if PROFILE.resolve() != PROFILE or not PROFILE.is_file() else PROFILE.read_bytes()
    doc = state._loads(raw)
    if not (isinstance(doc, dict) and doc.get("schema") == PROFILE_SCHEMA and state.sha256(raw) == limits["profile_sha256"]):
        raise Refused("the measured resource profile is absent or does not match the authorized design")
    if raw != _blob(doc):
        raise Refused("the authorized resource profile is not canonical")
    return raw


def holds_lock(pid, lock, *, fd=LOCK_FD, proc=Path("/proc")):
    try:
        held = os.stat(proc / str(pid) / "fd" / str(fd))
        want = os.stat(lock, follow_symlinks=False)
        lines = (proc / str(pid) / "fdinfo" / str(fd)).read_text().splitlines()
    except (OSError, TypeError, ValueError):
        return False
    tag = f"{os.major(want.st_dev):02x}:{os.minor(want.st_dev):02x}:{want.st_ino}"
    return stat.S_ISREG(want.st_mode) and (held.st_dev, held.st_ino) == (want.st_dev, want.st_ino) and any(
        p[:1] == ["lock:"] and p[2:5] + p[6:7] == ["FLOCK", "ADVISORY", "WRITE", tag] for p in map(str.split, lines))


def require_lock():
    if LOCK is None or not holds_lock(os.getppid(), LOCK):
        raise Refused(f"the parent process does not hold the canonical exclusive flock on fd {LOCK_FD}")
    cgroup = Path("/proc/self/cgroup").read_text().strip().split("::", 1)[-1]
    if not (cgroup.startswith("/user.slice/") and cgroup.rsplit("/", 1)[-1].startswith("jepa-j-")
            and cgroup.endswith(".service")):
        raise Refused("the run needs a dedicated J user systemd worker")


def runtime(desc):
    env = desc["environment"]
    if state.canon(environment()) != state.canon(env) or env["numeric_environment"] != NUMERIC_ENV:
        raise Refused("the live numeric environment is not the attested single-thread environment")
    if env["python"] != "3.12.9" or any(env["packages"][k] != v for k, v in
                                       {"numpy": "2.4.4", "scipy": "1.17.1", "torch": "2.14.1"}.items()):
        raise Refused("the live numerical versions differ from qualification")
    import torch
    from jepadrift.jepa import ca_tjepa
    if torch.__version__ != env["packages"]["torch"] or torch.version.cuda is not None or torch.cuda.is_available():
        raise Refused("the imported Torch is not the attested CPU build")
    ca_tjepa.configure()


def destination(desc, output_dir=None):
    did = state.design_id(desc)
    if desc["mode"] == "pilot":
        if output_dir is not None and Path(output_dir).absolute() != RESULTS / did:
            raise Refused(f"pilot output is exactly {RESULTS / did}")
        return RESULTS / did
    path = QUALIFICATION / did if output_dir is None else Path(output_dir).absolute()
    if (path.resolve() != path or QUALIFICATION not in path.parents
            or path.relative_to(QUALIFICATION).parts[0] in ("budgets", PROFILE.name)):
        raise Refused(f"qualification output must lie under {QUALIFICATION}")
    return path


def _plain(obj):
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    return obj.tolist() if type(obj).__module__ == "numpy" else obj


def _blob(obj):
    return (state.canon(_plain(obj)) + "\n").encode()


def _doc(raw, phase):
    doc = state._loads(raw)
    if not isinstance(doc, dict) or raw != _blob(doc):
        raise state.StageCorrupt(f"{phase}/phase.json is not canonical JSON")
    return doc


def phase_json(root, desc, phase):
    return _doc(state.read_phase(root, desc, phase, ["phase.json"])[2]["phase.json"], phase)


def summary(root, desc):
    phases, terminal = [], None
    for phase, _ in state._attach(Path(root), state.design_id(desc)):
        digest, manifest, _ = state.read_phase(root, desc, phase, ())
        phases.append({"phase": phase, "digest": digest, **manifest["meta"]})
        if terminal is None and manifest["meta"].get("status") in TERMINAL:
            terminal = {k: phases[-1][k] for k in ("phase", "status", "reason")}
    return {"design_id": state.design_id(desc), "mode": desc["mode"], "phases": phases, "terminal": terminal,
            "alt_marker": len(phases) >= len(RUN_PHASES)}


def calibration_id(did, cell, cal, maxima):
    key = {"schema": CALIBRATION, "design_id": did, "cell": cell, "rule": cal["rule"], "alpha": cal["alpha"],
           "h": cal["h"], "maxima": maxima}
    return state.sha256(state.canon(_plain(key)).encode())


def _save(net, record, scratch):
    from jepadrift.jepa import ca_tjepa
    path = ca_tjepa.save_checkpoint(scratch, record, net)
    return path.name, (path / "config.json").read_bytes(), (path / "weights.npy").read_bytes()


def _load(digest, config, weights, scratch):
    from jepadrift.jepa import ca_tjepa
    path = Path(scratch) / digest
    path.mkdir(exist_ok=True)
    (path / "config.json").write_bytes(config)
    (path / "weights.npy").write_bytes(weights)
    return ca_tjepa.load_checkpoint(path)


def _check(ev, desc):
    cfg, sizes, n = desc["config"], desc["sizes"], desc["sizes"]["paths"]["CAL"]
    rank = state.calibration_rank(n, ev.ALPHA)
    fixed = {"window": ev.WINDOW, "s2": ev.S2, "gamma": ev.GAMMA, "alpha": ev.ALPHA, "lambda_f": ev.LAMBDA_F}
    cal = {"n": n, "alpha": ev.ALPHA, "rank": rank, "status": "insufficient_calibration" if rank is None else "ranked"}
    if (cfg["detector"] != fixed or cfg["cells"] != list(ev.CELLS) or sizes != cfg["modes"][desc["mode"]]
            or desc["calibration"] != cal):
        raise state.ConfigError("the descriptor drifted from the fixed detector, cells, sizes or calibration rank")


def _upstream(c):
    return {"checkpoint": c.get("checkpoint"), "readout_sha256": (c.get("readout") or {}).get("readout_sha256")}


def _score(c, phase, role, thresholds=None):
    rec = c["run"].score_role(c["cfg"], c["mode"], role, c["net"], c["record"], c["readout"], thresholds=thresholds,
                              guard=lambda: c["budget"](phase))
    want = c["desc"]["sizes"]["paths"][role] * (len(state.FAMILIES) if role in state.ALT_ROLES else 1)
    if (rec.get("role") != role or len(rec.get("paths", ())) != want
            or rec.get("horizon") != c["desc"]["sizes"]["horizon"] or rec.get("thresholds") != thresholds):
        raise c["ev"].IncompleteCell(f"{role} returned {len(rec.get('paths', ()))} of {want} paths")
    if thresholds is not None:
        rec["calibration_id"] = c["ids"]
    return rec


def _table(c, record):
    cal = c["run"].calibrate_cells(record)
    return {cell: {**v, "calibration_id": calibration_id(c["did"], cell, v, [p["max"][cell] for p in record["paths"]])}
            for cell, v in cal.items()}


def _train(c):
    files, doc = {}, {"status": "COMPLETE", "checkpoints": {}, "runs": {}, "controls": {}, "training_metrics": {}}
    for arm in ARMS:
        c["budget"]("TRAIN")
        net, record = c["run"].fit_model(c["cfg"], c["mode"], arm=arm)
        c["budget"]("TRAIN")
        digest, files[f"{arm}.config.json"], files[f"{arm}.weights.npy"] = _save(net, record, c["scratch"])
        doc["checkpoints"][arm], doc["runs"][arm], doc["controls"][arm] = digest, record.get("run"), record.get("controls")
        doc["training_metrics"][arm] = record.get("training_metrics")
    gains = [(doc["controls"][arm] or {}).get("latent", {}).get("gain") for arm in ARMS]
    doc["coupling_readable"] = gains[0] > gains[1] if all(gain is not None for gain in gains) else None
    return files, doc


def _readout(c):
    return {"status": "COMPLETE", "readout": c["run"].fit_readouts(c["cfg"], c["mode"], c["net"], c["record"])}


def _dev(c):
    return {"status": "COMPLETE", "roles": {r: _score(c, "DEV", r) for r in ("DEV_NULL", "DEV_ALT")}}


def _cal(c):
    rec = _score(c, "CAL", "CAL")
    n = len(rec["paths"])
    if state.calibration_rank(n, c["ev"].ALPHA) is None:
        return {"status": "INSUFFICIENT_CALIBRATION", "reason": f"n={n} has no rank at alpha={c['ev'].ALPHA}",
                "record": rec}
    table = _table(c, rec)
    return {"status": "RANKED", "record": rec, "calibration": table,
            "calibration_ids": {k: v["calibration_id"] for k, v in table.items()}}


def _hold(c):
    rec = _score(c, "HOLD", "HOLD_NULL", c["thresholds"])
    rep = c["run"].reports(rec)
    found = {v["status"] for v in rep["NULL"]["cells"].values()}
    if not found <= set(NULL_STATES):
        raise ValueError(f"unknown null statuses {sorted(found)}")
    return {"status": next(s for s in NULL_STATES if s in found), "record": rec, "reports": rep,
            "calibration_ids": c["ids"]}


def _alt(c):
    if c["null"] == "NULL_FAILED" and not c["alt_ok"]:
        return {"status": "BLOCKED_NULL_FAILED", "reason": "NULL_FAILED forbids ALT without a GO override"}
    rec = _score(c, "ALT", "ALT", c["thresholds"])
    return {"status": "COMPLETE" if c["null"] == "NULL_VALIDATED" else "DESCRIPTIVE_ONLY", "null_status": c["null"],
            "record": rec, "reports": c["run"].reports(rec), "calibration_ids": c["ids"]}


STEPS = {"READOUT": _readout, "DEV": _dev, "CAL": _cal, "HOLD": _hold, "ALT": _alt}


def _compute(c, phase, blocked):
    if phase == "TRAIN":
        return _train(c)
    try:
        doc = {"status": "SKIPPED", "reason": f"blocked by {blocked}"} if blocked else STEPS[phase](c)
    except c["ev"].ModelDegenerate as exc:
        doc = {"status": "MODEL_DEGENERATE", "reason": str(exc)}
    except c["ev"].IncompleteCell as exc:
        doc = {"status": "INCOMPLETE", "reason": str(exc)}
    return {}, {**doc, "upstream": _upstream(c)}


def _meta(doc):
    return _plain({"status": doc["status"], "reason": doc.get("reason"),
                   **{k: doc[k] for k in ("checkpoints", "calibration_ids") if k in doc}})


def _restore(c, phase):
    run = c["run"]
    names = [f"{a}.{n}" for a in ARMS for n in ("config.json", "weights.npy")] if phase == "TRAIN" else []
    _, manifest, files = state.read_phase(c["root"], c["desc"], phase, [*names, "phase.json"])
    doc = _doc(files["phase.json"], phase)
    try:
        if manifest["meta"] != _meta(doc):
            raise state.StageCorrupt(f"{phase} metadata differs from the sealed phase record")
        if phase == "TRAIN":
            for arm in ARMS:
                digest = doc["checkpoints"][arm]
                if not state._SHA.fullmatch(digest):
                    raise ValueError(f"{arm} checkpoint digest is malformed")
                net, rec = _load(digest, files[f"{arm}.config.json"], files[f"{arm}.weights.npy"], c["scratch"])
                run.check_fit(c["cfg"], c["mode"], rec, arm)
                if arm == "primary":
                    c.update(net=net, record=rec, checkpoint=digest)
            return doc
        if doc.get("upstream") != _upstream(c):
            raise state.StageCorrupt(f"{phase} is not bound to this checkpoint and readout")
        if doc["status"] in (*BLOCKING, "BLOCKED_NULL_FAILED"):
            return doc
        if phase == "READOUT":
            run.check_readout(c["cfg"], c["mode"], c["record"], doc["readout"])
            c["readout"] = doc["readout"]
        elif phase == "CAL":
            table = _plain(_table(c, doc["record"]))
            ids = {k: v["calibration_id"] for k, v in table.items()}
            if state.canon(table) != state.canon(doc["calibration"]) or ids != doc["calibration_ids"]:
                raise state.StageCorrupt("CAL thresholds or calibration IDs differ from their maxima")
            c.update(thresholds={k: v["h"] for k, v in table.items()}, ids=ids)
        elif phase in ("HOLD", "ALT"):
            record = doc["record"]
            if (doc["calibration_ids"] != c["ids"] or record["calibration_id"] != c["ids"]
                    or record["thresholds"] != c["thresholds"]):
                raise state.StageCorrupt(f"{phase} is not bound to the CAL calibration IDs and thresholds")
            if _plain(run.reports(record)) != doc["reports"]:
                raise state.StageCorrupt(f"{phase} summaries differ from their alarm vectors")
            if phase == "HOLD":
                statuses = {row["status"] for row in doc["reports"]["NULL"]["cells"].values()}
                if not statuses <= set(NULL_STATES) or doc["status"] != next(s for s in NULL_STATES if s in statuses):
                    raise state.StageCorrupt("HOLD status differs from its cell decisions")
                c["null"] = doc["status"]
    except (ValueError, KeyError, TypeError) as exc:
        raise state.StageCorrupt(f"{phase} lineage cannot be verified: {exc!r}") from exc
    return doc


def execute(desc, root, *, grant=None, resume=False, budget=None, publish=None):
    root, did, mode = Path(root), state.design_id(desc), desc.get("mode")
    if mode == "pilot":
        if not (isinstance(grant, dict) and grant.get("design_id") == did and callable(budget)
                and root == RESULTS / did and (grant.get("resume") is True or not resume)):
            raise Refused("a pilot needs its grant, exact output, resume permission and the B4b3 budget controller")
        if (_registration() != {"design_id": did, "sha256": grant.get("go_sha256")}
                or grant.get("budget") != desc["config"]["pilot_budget"]
                or not state.valid_budget(grant.get("budget"))):
            raise Refused("the pilot grant no longer matches coordination or the measured limits")
        require_lock()
        runtime(desc)
    elif mode != "qualification" or grant is not None:
        raise Refused("qualification never takes a scientific grant")
    from experiments import jepa_gaussian_eval as ev
    from experiments import jepa_gaussian_run as run
    _check(ev, desc)
    if root.absolute() != root.resolve():
        raise Refused("output must use a normalized path without symlinks")
    root.parent.mkdir(parents=True, exist_ok=True)
    chain = dict(state.open_stage(root, desc, resume=resume))
    c = {"desc": desc, "did": did, "cfg": desc["config"], "mode": mode, "run": run, "ev": ev, "root": root,
         "budget": budget or (lambda phase: None), "alt_ok": (grant or desc["config"])["alt_on_null_failed"]}
    with tempfile.TemporaryDirectory(prefix=".tmp-ckpt-", dir=root) as scratch:
        c["scratch"], blocked = scratch, None
        for phase in RUN_PHASES:
            if phase not in chain:
                c["budget"](phase)
                files, doc = _compute(c, phase, blocked)
                files["phase.json"] = _blob(doc)
                reserve = getattr(c["budget"], "reserve", None)
                if reserve is None:
                    c["budget"](phase)
                else:
                    reserve(phase, sum(map(len, files.values())))
                state.commit_phase(root, desc, phase, files, meta=_meta(doc))
            doc = _restore(c, phase)
            if blocked is None and doc["status"] in BLOCKING:
                blocked = f"{phase} {doc['status']}"
    result = summary(root, desc)
    if publish is not None:
        publish(root, desc, result)
        result = summary(root, desc)
    return result


def _emit(obj):
    sys.stdout.write(state.canon(obj) + "\n")
    return 0


def _fail(label, exc, code):
    sys.stderr.write(f"{label}: {type(exc).__name__}: {exc}\n")
    return code


def _publish(root, desc, result, *, profile_bytes=None, guard=None):
    from experiments import jepa_gaussian_export as export
    return export.publish(root, desc, result, profile_bytes=profile_bytes, guard=guard)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m experiments.jepa_gaussian")
    p.add_argument("--describe", action="store_true")
    p.add_argument("--mode", choices=("qualification", "pilot"), required=True)
    p.add_argument("--config")
    p.add_argument("--output-dir")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--go")
    a = p.parse_args(argv)
    try:
        desc = describe(a.mode, a.config)
        if a.describe:
            return _emit({"design_id": state.design_id(desc), "descriptor": desc})
        grant = profile = None
        if a.mode == "pilot":
            grant = authorize(desc, a.go)
            if a.resume and grant["resume"] is not True:
                raise Refused("the registered GO does not permit --resume")
            profile = measured_profile(grant["budget"])
        elif a.go is not None:
            raise Refused("qualification never takes a GO")
        root = destination(desc, a.output_dir)
        require_lock()
        if grant is None:
            runtime(desc)
            return _emit(execute(desc, root, resume=a.resume, publish=_publish))
        with budgets.pilot_budget(root, budgets.ledger_path(WORKTREE, grant["design_id"]), grant,
                                  resume=a.resume) as guard:
            result = execute(desc, root, grant=grant, resume=a.resume, budget=guard,
                             publish=lambda r, d, s: _publish(r, d, s, profile_bytes=profile, guard=guard))
        return _emit(result)
    except budgets.BudgetExceeded as exc:
        return _fail("BLOCKED_BUDGET", exc, BUDGET)
    except Refused as exc:
        return _fail("REFUSED", exc, REFUSED)
    except (state.StageCorrupt, state.StageCollision, state.SourceError, state.ConfigError) as exc:
        return _fail("BLOCKED_INTEGRITY", exc, INTEGRITY)
    except Exception:
        traceback.print_exc()
        return FAILED


if __name__ == "__main__":
    sys.exit(main())
