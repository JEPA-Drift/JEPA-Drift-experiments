"""I03: exact R1 corners, one linear term per coefficient, past-only states and paired first-hit accounting."""
import inspect
import json
from itertools import combinations

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i01 as i01
from experiments import dec26_ia_i03 as run
from experiments import ia_day_variance_score as original
from experiments.ia_day_design import ROLES, root_seed
from experiments.pca_info_direction import predictable_direction

SEED, K = 7, run.K20
TINY = dict(n_cal=20, n_hold=4, n_alt=4)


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


def delivered(inputs, role, n=2):
    """[(stratum, operators, raw rows, law)] of the first bases of one role."""
    return [(stratum, *rest) for (_, stratum), *rest in run.deliveries(inputs, role, n)]


def transformed(operators, raw):
    """Post-RMS rows Y of raw rows."""
    return operators.transform(run.OPERATOR, operators.fit.canonical(raw))[0]


def test_the_corners_are_the_historical_scores(inputs):
    """Both corners give the R1 paths and first hits on null and shifted rows; the other cells are new scores."""
    cuts = [dict(cutoff=cutoff) for cutoff in (2.0, 5.0)]
    for role in ("HOLD", "ALT"):
        for _, operators, raw, law in delivered(inputs, role):
            frozen, _ = original.score(operators, raw, law, role, [])
            paths, _ = run.score_arms(operators, raw, role, [])
            assert list(paths) == list(run.ARMS)
            for arm, name in run.HISTORICAL.items():
                np.testing.assert_allclose(paths[arm], frozen[name], rtol=1e-9, atol=1e-9)
                np.testing.assert_array_equal(run.first_hits(paths[arm], cuts), run.first_hits(frozen[name], cuts))
            for arm in set(run.ARMS) - set(run.HISTORICAL):
                assert min(np.abs(paths[arm] - path).max() for path in frozen.values()) > 1e-6


def test_states_follow_the_declared_coefficients_and_penalties(inputs):
    """a_C and its image are the R1 pair, a_I is capped LR-JS, and a_S keeps theta_I on the ray of a_C."""
    for _, operators, raw, _ in delivered(inputs, "ALT"):
        Y = transformed(operators, raw)
        for rows, means in zip(Y, original.window_means(Y)):
            states, (covariance, _) = run.arm_states(rows, means), original.past_covariance(rows)
            theta, tilt = original.direction(means, covariance)
            capped = np.stack([predictable_direction(rows[None], window, **run.LR_FAMILIES["LR_JS"])[0, run.BURN:]
                               for window in run.WINDOWS], axis=1)
            np.testing.assert_allclose(states[run.IDENTITY_CORNER][0], capped, atol=1e-12)
            np.testing.assert_array_equal(states[run.FULL_CORNER][0], tilt)
            np.testing.assert_allclose(states[run.FULL_CORNER][1], theta, atol=1e-10)
            staged, image = states[run.STAGED]
            np.testing.assert_allclose(image, capped, atol=1e-10)
            size, reference = (np.linalg.norm(a, axis=-1, keepdims=True) for a in (staged, tilt))
            np.testing.assert_allclose(staged * reference, tilt * size, atol=1e-10)
            assert np.abs(staged - capped).max() > 1e-6 and np.abs(staged - tilt).max() > 1e-6


def test_a_fixed_coefficient_has_one_linear_term(inputs):
    """Adding each penalty back to its increment gives the same a'Y under I and C_t, while the increments differ."""
    for _, operators, raw, _ in delivered(inputs, "HOLD"):
        Y = transformed(operators, raw)
        for rows, means in zip(Y, original.window_means(Y)):
            states, (covariance, _) = run.arm_states(rows, means), original.past_covariance(rows)
            metrics = {run.P_I: np.broadcast_to(np.eye(K), covariance.shape), run.P_C: covariance}
            for edge in run.PENALTY_EDGES:
                scores, linear = [], []
                for arm in run.EDGES[edge]:
                    a, image = states[arm]
                    penalty = 0.5 * np.einsum("dwk,dkl,dwl->dw", a, metrics[run.ARMS[arm][1]], a)
                    scores.append(run.working_increments(rows[run.BURN:], image, a))
                    linear.append(scores[-1] + penalty)
                    np.testing.assert_allclose(linear[-1], np.einsum("dwk,dk->dw", a, rows[run.BURN:]), atol=1e-10)
                np.testing.assert_allclose(*linear, atol=1e-10)
                assert np.abs(np.subtract(*scores)).max() > 1e-6


