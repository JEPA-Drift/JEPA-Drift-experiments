"""Contract check: strict pinned joins, retained denominators, corrected timing and fixture-based export."""
import hashlib
import json
from itertools import product

import pandas as pd
import pytest

from experiments import dec27_ia_c19 as c19
from jepadrift.pipelines import save_fair_csv

N_HOLD, N_BASE, SEAL_ID = 200, 10, "f" * 64


def null(events):
    """HOLD risk columns of one cell."""
    risk = events / N_HOLD
    return dict(events=events, false_alarms=events, risk=risk, wilson_lower=risk / 2, wilson_upper=risk + .05,
                count_early=events, count_useful=0, count_late=0, count_absent=N_HOLD - events)


def beside(row):
    """HOLD values that an ALT row repeats."""
    return dict(hold_risk=row["risk"], hold_wilson_lower=row["wilson_lower"], hold_wilson_upper=row["wilson_upper"],
                hold_false_alarms=row["events"])


def outcome(i):
    """(useful hits of each sign, endpoint columns) of one cell with one positive prealarm."""
    plus, minus, paths = i % 5 + 1, i % 4, 2 * N_BASE
    row = dict(n_paths=paths, count_early=1, count_useful=plus + minus, count_late=0,
               count_absent=paths - 1 - plus - minus)
    for stem, value in (("useful_recall", (plus + minus) / paths), ("capped_loss", 100 + i / 4)):
        row.update({f"{stem}_estimate": value, f"{stem}_lower": value - .01, f"{stem}_upper": value + .01})
    return plus, minus, row


def step(day, factor):
    """Nuisance entry of one design condition."""
    return {"nuisance": dict(day=day, factor=factor, shape="STEP", support="QUARTER")}


def schur():
    """C05 tables with one undeclared schedule and target, and equal values under both policies."""
    hold, alt, (cases, arms, policies, levels) = [], [], c19.STUDIES["C05"]["grid"]
    for i, (case, arm, level) in enumerate(product(cases, arms, levels)):
        plus, minus, ends = outcome(i)
        for policy in policies:
            cut = dict(source="GAUSSIAN", stratum=case, arm=arm, policy=policy, nominal_alpha=level, decision="GT",
                       calibration_scope=policy, binding_schedules="START", cutoff=20.5 + i, attainable=True)
            hold.append({**cut, **null(i + 1), "actual_bases": N_HOLD, "target": "NO_SHIFT"})
            alt.append({**cut, **beside(hold[-1]), **ends, "actual_bases": N_BASE, "target": "MARKET",
                        "plus_count_early": 1, "minus_count_early": 0, "plus_count_useful": plus,
                        "minus_count_useful": minus})
    return [{**hold[0], "stratum": "BEFORE"}, *hold], [{**alt[0], "target": "MIXED"}, *alt]


def scopes():
    """C14 tables whose cells all differ."""
    hold, alt, spec = [], [], c19.STUDIES["C14"]
    for i, key in enumerate(product(*spec["grid"])):
        plus, minus, ends = outcome(i)
        cut = dict(zip(spec["keys"], key), family_access="ACCESS", applies_to="FAMILIES", n_binding=1,
                   binding_cells="GAUSSIAN/QUARTER_X2", cutoff=5.5 + i, attainable=True, n_hold=N_HOLD)
        hold.append({**cut, **null(i + 1)})
        alt.append({**cut, **beside(hold[-1]), **ends, "n_base": N_BASE, "target": "SPARSE", "prealarm_total_plus": 1,
                    "prealarm_total_minus": 0, "useful_recall_total_plus": plus, "useful_recall_total_minus": minus})
    return hold, alt


