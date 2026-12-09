import argparse
import copy
import os
import resource
import sys
import tempfile
import time
import traceback
from contextlib import contextmanager
from math import ceil, isfinite
from pathlib import Path

import numpy as np

from experiments import jepa_gaussian as cli
from experiments import jepa_gaussian_budget as budgets
from experiments import jepa_gaussian_data as data
from experiments import jepa_gaussian_run as run
from experiments import jepa_gaussian_state as state

SCHEMA, MODE, MARGIN = cli.PROFILE_SCHEMA, "profile", 1.5
MICRO, MAX_DAYS, MAX_STEPS, SCORED = (1, 256), 2048, 16, {"DEV_NULL": 3, "HOLD_NULL": 1}
TECH_RAM, TECH_DISK, TECH_SECONDS = 8 * 2 ** 30, 2 * 2 ** 30, 1800
ALT_PATH_EXTRA, LEDGER_REPS, FIXTURE_ROWS, TOL = 256, 8, 250, {"rtol": 1e-5, "atol": 1e-6}
ONCE = ("draw_path", "fit_preprocessor", "build_network", "_ridge", "masked_targets")
REQUIRED_TIMINGS = tuple(f"train.{key}" for key in (*ONCE, "evaluate", "total")) + (
    "startup", "control.no_coupling_rows", "ckpt.save", "ckpt.commit", "ckpt.verify", "ledger",
    "dev.total", "dev.draw_path", "hold.total", "readout.total", "alt.draw_path", "alt.oracle", "alt.oracle_paths",
    "export.csv",
)
PILOT = {"n": 239, "horizon": 250, "tau": 1, "max_epochs": 200, "batch_days": 64, "patience": 10, "masked": [72, 119],
         "days": {"REP_TRAIN": 1000, "REP_VALID": 500, "READOUT_FIT": 1000},
         "paths": {"DEV_NULL": 200, "DEV_ALT": 20, "CAL": 199, "HOLD_NULL": 399, "ALT": 50}}
VOLUMES = {"paths": 1078, "path_days": 269500, "encoded_days": 270500, "day_views": 541000, "context_calls": 8656,
           "train_batches": [63] * 8 + [62] * 8}


class ProfileError(RuntimeError):
    pass


