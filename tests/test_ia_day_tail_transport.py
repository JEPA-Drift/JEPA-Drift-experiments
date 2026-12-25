"""Tail transport panel: exact labels, coupled innovations, leak-free volatility, finite moments and J readings."""
import json
from dataclasses import fields

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_tail_transport as run
from experiments import pca_info_direction_transfer as transfer

SEED, SIZES = 7, dict(n_cal=20, n_hold=4, n_alt=3)
CELLS = run.declared_cells(design.K20)


@pytest.fixture(scope="module")
def worlds():
    """Small-width worlds."""
    return run.make_worlds(SEED, design.K20)


@pytest.fixture(scope="module")
def panel(worlds):
    """(ordered draw and save events, {table: frame}) of one small run."""
    events, tables, latent_paths = [], {}, run.latent_paths

    def draw(world, role, bases):
        events.append(("DRAW", role))
        return latent_paths(world, role, bases)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "latent_paths", draw)
        run.run_panel(worlds, CELLS, save, **SIZES)
    return events, tables


def test_source_labels_name_their_generators(worlds):
    """GAUSSIAN is the P0 source, GARCH_T7 the existing latent generator, and all worlds share one covariance."""
    assert tuple(worlds) == run.BACKGROUNDS == ("GAUSSIAN", "IID_T7", "GARCH_T7")
    assert all(world.background == name for name, world in worlds.items())
    reference = design.make_source(SEED, design.K20)
    for world in worlds.values():
        assert world.population is worlds[run.GAUSSIAN].population
        np.testing.assert_array_equal(world.population.sigma, reference.population.sigma)
    gaussian = worlds[run.GAUSSIAN]
    np.testing.assert_array_equal(gaussian.fit.rows, reference.fit.rows)
    for role, cell in (("CAL", CELLS[run.RAW_FIXED]), ("ALT", CELLS[run.EQUAL_J])):
        own, _ = run.realize(gaussian, cell, role, range(3), run.latent_paths(gaussian, role, range(3)))
        np.testing.assert_array_equal(own.rows, design.realize(reference, cell, role, range(3))[0].rows)
    key = (SEED, "GARCH_T7", "CAL", 3)
    expected = transfer.latent_path(*key, 40, design.K20)
    rows, _ = run.latent_rows(run.GARCH_T7, 40, design.K20, transfer.generator(*key))
    np.testing.assert_array_equal(rows, expected)


def test_t7_worlds_share_innovations_and_differ_by_volatility():
    """Dividing GARCH rows by their past-only volatility gives the iid t7 rows of the same key."""
    iid, garch = (run.latent_rows(name, 300, design.K20, np.random.default_rng(5))
                  for name in (run.IID_T7, run.GARCH_T7))
    np.testing.assert_array_equal(iid[1], 1.0)
    np.testing.assert_allclose(garch[0] / garch[1], iid[0], rtol=1e-12)
    assert garch[1].std() > 0.0


@pytest.mark.parametrize("background", run.BACKGROUNDS)
def test_nuisance_and_target_never_reach_the_volatility(worlds, background):
    """Undoing the shift and D in every cell and sign returns one latent path that obeys its own recursion."""
    world, bases, (alpha, beta) = worlds[background], range(2), run.DYNAMICS[background]
    latent = run.latent_paths(world, "ALT", bases)
    after = (np.arange(1, design.LENGTH + 1) >= design.ONSET)[:, None]
    for scenario in run.COVARIANCE:
        observed, truth = run.realize(world, CELLS[scenario], "ALT", bases, latent)
        raw, shift = observed.rows * world.fit.scale + world.fit.center, truth.delta[:, None] * after
        assert np.abs(truth.delta).max() > 0.0 and truth.scale.max() == 2.0
        for rows in (raw[:2] - shift, raw[2:] + shift):
            noise = rows / truth.scale @ world.population.vectors / np.sqrt(world.population.values)
            np.testing.assert_allclose(noise, latent, atol=1e-9)
    key = (world.seed, world.width, "ALT", "NOISE", 0)
    rows, volatility = run.latent_rows(background, design.LENGTH, world.width, design.generator(*key))
    np.testing.assert_array_equal(rows, latent[0])
    expected = 1.0 - alpha - beta + alpha * rows[:-1] ** 2 + beta * volatility[:-1] ** 2
    np.testing.assert_allclose(volatility[1:] ** 2, expected, rtol=1e-12)


def test_source_moments_are_finite_and_separate_tails_from_dynamics(panel):
    """Fourth moments exist in every world; iid t7 adds tails only, GARCH adds dependence and more tails."""
    table = panel[1]["SOURCES"].set_index("background")
    assert np.isfinite(table.select_dtypes("number").to_numpy()).all()
    np.testing.assert_allclose(table["population_kurtosis"], [3.0, 5.0, 5.0 * 0.0396 / 0.0296])
    assert (table["latent_variance_mean"] - 1.0).abs().max() < 0.2
    assert table.loc[run.GAUSSIAN, "latent_kurtosis_mean"] < 3.3 < table.loc[run.IID_T7, "latent_kurtosis_mean"]
    dependence = table["square_lag1_autocorrelation_mean"]
    assert dependence[[run.GAUSSIAN, run.IID_T7]].abs().max() < 0.03 < dependence[run.GARCH_T7]


