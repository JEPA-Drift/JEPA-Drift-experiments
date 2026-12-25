"""Q0 finalists: DEV freeze before evaluation, fresh cohorts, base-paired contrasts and a report of every cell."""
import json
from dataclasses import replace
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_finalists as run
from experiments import ia_day_joint as joint
from experiments.ia_day_design import ALPHAS, K20, STREAMS, STRONG_J, Observed, root_seed

SEED, SIZES = 7, dict(n_norm=19, n_dev_null=19, n_dev_alt=2, n_cal=39, n_hold=4, n_alt=3)
POINT = ["background", "target", "stratum", "arm", "nominal_alpha"]


@pytest.fixture(scope="module")
def panel():
    """(ordered draw and save events, {table: frame}) of one small run in which every nominee is forced to pass."""
    events, tables, latent_paths, select = [], {}, run.latent_paths, run.select

    def draw(world, role, bases):
        events.append(("DRAW", world.seed, role))
        return latent_paths(world, role, bases)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "latent_paths", draw)
        patch.setattr(run, "select", lambda rows: [dict(row, selected=True) for row in select(rows)])
        assert run.run_matrix(SEED, K20, save, SIZES, limit=1e9) == "COMPLETE"
    return events, tables


def test_selection_is_saved_before_any_evaluation_draw(panel):
    """DEV draws end at SELECTION, and each evaluation role starts only after the table that it must not change."""
    events, roles = panel[0], ["NORM", "CAL", "HOLD", "ALT"]
    dev, fresh = (run.stage_seed(SEED, stage) for stage in run.STAGES)
    frozen = events.index(("SAVE", "SELECTION"))
    before, after = ([event[1:] for event in part if event[0] == "DRAW"]
                     for part in (events[:frozen], events[frozen:]))
    assert set(before) == {(dev, role) for role in ("NORM", "DEV_NULL", "DEV_ALT")}
    assert set(after) == {(fresh, role) for role in roles}
    order = [roles.index(role) for _, role in after]
    assert order == sorted(order)
    for table, role in (("NORM", "CAL"), ("CALIBRATION", "HOLD"), ("HOLD", "ALT")):
        assert events.index(("SAVE", table)) < events.index(("DRAW", fresh, role))


def test_stages_and_roles_are_independent_cohorts_not_replays():
    """Every stage, role and stream has its own root, and frames, FIT panels and latent rows are never reused."""
    keys = [root_seed(run.stage_seed(SEED, stage), K20, role, stream)
            for stage, roles in run.STAGE_ROLES.items() for role, stream in product(roles, STREAMS)]
    assert len(set(keys)) == len(keys) == 36
    dev, fresh = (run.make_setups(SEED, stage, K20)[run.GAUSSIAN].world for stage in run.STAGES)
    assert not np.allclose(dev.population.vectors, fresh.population.vectors)
    assert not np.isin(dev.fit.rows, fresh.fit.rows).any()
    drawn = [run.latent_paths(*key, range(2)).ravel()
             for key in ((dev, "DEV_NULL"), (fresh, "CAL"), (fresh, "HOLD"), (fresh, "ALT"))]
    assert len(np.unique(drawn)) == sum(map(len, drawn))


def test_rule_reads_claimed_cells_only_and_needs_a_strict_gain():
    """Gains outside the claim, ties and unattainable cutoffs never select, and at most three nominees can pass."""
    def chosen(changes, attainable=True):
        rows = [dict(arm=arm, claimed=cell in run.CLAIMS[arm], attainable=attainable,
                     difference_estimate=change if cell in run.CLAIMS[arm] else -50.0)
                for cell, (arm, change) in product(run.CELLS, zip(run.CLAIMS, changes))]
        return [row["arm"] for row in run.select(rows) if row["selected"]]

    assert chosen((-1.0, 0.0, 2.0)) == [run.BALANCED]
    assert chosen((-1.0, -1.0, -1.0)) == list(run.CLAIMS) and len(run.CLAIMS) == 3
    assert chosen((-1.0, -1.0, -1.0), attainable=False) == []
    assert {cell for claim in run.CLAIMS.values() for cell in claim} == set(run.CELLS)


