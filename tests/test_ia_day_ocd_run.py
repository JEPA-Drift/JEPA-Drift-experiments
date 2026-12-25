"""ocd finite-epoch runner: causal access, common exposure, limits, joint calibration and separate patience levels."""
import json
import math
import tracemalloc
from dataclasses import replace
from itertools import groupby

import numpy as np
import pandas as pd
import pytest
from scipy.stats import chi2

from experiments import ia_day_design as design
from experiments import ia_day_ocd_run as run
from experiments.ia_day_ocd import COMPONENTS, OcdStream, ocd_path, signed_grid
from experiments.ia_day_precondition_run import CONTROL
from experiments.pca_info_direction import predictable_direction
from experiments.pca_info_direction_run import LR_FAMILIES

SEED, SIZES = 7, dict(n_norm=4, n_cal=20, n_hold=4, n_alt=2)
CELLS, BURN = run.declared_cells(design.K20), design.SCORE_START - 1


@pytest.fixture(scope="module")
def source():
    """Small-width source."""
    return design.make_source(SEED, design.K20)


@pytest.fixture(scope="module")
def operators(source):
    """Operators of the small-width FIT."""
    return run.fit_operators(source.fit)


def execute(source, **options):
    """(status, ordered draw and save events, {table: frame}) of one small run."""
    events, tables = [], {}

    def realize(source, cell, role, bases):
        events.append(("DRAW", role))
        return design.realize(source, cell, role, bases)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "realize", realize)
        status = run.run_comparison(source, CELLS, save, SIZES, **dict(dict(limit=math.inf), **options))
    return status, events, tables


@pytest.fixture(scope="module")
def pilot(source):
    """One complete small run."""
    return execute(source)


def test_no_later_row_and_no_same_day_estimate(source, operators):
    """Rows from day 200 on change no earlier score, and day 200 changes neither its own divisor nor direction."""
    observed, _ = design.realize(source, CELLS[design.RAW_FIXED], "DEV_NULL", range(2))
    rows, day = observed.rows.copy(), 200
    rows[:, day - 1:] = 3.0 - 2.0 * rows[:, day - 1:]
    pair = observed, design.Observed(rows, source.fit)
    before, after = (run.score(operators, np.ones(3), item, "DEV_NULL", []) for item in pair)
    for arm, path in before.items():
        np.testing.assert_allclose(after[arm][:, :day - 1], path[:, :day - 1], rtol=1e-10, atol=1e-10)
        assert not np.allclose(after[arm][:, day - 1:], path[:, day - 1:])
    divisors = [operators.transform("DYNAMIC_G0", item.rows)[1][:, day - 1] for item in pair]
    whitened = [operators.transform("STATIC_G0", item.rows)[0] for item in pair]
    directions = [predictable_direction(Y, 32, **LR_FAMILIES["LR_JS"])[:, day - 1] for Y in whitened]
    np.testing.assert_allclose(*divisors, rtol=1e-12)
    np.testing.assert_allclose(*directions, rtol=1e-10, atol=1e-12)


def test_every_arm_has_the_same_exposure(source, operators, pilot):
    """Every score is zero before day 65, ocd starts empty on day 65 and each arm is read on the same 311 days."""
    rows = np.full((1, design.LENGTH, design.K20), 0.5)
    paths = run.score(operators, np.ones(3), design.Observed(rows, source.fit), "DEV_NULL", [])
    assert all((path[:, :BURN] == 0.0).all() for path in paths.values())
    whitened = operators.transform("STATIC_G0", rows)[0]
    np.testing.assert_allclose(paths[run.RAW_OCD][:, BURN:], ocd_path(whitened[:, BURN:], run.BETA))
    for name in ("NORM", "CALIBRATION", "HOLD"):
        assert (pilot[2][name]["scored_days"] == 311).all()
    for name in ("HOLD", "OUTCOMES"):
        table = pilot[2][name]
        counts = table[["count_early", "count_useful", "count_late", "count_absent"]].sum(axis=1)
        assert set(table["arm"]) == set(run.ARMS) and (counts == 4).all()


@pytest.mark.parametrize("width, batch", ((design.K20, 16), (design.K97, 13)))
def test_batches_fit_the_memory_limit(width, batch):
    """The declared ceiling bounds the traced peak of the real kernel and stays under the limit."""
    assert run.batch_paths(width) == batch
    assert run.state_bytes(batch, width) <= run.MEMORY_LIMIT
    rows = np.random.default_rng(5).standard_normal((3, batch, width))
    tracemalloc.start()
    try:
        stream = OcdStream(batch, width, run.BETA)
        for row in rows:
            stream.step(row)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak <= run.state_bytes(batch, width)


def test_time_limit_stops_before_norm(source):
    """A projection over the limit, or a profile-only run, draws DEV_NULL paths and nothing else."""
    for options, expected in ((dict(limit=1e-9), "OVER_TIME_LIMIT"), (dict(profile_only=True), "PROFILE_ONLY")):
        status, events, tables = execute(source, **options)
        assert status == expected and [key for key, _ in groupby(events)] == [("DRAW", "DEV_NULL"), ("SAVE", "PROFILE")]
        assert (tables["PROFILE"]["planned_paths"] == 2 * 28 + 6 * 2).all()
    assert set(tables["PROFILE"]["suite"]) == {"SOURCE", *run.ARMS}


