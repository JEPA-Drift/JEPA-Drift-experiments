"""Contract check: only matching stored rows are drawn, gaps are annotated and invalid tables fail before any output."""
from itertools import product

import pandas as pd
import pytest

from experiments import ia_day_figures as figures
from jepadrift.pipelines import save_fair_csv

ARMS = {"STATIC_G0": ("G0", "STATIC"), "STATIC_G1": ("G1", "STATIC"), "DYNAMIC_G0": ("G0", "DYNAMIC"),
        "DYNAMIC_G1": ("G1", "DYNAMIC"), "SOME_CONTROL": ("G0", "PROJECTED")}
N_HOLD, N_BASE, J, ALPHA = 100, 10, 0.25, 0.05
P2, B1 = figures.P2, figures.B1


def null_row(events):
    """HOLD columns of one cell."""
    risk = events / N_HOLD
    return dict(n_hold=N_HOLD, events=events, risk=risk, wilson_lower=risk / 2, wilson_upper=risk + .05,
                count_early=events, count_useful=0, count_late=0, count_absent=N_HOLD - events)


def alt_row(loss):
    """ALT columns of one cell."""
    return dict(declared_j=J, n_base=N_BASE, n_paths=2 * N_BASE, count_early=0, count_useful=2 * N_BASE, count_late=0,
                count_absent=0, capped_loss_estimate=loss, capped_loss_lower=loss - 2, capped_loss_upper=loss + 2)


def p2_tables(blocked=None):
    """P2 tables with distinct risks per stratum and losses per scenario; the blocked arm has no attainable cutoff."""
    hold, alt, paired = [], [], []
    for a, alpha in enumerate(figures.ALPHAS):
        risk, loss = {}, {}
        for i, (arm, (geometry, normalizer)) in enumerate(ARMS.items()):
            role = "FACTORIAL" if arm in figures.FACTORIAL else "POST_PROJECTION_CONTROL"
            cut = dict(arm=arm, geometry=geometry, normalizer=normalizer, role=role, nominal_alpha=alpha,
                       cutoff=float("inf") if arm == blocked else 10.5 + i - a, attainable=arm != blocked)
            events = {stratum: 0 if arm == blocked else 1 + i + a + 10 * s
                      for s, stratum in enumerate(("CLEAN", "QUARTER_X2"))}
            worst = max(events.values()) / N_HOLD
            for stratum, count in events.items():
                risk[arm, stratum] = count / N_HOLD
                hold.append(dict(cut, stratum=stratum, **null_row(count), max_stratum_risk=worst))
            for s, (scenario, stratum) in enumerate(figures.SCENARIOS.items()):
                loss[arm, scenario] = 40.0 + i * i + 20 * s - a
                alt.append(dict(cut, scenario=scenario, null_stratum=stratum, hold_risk=risk[arm, stratum],
                                max_stratum_hold_risk=worst, **alt_row(loss[arm, scenario])))
        for (scenario, stratum), (edge, (arm, reference)) in product(figures.SCENARIOS.items(), figures.EDGES.items()):
            estimate = loss[arm, scenario] - loss[reference, scenario]
            paired += [dict(
                scenario=scenario, null_stratum=stratum, edge=edge, arm=arm, reference=reference, nominal_alpha=alpha,
                attainable=arm != blocked, outcome=outcome, n_base=N_BASE, estimate=value, lower=value - 1,
                upper=value + 1, arm_hold_risk=risk[arm, stratum], reference_hold_risk=risk[reference, stratum],
                comparison=figures.COMPARISON, status="EXPLORATORY")
                for outcome, value in (("CAPPED_LOSS", estimate), ("USEFUL_RECALL", 0.5))]
    return {f"{P2}/HOLD": hold, f"{P2}/OUTCOMES": alt, f"{P2}/PAIRED": paired}


def b1_tables():
    """B1 tables whose LOC and SHAPE rows share HOLD cutoffs but hold different losses."""
    tables = {name: [] for name in ("HOLD", *figures.TARGETS)}
    for (i, (kind, readout)), alpha in product(
            enumerate(product(figures.REPRESENTATIONS, figures.READOUTS)), figures.ALPHAS):
        cell = dict(
            representation=kind, readout=readout, input_width=20, retained_dimension=20 if kind == "IDENTITY" else 8,
            fit_variance_share=1.0 if kind == "IDENTITY" else .7, projection_seed=7 if kind == "RANDOM" else None,
            upstream="U", contract="C", timing="T", nominal_alpha=alpha, cutoff=5.5 + i, attainable=True)
        tables["HOLD"].append(dict(cell, cohort_digest="HOLD", **null_row(i)))
        for t, (target, endpoint) in enumerate(figures.TARGETS.items()):
            tables[target].append(dict(cell, target=target, endpoint=endpoint, cohort_digest=target,
                                       hold_risk=i / N_HOLD, **alt_row(20.0 + i + 50 * t)))
    return {f"{B1}/{name}": rows for name, rows in tables.items()}


