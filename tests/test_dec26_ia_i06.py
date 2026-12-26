"""I06 tolerance ranks: Beta and binomial tails, minimal ranks, strict composite cutoffs and frozen data roles."""
import json

import numpy as np
import pandas as pd
import pytest
from scipy.stats import binom

from experiments import dec26_ia_i06 as run
from experiments import ia_day_design as design
from experiments.pca_info_direction_run import LOSS_CAP
from jepadrift.stats.intervals import wilson

SEED, SIZES = 7, dict(n_prefix=20, n_cal=60, n_hold=6, n_alt=3)
REFERENCE = {
    (512, 0.01): (508, 511, 512), (512, 0.025): (501, 506, 507), (512, 0.05): (488, 495, 497),
    (1024, 0.01): (1015, 1020, 1020), (1024, 0.025): (1000, 1007, 1009), (1024, 0.05): (974, 985, 987)}


@pytest.fixture(scope="module")
def study():
    """(ordered draw and save events, {table: frame}) of one small run."""
    events, tables = [], {}

    def realize(source, cell, role, bases):
        events.append(("DRAW", role, tuple(bases)))
        return design.realize(source, cell, role, bases)

    def save(name, rows):
        events.append(("SAVE", name, ()))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "realize", realize)
        run.run_pilot(SEED, run.strata_cells(run.K20), save, SIZES)
    return events, tables


@pytest.mark.parametrize("n, alpha", list(REFERENCE))
def test_two_strata_ranks_match_the_independent_reference(n, alpha):
    """Standard, delta 0.10 and delta 0.05 ranks for two strata."""
    ranks = (run.strict_cutoff(np.arange(n), alpha)[1], *(run.tolerance_rank(n, alpha, d, 2) for d in (0.10, 0.05)))
    assert ranks == REFERENCE[n, alpha]


@pytest.mark.parametrize("strata", (1, 2))
@pytest.mark.parametrize("n, alpha, delta", ((100, 0.05, 0.10), (512, 0.01, 0.05), (1024, 0.025, 0.10)))
def test_rank_is_minimal_and_both_tail_forms_agree(n, alpha, delta, strata):
    """The Beta and binomial tails agree and decrease in k; rank k meets delta / J and rank k - 1 does not."""
    ranks = np.arange(1, n + 1)
    tails = run.order_tail(n, alpha, ranks)
    np.testing.assert_allclose(tails, binom.sf(ranks - 1, n, 1.0 - alpha), rtol=1e-8, atol=1e-13)
    assert (np.diff(tails) <= 1e-13).all()
    k = run.tolerance_rank(n, alpha, delta, strata)
    assert 1 < k <= n and tails[k - 1] <= delta / strata < tails[k - 2]


def test_more_strata_need_a_higher_rank():
    """Two strata at delta equal one stratum at delta / 2 and are stricter than one stratum at delta."""
    for n, alpha in REFERENCE:
        one, two = (run.tolerance_rank(n, alpha, 0.10, strata) for strata in (1, 2))
        assert one <= two == run.tolerance_rank(n, alpha, 0.05, 1)
    assert run.tolerance_rank(1024, 0.05, 0.10, 1) < run.tolerance_rank(1024, 0.05, 0.10, 2)


def test_tail_bounds_the_risk_of_strict_alarms_and_ties_are_conservative():
    """Simulated risks exceed alpha at the stated rate, and rounding scores up to a grid never raises the risk."""
    k = run.tolerance_rank(100, 0.05, 0.10, 2)
    scores = np.random.default_rng(SEED).random((4000, 100))
    risk = 1.0 - np.sort(scores, axis=1)[:, k - 1]
    tied = 1.0 - np.sort(np.ceil(10.0 * scores), axis=1)[:, k - 1] / 10.0
    assert k == 99 and (risk > 0.05).mean() == pytest.approx(run.order_tail(100, 0.05, k), abs=0.015)
    assert (tied <= risk + 1e-12).all()


