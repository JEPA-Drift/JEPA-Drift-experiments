"""C1 joint bank: one joint cutoff, NORM apart from CAL, PC1 kept for market shifts, crossings describe alarms."""
import json

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_joint as joint
from experiments.ia_day_design import K20, STREAMS
from experiments.pca_info_direction_run import LENGTH

ROLES = ("NORM", "CAL", "HOLD", "ALT")


@pytest.fixture(scope="module")
def source():
    """Small-width source with one clean FIT."""
    return joint.make_source(7, K20)


@pytest.fixture(scope="module")
def operators(source):
    """Frozen maps of the shared FIT."""
    return joint.fit_operators(source.fit)


def test_norm_draws_are_disjoint_from_cal(source):
    """Every monitored role and stream has its own root, and NORM and CAL share no realized value."""
    keys = [joint.root_seed(source.seed, source.width, role, stream) for role in ROLES for stream in STREAMS]
    assert len(set(keys)) == len(keys) == 16
    cell = joint.strata_cells(K20)["CLEAN"]
    norm, cal = (joint.realize(source, cell, role, range(2))[0].rows for role in ROLES[:2])
    assert not np.isin(norm, cal).any()


def test_market_target_keeps_pc1(source, operators):
    """Market paths share the residual noise at the declared J, which the retained first fitted axis carries."""
    cells = joint.strata_cells(K20)
    for cell in cells.values():
        residual, truth = joint.realize(source, cell, "ALT", range(3))
        market, delta = joint.market_paths(source, cell, residual, truth)
        onset = joint.ONSET - 1
        np.testing.assert_array_equal(market.rows[:, :onset], residual.rows[:, :onset])
        plus, minus = np.split(market.rows[:, onset:] * source.fit.scale, 2)
        np.testing.assert_allclose(0.5 * (plus - minus), np.broadcast_to(delta[:, None], plus.shape), atol=1e-9)
        np.testing.assert_allclose(joint.retained_kl(np.eye(K20), source.population.sigma, delta.T), cell.j)
    rows = joint.frame_rows(source, operators, cells["CLEAN"], 3)
    share = {(row["target"], row["block"]): row["j_share_mean"] for row in rows}
    assert share["MARKET", "MARKET"] > 0.8 and share["MARKET", "RESIDUAL"] < 0.2
    assert share["SPARSE_RESIDUAL", "RESIDUAL"] > 0.8
    assert all(share[target, "FULL"] == pytest.approx(1.0) for target in joint.TARGETS)
    observed, truth = joint.realize(source, cells["CLEAN"], "ALT", range(3))
    market, _ = joint.market_paths(source, cells["CLEAN"], observed, truth)
    paths = joint.member_paths(operators, market, "ALT", [])
    assert (paths["MARKET_RAW"][:, -1] > paths["RESIDUAL_RAW"][:, -1]).all()


def test_crossings_describe_the_first_joint_alarm_only():
    """Crossings are read at the first alarm of each bank, and NORM scales can change them on identical paths."""
    members = {name: np.zeros((4, LENGTH)) for name in joint.MEMBERS}
    market, residual = members["MARKET_RAW"], members["RESIDUAL_RAW"]
    market[0, 99:], residual[0, 119:], residual[1, 129:] = 2.0, 3.0, 2.0
    market[2, 149:], residual[2, 149:] = 2.0, 2.0
    paths, channels = joint.bank(members, {"MARKET_RAW": 4.0, "RESIDUAL_RAW": 1.0})
    out = joint.readings(paths, channels, {arm: ({"cutoff": 1.0},) for arm in joint.ARMS})
    expected = {joint.DESIGNATED: ([100, 130, 150, -1], ["MARKET", "RESIDUAL", "BOTH", "NO_ALARM"]),
                joint.BALANCED: ([120, 130, 150, -1], ["RESIDUAL", "RESIDUAL", "RESIDUAL", "NO_ALARM"])}
    for arm, (days, names) in expected.items():
        assert out[arm, "DAY"].tolist() == [days]
        assert [joint.OUTPUTS[code] for code in out[arm, "CROSSING"][0]] == names
    equal, _ = joint.bank(members, {"MARKET_RAW": 2.0, "RESIDUAL_RAW": 2.0})
    np.testing.assert_array_equal(2.0 * equal[joint.BALANCED], equal[joint.DESIGNATED])


