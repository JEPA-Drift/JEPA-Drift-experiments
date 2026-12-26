"""L10 observed-X Bayes risk of four shared-latent logistic tasks in the linear pilot world.

CLI: python -m experiments.dec26_l4_l10 --output CSV [--smoke]

Tasks: fixed here, before any row is drawn. Each has one unit direction in factor space and
P(Y = 1 | z) = expit(SLOPE * direction @ z + INTERCEPT). Labels are never drawn.

Access: the observed-X rule reads observed rows with the generator loadings and noise scale. It
is a known-generator benchmark, not a learner. True factors enter only true_factors,
latent_log_proba and privileged_risk. The Gaussian posterior holds in the linear cell only, so
a nonlinear world raises.

Posterior: z | x has precision I + L' D^-1 L. Each task needs only the one-dimensional
projection on its direction, which Gauss-Hermite quadrature integrates in log space.

Risks: BAYES_RISK rows hold the mean expected log loss in nats, which is the Bernoulli entropy,
and the mean expected Brier score p (1 - p), for one access each. PAIRED_REGRET rows hold the
mean KL(latent || observed) on the same rows. It is the difference of the two Bayes log losses
in expectation only, not in a finite sample. Scores follow T0 row_scores without its clipping.

Table: one row per task and record, aggregates only. quadrature_order 0 means a closed form. The
max_change columns are the largest absolute probability changes between successive orders. Smoke
rows are a prefix of the primary rows, so the two runs are not independent.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import logsumexp

from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_data import (
    _NOISE_SD, DIAG, LINEAR_SHARED, N_FACTORS, _draw_source, _integer, make_world, sample_rows)
from experiments.masked_night_heads import _matrix
from experiments.masked_night_reconstruction import array_sha256

SLOPE, INTERCEPT = 1.5, 0.0
DIRECTIONS = tuple(map(tuple, np.eye(N_FACTORS).tolist()))
TASKS = tuple(f"FACTOR_{number}" for number in range(N_FACTORS))
REPLICATE, ROWS = 50_000, {"PRIMARY": 16_384, "SMOKE": 512}
ORDERS, TOLERANCE = (16, 32, 64), 1e-10
CHANGES = tuple(f"max_change_{low}_{high}" for low, high in zip(ORDERS, ORDERS[1:]))
SCOPE = "KNOWN_GENERATOR_BENCHMARK"
BAYES_RISK, PAIRED_REGRET = "BAYES_RISK", "PAIRED_REGRET"
OBSERVED_X, PRIVILEGED_LATENT = "OBSERVED_X", "PRIVILEGED_LATENT"
OBSERVED_VS_LATENT = "OBSERVED_X_VS_PRIVILEGED_LATENT"
COLUMNS = (
    "profile", "scope", "cell", "seed", "world_id", "role", "replicate", "n_rows", "n_labels",
    "setup_sha256", "loadings_sha256", "x_sha256", "factors_sha256", "record", "access", "task",
    "direction", "slope", "intercept", "quadrature_order", "bayes_log_loss", "bayes_brier",
    "log_loss_regret", *CHANGES)


def projected_posterior(x, loadings, noise_sd, directions):
    """Posterior mean (t, n) and variance (t,) of directions (t, k) @ z given x, z ~ N(0, I)."""
    x, loadings = _matrix("x", x), _matrix("loadings", loadings)
    directions, noise_sd = _matrix("directions", directions), np.asarray(noise_sd, dtype=float)
    d, k = loadings.shape
    if x.shape[1] != d or noise_sd.shape != (d,) or directions.shape[1] != k:
        raise ValueError(f"shapes do not match loadings {loadings.shape}: x {x.shape}, "
                         f"noise_sd {noise_sd.shape}, directions {directions.shape}")
    if not (np.isfinite(noise_sd) & (noise_sd > 0.0)).all():
        raise ValueError("noise_sd must be finite and positive")
    whitened = loadings / noise_sd[:, None]
    factor = np.linalg.cholesky(np.eye(k) + whitened.T @ whitened)
    projection = np.linalg.solve(factor, directions.T)
    scores = np.linalg.solve(factor, whitened.T @ (x / noise_sd).T)
    return projection.T @ scores, (projection ** 2).sum(axis=0)


def _log_bernoulli(logits):
    return np.stack([-np.logaddexp(0.0, logits), -np.logaddexp(0.0, -logits)])


def logistic_normal(mean, variance, order):
    """log P(Y = 0), log P(Y = 1) as (2, t, n) for logits N(mean (t, n), variance (t,))."""
    mean, variance = _matrix("mean", mean), np.asarray(variance, dtype=float)
    if variance.shape != mean.shape[:1]:
        raise ValueError(f"variance must have shape {mean.shape[:1]}, got {variance.shape}")
    if not (np.isfinite(variance) & (variance >= 0.0)).all():
        raise ValueError("variance must be finite and nonnegative")
    nodes, weights = np.polynomial.hermite.hermgauss(_integer("order", order, 1, 101))
    # ponytail: all rows and nodes share one array, 70 MB at 16,384 rows; chunk if rows grow.
    logits = mean[..., None] + np.sqrt(2.0 * variance)[:, None, None] * nodes
    return logsumexp(_log_bernoulli(logits) + np.log(weights / weights.sum()), axis=-1)


def observed_log_proba(world, x, order=ORDERS[-1]):
    """log P(Y = y | x) of every task as (2, 4, n), from observed rows x (n, 64)."""
    if world.nonlinear:
        raise ValueError(f"the posterior needs a {LINEAR_SHARED} world, got {world.kind}")
    mean, variance = projected_posterior(x, world.loadings, _NOISE_SD, DIRECTIONS)
    return logistic_normal(SLOPE * mean + INTERCEPT, SLOPE ** 2 * variance, order)


def observed_probabilities(world, x, order=ORDERS[-1]):
    """Reusable observed-X Bayes rule P(Y = 1 | x), (4, n), from observed rows x (n, 64)."""
    return np.exp(observed_log_proba(world, x, order)[1])


def true_factors(world, n):
    """Privileged: latent factors (n, 4) behind the audit rows of sample_rows."""
    return np.ascontiguousarray(_draw_source(world, DIAG, n, REPLICATE)[0])


def latent_log_proba(latent):
    """Privileged: log P(Y = y | z) of every task as (2, 4, n), from true factors (n, 4)."""
    latent = _matrix("latent", latent)
    if latent.shape[1] != N_FACTORS:
        raise ValueError(f"latent must have {N_FACTORS} columns, got {latent.shape[1]}")
    return _log_bernoulli(SLOPE * np.array(DIRECTIONS) @ latent.T + INTERCEPT)


def expected_scores(truth, forecast):
    """Expected log loss in nats and Brier score of forecast for Y ~ truth, both log (2, ...)."""
    p, q = np.exp(truth), np.exp(forecast)
    return -(p * forecast).sum(axis=0), p[0] * q[1] ** 2 + p[1] * q[0] ** 2


def log_loss_regret(truth, forecast):
    """KL(truth || forecast) in nats as a sum of nonnegative terms, so small values survive.

    Log ratios above one use exp(forecast) directly, so finite log probabilities never overflow.
    """
    ratio, p = forecast - truth, np.exp(truth)
    near = p * (np.expm1(np.minimum(ratio, 1.0)) - ratio)
    far = np.exp(forecast) - p * (1.0 + ratio)
    return np.where(ratio > 1.0, far, near).sum(axis=0)


def observed_risk(world, x):
    """Finest-order log probabilities and per-task risk fields, from observed rows only."""
    by_order = np.stack([observed_log_proba(world, x, order) for order in ORDERS])
    p = np.exp(by_order[:, 1])
    changes = np.abs(np.diff(p, axis=0)).max(axis=-1)
    if not np.isfinite(p).all() or not (changes[-1] <= TOLERANCE).all():
        raise ArithmeticError(f"quadrature did not converge, {CHANGES}: {changes.tolist()}")
    log_loss, brier = expected_scores(by_order[-1], by_order[-1])
    return by_order[-1], {"bayes_log_loss": log_loss.mean(axis=-1),
                          "bayes_brier": brier.mean(axis=-1), **dict(zip(CHANGES, changes))}


def privileged_risk(latent, forecast):
    """Per-task latent Bayes risk fields, then the paired regret fields of forecast."""
    truth = latent_log_proba(latent)
    log_loss, brier = expected_scores(truth, truth)
    regret = log_loss_regret(truth, forecast)
    return ({"bayes_log_loss": log_loss.mean(axis=-1), "bayes_brier": brier.mean(axis=-1)},
            {"log_loss_regret": regret.mean(axis=-1)})


def setup_payload():
    """Every fixed choice of the audit, as JSON types."""
    return {"scope": SCOPE, "cell": LINEAR_SHARED, "seed": PROTOCOL.seed,
            "world_id": PROTOCOL.pilot.world_id, "role": DIAG, "replicate": REPLICATE,
            "rows": ROWS, "tasks": TASKS, "directions": DIRECTIONS, "slope": SLOPE,
            "intercept": INTERCEPT, "orders": ORDERS, "tolerance": TOLERANCE,
            "noise_sd": _NOISE_SD.tolist()}


def run(profile):
    """Aggregate table of one ROWS profile, three records per task."""
    n, setup = ROWS[profile], json.dumps(setup_payload(), sort_keys=True)
    print(f"setup={setup}", flush=True)
    world = make_world(PROTOCOL.seed, PROTOCOL.pilot.world_id)
    x = sample_rows(world, DIAG, n, replicate=REPLICATE)
    forecast, observed = observed_risk(world, x)
    latent = true_factors(world, n)
    privileged, regret = privileged_risk(latent, forecast)
    identity = {
        "profile": profile, "scope": SCOPE, "cell": world.kind, "seed": world.seed,
        "world_id": world.world_id, "role": DIAG, "replicate": REPLICATE, "n_rows": n,
        "n_labels": 0, "setup_sha256": e0._sha256(setup.encode()),
        "loadings_sha256": array_sha256(world.loadings), "x_sha256": array_sha256(x),
        "slope": SLOPE, "intercept": INTERCEPT}
    factors = {"factors_sha256": array_sha256(latent)}
    records = (
        ({"record": BAYES_RISK, "access": OBSERVED_X, "quadrature_order": ORDERS[-1]}, observed),
        ({"record": BAYES_RISK, "access": PRIVILEGED_LATENT, "quadrature_order": 0, **factors},
         privileged),
        ({"record": PAIRED_REGRET, "access": OBSERVED_VS_LATENT,
          "quadrature_order": ORDERS[-1], **factors}, regret))
    rows = [{**identity, **labels, "task": task, "direction": "/".join(map(str, direction)),
             **{name: values[number] for name, values in fields.items()}}
            for number, (task, direction) in enumerate(zip(TASKS, DIRECTIONS))
            for labels, fields in records]
    return pd.DataFrame(rows, columns=list(COLUMNS))


def main(argv=None):
    """Publish one audit table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L10 observed-X Bayes risk audit")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="bounded prefix of the audit rows")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table = run("SMOKE" if args.smoke else "PRIMARY")
    digest = e0.publish(table, args.output)
    print(f"numpy={np.__version__} {args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
