"""Weak-support geometry comparison: equal J, rotations, measured supports, shared access, roles and paired tables."""
import json
import math
from dataclasses import replace
from itertools import groupby
from types import MappingProxyType

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_ocd_run as day
from experiments import ia_day_support_comparison as run
from experiments.pca_info_direction_transfer import Population, retained_kl

SEED, SIZES, BURN = 7, dict(n_norm=4, n_cal=20, n_hold=4, n_alt=2), design.SCORE_START - 1


@pytest.fixture(scope="module")
def sources():
    """Sources of the three worlds."""
    return run.make_sources(SEED)


@pytest.fixture(scope="module")
def methods(sources):
    """Methods of the three worlds with unit ocd scales."""
    return {world: run.make_methods(source) for world, source in sources.items()}


@pytest.fixture(scope="module")
def pilot(sources):
    """(status, ordered draw and save events, {table: frame}) of one complete small run."""
    return execute(sources, limit=math.inf)


def execute(sources, **options):
    """(status, events, tables) of one small run whose null and ALT draws are recorded."""
    events, tables = [], {}

    def realize(source, cell, role, bases):
        events.append(("DRAW", role))
        return design.realize(source, cell, role, bases)

    def alternative(*args):
        events.append(("DRAW", "ALT"))
        return original(*args)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    original = run.alternative
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(day, "realize", realize)
        patch.setattr(run, "alternative", alternative)
        status = run.run_comparison(sources, save, SIZES, **options)
    return status, events, tables


def test_worlds_fix_frame_and_spectrum(sources):
    """FACTOR is the design source, and NEAR_DEGENERATE changes its residual eigenvalues only, at equal trace."""
    factor, near = (sources[world].population for world in (run.FACTOR, run.NEAR_DEGENERATE))
    reference = design.make_source(run.cohort_seed(SEED), design.K20)
    np.testing.assert_array_equal(sources[run.FACTOR].fit.rows, reference.fit.rows)
    np.testing.assert_array_equal(near.vectors, factor.vectors)
    assert near.values[0] == factor.values[0] and near.values.sum() == pytest.approx(factor.values.sum())
    assert near.values[1] / near.values[-1] < 1.03 and factor.values[1] / factor.values[-1] > 3.0


@pytest.mark.parametrize("world, target", run.CELLS)
def test_rotation_conserves_full_kl(sources, methods, world, target):
    """Every cell has J, and rotating the world or reading a square FIT frame keeps it for each base."""
    source = sources[world]
    population, delta = source.population, run.shifts(source, target, range(6))
    Q = np.linalg.qr(np.random.default_rng(3).standard_normal((source.width, source.width)))[0]
    turned = Population(Q @ population.vectors, population.values, Q @ population.sigma @ Q.T)
    eye = np.eye(source.width)
    np.testing.assert_allclose(retained_kl(eye, population.sigma, delta.T), run.J, rtol=1e-9)
    np.testing.assert_allclose(retained_kl(eye, turned.sigma, Q @ delta.T), run.J, rtol=1e-9)
    np.testing.assert_allclose(design.daily_j(turned, delta @ Q.T, 1.0)[:, -1], run.J, rtol=1e-9)
    for A in run.frame_maps(source, methods[world]).values():
        np.testing.assert_allclose(retained_kl(A, population.sigma, delta.T), run.J, rtol=1e-9)


def test_sparse_targets_share_loadings_but_not_frames(sources):
    """In FACTOR the two sparse targets have the same five axes, each in its own frame and dense in the other."""
    source = sources[run.FACTOR]
    physical, pc = (run.shifts(source, target, range(6)) for target in (run.PHYSICAL_SPARSE, run.PC_SPARSE))
    scores = pc @ source.population.vectors / np.sqrt(source.population.values)
    active = np.abs(scores) > 1e-9
    np.testing.assert_array_equal(physical != 0.0, active)
    assert (active.sum(axis=1) == 5).all() and not active[:, 0].any()
    assert (np.abs(pc) > 1e-9).all()
    assert (np.abs(physical @ source.population.vectors) > 1e-9).sum(axis=1).min() > 5


