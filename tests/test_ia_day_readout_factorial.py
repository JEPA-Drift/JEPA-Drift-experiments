"""Representation x readout factorial: no choice on test cohorts, coupled seeds and separate LOC and SHAPE tables."""
import json
import math
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_readout_factorial as run
from experiments import ia_day_representation_bridge as bridge

SEED, N, CUT = 7, 3, 200
SIZES = dict(n_cal=40, n_hold=4, n_alt=N)
KEY = ["representation", "readout", "nominal_alpha"]


@pytest.fixture(scope="module")
def platform():
    """(Source, FIT panel, arms) of one seed."""
    source, fit = run.make_platform(SEED)
    return source, fit, run.make_arms(fit, SEED)


@pytest.fixture(scope="module")
def results():
    """(ordered draw and save events, {table: frame}) of one reduced run."""
    events, tables, null, target = [], {}, run.null_panel, run.target_panels

    def save(name, rows):
        events.append(f"{name} saved")
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "null_panel", lambda source, role, n: events.append(role) or null(source, role, n))
        patch.setattr(run, "target_panels", lambda source, n: events.append("ALT") or target(source, n))
        run.run_factorial(SEED, save, **SIZES)
    return events, tables


def test_no_readout_is_chosen_on_test_cohorts(results):
    """Cutoffs are saved before HOLD and ALT are drawn, and every cell is reported at its own CAL cutoff."""
    events, tables = results
    assert events == ["CAL", "CALIBRATION saved", "HOLD", "HOLD saved", "PAIRED_HOLD saved", "ALT", "BASELINE saved",
                      "LOC saved", "PAIRED_LOC saved", "SHAPE saved", "PAIRED_SHAPE saved", "COST saved"]
    cells = [(kind, readout, alpha) for kind in bridge.KINDS for readout in run.READOUTS for alpha in design.ALPHAS]
    frozen = tables["CALIBRATION"].set_index(KEY)["cutoff"]
    for name in ("CALIBRATION", "HOLD", *run.TARGETS):
        cutoff = tables[name].set_index(KEY)["cutoff"]
        assert list(cutoff.index) == cells
        np.testing.assert_array_equal(cutoff, frozen)
        assert not {"rank", "best", "selected", "winner"} & set(tables[name])
    assert run.design_record(SEED, SIZES)["selection"].startswith("NONE")


def test_targets_share_seeded_noise(platform):
    """Both targets and signs reuse each ALT base, reruns are identical and roles have their own seeds."""
    source, before = platform[0], run.ONSET - 1
    panels, again = run.target_panels(source, N), run.target_panels(source, N)
    assert all(panels[target].digests == again[target].digests for target in run.TARGETS)
    loc, shape = (panels[target].values for target in run.TARGETS)
    np.testing.assert_allclose(shape[:, :before], loc[:, :before], atol=1e-12)
    np.testing.assert_allclose(loc[:N, :before], loc[N:, :before], atol=1e-12)
    cal, hold = (run.null_panel(source, role, N) for role in ("CAL", "HOLD"))
    groups = [set(panel.digests) for panel in (cal, hold, panels[run.LOC])]
    assert len(set.union(*groups)) == 4 * N
    other = run.make_platform(SEED + 1)[0]
    assert run.null_panel(other, "CAL", N).digests != cal.digests


def test_each_target_changes_one_moment(platform):
    """LOC adds a signed shift to the base noise; SHAPE rescales the support about zero and adds no shift."""
    source, before = platform[0], run.ONSET - 1
    population, panels = source.population, run.target_panels(source, N)
    delta, support = run.target_truth(source, N)
    np.testing.assert_allclose(delta, design.realize(source, run.CELL, "ALT", range(N))[1].delta, atol=1e-14)
    assert (support.sum(axis=1) == run.SUPPORT).all() and not support[:, 0].any()
    raw = {target: panel.values * source.fit.scale + source.fit.center for target, panel in panels.items()}
    plus, minus = np.split(raw[run.LOC][:, before:], 2)
    np.testing.assert_allclose((plus - minus) / 2.0, np.broadcast_to(delta[:, None], plus.shape), atol=1e-10)
    noise = ((plus + minus) / 2.0) @ population.vectors / np.sqrt(population.values)
    factors = run.variance_factors(run.CELL.j)
    assert factors[0] > 1.0 > factors[1] > 0.0
    for rows, factor in zip(np.split(raw[run.SHAPE][:, before:], 2), factors):
        latent = rows @ population.vectors / np.sqrt(population.values)
        gain = np.where(support, math.sqrt(factor), 1.0)[:, None]
        np.testing.assert_allclose(latent, noise * gain, atol=1e-9)


