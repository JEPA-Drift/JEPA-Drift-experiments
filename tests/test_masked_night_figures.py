"""V0 figures on synthetic R0 and Y2 tables built from the producer row keys."""
import json
from itertools import product

import pandas as pd
import pytest

from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_figures as figures
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, MEAN
from experiments.masked_night_heads import BUDGETS, KINDS, LOGISTIC, NONLINEAR, TREE
from experiments.masked_night_linear import MASKED_RIDGE, PCA, RAW
from experiments.masked_night_monitor import ALPHAS, LOSS_CAP, MEAN_BANK
from experiments.masked_night_reconstruction import FROZEN_RANDOM, JEPA
from jepadrift.pipelines import save_fair_csv

R0, Y2, ARM, CONTRAST = figures.R0, figures.Y2, figures.ARM, figures.CONTRAST
RANKS = {name: rank for rank, name in enumerate(figures.COLORS)}


def _count(rank, alpha, n):
    return min(n, rank + ALPHAS.index(alpha))


def _risk(prefix, name, alpha, sizes):
    """HOLD fields of one synthetic arm; FROZEN_RANDOM alarms on every base."""
    n = sizes["n_hold"]
    count = n if name == FROZEN_RANDOM else _count(RANKS[name], alpha, n)
    return {f"{prefix}hold_n_alarm": count, f"{prefix}hold_n_base": n,
            f"{prefix}hold_n_invalid": 0, f"{prefix}hold_risk": count / n}


def _outcome(name, alpha, sizes, recall, loss):
    """ALT fields of one synthetic arm; FROZEN_RANDOM never detects."""
    n = sizes["n_alt"]
    count = 0 if name == FROZEN_RANDOM else _count(RANKS[name], alpha, n)
    return {"n_base": n, "n_invalid": 0, recall: count / n, loss: LOSS_CAP - 100.0 * count / n}


def _r0_row(row, sizes):
    alpha, paired = row["alpha"], row["record"] == CONTRAST
    name = row["reference_arm"] if paired else row["arm"]
    own = _risk("", row["arm"], alpha, sizes)
    if name == PCA:
        return {"status": "PAIR_UNUSABLE", **own} if paired else {"status": "CAL_DEGENERATE"}
    if row["role"] == CAL:
        return {"status": "COMPLETE"}
    invalid = (name, alpha, row["role"]) == (MASKED_RIDGE, 0.05, ALT)
    if paired:
        own.update(_risk("reference_", name, alpha, sizes))
        if invalid:
            return {"status": "PAIR_INVALID", **own}
        spread = {"se": 2.0, "lo95": -9.0, "hi95": -1.0, "interval": "WALD"}
        if name == RAW:
            spread = {"interval": figures.NO_INTERVAL}
        return {"status": "COMPLETE", "delta": -5.0, **spread, **own}
    measured = _outcome(name, alpha, sizes, "useful_recall", "mean_loss")
    measured["n_useful"] = round(measured["useful_recall"] * sizes["n_alt"])
    if invalid:
        measured.update(n_invalid=1, useful_recall=None, mean_loss=None)
    return {"status": "COMPLETE", **measured, **own}


def _y2_row(row, sizes):
    if row["record"] == y2.HEAD:
        return {"status": "COMPLETE"}
    paired, alpha, fields, parts = row["record"] == CONTRAST, row["alpha"], {}, []
    for prefix in ("", "reference_") if paired else ("",):
        arm = y2.Arm(*(row[prefix + name] for name in y2.Arm._fields))
        fields.update({f"{prefix}semantics": arm.semantics,
                       f"{prefix}source": y2._source_name(arm.source)})
        usable = PCA not in arm and TREE not in arm
        if usable:
            fields.update(_risk(prefix, figures._representation(arm), alpha, sizes))
        parts.append((arm, usable))
    arm, _ = parts[-1]
    if not all(usable for _, usable in parts):
        return {**fields, "status": "PAIR_UNUSABLE" if paired else "UNAVAILABLE"}
    if paired:
        fields.update(delta=-3.0, sem=None if arm.form == y2.ORACLE else 1.5)
    elif row["role"] == ALT:
        fields.update(_outcome(figures._representation(arm), alpha, sizes, "useful", "loss"))
    return {**fields, "status": "COMPLETE"}


