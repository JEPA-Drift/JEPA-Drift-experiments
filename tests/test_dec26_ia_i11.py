"""I11: exact daily-start SR recurrence, shared E0 factors, separate claims and one small shared-role pilot."""
import json
import math
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i11 as run

SEED, SIZES = 7, dict(n_cal=39, n_hold=4, n_alt=3)
PARENT = ((run.MIXTURE, run.VILLE), (run.MIXTURE, run.EMPIRICAL), (run.PAGE, run.EMPIRICAL))


def cal_maxima():
    """{(stratum, statistic): 39 synthetic CAL maxima}; the second stratum always has the larger ones."""
    return {(stratum, statistic): np.linspace(0.0, 3.0, 39) + shift
            for shift, stratum in enumerate(run.NULL_CELLS) for statistic in run.KINDS}


@pytest.fixture(scope="module")
def scored():
    """(rows, E0 log factors) of four white paths with a persistent shift from the onset."""
    rows = np.random.default_rng(SEED).standard_normal((4, run.LENGTH, run.K20))
    rows[:, 125:] += 0.3
    return rows, run.e0.log_factor(rows)


def test_sr_equals_the_explicit_sum_over_daily_starts():
    """R_t is the sum over starts s <= t of the product F_s ... F_t, and R = 0 before the first start."""
    factors = np.random.default_rng(SEED).uniform(0.0, 2.0, (3, 90))
    path = np.exp(run.log_shiryaev_roberts(np.log(factors)))
    expected = np.stack(
        [sum(factors[:, s:t + 1].prod(axis=1) for s in range(64, t + 1)) for t in range(64, 90)], axis=1)
    np.testing.assert_allclose(path[:, 64:], expected, rtol=1e-10)
    assert not path[:, :64].any()


def test_unit_factors_count_days_and_a_zero_factor_restarts():
    """All-one factors give R_t = t; a zero factor on day 100 (t = 36) empties R, which then counts from one again."""
    log_f = np.zeros((2, run.LENGTH))
    log_f[1, 99] = -np.inf
    path, clock = np.exp(run.log_shiryaev_roberts(log_f))[:, 64:], np.arange(1, 312)
    np.testing.assert_allclose(path[0], clock, rtol=1e-10)
    np.testing.assert_allclose(path[1], np.where(clock < 36, clock, clock - 36), rtol=1e-10)


def test_sr_minus_elapsed_days_has_mean_zero_over_all_sign_patterns():
    """Enumerating the signs of six rows after a fixed past is an exact symmetric null, so E[R_t] = t."""
    base = np.random.default_rng(SEED).standard_normal((70, run.K20))
    base[:64] += 0.5
    signs = 2.0 * ((np.arange(64)[:, None] >> np.arange(6)) & 1) - 1.0
    rows = np.tile(base, (64, 1, 1))
    rows[:, 64:] *= signs[:, :, None]
    path = np.exp(run.log_shiryaev_roberts(run.e0.log_factor(rows)))
    np.testing.assert_allclose(path[:, 64:].mean(axis=0), np.arange(1, 7), rtol=1e-10)


def test_mixture_keeps_unstarted_capital_and_sr_sums_daily_starts():
    """With every factor at 2, days 64 and 70 separate the weighted grid, its maximum and the six daily starts."""
    paths = run.aggregate(np.full((1, run.LENGTH), math.log(2.0)))
    for statistic, expected in ((run.MIXTURE, (1.0, 79 / 16)), (run.PAGE, (1.0, 64.0)), (run.SR, (0.0, 126.0))):
        np.testing.assert_allclose(np.exp(paths[statistic][0, [63, 69]]), expected, rtol=1e-10)


def test_every_aggregation_reads_only_the_prefix(scored):
    """Changing rows from one day on leaves every earlier value of the three paths unchanged."""
    rows, log_f = scored
    paths = run.aggregate(log_f)
    for day in (65, 126, 300):
        future = rows.copy()
        future[:, day - 1:] = 5.0 - 2.0 * future[:, day - 1:]
        for statistic, path in run.aggregate(run.e0.log_factor(future)).items():
            np.testing.assert_array_equal(path[:, :day - 1], paths[statistic][:, :day - 1])
            assert (path[:, day - 1:] != paths[statistic][:, day - 1:]).any()


def test_invalid_shapes_values_and_centers_are_rejected():
    """Wrong shapes, start days, NaN or +inf log factors and rows about a fitted center raise."""
    clean = np.zeros((1, run.LENGTH))
    for values, start in (
            (clean[0], 65), (clean[:, :60], 65), (clean, 0), (clean + np.nan, 65), (clean + np.inf, 65)):
        with pytest.raises(ValueError):
            run.log_shiryaev_roberts(values, start)
    with pytest.raises(ValueError):
        run.aggregate(clean[:, 1:])
    fit = SimpleNamespace(center=np.ones(run.K20))
    with pytest.raises(ValueError):
        run.aggregate_paths(np.eye(run.K20), SimpleNamespace(rows=np.zeros((1, run.LENGTH, run.K20)), fit=fit))


