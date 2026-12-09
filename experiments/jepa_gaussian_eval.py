import math

import numpy as np
from scipy.stats import norm

from experiments import pca_drift_benchmark as pdb
from experiments import pca_info_online as pio

S2 = 0.0034068772765664954
WINDOW = 128
GAMMA = 504
ALPHA = 0.05
LAMBDA_F = 0.001
CP_TAIL = 0.05
FPR_LIMIT = 0.06
TANGO_TAIL = 0.025
SD_ABS = 1e-8
SD_REL = 1e-4
RANK_REL = 1e-6
POLICIES = ("FULL", "INFO")
REPR_DIMS = {"JEPA_ODD8": 8, "PCA_COMMON8": 8, "RANDOM_RES8": 8, "PCA_HIST20": 20}
CELLS = {
    "JEPA_ODD8_FULL": ("JEPA_ODD8", "FULL"),
    "JEPA_ODD8_INFO": ("JEPA_ODD8", "INFO"),
    "PCA_COMMON8_FULL": ("PCA_COMMON8", "FULL"),
    "PCA_COMMON8_INFO": ("PCA_COMMON8", "INFO"),
    "RANDOM_RES8_FULL": ("RANDOM_RES8", "FULL"),
    "PCA_HIST20_INFO": ("PCA_HIST20", "INFO"),
    "PCA_HIST20_FULL": ("PCA_HIST20", "FULL"),
}
PAIRS = {
    "JEPA_PCA_FULL": ("JEPA_ODD8_FULL", "PCA_COMMON8_FULL"),
    "JEPA_PCA_INFO": ("JEPA_ODD8_INFO", "PCA_COMMON8_INFO"),
    "JEPA_INFO_FULL": ("JEPA_ODD8_INFO", "JEPA_ODD8_FULL"),
    "PCA_COMMON8_INFO_FULL": ("PCA_COMMON8_INFO", "PCA_COMMON8_FULL"),
    "PCA_HIST20_INFO_FULL": ("PCA_HIST20_INFO", "PCA_HIST20_FULL"),
    "JEPA_RANDOM_FULL": ("JEPA_ODD8_FULL", "RANDOM_RES8_FULL"),
}


class ModelDegenerate(ValueError):
    pass


class IncompleteCell(ValueError):
    pass


def _finite(a, name, ndim=None):
    a = np.asarray(a)
    if (ndim is not None and a.ndim != ndim) or a.size == 0 or a.dtype.kind not in "fiu":
        raise ValueError(f"{name} must be a non-empty real array (ndim {ndim}), got {a.dtype} {a.shape}")
    a = a.astype(np.float64, copy=False)
    if not np.isfinite(a).all():
        raise ValueError(f"{name} must contain finite values")
    return a


def _frozen(a):
    a = np.asarray(a, dtype=np.float64)
    return np.frombuffer(a.tobytes(), dtype=np.float64).reshape(a.shape)


def _words(words):
    w = tuple(words) if isinstance(words, (tuple, list, np.ndarray)) and np.ndim(words) > 0 else ()
    if not w or not all(isinstance(x, (int, np.integer)) and not isinstance(x, bool) and 0 <= x < 2 ** 32 for x in w):
        raise ValueError(f"words must be a non-empty sequence of uint32 integers, got {words!r}")
    return [int(x) for x in w]


def residual(X, s, b, lambda_f=LAMBDA_F):
    X, s, b = _finite(X, "X"), _finite(s, "s", 1), _finite(b, "b", 1)
    if not (np.ndim(lambda_f) == 0 and math.isfinite(lambda_f) and lambda_f >= 0.0):
        raise ValueError(f"lambda_f must be a finite scalar >= 0, got {lambda_f!r}")
    if (X.ndim < 2 or X.shape[-1] != s.size or b.shape != s.shape or (s <= 0.0).any()
            or not np.isclose(np.linalg.norm(b), 1.0, rtol=1e-10, atol=0)):
        raise ValueError("need X (..., N), positive s (N,) and unit b (N,)")
    try:
        with np.errstate(over="raise", invalid="raise"):
            u = X / s
            return u - b * ((u * b).sum(axis=-1, keepdims=True) / ((b * b).sum() + lambda_f))
    except FloatingPointError as exc:
        raise ValueError("the common residual must be finite") from exc


