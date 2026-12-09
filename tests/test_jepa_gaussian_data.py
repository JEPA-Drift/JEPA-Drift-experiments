import hashlib
import json
import math
import struct
from pathlib import Path

import numpy as np
import pytest

from experiments import jepa_gaussian_data as jgd
from experiments import pca_drift_benchmark as pdb
from experiments import pca_info_online as pio

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "pca_info_online.yaml"
SEED = 2026120902
MODE = "qualification"
ALT_ROLES = ("DEV_ALT", "ALT")
SPECTRUM = {"lambda_1": 16.0, "floor": 0.05, "scale": 6.0, "decay": 8.0}
FRAME_SHA = {32: "a52eb72a8753bf46d922354b64c69eb6e800958a5763ed13ef2ba8ccb2bb3756",
             239: "cbe0f304f39bbd2b880ba49023878e417c80807d150539170c4cda39cbf2c7a1"}
SUPPORTS = {"F0_ISOTROPIC_RESIDUAL": tuple(range(2, 22)), "F1_TAIL_RESIDUAL": (18, 19, 20, 21),
            "F2_STRUCTURED_RESIDUAL": (3, 9, 17, 21), "F_HEAD_RESIDUAL": (2, 3, 4, 5)}
SAMPLE_ROWS = 4000


def covariance(frame):
    V, lam = frame
    return (V * lam) @ V.T


def whiten(X, cov):
    return np.linalg.solve(np.linalg.cholesky(cov), np.atleast_2d(X).T).T


def assert_white(Z):
    n = Z.shape[0]
    C = np.cov(Z, rowvar=False)
    off = C - np.diag(np.diag(C))
    assert np.abs(Z.mean(axis=0)).max() < 5 / math.sqrt(n)
    assert np.abs(np.diag(C) - 1).max() < 5 * math.sqrt(2 / n)
    assert np.abs(off).max() < 5 / math.sqrt(n)


def standardized_coordinates(frame, delta):
    V, lam = frame
    return (V.T @ delta) / np.sqrt(lam)


def draw(frame, rows, role="REP_TRAIN", **kwargs):
    return jgd.draw_path(frame, rows, seed=SEED, mode=MODE, role=role, **kwargs)


def test_constants_follow_the_specification():
    assert type(jgd.FAMILIES) is tuple
    assert jgd.FAMILIES == tuple(SUPPORTS)
    assert jgd.ROLES == ("REP_TRAIN", "REP_VALID", "READOUT_FIT", "DEV_NULL", "DEV_ALT", "CAL", "HOLD_NULL", "ALT")
    assert jgd.MODES == ("qualification", "profile", "pilot")
    assert jgd.NAMESPACE == 0x4A455041
    assert jgd.MAX_ROWS >= SAMPLE_ROWS


@pytest.mark.parametrize("n", [32, 239])
def test_population_is_the_legacy_frame_and_spectrum(n):
    V, lam = jgd.population(n)
    expected = [SPECTRUM["lambda_1"]] + [SPECTRUM["floor"] + SPECTRUM["scale"] * math.exp(-(k - 2) / SPECTRUM["decay"])
                                         for k in range(2, n + 1)]
    assert V.shape == (n, n) and lam.shape == (n,)
    assert V.dtype == np.float64 and lam.dtype == np.float64
    np.testing.assert_array_equal(lam, np.array(expected))
    np.testing.assert_allclose(V[:, 0], 1 / math.sqrt(n), rtol=0, atol=1e-12)
    np.testing.assert_allclose(V.T @ V, np.eye(n), rtol=0, atol=1e-12)
    legacy_V, legacy_lam = pio.population_frame(pio.load_config(CONFIG), "pilot", n)
    np.testing.assert_array_equal(V, legacy_V)
    np.testing.assert_array_equal(lam, legacy_lam)
    assert pdb.array_sha256(V, lam) == FRAME_SHA[n]


def test_population_is_memoized_and_read_only():
    V, lam = jgd.population(32)
    assert jgd.population(32)[0] is V
    assert not V.flags.writeable and not lam.flags.writeable
    with pytest.raises(ValueError):
        V[0, 0] = 0.0
    with pytest.raises(ValueError):
        V.setflags(write=True)


@pytest.mark.parametrize("n", [31, 0, True, 32.0, "32", None])
def test_population_rejects_sizes_outside_scope(n):
    with pytest.raises(ValueError):
        jgd.population(n)


def test_null_rows_are_independent_draws_with_the_population_covariance():
    frame = jgd.population(32)
    sigma = covariance(frame)
    X, delta = draw(frame, SAMPLE_ROWS, path_id=7)
    assert delta is None
    assert X.shape == (SAMPLE_ROWS, 32) and X.dtype == np.float64 and np.isfinite(X).all()
    assert_white(whiten(X, sigma))
    assert np.abs((whiten(X[1:], sigma) * whiten(X[:-1], sigma)).mean(axis=0)).max() < 5 / math.sqrt(SAMPLE_ROWS)


