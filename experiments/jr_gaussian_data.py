import hashlib
import json
import struct
from typing import NamedTuple

import numpy as np

from experiments import jepa_gaussian_data as historical
from experiments import pca_info_online as pio
from jepadrift.jepa import gaussian_adapter as adapter


TAG = "jepa-gaussian-repair/1"
NAMESPACE = 0x4A523031
QUAL_ROOT = 2026121001
QUAL_FIT = 900
QUAL_DAYS = {"QUAL_TRAIN": 128, "QUAL_VALID": 64, "QUAL_CHECK": 64}
QUAL_SCAN = {"QUAL_SCAN_NULL": 24, "QUAL_SCAN_SHIFT": 4}
PROFILE = {"path": (250, 8, 0), "train": (128, 1, 8), "extract": (64, 1, 9)}
ROLES = (*QUAL_DAYS, *QUAL_SCAN, "QUAL_PROFILE")
PURPOSES = ("rows", "shift", "mask_train", "mask_eval", "mask_bank", "batches", "init", "random_axes", "shuffle",
            "probe_bootstrap", "health_bootstrap", "alt_bootstrap")
LAMBDA_F = adapter.LAMBDA_F
RTOL = 1e-10
FLOOR = 1e-12


class RoleRefused(ValueError):
    code = "AUTHORITY_REFUSED"


class NumericUnsafe(ValueError):
    code = "NUMERIC_READOUT_UNSAFE"


class QualGrant(NamedTuple):
    """Validated fixture dimensions supplied by the authority layer."""

    stage: str
    root: int
    role: str
    rows: int
    tau: int = 1
    profile_part: str | None = None


def _uint32(value, name):
    if type(value) is not int or not 0 <= value < 2 ** 32:
        raise ValueError(f"{name} must be an exact uint32 integer, got {value!r}")
    return value


