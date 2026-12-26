"""Contract check: rows keep their own HOLD row, flags stay within groups and figures draw stored points only."""
import math
from itertools import product

import pandas as pd
import pytest

from experiments import dec26_ia_i24 as i24
from jepadrift.pipelines import save_fair_csv

N_HOLD, N_BASE, LEVELS, STRATA = 200, 10, (0.025, 0.05), ("CLEAN", "QUARTER_X2")
GRID, WINDOWS = ("background", "stratum", "arm", "nominal_alpha"), {32: 1, 64: 2, 125: 3}
BANKS, PARTS = ("MARKET_BANK", "JOINT_BANK_A", "JOINT_BANK_B"), ("events", "n", "estimate", "lower", "upper")


def spread(stem, value, **counts):
    """Estimate and interval columns of one stem after any given counts."""
    return {**{f"{stem}_{name}": count for name, count in counts.items()}, f"{stem}_estimate": value,
            f"{stem}_lower": value - .01, f"{stem}_upper": value + .01}


META = dict(
    covariance_state="STATE", access="ACCESS", source_access="KNOWN", stratum_access="BLIND", alpha_role="ROLE",
    cohort="COHORT", planned_bases=1, actual_bases=1, channel="CHANNEL", components="A+B", source="SOURCE",
    role="PILOT", target="NO_SHIFT", declared_j=.2, j_meaning="J", j_covariance="CLEAN", clean_daily_j=.2,
    hold_useful_window_share=.1, correction="NONE", multiplier=1.0, guarantee="BOUND", failed_assumptions="NONE",
    bound_given_covered_fit=.04, bound_unconditional=.05, evidence_class="CLASS", n_base=N_HOLD, n_paths=N_HOLD,
    fit_vectors_per_base=50, reference_vectors_per_path=0, reference_vectors_distinct=0, reference_vector_path_reads=0,
    ball_covered_n_base=9, projection_covered_n_base=9)
for stem, fit in product(("{}_coverage", "observed_risk_given_{}_covered", "capped_loss_given_{}_covered",
                          "useful_recall_given_{}_covered"), ("ball", "projection")):
    META.update(spread(stem.format(fit), .5, events=5, n=10))


def null(events):
    """HOLD columns of one cell; the window of each duration has its own risk."""
    risk = events / N_HOLD
    cell = dict(n_hold=N_HOLD, events=events, risk=risk, wilson_lower=risk / 2, wilson_upper=risk + .05,
                count_early=events, count_useful=0, count_late=0, count_absent=N_HOLD - events, max_stratum_risk=.9)
    for duration, hits in WINDOWS.items():
        window, rate = f"window_{duration}", hits / N_HOLD
        cell.update({f"{window}_events": hits, f"{window}_rate": rate, f"{window}_wilson_lower": rate / 2,
                     f"{window}_wilson_upper": rate + .05})
    return cell


def beside(row):
    """HOLD values that an outcome row repeats."""
    return dict(hold_events=row["events"], hold_n=row["n_hold"], hold_risk=row["risk"],
                hold_wilson_lower=row["wilson_lower"], hold_wilson_upper=row["wilson_upper"],
                max_stratum_hold_risk=row["max_stratum_risk"])


def alt(useful, loss, early=1):
    """ALT columns of one cell over both signs of every base."""
    paths = 2 * N_BASE
    return dict(n_base=N_BASE, n_paths=paths, count_early=early, count_useful=useful, count_late=0,
                count_absent=paths - early - useful, mean_delay_given_useful=5.0, **spread("capped_loss", loss),
                **spread("useful_recall", useful / paths), **spread("early_share", early / paths))


def cells(identities, each=({},)):
    """HOLD and OUTCOMES rows whose risk and loss differ between cells; each lists the outcomes of one HOLD row."""
    hold = [{**META, **identity, **null(i + 1)} for i, identity in enumerate(identities)]
    outcomes = [{**META, **identity, **beside(hold[i]), **alt((i + j) % 19, 20.0 + i + j / 4), **extra}
                for i, identity in enumerate(identities) for j, extra in enumerate(each)]
    return hold, outcomes


