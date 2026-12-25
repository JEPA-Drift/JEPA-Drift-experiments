"""Gaussian scale-control runner: paired generator algebra, causality, shared calibration and a small CLI run."""
import json
from dataclasses import replace
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import pca_scale_invariant_run as run

SEED, WIDTH, LATE = 7, 20, run.ONSET - 1


@pytest.fixture(scope="module", params=run.POPULATIONS)
def cell(request):
    """Setup of one population at the small width."""
    return run.make_setup(SEED, run.NAMESPACE, request.param, WIDTH)


def test_streams_are_separate_and_batches_do_not_matter(cell):
    """Every key gives its own stream and a base is the same in any batch."""
    keys = product((run.NAMESPACE, run.NAMESPACE + 1), run.DIMENSIONS, run.ROLES, run.STREAMS, range(2))
    values = [run.generator(SEED, *key).random() for key in keys]
    assert len(set(values)) == len(values) == 80
    for batch, single in zip(run.draws(cell, "CAL", range(3)), run.draws(cell, "CAL", (2,))):
        np.testing.assert_allclose(batch[2:], single, atol=1e-12)


@pytest.mark.parametrize("j", run.J_GRID)
def test_scenarios_share_noise_direction_and_signs(cell, j):
    """Both scaled scenarios are exact transforms of the clean pair with the declared population KL."""
    noise, loading = run.draws(cell, "ALT", range(2))
    delta = np.sqrt(2.0 * j) * cell.population.returns(loading)
    pair = np.concatenate([noise, noise])
    clean, raw, snr = (run.alternative(cell.population, noise, loading, j, name) for name in run.SCENARIOS)
    assert (np.count_nonzero(loading, axis=1) == run.SUPPORT).all() and not loading[:, 0].any()
    for paths in (clean, raw, snr):
        np.testing.assert_array_equal(paths[:, :LATE], pair[:, :LATE])
    np.testing.assert_allclose(clean[:2, LATE:], noise[:, LATE:] + delta[:, None], atol=1e-12)
    np.testing.assert_allclose(clean[2:, LATE:], noise[:, LATE:] - delta[:, None], atol=1e-12)
    np.testing.assert_allclose(raw[:, LATE:], clean[:, LATE:] + pair[:, LATE:], atol=1e-12)
    np.testing.assert_allclose(snr[:, LATE:], 2.0 * clean[:, LATE:], atol=1e-12)
    for name, gain, variance, expected in (("CLEAN", 1, 1, j), ("RAW_FIXED", 1, 4, j / 4), ("SNR_FIXED", 2, 4, j)):
        kl = run.retained_kl(np.eye(WIDTH), variance * cell.population.sigma, gain * delta.T)
        np.testing.assert_allclose(kl, expected, rtol=1e-8)
        assert run.exact_j(j, name) == pytest.approx(expected)


def test_scores_are_causal_and_start_on_day_65(cell):
    """Later rows never change earlier scores and the state-only days stay at zero."""
    noise, loading = run.draws(cell, "HOLD", range(2))
    changed, cut = noise.copy(), 200
    changed[:, cut:] = 3.0 - changed[:, cut:]
    before, after = (run.score(cell, X, "CLEAN", loading, "HOLD", []) for X in (noise, changed))
    for key, path in before.items():
        assert not path[:, :run.SCORE_START - 1].any() and path[:, run.SCORE_START - 1:].any()
        np.testing.assert_allclose(after[key][:, :cut], path[:, :cut], atol=1e-10)
        assert np.abs(after[key][:, cut:] - path[:, cut:]).max() > 1e-6


