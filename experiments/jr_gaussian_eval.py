import hashlib
import math
from fractions import Fraction
from typing import NamedTuple

import numpy as np
from scipy.stats import binom, norm

from experiments import jr_gaussian_state as st
from experiments import pca_drift_benchmark as pdb
from experiments import pca_info_online as pio
from tools.ops import jr_audit

WINDOW, GAMMA, S2 = 128, 504, 0.0034068772765664954
PRIMARY = ("JEPA_REPAIRED8_FULL", "PCA_COMMON8_FULL")
CP_TAIL, FPR_LIMIT, MARGIN = .05, .06, .01
GRID = range(2000, 20001, 250)
KAPPA, RANK_REL = 1e4, 1e-12
DESCRIPTIVE = ("DESCRIPTIVE_ONLY_UNDER_NULL_INCONCLUSIVE", "COMMON_NOMINAL_ALPHA_ONLY")
RULE_SHA256 = st.digest({"alpha": "1/20", "cp_tail": CP_TAIL, "fpr_limit": "3/50",
                         "gate": "1-0.20/3", "grid": list(GRID), "margin": "1/100"})
tango_interval = pio.tango_interval


class NumericUnsafe(ValueError):
    code = "NUMERIC_READOUT_UNSAFE"


class AltGrant(NamedTuple):
    permissions: frozenset
    forced_descriptive: bool = False


def _arr_sha(value):
    a = np.ascontiguousarray(value)
    return hashlib.sha256(f"{a.dtype.str}{a.shape}".encode() + a.tobytes()).hexdigest()


def _moments(rows):
    a = np.asarray(rows)
    if a.ndim != 2 or min(a.shape) < 1 or len(a) < 2 or a.dtype.kind != "f" or not np.isfinite(a).all():
        raise ValueError("rows must be a finite floating point matrix with at least two rows")
    a = a.astype(np.float64, copy=False)
    mu = a.mean(axis=0)
    mu += (a - mu).mean(axis=0)
    centered = a - mu
    return mu, centered.T @ centered / (len(a) - 1), centered


def _eigen(matrix):
    lam, axes = np.linalg.eigh((matrix + matrix.T) / 2)
    order = np.argsort(-lam, kind="stable")
    u = axes[:, order]
    pivots = np.argmax(np.abs(u), axis=0)
    return lam[order], u * np.where(u[pivots, np.arange(u.shape[1])] < 0, -1.0, 1.0)


def _condition(lam):
    return float(lam[0] / lam[-1]) if lam[-1] > 0 else None


def _invertible(lam):
    value = _condition(lam)
    return value is not None and value <= KAPPA


def _readout_id(record):
    arrays = ("center", "W", "fit_cov", "fit_sd", "fit_axes")
    metadata = ("variant", "eta", "k", "floor", "precision", "fit_rows_sha256")
    return st.digest({**{k: record[k] for k in metadata}, **{k: _arr_sha(record[k]) for k in arrays}})


def _verified(record):
    arrays = ("center", "W", "fit_cov", "fit_sd", "fit_axes")
    if any(record[key].flags.writeable for key in arrays) or record["readout_id"] != _readout_id(record):
        raise st.StageCorrupt("readout disagrees with its identity")
    return record["center"], record["W"]


def _unsafe(message, report):
    error = NumericUnsafe(message)
    error.report = report
    return error