def _table(name, profile, cell):
    spec = figures.contract(name, profile)
    identity = dict.fromkeys(spec.columns[:spec.columns.index("record")], "digest")
    identity.update(spec.sizes, profile=profile, cell=cell, seed=e0.SEED,
                    setup_sha256=spec.setup_sha256, e0_csv_sha256=f"e0 {cell}")
    fill = _r0_row if name == R0 else _y2_row
    rows = [{"record": record, **dict(zip(names, key))} for record, names in spec.keys.items()
            for key in spec.expected[record]]
    return pd.DataFrame([{**identity, **row, **fill(row, spec.sizes)} for row in rows],
                        columns=list(spec.columns))


def _write(directory, profile, edit=lambda name, table: table):
    paths = {R0: [], Y2: []}
    for name, cell in product(paths, e0.CELLS):
        paths[name].append(directory / f"{name}_{cell}.csv")
        save_fair_csv(edit(name, _table(name, profile, cell)), paths[name][-1])
    return paths


def _points(paths, head=LOGISTIC, budget=BUDGETS[0]):
    return figures.build_points(figures.load_sources(paths[R0], paths[Y2]), head, budget)


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    directory = tmp_path_factory.mktemp("v0")
    paths, output = _write(directory, "PRIMARY"), directory / "figures"
    arguments = ["--r0", *paths[R0], "--y2", *paths[Y2], "--output-dir", output]
    assert figures.main(list(map(str, arguments))) == 0
    return paths, output, figures.read_points(output / figures.POINTS_CSV)


def _same(left, right):
    return (pd.isna(left) and pd.isna(right)) or left == right


def test_publishes_every_file_and_declares_the_display(published):
    paths, output, points = published
    for figure in figures.FAMILIES:
        assert (output / f"{figure}.png").read_bytes().startswith(b"\x89PNG")
        assert (output / f"{figure}.pdf").read_bytes().startswith(b"%PDF")
    metadata = json.loads((output / figures.METADATA).read_text())
    display = metadata["display"]
    assert display["location"]["bank"] == MEAN_BANK
    assert display["covariance"]["bank"] == "SECOND_MOMENT_BANK"
    assert (display["conditional"]["head"], display["conditional"]["budget"]) == (LOGISTIC, 8192)
    assert display["conditional"]["omitted_heads"] == [kind for kind in KINDS if kind != LOGISTIC]
    assert display["conditional"]["omitted_budgets"] == [n for n in BUDGETS if n != 8192]
    assert len(metadata["sources"]) == len(paths[R0]) + len(paths[Y2])
    assert sum(count["rows"] for count in metadata["points"].values()) == len(points)


def test_points_lead_back_to_their_producer_rows(published):
    paths, _, points = published
    tables = {e0._sha256(path.read_bytes()): pd.read_csv(path, float_precision="round_trip")
              for path in paths[R0] + paths[Y2]}
    renamed = {R0: {"useful_recall": "useful_recall", "mean_loss": "mean_loss"},
               Y2: {"useful_recall": "useful", "mean_loss": "loss"}}
    for point in points.to_dict("records"):
        row = tables[point["source_sha256"]].iloc[point["source_line"] - 2]
        for name, value in json.loads(point["row_key"]).items():
            assert _same(row[name], float("nan") if value is None else value)
        names = {"hold_risk": "hold_risk", "reference_hold_risk": "reference_hold_risk",
                 "status": "status", "delta_loss": "delta", **renamed[point["source"]]}
        for name, column in names.items():
            assert _same(point[name], row[column])
    assert not points["row_key"].duplicated().any()


