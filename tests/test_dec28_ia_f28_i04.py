"""Focused checks of the F28-I04 tail kernel, its two controls, the paired fixture and the DEV gate."""
import ast
import hashlib
import json
from dataclasses import fields
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import dec28_ia_f28_i04 as run
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.monitors import epoch_tail_bank as bank
from jepadrift.monitors.cusum import cusum_max_bilateral

CLOCK, NAMES = bank.ScoringClock(first=3, last=12), ("A", "B")
SMALL = dict(DEV=39, SCORE_FIT=39, CAL=39, HOLD=4, ALT=2)


def scores(seed, paths):
    """(paths, 12, 2) integer-valued scores in unequal units, hence with exact ties."""
    return np.random.default_rng(seed).integers(0, 60, size=(paths, 12, 2)) * np.array([1.0, 8.0])


def epochs(maxima):
    """(paths, 12, channels) paths that hold their given maxima on every tick."""
    return np.repeat(np.asarray(maxima, dtype=float)[:, None], 12, axis=1)


def fixed(*cutoffs):
    """Thresholds at given cutoffs; their ranks are placeholders."""
    return tuple(bank.StrictThreshold(float(cutoff), 1, 1, Fraction(1, 2)) for cutoff in cutoffs)


def test_kernel_imports_only_numpy_and_the_standard_library():
    tree = ast.parse(Path(bank.__file__).read_text())
    found = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    found |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert found == {"hashlib", "json", "math", "dataclasses", "fractions", "types", "numpy"}


def test_ties_count_against_the_score_and_units_saturate():
    tail_map = bank.fit_tail_map(epochs([[4.0], [2.0], [1.0], [2.0]]), CLOCK, ("A",))
    paths = epochs([[0.0], [1.0], [2.0], [2.5], [4.0], [4.5], [1e12]])
    paths[:, :2] = np.nan
    units = bank.tail_units(paths, tail_map)
    assert (units[:, :2] == 0.0).all()
    np.testing.assert_allclose(units[:, -1, 0], np.log(5.0 / np.array([5, 5, 4, 2, 2, 1, 1])), rtol=1e-14)
    ceiling = tail_map.levels[0]
    assert units[0, -1, 0] == 0.0 and units[5, -1, 0] == units[6, -1, 0] == ceiling
    assert (bank.first_crossings(bank.joint_path(paths, tail_map), *fixed(ceiling), CLOCK) == -1).all()
    assert tail_map.raw_cutoffs(ceiling).tolist() == [np.inf]


def test_tail_alarms_equal_alarms_at_the_implied_raw_cutoffs():
    fit, new = scores(1, 50), scores(2, 40)
    tail_map = bank.fit_tail_map(fit, CLOCK, NAMES)
    assert len(np.unique(tail_map.sorted_maxima[:, 0])) < 50
    for cutoff in tail_map.levels[::7]:
        joint = bank.first_crossings(bank.joint_path(new, tail_map), *fixed(cutoff), CLOCK)
        members = bank.first_member_crossings(new, fixed(*tail_map.raw_cutoffs(cutoff)), CLOCK)
        np.testing.assert_array_equal(joint, members)
    assert (joint > 0).any()


def test_tail_map_ignores_channel_units_and_the_naive_scale_does_not():
    fit, new, units = scores(3, 50), scores(4, 20), np.array([0.25, 16.0])
    before = bank.tail_units(new, bank.fit_tail_map(fit, CLOCK, NAMES))
    after = bank.tail_units(new * units, bank.fit_tail_map(fit * units, CLOCK, NAMES))
    np.testing.assert_array_equal(after, before)
    raw, moved = (bank.scaled_path(values, (1.0, 4.0), CLOCK) for values in (new, new * units))
    assert not np.allclose(raw, moved)


def test_prefix_causality_and_warm_up():
    tail_map, new = bank.fit_tail_map(scores(5, 50), CLOCK, NAMES), scores(6, 10)
    later, early = new.copy(), new.copy()
    later[:, 7:] += 1e6
    early[:, :2] = np.inf
    for path in (lambda x: bank.tail_units(x, tail_map), lambda x: bank.scaled_path(x, (1.0, 4.0), CLOCK)):
        whole = path(new)
        np.testing.assert_array_equal(path(later)[:, :7], whole[:, :7])
        np.testing.assert_array_equal(path(new[:, :7]), whole[:, :7])
        np.testing.assert_array_equal(path(early), whole)
        assert (path(later)[:, 7:] != whole[:, 7:]).any() and (np.diff(whole, axis=1) >= 0.0).all()
    with pytest.raises(ValueError):
        bank.fit_tail_map(new[:, :7], CLOCK, NAMES)