def grid(laws, strata, arms, levels, law="background"):
    """Identity columns of one CAL grid; only background tables store access flags."""
    rows = []
    for i, (source, stratum, arm, alpha) in enumerate(product(laws, strata, arms, levels)):
        flags = dict(privileged=arm == "ORACLE", deployable=arm != "ORACLE") if law == "background" else {}
        rows.append({law: source, "stratum": stratum, "arm": arm, "nominal_alpha": alpha, "cutoff": 10.5 + i,
                     "attainable": True, **flags})
    return rows


def renamed(rows, names):
    """Rows under the column names of another source table."""
    return [{**{name: value for name, value in row.items() if name not in names},
             **{new: row[old] for old, new in names.items()}} for row in rows]


def key(study, name):
    """Path of one source table without its suffix."""
    return f"{i24.STUDIES[study]['folder']}/{name}"


def tables():
    """Source rows of all six studies under the column names of each study."""
    episodes = [dict(duration=duration, last_shift_day=125 + duration, hold_window_rate=hits / N_HOLD,
                     count_useful_by_offset=0, count_useful_after_offset=0, **spread("detected_by_offset", .3))
                for duration, hits in WINDOWS.items()]
    fixed, laws = dict(reading_role="PRIMARY", cutoff=25.0), ("GAUSSIAN", "GARCH")
    center = [dict(fixed, arm=arm, reading="TWO_SIDED") for arm in ("ORACLE", "PLAIN", "BALL", "PROJECTION")]
    center.append(dict(fixed, arm="ORACLE", reading="PLUS", reading_role="DIAGNOSTIC"))
    pair = [dict(fixed, population="MATCHED", arm=arm, reading=reading)
            for arm, reading in product("ABC", ("ONE", "TWO"))]
    pair.append(dict(fixed, population="SHIFTED", arm="A", reading="ONE"))
    studies = {
        "I02": cells(grid(laws, STRATA, (*"ABCDE", "ORACLE"), (.01, *LEVELS))),
        "IA-RISK": cells(grid(laws, STRATA, ("FULL", "DIAGONAL", "ANCHOR"), LEVELS), [dict(target="SPARSE")]),
        "IA-SCHUR": cells(grid(laws[:1], ("STEP_A", "STEP_B", "STEP_C", "CLEAN"), (*BANKS, *"XYZ"), LEVELS, "source"),
                          [dict(target=target) for target in ("MARKET", "RESIDUAL", "MIXED")]),
        "I19": cells(grid(laws[:1], STRATA, "ABC", (.01, *LEVELS)), episodes),
        "IA-CENTER": cells(center), "IA-PAIR": cells(pair)}
    studies["IA-PAIR"][1].pop()
    early = {f"early_share_{part}": f"prealarm_{part}" for part in PARTS[2:]}
    spelled = {"count_absent": "count_missed", "cutoff": "threshold"}
    observed = ("events", "n_hold", "risk", "wilson_lower", "wilson_upper")
    repeated = ("hold_events", "hold_n", "hold_risk", "hold_wilson_lower", "hold_wilson_upper")
    fixed_names = ({**spelled, **{old: f"observed_risk_{part}" for old, part in zip(observed, PARTS)}},
                   {**spelled, **early, **{old: f"hold_risk_{part}" for old, part in zip(repeated, PARTS)}})
    names = {"IA-SCHUR": ({"n_hold": "actual_bases"}, {"n_base": "actual_bases", **early}),
             "IA-CENTER": fixed_names, "IA-PAIR": fixed_names}
    source = {}
    for study, sides in studies.items():
        for name, rows, columns in zip(("HOLD", "OUTCOMES"), sides, names.get(study, ({}, {}))):
            source[key(study, name)] = renamed(rows, columns)
        source[key(study, "PAIRED")] = [dict(status="EXPLORATORY")]
    return source


def write(root, source):
    """Write the tables below a results root and return that root."""
    for name, rows in source.items():
        path = root / f"{name}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        save_fair_csv(pd.DataFrame(rows), path)
    return root


def block(source, study):
    """Give the first HOLD cell of a grid and its outcomes an unattainable cutoff and no first hit."""
    first, cut = source[key(study, "HOLD")][0], dict(cutoff=math.inf, attainable=False)
    first.update(**cut, **null(0))
    for row in source[key(study, "OUTCOMES")]:
        if all(row[name] == first[name] for name in GRID):
            row.update(**cut, **beside(first), **alt(0, 125.0, early=0))


