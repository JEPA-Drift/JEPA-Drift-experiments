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
