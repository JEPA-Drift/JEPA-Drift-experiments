"""E0 evidence: fixed starts and weights, an exactly fair past-only factor and a Page maximum kept apart from it."""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_evidence as run

SEED, SIZES = 7, dict(n_cal=39, n_hold=4, n_alt=3)


@pytest.fixture(scope="module")
def whitened():
    """{stratum: FIT-whitened CAL rows about the known center} of three bases."""
    source = run.known_center_source(SEED)
    assert not source.fit.center.any()
    whitener = run.fit_map(source.fit.rows).whitener
    return {stratum: run.realize(source, cell, "CAL", range(3))[0].rows @ whitener.T
            for stratum, cell in run.strata_cells(run.K20).items()}


def test_starts_and_weights_are_fixed_and_inactive_mass_stays_at_one():
    """Sixteen dyadic weights sum to exactly 1, and unreached starts and unassigned mass keep value 1."""
    assert run.START_DAYS == tuple(range(65, 306, 16)) and run.ONSET not in run.START_DAYS
    assert run.START_WEIGHTS == (0.0625,) * 16 and math.fsum(run.START_WEIGHTS) == 1.0
    products = run.start_products(np.full((1, 375), math.log(2.0)), run.START_DAYS)
    value = np.exp(run.log_mixture(products, run.START_WEIGHTS)[0, [63, 69, 80]])
    np.testing.assert_allclose(value, [1.0, (2 ** 6 + 15) / 16, (2 ** 17 + 2 + 14) / 16], rtol=1e-10)
    half = np.exp(run.log_mixture(products[:2], (0.25, 0.25))[0, [63, 69]])
    np.testing.assert_allclose(half, [1.0, 0.5 + 0.25 + 0.25 * 2 ** 6], rtol=1e-10)
    for weights in ((0.6, 0.6), (1.0, 0.0), (0.5,)):
        with pytest.raises(ValueError):
            run.log_mixture(products[:2], weights)


def test_factor_is_fair_on_each_sign_orbit_and_its_direction_reads_past_rows_only(whitened):
    """F(row) + F(-row) = 2 given the same past in both strata, and current or later rows never move a direction."""
    for rows in whitened.values():
        log_f, direction = run.log_factor(rows), run.spatial_window(rows, run.WINDOW)[0]["JS"]
        assert (log_f <= math.log(2.0)).all() and np.abs(log_f[:, 64:]).max() > 0.0
        for day in (65, 126, 375):
            flipped, future = rows.copy(), rows.copy()
            flipped[:, day - 1] *= -1.0
            future[:, day - 1:] = 5.0 - 2.0 * future[:, day - 1:]
            other = run.log_factor(flipped)
            np.testing.assert_allclose(np.exp(log_f[:, day - 1]) + np.exp(other[:, day - 1]), 2.0, rtol=1e-12)
            np.testing.assert_array_equal(other[:, :day - 1], log_f[:, :day - 1])
            moved = run.spatial_window(future, run.WINDOW)[0]["JS"]
            np.testing.assert_array_equal(moved[:, :day], direction[:, :day])


def test_product_and_mixture_have_mean_one_over_all_sign_patterns_but_page_does_not():
    """Enumerating the signs of six rows after a fixed past is an exact symmetric null with recomputed directions."""
    base = np.random.default_rng(SEED).standard_normal((70, run.K20))
    base[:64] += 0.5
    signs = 2.0 * ((np.arange(64)[:, None] >> np.arange(6)) & 1) - 1.0
    rows = np.tile(base, (64, 1, 1))
    rows[:, 64:] *= signs[:, :, None]
    paths = run.statistics(run.log_factor(rows), (65, 67, 69), (0.5, 0.25, 0.125))
    for statistic in run.E_PROCESSES:
        np.testing.assert_allclose(np.exp(paths[statistic]).mean(axis=0), 1.0, rtol=1e-10)
    assert np.exp(paths[run.PAGE][:, -1]).mean() > 1.01


def test_mixture_never_exceeds_the_page_maximum_plus_inactive_mass():
    """The mixture is at most active mass x Page maximum + inactive mass, and it is a different path."""
    rows = np.random.default_rng(SEED).standard_normal((4, 375, run.K20))
    rows[:, run.ONSET - 1:] += 0.2
    paths = run.statistics(run.log_factor(rows))
    reached = np.arange(1, 376) >= np.array(run.START_DAYS)[:, None]
    active = np.array(run.START_WEIGHTS) @ reached
    page, mixture = np.exp(paths[run.PAGE]), np.exp(paths[run.MIXTURE])
    assert (mixture <= (active * page + 1.0 - active) * (1.0 + 1e-9)).all()
    assert (paths[run.FIXED] <= paths[run.PAGE] + 1e-12).all()
    assert (np.abs(paths[run.MIXTURE] - paths[run.PAGE]).max(axis=1) > 0.1).all()