def fit_readout(rows, variant, *, floor):
    """Fit the specified readout in float64 using FIT rows."""
    if variant not in ("D0", "D1", "D2", "D3") or not math.isfinite(floor) or floor <= 0:
        raise ValueError("invalid readout variant or scale floor")
    center, cov, centered = _moments(rows)
    n, d = centered.shape
    if n <= d:
        raise ValueError("readout FIT needs more rows than coordinates")
    sd = np.sqrt(np.diag(cov))
    lam_c, _ = _eigen(cov)
    singular = np.linalg.svd(centered, compute_uv=False)
    singular = singular[singular > 0]
    p = singular / singular.sum() if singular.size else singular
    report = {"sd": sd.tolist(), "lambda_C": lam_c.tolist(), "cond_C": _condition(lam_c),
              "rank_C": int(np.count_nonzero(lam_c > max(RANK_REL * lam_c[0], floor**2))),
              "pr": float(np.sum(singular**2)**2 / np.sum(singular**4)) if singular.size else None,
              "rankme": float(np.exp(-np.dot(p, np.log(p)))) if p.size else None}
    if not np.isfinite(sd).all() or np.any(sd <= floor):
        raise _unsafe("coordinate scale at or below floor", report)
    inv = 1 / sd
    lam, axes = _eigen(inv[:, None] * cov * inv)
    rank = int(np.count_nonzero(lam > RANK_REL * lam[0]))
    report.update(lambda_R=lam.tolist(), cond_R=_condition(lam), rank_R=rank)
    eta, k = None, None
    fit_axes = axes[:, :0]
    if variant == "D0":
        if report["rank_C"] != d:
            raise _unsafe("D0 requires useful full rank", report)
        w = np.diag(inv)
    elif variant == "D1":
        if not _invertible(lam):
            raise _unsafe("D1 requires a positive definite, well-conditioned correlation matrix", report)
        w = ((axes * lam**-.5) @ axes.T) * inv
    else:
        regular = [(e, (1 - e) * lam + e) for e in (.01, .10)]
        regular = [(e, l) for e, l in regular if _invertible(l)]
        full_rank = rank == report["rank_C"] == d
        if variant == "D2":
            if not full_rank or not regular:
                raise _unsafe("D2 requires useful full rank and admissible regularization", report)
            eta, l = regular[0]
            w = ((axes * l**-.5) @ axes.T) * inv
        else:
            if _invertible(lam) or (full_rank and regular):
                raise st.AuthorityRefused("D3 requires numerical ineligibility of full whitening")
            k = next((j for j in (4, 2) if j < d and j <= rank
                      and lam[j - 1] - lam[j] > 1e-6 * lam[0] and _invertible(lam[:j])), None)
            if k is None:
                raise _unsafe("no admissible D3 dimension", report)
            fit_axes = axes[:, :k]
            w = (fit_axes * lam[:k]**-.5).T * inv
    record = dict(center=center, W=w, fit_cov=cov, fit_sd=sd, fit_axes=fit_axes, variant=variant,
                  k=k, eta=eta, floor=float(floor), precision="float64", K=d, d=w.shape[0],
                  fit_rows_sha256=_arr_sha(rows), report=report)
    for array in (center, cov, sd, fit_axes, w):
        array.setflags(write=False)
    record["readout_id"] = _readout_id(record)
    return record


def check_readout(params, rows):
    """Measure independent CHECK drift in the frozen FIT metric."""
    center, w = _verified(params)
    mean, cov, _ = _moments(rows)
    if mean.shape != center.shape:
        raise ValueError("CHECK coordinates differ from FIT")
    a, b = w @ params["fit_cov"] @ w.T, w @ cov @ w.T
    lam, axes = _eigen(a)
    report = {"status": "FAIL", "condition": _condition(lam), "covariance_error": None,
              "center_error": None, "sin_theta_max": None, "readout_id": params["readout_id"]}
    if not _invertible(lam) or _eigen(b)[0][-1] <= 0:
        return report
    inverse = (axes * lam**-.5) @ axes.T
    error = inverse @ b @ inverse - np.eye(w.shape[0])
    report["covariance_error"] = float(np.max(np.abs(_eigen(error)[0])))
    report["center_error"] = float(np.linalg.norm(inverse @ w @ (mean - center)))
    errors = [report["covariance_error"], report["center_error"]]
    if params["variant"] == "D3":
        inv = 1 / params["fit_sd"]
        lam_check, check_axes = _eigen(inv[:, None] * cov * inv)
        k = params["k"]
        if lam_check[k - 1] - lam_check[k] <= 1e-6 * lam_check[0]:
            return report
        joined = params["fit_axes"].T @ check_axes[:, :k]
        smallest = np.linalg.svd(joined, compute_uv=False)[-1]
        angle = math.sqrt(max(0.0, 1 - smallest**2))
        report["sin_theta_max"] = angle
        errors.append(angle)
    report["status"] = "PASS" if all(value <= .35 for value in errors) else "FAIL"
    return report


def _apply(center, w, rows):
    x = rows - center
    out = np.zeros((*x.shape[:-1], w.shape[0]))
    for j in range(w.shape[1]):
        out += x[..., j, None] * w[:, j]
    return out


