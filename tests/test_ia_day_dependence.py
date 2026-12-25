"""AR dependence panel: stationary sources, explicit shift targets, previsible residuals and matched null cutoffs."""
import json
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_dependence as run
from experiments import ia_day_design as design
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction_run import path_maxima

SEED, SIZES = 7, dict(n_cal=20, n_hold=4, n_alt=3)
WORLDS = tuple(product(run.NOISES, run.COEFFICIENTS))
KEYS = ("background", "ar_coefficient", "arm", "nominal_alpha")


@pytest.fixture(scope="module")
def worlds():
    """Every declared world at K20."""
    return run.make_worlds(SEED, design.K20)


@pytest.fixture(scope="module")
def panel(worlds):
    """(ordered draw and save events, {table: frame}) of one small run."""
    events, tables, innovations = [], {}, run.innovations

    def draw(seed, width, background, role, bases, days):
        events.append(("DRAW", role))
        return innovations(seed, width, background, role, bases, days)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "innovations", draw)
        run.run_panel(worlds, save, **SIZES)
    return events, tables


def shifts(world, target):
    """(raw mean path added by one target, its raw delta) on two development bases."""
    innovation = run.innovations(SEED, world.width, world.background, "DEV_ALT", range(2), design.LENGTH)
    root = design.root_seed(SEED, world.width, "DEV_ALT", "TARGET")
    delta = np.sqrt(design.STRONG_J) * run.unit_targets(root, world.population, "RESIDUAL", range(2))
    null = run.raw_paths(world.population, world.phi, innovation)
    return run.raw_paths(world.population, world.phi, innovation, target, delta) - null, delta


@pytest.mark.parametrize("key", WORLDS)
def test_sources_are_stationary_from_the_first_monitored_day(worlds, key):
    """Unit latent variance on the first and last days, lag-one dependence phi, and stationary parameters."""
    world, (background, phi) = worlds[key], key
    assert 0.0 <= phi < 1.0 and sum(run.DYNAMICS[background]) < 1.0
    innovation = run.innovations(SEED, world.width, background, "DEV_NULL", range(40), design.LENGTH)
    raw = run.raw_paths(world.population, phi, innovation)
    latent = raw @ world.population.vectors / np.sqrt(world.population.values)
    for block in (latent[:, :5], latent[:, -5:]):
        assert np.mean(block ** 2) == pytest.approx(1.0, abs=0.3)
    assert np.mean(latent ** 2) == pytest.approx(1.0, abs=0.1)
    assert np.mean(latent[:, 1:] * latent[:, :-1]) == pytest.approx(phi, abs=0.03)
    expected = np.sqrt(1.0 - phi ** 2) * innovation[:, run.AR_BURN + 1:]
    np.testing.assert_allclose(latent[:, 1:] - phi * latent[:, :-1], expected, atol=1e-9)
    with pytest.raises(ValueError):
        run.raw_paths(world.population, 1.0, innovation)


@pytest.mark.parametrize("key", WORLDS)
def test_innovation_and_observed_shifts_are_distinct_interventions(worlds, key):
    """Each target has its own observed mean, its own residual mean and the declared Gaussian path information."""
    world, phi, elapsed = worlds[key], key[1], np.arange(1, design.LENGTH - design.ONSET + 2)[:, None]
    gain, information = np.sqrt(1.0 - phi ** 2), run.reference_information(phi, design.STRONG_J)
    observed = {run.OBSERVED: np.ones(elapsed.shape),
                run.INNOVATION: gain * (1.0 - phi ** elapsed) / (1.0 - phi)}
    for target, profile in observed.items():
        mean, delta = shifts(world, target)
        assert not mean[:, :design.ONSET - 1].any()
        np.testing.assert_allclose(mean[:, design.ONSET - 1:], profile * delta[:, None], atol=1e-9)
        residual = run.ar_residuals(mean, phi)[:, design.ONSET - 1:]
        first, later = (gain, gain) if target == run.INNOVATION else (1.0, 1.0 - phi)
        np.testing.assert_allclose(residual[:, 0], first * delta, atol=1e-9)
        np.testing.assert_allclose(residual[:, 1:] - later * delta[:, None], 0.0, atol=1e-9)
        for day, expected in zip((0, 1), information[target]):
            white = residual[:, day] @ world.population.vectors / np.sqrt(world.population.values) / gain
            np.testing.assert_allclose(0.5 * np.sum(white ** 2, axis=1), expected, rtol=1e-9)
    assert (information[run.OBSERVED] == information[run.INNOVATION]) == (phi == 0.0)


def test_residuals_use_strictly_earlier_rows_and_never_reset(worlds):
    """A change from day t leaves every earlier residual and score unchanged; the onset day is an ordinary day."""
    world = worlds[run.GARCH_T7, 0.3]
    operators, day = run.fit_operators(world.fit), design.ONSET - 1
    innovation = run.innovations(SEED, world.width, run.GARCH_T7, "DEV_NULL", range(2), design.LENGTH)
    rows = run.observe(world, innovation).rows
    changed = rows.copy()
    changed[:, day:] += 5.0
    residual, other = (run.ar_residuals(values, operators.phi) for values in (rows, changed))
    np.testing.assert_array_equal(other[:, :day], residual[:, :day])
    np.testing.assert_allclose(other[:, day] - residual[:, day], 5.0, atol=1e-9)
    np.testing.assert_allclose(residual[:, 0], np.sqrt(1.0 - operators.phi ** 2) * rows[:, 0], atol=1e-12)
    np.testing.assert_allclose(residual[:, day], rows[:, day] - operators.phi * rows[:, day - 1], atol=1e-12)
    for arm in run.ARMS:
        before, after = (operators.path(arm, values, world.fit) for values in (rows, changed))
        np.testing.assert_allclose(after[:, :day], before[:, :day], atol=1e-10)
        assert (after[:, day:] != before[:, day:]).any()


