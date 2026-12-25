"""IA-day P0 design adapter: nuisance x target cells on the M2 factor source, in canonical FIT units.

Clock: days are one-based (scores from 65, target from 126, epoch 375) and array index = day - 1.
Access: methods receive canonical rows and the frozen clean FIT only. Supports, days, shifts, scales and J are
generator truth, returned apart from the method input. This module holds no detector and selects nothing.
"""
import math
from dataclasses import asdict, dataclass, replace
from types import MappingProxyType

import numpy as np

from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import DIMENSIONS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, strict_first_hit
from experiments.pca_info_direction_transfer import (
    FIT_DAYS, SUPPORT, Population, deliver, make_population, unit_targets)
from experiments.pca_scale_invariant_run import J_GRID
from jepadrift.sim import gaussian_latent

SEED, NAMESPACE = 20261228, 0x4441
NULL_ROLES, ALT_ROLES = ("DEV_NULL", "CAL", "HOLD"), ("DEV_ALT", "ALT")
NORM_ROLE = "NORM"
ROLES = ("FRAME", "FIT", *NULL_ROLES, *ALT_ROLES, NORM_ROLE)
ALPHAS = (0.01, 0.025, 0.05)
STREAMS = ("NOISE", "TARGET", "NUISANCE_SUPPORT", "NUISANCE_DAY")
(K20, K97), (WEAK_J, STRONG_J) = DIMENSIONS, J_GRID
RAW_FIXED, EQUAL_J = "RAW_FIXED", "GAUSSIAN_EQUAL_J"
SUPPORTS, SHAPES = ("NONE", "ONE", "QUARTER", "ALL"), ("STEP", "RAMP")
RANDOM_DAY, RANDOM_RANGE, RAMP_DAYS = "RANDOM", (SCORE_START, USEFUL_LAST), 64
PILOT, FINALIST = "PILOT", "FINALIST_ONLY"
ACCESS = MappingProxyType(dict(
    methods="CANONICAL ROWS V = (X - M0) / D0 AND THE CLEAN CANONICAL FIT PANEL WITH M0, D0",
    generator_only="TARGET AND NUISANCE SUPPORTS, SIGNS, DAYS, SCALES, SHIFTS, SIGMA AND J",
    RAW_FIXED="X = D EPSILON + DELTA, DELTA SET TO J UNDER SIGMA; ITS J UNDER D SIGMA D IS REPORTED, NOT FIXED",
    GAUSSIAN_EQUAL_J="A DIFFERENT ALTERNATIVE: DELTA RESCALED PER BASE WITH THE TRUE D SIGMA D; NOT DEPLOYABLE"))


@dataclass(frozen=True)
class Nuisance:
    """Zero-mean scale change of randomly drawn raw coordinates; day is its one-based first day or RANDOM_DAY."""
    support: str = "QUARTER"
    factor: float = 2.0
    day: object = ONSET
    shape: str = "STEP"

    def __post_init__(self):
        valid_day = self.day == RANDOM_DAY or (isinstance(self.day, int) and 1 <= self.day <= LENGTH)
        if self.support not in SUPPORTS or self.shape not in SHAPES or not self.factor > 0.0 or not valid_day:
            raise ValueError(f"invalid nuisance {self}")

    @property
    def settled(self):
        """Whether D is constant over every target day, as a single equal-J rescaling requires."""
        return self.support == "NONE" or (self.shape == "STEP" and self.day != RANDOM_DAY and self.day <= ONSET)


@dataclass(frozen=True)
class Cell:
    """One declared design cell; j is the Gaussian KL per day that fixes the shift under its target rule."""
    name: str
    width: int
    j: float
    target: str
    nuisance: Nuisance
    tier: str = FINALIST

    def __post_init__(self):
        if self.target not in (RAW_FIXED, EQUAL_J) or not self.j > 0.0:
            raise ValueError(f"invalid target rule or J in {self.name}")
        if self.target == EQUAL_J and not self.nuisance.settled:
            raise ValueError(f"{self.name}: equal J needs a scale that is constant from the target onset")