def write(root, tables):
    """Write tables below a campaign results root."""
    for name, rows in tables.items():
        path = root / f"{name}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        save_fair_csv(pd.DataFrame(rows), path)


def points(axis):
    """Sorted marker positions of one panel; reference lines have two vertices."""
    return sorted((float(line.get_xdata()[0]), float(line.get_ydata()[0])) for line in axis.lines
                  if len(line.get_xdata()) == 1)


def selected(rows, **fixed):
    """Rows at ALPHA with the given column values."""
    return [row for row in rows if row["nominal_alpha"] == ALPHA and all(row[k] == v for k, v in fixed.items())]


def coverage(figure):
    """(markers, annotations) of every panel."""
    return [(len(points(axis)), len(axis.texts)) for axis in figure.axes]


def test_each_marker_is_its_own_stored_row(tmp_path):
    p2, b1 = p2_tables(), b1_tables()
    write(tmp_path, {**p2, **b1})
    drawn = figures.build(tmp_path, ALPHA)
    for axis, scenario in zip(drawn["p2_risk_loss"].axes, figures.VIEWS):
        rows = selected(p2[f"{P2}/OUTCOMES"], scenario=scenario)
        assert points(axis) == sorted((row["hold_risk"], row["capped_loss_estimate"]) for row in rows)
        assert figures.SCENARIOS[scenario] in axis.get_title()
    effects = drawn["p2_paired_effects"].axes
    for loss, risk, scenario in zip(effects[::2], effects[1::2], figures.VIEWS):
        rows = selected(p2[f"{P2}/PAIRED"], scenario=scenario, outcome="CAPPED_LOSS")
        assert points(loss) == sorted((row["estimate"], y) for y, row in enumerate(rows))
        assert points(risk) == sorted(
            (row["arm_hold_risk"] - row["reference_hold_risk"], y) for y, row in enumerate(rows))
    families = drawn["b1_target_families"].axes
    for axis, name, column in zip(families, ("LOC", "SHAPE", "HOLD"), (figures.LOSS[0], figures.LOSS[0], "risk")):
        assert points(axis) == sorted((row[column], y) for y, row in enumerate(selected(b1[f"{B1}/{name}"])))


def test_axis_units_and_denominators(tmp_path):
    write(tmp_path, {**p2_tables(), **b1_tables()})
    drawn = figures.build(tmp_path, ALPHA)
    panel = drawn["p2_risk_loss"].axes[0]
    assert "probability" in panel.get_xlabel() and "days" in panel.get_ylabel()
    loss, risk = drawn["p2_paired_effects"].axes[2:]
    assert "days" in loss.get_xlabel() and "probability" in risk.get_xlabel()
    assert ["days" in axis.get_xlabel() for axis in drawn["b1_target_families"].axes] == [True, True, False]
    for figure in drawn.values():
        words = " ".join(" ".join(text.get_text() for text in figure.texts).split())
        assert f"{N_BASE} ALT bases" in words and f"{N_HOLD} HOLD paths" in words


def test_missing_rows_are_annotated(tmp_path):
    p2, b1 = p2_tables(), b1_tables()
    p2[f"{P2}/HOLD"] = [row for row in p2[f"{P2}/HOLD"] if (row["arm"], row["stratum"]) != ("DYNAMIC_G1", "CLEAN")]
    b1[f"{B1}/SHAPE"] = [row for row in b1[f"{B1}/SHAPE"]
                         if (row["representation"], row["readout"]) != ("PCA", "ENERGY")]
    write(tmp_path, {**p2, **b1})
    drawn = figures.build(tmp_path, ALPHA)
    clean, raw = drawn["p2_risk_loss"].axes
    assert "DYNAMIC_G1: HOLD row missing" in clean.get_title() and "Not drawn" not in raw.get_title()
    assert (len(points(clean)), len(points(raw))) == (4, 5)
    assert coverage(drawn["p2_paired_effects"]) == [(2, 2), (2, 2), (4, 0), (4, 0)]
    assert coverage(drawn["b1_target_families"]) == [(9, 0), (8, 1), (9, 0)]
    assert "ALT row missing" in drawn["b1_target_families"].axes[1].texts[0].get_text()


