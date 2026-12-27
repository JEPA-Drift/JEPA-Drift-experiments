"""Grid, order, sign and constant-difference checks for the B19 figures."""
import json
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_l4_b19_figures as b19


def test_interaction_grid_order_and_signs():
    rows, _ = b19.load_interaction(b19.ROOT)
    assert [(row["world_id"], row["reference_view"]) for row in rows] == list(
        product((101, 111, 112), b19.REFERENCES))
    delta = {(row["world_id"], row["reference_view"]): row["delta"] for row in rows}
    assert delta[101, "PCA"] == pytest.approx(83.27734375)
    assert delta[112, "RECONSTRUCTION"] == pytest.approx(-18.0390625)
    risks = next(row for row in rows if row["world_id"] == 101 and row["reference_view"] == "PCA")
    assert [round(1024 * risks[name]) for name in b19.RISKS] == [37, 41, 44, 54]


def test_parity_grid_order_signs_and_constants():
    rows, _ = b19.load_parity(b19.ROOT)
    names = ("world_id", "arm", "reference_arm", *b19.CELL)
    keys = [tuple(row[name] for name in names) for row in rows]
    assert keys == [(world, *pair, *cell) for world, pair, cell in product(
        (101, 113), b19.PAIRS, b19.CELLS)]
    assert sum(row["panel"] == b19.PRIMARY for row in rows) == 40
    by_key = dict(zip(keys, rows))
    pair = "ODD_RECONSTRUCTION8", "RAW_RECONSTRUCTION8"
    better = by_key[(101, *pair, b19.BASE_ANY, b19.COMPOSITE, b19.PRIVATE)]
    worse = by_key[(101, *pair, b19.BASE_ANY, b19.KNOWN, b19.CLEAN)]
    assert better["delta"] == pytest.approx(-36.5390625)
    assert worse["delta"] == pytest.approx(7.3125)
    transfer = by_key[(113, "ODD_JEPA8", "RAW_JEPA8", b19.BASE_ANY, b19.COMPOSITE, b19.PRIVATE)]
    assert (transfer["n_hold_alarm"], transfer["reference_n_hold_alarm"]) == (36, 60)
    constant = [row for row in rows if row["arm"] == "ODD_PCA8"]
    assert len(constant) == 16
    for row in constant:
        assert row["delta"] == 0.0 and row["interval"] == b19.CONSTANT
        assert np.isnan([row["se"], row["lo95"], row["hi95"]]).all()


def test_select_orders_shuffled_rows_and_rejects_an_incomplete_grid():
    grid = [("a", "x"), ("a", "y"), ("b", "x")]
    table = pd.DataFrame(grid, columns=["arm", "cell"]).assign(
        alpha=0.05, delta=[-2.0, 0.0, 3.0]).iloc[[2, 0, 1]]
    chosen = b19.select(table, "t", {"alpha": 0.05}, ("arm", "cell"), grid)
    assert list(chosen["delta"]) == [-2.0, 0.0, 3.0]
    with pytest.raises(ValueError, match="missing keys"):
        b19.select(table.iloc[1:], "t", {"alpha": 0.05}, ("arm", "cell"), grid)
    with pytest.raises(ValueError, match="unexpected keys"):
        b19.select(pd.concat([table, table.iloc[:1]]), "t", {}, ("arm", "cell"), grid)


def test_contrast_checks_the_sign_and_the_degenerate_interval():
    constant = {"status": "COMPLETE", "n_pairs": 128, "delta": 0.0, "se": np.nan,
                "lo95": np.nan, "hi95": np.nan, "interval": b19.CONSTANT}
    b19.check_contrast(constant, 0.0, "t")
    with pytest.raises(ValueError, match="do not fit"):
        b19.check_contrast({**constant, "lo95": 0.0}, 0.0, "t")
    measured = {**constant, "delta": -2.0, "se": 0.5, "lo95": -3.0, "hi95": -1.0,
                "interval": b19.WALD}
    b19.check_contrast(measured, -2.0, "t")
    with pytest.raises(ValueError, match="arm means"):
        b19.check_contrast(measured, 2.0, "t")


def test_missing_schema_column_is_an_error(tmp_path):
    (tmp_path / "small.csv").write_text("arm,delta\na,1\n")
    with pytest.raises(ValueError, match="lacks the columns"):
        b19.read_table(tmp_path, "small.csv", ("arm", "interval"))


@pytest.mark.parametrize("name, points", [(b19.INTERACTION, 9), (b19.PARITY, 40)])
def test_every_primary_row_is_drawn(name, points):
    load, columns, draw = b19.FIGURES[name]
    fig = draw(pd.DataFrame(load(b19.ROOT)[0], columns=list(columns)))
    drawn = [line.get_gid() for ax in fig.axes for line in ax.lines if line.get_gid()]
    assert len(drawn) == len(set(drawn)) == points


def test_publish_writes_both_formats(tmp_path):
    assert b19.main(["--output-dir", str(tmp_path / "figures")]) == 0
    metadata = json.loads((tmp_path / "figures" / "metadata.json").read_text())
    assert metadata["rows"] == {b19.INTERACTION: 9, b19.PARITY: 80}
    for name, suffix in product(b19.FIGURES, ("png", "pdf", "csv")):
        path = tmp_path / "figures" / f"{name}.{suffix}"
        assert path.stat().st_size > 0 and path.name in metadata["files"]