@pytest.mark.parametrize("figure", list(figures.FAMILIES))
def test_artists_show_exactly_the_plotted_points(published, figure):
    points = published[2]
    part = points[(points["figure"] == figure) & points["plotted"]].set_index("point_id")
    drawn = set()
    for ax in figures.draw_figure(points, figure, "caption").axes:
        for line in filter(lambda line: line.get_gid(), ax.lines):
            point_id, quantity = line.get_gid().split(":")
            _, risk, value, *_ = figures.QUANTITIES[quantity]
            row = part.loc[point_id]
            assert (line.get_xdata()[0], line.get_ydata()[0]) == (row[f"{risk}_risk"], row[value])
            assert f"{row['cell']}, KL {row['kl']:.3g}" in ax.get_title()
            drawn.add((point_id, quantity))
    expected = {(point_id, quantity) for point_id, row in part.iterrows()
                for quantity, spec in figures.QUANTITIES.items() if spec[0] == row["record"]}
    assert drawn == expected


def test_adverse_zero_and_failed_rows_are_kept(published):
    points = published[2]
    arms = points[(points["figure"] == "location") & (points["record"] == ARM)]
    adverse = arms[arms["method"] == FROZEN_RANDOM]
    assert adverse["plotted"].all() and (adverse["hold_risk"] == 1.0).all()
    assert (adverse["useful_recall"] == 0.0).all() and (adverse["useful_hi95"] > 0.0).all()
    assert set(arms.loc[arms["method"] == PCA, "reason"]) == {"CAL_DEGENERATE"}
    invalid = arms[(arms["method"] == MASKED_RIDGE) & (arms["alpha"] == 0.05)]
    assert set(invalid["reason"]) == {figures.ALT_INVALID} and invalid["hold_risk"].notna().all()
    conditional = points[(points["figure"] == "conditional") & (points["record"] == ARM)]
    assert conditional.groupby("access")["plotted"].any().all()
    assert conditional["access"].nunique() == 3
    assert set(conditional["wiring"]) == {y2.FIXED_SHARED, y2.JOINT, y2.NO_HEAD}


def test_contrast_uncertainty_stays_with_its_reference(published):
    points = published[2]
    paired = points[(points["record"] == CONTRAST) & points["plotted"]]
    degenerate = paired["reference_method"].isin((RAW, y2.ORACLE))
    assert (paired.loc[degenerate, "delta_interval"] == figures.NO_INTERVAL).all()
    assert paired.loc[degenerate, ["delta_se", "delta_lo", "delta_hi"]].isna().all(axis=None)
    bounds = paired[~degenerate].groupby("source")[["delta_lo", "delta_hi"]].agg(["min", "max"])
    assert bounds.loc[R0].tolist() == [-9.0, -9.0, -1.0, -1.0]
    assert bounds.loc[Y2].tolist() == [-4.5, -4.5, -1.5, -1.5]
    assert points.loc[points["record"] == ARM, "delta_lo"].isna().all()


def test_binomial_interval_is_exact_at_the_edges():
    assert figures.binomial_interval(0, 10) == pytest.approx((0.0, 1.0 - 0.025 ** 0.1))
    assert figures.binomial_interval(10, 10) == pytest.approx((0.025 ** 0.1, 1.0))


def test_selectors_show_other_heads_and_unavailable_ones(tmp_path):
    paths = _write(tmp_path, "SMOKE")
    for head, available in ((NONLINEAR, True), (TREE, False)):
        points = _points(paths, head)
        fitted = points[points["head"].notna() & (points["record"] == ARM)]
        assert set(fitted["head"]) == {head} and fitted["plotted"].any() == available
        assert figures.draw_figure(points, "conditional", "caption").axes
    with pytest.raises(ValueError, match="budgets"):
        _points(paths, budget=next(n for n in BUDGETS if n != BUDGETS[0]))


def test_withheld_twin_gate_keeps_hold_risk_without_points(tmp_path):
    def withhold(name, table):
        if name == Y2:
            changed = table["role"] == ALT
            table.loc[changed, "status"] = "WITHHELD"
            table.loc[changed, ["loss", "useful", "delta", "sem"]] = float("nan")
        return table

    points = _points(_write(tmp_path, "SMOKE", withhold))
    part = points[points["figure"] == "conditional"]
    assert not part["plotted"].any() and set(part["reason"]) == {"WITHHELD"}
    assert part["hold_risk"].notna().any()