def apply_readout(rows, record):
    """Apply a sealed readout with partition-independent accumulation."""
    center, w = _verified(record)
    x = np.asarray(rows)
    if x.ndim < 1 or x.shape[-1] != center.size or x.dtype != np.float64 or not np.isfinite(x).all():
        raise ValueError("readout inputs must be finite float64 scores")
    return _apply(center, w, x)


def comparator_rows(x_fit, x, k):
    """Project a PCA comparator under the existing fit-record convention."""
    record = pio.fit_record(x_fit, k)
    axes = np.asarray(record["V"])[:, :k]
    return _apply(np.asarray(record["mean"]), axes.T, np.asarray(x, dtype=np.float64)), {
        "V": _arr_sha(axes), "K": k}


def scan(scores, readout, policy, *, threshold):
    """Compute the predictable masked scan and first GE crossing."""
    x = np.asarray(scores)
    if x.ndim != 3 or min(x.shape) < 1:
        raise ValueError("scores must have shape (paths, days, coordinates)")
    if threshold is not None and not math.isfinite(threshold):
        raise ValueError("threshold must be finite")
    z = apply_readout(x, readout)
    if policy == "FULL":
        cost, mask = None, np.ones(z.shape, dtype=bool)
    elif policy == "INFO":
        cost = np.array([pdb.mixture_cost(j, GAMMA) for j in range(1, z.shape[-1] + 1)])
        mask = pio.online_masks(z, WINDOW, cost, "INFO")
    else:
        raise ValueError("policy must be FULL or INFO")
    w, first = pio.masked_scan(z, mask, S2, threshold)
    maximum = w.max(axis=1)
    if threshold is not None and not np.array_equal(first != -1, maximum >= threshold):
        raise ArithmeticError("crossing and path maximum disagree")
    return {"readout_id": readout["readout_id"], "policy": policy, "threshold": threshold, "W": w,
            "first": first.astype(np.int64), "maxima": maximum, "mask": mask, "cost": cost}


def calibrate(maxima, alpha):
    """Compute the exact predictive rank and its strict order-statistic threshold."""
    values = np.asarray(maxima)
    alpha = Fraction(str(alpha))
    if values.ndim != 1 or values.dtype != np.float64 or not np.isfinite(values).all() or not 0 < alpha < 1:
        raise ValueError("calibration requires finite float64 maxima and 0 < alpha < 1")
    n = len(values)
    rank = pdb.predictive_rank(n, alpha)
    if rank < 0:
        return {"status": "INSUFFICIENT_CALIBRATION", "r": rank, "n": n}
    index = n - rank - 1
    try:
        threshold, rank, alarms = pdb.rank_threshold(values, alpha, "GE")
    except pdb.CalibrationFailed as error:
        raise NumericUnsafe("calibration threshold is not finite") from error
    order_stat = math.nextafter(threshold, -math.inf)
    return {"status": "CALIBRATED", "n": n, "r": rank, "order_index": index, "order_stat": order_stat,
            "threshold": threshold, "alarms": alarms,
            "maxima_sha256": _arr_sha(values)}


def calibration_record(payload):
    keys = ("design_id", "cell", "readout_id", "alpha")
    try:
        params = {name: payload[name] for name in keys}
        if not (st.SHA256.fullmatch(params["design_id"]) and st.SHA256.fullmatch(params["readout_id"])
                and st.SAFE_ID.fullmatch(params["cell"]) and params["alpha"] == [1, 20]):
            raise st.StageCorrupt("invalid sealed calibration parameters")
        ids, scores = payload["path_ids"], payload["maxima"]
        if (type(ids) is not list or type(scores) is not list or len(ids) != len(scores)
                or any(type(i) is not int or i != n for n, i in enumerate(ids))
                or any(type(score) not in (int, float) or not math.isfinite(score) for score in scores)):
            raise st.StageCorrupt("invalid sealed calibration paths or maxima")
        alpha = Fraction(*params["alpha"])
        rank = calibrate(np.asarray(scores, dtype=np.float64), alpha)
        if rank["status"] != "CALIBRATED" or jr_audit.rank_witness(scores, alpha) != tuple(
                rank[k] for k in ("r", "order_index", "order_stat", "threshold")):
            raise st.StageCorrupt("sealed calibration rank witness disagrees")
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        if isinstance(error, st.StageCorrupt):
            raise
        raise st.StageCorrupt("invalid sealed calibration record") from error
    identity = {**params, **{key: rank[key] for key in ("maxima_sha256", "n", "r", "order_index", "threshold")}}
    return {**rank, "calibration_id": st.digest(identity)}


