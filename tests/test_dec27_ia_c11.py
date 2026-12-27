"""IA-C11: exact reuse counterexample, path KL, reference schedules, strict cutoffs, DEV gate and role order."""
import json
import math
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_ia_c11 as run

SEED, SIZES = 7, dict(n_dev=2, n_cal=20, n_hold=18, n_alt=3)
CHECKS = ["EXACT", "INFORMATION"]
DEV_EVENTS = [*CHECKS, *["DRAW_DEV_NULL"] * 3, "DRAW_DEV_ALT", "PROFILE", "DEV_COST"]
PILOT_EVENTS = [*CHECKS, "GATE", "DRAW_CAL", "CALIBRATION", "DRAW_HOLD", "HOLD", "HOLD_FIRST_HITS", "DRAW_ALT",
                "OUTCOMES", "ALT_FIRST_HITS", "PAIRED", "COST"]


def arguments(out, *extra, **sizes):
    """Command line of one small run."""
    items = [item for name, n in {**SIZES, **sizes}.items() for item in (f"--{name.replace('_', '-')}", str(n))]
    return ["--output", str(out), "--seed", str(SEED), *items, *extra]


def table(out, name):
    """One saved table."""
    return pd.read_csv(out / f"{name}.csv", float_precision="round_trip")


@pytest.fixture
def events(monkeypatch):
    """Ordered log of every cohort draw and saved table."""
    log, draw, write = [], run.cohort, run.save_fair_csv

    def cohort(seed, role, *rest):
        log.append(f"DRAW_{role}")
        return draw(seed, role, *rest)

    def save(rows, path):
        log.append(path.stem)
        write(rows, path)

    monkeypatch.setattr(run, "cohort", cohort)
    monkeypatch.setattr(run, "save_fair_csv", save)
    return log


def test_exact_counterexample_keeps_day_65_fair_and_breaks_day_66_for_both_controls():
    """The accepted factors give mean 1 on the first scored day and the intake excess on the second."""
    rows = run.exact_rows()
    excess = math.tanh(0.5) ** 2 / 4.0
    assert len(rows) == 15 and {row["check"] for row in rows} == {run.REPRODUCED}
    for row in rows:
        share = 1.0 / 16.0 if row["statistic"] == run.e0.MIXTURE else 1.0
        expected = 1.0 + (2.0 * row["reference_sign_retention"] - 1.0) * excess * share
        assert row["expected_capital_day_65"] == pytest.approx(1.0, abs=1e-13)
        assert row["expected_capital_day_66"] == pytest.approx(expected, abs=1e-12)
    run.require_checks(rows)
    with pytest.raises(RuntimeError, match=run.REUSED):
        run.require_checks([dict(arm=run.REUSED, check=run.MISMATCH)])


def filtered_kl(mean, rho):
    """Path KL of X - R from one-day-ahead Gaussian prediction, without a matrix solve; R is a unit AR(1) path."""
    state, variance, total = 0.0, 1.0, 0.0
    for shift in mean:
        error, spread = shift - state, variance + 1.0
        total += 0.5 * error ** 2 / spread
        state = rho * (state + variance / spread * error)
        variance = rho ** 2 * variance / spread + 1.0 - rho ** 2
    return total


def test_path_kl_matches_the_intake_and_an_independent_filter():
    """The pair keeps the observation KL, and each difference KL agrees with a filter over the declared days."""
    rows, means = run.information_rows(), run.horizon_means()
    value = {(row["horizon"], row["arm"], row["path"]): row["kl_nats"] for row in rows}
    assert len(rows) == 21 and run.MISMATCH not in {row["check"] for row in rows}
    assert [len(mean) for mean in means.values()] == [2, 186, 311]
    assert [np.count_nonzero(mean) for mean in means.values()] == [2, 125, 250]
    for (horizon, mean), (arm, rho) in product(means.items(), zip(run.ARMS, (0.0, 1.0, 0.5))):
        observed = value[horizon, "ALL_ARMS", run.OBSERVED]
        assert value[horizon, arm, run.PAIRED_PATH] == pytest.approx(observed, rel=1e-12)
        assert value[horizon, arm, run.DIFFERENCE] == pytest.approx(filtered_kl(mean, rho), rel=1e-9)
    two_days = [value[run.TWO_DAYS, arm, run.DIFFERENCE] for arm in run.ARMS]
    assert two_days == pytest.approx([1.0 / 2.0, 1.0 / 3.0, 2.0 / 5.0])
    law = [row["useful_window_kl_nats"] for row in run.pair.law_rows()]
    useful = [value[run.USEFUL_PATH, "ALL_ARMS", run.OBSERVED], value[run.USEFUL_PATH, run.FRESH, run.DIFFERENCE]]
    assert useful == pytest.approx(law)


