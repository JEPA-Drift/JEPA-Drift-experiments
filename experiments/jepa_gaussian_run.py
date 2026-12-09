import copy
import hashlib

import numpy as np

from experiments import jepa_gaussian_data as data
from experiments import jepa_gaussian_eval as ev
from experiments import jepa_gaussian_state as state

ARMS = ("primary", "no_coupling")
SCORE_ROLES = ("DEV_NULL", "DEV_ALT", "CAL", "HOLD_NULL", "ALT")
THRESHOLD_ROLES = ("HOLD_NULL", "ALT")
BATCH = 64
ARRAYS = ("s", "b", "pca_mean", "pca_axes", "random_axes", "hist_mean", "hist_axes", "hist_scale", "center", "scale")


class LineageError(ValueError):
    pass


def _adapter():
    from jepadrift.jepa import gaussian_adapter
    return gaussian_adapter


def sha(a):
    return hashlib.sha256(np.ascontiguousarray(a, dtype=np.float64).tobytes()).hexdigest()


def _plain(d):
    return {k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in d.items()}


def _arrays(d):
    return {k: np.asarray(v, dtype=np.float64) if k in ARRAYS else v for k, v in d.items()}


def _real(h):
    return (isinstance(h, (int, float, np.integer, np.floating)) and not isinstance(h, (bool, np.bool_))
            and bool(np.isfinite(h)))


def _ctx(cfg, mode):
    if mode not in cfg["modes"] or len(cfg["seeds"]["fit_ids"]) != 1:
        raise ValueError(f"mode {mode!r} must be configured with exactly one fit")
    spec, seeds = cfg["modes"][mode], cfg["seeds"]
    return spec, seeds["root"], seeds["fit_ids"][0], seeds["network_seed"], data.population(spec["n"])


def model_seeds(cfg, mode, arm):
    _, root, fit, network_seed, _ = _ctx(cfg, mode)
    return {k: data.seed_words(root, *key) for k, key in state.model_seed_keys(mode, fit, network_seed, arm).items()}


def day_rows(cfg, mode, role, arm="primary"):
    spec, root, fit, _, frame = _ctx(cfg, mode)
    if arm not in ARMS or role not in spec["days"] or (arm == "no_coupling" and role == "READOUT_FIT"):
        raise ValueError(f"{role!r} is not available for {arm!r}")
    kw = {"seed": root, "mode": mode, "role": role, "fit_id": fit}
    if arm == "no_coupling":
        return data.no_coupling_rows(frame, spec["days"][role], **kw)
    return data.draw_path(frame, spec["days"][role], **kw)[0]


def fit_model(cfg, mode, *, arm):
    if arm not in ARMS:
        raise ValueError(f"arm must be one of {ARMS}, got {arm!r}")
    spec, _, fit, network_seed, _ = _ctx(cfg, mode)
    seeds = model_seeds(cfg, mode, arm)
    Xt, Xv = (day_rows(cfg, mode, r, arm) for r in ("REP_TRAIN", "REP_VALID"))
    recipe = copy.deepcopy(cfg["recipe"])
    recipe["train"].update({k: spec[k] for k in ("max_epochs", "batch_days", "patience")})
    T = len(Xt)
    net, record = _adapter().train_gaussian(np.vstack([Xt, Xv]), np.arange(T), np.arange(T, T + len(Xv)),
                                            config=recipe, seeds=seeds)
    if record["training_metrics"]["fit"]["mask_bounds"] != list(spec["masked"]):
        raise ValueError("the adapter mask bounds differ from the frozen mode")
    train_sha, valid_sha = sha(Xt), sha(Xv)
    observed = record["provenance"]["rows"]
    if (record["seeds"] != seeds or observed["train"]["x_sha256"] != train_sha
            or observed["valid"]["x_sha256"] != valid_sha):
        raise LineageError("the recorded fit inputs or seeds differ from the frozen arm")
    record["run"] = {"mode": mode, "arm": arm, "fit_id": fit, "train_seed": network_seed,
                     "train_sha256": train_sha, "valid_sha256": valid_sha}
    return net, record


def check_fit(cfg, mode, record, arm="primary"):
    _, _, fit, network_seed, _ = _ctx(cfg, mode)
    rec = record.get("run") if isinstance(record, dict) else None
    want = {"mode": mode, "arm": arm, "fit_id": fit, "train_seed": network_seed}
    if not (isinstance(rec, dict) and all(rec.get(k) == v for k, v in want.items())
            and record.get("seeds") == model_seeds(cfg, mode, arm)):
        raise LineageError(f"the record is not the {arm} model of {mode} fit {fit}")
    return rec