def _verified_calibrations(frozen, cells):
    if type(frozen) is not dict or frozen.get("phase") != "CAL" or type(frozen.get("source")) is not dict:
        raise st.AuthorityRefused("sealed CAL source is required")
    source = frozen["source"]
    fd, design = source["stage_fd"], source["design_id"]
    chain = st.sealed_chain(fd, "JR02", design)
    proof = next((doc for phase, digest, doc in chain
                  if phase == "QUAL" and digest == source["manifest_sha256"]), None)
    if proof is None:
        raise st.StageCorrupt("calibration is outside the sealed QUAL fixture")
    files = {f"QUAL/{item['path']}": item for item in proof["files"]}
    verified = {}
    for cell in cells:
        item = frozen["calibration"].get(cell)
        entry = files.get(item.get("path")) if type(item) is dict else None
        if entry is None or entry["schema"] != "jr02/fixture/calibration/1":
            raise st.StageCorrupt("calibration lacks a sealed maxima partition")
        raw = st.read_regular(fd, item["path"], entry["size"])
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise st.StageCorrupt("calibration maxima changed")
        payload = st.loads(raw)
        if (payload.get("design_id"), payload.get("cell"), payload.get("readout_id"), payload.get("alpha")) != (
                design, cell, item.get("readout_id"), item.get("alpha")):
            raise st.StageCorrupt("sealed calibration parameters differ")
        rank = calibration_record(payload)
        if (rank["calibration_id"], rank["threshold"]) != (item.get("calibration_id"), item.get("threshold")):
            raise st.StageCorrupt("calibration identity or threshold differs from sealed maxima")
        verified[cell] = rank
    return verified


def _cp_status(k, n):
    lo, hi = pio.cp_bounds(k, n, CP_TAIL)
    status = "NULL_VALIDATED" if hi <= FPR_LIMIT else "NULL_FAILED" if lo > FPR_LIMIT else "NULL_INCONCLUSIVE"
    return lo, hi, status


def _last_true(predicate, n):
    lo, hi = 0, n
    while lo <= hi:
        mid = (lo + hi) // 2
        if predicate(mid):
            lo = mid + 1
        else:
            hi = mid - 1
    return hi


def _k_bounds(n):
    return (_last_true(lambda k: pio.cp_bounds(k, n, CP_TAIL)[1] <= FPR_LIMIT, n),
            _last_true(lambda k: pio.cp_bounds(k, n, CP_TAIL)[0] <= FPR_LIMIT, n) + 1)


def _hit_rows(record, n, horizon):
    first, maxima = np.asarray(record["first"]), np.asarray(record["maxima"])
    if first.shape != (n,) or maxima.shape != (n,):
        return None
    _t_h(first, horizon)
    threshold = record["threshold"]
    if maxima.dtype != np.float64 or not np.isfinite(maxima).all() or not math.isfinite(threshold):
        raise st.StageCorrupt("invalid maxima or frozen threshold")
    hits = first != -1
    if not np.array_equal(hits, maxima >= threshold):
        raise st.StageCorrupt("alarms disagree with maxima and frozen threshold")
    return hits


def _plan_row(n, p_left, p_right, diff, q_upper):
    k_ok, k_fail = _k_bounds(n)
    left, right = (float(binom.cdf(k_ok, n, max(.05, p))) for p in (p_left, p_right))
    se = math.sqrt(q_upper / n)
    nominal = float(binom.cdf(k_ok, n, .05))
    if se:
        limit = MARGIN / se - norm.isf(CP_TAIL)
        tost = max(0.0, float(norm.cdf(limit - diff / se) - norm.cdf(-limit - diff / se)))
        reference_tost = max(0.0, float(2 * norm.cdf(limit) - 1))
    else:
        tost = float(abs(diff) < MARGIN)
        reference_tost = 1.0
    return {"n_candidate": n, "k_ok_left": k_ok, "k_ok_right": k_ok, "k_fail_left": k_fail,
            "k_fail_right": k_fail, "p_left": p_left, "p_right": p_right, "diff": diff, "q_upper": q_upper,
            "power_left": left, "power_right": right, "power_tost": tost,
            "power_at_nominal": nominal, "power_tost_at_zero": reference_tost,
            "admissible": min(left, right, tost) >= 1 - .20 / 3}