def test_reference_schemes_differ_only_in_dependence_and_count():
    """Fresh and reused vectors are raw draws, the correlated path is a stationary AR(1), and counts are 311, 1, 311."""
    bases = range(3)
    raw = {arm: np.stack([run.generator(SEED, "HOLD", arm, base).standard_normal((run.VECTORS[arm], run.K))
                          for base in bases]) for arm in run.ARMS}
    drawn = {arm: run.draw_vectors(SEED, "HOLD", arm, bases) for arm in run.ARMS}
    for arm in (run.FRESH, run.REUSED):
        np.testing.assert_array_equal(drawn[arm], raw[arm])
    path = drawn[run.CORRELATED]
    np.testing.assert_array_equal(path[:, 0], raw[run.CORRELATED][:, 0])
    innovation = (path[:, 1:] - 0.5 * path[:, :-1]) / math.sqrt(0.75)
    np.testing.assert_allclose(innovation, raw[run.CORRELATED][:, 1:], rtol=0.0, atol=1e-12)
    for arm, distinct in zip(run.ARMS, (311, 1, 311)):
        references = drawn[arm][:, run.schedule(arm)]
        assert references.shape == (3, 311, run.K)
        assert all(len(np.unique(one, axis=0)) == distinct for one in references)
        _, covariance = run.reference_law(arm, run.SCORE_DAYS)
        assert covariance.shape == (distinct, distinct) and (np.diag(covariance) == 1.0).all()


def test_a_reference_matters_from_its_day_of_use_only():
    """Later vectors never change earlier capital, and the reused vector enters every scored day from day 65."""
    rows = run.draw_rows(SEED, "HOLD", range(2))[0]
    for arm in (run.FRESH, run.CORRELATED):
        vectors = run.draw_vectors(SEED, "HOLD", arm, range(2))
        np.testing.assert_array_equal(run.draw_vectors(SEED, "HOLD", arm, range(2), 40), vectors[:, :40])
        later = vectors.copy()
        later[:, 40:] += 1.0
        own, other = run.capitals(rows, vectors), run.capitals(rows, later)
        for reading in run.READINGS:
            np.testing.assert_array_equal(own[reading][:, :104], other[reading][:, :104])
            assert (own[reading][:, 104] != other[reading][:, 104]).all()
    vectors = run.draw_vectors(SEED, "HOLD", run.REUSED, range(2))
    factors = run.pair.pair_log_factors(rows, vectors[:, run.schedule(run.REUSED)])
    expected = np.log1p(np.tanh(0.25 * (rows[:, 64:, 0] - vectors[:, :1, 0])))
    np.testing.assert_allclose(factors[run.PLUS][:, 64:], expected, rtol=0.0, atol=1e-12)
    assert not factors[run.PLUS][:, :64].any()


