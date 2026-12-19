"""Financial scores with frozen FIT location and predictable diagonal scaling."""
import numpy as np

from experiments.pca_ia_matched_transfer import PCA_ARMS as MASKS, pca_scores

HALFLIFE = 63
LAMBDA = 1.0 - 0.5 ** (1.0 / HALFLIFE)
SHRINK = 0.2
FLOOR = 0.01
CAP = 25.0
HUBER = 2.5
EIG_RTOL = 1e-12
NORMALIZATIONS = ("FIT", "EWMA", "HUBER")


def fit_geometry(fit):
    """(mean, basis, variance) from complete FIT rows, axes by decreasing variance; singular FIT fails."""
    fit = np.asarray(fit, dtype=float)
    if fit.ndim != 2 or fit.shape[1] < 2 or fit.shape[0] <= fit.shape[1] or not np.isfinite(fit).all():
        raise ValueError("FIT must be a finite (rows, channels >= 2) array with more rows than channels")
    variance, basis = np.linalg.eigh(np.cov(fit, rowvar=False))
    if not variance[0] > EIG_RTOL * variance[-1]:
        raise ValueError("FIT covariance is singular; no floor is applied to FIT geometry")
    return fit.mean(axis=0), basis[:, ::-1], variance[::-1]


def _geometry(basis, variance):
    basis, variance = np.asarray(basis, dtype=float), np.asarray(variance, dtype=float)
    if (basis.ndim != 2 or basis.shape[0] != basis.shape[1] or basis.shape[0] < 2
            or variance.shape != basis.shape[:1] or not np.isfinite(basis).all()
            or not np.isfinite(variance).all() or not variance.min() > EIG_RTOL * variance.max()
            or not np.allclose(basis.T @ basis, np.eye(len(basis)))):
        raise ValueError("FIT geometry needs an orthonormal (p, p) basis and positive finite (p,) variance")
    return basis, variance


def predictable_scale(z):
    """(y, u): y_t = z_t / sqrt(u_t) on FIT-whitened axes, with u_t a function of z_1..z_{t-1} only.

    u_1 = 1 is the FIT anchor. The EWMA state v is updated by min(z_t^2, CAP u_t); u_t shrinks v toward
    its cross-axis mean within the same path and is floored at FLOOR. No location is estimated.
    """
    z = np.asarray(z, dtype=float)
    if z.ndim != 3 or 0 in z.shape or not np.isfinite(z).all():
        raise ValueError("whitened scores must be a finite non-empty (base, time, axes) array")
    v = np.ones((z.shape[0], z.shape[2]))
    y, u = np.empty_like(z), np.empty_like(z)
    for t in range(z.shape[1]):
        u[:, t] = np.maximum((1.0 - SHRINK) * v + SHRINK * v.mean(axis=1, keepdims=True), FLOOR)
        y[:, t] = z[:, t] / np.sqrt(u[:, t])
        update = np.minimum(np.abs(z[:, t]), np.sqrt(CAP * u[:, t]))
        v = (1.0 - LAMBDA) * v + LAMBDA * update ** 2
    return y, u


def transport_scorer(basis, variance, normalizations=NORMALIZATIONS, *, adaptive_arms=MASKS):
    """Return static FIT, EWMA and clipped EWMA score arms for FIT-centred physical paths."""
    basis, variance = _geometry(basis, variance)
    wanted = tuple(normalizations)
    if not wanted or len(set(wanted)) != len(wanted) or not set(wanted) <= set(NORMALIZATIONS):
        raise ValueError(f"normalizations must be distinct members of {NORMALIZATIONS}")
    eye, one = np.eye(len(variance)), np.ones(len(variance))

    def score(paths):
        paths = np.asarray(paths, dtype=float)
        if paths.ndim != 3 or paths.shape[-1] != len(variance) or 0 in paths.shape or not np.isfinite(paths).all():
            raise ValueError("paths must be finite FIT-centred (base, time, channels) with the FIT channel count")
        out = pca_scores(paths, basis, variance) if "FIT" in wanted else {}
        if "EWMA" in wanted or "HUBER" in wanted:
            y, _ = predictable_scale((paths @ basis) / np.sqrt(variance))
            for name, x in (("EWMA", y), ("HUBER", np.clip(y, -HUBER, HUBER))):
                if name in wanted:
                    out.update({f"{name}_{mask}": w for mask, w in
                                pca_scores(x, eye, one, arms=adaptive_arms).items()})
        return out

    return score
