"""IA-1 F15-R kernel: distinct-volatility bivariate GARCH shape stress, post-generation nuisances and causal streams."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq

from experiments.pca_ia_extension_f9 import angular_cross_product
from experiments.pca_ia_matched_transfer import LENGTH, ONSET

NAMESPACE = 202612201501
ROLES = ("FIT", "DEV", "NORM", "CAL", "HOLD", "ALT")
GARCH_ALPHA, GARCH_BETA, GARCH_OMEGA = .05, .93, .02
INITIAL_VARIANCE, BURN, FIT_LENGTH = 1., 1000, 600
INIT_DAYS = 64
FIRST_SCORED = INIT_DAYS + 1
RHO0S = (0., .4)
J_TARGETS = {"WEAK": .0471553397356, "STRONG": .2231435513142}
SIDES = (1, -1)
RHO_BOUND, KL_TOL = .999, 1e-10
SCALE_FACTOR, OFFSET_SIZE = 2., .12
NUISANCES = ("CLEAN", "SCALE_AXIS_X2", "OFFSET_PLUS_0_12", "OFFSET_MINUS_0_12")
OFFSETS = {"OFFSET_PLUS_0_12": OFFSET_SIZE, "OFFSET_MINUS_0_12": -OFFSET_SIZE}
DEPLOYABLE_ARMS = ("ANGULAR_FIT", "SIGN_FIT", "ANGULAR_EWMA", "KENDALL64")
ORACLE = "ORACLE_STATE"
PRIVILEGED_ACCESS = "LATENT_GARCH_VARIANCE_AND_ZERO_GENERATOR_CENTER"
EWMA_DECAY, EWMA_FLOOR_QUANTILE = .95, .01
KENDALL_WINDOW = 64


@dataclass(frozen=True)
class ShapePaths:
    """Read-only latent observations, their past-only conditional variances and the daily innovation correlation."""

    latent: np.ndarray
    variance: np.ndarray
    rho: np.ndarray


@dataclass(frozen=True)
class FitReference:
    """Frozen FIT center, FIT scale, EWMA floor and per-arm FIT stream moments."""

    center: np.ndarray
    scale: np.ndarray
    ewma_floor: np.ndarray
    moments: dict


def _frozen(values):
    frozen = np.array(values, dtype=float)
    frozen.setflags(write=False)
    return frozen


def _rho(value):
    value = float(value)
    if not -1 < value < 1:
        raise ValueError("a correlation must lie strictly inside (-1, 1)")
    return value


def _observations(values):
    values = np.asarray(values, dtype=float)
    if values.ndim != 3 or values.shape[-1] != 2 or 0 in values.shape or not np.isfinite(values).all():
        raise ValueError("observations must be a finite non-empty (base, time, 2) array")
    return values


def correlation(rho):
    """Unit-diagonal bivariate correlation matrix R_rho."""
    rho = _rho(rho)
    return np.array([[1., rho], [rho, 1.]])


def gaussian_kl(rho1, rho0):
    """Closed-form KL(N(0, R_rho1) || N(0, R_rho0)) in nats per observation."""
    rho1, rho0 = _rho(rho1), _rho(rho0)
    return (1 - rho0 * rho1) / (1 - rho0 ** 2) - 1 + .5 * np.log((1 - rho0 ** 2) / (1 - rho1 ** 2))


def _matrix_kl(rho1, rho0):
    r1, r0 = correlation(rho1), correlation(rho0)
    return .5 * (np.trace(np.linalg.solve(r0, r1)) - 2 + np.linalg.slogdet(r0)[1] - np.linalg.slogdet(r1)[1])


def target_rho(rho0, j, side):
    """Positive-definite rho1 on one side of rho0 with Gaussian conditional KL equal to j, bracketed and validated."""
    rho0, j = _rho(rho0), float(j)
    if not abs(rho0) < RHO_BOUND or not j > 0 or side not in SIDES:
        raise ValueError("need |rho0| < RHO_BOUND, a positive KL target and a side in SIDES")

    def gap(rho):
        return gaussian_kl(rho, rho0) - j

    outer = side * RHO_BOUND
    if not gap(rho0) < 0 < gap(outer):
        raise ValueError(f"KL target {j} is not bracketed between rho0={rho0} and {outer}")
    root = brentq(gap, *sorted((rho0, outer)), xtol=1e-15, rtol=4 * np.finfo(float).eps, maxiter=200)
    target = correlation(root)
    np.linalg.cholesky(target)
    if (not side * (root - rho0) > 0 or not abs(root) < RHO_BOUND or not np.linalg.eigvalsh(target).min() > 0
            or abs(gap(root)) > KL_TOL or abs(_matrix_kl(root, rho0) - j) > KL_TOL):
        raise ValueError(f"rho1={root} fails the SPD or KL validation for rho0={rho0}, J={j}")
    return float(root)


def target_grid():
    """Validated rho1 for every reference rho0, named KL target and side."""
    return {(rho0, name, side): target_rho(rho0, j, side)
            for rho0 in RHO0S for name, j in J_TARGETS.items() for side in SIDES}


def innovations(role, replicates, length=LENGTH, *, namespace=NAMESPACE):
    """Independent standard normals (replicate, BURN + length, 2) keyed by namespace, role and replicate only."""
    replicates = tuple(int(r) for r in replicates)
    if role not in ROLES or not replicates or min(replicates) < 0 or len(set(replicates)) != len(replicates):
        raise ValueError(f"need a role in {ROLES} and distinct non-negative replicate indices")
    if not int(length) >= 1:
        raise ValueError("length must be a positive day count")
    return np.stack([np.random.default_rng(np.random.SeedSequence(namespace, spawn_key=(ROLES.index(role), r)))
                     .standard_normal((BURN + int(length), 2)) for r in replicates])


def simulate(normals, rho0, rho1=None):
    """Distinct per-axis Gaussian GARCH paths from given normals, correlation rho0 changed to rho1 on day ONSET."""
    z = np.asarray(normals, dtype=float)
    if z.ndim != 3 or z.shape[0] < 1 or z.shape[1] <= BURN or z.shape[2] != 2 or not np.isfinite(z).all():
        raise ValueError("normals must be a finite (replicate, BURN + days, 2) array with at least one day")
    rho = np.full(z.shape[1], _rho(rho0))
    if rho1 is not None:
        rho[BURN + ONSET - 1:] = _rho(rho1)
    eps = np.stack((z[..., 0], rho * z[..., 0] + np.sqrt(1 - rho ** 2) * z[..., 1]), axis=-1)
    h = np.full((z.shape[0], 2), INITIAL_VARIANCE)
    latent, variance = np.empty_like(z), np.empty_like(z)
    for t in range(z.shape[1]):
        variance[:, t] = h
        latent[:, t] = np.sqrt(h) * eps[:, t]
        h = GARCH_OMEGA + GARCH_ALPHA * latent[:, t] ** 2 + GARCH_BETA * h
    return ShapePaths(_frozen(latent[:, BURN:]), _frozen(variance[:, BURN:]), _frozen(rho[BURN:]))


def matched_paths(normals, rho0, rho1):
    """Null and alternative paths sharing the same normals, each with its own causal recurrence."""
    return simulate(normals, rho0), simulate(normals, rho0, rho1)


def deliver(paths, nuisance, reference):
    """Delivered observations: a copy of the latent paths after the declared nuisance map, without feedback."""
    if not isinstance(paths, ShapePaths) or nuisance not in NUISANCES:
        raise ValueError(f"need ShapePaths and a nuisance in {NUISANCES}")
    delivered = np.array(paths.latent, dtype=float)
    if nuisance == "SCALE_AXIS_X2":
        delivered[:, ONSET - 1:, 1] *= SCALE_FACTOR
    elif nuisance in OFFSETS:
        delivered[:, :, 1] += OFFSETS[nuisance] * reference.scale[1]
    return delivered


def sign_product(pair):
    """Sign product sign(u0) * sign(u1); a zero coordinate gives zero."""
    return np.sign(pair[..., 0]) * np.sign(pair[..., 1])


def ewma_states(pair):
    """Past-only marginal EWMA variance states v_t from u_1..u_{t-1}, with v_1 = 1 and decay EWMA_DECAY."""
    pair = _observations(pair)
    v, states = np.ones((pair.shape[0], 2)), np.empty_like(pair)
    for t in range(pair.shape[1]):
        states[:, t] = v
        v = EWMA_DECAY * v + (1 - EWMA_DECAY) * pair[:, t] ** 2
    return states


def ewma_scaled(pair, floor):
    """Pair divided per axis by the square root of its floored past-only EWMA state."""
    return pair / np.sqrt(np.maximum(ewma_states(pair), floor))


def rolling_kendall_tau_a(pair, window=KENDALL_WINDOW):
    """Causal Kendall tau-a over the last window days, tied pairs counted zero; days before a full window are NaN."""
    pair = _observations(pair)
    if not isinstance(window, int) or window < 2:
        raise ValueError("the Kendall window must be an integer of at least two days")
    n_base, n_days = pair.shape[:2]
    ends = np.arange(window - 1, n_days)
    total = np.zeros((n_base, n_days), dtype=np.int64)
    for lag in range(1, window):
        concordance = np.zeros((n_base, n_days + 1), dtype=np.int64)
        concordance[:, lag + 1:] = (np.sign(pair[:, lag:, 0] - pair[:, :-lag, 0])
                                    * np.sign(pair[:, lag:, 1] - pair[:, :-lag, 1]))
        cumulative = np.cumsum(concordance, axis=1)
        total[:, ends] += cumulative[:, ends + 1] - cumulative[:, ends - window + 1 + lag]
    tau = np.full((n_base, n_days), np.nan)
    tau[:, ends] = total[:, ends] / (window * (window - 1) / 2)
    return tau


def _raw_streams(pair, floor):
    return {"ANGULAR_FIT": angular_cross_product(pair), "SIGN_FIT": sign_product(pair),
            "ANGULAR_EWMA": angular_cross_product(ewma_scaled(pair, floor)),
            "KENDALL64": rolling_kendall_tau_a(pair)}


def _clocked(raw, moments):
    stream = (raw - moments[0]) / moments[1]
    stream[:, :INIT_DAYS] = np.nan
    return stream


def fit_reference(fit):
    """Frozen FIT reference from one clean null FIT path; stream moments use FIT days FIRST_SCORED onward."""
    if not isinstance(fit, ShapePaths) or fit.latent.shape[0] != 1 or fit.latent.shape[1] <= INIT_DAYS + 1:
        raise ValueError("FIT must be one ShapePaths path longer than the support days")
    rows = fit.latent[0]
    center, scale = rows.mean(axis=0), rows.std(axis=0)
    if not (scale > 0).all():
        raise ValueError("FIT has a degenerate axis")
    pair = ((rows - center) / scale)[None]
    floor = np.quantile(ewma_states(pair)[0, INIT_DAYS:], EWMA_FLOOR_QUANTILE, axis=0)
    if not (floor > 0).all():
        raise ValueError("the FIT EWMA floor must be positive")
    raw = _raw_streams(pair, floor)
    raw[ORACLE] = angular_cross_product(fit.latent / np.sqrt(fit.variance))
    moments = {}
    for arm, stream in raw.items():
        kept = stream[0, INIT_DAYS:]
        if not np.isfinite(kept).all() or not kept.std() > 0:
            raise ValueError(f"{arm}: the FIT stream has no finite non-degenerate standardization")
        moments[arm] = float(kept.mean()), float(kept.std())
    return FitReference(_frozen(center), _frozen(scale), _frozen(floor), moments)


def deployable_streams(delivered, reference):
    """FIT-standardized deployable streams on the day clock; support days 1..INIT_DAYS are NaN."""
    pair = (_observations(delivered) - reference.center) / reference.scale
    raw = _raw_streams(pair, reference.ewma_floor)
    return {arm: _clocked(raw[arm], reference.moments[arm]) for arm in DEPLOYABLE_ARMS}


def oracle_state_stream(delivered, paths, reference):
    """Privileged ORACLE_STATE diagnostic: delivered observations over the latent past-only generator volatility."""
    delivered = _observations(delivered)
    if not isinstance(paths, ShapePaths) or paths.variance.shape != delivered.shape:
        raise ValueError("ORACLE_STATE needs the ShapePaths that generated the delivered observations")
    return _clocked(angular_cross_product(delivered / np.sqrt(paths.variance)), reference.moments[ORACLE])


def contract():
    """Public IA-1 kernel contract for the later runner's aggregate export."""
    return dict(namespace=NAMESPACE, rng_key="SEEDSEQUENCE(NAMESPACE,SPAWN_KEY=(ROLE_INDEX,REPLICATE))",
                roles="+".join(ROLES), generator="BIVARIATE_GAUSSIAN_DISTINCT_PER_AXIS_GARCH_11",
                garch_alpha=GARCH_ALPHA, garch_beta=GARCH_BETA, garch_omega=GARCH_OMEGA,
                initial_variance=INITIAL_VARIANCE, burn_days=BURN,
                update_order="X_T=SQRT(H_T)*EPS_T_THEN_H_T+1=OMEGA+ALPHA*X_T^2+BETA*H_T_PER_AXIS",
                innovation_coupling="EPS_1=Z_1;EPS_2=RHO_T*Z_1+SQRT(1-RHO_T^2)*Z_2",
                alternative="OWN_CAUSAL_RECURRENCE_ON_THE_SAME_NORMALS", length=LENGTH, onset=ONSET,
                fit_length=FIT_LENGTH, rho0s="+".join(map(str, RHO0S)),
                j_targets="+".join(f"{name}={j}" for name, j in J_TARGETS.items()),
                target_kl="KL(N(0,R_RHO1)||N(0,R_RHO0))_BRENTQ_EACH_SIDE_SPD_CHECKED", rho_bound=RHO_BOUND,
                kl_tolerance=KL_TOL, nuisances="+".join(NUISANCES), nuisance_axis=2, scale_factor=SCALE_FACTOR,
                scale_start_day=ONSET, offset_size=OFFSET_SIZE, offset_unit="FIT_SD_OF_AXIS_2", offset_start_day=1,
                nuisance_order="AFTER_GENERATION_NO_FEEDBACK_SAME_MAP_ON_NULL_AND_TARGET",
                fit_reference="FIT_MEAN_AND_SD_PER_AXIS", stream_moments=f"FIT_DAYS_{FIRST_SCORED}_ON",
                deployable_arms="+".join(DEPLOYABLE_ARMS), ewma_decay=EWMA_DECAY, ewma_initial_state=1.,
                ewma_floor=f"FIT_EWMA_STATE_QUANTILE_{EWMA_FLOOR_QUANTILE}", kendall_window=KENDALL_WINDOW,
                kendall="ROLLING_TAU_A_TIED_PAIRS_ZERO_FIXED_DENOMINATOR", privileged_arm=ORACLE,
                privileged_access=PRIVILEGED_ACCESS, privileged_selection="EXCLUDED_FROM_DEPLOYABLE_SELECTION",
                support_days=f"1..{INIT_DAYS}", first_scored_day=FIRST_SCORED, scan_cutoffs_release="IA2")