def test_arms_share_observations_and_use_the_accepted_pair_score():
    """Both signs share noise and references before day 126, and every arm reproduces the PAIR capital."""
    bases, paths = range(2), {}

    def read(arm, capital):
        paths.setdefault(arm, []).append(capital)
        return {arm: np.zeros(2)}

    run.cohort(SEED, "ALT", 2, read, [])
    rows = run.draw_rows(SEED, "ALT", bases)
    np.testing.assert_array_equal(rows[0, :, :125], rows[1, :, :125])
    np.testing.assert_allclose((rows[0] - rows[1])[:, 125:, 0], 1.0, rtol=0.0, atol=1e-12)
    assert not (rows[0] - rows[1])[..., 1:].any()
    for arm, sign in product(run.ARMS, range(2)):
        references = run.draw_vectors(SEED, "ALT", arm, bases)[:, run.schedule(arm)]
        accepted = run.pair.arm_paths(rows[sign], np.zeros((2, run.K)), references)
        for reading in run.READINGS:
            np.testing.assert_array_equal(paths[arm][sign][reading], accepted[run.pair.PAIR, reading])
            np.testing.assert_array_equal(paths[arm][0][reading][:, :125], paths[arm][1][reading][:, :125])


def test_keys_are_separate_and_batches_do_not_matter():
    """Every role, stream and base has its own draw, and base 17 is the same alone or in a cohort."""
    keys = tuple(product(run.ROLES, run.STREAMS, range(2)))
    assert len({run.generator(SEED, *key).random() for key in keys}) == len(keys) == 40
    joined = run.cohort(SEED, "CAL", 18, run.maxima, [])
    rows = run.draw_rows(SEED, "CAL", (17,))[0]
    for arm in run.ARMS:
        references = run.draw_vectors(SEED, "CAL", arm, (17,))[:, run.schedule(arm)]
        for key, peak in run.maxima(arm, run.capitals(rows, references)).items():
            assert joined[key].shape == (1, 18) and joined[key][0, 17] == pytest.approx(peak[0], abs=1e-12)


def test_cal_cutoffs_are_strict_and_only_the_fresh_analytic_reading_alarms_at_equality():
    """Rank 39 of 40 sets each CAL cutoff; a path equal to it waits, while capital 25 stops the analytic reading."""
    values = {(arm, reading): np.arange(40.0)[None] for arm, reading in product(run.ARMS, run.READINGS)}
    cuts = run.cut_records(values)
    empirical = cuts[run.REUSED, run.TWO_SIDED, run.EMPIRICAL]
    assert (empirical["rank_k"], empirical["cutoff"], empirical["cal_events"]) == (39, 38.0, 1)
    assert {key[0] for key in cuts if key[2] == run.ANALYTIC} == {run.FRESH} and len(cuts) == 12
    path = np.zeros((2, run.LENGTH))
    path[0, 70:], path[1, 70:] = 38.0, np.log(run.center.THRESHOLD)
    path[0, 200:] = 38.5
    days = {}
    for arm in run.ARMS:
        days.update(run.reader(cuts)(arm, {reading: path for reading in run.READINGS}))
    assert set(days) == set(run.READOUTS)
    for key, hits in days.items():
        assert hits.tolist() == ([71, 71] if key[2] == run.ANALYTIC else [201, -1])


def test_first_execution_is_dev_only_with_three_projections_and_a_seal(tmp_path, events):
    """Without a DEV profile the run draws DEV roles only and projects CAL, HOLD and ALT separately."""
    out = tmp_path / "dev"
    assert run.main(arguments(out)) == 0 and events == DEV_EVENTS
    names = {path.name for path in out.iterdir()}
    assert names == {"DESIGN.json", "SEAL.json", "EXACT.csv", "INFORMATION.csv", "PROFILE.csv", "DEV_COST.csv"}
    profile = table(out, "PROFILE")
    assert profile[["workload", "probe_role", "planned_bases", "planned_paths"]].values.tolist() == [
        ["CAL", "DEV_NULL", 20, 20], ["HOLD", "DEV_NULL", 18, 18], ["ALT", "DEV_ALT", 3, 6]]
    total = (profile["seconds_per_base"] * profile["planned_bases"]).sum()
    np.testing.assert_allclose(profile["total_projected_seconds"], total, rtol=1e-9)


