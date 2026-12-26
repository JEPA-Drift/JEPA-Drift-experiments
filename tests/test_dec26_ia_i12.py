"""I12 onset sensitivity: fixed unit capital, onset-free schedules, per-onset endpoints and exact paired injection."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i12 as run
from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import realize

SEED, SIZES = 7, dict(n_hold=4, n_alt=3)


@pytest.fixture(scope="module")
def world():
    """(source, CLEAN cell, whitener, ALT raw noise, ALT raw shifts) of two bases."""
    source, cell = e0.known_center_source(SEED), run.strata_cells(run.K20)["CLEAN"]
    whitener = run.fit_map(source.fit.rows).whitener
    return source, cell, whitener, run.raw_noise(source, "ALT", range(2)), run.raw_shifts(source, cell, range(2))


def test_every_schedule_starts_with_one_unit_and_uniform_is_the_e0_mixture(world):
    """Weights sum to exactly 1, the geometric ratio is 0.85, and two schedules reproduce the E0 paths."""
    source, _, whitener, noise, _ = world
    assert {name: len(weights) for name, weights in run.SCHEDULES.items()} == {
        run.FIXED: 1, run.UNIFORM: 16, run.GEOMETRIC: 16}
    assert all(math.fsum(weights) == 1.0 for weights in run.SCHEDULES.values())
    geometric = np.array(run.SCHEDULES[run.GEOMETRIC])
    np.testing.assert_allclose(geometric[1:] / geometric[:-1], 0.85, rtol=1e-12)
    increments = e0.log_factor(source.fit.canonical(noise) @ whitener.T)
    paths, parent = run.schedule_paths(increments), e0.statistics(increments)
    np.testing.assert_array_equal(paths[run.UNIFORM], parent[e0.MIXTURE])
    np.testing.assert_array_equal(paths[run.FIXED], parent[e0.FIXED])
    for path in paths.values():
        np.testing.assert_allclose(path[:, :64], 0.0, atol=1e-12)


def test_unstarted_mass_keeps_value_one_until_its_first_factor():
    """On day 81 the second start has one factor; ruined early starts leave exactly the unstarted mass."""
    double = run.schedule_paths(np.full((1, 375), math.log(2.0)))
    ruined = run.schedule_paths(np.full((1, 375), -50.0))
    for name in (run.UNIFORM, run.GEOMETRIC):
        weights = run.SCHEDULES[name]
        value = weights[0] * 2.0 ** 17 + weights[1] * 2.0 + math.fsum(weights[2:])
        assert math.exp(double[name][0, 80]) == pytest.approx(value, rel=1e-10)
        assert math.exp(ruined[name][0, 87]) == pytest.approx(math.fsum(weights[2:]), rel=1e-10)
    assert ruined[run.FIXED][0, 87] == pytest.approx(-1200.0)


def test_evidence_ignores_the_onset_and_every_future_row(world):
    """Paths before an onset equal the null paths, and replacing later rows never changes an earlier value."""
    source, _, whitener, noise, delta = world
    rows = source.fit.canonical(np.concatenate([noise, noise]))
    null = run.evidence(whitener, rows)
    for onset in run.ONSETS:
        future = rows.copy()
        future[:, onset - 1:] = 5.0 - 2.0 * future[:, onset - 1:]
        for changed in (run.alt_rows(source, noise, delta, onset), future):
            for name, path in run.evidence(whitener, changed).items():
                np.testing.assert_array_equal(path[:, :onset - 1], null[name][:, :onset - 1])
                assert (path[:, onset - 1:] != null[name][:, onset - 1:]).any()


def test_crossing_is_weak_and_each_onset_has_its_own_window():
    """Equality with 1 / alpha is a hit; first-hit classes and losses change exactly at the window edges."""
    path = np.zeros((2, 375))
    path[0, 88], path[1, 88] = np.log(20.0), np.nextafter(np.log(20.0), 0.0)
    assert run.THRESHOLD == 20.0 and run.first_days(path).tolist() == [89, -1]
    for onset in run.ONSETS:
        category, loss = run.onset_endpoint(np.array([onset - 1, onset, onset + 124, onset + 125, -1]), onset)
        assert category.tolist() == ["EARLY", "USEFUL", "USEFUL", "LATE", "MISSED"]
        assert loss.tolist() == [125, 1, 125, 125, 125]
    days = np.array([65, 125, 126, 250, 251, 375, -1])
    np.testing.assert_array_equal(run.onset_endpoint(days, 126)[1], endpoint(days)[1])
    for bad_days, onset in (([64], 89), ([376], 89), ([0], 89), ([89.0], 89), ([89], 64), ([89], 252), ([89], 89.0)):
        with pytest.raises(ValueError):
            run.onset_endpoint(np.array(bad_days), onset)


def test_raw_shift_starts_on_the_onset_and_both_signs_share_their_base(world):
    """Plus paths precede minus paths, onsets share noise and target, and E0 is recovered at day 126."""
    source, cell, _, noise, delta = world
    both, signed = np.concatenate([noise, noise]), np.concatenate([delta, -delta])
    for onset in run.ONSETS:
        rows = run.alt_rows(source, noise, delta, onset)
        np.testing.assert_array_equal(rows[:, :onset - 1], source.fit.canonical(both)[:, :onset - 1])
        moved = (rows * source.fit.scale - both)[:, onset - 1:]
        np.testing.assert_allclose(moved, np.broadcast_to(signed[:, None], moved.shape), atol=1e-12)
    observed, truth = realize(source, cell, "ALT", range(2))
    np.testing.assert_array_equal(truth.delta, delta)
    np.testing.assert_allclose(run.alt_rows(source, noise, delta, 126), observed.rows, rtol=0.0, atol=1e-12)
    energy = 0.5 * np.sum(delta * np.linalg.solve(source.population.sigma, delta.T).T, axis=1)
    np.testing.assert_allclose(energy, cell.j, rtol=1e-9)
    hold = run.raw_noise(source, "HOLD", range(2))
    np.testing.assert_allclose(source.fit.canonical(hold), realize(source, cell, "HOLD", range(2))[0].rows, atol=1e-12)
    assert np.unique(np.concatenate([hold, noise])[:, 0, 0]).size == 4


def test_paired_rows_keep_the_base_as_the_unit():
    """One useful plus path moves one base by half its loss change, also in the late-minus-early contrast."""
    hits = {(onset, name): np.full((2, 4), -1) for onset in run.ONSETS for name in run.SCHEDULES}
    hits[217, run.GEOMETRIC][0, 0] = 217
    risk = [dict(schedule=name, risk=0.01 * i) for i, name in enumerate(run.SCHEDULES)]
    rows = {(row["contrast"], row["onset"]): row for row in run.paired_rows(hits, risk)
            if row["outcome"] == "CAPPED_LOSS"}
    label, expected = f"{run.GEOMETRIC}_MINUS_{run.UNIFORM}", mean_interval([-62.0, 0.0, 0.0, 0.0])
    for key in ((label, "217"), (f"LATE_MINUS_EARLY_OF_{label}", "217_MINUS_89")):
        assert rows[key]["n_base"] == 4 and {name: rows[key][name] for name in expected} == expected
        assert (rows[key]["hold_risk"], rows[key]["reference_hold_risk"]) == (0.02, 0.01)
    assert len(rows) == 5 and rows[label, "89"]["estimate"] == 0.0


def test_main_saves_hold_before_alt_and_writes_compact_tables(tmp_path, monkeypatch):
    """A small study writes the five declared files, with HOLD free of ALT endpoints."""
    out, draw = tmp_path / "run", run.alt_days

    def alt(*args):
        assert (out / "HOLD.csv").is_file() and not (out / "OUTCOMES.csv").exists()
        return draw(*args)

    monkeypatch.setattr(run, "alt_days", alt)
    argv = ["--output", str(out), "--seed", str(SEED)]
    argv += ["--n-hold", str(SIZES["n_hold"]), "--n-alt", str(SIZES["n_alt"])]
    assert run.main(argv) == 0
    names = dict(SCHEDULES=33, HOLD=3, OUTCOMES=6, PAIRED=10)
    assert {path.name for path in out.iterdir()} == {"DESIGN.json", *(f"{name}.csv" for name in names)}
    tables = {name: pd.read_csv(out / f"{name}.csv") for name in names}
    assert {name: len(table) for name, table in tables.items()} == names
    assert not [name for name in tables["HOLD"] if "onset" in name or "useful" in name]
    outcomes = tables["OUTCOMES"]
    for sign, total in (("count", 6), ("plus", 3), ("minus", 3)):
        assert (outcomes[[f"{sign}_{label.lower()}" for label in run.CLASSES]].sum(axis=1) == total).all()
    design = json.loads((out / "DESIGN.json").read_text())
    assert design["clock"]["onsets"] == [89, 217] and design["sizes"] == SIZES
    assert {row["total_capital"] for row in design["schedules"].values()} == {1.0}
    with pytest.raises(SystemExit):
        run.main(argv)
