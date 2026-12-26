"""I01: cutoffs stay inside one background, roles are disjoint and ordered, and the R1 score is reused unchanged."""
import json
import math
from itertools import combinations, product
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i01 as run
from experiments import ia_day_variance_score as original
from experiments.ia_day_design import ROLES, root_seed
from experiments.pca_info_direction import page_path
from experiments.pca_info_direction_run import ONSET, USEFUL_LAST, WINDOWS

SEED, BASES, K = 7, range(2), run.K20
TINY = dict(n_norm=2, n_dev_alt=2, n_cal=20, n_hold=4, n_alt=4)


@pytest.fixture(scope="module")
def inputs():
    """Worlds, fitted operators and strata of the test seed."""
    return run.make_inputs(SEED, K)


@pytest.fixture(scope="module")
def study():
    """(status, ordered draw and save events, {table: frame}) of one tiny complete run."""
    events, tables, deliver = [], {}, run.deliver_law

    def spy(world, cell, role, bases):
        events.append(role)
        return deliver(world, cell, role, bases)

    def save(name, rows):
        events.append(f"{name} SAVED")
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "deliver_law", spy)
        status = run.run_study(SEED, K, save, TINY)
    return status, events, tables


def delivered(inputs, background, stratum, role):
    """(operators, raw rows, law) of one background and stratum on the test bases."""
    worlds, operators, cells = inputs
    return operators[background], *run.deliver_law(worlds[background], cells[stratum], role, BASES)


def test_the_original_score_and_formula_are_reused():
    """The kernel, metric and increment are the R1 objects themselves, not copies."""
    for name in ("score", "past_covariance", "direction", "working_increments", "conditional_covariance", "FORMULA"):
        assert getattr(run, name) is getattr(original, name)
    assert run.SEED != original.SEED


def test_a_cutoff_never_reads_another_background():
    """Raising every GARCH maximum moves GARCH cutoffs only; each cutoff is the larger of its own two strata."""
    rng = np.random.default_rng(3)
    maxima = {key: rng.random(20) for key in product(run.BACKGROUNDS, run.STRATA, run.ARMS)}
    raised = {key: values + 100.0 * (key[0] == "GARCH_T7") for key, values in maxima.items()}
    own, other = run.frozen_cuts(maxima), run.frozen_cuts(raised)
    assert set(own) == set(product(run.BACKGROUNDS, run.ARMS))
    for key, records in own.items():
        for before, after in zip(records, other[key]):
            assert before["cutoff"] == max(before["cutoff_clean"], before["cutoff_quarter_x2"])
            if not before["attainable"]:
                assert before["cutoff"] == after["cutoff"] == math.inf
            elif key[0] == "GARCH_T7":
                assert after["cutoff"] == pytest.approx(before["cutoff"] + 100.0)
            else:
                assert after["cutoff"] == before["cutoff"]


def test_roles_have_distinct_roots_and_rows(inputs):
    """No two roles share a root seed or a row, and no role shares a root with the published R1 seed."""
    roots = [root_seed(seed, K, role, "NOISE") for seed in (run.SEED, original.SEED) for role in ROLES]
    assert len(set(roots)) == len(roots)
    for background in run.BACKGROUNDS:
        rows = [delivered(inputs, background, "CLEAN", role)[1][:2]
                for role in ("DEV_NULL", "DEV_ALT", "NORM", "CAL", "HOLD", "ALT")]
        for one, two in combinations(rows, 2):
            assert not np.isclose(one[:, :ONSET - 1], two[:, :ONSET - 1]).all(axis=-1).any()


def test_strata_of_a_background_share_noise_until_the_onset(inputs):
    """QUARTER_X2 rows equal the CLEAN rows before day 126 and differ from that day on."""
    for background in run.BACKGROUNDS:
        clean, scaled = (delivered(inputs, background, stratum, "CAL")[1] for stratum in run.STRATA)
        np.testing.assert_array_equal(clean[:, :ONSET - 1], scaled[:, :ONSET - 1])
        assert np.abs(clean[:, ONSET - 1:] - scaled[:, ONSET - 1:]).max() > 0.0


