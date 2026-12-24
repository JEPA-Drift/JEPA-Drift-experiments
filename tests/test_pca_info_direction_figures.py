"""Contract check: M1 runner rows and M2 columns reach the plotted cells, and gaps fail before any file is written."""
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import pca_info_direction_figures as figures
from experiments import pca_info_direction_run as run
from jepadrift.pipelines import save_fair_csv

K, BASES, N_HOLD = 20, np.arange(4), 40


def write(folder, tables):
    """Write tables as a completed run folder."""
    folder.mkdir()
    for name, rows in tables.items():
        save_fair_csv(pd.DataFrame(rows), folder / f"{name}.csv")
    (folder / "DESIGN.json").write_text("{}\n")


def m1_tables():
    """Runner rows of hand-set days: arm a loses 1 + 3a + (a + 1)b days on base b, and 5 more at alpha 0.025."""
    arms, j = {arm: a for a, arm in enumerate(run.DEPLOYABLE)}, run.J_GRID[1]
    cuts = {arm: {alpha: (1.0 + a - alpha, 1) for alpha in run.ALPHAS} for arm, a in arms.items()}
    hits = {arm: np.stack([np.tile(run.ONSET + 3 * a + (a + 1) * BASES + shift, (2, 1)) for shift in (5, 0)])
            for arm, a in arms.items()}
    hold = run.hold_rows(K, cuts, {arm: np.stack([np.where(np.arange(N_HOLD) <= a + i, 100, -1) for i in range(2)])
                                   for arm, a in arms.items()})
    risk = {(row["arm"], row["nominal_alpha"]): row["risk"] for row in hold}
    metrics = {(arm, window): np.full((8, len(run.ANCHORS), len(run.METRICS)), window / 1000)
               for arm, window in product(run.LR_FAMILIES, run.WINDOWS)}
    return dict(HOLD=hold, OUTCOMES=run.outcome_rows(K, "SPARSE_UNKNOWN", j, cuts, hits),
                PAIRED=run.paired_rows(K, "SPARSE_UNKNOWN", j, hits, risk),
                DIAGNOSTICS=run.diagnostic_rows(K, "SPARSE_UNKNOWN", j, metrics))


def m2_tables():
    """Minimal clean-Gaussian POWER and GEOMETRY rows."""
    cell = dict(background="GAUSSIAN", stratum="CLEAN", j=run.J_GRID[0])
    power = [dict(cell, geometry=geometry, target=target, arm=arm, calibration="COMPOSITE", nominal_alpha=alpha,
                  max_stratum_hold_risk=alpha, capped_loss_estimate=100.0, capped_loss_lower=95.0,
                  capped_loss_upper=105.0)
             for geometry, target, arm, alpha in product(figures.GEOMETRIES, figures.TARGETS,
                                                         (*figures.CONTROLS, "LR_JS"), run.ALPHAS)]
    geometry = [dict(cell, geometry=name, K=width, target=target, d=d, variance_share=d / width,
                     retained_fraction=d / width)
                for (name, width), target in product(figures.GEOMETRIES.items(), figures.TARGETS)
                for d in (*figures.PREFIXES, width)]
    return dict(POWER=power, GEOMETRY=geometry)


def render(root):
    """Run the command line on root."""
    return figures.main(["--results", str(root), "--output", str(root / "figures")])


def test_runner_rows_reach_the_plotted_cells(tmp_path):
    write(tmp_path / "gaussian_k20", m1_tables())
    write(tmp_path / "transfer_gaussian", m2_tables())
    assert render(tmp_path) == 0
    stems = ("m1_risk_loss", "m1_paired_loss", "m1_direction_gain", "m2_transfer_gaussian", "m2_geometry")
    assert {path.name for path in (tmp_path / "figures").iterdir()} == {
        f"{stem}{suffix}" for stem, suffix in product(stems, (".png", ".pdf"))}
    a = run.DEPLOYABLE.index("LR_JS")
    cells = figures.m1_cells(tmp_path, K, figures.J_STRONG, ("LR_JS",)).set_index("nominal_alpha")
    loss = 1 + 3 * a + (a + 1) * BASES.mean()
    for alpha, events, expected in ((0.025, a + 1, loss + 5), (0.05, a + 2, loss)):
        assert cells.loc[alpha, "risk"] == pytest.approx(events / N_HOLD)
        assert cells.loc[alpha, "capped_loss_estimate"] == pytest.approx(expected)


@pytest.mark.parametrize("edit, message", [
    (lambda table: table.drop(columns="risk"), "missing columns"),
    (lambda table: table[table["arm"] != "LR_JS"], "exactly one row"),
])
def test_gaps_fail_before_writing(tmp_path, edit, message):
    tables = m1_tables()
    tables["HOLD"] = edit(pd.DataFrame(tables["HOLD"]))
    write(tmp_path / "gaussian_k20", tables)
    with pytest.raises(ValueError, match=message):
        render(tmp_path)
    assert not (tmp_path / "figures").exists()
