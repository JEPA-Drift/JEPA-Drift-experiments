"""IA-CENTER: constants, nested corrections, complete-capital mixing, paired signs, separate roles and the gate."""
import json
import math
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_center as run

SEED, SIZES = 7, dict(n_dev=2, n_hold=18, n_alt=3)
PROFILE_FILES = {"DESIGN.json", "CONSTANTS.csv", "PROFILE.csv"}


def sample(shift=0.0, n=4):
    """Raw rows with a coordinate-one shift from the onset, and independent FIT means."""
    rng = np.random.default_rng(SEED)
    rows, means = rng.standard_normal((n, run.LENGTH, run.K)), rng.standard_normal((n, run.K)) / 32.0
    rows[:, run.ONSET - 1:, 0] += shift
    return rows, means


def arguments(out, *extra):
    """Command line of one small run."""
    sizes = [item for name, n in SIZES.items() for item in (f"--{name.replace('_', '-')}", str(n))]
    return ["--output", str(out), "--seed", str(SEED), *sizes, *extra]


@pytest.fixture
def events(monkeypatch):
    """Ordered log of every cohort draw and saved table."""
    log, draw, write = [], run.cohort, run.save_fair_csv

    def cohort(seed, role, n):
        log.append(f"DRAW_{role}")
        return draw(seed, role, n)

    def save(table, path):
        log.append(path.stem)
        write(table, path)

    monkeypatch.setattr(run, "cohort", cohort)
    monkeypatch.setattr(run, "save_fair_csv", save)
    return log


def test_constants_are_reproduced_before_any_draw(tmp_path, monkeypatch, events):
    """Both quoted multipliers hold to seven decimals, every arm uses threshold 25, and a mismatch stops the run."""
    rows = {row["arm"]: row for row in run.constant_rows()}
    assert [f"{rows[arm]['multiplier']:.7f}" for arm in (run.BALL, run.PROJECTED)] == ["1.0478838", "1.0201237"]
    assert [rows[arm]["multiplier"] for arm in (run.KNOWN, run.UNCORRECTED)] == [1.0, 1.0]
    assert all(row["threshold"] == pytest.approx(25.0) for row in rows.values())
    run.require_constants(rows.values())
    width = run.projected_halfwidth((0.3, 0.0), np.diag([4.0, 9.0]), 0.01, 100)
    assert width == pytest.approx(2.5758293 * 0.06, rel=1e-7)
    monkeypatch.setattr(run, "REFERENCE_MULTIPLIERS", {run.BALL: 1.05, run.PROJECTED: 1.0201237})
    with pytest.raises(RuntimeError, match=run.BALL):
        run.main(arguments(tmp_path / "run", "--profile-only"))
    assert events == ["CONSTANTS"]


def test_whole_ball_paths_are_nested_below_projected_and_uncorrected_paths():
    """At one FIT centre a larger correction lowers every capital by a bounded log penalty and never speeds a hit."""
    rows, means = sample(shift=0.5)
    paths, days = run.arm_paths(rows, means), run.first_days(rows, means)
    active = np.clip(np.arange(1, run.LENGTH + 1) - 64, 0, None)
    for reading in run.READINGS:
        ball, projected, raw = (paths[arm, reading] for arm in (run.BALL, run.PROJECTED, run.UNCORRECTED))
        assert (ball[:, 64:] < projected[:, 64:]).all() and (projected[:, 64:] < raw[:, 64:]).all()
        assert (raw - ball <= active * math.log1p(run.corrections()[run.BALL]) + 1e-9).all()
        late = [np.where(days[arm, reading] < 0, run.LENGTH + 1, days[arm, reading])
                for arm in (run.UNCORRECTED, run.PROJECTED, run.BALL)]
        assert (np.diff(late, axis=0) >= 0).all()


