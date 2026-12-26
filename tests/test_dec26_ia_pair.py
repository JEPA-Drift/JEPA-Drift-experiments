"""IA-PAIR: pair symmetry, ordered fresh references and freeze, keys, capital mix, Gaussian cost, roles and gate."""
import json
import math
from itertools import product

import numpy as np
import pandas as pd
import pytest
from scipy.stats import norm

from experiments import dec26_ia_pair as run

SEED, SIZES = 7, dict(n_dev=2, n_hold=18, n_alt=3)
PROFILE_FILES = {"DESIGN.json", "LAW.csv", "PROFILE.csv"}
PROFILE_EVENTS = ["LAW", "DRAW_DEV_NULL", "DRAW_DEV_NULL", "DRAW_DEV_ALT", "DRAW_DEV_ALT", "PROFILE"]


def sample(role="HOLD", population=run.ASYMMETRIC, bases=range(3)):
    """Monitored rows of every shift, FIT means and references of a few bases."""
    key = (SEED, role, population, bases)
    return run.draw_rows(*key), run.draw_fit_means(*key), run.draw_references(*key)


def arguments(out, *extra):
    """Command line of one small run."""
    sizes = [item for name, n in SIZES.items() for item in (f"--{name.replace('_', '-')}", str(n))]
    return ["--output", str(out), "--seed", str(SEED), *sizes, *extra]


@pytest.fixture
def events(monkeypatch):
    """Ordered log of every cohort draw and saved table."""
    log, draw, write = [], run.cohort, run.save_fair_csv

    def cohort(seed, role, population, n):
        log.append(f"DRAW_{role}")
        return draw(seed, role, population, n)

    def save(table, path):
        log.append(path.stem)
        write(table, path)

    monkeypatch.setattr(run, "cohort", cohort)
    monkeypatch.setattr(run, "save_fair_csv", save)
    return log


@pytest.mark.parametrize("population", run.POPULATIONS)
def test_swapping_matched_pairs_averages_every_capital_to_one(population):
    """Over all swaps of seven pairs each capital has mean 1 on every day; a shifted reference breaks this."""
    rows, _, references = sample(population=population, bases=(0,))
    days = (65, 66, 81, 82, 97, 200, 375)
    swaps = np.array(list(product((False, True), repeat=len(days))))
    current, reference = np.zeros((len(swaps), run.LENGTH, run.K)), np.zeros((len(swaps), run.SCORE_DAYS, run.K))
    for swap, day in zip(swaps.T, days):
        own, other = rows[0, 0, day - 1], references[0, day - run.FIRST_DAY]
        current[:, day - 1] = np.where(swap[:, None], other, own)
        reference[:, day - run.FIRST_DAY] = np.where(swap[:, None], own, other)
    for path in run.center.capital_paths(run.pair_log_factors(current, reference)).values():
        np.testing.assert_allclose(np.exp(path).mean(axis=0), 1.0, rtol=1e-10)
    reference[..., 0] += run.REFERENCE_SHIFT
    broken = run.center.capital_paths(run.pair_log_factors(current, reference))
    assert np.exp(broken[run.PLUS][:, -1]).mean() > 1.1 and np.exp(broken[run.MINUS][:, -1]).mean() < 0.9


def test_references_are_read_in_order_and_depletion_freezes_the_capital():
    """Day 65 + j reads reference j only, later references never matter earlier, and 40 vectors stop at day 104."""
    rows, means, references = sample()
    factors = run.pair_log_factors(rows[0], references)
    expected = np.log1p(np.tanh(0.25 * (rows[0, :, 64:, 0] - references[..., 0])))
    np.testing.assert_allclose(factors[run.PLUS][:, 64:], expected, rtol=0.0, atol=1e-12)
    assert references.shape[1] == 311 and not factors[run.PLUS][:, :64].any()
    later = references.copy()
    later[:, 40:] += 1.0
    short = run.draw_references(SEED, "HOLD", run.ASYMMETRIC, range(3), reservoir=40)
    np.testing.assert_array_equal(short, references[:, :40])
    full, changed, frozen = (run.arm_paths(rows[0], means, values) for values in (references, later, short))
    for reading in run.READINGS:
        own, other, stopped = (paths[run.PAIR, reading] for paths in (full, changed, frozen))
        np.testing.assert_array_equal(own[:, :104], other[:, :104])
        np.testing.assert_array_equal(own[:, :104], stopped[:, :104])
        assert (own[:, 104] != other[:, 104]).all() and (stopped[:, 104:] == stopped[:, [103]]).all()
    with pytest.raises(ValueError, match="references"):
        run.pair_log_factors(rows[0], np.concatenate([references, short], axis=1))


