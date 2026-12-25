"""Stress transfer runner: pairing, stream isolation, lagged scales, physical covariance and a small CLI run."""
import json
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import pca_info_direction_transfer as m2
from experiments import pca_scale_invariant_run as c1
from experiments import pca_scale_invariant_stress as run

SEED, WIDTH, LATE, J = 7, 20, run.ONSET - 1, run.J_GRID[1]


@pytest.fixture(scope="module", params=run.BACKGROUNDS)
def cell(request):
    """Small-width setup of one background."""
    return run.make_stress(SEED, request.param, WIDTH)


def test_streams_use_a_reserved_namespace():
    """No stream repeats across backgrounds, roles and bases or equals an M2, C1 or C3 stream of the same seed."""
    assert run.NAMESPACE not in (m2.NAMESPACE, c1.NAMESPACE, c1.ANGULAR_NAMESPACE)
    roots = {name: run.root_seed(SEED, WIDTH, name) for name in run.BACKGROUNDS}
    keys = tuple(product(run.BACKGROUNDS, ("FIT", "DONOR", "CAL", "HOLD", "ALT"), range(2)))
    values = [m2.generator(seed, *key).random() for key in keys for seed in (roots[key[0]], SEED)]
    values += [m2.generator(seed, None, "TARGET", base).random() for seed in (*roots.values(), SEED) for base in (0, 1)]
    values += [c1.generator(SEED, namespace, WIDTH, role, "NOISE", base).random() for namespace, role, base
               in product((c1.NAMESPACE, c1.ANGULAR_NAMESPACE), c1.ANGULAR_ROLES, range(2))]
    assert len(set(values)) == len(values) == 96


def test_scenarios_share_noise_shifts_and_bases(cell):
    """Scaled scenarios are exact transforms of the clean pair and a base is the same in any batch."""
    single = run.noise_paths(cell, "ALT", (1,))
    noise = run.noise_paths(cell, "ALT", range(2))
    np.testing.assert_allclose(noise[1:], single, atol=1e-12)
    pair = np.concatenate([noise, noise])
    shifts = {name: run.signed_shifts(cell, range(2), J, name) for name in run.SCENARIOS}
    paths = {name: run.observed(cell, pair, run.SCENARIOS[name][0], delta) for name, delta in shifts.items()}
    np.testing.assert_array_equal(shifts["RAW_FIXED"], shifts["CLEAN"])
    for name, delta in shifts.items():
        scale = np.where(cell.scaled & (name != "CLEAN"), 2.0, 1.0)
        np.testing.assert_array_equal(delta[:2], -delta[2:])
        np.testing.assert_array_equal(paths[name][:, :LATE], pair[:, :LATE])
        np.testing.assert_allclose(paths[name][:, LATE:] - delta[:, None], scale * pair[:, LATE:], atol=1e-12)
    if cell.coordinate:
        assert cell.scaled.tolist() == [True] * 5 + [False] * 15
    else:
        np.testing.assert_allclose(paths["SNR_FIXED"][:, LATE:], 2.0 * paths["CLEAN"][:, LATE:], atol=1e-12)


def test_scales_use_strictly_earlier_rows():
    """A changed row keeps its own divisor and alters only later ones, in both normalizations."""
    rows, day = np.random.default_rng(1).standard_normal((2, 60, 3)), 40
    changed, fit = rows.copy(), np.array([1.0, 2.0, 3.0])
    changed[:, day] *= 5.0
    for normalize in (lambda X: run.coordinate_rms_rows(X, fit), lambda X: run.rolling_rms_rows(X, 2.0, floor=1e-6)[0]):
        before, after = normalize(rows), normalize(changed)
        np.testing.assert_allclose(after[:, :day], before[:, :day], rtol=1e-12)
        np.testing.assert_allclose(after[:, day], 5.0 * before[:, day], rtol=1e-12)
        assert (np.abs(after[:, day + 1]) < np.abs(before[:, day + 1])).all()
    padded = np.concatenate([np.tile(fit, (2, 22, 1)), rows[:, :10] ** 2], axis=1)
    expected = rows[:, 10] / np.sqrt(padded.mean(axis=1))
    np.testing.assert_allclose(run.coordinate_rms_rows(rows, fit)[:, 10], expected, rtol=1e-12)