def test_every_arm_is_causal(source, operators):
    """Later rows never change earlier scores, and no arm scores before day 65."""
    observed, _ = joint.realize(source, joint.strata_cells(K20)["QUARTER_X2"], "HOLD", range(2))
    rows, cut = observed.rows.copy(), 200
    rows[:, cut:] = 3.0 - 2.0 * rows[:, cut:]
    scales = {"MARKET_RAW": 1.5, "RESIDUAL_RAW": 3.0}
    before, after = (joint.bank(joint.member_paths(operators, item, "HOLD", []), scales)[0]
                     for item in (observed, joint.Observed(rows, observed.fit)))
    assert tuple(before) == joint.ARMS
    for arm, path in before.items():
        assert not path[:, :64].any()
        np.testing.assert_allclose(after[arm][:, :cut], path[:, :cut], atol=1e-10)


def test_small_run_uses_one_joint_cutoff_and_orders_the_roles(tmp_path, monkeypatch):
    """The run draws NORM, CAL, HOLD, ALT in order and applies one CAL cutoff per arm and alpha everywhere."""
    roles, realize, out = [], joint.realize, tmp_path / "run"

    def spy(source, cell, role, bases):
        roles.append(role)
        return realize(source, cell, role, bases)

    monkeypatch.setattr(joint, "realize", spy)
    monkeypatch.setattr(joint, "K97", K20)
    argv = ["--output", str(out), "--n-norm", "19", "--n-cal", "39", "--n-hold", "3", "--n-alt", "2"]
    assert joint.main(argv) == 0
    assert set(roles) == set(ROLES) and roles == sorted(roles, key=ROLES.index)
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in out.glob("*.csv")}
    expected = dict(NORM=2, CALIBRATION=39, HOLD=78, OUTCOMES=156, PAIRED=240, CROSSINGS=72, FRAME=6)
    assert {name: len(tables[name]) for name in expected} == expected
    norm, cal, outcomes, crossings = (tables[name] for name in ("NORM", "CALIBRATION", "OUTCOMES", "CROSSINGS"))
    assert (norm["scale"] == norm[["scale_clean", "scale_quarter_x2"]].max(axis=1)).all()
    assert (cal["cutoff"] == cal[["cutoff_clean", "cutoff_quarter_x2"]].max(axis=1)).all()
    cutoffs = cal.pivot(index="nominal_alpha", columns="arm", values="cutoff")
    for arm, members in joint.JOINTS.items():
        assert (cutoffs[arm] >= cutoffs[list(members)].max(axis=1)).all()
    shared = outcomes.merge(cal, on=["arm", "nominal_alpha"], suffixes=("", "_cal"))
    assert len(shared) == len(outcomes) and (shared["cutoff"] == shared["cutoff_cal"]).all()
    codes = [f"crossing_{name.lower()}" for name in joint.OUTPUTS]
    assert (crossings[codes].sum(axis=1) == crossings["n_paths"]).all()
    assert set(crossings.loc[crossings["cohort"] == "HOLD", "target"]) == {"NO_DRIFT"}
    alt = crossings.merge(outcomes, on=["target", "stratum", "arm", "nominal_alpha"], suffixes=("", "_out"))
    assert len(alt) == 48 and (alt["crossing_no_alarm"] == alt["count_absent"]).all()
    assert json.loads((out / "DESIGN.json").read_text())["stage"] == "IA_DAY_C1_JOINT_BANK"
    with pytest.raises(SystemExit):
        joint.main(argv)