def test_every_cell_arm_and_alpha_is_reported_at_its_cal_cutoff(panel):
    """No cell or point is dropped, and each one carries its own CAL cutoff and the HOLD risk of its stratum."""
    tables = panel[1]
    expected = dict(DEV_NORM=4, DEV=18, SELECTION=3, NORM=4, CALIBRATION=24, HOLD=48, HOLD_PAIRED=36, OUTCOMES=72,
                    PAIRED=108)
    assert {name: len(tables[name]) for name in expected} == expected
    cal, hold, outcomes = (tables[name] for name in ("CALIBRATION", "HOLD", "OUTCOMES"))
    points = {(*cell, arm, alpha) for cell, arm, alpha in product(run.CELLS, run.ARMS, ALPHAS)}
    assert set(outcomes[POINT].itertuples(index=False, name=None)) == points
    assert (cal["cutoff"] == cal[["cutoff_clean", "cutoff_quarter_x2"]].max(axis=1)).all()
    shared = outcomes.merge(cal, on=["background", "arm", "nominal_alpha"], suffixes=("", "_cal"))
    assert len(shared) == 72 and (shared["cutoff"] == shared["cutoff_cal"]).all()
    held = outcomes.merge(hold, on=["background", "stratum", "arm", "nominal_alpha"], suffixes=("", "_null"))
    assert len(held) == 72 and (held["hold_risk"] == held["risk"]).all()
    worst = outcomes[["hold_risk_clean", "hold_risk_quarter_x2"]].max(axis=1)
    assert (outcomes["max_stratum_hold_risk"] == worst).all()
    counts = outcomes[["count_early", "count_useful", "count_late", "count_absent"]]
    assert (counts.sum(axis=1) == 2 * SIZES["n_alt"]).all()
    clean = outcomes.loc[outcomes["stratum"] == "CLEAN", "j_under_d_sigma_d_mean"]
    np.testing.assert_allclose(clean, STRONG_J)


def test_contrasts_pair_bases(panel):
    """A constant per-base gain has a zero-width interval, and saved contrasts are differences of saved means."""
    tables, cell, days = panel[1], run.CELLS[0], np.array([[[130, 180, 240]] * 2])
    hits = {(cell, run.REFERENCE): days, (cell, run.BALANCED): days - 2}
    cuts = {run.BALANCED: ({"nominal_alpha": 0.05, "attainable": True},)}
    risk = [dict(arm=arm, nominal_alpha=0.05, stratum=cell[2], risk=0.0) for arm in run.ARMS]
    loss, recall = run.paired_rows(cuts, hits, risk)
    assert (loss["estimate"], loss["lower"], loss["upper"]) == pytest.approx((-2.0, -2.0, -2.0))
    assert recall["estimate"] == 0.0
    outcomes = tables["OUTCOMES"].set_index(POINT)
    for row in tables["PAIRED"].to_dict("records"):
        values, key = outcomes[f"{row['outcome'].lower()}_estimate"], [row[name] for name in POINT]
        other = values[(*key[:3], run.REFERENCE, key[4])]
        assert row["estimate"] == pytest.approx(values[tuple(key)] - other, abs=1e-9)
    pairs = tables["HOLD_PAIRED"]
    change = (pairs["arm_only"] - pairs["reference_only"]) / pairs["n_hold"]
    np.testing.assert_allclose(pairs["risk_difference"], change, atol=1e-12)


def test_scores_match_their_parents_and_are_causal():
    """The bank and the reference equal the C1 kernels, and later rows never change an earlier score of any arm."""
    setup = run.make_setups(SEED, run.EVALUATION, K20)[run.GARCH_T7]
    setup = replace(setup, scales={"MARKET_RAW": 1.5, "RESIDUAL_RAW": 3.0})
    _, observed, _ = list(run.batches(setup, "HOLD", 2))[1]
    rows, cut = observed.rows.copy(), 200
    rows[:, cut:] = 3.0 - 2.0 * rows[:, cut:]
    before, after = (run.score(setup, item, tuple(run.ARMS), "HOLD")
                     for item in (observed, Observed(rows, observed.fit)))
    members = joint.member_paths(setup.operators, observed, "HOLD", [])
    np.testing.assert_allclose(before[run.BALANCED], joint.bank(members, setup.scales)[0][joint.BALANCED])
    np.testing.assert_array_equal(before[run.REFERENCE], members["FULL_RAW"])
    for arm, path in before.items():
        assert path.any() and not path[:, :64].any()
        np.testing.assert_allclose(after[arm][:, :cut], path[:, :cut], atol=1e-10)


def test_main_stops_over_budget_and_after_an_empty_selection(tmp_path, monkeypatch):
    """Neither a projection over the limit nor an empty selection draws the evaluation cohort."""
    counts = [item for name, n in SIZES.items() for item in (f"--{name.replace('_', '-')}", str(n))]
    base, select = ["--dimension", str(K20), *counts], run.select
    monkeypatch.setattr(run, "select", lambda rows: [dict(row, selected=False) for row in select(rows)])
    cases = (("over", "1e-9", 1, {"PROFILE"}),
             ("empty", "1e9", 0, {"PROFILE", "DEV_NORM", "DEV", "SELECTION", "COST"}))
    for name, limit, code, tables in cases:
        argv = ["--output", str(tmp_path / name), "--max-seconds", limit, *base]
        assert run.main(argv) == code
        assert {path.stem for path in (tmp_path / name).glob("*.csv")} == tables
        assert json.loads((tmp_path / name / "DESIGN.json").read_text())["stage"] == "IA_DAY_Q0_FINALISTS"
        with pytest.raises(SystemExit):
            run.main(argv)
