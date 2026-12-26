"""I09: the centre correction restores E[F] <= 1 on covered centres; the uncorrected fitted centre has no bound."""
import json
import math
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i09 as run

SEED, SIZES = 7, dict(n_fit=64, n_hold=18, n_alt=3)


def factor(*args):
    """Factor values from their stable logarithm."""
    return np.exp(run.log_factor(*args))


def test_point_mass_at_the_true_centre_exceeds_one_without_the_correction():
    """A symmetric point mass with a projected centre error of 0.15 gives 1 + tanh(0.15) before correction."""
    mu, coefficient = np.array([2.0, -1.0]), np.array([0.5, 0.0])
    centre = mu - np.array([0.3, 0.0])
    raw, corrected = (factor(mu[None], centre, coefficient, radius)[0] for radius in (0.0, 0.3))
    assert raw == pytest.approx(1.0 + math.tanh(0.15)) and raw > 1.1
    assert corrected == pytest.approx(raw / 1.15) and corrected < 1.0


def test_symmetric_pairs_have_mean_at_most_one_on_every_covered_centre():
    """Centres lie on the ball boundary, with r ||a|| below and above the cap; only the raw mean exceeds one."""
    rng, n, radius = np.random.default_rng(SEED), 400, 0.3
    mu, (z, error, a) = rng.standard_normal(5), rng.standard_normal((3, n, 5))
    error *= radius / np.linalg.norm(error, axis=1, keepdims=True)
    a *= np.geomspace(0.1, 20.0, n)[:, None] / np.linalg.norm(a, axis=1, keepdims=True)
    rows, coefficients = np.stack([mu + z, mu - z], axis=1), np.stack([a, a], axis=1)
    raw, corrected = (factor(rows, mu - error, coefficients, r).mean(axis=1) for r in (0.0, radius))
    assert (corrected <= 1.0 + 1e-12).all()
    assert raw.max() > 1.1


def test_zero_radius_cap_and_extreme_projections():
    """Radius 0 is the exactly fair factor, the adjustment stops at 1, and a far negative tail keeps a finite log."""
    u = np.array([-1000.0, -2.0, 0.0, 2.0, 1000.0])
    log_f = run.log_factor(u[:, None], [0.0], [1.0], 0.0)
    np.testing.assert_allclose(np.exp(log_f), 1.0 + np.tanh(u), rtol=1e-12, atol=1e-15)
    np.testing.assert_allclose(np.exp(log_f) + np.exp(log_f[::-1]), 2.0, rtol=1e-12)
    assert log_f[0] == pytest.approx(math.log(2.0) - 2000.0)
    for radius, adjustment in ((0.25, 0.25), (1.0, 1.0), (7.0, 1.0)):
        corrected = run.log_factor(u[:, None], [0.0], [1.0], radius)
        np.testing.assert_allclose(corrected, log_f - math.log1p(adjustment), rtol=1e-12, atol=1e-15)


def test_radius_level_and_inputs_are_validated():
    """The radius matches the chi-square table and scales as sigma / sqrt(n); invalid inputs are refused."""
    radius = run.confidence_radius(1.0, 0.01, 20, 1024)
    assert radius == pytest.approx(math.sqrt(37.56623 / 1024), rel=1e-6)
    assert run.confidence_radius(2.0, 0.01, 20, 256) == pytest.approx(4.0 * radius)
    assert run.evidence_level(0.05, 0.01) == pytest.approx(0.04)
    for args in ((0.0, 0.01, 20, 9), (math.inf, 0.01, 20, 9), (1.0, 0.0, 20, 9), (1.0, 1.0, 20, 9),
                 (1.0, 0.01, 0, 9), (1.0, 0.01, 20, 0), (1.0, 0.01, 20, 9.5)):
        with pytest.raises(ValueError):
            run.confidence_radius(*args)
    for alpha, delta in ((0.05, 0.05), (0.05, 0.0), (1.0, 0.01)):
        with pytest.raises(ValueError):
            run.evidence_level(alpha, delta)
    rows = np.zeros((2, 4, 3))
    for centre, coefficients, r in (((2,), (3,), 0.0), ((4, 3), (3,), 0.0), ((3,), (4,), 0.0), ((3,), (2, 3), 0.0),
                                    ((3,), (3,), -0.1), ((3,), (3,), math.nan), ((3,), (3,), math.inf)):
        with pytest.raises(ValueError):
            run.log_factor(rows, np.zeros(centre), np.ones(coefficients), r)
    for bad in (np.zeros(3), np.full((4, 3), math.nan)):
        with pytest.raises(ValueError):
            run.log_factor(bad, np.zeros(3), np.ones(3), 0.0)


