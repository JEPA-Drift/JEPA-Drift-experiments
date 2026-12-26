"""I17: shared innovations, two shift profiles with their path KL, frozen residual state, R1 parity and cutoffs."""
import json
import math
from itertools import combinations, groupby, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i17 as run
from experiments import ia_day_innovation_run as earlier
from experiments.ia_day_variance_score import variance_path
from experiments.pca_scale_invariant_run import KERNELS

SEED, BASES = 7, range(2)
COUNTS = ["count_early", "count_useful", "count_late", "count_absent"]


@pytest.fixture(scope="module")
def worlds():
    """{phi: World} of the test seed."""
    return run.make_worlds(SEED)


@pytest.fixture(scope="module")
def frozen(worlds):
    """{phi: Frozen} fitted on each clean FIT."""
    return {phi: run.freeze(world.fit) for phi, world in worlds.items()}


def drawn(worlds, role):
    """Latent innovations of the test bases in one role."""
    return next(run.draws(worlds, role, len(BASES)))[1]


def test_roles_are_separate_and_every_phi_shares_the_latent_fit(worlds):
    """Roles share no latent row; both phi have one population and one latent FIT panel but distinct FIT rows."""
    for one, two in combinations([drawn(worlds, role) for role in ("CAL", "HOLD", "ALT")], 2):
        assert not np.isclose(one, two).all(axis=-1).any()
    population, latent = worlds[0.0].population, []
    for phi, world in worlds.items():
        assert world.population is population
        rows = (world.fit.rows * world.fit.scale + world.fit.center) @ population.vectors / np.sqrt(population.values)
        latent.append((rows[1:] - phi * rows[:-1]) / math.sqrt(1.0 - phi * phi))
    np.testing.assert_allclose(latent[1], latent[0], atol=1e-9)
    assert np.abs(worlds[0.3].fit.rows - worlds[0.0].fit.rows).max() > 0.1
    assert not np.isclose(latent[0][:run.LENGTH], drawn(worlds, "CAL")[0, -run.LENGTH:]).all(axis=-1).any()


def test_targets_have_their_own_profile_and_path_information(worlds):
    """Paired signs cancel to the null path; means and path KL are analytical and coincide at phi 0 only."""
    table = {(row["ar_coefficient"], row["target"]): row for row in run.information_rows()}
    innovation = drawn(worlds, "ALT")
    elapsed = np.arange(1, run.LENGTH - run.ONSET + 2)[:, None]
    for phi, world in worlds.items():
        population, gain, paths = world.population, math.sqrt(1.0 - phi * phi), {}
        null, shift = run.raw_paths(population, phi, innovation), run.signed_shifts(world, BASES)
        np.testing.assert_array_equal(shift, run.signed_shifts(worlds[0.0], BASES))
        profiles = {run.OBSERVED: np.ones(elapsed.shape), run.INNOVATION: gain * (1.0 - phi ** elapsed) / (1.0 - phi)}
        for target, profile in profiles.items():
            paths[target] = run.raw_paths(population, phi, np.concatenate([innovation] * 2), target, shift)
            plus, minus = np.split(paths[target], 2)
            np.testing.assert_allclose((plus + minus) / 2.0, null, atol=1e-9)
            mean = (plus - minus) / 2.0
            assert not mean[:, :run.ONSET - 1].any()
            np.testing.assert_allclose(mean[:, run.ONSET - 1:], profile * shift[:2, None], atol=1e-9)
            white = run.ar_residuals(mean, phi) @ population.vectors / (gain * np.sqrt(population.values))
            kl = 0.5 * np.sum(white * white, axis=-1)[:, run.ONSET - 1:]
            np.testing.assert_allclose(kl[:, 0], table[phi, target]["onset_day_path_kl"], rtol=1e-9)
            np.testing.assert_allclose(kl[:, 1:], table[phi, target]["later_day_path_kl"], rtol=1e-9)
        assert table[phi, run.OBSERVED]["equal_across_targets"] == (phi == 0.0)
        assert np.array_equal(paths[run.OBSERVED], paths[run.INNOVATION]) == (phi == 0.0)