def calls(days, batch=run.BATCH):
    return 2 * -(-days // batch)


def split_sizes(days, batch_days):
    return [int(a.size) for a in np.array_split(np.arange(days), -(-days // batch_days))]


def pilot_volumes(spec):
    if spec != PILOT:
        raise ProfileError("the pilot sizes differ from the pinned J01 volumes")
    H, R = spec["horizon"], spec["days"]["READOUT_FIT"]
    roles = {r: n * (len(data.FAMILIES) if r in data.ALT_ROLES else 1) for r, n in spec["paths"].items()}
    n = sum(roles.values())
    vol = {"paths": n, "path_days": n * H, "encoded_days": n * H + R, "day_views": 2 * (n * H + R),
           "context_calls": n * calls(H) + calls(R), "train_batches": split_sizes(spec["days"]["REP_TRAIN"], spec["batch_days"])}
    if vol != VOLUMES:
        raise ProfileError(f"pilot arithmetic {vol} differs from {VOLUMES}")
    return {**vol, "role_paths": roles, "readout_days": R, "valid_days": spec["days"]["REP_VALID"],
            "max_epochs": spec["max_epochs"], "fits": len(run.ARMS)}


def bounds(spec):
    out = {"train_steps": len(split_sizes(spec["days"]["REP_TRAIN"], spec["batch_days"])) * spec["max_epochs"],
           "inference_days_b64": spec["days"]["READOUT_FIT"] + spec["horizon"] * sum(spec["paths"][r] for r in SCORED),
           "micro_days": spec["days"]["READOUT_FIT"]}
    if out["train_steps"] > MAX_STEPS or max(out["inference_days_b64"], out["micro_days"]) > MAX_DAYS:
        raise ProfileError(f"the profile exceeds its technical allocation {out}")
    return out


def profile_config(cfg):
    spec = copy.deepcopy(cfg["modes"]["pilot"])
    pilot_volumes(spec)
    spec.update(max_epochs=1, paths={**dict.fromkeys(spec["paths"], 1), **SCORED})
    bounds(spec)
    return {**cfg, "modes": {MODE: spec}}


class Meter:
    def __init__(self):
        self.t, self.last = {}, {}

    @contextmanager
    def span(self, key):
        c, w = time.process_time(), time.perf_counter()
        try:
            yield
        finally:
            row = self.t.setdefault(key, [0, 0.0, 0.0])
            row[0] += 1
            row[1] += time.process_time() - c
            row[2] += time.perf_counter() - w

    @contextmanager
    def wrap(self, prefix, targets):
        saved = [(m, n, getattr(m, n)) for m, n in targets]

        def timed(f, n):
            def call(*a, **k):
                key = f"{prefix}.scan_K{np.shape(a[0])[-1]}_{a[1]}" if n == "scan_cell" else f"{prefix}.{n}"
                with self.span(key):
                    self.last[key] = f(*a, **k)
                return self.last[key]
            return call

        for m, n, f in saved:
            setattr(m, n, timed(f, n))
        try:
            yield
        finally:
            for m, n, f in saved:
                setattr(m, n, f)


@contextmanager
def counted(net, n):
    box = {"calls": 0, "views": 0, "foreign": 0}

    def hook(module, inputs, output):
        feats, keep = inputs
        box["calls"] += 1
        box["views"] += int(feats.shape[0])
        box["foreign"] += int(tuple(feats.shape[1:]) != (n, 5) or tuple(keep.shape) != tuple(feats.shape[:2]))

    handle = net.context.register_forward_hook(hook)
    try:
        yield box
    finally:
        handle.remove()


def expect(box, n_calls, views):
    want = {"calls": n_calls, "views": views, "foreign": 0}
    if box != want:
        raise ProfileError(f"forward hook saw {box}, expected {want}")
    return dict(box)


def projection(t, vol, obs):
    if any(key not in t or len(t[key]) != 3 or t[key][0] < 1
           or not all(isfinite(x) and x >= 0.0 for x in t[key][1:]) for key in REQUIRED_TIMINGS):
        raise ProfileError("the resource projection requires a complete set of finite measured timings")
    roles, fam, d, mem = vol["role_paths"], len(data.FAMILIES), obs["disk"], obs["memory"]
    alt = {r for r in roles if r in data.ALT_ROLES}

    def cost(i):
        def v(k):
            return max(t[k][1], t[k][i])
        once = sum(v(f"train.{k}") for k in ONCE)
        fit = vol["max_epochs"] * max(0.0, v("train.total") - once) + once + sum(
            v(f"ckpt.{k}") for k in ("save", "commit", "verify"))
        g = v("ledger") / LEDGER_REPS
        null, hold = v("dev.total") / SCORED["DEV_NULL"], v("hold.total") / SCORED["HOLD_NULL"]
        shift = max(0.0, v("alt.draw_path") / fam - v("dev.draw_path") / SCORED["DEV_NULL"])
        per = {r: g + (hold if r in ("HOLD_NULL", "ALT") else null) + (shift if r in alt else 0.0) for r in roles}
        return {"STARTUP": v("startup"), "TRAIN": vol["fits"] * fit + v("control.no_coupling_rows") + 4 * g,
                "READOUT": v("readout.total") + g,
                "DEV": (roles["DEV_NULL"] * per["DEV_NULL"] + roles["DEV_ALT"] * per["DEV_ALT"]
                        + v("alt.oracle") + roles["DEV_ALT"] * v("alt.oracle_paths") / fam),
                "CAL": roles["CAL"] * per["CAL"], "HOLD": roles["HOLD_NULL"] * per["HOLD_NULL"],
                "ALT": roles["ALT"] * per["ALT"], "EXPORT": v("export.csv") / FIXTURE_ROWS * d["export_rows"] + 2 * g}

    js = d["readout_json"] + sum(d["record_fixed"] * (fam if r in alt else 1)
                                 + (d["per_path"] + (ALT_PATH_EXTRA if r in alt else 0)) * n for r, n in roles.items())
    memory_peak = max(mem["cgroup_peak_bytes"] or 0, mem["self_maxrss_bytes"], mem["children_maxrss_bytes"])
    ram = memory_peak + 4 * js
    cpu, wall = cost(1), cost(2)
    total = {"cpu_seconds": sum(cpu.values()), "wall_seconds": sum(wall.values()), "ram_bytes": ram,
             "disk_bytes": 4 * d["checkpoint_bytes"] + 2 * js + d["csv_row"] * d["export_rows"], "phase_json_bytes": js}
    budget = {k: ceil(MARGIN * total[k]) for k in ("cpu_seconds", "wall_seconds", "ram_bytes", "disk_bytes")}
    return ({"phases": {p: {"cpu_seconds": cpu[p], "wall_seconds": wall[p]} for p in cpu}, "total": total,
             "fits": vol["fits"], "control_arm": "PROJECTED_EQUAL_ARCHITECTURE_AND_WORKLOAD", "margin": MARGIN - 1,
             "excluded": "no CAL/HOLD/ALT rollout of the pilot design"}, {**budget, "cpu_jobs": 1, "gpus": 0})


def document(bound, observed, vol, t):
    proj, budget = projection(t, vol, observed)
    timings = {k: dict(zip(("calls", "cpu_seconds", "wall_seconds"), v)) for k, v in sorted(t.items())}
    return {"schema": SCHEMA, "status": "MEASURED", "kind": "SYNTHETIC_PROFILE_NOT_SCIENTIFIC", "bound": bound,
            "observed": {**observed, "timings": timings}, "pilot": vol, "projection": proj, "proposed_budget": budget}


def _job(path):
    job = Path(path).absolute()
    if (cli.ROOT != cli.WORKTREE or job.resolve() != job or job.parent != cli.QUALIFICATION
            or not job.name.startswith("qualification.") or not job.is_dir()):
        raise cli.Refused("--job must be an existing qualification.* folder under the J worktree logs")
    return job


def measure(desc, folder, caps, job, meter):
    import torch
    from experiments import jepa_gaussian_eval as ev
    from experiments import jepa_gaussian_export as export
    from jepadrift.jepa import ca_tjepa as ca
    from jepadrift.jepa import gaussian_adapter as ga
    if torch.get_num_threads() != 1:
        raise cli.Refused("Torch must run on one thread")
    vol, cfg = pilot_volumes(desc["config"]["modes"]["pilot"]), profile_config(desc["config"])
    spec = cfg["modes"][MODE]
    N, H, R, root = spec["n"], spec["horizon"], spec["days"]["READOUT_FIT"], cfg["seeds"]["root"]
    with meter.wrap("train", [(data, "draw_path"), (ga, "fit_preprocessor"), (ga, "build_network"), (ga, "_ridge"),
                              (ca, "evaluate"), (ca, "masked_targets")]), meter.span("train.total"):
        net, record = run.fit_model(cfg, MODE, arm="primary")
    fit = record["training_metrics"]["fit"]
    if [fit["steps"], fit["epochs_run"], fit["batch_sizes"], fit["valid_rows"]] != [MAX_STEPS, 1, VOLUMES["train_batches"], 500]:
        raise ProfileError(f"the profile fit differs from 16 steps on 1000/500 rows: {fit}")
    with meter.wrap("control", [(data, "no_coupling_rows")]):
        for role in ("REP_TRAIN", "REP_VALID"):
            run.day_rows(cfg, MODE, role, "no_coupling")
    hooks, micro, recs = {}, {}, {}
    with counted(net, N) as box, meter.wrap("readout", [
            (data, "draw_path"), (ga, "fit_preprocessor"), (ev, "fit_comparators"), (ga, "extract"),
            (ev, "linear_readouts"), (ev, "fit_readouts"), (ev, "diagnostics"), (run, "_moments")]), meter.span("readout.total"):
        readout = run.fit_readouts(cfg, MODE, net, record)
    hooks["readout_b64"] = expect(box, calls(R), 2 * R)
    ref, Xr, comp = meter.last["readout.extract"], run.day_rows(cfg, MODE, "READOUT_FIT"), run.restore(readout)[0]
    for size in MICRO:
        with counted(net, N) as box, meter.span(f"micro.extract_b{size}"):
            out = ga.extract(net, Xr, comp["s"], comp["b"], batch_size=size, lambda_f=ev.LAMBDA_F)
        hooks[f"micro_b{size}"] = expect(box, calls(R, size), 2 * R)
        micro[str(size)] = {"days": R, "max_abs_diff": max(float(np.abs(a - b).max()) for a, b in zip(out, ref)),
                            "invariant": all(np.allclose(a, b, **TOL) for a, b in zip(out, ref))}
        if not micro[str(size)]["invariant"]:
            raise ProfileError(f"batch {size} extraction differs from batch {run.BATCH} beyond {TOL}")
    for key, role in (("dev", "DEV_NULL"), ("hold", "HOLD_NULL")):
        th = None if not recs else {c: max(p["max"][c] for p in recs["dev"]["paths"]) for c in ev.CELLS}
        with counted(net, N) as box, meter.wrap(key, [
                (data, "draw_path"), (ga, "extract"), (ev, "linear_readouts"), (ev, "apply_readout"),
                (run, "scan_cell"), (run, "_moments")]), meter.span(f"{key}.total"):
            recs[key] = run.score_role(cfg, MODE, role, net, record, readout, thresholds=th)
        hooks[f"{key}_b64"] = expect(box, SCORED[role] * calls(H), 2 * SCORED[role] * H)
    per_path = {f"K{k}": sum(ev.REPR_DIMS[r] == k for r, _ in ev.CELLS.values()) for k in (8, 20)}
    scans = {K: sum(v[0] for x, v in meter.t.items() if x.partition(".")[2].startswith(f"scan_{K}_")) for K in per_path}
    if scans != {K: n * sum(SCORED.values()) for K, n in per_path.items()}:
        raise ProfileError(f"scans {scans} differ from seven cells per path")
    frame = data.population(N)
    with meter.wrap("alt", [(data, "draw_path")]):
        shifts = [data.draw_path(frame, H, seed=root, mode=MODE, role="DEV_ALT", family=family,
                                 fit_id=cfg["seeds"]["fit_ids"][0], tau=spec["tau"])[1]
                  for family in data.FAMILIES]
    with meter.span("alt.oracle"):
        oracle = run._oracle_linear_readouts(frame, comp)
    with meter.span("alt.oracle_paths"):
        captured = [np.linalg.norm(np.linalg.solve(L, A.T @ delta)) ** 2 / (2 * data.I_STAR)
                    for delta in shifts for A, L in oracle.values()]
    if not all(0.0 <= x <= 1.0 + 1e-10 for x in captured):
        raise ProfileError("the profiled oracle diagnostic fell outside the population KL bounds")
    pdesc = {"schema": SCHEMA, "mode": MODE, "sources_sha256": desc["sources_sha256"]}
    with tempfile.TemporaryDirectory(prefix=".tmp-profile-", dir=job) as tmp:
        tmp = Path(tmp)
        with meter.span("ckpt.save"):
            ckpt = ca.save_checkpoint(tmp / "ckpt", record, net)
        files = {f"primary.{n}": (ckpt / n).read_bytes() for n in ("config.json", "weights.npy")}
        files["phase.json"] = cli._blob({"status": "COMPLETE", "kind": MODE})
        with meter.span("ckpt.commit"):
            state.open_stage(tmp / "stage", pdesc, resume=False)
            state.commit_phase(tmp / "stage", pdesc, "TRAIN", files, meta={"status": "COMPLETE"})
        with meter.span("ckpt.verify"):
            state.read_phase(tmp / "stage", pdesc, "TRAIN", list(files))
            ca.load_checkpoint(ckpt)
        for i in range(LEDGER_REPS):
            with meter.span("ledger"):
                budgets.disk(tmp / "stage")
                budgets._write(tmp / "ledger.json", {"i": i})
        cell, (rep, pol) = next(iter(ev.CELLS.items()))
        rows = [{"family": data.FAMILIES[0], "group": "ALT", "cell": cell, "repr_id": rep, "policy_id": pol,
                 "calibration_id": "0" * 64, "day": float(day), "cumulative_detection_rate": day / H}
                for day in range(1, FIXTURE_ROWS + 1)]
        with meter.span("export.csv"):
            csv = export._csv(tmp, "detection_curves.csv", rows)
        scratch = budgets.disk(tmp)
        if scratch > TECH_DISK:
            raise budgets.BudgetExceeded("profile scratch exceeds 2 GiB")
    if tmp.exists():
        raise ProfileError("the profile scratch was not deleted")

    def sized(rec):
        empty = len(cli._blob({**rec, "paths": []}))
        return empty, (len(cli._blob(rec)) - empty) / len(rec["paths"])

    (fu, pu), (ft, pt) = sized(recs["dev"]), sized(recs["hold"])
    peak = folder / "memory.peak"
    observed = {
        "scope": {"mode": MODE, "data": "synthetic", "pilot_seed_namespace_opened": False, "weights_retained": False,
                  "scientific_budget_spent": False, "threads": 1, "gpus": 0, "device": "cpu"},
        "worker": {"cpu_max": caps[0], "memory_max_bytes": caps[1], "lock_fd": cli.LOCK_FD,
                   "cpu_enforcement": "cgroup_quota" if (folder / "cpu.max").is_file() else "scheduler_affinity",
                   "affinity_cpus": sorted(os.sched_getaffinity(0))},
        "volumes": {"n": N, **bounds(spec), "train_rows": fit["train_rows"], "valid_rows": fit["valid_rows"],
                    "train_batch_sizes": fit["batch_sizes"], "scored_paths": SCORED, "horizon": H,
                    "dev_alt_generated_paths": len(data.FAMILIES), "scans": scans, "scans_per_path": per_path},
        "hooks": hooks, "invariance": {"tolerance": TOL, "reference_batch": run.BATCH, "sizes": micro},
        "model": {"parameters": sum(p.numel() for p in net.parameters()),
                  "trained_parameters": sum(p.numel() for n, p in net.named_parameters() if not n.startswith("target.")),
                  "weights_float32": int(ca.flat_weights(net).size)},
        "memory": {"cgroup_peak_bytes": budgets._positive(peak.read_text()) if peak.exists() else None,
                   **{f"{w}_maxrss_bytes": resource.getrusage(getattr(resource, f"RUSAGE_{w.upper()}")).ru_maxrss * 1024
                      for w in ("self", "children")}},
        "disk": {"checkpoint_bytes": len(files["primary.config.json"]) + len(files["primary.weights.npy"]),
                 "scratch_bytes": scratch, "scratch_deleted": True, "record_fixed": max(fu, ft), "per_path": max(pu, pt),
                 "readout_json": len(cli._blob({"status": "COMPLETE", "readout": readout})),
                 "csv_row": len(csv) / FIXTURE_ROWS,
                 "export_rows": len(ev.CELLS) * len(data.FAMILIES) * H + vol["fits"] * vol["max_epochs"] * 6 + 2048},
        "process_cpu_seconds": time.process_time()}
    bound = {**{k: desc[k] for k in ("base", "plan_sha256", "spec_sha256", "sources_sha256", "environment_id")},
             "config_recipe_sha256": state.CONFIG_RECIPE_SHA256, "environment": desc["environment"]}
    return document(bound, observed, vol, meter.t)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m experiments.jepa_gaussian_profile")
    p.add_argument("--job", required=True)
    p.add_argument("--config")
    a = p.parse_args(argv)
    meter = Meter()
    try:
        with meter.span("startup"):
            job, desc = _job(a.job), cli.describe("pilot", a.config)
            cli.require_lock()
            try:
                folder = budgets.cgroup_dir()
                caps = budgets.caps(folder)
            except (OSError, ValueError) as exc:
                raise cli.Refused(f"the worker lacks enforceable CPU and memory bounds: {exc}") from exc
            if caps[0] > 1 or caps[1] > TECH_RAM:
                raise cli.Refused("the profile worker must be capped at one CPU and 8 GiB")
            cli.runtime(desc)
        budgets.arm(TECH_SECONDS, TECH_SECONDS)
        try:
            doc = measure(desc, folder, caps, job, meter)
        finally:
            budgets.arm(None, 0)
        sys.stdout.write(cli._blob(doc).decode())
        return 0
    except budgets.BudgetExceeded as exc:
        return cli._fail("BLOCKED_BUDGET", exc, cli.BUDGET)
    except cli.Refused as exc:
        return cli._fail("REFUSED", exc, cli.REFUSED)
    except (state.StageCorrupt, state.StageCollision, state.SourceError, state.ConfigError) as exc:
        return cli._fail("BLOCKED_INTEGRITY", exc, cli.INTEGRITY)
    except ProfileError as exc:
        return cli._fail("PROFILE_FAILED", exc, cli.FAILED)
    except Exception:
        traceback.print_exc()
        return cli.FAILED


if __name__ == "__main__":
    sys.exit(main())
