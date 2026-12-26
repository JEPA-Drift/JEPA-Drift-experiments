"""I08: one factor about three centres; exact symmetry and analytic labels belong to the known centre only."""
import json

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i08 as run
from experiments.ia_day_design import realize
from experiments.pca_scale_invariant import spatial_rows, spatial_window, symmetric_increments

SEED, SIZES = 7, dict(n_cal=39, n_hold=4, n_alt=3)


@pytest.fixture(scope="module")
def world():
    """(source, cells, whitener, offsets) of one small seed."""
    source = run.e0.known_center_source(SEED)
    whitener = run.fit_map(source.fit.rows).whitener
    return source, run.strata_cells(run.K20), whitener, run.centre_offsets(SEED)


def opposite_pair(whitener, offset, raw):
    """F(x) + F(-x) of each raw row about one centre, with the direction fixed by the observed past of x."""
    own, opposite = ((sign * raw - offset) @ whitener.T for sign in (1.0, -1.0))
    direction, increments = spatial_window(own, run.e0.WINDOW)
    u = np.sum(direction["JS"] * spatial_rows(opposite), axis=-1)
    return np.exp(increments[run.e0.FACTOR]) + np.exp(symmetric_increments(u))


def test_opposite_rows_are_fair_at_the_known_centre_only(world):
    """A fixed past direction gives F(x) + F(-x) = 2 about zero in both strata; a biased pair gains on average."""
    source, cells, whitener, offsets = world
    np.testing.assert_allclose(offsets[run.BIASED] - offsets[run.ESTIMATED], 0.5 * np.eye(run.K20)[0], atol=1e-12)
    assert 0.0 < np.abs(offsets[run.ESTIMATED]).max() < 0.1 and not offsets[run.KNOWN].any()
    for cell in cells.values():
        raw = realize(source, cell, "CAL", range(3))[0].rows
        pairs = {centre: opposite_pair(whitener, offset, raw)[:, 64:] for centre, offset in offsets.items()}
        np.testing.assert_allclose(pairs[run.KNOWN], 2.0, rtol=1e-12)
        assert np.abs(pairs[run.ESTIMATED] - 2.0).max() > 1e-6
        assert pairs[run.BIASED].mean() > 2.02


def test_miscentring_creates_evidence_on_null_paths(world):
    """The known arm is the E0 path, the biased arm grows without any drift, and rows are never centred twice."""
    source, cells, whitener, offsets = world
    observed = realize(source, cells["CLEAN"], "CAL", range(3))[0]
    paths = run.centre_paths(whitener, offsets, observed, "CAL", [])
    direct = run.e0.evidence_paths(whitener, observed, "CAL", [])
    for statistic in run.e0.STATISTICS:
        np.testing.assert_allclose(paths[run.KNOWN][statistic], direct[statistic], rtol=0.0, atol=1e-10)
    known, biased = (paths[centre][run.e0.MIXTURE][:, -1].mean() for centre in (run.KNOWN, run.BIASED))
    assert biased > known + 5.0
    shifted = run.replace(observed, fit=run.replace(observed.fit, center=np.ones(run.K20)))
    with pytest.raises(ValueError):
        run.centre_paths(whitener, offsets, shifted, "CAL", [])


def test_every_centre_reads_past_rows_only(world):
    """Changing rows from one day on moves neither the direction of that day nor any earlier path value."""
    source, cells, whitener, offsets = world
    observed = realize(source, cells["QUARTER_X2"], "CAL", range(2))[0]
    before = run.centre_paths(whitener, offsets, observed, "CAL", [])
    for day in (65, 126, 306):
        rows = observed.rows.copy()
        rows[:, day - 1:] = 5.0 - 2.0 * rows[:, day - 1:]
        after = run.centre_paths(whitener, offsets, run.replace(observed, rows=rows), "CAL", [])
        for centre, offset in offsets.items():
            old, new = (spatial_window((x - offset) @ whitener.T, run.e0.WINDOW)[0]["JS"][:, :day]
                        for x in (observed.rows, rows))
            np.testing.assert_allclose(new, old, rtol=0.0, atol=1e-10)
            for statistic, path in after[centre].items():
                np.testing.assert_allclose(path[:, :day - 1], before[centre][statistic][:, :day - 1], rtol=0.0, atol=1e-10)