def test_residual_state_comes_from_fit_and_scores_are_the_r1_scores(worlds, frozen):
    """The state repeats T1 on FIT alone, the scale is applied once, and both arms are exact, causal R1 paths."""
    for phi, world in worlds.items():
        item, published = frozen[phi], earlier.fit_operators(world)
        residual, expected = item.operators[run.RESIDUAL], published.kernels[earlier.FITTED]
        assert item.estimate == published.coefficients[earlier.FITTED] != phi
        assert item.estimate == pytest.approx(phi, abs=0.03) and len(residual.fit.rows) == run.FIT_DAYS - 1
        for name in ("rows", "center", "scale"):
            np.testing.assert_array_equal(getattr(residual.fit, name), getattr(expected.fit, name))
        assert not residual.fit.center.any() and item.operators[run.CENTRED].fit is world.fit
        raw = run.raw_paths(world.population, phi, drawn(worlds, "HOLD"))
        rows = world.fit.canonical(raw)
        paths = run.score(item, raw, "HOLD")
        inputs = {run.CENTRED: rows, run.RESIDUAL: run.ar_residuals(rows, item.estimate) / residual.fit.scale}
        for name, values in inputs.items():
            Y, _ = item.operators[name].transform(run.OPERATOR, values)
            np.testing.assert_array_equal(paths[name, run.ANCHOR], KERNELS["RAW_LR_JS"](Y))
            np.testing.assert_array_equal(paths[name, run.VARIANCE], variance_path(Y)[0])
        changed, cut = raw.copy(), 200
        changed[:, cut:] += 4.0 * world.fit.scale
        moved = run.score(item, changed, "HOLD")
        assert tuple(paths) == run.CELLS
        for cell, path in paths.items():
            gap = np.abs(moved[cell] - path)
            assert gap[:, :cut].max() <= 1e-10 < gap[:, cut:].max()
            assert not path[:, :run.SCORE_START - 1].any()


def test_cutoffs_are_strict_and_contrasts_keep_every_hit_class():
    """Ties never alarm, unattainable ranks miss, and early hits stay in the counts, the loss and the contrasts."""
    records = run.calibrate({run.STRATUM: np.arange(1.0, 41.0)})
    assert [(row["cutoff"], row["rank_k"], row["attainable"]) for row in records] == [
        (math.inf, 41, False), (40.0, 40, True), (39.0, 39, True)]
    path = np.zeros((2, run.LENGTH))
    path[0, 99], path[1, 129] = 40.0, 39.0
    np.testing.assert_array_equal(run.first_hits(path, records), [[-1, -1], [-1, -1], [100, -1]])
    cuts = {(phi, *cell): records for phi, cell in product(run.COEFFICIENTS, run.CELLS)}
    risk = run.hold_rows(cuts, {key: np.tile([-1, 100, 130, -1], (3, 1)) for key in cuts})
    assert all([row["events"], *(row[name] for name in COUNTS)] == [2, 1, 1, 0, 2] for row in risk)
    days = {(run.RESIDUAL, run.VARIANCE): [[100, 126], [300, -1]], (run.CENTRED, run.VARIANCE): [[126, 126]] * 2}
    hits = {(phi, target, *cell): np.tile(days.get(cell, [[-1, -1]] * 2), (3, 1, 1))
            for phi, target, cell in product(run.COEFFICIENTS, run.TARGETS, run.CELLS)}
    rows = pd.DataFrame(run.outcome_rows(cuts, hits, risk))
    own = rows[(rows["representation"] == run.RESIDUAL) & (rows["arm"] == run.VARIANCE)]
    assert len(own) == 12 and (own[COUNTS] == 1).to_numpy().all() and (own["capped_loss_estimate"] == 94.0).all()
    paired = pd.DataFrame(run.paired_rows(cuts, hits, risk))
    loss = paired[paired["outcome"] == "CAPPED_LOSS"].groupby("contrast")["estimate"].unique()
    assert {name: values.tolist() for name, values in loss.items()} == dict(zip(
        run.CONTRASTS, ([-124.0], [-31.0], [0.0], [93.0], [93.0])))
    risks = [column for column in paired if column.endswith("_hold_risk")]
    assert len(risks) == 4 and (paired[risks] == 0.5).to_numpy().all() and set(paired["comparison"]) == {run.UNMATCHED}