def test_ville_hits_are_weak_and_empirical_hits_are_strict_on_one_based_days():
    """Reaching 1 / alpha at index 129 is a Ville crossing on day 130; equality with a CAL cutoff is not a hit."""
    path, level = np.zeros((1, 375)), np.log(1.0 / 0.05)
    path[0, 129] = level
    empirical = tuple(dict(nominal_alpha=alpha, cutoff=level) for alpha in run.ALPHAS)
    ville = tuple(dict(nominal_alpha=alpha) for alpha in run.ALPHAS)
    cuts = {(run.FIXED, run.VILLE): ville, (run.FIXED, run.EMPIRICAL): empirical}
    days = run.readings(cuts, {run.FIXED: path})
    assert days[run.FIXED, run.VILLE].ravel().tolist() == [-1, -1, 130]
    assert days[run.FIXED, run.EMPIRICAL].ravel().tolist() == [-1, -1, -1]


def test_page_is_never_labelled_an_e_process():
    """Page has the empirical reading only, and neither its columns nor the design call it a martingale."""
    assert [statistic for statistic, calibration in run.READINGS if calibration == run.VILLE] == [*run.E_PROCESSES]
    assert run.PAGE not in run.E_PROCESSES
    record = json.loads(json.dumps(run.design_record(SEED, SIZES)))
    page = [row for row in record["readings"] if row["statistic"] == run.PAGE]
    assert [(row["e_process"], row["kind"]) for row in page] == [(False, "MAXIMUM_OVER_STARTS")]
    assert page[0]["calibration"] == run.EMPIRICAL and "NOT AN E-PROCESS" in record["statistics"][run.PAGE]
    assert record["arl"].startswith("NO ARL STATEMENT")


def test_role_streams_are_new_and_separate():
    """No other experiment uses the E0 namespace, and CAL, HOLD and ALT bases never share a draw."""
    names = [path.name for path in Path(run.__file__).parent.glob("*.py")
             if "0x4530" in path.read_text(encoding="utf-8")]
    assert names == ["ia_day_evidence.py"] and run.NAMESPACE == 0x4530
    source, cells = run.known_center_source(SEED), run.strata_cells(run.K20)
    first = [run.realize(source, cells["CLEAN"], role, range(2))[0].rows[:2, 0, 0] for role in ("CAL", "HOLD", "ALT")]
    assert np.unique(first).size == 6


def test_main_writes_the_design_first_and_complete_tables(tmp_path, monkeypatch):
    """DESIGN precedes every cohort, CAL cutoffs precede HOLD, and tables cover every reading and hit class."""
    out, events = tmp_path / "run", []
    draw, write = run.null_cohort, run.save_fair_csv

    def cohort(source, cells, role, n, reduce):
        assert (out / "DESIGN.json").is_file()
        events.append(f"DRAW_{role}")
        return draw(source, cells, role, n, reduce)

    def save(table, path):
        events.append(path.stem)
        write(table, path)

    monkeypatch.setattr(run, "null_cohort", cohort)
    monkeypatch.setattr(run, "save_fair_csv", save)
    argv = ["--output", str(out), "--seed", str(SEED)]
    argv += [item for name, n in SIZES.items() for item in (f"--{name.replace('_', '-')}", str(n))]
    assert run.main(argv) == 0
    assert events == ["DRAW_CAL", "CALIBRATION", "DRAW_HOLD", "HOLD", "OUTCOMES", "PAIRED", "COST"]
    expected = dict(CALIBRATION=15, HOLD=30, OUTCOMES=30, PAIRED=108)
    tables = {name: pd.read_csv(out / f"{name}.csv") for name in expected}
    assert {name: len(table) for name, table in tables.items()} == expected
    for name, total in (("HOLD", "n_hold"), ("OUTCOMES", "n_paths")):
        counts = tables[name][[f"count_{kind}" for kind in ("early", "useful", "late", "missed")]].sum(axis=1)
        assert (counts == tables[name][total]).all()
    assert (tables["HOLD"]["ville_bound"].notna() == (tables["HOLD"]["calibration"] == run.VILLE)).all()
    assert str(tmp_path) not in (out / "DESIGN.json").read_text()
    with pytest.raises(SystemExit):
        run.main(argv)
