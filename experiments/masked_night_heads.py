"""Y1 equal-budget downstream heads: logistic and width-32 probes of Y on frozen features.

Shapes, with d feature columns (raw X has d = 64):
sample_head_rows(concept, *, replicate=0) -> (x (8192, 64), y (8192,)), (x (2048, 64), y (2048,)).
fit_head(kind, train (8192, d), y_train (8192,), dev (2048, d), y_dev (2048,), *, train_role,
         dev_role, budget, seed, world_id) -> HeadResult.
predict_proba(head, x (n, d)) -> float64 (n,) in [EPSILON, 1 - EPSILON].
row_scores(p (n,), y (n,)) -> log loss (n,), Brier (n,); score(p, y) -> Score with their means.

Access: every representation, raw X included, uses fit_head with the whole HEAD_TRAIN draw and
all HEAD_DEV rows. Scaling and weights are fitted on the first budget HEAD_TRAIN rows only, and
HEAD_DEV only selects. Roles are declared by the caller; arrays cannot prove them. Equal
labels_sha256 shows that two results at one budget used the same label sequences.

Objective: mean Bernoulli log loss of unclipped logits plus 0.5 * l2 * (sum of squared weights),
with free biases. Columns constant on the fit rows get gain 0, and active_dim counts the others.
Only predicted probabilities are clipped, and n_clipped counts those at or beyond a bound.

Status: a logistic candidate is COMPLETE when L-BFGS-B succeeds with every gradient entry within
GRADIENT_TOLERANCE. A nonlinear candidate is COMPLETE when its fixed number of full-batch Adam
steps ended finite; that is a budget, not convergence, and gradient_max shows what remains. One
incomplete candidate leaves the result without a head, so no representation gets a smaller
grid. Malformed, nonfinite or single-class inputs raise ValueError.

Selection: lowest HEAD_DEV log loss, ties keeping the stronger l2. dev_score is that selection
score and so is optimistic; evaluate on other rows.

TREE has no implementation here: the runtime lacks sklearn, xgboost, lightgbm and catboost, so
fit_head validates its inputs and returns status UNAVAILABLE, never a substitute.

Seeds: initial weights use seed domain 9, keyed by seed and world_id, and are shared by all
candidates and budgets of one input dimension. No global RNG is read or changed.
"""
import hashlib
import math
from dataclasses import dataclass
from typing import Optional

import numpy as np
import torch
from scipy.optimize import minimize
from scipy.special import expit

from experiments import masked_night_conditional_data as y0
from experiments.masked_night_data import HEAD_DEV, HEAD_TRAIN, _integer, _rng

LOGISTIC, NONLINEAR, TREE = "LOGISTIC", "NONLINEAR", "TREE"
KINDS = (LOGISTIC, NONLINEAR, TREE)
COMPLETE, UNAVAILABLE = "COMPLETE", "UNAVAILABLE"
INCOMPLETE_SOLVER, INCOMPLETE_NONFINITE = "INCOMPLETE_SOLVER", "INCOMPLETE_NONFINITE"
BUDGETS = y0.HEAD_TRAIN_BUDGETS
TRAIN_ROWS, DEV_ROWS = max(BUDGETS), 2048
EPSILON, GRADIENT_TOLERANCE, CONSTANT_TOLERANCE = 1e-6, 1e-6, 1e-9

_HEAD_INIT_KEY = 9


@dataclass(frozen=True)
class HeadRecipe:
    """One fixed candidate; width and learning_rate stay None for the logistic head."""
    kind: str
    l2: float
    iterations: int
    width: Optional[int] = None
    learning_rate: Optional[float] = None


CANDIDATES = {
    LOGISTIC: tuple(HeadRecipe(LOGISTIC, l2, 1000) for l2 in (1.0, 1e-1, 1e-2, 1e-3, 1e-4)),
    NONLINEAR: tuple(HeadRecipe(NONLINEAR, l2, 500, 32, 1e-2) for l2 in (1e-1, 3e-2, 1e-2, 1e-3))}


@dataclass(frozen=True)
class Score:
    """Mean log loss in nats and mean Brier score, with the clipped row count."""
    log_loss: float
    brier: float
    n_rows: int
    n_clipped: int


@dataclass(frozen=True, eq=False)
class Head:
    """Frozen HEAD_TRAIN scaling and weights of one fitted candidate."""
    recipe: HeadRecipe
    center: np.ndarray
    gain: np.ndarray
    parameters: tuple


@dataclass(frozen=True)
class Candidate:
    """Solver outcome of one recipe; dev_score is None unless status is COMPLETE."""
    recipe: HeadRecipe
    status: str
    iterations: int
    objective: float
    gradient_max: float
    dev_score: Optional[Score]


@dataclass(frozen=True, eq=False)
class HeadResult:
    """Outcome of one kind and budget; the last four fields are None unless COMPLETE."""
    status: str
    kind: str
    budget: int
    input_dim: int
    active_dim: int
    train_counts: tuple
    dev_counts: tuple
    labels_sha256: str
    candidates: tuple
    selected: Optional[HeadRecipe] = None
    head: Optional[Head] = None
    train_score: Optional[Score] = None
    dev_score: Optional[Score] = None


