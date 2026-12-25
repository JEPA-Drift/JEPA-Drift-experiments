"""Y0 pure conditional drift on the D0 MTAB source: P(Y | X) changes, P(X) does not.

Learner-visible data: the (X, Y) tuples from sample_labeled and sample_pair, and the role
names. PRETRAIN stays X-only through masked_night_data.sample_rows. Generator side, never fed
to a learner: Concept, make_concept and oracle_probabilities.

Concept: z standardizes observed columns 0, 8, 1, 9 with GENERATOR_DESIGN moments. The null
logit is g0 = 0.8 tanh((z0 + z8) / sqrt(2)); the changed logit is g0 + lam h, with
h = tanh(z1) tanh(z9). As 0 <= lam <= 2.4, logits stay within 3.2 of zero and probabilities
within about [0.039, 0.961]. P(Y) may move with P(Y | X).

Sizing: KL_TARGETS are mean KL(Bernoulli(p1) || Bernoulli(p0)) per changed tick, in nats. This
is a Monte Carlo target met on the design fit rows, not an exact Gaussian or population
equality. The mean KL is nondecreasing in lam, so bisection applies. audit_kl and audit_se use
an independent design replicate with the fit frozen; audit_se omits the fit's own sampling
error, which is of similar size when n_fit and n_audit are equal.

Paths: one observation per tick. The label of a tick is available immediately, after its X and
before the next tick. ONSET is zero-based, so one-based tick 126 of 375 is the first changed
tick. sample_pair uses ALT-role X, independent of HOLD and equal to the D0 null path at the
same replicate. Its twins share X and uniforms, so only Y can differ.

Seeds: labels use one uniform stream in seed domain 8, keyed by role and replicate and shared
by all KL targets of a world. A smaller n gives a prefix of the same draws: labels nest, and X
agrees up to BLAS rounding. Slice the largest budget if X must nest bit for bit.
"""
import math
from dataclasses import dataclass

import numpy as np

from experiments import masked_night_data as d0

COLUMNS = (0, 8, 1, 9)
G0_SCALE, LAMBDA_MAX = 0.8, 2.4
KL_TARGETS = (0.005, 0.02)
DESIGN_ROWS, DESIGN_FIT, DESIGN_AUDIT = 32_768, 0, 1
BISECTION_STEPS, KL_TOLERANCE = 50, 1e-10
HEAD_TRAIN_BUDGETS = (512, 2048, 8192)
LABEL_ROLES = (d0.HEAD_TRAIN, d0.HEAD_DEV, d0.NORM, d0.CAL, d0.HOLD)

_LABEL_KEY = 8


@dataclass(frozen=True)
class Concept:
    """Generator-side label law with its design fit and independent audit record."""
    world: d0.World
    kl_target: float
    lam: float
    center: tuple
    scale: tuple
    n_fit: int
    fit_kl: float
    fit_residual: float
    tolerance: float
    n_audit: int
    audit_kl: float
    audit_se: float

    def __post_init__(self):
        if not 0.0 <= self.lam <= LAMBDA_MAX:
            raise ValueError(f"lam must lie in [0, {LAMBDA_MAX}], got {self.lam!r}")


def _standardizer(rows):
    columns = rows[:, list(COLUMNS)]
    center, scale = columns.mean(axis=0), columns.std(axis=0)
    if not (scale > 1e-9 * np.maximum(1.0, np.abs(center))).all():
        raise ValueError(f"degenerate design columns among {COLUMNS}: scales {scale.tolist()}")
    return tuple(center.tolist()), tuple(scale.tolist())


def _features(rows, center, scale):
    z = (rows[:, list(COLUMNS)] - np.array(center)) / np.array(scale)
    g0 = G0_SCALE * np.tanh((z[:, 0] + z[:, 1]) / math.sqrt(2.0))
    return g0, np.tanh(z[:, 2]) * np.tanh(z[:, 3])


def _sigmoid(logit):
    return 1.0 / (1.0 + np.exp(-logit))


def _kl(g0, h, lam):
    """KL(Bernoulli(p1) || Bernoulli(p0)) per row, in nats."""
    g1 = g0 + lam * h
    return lam * h * _sigmoid(g1) - np.logaddexp(0.0, g1) + np.logaddexp(0.0, g0)