def test_states_and_paths_ignore_later_rows(inputs):
    """Rows changed from day 151 on leave paths through day 150 and states through day 151; later values move."""
    cut, following = run.PREFIX, run.PREFIX - run.BURN + 1
    for _, operators, raw, _ in delivered(inputs, "HOLD"):
        changed = raw.copy()
        changed[:, cut:] = 3.0 * operators.fit.scale - 2.0 * changed[:, cut:]
        (paths, before), (moved, after) = (run.score_arms(operators, rows, "HOLD", []) for rows in (raw, changed))
        for arm in run.ARMS:
            np.testing.assert_allclose(moved[arm][:, :cut], paths[arm][:, :cut], atol=1e-12)
            assert np.abs(moved[arm][:, cut:] - paths[arm][:, cut:]).max() > 1e-6
            for one, two in zip(before, after):
                for old, new in zip(one[arm], two[arm]):
                    np.testing.assert_allclose(new[:following], old[:following], atol=1e-12)
                    assert np.abs(new[following:] - old[following:]).max() > 1e-6


def test_a_failed_check_stops_before_calibration(monkeypatch):
    """Negative controls: a C_t that reads its own day and a corner off its history both end the run before CAL."""
    frozen, history = original.past_covariance, original.variance_path

    def same_day(rows):
        covariance, intensity = frozen(rows)
        return np.roll(covariance, -1, axis=0), intensity

    def other_history(Y):
        path, intensity = history(Y)
        return path + 1.0, intensity

    for name, faulty, status, tables in (
            ("past_covariance", same_day, "CAUSALITY_VIOLATION", ["PROFILE", "CAUSALITY"]),
            ("variance_path", other_history, "IDENTITY_VIOLATION", ["PROFILE", "CAUSALITY", "IDENTITIES"])):
        saved = []
        with monkeypatch.context() as patch:
            patch.setattr(run, name, faulty)
            assert run.run_study(SEED, lambda table, rows: saved.append(table), TINY) == status
        assert saved == tables


def test_the_first_strict_hit_ignores_ties_and_days_before_the_start():
    """A value before day 65 and a tie with the cutoff do not alarm; an infinite cutoff never does."""
    path = np.zeros((1, 375))
    path[0, [10, 99, 139, 200]] = 9.0, 1.0, 1.5, 9.0
    days = run.first_hits(path, [dict(cutoff=1.0), dict(cutoff=float("inf"))])
    np.testing.assert_array_equal(days, [[140], [-1]])


def test_paired_first_hits_average_signs_within_a_base():
    """Hand-computed contrasts of supplied hit days: capped loss, recall, prealarms, HOLD alarms and interaction."""
    days = {
        "A_I_PENALTY_I": [[135, -1], [145, 260]], "A_I_PENALTY_C": [[130, 225], [130, -1]],
        "A_C_PENALTY_I": [[165, -1], [165, -1]], "A_C_PENALTY_C": [[127, 175], [129, 175]],
        "A_STAGED_PENALTY_C": [[127, 100], [129, 175]]}
    quiet = dict(dict.fromkeys(days, [-1, 300, -1, -1]), A_I_PENALTY_I=[70, -1, -1, -1], A_I_PENALTY_C=[-1] * 4)
    cuts = {arm: run.calibrate({name: np.arange(20.0) for name in run.STRATA}) for arm in run.ARMS}
    hits, hold = ({(name, arm): np.array([values[arm]] * 3) for name in run.STRATA for arm in run.ARMS}
                  for values in (days, quiet))
    risk = run.hold_rows(cuts, hold)
    table = pd.DataFrame(run.paired_rows(cuts, hold, hits, risk))
    expected = {
        ("CAPPED_LOSS", "PENALTY_AT_A_I"): -11.25, ("CAPPED_LOSS", "PENALTY_AT_A_C"): -56.0,
        ("CAPPED_LOSS", "COEFFICIENT_AT_I"): 12.5, ("CAPPED_LOSS", "COEFFICIENT_AT_C"): -32.25,
        ("CAPPED_LOSS", "INTERACTION"): -44.75, ("USEFUL_RECALL", "STAGED_SCALAR_AT_C"): -0.25,
        ("EARLY_SHARE", "STAGED_SCALAR_AT_C"): 0.25, ("EPOCH_ALARM", "PENALTY_AT_A_I"): -0.25}
    for (outcome, edge), value in expected.items():
        rows = table[(table["outcome"] == outcome) & (table["edge"] == edge)]
        assert len(rows) == 6 and set(rows["n_base"]) == {4 if outcome == "EPOCH_ALARM" else 2}
        np.testing.assert_allclose(rows["estimate"], value)
    edge = table[table["edge"] == "PENALTY_AT_A_I"]
    assert set(edge["arm_hold_risk"]) == {0.0} and set(edge["reference_hold_risk"]) == {0.25}
    interaction = table[table["edge"] == run.INTERACTION]
    assert set(interaction["reading"]) == {"DESCRIPTIVE"} and interaction["arm_hold_risk"].isna().all()
    counts = pd.DataFrame(run.outcome_rows(cuts, hits, risk))
    counts = counts[counts["arm"] == run.STAGED]
    assert set(counts["count_early"]) == {1} and set(counts["count_useful"]) == {3}


