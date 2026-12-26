"""I19: one persistent delivery per base, exact offsets, frozen cutoffs, strict hits and every offset boundary."""
import json
import math
from itertools import combinations, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i01 as i01
from experiments import dec26_ia_i19 as run
from experiments.ia_day_design import ROLES, root_seed

SEED, LAST = 7, {32: 157, 64: 189, 125: 250}
POINT = ["stratum", "arm", "duration", "nominal_alpha"]


@pytest.fixture(scope="module")
def inputs():
    """GARCH-t7 world, fitted operators and both strata of the test seed."""
    return run.make_inputs(SEED, run.K20, (run.GARCH_T7,))


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """(ordered draw and save events, design, {table: frame}) of one tiny command-line run."""
    events, root = [], tmp_path_factory.mktemp("i19") / "run"
    deliver, score, write = i01.deliver_law, run.score_arms, run.save_fair_csv

    def draw(world, cell, role, bases):
        events.append(role)
        return deliver(world, cell, role, bases)

    def blind(operators, raw, law, role, ledger, **scope):
        assert law is None and scope == dict(diagonal=True, oracle=False)
        return score(operators, raw, law, role, ledger, **scope)

    def save(table, path):
        events.append(f"{path.stem} SAVED")
        write(table, path)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(i01, "deliver_law", draw)
        patch.setattr(run, "score_arms", blind)
        patch.setattr(run, "save_fair_csv", save)
        argv = ["--out-root", str(root), "--seed", str(SEED), "--n-cal", "20", "--n-hold", "4", "--n-alt", "4"]
        assert run.main(argv) == 0
    design = json.loads((root / "DESIGN.json").read_text(encoding="utf-8"))
    return events, design, {path.stem: pd.read_csv(path, float_precision="round_trip") for path in root.glob("*.csv")}


def test_roles_are_separate_and_deliveries_are_those_of_i01(inputs):
    """Role roots are new and distinct, no row is shared between roles and the raw paths equal deliver_law."""
    seeds = (run.SEED, i01.SEED, i01.DIAGONAL_SEED, i01.SELECTED_SEED)
    roots = [root_seed(seed, run.K20, role, "NOISE") for seed in seeds for role in ROLES]
    assert len(set(roots)) == len(roots)
    worlds, _, cells = inputs
    rows = {}
    for role in ("CAL", "HOLD", "ALT"):
        for (background, stratum), _, raw, law in run.deliveries(inputs, role, 2):
            expected, truth = i01.deliver_law(worlds[background], cells[stratum], role, range(2))
            np.testing.assert_array_equal(raw, expected)
            np.testing.assert_array_equal(law.shift, truth.shift)
            assert background == run.GARCH_T7 and law.shift.any() == (role == "ALT")
            rows[role] = raw[:2, :run.ONSET - 1]
    for one, two in combinations(rows.values(), 2):
        assert not np.isclose(one, two).all(axis=-1).any()


def test_each_episode_ends_after_its_last_shifted_day_on_one_causal_prefix(inputs):
    """Rows and scores equal the persistent path through days 157, 189 and 250, then only the shift is gone."""
    assert dict(run.LAST_SHIFT_DAY) == LAST
    for _, operators, raw, law in run.deliveries(inputs, "ALT", 2):
        kept, persistent = raw.copy(), run.score(operators, raw, "ALT")
        for duration, last in LAST.items():
            rows = run.episode(raw, law.shift, duration)
            np.testing.assert_array_equal(rows[:, :last], raw[:, :last])
            np.testing.assert_array_equal(rows[:, last:], (raw - law.shift)[:, last:])
            plus, minus = np.split(rows, 2)
            np.testing.assert_allclose(plus[:, last:], minus[:, last:], rtol=0.0, atol=1e-10)
            assert (np.abs(plus - minus)[:, last - 1].max(axis=1) > 1e-3).all()
            for arm, path in run.score(operators, rows, "ALT").items():
                np.testing.assert_allclose(path[:, :last], persistent[arm][:, :last], rtol=0.0, atol=1e-10)
                assert np.abs(path[:, last:] - persistent[arm][:, last:]).max() > 1e-6
        np.testing.assert_array_equal(raw, kept)


def test_a_large_episode_alarms_before_its_offset_and_hits_are_strict(inputs):
    """Four FIT SD on days 126..157 exceed the shift-free maximum in every arm; equality is never a hit."""
    for _, operators, raw, _ in run.deliveries(inputs, "HOLD", 2):
        shift = np.zeros_like(raw)
        shift[:, run.ONSET - 1:] = 4.0 * operators.fit.scale
        quiet = run.score(operators, raw, "HOLD")
        for arm, path in run.score(operators, run.episode(raw + shift, shift, 32), "HOLD").items():
            cutoff = quiet[arm][:, :LAST[32]].max() + 1e-9
            assert run.within_episode(run.first_hits(path, [dict(cutoff=cutoff)]), 32).all()
    path = np.zeros((3, run.LENGTH))
    path[0, 125:127], path[1, 156] = (1.0, 1.5), 2.0
    days = run.first_hits(path, [dict(cutoff=1.0), dict(cutoff=math.inf)])
    np.testing.assert_array_equal(days, [[127, 157, -1], [-1, -1, -1]])