@pytest.mark.parametrize("edit, match", [
    (lambda table: table.drop(columns="hold_risk"), "columns"),
    (lambda table: table.iloc[:0], "no rows"),
    (lambda table: pd.concat([table, table.iloc[:1]]), "row keys"),
    (lambda table: table.iloc[1:], "row keys"),
    (lambda table: table.assign(setup_sha256="other"), "setup_sha256"),
    (lambda table: table.assign(alpha=0.5), "row keys")])
@pytest.mark.parametrize("name", [R0, Y2])
def test_malformed_tables_raise(tmp_path, name, edit, match):
    path = tmp_path / "table.csv"
    save_fair_csv(edit(_table(name, "SMOKE", e0.CELLS[0])), path)
    with pytest.raises(ValueError, match=match):
        figures.load_source(name, path)


def _jepa_edit(values):
    """Edit that sets columns of the R0 JEPA arm rows behind the location figure."""
    def edit(name, table):
        if name == R0:
            chosen = ((table["record"] == ARM) & (table["arm"] == JEPA) & (table["role"] == ALT)
                      & (table["target_kind"] == MEAN) & (table["bank"] == MEAN_BANK))
            for column, value in values.items():
                table.loc[chosen, column] = value
        return table

    return edit


@pytest.mark.parametrize("column, value, match", [
    ("useful_recall", float("nan"), "does not match"),
    ("hold_risk", 0.9, "does not match"),
    ("status", "CAL_INVALID", "does not fit"),
    ("mean_loss", 500.0, "outside")])
def test_inconsistent_measurements_raise(tmp_path, column, value, match):
    with pytest.raises(ValueError, match=match):
        _points(_write(tmp_path, "SMOKE", _jepa_edit({column: value})))


@pytest.mark.parametrize("count, n", [
    (2.5, 64), (float("nan"), 64), (float("inf"), 64), (2, 64.5), (2, float("inf")), (0, 0),
    (-1, 64), (65, 64)])
def test_rate_requires_whole_counts(count, n):
    with pytest.raises(ValueError, match="whole counts"):
        figures._rate(count, n, count / n if n else 0.0, "row")


@pytest.mark.parametrize("count, rate, size", [
    ("hold_n_alarm", "hold_risk", "n_hold"), ("n_useful", "useful_recall", "n_alt")])
def test_fractional_counts_with_matching_rates_raise(tmp_path, count, rate, size):
    values = {count: 1.5, rate: 1.5 / figures.contract(R0, "SMOKE").sizes[size]}
    with pytest.raises(ValueError, match="whole counts"):
        _points(_write(tmp_path, "SMOKE", _jepa_edit(values)))


def test_unresolved_hold_keeps_only_whole_counts(tmp_path):
    values = {"hold_n_alarm": 1, "hold_n_invalid": 1, "hold_risk": float("nan")}
    points = _points(_write(tmp_path, "SMOKE", _jepa_edit(values)))
    rows = points[(points["figure"] == "location") & (points["record"] == ARM)
                  & (points["method"] == JEPA)]
    assert set(rows["reason"]) == {figures.HOLD_INVALID} and (rows["hold_n_alarm"] == 1).all()
    assert rows[["hold_risk", "hold_lo95", "hold_hi95"]].isna().all(axis=None)
    for column in ("hold_n_alarm", "hold_n_invalid"):
        with pytest.raises(ValueError, match="whole counts"):
            _points(_write(tmp_path, "SMOKE", _jepa_edit({**values, column: 1.5})))


def test_sources_must_be_one_run_with_both_cells(tmp_path):
    paths = _write(tmp_path, "SMOKE")
    with pytest.raises(ValueError, match="per cell"):
        figures.load_sources(paths[R0][:1] * 2, paths[Y2])
    other = tmp_path / "other.csv"
    save_fair_csv(_table(Y2, "SMOKE", e0.CELLS[0]).assign(e0_csv_sha256="other"), other)
    with pytest.raises(ValueError, match="E0 table"):
        figures.load_sources(paths[R0], [other, paths[Y2][1]])
    other.write_bytes(b"")
    with pytest.raises(ValueError, match="is empty"):
        figures.load_source(Y2, other)
    (tmp_path / "taken").mkdir()
    with pytest.raises(FileExistsError):
        figures.render(paths[R0], paths[Y2], tmp_path / "taken")