def test_strict_ranks_match_the_existing_rule_and_members_split_alpha():
    cal, tail_map = scores(7, 512), bank.fit_tail_map(scores(8, 100), CLOCK, NAMES)
    path = bank.joint_path(cal, tail_map)
    joint, members = bank.fit_joint_threshold(path, CLOCK, 0.05), bank.fit_member_thresholds(cal, CLOCK, 0.05)
    assert (joint.cutoff, joint.rank) == strict_cutoff(path[:, -1], 0.05) and joint.rank == 488
    for member, values in zip(members, bank.epoch_maxima(cal, CLOCK).T):
        assert (member.cutoff, member.rank) == strict_cutoff(values, 0.025) and member.rank == 501
    assert all(member.attainable for member in bank.fit_member_thresholds(cal[:39], CLOCK, 0.05))
    assert not any(member.attainable for member in bank.fit_member_thresholds(cal[:38], CLOCK, 0.05))


def test_member_union_alarms_at_the_first_strict_crossing_of_any_member():
    paths = np.zeros((4, 12, 2))
    paths[0, 4, 0], paths[0, 6, 0] = 5.0, 6.0
    paths[1, 3, 1], paths[1, 8, 1] = 40.0, 41.0
    paths[2, 5, 1], paths[2, 9, 0] = 41.0, 6.0
    paths[3, 1] = 100.0
    assert bank.first_member_crossings(paths, fixed(5.0, 40.0), CLOCK).tolist() == [7, 9, 6, -1]


def test_leave_one_out_alarm_share_stays_within_alpha_under_ties():
    pool, tail_map = scores(9, 40), bank.fit_tail_map(scores(10, 60), CLOCK, NAMES)
    alarms = np.zeros(2, dtype=int)
    for i in range(40):
        cal, new = np.delete(pool, i, axis=0), pool[i:i + 1]
        joint = bank.fit_joint_threshold(bank.joint_path(cal, tail_map), CLOCK, 0.05)
        members = bank.fit_member_thresholds(cal, CLOCK, 0.05)
        alarms += (bank.first_crossings(bank.joint_path(new, tail_map), joint, CLOCK)[0] > 0,
                   bank.first_member_crossings(new, members, CLOCK)[0] > 0)
    assert alarms.max() <= 2


def test_channel_scores_match_the_scalar_bilateral_page():
    rows = run.observe(run.innovations("DEV", 2))
    paths = run.channel_scores(rows)
    assert paths.shape == (2, 375, 2) and (paths[:, :64] == 0.0).all()
    for b in range(2):
        location = cusum_max_bilateral(rows[b, 64:, 0], 0.125)
        shape = cusum_max_bilateral(rows[b, 64:, 1] ** 2 - 1.0, 0.25)
        np.testing.assert_allclose(paths[b].max(axis=0), [location, shape], rtol=1e-12)


def test_rows_are_correlated_and_every_change_is_paired_and_confined():
    response = run.observe(np.eye(2)[None])[0]
    np.testing.assert_allclose(response.T @ response, [[1.0, 0.5], [0.5, 1.0]], atol=1e-15)
    rows, inside = run.observe(run.innovations("ALT", 3)), slice(125, 189)
    for axis, (target, changes) in enumerate(run.TARGETS.items()):
        for change in changes:
            moved = run.inject(rows, target, change)
            np.testing.assert_array_equal(moved[..., 1 - axis], rows[..., 1 - axis])
            np.testing.assert_array_equal(np.delete(moved, inside, axis=1), np.delete(rows, inside, axis=1))
            expected = rows[:, inside, 0] + change if axis == 0 else rows[:, inside, 1] * change ** 0.5
            np.testing.assert_allclose(moved[:, inside, axis], expected, rtol=1e-12)


def test_roles_and_bases_have_separate_streams():
    first = {run.innovations(role, 2)[base, 0, 0] for role in run.ROLES for base in range(2)}
    assert len(first) == 10
    np.testing.assert_array_equal(run.innovations("CAL", 3)[:2], run.innovations("CAL", 2))


def test_arm_decisions_match_existing_first_hits_and_their_raw_cutoffs():
    values, tail_map = run.null_scores("DEV", 60), run.fit_stage("DEV", 39)
    frozen = run.calibrate(tail_map, values)
    days = run.first_days(values, frozen)
    paths = {run.TAIL: bank.joint_path(values, tail_map), run.SCALED: bank.scaled_path(values, (1.0, 4.0), run.CLOCK)}
    for arm, path in paths.items():
        cutoff = frozen.thresholds()[arm].cutoff
        np.testing.assert_array_equal(days[arm], first_hits(path, (dict(cutoff=cutoff),))[0])
    for arm, cutoffs in frozen.raw_cutoffs().items():
        np.testing.assert_array_equal(days[arm], bank.first_member_crossings(values, fixed(*cutoffs), run.CLOCK))
    maxima = run.epoch_statistics(values, tail_map)
    for row in run.tie_rows(frozen, maxima, maxima):
        assert row["hold_equal_to_a_cal_value"] == 60 and row["cal_at_cutoff"] == row["hold_at_cutoff"] >= 1