def test_later_rows_never_change_an_earlier_path_value():
    """Fixed and lagged-mean coefficients give the same prefix whatever the rows from one day on are."""
    base = np.random.default_rng(SEED).standard_normal((2, run.LENGTH, run.K))
    centre = np.full((2, run.K), 0.1)

    def paths(rows):
        lagged = np.zeros_like(rows)
        lagged[:, 1:] = np.cumsum(rows, axis=1)[:, :-1] / np.arange(1, run.LENGTH)[:, None]
        return [path for coefficients in (run.COEFFICIENT, lagged)
                for path in run.evidence_paths(run.log_factor(rows, centre, coefficients, 0.2)).values()]

    before = paths(base)
    for day in (66, 126, 306):
        rows = base.copy()
        rows[:, day - 1:] = 5.0 - 2.0 * rows[:, day - 1:]
        for old, new in zip(before, paths(rows)):
            np.testing.assert_allclose(new[:, :day - 1], old[:, :day - 1], rtol=0.0, atol=1e-10)
            assert np.abs(new[:, day - 1:] - old[:, day - 1:]).max() > 1e-3


def test_unstarted_weight_stays_at_one():
    """A constant factor gives 15 of 16 weights at 1 on day 70, 14 of 16 on day 81, and no evidence before day 65."""
    centre = np.zeros(run.K)
    centre[0] = -1.0
    f = (1.0 + math.tanh(0.25)) / 1.125
    paths = run.evidence_paths(run.log_factor(np.zeros((1, run.LENGTH, run.K)), centre, run.COEFFICIENT, 0.5))
    fixed, mixture = (np.exp(paths[name][0, [63, 69, 80]]) for name in run.STATISTICS)
    np.testing.assert_allclose(fixed, [1.0, f ** 6, f ** 17], rtol=1e-10)
    np.testing.assert_allclose(mixture, [1.0, (f ** 6 + 15.0) / 16.0, (f ** 17 + f + 14.0) / 16.0], rtol=1e-10)


def test_corrected_evidence_has_mean_at_most_one_over_all_sign_patterns():
    """Enumerated signs of six rows, all others at mu, form an exact null with a centre on the ball boundary."""
    signs = 2.0 * ((np.arange(64)[:, None] >> np.arange(6)) & 1) - 1.0
    rows, centre = np.zeros((64, run.LENGTH, run.K)), np.zeros(run.K)
    rows[:, [64, 65, 66, 80, 81, 82]] = signs[:, :, None] * np.random.default_rng(SEED).standard_normal((6, run.K))
    centre[0] = -0.2
    for radius, fair in ((0.2, True), (0.0, False)):
        for path in run.evidence_paths(run.log_factor(rows, centre, run.COEFFICIENT, radius)).values():
            mean = np.exp(path).mean(axis=0)
            assert (mean <= 1.0 + 1e-12).all() == fair
            assert fair or mean[-1] > 1.0


