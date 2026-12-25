"""Nuisance pilot: frozen cells, shared supports, hidden onsets, J under D Sigma D, overlaps and paired tables."""
import json
from dataclasses import fields, replace

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_nuisance as run
from experiments.pca_info_direction_transfer import retained_kl

SEED, SIZES = 7, dict(n_cal=20, n_hold=4, n_alt=3)
CELLS, HIDDEN = run.declared_cells(design.K20), "ONE_X2_RANDOM_DAY"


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
    """(ordered draw and save events, {table: frame}, private first hits) of one small run."""
    events, tables = [], {}

    def realize(source, cell, role, bases):
        events.append(("DRAW", role))
        return design.realize(source, cell, role, bases)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "realize", realize)
        hits = run.run_pilot(source, CELLS, save, **SIZES)
    return events, tables, hits


def test_cells_are_the_frozen_subset():
    """The anchor is the initial P0 cell and only the x0.5 cell differs from it by a single field."""
    cells = run.declared_cells()
    assert tuple(cells) == (run.ANCHOR, HIDDEN, "ALL_X1.5_DAY1", "QUARTER_X0.5")
    assert cells[run.ANCHOR] == design.INITIAL
    half = next(cell for cell in design.MATRIX if cell.nuisance.factor == 0.5)
    assert cells["QUARTER_X0.5"] == replace(half, tier=design.PILOT)
    assert {name: run.changed_fields(name) for name in cells} == {
        run.ANCHOR: (), HIDDEN: ("support", "day"), "ALL_X1.5_DAY1": ("support", "factor", "day"),
        "QUARTER_X0.5": ("factor",)}
    kinds = [run.contrast_kind(name) for name in cells if name != run.ANCHOR]
    assert kinds == ["JOINT_STRESS", "JOINT_STRESS", "SINGLE_FIELD"]
    assert run.SEED == 20261230 != design.SEED


def test_signs_and_cells_share_supports_and_noise(source):
    """Without its shift each sign is the same noise under the same D, and supports are nested across cells."""
    after = (np.arange(1, design.LENGTH + 1) >= design.ONSET)[:, None]

    def noise(cell):
        observed, truth = design.realize(source, cell, "ALT", range(3))
        raw, shift = observed.rows * source.fit.scale + source.fit.center, truth.delta[:, None] * after
        return (raw[:3] - shift, raw[3:] + shift), truth

    (quiet, _), reference = noise(design.clean(CELLS[run.ANCHOR]))
    supports = {}
    for name, cell in CELLS.items():
        signs, truth = noise(cell)
        for rows in signs:
            np.testing.assert_allclose(rows, truth.scale * quiet, atol=1e-9)
        np.testing.assert_array_equal(truth.delta, reference.delta)
        supports[name] = truth.nuisance_support
    np.testing.assert_array_equal(supports[run.ANCHOR], supports["QUARTER_X0.5"])
    assert (supports[HIDDEN] <= supports[run.ANCHOR]).all() and supports["ALL_X1.5_DAY1"].all()
    assert supports[HIDDEN].sum(axis=1).tolist() == [1, 1, 1]


def test_arms_receive_rows_and_fit_only(source, operators, monkeypatch):
    """Both arms get the same observed object, which holds rows and FIT, and are bound to nothing but their name."""
    calls = []

    def spy(method, observed):
        calls.append((method, observed))
        return design.apply_method(method, observed)

    monkeypatch.setattr(run, "apply_method", spy)
    observed, _ = design.realize(source, CELLS[HIDDEN], "ALT", range(2))
    run.score(operators, observed, "ALT", [])
    assert [method.args for method, _ in calls] == [(arm,) for arm in run.RETAINED]
    assert all(seen is observed and not method.keywords for method, seen in calls)
    assert [field.name for field in fields(observed)] == ["rows", "fit"]


