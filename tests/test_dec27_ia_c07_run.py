"""Tests of the C07 runner: gate, input tags, evidence clocks, pairing, role separation and equal raw KL."""
import json
import time
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_ia_c07 as kernel
from experiments import dec27_ia_c07_run as runner
from experiments.ia_day_design import STRONG_J
from experiments.ia_day_prior_lr import make_prior
from jepadrift.stats.covariance import ledoit_wolf

TINY = dict(DEV_NULL=2, DEV_ALT=1, CAL=40, HOLD=8, ALT=2)
PROFILE_FILES = {"DESIGN.json", "PROFILE.csv", "GATE.csv", "STATUS.json"}
PILOT_ROWS = dict(GEOMETRY=2, CUTOFFS=16, HOLD=16, SELECTIONS=8, OUTCOMES=96, ESTIMATES=64, PAIRED=96)


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Tiny runs through main, returning the exit code, output directory and (role, files present) at every draw."""
    draws, output, original = [], tmp_path / "run", runner.generator

    def traced(role, base, stream):
        draws.append((role, {path.name for path in output.glob("*")}))
        return original(role, base, stream)

    def start(stage, ceiling):
        code = runner.main(["--stage", stage, "--output", str(output), "--wall-ceiling-seconds", str(ceiling)])
        return code, output, draws

    monkeypatch.setattr(runner, "SIZES", TINY)
    monkeypatch.setattr(runner, "generator", traced)
    return start


def read(output, name):
    """One saved table with exact floats."""
    return pd.read_csv(output / f"{name}.csv", float_precision="round_trip")


def scorer_and_rows():
    """A scorer with a fixed-seed fitted branch and three clean raw paths."""
    rng = np.random.default_rng(5)
    fitted = runner.fit_whitening(rng.standard_normal((runner.FIT_ROWS, runner.K20)))
    return runner.make_scorer(fitted), rng.standard_normal((3, runner.LENGTH, runner.K20))


def test_profile_stage_draws_dev_only(run):
    """The profile stage writes design, timings and projections and never draws FIT, CAL, HOLD or ALT."""
    code, output, draws = run("profile", 1e6)
    assert code == 0 and {role for role, _ in draws} == {"DEV_NULL", "DEV_ALT"}
    assert {path.name for path in output.iterdir()} == PROFILE_FILES
    assert all("DESIGN.json" in files for _, files in draws)
    table = read(output, "PROFILE").set_index("role")
    assert table["kind"].tolist() == ["MEASURED"] * 2 + ["PROJECTED"] * 3
    assert table.loc[["CAL", "HOLD", "ALT"], "timed_on"].tolist() == ["DEV_NULL", "DEV_NULL", "DEV_ALT"]
    assert table.loc[["CAL", "HOLD", "ALT"], "scored_paths"].tolist() == [40, 8, 8]
    assert table.loc["ALT", "seconds"] == pytest.approx(2 * table.loc["DEV_ALT", "seconds"])


def test_pilot_stage_freezes_each_role_before_the_next(run):
    """The pilot writes DESIGN and PROFILE before CAL and cutoffs before HOLD, then only aggregate tables."""
    code, output, draws = run("pilot", 1e6)
    assert code == 0 and json.loads((output / "STATUS.json").read_text())["status"] == "PILOT_COMPLETE"
    first = {}
    for role, files in draws:
        first.setdefault(role, files)
    assert list(first) == ["DEV_NULL", "DEV_ALT", "FIT", "CAL", "HOLD", "ALT"]
    assert {"DESIGN.json", "PROFILE.csv", "GATE.csv", "GEOMETRY.csv"} <= first["CAL"]
    assert "CUTOFFS.csv" not in first["CAL"] and "CUTOFFS.csv" in first["HOLD"] and "HOLD.csv" in first["ALT"]
    assert {path.name for path in output.iterdir()} == PROFILE_FILES | {f"{name}.csv" for name in PILOT_ROWS}
    tables = {name: read(output, name) for name in PILOT_ROWS}
    assert {name: len(table) for name, table in tables.items()} == PILOT_ROWS
    ranks = set(zip(tables["CUTOFFS"]["nominal_alpha"], tables["CUTOFFS"]["rank_k"]))
    assert ranks == {(0.05, 39), (0.025, 40)}
    assert (tables["HOLD"]["n_hold"] == 8).all()
    np.testing.assert_allclose(tables["SELECTIONS"]["raw_j"], runner.J, rtol=1e-12)
    counts = [name for name in tables["OUTCOMES"] if name.startswith("count_")]
    signs = tables["OUTCOMES"].groupby("sign")[counts].sum()
    assert (signs.loc["PLUS"] + signs.loc["MINUS"] == signs.loc["BOTH"]).all()
    assert (tables["OUTCOMES"][counts].sum(axis=1) == tables["OUTCOMES"]["n_paths"]).all()


def test_gate_refuses_before_fit_and_cal(run):
    """A ceiling below the elapsed plus projected time leaves only the profile outputs and returns 3."""
    code, output, draws = run("pilot", 1e-9)
    assert code == 3 and {role for role, _ in draws} == {"DEV_NULL", "DEV_ALT"}
    assert {path.name for path in output.iterdir()} == PROFILE_FILES
    assert not read(output, "GATE")["passed"].iloc[0]


def test_ceiling_stops_a_running_pilot(run, monkeypatch):
    """A ceiling reached before a HOLD batch returns 4 and keeps the saved cutoffs without any HOLD draw."""
    def stop(clock, role):
        if role == "HOLD":
            raise runner.WallCeilingError(role)

    monkeypatch.setattr(runner.WallClock, "check", stop)
    code, output, draws = run("pilot", 1e6)
    assert code == 4 and "HOLD" not in {role for role, _ in draws}
    assert (output / "CUTOFFS.csv").exists() and not (output / "HOLD.csv").exists()


def test_wall_clock_counts_elapsed_and_projected_time():
    """The gate adds elapsed to projected seconds and the batch check raises once the ceiling has passed."""
    clock = runner.WallClock(time.perf_counter() - 10.0, 1000.0)
    assert clock.gate(900.0)["passed"] and not clock.gate(995.0)["passed"]
    clock.check("CAL")
    with pytest.raises(runner.WallCeilingError):
        runner.WallClock(time.perf_counter() - 10.0, 5.0).check("CAL")


@pytest.mark.parametrize("ceiling", ["0", "-1", "nan", "inf"])
def test_invalid_ceilings_are_rejected(tmp_path, ceiling):
    """The ceiling must be finite and positive, and nothing is created otherwise."""
    with pytest.raises(SystemExit):
        runner.main(["--stage", "profile", "--output", str(tmp_path / "run"), f"--wall-ceiling-seconds={ceiling}"])
    assert not (tmp_path / "run").exists()


def test_existing_output_is_never_reused(tmp_path):
    """An existing output directory is refused and left empty."""
    with pytest.raises(SystemExit):
        runner.main(["--stage", "profile", "--output", str(tmp_path), "--wall-ceiling-seconds", "100"])
    assert not list(tmp_path.iterdir())


def test_input_tags_follow_the_rows_of_their_branch():
    """Known arms score the raw rows, fitted arms score the same rows after the FIT map, and each declares its tag."""
    scorer, raw = scorer_and_rows()
    fitted = scorer.whitenings[kernel.FIT_WHITENED]
    rows = {kernel.KNOWN_NULL: raw, kernel.FIT_WHITENED: (raw - fitted.centre) @ fitted.matrix.T}
    scores = runner.arm_scores(raw, scorer)
    assert len(scores) == 8 and list(scores) == list(runner.ARMS)
    for arm, item in scores.items():
        assert (item.input_tag, item.arm) == (arm.input_tag, arm.start_rule)
        inputs, tag = (rows[arm.input_tag], scorer.priors[arm.size]), dict(input_tag=arm.input_tag)
        direct = (kernel.fixed_start_score(*inputs, 126, 375, **tag) if arm.start_rule == kernel.FIXED_START
                  else kernel.start_mixture_score(*inputs, scorer.starts, **tag))
        np.testing.assert_allclose(item.log_capital, direct.log_capital, rtol=0, atol=1e-10)
    assert "MISMATCHED" in runner.labels(runner.ARMS[2])["geometry"]


def test_fit_map_whitens_its_shrunk_covariance_without_rotation():
    """The fitted matrix is the symmetric inverse root of the Ledoit-Wolf covariance about the FIT mean."""
    rows = np.random.default_rng(6).standard_normal((512, 4)) @ np.diag([1.0, 2.0, 0.5, 1.5]) + 3.0
    fitted = runner.fit_whitening(rows)
    np.testing.assert_allclose(fitted.centre, rows.mean(axis=0), rtol=0, atol=1e-12)
    np.testing.assert_allclose(fitted.matrix, fitted.matrix.T, rtol=0, atol=1e-12)
    np.testing.assert_allclose(
        fitted.matrix @ ledoit_wolf(rows)[0] @ fitted.matrix, np.eye(4), rtol=0, atol=1e-10)


def test_evidence_clocks_open_on_their_declared_days():
    """Online capital moves from day 65 and fixed-start capital from day 126, with unstarted weight held at one."""
    scorer, raw = scorer_and_rows()
    ticks = np.array(runner.START_TICKS)
    assert ticks.tolist() == [65, 95, 126, 158, 190, 222, 254, 286, 318, 350]
    for arm, item in runner.arm_scores(raw, scorer).items():
        first = 126 if arm.start_rule == kernel.FIXED_START else 65
        moved = np.flatnonzero((item.log_capital != 0.0).any(axis=0))
        assert moved[0] == first - 1 and (item.unopened_weight[:first - 1] == 1.0).all()
        after = [0.0] if first == 126 else 1.0 - np.arange(1, 11) / 10
        at = [125] if first == 126 else ticks - 1
        np.testing.assert_allclose(item.unopened_weight[at], after, rtol=0, atol=1e-12)


@pytest.mark.parametrize("case, low, high", [(runner.IN_16, 1, 16), (runner.HELD_OUT, 65, 256)])
def test_signed_paths_pair_each_base_at_equal_raw_j(case, low, high):
    """Both signs share background and entry, move only from day 126 and carry the same raw KL in every case."""
    background = runner.noise("ALT", range(6))
    entries, shifts = runner.draw_targets("ALT", case, range(6))
    assert entries.min() >= low and entries.max() <= high
    np.testing.assert_allclose(shifts, make_prior(runner.K20, runner.J, 256).shifts[entries - 1], rtol=0, atol=1e-12)
    np.testing.assert_allclose(0.5 * np.sum(shifts ** 2, axis=1), runner.J, rtol=1e-12)
    plus, minus = np.split(runner.signed_paths(background, shifts), 2)
    np.testing.assert_array_equal(plus[:, :125], background[:, :125])
    np.testing.assert_array_equal(minus[:, :125], background[:, :125])
    for paths, signed in ((plus, shifts), (minus, -shifts)):
        moved = paths[:, 125:] - background[:, 125:]
        np.testing.assert_allclose(moved, np.broadcast_to(signed[:, None], moved.shape), rtol=0, atol=1e-12)
    np.testing.assert_array_equal(runner.draw_targets("ALT", case, [4])[1][0], shifts[4])


def test_every_role_base_and_stream_has_its_own_draws():
    """No two role, base and stream coordinates share a stream."""
    keys = list(product(runner.ROLES, range(3), runner.STREAMS))
    assert len({runner.generator(*key).random() for key in keys}) == len(keys) == 54
    assert set(runner.ROLES) == {"FIT", "DEV_NULL", "DEV_ALT", "CAL", "HOLD", "ALT"}


def test_signs_are_averaged_within_a_base_before_intervals():
    """Opposite signs hitting in different bases leave no between-base spread, and contrasts keep both HOLD risks."""
    split, prompt = np.array([[126, -1], [-1, 126]]), np.full((2, 2), 126)
    alt = {(case, arm): np.stack([prompt if arm.start_rule == kernel.FIXED_START else split] * 2)
           for case, arm in product(runner.CASES, runner.ARMS)}
    cuts = {arm: {alpha: (1.0, 1) for alpha in runner.ALPHAS} for arm in runner.ARMS}
    hold = [dict(arm=arm.name, nominal_alpha=alpha, risk=i / 100)
            for i, arm in enumerate(runner.ARMS) for alpha in runner.ALPHAS]
    tables = {name: pd.DataFrame(rows) for name, rows in runner.alt_tables(cuts, alt, hold).items()}
    loss = tables["PAIRED"].query("outcome == 'CAPPED_LOSS'")
    expected = np.where(loss["contrast"] == "ONSET_ACCESS", 62.0, 0.0)
    for column in ("estimate", "lower", "upper"):
        np.testing.assert_allclose(loss[column], expected, rtol=0, atol=1e-12)
    risk = {arm.name: i / 100 for i, arm in enumerate(runner.ARMS)}
    assert loss["arm_hold_risk"].tolist() == [risk[name] for name in loss["arm"]]
    assert loss["reference_hold_risk"].tolist() == [risk[name] for name in loss["reference"]]
    assert tables["PAIRED"].groupby("contrast")["arm"].nunique().to_dict() == dict.fromkeys(runner.CONTRASTS, 4)


def test_design_is_fixed_and_json_ready():
    """The design states the declared root, sizes, J and exclusions, and serializes without nonfinite values."""
    record = json.loads(json.dumps(runner.design(), allow_nan=False))
    assert record["root"] == 2026122707 and record["fit_rows"] == 512 and len(record["arms"]) == 8
    assert record["sizes"] == dict(DEV_NULL=32, DEV_ALT=16, CAL=512, HOLD=1024, ALT=128)
    assert record["data"]["raw_daily_j"] == pytest.approx(STRONG_J, rel=1e-9)
    assert record["clock"]["score_start"] == 65 and record["clock"]["useful_last"] == 250
    assert "SCAN_PATH" in record["excluded"]["historical_max"]
    assert [runner.strict_cutoff(np.arange(512.0), alpha)[1] for alpha in runner.ALPHAS] == [488, 501]
