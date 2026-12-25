"""Gaussian scale-control runner: paired generator algebra, causality, shared calibration and a small CLI run."""
import json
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