def test_projected_support_is_measured(sources, methods):
    """Five active axes are not five active FIT axes, and tied eigenvalues spread a single population PC further."""
    table = pd.DataFrame(run.support_rows(sources, methods, 16)).set_index(["world", "target", "frame"]).sort_index()
    physical, pc = table.xs((run.IDENTITY, run.PHYSICAL_SPARSE)), table.xs((run.NEAR_DEGENERATE, run.PC_SPARSE))
    bounds = ["effective_support_min", "effective_support_max"]
    for frame, item in (("RAW", physical), ("POPULATION_PC", pc)):
        assert item.loc[frame, bounds].tolist() == pytest.approx([5.0, 5.0])
    assert physical.loc[run.SYMMETRIC_AXES, "effective_support_mean"] == pytest.approx(5.0, abs=0.5)
    assert max(abs(value - 5.0) for value in pc.loc[run.PCA_AXES, bounds]) > 1.0
    assert (table["exact_j_min"] > 0.049).all() and (table["exact_j_max"] < 0.051).all()
    spreads = pd.DataFrame(run.world_rows(sources, methods)).set_index("world")["fit_axes_per_residual_pc_mean"]
    assert spreads[run.NEAR_DEGENERATE] > spreads[run.FACTOR] + 2.0


def test_targets_share_rows_and_fit(sources):
    """Within a world, targets differ by their own signed shift from the onset on and by nothing else."""
    for world, target, other in run.TARGET_CONTRASTS:
        source, bases = sources[world], range(3)
        noise = []
        for name in (target, other):
            shift = run.shifts(source, name, bases)
            observed = run.alternative(source, shift, bases)
            raw = observed.rows * source.fit.scale + source.fit.center
            raw[:, design.ONSET - 1:] -= np.concatenate([shift, -shift])[:, None]
            noise.append(raw)
            assert observed.fit is source.fit
        np.testing.assert_allclose(*noise, atol=1e-10)
        np.testing.assert_allclose(noise[0][:3], noise[0][3:], atol=1e-10)


def test_every_arm_reads_the_same_past(sources, methods):
    """All arms score one observed panel, start on day 65 and ignore rows from day 200 on before that day."""
    source, change = sources[run.FACTOR], 200
    observed, _ = design.realize(source, run.NULLS["CLEAN"], "DEV_NULL", range(2))
    rows = observed.rows.copy()
    rows[:, change - 1:] = 3.0 - 2.0 * rows[:, change - 1:]
    before, after = (run.score(methods[run.FACTOR], item, "DEV_NULL", [])
                     for item in (observed, design.Observed(rows, source.fit)))
    assert list(before) == list(after) == list(run.ARMS)
    for arm, path in before.items():
        assert path.shape == (2, design.LENGTH) and (path[:, :BURN] == 0.0).all()
        np.testing.assert_allclose(after[arm][:, :change - 1], path[:, :change - 1], rtol=1e-9, atol=1e-9)
        assert not np.allclose(after[arm][:, change - 1:], path[:, change - 1:])


def test_analysis_rotation_moves_only_axis_bound_arms(sources, methods):
    """Symmetric axes are a rotation of PCA axes: LR-JS, spatial and full-mixture paths keep their values."""
    item, source = methods[run.FACTOR], sources[run.FACTOR]
    whiteners = [operators.fitted["G0"].whitener for operators in (item.operators, item.symmetric)]
    Q = np.linalg.solve(whiteners[0].T, whiteners[1].T).T
    np.testing.assert_allclose(Q @ Q.T, np.eye(source.width), atol=1e-9)
    np.testing.assert_allclose(whiteners[1], whiteners[1].T, atol=1e-9)
    observed, _ = design.realize(source, run.NULLS["CLEAN"], "DEV_NULL", range(2))
    pca, turned = (run.score(member, observed, "DEV_NULL", [])
                   for member in (item, replace(item, operators=item.symmetric)))
    for arm, spec in run.ARMS.items():
        if spec["axes"] == run.PCA_AXES:
            assert not np.allclose(turned[arm], pca[arm])
        else:
            np.testing.assert_allclose(turned[arm], pca[arm], rtol=1e-8, atol=1e-8)
    np.testing.assert_array_equal(turned[run.OCD_BANK], pca[run.OCD_SYMMETRIC])