def test_only_the_oracle_removes_the_scale_step(cell):
    """Strata agree before day 126, the oracle agrees throughout and its supplied sign is irrelevant."""
    noise, loading = run.draws(cell, "HOLD", range(2))
    clean, scaled = (run.score(cell, run.deliver(noise, name), name, loading, "HOLD", []) for name in run.STRATA)
    for key, path in clean.items():
        np.testing.assert_allclose(scaled[key][:, :LATE], path[:, :LATE], atol=1e-10)
        gap = np.abs(scaled[key][:, LATE:] - path[:, LATE:]).max()
        assert (gap < 1e-8) == (key[1] == run.ORACLE)
    flipped = run.oracle_path(cell, noise, run.scale_path("CLEAN"), -loading)
    np.testing.assert_allclose(flipped, clean["EXACT_CENTER", run.ORACLE], atol=1e-10)


def test_np_reference_is_a_one_sided_normal_power():
    """The theoretical reference has its level at J = 0 and uses 125 observations."""
    for alpha in run.ALPHAS:
        assert run.np_power(0.0, alpha) == pytest.approx(alpha)
    assert run.np_power(0.05, 0.05) == pytest.approx(0.9707, abs=1e-3)
    assert all(row["n_observations"] == 125 for row in run.np_rows())


def test_small_run_shares_frozen_cutoffs(tmp_path):
    """The CLI writes aggregates only and applies one CAL cutoff per arm to every J and scenario."""
    out = tmp_path / "run"
    argv = ["--output", str(out), "--dimension", "20", "--n-cal", "39", "--n-hold", "3", "--n-alt", "2"]
    assert run.main(argv) == 0
    names = ("CALIBRATION", "HOLD", "OUTCOMES", "FIT", "COST", "NP_REFERENCE")
    assert {path.name for path in out.iterdir()} == {"DESIGN.json", *(f"{name}.csv" for name in names)}
    tables = {name: pd.read_csv(out / f"{name}.csv", float_precision="round_trip") for name in names}
    cal, hold, outcomes = (tables[name] for name in ("CALIBRATION", "HOLD", "OUTCOMES"))
    assert (len(cal), len(hold), len(outcomes), len(tables["NP_REFERENCE"])) == (40, 80, 240, 12)
    composite = cal[cal["calibration"] == "COMPOSITE"]
    assert (composite["cutoff"] == composite[["cutoff_clean", "cutoff_scale_x2"]].max(axis=1)).all()
    assert np.allclose(cal.loc[cal["arm"] == run.ORACLE, "threshold_inflation"], 1.0)
    keys = ["population", "center", "arm", "calibration", "nominal_alpha"]
    shared = outcomes.merge(cal[[*keys, "cutoff"]], on=keys, suffixes=("", "_cal"))
    assert len(shared) == 240 and np.isfinite(shared["cutoff"]).all() and (shared["cutoff"] == shared["cutoff_cal"]).all()
    assert (hold["pre_onset_risk"] <= hold["by_day250_risk"]).all() and (hold["by_day250_risk"] <= hold["epoch_risk"]).all()
    assert (outcomes.filter(like="count_").sum(axis=1) == 4).all()
    meta = json.loads((out / "DESIGN.json").read_text())
    assert meta["data"]["dataset"] is None and meta["namespace"] == run.NAMESPACE and meta["size_profile"] == "CUSTOM"
    with pytest.raises(SystemExit):
        run.main(argv)


def test_dev_streams_are_disjoint_from_final_cohorts():
    """DEV keys differ from those of every other role and the C1 role codes are unchanged."""
    assert run.ANGULAR_ROLES[:len(run.ROLES)] == run.ROLES
    assert run.ANGULAR_NAMESPACE not in (run.NAMESPACE, run.M2_NAMESPACE)
    keys = product((run.NAMESPACE, run.ANGULAR_NAMESPACE), run.DIMENSIONS, run.ANGULAR_ROLES, run.STREAMS, range(2))
    values = [run.generator(SEED, *key).random() for key in keys]
    assert len(set(values)) == len(values) == 112