def peer():
    """B03 tables with one paired contrast row each, and the seal of their cutoffs."""
    hold, alt, cuts, spec = [], [], [], c19.STUDIES["B03"]
    for i, key in enumerate(product(*spec["grid"])):
        names = dict(zip(spec["keys"], key))
        plus, minus, ends = outcome(i)
        cut = 1.5 + names["alpha"] + len(names["view"]) + len(names["detector"])
        base = dict(names, seal_sha256=SEAL_ID, cell="LINEAR", world_id=1, init_id=0, windows="16 32", n_cal=512,
                    state_sha256="a", transform_sha256="b", rank_level=.04, boundary=cut, record="ARM",
                    stratum_boundary=.5 if names["condition"] == "CLEAN" else cut, status="COMPLETE",
                    hold_risk_base_any=(i + 2) / N_HOLD, hold_risk_sign_mean=(i + 3) / (2 * N_HOLD),
                    binding_strata=c19.CONDITIONS[1], n_invalid_pos=0, n_invalid_neg=0)
        hold.append(dict(base, role="HOLD", target="NONE", n_base=N_HOLD, n_alarm_any=i + 2, n_alarm_pos=i + 2,
                         n_alarm_neg=1, n_no_alarm_pos=N_HOLD - i - 2, n_no_alarm_neg=N_HOLD - 1))
        alt.append(dict(base, role="ALT", target="MEAN", n_base=N_BASE, n_alarm_pos=plus + 1, n_alarm_neg=minus,
                        n_no_alarm_pos=N_BASE - plus - 1, n_no_alarm_neg=N_BASE - minus, n_prealarm_pos=1,
                        n_prealarm_neg=0, n_useful_pos=plus, n_useful_neg=minus, n_late_pos=0, n_late_neg=0,
                        useful_recall=ends["useful_recall_estimate"], mean_loss=ends["capped_loss_estimate"]))
        if names["condition"] == "CLEAN":
            cuts.append(dict(view=names["view"], detector=names["detector"], cut=dict(
                alpha=names["alpha"], boundary=cut, rank_level=.04, n_base=512, binding=[c19.CONDITIONS[1]],
                stratum_boundaries=dict(zip(c19.CONDITIONS, (.5, cut))))))
    clock = {other: c19.CLOCK[name] for name, other in c19.PEER_CLOCK.items()}
    seal = dict(design=dict(clock=clock, strata=list(c19.CONDITIONS)), cuts=cuts, seal_sha256=SEAL_ID)
    return [{**hold[0], "record": "PAIRED"}, *hold], [{**alt[0], "record": "PAIRED"}, *alt], seal


def sources():
    """{(study, file name): rows or document} of the whole fixture; HOLD precedes ALT."""
    (hold5, alt5), (hold14, alt14), (hold3, alt3, seal) = schur(), scopes(), peer()
    design5 = dict(clock=c19.CLOCK, score=dict(access="RAW, NO SCHEDULE"), targets=dict(first_shift_day=126),
                   schedules=dict(cells={"START": step(1, 2.0), "SYNCHRONOUS126": step(126, 2.0)}))
    design14 = dict(clock=c19.CLOCK, score="ROWS ALONE", target=dict(first_day=126),
                    strata={"CLEAN": step(126, 1.0), "QUARTER_X2": step(126, 2.0)})
    return {("C05", "HOLD.csv"): hold5, ("C05", "OUTCOMES.csv"): alt5, ("C05", "DESIGN.json"): design5,
            ("C14", "HOLD.csv"): hold14, ("C14", "ALT.csv"): alt14, ("C14", "DESIGN.json"): design14,
            ("B03", "HOLD.csv"): hold3, ("B03", "ALT.csv"): alt3, ("B03", "SEAL.json"): seal}