def test_fit_freezes_the_coefficient_and_the_residual_whitener(worlds):
    """The coefficient is recovered on FIT, its residuals lose lag-one dependence, and other FITs are refused."""
    for (_, phi), world in worlds.items():
        operators = run.fit_operators(world.fit)
        row = run.fit_row(world, operators)
        assert operators.phi == pytest.approx(phi, abs=0.03)
        assert abs(row["ar_residualized_fit_lag_one"]) < 0.02
        assert row["unresidualized_fit_lag_one"] == pytest.approx(operators.phi, abs=1e-9)
        assert not any(whitener.flags.writeable for whitener in operators.whiteners.values())
        other = design.CanonicalFit(world.fit.rows, world.fit.center, world.fit.scale)
        with pytest.raises(ValueError):
            operators.path(run.RESIDUAL, world.fit.rows[None], other)


def test_roles_never_share_draws():
    """FIT, CAL, HOLD and ALT bases are all distinct streams."""
    draws = [run.innovations(SEED, design.K20, run.GAUSSIAN, role, range(2), 10)
             for role in ("FIT", "CAL", "HOLD", "ALT")]
    assert len({block.tobytes() for draw in draws for block in draw}) == 8


def test_evaluation_uses_the_cutoff_of_the_same_null(worlds, panel):
    """Cutoffs are frozen on CAL draws and match the dependent null of the same world and arm in every table."""
    events, tables = panel
    frozen = events.index(("SAVE", "CALIBRATION"))
    assert {role for kind, role in events[:frozen] if kind == "DRAW"} == {"CAL"}
    assert {role for kind, role in events[frozen:] if kind == "DRAW"} == {"HOLD", "ALT"}
    cutoffs = {tuple(row[name] for name in KEYS): row["cutoff"]
               for row in tables["CALIBRATION"].to_dict("records")}
    for key, world in worlds.items():
        operators = run.fit_operators(world.fit)
        maxima = run.null_cohort(world, operators, "CAL", SIZES["n_cal"], lambda arm, path: path_maxima(path), [])
        for arm in run.ARMS:
            assert cutoffs[(*key, arm, 0.05)] == pytest.approx(strict_cutoff(maxima[arm], 0.05)[0], rel=1e-12)
    for row in (*tables["HOLD"].to_dict("records"), *tables["OUTCOMES"].to_dict("records")):
        assert row["cutoff"] == cutoffs[tuple(row[name] for name in KEYS)]
    assert len({value for key, value in cutoffs.items() if key[-1] == 0.05}) == len(worlds) * len(run.ARMS)


def test_tables_pair_bases_and_label_information(panel):
    """Paths are partitioned, contrasts are mean differences, and only Gaussian innovations claim an exact KL."""
    tables = panel[1]
    sizes = dict(FITS=6, CALIBRATION=36, HOLD=36, OUTCOMES=72, PAIRED=72, DEPENDENCE=144)
    assert {name: len(tables[name]) for name in sizes} == sizes
    for name, paths in (("HOLD", 4), ("OUTCOMES", 6)):
        counts = tables[name][["count_early", "count_useful", "count_late", "count_absent"]]
        assert (counts.sum(axis=1) == paths).all()
    outcomes = tables["OUTCOMES"]
    exact = outcomes["j_meaning"] == "EXACT_GAUSSIAN_KL"
    assert (exact == (outcomes["background"] == run.GAUSSIAN)).all()
    loss = {tuple(row[name] for name in (*KEYS[:2], "target", *KEYS[2:])): row["capped_loss_estimate"]
            for row in outcomes.to_dict("records")}
    for background, arm in product(run.NOISES, run.ARMS):
        innovation, observed = (loss[background, 0.0, target, arm, 0.05] for target in run.TARGETS)
        assert innovation == observed
    capped = {name: tables[name][tables[name]["outcome"] == "CAPPED_LOSS"].to_dict("records")
              for name in ("PAIRED", "DEPENDENCE")}
    for row in capped["PAIRED"]:
        key, alpha = (row["background"], row["ar_coefficient"], row["target"]), row["nominal_alpha"]
        expected = loss[(*key, run.RESIDUAL, alpha)] - loss[(*key, run.RAW, alpha)]
        assert row["estimate"] == pytest.approx(expected, abs=1e-9)
    for row in (row for row in capped["DEPENDENCE"] if row["effect"] in run.ARMS):
        key = row["target"], row["effect"], row["nominal_alpha"]
        expected = loss[(row["background"], row["ar_coefficient"], *key)] - loss[(row["background"], 0.0, *key)]
        assert row["estimate"] == pytest.approx(expected, abs=1e-9)


def test_main_writes_the_plan_and_aggregates_only(tmp_path):
    """A tiny run writes the plan and every aggregate table, and refuses an existing directory."""
    output = tmp_path / "panel"
    argv = ["--output", str(output), "--n-cal", "2", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    names = {"FITS", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED", "DEPENDENCE", "COST"}
    assert {path.stem for path in output.glob("*.csv")} == names
    meta = json.loads((output / "DESIGN.json").read_text())
    assert meta["seed"] == run.SEED != design.SEED and meta["width"] == design.K20
    assert meta["targets"]["kind"] == "DATA_DRIFT_MEAN" and set(meta["targets"]["path_j"]) == set(run.TARGETS)
    with pytest.raises(SystemExit):
        run.main(argv)