def test_alternative_rows_are_population_rows_shifted_by_delta():
    frame = jgd.population(32)
    sigma = covariance(frame)
    X, delta = draw(frame, SAMPLE_ROWS, role="ALT", family="F0_ISOTROPIC_RESIDUAL", path_id=7)
    assert X.shape == (SAMPLE_ROWS, 32) and X.dtype == np.float64 and np.isfinite(X).all()
    assert_white(whiten(X - delta, sigma))
    np.testing.assert_allclose(whiten(X, sigma).mean(axis=0), whiten(delta, sigma)[0],
                               rtol=0, atol=5 / math.sqrt(SAMPLE_ROWS))


def test_no_coupling_rows_keep_the_factor_and_the_residual_variances():
    frame = jgd.population(32)
    V, lam = frame
    sigma = covariance(frame)
    factor = lam[0] * np.outer(V[:, 0], V[:, 0])
    target = factor + np.diag(np.diag(sigma - factor))
    assert np.abs(sigma - target).max() > 0.1
    X = jgd.no_coupling_rows(frame, SAMPLE_ROWS, seed=SEED, mode=MODE, role="REP_TRAIN")
    assert X.shape == (SAMPLE_ROWS, 32) and X.dtype == np.float64 and np.isfinite(X).all()
    assert_white(whiten(X, target))


@pytest.mark.parametrize("n", [32, 239])
@pytest.mark.parametrize("family", list(SUPPORTS))
def test_alternative_shift_has_its_population_support_and_a_quarter_nat(n, family):
    frame = jgd.population(n)
    sigma = covariance(frame)
    support = np.array(SUPPORTS[family]) - 1
    outside = np.setdiff1d(np.arange(n), support)
    signs = set()
    for path_id in range(8):
        _, delta = draw(frame, 1, role="ALT", family=family, path_id=path_id)
        assert delta.shape == (n,) and delta.dtype == np.float64 and np.isfinite(delta).all()
        assert 0.5 * delta @ np.linalg.solve(sigma, delta) == pytest.approx(0.25, rel=1e-9)
        b = standardized_coordinates(frame, delta)
        np.testing.assert_allclose(b[outside], 0.0, rtol=0, atol=1e-10)
        assert (np.abs(b[support]) > 1e-10).all()
        if family == "F0_ISOTROPIC_RESIDUAL":
            assert np.linalg.norm(b[support]) == pytest.approx(math.sqrt(0.5), rel=1e-9)
        else:
            np.testing.assert_allclose(np.abs(b[support]), math.sqrt(0.5 / 4), rtol=1e-9, atol=0)
        signs.add(tuple(np.sign(b[support])))
    assert len(signs) > 1


@pytest.mark.parametrize("n", [32, 239])
@pytest.mark.parametrize("family", ["F1_TAIL_RESIDUAL", "F2_STRUCTURED_RESIDUAL", "F_HEAD_RESIDUAL"])
def test_sign_families_match_the_legacy_drift_kernel_bitwise(n, family):
    frame = jgd.population(n)
    V, lam = frame
    _, delta = draw(frame, 1, role="DEV_ALT", family=family, path_id=3)
    signs = np.sign(standardized_coordinates(frame, delta)[np.array(SUPPORTS[family]) - 1])
    legacy = pio.population_drift(V, lam, "RESIDUAL", list(range(2, 22)), family, 0.25, signs[None, :])
    np.testing.assert_array_equal(delta, legacy["delta"][0])


def test_shift_is_persistent_from_the_one_based_onset():
    frame = jgd.population(32)
    keys = {"role": "ALT", "family": "F2_STRUCTURED_RESIDUAL", "path_id": 4}
    X1, d1 = draw(frame, 12, tau=1, **keys)
    X5, d5 = draw(frame, 12, tau=5, **keys)
    X12, d12 = draw(frame, 12, tau=12, **keys)
    short, d_short = draw(frame, 3, tau=2, **keys)
    for other in (d5, d12, d_short):
        np.testing.assert_array_equal(other, d1)
    np.testing.assert_array_equal(X5[:4], X12[:4])
    np.testing.assert_array_equal(X5[4:], X1[4:])
    np.testing.assert_array_equal(X12[11:], X1[11:])
    np.testing.assert_allclose(X1[:11] - X12[:11], np.broadcast_to(d1, (11, 32)), rtol=0, atol=1e-12)
    np.testing.assert_allclose(short[:1], X12[:1], rtol=0, atol=1e-12)
    np.testing.assert_allclose(short[1:], X1[1:3], rtol=0, atol=1e-12)


