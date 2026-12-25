"""D0 correlated multi-view Gaussian source (MTAB) for the masked-night experiments.

Learner-visible data: the rows returned by sample_rows, with GROUPS, PRIVATE_COLUMNS and
the role names. Generator side, never fed to a learner: World with its loadings, Target,
source_covariance, make_target, target_moments, gaussian_kl and sample_pair.
make_world returns generated configuration; give a learner the sampled rows, not the World.

Source: x = L z + e, z ~ N(0, I_4). Each 8 x 4 view block of L is sqrt(2) times an
orthonormal basis, so shared variance averages 1 per view coordinate; private rows are 0.
QR column signs are fixed by a nonnegative R diagonal, which removes the LAPACK ambiguity.
All moments and KLs refer to this linear source. The NONLINEAR_SHARED observation is an
invertible coordinatewise map of it, which leaves KL(ALT || null) unchanged.

Targets: KL_LEVELS are KL(ALT || null) per changed tick, in nats. With S the null
covariance, h = L u and q = h' S^-1 h, the KL is strength^2 q / 2 for MEAN and
(r - log(1 + r)) / 2 with r = strength q for COVARIANCE. Newton starts from an upper
bound on r and decreases to the root.

Paths: ONSET is zero-based, so tick 126 is the first changed tick, and the change holds to
the last tick. sample_pair draws both paths from the ALT role with shared innovations; its
null path is not a HOLD draw, and all targets of one world share it at a given replicate.
COVARIANCE paths use the symmetric square root of I + strength u u'.

Seeds: positions in ROLES and TARGET_KINDS are seed keys, so append only and never reorder.
CLEAN and PRIVATE_SCALE_X2 are reserved names without behavior in D0.
"""
import math
from dataclasses import dataclass, field

import numpy as np

N_VIEWS, VIEW_DIM, PRIVATE_DIM, N_FACTORS = 6, 8, 16, 4
SHARED_DIM = N_VIEWS * VIEW_DIM
OBS_DIM = SHARED_DIM + PRIVATE_DIM
VIEW_NOISE_SD, PRIVATE_SD = 0.5, 1.0
LOADING_SCALE = math.sqrt(VIEW_DIM / N_FACTORS)
TICKS, ONSET = 375, 125

GROUPS = tuple(tuple(range(v * VIEW_DIM, (v + 1) * VIEW_DIM)) for v in range(N_VIEWS))
PRIVATE_COLUMNS = tuple(range(SHARED_DIM, OBS_DIM))

LINEAR_SHARED, NONLINEAR_SHARED = "LINEAR_SHARED", "NONLINEAR_SHARED"
MEAN, COVARIANCE = "MEAN", "COVARIANCE"
KL_LEVELS = (0.05, 0.2231435513142)
CLEAN, PRIVATE_SCALE_X2 = "CLEAN", "PRIVATE_SCALE_X2"

PRETRAIN, PRE_DEV, HEAD_TRAIN, HEAD_DEV = "PRETRAIN", "PRE_DEV", "HEAD_TRAIN", "HEAD_DEV"
NORM, CAL, HOLD, ALT = "NORM", "CAL", "HOLD", "ALT"
GENERATOR_DESIGN, DIAG = "GENERATOR_DESIGN", "DIAG"
ROLES = (PRETRAIN, PRE_DEV, HEAD_TRAIN, HEAD_DEV, NORM, CAL, HOLD, ALT, GENERATOR_DESIGN, DIAG)
TARGET_KINDS = (MEAN, COVARIANCE)

_LOADING_KEY, _TARGET_KEY, _ROWS_KEY = 0, 1, 2
_NOISE_SD = np.repeat([VIEW_NOISE_SD, PRIVATE_SD], [SHARED_DIM, PRIVATE_DIM])


@dataclass(frozen=True)
class World:
    """Generator configuration; loadings are generator-side only."""
    seed: int
    world_id: int
    nonlinear: bool
    loadings: np.ndarray = field(repr=False, compare=False)

    @property
    def kind(self):
        """Observation kind, NONLINEAR_SHARED or LINEAR_SHARED."""
        return NONLINEAR_SHARED if self.nonlinear else LINEAR_SHARED


@dataclass(frozen=True)
class Target:
    """Latent change: z + strength * u (MEAN) or Cov(z) = I + strength * u u' (COVARIANCE)."""
    seed: int
    world_id: int
    kind: str
    kl_alt_null: float
    direction: tuple
    strength: float


def _integer(name, value, low, high):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not low <= value < high:
        raise ValueError(f"{name} must lie in [{low}, {high}), got {value}")
    return int(value)


def _rng(seed, domain, world_id, code=0, replicate=0):
    """Generator from a fixed-length key of 32-bit words, so distinct keys never alias."""
    key = np.random.SeedSequence(seed, spawn_key=(domain, world_id, code, replicate))
    return np.random.Generator(np.random.PCG64(key))


def make_world(seed, world_id, nonlinear=False):
    """World with fixed loadings; the nonlinear flag changes neither loadings nor draws."""
    seed = _integer("seed", seed, 0, 2 ** 64)
    world_id = _integer("world_id", world_id, 0, 2 ** 32)
    if not isinstance(nonlinear, (bool, np.bool_)):
        raise ValueError(f"nonlinear must be a bool, got {nonlinear!r}")
    rng = _rng(seed, _LOADING_KEY, world_id)
    loadings = np.zeros((OBS_DIM, N_FACTORS))
    for group in GROUPS:
        q, r = np.linalg.qr(rng.standard_normal((VIEW_DIM, N_FACTORS)))
        signs = np.where(np.diag(r) < 0, -1.0, 1.0)
        loadings[list(group)] = LOADING_SCALE * q * signs
    loadings.setflags(write=False)
    return World(seed, world_id, bool(nonlinear), loadings)