CLEAN = Nuisance("NONE", 1.0)
MATRIX = (
    Cell("K97_STRONG_QUARTER_X2_RAW", K97, STRONG_J, RAW_FIXED, Nuisance(), PILOT),
    Cell("K97_STRONG_QUARTER_X2_EQUAL_J", K97, STRONG_J, EQUAL_J, Nuisance(), PILOT),
    Cell("K20_STRONG_QUARTER_X2_RAW", K20, STRONG_J, RAW_FIXED, Nuisance()),
    Cell("K20_STRONG_QUARTER_X2_EQUAL_J", K20, STRONG_J, EQUAL_J, Nuisance()),
    Cell("K97_WEAK_QUARTER_X2_RAW", K97, WEAK_J, RAW_FIXED, Nuisance()),
    Cell("K97_STRONG_ALL_X2_RAW", K97, STRONG_J, RAW_FIXED, Nuisance("ALL")),
    Cell("K97_STRONG_ONE_X2_RAW", K97, STRONG_J, RAW_FIXED, Nuisance("ONE")),
    Cell("K97_STRONG_QUARTER_X1.5_RAW", K97, STRONG_J, RAW_FIXED, Nuisance(factor=1.5)),
    Cell("K97_STRONG_QUARTER_X0.5_RAW", K97, STRONG_J, RAW_FIXED, Nuisance(factor=0.5)),
    Cell("K97_STRONG_QUARTER_X2_DAY1_RAW", K97, STRONG_J, RAW_FIXED, Nuisance(day=1)),
    Cell("K97_STRONG_QUARTER_X2_RANDOM_DAY_RAW", K97, STRONG_J, RAW_FIXED, Nuisance(day=RANDOM_DAY)),
    Cell("K97_STRONG_QUARTER_X2_RAMP_RAW", K97, STRONG_J, RAW_FIXED, Nuisance(shape="RAMP")))
INITIAL = MATRIX[0]


@dataclass(frozen=True)
class CanonicalFit:
    """Clean FIT panel (FIT_DAYS, K) in canonical units with its frozen mean m0 and coordinate scales d0."""
    rows: np.ndarray
    center: np.ndarray
    scale: np.ndarray

    def canonical(self, X):
        """Raw rows (..., K) as v = (x - m0) / d0; the mean is never updated."""
        return (X - self.center) / self.scale


@dataclass(frozen=True)
class Source:
    """Factor population (generator side) and canonical FIT (method side) of one seed and width."""
    seed: int
    width: int
    population: Population
    fit: CanonicalFit


@dataclass(frozen=True)
class Observed:
    """Everything a method may read: canonical rows (paths, LENGTH, K) and the frozen FIT."""
    rows: np.ndarray
    fit: CanonicalFit


@dataclass(frozen=True)
class Truth:
    """Generator truth of B bases for offline diagnostics and named oracles; days are one-based."""
    bases: tuple
    delta: np.ndarray
    scale: np.ndarray
    nuisance_support: np.ndarray
    nuisance_day: np.ndarray
    daily_j: np.ndarray


def read_only(array):
    """The same array with writing disabled."""
    array.setflags(write=False)
    return array


def root_seed(seed, width, role, stream):
    """128-bit root of one role and stream in the reserved namespace; cell, sign and J are absent from the key."""
    key = (width, ROLES.index(role) + 1, STREAMS.index(stream) + 1)
    words = np.random.SeedSequence([seed, NAMESPACE], spawn_key=key).generate_state(4)
    return int.from_bytes(words.astype("<u4").tobytes(), "little")


def generator(seed, width, role, stream, base=0):
    """Generator of one base in one role and stream."""
    return np.random.default_rng(np.random.SeedSequence(root_seed(seed, width, role, stream), spawn_key=(base,)))


def make_source(seed, width):
    """Source with one clean FIT panel that is independent of every monitored base."""
    population = make_population(root_seed(seed, width, "FRAME", "NOISE"), width)
    panel = population.returns(gaussian_latent(FIT_DAYS, width, generator(seed, width, "FIT", "NOISE")))
    center, scale = panel.mean(axis=0), panel.std(axis=0)
    return Source(seed, width, population, CanonicalFit(*map(read_only, ((panel - center) / scale, center, scale))))


def clean(cell):
    """Cell without nuisance on the same bases: the CLEAN stratum of its null roles and its unscaled alternative."""
    return replace(cell, name=f"{cell.name}_CLEAN", nuisance=CLEAN)