def test_signed_and_pooled_denominators_keep_target_families_apart():
    days = np.array([[130, 70, -1], [189, 70, 190]])
    alt, risk = {arm: {target: days for target in run.TARGETS} for arm in run.ARMS}, {arm: {} for arm in run.ARMS}
    table = pd.DataFrame(run.outcome_rows(alt, risk)).set_index(["arm", "target", "sign"])
    names = ["n_base", "n_paths", "count_early", "count_useful", "count_late", "count_absent", "prealarm_bases"]
    assert len(table) == 18
    for target in run.TARGETS:
        assert table.loc[(run.TAIL, target, "PLUS"), names].tolist() == [3, 3, 1, 1, 0, 1, 1]
        assert table.loc[(run.TAIL, target, "BOTH"), names].tolist() == [3, 6, 2, 2, 1, 1, 1]
        assert table.loc[(run.TAIL, target, "BOTH"), "capped_days_estimate"] == pytest.approx(325 / 6)
    paired = pd.DataFrame(run.paired_rows("ALT", alt, risk))
    assert len(paired) == 36 and set(paired["target"]) == set(run.TARGETS) and (paired["estimate"] == 0.0).all()


def test_dev_gate_then_seal_before_hold_before_alt(monkeypatch, tmp_path):
    log, draw, export, write = [], run.innovations, run.save_fair_csv, run.write_json
    monkeypatch.setattr(run, "SIZES", SMALL)
    monkeypatch.setattr(run, "REPEATS", 1)
    monkeypatch.setattr(run, "innovations", lambda role, n: log.append(role) or draw(role, n))
    monkeypatch.setattr(run, "save_fair_csv", lambda rows, path: log.append(path.stem) or export(rows, path))
    monkeypatch.setattr(run, "write_json", lambda path, record: log.append(path.stem) or write(path, record))
    assert run.main(["--stage", "profile", "--output", str(tmp_path / "dev")]) == 0
    assert log == ["DESIGN", *["DEV"] * 6, "PROFILE", "PROJECTION", "RUN"]
    profile = tmp_path / "dev" / "RUN.json"
    sha = hashlib.sha256(profile.read_bytes()).hexdigest()

    def pilot(name, reviewed=sha, ceiling="1e6"):
        log.clear()
        code = run.main(["--stage", "pilot", "--output", str(tmp_path / name), "--profile", str(profile),
                         "--profile-sha256", reviewed, "--ceiling-seconds", ceiling])
        return code, json.loads((tmp_path / name / "RUN.json").read_text())["refusal"], list(log)

    refused = ["DESIGN", "RUN"]
    assert pilot("unreviewed", reviewed="0" * 64) == (3, "NOT_THE_REVIEWED_DEV_PROFILE", refused)
    assert pilot("ceiling", ceiling="1e-9") == (3, "PROJECTION_ABOVE_CEILING", refused)
    with monkeypatch.context() as patch:
        patch.setattr(run, "RHO", 0.4)
        assert pilot("stale") == (3, "DEV_PROFILE_OF_ANOTHER_DESIGN_OR_SOURCE", refused)
    code, refusal, order = pilot("run")
    assert (code, refusal) == (0, None) and order == [
        "DESIGN", "SCORE_FIT", "SCORE_FIT", "CAL", "CALIBRATION", "RAW_CUTOFFS", "SEAL", "HOLD", "HOLD", "HOLD_TIES",
        "HOLD_PAIRED", "HOLD_FIRST_HITS", "ALT", "OUTCOMES", "PAIRED", "ALT_FIRST_HITS", "COST", "READY", "RUN"]
    text, seal = ((tmp_path / "run" / f"{name}.json").read_text() for name in ("READY", "SEAL"))
    ready = json.loads(text)
    assert set(ready) == {field.name for field in fields(run.ReadyRecord)} and not {"/", "\\"} & set(text)
    assert ready["axes"] == ["paths", "ticks", "channels"]
    assert (ready["first_scored_tick"], ready["last_scored_tick"], ready["tick_base"]) == (65, 375, 1)
    assert ready["crossing_operators"]["joint_crossing"] == ">"
    assert ready["kernel_sha256"] == hashlib.sha256(Path(bank.__file__).read_bytes()).hexdigest()
    assert ready["lineage"]["map_sha256"] == json.loads(seal)["map_sha256"]
    with pytest.raises(SystemExit):
        run.main(["--stage", "pilot", "--output", str(tmp_path / "ungated")])
