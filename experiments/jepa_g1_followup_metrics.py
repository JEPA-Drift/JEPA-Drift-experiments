import numpy as np


def transforms(prep, mask, penalty=.001):
    """Return the raw-to-residual maps on visible and masked coordinates."""
    scale, loading = prep
    keep = ~mask
    visible_loading = loading * keep
    residual = (np.eye(len(scale)) - np.outer(loading, visible_loading)
                / (loading @ visible_loading + penalty)) / scale
    return keep[:, None] * residual, mask[:, None] * residual


def row_space(linear, root):
    """Return the eight-dimensional row space in Gaussian coordinates."""
    _, singular, right = np.linalg.svd(linear @ root, full_matrices=False)
    if not np.isfinite(singular).all() or np.sum(singular > 1e-12 * singular[0]) != linear.shape[0]:
        raise ValueError("information map is rank-deficient")
    return right


def whitener(rows):
    """Fit one invertible symmetric whitener from centered training rows."""
    eig, vectors = np.linalg.eigh(np.cov(rows, rowvar=False))
    if not np.isfinite(eig).all() or eig[0] <= 0.:
        raise ValueError("TRAIN whitening covariance is not positive definite")
    return (vectors / np.sqrt(eig)) @ vectors.T


def population_risks(visible, target, covariance, H, bias, id_means, scales):
    """Decompose normalized prediction risks for each of the fixed masks."""
    zz = visible @ covariance @ visible.transpose(0, 2, 1)
    yy = target @ covariance @ target.transpose(0, 2, 1)
    yz = target @ covariance @ visible.transpose(0, 2, 1)
    within = np.linalg.solve(zz, yz.transpose(0, 2, 1)).transpose(0, 2, 1)
    shared = np.linalg.solve(zz.mean(0), yz.mean(0).T).T

    def trace(block):
        return float(np.mean(np.diag(block) / scales**2))

    rows = []
    for z, y, cross, optimum, c, baseline, U, T in zip(zz, yy, yz, within, bias, id_means, visible, target, strict=True):
        residual_cov = y - optimum @ cross.T
        irreducible = trace(residual_cov)
        restriction = trace((shared - optimum) @ z @ (shared - optimum).T)
        error = H @ U - T
        actual = trace(error @ covariance @ error.T + np.outer(c, c))
        shared_risk = irreducible + restriction
        gap = trace((H - shared) @ z @ (H - shared).T + np.outer(c, c))
        id_risk = trace(y + np.outer(baseline, baseline))
        rows.append(dict(irreducible=irreducible, shared_restriction=restriction, optimization_gap=gap,
                         actual=actual, shared_optimal=shared_risk, identity=id_risk, target_energy=trace(y)))
    return rows


def ols(blocks, cutoff):
    """Fit a common slope and distinct intercepts on supplied calibration blocks."""
    means = [(x.mean(0), y.mean(0)) for x, y in blocks]
    x = np.concatenate([z - mx for (z, _), (mx, _) in zip(blocks, means, strict=True)])
    y = np.concatenate([t - my for (_, t), (_, my) in zip(blocks, means, strict=True)])
    scale = np.sqrt(np.mean(x**2, axis=0))
    if not np.isfinite(scale).all() or np.any(scale <= 0):
        raise ValueError("invalid input scale in calibration")
    beta, _, rank, singular = np.linalg.lstsq(x / scale, y, rcond=cutoff)
    H = (beta / scale[:, None]).T
    intercepts = np.stack([my - H @ mx for mx, my in means])
    if not np.isfinite(H).all() or not np.isfinite(intercepts).all():
        raise ValueError("nonfinite calibrated readout")
    return {"H": H.tolist(), "intercepts": intercepts.tolist(), "rank": int(rank),
            "scale": scale.tolist(), "singular": singular.tolist()}