def _finite(*arrays):
    return all(np.isfinite(array).all() for array in arrays)


def _frozen(array):
    array = np.array(array, dtype=np.float64)
    array.setflags(write=False)
    return array


def _matrix(name, x):
    x = np.asarray(x)
    if x.ndim != 2 or 0 in x.shape or x.dtype.kind not in "fiu":
        raise ValueError(f"{name} must be a nonempty real matrix, got {x.dtype} {x.shape}")
    x = x.astype(np.float64)
    if not _finite(x):
        raise ValueError(f"{name} must be finite")
    return x


def _labels(name, y, n):
    y = np.asarray(y)
    if y.shape != (n,) or y.dtype.kind not in "biu" or not np.isin(y, (0, 1)).all():
        raise ValueError(f"{name} labels must be {n} integers in {{0, 1}}")
    return y.astype(np.int64)


def _class_counts(name, y):
    counts = tuple(np.bincount(y, minlength=2).tolist())
    if 0 in counts:
        raise ValueError(f"{name} labels need both classes, got counts {counts}")
    return counts


def _scaler(x):
    with np.errstate(over="ignore", invalid="ignore"):
        center, scale = x.mean(axis=0), x.std(axis=0)
        active = scale > CONSTANT_TOLERANCE * np.abs(x).max(axis=0)
        gain = np.divide(1.0, scale, out=np.zeros_like(scale), where=active)
    if not _finite(center, scale, gain):
        raise ValueError("feature magnitudes overflow when standardized")
    return _frozen(center), _frozen(gain)


def _standardize(x, center, gain):
    with np.errstate(over="ignore", invalid="ignore"):
        z = (x - center) * gain
    if not _finite(z):
        raise ValueError("feature magnitudes overflow when standardized")
    return z


def _logistic_objective(theta, z, y, l2):
    weights, logit = theta[:-1], z @ theta[:-1] + theta[-1]
    residual = expit(logit) - y
    value = (np.logaddexp(0.0, logit) - y * logit).mean() + 0.5 * l2 * (weights @ weights)
    return value, np.append(z.T @ residual / len(y) + l2 * weights, residual.mean())


def _fit_logistic(z, y, recipe):
    result = minimize(
        _logistic_objective, np.zeros(z.shape[1] + 1), args=(z, y, recipe.l2), jac=True,
        method="L-BFGS-B",
        options={"maxiter": recipe.iterations, "gtol": GRADIENT_TOLERANCE, "ftol": 0.0})
    parameters = result.x[:-1], result.x[-1]
    gradient_max = float(np.abs(result.jac).max())
    converged = result.success and gradient_max <= GRADIENT_TOLERANCE
    status = COMPLETE if converged else INCOMPLETE_SOLVER
    if not _finite(result.fun, *parameters, gradient_max):
        status = INCOMPLETE_NONFINITE
    return status, parameters, int(result.nit), float(result.fun), gradient_max


def _initial_weights(d, width, rng):
    return (rng.standard_normal((d, width)) / math.sqrt(d), rng.standard_normal(width),
            rng.standard_normal(width) / math.sqrt(width), np.zeros(()))


def _fit_nonlinear(z, y, recipe, rng):
    z, y = torch.from_numpy(z), torch.from_numpy(y.astype(np.float64))
    parameters = [torch.tensor(array, requires_grad=True)
                  for array in _initial_weights(z.shape[1], recipe.width, rng)]
    hidden_weights, hidden_bias, weights, bias = parameters

    def objective():
        logit = torch.tanh(z @ hidden_weights + hidden_bias) @ weights + bias
        penalty = hidden_weights.square().sum() + weights.square().sum()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(logit, y)
        return loss + 0.5 * recipe.l2 * penalty

    with torch.enable_grad():
        optimizer = torch.optim.Adam(parameters, lr=recipe.learning_rate)
        # ponytail: full-batch steps suit 8192 rows; add minibatches if the budgets grow.
        for _ in range(recipe.iterations):
            optimizer.zero_grad()
            objective().backward()
            optimizer.step()
        optimizer.zero_grad()
        value = objective()
        value.backward()
    gradients = [parameter.grad.abs().max().item() for parameter in parameters]
    arrays = tuple(parameter.detach().numpy() for parameter in parameters)
    status = COMPLETE if _finite(value.item(), gradients, *arrays) else INCOMPLETE_NONFINITE
    return status, arrays, recipe.iterations, value.item(), max(gradients)


def sample_head_rows(concept, *, replicate=0):
    """Largest HEAD_TRAIN draw and the fixed HEAD_DEV draw from Y0, each as (x, y)."""
    return (y0.sample_labeled(concept, HEAD_TRAIN, TRAIN_ROWS, replicate=replicate),
            y0.sample_labeled(concept, HEAD_DEV, DEV_ROWS, replicate=replicate))


