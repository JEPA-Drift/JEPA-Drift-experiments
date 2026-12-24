"""Exact retained KL, seed isolation, scale pairing and cutoff semantics of the IA-M2 transfer runner."""
import json
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import pca_info_direction_run as m1
from experiments import pca_info_direction_transfer as m2

SEED, WIDTH = 7, 20


@pytest.fixture(scope="module")
def population():
    return m2.make_population(SEED, WIDTH)


@pytest.mark.parametrize("target", m2.TARGETS)
def test_invertible_map_keeps_the_declared_kl(population, target):
    delta = m2.unit_targets(SEED, population, target, range(3)).T
    A = np.random.default_rng(1).standard_normal((WIDTH, WIDTH))
    np.testing.assert_allclose(m2.retained_kl(A, population.sigma, delta), 1.0, rtol=1e-8)
    np.testing.assert_allclose(m2.retained_kl(A, 4.0 * population.sigma, delta), 0.25, rtol=1e-8)


def test_dropping_the_market_axis(population):
    market, residual = (m2.unit_targets(SEED, population, target, range(3)).T for target in m2.TARGETS)
    exact = population.vectors[:, 1:].T
    assert m2.retained_kl(exact, population.sigma, market).max() < 1e-12
    np.testing.assert_allclose(m2.retained_kl(exact, population.sigma, residual), 1.0)
    rows = population.returns(np.random.default_rng(2).standard_normal((400, WIDTH)))
    fitted = m2.fit_map(rows).whitener[1:]
    assert 0.0 < m2.retained_kl(fitted, population.sigma, market)[0] < 1.0
    assert m2.retained_kl(fitted, population.sigma, residual).max() < 1.0


def test_projection_with_a_full_covariance():
    A = np.array([[1.0, 0.0, 0.0], [1.0, 1.0, 0.0]])
    sigma, delta = np.diag([1.0, 3.0, 5.0]), np.array([[1.0], [2.0], [9.0]])
    # A sigma A' = [[1, 1], [1, 4]] and A delta = (1, 3), so the KL is 0.5 (4 - 6 + 9) / 3
    np.testing.assert_allclose(m2.retained_kl(A, sigma, delta), 7.0 / 6.0)


def test_streams_are_isolated_and_differ_from_m1():
    keys = product(m2.BACKGROUNDS, ("FIT", "DONOR", "CAL", "HOLD", "ALT"), (0, 1))
    draws = [m2.generator(SEED, *key).random() for key in keys]
    draws += [m1.generator(SEED, cohort, WIDTH, base, "BACKGROUND").random() for cohort in m1.COHORTS for base in (0, 1)]
    assert len(set(draws)) == len(draws)
    first, second = (m2.latent_path(SEED, "GARCH_T7", "CAL", 0, 5, 3) for _ in range(2))
    np.testing.assert_array_equal(first, second)


def test_scale_is_paired_and_the_shift_is_unscaled(population):
    noise = population.returns(np.random.default_rng(3).standard_normal((2, m2.LENGTH, WIDTH)))
    delta = m2.unit_targets(SEED, population, "RESIDUAL", range(2))
    clean, scaled = (m2.deliver(noise, stratum) for stratum in m2.STRATA)
    late = m2.ONSET - 1
    np.testing.assert_array_equal(clean, noise)
    np.testing.assert_array_equal(scaled[:, :late], clean[:, :late])
    np.testing.assert_array_equal(scaled[:, late:], 2.0 * clean[:, late:])
    for stratum, null in zip(m2.STRATA, (clean, scaled)):
        plus, minus = m2.deliver(noise, stratum, delta), m2.deliver(noise, stratum, -delta)
        np.testing.assert_array_equal(plus[:, :late], null[:, :late])
        np.testing.assert_allclose(plus[:, late:] - delta[:, None], null[:, late:], atol=1e-12)
        np.testing.assert_allclose(plus + minus, 2.0 * null, atol=1e-12)


def test_clean_and_composite_cutoffs():
    maxima = {"CLEAN": np.arange(39.0), "SCALE_X2": np.arange(39.0) + 10.0}
    cuts = {(r["calibration"], r["nominal_alpha"]): r for r in m2.calibrate(maxima)}
    assert {key: r["cutoff"] for key, r in cuts.items()} == {
        ("CLEAN", 0.025): 38.0, ("COMPOSITE", 0.025): 48.0, ("CLEAN", 0.05): 37.0, ("COMPOSITE", 0.05): 47.0}
    assert cuts["COMPOSITE", 0.05]["binding_stratum"] == "SCALE_X2"
    easy = m2.calibrate({"CLEAN": maxima["CLEAN"], "SCALE_X2": maxima["CLEAN"] - 10.0})
    assert all(r["cutoff"] == r["cutoff_clean"] and r["binding_stratum"] == "CLEAN" for r in easy)


def test_block_resample_keeps_whole_rows_in_circular_blocks():
    donor = np.arange(40.0)[:, None] * np.ones(3)
    path = m2.block_resample(donor, 50, np.random.default_rng(4))
    assert path.shape == (50, 3) and (path == path[:, :1]).all()
    inside = np.arange(1, 50) % m2.BLOCK_DAYS != 0
    assert (np.diff(path[:, 0])[inside] % 40 == 1).all()


def test_smoke_writes_aggregates_only(tmp_path):
    out = tmp_path / "run"
    args = ["--output", str(out), "--direction-family", "LR_JS", "--background", "GAUSSIAN", "--dimension", "20",
            "--n-cal", "2", "--n-hold", "2", "--n-alt", "1"]
    assert m2.main(args) == 0
    tables = {path.stem: pd.read_csv(path) for path in out.glob("*.csv")}
    assert set(tables) == {"RISK", "POWER", "PAIRED", "GEOMETRY", "COVARIANCE", "ALIGNMENT", "COST"}
    assert (len(tables["RISK"]), len(tables["POWER"])) == (80, 320)
    assert not tables["RISK"]["attainable"].any() and (tables["RISK"]["events"] == 0).all()
    full = tables["GEOMETRY"].query("geometry == 'FULL_PCA' and d == K")
    np.testing.assert_allclose(full["retained_fraction"], 1.0)
    assert json.loads((out / "DESIGN.json").read_text())["families"].keys() == {"LR_JS"}
