"""IA-day I0 kernel: known-onset likelihood ratios under a finite synthetic prior over signed directions.

Reading limits:
- Rows are iid N(0, I) under the null in known whitened coordinates; under a fitted or changed covariance the mixture
  is a working score, not an exact LR.
- The mixture is optimal for average power under this prior at a fixed horizon. It bounds no other support and is not
  the envelope of the unrestricted sparse class.
- n J = KL(P_mix^n || P0^n) + I(index; Y_1:n) is an identity of this finite prior only; runners estimate its terms.
- Every statistic knows the onset; a comparison with a scanning method must name that privilege.
"""
import math
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np
from scipy.special import logsumexp

from experiments.ia_day_design import read_only
from experiments.pca_info_direction_run import LOSS_CAP, ONSET
from experiments.pca_info_direction_transfer import Population, unit_targets

SEED, NAMESPACE = 20261229, 0x49305052
SIZES, TOLERANCE = (64, 256), 1e-10
ACCESS = MappingProxyType(dict(
    PRIOR_MIXTURE="KNOWN ONSET, NULL GEOMETRY, DICTIONARY, WEIGHTS AND J; NEVER THE REALIZED INDEX OR SHIFT",
    KNOWN_DIRECTION="ORACLE: KNOWN ONSET, NULL GEOMETRY AND THE REALIZED SHIFT",
    ENERGY="KNOWN ONSET AND NULL GEOMETRY; NO DIRECTION, PRIOR OR J"))


@dataclass(frozen=True)
class FinitePrior:
    """Equal-norm shifts (M, K) in null-whitened units with positive weights (M,) that sum to one."""
    shifts: np.ndarray
    weights: np.ndarray

    def __post_init__(self):
        shifts, weights = (np.array(value, dtype=float) for value in (self.shifts, self.weights))
        if shifts.ndim != 2 or 0 in shifts.shape or weights.shape != shifts.shape[:1]:
            raise ValueError(f"shifts (M, K) and weights (M,) are required, got {shifts.shape} and {weights.shape}")
        if not (weights > 0.0).all() or not abs(weights.sum() - 1.0) <= TOLERANCE:
            raise ValueError("prior weights must be positive and sum to one")
        energy = np.sum(shifts * shifts, axis=1)
        if not np.isfinite(energy).all() or not energy.min() > 0.0 or np.ptp(energy) > TOLERANCE * energy.max():
            raise ValueError("prior shifts must be finite and nonzero with one common norm")
        object.__setattr__(self, "shifts", read_only(shifts))
        object.__setattr__(self, "weights", read_only(weights))

    @property
    def j(self):
        """Gaussian KL per day shared by every direction, half the squared norm."""
        return 0.5 * float(np.sum(self.shifts[0] ** 2))


def make_prior(width, j, size=SIZES[0], seed=SEED):
    """Uniform prior on size signed sparse residual directions of norm sqrt(2 j), axes by decreasing eigenvalue.

    Directions follow the law of the RESIDUAL targets but come from their own namespace, so no monitored role shares
    a stream with them. The 64 directions are the first of the 256, and j only rescales them.
    """
    if size not in SIZES or not 0.0 < j < math.inf:
        raise ValueError(f"size must be one of {SIZES} and j positive and finite, got {size!r} and {j!r}")
    words = np.random.SeedSequence([seed, NAMESPACE], spawn_key=(width,)).generate_state(4)
    root = int.from_bytes(words.astype("<u4").tobytes(), "little")
    whitened = Population(np.eye(width), np.ones(width), np.eye(width))
    shifts = math.sqrt(j) * unit_targets(root, whitened, "RESIDUAL", range(size))
    return FinitePrior(shifts, np.full(size, 1.0 / size))


def post_change_sums(Y, horizon=LOSS_CAP):
    """((B, horizon, K) running sums from the known ONSET, (horizon,) day counts) of whitened rows Y (B, H, K)."""
    Y, first = np.asarray(Y, dtype=float), ONSET - 1
    if Y.ndim != 3 or not 1 <= horizon <= Y.shape[1] - first:
        raise ValueError(f"rows (B, H, K) must cover {horizon} days from day {ONSET}, got {Y.shape}")
    return np.cumsum(Y[:, first:first + horizon], axis=1), np.arange(1, horizon + 1)


def _checked(sums, days):
    sums, days = np.asarray(sums, dtype=float), np.asarray(days)
    if sums.ndim < 1 or 0 in sums.shape or not np.isfinite(sums).all():
        raise ValueError(f"sums must be nonempty and finite with shape (..., K), got {sums.shape}")
    if days.dtype.kind not in "iu" or (days < 1).any():
        raise ValueError("days must be integers >= 1")
    return sums, np.broadcast_to(days, sums.shape[:-1])


def mixture_log_lr(sums, days, prior):
    """(...) log sum_j pi_j exp(theta_j'S - n |theta_j|^2 / 2) of sums (..., K) over days that broadcast to (...)."""
    sums, days = _checked(sums, days)
    if sums.shape[-1] != prior.shifts.shape[1]:
        raise ValueError(f"sums of width {sums.shape[-1]} do not match a prior of width {prior.shifts.shape[1]}")
    drift = 0.5 * np.sum(prior.shifts ** 2, axis=1)
    terms = sums @ prior.shifts.T - days[..., None] * drift
    return logsumexp(terms + np.log(prior.weights), axis=-1)


def known_direction_log_lr(sums, days, shift):
    """(...) oracle log LR theta'S - n |theta|^2 / 2; shift is (K,) or broadcasts to sums, as (B, 1, K) per path."""
    sums, days = _checked(sums, days)
    shift = np.asarray(shift, dtype=float)
    if shift.shape[-1:] != sums.shape[-1:] or not np.isfinite(shift).all():
        raise ValueError(f"shift must be finite with width {sums.shape[-1]}, got {shift.shape}")
    shift = np.broadcast_to(shift, sums.shape)
    return np.sum(shift * sums, axis=-1) - 0.5 * days * np.sum(shift * shift, axis=-1)


def energy_statistic(sums, days):
    """(...) direction-free energy |S|^2 / n, chi-square with K degrees of freedom under the null at a fixed n."""
    sums, days = _checked(sums, days)
    return np.sum(sums * sums, axis=-1) / days