def fit_comparators(X_train, s, b, *, words, lambda_f=LAMBDA_F):
    X = _finite(X_train, "X_train", 2)
    T, N = X.shape
    if T < 9 or N < 22:
        raise ValueError(f"need at least 9 REP_TRAIN rows and 22 columns, got {X.shape}")
    R = residual(X, s, b, lambda_f)
    words, b = _words(words), np.ascontiguousarray(b, dtype=np.float64)
    mean = R.mean(axis=0)
    _, sv, Vt = np.linalg.svd(R - mean, full_matrices=False)
    if not sv[7] > RANK_REL * sv[0]:
        raise ModelDegenerate("the centered REP_TRAIN residual has numeric rank below 8")
    axes = Vt[:8].T
    axes = axes * np.where(axes.sum(axis=0) < 0.0, -1.0, 1.0)
    G = np.random.default_rng(np.random.SeedSequence(words)).standard_normal((N, 8))
    Q, Rq = np.linalg.qr(G - np.outer(b, b @ G) / (b @ b))
    Q = Q * np.where(np.diag(Rq) < 0.0, -1.0, 1.0)
    hist = pio.fit_record(X, 20)
    lam = hist["lam"][1:21]
    if not (lam > 0.0).all():
        raise ModelDegenerate("PCA_HIST20 eigenvalues PC2-PC21 must be positive")
    return {"N": N, "lambda_f": float(lambda_f), "words": words, "s": _frozen(s), "b": _frozen(b),
            "pca_mean": _frozen(mean), "pca_axes": _frozen(axes), "random_axes": _frozen(Q),
            "hist_mean": _frozen(hist["mean"]), "hist_axes": _frozen(hist["V"][:, 1:21]),
            "hist_scale": _frozen(np.sqrt(lam))}


def linear_readouts(X, record):
    X = _finite(X, "X")
    if X.shape[-1] != record["N"]:
        raise ValueError(f"X must end with {record['N']} columns, got {X.shape}")
    R = residual(X, record["s"], record["b"], record["lambda_f"])
    return {"PCA_COMMON8": (R - record["pca_mean"]) @ record["pca_axes"],
            "RANDOM_RES8": R @ record["random_axes"],
            "PCA_HIST20": (X - record["hist_mean"]) @ record["hist_axes"] / record["hist_scale"]}


def _rows(rows, name):
    a = np.asarray(rows)
    if a.ndim < 2 or a.size == 0 or a.dtype.kind not in "fiu":
        raise ValueError(f"{name} must be a non-empty real (..., K) array, got {a.dtype} {a.shape}")
    a = a.astype(np.float64, copy=False)
    if not np.isfinite(a).all():
        raise ModelDegenerate(f"{name} holds non-finite values")
    return a


def fit_readout(rows):
    Z = _rows(rows, "READOUT_FIT rows")
    if Z.ndim != 2 or Z.shape[0] < 2:
        raise ValueError(f"READOUT_FIT rows must be (n >= 2, K), got {Z.shape}")
    center, scale = Z.mean(axis=0), Z.std(axis=0, ddof=1)
    if not (np.isfinite(center).all() and np.isfinite(scale).all()):
        raise ModelDegenerate("non-finite readout center or scale")
    if (scale <= SD_ABS).any() or (scale / scale.max() < SD_REL).any():
        raise ModelDegenerate(f"degenerate readout scale {scale.tolist()}")
    sv = np.linalg.svd((Z - center) / scale, compute_uv=False)
    rank = int((sv > RANK_REL * sv[0]).sum())
    if rank < Z.shape[1]:
        raise ModelDegenerate(f"standardized readout rank {rank} < K = {Z.shape[1]}")
    return {"K": int(Z.shape[1]), "n": int(Z.shape[0]), "rank": rank, "center": _frozen(center),
            "scale": _frozen(scale)}