def check_readout(cfg, mode, fit_record, readout):
    rec = check_fit(cfg, mode, fit_record)
    try:
        matched = (readout["arm"] == "primary"
                   and all(readout[k] == rec[k] for k in ("mode", "fit_id", "train_seed", "train_sha256"))
                   and set(readout["readouts"]) == set(ev.REPR_DIMS)
                   and all(readout["comparators"][k] == fit_record["frozen"][k] for k in "sb"))
    except (KeyError, TypeError):
        matched = False
    if not matched:
        raise LineageError("the readout does not belong to this frozen primary fit")
    return rec


def restore(readout):
    return _arrays(readout["comparators"]), {r: _arrays(n) for r, n in readout["readouts"].items()}


def fit_readouts(cfg, mode, net, fit_record):
    rec = check_fit(cfg, mode, fit_record)
    ga, Xt = _adapter(), day_rows(cfg, mode, "REP_TRAIN")
    s, b = (np.asarray(fit_record["frozen"][k], dtype=np.float64) for k in "sb")
    if sha(Xt) != rec["train_sha256"] or not all(map(np.array_equal, (s, b), ga.fit_preprocessor(Xt))):
        raise LineageError("the frozen record does not belong to the regenerated REP_TRAIN")
    _, root, fit, _, _ = _ctx(cfg, mode)
    lf = cfg["detector"]["lambda_f"]
    comp = ev.fit_comparators(Xt, s, b, words=data.seed_words(root, *state.comparator_seed_key(mode, fit)),
                              lambda_f=lf)
    Xr = day_rows(cfg, mode, "READOUT_FIT")
    o, e, f = ga.extract(net, Xr, s, b, batch_size=BATCH, lambda_f=lf)
    rows = {"JEPA_ODD8": o, **ev.linear_readouts(Xr, comp)}
    norm = ev.fit_readouts(rows)
    extra = {"even": e, "market": f[:, None], "joint": np.column_stack([o, e, f])}
    rf = {**rows, **extra}
    moments = {}
    _moments(moments, "READOUT_FIT", rf)
    summary = _summary(moments)["READOUT_FIT"]
    return {**{k: rec[k] for k in ("mode", "fit_id", "train_seed", "train_sha256")}, "arm": "primary",
            "readout_sha256": sha(Xr), "comparators": _plain(comp), "readouts": {r: _plain(n) for r, n in norm.items()},
            "diagnostics": {r: {**ev.diagnostics(z), **summary[r]} for r, z in rf.items()}}


def scan_cell(Y, policy, threshold=None):
    W, first = ev.scan_scores(Y, policy, threshold=threshold)
    return W.max(axis=1), None if threshold is None else first


def _moments(acc, key, values):
    for name, rows in values.items():
        moments = acc.setdefault(key, {}).setdefault(name, np.zeros((5, rows.shape[1])))
        moments[0] += len(rows)
        for power in range(1, 5):
            moments[power] += (rows ** power).sum(axis=0)


def _shape_summary(sums):
    mean, m2, m3, m4 = sums[1:] / sums[0]
    var = m2 - mean ** 2
    valid = var > 16 * np.finfo(np.float64).eps * m2
    skew, excess = [None] * len(mean), [None] * len(mean)
    for i in np.flatnonzero(valid):
        skew[i] = float((m3[i] - 3 * mean[i] * m2[i] + 2 * mean[i] ** 3) / var[i] ** 1.5)
        excess[i] = float(
            (m4[i] - 4 * mean[i] * m3[i] + 6 * mean[i] ** 2 * m2[i] - 3 * mean[i] ** 4) / var[i] ** 2 - 3
        )
    return {"n": int(sums[0, 0]), "mean": mean.tolist(), "m2": m2.tolist(), "skewness": skew,
            "kurtosis_excess": excess}


def _summary(acc):
    return {key: {name: _shape_summary(sums) for name, sums in reps.items()} for key, reps in acc.items()}


def _oracle_linear_readouts(frame, comp):
    V, lam = frame
    root = V * np.sqrt(lam)
    b, s = comp["b"], comp["s"]
    denominator = b @ b + comp["lambda_f"]
    axes = {
        name: (comp[key] - np.outer(b, b @ comp[key]) / denominator) / s[:, None]
        for name, key in (("PCA_COMMON8", "pca_axes"), ("RANDOM_RES8", "random_axes"))
    }
    axes["PCA_HIST20"] = comp["hist_axes"] / comp["hist_scale"]
    projected = {name: root.T @ A for name, A in axes.items()}
    return {name: (axes[name], np.linalg.cholesky(P.T @ P)) for name, P in projected.items()}


