import itertools
import math
import re

import numpy as np
import pytest
from scipy.stats import binom


def exhaustive_supremum(path, min_gap, breaks):
    n = len(path) - 1
    best = -math.inf
    total = path[-1] - path[0]
    baseline = float(total @ total)
    for cuts in itertools.combinations(range(1, n), breaks):
        endpoints = (0, *cuts, n)
        spans = tuple(zip(endpoints, endpoints[1:]))
        if all(right - left >= min_gap for left, right in spans):
            value = math.fsum(
                float(np.square(path[right] - path[left]).sum()) * n / (right - left)
                for left, right in spans
            )
            best = max(best, value - baseline)
    return best


def seed_path(n, q, replicate=0):
    sequence = np.random.SeedSequence([42, 32, 22, 4, 100 + q, replicate])
    innovations = np.random.Generator(np.random.PCG64(sequence)).standard_normal((n, q))
    return np.vstack((np.zeros(q), np.cumsum(innovations, axis=0))) / math.sqrt(n)


def test_wiener_fixture_keys_and_path_normalization():
    from experiments import native_reference_qp_wiener as wiener

    result = wiener.wiener_path((4, 102, 3), 16, 2)
    np.testing.assert_array_equal(result, seed_path(16, 2, replicate=3))
    wiener.wiener_path((4, 102, 4), 16, 2)
    np.testing.assert_array_equal(result, wiener.wiener_path((4, 102, 3), 16, 2))
    assert not np.array_equal(result, wiener.wiener_path((4, 102, 4), 16, 2))


@pytest.mark.parametrize("key", ((4, 102, True), (4, 102, -1), (4, 102, 2**32), (4, 102, 1.0),
                                 (4, 102, 1, 0), (4, 202, 1), (4, 202, 1, 5), (5, 102, 1)))
def test_wiener_rejects_ambiguous_entropy_keys(key):
    from experiments import native_reference_qp_wiener as wiener

    with pytest.raises(ValueError):
        wiener.wiener_path(key, 16, 2)