def test_composite_cutoffs_are_strict_and_deterministic():
    """Each stratum uses its own k-th maximum, the largest cutoff binds, and equality is never an alarm."""
    values = np.random.default_rng(SEED).permutation(np.arange(1.0, 101.0))
    record = run.fit_cutoff({"A": values - 0.5, "B": values}, 0.05, 0.10)
    assert (record["rank_k"], record["cutoff_a"], record["cutoff_b"]) == (99, 98.5, 99.0)
    assert (record["cutoff"], record["binding_stratum"]) == (99.0, "B")
    assert run.quiet_risk(values, record["cutoff"]) == (1, 100)
    standard = run.fit_cutoff({"A": values - 0.5, "B": values}, 0.05)
    assert (standard["rank_k"], standard["cutoff"]) == (96, 96.0)
    tied = np.r_[np.ones(95), np.full(5, 2.0)]
    for names in (("A", "B"), ("B", "A")):
        record = run.fit_cutoff(dict.fromkeys(names, tied), 0.05, 0.10)
        assert (record["cutoff"], record["binding_stratum"]) == (2.0, names[0])
        assert run.quiet_risk(tied, record["cutoff"])[0] == 0


def test_an_infeasible_rank_is_flagged_and_never_alarms():
    """At n = 256 and alpha 0.01 even the maximum fails for two strata: infinite cutoff, rank n + 1 and no hit."""
    assert run.order_tail(256, 0.01, 256) == pytest.approx(0.076315, abs=1e-5)
    for delta in (0.10, 0.05):
        record = run.fit_cutoff(dict.fromkeys(("A", "B"), np.arange(256.0)), 0.01, delta)
        assert (record["rank_k"], record["attainable"], record["cutoff"]) == (257, False, np.inf)
        assert (run.first_hits(np.full((2, design.LENGTH), 1e9), [record]) == -1).all()
    edge = pd.DataFrame(run.rank_rows(SIZES)).query("n_cal == 256")
    assert edge["attainable"].tolist() == [True, False, False] and edge["rank_k"].tolist() == [255, 257, 257]
    assert edge["stratum_tail"].isna().tolist() == [False, True, True]


def test_invalid_inputs_are_refused():
    """Sizes, levels, strata and maxima are validated."""
    for args in ((0, 0.05, 0.1, 2), (True, 0.05, 0.1, 2), (10.0, 0.05, 0.1, 2), (10, 0.0, 0.1, 2), (10, 0.05, 1.0, 2),
                 (10, np.nan, 0.1, 2), (10, 0.05, 0.1, 0)):
        with pytest.raises(ValueError):
            run.tolerance_rank(*args)
    good = np.arange(10.0)
    for maxima in ({}, {"": good}, {"A": good[:0]}, {"A": good[None]}, {"A": np.r_[good, np.nan]},
                   {"A": np.r_[good, np.inf]}, {"A": good, "B": good[1:]}):
        for delta in (None, 0.10):
            with pytest.raises(ValueError):
                run.fit_cutoff(maxima, 0.05, delta)


def test_cutoffs_are_frozen_before_hold_and_alt(study):
    """Only CAL is drawn before CALIBRATION is saved, and every FIT and stratum sees the same bases of each role."""
    events, tables = study
    frozen = events.index(("SAVE", "CALIBRATION", ()))
    assert {role for kind, role, _ in events[:frozen] if kind == "DRAW"} == {"CAL"}
    assert {role for kind, role, _ in events[frozen:] if kind == "DRAW"} == {"HOLD", "ALT"}
    for role, n in dict(CAL=120, HOLD=6, ALT=3).items():
        drawn = [base for kind, name, bases in events if (kind, name) == ("DRAW", role) for base in bases]
        assert set(drawn) == set(range(n)) and len(drawn) == 4 * n
    assert {name: len(table) for name, table in tables.items()} == dict(
        RANKS=21, CALIBRATION=72, HOLD=144, OUTCOMES=144, PAIRED=192)


