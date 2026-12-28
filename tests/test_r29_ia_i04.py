"""Focused R29-I04 tests: clock, frozen bank, p0 access, paired signs, endpoints, and the gate before final roles."""
import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import r29_ia_i04 as r

DEV_DRAWS = ["NORM", "FIT", "DEV_CAL", "DEV_HOLD", "DEV_ALT"]
SMALL = dict(DEV_CAL=20, DEV_HOLD=6, DEV_ALT=4, CAL=21, HOLD=7, ALT=5)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    return r.make_world(r.Run(tmp_path_factory.mktemp("world")))


@pytest.fixture
def staged(monkeypatch):
    """start(gains) -> list of drawn roles; small roles with flat scores, except learner hits on ALT if it gains."""
    def start(gains):
        drawn, real = [], r.draw

        def draw(role, bases, rows):
            drawn.append(role)
            return real(role, bases, rows)

        def cell_scores(world, contexts, labels, strata):
            scores = {cell: np.zeros((len(labels), r.LENGTH)) for cell in r.CELLS if cell[0] in strata}
            if gains and drawn[-1].endswith("ALT"):
                scores[r.TRUE_P0, r.LEARNER][:, r.ONSET - 1] = 1.0
            return scores

        for name, value in dict(BASES=SMALL, draw=draw, cell_scores=cell_scores).items():
            monkeypatch.setattr(r, name, value)
        return drawn

    return start


def run_dev(directory):
    assert r.main(["dev", "--output", str(directory)]) == 0
    return json.loads((directory / "READY.json").read_text())


def pilot_arguments(dev, output):
    ready = dev / "READY.json"
    return ["pilot", "--output", str(output), "--ready", str(ready), "--ready-sha256", r.file_digest(ready),
            "--max-seconds", "1e6"]


def test_fixed_clock_and_declared_constants():
    assert (r.LENGTH, r.FIRST_SCORED, r.ONSET, r.OFFSET, r.WINDOWS) == (375, 65, 126, 251, (125, 64))
    assert (r.SCORED_TICKS[0], r.SCORED_TICKS[-1], len(r.SCORED_TICKS)) == (65, 375, 311)
    assert r.STARTS == (65, 89, 113, 137, 161, 185, 209, 233, 257, 281, 305, 329, 353)
    assert r.ETAS == (-0.4, -0.2, -0.1, 0.1, 0.2, 0.4)
    assert [r.BASES[role] for role in r.STAGES["FINAL"]] == [512, 1024, 128]
    assert np.abs(r.DIRECTION).min() > 0.2 and np.linalg.norm(r.DIRECTION) == pytest.approx(1.0)
    assert dict(r.STAGE_STRATA) == dict(DEV=(r.TRUE_P0,), FINAL=(r.TRUE_P0, r.FITTED_P0))
    run = r.Run(None)
    run.costs.append(dict(seconds=2.0, scored_paths=4))
    assert r.profile_rows(run, 1.0)[0]["final_projected_seconds"] == 1.0 + 2 * 0.5 * (512 + 1024 + 2 * 128)


def test_bank_has_17_frozen_norm_standardized_columns_and_matched_signs(world):
    contexts = r.draw("NORM", (0,), r.ROWS["NORM"])[0][0]
    columns = r.bank_columns(world, contexts)
    assert columns.shape == (4096, 17) and (columns[:, 0] == 1.0).all() and np.abs(contexts).max() <= 1.0
    np.testing.assert_allclose(columns[:, 1:].mean(axis=0), 0.0, atol=1e-10)
    np.testing.assert_allclose(columns[:, 1:].std(axis=0), 1.0, atol=1e-10)
    with pytest.raises(ValueError):
        world.center[1] = 0.0
    null, change = r.true_log_odds(contexts), r.dense_direction(columns)
    p0 = r.probability(null)
    for sign, amplitude in zip((1.0, -1.0), world.amplitude):
        p1 = r.probability(null + sign * amplitude * change)
        kl = p1 * np.log(p1 / p0) + (1.0 - p1) * np.log((1.0 - p1) / (1.0 - p0))
        assert kl.mean() == pytest.approx(0.02, abs=1e-10)


def test_strata_keep_their_p0_and_access_labels_apart(world, monkeypatch):
    calls, tilt, learner = [], r.score_bernoulli_tilt, r.score_prequential_logistic

    def spy_tilt(labels, **options):
        calls.append(("TILT", options["p0_access"], options["h_access"]))
        assert options["eta"] == r.ETAS and options["mixture_starts"] == r.STARTS
        return tilt(labels, **options)

    def spy_learner(labels, **options):
        calls.append(("LEARNER", options["p0_access"], options["features"].shape[-1]))
        return learner(labels, **options)

    paths = r.role_paths(world, "DEV_HOLD", range(2))
    before = r.cell_scores(world, *paths)
    monkeypatch.setattr(r, "score_bernoulli_tilt", spy_tilt)
    monkeypatch.setattr(r, "score_prequential_logistic", spy_learner)
    after = r.cell_scores(replace(world, head=world.head + 0.3), *paths)
    for access in ("generator_truth", "frozen_estimate"):
        assert calls.count(("TILT", access, "predictable")) == 17
        assert calls.count(("TILT", access, "generator_truth")) == 1
        assert calls.count(("LEARNER", access, 8)) == 1
    assert len(calls) == 38
    for cell in r.CELLS:
        assert np.array_equal(before[cell], after[cell]) == (cell[0] == r.TRUE_P0)