def score_role(cfg, mode, role, net, fit_record, readout, *, thresholds=None, guard=None):
    if role not in SCORE_ROLES:
        raise ValueError(f"role must be one of {SCORE_ROLES}, got {role!r}")
    if (role in THRESHOLD_ROLES) != (thresholds is not None) or (thresholds is not None and not (
            isinstance(thresholds, dict) and set(thresholds) == set(ev.CELLS) and all(map(_real, thresholds.values())))):
        raise ValueError(f"{role} needs {'one finite threshold per cell' if role in THRESHOLD_ROLES else 'no thresholds'}")
    if guard is not None and not callable(guard):
        raise ValueError("guard must be callable")
    rec = check_readout(cfg, mode, fit_record, readout)
    spec, root, fit, _, frame = _ctx(cfg, mode)
    ga, (comp, norm), lf = _adapter(), restore(readout), cfg["detector"]["lambda_f"]
    paths, acc = [], {}
    oracle = _oracle_linear_readouts(frame, comp) if role == "DEV_ALT" else {}
    for family in data.FAMILIES if role in data.ALT_ROLES else (None,):
        for path_id in range(spec["paths"][role]):
            if guard is not None:
                guard()
            X, delta = data.draw_path(frame, spec["horizon"], seed=root, mode=mode, role=role, path_id=path_id,
                                      family=family, fit_id=fit, tau=spec["tau"])
            o, e, f = ga.extract(net, X, comp["s"], comp["b"], batch_size=BATCH, lambda_f=lf)
            Y = {r: ev.apply_readout(z, norm[r]) for r, z in {"JEPA_ODD8": o, **ev.linear_readouts(X, comp)}.items()}
            _moments(acc, family or role, {**Y, "even": e, "market": f[:, None]})
            scans = {c: scan_cell(Y[r][None], p, None if thresholds is None else thresholds[c])
                     for c, (r, p) in ev.CELLS.items()}
            path = {"family": family, "path_id": path_id, "x_sha256": sha(X),
                    "delta_sha256": None if delta is None else sha(delta),
                    "max": {c: float(m[0]) for c, (m, _) in scans.items()},
                    "first": None if thresholds is None else {c: int(a[0]) for c, (_, a) in scans.items()}}
            if oracle:
                path["oracle_linear_kl_fraction"] = {
                    name: float(np.linalg.norm(np.linalg.solve(cholesky, A.T @ delta)) ** 2 / (2 * data.I_STAR))
                    for name, (A, cholesky) in oracle.items()
                }
            paths.append(path)
    return {"mode": mode, "role": role, "arm": "primary", "outer_fit_id": fit, "train_seed": rec["train_seed"],
            "calibration_id": None, "horizon": spec["horizon"], "tau": spec["tau"],
            "cells": [[c, *v] for c, v in ev.CELLS.items()],
            "thresholds": None if thresholds is None else {c: float(thresholds[c]) for c in ev.CELLS},
            "paths": paths, "diagnostics": {"oracle": role in data.ALT_ROLES, "moments": _summary(acc)}}


def vectors(record, field, family=None):
    rows = [p for p in record["paths"] if p["family"] == family]
    if field not in ("max", "first"):
        raise ValueError(f"unknown phase field {field!r}")
    if (not rows or [p["path_id"] for p in rows] != list(range(len(rows)))
            or any(not isinstance(p.get(field), dict) or set(p[field]) != set(ev.CELLS) for p in rows)):
        raise ev.IncompleteCell(f"{record['role']} has incomplete {field} vectors for {family}")
    return {cell: np.array([row[field][cell] for row in rows]) for cell in ev.CELLS}


def calibrate_cells(record):
    if record["role"] != "CAL" or record["thresholds"] is not None:
        raise ValueError("thresholds come only from an unthresholded CAL record")
    maxima, n = vectors(record, "max"), len(record["paths"])
    if len(maxima[next(iter(ev.CELLS))]) != n:
        raise ev.IncompleteCell("CAL contains rows outside the null cohort")
    if state.calibration_rank(n, ev.ALPHA) is None:
        raise ev.IncompleteCell(f"insufficient_calibration: n={n} at alpha={ev.ALPHA}")
    return {c: ev.calibrate(m) for c, m in maxima.items()}


def reports(record):
    kind = {"HOLD_NULL": "NULL", "ALT": "ALT"}.get(record["role"])
    if kind is None:
        raise ValueError("reports reduce HOLD_NULL or ALT records only")
    one, H, out = ev.null_check if kind == "NULL" else ev.alt_summary, record["horizon"], {}
    for family in data.FAMILIES if kind == "ALT" else (None,):
        firsts = vectors(record, "first", family)
        out[family or "NULL"] = {"cells": {c: one(f, H) for c, f in firsts.items()},
                                 "pairs": ev.pair_reports(firsts, H, kind)}
    return out
