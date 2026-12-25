"""F0 K239 extension: nested spectrum, equal J, support meaning, parent scores, role order and resource limits."""
import json
import math
from dataclasses import replace
from itertools import groupby

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_joint as joint
from experiments import ia_day_large_dimension as run
from experiments.ia_day_design import Observed

SEED, SMALL, OPEN = 7, (20, 28), 1e9
SIZES = dict(n_norm=19, n_cal=39, n_hold=4, n_alt=2)


@pytest.fixture(scope="module")
def real():
    """{width: Case} at the declared widths; tests draw at most two bases from them."""
    return {width: run.make_case(SEED, width) for width in run.DIMENSIONS}


@pytest.fixture(scope="module")
def panel():
    """(ordered draw and save events, {table: frame}) of one complete run at reduced widths."""
    events, tables, realize = [], {}, joint.realize

    def draw(source, cell, role, bases):
        events.append(("DRAW", role))
        return realize(source, cell, role, bases)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(joint, "realize", draw)
        assert run.run_extension(SEED, SMALL, save, SIZES, run.Guard(OPEN, OPEN)) == "COMPLETE"
    return events, tables


def test_spectrum_is_nested_and_dimension_changes_are_documented(real):
    """The K97 eigenvalues are the K239 prefix, frames are not nested, and the table reports what K changes."""
    small, large = (real[width].source.population for width in run.DIMENSIONS)
    np.testing.assert_allclose(small.values, large.values[:97], rtol=1e-12)
    assert large.values.min() > 0.0 and (np.diff(large.values) < 0.0).all()
    assert not np.allclose(small.vectors[:, 1:], large.vectors[:97, 1:97])
    anchor, wide = run.dimension_rows(real)
    assert (anchor["K"], wide["K"]) == (97, 239) and anchor["spectrum_prefix_gap"] < 1e-12
    assert anchor["market_eigenvalue"] == wide["market_eigenvalue"] == 30.0
    assert (anchor["nuisance_coordinates"], wide["nuisance_coordinates"]) == (24, 59)
    for name in ("market_variance_per_coordinate", "mean_coordinate_variance", "target_axis_fraction",
                 "fit_days_per_axis"):
        assert wide[name] < anchor[name]
    record = run.design_record(SEED, run.DIMENSIONS, SIZES, run.Guard())
    assert {"nested", "not_nested", "factor", "sparse_support", "nuisance", "interpolation"} <= set(record["dimension"])