def test_streams_are_separate_and_each_base_is_shared_by_its_arms_and_signs():
    """FIT and noise draws differ across HOLD and ALT, signs differ by the shift only, and batching changes no base."""
    hold, alt = (run.draw_rows(SEED, role, range(2)) for role in run.ROLES)
    assert hold.shape == (1, 2, 375, 20) and alt.shape == (2, 2, 375, 20)
    means = [run.draw_fit_means(SEED, role, range(2), 1)[:, 0] for role in run.ROLES]
    assert np.unique(np.concatenate([hold[0, :, 0, 0], alt[0, :, 0, 0], *means])).size == 8
    difference = alt[0] - alt[1]
    assert not difference[:, :125].any() and not difference[:, :, 1:].any()
    np.testing.assert_allclose(difference[:, 125:, 0], 1.0, rtol=1e-12)
    many, covered = run.cohort(SEED, "ALT", 18, SIZES["n_fit"])
    rows, mean = run.draw_rows(SEED, "ALT", (17,)), run.draw_fit_means(SEED, "ALT", (17,), SIZES["n_fit"])
    assert covered.shape == (18,) and len(many) == 6
    for s in range(2):
        for key, day in run.arm_days(rows[s], mean, SIZES["n_fit"]).items():
            assert many[key][s, 17] == day[0]


def test_empty_good_fit_subset_keeps_a_zero_denominator():
    """Total risk never drops a base; the conditional estimate is undefined without a covering FIT."""
    days = np.array([70, -1, 130])
    hold = {reading: days for reading in product(run.ARMS, run.STATISTICS)}
    for row in run.hold_rows(hold, np.zeros(3, dtype=bool), SIZES["n_fit"]):
        assert (row["total_risk_events"], row["total_risk_n"], row["fit_noncoverage_events"]) == (2, 3, 3)
        assert (row["good_fit_risk_events"], row["good_fit_risk_n"]) == (0, 0)
        assert all(math.isnan(row[f"good_fit_risk_{name}"]) for name in ("estimate", "lower", "upper"))
    row = run.hold_rows(hold, np.array([True, True, False]), SIZES["n_fit"])[0]
    assert (row["good_fit_risk_events"], row["good_fit_risk_n"], row["total_risk_events"]) == (1, 2, 2)


def test_main_saves_hold_before_alt_and_complete_tables(tmp_path, monkeypatch):
    """DESIGN precedes every draw, HOLD precedes ALT, and only the uncorrected arm lacks analytic bounds."""
    out, events = tmp_path / "run", []
    draw, write = run.cohort, run.save_fair_csv

    def cohort(seed, role, n, n_fit):
        assert (out / "DESIGN.json").is_file()
        events.append(f"DRAW_{role}")
        return draw(seed, role, n, n_fit)

    def save(table, path):
        events.append(path.stem)
        write(table, path)

    monkeypatch.setattr(run, "cohort", cohort)
    monkeypatch.setattr(run, "save_fair_csv", save)
    argv = ["--output", str(out), "--seed", str(SEED)]
    argv += [item for name, n in SIZES.items() for item in (f"--{name.replace('_', '-')}", str(n))]
    assert run.main(argv) == 0
    assert events == ["DRAW_HOLD", "HOLD", "DRAW_ALT", "OUTCOMES", "PAIRED"]
    assert {path.name for path in out.iterdir()} == {"DESIGN.json", "HOLD.csv", "OUTCOMES.csv", "PAIRED.csv"}
    hold, outcomes, paired = (pd.read_csv(out / f"{name}.csv") for name in ("HOLD", "OUTCOMES", "PAIRED"))
    assert (len(hold), len(outcomes), len(paired)) == (6, 6, 6)
    for table, total in ((hold, "total_risk_n"), (outcomes, "n_paths")):
        counts = table[[f"count_{name}" for name in ("early", "useful", "late", "missed")]].sum(axis=1)
        assert (counts == table[total]).all()
        for bound in ("null_bound_given_good_fit", "null_bound_unconditional"):
            assert (table[bound].isna() == (table["arm"] == run.RAW)).all()
    assert (outcomes["count_useful_plus"] + outcomes["count_useful_minus"] == outcomes["count_useful"]).all()
    assert (paired.loc[paired["outcome"] == "CROSSING", "estimate"] <= 0.0).all()
    record = json.loads((out / "DESIGN.json").read_text())
    assert record["sizes"] == SIZES and record["constants"]["alpha0"] == pytest.approx(0.04)
    with pytest.raises(SystemExit):
        run.main(argv)