def test_panels_are_disjoint_blocks_with_nested_prefixes(study):
    """FIT 1 and panel 1 read CAL bases 60..119, and the small panel is its first 20 bases."""
    cal = study[1]["CALIBRATION"].set_index(list(run.CELL))
    source = run.fit_sources(SEED, 2)[1]
    operators = run.fit_operators(source.fit)
    for stratum, cell in run.strata_cells(run.K20).items():
        observed, _ = design.realize(source, cell, "CAL", range(60, 120))
        maxima = run.path_maxima(operators.path(run.ARM, observed.rows, observed.fit))
        for n, reading in ((20, "STANDARD"), (60, "TOLERANCE_D0.10")):
            row = cal.loc[(1, 1, n, 0.05, reading)]
            assert row["rank_k"] == n
            assert row[f"cutoff_{stratum.lower()}"] == pytest.approx(maxima[:n].max(), rel=1e-8)


def test_tolerance_cutoffs_never_fall_below_the_standard_one(study):
    """Cutoffs rise and HOLD events fall from the standard reading to delta 0.10 and then delta 0.05."""
    tables, readings = study[1], list(run.READINGS)
    keys = [name for name in run.CELL if name != "reading"]
    cutoffs = tables["CALIBRATION"].pivot(index=keys, columns="reading", values="cutoff")[readings].to_numpy()
    events = tables["HOLD"].pivot(index=[*keys, "stratum"], columns="reading", values="events")[readings].to_numpy()
    for left, right in ((0, 1), (1, 2)):
        assert (cutoffs[:, left] <= cutoffs[:, right]).all() and (events[:, left] >= events[:, right]).all()
    for row in tables["HOLD"].to_dict("records"):
        assert (row["wilson_lower"], row["wilson_upper"]) == wilson(row["events"], row["n_hold"])


def test_infinite_cutoffs_keep_zero_events_and_the_loss_cap(study):
    """An unattainable rank stays in every table with no HOLD event, no recall and the full capped loss."""
    tables = study[1]
    hold, outcomes = (tables[name][~tables[name]["attainable"]] for name in ("HOLD", "OUTCOMES"))
    assert len(hold) and np.isinf(hold["cutoff"]).all() and (hold["events"] == 0).all()
    assert (outcomes["useful_recall_estimate"] == 0.0).all()
    assert (outcomes["capped_loss_estimate"] == LOSS_CAP).all()
    assert (outcomes["count_absent"] == outcomes["n_paths"]).all()


def test_paired_rows_subtract_the_standard_reading_of_the_same_cell(study):
    """Each difference is over ALT bases, not signed paths, and equals the gap between the two outcome rows."""
    tables = study[1]
    outcomes = tables["OUTCOMES"].set_index([*run.CELL, "stratum"])
    for row in tables["PAIRED"].to_dict("records"):
        cell, column = [row[name] for name in run.CELL[:-1]], f"{row['outcome'].lower()}_estimate"
        own, reference = (outcomes.loc[(*cell, reading, row["stratum"]), column]
                          for reading in (row["reading"], run.STANDARD))
        assert row["n_base"] == SIZES["n_alt"] and row["estimate"] == pytest.approx(own - reference)
    assert set(tables["PAIRED"]["reference"]) == {run.STANDARD}