def points(axis):
    """Sorted marker positions of one panel; nominal lines have two vertices."""
    return sorted((float(line.get_xdata()[0]), float(line.get_ydata()[0])) for line in axis.lines
                  if len(line.get_xdata()) == 1)


def test_every_roster_row_keeps_its_own_hold_row(tmp_path):
    source = tables()
    table = i24.build(write(tmp_path, source))
    assert len(table) == 305 and list(table["study"].unique()) == list(i24.STUDIES)
    for row in table.to_dict("records"):
        hold = source[row["hold_table"][:-4]][int(row["hold_line"]) - 2]
        risk = hold["risk"] if "risk" in hold else hold["observed_risk_estimate"]
        assert (row["arm"], row["hold_risk"], row["hold_n"]) == (hold["arm"], risk, N_HOLD)
        assert (tmp_path / row["paired_table"]).is_file()
        if row["row_type"] == "HOLD_AND_ALT":
            outcome = source[row["outcome_table"][:-4]][int(row["outcome_line"]) - 2]
            assert risk == (outcome["hold_risk"] if "hold_risk" in outcome else outcome["hold_risk_estimate"])
            assert (row["arm"], row["capped_loss_estimate"]) == (outcome["arm"], outcome["capped_loss_estimate"])
    episodes = table[table["study"] == "I19"]
    assert list(episodes["hold_window_events"]) == [WINDOWS[duration] for duration in episodes["duration"]]
    assert set(table.loc[table["access_class"] == "PRIVILEGED", "arm"]) == {"ORACLE"}


@pytest.mark.parametrize("study, name, edit, message", [
    ("I02", "HOLD", lambda table: pd.concat([table, table.iloc[:1]]), "duplicate keys"),
    ("IA-SCHUR", "OUTCOMES", lambda table: pd.concat([table, table.iloc[:1]]), "duplicate keys"),
    ("I19", "HOLD", lambda table: table.iloc[1:], "no HOLD row"),
    ("IA-RISK", "OUTCOMES", lambda table: table.iloc[1:], "expected 24 rows"),
    ("IA-PAIR", "HOLD", lambda table: table.iloc[:-1], "without an outcome"),
    ("IA-RISK", "OUTCOMES", lambda table: table.assign(hold_risk=.5), "disagree on"),
    ("IA-CENTER", "HOLD", lambda table: table.assign(observed_risk_n=N_HOLD - 1), "counts, risk"),
    ("IA-CENTER", "HOLD", lambda table: table.assign(threshold=20.0), "threshold is not"),
    ("I02", "OUTCOMES", lambda table: table.assign(n_base=N_BASE + 1), "signed paths"),
    ("IA-SCHUR", "HOLD", lambda table: table.assign(target="MARKET"), "not NO_SHIFT"),
    ("I19", "OUTCOMES", lambda table: table.assign(hold_window_rate=.5), "window risk"),
    ("I02", "HOLD", lambda table: table.drop(columns="n_hold"), "missing columns"),
])
def test_invalid_tables_fail_before_writing(tmp_path, study, name, edit, message):
    source, output = tables(), tmp_path / "evidence"
    source[key(study, name)] = edit(pd.DataFrame(source[key(study, name)]))
    results = write(tmp_path / "results", source)
    with pytest.raises(ValueError, match=message):
        i24.main(["--results", str(results), "--output", str(output)])
    assert not output.exists()


def test_nondominance_stays_within_groups_and_ties_do_not_dominate():
    rows = [("CLEAN", "DEPLOYABLE", "ATTAINED", .02, .5, 50.0, "NONDOMINATED"),
            ("CLEAN", "DEPLOYABLE", "ATTAINED", .02, .5, 50.0, "NONDOMINATED"),
            ("CLEAN", "DEPLOYABLE", "ATTAINED", .03, .5, 50.0, "DOMINATED"),
            ("CLEAN", "DEPLOYABLE", "ATTAINED", .04, .9, 20.0, "NONDOMINATED"),
            ("CLEAN", "DEPLOYABLE", "CUTOFF_UNATTAINABLE", .0, 1.0, 1.0, "UNAVAILABLE"),
            ("CLEAN", "DEPLOYABLE", "ATTAINED", .0, math.nan, math.nan, "UNAVAILABLE"),
            ("CLEAN", "PRIVILEGED", "ATTAINED", .5, .1, 90.0, "NONDOMINATED"),
            ("STEP", "DEPLOYABLE", "ATTAINED", .5, .1, 90.0, "NONDOMINATED")]
    table = pd.DataFrame(rows, columns=["stratum", "access_class", "attainment", "hold_risk", "useful_recall_estimate",
                                        "capped_loss_estimate", "expected"])
    table = table.assign(study="S", law="L", target="T", calibration="C", duration=math.nan)
    for endpoint, sign in (("useful_recall_estimate", 1), ("capped_loss_estimate", -1)):
        assert list(i24.frontier(table, endpoint, sign)) == list(table["expected"])