def test_roles_are_drawn_in_order(pilot):
    """Scales are saved before CAL, cutoffs before HOLD and risks before ALT, and every role has its own root."""
    status, events, _ = pilot
    assert status == "COMPLETE" and [key for key, _ in groupby(events)] == [
        ("DRAW", "DEV_NULL"), ("SAVE", "PROFILE"), ("DRAW", "NORM"), ("SAVE", "NORM"), ("DRAW", "CAL"),
        ("SAVE", "CALIBRATION"), ("DRAW", "HOLD"), ("SAVE", "HOLD"), ("SAVE", "PATIENCE"), ("DRAW", "ALT"),
        ("SAVE", "OUTCOMES"), ("SAVE", "PAIRED"), ("SAVE", "COST")]
    roots = run.design_record(SEED, CELLS, SIZES, 1.0)["role_roots"]
    assert len(set(roots.values())) == len(roots) == 6


def test_bank_is_one_strict_joint_calibration(source, operators, pilot):
    """The ocd cutoff is the strict CAL rank of the maximum over days and scaled components, worst over strata."""
    tables, maxima = pilot[2], {}
    scales = tables["NORM"]["scale"].to_numpy()
    assert tables["NORM"]["component"].tolist() == list(COMPONENTS) and (scales > 0.0).all()
    for stratum, scenario in run.NULL_CELLS.items():
        observed, _ = design.realize(source, CELLS[scenario], "CAL", range(SIZES["n_cal"]))
        scaled = run.ocd_components(operators, observed) / scales
        maxima[stratum] = scaled.max(axis=(1, 2))
    cal = tables["CALIBRATION"].set_index("arm").loc[run.OCD_BANK]
    assert cal["attainable"].tolist() == [False, False, True] and np.isinf(cal["cutoff"].iloc[:2]).all()
    assert cal["cutoff"].iloc[2] == pytest.approx(max(values.max() for values in maxima.values()), rel=1e-12)


def test_patience_levels_never_set_a_cutoff(source, pilot, monkeypatch):
    """Replacing the patience levels changes their own diagnostic table and no scale, cutoff, risk or outcome."""
    monkeypatch.setattr(run, "patience_levels", lambda width: dict(DIAGONAL=0.0, OFF_DENSE=0.0))
    tables = execute(source)[2]
    for name in ("NORM", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED"):
        pd.testing.assert_frame_equal(tables[name], pilot[2][name])
    assert (tables["PATIENCE"]["epochs_at_or_above"] == SIZES["n_hold"]).all()
    assert set(tables["PATIENCE"]["status"]) == {"DIAGNOSTIC_LEVEL_NOT_A_CUTOFF_NOT_A_FPR"}


def test_patience_levels_satisfy_the_union_bound():
    """Each level is reached within 2 gamma days with probability at most 1 / 4 on N(0, I) rows."""
    width, gamma = design.K20, 1000
    levels, grid = run.patience_levels(width, gamma), signed_grid(width, run.BETA).size
    assert list(levels) == ["DIAGONAL", "OFF_DENSE"]
    assert 2 * gamma * width * grid * math.exp(-levels["DIAGONAL"]) <= 0.25
    assert 2 * gamma * width * (grid - 2) * chi2.sf(levels["OFF_DENSE"], width - 1) <= 0.25


def test_positive_and_negative_controls(source, operators, pilot):
    """A very strong target crosses every computed cutoff in the useful window and zero rows never alarm."""
    cal, scales = pilot[2]["CALIBRATION"], pilot[2]["NORM"]["scale"].to_numpy()
    cutoffs = cal[cal["attainable"]].set_index("arm")["cutoff"]
    strong, _ = design.realize(source, replace(CELLS[CONTROL], j=4.0), "DEV_ALT", range(2))
    silent = design.Observed(np.zeros_like(strong.rows), source.fit)
    loud, quiet = (run.score(operators, scales, item, "DEV_ALT", []) for item in (strong, silent))
    for arm in run.ARMS:
        assert (loud[arm][:, design.ONSET - 1:design.USEFUL_LAST].max(axis=1) > cutoffs[arm]).all()
        assert (run.first_hits(quiet[arm], [dict(cutoff=cutoffs[arm])]) == -1).all()


def test_paired_rows_match_outcomes(pilot):
    """Each paired estimate is the ocd mean capped loss minus the bridge mean capped loss on the same bases."""
    loss = pilot[2]["OUTCOMES"].set_index(["scenario", "arm", "nominal_alpha"])["capped_loss_estimate"]
    paired = pilot[2]["PAIRED"]
    paired = paired[paired["outcome"] == "CAPPED_LOSS"]
    assert len(paired) == 3 * 2 * 3 and set(paired["arm"]) == {run.OCD_BANK}
    for row in paired.to_dict("records"):
        arm, reference = (loss[row["scenario"], row[name], row["nominal_alpha"]] for name in ("arm", "reference"))
        assert row["estimate"] == pytest.approx(arm - reference, abs=1e-9)


def test_main_writes_tables_and_gates_k97(tmp_path):
    """A tiny K20 run writes every table; a slow plan, an existing directory and an unprofiled K97 are refused."""
    output = tmp_path / "pilot"
    argv = ["--output", str(output), "--max-seconds", "1e6"]
    argv += [part for name in SIZES for part in (f"--{name.replace('_', '-')}", "2")]
    assert run.main(argv) == 0
    tables = {"PROFILE", "NORM", "CALIBRATION", "HOLD", "PATIENCE", "OUTCOMES", "PAIRED", "COST"}
    assert {path.stem for path in output.glob("*.csv")} == tables
    meta = json.loads((output / "DESIGN.json").read_text())
    assert meta["dimension"] == design.K20 and meta["ocd"]["beta"] == math.sqrt(2.0 * design.WEAK_J)
    assert run.known_cost(output / "PROFILE.csv") and not run.known_cost(output / "HOLD.csv")
    assert run.main(["--output", str(tmp_path / "slow"), "--max-seconds", "1e-9"]) == 1
    for refused in (argv, ["--output", str(tmp_path / "wide"), "--dimension", "97"]):
        with pytest.raises(SystemExit):
            run.main(refused)
