"""Q1 endpoints: loss identity, kept early hits, paired transient shifts and cutoffs fixed before HOLD and ALT."""
import json

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_endpoints as run
from experiments import ia_day_finalists as finalists
from experiments.ia_day_design import K20

SEED, SIZES = 11, dict(n_norm=19, n_cal=39, n_hold=4, n_alt=3)
POINT = ["background", "target", "stratum", "duration", "arm", "nominal_alpha"]
CLASSES = ("early", "useful", "late", "absent")


@pytest.fixture(scope="module")
def panel():
    """(ordered draw and save events, {table: frame}) of one small complete run."""
    events, tables, latent_paths = [], {}, finalists.latent_paths

    def draw(world, role, bases):
        events.append(("DRAW", role))
        return latent_paths(world, role, bases)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(finalists, "latent_paths", draw)
        assert run.run_study(SEED, K20, save, SIZES, limit=1e9) == "COMPLETE"
    return events, tables


@pytest.fixture(scope="module")
def shifted():
    """{background: (setup, Observed, Truth)} of two ALT bases with the persistent shift."""
    setups = finalists.make_setups(SEED, finalists.EVALUATION, K20)
    return {name: (setup, *next(finalists.batches(setup, "ALT", 2))[1:]) for name, setup in setups.items()}


def test_capped_loss_is_rebuilt_from_the_hit_classes(panel):
    """Class losses sum to the capped loss, which also equals recall x delay plus 125 for every other path."""
    days = np.array([[65, 125, 126, 157], [250, 251, 375, -1]])
    row = run.decompose(days)
    assert [row[f"count_{name}"] for name in CLASSES] == [2, 3, 2, 1]
    assert row["mean_delay_given_useful"] == pytest.approx(158 / 3)
    assert sum(row[f"loss_{name}"] for name in CLASSES) == 97.875 == run.outcomes(days, 125)["CAPPED_LOSS"].mean()
    table = panel[1]["OUTCOMES"]
    recall, loss = table["useful_recall_estimate"], table["capped_loss_estimate"]
    delay = table["mean_delay_given_useful"].fillna(0.0)
    np.testing.assert_allclose(table[[f"loss_{name}" for name in CLASSES]].sum(axis=1), loss)
    np.testing.assert_allclose(recall * delay + run.LOSS_CAP * (1.0 - recall), loss)


def test_early_hits_stay_in_every_denominator(panel):
    """An early alarm costs 125, is no detection, lowers survival and leaves the risk set but never n_paths."""
    days = np.array([[70, 130, -1, 300]] * 2)
    first, _, onset, *_, last = run.survival_rows(days)
    assert [row["at_risk"] for row in (first, onset, last)] == [8, 6, 2]
    assert all(row["n_paths"] == 8 for row in (first, onset, last)) and onset["hazard"] == pytest.approx(2 / 6)
    assert (first["survival_estimate"], last["survival_estimate"]) == (0.75, 0.25)
    values = run.outcomes(days, 32)
    assert [values[name][0] for name in ("CAPPED_LOSS", "USEFUL_RECALL", run.BY_OFFSET)] == [125.0, 0.0, 0.0]
    assert [day for start, end in run.BINS for day in range(start, end + 1)] == list(range(65, 376))
    assert {run.ONSET - 1 + duration for duration in run.DURATIONS} <= set(run.BIN_ENDS)
    bins, table = panel[1]["SURVIVAL"], panel[1]["OUTCOMES"].set_index(POINT)
    entry, hits = bins[bins["first_day"] == 65], bins.groupby(POINT)["first_hits"].sum().reindex(table.index)
    assert (entry["at_risk"] == entry["n_paths"]).all()
    assert (hits + table["count_absent"] == table["n_paths"]).all()


def test_shift_ends_after_its_duration_on_shared_draws(shifted):
    """Rows are the persistent rows through the last shifted day and the shared noise after it, for both signs."""
    for _, observed, truth in shifted.values():
        full = observed.rows.copy()
        noise = np.tile((full[:2] + full[2:]) / 2.0, (2, 1, 1))
        for duration in run.DURATIONS:
            rows, end = run.transient(observed, truth.delta, duration).rows, run.ONSET - 1 + duration
            np.testing.assert_array_equal(rows[:, :end], full[:, :end])
            assert (np.abs(rows - noise)[:, end - 1].max(axis=1) > 1e-3).all()
            np.testing.assert_allclose(rows[:, end:], noise[:, end:], atol=1e-10)
        np.testing.assert_array_equal(observed.rows, full)


def test_duration_125_keeps_the_historical_endpoint(shifted):
    """Ending the shift after day 250 cannot change the loss or recall of the persistent target."""
    for setup, observed, truth in shifted.values():
        ended = run.transient(observed, truth.delta, 125)
        before, after = (finalists.score(setup, item, run.ARMS, "ALT") for item in (observed, ended))
        for arm, path in before.items():
            cuts = {arm: [{"cutoff": float(level)} for level in np.quantile(path[:, 64:250], (0.5, 0.9, 0.99))]}
            persistent, transient = (run.readings(cuts, arm, item)[0].reshape(3, 2, 2) for item in (path, after[arm]))
            assert ((persistent > 0) & (persistent <= 250)).any()
            for own, other in zip(persistent, transient):
                values, reference = run.outcomes(other, 125), run.outcomes(own, 125)
                for outcome in values:
                    np.testing.assert_array_equal(values[outcome], reference[outcome])
                np.testing.assert_array_equal(values[run.BY_OFFSET], values["USEFUL_RECALL"])


