"""Donor transport panel: whole donor rows, donor-FIT separation, bounded batches and frozen block lengths."""
import json

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_donor_transport as run
from experiments import ia_day_tail_transport as tails

SEED, SIZES, CELLS = 7, dict(n_cal=20, n_hold=18, n_alt=9), run.declared_cells()


def panel(world, **sizes):
    """(draw and save events, {table: frame}) of one run; draws list their rule, role and bases."""
    events, tables, latent_paths = [], {}, run.latent_paths

    def draw(own, rule, role, bases):
        events.append(("DRAW", rule, role, tuple(bases)))
        return latent_paths(own, rule, role, bases)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "latent_paths", draw)
        run.run_panel(world, CELLS, save, **sizes)
    return events, tables


@pytest.fixture(scope="module")
def world():
    """K20 world with the declared donor."""
    return run.make_world(SEED, design.K20)


@pytest.fixture(scope="module")
def pilot(world):
    """Events and tables of one small run."""
    return panel(world, **SIZES)


def donor_index(world, path):
    """Donor day of every resampled row, after checking that the whole vector is that donor row."""
    order = np.argsort(world.donor[:, 0])
    index = order[np.searchsorted(world.donor[order, 0], path[:, 0])]
    np.testing.assert_array_equal(path, world.donor[index])
    return index


@pytest.mark.parametrize("role", run.MONITORED)
def test_whole_vectors_are_retained(world, role):
    """Both rules deliver intact donor rows; blocks are circular 16-day runs and iid rows are not runs."""
    block, iid = (run.latent_paths(world, rule, role, range(2)) for rule in (run.BLOCK, run.IID))
    inside = np.arange(1, design.LENGTH) % 16 != 0
    for path in block:
        step = np.diff(donor_index(world, path)) % run.DONOR_DAYS
        assert (step[inside] == 1).all() and (step[~inside] != 1).any()
    for path in iid:
        assert np.mean(np.diff(donor_index(world, path)) % run.DONOR_DAYS == 1) < 0.05
    for rule, paths in ((run.BLOCK, block), (run.IID, iid)):
        np.testing.assert_array_equal(run.latent_paths(world, rule, role, (1,))[0], paths[1])


@pytest.mark.parametrize("rule", run.BLOCKS)
def test_same_day_cross_sections_are_those_of_donor_days(world, rule):
    """Every same-day statistic of a resampled path is the statistic of the donor day it copies."""
    path = run.latent_paths(world, rule, "CAL", (0,))[0]
    own, donor = (run.day_statistics(world.population.returns(rows)) for rows in (path, world.donor))
    for name, values in own.items():
        np.testing.assert_allclose(values, donor[name][donor_index(world, path)], rtol=1e-9, atol=1e-12)


def test_donor_is_independent_of_fit(world):
    """Donor and FIT have separate streams even for equal seeds, and FIT cannot be resampled from the donor."""
    reference = tails.make_worlds(SEED, design.K20)[tails.GARCH_T7]
    np.testing.assert_array_equal(world.fit.rows, reference.fit.rows)
    other = run.make_world(SEED, design.K20, donor_seed=run.DONOR_SEED + 1)
    np.testing.assert_array_equal(other.fit.rows, world.fit.rows)
    assert not np.array_equal(other.donor, world.donor)
    np.testing.assert_array_equal(run.donor_rows(run.DONOR_SEED, design.K20), world.donor)
    key = (run.DONOR_SEED, design.K20, "FIT", "NOISE")
    fit_latent, _ = tails.latent_rows(tails.GARCH_T7, run.DONOR_DAYS, design.K20, design.generator(*key))
    assert abs(np.corrcoef(fit_latent.ravel(), world.donor.ravel())[0, 1]) < 0.03
    assert not world.donor.flags.writeable and np.abs(world.donor.mean(axis=0)).max() < 1e-12
    with pytest.raises(ValueError):
        run.latent_paths(world, run.BLOCK, "FIT", (0,))


def test_batch_counts_cover_every_base_once(world, pilot):
    """Batches are bounded and partition the bases, and the ledger counts every scored path."""
    events, tables = pilot
    for rule in run.BLOCKS:
        draws = {role: [event[3] for event in events if event[:3] == ("DRAW", rule, role)] for role in run.MONITORED}
        assert draws["CAL"].pop(0) == tuple(range(20))  # the unscored diagnostic draw
        assert {role: [len(bases) for bases in parts] for role, parts in draws.items()} == {
            "CAL": [16, 4], "HOLD": [16, 2], "ALT": [8, 1]}
        for role, size in zip(run.MONITORED, SIZES.values()):
            assert sum(draws[role], ()) == tuple(range(size))
    cost = tables["COST"].groupby("cohort")["scored_paths"].unique()
    assert {role: list(counts) for role, counts in cost.items()} == {"CAL": [40], "HOLD": [36], "ALT": [36]}
    record = run.design_record(world, CELLS, SIZES)
    assert record["resampling"]["blocks_per_path"] == {run.BLOCK: 24, run.IID: 375}


