"""Lightweight shared Gaussian exploration benchmark (NumPy only).

The supplied frame implements the pinned repository population construction.
The fresh random cohorts are intentionally new, not an exact replay of old runs.
This module is an evaluation helper, not a training runner.
"""
from pathlib import Path
import math
import zlib
import numpy as np

N = 239
H = 250
ALPHA = 0.05
ROOT = 2026121701
BLOCK = 32
FAMILIES = {
    "F0": None,
    "F1": (18, 19, 20, 21),
    "F2": (3, 9, 17, 21),
    "HEAD": (2, 3, 4, 5),
}
ROLES = {
    "TRAIN": 1, "VALID": 2, "PROBE_FIT": 3, "PROBE_TEST": 4,
    "DEV_MOMENT": 5, "DEV_CAL": 6, "DEV_HOLD": 7, "DEV_ALT": 8,
    "FINAL_CAL": 9, "FINAL_HOLD": 10, "FINAL_ALT": 11,
    "FINAL_MOMENT": 12, "EXTRA_CAL": 13, "EXTRA_HOLD": 14,
    "EXTRA_ALT": 15, "FIT_NORM": 16,
}
ROW_ROLES = {"TRAIN", "VALID", "PROBE_FIT", "PROBE_TEST", "DEV_MOMENT", "FINAL_MOMENT", "FIT_NORM"}
PATH_ROLES = set(ROLES) - ROW_ROLES


def make_frame():
    """Reconstruct the population formula of the pinned PILOT frame."""
    words = [32, 3232, zlib.crc32(b"PILOT"), zlib.crc32(b"frame"), N]
    g = np.random.default_rng(np.random.SeedSequence(words))
    a = np.column_stack((np.full(N, 1 / math.sqrt(N)), g.standard_normal((N, N - 1))))
    q, r = np.linalg.qr(a)
    v = q * np.sign(np.diag(r))
    lam = np.r_[16., .05 + 6. * np.exp(-np.arange(N - 1) / 8.)]
    return v, lam


def frame():
    """Load the common numeric frame, avoiding host-dependent QR differences."""
    with np.load(Path(__file__).with_name("population.npz"), allow_pickle=False) as f:
        return f["V"], f["lam"]


def rng(*words):
    return np.random.default_rng(np.random.SeedSequence([ROOT, *map(int, words)]))


def root_matrix():
    v, lam = frame()
    return v * np.sqrt(lam)


def rows(panel, role, n):
    """One independent daily panel per role and panel; TRAIN prefixes are nested."""
    if role not in ROW_ROLES or n < 2 or panel < 0:
        raise ValueError("bad row request")
    return rng(panel, ROLES[role], 0).standard_normal((n, N)) @ root_matrix().T


def preprocessor(train):
    """TRAIN-only RMS and first eigenvector of the uncentered standardized second moment."""
    s = np.sqrt(np.mean(np.asarray(train, dtype=np.float64)**2, axis=0))
    if not np.all(np.isfinite(s) & (s > 0)):
        raise ValueError("invalid scales")
    u = train / s
    b = np.linalg.eigh(u.T @ u / len(u))[1][:, -1]
    return s, b


def residual_map(s, b, mask=None, ridge=.001):
    """Map raw columns to residuals using factor estimated from visible coordinates only."""
    m = np.zeros(len(s), dtype=bool) if mask is None else np.asarray(mask, dtype=bool)
    bv = b * ~m
    return (np.eye(len(s)) - np.outer(b, bv) / (b @ bv + ridge)) / s


def baselines(train, d, random_seed=0):
    """Equal-d linear baseline maps on the same TRAIN residuals."""
    if not 1 <= d <= N:
        raise ValueError("invalid d")
    p = residual_map(*preprocessor(train))
    z = train @ p.T
    _, sing, vh = np.linalg.svd(z - z.mean(0), full_matrices=False)
    if d > len(sing) or sing[d-1] <= 0:
        raise ValueError("rank insufficient")
    out = {"PCA_TOP": vh[:d] @ p}
    q, _ = np.linalg.qr(rng(random_seed, 701, d).standard_normal((N, d)))
    out["RANDOM_FULL"] = q.T @ p
    if d <= 20:
        idx = np.rint(np.linspace(0, 19, d)).astype(int) if d > 1 else np.array([0])
        out["PCA_SPREAD20"] = vh[idx] @ p
        q20, _ = np.linalg.qr(rng(random_seed, 702, d).standard_normal((20, d)))
        # Isotropic in fitted, whitened top-20 residual PC coordinates.
        axes20 = vh[:20] / (sing[:20, None] / np.sqrt(len(z)-1))
        out["RANDOM_WHITE20"] = q20.T @ axes20 @ p
    return out