def apply_readout(rows, record):
    Z = _rows(rows, "rows")
    if Z.shape[-1] != record["K"]:
        raise ValueError(f"rows must end with K = {record['K']} columns, got {Z.shape}")
    out = (Z - record["center"]) / record["scale"]
    if not np.isfinite(out).all():
        raise ModelDegenerate("non-finite standardized readout")
    return out


def fit_readouts(rows_by_repr):
    if not isinstance(rows_by_repr, dict) or set(rows_by_repr) != set(REPR_DIMS):
        raise IncompleteCell(f"READOUT_FIT needs exactly {sorted(REPR_DIMS)}")
    for r, K in REPR_DIMS.items():
        if np.shape(rows_by_repr[r])[-1:] != (K,):
            raise ValueError(f"{r} must have {K} columns, got {np.shape(rows_by_repr[r])}")
    if len({np.shape(v)[0] for v in rows_by_repr.values()}) != 1:
        raise IncompleteCell("READOUT_FIT row counts differ between representations")
    return {r: fit_readout(rows_by_repr[r]) for r in REPR_DIMS}


def diagnostics(rows):
    Z = _rows(rows, "rows")
    if Z.ndim != 2 or Z.shape[0] < 2:
        raise ValueError(f"diagnostics need (n >= 2, K) rows, got {Z.shape}")
    C = np.atleast_2d(np.cov(Z, rowvar=False))
    sv = np.linalg.svd(Z - Z.mean(axis=0), compute_uv=False)
    p = sv[sv > 0.0] / sv.sum() if sv.sum() > 0.0 else np.zeros(0)
    rankme = float(np.exp(-(p * np.log(p)).sum())) if p.size else None
    off, total = C - np.diag(np.diag(C)), float((C * C).sum())
    return {"std": Z.std(axis=0, ddof=1).tolist(), "rankme": rankme,
            "numeric_rank": int((sv > RANK_REL * sv[0]).sum()) if sv[0] > 0.0 else 0,
            "offdiag_energy": float((off * off).sum()) / total if total > 0.0 else None,
            "low_effective_rank": rankme is None or rankme < 4.0}


def _scores(Y):
    return _finite(Y, "Y (paths, H, K)", 3)


def policy_masks(Y, policy):
    Y = _scores(Y)
    if policy == "FULL":
        return np.ones(Y.shape, dtype=bool)
    if policy == "INFO":
        cost = np.array([pdb.mixture_cost(d, GAMMA) for d in range(1, Y.shape[2] + 1)], dtype=np.float64)
        return pio.online_masks(Y, WINDOW, cost, "INFO")
    raise ValueError(f"policy must be one of {POLICIES}, got {policy!r}")


def scan_scores(Y, policy, *, threshold=None):
    if threshold is not None and not (isinstance(threshold, (float, int, np.floating, np.integer))
                                      and not isinstance(threshold, (bool, np.bool_)) and math.isfinite(threshold)):
        raise ValueError(f"threshold must be None or a finite scalar, got {threshold!r}")
    Y = _scores(Y)
    return pio.masked_scan(Y, policy_masks(Y, policy), S2, None if threshold is None else float(threshold))


def calibrate(maxima):
    m = _finite(maxima, "maxima", 1)
    h, r, k = pdb.rank_threshold(m, ALPHA, "GE")
    i = int(m.size - r - 1)
    return {"h": float(h), "r": int(r), "n": int(m.size), "k": int(k), "order_index": i,
            "order_stat": float(np.sort(m)[i]), "alpha": ALPHA, "rule": "GE"}


def _horizon(horizon):
    if isinstance(horizon, bool) or not isinstance(horizon, (int, np.integer)) or horizon < 1:
        raise ValueError(f"horizon must be an integer >= 1, got {horizon!r}")
    return int(horizon)