def test_metric_states_rebuild_the_scored_paths(inputs):
    """The recorded increments give the R1 paths back; recorded conditions, shrinkage and errors are coherent."""
    for background in run.BACKGROUNDS:
        operators, raw, law = delivered(inputs, background, "QUARTER_X2", "NORM")
        states, (paths, intensity) = run.metric_states(operators, raw, law), run.score(operators, raw, law, "NORM", [])
        scored = {arm: {name: values[:, run.BURN:] for name, values in terms.items()} for arm, terms in states.items()}
        for arm, terms in states.items():
            members = [page_path(terms[f"increment_w{window}"]) for window in WINDOWS]
            np.testing.assert_allclose(np.maximum.reduce(members), paths[arm], rtol=1e-9, atol=1e-9)
            assert np.isfinite(scored[arm]["condition"]).all() and scored[arm]["condition"].min() >= 1.0 - 1e-9
        np.testing.assert_allclose(scored[run.ANCHOR]["condition"], 1.0)
        np.testing.assert_array_equal(scored[run.ORACLE]["norm_error"], 0.0)
        np.testing.assert_array_equal(scored[run.VARIANCE]["shrinkage"], intensity[:, run.BURN:])
        assert scored[run.VARIANCE]["norm_error"].min() > 0.0


def test_a_large_shift_alarms_in_the_useful_window_and_the_null_does_not(inputs):
    """Positive control: four FIT SD on every coordinate from day 126 alarms by day 250 in both deployable arms."""
    operators, raw, law = delivered(inputs, "GAUSSIAN", "CLEAN", "HOLD")
    shifted = raw.copy()
    shifted[:, ONSET - 1:] += 4.0 * operators.fit.scale
    for rows, alarmed in ((raw, False), (shifted, True)):
        paths, _ = run.score(operators, rows, law, "HOLD", [])
        for arm in (run.ANCHOR, run.VARIANCE):
            days = run.first_hits(paths[arm], [dict(cutoff=12.0)])
            assert ((days >= ONSET) & (days <= USEFUL_LAST)).all() if alarmed else (days == -1).all()


def test_a_score_that_reads_the_future_stops_the_run(monkeypatch):
    """Negative control: a path that uses the last row is refused before NORM or CAL is drawn."""
    frozen, saved = run.score, []

    def leaking(operators, raw, law, role, ledger):
        paths, intensity = frozen(operators, raw, law, role, ledger)
        return {arm: path + raw[:, -1, :1] for arm, path in paths.items()}, intensity

    monkeypatch.setattr(run, "score", leaking)
    assert run.run_study(SEED, K, lambda name, rows: saved.append(name), TINY) == "CAUSALITY_VIOLATION"
    assert saved == ["PROFILE", "CAUSALITY"]


def test_every_role_is_drawn_after_the_previous_table(study):
    """Cutoffs are saved before the first HOLD path and HOLD risk before the first ALT path."""
    status, events, _ = study
    assert status == "COMPLETE"
    assert list(dict.fromkeys(events)) == [
        "DEV_NULL", "PROFILE SAVED", "CAUSALITY SAVED", "NORM", "DEV_ALT", "METRIC SAVED", "CAL", "CALIBRATION SAVED",
        "HOLD", "HOLD SAVED", "ALT", "OUTCOMES SAVED", "PAIRED SAVED", "COST SAVED"]


