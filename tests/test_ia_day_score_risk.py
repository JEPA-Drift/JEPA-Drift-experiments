"""R0 score moments: exact identities, a numerical integral, causal directions and no mgf for Student rows."""
import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_score_risk as run
from experiments.ia_day_tail_transport import DYNAMICS
from experiments.pca_info_direction import gaussian_increments, page_path
from experiments.pca_info_direction_transfer import Population
from experiments.pca_scale_invariant_run import KERNELS

SEED, BASES = 7, range(2)
SCORED, AFTER = slice(run.SCORE_START - 1, None), slice(run.ONSET - 1, None)
CELLS = run.declared_laws(run.K20)


@pytest.fixture(scope="module")
def worlds():
    """Small-width worlds of every background."""
    return run.make_worlds(SEED, run.K20)


@pytest.fixture(scope="module")
def operators(worlds):
    """Fitted and known operators of every world."""
    return run.make_operators(worlds)


@pytest.fixture(scope="module")
def outputs(tmp_path_factory):
    """(directory, {table: frame}) of one tiny complete run."""
    output = tmp_path_factory.mktemp("score_risk") / "run"
    argv = ["--output", str(output), "--seed", str(SEED), "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    return output, {path.stem: pd.read_csv(path) for path in output.glob("*.csv")}


def members(worlds, operators, background, stratum, role):
    """(raw rows, law, {key: [rows Y, divisors, directions]}) of one cell on the test bases."""
    raw, law = run.deliver_law(worlds[background], CELLS[background, stratum], role, BASES)
    return raw, law, {key: item for key, *item in run.members(operators[background], raw)}


def dense(operators, divisors, law, path, day):
    """(mean, covariance) of one transformed row given the past from explicit matrices, at a zero-based day."""
    divisor = np.broadcast_to(divisors, law.scale.shape)[path, day]
    A = operators.fitted["G0"].whitener / (divisor * operators.fit.scale)
    loadings = law.population.vectors * np.sqrt(law.population.values) * law.volatility[path, day]
    root = A @ (law.scale[path, day][:, None] * loadings)
    return A @ (law.shift[path, day] - operators.fit.center), root @ root.T


def test_known_geometry_identities_are_exact(worlds, operators):
    """Without estimation, RMS or nuisance: log mgf 0, E0 = -|a|^2 / 2 and E1 = J - |a - theta|^2 / 2."""
    known = operators[run.GAUSSIAN][run.KNOWN]
    for role in ("HOLD", "ALT"):
        _, law, items = members(worlds, operators, run.GAUSSIAN, "CLEAN", role)
        for window in run.WINDOWS:
            Y, divisors, theta = items[run.KNOWN, run.STATIC_ARM, window]
            terms = run.gaussian_terms(theta, Y, known, divisors, law)
            norm = np.sum(theta * theta, axis=-1)
            assert norm[:, SCORED].max() > 0.0
            if role == "HOLD":
                np.testing.assert_allclose(terms["log_mgf"][:, SCORED], 0.0, atol=1e-10)
                np.testing.assert_allclose(terms["conditional_mean"], -0.5 * norm, atol=1e-10)
                continue
            target = (law.shift / known.fit.scale) @ known.fitted["G0"].whitener.T
            j = CELLS[run.GAUSSIAN, "CLEAN"].j
            np.testing.assert_allclose(np.sum(target[:, AFTER] ** 2, axis=-1), 2.0 * j, rtol=1e-9)
            gain = j - 0.5 * np.sum((theta - target) ** 2, axis=-1)
            np.testing.assert_allclose(terms["conditional_mean"][:, AFTER], gain[:, AFTER], atol=1e-10)
        assert max(run.identity_gaps(terms, role).values()) < run.TOLERANCE
    _, law, items = members(worlds, operators, run.GAUSSIAN, "CLEAN", "HOLD")
    for key in ((run.FITTED, run.STATIC_ARM, 64), (run.KNOWN, run.DYNAMIC_ARM, 64)):
        Y, divisors, theta = items[key]
        terms = run.gaussian_terms(theta, Y, operators[run.GAUSSIAN][key[0]], divisors, law)
        assert np.abs(terms["null_correction"][:, SCORED]).max() > 1e-4


def test_correction_matches_a_numerical_gaussian_integral():
    """Mean, variance and log mgf equal grid integrals over the latent normal of a wrong center, map and scale."""
    def population(angle, values):
        vectors = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
        return Population(vectors, np.array(values), (vectors * values) @ vectors.T)

    truth, known = population(0.4, (2.0, 0.5)), run.known_operators(population(1.1, (1.4, 0.8)))
    working = replace(known, fit=replace(known.fit, center=np.array([0.3, -0.2])))
    divisors, theta = np.array([[[1.3, 0.8]]]), np.array([[[0.5, -0.3]]])
    law = run.Law(np.array([[[0.25, -0.4]]]), np.array([[[1.0, 2.0]]]), np.ones((1, 1, 2)), np.zeros((1, 1)), truth)
    axis = np.linspace(-12.0, 12.0, 601)
    latent = np.stack(np.meshgrid(axis, axis, indexing="ij"), axis=-1).reshape(-1, 2)
    weight = np.exp(-0.5 * np.sum(latent * latent, axis=1)) / (2.0 * math.pi) * (axis[1] - axis[0]) ** 2
    assert weight.sum() == pytest.approx(1.0, abs=1e-12)
    for item in (law, replace(law, shift=np.zeros((1, 1, 2)))):
        terms = run.gaussian_terms(theta, np.zeros((1, 1, 2)), working, divisors, item)
        value = {name: float(values[0, 0]) for name, values in terms.items()}
        rows = item.shift[0, 0] + item.scale[0, 0] * ((latent * np.sqrt(truth.values)) @ truth.vectors.T)
        rows = (rows - working.fit.center) / working.fit.scale / divisors[0, 0]
        increment = rows @ working.fitted["G0"].whitener.T @ theta[0, 0] - 0.5 * theta[0, 0] @ theta[0, 0]
        mean = weight @ increment
        assert value["conditional_mean"] == pytest.approx(mean, abs=1e-10)
        assert value["conditional_variance"] == pytest.approx(weight @ (increment - mean) ** 2, abs=1e-10)
        assert value["log_mgf"] == pytest.approx(math.log(weight @ np.exp(increment)), abs=1e-10)
        assert min(abs(value["center_term"]), abs(value["covariance_term"])) > 1e-3
    assert value["log_mgf"] == value["null_correction"] == value["center_term"] + value["covariance_term"]


def test_mean_and_conditional_variance_are_distinct(worlds, operators):
    """Both match explicit matrices; noise scale moves the variance only and the shift moves the mean only."""
    _, law, items = members(worlds, operators, run.GAUSSIAN, "QUARTER_X2", "ALT")
    for (geometry, _, _), (Y, divisors, theta) in items.items():
        item = operators[run.GAUSSIAN][geometry]
        terms = run.gaussian_terms(theta, Y, item, divisors, law)
        for path, day in ((0, 99), (1, 125), (3, 200)):
            a, (mean, covariance) = theta[path, day], dense(item, divisors, law, path, day)
            assert terms["conditional_mean"][path, day] == pytest.approx(a @ mean - 0.5 * a @ a, abs=1e-10)
            assert terms["conditional_variance"][path, day] == pytest.approx(a @ covariance @ a, abs=1e-10)
        louder = run.gaussian_terms(theta, Y, item, divisors, replace(law, scale=2.0 * law.scale))
        np.testing.assert_allclose(louder["conditional_mean"], terms["conditional_mean"], atol=1e-12)
        np.testing.assert_allclose(louder["conditional_variance"], 4.0 * terms["conditional_variance"], rtol=1e-10)
        moved = run.gaussian_terms(theta, Y, item, divisors, replace(law, shift=2.0 * law.shift))
        np.testing.assert_allclose(moved["conditional_variance"], terms["conditional_variance"], rtol=1e-12)
        assert np.abs(moved["conditional_mean"] - terms["conditional_mean"])[:, AFTER].max() > 1e-3


def test_directions_use_strictly_past_rows_and_rebuild_the_anchor(worlds, operators):
    """Rows changed from one day on leave that day's direction and moments; the windows form the frozen LR-JS bank."""
    raw, law, items = members(worlds, operators, run.GAUSSIAN, "CLEAN", "HOLD")
    cut, changed = 150, raw.copy()
    changed[:, cut:] = 200.0 - 2.0 * changed[:, cut:]
    after = {key: item for key, *item in run.members(operators[run.GAUSSIAN], changed)}
    for key, (Y, divisors, theta) in items.items():
        other, item = after[key], operators[run.GAUSSIAN][key[0]]
        np.testing.assert_allclose(other[2][:, :cut + 1], theta[:, :cut + 1], atol=1e-12)
        assert np.abs(other[2][:, cut + 1] - theta[:, cut + 1]).max() > 1e-6
        own = run.gaussian_terms(theta, Y, item, divisors, law)
        moved = run.gaussian_terms(other[2], other[0], item, other[1], law)
        for name in ("conditional_mean", "conditional_variance", "log_mgf"):
            np.testing.assert_allclose(moved[name][:, :cut + 1], own[name][:, :cut + 1], atol=1e-10)
    for geometry in run.GEOMETRIES:
        for arm in run.RETAINED:
            bank = [items[geometry, arm, window] for window in run.WINDOWS]
            paths = [page_path(gaussian_increments(Y, theta)) for Y, _, theta in bank]
            np.testing.assert_array_equal(np.maximum.reduce(paths), KERNELS["RAW_LR_JS"](bank[0][0]))


def test_student_cell_has_mean_and_variance_only(worlds, operators, outputs):
    """The privileged past volatility enters the variance, and no exponential moment is named in any Student row."""
    assert [key for key in CELLS if key[0] == run.GARCH_T7] == [(run.GARCH_T7, "CLEAN")]
    raw, law, items = members(worlds, operators, run.GARCH_T7, "CLEAN", "HOLD")
    latent = raw @ law.population.vectors / np.sqrt(law.population.values)
    alpha, beta = DYNAMICS[run.GARCH_T7]
    expected = 1.0 - alpha - beta + alpha * latent[:, :-1] ** 2 + beta * law.volatility[:, :-1] ** 2
    np.testing.assert_allclose(law.volatility[:, 1:] ** 2, expected, rtol=1e-9)
    for (geometry, _, _), (Y, divisors, theta) in items.items():
        item = operators[run.GARCH_T7][geometry]
        terms = run.student_terms(theta, Y, item, divisors, law)
        assert set(terms) == {"conditional_mean", "conditional_variance"}
        a, (mean, covariance) = theta[1, 200], dense(item, divisors, law, 1, 200)
        assert terms["conditional_mean"][1, 200] == pytest.approx(a @ mean - 0.5 * a @ a, abs=1e-10)
        assert terms["conditional_variance"][1, 200] == pytest.approx(a @ covariance @ a, abs=1e-10)
    student, paired = outputs[1]["STUDENT_MOMENTS"], outputs[1]["PAIRED"]
    banned = ("mgf", "correction", "martingale", "e_process", "covariance_term")
    assert not [name for name in student if any(word in name for word in banned)]
    assert set(student["background"]) == {run.GARCH_T7}
    assert student["conditional_law"].str.contains("PRIVILEGED_VOLATILITY").all()
    quantities = set(paired.loc[paired["background"] == run.GARCH_T7, "quantity"])
    assert quantities == {"conditional_mean", "conditional_variance"}


def test_run_writes_paired_aggregates_and_exact_identities(outputs):
    """One tiny run writes the plan and aggregate tables whose identities hold and whose pairs are mean differences."""
    output, tables = outputs
    expected = dict(PROFILE=1, IDENTITIES=20, GAUSSIAN_MOMENTS=512, STUDENT_MOMENTS=256, PAIRED=2048)
    assert {name: len(table) for name, table in tables.items()} == expected
    assert tables["IDENTITIES"]["holds"].all()
    moments = tables["GAUSSIAN_MOMENTS"]
    assert (moments["n_base"] == 2).all()
    assert (moments["privileged_geometry"] == (moments["geometry"] == run.KNOWN)).all()
    parts = moments["center_term_estimate"] + moments["covariance_term_estimate"] + moments["shift_term_estimate"]
    np.testing.assert_allclose(moments["log_mgf_estimate"], parts, atol=1e-10)
    index = ["stratum", "role", "geometry", "arm", "window", "block"]
    table = moments.set_index(index)["null_correction_estimate"]
    paired = tables["PAIRED"].query("quantity == 'null_correction'")
    for row in paired.iloc[::37].to_dict("records"):
        reference = dict(row, geometry=row["reference_geometry"], arm=row["reference_arm"])
        own, other = (table[tuple(item[name] for name in index)] for item in (row, reference))
        assert row["estimate"] == pytest.approx(own - other, abs=1e-10)
    record = json.loads((output / "DESIGN.json").read_text())
    assert record["data"]["source"] == "SYNTHETIC_ONLY" and record["width"] == run.K20
    assert record["clock"]["score_start"] == 65 and record["clock"]["onset"] == 126
    with pytest.raises(SystemExit):
        run.main(["--output", str(output)])


def test_time_gate_stops_before_any_cohort(tmp_path):
    """A limit below the projection leaves the plan and the profile only."""
    output = tmp_path / "gate"
    assert run.main(["--output", str(output), "--max-seconds", "1e-9"]) == 1
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", "PROFILE.csv"}


def test_the_root_seed_is_new():
    """No other experiment module names this root seed, so no keyed stream of an existing lot is reused."""
    own = Path(run.__file__)
    others = [path for path in own.parent.glob("*.py") if path.name != own.name]
    assert not [path.name for path in others if str(run.SEED) in path.read_text(encoding="utf-8")]
