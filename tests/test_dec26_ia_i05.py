"""I05: one R1 coefficient, a strictly prior shift-removed state, exact null equality and paired episodes."""
import json
from itertools import combinations

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i01 as i01
from experiments import dec26_ia_i03 as i03
from experiments import dec26_ia_i05 as run
from experiments import ia_day_variance_score as original
from experiments.ia_day_attenuation import Injected
from experiments.ia_day_design import ROLES, Observed, root_seed

SEED, K, TRANSIENT = 7, run.K20, "EPISODE_32"
TINY = dict(n_dev=4, n_cal=20, n_hold=4, n_alt=4)


@pytest.fixture(scope="module")
def inputs():
    """GARCH-t7 world, fitted operators and both strata of the test seed."""
    return run.make_inputs(SEED)


@pytest.fixture(scope="module")
def study():
    """(status, ordered draw and save events, {table: frame}) of one tiny complete run."""
    events, tables, deliver = [], {}, i01.deliver_law

    def spy(world, cell, role, bases):
        events.append(role)
        return deliver(world, cell, role, bases)

    def save(name, rows):
        events.append(f"{name} SAVED")
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(i01, "deliver_law", spy)
        status = run.run_study(SEED, save, TINY)
    return status, events, tables


def shrunk(past):
    """The declared shrunk second moment of one block of MEMORY rows, written out."""
    second = past.T @ past / run.MEMORY
    distance = np.sum((second - np.eye(K)) ** 2)
    noise = (np.mean(np.sum(past * past, axis=1) ** 2) - np.sum(second * second)) / run.MEMORY
    weight = max(min(noise, distance) / distance, 1.0 / run.MEMORY)
    return weight * np.eye(K) + (1.0 - weight) * second


def test_null_states_paths_and_cutoffs_coincide(inputs):
    """Without a shift both arms are bitwise equal, so are their cutoffs, and a small mismatch is noticed."""
    for role in ("CAL", "HOLD"):
        for (_, episode), operators, item in run.injected_paths(inputs, role, 2):
            assert episode == run.NO_SHIFT and not item.shift.any()
            paths, states = run.score_arms(operators, item, role, [])
            np.testing.assert_array_equal(paths[run.OBSERVED], paths[run.PRIVILEGED])
            for state in states:
                for group in (state.covariance, state.image):
                    np.testing.assert_array_equal(group[run.OBSERVED], group[run.PRIVILEGED])
    cal = run.cohort(inputs, "CAL", 20, lambda arm, path: run.path_maxima(path), [])
    cuts = [run.calibrate({name: cal[name, run.NO_SHIFT, arm] for name in run.STRATA}) for arm in run.ARMS]
    assert run.common_null(cal) and [dict(record) for record in cuts[0]] == [dict(record) for record in cuts[1]]
    key = (run.STRATA[0], run.NO_SHIFT, run.PRIVILEGED)
    assert not run.common_null({**cal, key: cal[key] + 1e-9})


def test_both_arms_use_the_r1_coefficient_rows_and_linear_term(inputs):
    """The observed arm is R1; the shift moves the privileged penalty alone, and only after the onset day."""
    for _, operators, item in run.injected_paths(inputs, "ALT", 2):
        Y, _ = operators.transform(run.OPERATOR, item.observed.rows)
        paths, states = run.score_arms(operators, item, "ALT", [])
        np.testing.assert_allclose(paths[run.OBSERVED], original.variance_path(Y)[0], atol=1e-12)
        np.testing.assert_array_equal(paths[run.PRIVILEGED][:, :run.ONSET], paths[run.OBSERVED][:, :run.ONSET])
        assert np.abs(paths[run.PRIVILEGED] - paths[run.OBSERVED]).max() > 1e-6
        for rows, means, state in zip(Y, original.window_means(Y), states):
            _, tilt = original.direction(means, original.past_covariance(rows)[0])
            np.testing.assert_allclose(state.coefficient, tilt, rtol=0.0, atol=1e-12)
            linear = np.einsum("dwk,dk->dw", tilt, rows[run.BURN:])
            for arm in run.ARMS:
                scores = run.working_increments(rows[run.BURN:], state.image[arm], state.coefficient)
                np.testing.assert_allclose(scores + state.penalty(arm), linear, rtol=0.0, atol=1e-10)
        unread = run.score_arms(operators, Injected(item.observed, np.zeros_like(item.shift)), "ALT", [])[0]
        for arm in run.ARMS:
            np.testing.assert_array_equal(unread[arm], paths[run.OBSERVED])