def test_tables_cover_every_background_and_keep_all_paths(study):
    """Row counts are complete, every ALT path has one first-hit class and past-only gaps are below tolerance."""
    _, _, tables = study
    expected = dict(PROFILE=1, CAUSALITY=18, METRIC=288, CALIBRATION=27, HOLD=54, OUTCOMES=54, PAIRED=324, COST=14)
    assert {name: len(table) for name, table in tables.items()} == expected
    assert tables["CAUSALITY"]["past_only"].all() and (tables["CAUSALITY"]["later_path_change"] > 0.0).all()
    for name in ("CAUSALITY", "METRIC", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED"):
        assert set(tables[name]["background"]) == set(run.BACKGROUNDS)
    counts = tables["OUTCOMES"][["count_early", "count_useful", "count_late", "count_absent"]]
    assert (counts.sum(axis=1) == 2 * TINY["n_alt"]).all()
    cal = tables["CALIBRATION"]
    assert cal.loc[cal["nominal_alpha"] == 0.05, "attainable"].all()
    assert (tables["COST"]["seconds"] > 0.0).all()


def test_non_gains_are_labelled():
    """A gain needs a favourable interval and no higher attained HOLD risk; everything else is a non-gain."""
    low = dict(estimate=-3.0, lower=-5.0, upper=-1.0)
    assert run.reading("CAPPED_LOSS", low, 0.04, 0.05) == run.GAIN
    assert run.reading("CAPPED_LOSS", low, 0.06, 0.05) == "GAIN_AT_HIGHER_HOLD_RISK"
    assert run.reading("USEFUL_RECALL", low, 0.04, 0.05) == "LOSS"
    assert run.reading("CAPPED_LOSS", dict(estimate=0.0, lower=-1.0, upper=1.0), 0.04, 0.05) == "NOT_RESOLVED"
    assert run.reading("EPOCH_ALARM", low, 0.04, 0.05) == "DESCRIPTIVE"


def test_paired_rows_flag_every_primary_non_gain(study):
    """The flag is set exactly on primary outcomes without a gain at no higher HOLD risk."""
    paired = study[2]["PAIRED"]
    primary = paired["outcome"].isin(run.BETTER)
    assert (paired["non_gain"] == (primary & (paired["reading"] != run.GAIN))).all()
    assert (paired.loc[~primary, "reading"] == "DESCRIPTIVE").all()


def test_plan_is_written_first_and_the_time_gate_stops_the_run(tmp_path):
    """An exceeded projection leaves the plan and the profile only, with the exact formula and scope recorded."""
    output = tmp_path / "gate"
    assert run.main(["--output", str(output), "--max-seconds", "1e-9"]) == 1
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", "PROFILE.csv"}
    record = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    assert record["formula"] == dict(original.FORMULA) and record["seed"] == run.SEED and record["width"] == K
    assert record["calibration"]["backgrounds"] == list(run.BACKGROUNDS)
    assert record["calibration"]["strata"] == list(run.STRATA) == ["CLEAN", "QUARTER_X2"]
    assert len(set(record["role_roots"].values())) == len(record["role_roots"])


@pytest.mark.parametrize("extra", [["--n-cal", "1"], ["--seed", "-1"], ["--max-seconds", "0"]])
def test_invalid_arguments_are_refused(tmp_path, extra):
    """Too few bases, a negative seed or no time budget end before any directory is made."""
    output = tmp_path / "refused"
    with pytest.raises(SystemExit):
        run.main(["--output", str(output), *extra])
    assert not output.exists()


def test_the_root_seed_is_new():
    """No other experiment module names this root seed."""
    own = Path(run.__file__)
    others = [path for path in own.parent.glob("*.py") if path.name != own.name]
    assert not [path.name for path in others if str(run.SEED) in path.read_text(encoding="utf-8")]


def test_the_diagonal_arm_is_the_original_score_under_the_diagonal_of_c(inputs):
    """diag(C_t) is positive with the full-matrix intensity, and each path is the R1 path under that matrix."""
    for background, role in zip(run.BACKGROUNDS, ("CAL", "HOLD", "ALT")):
        operators, raw, law = delivered(inputs, background, "QUARTER_X2", role)
        frozen, _ = original.score(operators, raw, law, role, [])
        paths, _ = run.score_arms(operators, raw, law, role, [], diagonal=True)
        assert list(paths) == [*run.ARMS, run.DIAGONAL]
        for arm in run.ARMS:
            np.testing.assert_array_equal(paths[arm], frozen[arm])
        Y, _ = operators.transform(run.OPERATOR, operators.fit.canonical(raw))
        assert len(Y) == len(paths[run.DIAGONAL])
        for rows, means, path in zip(Y, original.window_means(Y), paths[run.DIAGONAL]):
            (full, expected), (own, intensity) = original.past_covariance(rows), run.diagonal_covariance(rows)
            values = np.diagonal(full, axis1=1, axis2=2)
            explicit = np.stack([np.diag(day) for day in values])
            assert values.min() > 0.0
            np.testing.assert_array_equal(own, explicit)
            np.testing.assert_array_equal(intensity, expected)
            increments = original.working_increments(rows[run.BURN:], *original.direction(means, explicit))
            members = page_path(np.pad(increments, ((run.BURN, 0), (0, 0))).T.copy())
            np.testing.assert_allclose(path, members.max(axis=0), rtol=1e-9, atol=1e-9)
        assert np.abs(paths[run.DIAGONAL] - paths[run.VARIANCE]).max() > 1e-6


def test_the_diagonal_study_adds_one_arm_and_moves_no_original_row(study):
    """The opt-in run scores the arm in every role, past-only, and repeats each I01 row at the same seed."""
    tables = {}

    def save(name, rows):
        tables[name] = pd.DataFrame(rows)

    assert run.run_study(SEED, K, save, TINY, diagonal=True) == "COMPLETE"
    expected = dict(PROFILE=1, CAUSALITY=24, METRIC=384, CALIBRATION=36, HOLD=72, OUTCOMES=72, PAIRED=540, COST=17)
    assert {name: len(table) for name, table in tables.items()} == expected
    for name in ("CAUSALITY", "METRIC", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED"):
        table = tables[name]
        new = table["edge"].isin(run.DIAGONAL_EDGES) if name == "PAIRED" else table["arm"] == run.DIAGONAL
        pd.testing.assert_frame_equal(table[~new].reset_index(drop=True), study[2][name])
    causality = tables["CAUSALITY"]
    own = causality[causality["arm"] == run.DIAGONAL]
    assert len(own) == 6 and own["past_only"].all() and (own["later_path_change"] > 0.0).all()
    cost = tables["COST"]
    assert set(cost.loc[cost["suite"] == run.DIAGONAL, "cohort"]) == {"CAL", "HOLD", "ALT"}


def test_the_diagonal_plan_has_its_own_seed_and_names_both_contrasts(tmp_path):
    """The flag alone selects the I02 root seed, whose role roots are disjoint from I01, and declares the new arm."""
    output = tmp_path / "diagonal"
    assert run.main(["--output", str(output), "--diagonal", "--max-seconds", "1e-9"]) == 1
    record = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    plain = run.design_record(run.SEED, K, dict(run.SIZES), run.TIME_LIMIT)
    assert record["seed"] == run.DIAGONAL_SEED == 2026122602 and record["size_profile"] == "DEFAULT"
    assert not set(record["role_roots"].values()) & set(plain["role_roots"].values())
    assert set(record["arms"]) == {*plain["arms"], run.DIAGONAL} and record["arms"][run.DIAGONAL]["deployable"]
    for edge, pair in run.DIAGONAL_EDGES.items():
        assert record["edges"][edge] == " MINUS ".join(pair)
    assert set(run.DIAGONAL_EDGES.values()) == {(run.DIAGONAL, run.ANCHOR), (run.VARIANCE, run.DIAGONAL)}
    assert "DIAGONAL_METRIC" not in record["not_run"] and {"WEAK_J", "EQUAL_J"} <= set(record["not_run"])


@pytest.fixture(scope="module")
def selected():
    """(status, {table: frame}) of one tiny complete run of the I04 scope."""
    tables = {}

    def save(name, rows):
        tables[name] = pd.DataFrame(rows)

    return run.run_study(SEED, K, save, TINY, **run.SELECTED_SCOPE), tables


def test_the_selected_scope_is_exact_positive_and_past_only_at_k97():
    """With no generator truth supplied, K97 paths equal the R1 paths, C_t is positive and hits are first and strict."""
    worlds, fitted, cells = run.make_inputs(SEED, run.K97, run.SELECTED_SCOPE["backgrounds"])
    assert list(worlds) == list(fitted) == ["GARCH_T7"]
    operators = fitted["GARCH_T7"]
    for stratum in run.STRATA:
        raw, law = run.deliver_law(worlds["GARCH_T7"], cells[stratum], "ALT", BASES[:1])
        frozen, states = original.score(operators, raw, law, "ALT", [])
        paths, intensity = run.score_arms(operators, raw, None, "ALT", [], diagonal=True, oracle=False)
        assert tuple(paths) == run.SELECTED_ARMS
        np.testing.assert_array_equal(intensity, states)
        for arm in (run.ANCHOR, run.VARIANCE):
            np.testing.assert_array_equal(paths[arm], frozen[arm])
        changed = raw.copy()
        changed[:, run.PREFIX:] += 4.0 * operators.fit.scale
        moved, _ = run.score_arms(operators, changed, None, "ALT", [], diagonal=True, oracle=False)
        for arm, path in paths.items():
            top, gap = path.max(), np.abs(moved[arm] - path)
            assert top > 0.0 and gap[:, :run.PREFIX].max() <= run.TOLERANCE < gap[:, run.PREFIX:].max()
            days = run.first_hits(path, [dict(cutoff=0.5 * top), dict(cutoff=top)])
            expected = [next((day for day, value in enumerate(row, 1) if value > 0.5 * top), -1) for row in path]
            np.testing.assert_array_equal(days, [expected, [-1, -1]])
        Y, _ = operators.transform(run.OPERATOR, operators.fit.canonical(raw))
        for rows in Y:
            (full, weight), (diagonal, _) = run.past_covariance(rows), run.diagonal_covariance(rows)
            assert weight.min() >= 1.0 / run.MEMORY
            for covariance in (full, diagonal):
                assert (np.linalg.eigvalsh(covariance)[:, 0] >= weight * (1.0 - 1e-6)).all()


def test_the_selected_study_repeats_the_garch_rows_without_an_oracle(study, selected):
    """At one seed the restricted run gives the I01 GARCH rows of both shared arms, and scores one family only."""
    status, tables = selected
    assert status == "COMPLETE"
    expected = dict(PROFILE=1, CAUSALITY=6, METRIC=96, CALIBRATION=9, HOLD=18, OUTCOMES=18, PAIRED=108, COST=14)
    assert {name: len(table) for name, table in tables.items()} == expected
    for name in ("CAUSALITY", "METRIC", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED"):
        column, shared = "arm", [run.ANCHOR, run.VARIANCE]
        if name == "PAIRED":
            column, shared = "edge", ["VARIANCE_MINUS_ANCHOR"]
        own, published = (
            table[(table["background"] == "GARCH_T7") & table[column].isin(shared)].reset_index(drop=True)
            for table in (tables[name], study[2][name]))
        pd.testing.assert_frame_equal(own, published)
        assert set(tables[name]["background"]) == {"GARCH_T7"} and run.ORACLE not in set(tables[name]["arm"])
    assert tables["CAUSALITY"]["past_only"].all() and not tables["PAIRED"]["privileged"].any()
    assert set(tables["PAIRED"]["edge"]) == {"VARIANCE_MINUS_ANCHOR", *run.DIAGONAL_EDGES}
    assert (tables["METRIC"]["norm_error_access"] == run.TRUTH_ACCESS).all()
    cost = tables["COST"].pivot(index="cohort", columns="suite", values="scored_paths")
    for suite in ("ALL_ARMS_WALL", *run.SELECTED_ARMS):
        assert cost.loc[["CAL", "HOLD", "ALT"], suite].tolist() == [40, 8, 16]


def test_the_selected_plan_declares_k97_its_own_roots_and_sizes(tmp_path, monkeypatch):
    """The flag alone fixes width, seed, sizes, budget and scope, and the plan names no oracle or other family."""
    output, calls = tmp_path / "selected", []

    def capture(*plan, **scope):
        calls.append((plan, scope))
        return "COMPLETE"

    monkeypatch.setattr(run, "run_study", capture)
    assert run.main(["--output", str(output), "--selected"]) == 0
    ((seed, width, _, sizes, limit), scope), = calls
    record = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    assert (seed, width, limit) == (2026122604, 97, 1500.0)
    assert sizes == dict(n_norm=64, n_dev_alt=32, n_cal=512, n_hold=1024, n_alt=256)
    assert scope == dict(diagonal=True, oracle=False, backgrounds=("GARCH_T7",))
    assert (record["seed"], record["width"], record["sizes"], record["seconds_limit"]) == (seed, width, sizes, limit)
    assert record["size_profile"] == "DEFAULT" and record["calibration"]["backgrounds"] == ["GARCH_T7"]
    assert record["calibration"]["alphas"] == [0.01, 0.025, 0.05] and "K97" not in record["not_run"]
    assert set(record["arms"]) == set(run.SELECTED_ARMS) and "oracle" not in record["formula"]
    assert set(record["edges"]) == {"VARIANCE_MINUS_ANCHOR", *run.DIAGONAL_EDGES}
    others = {str(root_seed(other, width, role, "NOISE"))
              for other in (run.SEED, run.DIAGONAL_SEED, original.SEED) for role in ROLES}
    assert len(set(record["role_roots"].values()) - others) == len(ROLES)


@pytest.mark.parametrize("extra", [["--width", "20"], ["--diagonal"]])
def test_the_selected_scope_refuses_another_width_or_scope(tmp_path, extra):
    """The I04 scope has one width and is not combined with the I02 flag."""
    output = tmp_path / "refused"
    with pytest.raises(SystemExit):
        run.main(["--output", str(output), "--selected", *extra])
    assert not output.exists()