def _solve_lambda(g0, h, kl_target):
    reachable = _kl(g0, h, LAMBDA_MAX).mean()
    if not reachable >= kl_target:
        raise ValueError(f"KL target {kl_target} is unreachable: lam <= {LAMBDA_MAX} gives "
                         f"at most {reachable:.3g}")
    low, high = 0.0, LAMBDA_MAX
    for _ in range(BISECTION_STEPS):
        middle = 0.5 * (low + high)
        if _kl(g0, h, middle).mean() < kl_target:
            low = middle
        else:
            high = middle
    return high


def make_concept(world, kl_target, *, n_fit=DESIGN_ROWS, n_audit=DESIGN_ROWS):
    """Generator-side: fit lam on one GENERATOR_DESIGN replicate and audit it on another."""
    if kl_target not in KL_TARGETS:
        raise ValueError(f"KL must be a declared target {KL_TARGETS}, got {kl_target!r}")
    n_fit = d0._integer("n_fit", n_fit, 2, 2 ** 32)
    n_audit = d0._integer("n_audit", n_audit, 2, 2 ** 32)
    rows = d0.sample_rows(world, d0.GENERATOR_DESIGN, n_fit, replicate=DESIGN_FIT)
    center, scale = _standardizer(rows)
    g0, h = _features(rows, center, scale)
    lam = _solve_lambda(g0, h, kl_target)
    fit_kl = float(_kl(g0, h, lam).mean())
    if abs(fit_kl - kl_target) > KL_TOLERANCE:
        raise ValueError(f"bisection missed KL target {kl_target}: fit gives {fit_kl!r}")
    audit_rows = d0.sample_rows(world, d0.GENERATOR_DESIGN, n_audit, replicate=DESIGN_AUDIT)
    audit = _kl(*_features(audit_rows, center, scale), lam)
    return Concept(
        world=world, kl_target=float(kl_target), lam=lam, center=center, scale=scale,
        n_fit=n_fit, fit_kl=fit_kl, fit_residual=fit_kl - kl_target, tolerance=KL_TOLERANCE,
        n_audit=n_audit, audit_kl=float(audit.mean()),
        audit_se=float(audit.std(ddof=1) / math.sqrt(n_audit)))


def oracle_probabilities(concept, x):
    """Generator-side: (p0, p1) arrays of P(Y = 1 | x) under the null and changed laws."""
    x = np.asarray(x, dtype=float)
    if x.ndim != 2 or x.shape[1] != d0.OBS_DIM or not np.isfinite(x).all():
        raise ValueError(f"x must be finite with shape (n, {d0.OBS_DIM}), got {x.shape}")
    g0, h = _features(x, concept.center, concept.scale)
    return _sigmoid(g0), _sigmoid(g0 + concept.lam * h)


def _uniforms(world, role, n, replicate):
    code = d0.ROLES.index(role)
    return d0._rng(world.seed, _LABEL_KEY, world.world_id, code, int(replicate)).random(n)


def sample_labeled(concept, role, n, *, replicate=0):
    """Learner-side null rows: X float64 (n, 64) and Y int64 (n,) in {0, 1}."""
    if role not in LABEL_ROLES:
        raise ValueError(f"no labels for role {role!r}, expected one of {LABEL_ROLES}")
    x = d0.sample_rows(concept.world, role, n, replicate=replicate)
    p0, _ = oracle_probabilities(concept, x)
    y = _uniforms(concept.world, role, len(x), replicate) < p0
    return x, y.astype(np.int64)


def sample_pair(concept, *, replicate=0):
    """Learner-side twins (X, Y_null), (X, Y_alt): same X, with Y changed from ONSET on."""
    _, source = d0._draw_source(concept.world, d0.ALT, d0.TICKS, replicate)
    x = d0._observe(concept.world, source)
    p0, p1 = oracle_probabilities(concept, x)
    uniforms = _uniforms(concept.world, d0.ALT, d0.TICKS, replicate)
    y_null = (uniforms < p0).astype(np.int64)
    y_alt = y_null.copy()
    y_alt[d0.ONSET:] = uniforms[d0.ONSET:] < p1[d0.ONSET:]
    return (x, y_null), (x.copy(), y_alt)