def unit_directions(panel, role, family, n):
    """Whitened shift directions; fixed support families use balanced sign profiles."""
    if family not in FAMILIES or role not in ROLES or n < 1:
        raise ValueError("invalid shift request")
    f = list(FAMILIES).index(family) + 1
    generator = rng(panel, ROLES[role], f, 401)
    u = np.zeros((n, N))
    support = FAMILIES[family]
    if support is None:
        a = generator.standard_normal((n, 20))
        u[:, 1:21] = a / np.linalg.norm(a, axis=1, keepdims=True)
    else:
        if n % 16:
            raise ValueError("structured families require multiples of 16")
        bits = ((np.arange(16)[:, None] >> np.arange(4)) & 1)
        signs = np.tile((2*bits-1)/2., (n//16, 1))
        u[:, np.array(support)-1] = signs[generator.permutation(n)]
    return u


def shifts(panel, role, family, n, intensity=.25):
    """Mean translation in raw coordinates with per-observation KL equal to intensity."""
    if intensity < 0:
        raise ValueError("negative KL")
    u = unit_directions(panel, role, family, n)
    return math.sqrt(2 * intensity) * (u @ root_matrix().T)


def path_batches(panel, role, n, family=None, intensity=.25, onset=1, horizon=H):
    """Yield (first path index, raw batch); role-specific noise shared across methods."""
    if role not in PATH_ROLES or n < 1 or horizon < 1 or not 1 <= onset <= horizon:
        raise ValueError("invalid path request")
    alt = role.endswith("_ALT")
    if alt != (family in FAMILIES):
        raise ValueError("ALT requires a family; null requires none")
    if not alt and family is not None:
        raise ValueError("null family must be None")
    code = list(FAMILIES).index(family) + 1 if alt else 0
    delta = shifts(panel, role, family, n, intensity) if alt else None
    root = root_matrix()
    for first in range(0, n, BLOCK):
        size = min(BLOCK, n - first)
        x = rng(panel, ROLES[role], code, 402, first//BLOCK).standard_normal((size, horizon, N)) @ root.T
        if alt:
            x[:, onset-1:] += delta[first:first+size, None, :]
        yield first, x


def fit_whitener(z_train):
    """Fit full-rank symmetric whitening; fail explicitly instead of hiding ridge/rank loss."""
    z = np.asarray(z_train, dtype=np.float64)
    if z.ndim != 2 or len(z) <= z.shape[1] or not np.isfinite(z).all():
        raise ValueError("invalid latent fit rows")
    center = z.mean(0)
    cov = np.atleast_2d(np.cov(z, rowvar=False))
    lam, v = np.linalg.eigh(cov)
    if lam[-1] <= 0 or lam[0] <= 1e-12*lam[-1]:
        raise ValueError("rank deficient or too ill-conditioned for nominal-d whitening")
    w = (v / np.sqrt(lam)) @ v.T
    return center, w


def scan(y, alpha=ALPHA):
    """Per-day max over segment starts; common Gaussian mixture statistic."""
    y = np.asarray(y, dtype=np.float64)
    if y.ndim != 3 or not np.isfinite(y).all():
        raise ValueError("scan expects finite (batch, time, dimension)")
    b, h, d = y.shape
    s2 = 2*math.log(h/alpha)/(h*d)
    p = np.concatenate((np.zeros((b,1,d)), np.cumsum(y,axis=1)), axis=1)
    # O(batch * H^2) memory; use modest batches, never allocate all paths.
    a, c = p[:,1:], p[:,:-1]
    q = (a*a).sum(-1)[:,:,None] + (c*c).sum(-1)[:,None,:] - 2*(a@c.transpose(0,2,1))
    if q.min() < -1e-7:
        raise ValueError("unstable prefix gram distances")
    q = np.maximum(q, 0.)
    length = np.arange(1,h+1)[:,None] - np.arange(h)[None,:]
    n = np.maximum(length,1)
    s = -d/2*np.log1p(n*s2) + s2*q/(2*(1+n*s2))
    s[:,length<=0] = -np.inf
    return s.max(axis=2)


def rank_threshold(maxima, alpha=ALPHA):
    """Strict rank boundary with nextafter GE implementation and marginal bound."""
    a = np.asarray(maxima, dtype=np.float64)
    if a.ndim != 1 or not np.isfinite(a).all() or not 0 < alpha < 1:
        raise ValueError("invalid maxima")
    n = len(a)
    k = math.floor(alpha*(n+1))
    if not 1 <= k <= n:
        raise ValueError("too few CAL paths")
    boundary = np.sort(a)[n-k]
    return float(np.nextafter(boundary, np.inf)), k/(n+1)


def hits(scores, threshold):
    """First alarm in days, or -1 if censored."""
    flag = np.asarray(scores) >= threshold
    return np.where(flag.any(1), flag.argmax(1)+1, -1)


def summarize_hits(first_hits, horizon=H, onset=1):
    """Report false/early alarms and restricted delay without conditioning on hits."""
    t = np.asarray(first_hits)
    early = (t > 0) & (t < onset)
    detected = t >= onset
    delay = np.where(detected,t-onset+1,horizon-onset+1)
    # For delayed onset the early alarms remain explicit, never treated as detections.
    return {"n":len(t), "alarm_fraction":float((t>0).mean()), "early_fraction":float(early.mean()),
            "power":float(detected.mean()), "rmst":float(delay.mean())}


def linear_retention(L, unit):
    """Exact Gaussian KL retention for a frozen full-row-rank linear map."""
    _, s, vh = np.linalg.svd(np.asarray(L)@root_matrix(), full_matrices=False)
    if s[-1] <= 1e-12*s[0]:
        raise ValueError("rank-deficient linear map")
    return ((np.asarray(unit) @ vh.T)**2).sum(1)


def local_mean_matrix(x_null, z_null):
    """Estimate D^T C^-1 D in raw Gaussian whitened coordinates; NOT latent Fisher in general."""
    v, lam = frame()
    u = (np.asarray(x_null, dtype=np.float64) @ v) / np.sqrt(lam)
    u -= u.mean(0)
    z = np.asarray(z_null, dtype=np.float64)
    z = z-z.mean(0)
    c = np.atleast_2d(z.T@z/(len(z)-1))
    d = z.T@u/(len(z)-1)
    return d.T@np.linalg.solve(c,d)


def mean_proxy(z0, z1, cov0):
    """Finite-shift mean sensitivity proxy (exact KL only for a linear Gaussian equal-covariance map)."""
    diff = np.asarray(z1).mean(0)-np.asarray(z0).mean(0)
    return float(.5*diff@np.linalg.solve(cov0,diff))


if __name__ == "__main__":
    v, lam = make_frame()
    np.savez(Path(__file__).with_name("population.npz"), V=v, lam=lam)