def test_scores_do_not_anticipate_a_hidden_onset(source, operators):
    """Before its random nuisance day every path equals the clean path of the same base, and later it differs."""
    cell = CELLS[HIDDEN]
    quiet, _ = design.realize(source, design.clean(cell), "CAL", range(4))
    hidden, truth = design.realize(source, cell, "CAL", range(4))
    before, after = (run.score(operators, observed, "CAL", []) for observed in (quiet, hidden))
    for arm in run.RETAINED:
        for base, day in enumerate(truth.nuisance_day):
            np.testing.assert_allclose(after[arm][base, :day - 1], before[arm][base, :day - 1], atol=1e-9)
            assert np.abs(after[arm][base, day - 1:] - before[arm][base, day - 1:]).max() > 0.0


def test_daily_j_follows_the_actual_d_sigma_d(source):
    """Daily J is the Gaussian KL under that day's D Sigma D, on both sides of a random nuisance day."""
    for cell in CELLS.values():
        _, truth = design.realize(source, cell, "ALT", range(8))
        for base, first in enumerate(truth.nuisance_day):
            for day in {design.ONSET, design.LENGTH, *(d for d in (first - 1, first) if d >= design.ONSET)}:
                scale = truth.scale[base, day - 1]
                sigma = scale[:, None] * source.population.sigma * scale
                expected = retained_kl(np.eye(design.K20), sigma, truth.delta[base][:, None])[0]
                np.testing.assert_allclose(truth.daily_j[base, day - 1], expected, rtol=1e-8)
        if cell is CELLS[HIDDEN]:
            late = np.flatnonzero(truth.nuisance_day > design.ONSET)
            first = truth.nuisance_day[late]
            assert late.size and (truth.daily_j[late, first - 2] != truth.daily_j[late, first - 1]).all()
        if cell.nuisance.support == "ALL":
            np.testing.assert_allclose(truth.daily_j[:, design.ONSET - 1:], design.STRONG_J / 1.5 ** 2, rtol=1e-8)


def test_overlap_separates_zero_from_missing(pilot):
    """Disjoint energy is zero, an absent support or target is NaN, and scaling every coordinate gives one."""
    delta = np.array([[3.0, 4.0, 0.0]] * 3 + [[0.0, 0.0, 0.0]])
    support = np.array([[1, 0, 0], [0, 0, 1], [0, 0, 0], [1, 0, 0]], dtype=bool)
    share = run.overlap(delta, support)
    np.testing.assert_allclose(share, [0.36, 0.0, np.nan, np.nan])
    columns = run.overlap_columns("raw", share)
    assert [columns[f"raw_{name}"] for name in ("defined", "zero", "missing")] == [2, 1, 2]
    table = pilot[1]["OVERLAP"].set_index("cell")
    assert (table["raw_overlap_missing"] == 0).all() and (table["n_base"] == SIZES["n_alt"]).all()
    assert table.loc["ALL_X1.5_DAY1", ["raw_overlap_min", "canonical_overlap_min"]].tolist() == [1.0, 1.0]
    assert table.loc[HIDDEN, "raw_overlap_max"] < 1.0
    assert table["support_size_max"].tolist() == [5, 1, 20, 5] and set(table["access"]) == {run.TRUTH_ACCESS}


def test_cutoffs_are_composite_per_cell_and_frozen_before_hold(pilot):
    """Each cell and arm uses its larger stratum cutoff from CAL draws only, and cells share the CLEAN cutoff."""
    events, tables, _ = pilot
    frozen = events.index(("SAVE", "CALIBRATION"))
    assert {role for kind, role in events[:frozen] if kind == "DRAW"} == {"CAL"}
    assert {role for kind, role in events[frozen:] if kind == "DRAW"} == {"HOLD", "ALT"}
    cal = tables["CALIBRATION"]
    assert cal["attainable"].tolist() == [False, False, True] * 8
    assert (cal["cutoff"] == cal[["cutoff_clean", "cutoff_nuisance"]].max(axis=1)).all()
    assert (cal[cal["attainable"]].groupby("arm")["cutoff_clean"].nunique() == 1).all()
    expected = cal.set_index(["cell", "arm", "nominal_alpha"])["cutoff"]
    for name in ("HOLD", "OUTCOMES"):
        for key, used in tables[name].groupby(["cell", "arm", "nominal_alpha"])["cutoff"]:
            assert (used == expected[key]).all()