def test_keys_are_deterministic_and_separate_and_batches_do_not_matter():
    """Every role, population, stream and base has its own draw, and base 17 is the same alone or in a cohort."""
    keys = tuple(product(run.ROLES, run.POPULATIONS, run.STREAMS, range(2)))
    assert len({run.generator(SEED, *key).random() for key in keys}) == len(keys) == 48
    for role, population in product(("HOLD", "ALT"), run.POPULATIONS):
        days = run.cohort(SEED, role, population, 18)
        rows, means, references = sample(role, population, (17,))
        control = (role, population) == ("HOLD", run.ASYMMETRIC)
        assert {arm for arm, _ in days} == {*run.ARMS, *((run.SHIFTED,) if control else ())}
        for s, observed in enumerate(rows):
            for key, day in run.first_days(observed, means, references, control).items():
                assert days[key][s, 17] == day[0]


def test_only_coordinate_one_becomes_a_centred_exponential():
    """The asymmetric law keeps the other coordinates and maps coordinate one through its exact distribution."""
    normal, skewed = (run.innovations(np.random.default_rng(SEED), name, 500) for name in run.POPULATIONS)
    np.testing.assert_array_equal(normal[:, 1:], skewed[:, 1:])
    np.testing.assert_allclose(-np.expm1(-(skewed[:, 0] + 1.0)), norm.cdf(normal[:, 0]), rtol=1e-9)
    means = run.draw_fit_means(SEED, "HOLD", run.ASYMMETRIC, range(400))
    assert abs(means[:, 0].mean()) < 5.0 / (32.0 * 20.0) and means[:, 0].std() * 32.0 == pytest.approx(1.0, abs=0.2)


def test_two_sided_capital_mixes_complete_paths_over_the_same_references():
    """The mixture averages whole capitals, opposite daily factors average to 1, and baselines match IA-CENTER."""
    rows, means, references = sample("ALT", run.GAUSSIAN)
    paths, source = run.arm_paths(rows[0], means, references), run.center.arm_paths(rows[0], means)
    for arm in run.ARMS:
        plus, minus, both = (np.exp(paths[arm, reading]) for reading in run.READINGS)
        np.testing.assert_allclose(both, 0.5 * plus + 0.5 * minus, rtol=1e-10)
    for arm, reading in product((run.KNOWN, run.PROJECTED), run.READINGS):
        np.testing.assert_allclose(paths[arm, reading], source[arm, reading], rtol=0.0, atol=1e-12)
    factors = run.pair_log_factors(rows[0], references)
    daily = np.logaddexp(factors[run.PLUS], factors[run.MINUS]) - math.log(2.0)
    np.testing.assert_allclose(daily, 0.0, rtol=0.0, atol=1e-12)
    assert np.ptp(paths[run.PAIR, run.TWO_SIDED][:, -1]) > 1e-2


def test_gaussian_law_records_the_factor_two_cost():
    """The paired difference doubles the covariance and halves the known-direction information."""
    current, paired = run.law_rows()
    assert (current["covariance_multiple"], paired["covariance_multiple"]) == (1.0, 2.0)
    assert (current["daily_kl_nats"], paired["daily_kl_nats"]) == pytest.approx((0.125, 0.0625))
    assert (current["useful_window_kl_nats"], paired["useful_window_kl_nats"]) == pytest.approx((15.625, 7.8125))
    assert {row["population"] for row in (current, paired)} == {run.GAUSSIAN}


def test_noiseless_shift_gives_known_first_days_and_losses():
    """A saturated shift from day 126 gives fixed first days; zero references reproduce the known-centre arm."""
    for shift in (100.0, -100.0):
        rows = np.zeros((1, run.LENGTH, run.K))
        rows[:, run.ONSET - 1:, 0] = shift
        days = run.first_days(rows, np.zeros((1, run.K)), np.zeros((1, run.SCORE_DAYS, run.K)))
        first = np.array([days[arm, run.TWO_SIDED][0] for arm in run.ARMS])
        category, loss = run.center.endpoint(first)
        assert first.tolist() == [133, 134, 133] and set(category) == {"USEFUL"} and loss.tolist() == [8, 9, 8]