def test_signs_share_their_base_and_scores_never_read_ahead(world):
    contexts, labels = r.role_paths(world, "DEV_ALT", range(3))
    plus, minus = np.split(labels, 2)
    np.testing.assert_array_equal(*np.split(contexts, 2))
    np.testing.assert_array_equal(plus[:, :125], minus[:, :125])
    np.testing.assert_array_equal(plus[:, 250:], minus[:, 250:])
    assert (plus[:, 125:250] != minus[:, 125:250]).any()
    changed = labels.copy()
    changed[:, 200:] = 1.0 - changed[:, 200:]
    before, after = (r.cell_scores(world, contexts, values) for values in (labels, changed))
    for cell in r.CELLS:
        np.testing.assert_array_equal(before[cell][:, :200], after[cell][:, :200])
        np.testing.assert_allclose(before[cell][:, :64], 0.0, atol=1e-12)


def test_endpoint_partitions_and_both_loss_caps():
    days = np.array([[126, 189, 190, 250, 70, -1], [125, 251, 126, 65, 375, -1]])
    cuts, alt = ({cell: value for cell in r.CELLS} for value in ((0.0, 1), days))
    capital = {cell: np.zeros((2, 6)) for cell in r.CELLS}
    risk = r.risk_rows("DEV", cuts, {cell: days[1:] for cell in r.CELLS}, capital)
    assert all((row["events"], row["prealarms"], row["n_bases"]) == (5, 2, 6) for row in risk)
    rows = r.outcome_rows("DEV", cuts, alt, capital, risk)
    assert len(rows) == 6 * 2 * 2 and sum(row["primary"] for row in rows) == 6
    counts = ("count_early", "count_useful", "count_late", "count_absent")
    expected = {
        ("PLUS", 125): ((1, 4, 0, 1), 505), ("PLUS", 64): ((1, 2, 2, 1), 321),
        ("MINUS", 125): ((2, 1, 2, 1), 626), ("MINUS", 64): ((2, 1, 2, 1), 321)}
    for row in rows:
        partition, loss = expected[row["orientation"], row["window"]]
        assert tuple(row[name] for name in counts) == partition and row["total_capped_loss"] == loss
        assert row["loss_cap"] == row["window"] and row["hold_events"] == 5
    for stage, count in (("DEV", 24), ("FINAL", 48)):
        paired = r.paired_rows(stage, alt)
        assert len(paired) == count and all(row["n_bases"] == 6 and row["estimate"] == 0.0 for row in paired)


@pytest.mark.parametrize("useful, bases, reaches", [(6, 128, False), (7, 128, True), (4, 100, False), (5, 100, True)])
def test_gate_is_five_points_on_integer_counts(useful, bases, reaches):
    common = dict(stage="DEV", p0_stratum=r.TRUE_P0)
    risk = [dict(common, arm=arm, events=3, n_bases=40) for arm in (r.LEARNER, r.BANK)]
    outcomes = [dict(common, arm=arm, orientation="PLUS", window=125, count_useful=hits, n_bases=bases)
                for arm, hits in ((r.LEARNER, 10 + useful), (r.BANK, 10))]
    record = r.gain_record("DEV", risk, outcomes)
    assert record["reaches_minimum"] is reaches and record["arms"][r.BANK]["hold_events"] == 3
    with pytest.raises(r.GateError):
        r.gain_record("DEV", risk, outcomes[:1])


def test_dev_scores_only_true_p0_with_all_three_arms(monkeypatch, tmp_path):
    def refuse(*_):
        raise AssertionError("DEV must not predict the fitted p0")

    monkeypatch.setattr(r, "BASES", SMALL)
    monkeypatch.setattr(r, "fitted_log_odds", refuse)
    run_dev(tmp_path / "dev")
    for name, count in dict(CUTS=3, RISK=3, OUTCOMES=12, PAIRED=24).items():
        table = pd.read_csv(tmp_path / "dev" / f"{name}.csv", float_precision="round_trip")
        assert set(table["p0_stratum"]) == {r.TRUE_P0} and len(table) == count
        assert set(table["arm"]) | set(table.get("minus", ())) == set(r.ARMS)


def test_failed_dev_gate_closes_without_a_final_draw(staged, tmp_path):
    drawn = staged(gains=False)
    ready = run_dev(tmp_path / "dev")
    assert ready["status"] == r.CLOSED and ready["dev_gate"]["gain_points"] == 0.0
    with pytest.raises(SystemExit):
        r.main(pilot_arguments(tmp_path / "dev", tmp_path / "pilot"))
    assert drawn == DEV_DRAWS and not (tmp_path / "pilot").exists()


def test_passed_gate_opens_the_final_roles_in_order(staged, tmp_path):
    drawn = staged(gains=True)
    dev, pilot = tmp_path / "dev", tmp_path / "pilot"
    assert run_dev(dev)["status"] == r.PASSED and drawn == DEV_DRAWS
    assert r.main(pilot_arguments(dev, pilot)) == 0
    assert drawn == DEV_DRAWS + ["NORM", "FIT", "CAL", "HOLD", "ALT"]
    order = pd.read_csv(pilot / "ORDER.csv", float_precision="round_trip")
    assert order["name"].tolist() == [
        "NORM", "FIT", "WORLD", "CAL", "CUTS", "HOLD", "RISK", "ALT", "OUTCOMES", "PAIRED", "COST"]
    outcomes = pd.read_csv(pilot / "OUTCOMES.csv", float_precision="round_trip")
    assert set(outcomes["stage"]) == {"FINAL"} and (outcomes["n_bases"] == 5).all()
    assert set(outcomes["p0_stratum"]) == set(r.STRATA)
    (dev / "RISK.csv").write_text("changed")
    with pytest.raises(SystemExit):
        r.main(pilot_arguments(dev, tmp_path / "again"))
    assert len(drawn) == 10
