"""I15: estimated Schur market coordinate, shared residual channel, prefix causality and role order."""
import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i15 as i15
from experiments import ia_day_joint as joint
from experiments.ia_day_design import K20, STRONG_J, Observed


@pytest.fixture(scope="module")
def source():
    """K20 source with one clean FIT."""
    return i15.make_source(7, K20)


@pytest.fixture(scope="module")
def operators(source):
    """Frozen maps of the shared FIT."""
    return i15.fit_operators(source.fit)


def test_schur_split_matches_a_known_covariance():
    """Beta, the conditional variance and the information split agree with hand values and the precision matrix."""
    covariance = np.array([[[4.0, 1.0, 0.0], [1.0, 2.0, 0.0], [0.0, 0.0, 1.0]]])
    beta, marginal, conditional = i15.schur(covariance)
    np.testing.assert_allclose(beta, [[0.5, 0.0]])
    assert marginal[0] == 4.0 and conditional[0] == pytest.approx(3.5)
    values = i15.gaussian_information(covariance, np.array([[3.0, 2.0, 1.0]]))
    expected = dict(j_market_marginal=1.125, j_residual=1.5, j_market_given_residual=4 / 7, j_full=1.5 + 4 / 7)
    for name, value in expected.items():
        assert values[name][0] == pytest.approx(value)
    root = np.random.default_rng(3).standard_normal((4, 6, 9))
    general, shift = root @ root.transpose(0, 2, 1), np.random.default_rng(4).standard_normal((4, 6))
    beta, _, conditional = i15.schur(general)
    precision, values = np.linalg.inv(general), i15.gaussian_information(general, shift)
    np.testing.assert_allclose(conditional, 1.0 / precision[:, 0, 0])
    np.testing.assert_allclose(beta, -precision[:, 0, 1:] / precision[:, :1, 0])
    np.testing.assert_allclose(i15.deployed_information(general, shift, beta), values["j_market_given_residual"])
    assert (values["schur_relative_gap"] < 1e-10).all()


def test_zero_beta_with_a_common_variance_gives_equal_coordinates():
    """Prefix estimates have valid shapes and positive variances, and only beta and the variance separate the arms."""
    rows = np.random.default_rng(5).standard_normal((3, 100, 5))
    fitted = i15.fit_prefix(rows)
    assert fitted.mean.shape == (3, 5) and fitted.beta.shape == (3, 4) and fitted.diagnostics().shape == (5, 3)
    assert (fitted.marginal >= fitted.conditional).all() and (fitted.conditional > 0.0).all()
    common = replace(fitted, beta=np.zeros((3, 4)), conditional=fitted.marginal)
    coordinates = i15.market_coordinates(rows, common)
    np.testing.assert_array_equal(coordinates["MARGINAL"], coordinates["CONDITIONAL"])
    assert coordinates["MARGINAL"].shape == (3, 100, 1) and not coordinates["MARGINAL"][:, :64].any()


def test_invalid_prefixes_raise():
    """A failed solve, a non-finite input and a nonpositive variance are exposed, never replaced."""
    with pytest.raises((ValueError, np.linalg.LinAlgError)):
        i15.fit_prefix(np.zeros((1, 100, 4)))
    with pytest.raises(ValueError, match="finite"):
        i15.fit_prefix(np.full((1, 100, 4), np.nan))
    with pytest.raises(ValueError, match="conditional"):
        i15.schur(np.array([[[1.0, 2.0], [2.0, 1.0]]]))