def test_unstarted_weight_stays_at_one_about_every_centre(world):
    """Capital is 1 before day 65, then 15 of 16 weights wait at 1, and 14 of 16 on day 81."""
    source, cells, whitener, offsets = world
    observed = realize(source, cells["CLEAN"], "CAL", range(2))[0]
    paths = run.centre_paths(whitener, offsets, observed, "CAL", [])
    for centre, offset in offsets.items():
        log_f = run.e0.log_factor((observed.rows - offset) @ whitener.T)
        mixture = np.exp(paths[centre][run.e0.MIXTURE])
        np.testing.assert_allclose(mixture[:, :64], 1.0, rtol=1e-12)
        one = np.exp(log_f[:, 64:70].sum(axis=1)) + 15.0
        two = np.exp(log_f[:, 64:81].sum(axis=1)) + np.exp(log_f[:, 80]) + 14.0
        np.testing.assert_allclose(mixture[:, [69, 80]], np.stack([one, two], axis=1) / 16.0, rtol=1e-10)


def test_alt_columns_are_the_same_base_and_sign_for_every_centre(world):
    """Across a batch boundary, column 8 of each sign row is base 8 of that sign at every centre and statistic."""
    source, cells, whitener, offsets = world

    def last(observed):
        paths = run.centre_paths(whitener, offsets, observed, "ALT", [])
        return {(centre, name): path[None, :, -1] for centre, group in paths.items() for name, path in group.items()}

    values, _ = run.e0.alt_cohort(source, cells, 9, last)
    for stratum, cell in cells.items():
        observed = realize(source, cell, "ALT", (8,))[0]
        np.testing.assert_array_equal(observed.rows[0, :125], observed.rows[1, :125])
        for key, single in last(observed).items():
            np.testing.assert_allclose(values[(stratum, *key)][0, :, 8], single[0], rtol=0.0, atol=1e-9)


def test_only_known_centre_products_carry_an_analytic_label():
    """Estimated and biased centres and Page are never called e-processes, Ville readings or analytically valid."""
    record = json.loads(json.dumps(run.design_record(SEED, SIZES)))
    assert len(record["readings"]) == 15
    for row in record["readings"]:
        exact = row["centre"] == run.KNOWN and row["statistic"] in run.e0.E_PROCESSES
        inverse = row["calibration"] != run.e0.EMPIRICAL
        assert row["e_process"] == exact == (row["kind"] == "TEST_MARTINGALE")
        assert row["analytic_validity"] == (exact and inverse) == (row["calibration"] == run.e0.VILLE)
        assert not (inverse and row["statistic"] == run.e0.PAGE)


def test_main_saves_hold_risk_before_alt_and_complete_tables(tmp_path, monkeypatch):
    """Tables follow the declared order, cover every centre and reading, and keep prealarms of both signs."""
    out, events = tmp_path / "run", []
    null, alt, write = run.null_cohort, run.e0.alt_cohort, run.save_fair_csv

    def null_cohort(source, cells, role, n, reduce):
        assert (out / "DESIGN.json").is_file()
        events.append(f"DRAW_{role}")
        return null(source, cells, role, n, reduce)

    def alt_cohort(*args):
        events.append("DRAW_ALT")
        return alt(*args)

    def save(table, path):
        events.append(path.stem)
        write(table, path)

    monkeypatch.setattr(run, "null_cohort", null_cohort)
    monkeypatch.setattr(run.e0, "alt_cohort", alt_cohort)
    monkeypatch.setattr(run, "save_fair_csv", save)
    argv = ["--output", str(out), "--seed", str(SEED)]
    argv += [item for name, n in SIZES.items() for item in (f"--{name.replace('_', '-')}", str(n))]
    assert run.main(argv) == 0
    assert events == ["CENTRES", "DRAW_CAL", "CALIBRATION", "DRAW_HOLD", "HOLD", "DRAW_ALT", "OUTCOMES", "PAIRED",
                      "COST"]
    expected = dict(CENTRES=3, CALIBRATION=45, HOLD=90, OUTCOMES=90, PAIRED=270)
    tables = {name: pd.read_csv(out / f"{name}.csv") for name in expected}
    assert {name: len(table) for name, table in tables.items()} == expected
    hold, outcomes = tables["HOLD"], tables["OUTCOMES"]
    exact = (hold["centre"] == run.KNOWN) & (hold["calibration"] == run.e0.VILLE)
    assert (hold["ville_bound"].notna() == exact).all() and exact.sum() == 12
    assert set(hold.loc[hold["centre"] != run.KNOWN, "calibration"]) == {run.UNQUALIFIED, run.e0.EMPIRICAL}
    assert (outcomes["early_plus"] + outcomes["early_minus"] == outcomes["count_early"]).all()
    assert (outcomes["n_paths"] == 2 * SIZES["n_alt"]).all()