def test_pilot_needs_a_matching_untouched_profile_and_a_finite_ceiling(tmp_path, events):
    """Missing, mismatched or altered profiles and unusable ceilings stop before output; a low ceiling before draws."""
    dev, out = tmp_path / "dev", tmp_path / "pilot"
    assert run.main(arguments(dev)) == 0
    events.clear()
    admit = ("--dev-profile", str(dev))
    refused = [(admit, {}), (("--max-seconds", "9"), {}), ((*admit, "--max-seconds", "nan"), {}),
               ((*admit, "--max-seconds", "inf"), {}), ((*admit, "--max-seconds", "9"), dict(n_hold=19)),
               (("--dev-profile", str(tmp_path), "--max-seconds", "9"), {})]
    for extra, sizes in refused:
        with pytest.raises(SystemExit):
            run.main(arguments(out, *extra, **sizes))
    assert run.main(arguments(out, *admit, "--max-seconds", "1e-9")) == 1
    assert events == [*CHECKS, "GATE"] and set(table(out, "GATE")["gate"]) == {run.OVER}
    with (dev / "PROFILE.csv").open("a") as handle:
        handle.write("\n")
    with pytest.raises(SystemExit):
        run.main(arguments(tmp_path / "late", *admit, "--max-seconds", "1e6"))
    assert not (tmp_path / "late").exists() and events == [*CHECKS, "GATE"]


def test_pilot_finishes_cal_and_hold_before_alt_and_keeps_counts_risk_and_cost(tmp_path, events):
    """Role order, denominators, shared prealarms, attained risks, paired differences and reference cost all agree."""
    dev, out = tmp_path / "dev", tmp_path / "pilot"
    assert run.main(arguments(dev)) == 0
    events.clear()
    assert run.main(arguments(out, "--dev-profile", str(dev), "--max-seconds", "1e6")) == 0
    assert events == PILOT_EVENTS
    hold, outcomes, paired, cost = (table(out, name) for name in ("HOLD", "OUTCOMES", "PAIRED", "COST"))
    for rows, bases, paths in ((hold, 18, 18), (outcomes, 3, 6)):
        counts = rows[[f"count_{name}" for name in ("early", "useful", "late", "missed")]].sum(axis=1)
        assert len(rows) == 12 and (counts == paths).all()
        assert (rows["n_base"] == bases).all() and (rows["n_paths"] == paths).all()
        bounded = rows[rows["ville_bound"].notna()]
        assert set(bounded["arm"]) == {run.FRESH} and set(bounded["decision_rule"]) == {run.ANALYTIC}
    assert (outcomes["count_early"] == 2 * outcomes["prealarm_events"]).all()
    assert outcomes["hold_risk_events"].tolist() == hold["observed_risk_events"].tolist()
    hits = table(out, "ALT_FIRST_HITS")
    plus, minus = (hits[hits["shift"] == shift].drop(columns=["role", "base", "shift"]).to_numpy()
                   for shift in (0.5, -0.5))
    early = (plus > 0) & (plus < run.ONSET)
    assert plus.shape == (3, 12) and (plus[early] == minus[early]).all()
    assert len(table(out, "HOLD_FIRST_HITS")) == 18
    assert len(paired) == 4 * 2 + 4 * 3
    null = paired[(paired["role"] == "HOLD") & (paired["outcome"] == "CROSSING")]
    difference = null["arm_hold_risk_estimate"] - null["reference_hold_risk_estimate"]
    np.testing.assert_allclose(null["estimate"], difference, rtol=0.0, atol=1e-12)
    alt = cost[cost["role"] == "ALT"].set_index("component")
    assert alt.loc[list(run.ARMS), "vectors_drawn"].tolist() == [3 * 311, 3, 3 * 311]
    assert (alt.loc[list(run.ARMS), "path_reads"] == 6 * 311).all()
    assert alt.loc[list(run.ARMS), "reads_per_vector_per_path"].tolist() == [1.0, 311.0, 1.0]
    plan = json.loads((out / "DESIGN.json").read_text())
    seal = json.loads((dev / "SEAL.json").read_text())
    assert plan["mode"] == "PILOT" and plan["design_sha256"] == seal["design_sha256"]
