"""IA-day Z1: finite-shift KL kept by the direction of one whitened Gaussian row once its radius is dropped.

Model: one row Y ~ N(theta, I_K) against N(0, I_K) in known whitened units, theta fixed, raw KL J = |theta|^2 / 2.
Channel: the direction U = Y / |Y| alone. Its density ratio to the uniform null depends on t = cos(U, theta) only:
f(t) = exp(-J) E[exp(r t R)] with r = |theta| and R ~ chi_K.
Estimate: Gauss-Legendre quadrature over the angle and the radius. It is a numerical value, neither a closed form nor
a learned density ratio; its error field is the largest observed discrepancy, not a rigorous bound.
Both rules are doubled once, and once more only if a check fails; a cell that is still unresolved raises.
Checks: J = KL(direction) + E KL(radius | direction), and the small-shift limit KL(direction) / J -> E[R]^2 / K.
Reading: information of one draw of a fixed distribution. It sets no monitor, attained risk or delay.
"""
import argparse
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import gammaln

from experiments.pca_info_direction_run import DIMENSIONS, J_GRID
from jepadrift.pipelines import save_fair_csv

SMALL_J, J_LIMIT = 1e-4, 1e4
SHIFTS = (("ZERO", 0.0), ("SMALL_SHIFT_LIMIT", SMALL_J), ("WEAK", J_GRID[0]), ("STRONG", J_GRID[1]))
NODES, REACH, TOLERANCE = (200, 200), 12.0, 1e-9
MULTIPLES = (2, 4)
ESTIMATE = "GAUSS_LEGENDRE_QUADRATURE_NOT_CLOSED_FORM_NOT_LEARNED"
ERROR = "LARGEST_OF_NODE_DOUBLING_CHAIN_RULE_AND_MASS_DISCREPANCIES_NOT_A_RIGOROUS_BOUND"
READING = "SINGLE_DRAW_FIXED_DISTRIBUTION_INFORMATION_NO_MONITOR_NO_DELAY"
ACCESS = "KNOWN NULL WHITENING, SHIFT DIRECTION AND J; NO DATA IS READ"


@lru_cache(maxsize=None)
def _rule(n):
    """Gauss-Legendre nodes and weights on [-1, 1]."""
    return np.polynomial.legendre.leggauss(n)


def _check(K, j):
    if not isinstance(K, int) or K < 2 or not 0.0 <= j <= J_LIMIT:
        raise ValueError(f"need an integer K >= 2 and 0 <= J <= {J_LIMIT}, got {K!r} and {j!r}")


def local_fisher_ratio(K):
    """Fisher information on the shift kept by the direction at zero shift, over the raw one: E[R]^2 / K."""
    _check(K, 0.0)
    return math.exp(math.log(2.0 / K) + 2.0 * float(gammaln(0.5 * (K + 1)) - gammaln(0.5 * K)))


def direction_log_ratio(K, j, cosine, nodes=2 * NODES[1]):
    """(log f(t), E[R | t] under the shift), both (m,), at cosines t (m,) between the direction and the shift.

    The integrand rho^(K-1) exp(-rho^2 / 2 + a rho), a = r t, is scaled by its value at its mode. Its log is concave
    with curvature at least one, so the integrand beyond REACH from the mode is below exp(-REACH^2 / 2) of the peak.
    """
    _check(K, j)
    a = math.sqrt(2.0 * j) * np.asarray(cosine, dtype=float)
    larger = 0.5 * (np.abs(a) + np.hypot(a, 2.0 * math.sqrt(K - 1)))
    mode = np.where(a > 0.0, larger, (K - 1) / larger)
    lower = np.maximum(mode - REACH, 0.0)
    half, (x, weights) = 0.5 * (mode + REACH - lower), _rule(nodes)
    radius = lower[:, None] + half[:, None] * (1.0 + x)
    step = radius - mode[:, None]
    relative = step / mode[:, None]
    mass = half[:, None] * weights * np.exp((K - 1) * (np.log1p(relative) - relative) - 0.5 * step * step)
    total = mass.sum(axis=1)
    log_norm = (0.5 * K - 1.0) * math.log(2.0) + float(gammaln(0.5 * K))
    peak = (K - 1) * np.log(mode) + mode * (a - 0.5 * mode)
    return peak - j + np.log(total) - log_norm, (mass * radius).sum(axis=1) / total