def test_inject_adds_the_shift_from_the_onset_without_mutating_its_input():
    X = np.arange(12.0).reshape(4, 3)
    shifted = jgd.inject(X, np.array([0.5, -1.0, 2.0]), 3)
    assert shifted.dtype == np.float64
    np.testing.assert_array_equal(shifted, [[0, 1, 2], [3, 4, 5], [6.5, 6, 10], [9.5, 9, 13]])
    np.testing.assert_array_equal(X, np.arange(12.0).reshape(4, 3))


@pytest.mark.parametrize("X, delta, tau", [
    (np.zeros((4, 3)), np.zeros(2), 1),
    (np.zeros(3), np.zeros(3), 1),
    (np.zeros((0, 3)), np.zeros(3), 1),
    (np.zeros((4, 3)), np.zeros(3), 0),
    (np.zeros((4, 3)), np.zeros(3), 5),
    (np.zeros((4, 3)), np.zeros(3), True),
    (np.zeros((4, 3)), np.zeros(3), 2.0),
    (np.full((4, 3), np.nan), np.zeros(3), 1),
    (np.zeros((4, 3)), np.array([0.0, np.inf, 0.0]), 1),
    (np.zeros((4, 3)), None, 1),
    (np.zeros((4, 3), dtype=bool), np.zeros(3), 1),
    (np.full((4, 3), 1.7e308), np.full(3, 1.7e308), 1),
])
def test_inject_rejects_invalid_arguments(X, delta, tau):
    with pytest.raises(ValueError):
        jgd.inject(X, delta, tau)


@pytest.mark.parametrize("changes", [
    {"mode": "smoke"}, {"mode": "PILOT"}, {"role": "CAL_NULL"}, {"role": "ALT"}, {"role": "DEV_ALT"},
    {"family": "F1_TAIL_RESIDUAL"}, {"role": "ALT", "family": "F3_MARKET"}, {"rows": 0}, {"rows": True},
    {"rows": 2.0}, {"rows": jgd.MAX_ROWS + 1}, {"tau": 0}, {"tau": 9}, {"tau": True}, {"path_id": -1},
    {"path_id": 2 ** 32}, {"path_id": True}, {"fit_id": -1}, {"fit_id": 1.0}, {"seed": -1}, {"seed": 2 ** 32},
    {"seed": True}, {"seed": "1"},
])
def test_draw_path_rejects_invalid_arguments(changes):
    arguments = {"rows": 8, "seed": SEED, "mode": MODE, "role": "REP_TRAIN", "path_id": 0, "family": None,
                 "fit_id": 0, "tau": 1} | changes
    rows = arguments.pop("rows")
    with pytest.raises(ValueError):
        jgd.draw_path(jgd.population(32), rows, **arguments)


@pytest.mark.parametrize("changes", [
    {"role": "ALT"}, {"role": "DEV_ALT"}, {"role": "CAL_NULL"}, {"mode": "smoke"}, {"rows": 0},
    {"rows": jgd.MAX_ROWS + 1}, {"path_id": -1}, {"fit_id": 2 ** 32}, {"seed": True},
])
def test_no_coupling_rows_reject_invalid_arguments(changes):
    arguments = {"rows": 8, "seed": SEED, "mode": MODE, "role": "REP_TRAIN", "path_id": 0, "fit_id": 0} | changes
    rows = arguments.pop("rows")
    with pytest.raises(ValueError):
        jgd.no_coupling_rows(jgd.population(32), rows, **arguments)


@pytest.mark.parametrize("frame", [
    None, (np.eye(32),), [np.eye(32), np.ones(32)], (np.eye(32), np.ones(31)), (np.eye(31), np.ones(31)),
    (np.eye(32, dtype=np.float32), np.ones(32)), (np.eye(32), np.ones(32, dtype=int)),
    (np.eye(32), np.full(32, -1.0)), (np.full((32, 32), np.nan), np.ones(32)),
])
@pytest.mark.parametrize("function", ["draw_path", "no_coupling_rows"])
def test_generators_reject_a_frame_that_is_not_a_population_pair(function, frame):
    with pytest.raises(ValueError):
        getattr(jgd, function)(frame, 4, seed=SEED, mode=MODE, role="REP_TRAIN")


