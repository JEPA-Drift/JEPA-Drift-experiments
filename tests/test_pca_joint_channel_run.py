"""Joint channel runner: equal population J, causal channels, joint attribution, key separation and a small CLI run."""
import json
import math
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import pca_joint_channel_run as run
from experiments.pca_scale_invariant_run import generator, spatial_members

SEED, KIND = 7, run.DEFAULT_KIND


@pytest.fixture(scope="module", params=run.DIMENSIONS)
def cell(request):
    """Factor setup of one width in the C4 namespace."""
    return run.make_setup(SEED, run.NAMESPACE, "FACTOR", request.param)


def test_targets_have_equal_population_j_and_independent_supports(cell):
    """Every target attains the declared J and residual supports and signs vary by base in any batch."""
    _, sparse = run.draws(cell, "ALT", range(6))
    targets = run.target_loadings(cell, "ALT", range(6), sparse)
    for j, loading in product(run.J_GRID, targets.values()):
        delta = run.signed_shift(cell.population, loading, j, "CLEAN")
        kl = run.retained_kl(np.eye(cell.width), cell.population.sigma, delta.T)
        np.testing.assert_allclose(kl, j, rtol=1e-9)
    market = {target: float(np.mean(loading[:, 0] ** 2)) for target, loading in targets.items()}
    assert market == pytest.approx(dict(zip(run.TARGETS, (1.0, 0.0, 0.0, 0.5))))
    assert (np.count_nonzero(sparse, axis=1) == run.SUPPORT).all()
    assert len({tuple(np.flatnonzero(row)) for row in sparse}) == 6
    diffuse = targets["DIFFUSE_RESIDUAL"]
    assert len({tuple(row > 0.0) for row in diffuse}) == 6 and (diffuse[:, 1:] != 0.0).all()
    _, single = run.draws(cell, "ALT", (5,))
    for target, loading in run.target_loadings(cell, "ALT", (5,), single).items():
        np.testing.assert_array_equal(loading, targets[target][5:])


def test_joint_attribution_uses_the_first_strict_crossing():
    """The first strict crossing of the joint cutoff gives PC1, RESIDUAL, BOTH on a tie, or NO_ALARM."""
    pc1, residual = np.zeros((2, 4, run.LENGTH))
    pc1[0, 99:], residual[0, 119:] = 2.0, 3.0
    residual[1, 129:], pc1[1, 199:] = 2.0, 5.0
    pc1[2, 139:149], pc1[2, 149:], residual[2, 149:] = 1.0, 2.0, 4.0
    paths = {arm: path for channels in run.JOINTS.values() for arm, path in zip(channels, (pc1, residual))}
    paths.update({joint: np.maximum(pc1, residual) for joint in run.JOINTS})
    out = run.readings(paths, {arm: [dict(cutoff=1.0), dict(cutoff=math.inf)] for arm in paths})
    for joint in run.JOINTS:
        assert out[joint, "DAY"].tolist() == [[100, 130, 150, -1], [-1] * 4]
        names = [run.ATTRIBUTIONS[code] for code in out[joint, "ATTRIBUTION"][0]]
        assert names == ["PC1", "RESIDUAL", "BOTH", "NO_ALARM"] and not out[joint, "ATTRIBUTION"][1].any()
        assert out[joint, "PC1"][0].tolist() == [100, 200, 150, -1]
        assert out[joint, "RESIDUAL"][0].tolist() == [120, 130, 150, -1]


def test_joint_is_the_channel_maximum_and_keeps_the_full_radius(cell):
    """Joint paths are channel maxima, the full angular arm is the C3 bank and PC1 keeps its angular magnitude."""
    noise, _ = run.draws(cell, "HOLD", range(2))
    center, whitener = cell.fitted.center, cell.fitted.whitener
    Y = (noise - center) @ whitener.T
    stretched = np.concatenate([Y[..., :1], 2.0 * Y[..., 1:]], axis=-1) @ np.linalg.inv(whitener.T) + center
    paths, other = (run.score(cell, X, KIND, "HOLD", []) for X in (noise, stretched))
    assert paths.keys() == run.ARMS.keys()
    for joint, channels in run.JOINTS.items():
        np.testing.assert_array_equal(paths[joint], np.maximum(*(paths[arm] for arm in channels)))
    np.testing.assert_allclose(paths["FULL_ANGULAR"], spatial_members(Y)[KIND][-1], atol=1e-10)
    np.testing.assert_allclose(other["PC1_ONLY"], paths["PC1_ONLY"], atol=1e-8)
    assert np.abs(other["PC1_ANGULAR"] - paths["PC1_ANGULAR"]).max() > 1e-6