def _integrals(K, j, nodes):
    """(KL of the direction, mean KL of the radius given the direction, largest mass error) on one pair of rules."""
    x, weights = _rule(nodes[0])
    angle = 0.5 * math.pi * (1.0 + x)
    cosine = np.cos(angle)
    log_ratio, mean_radius = direction_log_ratio(K, j, cosine, nodes[1])
    log_constant = float(gammaln(0.5 * K) - gammaln(0.5 * (K - 1))) - 0.5 * math.log(math.pi)
    log_null = log_constant + (K - 2) * np.log(np.sin(angle))
    null = 0.5 * math.pi * weights * np.exp(log_null)
    shifted = 0.5 * math.pi * weights * np.exp(log_null + log_ratio)
    angular = float(np.sum(shifted * log_ratio - shifted + null))
    radial = float(np.sum(shifted * (math.sqrt(2.0 * j) * cosine * mean_radius - log_ratio - j)))
    return angular, radial, float(max(abs(null.sum() - 1.0), abs(shifted.sum() - 1.0)))


def angular_information(K, j, nodes=NODES):
    """One row of raw, angular and conditional radial KL in nats per draw; an unresolved integral raises."""
    _check(K, j)
    coarse = _integrals(K, j, nodes)[0]
    for multiple in MULTIPLES:
        angular, radial, mass_error = _integrals(K, j, tuple(multiple * n for n in nodes))
        residual = j - angular - radial
        error = max(abs(angular - coarse), abs(residual), mass_error)
        if error <= TOLERANCE * max(1.0, j):
            break
        coarse = angular
    else:
        raise ArithmeticError(f"quadrature unresolved at K={K}, J={j}: discrepancy {error}")
    return dict(
        K=K, raw_kl=j, shift_norm=math.sqrt(2.0 * j), angular_kl_estimate=angular, angular_kl_numerical_error=error,
        radial_kl_given_direction_estimate=radial, chain_rule_residual=residual, mass_error=mass_error,
        angular_over_raw=angular / j if j > 0.0 else math.nan, local_fisher_ratio=local_fisher_ratio(K),
        node_multiple=multiple)


def information_rows():
    """One labelled row per dimension and declared shift."""
    return [dict(shift=name, **angular_information(K, j), estimate_method=ESTIMATE, error_meaning=ERROR,
                 reading=READING, access=ACCESS)
            for K in DIMENSIONS for name, j in SHIFTS]


def design_record():
    """JSON-ready plan, written before the table."""
    return dict(
        stage="IA_DAY_Z1_ANGULAR_INFORMATION", status="EXPLORATORY_DIAGNOSTIC", dimensions=DIMENSIONS,
        shifts=dict(SHIFTS), units="NATS PER DRAW", numpy=np.__version__, access=ACCESS, reading=READING,
        model="ONE N(THETA, I_K) ROW AGAINST N(0, I_K), THETA FIXED AND KNOWN; ONLY THE DIRECTION Y / |Y| IS KEPT",
        raw_kl="CLOSED FORM |THETA|^2 / 2",
        angular_kl=dict(
            method=ESTIMATE, error=ERROR, nodes=NODES, node_multiples=MULTIPLES, reach=REACH, tolerance=TOLERANCE,
            reported="VALUE AT THE FIRST NODE MULTIPLE THAT PASSES EVERY CHECK, SAVED AS NODE_MULTIPLE",
            convergence_limit="STOPS AT THE LAST MULTIPLE; AN ERROR ABOVE TOLERANCE * MAX(1, J) THERE RAISES"),
        local_fisher_ratio="E[CHI_K]^2 / K; ZERO-SHIFT LIMIT OF ANGULAR OVER RAW KL, NOT A FINITE-SHIFT VALUE",
        zero_shift="ANGULAR OVER RAW KL IS UNDEFINED AND SAVED AS NAN")


def main(argv=None):
    """Command-line entry point: write the plan and the table to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day KL kept by the direction of a shifted Gaussian row.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("need a new output directory")
    args.output.mkdir(parents=True)
    (args.output / "DESIGN.json").write_text(json.dumps(design_record(), indent=2, sort_keys=True) + "\n")
    save_fair_csv(pd.DataFrame(information_rows()), args.output / "ANGULAR_INFORMATION.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
