"""IA C10: a finite bank of projected-centre corrections, read as one mixture of complete signed capitals.

Provenance: the half-width formula, logistic factor and sign mixture come from dec26_ia_center and dec26_ia_i09, and
the start mixture from ia_day_evidence. This module adds the failure allocation and the mixture over directions, and
solves both FIT quantiles in the survival tail, where a small budget is not lost in 1 - delta.
CENTER_FIT: m is the mean of n_fit iid N(mu, Sigma) rows with KNOWN Sigma. The bank, its allocation and its weights
are independent of these rows, and conditioning on any direction training leaves that Gaussian law unchanged. Disjoint
identifiers alone do not establish this independence. The half-width c_j = z_j sqrt(a_j' Sigma a_j / n_fit), with
P(N(0, 1) > z_j) = delta_j / 2, gives P(|a_j'(m - mu)| > c_j) = delta_j. By the union bound all
bounds hold together with probability at least 1 - sum delta_j, whatever the dependence between projections.
Monitoring: given all pre-monitor data and past rows, X_t is centrally symmetric about the same fixed mu. On a
covering FIT, E tanh(a'(X_t - m)) <= |a'(m - mu)| <= c_j for a = +/-a_j, so both factors over 1 + c_j have mean <= 1.
Contract: the caller owns these access and distribution conditions; the module checks shapes and numbers only.
Evidence: start, sign and direction mixtures of their products are then test supermartingales. Ville at alpha - delta
plus noncoverage of at most delta bounds the crossing probability by alpha.
"""
import math
from dataclasses import dataclass, field
from types import MappingProxyType

import numpy as np
from scipy.stats import chi2, norm

from experiments import dec26_ia_center as center
from experiments import dec26_ia_i09 as i09
from experiments import ia_day_evidence as e0
from jepadrift.monitors.eprocess import first_alarm

PLUS, MINUS, TWO_SIDED, BANK = *center.READINGS, "DIRECTION_BANK_MIXTURE"
PROJECTED, ELLIPSOID = "SIMULTANEOUS_PROJECTED_INTERVALS", "KNOWN_COVARIANCE_ELLIPSOID"
PREDECLARED, DISJOINT_FIT = "FIXED_BEFORE_CENTER_FIT", "SELECTED_ON_A_DISJOINT_DIRECTION_FIT"
DIRECTION_SOURCES = (PREDECLARED, DISJOINT_FIT)
TOLERANCE, TAIL_TOLERANCE, LAST_START = 1e-12, 1e-9, np.iinfo(np.int64).max
CONTRACT = MappingProxyType(dict(
    center_fit="N_FIT IID GAUSSIAN ROWS, KNOWN COVARIANCE, ALSO GIVEN ANY DIRECTION TRAINING; ONLY THEIR MEAN IS READ",
    independence="BANK, ALLOCATION AND WEIGHTS ARE INDEPENDENT OF CENTER_FIT; DISJOINT IDENTIFIERS DO NOT PROVE IT",
    monitoring="GIVEN PRE-MONITOR DATA AND PAST ROWS, EACH ROW IS CENTRALLY SYMMETRIC ABOUT THE TRUE FIXED CENTRE",
    shapes="ROWS (PATHS, DAYS, K), FIT MEANS (PATHS, K); ARRAY SHAPE IS NO EVIDENCE OF INDEPENDENCE OR SYMMETRY",
    declarations="THE CALLER OWNS THIS ACCESS AND DISTRIBUTION CONTRACT; THIS MODULE CANNOT VERIFY IT",
    starts="DISTINCT ONE-BASED DAYS UP TO 2**63 - 1; A START PAST THE HORIZON KEEPS ITS UNIT CAPITAL",
    allocation="EXPLICIT, POSITIVE, SUM AT MOST DELTA WITHOUT TOLERANCE; NEVER RESCALED",
    capital="COMPLETE PATHS ARE AVERAGED; FACTORS ARE NEVER AVERAGED ACROSS SIGNS, STARTS OR DIRECTIONS",
    crossing="ONLY THE BANK MIXTURE IS READ AT 1 / (ALPHA - DELTA); A MAXIMUM OVER DIRECTIONS IS NOT COVERED",
    excluded="DIRECTIONS FROM CENTER_FIT OR MONITORING, ESTIMATED COVARIANCE, ONSET ORACLES, EMPIRICAL RISK"))


def _real(values, name, ndim):
    array = np.array(values)
    if array.dtype.kind not in "iuf" or array.ndim != ndim or array.size == 0 or not np.isfinite(array).all():
        raise ValueError(f"{name} must be a nonempty finite real array with {ndim} axes")
    array = array.astype(float)
    array.setflags(write=False)
    return array


def _prior(values, name, count):
    weights = _real(values, name, 1)
    if weights.size != count or not (weights > 0.0).all() or not 1.0 - TOLERANCE <= math.fsum(weights) <= 1.0:
        raise ValueError(f"{name} must hold {count} positive weights with sum one, never above it")
    return weights


def _upper_quantile(law, tail, *shape):
    """Quantile q with P(law > q) = tail from the survival side; refused unless finite and returning that tail."""
    quantile = float(law.isf(tail, *shape))
    if not (math.isfinite(quantile) and abs(law.sf(quantile, *shape) - tail) <= TAIL_TOLERANCE * tail):
        raise ValueError(f"no finite quantile represents the upper tail {tail:g}")
    return quantile