def test_the_privileged_state_is_the_shrunk_moment_of_prior_shift_free_rows(inputs):
    """Hand-written states of the 64 earlier rows, under the divisors of the observed path, give both penalties."""
    for _, operators, item in run.injected_paths(inputs, "ALT", 1):
        Y, divisors = operators.transform(run.OPERATOR, item.observed.rows)
        quiet = ((item.observed.rows - item.shift) / divisors) @ operators.fitted["G0"].whitener.T
        _, states = run.score_arms(operators, item, "ALT", [])
        for rows, clean, state in zip(Y, quiet, states):
            for day in (65, 126, 127, 158, 190, 222, 375):
                a, past = state.coefficient[day - 65], slice(day - 1 - run.MEMORY, day - 1)
                for arm, history in ((run.OBSERVED, rows), (run.PRIVILEGED, clean)):
                    covariance = shrunk(history[past])
                    penalty = 0.5 * np.einsum("wk,kl,wl->w", a, covariance, a)
                    np.testing.assert_allclose(state.covariance[arm][day - 65], covariance, rtol=0.0, atol=1e-10)
                    np.testing.assert_allclose(state.penalty(arm)[day - 65], penalty, rtol=0.0, atol=1e-10)


def test_states_ignore_the_current_and_later_rows(inputs):
    """Rows and shifts changed from day 151 on leave states through day 151; the state of day 152 moves."""
    cut, following = run.PREFIX, run.PREFIX - run.BURN + 1
    for _, operators, item in run.injected_paths(inputs, "ALT", 2):
        rows, shift = item.observed.rows.copy(), item.shift.copy()
        rows[:, cut:], shift[:, cut:] = 3.0 - 2.0 * rows[:, cut:], 0.5 * shift[:, cut:] + 1.0
        changed = Injected(Observed(rows, operators.fit), shift)
        (paths, before), (moved, after) = (run.score_arms(operators, path, "ALT", []) for path in (item, changed))
        for arm in run.ARMS:
            np.testing.assert_allclose(moved[arm][:, :cut], paths[arm][:, :cut], atol=1e-12)
            assert np.abs(moved[arm][:, cut:] - paths[arm][:, cut:]).max() > 1e-6
            for one, two in zip(before, after):
                old, new = one.covariance[arm], two.covariance[arm]
                np.testing.assert_allclose(new[:following], old[:following], rtol=0.0, atol=1e-12)
                assert np.abs(new[following] - old[following]).max() > 1e-6
        assert run.state_gap(before, after, following) <= run.TOLERANCE


def test_the_transient_is_the_same_raw_path_without_its_shift_after_the_offset(inputs):
    """The shift ends after day 157, noise is kept; states differ on days 127..221 only, unless both shrink to I."""
    end, days = run.ONSET - 1 + run.EPISODES[TRANSIENT], np.arange(65, 376)
    items = {key: item for key, _, item in run.injected_paths(inputs, "ALT", 2)}
    for (_, stratum), operators, raw, law in run.deliveries(inputs, "ALT", 2):
        persistent, transient = (items[stratum, episode] for episode in (run.PERSISTENT, TRANSIENT))
        quiet = operators.fit.canonical(raw - law.shift)
        np.testing.assert_array_equal(persistent.observed.rows, operators.fit.canonical(raw))
        np.testing.assert_array_equal(transient.observed.rows[:, :end], persistent.observed.rows[:, :end])
        np.testing.assert_allclose(transient.observed.rows[:, end:], quiet[:, end:], rtol=0.0, atol=1e-10)
        np.testing.assert_allclose(persistent.shift * operators.fit.scale, law.shift, rtol=0.0, atol=1e-12)
        np.testing.assert_array_equal(transient.shift[:, :end], persistent.shift[:, :end])
        assert end == 157 and not transient.shift[:, end:].any()
        for item, last in ((persistent, 375), (transient, end + run.MEMORY)):
            np.testing.assert_allclose(*np.split(item.observed.rows - item.shift, 2), rtol=0.0, atol=1e-10)
            exposed = (days > run.ONSET) & (days <= last)
            Y, divisors = operators.transform(run.OPERATOR, item.observed.rows)
            clean = ((item.observed.rows - item.shift) / divisors) @ operators.fitted["G0"].whitener.T
            for *histories, state in zip(Y, clean, run.score_arms(operators, item, "ALT", [])[1]):
                gap = np.abs(state.covariance[run.OBSERVED] - state.covariance[run.PRIVILEGED]).max(axis=(1, 2))
                saturated = np.array([
                    all(np.array_equal(shrunk(past[day - 1 - run.MEMORY:day - 1]), np.eye(K)) for past in histories)
                    for day in days])
                split = exposed & ~saturated
                assert (gap[~split] == 0.0).all() and split.any() and (gap[split] > 1e-9).all()