@pytest.mark.parametrize("extra, code, gate", [
    (("--profile-only",), 0, run.center.NO_BUDGET), (("--max-seconds", "1e-9"), 1, run.center.OVER)])
def test_profile_only_and_a_refused_gate_never_draw_a_final_role(tmp_path, events, extra, code, gate):
    """Both stop with exactly DESIGN, LAW and PROFILE after drawing DEV bases only."""
    out = tmp_path / "run"
    assert run.main(arguments(out, *extra)) == code
    assert events == PROFILE_EVENTS and {path.name for path in out.iterdir()} == PROFILE_FILES
    profile = pd.read_csv(out / "PROFILE.csv", float_precision="round_trip")
    assert (profile["gate"] == gate).all() and profile["paths_per_base"].tolist() == [1, 1, 2, 2]
    assert profile["planned_bases"].tolist() == [18, 18, 3, 3]
    total = (profile["seconds_per_base"] * profile["planned_bases"]).sum()
    np.testing.assert_allclose(profile["total_projected_seconds"], total, rtol=1e-3)


@pytest.mark.parametrize("extra", [(), ("--max-seconds", "nan"), ("--max-seconds", "inf"), ("--max-seconds", "0")])
def test_final_roles_need_an_explicit_finite_budget(tmp_path, extra):
    """A missing or unusable budget is refused before any output exists."""
    with pytest.raises(SystemExit):
        run.main(arguments(tmp_path / "run", *extra))
    assert not (tmp_path / "run").exists()


def test_full_run_saves_hold_before_alt_and_keeps_counts_claims_and_reference_cost(tmp_path, events):
    """HOLD precedes ALT, classes add up, only valid readings carry a bound, and the control stays on HOLD."""
    out = tmp_path / "run"
    assert run.main(arguments(out, "--max-seconds", "1e6")) == 0
    assert events == [*PROFILE_EVENTS, "DRAW_HOLD", "DRAW_HOLD", "HOLD", "DRAW_ALT", "DRAW_ALT", "OUTCOMES", "PAIRED"]
    hold, outcomes, paired = (pd.read_csv(out / f"{name}.csv", float_precision="round_trip")
                              for name in ("HOLD", "OUTCOMES", "PAIRED"))
    assert (len(hold), len(outcomes), len(paired)) == (21, 18, 13)
    for table, bases, paths in ((hold, 18, 18), (outcomes, 3, 6)):
        counts = table[[f"count_{name}" for name in ("early", "useful", "late", "missed")]].sum(axis=1)
        assert (counts == table["n_paths"]).all() and (table["n_paths"] == paths).all()
        assert (table["bound_unconditional"].isna() == (table["evidence_class"] != run.VALID)).all()
        matched = table[table["arm"] == run.PAIR]
        assert (matched["reference_vectors_per_path"] == 311).all()
        assert (matched["reference_vectors_distinct"] == bases * 311).all()
        assert (matched["reference_vector_path_reads"] == paths * 311).all()
    assert (outcomes["count_early"] == 2 * outcomes["prealarm_events"]).all()
    assert set(outcomes["arm"]) == set(run.ARMS)
    control = hold[hold["arm"] == run.SHIFTED]
    assert set(control["population"]) == {run.ASYMMETRIC} and set(control["evidence_class"]) == {run.FAILURE}
    plus = hold[(hold["population"] == run.ASYMMETRIC) & (hold["reading"] == run.PLUS)].set_index("arm")
    assert plus.loc[run.SHIFTED, "observed_risk_events"] >= plus.loc[run.PAIR, "observed_risk_events"]
    null = paired[paired["role"] == "HOLD"]
    difference = null["arm_hold_risk_estimate"] - null["reference_hold_risk_estimate"]
    np.testing.assert_allclose(null["estimate"], difference, rtol=0.0, atol=1e-6)
    failure = paired[paired["arm"] == run.SHIFTED]
    assert failure[["role", "population", "reference_arm"]].values.tolist() == [["HOLD", run.ASYMMETRIC, run.PAIR]]
    plan = json.loads((out / "DESIGN.json").read_text())["references"]
    assert plan["distinct_vectors_all_roles_and_populations"] == 2 * 25 * 311
    assert plan["roles"]["ALT"]["path_reads_per_population"] == 6 * 311