@pytest.mark.parametrize("kind", run.KINDS)
def test_scores_are_causal_without_same_day_updates(cell, kind):
    """Later rows never change earlier paths and the scalar angular direction on a day ignores that day."""
    noise, _ = run.draws(cell, "HOLD", range(2))
    changed, cut = noise.copy(), 200
    changed[:, cut:] = 3.0 - 2.0 * changed[:, cut:]
    before, after = (run.score(cell, X, kind, "HOLD", []) for X in (noise, changed))
    for arm, path in before.items():
        assert not path[:, :run.SCORE_START - 1].any()
        np.testing.assert_allclose(after[arm][:, :cut], path[:, :cut], atol=1e-10)
    Z = run.spatial_rows((noise - cell.fitted.center) @ cell.fitted.whitener.T)[..., :1]
    flipped = Z.copy()
    flipped[:, cut] *= -1.0
    for window in run.WINDOWS:
        (left, gain), (right, loss) = (run._window(rows, window) for rows in (Z, flipped))
        for name in ("JS", "MEAN"):
            np.testing.assert_allclose(right[name][:, :cut + 1], left[name][:, :cut + 1], atol=1e-12)
        theta = left["JS"][:, cut, 0]
        total = gain["SPATIAL_JS_GAUSS"][:, cut] + loss["SPATIAL_JS_GAUSS"][:, cut]
        np.testing.assert_allclose(total, -theta ** 2, atol=1e-12)


def test_namespaces_and_cohorts_are_disjoint():
    """Every namespace, role, stream and base has its own generator, including the diffuse signs."""
    namespaces, roles = (run.NAMESPACE, *run.PRIOR_NAMESPACES), ("FIT", "CAL", "HOLD", "ALT")
    assert len(set(namespaces)) == 4
    keys = tuple(product(namespaces, run.DIMENSIONS, roles))
    values = [generator(SEED, *key, stream, base).random()
              for key in keys for stream in run.STREAMS for base in range(2)]
    values += [run.diffuse_generator(SEED, *key, base).random() for key in keys for base in range(2)]
    assert len(set(values)) == len(values) == 192


@pytest.mark.parametrize("mode", tuple(run.MODES))
def test_small_run_reports_attribution_and_shared_cutoffs(tmp_path, mode):
    """Both modes write aggregates with one cutoff per arm and attribution counts that match the joint alarms."""
    out = tmp_path / "run"
    argv = ["--output", str(out), "--mode", mode, "--dimension", "20", "--angular-kind", "SPATIAL_JS_SYM"]
    assert run.main([*argv, "--n-cal", "39", "--n-hold", "3", "--n-alt", "2"]) == 0
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in out.glob("*.csv")}
    expected = (dict(CALIBRATION=16, HOLD=16, OUTCOMES=128, PAIRED=96, ATTRIBUTION=36, GEOMETRY=24, LOCAL_FISHER=12)
                if mode == "clean" else
                dict(CALIBRATION=32, HOLD=64, OUTCOMES=768, PAIRED=576, ATTRIBUTION=208, GEOMETRY=72, LOCAL_FISHER=12))
    assert {name: len(tables[name]) for name in expected} == expected
    cal, outcomes = tables["CALIBRATION"], tables["OUTCOMES"]
    keys = ["arm", "calibration", "nominal_alpha"]
    shared = outcomes.merge(cal[[*keys, "cutoff"]], on=keys, suffixes=("", "_cal"))
    assert len(shared) == len(outcomes) and (shared["cutoff"] == shared["cutoff_cal"]).all()
    if mode == "clean-scale":
        composite = cal[cal["calibration"] == "COMPOSITE"]
        assert (composite["cutoff"] == composite[["cutoff_clean", "cutoff_scale_x2"]].max(axis=1)).all()
    alt = tables["ATTRIBUTION"].query("cohort == 'ALT'").merge(
        outcomes, on=[*keys, "target", "j", "scenario"], suffixes=("", "_out"))
    codes = [f"attributed_{name.lower()}" for name in run.ATTRIBUTIONS]
    assert (alt[codes].sum(axis=1) == 4).all() and (alt["attributed_no_alarm"] == alt["count_absent"]).all()
    geometry = tables["GEOMETRY"]
    full = geometry[geometry["channel"] == "FULL"]
    np.testing.assert_allclose(full["projected_kl_mean"], full["population_j"], rtol=1e-8)
    assert (geometry["projected_kl_max"] <= geometry["population_j"] * (1.0 + 1e-8)).all()
    meta = json.loads((out / "DESIGN.json").read_text())
    assert meta["angular"]["kind_source"] == "CLI" and meta["mode"] == mode and meta["size_profile"] == "CUSTOM"
    with pytest.raises(SystemExit):
        run.main(argv)