def test_failures_stay_in_the_matrix_and_out_of_the_flags(tmp_path):
    source = tables()
    for study in ("I02", "IA-RISK"):
        block(source, study)
    table = i24.build(write(tmp_path, source))
    control = table[table["row_type"] == "HOLD_ONLY_FAILURE_CONTROL"]
    assert list(control["source_condition"]) == ["SHIFTED"] and list(control["hold_events"]) == [7]
    assert control[["target", "outcome_line", *i24.ALT.values()]].isna().to_numpy().all()
    blocked = table[table["attainment"] == "CUTOFF_UNATTAINABLE"]
    assert list(blocked["study"]) == ["I02", "IA-RISK"] and (blocked["cutoff"] == math.inf).all()
    assert (blocked["count_missed"] == 2 * N_BASE).all() and (blocked["hold_events"] == 0).all()
    for flag in ("frontier_risk_recall", "frontier_risk_loss"):
        assert list(table[flag] == "UNAVAILABLE") == list(table["attainment"] != "ATTAINED")
    axes = i24.figures(table)["r1_risk_power"].axes
    for axis in (axes[0], axes[4]):
        assert "FULL at 0.025: cutoff unattainable" in axis.get_title() and len(points(axis)) == 5


def test_figures_draw_normalized_rows_without_joining_them(tmp_path):
    table = i24.build(write(tmp_path, tables()))
    drawn = i24.figures(table)
    chosen = {"r1_risk_power": table[table["study"] == "IA-RISK"],
              "schur_market_risk_power": table[table["arm"].isin(BANKS) & (table["target"] == "MARKET")]}
    assert set(drawn) == set(chosen)
    for stem, rows in chosen.items():
        axes = drawn[stem].axes
        assert len(axes) == 8 and axes[0].get_title().endswith("CLEAN")
        for i, axis in enumerate(axes):
            law, stratum = axis.get_title().split(", ")
            panel = rows[(rows["law"] == law) & (rows["stratum"] == stratum)]
            column = "useful_recall_estimate" if i < 4 else "capped_loss_estimate"
            assert len(panel) == 6 and points(axis) == sorted(zip(panel["hold_risk"], panel[column]))
            assert all(len(set(line.get_xdata())) == 1 for line in axis.lines)
        assert "useful recall" in axes[0].get_ylabel() and "capped loss" in axes[4].get_ylabel()
        assert "HOLD risk" in axes[4].get_xlabel()
        labels = {text.get_text() for text in drawn[stem].legends[0].get_texts()}
        assert labels >= {*rows["arm"], "CAL nominal 0.025", "CAL nominal 0.05", "95% intervals, pointwise"}


def test_outputs_are_one_matrix_and_two_figures(tmp_path):
    results, output = write(tmp_path / "results", tables()), tmp_path / "evidence"
    before = {path: path.read_bytes() for path in results.rglob("*.csv")}
    argv = ["--results", str(results), "--output", str(output)]
    assert i24.main(argv) == 0
    stems = ("r1_risk_power", "schur_market_risk_power")
    assert {path.name for path in output.iterdir()} == {
        "EVIDENCE.csv", *(f"{stem}{suffix}" for stem, suffix in product(stems, (".png", ".pdf")))}
    stored, table = pd.read_csv(output / "EVIDENCE.csv", float_precision="round_trip"), i24.build(results)
    assert list(stored.columns) == list(table.columns) and list(stored["hold_risk"]) == list(table["hold_risk"])
    assert {path: path.read_bytes() for path in results.rglob("*.csv")} == before
    with pytest.raises(SystemExit):
        i24.main(argv)