def test_two_sided_capital_mixes_complete_paths_and_not_daily_factors():
    """The mixture averages whole capitals; the daily mean of opposite factors is one constant without evidence."""
    rows, means = sample()
    a, penalty = np.array(run.i09.COEFFICIENT), math.log1p(run.corrections()[run.PROJECTED])
    factors = {sign: run.i09.log_factor(rows, means, side * a, 0.0) - penalty
               for sign, side in ((run.PLUS, 1.0), (run.MINUS, -1.0))}
    paths = run.capital_paths(factors)
    plus, minus, both = (np.exp(paths[reading]) for reading in run.READINGS)
    np.testing.assert_allclose(both, 0.5 * plus + 0.5 * minus, rtol=1e-10)
    np.testing.assert_allclose(both[:, :64], 1.0, rtol=1e-12)
    daily = np.logaddexp(factors[run.PLUS], factors[run.MINUS]) - math.log(2.0)
    np.testing.assert_allclose(daily, -penalty, rtol=0.0, atol=1e-12)
    merged = run.i09.evidence_paths(daily)[run.e0.MIXTURE]
    assert np.ptp(merged, axis=0).max() < 1e-9 and np.ptp(paths[run.TWO_SIDED][:, -1]) > 1e-2
    low = run.capital_paths(dict.fromkeys((run.PLUS, run.MINUS), np.full((1, run.LENGTH), -50.0)))
    assert low[run.TWO_SIDED][0, -1] == pytest.approx(-71 * 50.0 - math.log(16.0))


def test_reflection_swaps_the_signs_and_bases_are_paired():
    """Reflected data swap the two capitals and keep the mixture; one base shares FIT, noise and pre-onset hits."""
    rows, means = sample(shift=0.5)
    paths, mirrored = run.arm_paths(rows, means), run.arm_paths(-rows, -means)
    swapped = {run.PLUS: run.MINUS, run.MINUS: run.PLUS, run.TWO_SIDED: run.TWO_SIDED}
    for arm, reading in product(run.ARMS, run.READINGS):
        np.testing.assert_allclose(mirrored[arm, reading], paths[arm, swapped[reading]], rtol=0.0, atol=1e-10)
    root = run.role_seed(SEED, "ALT")
    alt, mean = run.i09.draw_rows(root, "ALT", (17,)), run.i09.draw_fit_means(root, "ALT", (17,), run.N_FIT)
    assert not (alt[0] - alt[1])[:, :125].any() and not (alt[0] - alt[1])[:, :, 1:].any()
    np.testing.assert_allclose((alt[0] - alt[1])[:, 125:, 0], 1.0, rtol=1e-12)
    days, covered = run.cohort(SEED, "ALT", 18)
    assert set(days) == set(product(run.ARMS, run.READINGS)) and covered["ball"].shape == (18,)
    for s in range(2):
        for key, day in run.first_days(alt[s], mean).items():
            assert days[key][s, 17] == day[0]
    for values in days.values():
        early = np.where(values < run.ONSET, values, 0)
        np.testing.assert_array_equal(np.maximum(early[0], 0), np.maximum(early[1], 0))


def test_every_role_has_its_own_fit_and_noise():
    """Two DEV roles, HOLD, ALT and the I09 roles at one seed share no draw; DEV repeats the final array shapes."""
    sources = [(run.role_seed(SEED, role), source) for role, source in run.SOURCE_ROLES.items()]
    draws = [(run.i09.draw_rows(root, source, range(2)), run.i09.draw_fit_means(root, source, range(2), 1))
             for root, source in (*sources, (SEED, "HOLD"), (SEED, "ALT"))]
    first = np.concatenate([values for rows, means in draws for values in (rows[0, :, 0, 0], means[:, 0])])
    assert np.unique(first).size == 24
    assert [rows.shape for rows, _ in draws[:2]] == [rows.shape for rows, _ in draws[2:4]]


@pytest.mark.parametrize("extra, code, gate", [
    (("--profile-only",), 0, run.NO_BUDGET), (("--max-seconds", "1e-9"), 1, run.OVER)])
def test_profile_only_and_a_refused_gate_never_draw_a_final_role(tmp_path, events, extra, code, gate):
    """Both stop after DESIGN, CONSTANTS and PROFILE and keep those files."""
    out = tmp_path / "run"
    assert run.main(arguments(out, *extra)) == code
    assert events == ["CONSTANTS", "DRAW_DEV_NULL", "DRAW_DEV_ALT", "PROFILE"]
    assert {path.name for path in out.iterdir()} == PROFILE_FILES
    profile = pd.read_csv(out / "PROFILE.csv", float_precision="round_trip")
    assert (profile["gate"] == gate).all() and profile["paths_per_base"].tolist() == [1, 2]
    assert profile["planned_bases"].tolist() == [SIZES["n_hold"], SIZES["n_alt"]]


@pytest.mark.parametrize("extra", [(), ("--max-seconds", "nan"), ("--max-seconds", "0")])
def test_final_roles_need_an_explicit_finite_budget(tmp_path, extra):
    """A missing or unusable budget is refused before any output exists."""
    with pytest.raises(SystemExit):
        run.main(arguments(tmp_path / "run", *extra))
    assert not (tmp_path / "run").exists()