def test_failed_checks_stop_before_the_next_role(monkeypatch):
    """Negative controls: a same-day state, a shift leaked into the null and unequal null arms end the run."""
    frozen = original.past_covariance

    def same_day(rows):
        covariance, intensity = frozen(rows)
        return np.roll(covariance, -1, axis=0), intensity

    for name, faulty, status, last, failed in (
            ("past_covariance", same_day, "CHECK_VIOLATION", "CHECKS", "PAST_ONLY_STATES"),
            ("mapped_shift", lambda operators, item, divisors: np.ones_like(item.shift), "CHECK_VIOLATION", "CHECKS",
             "NULL_STATES_COINCIDE"),
            ("common_null", lambda table: False, "COMMON_NULL_VIOLATION", "CALIBRATION", None)):
        saved = {}
        with monkeypatch.context() as patch:
            patch.setattr(run, name, faulty)
            assert run.run_study(SEED, saved.__setitem__, TINY) == status
        assert list(saved)[-1] == last and "HOLD" not in saved
        assert failed in {None, *(row["check"] for row in saved["CHECKS"] if not row["holds"])}


def test_non_finite_scores_are_refused(inputs, monkeypatch):
    """A path with an undefined score raises instead of counting as a miss."""
    _, operators, item = next(run.injected_paths(inputs, "HOLD", 1))
    monkeypatch.setattr(run, "page_path", lambda increments: np.full(increments.shape, np.nan))
    with pytest.raises(ValueError):
        run.score_arms(operators, item, "HOLD", [])


def test_paired_first_hits_average_signs_within_a_base():
    """Hand-computed contrasts of supplied hit days; a hit on day 158 is useful but not before the offset."""
    days = {run.OBSERVED: [[135, -1], [145, 260]], run.PRIVILEGED: [[130, 225], [100, 158]]}
    cuts = {arm: run.calibrate({name: np.arange(20.0) for name in run.STRATA}) for arm in run.ARMS}
    hits = {(name, episode, arm): np.array([days[arm]] * 3)
            for name in run.STRATA for episode in run.EPISODES for arm in run.ARMS}
    hold = {(name, run.NO_SHIFT, arm): np.array([[70, -1, -1, 300]] * 3) for name in run.STRATA for arm in run.ARMS}
    risk = run.hold_rows(cuts, hold)
    table = pd.DataFrame(run.paired_rows(cuts, hits, risk))
    expected = dict(
        CAPPED_LOSS=-4.25, USEFUL_RECALL=0.25, EARLY_SHARE=0.25, LATE_SHARE=-0.25, MISSED_SHARE=-0.25,
        DETECTED_BY_OFFSET=-0.25)
    assert set(table["outcome"]) == set(expected) and set(table["n_base"]) == {2}
    for outcome, value in expected.items():
        rows = table[table["outcome"] == outcome]
        assert set(rows["episode"]) == ({TRANSIENT} if outcome == run.BY_OFFSET else set(run.EPISODES))
        np.testing.assert_allclose(rows["estimate"], value)
    loss = table[table["outcome"] == "CAPPED_LOSS"]
    assert set(loss["bases_negative"]) == set(loss["bases_positive"]) == {1} and set(loss["bases_zero"]) == {0}
    assert set(table["arm_hold_risk"]) == set(table["reference_hold_risk"]) == {0.5}
    counts = pd.DataFrame(run.outcome_rows(cuts, hits, risk))
    counts = counts[(counts["arm"] == run.PRIVILEGED) & (counts["episode"] == TRANSIENT)]
    assert set(counts["count_early"]) == {1} and set(counts["count_useful"]) == {3}
    assert set(counts["count_useful_after_offset"]) == {2} and set(counts["last_shift_day"]) == {157}


