"""Sparse-dense check: one cutoff for every channel, causal soft member, fresh cohorts and untouched C4 defaults."""
import json
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import pca_joint_channel_run as joint
from experiments import pca_multiscale_run as run
from experiments.pca_info_direction import SCORE_START, predictable_direction
from experiments.pca_info_direction_run import LR_FAMILIES, WINDOWS
from experiments.pca_scale_invariant_run import STREAMS, generator

SEED = 7


@pytest.fixture(scope="module")
def cell():
    """Small factor setup in the C6 namespace."""
    return run.make_setup(SEED, run.NAMESPACE, "FACTOR", 20)


def test_extra_arm_pays_one_cutoff_for_all_channels(cell):
    """The extra cutoff is fitted on the three-channel maximum and a HOLD alarm is any channel above it."""
    assert run.MEMBERS[run.EXTRA] == ("PC1_ONLY", "RESIDUAL_RAW_LR_JS", "RESIDUAL_SOFT")
    tables, maxima = run.run_pilot(cell, 39, 24, 2), {}
    for role, n in (("CAL", 39), ("HOLD", 24)):
        channels = run.channel_paths(cell, joint.draws(cell, role, range(n))[0], role, [])
        maxima[role] = np.stack([joint.path_maxima(channels[name]) for name in run.MEMBERS[run.EXTRA]])
    cuts = {(row["arm"], row["nominal_alpha"]): row["cutoff"] for row in tables["CALIBRATION"]}
    events = {(row["arm"], row["nominal_alpha"]): row["epoch_events"] for row in tables["HOLD"]}
    assert len(cuts) == len(tables["CALIBRATION"]) == 6
    for record in joint.cut_records({"CLEAN": maxima["CAL"].max(axis=0)}):
        alpha = record["nominal_alpha"]
        assert cuts[run.EXTRA, alpha] == pytest.approx(record["cutoff"], rel=1e-9)
        assert cuts[run.EXTRA, alpha] >= cuts["JOINT_RAW", alpha]
        assert events[run.EXTRA, alpha] == (maxima["HOLD"] > record["cutoff"]).any(axis=0).sum()


def test_soft_member_never_reads_the_current_or_later_rows(cell):
    """Later rows never change earlier paths and the soft direction on a day ignores that day."""
    noise, _ = joint.draws(cell, "HOLD", range(2))
    changed, cut = noise.copy(), 200
    changed[:, cut:] = 3.0 - 2.0 * changed[:, cut:]
    before, after = (run.channel_paths(cell, X, "HOLD", []) for X in (noise, changed))
    for name, path in before.items():
        assert not path[:, :SCORE_START - 1].any()
        np.testing.assert_allclose(after[name][:, :cut], path[:, :cut], atol=1e-10)
    Y = ((noise - cell.fitted.center) @ cell.fitted.whitener.T)[..., 1:]
    flipped, spec = Y.copy(), dict(LR_FAMILIES[run.SOFT_FAMILY])
    flipped[:, cut] *= -1.0
    assert spec["estimator"] == "SOFT" and spec["multiplier"] == 1.0 and WINDOWS == (16, 32, 64, 128)
    for window in WINDOWS:
        left, right = (predictable_direction(rows, window, **spec) for rows in (Y, flipped))
        np.testing.assert_allclose(right[:, :cut + 1], left[:, :cut + 1], atol=1e-12)
        assert left.any()


def test_namespace_and_cohorts_are_fresh():
    """The reserved namespace and every role, stream and base have their own generator."""
    namespaces, roles = (run.NAMESPACE, *run.PRIOR_NAMESPACES), ("FIT", "CAL", "HOLD", "ALT")
    assert run.NAMESPACE == 0x534D and 0x5354 in run.PRIOR_NAMESPACES and len(set(namespaces)) == 6
    keys = tuple(product(namespaces, (run.WIDTH,), roles))
    values = [generator(SEED, *key, stream, base).random()
              for key in keys for stream in STREAMS for base in range(2)]
    values += [joint.diffuse_generator(SEED, *key, base).random() for key in keys for base in range(2)]
    assert len(set(values)) == len(values) == 144


def test_c4_usage_is_unchanged(cell):
    """C4 keeps its arms, contrasts, targets and attribution, and both runners share the same raw paths."""
    assert run.EXTRA not in joint.ARMS and run.EXTRA not in {arm for pair in joint.CONTRASTS for arm in pair}
    noise, _ = joint.draws(cell, "HOLD", range(2))
    old, new = (scorer(cell, noise, joint.DEFAULT_KIND, "HOLD", []) for scorer in (joint.score, run.score))
    assert old.keys() == joint.ARMS.keys()
    for arm in ("FULL_RAW_LR_JS", "JOINT_RAW"):
        np.testing.assert_allclose(new[arm], old[arm], atol=1e-10)
    cuts = {arm: [dict(cutoff=1.0)] for arm in old}
    hits, loadings = joint.alt_cohort(cell, joint.DEFAULT_KIND, 1, cuts, ("CLEAN",), [])
    assert tuple(loadings) == joint.TARGETS and {key[3] for key in hits} == set(joint.ARMS)
    assert {key[4] for key in hits if key[3] in joint.JOINTS} == {"DAY", "ATTRIBUTION", *joint.CHANNELS}


def test_small_run_writes_every_arm_and_paired_contrast(tmp_path):
    """The K97 run reports three arms on two targets of equal population J with every paired contrast."""
    out = tmp_path / "run"
    argv = ["--output", str(out), "--n-cal", "39", "--n-hold", "3", "--n-alt", "2"]
    assert run.main(argv) == 0
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in out.glob("*.csv")}
    expected = dict(CALIBRATION=6, HOLD=6, OUTCOMES=24, PAIRED=48, GEOMETRY=12, FITTED_SPARSITY=2)
    assert {name: len(tables[name]) for name in expected} == expected
    assert set(tables["OUTCOMES"]["arm"]) == set(run.MEMBERS) and (tables["OUTCOMES"]["K"] == run.WIDTH).all()
    full = tables["GEOMETRY"].query("channel == 'FULL'")
    np.testing.assert_allclose(full["projected_kl_mean"], full["j"], rtol=1e-8)
    axes = tables["FITTED_SPARSITY"].set_index("target")["fitted_effective_axes"]
    assert axes["SPARSE_RESIDUAL"] < axes["DIFFUSE_RESIDUAL"]
    meta = json.loads((out / "DESIGN.json").read_text())
    assert meta["namespace"] == run.NAMESPACE and "NOT AN IMPLEMENTATION OF OCD" in meta["label"]
    with pytest.raises(SystemExit):
        run.main(argv)