@dataclass(frozen=True, eq=False, kw_only=True)
class DirectionBank:
    """Everything locked before CENTER_FIT is read: J coefficient rows, their priors, failure budgets and starts."""
    coefficients: np.ndarray
    covariance: np.ndarray
    n_fit: int
    alpha: float
    delta: float
    allocation: np.ndarray
    direction_weights: np.ndarray
    direction_source: str
    start_days: np.ndarray = e0.START_DAYS
    start_weights: np.ndarray = e0.START_WEIGHTS
    halfwidths: np.ndarray = field(init=False)

    def __post_init__(self):
        i09.evidence_level(self.alpha, self.delta)
        if self.direction_source not in DIRECTION_SOURCES:
            raise ValueError(f"direction_source must be one of {DIRECTION_SOURCES}, got {self.direction_source!r}")
        if isinstance(self.n_fit, bool) or not isinstance(self.n_fit, (int, np.integer)) or self.n_fit < 1:
            raise ValueError(f"n_fit must be a positive integer, got {self.n_fit!r}")
        bank, covariance = _real(self.coefficients, "coefficients", 2), _real(self.covariance, "covariance", 2)
        count, dimension = bank.shape
        if not bank.any(axis=1).all():
            raise ValueError("every coefficient row must be nonzero")
        if (covariance.shape != (dimension, dimension)
                or np.abs(covariance - covariance.T).max() > TOLERANCE * np.abs(covariance).max()):
            raise ValueError(f"covariance must be a symmetric ({dimension}, {dimension}) matrix")
        try:
            np.linalg.cholesky(covariance)
        except np.linalg.LinAlgError as error:
            raise ValueError("covariance must be positive definite") from error
        allocation = _real(self.allocation, "allocation", 1)
        if allocation.size != count or not (allocation > 0.0).all() or math.fsum(allocation) > self.delta:
            raise ValueError(f"allocation must hold {count} positive budgets with sum at most {self.delta}")
        days = np.array(self.start_days)
        if (days.dtype.kind not in "iu" or days.ndim != 1 or days.size == 0 or days.min() < 1
                or int(days.max()) > LAST_START or np.unique(days).size != days.size):
            raise ValueError(f"start_days must be distinct one-based integers from 1 to {LAST_START}")
        days = days.astype(np.int64)
        days.setflags(write=False)
        with np.errstate(over="ignore", invalid="ignore"):
            widths = [_upper_quantile(norm, share / 2.0) * math.sqrt(a @ covariance @ a / self.n_fit)
                      for a, share in zip(bank, allocation)]
        halfwidths = _real(widths, "halfwidths", 1)
        if not (halfwidths > 0.0).all():
            raise ValueError("every projected half-width must be positive")
        locked = dict(
            coefficients=bank, covariance=covariance, n_fit=int(self.n_fit), allocation=allocation,
            direction_weights=_prior(self.direction_weights, "direction_weights", count), start_days=days,
            start_weights=_prior(self.start_weights, "start_weights", days.size), halfwidths=halfwidths)
        for name, value in locked.items():
            object.__setattr__(self, name, value)

    @property
    def threshold(self):
        """Common capital threshold 1 / (alpha - delta), shared by every direction on a covered FIT."""
        return 1.0 / i09.evidence_level(self.alpha, self.delta)


def corrections(bank, rule=PROJECTED):
    """(J,) corrections c_j: the allocated half-widths, or the supports of the whole 1 - delta FIT ellipsoid."""
    if rule == PROJECTED:
        return bank.halfwidths
    if rule != ELLIPSOID:
        raise ValueError(f"rule must be {PROJECTED} or {ELLIPSOID}, got {rule!r}")
    radius = math.sqrt(_upper_quantile(chi2, bank.delta, bank.coefficients.shape[1]) / bank.n_fit)
    return radius * np.sqrt(np.sum((bank.coefficients @ bank.covariance) * bank.coefficients, axis=1))


def _signed_capital(bank, rows, fit_means, coefficient, correction):
    with np.errstate(over="ignore", invalid="ignore"):
        increments = i09.log_factor(rows, fit_means, coefficient, 0.0) - math.log1p(correction)
        starts = np.minimum(bank.start_days, rows.shape[1] + 1) + 1
        products = e0.start_products(np.pad(increments, ((0, 0), (1, 1))), starts)[:, :, 1:-1]
        path = e0.log_mixture(products, bank.start_weights)
    if not (np.isfinite(increments).all() and np.isfinite(path).all()):
        raise ValueError("rows and fit_means must keep every log factor and capital finite")
    return path


def bank_capital(bank, rows, fit_means, rule=PROJECTED):
    """{reading: log capital}: (J, B, H) per direction for each sign and their half-half mixture, (B, H) for BANK."""
    rows, fit_means = _real(rows, "rows", 3), _real(fit_means, "fit_means", 2)
    paths, _, dimension = rows.shape
    if dimension != bank.coefficients.shape[1] or fit_means.shape != (paths, dimension):
        raise ValueError("need rows (B, H, K) and fit_means (B, K) in the K coordinates of the bank")
    settings = tuple(zip(bank.coefficients, corrections(bank, rule)))
    plus, minus = (np.stack([_signed_capital(bank, rows, fit_means, sign * a, c) for a, c in settings])
                   for sign in (1.0, -1.0))
    both = np.logaddexp(plus, minus) - math.log(2.0)
    return {PLUS: plus, MINUS: minus, TWO_SIDED: both, BANK: e0.log_mixture(both, bank.direction_weights)}


def first_days(bank, capital):
    """(B,) first one-based day with BANK capital at or above the common threshold, or -1."""
    index = first_alarm(capital[BANK], bank.threshold)
    return np.where(index < 0, -1, index + 1)