def test_main_writes_the_plan_and_compact_tables(tmp_path):
    """A tiny run writes only the declared files to a new directory, and invalid sizes are refused."""
    output = tmp_path / "i06"
    argv = ["--n-prefix", "2", "--n-cal", "4", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(["--output", str(output), *argv]) == 0
    tables = {"RANKS.csv", "CALIBRATION.csv", "HOLD.csv", "OUTCOMES.csv", "PAIRED.csv"}
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", *tables}
    meta = json.loads((output / "DESIGN.json").read_text())
    assert meta["seed"] == run.SEED == 2026122606 and meta["detector"]["arm"] == "DYNAMIC_G0"
    assert "NO BETA LAW" in meta["guarantees"]["stratum_tail"] and "NOT THE CAL-TAIL" in meta["guarantees"]["hold"]
    for bad in ([str(output), *argv], [str(tmp_path / "other"), "--n-prefix", "1024"]):
        with pytest.raises(SystemExit):
            run.main(["--output", *bad])


@pytest.fixture(scope="module")
def replication():
    """{table: frame} of one small I07 run with two FIT draws and three CAL panels."""
    tables = {}

    def save(name, rows):
        tables[name] = pd.DataFrame(rows)

    run.run_pilot(SEED, run.strata_cells(run.K20), save, SIZES, n_fit=2, n_panel=3, conditional=True)
    return tables


def test_each_mode_keeps_its_own_defaults(tmp_path, monkeypatch):
    """I06 defaults hold without the flag, and the flag alone selects the I07 seed, draws, panels and sizes."""
    calls, designs = [], []
    monkeypatch.setattr(run, "run_pilot", lambda seed, cells, save, *plan: calls.append((seed, *plan)))
    for name, flags in (("i06", []), ("i07", ["--conditional-replication"])):
        assert run.main(["--output", str(tmp_path / name), *flags]) == 0
        designs.append(json.loads((tmp_path / name / "DESIGN.json").read_text()))
    small = dict(n_prefix=512, n_cal=1024, n_hold=1024, n_alt=128)
    large = dict(small, n_hold=4096, n_alt=256)
    assert calls == [(2026122606, small, 2, 2, False), (2026122607, large, 4, 6, True)]
    first, second = designs
    assert (first["stage"], first["size_profile"], "mode_defaults" in first) == (
        "DEC26_IA_I06_TOLERANCE_RANK", "PILOT", False)
    assert (second["seed"], second["fit"]["draws"], second["sampling"]["panels"]) == (2026122607, 4, 6)
    assert second["mode_defaults"] == {
        run.PILOT: dict(small, seed=2026122606, n_fit=2, n_panel=2),
        run.REPLICATION: dict(large, seed=2026122607, n_fit=4, n_panel=6)}


def test_a_small_replication_repeats_byte_for_byte(tmp_path):
    """Two tiny I07 runs write identical files, with CONDITIONAL over six panels in each of four FIT draws."""
    argv = ["--conditional-replication", "--n-prefix", "2", "--n-cal", "4", "--n-hold", "2", "--n-alt", "2"]
    runs = []
    for name in ("first", "second"):
        assert run.main(["--output", str(tmp_path / name), *argv]) == 0
        runs.append({path.name: path.read_bytes() for path in (tmp_path / name).iterdir()})
    assert runs[0] == runs[1]
    tables = ("RANKS", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED", "CONDITIONAL")
    assert set(runs[0]) == {"DESIGN.json", *(f"{name}.csv" for name in tables)}
    table = pd.read_csv(tmp_path / "first" / "CONDITIONAL.csv")
    assert len(table) == 144 and set(table["fit_draw"]) == set(range(4)) and set(table["n_panel"]) == {6}


def test_replication_panels_are_distinct_blocks():
    """Increasing maxima identify the block and prefix behind every cutoff of three panels and two FIT draws."""
    cal = {(draw, stratum): 1000.0 * draw + np.arange(180.0) for draw in range(2) for stratum in run.NULL_CELLS}
    rows = pd.DataFrame(run.calibration_rows(cal, SIZES, n_fit=2, n_panel=3))
    rows = rows[(rows["reading"] == run.STANDARD) & (rows["nominal_alpha"] == 0.05)]
    assert rows["cutoff"].tolist() == [
        1000.0 * draw + 60 * panel + last for draw in range(2) for panel in range(3) for last in (19, 57)]


def test_conditional_rows_group_the_panels_of_one_fit(replication):
    """Risks that encode their FIT draw and panel are summarized within FIT, next to the mean ALT outcomes."""
    hold, outcomes, paired = (replication[name].to_dict("records") for name in ("HOLD", "OUTCOMES", "PAIRED"))
    for row in hold:
        row["risk"] = row["fit_draw"] + 0.1 * row["cal_panel"]
    table = pd.DataFrame(run.conditional_rows(hold, outcomes, paired))
    assert len(table) == 72 and not table.duplicated(list(run.GROUP)).any() and set(table["n_panel"]) == {3}
    for name, shift in dict(risk_min=0.0, risk_mean=0.1, risk_max=0.2).items():
        np.testing.assert_allclose(table[name], table["fit_draw"] + shift, atol=1e-12)
    np.testing.assert_allclose(table["risk_sd"], 0.1)
    means = replication["OUTCOMES"].groupby(list(run.GROUP))[["useful_recall_estimate", "capped_loss_estimate"]].mean()
    found = table.set_index(list(run.GROUP)).loc[means.index, ["useful_recall_mean", "capped_loss_mean"]]
    np.testing.assert_allclose(found, means, atol=1e-12)


def test_interval_categories_partition_the_panels(replication):
    """A lower bound at alpha straddles, an upper bound at alpha is at or below, and the counts add to n_panel."""
    hold, outcomes, paired = (replication[name].to_dict("records") for name in ("HOLD", "OUTCOMES", "PAIRED"))
    for row in hold:
        low, risk, high = ((1, 1.5, 2), (0, 1, 1), (2, 2.5, 3))[row["cal_panel"]]
        alpha = row["nominal_alpha"]
        row.update(wilson_lower=low * alpha, risk=risk * alpha, wilson_upper=high * alpha)
    counts = ["n_interval_above_alpha", "n_interval_at_or_below_alpha", "n_interval_straddling_alpha"]
    table = pd.DataFrame(run.conditional_rows(hold, outcomes, paired))
    assert (table[counts] == 1).all(axis=None) and (table["n_risk_above_alpha"] == 2).all()
    table = replication["CONDITIONAL"]
    assert (table[counts].sum(axis=1) == table["n_panel"]).all()


def test_unattainable_readings_stay_in_the_conditional_table(replication):
    """A rank above n keeps its row and panels, and its zero risk is labelled as no evidence of control."""
    table = replication["CONDITIONAL"]
    assert table["attainable"].tolist() == (table["rank_k"] <= table["n_cal"]).tolist()
    lost = table[~table["attainable"]]
    assert len(lost) and set(lost["n_panel"]) == {3} and (lost["risk_max"] == 0.0).all()
    assert set(lost["risk_reading"]) == {"INFINITE_CUTOFF_NOT_EVIDENCE_OF_CONTROL"}


def test_conditional_differences_use_the_standard_reading_of_the_same_group(replication):
    """Differences match PAIRED and the gap to the standard row; the standard reading itself has none."""
    table = replication["CONDITIONAL"].set_index(list(run.GROUP))
    gaps = replication["PAIRED"].groupby([*run.GROUP, "outcome"])["estimate"].agg(["mean", "min", "max"])
    for key, row in table.iterrows():
        reference = table.loc[(*key[:3], run.STANDARD, key[4])]
        assert (row["reference"], row["reference_risk_mean"]) == (run.STANDARD, reference["risk_mean"])
        for name in ("useful_recall", "capped_loss"):
            found = [row[f"{name}_difference_{stat}"] for stat in ("mean", "min", "max")]
            if key[3] == run.STANDARD:
                assert np.isnan(found).all() and row["comparison"] == "NONE"
                continue
            assert found == pytest.approx(gaps.loc[(*key, name.upper())].tolist())
            assert found[0] == pytest.approx(row[f"{name}_mean"] - reference[f"{name}_mean"])
