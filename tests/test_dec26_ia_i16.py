"""I16: isolated worlds and roles, shared latent rows, equal-J targets, unchanged R1 scores and strict cutoffs."""
import json
import math
from itertools import combinations, groupby, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i16 as run
from experiments import ia_day_variance_score as original
from experiments.dec26_ia_i01 import diagonal_covariance
from experiments.pca_scale_invariant_run import KERNELS

SEED, BASES, K = 7, range(2), run.K20
COUNTS = ["count_early", "count_useful", "count_late", "count_absent"]


@pytest.fixture(scope="module")
def panels():
    """{(world, design): Panel} of the test seed."""
    return {(panel.world, panel.design): panel for panel in run.make_panels(SEED)}


def latent(panel, rows):
    """Latent coordinates of raw rows in the population frame of one panel."""
    population = panel.source.population
    return rows @ population.vectors / np.sqrt(population.values)


def test_worlds_and_roles_are_distinct_and_designs_share_latent_rows(panels):
    """Worlds and roles share no latent row, while the designs of one world share FIT and monitoring rows."""
    seeds = {run.world_seed(run.SEED, world) for world in run.WORLDS}
    assert len(seeds) == 3 and max(seeds) < 2 ** 128
    assert set(panels) == set(product(run.WORLDS, run.SCORED))
    draws = []
    for world in run.WORLDS:
        group = [panels[world, name] for name in run.SCORED]
        rows = [[latent(panel, panel.source.fit.rows * panel.source.fit.scale + panel.source.fit.center)
                 for panel in group]]
        rows += [[latent(panel, run.raw_noise(panel.source, role, BASES)) for panel in group]
                 for role in ("CAL", "HOLD", "ALT")]
        for first, *others in rows:
            for other in others:
                np.testing.assert_allclose(other, first, atol=1e-9)
        draws += [first for first, *_ in rows[1:]]
    for one, two in combinations(draws, 2):
        assert not np.isclose(one, two).all(axis=-1).any()


def test_targets_have_equal_strength_and_the_declared_support(panels):
    """Every target has full J at equal magnitudes on its own axes, and DENSE signs are shared across designs."""
    signs = []
    for name in run.SCORED:
        panel, rank = panels[0, name], run.DESIGNS[name][0]
        sizes = dict(MARKET=rank, SPARSE=run.SUPPORT, DENSE=K - rank)
        loads = {target: latent(panel, shift) for target, shift in run.target_shifts(panel, BASES).items()}
        assert tuple(loads) == tuple(run.TARGETS)
        for target, load in loads.items():
            used = np.abs(load) > 1e-9
            assert (used.sum(axis=1) == sizes[target]).all()
            assert used[:, :rank].all() if target == "MARKET" else not used[:, :rank].any()
            np.testing.assert_allclose(np.abs(load[used]), math.sqrt(2.0 * run.J / sizes[target]), rtol=1e-9)
            np.testing.assert_allclose(0.5 * np.sum(load * load, axis=1), run.J, rtol=1e-9)
        signs.append(np.sign(loads["DENSE"][:, 3:]))
    assert all((other == signs[0]).all() for other in signs[1:])
    assert (signs[0][0] != signs[0][1]).any()


def test_scores_are_the_r1_scores_and_read_the_past_only(panels):
    """Each arm equals its frozen R1 kernel, starts on day 65 and ignores every later row."""
    panel, cut = panels[1, "RANK3_WEAK"], 200
    raw = run.raw_noise(panel.source, "HOLD", BASES)
    Y, _ = panel.operators.transform(original.OPERATOR, panel.source.fit.canonical(raw))
    expected = {
        original.ANCHOR: KERNELS["RAW_LR_JS"](Y), original.VARIANCE: original.variance_path(Y)[0],
        run.DIAGONAL: original.covariance_path(Y, (diagonal_covariance(rows)[0] for rows in Y))}
    changed = raw.copy()
    changed[:, cut:] += 4.0 * panel.source.fit.scale
    paths, moved = (run.score(panel, rows, "HOLD") for rows in (raw, changed))
    assert set(paths) == set(expected) == set(run.SELECTED_ARMS)
    for arm, path in paths.items():
        assert path.shape == (len(BASES), run.LENGTH) and not path[:, :run.SCORE_START - 1].any()
        np.testing.assert_array_equal(path, expected[arm])
        gap = np.abs(moved[arm] - path)
        assert gap[:, :cut].max() <= 1e-10 < gap[:, cut:].max()