def test_every_offset_boundary_has_its_class():
    """Prealarms are misses at loss 125, and each useful hit is before or after the offset but never both."""
    cells = list(product([run.GARCH_T7], run.STRATA, run.ARMS))
    cuts = run.frozen_cuts({cell: np.arange(20.0) for cell in cells})
    hold = {cell: np.array([[126, 158, -1, 300]] * 3) for cell in cells}
    days = np.array([[[65, 125, 126, 157, 158], [189, 190, 250, 251, -1]]] * 3)
    risk = run.risk_rows(cuts, hold)
    windows = {(row["risk"], *(row[f"window_{duration}_rate"] for duration in LAST)) for row in risk}
    assert windows == {(0.75, 0.25, 0.5, 0.5)}
    hits = {(*cell, duration): days for cell, duration in product(cells, LAST)}
    table = pd.DataFrame(run.outcome_rows(cuts, hits, risk))
    counts = table[["count_early", "count_useful", "count_late", "count_absent"]]
    assert set(map(tuple, counts.to_numpy().tolist())) == {(2, 6, 1, 1)}
    np.testing.assert_allclose(table["capped_loss_estimate"], 82.0)
    np.testing.assert_allclose(table["useful_recall_estimate"], 0.6)
    for duration, before in {32: 2, 64: 4, 125: 6}.items():
        rows = table[table["duration"] == duration]
        assert set(rows["count_useful_by_offset"]) == {before}
        assert set(rows["count_useful_after_offset"]) == {6 - before}
        np.testing.assert_allclose(rows["detected_by_offset_estimate"], before / 10)


def test_the_tiny_run_freezes_cutoffs_and_draws_each_alt_base_once(study):
    """Tables precede the next role, all durations read one CAL cutoff and one draw, and early hits never differ."""
    events, design, tables = study
    assert list(dict.fromkeys(events)) == [
        "CAL", "CALIBRATION SAVED", "HOLD", "HOLD SAVED", "ALT", "OUTCOMES SAVED", "PAIRED SAVED"]
    assert [events.count(role) for role in ("CAL", "HOLD", "ALT")] == [4, 2, 2]
    expected = dict(CALIBRATION=9, HOLD=18, OUTCOMES=54, PAIRED=126)
    assert {name: len(table) for name, table in tables.items()} == expected
    cal, outcomes = tables["CALIBRATION"], tables["OUTCOMES"]
    np.testing.assert_array_equal(cal["cutoff"], cal[["cutoff_clean", "cutoff_quarter_x2"]].max(axis=1))
    shared = outcomes.merge(cal, on=["arm", "nominal_alpha"], suffixes=("", "_cal"))
    assert len(shared) == 54 and (shared["cutoff"] == shared["cutoff_cal"]).all()
    split = outcomes["count_useful_by_offset"] + outcomes["count_useful_after_offset"]
    assert (split == outcomes["count_useful"]).all()
    assert (outcomes.groupby(["stratum", "arm", "nominal_alpha"])["count_early"].nunique() == 1).all()
    full = outcomes[outcomes["duration"] == 125]
    assert (full["count_useful_after_offset"] == 0).all()
    np.testing.assert_array_equal(full["detected_by_offset_estimate"], full["useful_recall_estimate"])
    assert design["seed"] == SEED and design["durations"]["last_shift_day"] == {str(d): day for d, day in LAST.items()}


def test_contrasts_pair_the_saved_outcomes(study):
    """Each contrast is a difference of saved base means beside both HOLD risks, with its deadline labelled."""
    saved = {tuple(row[name] for name in POINT): row for row in study[2]["OUTCOMES"].to_dict("records")}
    paired = study[2]["PAIRED"]
    for row in paired.to_dict("records"):
        own = saved[tuple(row[name] for name in POINT)]
        other = saved[row["stratum"], row["reference_arm"], row["reference_duration"], row["nominal_alpha"]]
        column = f"{row['outcome'].lower()}_estimate"
        assert row["estimate"] == pytest.approx(own[column] - other[column], abs=1e-9) and row["n_base"] == 4
        assert (row["arm_hold_risk"], row["reference_hold_risk"]) == (own["hold_risk"], other["hold_risk"])
        assert row["last_day"] == (LAST[row["duration"]] if row["outcome"] == run.BY_OFFSET else 250)
    assert set(paired.loc[paired["outcome"] == run.BY_OFFSET, "contrast"]) == {"FULL_MINUS_DIAGONAL"}


def test_invalid_requests_are_refused(tmp_path):
    """Too few bases or a negative seed make no directory, and a used directory is never written."""
    for extra in (["--n-alt", "1"], ["--seed", "-1"]):
        with pytest.raises(SystemExit):
            run.main(["--out-root", str(tmp_path / "refused"), *extra])
    assert not (tmp_path / "refused").exists()
    (tmp_path / "old.csv").write_text("kept", encoding="utf-8")
    with pytest.raises(SystemExit):
        run.main(["--out-root", str(tmp_path)])
    assert [path.name for path in tmp_path.iterdir()] == ["old.csv"]