def _first(first, horizon):
    H, a = _horizon(horizon), np.asarray(first)
    if a.ndim != 1 or a.dtype.kind not in "iu":
        raise ValueError(f"first must be a 1-D integer array, got {a.dtype} {a.shape}")
    if a.size == 0:
        raise IncompleteCell("first is empty")
    if not ((a == -1) | ((a >= 1) & (a <= H))).all():
        raise ValueError(f"first values must be -1 or lie in 1..{H}")
    return a.astype(np.int64), H


def _matched(left, right, horizon):
    (L, H), (R, _) = _first(left, horizon), _first(right, horizon)
    if L.size != R.size:
        raise IncompleteCell(f"paired vectors differ in length: {L.size} != {R.size}")
    return L, R, H


def _contrib(a, H):
    return np.where(a == -1, H, a).astype(np.float64)


def null_check(first, horizon):
    a, _ = _first(first, horizon)
    n, k = int(a.size), int((a != -1).sum())
    lo, hi = pio.cp_bounds(k, n, CP_TAIL)
    return {"n": n, "k": k, "fpr": k / n, "cp_lo": lo, "cp_hi": hi, "tail": CP_TAIL, "limit": FPR_LIMIT,
            "status": pio.null_status(k, n, FPR_LIMIT, 0.0, CP_TAIL)}


def _discord(L, R):
    a, c = L != -1, R != -1
    return int((a & ~c).sum()), int((~a & c).sum())


def paired_null(left, right, horizon):
    L, R, _ = _matched(left, right, horizon)
    n, (b10, b01) = int(L.size), _discord(L, R)
    lo, hi = pio.tango_interval(b10, b01, n, TANGO_TAIL)
    return {"n": n, "left_k": int((L != -1).sum()), "right_k": int((R != -1).sum()), "b10": b10, "b01": b01,
            "diff": (b10 - b01) / n, "tango_lo": float(lo), "tango_hi": float(hi), "tail": TANGO_TAIL}


def alt_summary(first, horizon):
    a, H = _first(first, horizon)
    n, hits = int(a.size), a != -1
    curve = np.cumsum(np.bincount(a[hits], minlength=H + 1)[1:]) / n
    return {"n": n, "horizon": H, "hits": int(hits.sum()), "censored": int(n - hits.sum()),
            "detection_rate": float(hits.mean()), "rmst": float(_contrib(a, H).mean()), "curve": curve.tolist()}


def paired_alt(left, right, horizon):
    L, R, H = _matched(left, right, horizon)
    d, n = _contrib(L, H) - _contrib(R, H), int(L.size)
    mean, sd, lo, hi = float(d.mean()), None, None, None
    if n > 1:
        sd = float(d.std(ddof=1))
        half = float(norm.ppf(0.975)) * sd / math.sqrt(n)
        lo, hi = mean - half, mean + half
    b10, b01 = _discord(L, R)
    return {"n": n, "horizon": H, "left_rmst": float(_contrib(L, H).mean()), "right_rmst": float(_contrib(R, H).mean()),
            "mean_diff": mean, "sd_diff": sd, "ci_lo": lo, "ci_hi": hi, "ci_defined": n > 1, "level": 0.95,
            "b10": b10, "b01": b01}


def pair_reports(firsts, horizon, kind):
    if kind not in ("NULL", "ALT"):
        raise ValueError(f"kind must be NULL or ALT, got {kind!r}")
    if not isinstance(firsts, dict) or set(firsts) != set(CELLS):
        raise IncompleteCell(f"pair reports need exactly the cells {sorted(CELLS)}")
    if len({np.shape(v) for v in firsts.values()}) != 1:
        raise IncompleteCell("cell vectors are not aligned")
    f = paired_null if kind == "NULL" else paired_alt
    return {name: f(firsts[left], firsts[right], horizon) for name, (left, right) in PAIRS.items()}