def test_tables_partition_paths_and_pair_bases(pilot):
    """Hit classes partition the paths, and both kinds of contrast are differences of sign-averaged losses."""
    _, tables, hits = pilot
    for name, rows, paths in (("HOLD", 48, 4), ("OUTCOMES", 24, 6)):
        counts = tables[name][["count_early", "count_useful", "count_late", "count_absent"]]
        assert len(counts) == rows and (counts.sum(axis=1) == paths).all()
    loss = tables["OUTCOMES"].set_index(["cell", "arm", "nominal_alpha"])["capped_loss_estimate"]
    static, dynamic = run.RETAINED
    paired, contrasts = (tables[name][tables[name]["outcome"] == "CAPPED_LOSS"]
                         for name in ("PAIRED", "CELL_CONTRASTS"))
    assert len(paired) == 12 and len(contrasts) == 27
    for row in paired.to_dict("records"):
        expected = loss[row["cell"], dynamic, row["nominal_alpha"]] - loss[row["cell"], static, row["nominal_alpha"]]
        assert row["estimate"] == pytest.approx(expected, abs=1e-9)
    for row in contrasts[contrasts["effect"] != run.NORMALIZER].to_dict("records"):
        own, anchor = (loss[cell, row["effect"], row["nominal_alpha"]] for cell in (row["cell"], run.ANCHOR))
        assert row["estimate"] == pytest.approx(own - anchor, abs=1e-9)
    private = hits[hits["role"] == "HOLD"]
    assert len(hits) == 336 and (private["first_hit_day"] > 0).sum() == tables["HOLD"]["events"].sum()


def test_diagnostics_cover_the_retained_arms_with_the_generator_j(pilot):
    """TARGET and PAST_RMS hold two arms, and the J of each transformed arm equals the J of the generator."""
    tables = pilot[1]
    target, past = tables["TARGET"], tables["PAST_RMS"]
    assert set(target["arm"]) == set(past["arm"]) == set(run.RETAINED)
    assert set(target["cell"]) == set(past["cell"]) == set(CELLS)
    np.testing.assert_allclose(target["exact_j_mean"], target["generator_j_mean"], rtol=1e-8)
    daily = tables["DAILY_J"].set_index(["cell", "day"])["generator_j_mean"]
    for row in target.to_dict("records"):
        assert row["exact_j_mean"] == pytest.approx(daily[row["cell"], row["day"]], rel=1e-8)


@pytest.mark.parametrize("private", (False, True))
def test_main_writes_aggregates_and_private_hits_only_on_request(tmp_path, private):
    """A tiny K97 run writes the plan and every aggregate table, and path-level hits only behind the flag."""
    output = tmp_path / "pilot"
    argv = ["--output", str(output), "--n-cal", "2", "--n-hold", "2", "--n-alt", "2"]
    argv += ["--private-first-hits"] if private else []
    assert run.main(argv) == 0
    tables = {"MAPS", "CALIBRATION", "HOLD", "HOLD_PAIRED", "OUTCOMES", "PAIRED", "CELL_CONTRASTS", "OVERLAP",
              "DAILY_J", "TARGET", "PAST_RMS", "COST"}
    assert {path.stem for path in output.glob("*.csv")} == tables
    assert (output / "local" / "FIRST_HITS.csv").exists() is private
    meta = json.loads((output / "DESIGN.json").read_text())
    assert meta["seed"] == run.SEED and meta["uncertainty"]["design_effect"] == 1.0
    assert [cell["name"] for cell in meta["cells"]][0] == meta["initial"] == design.INITIAL.name
    with pytest.raises(SystemExit):
        run.main(argv)