def test_scores_are_causal_and_the_prefix_fit_is_frozen(source, operators):
    """Rows after day 64 never change the estimate, later rows never change earlier scores, and D is stationary."""
    observed, truth = i15.realize(source, i15.strata_cells(K20)[i15.NUISANCE], "HOLD", range(2))
    assert (truth.scale == truth.scale[:, :1]).all() and (truth.nuisance_support.sum(axis=1) == K20 // 4).all()
    before, fitted = i15.arm_paths(operators, observed)
    for cut in (64, 200):
        rows = observed.rows.copy()
        rows[:, cut:] = 3.0 - 2.0 * rows[:, cut:]
        after, refitted = i15.arm_paths(operators, Observed(rows, observed.fit))
        np.testing.assert_allclose(refitted.beta, fitted.beta, atol=1e-12)
        np.testing.assert_allclose(refitted.diagnostics(), fitted.diagnostics(), atol=1e-12)
        for arm, path in before.items():
            assert not path[:, :64].any()
            np.testing.assert_allclose(after[arm][:, :cut], path[:, :cut], atol=1e-10)


def test_banks_share_the_unchanged_residual_path(source, operators):
    """Each bank is the maximum of its market score and the exact C1 residual member."""
    observed, _ = i15.realize(source, i15.strata_cells(K20)[i15.NUISANCE], "ALT", range(2))
    paths, _ = i15.arm_paths(operators, observed)
    residual = joint.member_paths(operators, observed, "ALT", [], members=(i15.RESIDUAL,))[i15.RESIDUAL]
    assert tuple(paths) == tuple(i15.ARMS)
    for name in i15.COORDINATES:
        np.testing.assert_array_equal(paths[f"BANK_{name}"], np.maximum(paths[f"MARKET_{name}"], residual))


def test_signs_and_targets_share_the_prefix_and_the_offline_split_is_exact(source, operators):
    """Both signs and targets have one beta per base, and the fitted-frame J equals the generator J."""
    cells, read = i15.strata_cells(K20), i15.reader(operators, lambda arm, path: i15.path_maxima(path))
    hits, information = i15.alt_cohort(source, cells, 3, read)
    rows = i15.information_rows(source, operators, cells, hits, 3)
    values = {(row["target"], row["stratum"], row["quantity"]): row["value_mean"] for row in rows}
    for target, stratum in information:
        beta = hits[target, stratum, i15.BETA]
        assert beta.shape == (K20 - 1, 2, 3)
        np.testing.assert_allclose(beta[:, 0], beta[:, 1], atol=1e-12)
        np.testing.assert_allclose(beta, hits["MARKET", stratum, i15.BETA], atol=1e-12)
        full = values[target, stratum, "j_full"]
        assert full == pytest.approx(information[target, stratum].mean())
        assert stratum != i15.CLEAN or full == pytest.approx(STRONG_J)
        assert values[target, stratum, "j_deployed_direction"] <= full


def test_small_run_orders_the_roles_and_shares_one_cutoff(tmp_path, monkeypatch):
    """Cutoffs are saved before HOLD is drawn, HOLD risk before ALT, and each arm keeps one cutoff per alpha."""
    events, realize, save, out = [], joint.realize, i15.save_fair_csv, tmp_path / "run"

    def draw(source, cell, role, bases):
        events.append(role)
        return realize(source, cell, role, bases)

    def write(table, path):
        events.append(path.name)
        save(table, path)

    monkeypatch.setattr(joint, "realize", draw)
    monkeypatch.setattr(i15, "save_fair_csv", write)
    argv = ["--output", str(out), "--n-cal", "39", "--n-hold", "3", "--n-alt", "2"]
    assert i15.main(argv) == 0
    order = ["CAL", "CALIBRATION.csv", "HOLD", "HOLD.csv", "ALT", "OUTCOMES.csv", "PAIRED.csv", "SCHUR.csv"]
    assert list(dict.fromkeys(events)) == order and events == sorted(events, key=order.index)
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in out.glob("*.csv")}
    sizes = dict(CALIBRATION=12, HOLD=24, OUTCOMES=48, PAIRED=48, SCHUR=54)
    assert {name: len(table) for name, table in tables.items()} == sizes
    cal, outcomes = tables["CALIBRATION"], tables["OUTCOMES"]
    assert (cal["cutoff"] == cal[["cutoff_clean", "cutoff_quarter_x2_day1"]].max(axis=1)).all()
    for table in (tables["HOLD"], outcomes):
        shared = table.merge(cal, on=["arm", "nominal_alpha"], suffixes=("", "_cal"))
        assert len(shared) == len(table) and (shared["cutoff"] == shared["cutoff_cal"]).all()
    matched = outcomes.merge(tables["HOLD"], on=["arm", "nominal_alpha", "stratum"], suffixes=("", "_null"))
    assert len(matched) == 48 and (matched["hold_risk"] == matched["risk"]).all()
    counts = [f"count_{name}" for name in ("early", "useful", "late", "absent")]
    assert (outcomes[counts].sum(axis=1) == outcomes["n_paths"]).all()
    assert set(zip(tables["PAIRED"]["arm"], tables["PAIRED"]["reference"])) == set(i15.CONTRASTS)
    assert json.loads((out / "DESIGN.json").read_text())["stage"] == "IA_DEC26_I15_ESTIMATED_SCHUR"
    with pytest.raises(SystemExit):
        i15.main(argv)
