"""IA-M1B runner: keyed streams, paired signed shifts, endpoint cap and a tiny end-to-end smoke run."""
import json
import math
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import pca_info_direction_run as run


def test_streams_are_separate_and_insensitive_to_batches():
    null = product(("DEV_NULL", "CAL", "HOLD"), run.DIMENSIONS, (None,), (None,))
    alt = product(("DEV_ALT", "ALT"), run.DIMENSIONS, run.DRIFTS, run.J_GRID)
    draws = [run.generator(7, cohort, K, base, stream, drift, j).random()
             for cohort, K, drift, j in (*null, *alt) for base in range(2) for stream in run.STREAMS]
    assert len(set(draws)) == len(draws) == 4 * (6 + 32)
    many, one = run.null_paths(7, "CAL", 20, range(3)), run.null_paths(7, "CAL", 20, (2,))
    for batch, single in zip(many, one):
        np.testing.assert_array_equal(batch[2:], single)


@pytest.mark.parametrize("drift, j", tuple(product(run.DRIFTS, run.J_GRID)))
def test_signed_pairs_share_noise_and_have_exact_energy(drift, j):
    paths, signed = run.alt_paths(7, "ALT", 20, drift, j, range(2))
    plus, minus, delta = paths[:2], paths[2:], math.sqrt(2 * j) * signed[:2]
    before = run.ONSET - 1
    np.testing.assert_array_equal(plus[:, :before], minus[:, :before])
    shift = plus[:, before:] - minus[:, before:]
    np.testing.assert_allclose(shift, np.broadcast_to(2 * delta[:, None], shift.shape), atol=1e-12)
    np.testing.assert_allclose(0.5 * np.sum(delta ** 2, axis=1), j, rtol=1e-12)
    axes = {"HEAD": range(5), "TAIL": range(15, 20)}.get(drift, range(20))
    for row in delta:
        support = np.flatnonzero(row)
        assert len(support) == (20 if drift == "DIFFUSE" else 5) and set(support) <= set(axes)


def test_first_strict_hit_and_endpoint_cap():
    category, loss = run.endpoint(np.array([-1, 65, 125, 126, 250, 251, 375]))
    assert category.tolist() == ["NONE", "PRE_ONSET", "PRE_ONSET", "USEFUL", "USEFUL", "LATE", "LATE"]
    assert loss.tolist() == [125, 125, 125, 1, run.LOSS_CAP, 125, 125]
    path = np.zeros((2, run.LENGTH))
    path[0, 64], path[1, 10] = 2.0, 5.0
    assert run.strict_first_hit(path, 1.0).tolist() == [65, -1]
    assert run.strict_first_hit(path, 2.0).tolist() == [-1, -1]
    assert run.strict_first_hit(path, math.inf).tolist() == [-1, -1]


def test_zero_estimate_metrics():
    signed, j = np.array([[1.0, 0.0]]), 0.05
    metrics = dict(zip(run.METRICS, run.direction_metrics(np.zeros((1, 1, 2)), signed, j)[0, 0]))
    assert metrics["mse"] == pytest.approx(2 * j) and metrics["drift_gain"] == pytest.approx(0.0, abs=1e-15)
    assert metrics["zero_fraction"] == 1 and metrics["nonzero_axes"] == metrics["projected_information_fraction"] == 0
    assert math.isnan(metrics["cosine"])


def test_small_run_exports_aggregates(tmp_path):
    out = tmp_path / "pilot"
    argv = ["--output", str(out), "--dimension", "20", "--n-cal", "2", "--n-hold", "2", "--n-alt", "1",
            "--n-dev-null", "2", "--n-dev-alt", "1"]
    assert run.main(argv) == 0
    names = ("DEV", "SELECTION", "CUTOFFS", "HOLD", "OUTCOMES", "PAIRED", "DIAGNOSTICS", "COST")
    tables = {name: pd.read_csv(out / f"{name}.csv") for name in names}
    assert {path.name for path in out.iterdir()} == {"DESIGN.json", *(f"{name}.csv" for name in names)}
    outcomes = tables["OUTCOMES"]
    assert np.isinf(tables["CUTOFFS"]["cutoff"]).all() and (outcomes["count_absent"] == outcomes["n_paths"]).all()
    assert (outcomes["capped_loss_estimate"] == run.LOSS_CAP).all()
    assert set(tables["PAIRED"]["arm"]) == set(run.DEPLOYABLE)
    assert tables["SELECTION"]["rank"].dropna().tolist() == [1, 2, 3, 4, 5]
    assert json.loads((out / "DESIGN.json").read_text())["size_profile"] == "CUSTOM"
    with pytest.raises(SystemExit):
        run.main(argv)