def test_angular_setup_keeps_c1_paths_and_uses_fit_only(cell):
    """Angular scoring leaves every C1 path unchanged and initializes the RMS state by the FIT panel."""
    angular = run.make_setup(SEED, run.NAMESPACE, cell.name, WIDTH, angular=True)
    latent = run.generator(SEED, run.NAMESPACE, WIDTH, "FIT", "NOISE").standard_normal((run.FIT_DAYS, WIDTH))
    rows = (cell.population.returns(latent) - cell.fitted.center) @ cell.fitted.whitener.T
    np.testing.assert_allclose([cell.fit_mean_square, angular.fit_mean_square], np.mean(rows ** 2), rtol=1e-12)
    noise, loading = run.draws(cell, "HOLD", range(2))
    base, paths = (run.score(setup, noise, "CLEAN", loading, "HOLD", []) for setup in (cell, angular))
    assert paths.keys() - base.keys() == set(product(run.CENTERS, run.CANDIDATES))
    for key, path in base.items():
        np.testing.assert_allclose(paths[key], path, atol=1e-10)


def test_normalized_arms_are_causal(cell):
    """Later rows never change earlier angular or RMS scores."""
    noise, loading = run.draws(cell, "HOLD", range(2))
    changed, cut, setup = noise.copy(), 200, replace(cell, angular=True)
    changed[:, cut:] = 3.0 - 2.0 * changed[:, cut:]
    before, after = (run.score(setup, X, "CLEAN", loading, "HOLD", []) for X in (noise, changed))
    for key in product(run.CENTERS, run.CANDIDATES):
        assert not before[key][:, :run.SCORE_START - 1].any()
        np.testing.assert_allclose(after[key][:, :cut], before[key][:, :cut], atol=1e-10)
        assert np.abs(after[key][:, cut:] - before[key][:, cut:]).max() > 1e-6


def test_path_identities_need_the_exact_center(cell):
    """Both identities hold in every window and the bank at the exact center and fail for every arm at the FIT center."""
    _, gaps = run.diagnostic_cohort(replace(cell, angular=True), 2)
    table = pd.DataFrame(run.identity_rows(cell, gaps))
    exact = table["center"] == "EXACT_CENTER"
    assert len(table) == 160 and set(table["member"]) == set(run.MEMBERS)
    assert (table["expected_to_hold"] == exact).all() and table.loc[exact, "holds"].all()
    assert not table.loc[~exact].groupby("arm")["holds"].all().any()


def test_projected_j_uses_the_fitted_covariance(cell):
    """Projected J is the scalar Gaussian KL, attains the exact J at the optimal direction and is zero at zero."""
    _, loading = run.draws(cell, "ALT", range(2))
    delta, A = run.signed_shift(cell.population, loading, 0.05, "RAW_FIXED"), cell.fitted.whitener
    shift, sigma = delta @ A.T, 4.0 * A @ cell.population.sigma @ A.T
    theta = np.stack([np.linalg.solve(sigma, shift[0]), np.ones(WIDTH), np.zeros(WIDTH),
                      -np.linalg.solve(sigma, shift[3])])
    flat = np.ones((4, run.LENGTH))
    member = np.repeat(theta[:, None], run.LENGTH, axis=1), flat, flat
    metrics = dict(zip(run.METRICS, run.member_metrics(cell, member, delta, "SCALE_X2")))
    expected = run.exact_j(0.05, "RAW_FIXED")
    scalar = 0.5 * shift[1].sum() ** 2 / sigma.sum()
    np.testing.assert_allclose(metrics["projected_j"], [expected, scalar, 0.0, expected], rtol=1e-8)
    np.testing.assert_array_equal(metrics["zero"], [0.0, 0.0, 1.0, 0.0])
    assert np.isnan(metrics["cosine"][2]) and metrics["cosine"][3] < 0.0 < metrics["cosine"][0]