@pytest.mark.parametrize("n,min_gap", ((2, 1), (12, 3), (16, 2), (16, 5)))
def test_wiener_joint_dp_matches_exhaustive_partitions(n, min_gap):
    from experiments import native_reference_qp_wiener as wiener

    path = seed_path(n, 2)
    k_max = min(5, n // min_gap - 1)
    gains = wiener.segment_gains(path, min_gap)
    expected = [exhaustive_supremum(path, min_gap, k) for k in range(1, k_max + 1)]
    np.testing.assert_allclose(wiener.sup_by_k(gains, k_max), expected, rtol=2e-13, atol=2e-13)


def test_wiener_time_reversal_embedded_grid_trim_and_single_break():
    from experiments import native_reference_qp_wiener as wiener

    fine = seed_path(16, 2, replicate=5)
    coarse = fine[::2]
    reverse = fine[-1] - fine[::-1]
    gains = wiener.segment_gains(fine, 2)
    restricted = gains.restrict(4)
    assert restricted.values is gains.values
    fine_gap4 = wiener.sup_by_k(restricted, 3)
    fine_gap2 = wiener.sup_by_k(gains, 3)
    coarse_gap2 = wiener.sup_by_k(wiener.segment_gains(coarse, 2), 3)
    reversed_gap4 = wiener.sup_by_k(wiener.segment_gains(reverse, 4), 3)
    assert np.all(fine_gap4 >= coarse_gap2)
    assert np.all(fine_gap2 >= fine_gap4)
    np.testing.assert_array_equal(fine_gap4, wiener.sup_by_k(wiener.segment_gains(fine, 4), 3))
    with pytest.raises(ValueError):
        restricted.restrict(2)
    np.testing.assert_allclose(reversed_gap4, fine_gap4, rtol=2e-13, atol=2e-13)
    np.testing.assert_allclose(wiener.single_break_sup(fine, (2, 4)), (fine_gap2[0], fine_gap4[0]),
                               rtol=2e-13, atol=2e-13)


def test_wiener_fixed_two_break_contrast_has_chi_squared_moments():
    from experiments import native_reference_qp_wiener as wiener

    values = []
    for index in range(2048):
        n = 12
        path = wiener.wiener_path((4, 102, index), n, 2)
        gains = wiener.segment_gains(path, 3).values
        values.append(gains[0, 3] + gains[3, 7] + gains[7, n] - gains[0, n])
    assert np.mean(values) == pytest.approx(4.0, abs=0.35)
    assert np.var(values, ddof=1) == pytest.approx(8.0, abs=2.4)


def test_wiener_constant_path_has_zero_contrast_and_refuses_invalid_gaps():
    from experiments import native_reference_qp_wiener as wiener

    path = np.zeros((13, 2))
    np.testing.assert_array_equal(wiener.sup_by_k(wiener.segment_gains(path, 3), 3), np.zeros(3))
    with pytest.raises(ValueError):
        wiener.sup_by_k(wiener.segment_gains(path, 3), 4)
    with pytest.raises(ValueError):
        wiener.segment_gains(path, 0)
    path[-1, 0] = np.inf
    with pytest.raises(ValueError):
        wiener.segment_gains(path, 3)


def expected_finite_seq(path, geometry, min_gap, adjusted):
    q, n = path.shape[1], len(path) - 1
    candidates = []
    left = 0
    for length in geometry:
        right = left + length
        for offset in range(min_gap, length - min_gap + 1):
            fraction = offset / length
            bridge = path[left + offset] - path[left] - fraction * (path[right] - path[left])
            statistic = float(bridge @ bridge) * n / (length * fraction * (1 - fraction))
            candidates.append(statistic * ((length - 2 * q) / length) if adjusted else statistic)
        left = right
    return max(candidates) if candidates else None


@pytest.mark.parametrize("adjusted", (False, True))
def test_wiener_finite_seq_respects_empty_unique_and_full_insertion_windows(adjusted):
    from experiments import native_reference_qp_wiener as wiener

    geometry = (5, 6, 7)
    path = seed_path(sum(geometry), 2, replicate=6)
    expected = expected_finite_seq(path, geometry, 3, adjusted)
    qstar = 2 if adjusted else None
    result = wiener.finite_seq_stat(path, geometry, 3, dof_factor=qstar)
    assert result == pytest.approx(expected, rel=2e-13, abs=2e-13)
    edge = seed_path(6, 2, replicate=6)
    assert wiener.finite_seq_stat(edge, (6,), 3, dof_factor=qstar) == pytest.approx(
        expected_finite_seq(edge, (6,), 3, adjusted), rel=2e-13, abs=2e-13,
    )
    assert wiener.finite_seq_stat(seed_path(5, 2), (5,), 3, dof_factor=qstar) is None
    with pytest.raises(ValueError):
        wiener.finite_seq_stat(edge, (6,), 3, dof_factor=3)


@pytest.mark.parametrize("n,copies,rank", ((20, 1, 19), (10000, 1, 9500), (200000, 2, 194936)))
def test_wiener_order_statistic_is_exact_and_does_not_interpolate(n, copies, rank):
    from experiments import native_reference_qp_wiener as wiener

    sample = np.arange(n - 1, -1, -1, dtype=np.float64)
    assert wiener.order_statistic(sample, copies=copies) == rank - 1
    assert wiener.order_statistic(sample[::-1], copies=copies) == rank - 1
    sample[-1] = np.nan
    with pytest.raises(ValueError):
        wiener.order_statistic(sample, copies=copies)


def critical_fixture():
    from experiments import native_reference_qp_wiener as wiener

    joint = np.ones((20, 5)) * np.arange(1.0, 6.0)
    joint[0, 0] = 100.0
    joint[1, 1] = 200.0
    single = np.r_[np.linspace(0.30000000000000004, 2.0, 19), np.nextafter(2.0, math.inf)]
    stats = {"T15": {"joint": joint, "single": single}, "T10": {"joint": joint * 4, "single": single * 4}}
    return wiener.build_criticals(stats, {"joint_n": 20, "single_n": 20}), stats


def test_wiener_joint_wdmax_uses_shared_rows_and_preserves_binary64_r_literals():
    from experiments import native_reference_qp_wiener as wiener

    table, stats = critical_fixture()
    first, second = (table["trims"][trim] for trim in ("T15", "T10"))
    assert first["cvlr"] == (1.0, 2.0, 3.0, 4.0, 5.0)
    assert first["weights"] == second["weights"] == tuple(1.0 / value for value in range(1, 6))
    assert first["cvwd"] == 100.0 and first["cvwd"] == second["cvwd"] / 4.0
    assert first["supseq"] == (float(stats["T15"]["single"][-1]),) * 4
    generated = wiener.render_r_criticals(table)
    assert generated == wiener.render_r_criticals(table) and generated.isascii()
    matrices = re.findall(r"(s32n_(?:t15|t10)_(?:cvlr|cvwd|supseq)) <- matrix\(c\(([^()]*)\), nrow=(\d+)L, ncol=4L\)", generated)
    assert len(matrices) == 6 and len({name for name, _, _ in matrices}) == 6
    for name, literals, width in matrices:
        _, trim, field = name.split("_")
        expected = table["trims"][trim.upper()][field]
        values = (expected,) if field == "cvwd" else expected
        n = int(width)
        words = [token.strip() for token in literals.split(",")]
        assert len(values) == n and len(words) == 4 * n
        assert words[:n] + words[2 * n:] == ["NA_real_"] * (3 * n)
        assert [float(token).hex() for token in words[n:2 * n]] == [value.hex() for value in values]


def test_wiener_exact_cp_validation_counts_strictly_and_audits_the_grid():
    from experiments import native_reference_qp_wiener as wiener

    table, _ = critical_fixture()
    nominal = table["trims"]["T15"]["cvlr"][0]
    conservative = table["trims"]["T10"]["supseq"][0]
    samples = np.r_[np.full(11400, nominal), np.full(600, math.nextafter(nominal, math.inf))]
    coarse = np.full(128, nominal)
    fine = coarse.copy()
    fine[0] = math.nextafter(nominal, math.inf)
    cells = {
        "N_FIXTURE": {"family": "N", "trim": "T15", "statistic": "cvlr", "index": 1,
                      "samples": samples, "grid": (coarse, fine)},
        "C_FIXTURE": {"family": "C", "trim": "T10", "statistic": "supseq", "index": 1,
                      "samples": np.full(512, conservative)},
    }
    spec = {"alpha_main": 0.04, "alpha_grid": 0.01, "family_size": 2, "grid_family_size": 1}
    results = wiener.validate_criticals(cells, table, spec)
    n_row, c_row = results["N_FIXTURE"], results["C_FIXTURE"]
    assert n_row["exceedances"] == 600 and n_row["flips"] == 1 and n_row["status"] == "SUSPEND_GRID"
    assert binom.sf(599, 12000, n_row["lower"]) == pytest.approx(0.01, rel=1e-8)
    assert binom.cdf(600, 12000, n_row["upper"]) == pytest.approx(0.01, rel=1e-8)
    assert c_row["exceedances"] == 0 and c_row["lower"] is None and c_row["status"] == "PASS"
    assert c_row["upper"] == pytest.approx(-math.expm1(math.log(0.02) / 512), rel=1e-12)
    with pytest.raises(ValueError):
        wiener.validate_criticals(cells, table, {**spec, "alpha_grid": 0.02})
    with pytest.raises(ValueError):
        wiener.validate_criticals(cells, table, {**spec, "family_size": 1})
    cells["N_FIXTURE"]["grid"] = (fine, coarse)
    with pytest.raises(ValueError):
        wiener.validate_criticals(cells, table, spec)