def test_analytical_baseline_separates_the_targets(results):
    """The full map keeps both KLs, smaller maps lose some, and only LOC moves the encoded mean."""
    table = results[1]["BASELINE"]
    assert len(table) == 12 and set(table["full_j"]) == {run.CELL.j}
    full = table["representation"] == "IDENTITY"
    np.testing.assert_allclose(table.loc[full, ["retention_min", "retention_max"]], 1.0, rtol=1e-8)
    assert (table.loc[~full, "retention_max"] < 1.0).all() and (table["retention_min"] > 0.0).all()
    shape = table[table["target"] == run.SHAPE]
    assert (shape["mean_shift_square_max"] == 0.0).all()
    assert (shape["energy_drift_sd_mean"] * shape["sign"] > 0.0).all()
    assert (table.loc[table["target"] == run.LOC, "mean_shift_square_min"] > 0.0).all()
    assert set(table.loc[~full, "retained_dimension"]) == {run.DIMENSION}


def test_loc_and_shape_have_separate_tables(results):
    """Each outcome table holds one target, endpoint and cohort, and pairs stay inside that cohort."""
    tables = results[1]
    for name in run.TARGETS:
        assert set(tables[name]["target"]) == {name} == set(tables[f"PAIRED_{name}"]["cell"])
        assert set(tables[name]["endpoint"]) == {run.TARGETS[name]["endpoint"]}
        assert set(tables[f"PAIRED_{name}"]["outcome"]) == {"CAPPED_LOSS"}
    cohorts = [set(tables[name]["cohort_digest"]) for name in ("HOLD", *run.TARGETS)]
    assert [len(cohort) for cohort in cohorts] == [1, 1, 1] and len(set.union(*cohorts)) == 3
    for name, cohort in zip(("HOLD", *run.TARGETS), cohorts):
        assert set(tables[f"PAIRED_{name}"]["cohort_digest"]) == cohort


def test_pairs_change_one_factor(results):
    """Representation pairs fix the readout, readout pairs fix the representation, and dimensions are explicit."""
    for name in ("HOLD", *run.TARGETS):
        table = results[1][f"PAIRED_{name}"]
        assert len(table) == 54
        same_kind = table["arm_representation"] == table["reference_representation"]
        same_readout = table["arm_readout"] == table["reference_readout"]
        assert (same_kind == (table["factor"] == "READOUT")).all() and (same_kind ^ same_readout).all()
        same_dimension = table["arm_dimension"] == table["reference_dimension"]
        assert (table["same_dimension_policy"] == same_dimension).all()
        anchored = table[~same_dimension]
        assert set(anchored["arm_dimension"]) == {run.DIMENSION}
        assert set(anchored["reference_dimension"]) == {design.K20}


def test_readouts_are_frozen_and_causal(platform):
    """The readouts of a representation share one encoder, and later rows never change an earlier score."""
    source, _, arms = platform
    panel = run.null_panel(source, "HOLD", 2)
    values = panel.values.copy()
    values[:, CUT:] += 5.0
    changed = replace(panel, values=values)
    for (kind, readout), arm in arms.items():
        assert arm.encoder is arms[kind, run.MEAN].encoder and arm.readout == readout
        before, after = (arm.read(item, []).path for item in (panel, changed))
        np.testing.assert_allclose(after[:, :CUT], before[:, :CUT], atol=1e-8)
        assert not before[:, :64].any() and np.abs(after[:, CUT:] - before[:, CUT:]).max() > 1e-3


def test_main_writes_the_plan_and_tables_once(tmp_path):
    """A reduced run writes the plan and every table, and an existing output is refused."""
    output = tmp_path / "run"
    argv = ["--output", str(output), "--seed", str(SEED), "--n-cal", "20", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    assert json.loads((output / "DESIGN.json").read_text())["stage"] == "IA_DAY_B1_READOUT_FACTORIAL"
    names = {"CALIBRATION", "HOLD", "LOC", "SHAPE", "PAIRED_HOLD", "PAIRED_LOC", "PAIRED_SHAPE", "BASELINE", "COST"}
    assert {path.stem for path in output.glob("*.csv")} == names
    with pytest.raises(SystemExit):
        run.main(argv)