def predict_proba(head, x):
    """P(Y = 1 | x) for each row of x, clipped to [EPSILON, 1 - EPSILON]."""
    x = _matrix("x", x)
    if x.shape[1] != head.center.size:
        raise ValueError(f"x must have {head.center.size} columns, got {x.shape[1]}")
    z = _standardize(x, head.center, head.gain)
    *hidden, weights, bias = head.parameters
    if hidden:
        z = np.tanh(z @ hidden[0] + hidden[1])
    p = np.clip(expit(z @ weights + bias), EPSILON, 1.0 - EPSILON)
    if not _finite(p):
        raise ValueError("predictions are not finite")
    return p


def row_scores(p, y):
    """Log loss in nats and Brier score of each row, with p clipped at EPSILON."""
    p = np.asarray(p, dtype=np.float64)
    if p.ndim != 1 or not p.size or not ((p >= 0.0) & (p <= 1.0)).all():
        raise ValueError("p must be a nonempty vector of probabilities")
    y, p = _labels("score", y, len(p)), np.clip(p, EPSILON, 1.0 - EPSILON)
    return -np.where(y == 1, np.log(p), np.log1p(-p)), (p - y) ** 2


def score(p, y):
    """Mean row scores, counting the probabilities at or beyond a clipping bound."""
    log_loss, brier = row_scores(p, y)
    p = np.asarray(p)
    n_clipped = int(((p <= EPSILON) | (p >= 1.0 - EPSILON)).sum())
    return Score(float(log_loss.mean()), float(brier.mean()), len(p), n_clipped)


def fit_head(kind, train, y_train, dev, y_dev, *, train_role, dev_role, budget, seed, world_id):
    """Fit every candidate on a HEAD_TRAIN prefix and select one by HEAD_DEV log loss."""
    if kind not in KINDS:
        raise ValueError(f"unknown head {kind!r}, expected one of {KINDS}")
    if (train_role, dev_role) != (HEAD_TRAIN, HEAD_DEV):
        raise ValueError(f"roles must be {HEAD_TRAIN} and {HEAD_DEV}, "
                         f"got {train_role!r} and {dev_role!r}")
    if _integer("budget", budget, 1, TRAIN_ROWS + 1) not in BUDGETS:
        raise ValueError(f"budget must be one of {BUDGETS}, got {budget}")
    seed = _integer("seed", seed, 0, 2 ** 64)
    world_id = _integer("world_id", world_id, 0, 2 ** 32)
    if np.shares_memory(np.asarray(train), np.asarray(dev)):
        raise ValueError(f"{HEAD_TRAIN} and {HEAD_DEV} must be independent arrays")
    train, dev = _matrix(HEAD_TRAIN, train), _matrix(HEAD_DEV, dev)
    d = train.shape[1]
    if (train.shape, dev.shape) != ((TRAIN_ROWS, d), (DEV_ROWS, d)):
        raise ValueError(f"expected {TRAIN_ROWS} {HEAD_TRAIN} and {DEV_ROWS} {HEAD_DEV} rows of "
                         f"equal width, got {train.shape} and {dev.shape}")
    y_fit = _labels(HEAD_TRAIN, y_train, TRAIN_ROWS)[:budget]
    y_dev = _labels(HEAD_DEV, y_dev, DEV_ROWS)
    counts = _class_counts(HEAD_TRAIN, y_fit), _class_counts(HEAD_DEV, y_dev)
    center, gain = _scaler(train[:budget])
    z = _standardize(train[:budget], center, gain)
    candidates, heads = [], []
    for recipe in CANDIDATES.get(kind, ()):
        if kind == LOGISTIC:
            outcome = _fit_logistic(z, y_fit, recipe)
        else:
            rng = _rng(seed, _HEAD_INIT_KEY, world_id)
            outcome = _fit_nonlinear(z, y_fit, recipe, rng)
        status, parameters, *diagnostics = outcome
        head = Head(recipe, center, gain, tuple(map(_frozen, parameters)))
        complete = status == COMPLETE
        dev_score = score(predict_proba(head, dev), y_dev) if complete else None
        candidates.append(Candidate(recipe, status, *diagnostics, dev_score))
        heads.append(head)
    failures = [c.status for c in candidates if c.status != COMPLETE]
    status = UNAVAILABLE if kind == TREE else (failures or [COMPLETE])[0]
    digest = hashlib.sha256(y_fit.tobytes() + y_dev.tobytes()).hexdigest()
    fields = (status, kind, int(budget), d, int((gain > 0.0).sum()), *counts, digest,
              tuple(candidates))
    if status != COMPLETE:
        return HeadResult(*fields)
    best = min(range(len(candidates)), key=lambda i: candidates[i].dev_score.log_loss)
    head = heads[best]
    train_score = score(predict_proba(head, train[:budget]), y_fit)
    return HeadResult(*fields, head.recipe, head, train_score, candidates[best].dev_score)