def test_j_is_exact_only_for_the_gaussian_world(panel):
    """No table claims an exact or Student KL for t7 noise, and both target rules keep distinct references."""
    tables = panel[1]
    assert not [name for table in tables.values() for name in table if "exact" in name or "student" in name]
    for name in ("MAPS", "OUTCOMES", "ATTENUATION"):
        exact = tables[name]["j_meaning"] == "EXACT_GAUSSIAN_KL"
        assert (exact == (tables[name]["background"] == run.GAUSSIAN)).all()
        assert set(tables[name].loc[~exact, "j_meaning"]) == {"GAUSSIAN_REFERENCE_ONLY"}
    rules = tables["OUTCOMES"].groupby("scenario")["j_covariance"].unique()
    assert {rule: list(values) for rule, values in rules.items()} == {
        run.RAW_FIXED: ["SIGMA"], run.EQUAL_J: ["D_SIGMA_D"]}
    assert (tables["OUTCOMES"]["reference_j"] == design.STRONG_J).all()
    under = tables["ATTENUATION"].set_index("scenario")["reference_j_d_sigma_d_mean"]
    np.testing.assert_allclose(under[run.EQUAL_J], design.STRONG_J, rtol=1e-6)
    raw = under[run.RAW_FIXED].to_numpy()
    np.testing.assert_allclose(raw, raw[0], rtol=1e-6)
    assert abs(raw[0] / design.STRONG_J - 1.0) > 0.01


def test_arms_see_rows_and_fit_and_supports_stay_hidden(worlds):
    """Observed data hold rows and FIT only, and supports are random per base but common to all worlds."""
    supports = []
    for world in worlds.values():
        latent = run.latent_paths(world, "HOLD", range(4))
        observed, truth = run.realize(world, CELLS[run.RAW_FIXED], "HOLD", range(4), latent)
        assert [field.name for field in fields(observed)] == ["rows", "fit"] and observed.fit is world.fit
        assert truth.nuisance_support.sum(axis=1).tolist() == [5] * 4 and not truth.delta.any()
        supports.append(truth.nuisance_support)
    assert len(np.unique(supports[0], axis=0)) > 1
    assert all(np.array_equal(support, supports[0]) for support in supports)


def test_cutoffs_are_frozen_per_world_and_tables_pair_bases(panel):
    """Composite cutoffs come from CAL draws only, paths are partitioned, and contrasts are mean differences."""
    events, tables = panel
    frozen = events.index(("SAVE", "CALIBRATION"))
    assert {role for kind, role in events[:frozen] if kind == "DRAW"} == {"CAL"}
    assert {role for kind, role in events[frozen:] if kind == "DRAW"} == {"HOLD", "ALT"}
    cal = tables["CALIBRATION"]
    assert cal["attainable"].tolist() == [False, False, True] * 6
    assert (cal["cutoff"] == cal[["cutoff_clean", "cutoff_quarter_x2"]].max(axis=1)).all()
    for name, rows, paths in (("HOLD", 36, 4), ("OUTCOMES", 36, 6)):
        counts = tables[name][["count_early", "count_useful", "count_late", "count_absent"]]
        assert len(counts) == rows and (counts.sum(axis=1) == paths).all()
        assert (tables[name]["design_effect"] == 1.0).all()
    loss = tables["OUTCOMES"].set_index(["background", "scenario", "arm", "nominal_alpha"])["capped_loss_estimate"]
    paired, transport = (tables[name][tables[name]["outcome"] == "CAPPED_LOSS"] for name in ("PAIRED", "TRANSPORT"))
    assert len(paired) == 18 and len(transport) == 36
    static, dynamic = run.RETAINED
    for row in paired.to_dict("records"):
        cell, alpha = (row["background"], row["scenario"]), row["nominal_alpha"]
        expected = loss[(*cell, dynamic, alpha)] - loss[(*cell, static, alpha)]
        assert row["estimate"] == pytest.approx(expected, abs=1e-9)
    for row in transport[transport["effect"] != run.NORMALIZER].to_dict("records"):
        key = row["scenario"], row["effect"], row["nominal_alpha"]
        expected = loss[(row["background"], *key)] - loss[(row["reference_background"], *key)]
        assert row["estimate"] == pytest.approx(expected, abs=1e-9)


def test_main_writes_the_plan_and_aggregates_only(tmp_path):
    """A tiny K97 run writes the plan and every aggregate table, and refuses an existing directory."""
    output = tmp_path / "panel"
    argv = ["--output", str(output), "--n-cal", "2", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    tables = {"SOURCES", "MAPS", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED", "TRANSPORT", "ATTENUATION", "COST"}
    assert {path.stem for path in output.glob("*.csv")} == tables
    meta = json.loads((output / "DESIGN.json").read_text())
    assert meta["seed"] == run.SEED != design.SEED and meta["uncertainty"]["design_effect"] == 1.0
    assert set(meta["data"]["noise"]) == set(run.BACKGROUNDS) and len(meta["cells"]) == 2
    with pytest.raises(SystemExit):
        run.main(argv)
