"""R29-I01: noncommuting SPD design, equal generator KL, strictly past scores and the geometry gate before power."""
import json
from itertools import groupby, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_ia_c09 as c09
from experiments import r29_ia_i01 as run
from experiments.ia_day_design import Observed
from jepadrift.monitors import bridge_scores

BASES = range(2)


@pytest.fixture(scope="module")
def design():
    """The frozen generator design."""
    return run.make_design()


@pytest.fixture(scope="module")
def operators(design):
    """Method side of the first FIT; tests at the declared root open FIT and DEV roles only."""
    return run.make_operators(design, 1)


def test_the_stress_is_spd_has_unit_diagonal_c1_and_does_not_commute(design):
    """Sigma0 has the declared unequal spectrum and C1 differs from the identity in the four declared pairs only."""
    reference, stress = (design.sigmas[frame] for frame in run.FRAMES)
    values = np.linalg.eigvalsh(reference)
    np.testing.assert_allclose(values, np.geomspace(0.5, 4.0, run.K20), rtol=1e-10)
    assert np.linalg.eigvalsh(stress)[0] > 0.0
    inverse = np.linalg.inv(design.factors[run.REFERENCE])
    expected = np.eye(run.K20)
    for first, second in run.PAIRS:
        expected[first, second] = expected[second, first] = run.RHO
    np.testing.assert_allclose(inverse @ stress @ inverse.T, expected, atol=1e-10)
    assert run.geometry_columns(reference, stress)["normalized_commutator"] > 0.01


def test_every_direction_and_frame_has_the_same_generator_kl(design):
    """The 64-day KL uses the covariance of its own frame, and the shift moves days 126..189 only."""
    for (frame, _), shift in design.shifts.items():
        kl = 0.5 * shift @ np.linalg.solve(design.sigmas[frame], shift)
        assert 64 * kl == pytest.approx(64 * run.STRONG_J, rel=1e-10)
    table = pd.DataFrame(run.information_rows(design))
    assert len(table) == 4 and np.ptp(table["window_gaussian_kl"]) < 1e-9
    low, high = (design.shifts[run.STRESS, direction] for direction in run.DIRECTIONS)
    assert abs(low @ np.linalg.solve(design.sigmas[run.STRESS], high)) < 1e-10


def test_the_shift_is_confined_to_the_useful_window(design, operators):
    """Shifted rows equal the null rows of the same base outside days 126..189."""
    null = run.observe(design, operators, 1, run.STRESS, "DEV_ALT", BASES).rows
    moved = run.observe(design, operators, 1, run.STRESS, "DEV_ALT", BASES, "LOW_VARIANCE").rows
    days = np.arange(1, run.LENGTH + 1)
    np.testing.assert_array_equal(
        (moved != null).any(axis=2), np.tile((days >= 126) & (days <= 189), (len(BASES), 1)))
    expected = design.shifts[run.STRESS, "LOW_VARIANCE"] / operators.fit.scale
    np.testing.assert_allclose((moved - null)[:, 125:189], np.broadcast_to(expected, (2, 64, run.K20)), atol=1e-12)


def test_pinned_scores_read_strictly_past_rows_and_frames_share_their_prefix(design, operators):
    """Frames agree through day 125, and changing rows from day 201 keeps every earlier score."""
    assert run.file_digest(bridge_scores.__file__) == c09.SCORER_SHA256
    reference, stress = (run.observe(design, operators, 1, frame, "DEV_NULL", BASES).rows for frame in run.FRAMES)
    np.testing.assert_array_equal(reference[:, :125], stress[:, :125])
    changed = stress.copy()
    changed[:, 200:] = 3.0 - 2.0 * changed[:, 200:]
    own, turned, later = (
        run.i13.arm_scores(operators, Observed(rows, operators.fit)) for rows in (reference, stress, changed))
    assert [run.ARMS[arm] for arm in own] == list(bridge_scores.METRICS)
    for arm in run.ARMS:
        for left, right, last in ((own, turned, 125), (turned, later, 200)):
            np.testing.assert_allclose(left[arm][:, :last], right[arm][:, :last], rtol=0.0, atol=1e-10)
            assert (left[arm][:, last:] != right[arm][:, last:]).any()


def test_delivered_geometry_uses_the_map_and_strictly_lagged_rms_of_the_scores(design, operators):
    """An explicit past-only RMS gives the same mean conditional covariance change as the certificate."""
    table = {row["stage"]: row for row in run.geometry_rows(design, operators, 1, 1)}
    assert list(table) == list(run.i13.STAGES)
    whitener, means = operators.fitted["G0"].whitener, []
    for frame in run.FRAMES:
        rows = run.observe(design, operators, 1, frame, "DEV_NULL", (0,)).rows[0]
        maps = [whitener / (operators.fit.scale * np.sqrt(np.mean(rows[day - 32:day] ** 2, axis=0)))
                for day in range(125, 189)]
        means.append(np.mean([A @ design.sigmas[frame] @ A.T for A in maps], axis=0))
    expected = run.geometry_columns(*means)
    for name, value in expected.items():
        assert table[run.i13.DELIVERED][name] == pytest.approx(value, rel=1e-7, abs=1e-9)
    for row in table.values():
        parts = row["diagonal_change_norm"] ** 2 + row["offdiagonal_change_norm"] ** 2
        assert parts == pytest.approx(row["total_change_norm"] ** 2, rel=1e-10)