def test_cutoffs_are_strict_and_prealarms_are_counted(panels):
    """Ties never alarm, unattainable ranks miss, and early hits stay in the counts, the loss and the pairing."""
    records = run.cut_records(np.arange(1.0, 41.0))
    assert [(row["cutoff"], row["rank_k"], row["cal_events"], row["attainable"]) for row in records] == [
        (math.inf, 41, 0, False), (40.0, 40, 0, True), (39.0, 39, 1, True)]
    path = np.zeros((2, run.LENGTH))
    path[0, 99], path[1, 129] = 40.0, 39.0
    np.testing.assert_array_equal(run.first_hits(path, records), [[-1, -1], [-1, -1], [100, -1]])
    panel, cuts = panels[0, "RANK1_SEPARATED"], dict.fromkeys(run.SELECTED_ARMS, records)
    hold = dict.fromkeys(run.SELECTED_ARMS, np.tile([-1, 100, 130, -1], (3, 1)))
    risk = run.hold_rows(panel, cuts, hold)
    assert all([row["events"], *(row[name] for name in COUNTS)] == [2, 1, 1, 0, 2] for row in risk)
    days = np.tile([[100, 126], [300, -1]], (3, 1, 1))
    hits = {(target, arm): days if arm == run.VARIANCE else np.full_like(days, -1)
            for target, arm in product(run.TARGETS, run.SELECTED_ARMS)}
    rows = pd.DataFrame(run.outcome_rows(panel, cuts, hits, risk))
    own = rows[rows["arm"] == run.VARIANCE]
    assert len(own) == 9 and (own[COUNTS] == 1).to_numpy().all()
    for outcome, value in dict(capped_loss=94.0, useful_recall=0.25, early_share=0.25).items():
        assert (own[f"{outcome}_estimate"] == value).all()
    paired = pd.DataFrame(run.paired_rows(panel, cuts, hits, risk)).set_index("outcome")
    for outcome, value in dict(CAPPED_LOSS=-31.0, USEFUL_RECALL=0.25).items():
        assert len(paired.loc[outcome]) == 9 and (paired.loc[outcome, "estimate"] == value).all()
    assert (paired[["arm_hold_risk", "reference_hold_risk"]] == 0.5).to_numpy().all()
    assert (paired["n_base"] == 2).all()


def test_a_strong_shift_alarms_in_the_useful_window(panels):
    """Positive control: four FIT SD of either sign alarm on days 126..250 above the maximum of the same noise."""
    for name in run.SCORED:
        panel = panels[2, name]
        noise = run.raw_noise(panel.source, "ALT", BASES)
        shift = np.tile(4.0 * panel.source.fit.scale, (len(BASES), 1))
        raw = run.deliver(np.concatenate([noise, noise]), run.STRATUM, np.concatenate([shift, -shift]))
        quiet, shifted = (run.score(panel, rows, "ALT") for rows in (noise, raw))
        for arm in run.SELECTED_ARMS:
            record = dict(cutoff=float(run.path_maxima(quiet[arm]).max()) + 1.0)
            assert (run.first_hits(quiet[arm], [record]) == -1).all()
            assert (run.endpoint(run.first_hits(shifted[arm], [record]))[0] == "USEFUL").all()


def test_a_tiny_run_writes_the_plan_and_five_tables_in_order(tmp_path, monkeypatch):
    """CAL and HOLD tables precede every ALT draw, tables are complete, and a filled directory is refused."""
    events, noise, write = [], run.raw_noise, run.save_fair_csv

    def drawn(source, role, bases):
        events.append(("DRAW", role))
        return noise(source, role, bases)

    def saved(table, path):
        events.append(("SAVE", path.stem))
        write(table, path)

    monkeypatch.setattr(run, "raw_noise", drawn)
    monkeypatch.setattr(run, "save_fair_csv", saved)
    output = tmp_path / "run"
    argv = ["--out-root", str(output), "--seed", str(SEED), "--n-cal", "19", "--n-hold", "3", "--n-alt", "2"]
    assert run.main(argv) == 0
    assert [event for event, _ in groupby(events)] == [
        ("SAVE", "SPECTRUM"), ("DRAW", "CAL"), ("SAVE", "CALIBRATION"), ("DRAW", "HOLD"), ("SAVE", "HOLD"),
        ("DRAW", "ALT"), ("SAVE", "OUTCOMES"), ("SAVE", "PAIRED")]
    expected = dict(SPECTRUM=9, CALIBRATION=81, HOLD=81, OUTCOMES=243, PAIRED=162)
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", *(f"{name}.csv" for name in expected)}
    tables = {name: pd.read_csv(output / f"{name}.csv", float_precision="round_trip") for name in expected}
    assert {name: len(table) for name, table in tables.items()} == expected
    plan = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    seeds = {world["seed"] for world in plan["worlds"]}
    assert len(seeds) == 3 and all(set(table["world_seed"]) == seeds for table in tables.values())
    assert (tables["OUTCOMES"][COUNTS].sum(axis=1) == 4).all()
    hold, paired = tables["HOLD"], tables["PAIRED"]
    risk = hold.set_index(["world", "design", "arm", "nominal_alpha"])["risk"].to_dict()
    for side, column in (("arm", "arm_hold_risk"), ("reference_arm", "reference_hold_risk")):
        keys = zip(paired["world"], paired["design"], paired[side], paired["nominal_alpha"])
        assert [risk[key] for key in keys] == paired[column].tolist()
    with pytest.raises(SystemExit):
        run.main(argv)