def test_n239_draws_have_shape_and_bit_parity():
    frame = jgd.population(239)
    for role, family in (("REP_TRAIN", None), ("ALT", "F0_ISOTROPIC_RESIDUAL")):
        X, delta = draw(frame, 4, role=role, family=family, path_id=2)
        again, delta_again = draw(frame, 4, role=role, family=family, path_id=2)
        prefix, _ = draw(frame, 2, role=role, family=family, path_id=2)
        assert X.shape == (4, 239) and X.dtype == np.float64 and np.isfinite(X).all()
        np.testing.assert_array_equal(X, again)
        np.testing.assert_allclose(prefix, X[:2], rtol=0, atol=1e-12)
        assert (delta is None) == (family is None)
        if delta is not None:
            assert delta.shape == (239,) and delta.dtype == np.float64
            np.testing.assert_array_equal(delta, delta_again)
    control = jgd.no_coupling_rows(frame, 4, seed=SEED, mode="profile", role="CAL")
    assert control.shape == (4, 239) and control.dtype == np.float64 and np.isfinite(control).all()
    np.testing.assert_array_equal(control, jgd.no_coupling_rows(frame, 4, seed=SEED, mode="profile", role="CAL"))
    np.testing.assert_allclose(jgd.no_coupling_rows(frame, 2, seed=SEED, mode="profile", role="CAL"), control[:2],
                               rtol=0, atol=1e-12)


def test_draws_depend_only_on_their_key_not_on_call_order():
    frame = jgd.population(32)
    keys = [{"role": role, "family": family, "path_id": path_id, "fit_id": fit_id}
            for role, family in (("CAL", None), ("ALT", "F1_TAIL_RESIDUAL"))
            for path_id in range(3) for fit_id in (0, 1)]
    forward = [draw(frame, 6, **key) for key in keys]
    for index in (7, 2, 11, 0, 5, 9, 1, 10, 3, 8, 6, 4):
        jgd.no_coupling_rows(frame, 3, seed=SEED, mode=MODE, role="CAL", path_id=index)
        X, delta = draw(frame, 6, **keys[index])
        np.testing.assert_array_equal(X, forward[index][0])
        if delta is None:
            assert forward[index][1] is None
        else:
            np.testing.assert_array_equal(delta, forward[index][1])


def test_every_key_component_selects_an_independent_draw():
    frame = jgd.population(32)
    rows, shifts = set(), set()
    row_count = shift_count = 0
    for mode in jgd.MODES:
        for role in jgd.ROLES:
            for family in (SUPPORTS if role in ALT_ROLES else (None,)):
                for fit_id in (0, 1):
                    for path_id in (0, 1):
                        X, delta = jgd.draw_path(frame, 2, seed=SEED, mode=mode, role=role, family=family,
                                                 fit_id=fit_id, path_id=path_id)
                        rows.add(X.tobytes())
                        row_count += 1
                        if family == "F0_ISOTROPIC_RESIDUAL":
                            shifts.add(delta.tobytes())
                            shift_count += 1
                        if delta is None:
                            rows.add(jgd.no_coupling_rows(frame, 2, seed=SEED, mode=mode, role=role,
                                                          fit_id=fit_id, path_id=path_id).tobytes())
                            row_count += 1
    rows.add(jgd.draw_path(frame, 2, seed=SEED + 1, mode=MODE, role="REP_TRAIN")[0].tobytes())
    row_count += 1
    assert len(rows) == row_count
    assert len(shifts) == shift_count


def test_path_and_shift_streams_are_separate():
    frame = jgd.population(32)
    X, delta = draw(frame, 2, role="ALT", family="F0_ISOTROPIC_RESIDUAL", tau=2)
    g = standardized_coordinates(frame, X[0])
    b = standardized_coordinates(frame, delta)[1:21]
    for window in (g[:20], g[1:21]):
        assert abs(window @ b) / (np.linalg.norm(window) * np.linalg.norm(b)) < 0.99


def test_seed_words_hash_the_typed_canonical_key_under_the_namespace():
    words = jgd.seed_words(SEED, "pilot", "path", "ALT", 3)
    payload = json.dumps([0x4A455041, SEED, "pilot", "path", "ALT", 3], separators=(",", ":"))
    assert words == [0x4A455041, SEED, *struct.unpack("<8I", hashlib.sha256(payload.encode()).digest())]
    assert all(type(word) is int and 0 <= word < 2 ** 32 for word in words)
    assert jgd.seed_words(SEED, "a", 1) != jgd.seed_words(SEED, "a", "1")
    assert jgd.seed_words(SEED, "ab") != jgd.seed_words(SEED, "a", "b")
    assert jgd.seed_words(SEED, "a", "b") != jgd.seed_words(SEED, "b", "a")
    assert jgd.seed_words(SEED + 1, "a")[2:] != jgd.seed_words(SEED, "a")[2:]
    assert jgd.seed_words(SEED, 2 ** 32 - 1)[:2] == [0x4A455041, SEED]


@pytest.mark.parametrize("seed, parts", [
    (-1, ("a",)), (2 ** 32, ()), (True, ()), (1.0, ()), (SEED, (-1,)), (SEED, (2 ** 32,)), (SEED, (True,)),
    (SEED, (1.0,)), (SEED, (None,)), (SEED, ("",)), (SEED, (("a",),)),
])
def test_seed_words_reject_untyped_or_out_of_range_parts(seed, parts):
    with pytest.raises(ValueError):
        jgd.seed_words(seed, *parts)