def test_block_lengths_are_not_selected_on_hold(world, pilot):
    """Lengths are read-only constants, cutoffs precede HOLD, and another HOLD size changes no other result."""
    events, tables = pilot
    assert dict(run.BLOCKS) == {run.BLOCK: 16, run.IID: 1}
    with pytest.raises(TypeError):
        run.BLOCKS[run.BLOCK] = 8
    frozen = events.index(("SAVE", "CALIBRATION"))
    assert {event[2] for event in events[:frozen] if event[0] == "DRAW"} == {"CAL"}
    assert {event[2] for event in events[frozen:] if event[0] == "DRAW"} == {"HOLD", "ALT"}
    for table in tables.values():
        if "resampling" in table:
            assert dict(zip(table["resampling"], table["block_length"])) == dict(run.BLOCKS)
    _, other = panel(world, **{**SIZES, "n_hold": 3})
    for name in ("SQUARE_DEPENDENCE", "CALIBRATION", "RESAMPLING"):
        pd.testing.assert_frame_equal(tables[name], other[name])


def test_square_dependence_matches_its_conditional_expectation(pilot):
    """Averaging over all block starts gives the donor value; only the block rule keeps short-lag dependence."""
    donor = np.random.default_rng(3).standard_normal((64, 3))
    paths = donor[(np.arange(64)[:, None] + np.arange(16)) % 64]
    for lag in (1, 8, 15):
        average = run.square_products(paths, donor, lag).mean()
        assert average == pytest.approx(run.donor_dependence(donor, lag), abs=1e-12)
    assert run.same_block_share(16, 1) == pytest.approx(351 / 374)
    assert run.same_block_share(16, 16) == run.same_block_share(1, 1) == 0.0
    table = pilot[1]["SQUARE_DEPENDENCE"].set_index(["space", "lag", "resampling"])
    block, iid = (table.loc[("LATENT", 1, rule)] for rule in (run.BLOCK, run.IID))
    assert block["donor_autocorrelation"] == iid["donor_autocorrelation"] > 0.03
    assert iid["expected_given_donor"] == 0.0 and abs(iid["estimate"]) < 0.03 < block["expected_given_donor"]
    assert block["estimate"] > iid["estimate"]


def test_tables_report_conditional_paired_results(pilot):
    """Composite cutoffs, both strata, all cells and mean paired differences carry their conditioning and J label."""
    tables = pilot[1]
    cal, outcomes = tables["CALIBRATION"], tables["OUTCOMES"]
    assert cal["attainable"].tolist() == [False, False, True] * 4
    assert (cal["cutoff"] == cal[["cutoff_clean", "cutoff_quarter_x2"]].max(axis=1)).all()
    assert set(tables["HOLD"]["stratum"]) == {"CLEAN", "QUARTER_X2"}
    for name in ("HOLD", "OUTCOMES"):
        counts = tables[name][["count_early", "count_useful", "count_late", "count_absent"]]
        assert len(counts) == 24 and (counts.sum(axis=1) == 18).all()
    for name in ("HOLD", "OUTCOMES", "PAIRED", "RESAMPLING"):
        assert set(tables[name]["inference"]) == {run.CONDITIONAL["inference"]}
    assert set(outcomes["j_meaning"]) == {"GAUSSIAN_REFERENCE_ONLY"} and "declared_j" not in outcomes
    assert (outcomes["reference_j"] == design.STRONG_J).all()
    loss = outcomes.set_index(["resampling", "scenario", "arm", "nominal_alpha"])["capped_loss_estimate"]
    paired, rules = (tables[name][tables[name]["outcome"] == "CAPPED_LOSS"] for name in ("PAIRED", "RESAMPLING"))
    assert len(paired) == 12 and len(rules) == 18
    static, dynamic = run.RETAINED
    for row in paired.to_dict("records"):
        cell, alpha = (row["resampling"], row["scenario"]), row["nominal_alpha"]
        expected = loss[(*cell, dynamic, alpha)] - loss[(*cell, static, alpha)]
        assert row["estimate"] == pytest.approx(expected, abs=1e-9)
    for row in rules[rules["effect"] != run.NORMALIZER].to_dict("records"):
        key = row["scenario"], row["effect"], row["nominal_alpha"]
        assert row["estimate"] == pytest.approx(loss[(run.BLOCK, *key)] - loss[(run.IID, *key)], abs=1e-9)


def test_main_writes_the_plan_and_aggregates_only(tmp_path):
    """A tiny run identifies the donor and FIT, writes every aggregate table and refuses an existing directory."""
    output = tmp_path / "panel"
    argv = ["--output", str(output), "--n-cal", "2", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    assert {path.stem for path in output.glob("*.csv")} == {
        "SOURCES", "CROSS_SECTION", "SQUARE_DEPENDENCE", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED", "RESAMPLING",
        "COST"}
    meta = json.loads((output / "DESIGN.json").read_text())
    sources = pd.read_csv(output / "SOURCES.csv").set_index("source")
    assert meta["donor"]["seed"] == run.DONOR_SEED != meta["fit"]["seed"] == run.SEED
    assert sources.loc["DONOR", "sha256"] == meta["donor"]["sha256"] != meta["fit"]["sha256"]
    assert sources.loc["FIT", "sha256"] == meta["fit"]["sha256"]
    assert meta["resampling"]["block_lengths"] == {run.BLOCK: 16, run.IID: 1}
    assert meta["data"]["source"] == "SYNTHETIC_ONLY" and meta["data"]["dataset"] is None
    with pytest.raises(SystemExit):
        run.main(argv)