@pytest.mark.parametrize("second, passed", [
    ((0.75, 0.10), True), ((0.74, 0.50), False), ((0.99, 0.09), False), (None, False)])
def test_the_gate_needs_both_limits_in_both_fits(second, passed):
    """A FIT below either limit, or a missing FIT, fails; other stages never enter the decision."""
    records = [(1, run.i13.DELIVERED, (0.9, 0.4)), (1, run.i13.RAW, (0.0, 0.0))]
    if second is not None:
        records.append((2, run.i13.DELIVERED, second))
    gate = run.geometry_gate([dict(
        fit_id=fit_id, stage=stage, offdiagonal_share_of_change=share, offdiagonal_over_reference=relative)
        for fit_id, stage, (share, relative) in records])
    assert gate["passed"] is passed


def test_keys_are_separate_for_each_fit_role_and_base():
    """No two FIT IDs, roles or bases share a stream."""
    keys = list(product(run.FIT_IDS, run.ROLES, range(3)))
    assert len({tuple(run.seed_sequence(*key).generate_state(4)) for key in keys}) == len(keys) == 36


def test_losses_and_paired_contrasts_match_known_first_hits():
    """The two losses keep their own windows, and a contrast has one value per base."""
    days = np.array([-1, 100, 130, 200, 300])
    values = run.alt_values(days)
    assert values[run.LOSS_125].tolist() == [125, 125, 5, 75, 125]
    assert values[run.LOSS_64].tolist() == [64, 64, 5, 64, 64]
    assert values[run.RECALL].tolist() == [0, 0, 1, 0, 0] and values[run.PREALARM].tolist() == [0, 1, 0, 0, 0]
    first = dict(zip(run.ARMS, (-1, 140, 130)))
    hits = {(frame, direction, arm): np.full(4, first[arm] if frame == run.STRESS else -1)
            for frame, direction, arm in product(run.FRAMES, run.DIRECTIONS, run.ARMS)}
    rows = [row for fit_id in run.FIT_IDS for row in run.paired_rows(fit_id, "ALT", run.alt_groups(hits))]
    principal = [row for row in rows if row["principal"]]
    assert len(principal) == 4 and {row["estimate"] for row in principal} == {-10.0}
    assert {(row["n_base"], row["n_bases_smaller"], row["design_effect"]) for row in principal} == {(4, 4, 1.0)}
    assert set(run.disposition(rows).values()) == {"FULL_MINUS_DIAGONAL_LOWER_IN_EACH_FIT"}


def recorded(monkeypatch, output, share):
    """(exit code, draws and saved tables in order) of one tiny pilot at a test root and a chosen share limit."""
    events, draw, export = [], run.raw_rows, run.save_fair_csv
    for name, value in dict(ROOT=11, SIZES=dict(CAL=20, HOLD=4, ALT=3), GEOMETRY_BASES=2, MIN_SHARE=share,
                            MIN_RELATIVE=0.0).items():
        monkeypatch.setattr(run, name, value)
    monkeypatch.setattr(run, "raw_rows", lambda design, fit_id, frame, role, *rest: (
        events.append(f"draw {role}") or draw(design, fit_id, frame, role, *rest)))
    monkeypatch.setattr(run, "save_fair_csv", lambda table, path: events.append(path.stem) or export(table, path))
    code = run.main(["pilot", "--output", str(output), "--max-seconds", "1e6", "--max-rss-mb", "1e6"])
    return code, [event for event, _ in groupby(events)]


def test_a_failed_geometry_stops_before_any_final_draw(tmp_path, monkeypatch):
    """An unattainable share limit leaves the certificate and a design-failure status, without CAL, HOLD or ALT."""
    code, events = recorded(monkeypatch, tmp_path / "failed", 1.1)
    assert code == 3 and events == ["draw FIT", "INFORMATION", "draw DEV_NULL", "GEOMETRY"]
    status = json.loads((tmp_path / "failed" / "STATUS.json").read_text())
    assert status["status"] == run.GEOMETRY_FAILED and "DESIGN_FAILURE" in status["disposition"]
    assert not json.loads((tmp_path / "failed" / "GATE.json").read_text())["passed"]


def test_a_passed_gate_saves_cutoffs_before_hold_and_hold_before_alt(tmp_path, monkeypatch):
    """The tiny pilot keeps the role order and reports each FIT, frame, direction and score apart."""
    output = tmp_path / "pilot"
    code, events = recorded(monkeypatch, output, 0.0)
    assert code == 0 and events == [
        "draw FIT", "INFORMATION", "draw DEV_NULL", "GEOMETRY", "draw CAL", "CALIBRATION", "draw HOLD", "HOLD",
        "HOLD_PAIRED", "draw ALT", "OUTCOMES", "PAIRED", "COST"]
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in output.glob("*.csv")}
    assert {name: len(table) for name, table in tables.items()} == dict(
        INFORMATION=4, GEOMETRY=6, CALIBRATION=12, HOLD=12, HOLD_PAIRED=18, OUTCOMES=24, PAIRED=144, COST=6)
    counts = tables["OUTCOMES"][["count_early", "count_useful", "count_late", "count_absent"]]
    assert (counts.sum(axis=1) == 3).all() and set(tables["HOLD"]["n_hold"]) == {4}