def test_shortlist_is_deterministic_and_leaves_anchors_unranked():
    """Cells weigh equally, ties keep declared order and both raw anchors stay outside the ranking."""
    arms = (*run.ANCHORS, *run.CANDIDATES)
    losses = ((1.0, 3.0), (0.0, 0.0), (9.0, 9.0), (4.0, 8.0), (6.0, 6.0), (2.0, 2.0), (7.0, 7.0))
    rows = [dict(arm=arm, dev_role="ANY", K=K, capped_loss_estimate=value, attainable=True)
            for arm, values in zip(arms, losses) for K, value in zip(run.DIMENSIONS, values)]
    table = pd.DataFrame(run.rank_shortlist(rows)).set_index("arm")
    assert table.loc[list(run.CANDIDATES), "rank"].tolist() == [5, 2, 3, 1, 4]
    assert table.loc[list(run.ANCHORS), "rank"].isna().all() and table["scope_complete"].all()
    assert table["tied"].sum() == 2 and table.loc["SPATIAL_JS_SYM", "minus_raw_lr_js"] == 0.0


def test_small_angular_run(tmp_path):
    """The angular CLI adds the paired arms and offline tables under its own namespace."""
    out = tmp_path / "angular"
    argv = ["--output", str(out), "--mode", "angular", "--dimension", "20"]
    assert run.main([*argv, "--n-cal", "39", "--n-hold", "3", "--n-alt", "2"]) == 0
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in out.glob("*.csv")}
    expected = dict(CALIBRATION=120, HOLD=240, OUTCOMES=720, DIAGNOSTICS=168, CENTER_IDENTITIES=320)
    assert {name: len(tables[name]) for name in expected} == expected
    cal, diagnostics = tables["CALIBRATION"], tables["DIAGNOSTICS"]
    invariant = (cal["center"] == "EXACT_CENTER") & cal["arm"].isin(run.SPATIAL_ARMS)
    assert np.allclose(cal.loc[invariant, "threshold_inflation"], 1.0)
    assert (diagnostics["amplitude_relative_error"].notna() == diagnostics["arm"].isin(run.ANCHORS)).all()
    assert (diagnostics["projected_j"] <= diagnostics["exact_j"] * (1.0 + 1e-9)).all()
    assert set(tables["COST"]["suite"]) == {*run.ANCHORS, run.RMS_ARM, run.SPATIAL_SUITE, run.ORACLE}
    meta = json.loads((out / "DESIGN.json").read_text())
    assert meta["namespace"] == run.ANGULAR_NAMESPACE and not meta["selection"]["run_here"]
    assert meta["normalization"]["rms"]["mean_square_floor"] == run.RMS_FLOOR


def test_dev_run_touches_dev_cohorts_only(tmp_path):
    """The DEV CLI writes auditable ranking inputs from DEV cohorts in the working center mode only."""
    out = tmp_path / "dev"
    argv = ["--mode", "angular-dev", "--dimension", "20", "--output"]
    assert run.main([*argv, str(out), "--n-dev-null", "39", "--n-dev-alt", "2"]) == 0
    assert {path.name for path in out.iterdir()} == {"DESIGN.json", "DEV.csv", "SHORTLIST.csv", "FIT.csv", "COST.csv"}
    dev, shortlist, cost = (pd.read_csv(out / f"{name}.csv", float_precision="round_trip")
                            for name in ("DEV", "SHORTLIST", "COST"))
    assert len(dev) == 42 and set(dev["center"]) == {"FIT_CENTER"} and set(dev["calibration"]) == {"COMPOSITE"}
    assert (dev["cutoff"] == dev[["cutoff_clean", "cutoff_scale_x2"]].max(axis=1)).all()
    assert set(cost["cohort"]) == {"DEV_NULL", "DEV_ALT"}
    means = dev.groupby("arm")["capped_loss_estimate"].mean()
    np.testing.assert_allclose(shortlist["mean_capped_loss"], means.loc[shortlist["arm"]].to_numpy())
    assert sorted(shortlist["rank"].dropna()) == [1, 2, 3, 4, 5] and not shortlist["scope_complete"].any()
    for extra in (["--n-hold", "3"], ["--population", "IDENTITY"]):
        with pytest.raises(SystemExit):
            run.main([*argv, str(tmp_path / "other"), *extra])