def test_the_small_study_is_ordered_complete_and_paired(study):
    """Each role is drawn after the previous table, null rows agree across arms and both penalty signs are kept."""
    status, events, tables = study
    assert status == "COMPLETE"
    assert list(dict.fromkeys(events)) == [
        "DEV_NULL", "PROFILE SAVED", "DEV_ALT", "CHECKS SAVED", "PENALTY SAVED", "CAL", "CALIBRATION SAVED", "HOLD",
        "HOLD SAVED", "ALT", "OUTCOMES SAVED", "PAIRED SAVED", "COST SAVED"]
    expected = dict(PROFILE=1, CHECKS=24, PENALTY=176, CALIBRATION=6, HOLD=12, OUTCOMES=24, PAIRED=66, COST=4)
    assert {name: len(table) for name, table in tables.items()} == expected
    cal, hold = tables["CALIBRATION"], tables["HOLD"]
    np.testing.assert_array_equal(cal["cutoff"], cal[["cutoff_clean", "cutoff_quarter_x2"]].max(axis=1))
    for table, column in ((cal, "cutoff"), (hold, "risk")):
        np.testing.assert_array_equal(*(table.loc[table["arm"] == arm, column] for arm in run.ARMS))
    penalty = tables["PENALTY"]
    silent = (penalty["day"] == 126) | ((penalty["day"] == 222) & (penalty["episode"] == TRANSIENT))
    assert (penalty.loc[silent, ["share_positive", "share_negative"]] == 0.0).all(axis=None)
    parts = penalty["positive_part_estimate"] + penalty["negative_part_estimate"]
    np.testing.assert_allclose(parts, penalty["difference_estimate"], atol=1e-12)
    assert penalty.loc[~silent, "difference_estimate"].abs().max() > 0.0


def test_roles_are_disjoint_and_the_plan_precedes_the_gate(inputs, tmp_path):
    """Role roots and rows are distinct; an exceeded projection leaves the plan and profile, bad requests nothing."""
    seeds = (run.SEED, i01.SEED, i01.DIAGONAL_SEED, i03.SEED, original.SEED)
    roots = [root_seed(seed, K, role, "NOISE") for seed in seeds for role in ROLES]
    assert len(set(roots)) == len(roots)
    rows = [next(run.injected_paths(inputs, role, 1))[2].observed.rows[0, :100]
            for role in ("DEV_NULL", "DEV_ALT", "CAL", "HOLD", "ALT")]
    for one, two in combinations(rows, 2):
        assert not np.isclose(one, two).all(axis=-1).any()
    output = tmp_path / "gate"
    assert run.main(["--output", str(output), "--max-seconds", "1e-9"]) == 1
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", "PROFILE.csv"}
    record = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    assert record["seed"] == run.SEED == 2026122605 and record["size_profile"] == "DEFAULT"
    assert record["sizes"] == dict(n_dev=32, n_cal=256, n_hold=512, n_alt=128) and record["width"] == 20
    assert record["episodes"]["durations"] == dict(PERSISTENT=250, EPISODE_32=32)
    assert record["arms"][run.PRIVILEGED]["privileged"] and not record["arms"][run.PRIVILEGED]["deployable"]
    for extra in (["--n-cal", "1"], ["--seed", "-1"], ["--max-seconds", "1e9"], []):
        with pytest.raises(SystemExit):
            run.main(["--output", str(tmp_path / "refused" if extra else output), *extra])
    assert not (tmp_path / "refused").exists()