def test_roles_are_disjoint_and_scoring_reads_no_truth(inputs):
    """Role roots and rows are distinct, an undeclared role is refused and no law or stratum reaches the score."""
    seeds = (run.SEED, i01.SEED, i01.DIAGONAL_SEED, original.SEED)
    roots = [root_seed(seed, K, role, "NOISE") for seed in seeds for role in ROLES]
    assert len(set(roots)) == len(roots)
    rows = [delivered(inputs, role, 1)[0][2][0, :100]
            for role in ("DEV_NULL", "DEV_ALT", "NORM", "CAL", "HOLD", "ALT")]
    for one, two in combinations(rows, 2):
        assert not np.isclose(one, two).all(axis=-1).any()
    with pytest.raises(ValueError):
        delivered(inputs, "UNDECLARED")
    assert list(inspect.signature(run.score_arms).parameters) == ["operators", "raw", "role", "ledger"]


def test_every_role_is_drawn_after_the_previous_table(study):
    """Checks precede CAL, cutoffs are saved before the first HOLD path and HOLD risk before the first ALT path."""
    status, events, _ = study
    assert status == "COMPLETE"
    assert list(dict.fromkeys(events)) == [
        "DEV_NULL", "PROFILE SAVED", "CAUSALITY SAVED", "IDENTITIES SAVED", "CAL", "CALIBRATION SAVED", "HOLD",
        "HOLD SAVED", "ALT", "OUTCOMES SAVED", "PAIRED SAVED", "COST SAVED"]


def test_tables_are_complete_and_keep_non_gains(study):
    """Every arm, stratum, alpha and path is reported, cutoffs are composite and each non-gain is flagged."""
    _, _, tables = study
    expected = dict(PROFILE=1, CAUSALITY=10, IDENTITIES=8, CALIBRATION=15, HOLD=30, OUTCOMES=30, PAIRED=216, COST=6)
    assert {name: len(table) for name, table in tables.items()} == expected
    assert tables["CAUSALITY"]["past_only"].all() and tables["IDENTITIES"]["holds"].all()
    cal = tables["CALIBRATION"]
    np.testing.assert_array_equal(cal["cutoff"], cal[["cutoff_clean", "cutoff_quarter_x2"]].max(axis=1))
    counts = tables["OUTCOMES"][["count_early", "count_useful", "count_late", "count_absent"]]
    assert (counts.sum(axis=1) == 2 * TINY["n_alt"]).all()
    paired = tables["PAIRED"]
    primary = paired["outcome"].isin(list(i01.BETTER)) & (paired["edge"] != run.INTERACTION)
    assert (paired["non_gain"] == (primary & (paired["reading"] != run.GAIN))).all()


def test_the_plan_is_written_first_and_the_gate_stops_the_run(tmp_path):
    """An exceeded projection leaves the plan and profile only; invalid or repeated requests write nothing."""
    output = tmp_path / "gate"
    assert run.main(["--output", str(output), "--max-seconds", "1e-9"]) == 1
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", "PROFILE.csv"}
    record = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    assert record["seed"] == run.SEED == 2026122603 and record["size_profile"] == "DEFAULT"
    assert record["sizes"] == dict(n_cal=256, n_hold=512, n_alt=128) and record["width"] == 20
    assert list(record["strata"]) == ["CLEAN", "QUARTER_X2"]
    assert record["formula"]["r1"] == dict(original.FORMULA)
    assert set(record["edges"]) == {*run.EDGES, run.INTERACTION}
    for extra in (["--n-cal", "1"], ["--seed", "-1"], []):
        with pytest.raises(SystemExit):
            run.main(["--output", str(tmp_path / "refused" if extra else output), *extra])
    assert not (tmp_path / "refused").exists()