def _draw_source(world, role, n, replicate):
    """Latent factors and linear source rows for one role and replicate."""
    replicate = _integer("replicate", replicate, 0, 2 ** 32)
    rng = _rng(world.seed, _ROWS_KEY, world.world_id, ROLES.index(role), replicate)
    draws = rng.standard_normal((n, N_FACTORS + OBS_DIM))
    latent, noise = draws[:, :N_FACTORS], draws[:, N_FACTORS:]
    return latent, latent @ world.loadings.T + noise * _NOISE_SD


def _observe(world, source):
    """Identity on even columns, asinh on odd columns when the world is nonlinear."""
    if not world.nonlinear:
        return source
    observed = source.copy()
    observed[:, 1::2] = np.arcsinh(source[:, 1::2])
    return observed


def sample_rows(world, role, n, *, replicate=0):
    """Observed null rows, float64 (n, 64); no labels, latents or loadings."""
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}, expected one of {ROLES}")
    if role == ALT:
        raise ValueError("ALT rows depend on a target: use sample_pair")
    n = _integer("n", n, 1, 2 ** 32)
    return _observe(world, _draw_source(world, role, n, replicate)[1])


def source_covariance(world):
    """Generator-side: null covariance (64, 64) in linear source coordinates."""
    return world.loadings @ world.loadings.T + np.diag(_NOISE_SD ** 2)


def make_target(world, kind, kl_alt_null):
    """Generator-side: calibrate one declared change to KL(ALT || null) in the linear source."""
    if kind not in TARGET_KINDS:
        raise ValueError(f"unknown target kind {kind!r}, expected one of {TARGET_KINDS}")
    if kl_alt_null not in KL_LEVELS:
        raise ValueError(f"KL must be a declared level {KL_LEVELS}, got {kl_alt_null!r}")
    rng = _rng(world.seed, _TARGET_KEY, world.world_id, TARGET_KINDS.index(kind))
    direction = rng.standard_normal(N_FACTORS)
    direction /= np.linalg.norm(direction)
    h = world.loadings @ direction
    q = h @ np.linalg.solve(source_covariance(world), h)
    if kind == MEAN:
        strength = math.sqrt(2.0 * kl_alt_null / q)
    else:
        t = 2.0 * kl_alt_null
        r = t + math.sqrt(t * t + 2.0 * t)
        for _ in range(20):
            r -= (r - math.log1p(r) - t) * (1.0 + r) / r
        strength = r / q
    return Target(world.seed, world.world_id, kind, float(kl_alt_null),
                  tuple(direction.tolist()), float(strength))


def _check_target(world, target):
    if (target.seed, target.world_id) != (world.seed, world.world_id):
        raise ValueError("target was calibrated for a different world")


def target_moments(world, target):
    """Generator-side: post-onset ALT mean (64,) and covariance (64, 64), linear source."""
    _check_target(world, target)
    h = world.loadings @ np.array(target.direction)
    cov = source_covariance(world)
    if target.kind == MEAN:
        return target.strength * h, cov
    return np.zeros(OBS_DIM), cov + target.strength * np.outer(h, h)


def gaussian_kl(mean_alt, cov_alt, mean_null, cov_null):
    """KL(N(mean_alt, cov_alt) || N(mean_null, cov_null)) in nats."""
    mean_alt, cov_alt, mean_null, cov_null = (
        np.asarray(a, dtype=float) for a in (mean_alt, cov_alt, mean_null, cov_null))
    d = mean_null.size
    if d == 0 or mean_alt.shape != (d,) or mean_null.shape != (d,):
        raise ValueError("means must be nonempty vectors of equal length")
    if not all(np.isfinite(a).all() for a in (mean_alt, cov_alt, mean_null, cov_null)):
        raise ValueError("Gaussian moments must be finite")
    for cov in (cov_alt, cov_null):
        if cov.shape != (d, d) or not np.allclose(cov, cov.T):
            raise ValueError(f"covariances must be symmetric ({d}, {d}) matrices")
    chol_alt, chol_null = np.linalg.cholesky(cov_alt), np.linalg.cholesky(cov_null)
    ratio = np.linalg.solve(chol_null, chol_alt)
    shift = np.linalg.solve(chol_null, mean_alt - mean_null)
    log_det = 2.0 * np.log(np.diag(chol_null) / np.diag(chol_alt)).sum()
    return float(0.5 * ((ratio ** 2).sum() + shift @ shift - d + log_det))


def sample_pair(world, target, *, replicate=0):
    """Observed float64 (375, 64) null and alt twins from one ALT draw, differing from ONSET."""
    _check_target(world, target)
    latent, null = _draw_source(world, ALT, TICKS, replicate)
    direction = np.array(target.direction)
    if target.kind == MEAN:
        gain = np.full(TICKS - ONSET, target.strength)
    else:
        gain = (math.sqrt(1.0 + target.strength) - 1.0) * (latent[ONSET:] @ direction)
    alt = null.copy()
    alt[ONSET:] += np.outer(gain, world.loadings @ direction)
    return _observe(world, null), _observe(world, alt)