def test_unattainable_cutoffs_are_not_drawn_as_zero_risk(tmp_path):
    write(tmp_path, {**p2_tables(blocked="STATIC_G0"), **b1_tables()})
    drawn = figures.build(tmp_path, ALPHA)
    for axis in drawn["p2_risk_loss"].axes:
        assert "STATIC_G0: cutoff unattainable" in axis.get_title() and len(points(axis)) == 4
    assert coverage(drawn["p2_paired_effects"]) == [(2, 2)] * 4


@pytest.mark.parametrize("name, edit, message", [
    (f"{P2}/HOLD", lambda table: pd.concat([table, table.iloc[:1]]), "duplicate keys"),
    (f"{P2}/HOLD", lambda table: table.assign(role="FACTORIAL"), "must have role"),
    (f"{P2}/HOLD", lambda table: table.assign(n_hold=N_HOLD - 1), "counts, risk"),
    (f"{P2}/OUTCOMES", lambda table: table.assign(cutoff=table["cutoff"] + 1), "one frozen cutoff"),
    (f"{P2}/OUTCOMES", lambda table: table.assign(null_stratum="CLEAN"), "null stratum"),
    (f"{P2}/PAIRED", lambda table: table.assign(reference="STATIC_G1"), "wrong labels"),
    (f"{P2}/PAIRED", lambda table: table.assign(estimate=table["estimate"] + 1), "disagrees with HOLD or OUTCOMES"),
    (f"{B1}/HOLD", lambda table: table.drop(columns="cohort_digest"), "missing columns"),
    (f"{B1}/LOC", lambda table: table.assign(target="SHAPE"), "wrong target"),
    (f"{B1}/SHAPE", lambda table: table.assign(cohort_digest="LOC"), "three different cohorts"),
])
def test_invalid_tables_fail_before_writing(tmp_path, name, edit, message):
    tables = {**p2_tables(), **b1_tables()}
    tables[name] = edit(pd.DataFrame(tables[name]))
    write(tmp_path, tables)
    output = tmp_path / "figures"
    with pytest.raises(ValueError, match=message):
        figures.main(["--results", str(tmp_path), "--output", str(output), "--alpha", str(ALPHA)])
    assert not output.exists()


def test_outputs_stay_in_a_new_directory(tmp_path):
    results, output = tmp_path / "results", tmp_path / "figures"
    write(results, {**p2_tables(), **b1_tables()})
    before = {path: path.read_bytes() for path in results.rglob("*.csv")}
    argv = ["--results", str(results), "--output", str(output), "--alpha", str(ALPHA)]
    assert figures.main(argv) == 0
    stems = ("p2_risk_loss", "p2_paired_effects", "b1_target_families")
    assert {path.name for path in output.iterdir()} == {
        f"{stem}{suffix}" for stem, suffix in product(stems, (".png", ".pdf"))}
    assert {path: path.read_bytes() for path in results.rglob("*") if path.is_file()} == before
    for bad in (argv, [*argv[:3], str(tmp_path / "other"), "--alpha", "0.1"]):
        with pytest.raises(SystemExit):
            figures.main(bad)
    assert {path.name for path in tmp_path.iterdir()} == {"results", "figures"}


def test_labels_match_the_runners():
    from experiments import ia_day_precondition_run as p2
    from experiments import ia_day_readout_factorial as b1
    assert (figures.SCENARIOS, figures.EDGES, figures.ALPHAS) == (dict(p2.SCENARIOS), dict(p2.EDGES), tuple(p2.ALPHAS))
    controls = set(p2.ARMS) - set(figures.FACTORIAL)
    assert set(figures.FACTORIAL) < set(p2.ARMS) and len(controls) <= len(figures.CONTROLS)
    assert {p2.labels(arm)["role"] for arm in controls} == {"POST_PROJECTION_CONTROL"}
    assert figures.TARGETS == {name: target["endpoint"] for name, target in b1.TARGETS.items()}
    assert (set(figures.READOUTS), set(figures.REPRESENTATIONS)) == (set(b1.READOUTS), set(b1.bridge.KINDS))