def seed_words(key):
    """Encode a canonical QUAL address as independent SeedSequence entropy words."""
    if type(key) is not list or len(key) != 9:
        raise ValueError("a seed address must be a nine-element list")
    tag, root, stage, role, fit, network, family, ordinal, purpose = key
    if type(tag) is not str or tag != TAG or _uint32(root, "root") != QUAL_ROOT or _uint32(fit, "fit") != QUAL_FIT:
        raise ValueError("unregistered QUAL seed address")
    _uint32(network, "network")
    _uint32(ordinal, "ordinal")
    if any(type(label) is not str for label in (stage, role, purpose, family)):
        raise ValueError("seed labels must be exact strings")
    stages = ("QUAL:L0_T1", "QUAL:G1", "QUAL:G2") if purpose == "init" else ("QUAL",)
    if stage not in stages or role not in ROLES or purpose not in PURPOSES or family not in ("NONE", *historical.FAMILIES):
        raise ValueError("invalid stage, role, purpose or family")
    payload = json.dumps(key, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return [NAMESPACE, root, *struct.unpack("<8I", hashlib.sha256(payload).digest())]


def _rng(words):
    if (type(words) is not list or len(words) != 10 or words[:2] != [NAMESPACE, QUAL_ROOT]
            or any(type(word) is not int or not 0 <= word < 2 ** 32 for word in words)):
        raise ValueError("expected ten uint32 QUAL seed words")
    return np.random.default_rng(np.random.SeedSequence(words))


def _scope(grant, fit, family, ordinal):
    if (type(grant) is not QualGrant or grant.stage != "QUAL" or type(grant.root) is not int
            or grant.root != QUAL_ROOT or type(grant.role) is not str or grant.role not in ROLES
            or _uint32(fit, "fit") != QUAL_FIT):
        raise RoleRefused("draw requires a registered QUAL fixture scope")
    role = grant.role
    if role == "QUAL_PROFILE":
        if type(grant.profile_part) is not str or grant.profile_part not in PROFILE:
            raise RoleRefused("QUAL_PROFILE requires a signed profile part")
        limit, ordinals, offset = PROFILE[grant.profile_part]
        n = 239
    else:
        if grant.profile_part is not None:
            raise RoleRefused("profile parts belong to QUAL_PROFILE only")
        n, offset = 32, 0
        limit, ordinals = (QUAL_DAYS[role], 5) if role in QUAL_DAYS else (32, QUAL_SCAN[role])
    if not 1 <= _uint32(grant.tau, "tau") <= _uint32(grant.rows, "rows") <= limit:
        raise ValueError(f"expected 1 <= tau <= rows <= {limit}")
    if _uint32(ordinal, "ordinal") >= ordinals:
        raise ValueError(f"expected ordinal below {ordinals}")
    shifted = role == "QUAL_SCAN_SHIFT"
    if (shifted and (type(family) is not str or family not in historical.FAMILIES)) or (not shifted and family is not None):
        raise ValueError("only QUAL_SCAN_SHIFT takes a declared shift family")
    return n, ordinal + offset


def draw(role_grant, fit, family, ordinal, *, seed_trace=None):
    """Generate authorized Gaussian fixture rows and an optional return-space shift."""
    n, address_ordinal = _scope(role_grant, fit, family, ordinal)
    role, rows = role_grant.role, role_grant.rows
    family_id = "NONE" if family is None else family

    def generator(index, purpose):
        key = [TAG, QUAL_ROOT, role_grant.stage, role, fit, 0, family_id, index, purpose]
        words = seed_words(key)
        if seed_trace is not None:
            seed_trace.append(key)
        return _rng(words)

    rng = generator(address_ordinal, "rows")
    if role in QUAL_DAYS and ordinal == 4:
        return rng.standard_normal((rows, n)), None
    frame, spectrum = historical.population(n)
    gaussians = rng.standard_normal((rows, n))
    if role in QUAL_DAYS and ordinal in (1, 2, 3):
        market = generator(1, "rows").standard_normal((rows, 1))
        if ordinal == 1:
            return market_rows((frame, spectrum), market, np.zeros_like(gaussians)), None
        if ordinal == 3:
            return market_rows((frame, spectrum), market, gaussians), None
        gaussians[:, :1] = market
    x = (gaussians * np.sqrt(spectrum)) @ frame.T
    if family is None:
        return x, None
    support = pio.DRIFT_FAMILIES[family][1]
    shift_rng = generator(address_ordinal, "shift")
    samples = (shift_rng.standard_normal((1, len(historical.ELIGIBLE))) if support is None else
               shift_rng.choice((-1., 1.), size=(1, len(support))))
    delta = pio.population_drift(frame, spectrum, historical.APPLICATION, list(historical.ELIGIBLE), family,
                                 historical.I_STAR, samples)["delta"][0]
    return historical.inject(x, delta, role_grant.tau), delta


def mask_bank(n, words):
    """Build eight balanced, fixed-cardinality masks for a fixture fit."""
    if type(n) is not int or n not in historical.SIZES:
        raise ValueError(f"N must be one of {historical.SIZES}")
    order = _rng(words).permutation(n)
    indices = ((np.arange(8) * n // 8)[:, None] + np.arange(2 * n // 5)) % n
    masks = np.zeros((8, n), dtype=bool)
    np.put_along_axis(masks, order[indices], True, axis=1)
    masks.flags.writeable = False
    return masks


def assign_bank(days, words):
    """Assign permuted day indices to the mask bank independently of the rows."""
    if _uint32(days, "days") == 0:
        raise ValueError("days must be positive")
    slots = np.empty(days, dtype=np.int64)
    slots[_rng(words).permutation(days)] = np.arange(days) % 8
    return slots


def day_masks(n, groups, words):
    """Draw one historical masking ratio per supplied group of days."""
    if not isinstance(groups, (list, tuple)) or not groups or any(type(size) is not int or size < 1 for size in groups):
        raise ValueError("groups must be a nonempty sequence of positive integers")
    rng = _rng(words)
    masks = np.vstack([adapter.draw_masks(n, size, rng).numpy() for size in groups])
    masks.flags.writeable = False
    return masks


def _mask(mask, shape, *, both=True):
    mask = np.asarray(mask)
    if mask.dtype != bool or mask.shape not in (shape, shape[-1:]):
        raise ValueError(f"need boolean masks of shape {shape} or {shape[-1:]}")
    counts = mask.sum(axis=-1)
    if np.any(counts == 0) or (both and np.any(counts == shape[-1])):
        raise ValueError("empty visible or masked subset")
    return np.broadcast_to(mask, shape)


def _residual(u, b, visible):
    factor = (np.where(visible, u, 0.) * b).sum(-1) / (np.where(visible, b ** 2, 0.).sum(-1) + LAMBDA_F)
    return u - factor[..., None] * b, factor


def neutralize(x, s, b, visible):
    """Return residuals and the factor estimated exclusively from visible observations."""
    u = adapter.standardize(x, s, b)
    with np.errstate(over="raise", invalid="raise"):
        return _residual(u, b, _mask(visible, u.shape, both=False))


def _finite(values, name, ndim):
    raw = np.asarray(values)
    if raw.ndim != ndim or raw.dtype.kind not in "fiu" or 0 in raw.shape:
        raise ValueError(f"{name} must be a nonempty real {ndim}-D array")
    values = raw.astype(np.float64, copy=False)
    if not np.isfinite(values).all():
        raise ValueError(f"{name} must contain finite values")
    return values


def market_rows(frame, g0, z):
    """Keep the shared market innovation and replace residuals by independent marginals."""
    vec, spectrum = _finite(frame[0], "frame", 2), _finite(frame[1], "spectrum", 1)
    g0, z = _finite(g0, "market draws", 2), _finite(z, "residual draws", 2)
    n = len(spectrum)
    if vec.shape != (n, n) or z.shape[1] != n or g0.shape != (len(z), 1) or np.any(spectrum <= 0):
        raise ValueError("incompatible market-control inputs")
    with np.errstate(over="raise", invalid="raise"):
        residual_sd = np.sqrt((vec[:, 1:] ** 2) @ spectrum[1:])
        return np.sqrt(spectrum[0]) * g0 * vec[:, 0] + z * residual_sd


def _symmetric(matrix, name):
    a = _finite(matrix, name, 2)
    if a.shape[0] != a.shape[1] or np.max(np.abs(a - a.T)) > RTOL * np.max(np.abs(a)):
        raise NumericUnsafe(f"{name} must be square and symmetric")
    return a / 2 + a.T / 2


def _cholesky(a, name):
    try:
        return np.linalg.cholesky(a)
    except np.linalg.LinAlgError as exc:
        raise NumericUnsafe(f"{name} is not positive definite") from exc


def _solve_spd(a, rhs, name):
    chol = _cholesky(a, name)
    solved = np.linalg.solve(chol.T, np.linalg.solve(chol, rhs))
    error = np.linalg.norm(a @ solved - rhs)
    scale = np.linalg.norm(a) * np.linalg.norm(solved) + np.linalg.norm(rhs)
    if not np.isfinite(error) or not np.isfinite(scale) or error > RTOL * scale:
        raise NumericUnsafe(f"{name} solve failed its residual check")
    return solved


def _maps(b, visible, n):
    b = np.zeros(n) if b is None else _finite(b, "loading", 1)
    if b.shape != (n,) or not (np.all(b == 0) or np.isclose(np.linalg.norm(b), 1., rtol=RTOL, atol=0)):
        raise ValueError("need a unit loading or the zero loading for the strict control")
    a = np.zeros(n)
    a[visible] = b[visible] / (b[visible] @ b[visible] + LAMBDA_F)
    lift = np.eye(n) - np.outer(b, a)
    return lift[visible], lift[~visible]


def conditional_blocks(sigma, b, visible, scale):
    """Return the Gaussian conditional gain, Schur covariance and explained covariance."""
    sigma, scale = _symmetric(sigma, "Sigma"), _finite(scale, "scale", 1)
    n = len(scale)
    if sigma.shape != (n, n) or np.any(scale <= 0):
        raise ValueError("need one positive scale per covariance coordinate")
    vis = _mask(visible, (n,))
    lv, lm = _maps(b, vis, n)
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        cov = _symmetric(sigma / scale[:, None] / scale[None, :], "Sigma_U")
        _cholesky(cov, "Sigma_U")
        vv, mv = cov[np.ix_(vis, vis)], cov[np.ix_(~vis, vis)]
        projection = _solve_spd(vv, mv.T, "Sigma_U_VV").T
        gain = projection + lm[:, vis]
        schur = _symmetric(cov[np.ix_(~vis, ~vis)] - projection @ mv.T, "Schur complement")
        _cholesky(schur, "Schur complement")
        explained = _symmetric(gain @ vv @ gain.T, "explained covariance")
    return {"K": gain, "S": schur, "E": explained, "L_V": lv, "L_M": lm}


def rank_bound(blocks, d_m, ranks=(2, 4, 8, 16)):
    """Return the per-coordinate population MSE bound at each linear rank."""
    scales = _finite(d_m, "masked scales", 1)
    s = _symmetric(blocks["S"], "Schur complement")
    e = _symmetric(blocks["E"], "explained covariance")
    n = len(scales)
    if s.shape != (n, n) or e.shape != s.shape or np.any(scales <= 0):
        raise ValueError("covariance and mask scales do not align")
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        irreducible = np.trace(s / scales[:, None] / scales[None, :])
        values = np.linalg.eigvalsh(e / scales[:, None] / scales[None, :])[::-1]
        if irreducible <= 0 or values[-1] < -RTOL * max(values[0], irreducible):
            raise NumericUnsafe("invalid conditional variance spectrum")
        values = np.maximum(values, 0.)
        return {k: float((irreducible + values[_uint32(k, "rank"):].sum()) / n) for k in ranks}


def _ridge(eta):
    if type(eta) not in (int, float) or not np.isfinite(eta) or eta < 0:
        raise ValueError("ridge must be finite and nonnegative")
    return float(eta)


def witness_maps(cov, b, visible, eta):
    """Fit exact-input ridge maps on the full covariance of standardized training rows."""
    cov, eta = _symmetric(cov, "TRAIN covariance"), _ridge(eta)
    n = len(cov)
    vis = _mask(visible, (n,))
    lv, lm = _maps(b, vis, n)
    v_cov = lv @ cov
    c_v = _symmetric(v_cov @ lv.T, "C_V")
    c_mv = lm @ v_cov.T
    penalized = c_v + eta * np.trace(c_v) / len(c_v) * np.eye(len(c_v))
    gain = _solve_spd(penalized, c_mv.T, "regularized visible covariance").T
    return {"visible": vis, "L_V": lv, "L_M": lm, "C_V": c_v, "C_MV": c_mv, "gain": gain}


def witness_mean(maps, mu, u):
    """Return the estimated masked mean, masked target and visible residual input."""
    vis, lv, lm = maps["visible"], maps["L_V"], maps["L_M"]
    u_v = u[..., vis]
    rv = u_v @ lv[:, vis].T
    pred = lm @ mu + (rv - lv @ mu) @ maps["gain"].T
    target = u[..., ~vis] + u_v @ lm[:, vis].T
    return pred, target, rv


def _anchor(residual, masks):
    counts = masks.sum(0)
    if np.any(counts < 2):
        raise ValueError("NOT_EVALUABLE: fewer than two TRAIN targets for an asset")
    columns = [residual[masks[:, i], i] for i in range(residual.shape[1])]
    mu = np.array([column.mean() for column in columns])
    sd = np.array([column.std(ddof=1) for column in columns])
    if not np.isfinite(sd).all() or not np.isfinite(mu).all() or not np.any(sd > 0):
        raise NumericUnsafe("TRAIN target scales are nonfinite or all zero")
    scales = np.maximum(sd, max(1e-6, .05 * np.median(sd[sd > 0])))
    return {"mu": mu, "D": scales, "count": counts, "floored": np.flatnonzero(scales > sd)}


def _probe(z, y):
    d = z.shape[1]
    if len(y) < 32:
        return float(y.mean()), np.zeros(d), "NOT_EVALUABLE"
    zbar, ybar = z.mean(0), y.mean()
    centered = z - zbar
    cov = centered.T @ centered / (len(y) - 1)
    trace = np.trace(cov)
    if trace <= FLOOR:
        return float(ybar), np.zeros(d), "DEGENERATE_PROBE"
    rhs = centered.T @ (y - ybar) / (len(y) - 1)
    slope = _solve_spd(cov + .001 * trace / d * np.eye(d), rhs, "probe covariance")
    return float(ybar - zbar @ slope), slope, "OK"


def fit_witness(train, masks, prep, *, ridge, d):
    """Fit TRAIN-only exact-input and shared-bottleneck witnesses with a common anchor."""
    s, b = prep
    u = adapter.standardize(train, s, b)
    if len(u) < 2 or type(d) is not int or not 1 <= d < u.shape[1]:
        raise ValueError("need at least two TRAIN rows and 1 <= d < N")
    eta = _ridge(ridge)
    masks = _mask(masks, u.shape)
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        residual, _ = _residual(u, b, ~masks)
        anchor = _anchor(residual, masks)
        zero = np.where(masks, 0., residual)
        _, values, axes = np.linalg.svd(zero - zero.mean(0), full_matrices=False)
        if len(values) < d or values[d - 1] <= FLOOR * values[0]:
            raise NumericUnsafe("TRAIN visible residual rank is below witness dimension")
        lead = axes[:d]
        sign = np.where(lead[np.arange(d), np.abs(lead).argmax(1)] < 0, -1., 1.)
        basis = (lead * sign[:, None]).T
        latent = zero @ basis
        targets = (residual - anchor["mu"]) / anchor["D"]
        probes = [_probe(latent[masked], target[masked]) for masked, target in zip(masks.T, targets.T, strict=True)]
        mu = u.mean(0)
        centered = u - mu
        cov = centered.T @ centered / (len(u) - 1)
    intercept, slope, status = zip(*probes, strict=True)
    return {"s": s.copy(), "b": b.copy(), "eta": eta, "mu_u": mu, "cov_u": cov, "anchor": anchor,
            "axes": basis, "intercept": np.asarray(intercept), "slope": np.asarray(slope), "probe_status": status}


def witness_predict(witness, x, masks):
    """Predict masked targets in anchored units using only visible input and TRAIN fits."""
    b, anchor = witness["b"], witness["anchor"]
    u = adapter.standardize(x, witness["s"], b)
    masks = _mask(masks, u.shape)
    out = {name: np.zeros_like(u) for name in ("exact", "shared", "target")}
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        for day, (row, masked) in enumerate(zip(u, masks, strict=True)):
            vis = ~masked
            maps = witness_maps(witness["cov_u"], b, vis, witness["eta"])
            pred, target, rv = witness_mean(maps, witness["mu_u"], row)
            mu, scale = anchor["mu"][masked], anchor["D"][masked]
            out["exact"][day, masked] = (pred - mu) / scale
            out["target"][day, masked] = (target - mu) / scale
            z = rv @ witness["axes"][vis]
            out["shared"][day, masked] = witness["intercept"][masked] + witness["slope"][masked] @ z
    return out


def daily_risk(pred, target, masks):
    """Reduce masked squared prediction losses to one value per day."""
    pred, target = _finite(pred, "prediction", 2), _finite(target, "target", 2)
    if pred.shape != target.shape:
        raise ValueError("prediction and target shapes must match")
    masks = _mask(masks, pred.shape, both=False)
    with np.errstate(over="raise", invalid="raise"):
        errors = np.subtract(pred, target, out=np.zeros_like(pred), where=masks)
        return (errors ** 2).sum(1) / masks.sum(1)