def test_scores_are_causal_and_the_frozen_arm_is_unchanged(cell):
    """Later rows never change earlier scores and the frozen arm equals its C3 bank path."""
    noise = run.noise_paths(cell, "HOLD", range(2))
    changed, cut = noise.copy(), 200
    changed[:, cut:] = 3.0 - 2.0 * changed[:, cut:]
    before, after = (run.score(cell, X, "HOLD", []) for X in (noise, changed))
    assert [arm for _, arm in before] == list(cell.arms)
    for key, path in before.items():
        assert not path[:, :run.SCORE_START - 1].any()
        np.testing.assert_allclose(after[key][:, :cut], path[:, :cut], atol=1e-10)
        assert np.abs(after[key][:, cut:] - path[:, cut:]).max() > 1e-6
    Y = (noise - cell.fitted.center) @ cell.fitted.whitener.T
    expected = c1.spatial_members(Y)[run.FROZEN_ARM][-1]
    np.testing.assert_allclose(before[run.CENTER, run.FROZEN_ARM], expected, atol=1e-10)


def test_full_j_uses_the_physical_covariance(cell):
    """Full J is 0.5 d' (D Sigma D)^-1 d for the raw shift and equals the target for the matched shift."""
    raw, matched = (run.signed_shifts(cell, range(3), J, name) for name in ("RAW_FIXED", "SNR_FIXED"))
    scale = np.diag(np.where(cell.scaled, 2.0, 1.0))
    inverse = np.linalg.inv(scale @ cell.population.sigma @ scale)
    expected = [0.5 * delta @ inverse @ delta for delta in raw]
    np.testing.assert_allclose(run.full_j(cell, raw, "SCALE_X2"), expected, rtol=1e-8)
    np.testing.assert_allclose(run.full_j(cell, matched, "SCALE_X2"), J, rtol=1e-8)
    np.testing.assert_allclose(run.full_j(cell, raw, "CLEAN"), J, rtol=1e-8)
    if not cell.coordinate:
        np.testing.assert_allclose(expected, J / 4.0, rtol=1e-8)


def test_small_run_writes_separate_aggregates(tmp_path):
    """The CLI writes aggregates only, with composite cutoffs and population J apart from the outcomes."""
    out = tmp_path / "run"
    argv = ["--output", str(out), "--dimension", "20", "--n-cal", "39", "--n-hold", "3", "--n-alt", "2"]
    assert run.main(argv) == 0
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in out.glob("*.csv")}
    expected = dict(CALIBRATION=32, HOLD=64, OUTCOMES=144, PAIRED=168, POPULATION_J=15, FIT=3, COST=24)
    assert {name: len(table) for name, table in tables.items()} == expected
    cal, hold, outcomes, population = (tables[name] for name in ("CALIBRATION", "HOLD", "OUTCOMES", "POPULATION_J"))
    composite = cal[cal["calibration"] == "COMPOSITE"]
    assert (composite["cutoff"] == composite[["cutoff_clean", "cutoff_scale_x2"]].max(axis=1)).all()
    assert (hold["pre_onset_risk"] <= hold["by_day250_risk"]).all() and (hold["by_day250_risk"] <= hold["epoch_risk"]).all()
    assert (outcomes.filter(like="count_").sum(axis=1) == 4).all() and "exact_j" not in outcomes
    control = outcomes["background"] == "GAUSSIAN"
    assert set(outcomes.loc[control, "scenario"]) == {"CLEAN", "RAW_FIXED", run.MATCHED}
    assert set(outcomes.loc[~control, "scenario"]) == set(run.SCENARIOS)
    fixed = population[population["scenario"] != "RAW_FIXED"]
    np.testing.assert_allclose(fixed[["full_j_min", "full_j_max"]].to_numpy().T, [fixed["reference_j"]] * 2, rtol=1e-8)
    meta = json.loads((out / "DESIGN.json").read_text())
    assert meta["namespace"] == run.NAMESPACE and meta["data"]["dataset"] is None and meta["size_profile"] == "CUSTOM"
    with pytest.raises(SystemExit):
        run.main(argv)
