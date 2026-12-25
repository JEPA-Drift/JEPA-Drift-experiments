"""Angular information: independent references, bounds, local limit, stability at both ends and explicit labels."""
import json
import math

import numpy as np
import pandas as pd
import pytest
from scipy.integrate import quad
from scipy.special import gammaln, hyp1f1, ndtr

from experiments import ia_day_angular_information as run
from experiments.pca_info_direction_transfer import retained_kl

WIDTHS, (WEAK, STRONG) = (2, 3, 20, 97), run.J_GRID


def mills(a):
    """Phi(a) / phi(a)."""
    return ndtr(a) * math.sqrt(2.0 * math.pi) * np.exp(0.5 * a * a)


@pytest.mark.parametrize("j", [run.SMALL_J, WEAK, STRONG, 2.0])
def test_circle_and_sphere_match_closed_form_densities(j):
    """K = 2 and K = 3 agree with other integration rules applied to the closed-form projected normal densities."""
    r = math.sqrt(2.0 * j)
    a = r * np.cos(2.0 * math.pi * np.arange(4096) / 4096)
    circle = math.exp(-j) * (1.0 + a * mills(a))
    expected = float(np.mean(circle * np.log(circle)))
    assert run.angular_information(2, j)["angular_kl_estimate"] == pytest.approx(expected, rel=1e-8)

    def integrand(t):
        b = r * t
        density = math.exp(-j) * math.sqrt(2.0 / math.pi) * (b + (1.0 + b * b) * mills(b))
        return 0.5 * density * math.log(density)

    expected = quad(integrand, -1.0, 1.0, epsabs=1e-13)[0]
    assert run.angular_information(3, j)["angular_kl_estimate"] == pytest.approx(expected, rel=1e-8)


@pytest.mark.parametrize("K", run.DIMENSIONS)
def test_density_ratio_matches_the_hypergeometric_form(K):
    """The radial integral equals its Kummer representation at both study widths."""
    cosine = np.array([-0.5, 0.0, 0.1, 0.5, 1.0])
    a = math.sqrt(2.0 * STRONG) * cosine
    mean_radius = math.sqrt(2.0) * math.exp(gammaln(0.5 * (K + 1)) - gammaln(0.5 * K))
    even, odd = hyp1f1(0.5 * K, 0.5, 0.5 * a * a), hyp1f1(0.5 * (K + 1), 1.5, 0.5 * a * a)
    expected = np.log(even + a * mean_radius * odd) - STRONG
    np.testing.assert_allclose(run.direction_log_ratio(K, STRONG, cosine)[0], expected, rtol=0, atol=1e-9)


@pytest.mark.parametrize("K", run.DIMENSIONS)
def test_estimate_agrees_with_monte_carlo(K):
    """The mean log ratio of sampled shifted directions lies within four standard errors of the quadrature."""
    rng, n = np.random.default_rng(5), 20000
    first = rng.standard_normal(n) + math.sqrt(2.0 * STRONG)
    cosine = first / np.sqrt(first * first + rng.chisquare(K - 1, n))
    values = run.direction_log_ratio(K, STRONG, cosine, nodes=100)[0]
    gap = values.mean() - run.angular_information(K, STRONG)["angular_kl_estimate"]
    assert abs(gap) < 4.0 * values.std(ddof=1) / math.sqrt(n)


@pytest.mark.parametrize("K", WIDTHS)
@pytest.mark.parametrize("j", [0.0, run.SMALL_J, WEAK, STRONG, 2.0])
def test_kl_is_nonnegative_and_below_raw(K, j):
    """The direction never gains information, and the two parts of the chain rule rebuild the raw KL."""
    row = run.angular_information(K, j)
    angular, error = row["angular_kl_estimate"], row["angular_kl_numerical_error"]
    shift = np.full((K, 1), math.sqrt(2.0 * j / K))
    assert retained_kl(np.eye(K), np.eye(K), shift)[0] == pytest.approx(row["raw_kl"], abs=1e-12)
    assert angular >= -error and row["radial_kl_given_direction_estimate"] >= -error
    assert angular <= j + error and abs(row["chain_rule_residual"]) <= error <= run.TOLERANCE * max(1.0, j)
    if j > 0.0:
        assert error < angular and angular + error < j


def test_local_limit_is_the_fisher_ratio():
    """The small-shift ratio meets the Fisher ratio up to a term of order J, and known values are recovered."""
    assert run.local_fisher_ratio(2) == pytest.approx(math.pi / 4.0)
    assert run.local_fisher_ratio(3) == pytest.approx(8.0 / (3.0 * math.pi))
    for K in WIDTHS:
        row = run.angular_information(K, run.SMALL_J)
        assert 0.0 < row["local_fisher_ratio"] - row["angular_over_raw"] < run.SMALL_J
    ratios = [run.local_fisher_ratio(K) for K in WIDTHS]
    assert (np.diff(ratios) > 0.0).all() and ratios[-1] < 1.0