def digest(path):
    """SHA-256 of one file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(folder, manifest):
    """Write the sha256sum lines of the data files of one folder."""
    files = sorted(path for path in folder.iterdir() if path != manifest)
    manifest.write_text("".join(f"{digest(path)}  {path.name}\n" for path in files))


def write(root, source):
    """Write the fixture with its manifests and return the command-line arguments."""
    folders = {study: root / "results" / spec["folder"] if "folder" in spec else root / "peer"
               for study, spec in c19.STUDIES.items()}
    for (study, name), content in source.items():
        path = folders[study] / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith(".json"):
            path.write_text(json.dumps(content))
            continue
        table = pd.DataFrame(content)
        if (study, name) == ("B03", "ALT.csv"):
            table = table.assign(hold_csv_sha256=digest(folders["B03"] / "HOLD.csv"))
        save_fair_csv(table, path)
    pin(folders["C14"], folders["C14"] / "SHA256SUMS")
    pin(folders["B03"], root / "PEER_SHA256SUMS")
    return ["--results", str(root / "results"), "--peer", str(root / "peer"), "--peer-sha256",
            str(root / "PEER_SHA256SUMS"), "--output", str(root / "evidence")]


def build(root, source):
    """Matrix of one fixture."""
    write(root, source)
    return c19.build(root / "results", root / "peer", root / "PEER_SHA256SUMS")


def points(axis):
    """Sorted marker positions of one panel; nominal lines have two vertices."""
    return sorted((float(line.get_xdata()[0]), float(line.get_ydata()[0])) for line in axis.lines
                  if len(line.get_xdata()) == 1)


def test_every_declared_row_keeps_its_own_sources_and_denominators(tmp_path):
    source = sources()
    table = build(tmp_path, source)
    assert table["study"].value_counts().to_dict() == {"C05": 24, "C14": 72, "B03": 48}
    for row in table.to_dict("records"):
        study, spec = row["study"], c19.STUDIES[row["study"]]
        null_row, alt_row = (source[study, row[f"{side}_table"].rsplit("/", 1)[1]][row[f"{side}_line"] - 2]
                             for side in ("hold", "alt"))
        assert all(null_row[name] == alt_row[name] == row[out] for name, out in spec["keys"].items())
        assert all(null_row[name] == row[out] for name, out in spec["hold"].items())
        assert all(alt_row[name] == row[out] for name, out in spec["alt"].items())
        assert (row["hold_n"], row["alt_n_base"], row["alt_n_paths"]) == (N_HOLD, N_BASE, 2 * N_BASE)
        assert (row["prealarm_plus"], row["prealarm_minus"]) == (1, 0) and row["source_commit"] == spec["commit"]
    assert set(table["target_class"]) == {"LOC"} and set(table["data_scope"]) == {"SYNTHETIC_PILOT_ONLY"}
    bridge = table[table["study"] == "B03"]
    assert bridge["cutoff_reference"].nunique() == 24 and bridge["hold_wilson_lower"].isna().all()


def test_timing_follows_the_erratum(tmp_path):
    table = build(tmp_path, sources())
    days = table.groupby(["study", "case"])[["nuisance_first_day", "mean_shift_first_day"]].first()
    assert [days.loc[("C05", case)].tolist() for case in c19.CASES] == [[1, 126], [126, 126]]
    clean = table["case"] == "CLEAN"
    assert (table.loc[clean, "null_nuisance"] == "NONE").all() and table.loc[clean, "nuisance_first_day"].isna().all()
    stated = table.loc[(table["study"] == "B03") & ~clean, "nuisance_timing"]
    assert set(stated) == {"NOT_STATED_IN_PEER_FILES"}
    titles = [axis.get_title() for axis in c19.figures(table)["c05_market_timing"].axes[:2]]
    assert [title.split("\n")[1:] for title in titles] == [
        ["nuisance from day 1", "mean shift from day 126"], ["nuisance from day 126", "mean shift from day 126"]]


@pytest.mark.parametrize("study, name, edit, message", [
    ("C05", "HOLD.csv", lambda table: table.iloc[:-1], "missing or undeclared keys"),
    ("C05", "OUTCOMES.csv", lambda table: pd.concat([table, table.iloc[-1:]]), "duplicate keys"),
    ("C14", "ALT.csv", lambda table: table.iloc[1:], "missing or undeclared keys"),
    ("C14", "HOLD.csv", lambda table: table.replace({"scope": {"BROAD": "OTHER"}}), "missing or undeclared keys"),
    ("C05", "OUTCOMES.csv", lambda table: table.assign(hold_risk=.5), "disagree on"),
    ("C14", "ALT.csv", lambda table: table.assign(cutoff=1.0), "disagree on"),
    ("C14", "ALT.csv", lambda table: table.assign(n_base=N_BASE + 1), "denominators"),
    ("C05", "HOLD.csv", lambda table: table.assign(count_absent=0), "counts, risk"),
    ("B03", "ALT.csv", lambda table: table.assign(target="SHAPE"), "missing or undeclared keys"),
    ("B03", "ALT.csv", lambda table: table.assign(n_useful_pos=0), "denominators"),
    ("B03", "HOLD.csv", lambda table: table.assign(n_invalid_neg=1), "signed alarm counts"),
    ("B03", "HOLD.csv", lambda table: table.drop(columns="n_alarm_any"), "missing columns"),
])
def test_invalid_tables_fail_before_writing(tmp_path, study, name, edit, message):
    source = sources()
    source[study, name] = edit(pd.DataFrame(source[study, name]))
    argv = write(tmp_path, source)
    with pytest.raises(ValueError, match=message):
        c19.main(argv)
    assert not (tmp_path / "evidence").exists()


@pytest.mark.parametrize("study, name, edit, message", [
    ("C05", "DESIGN.json", lambda item: item["schedules"]["cells"]["START"]["nuisance"].update(day=126), "erratum"),
    ("C14", "DESIGN.json", lambda item: item.update(clock=dict(c19.CLOCK, onset=125)), "first-hit clock"),
    ("B03", "SEAL.json", lambda item: item["cuts"][0]["cut"].update(boundary=0.0), "SEAL and HOLD disagree"),
    ("B03", "SEAL.json", lambda item: item["cuts"].pop(), "SEAL cutoffs are missing"),
])
def test_invalid_designs_fail_before_writing(tmp_path, study, name, edit, message):
    source = sources()
    edit(source[study, name])
    argv = write(tmp_path, source)
    with pytest.raises(ValueError, match=message):
        c19.main(argv)
    assert not (tmp_path / "evidence").exists()


def test_pins_reject_changed_files(tmp_path):
    argv, path = write(tmp_path, sources()), tmp_path / "peer" / "HOLD.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="is not the pinned"):
        c19.main(argv)
    pin(tmp_path / "peer", tmp_path / "PEER_SHA256SUMS")
    with pytest.raises(ValueError, match="another HOLD.csv digest"):
        c19.main(argv)
    path = tmp_path / "results" / c19.STUDIES["C14"]["folder"] / "ALT.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="is not the pinned"):
        c19.main(argv)
    assert not (tmp_path / "evidence").exists()


def test_figures_draw_matrix_rows_without_joining_them(tmp_path):
    table = build(tmp_path, sources())
    drawn = c19.figures(table)
    shown = dict(c05_market_timing=table[(table["study"] == "C05") & (table["scope"] == "LEGACY4")],
                 c14_scope_effects=table[(table["study"] == "C14") & (table["nominal_alpha"] == .05)])
    assert set(drawn) == set(shown)
    for stem, rows in shown.items():
        axes, panels = drawn[stem].axes, list(rows.groupby(["law", "case"], sort=False))
        assert len(axes) == 4
        for i, axis in enumerate(axes):
            panel = panels[i % len(panels)][1]
            column = "useful_recall_estimate" if i < len(panels) else "capped_loss_estimate"
            assert len(panel) == 6 and points(axis) == sorted(zip(panel["hold_risk"], panel[column]))
            assert all(len(set(line.get_xdata())) == 1 for line in axis.lines) and not axis.texts
            markers = [line for line in axis.lines if len(line.get_xdata()) == 1]
            assert [line.get_markerfacecolor() == "white" for line in markers] == [False] * 3 + [True] * 3
            sizes = [line.get_markersize() for line in markers]
            assert all(filled > hollow for filled, hollow in zip(sizes[:3], sizes[3:]))
        caption = "".join(drawn[stem].get_supxlabel().split())
        levels = "0.025 and 0.05" if stem == "c05_market_timing" else "0.05"
        for phrase in (f"observed HOLD risk at nominal CAL level {levels}", "condition on the realized FIT and cutoffs",
                       "Synthetic data only", "transport to native data is unresolved"):
            assert "".join(phrase.split()) in caption
        labels = {text.get_text() for text in drawn[stem].legends[0].get_texts()}
        assert labels >= {*rows["arm"], "95% intervals, pointwise", "Nominal level"}
        assert ("LEGACY4" in caption) == (stem == "c05_market_timing")


def test_one_policy_is_drawn_only_while_both_agree(tmp_path):
    source = sources()
    for row in source["C05", "OUTCOMES.csv"]:
        row["capped_loss_estimate"] += .005 * (row["policy"] != c19.POLICIES[0])
    table = build(tmp_path, source)
    with pytest.raises(ValueError, match="policies differ"):
        c19.figures(table)


def test_export_is_one_matrix_and_two_figures(tmp_path):
    argv = write(tmp_path, sources())
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    assert c19.main(argv) == 0
    output = tmp_path / "evidence"
    stems = ("c05_market_timing", "c14_scope_effects")
    assert {path.name for path in output.iterdir()} == {
        "EVIDENCE.csv", *(f"{stem}{suffix}" for stem, suffix in product(stems, (".png", ".pdf")))}
    stored = pd.read_csv(output / "EVIDENCE.csv", float_precision="round_trip")
    table = c19.build(tmp_path / "results", tmp_path / "peer", tmp_path / "PEER_SHA256SUMS")
    assert list(stored.columns) == list(c19.COLUMNS) and len(stored) == 144
    for name in ("cutoff", "hold_risk", "useful_recall_estimate", "capped_loss_estimate"):
        assert list(stored[name]) == list(table[name])
    assert {path: path.read_bytes() for path in before} == before
    with pytest.raises(SystemExit):
        c19.main(argv)