def test_targets_keep_full_j_and_support_meaning(real):
    """At both widths each target has the same clean J; the sparse one loads eight residual eigenvectors."""
    for width, case in real.items():
        source, cell = case.source, case.cells["QUARTER_X2"]
        _, truth = joint.realize(source, cell, "ALT", range(2))
        population, market = source.population, joint.market_delta(source, cell, range(2))
        for delta, count, first in ((truth.delta, run.SUPPORT, False), (market, 1, True)):
            loading = delta @ population.vectors / np.sqrt(population.values)
            active = np.abs(loading) > 1e-9
            assert (active.sum(axis=1) == count).all() and (active[:, 0] == first).all()
            np.testing.assert_allclose(0.5 * np.sum(loading ** 2, axis=1), run.STRONG_J, rtol=1e-9)
        assert (truth.nuisance_support.sum(axis=1) == width // 4).all()
        rows = {row["target"]: row for row in run.target_rows(case, 2)}
        assert all(row["clean_full_j_min"] == pytest.approx(run.STRONG_J) for row in rows.values())
        norm = np.linalg.norm(truth.delta, axis=1).mean()
        assert rows["SPARSE_RESIDUAL"]["raw_shift_norm_mean"] == pytest.approx(norm)


def test_arms_match_their_parents_and_are_causal():
    """The arms equal the P1 and C1 scores, and later rows never change an earlier score."""
    case, cut = run.make_case(SEED, SMALL[0]), 200
    case = replace(case, scales={"MARKET_RAW": 1.5, "RESIDUAL_RAW": 3.0})
    observed, _ = joint.realize(case.source, case.cells["QUARTER_X2"], "HOLD", range(2))
    rows = observed.rows.copy()
    rows[:, cut:] = 3.0 - 2.0 * rows[:, cut:]
    before, after = (run.score(case, "HOLD", [], item) for item in (observed, Observed(rows, observed.fit)))
    for arm, name in ((run.REFERENCE, "STATIC_G0"), (run.RMS_ARM, "DYNAMIC_G0")):
        np.testing.assert_array_equal(before[arm], case.operators.path(name, observed.rows, observed.fit))
    members = joint.member_paths(case.operators, observed, "HOLD", [])
    np.testing.assert_allclose(before[run.BALANCED], joint.bank(members, case.scales)[0][run.BALANCED])
    for arm, path in before.items():
        assert path.any() and not path[:, :64].any()
        np.testing.assert_allclose(after[arm][:, :cut], path[:, :cut], atol=1e-10)


def test_roles_run_in_order_and_alt_is_last(panel):
    """Scales and cutoffs are saved before the next role is drawn, and the profile draws DEV_NULL only."""
    assert [event for event, _ in groupby(panel[0])] == [
        ("DRAW", "DEV_NULL"), ("SAVE", "PROFILE"), ("SAVE", "DIMENSIONS"), ("DRAW", "NORM"), ("SAVE", "NORM"),
        ("DRAW", "CAL"), ("SAVE", "CALIBRATION"), ("DRAW", "HOLD"), ("SAVE", "HOLD"), ("DRAW", "ALT"),
        ("SAVE", "OUTCOMES"), ("SAVE", "PAIRED"), ("SAVE", "DIMENSION_CONTRAST"), ("SAVE", "TARGETS"),
        ("SAVE", "FRAME"), ("SAVE", "COST")]
    roots = run.design_record(SEED, SMALL, SIZES, run.Guard())["role_roots"]
    keys = [key for roles in roots.values() for key in roles.values()]
    assert len(set(keys)) == len(keys) == 12


def test_each_width_and_arm_has_one_cutoff_for_both_strata(panel):
    """Every cell is reported at the cutoff of its own width and arm, which is the larger stratum cutoff."""
    tables = panel[1]
    expected = dict(PROFILE=2, DIMENSIONS=2, NORM=4, CALIBRATION=18, HOLD=36, OUTCOMES=72, PAIRED=96,
                    DIMENSION_CONTRAST=48, TARGETS=4, FRAME=12)
    assert {name: len(tables[name]) for name in expected} == expected
    cal, outcomes = tables["CALIBRATION"], tables["OUTCOMES"]
    assert (cal["cutoff"] == cal[["cutoff_clean", "cutoff_quarter_x2"]].max(axis=1)).all()
    shared = outcomes.merge(cal, on=["K", "arm", "nominal_alpha"], suffixes=("", "_cal"))
    assert len(shared) == 72 and (shared["cutoff"] == shared["cutoff_cal"]).all()
    clean = outcomes.loc[outcomes["stratum"] == "CLEAN", "j_under_d_sigma_d_mean"]
    np.testing.assert_allclose(clean, run.STRONG_J)
    assert set(outcomes["role"]) == {"FROZEN_REFERENCE", "Q0_FINALIST"}
    paired = tables["PAIRED"].pivot(index=list(run.PAIR_KEY), columns="K", values="estimate")
    contrast = tables["DIMENSION_CONTRAST"].set_index(list(run.PAIR_KEY))["estimate"]
    np.testing.assert_allclose(contrast, (paired[28] - paired[20]).reindex(contrast.index), atol=1e-12)


def test_memory_cap_stops_the_profile_and_the_evaluation(monkeypatch):
    """A cap below the current RSS stops before any score, and a later rise stops the run after its last table."""
    saved = []

    def save(name, rows):
        saved.append(name)

    assert run.run_extension(SEED, SMALL, save, SIZES, run.Guard(OPEN, 1.0)) == "STOPPED_AT_RESOURCE_LIMIT"
    assert saved == ["STOP"]
    saved.clear()
    monkeypatch.setattr(run, "peak_rss_mb", lambda: math.inf if "CALIBRATION" in saved else 0.0)
    assert run.run_extension(SEED, SMALL, save, SIZES, run.Guard(OPEN, 1.0)) == "STOPPED_AT_RESOURCE_LIMIT"
    assert saved == ["PROFILE", "DIMENSIONS", "NORM", "CALIBRATION", "STOP"]


def test_profile_drops_the_anchor_first_and_refuses_an_oversized_plan(monkeypatch):
    """The extension is kept if it fits alone, and a projection over the limit draws nothing after the profile."""
    profile = [dict(K=97, projected_seconds=40.0), dict(K=239, projected_seconds=100.0)]
    assert [run.admit(profile, seconds) for seconds in (140.0, 139.0, 99.0)] == [(97, 239), (239,), ()]
    saved = []
    monkeypatch.setattr(run, "planned_paths", lambda sizes: 1e15)
    status = run.run_extension(SEED, SMALL, lambda name, rows: saved.append(name), SIZES, run.Guard(OPEN, OPEN))
    assert status == "OVER_TIME_LIMIT" and saved == ["PROFILE", "DIMENSIONS"]


def test_default_plan_is_bounded():
    """The plan holds two widths, one reference, at most three finalists and sizes within their ceilings."""
    assert run.DIMENSIONS == (97, 239)
    assert [spec["role"] for spec in run.ARMS.values()].count("FROZEN_REFERENCE") == 1 and len(run.ARMS) <= 4
    assert all(run.SIZES[name] <= ceiling for name, ceiling in run.CEILINGS.items())
    assert run.planned_paths(run.SIZES) == 2816 and run.planned_paths(run.CEILINGS) == 5376


def test_main_enforces_size_ceilings_and_writes_the_plan(tmp_path, monkeypatch):
    """A size over its ceiling is refused before any output, and a reduced run writes its plan and tables."""
    monkeypatch.setattr(run, "DIMENSIONS", SMALL)
    counts = [item for name, n in SIZES.items() for item in (f"--{name.replace('_', '-')}", str(n))]
    output = tmp_path / "run"
    argv = ["--output", str(output), "--max-seconds", "1e9", "--max-rss-mb", "1e9", *counts]
    with pytest.raises(SystemExit):
        run.main([*argv, "--n-cal", "513"])
    assert not output.exists()
    assert run.main(argv) == 0
    plan = json.loads((output / "DESIGN.json").read_text())
    assert plan["stage"] == "IA_DAY_F0_K239_EXTENSION" and plan["dimensions"] == [20, 28]
    assert (pd.read_csv(output / "PROFILE.csv")["peak_rss_mb"] > 0.0).all()
    assert len(pd.read_csv(output / "OUTCOMES.csv")) == 72
    with pytest.raises(SystemExit):
        run.main(argv)
