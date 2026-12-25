"""Precondition pilot: clock, carried state, class counts, frozen per-arm cutoffs, factorial edges and diagnostics."""
import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_precondition_run as run

SEED, SIZES = 7, dict(n_cal=20, n_hold=4, n_alt=3)
CELLS = run.declared_cells(design.K20)


@pytest.fixture(scope="module")
def source():
    """Small-width source."""
    return design.make_source(SEED, design.K20)


@pytest.fixture(scope="module")
def operators(source):
    """Operators of the small-width FIT."""
    return run.fit_operators(source.fit)


@pytest.fixture(scope="module")
def pilot(source):
    """(ordered draw and save events, {table: frame}) of one small run."""
    events, tables = [], {}

    def realize(source, cell, role, bases):
        events.append(("DRAW", role))
        return design.realize(source, cell, role, bases)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "realize", realize)
        run.run_pilot(source, CELLS, save, **SIZES)
    return events, tables


def test_clock_is_65_126_250_375():
    """The declared K97 cells use the fixed clock, its class boundaries and no alarm before day 65."""
    cells = run.declared_cells()
    assert cells[design.RAW_FIXED] is design.INITIAL and cells[design.EQUAL_J] is design.MATRIX[1]
    clock = run.design_record(design.SEED, cells, SIZES)["clock"]
    names = ("alarm_start", "onset", "useful_last", "length", "loss_cap")
    assert [clock[name] for name in names] == [65, 126, 250, 375, 125] and clock["onset_reset"] is False
    days = np.array([65, 125, 126, 250, 251, 375, -1])
    counts = run.day_counts(run.endpoint(days)[0])
    assert counts == dict(count_early=2, count_useful=2, count_late=2, count_absent=1)
    path = np.zeros((2, design.LENGTH))
    path[0, :64], path[1, 64] = 5.0, 5.0
    assert run.first_hits(path, [dict(cutoff=1.0)]).tolist() == [[-1, 65]]


def test_state_is_carried_across_the_onset(source, operators):
    """A zero row on day 126 costs at most half the squared radial cap, so no arm restarts at the onset."""
    rows = np.zeros((1, design.LENGTH, design.K20))
    rows[:, design.SCORE_START - 1:design.ONSET - 1] = 3.0
    for path in run.score(operators, design.Observed(rows, source.fit), "HOLD", []).values():
        before, after = path[0, design.ONSET - 2:design.ONSET]
        assert before > 1.0 and after >= before - 0.5 - 1e-9


def test_first_hit_classes_sum(pilot):
    """Early, useful, late and absent partition every HOLD and ALT path."""
    for name, rows, paths in (("HOLD", 36, 4), ("OUTCOMES", 54, 6)):
        table = pilot[1][name]
        counts = table[["count_early", "count_useful", "count_late", "count_absent"]]
        assert len(table) == rows and (counts.sum(axis=1) == paths).all()
    hold = pilot[1]["HOLD"]
    assert (hold["events"] == SIZES["n_hold"] - hold["count_absent"]).all()


def test_cutoffs_are_frozen_per_arm_before_hold(pilot):
    """Cutoffs are saved after CAL draws only, differ by arm and are the ones applied to HOLD and ALT."""
    events, tables = pilot
    frozen = events.index(("SAVE", "CALIBRATION"))
    assert {role for kind, role in events[:frozen] if kind == "DRAW"} == {"CAL"}
    assert {role for kind, role in events[frozen:] if kind == "DRAW"} == {"HOLD", "ALT"}
    cal = tables["CALIBRATION"]
    assert cal["attainable"].tolist() == [False, False, True] * len(run.ARMS)
    assert np.isfinite(cal["cutoff"]).tolist() == cal["attainable"].tolist()
    assert cal.loc[cal["attainable"], "cutoff"].nunique() == len(run.ARMS)
    expected = cal.set_index(["arm", "nominal_alpha"])["cutoff"]
    for name in ("HOLD", "OUTCOMES"):
        for key, used in tables[name].groupby(["arm", "nominal_alpha"])["cutoff"]:
            assert (used == expected[key]).all()


@pytest.mark.parametrize("n, attainable", ((98, False), (99, True)))
def test_calibration_takes_the_largest_strict_cutoff(n, attainable):
    """Records match the design rule, a tie is not a hit, alpha 0.01 needs 99 bases and records are read-only."""
    maxima = {"CLEAN": np.linspace(0.0, 1.0, n), "QUARTER_X2": np.linspace(1.0, 2.0, n)}
    records = run.calibrate(maxima)
    path = np.zeros((2, design.LENGTH))
    path[:, 129] = records[2]["cutoff"] + 1.0, records[2]["cutoff"]
    for record, hits in zip(records, run.first_hits(path, records)):
        expected, cutoffs, binding = design.strict_hits(maxima, path, record["nominal_alpha"])
        assert (record["cutoff"], record["binding_stratum"]) == (cutoffs[binding], binding)
        np.testing.assert_array_equal(hits, expected)
    assert run.first_hits(path, records)[2].tolist() == [130, -1]
    assert records[0]["attainable"] is attainable
    with pytest.raises(TypeError):
        records[0]["cutoff"] = 0.0