def test_roles_are_drawn_in_order(pilot):
    """Scales precede CAL, cutoffs precede HOLD, risks precede ALT, and every role has its own root."""
    status, events, _ = pilot
    assert status == "COMPLETE" and [key for key, _ in groupby(events)] == [
        ("DRAW", "DEV_NULL"), ("SAVE", "PROFILE"), ("SAVE", "WORLDS"), ("DRAW", "NORM"), ("SAVE", "NORM"),
        ("DRAW", "CAL"), ("SAVE", "CALIBRATION"), ("DRAW", "HOLD"), ("SAVE", "HOLD"), ("SAVE", "SUPPORT"),
        ("DRAW", "ALT"), ("SAVE", "OUTCOMES"), ("SAVE", "PAIRED"), ("SAVE", "COST")]
    roots = run.design_record(SEED, SIZES, 1.0)["role_roots"]
    assert len(set(roots.values())) == len(run.ROLES) == 6


def test_cutoffs_are_strict_cal_maxima(sources, methods, pilot):
    """Each arm of a world is calibrated on its own CAL epoch maxima at its frozen NORM scales."""
    tables, world = pilot[2], run.FACTOR
    norm = tables["NORM"][tables["NORM"]["world"] == world]
    scales = {arm: group["scale"].to_numpy() for arm, group in norm.groupby("arm")}
    fitted = replace(methods[world], scales=MappingProxyType(scales))
    observed, _ = design.realize(sources[world], run.NULLS["CLEAN"], "CAL", range(SIZES["n_cal"]))
    paths = run.score(fitted, observed, "CAL", [])
    cal = tables["CALIBRATION"][tables["CALIBRATION"]["world"] == world]
    assert len(tables["CALIBRATION"]) == 3 * len(run.ARMS) * 3 and (tables["CALIBRATION"]["cal_events"] == 0).all()
    for arm, group in cal.groupby("arm"):
        assert group["attainable"].tolist() == [False, False, True] and np.isinf(group["cutoff"].iloc[:2]).all()
        assert group["cutoff"].iloc[2] == pytest.approx(paths[arm][:, BURN:].max(), rel=1e-9)


def test_paired_rows_match_outcomes(pilot):
    """Paired estimates are capped-loss differences on shared bases, across arms and across targets of one world."""
    keys = ["world", "target", "arm", "nominal_alpha"]
    loss = pilot[2]["OUTCOMES"].set_index(keys)["capped_loss_estimate"].to_dict()
    paired = pilot[2]["PAIRED"]
    paired = paired[paired["outcome"] == "CAPPED_LOSS"]
    counts = paired["contrast"].value_counts()
    assert counts.to_dict() == {"ARM_AT_FIXED_TARGET": 6 * 8 * 3, "TARGET_AT_FIXED_ARM": 3 * 8 * 3}
    for row in paired.to_dict("records"):
        own = loss[row["world"], row["target"], row["arm"], row["nominal_alpha"]]
        other = loss[row["world"], row["reference_target"], row["reference_arm"], row["nominal_alpha"]]
        assert row["estimate"] == pytest.approx(own - other, abs=1e-9)


def test_time_limit_stops_before_norm(sources):
    """A projection over the limit draws one DEV_NULL profile and nothing else."""
    status, events, tables = execute(sources, limit=1e-9)
    assert status == "OVER_TIME_LIMIT" and events == [("DRAW", "DEV_NULL"), ("SAVE", "PROFILE")]
    assert (tables["PROFILE"]["planned_paths"] == 3 * 28 + 6 * 2 * 2).all()
    assert set(tables["PROFILE"]["suite"]) == {"SOURCE", *run.ARMS}


def test_main_writes_tables(tmp_path):
    """A tiny run writes the plan and every table, and an existing directory is refused."""
    output = tmp_path / "pilot"
    argv = ["--output", str(output), "--max-seconds", "1e6"]
    argv += [part for name in SIZES for part in (f"--{name.replace('_', '-')}", "2")]
    assert run.main(argv) == 0
    assert {path.stem for path in output.glob("*.csv")} == {
        "PROFILE", "WORLDS", "NORM", "CALIBRATION", "HOLD", "SUPPORT", "OUTCOMES", "PAIRED", "COST"}
    meta = json.loads((output / "DESIGN.json").read_text())
    assert [tuple(cell) for cell in meta["cells"]] == list(run.CELLS) and meta["targets"]["full_j"] == 0.05
    with pytest.raises(SystemExit):
        run.main(argv)