def plan_hold(null_plan, frozen):
    """Compute the frozen HOLD allocation from a complete NULL_PLAN fixture."""
    if null_plan.get("phase") != "NULL_PLAN" or frozen.get("phase") != "CAL":
        raise st.AuthorityRefused("planning reads NULL_PLAN against frozen CAL")
    n = null_plan["n"]
    if n != GRID.start or set(null_plan["cells"]) != set(PRIMARY):
        raise st.AuthorityRefused("invalid NULL_PLAN allocation")
    calibrated = _verified_calibrations(frozen, PRIMARY)
    hits = []
    for cell in PRIMARY:
        record, cal = null_plan["cells"][cell], calibrated[cell]
        if (record["calibration_id"], record["threshold"]) != (cal["calibration_id"], cal["threshold"]):
            raise st.StageCorrupt("NULL_PLAN calibration drift")
        hit = _hit_rows(record, n, null_plan.get("horizon", 250))
        if hit is None:
            raise st.StageCorrupt("incomplete NULL_PLAN partition")
        hits.append(hit)
    l, r = hits
    a, b = int(l.sum()), int(r.sum())
    q_upper = pio.cp_bounds(int(np.count_nonzero(l != r)), n, CP_TAIL)[1]
    rows = [_plan_row(m, a / n, b / n, (a - b) / n, q_upper) for m in GRID]
    inadequate = Fraction(max(a, b), n) >= Fraction(3, 50) or Fraction(abs(a - b), n) >= Fraction(1, 100)
    pick = None if inadequate else next((row["n_candidate"] for row in rows if row["admissible"]), None)
    if inadequate:
        status = "NULL_PLAN_INFEASIBLE"
    elif pick is None:
        status = "PLAN_CAPPED_EXPECT_INCONCLUSIVE"
    else:
        status = "PLANNED"
    confirmatory = status == "PLANNED"
    if not confirmatory and status in frozen["permissions"]:
        pick = GRID[-1]
    first = (null_plan["cells"][cell]["first"] for cell in PRIMARY)
    if jr_audit.plan_witness(*first, frozen["permissions"]) != (status, pick):
        raise st.StageCorrupt("independent PRE_HOLD allocation witness disagrees")
    return {"status": status, "confirmatory": confirmatory, "n_hold": pick, "stop": pick is None,
            "rule_sha256": RULE_SHA256, "rows": rows,
            "verified_calibration_ids": {cell: cal["calibration_id"] for cell, cal in calibrated.items()}}