def test_full_run_saves_hold_before_alt_with_risk_beside_each_contrast(tmp_path, events):
    """Raw counts add up, bounds skip the uncorrected arm, and paired rows repeat the attained HOLD risks."""
    out = tmp_path / "run"
    assert run.main(arguments(out, "--max-seconds", "1e6")) == 0
    assert events[3:] == ["PROFILE", "DRAW_HOLD", "HOLD", "DRAW_ALT", "OUTCOMES", "PAIRED"]
    hold, outcomes, paired = (pd.read_csv(out / f"{name}.csv", float_precision="round_trip")
                              for name in ("HOLD", "OUTCOMES", "PAIRED"))
    assert (len(hold), len(outcomes), len(paired)) == (12, 12, 6)
    for table, total in ((hold, "observed_risk_n"), (outcomes, "n_paths")):
        counts = table[[f"count_{name}" for name in ("early", "useful", "late", "missed")]].sum(axis=1)
        assert (counts == table[total]).all()
        assert (table["bound_unconditional"].isna() == (table["arm"] == run.UNCORRECTED)).all()
    assert (outcomes["count_early"] == 2 * outcomes["prealarm_events"]).all()
    assert set(paired["reading"]) == {run.TWO_SIDED} and paired["equivalent_access"].all()
    risk = hold[hold["reading"] == run.TWO_SIDED].set_index("arm")["observed_risk_estimate"]
    for side, name in (("arm", "arm"), ("reference", "reference_arm")):
        np.testing.assert_allclose(paired[f"{side}_hold_risk_estimate"], risk.loc[paired[name]].to_numpy())
    crossing = paired[paired["outcome"] == "CROSSING"].set_index("reference_arm")["estimate"]
    assert crossing[run.BALL] >= 0.0 >= crossing[run.UNCORRECTED]
    history = json.loads((out / "DESIGN.json").read_text())["historical_i09"]
    assert sorted(history["thresholds"].values()) == pytest.approx([20.0, 20.0, 25.0])
    assert history["sizes"] == dict(n_fit=1024, n_hold=1024, n_alt=512)


def test_noiseless_shift_gives_known_first_days_and_losses():
    """A saturated shift doubles the matching factor daily, so first days follow from the starts and corrections."""
    expected = {run.KNOWN: 133, run.UNCORRECTED: 133, run.PROJECTED: 134, run.BALL: 136}
    for shift, own, other in ((100.0, run.PLUS, run.MINUS), (-100.0, run.MINUS, run.PLUS)):
        rows = np.zeros((1, run.LENGTH, run.K))
        rows[:, run.ONSET - 1:, 0] = shift
        days = run.first_days(rows, np.zeros((1, run.K)))
        assert {arm: int(days[arm, run.TWO_SIDED][0]) for arm in run.ARMS} == expected
        assert days[run.KNOWN, own][0] == 132 and days[run.KNOWN, other][0] == -1
        category, loss = run.endpoint(np.array([days[arm, run.TWO_SIDED][0] for arm in run.ARMS]))
        assert set(category) == {"USEFUL"} and loss.tolist() == [8, 8, 11, 9]


def test_uncovered_fits_keep_every_base_in_the_total():
    """Without a covered FIT the conditional readings are undefined while the unconditional counts stay complete."""
    hold = {key: np.array([70, -1, 130]) for key in product(run.ARMS, run.READINGS)}
    covered = dict(ball=np.zeros(3, dtype=bool), projection=np.array([True, True, False]))
    table = run.hold_rows(hold, covered)
    alt = {key: np.stack([days, days]) for key, days in hold.items()}
    for row in table:
        assert (row["observed_risk_events"], row["observed_risk_n"], row["ball_coverage_events"]) == (2, 3, 0)
        assert row["observed_risk_given_ball_covered_n"] == 0
        assert math.isnan(row["observed_risk_given_ball_covered_estimate"])
        assert row["observed_risk_given_projection_covered_estimate"] == pytest.approx(0.5)
    for row in run.outcome_rows(alt, covered, run.attained_risk(table)):
        assert (row["count_useful"], row["prealarm_events"], row["ball_covered_n_base"]) == (2, 1, 0)
        assert math.isnan(row["capped_loss_given_ball_covered_estimate"])
        assert row["mean_delay_given_useful"] == pytest.approx(5.0)