@pytest.mark.parametrize("K", WIDTHS)
def test_zero_and_large_shifts_are_stable(K):
    """No shift gives no information; large shifts stay finite, ordered and below raw, tails included."""
    zero = run.angular_information(K, 0.0)
    assert abs(zero["angular_kl_estimate"]) < 1e-11 and math.isnan(zero["angular_over_raw"])
    ends = np.array([-1.0, 0.0, 1.0])
    np.testing.assert_allclose(run.direction_log_ratio(K, 0.0, ends)[0], 0.0, atol=1e-11)
    shifts = (STRONG, 50.0, 500.0, run.J_LIMIT)
    values = [run.angular_information(K, j)["angular_kl_estimate"] for j in shifts]
    assert np.isfinite(values).all() and (np.diff(values) > 0.0).all() and (np.array(values) < shifts).all()
    for j in shifts:
        log_ratio, mean_radius = run.direction_log_ratio(K, j, ends)
        assert np.isfinite(log_ratio).all() and (np.diff(log_ratio) > 0.0).all() and log_ratio[0] <= -j
        assert (mean_radius > 0.0).all() and (np.diff(mean_radius) > 0.0).all()


def test_second_doubling_resolves_the_narrow_angle_and_is_unused_on_the_study_grid():
    """The declared cells stop at the first doubling; the largest wide shift meets its 800-node review value."""
    assert {row["node_multiple"] for row in run.information_rows()} == {2}
    row = run.angular_information(97, run.J_LIMIT)
    assert row["node_multiple"] == run.MULTIPLES[-1] == 4
    assert row["angular_kl_estimate"] == pytest.approx(256.851219257, abs=1e-6)
    assert row["angular_kl_numerical_error"] <= run.TOLERANCE * run.J_LIMIT


def test_large_shift_on_the_circle_has_the_gaussian_limit():
    """A concentrated angle is nearly N(0, 1 / r^2), which fixes its KL to the uniform law."""
    r = math.sqrt(2.0 * run.J_LIMIT)
    expected = math.log(r) + 0.5 * math.log(2.0 * math.pi) - 0.5
    assert run.angular_information(2, run.J_LIMIT)["angular_kl_estimate"] == pytest.approx(expected, abs=1e-3)


def test_invalid_or_unresolved_cells_raise():
    """Bad inputs are refused and a rule that is too coarse is a numerical failure, not a result."""
    for K, j in ((1, STRONG), (20.0, STRONG), (20, -1.0), (20, math.nan), (20, 2.0 * run.J_LIMIT)):
        with pytest.raises(ValueError):
            run.angular_information(K, j)
    with pytest.raises(ArithmeticError):
        run.angular_information(97, 500.0, nodes=(8, 8))


def test_main_writes_labelled_rows_once(tmp_path):
    """Every declared cell is saved with separate raw, estimate, error and local fields; an old output is refused."""
    output = tmp_path / "run"
    assert run.main(["--output", str(output)]) == 0
    plan = json.loads((output / "DESIGN.json").read_text())
    assert plan["stage"] == "IA_DAY_Z1_ANGULAR_INFORMATION" and plan["angular_kl"]["method"] == run.ESTIMATE
    table = pd.read_csv(output / "ANGULAR_INFORMATION.csv")
    assert list(zip(table["K"], table["shift"])) == [(K, name) for K in (20, 97) for name, _ in run.SHIFTS]
    np.testing.assert_allclose(table["raw_kl"], 2 * [0.0, 1e-4, 0.05, 0.22314], rtol=0, atol=1e-5)
    fields = {"angular_kl_estimate", "angular_kl_numerical_error", "angular_over_raw", "local_fisher_ratio"}
    assert fields <= set(table.columns)
    assert set(table["estimate_method"]) == {run.ESTIMATE} and "NOT_LEARNED" in run.ESTIMATE
    assert set(table["error_meaning"]) == {run.ERROR} and "NOT_A_RIGOROUS_BOUND" in run.ERROR
    assert set(table["reading"]) == {run.READING} and "NO_DELAY" in run.READING
    finite = table[table["raw_kl"] > 0.0]
    assert (finite["angular_over_raw"] < 1.0).all()
    assert table.loc[table["shift"] == "ZERO", "angular_over_raw"].isna().all()
    with pytest.raises(SystemExit):
        run.main(["--output", str(output)])