def nuisance_scale(nuisance, order, random_day):
    """(D diagonals (B, LENGTH, K), support (B, K), first days (B,)) from per-base coordinate orders and days.

    Supports are the first coordinates of a random order, so they are nested across sizes. A RAMP moves D along a
    smoothstep that reaches the factor on its RAMP_DAYS-th day.
    """
    width = order.shape[1]
    count = dict(zip(SUPPORTS, (0, 1, width // 4, width)))[nuisance.support]
    support = np.argsort(order, axis=1) < count
    first = random_day if nuisance.day == RANDOM_DAY else np.full(len(order), nuisance.day)
    elapsed = np.arange(1, LENGTH + 1) - first[:, None] + 1
    progress = np.clip(elapsed / (1 if nuisance.shape == "STEP" else RAMP_DAYS), 0.0, 1.0)
    profile = 1.0 + (nuisance.factor - 1.0) * progress * progress * (3.0 - 2.0 * progress)
    return np.where(support[:, None], profile[:, :, None], 1.0), support, first


def daily_j(population, delta, scale):
    """(B, LENGTH) exact Gaussian KL 0.5 d' (D Sigma D)^-1 d on target days, zero before; reads truth only."""
    score = (delta[:, None] / scale) @ population.vectors / np.sqrt(population.values)
    target_day = np.arange(1, LENGTH + 1) >= ONSET
    return 0.5 * np.sum(score * score, axis=-1) * target_day


def realize(source, cell, role, bases):
    """(Observed, Truth) of one cell on keyed bases; ALT roles hold plus then minus paths, null roles and NORM no shift."""
    if cell.width != source.width or role not in (*NULL_ROLES, *ALT_ROLES, NORM_ROLE):
        raise ValueError(f"cell {cell.name} with role {role} does not fit a source of width {source.width}")
    key, bases, population = (source.seed, source.width, role), tuple(bases), source.population
    latent = np.stack([gaussian_latent(LENGTH, cell.width, generator(*key, "NOISE", base)) for base in bases])
    order = np.stack([generator(*key, "NUISANCE_SUPPORT", base).permutation(cell.width) for base in bases])
    low, high = RANDOM_RANGE
    random_day = np.array([generator(*key, "NUISANCE_DAY", base).integers(low, high + 1) for base in bases])
    scale, support, first = nuisance_scale(cell.nuisance, order, random_day)
    rows, delta, signed = scale * population.returns(latent), np.zeros((len(bases), cell.width)), None
    if role in ALT_ROLES:
        delta = math.sqrt(cell.j) * unit_targets(root_seed(*key, "TARGET"), population, "RESIDUAL", bases)
        if cell.target == EQUAL_J:
            attained = daily_j(population, delta, scale)[:, ONSET - 1]
            delta = np.sqrt(cell.j / attained)[:, None] * delta
        rows, signed = np.concatenate([rows, rows]), np.concatenate([delta, -delta])
    observed = Observed(read_only(source.fit.canonical(deliver(rows, "CLEAN", signed))), source.fit)
    return observed, Truth(bases, delta, scale, support, first, daily_j(population, delta, scale))


def apply_method(method, observed):
    """(paths, LENGTH) score path of method(rows, fit); no cell, role, onset, support or J crosses this call."""
    path = np.asarray(method(observed.rows, observed.fit), dtype=float)
    if path.shape != observed.rows.shape[:2] or not np.isfinite(path).all():
        raise ValueError(f"a method must return finite (paths, LENGTH) scores, got shape {path.shape}")
    return path


def strict_hits(cal_maxima, path, alpha):
    """(one-based first strict hit days or -1, {stratum: cutoff}, binding stratum) at the largest CAL cutoff.

    cal_maxima maps each null stratum to the CAL path maxima of this same method over the scored days.
    """
    cutoffs = {stratum: strict_cutoff(values, alpha)[0] for stratum, values in cal_maxima.items()}
    binding = max(cutoffs, key=cutoffs.get)
    return strict_first_hit(path, cutoffs[binding]), cutoffs, binding


def describe(seed=SEED, cells=MATRIX):
    """JSON-ready design record of the declared cells, streams, clock and access rules."""
    return dict(
        stage="IA_DAY_P0_DESIGN", seed=seed, namespace=NAMESPACE, cells=[asdict(cell) for cell in cells],
        initial=INITIAL.name, status="DESIGN_ONLY", access=dict(ACCESS), codes=dict(role=ROLES, stream=STREAMS),
        key="ROOT = SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(K, ROLE, STREAM)), THEN ONE CHILD PER BASE",
        data=dict(source="SYNTHETIC_ONLY", dataset=None, noise="IID_GAUSSIAN", population="M2 FACTOR SPECTRUM"),
        fit=dict(days=FIT_DAYS, nuisance=None, center="FIT COLUMN MEANS, FROZEN", scale="FIT COLUMN SD, FROZEN"),
        target=dict(support=SUPPORT, axes="RANDOM RESIDUAL EIGENVECTORS PER BASE", signs="BOTH SHARE A BASE"),
        nuisance=dict(coordinates="RAW, RANDOM PER BASE, NESTED ACROSS SIZES", random_day_range=RANDOM_RANGE,
                      ramp_days=RAMP_DAYS, order="NOISE SCALED ABOUT ZERO, THEN THE SHIFT IS ADDED"),
        clock=dict(base="ONE_BASED_DAYS, INDEX = DAY - 1", length=LENGTH, score_start=SCORE_START, onset=ONSET,
                   useful_last=USEFUL_LAST, loss_cap=LOSS_CAP),
        calibration=dict(alphas=ALPHAS, rule="STRICT CUTOFF OF CAL EPOCH MAXIMA, MAXIMUM OVER NULL STRATA"),
        roles=dict(null=NULL_ROLES, alt=ALT_ROLES, norm=NORM_ROLE, choices="DEV ROLES ONLY; NEVER HOLD OR ALT",
                   weights="FUTURE BANK WEIGHTS FROM NORM ONLY; NEVER FROM CAL"))