def test_a_strong_shift_alarms_in_the_useful_window(worlds, frozen):
    """Positive control: four FIT SD of either sign and target alarm on days 126..250 above the same quiet noise."""
    innovation = drawn(worlds, "ALT")
    for phi, world in worlds.items():
        quiet = run.score(frozen[phi], run.raw_paths(world.population, phi, innovation), "ALT")
        shift = np.tile(4.0 * world.fit.scale, (len(BASES), 1))
        signed, paired = np.concatenate([shift, -shift]), np.concatenate([innovation] * 2)
        for target in run.TARGETS:
            raw = run.raw_paths(world.population, phi, paired, target, signed)
            for cell, path in run.score(frozen[phi], raw, "ALT").items():
                record = dict(cutoff=float(run.path_maxima(quiet[cell]).max()) + 1.0)
                assert (run.endpoint(run.first_hits(path, [record]))[0] == "USEFUL").all()


def test_a_tiny_run_writes_the_plan_and_six_tables_in_order(tmp_path, monkeypatch):
    """CAL and HOLD tables precede every ALT draw, tables are complete, and a filled directory is refused."""
    events, draw, write = [], run.innovations, run.save_fair_csv

    def innovations(seed, width, background, role, bases, days):
        events.append(("DRAW", role))
        return draw(seed, width, background, role, bases, days)

    def saved(table, path):
        events.append(("SAVE", path.stem))
        write(table, path)

    monkeypatch.setattr(run, "innovations", innovations)
    monkeypatch.setattr(run, "save_fair_csv", saved)
    output = tmp_path / "run"
    argv = ["--out-root", str(output), "--seed", str(SEED), "--n-cal", "19", "--n-hold", "3", "--n-alt", "2"]
    assert run.main(argv) == 0
    assert [event for event, _ in groupby(events)] == [
        ("SAVE", "FIT"), ("SAVE", "INFORMATION"), ("DRAW", "CAL"), ("SAVE", "CALIBRATION"), ("DRAW", "HOLD"),
        ("SAVE", "HOLD"), ("DRAW", "ALT"), ("SAVE", "OUTCOMES"), ("SAVE", "PAIRED")]
    expected = dict(FIT=4, INFORMATION=4, CALIBRATION=24, HOLD=24, OUTCOMES=48, PAIRED=300)
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", *(f"{name}.csv" for name in expected)}
    tables = {name: pd.read_csv(output / f"{name}.csv", float_precision="round_trip") for name in expected}
    assert {name: len(table) for name, table in tables.items()} == expected
    plan = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    assert plan["seed"] == SEED != run.SEED == 2026122617 and plan["data"]["ar_coefficients"] == [0.0, 0.3]
    assert len({*plan["keys"]["noise_roots"].values(), plan["keys"]["target_root"]}) == 6
    outcomes = tables["OUTCOMES"]
    assert (outcomes[COUNTS].sum(axis=1) == 4).all()
    control = outcomes[outcomes["ar_coefficient"] == 0.0]
    one, two = (control[control["target"] == target].drop(columns="target").reset_index(drop=True)
                for target in run.TARGETS)
    pd.testing.assert_frame_equal(one, two)
    with pytest.raises(SystemExit):
        run.main(argv)