def test_cutoffs_precede_hold_and_alt_and_are_shared_by_every_duration(panel):
    """Each role is drawn after the table it must not change, and every duration reads the same CAL cutoff."""
    events, tables = panel
    for table, role in (("NORM", "CAL"), ("CALIBRATION", "HOLD"), ("HOLD_PAIRED", "ALT")):
        assert events.index(("SAVE", table)) < events.index(("DRAW", role))
    expected = dict(NORM=4, CALIBRATION=18, HOLD=36, HOLD_SURVIVAL=360, HOLD_PAIRED=24, OUTCOMES=108, SURVIVAL=1080,
                    PAIRED=1800)
    assert {name: len(tables[name]) for name in expected} == expected
    cal, hold, outcomes = (tables[name] for name in ("CALIBRATION", "HOLD", "OUTCOMES"))
    shared = outcomes.merge(cal, on=["background", "arm", "nominal_alpha"], suffixes=("", "_cal"))
    assert len(shared) == 108 and (shared["cutoff"] == shared["cutoff_cal"]).all()
    held = outcomes.merge(hold, on=["background", "stratum", "arm", "nominal_alpha"], suffixes=("", "_null"))
    assert len(held) == 108 and (held["hold_risk"] == held["risk"]).all()


def test_contrasts_pair_bases_and_match_the_saved_means(panel):
    """A constant per-base gain has a zero-width interval, and contrasts are differences of the saved estimates."""
    cell, days = run.CELLS[0], np.tile([130, 180, 240], (4, 3, 2, 1))
    values = {(cell, duration, arm): days - 2 * (arm != run.REFERENCE)
              for duration in run.DURATIONS for arm in run.ARMS}
    cuts = {arm: [{"attainable": True}] * 3 for arm in run.ARMS}
    risk = [dict(arm=arm, nominal_alpha=alpha, stratum=cell[2], risk=0.0) for arm in run.ARMS for alpha in run.ALPHAS]
    losses = [(row["estimate"], row["lower"], row["upper"]) for row in run.paired_rows(cuts, values, risk)
              if row["outcome"] == "CAPPED_LOSS" and row["contrast"] == run.ARM_CONTRAST]
    assert len(losses) == 18 and set(losses) == {(-2.0, -2.0, -2.0)}
    saved, tables = {}, panel[1]
    for row in tables["OUTCOMES"].to_dict("records"):
        for outcome in ("CAPPED_LOSS", "USEFUL_RECALL", run.BY_OFFSET):
            saved[(*(row[name] for name in POINT), outcome)] = row[f"{outcome.lower()}_estimate"]
    for row in tables["SURVIVAL"].to_dict("records"):
        saved[(*(row[name] for name in POINT), f"NO_ALARM_BY_DAY_{row['last_day']}")] = row["survival_estimate"]
    for row in tables["PAIRED"].to_dict("records"):
        own = [row[name] for name in POINT]
        other = (*own[:3], row["reference_duration"], row["reference_arm"], own[5], row["outcome"])
        assert row["estimate"] == pytest.approx(saved[(*own, row["outcome"])] - saved[other], abs=1e-9)
    durations = tables["PAIRED"]["contrast"] == run.DURATION_CONTRAST
    assert run.BY_OFFSET not in set(tables["PAIRED"].loc[durations, "outcome"])


def test_no_column_renames_the_capped_loss_as_a_delay(panel):
    """The only delay is conditional on USEFUL hits, undefined without one, and nothing is called Lorden or censored."""
    names = {column.lower() for table in panel[1].values() for column in table.columns}
    assert not [name for name in names if "lorden" in name or "censor" in name or "add" in name.split("_")]
    assert {name for name in names if "delay" in name} == {"delay_class", "mean_delay_given_useful"}
    missed = run.decompose(np.full((2, 3), -1))
    assert np.isnan(missed["mean_delay_given_useful"]) and missed["loss_absent"] == run.LOSS_CAP
    assert "NOT A LORDEN DELAY" in run.design_record(SEED, K20, SIZES, 1.0)["endpoints"]["not_lorden"]


def test_main_stops_over_budget_and_refuses_the_q0_seed(tmp_path):
    """A projection over the limit writes PROFILE only, and neither an old output nor the Q0 seed is accepted."""
    counts = [item for name, n in SIZES.items() for item in (f"--{name.replace('_', '-')}", str(n))]
    argv = ["--output", str(tmp_path / "over"), "--max-seconds", "1e-9", "--dimension", str(K20), "--seed", str(SEED),
            *counts]
    assert run.main(argv) == 1
    assert {path.stem for path in (tmp_path / "over").glob("*.csv")} == {"PROFILE"}
    assert json.loads((tmp_path / "over" / "DESIGN.json").read_text())["stage"] == "IA_DAY_Q1_ENDPOINTS"
    for bad in (argv, ["--output", str(tmp_path / "q0"), "--seed", str(finalists.SEED)]):
        with pytest.raises(SystemExit):
            run.main(bad)
    assert not (tmp_path / "q0").exists()