def pre_alt(records, grant):
    """Classify a held-out fixture against the frozen decision rules."""
    if type(grant) is not AltGrant or records.get("phase") != "HOLD":
        raise st.AuthorityRefused("PRE_ALT requires HOLD records and an ALT grant")
    plan = records["plan"]
    n = plan["n_hold"]
    if plan.get("stop") or type(n) is not int or n < 1 or records["n"] != n:
        raise st.AuthorityRefused("HOLD allocation does not match the record")
    calibrated = _verified_calibrations(records.get("frozen_calibration"), records["cells"])
    hits, units = {}, {}
    for key, record in sorted(records["cells"].items()):
        cal = calibrated[key]
        if (record.get("calibration_id"), record.get("threshold")) != (cal["calibration_id"], cal["threshold"]):
            raise st.StageCorrupt("HOLD calibration differs from sealed maxima")
        result = _hit_rows(record, n, records.get("horizon", 250))
        if result is None:
            units[key] = {"status": "INCOMPLETE"}
            continue
        hits[key] = result
        k = int(result.sum())
        lo, hi, status = _cp_status(k, n)
        units[key] = {"n": n, "k": k, "fpr": k / n, "cp_lo": lo, "cp_hi": hi,
                      "limit": FPR_LIMIT, "status": status}
    status_set = {units.get(key, {"status": "INCOMPLETE"})["status"] for key in PRIMARY}
    output = {"unit": units, "pairs": {}, "excluded": [], "alt": False, "reasons": []}
    if "NULL_FAILED" in status_set or "INCOMPLETE" in status_set:
        output["status"] = "BLOCKED_NULL_FAILED" if "NULL_FAILED" in status_set else "INCOMPLETE"
        return output
    excluded = {key for key, unit in units.items()
                if key not in PRIMARY and unit["status"] in ("NULL_FAILED", "INCOMPLETE")}
    pairs = output["pairs"]
    for left, right in map(tuple, records["pairs"]):
        if left in excluded or right in excluded:
            continue
        if (left, right) in pairs or left == right or left not in hits or right not in hits:
            raise st.StageCorrupt("invalid HOLD pairing")
        a, b = hits[left], hits[right]
        b10, b01 = int(np.count_nonzero(a & ~b)), int(np.count_nonzero(b & ~a))
        lo, hi = tango_interval(b10, b01, n, CP_TAIL)
        pairs[left, right] = {"n": n, "b10": b10, "b01": b01, "diff": (b10 - b01) / n,
                              "lo": lo, "hi": hi, "margin": MARGIN, "equiv": -MARGIN < lo and hi < MARGIN,
                              "calibration_ids": [records["cells"][c]["calibration_id"] for c in (left, right)]}
    if PRIMARY not in pairs:
        raise st.StageCorrupt("primary HOLD contrast missing")
    reasons = [reason for reason, need in zip(DESCRIPTIVE, ("NULL_INCONCLUSIVE" in status_set,
                                                          not pairs[PRIMARY]["equiv"]), strict=True) if need]
    forced = grant.forced_descriptive or not plan["confirmatory"]
    status = "FORCED_DESCRIPTIVE" if forced else "AT_ATTAINED_COMPARABLE_FPR"
    if reasons:
        status = "+".join(reasons) if set(reasons) <= grant.permissions else "STOP_NO_PERMISSION"
    return {**output, "status": status, "alt": status != "STOP_NO_PERMISSION", "reasons": reasons,
            "excluded": sorted(excluded)}


def _t_h(first, horizon):
    a = np.asarray(first)
    if type(horizon) is not int or horizon < 1 or a.ndim != 1 or a.dtype != np.int64:
        raise ValueError("invalid horizon or first crossing type")
    hit = a != -1
    if np.any(hit & ((a < 1) | (a > horizon))):
        raise ValueError("first crossing outside horizon")
    return np.where(hit, a, horizon).astype(np.float64), hit


def _alt_cell(first, horizon):
    times, hit = _t_h(first, horizon)
    n, hits = len(times), int(hit.sum())
    return {"n": n, "hits": hits, "censored": n - hits, "rmst": float(times.mean()) if n else None,
            "rate": hits / n if n else None, "status": "COMPUTED" if n else "INCOMPLETE"}


def _paired_bootstrap(left, right, horizon, words, *, B=10000):
    a, _ = _t_h(left, horizon)
    b, _ = _t_h(right, horizon)
    if a.shape != b.shape or not len(a) or type(B) is not int or B < 1:
        raise ValueError("paired bootstrap needs aligned nonempty paths and B > 0")
    diff = a - b
    rng = np.random.default_rng(np.random.SeedSequence(words))
    reps = np.array([diff[rng.integers(len(diff), size=len(diff))].mean() for _ in range(B)])
    return {"estimate": float(diff.mean()), "upper95": float(np.quantile(reps, .95, method="inverted_cdf")),
            "reps": reps}


def _day_mean(values, days):
    data, groups = np.asarray(values, dtype=np.float64), np.asarray(days)
    if data.shape != groups.shape or data.ndim != 1 or groups.dtype.kind not in "iu" or not np.isfinite(data).all():
        raise ValueError("losses and integer day indices must be aligned")
    if not data.size:
        return math.nan, "NOT_EVALUABLE"
    _, slots, counts = np.unique(groups, return_inverse=True, return_counts=True)
    return float(np.mean(np.bincount(slots, weights=data) / counts)), "COMPUTED"