def test_only_analytic_readings_carry_bounds_and_only_sr_has_an_arl_endpoint():
    """Gamma is 311 / alpha, empirical cutoffs are the stratum maximum, and empirical labels make no formal claim."""
    cuts = run.cut_records(cal_maxima())
    assert tuple(cuts) == run.READINGS and run.MONITOR_DAYS == 311 and list(run.ALPHAS) == [0.01, 0.025, 0.05]
    gammas = [record["arl_lower_bound_days"] for record in cuts[run.SR, run.SR_GAMMA]]
    np.testing.assert_allclose(gammas, [31100.0, 12440.0, 6220.0], rtol=1e-12)
    for reading, records in cuts.items():
        own, empirical = run.labels(*reading), reading[1] == run.EMPIRICAL
        text = " ".join(map(str, own.values()))
        assert own["operator"] == (">" if empirical else ">=") and own["analytic_validity"] is not empirical
        assert not (empirical and any(word in text for word in ("VILLE", "ARL", "GAMMA", "E[T]")))
        for alpha, record in zip(run.ALPHAS, records):
            assert math.isnan(record["arl_lower_bound_days"]) == (reading != (run.SR, run.SR_GAMMA))
            if empirical:
                assert math.isnan(record["finite_h_bound"]) and math.isnan(record["linear_threshold"])
                assert record["cutoff"] == max(record["cutoff_clean"], record["cutoff_quarter_x2"])
            else:
                assert record["finite_h_bound"] == alpha
    assert [calibration for statistic, calibration in run.READINGS if statistic == run.PAGE] == [run.EMPIRICAL]


def test_analytic_hits_are_weak_and_empirical_hits_are_strict_on_one_based_days():
    """Equality on day 130 crosses gamma only; the next float on day 131 is the first strict hit."""
    path, level = np.zeros((1, run.LENGTH)), np.log(311 / 0.05)
    path[0, 129:131] = level, np.nextafter(level, np.inf)
    cuts = {(run.SR, run.SR_GAMMA): run.analytic_records(run.SR_GAMMA),
            (run.SR, run.EMPIRICAL): tuple(dict(cutoff=level) for _ in run.ALPHAS)}
    days = run.readings(cuts, {run.SR: path})
    assert days[run.SR, run.SR_GAMMA].ravel().tolist() == [-1, -1, 130]
    assert days[run.SR, run.EMPIRICAL].ravel().tolist() == [131, 131, 131]
    assert run.truncated_length(np.array([65, 375, -1])).tolist() == [1, 311, 311]


def test_mixture_and_page_first_hits_equal_the_parent_readings(scored):
    """Thresholds, operators and days of the shared statistics are those of E0."""
    cuts, paths = run.cut_records(cal_maxima()), run.aggregate(scored[1])
    own = run.readings(cuts, paths)
    parent = run.e0.readings({reading: cuts[reading] for reading in PARENT}, run.e0.statistics(scored[1]))
    for reading in PARENT:
        np.testing.assert_array_equal(own[reading], parent[reading])
    assert (own[run.PAGE, run.EMPIRICAL] > 0).any()


def test_main_writes_ordered_compact_tables_that_match_the_parent_roles(tmp_path, monkeypatch):
    """DESIGN, cutoffs and HOLD risk precede ALT, and shared readings equal an E0 run on the same seed and sizes."""
    out, events = tmp_path / "run", []
    draw, draw_alt, write = run.null_cohort, run.e0.alt_cohort, run.save_fair_csv

    def cohort(source, cells, role, n, reduce):
        assert (out / "DESIGN.json").is_file()
        events.append(f"DRAW_{role}")
        return draw(source, cells, role, n, reduce)

    def alt(source, cells, n, read):
        events.append("DRAW_ALT")
        return draw_alt(source, cells, n, read)

    def save(table, path):
        events.append(path.stem)
        write(table, path)

    monkeypatch.setattr(run, "null_cohort", cohort)
    monkeypatch.setattr(run.e0, "alt_cohort", alt)
    monkeypatch.setattr(run, "save_fair_csv", save)
    argv = ["--seed", str(SEED)]
    argv += [item for name, n in SIZES.items() for item in (f"--{name.replace('_', '-')}", str(n))]
    assert run.main(["--output", str(out), *argv]) == 0
    assert events == ["DRAW_CAL", "CALIBRATION", "DRAW_HOLD", "HOLD", "DRAW_ALT", "OUTCOMES", "PAIRED"]
    expected = dict(CALIBRATION=15, HOLD=30, OUTCOMES=30, PAIRED=54)
    assert {path.name for path in out.iterdir()} == {"DESIGN.json", *(f"{name}.csv" for name in expected)}
    tables = {name: pd.read_csv(out / f"{name}.csv") for name in expected}
    assert {name: len(table) for name, table in tables.items()} == expected
    hold = tables["HOLD"]
    assert (hold["arl_lower_bound_days"].notna() == (hold["calibration"] == run.SR_GAMMA)).all()
    assert (hold["finite_h_bound"].notna() == (hold["calibration"] != run.EMPIRICAL)).all()
    assert hold["truncated_null_length_estimate"].between(1, 311).all()
    design = json.loads((out / "DESIGN.json").read_text())
    assert design["monitoring"]["days"] == 311 and design["calibration"]["gamma"]["0.05"] == 311 / 0.05
    assert run.e0.main(["--output", str(tmp_path / "parent"), *argv]) == 0
    key = ["stratum", "statistic", "calibration", "nominal_alpha"]
    counts = [f"count_{kind}" for kind in ("early", "useful", "late", "missed")]
    for name, total in (("HOLD", "n_hold"), ("OUTCOMES", "n_paths")):
        assert (tables[name][counts].sum(axis=1) == tables[name][total]).all()
        both = tables[name].merge(pd.read_csv(tmp_path / "parent" / f"{name}.csv"), on=key, suffixes=("", "_parent"))
        assert len(both) == 18
        for column in ("cutoff", *counts):
            np.testing.assert_array_equal(both[column], both[f"{column}_parent"])
    with pytest.raises(SystemExit):
        run.main(["--output", str(out), *argv])