def test_scores_have_a_positive_and_a_negative_control(source, operators, pilot):
    """A very strong target crosses every attainable cutoff in the useful window and zero rows never alarm."""
    cal = pilot[1]["CALIBRATION"]
    cutoffs = cal[cal["attainable"]].set_index("arm")["cutoff"]
    strong, _ = design.realize(source, replace(CELLS[run.CONTROL], j=4.0), "ALT", range(2))
    silent = design.Observed(np.zeros_like(strong.rows), source.fit)
    loud, quiet = (run.score(operators, observed, "ALT", []) for observed in (strong, silent))
    for arm in run.ARMS:
        useful = loud[arm][:, design.ONSET - 1:design.USEFUL_LAST]
        assert (useful.max(axis=1) > cutoffs[arm]).all()
        assert (run.first_hits(quiet[arm], [dict(cutoff=cutoffs[arm])]) == -1).all()


def test_edges_change_one_factor_and_pair_bases(pilot):
    """Each edge moves one factor and its estimate is the difference of the two sign-averaged mean losses."""
    for edge, (arm, reference) in run.EDGES.items():
        (geometry, normalizer), (other, base) = run.ARMS[arm], run.ARMS[reference]
        assert (geometry == other) == edge.startswith("NORMALIZER") != (normalizer == base)
    paired, outcomes = pilot[1]["PAIRED"], pilot[1]["OUTCOMES"]
    loss = outcomes.set_index(["scenario", "arm", "nominal_alpha"])["capped_loss_estimate"]
    paired = paired[paired["outcome"] == "CAPPED_LOSS"]
    assert len(paired) == 4 * 3 * 3 and (paired["n_base"] == SIZES["n_alt"]).all()
    for row in paired.to_dict("records"):
        arm, reference = (loss[row["scenario"], row[name], row["nominal_alpha"]] for name in ("arm", "reference"))
        assert row["estimate"] == pytest.approx(arm - reference, abs=1e-9)


def test_diagnostics_separate_j_attenuation_and_past_rms(pilot):
    """Exact J matches the generator in every arm, static maps attenuate nothing and past RMS tracks the scale."""
    target, past = pilot[1]["TARGET"], pilot[1]["PAST_RMS"]
    np.testing.assert_allclose(target["exact_j_mean"], target["generator_j_mean"], rtol=1e-8)
    fixed = target[target["scenario"] != design.RAW_FIXED]
    np.testing.assert_allclose(fixed["exact_j_mean"], design.STRONG_J, rtol=1e-8)
    assert (target.loc[target["normalizer"] == "STATIC", "attenuation_mean"] == 1.0).all()
    assert (past.loc[past["normalizer"] == "STATIC", ["divisor_min", "divisor_max"]] == 1.0).all(axis=None)
    scaled = past[(past["arm"] == "DYNAMIC_G0") & (past["scenario"] == design.RAW_FIXED)].set_index("day")
    assert scaled.loc[design.ONSET, "divisor_mean_scaled"] < 1.5 < scaled.loc[250, "divisor_mean_scaled"]
    assert scaled.loc[250, "divisor_mean_unscaled"] < 1.5
    assert set(target["n_base"]) == {SIZES["n_alt"]} and set(target["access"]) == {run.TRUTH_ACCESS}


def test_main_saves_the_plan_and_aggregate_tables(tmp_path):
    """A tiny K97 run writes every aggregate table, claims no attainable alpha and refuses an existing directory."""
    output = tmp_path / "pilot"
    argv = ["--output", str(output), "--n-cal", "2", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    tables = {"MAPS", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED", "TARGET", "PAST_RMS", "COST"}
    assert {path.stem for path in output.glob("*.csv")} == tables
    meta = json.loads((output / "DESIGN.json").read_text())
    assert meta["sizes"] == dict(n_cal=2, n_hold=2, n_alt=2) and meta["size_profile"] == "CUSTOM"
    assert [cell["name"] for cell in meta["cells"]][1] == design.INITIAL.name
    assert not pd.read_csv(output / "CALIBRATION.csv")["attainable"].any()
    with pytest.raises(SystemExit):
        run.main(argv)
