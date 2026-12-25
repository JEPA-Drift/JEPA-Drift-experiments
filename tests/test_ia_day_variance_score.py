"""R1 variance-aware score: strictly past states, the exact identity anchor, a privileged oracle and a gated run."""
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_variance_score as run
from experiments.ia_day_score_risk import linear_moments

SEED, BASES, K = 7, range(2), run.K20
CELLS, SMALL = run.declared_laws(K), ["--n-cal", "20", "--n-hold", "4", "--n-alt", "4"]
BANNED = {"evidence", "likelihood", "martingale", "mgf", "arl", "eprocess", "evalue", "guarantee"}


@pytest.fixture(scope="module")
def inputs():
    """Small-width worlds and their fitted operators."""
    return run.make_inputs(SEED, K)


@pytest.fixture(scope="module")
def outputs(tmp_path_factory):
    """(directory, {table: frame}) of one tiny complete run."""
    output = tmp_path_factory.mktemp("variance_score") / "run"
    assert run.main(["--output", str(output), "--seed", str(SEED), *SMALL]) == 0
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in output.glob("*.csv")}
    return output, tables


def delivered(inputs, stratum, role):
    """(operators, raw rows, law) of one stratum on the test bases."""
    (worlds, operators), key = inputs, run.STRATA[stratum]
    return operators[key[0]], *run.deliver_law(worlds[key[0]], CELLS[key], role, BASES)


def transformed(operators, raw):
    """(post-RMS rows Y, divisors) of raw rows."""
    return operators.transform(run.OPERATOR, operators.fit.canonical(raw))


def states(operators, raw):
    """((covariance, intensity, theta, tilt), path) of the variance-aware arm, each with paths first."""
    Y, _ = transformed(operators, raw)
    covariance, intensity = map(np.stack, zip(*(run.past_covariance(rows) for rows in Y)))
    pairs = (run.direction(*item) for item in zip(run.window_means(Y), covariance))
    return (covariance, intensity, *map(np.stack, zip(*pairs))), run.variance_path(Y)[0]


def test_states_use_strictly_past_rows_only(inputs):
    """Rows changed from day t on leave every state through day t and the path before day t; day t + 1 moves."""
    operators, raw, _ = delivered(inputs, "QUARTER_X2", "HOLD")
    cut, changed = 150, raw.copy()
    changed[:, cut:] = 200.0 - 2.0 * changed[:, cut:]
    (before, path), (after, moved) = (states(operators, rows) for rows in (raw, changed))
    following = cut - run.BURN + 1
    for own, other in zip(before, after):
        np.testing.assert_allclose(other[:, :following], own[:, :following], atol=1e-12)
        assert np.abs(other[:, following] - own[:, following]).max() > 1e-6
    np.testing.assert_allclose(moved[:, :cut], path[:, :cut], atol=1e-12)
    assert np.abs(moved[:, cut:] - path[:, cut:]).max() > 1e-6


def test_past_covariance_follows_the_declared_formula():
    """One day equals the explicit sums over its 64 earlier rows, and noise above the distance gives I exactly."""
    rows, day = np.random.default_rng(3).standard_normal((200, K)) * np.linspace(0.5, 2.0, K), 130
    covariance, intensity = run.past_covariance(rows)
    past = rows[day - 64:day]
    products = past[:, :, None] * past[:, None, :]
    second = products.mean(axis=0)
    noise, distance = np.sum((products - second) ** 2) / 64 ** 2, np.sum((second - np.eye(K)) ** 2)
    expected = max(1.0 / 64.0, min(noise, distance) / distance)
    assert 1.0 / 64.0 < expected < 1.0
    assert intensity[day - run.BURN] == pytest.approx(expected, rel=1e-10)
    np.testing.assert_allclose(
        covariance[day - run.BURN], expected * np.eye(K) + (1.0 - expected) * second, atol=1e-10)
    spike = np.zeros((66, K))
    spike[10] = 8.0
    covariance, intensity = run.past_covariance(spike)
    np.testing.assert_array_equal(intensity, 1.0)
    np.testing.assert_array_equal(covariance, np.tile(np.eye(K), (2, 1, 1)))
    assert np.linalg.eigvalsh(run.past_covariance(np.zeros((66, K)))[0]).min() > 0.0


def test_identity_covariance_gives_the_anchor_exactly(inputs, monkeypatch):
    """With full shrinkage the arm is bit for bit the frozen RMS / LR-JS anchor; without it the two differ."""
    operators, raw, law = delivered(inputs, "QUARTER_X2", "ALT")
    free, _ = run.score(operators, raw, law, "ALT", [])
    assert np.abs(free[run.VARIANCE] - free[run.ANCHOR]).max() > 1e-3

    def identity(rows):
        days = len(rows) - run.BURN
        return np.tile(np.eye(K), (days, 1, 1)), np.ones(days)

    monkeypatch.setattr(run, "past_covariance", identity)
    paths, _ = run.score(operators, raw, law, "ALT", [])
    assert paths[run.ANCHOR].max() > 0.0
    np.testing.assert_array_equal(paths[run.VARIANCE], paths[run.ANCHOR])
    frozen = operators.path(run.OPERATOR, operators.fit.canonical(raw), operators.fit)
    np.testing.assert_array_equal(paths[run.ANCHOR], frozen)


def test_fixed_covariance_is_the_anchor_on_whitened_rows():
    """Under a constant C the bank equals LR-JS on C^-1/2 Y, so direction and normalization share one metric."""
    rng = np.random.default_rng(5)
    white = rng.standard_normal((2, 375, K)) + 0.2
    root = np.linalg.cholesky(np.cov(rng.standard_normal((60, K)), rowvar=False))
    covariance = np.tile(root @ root.T, (375 - run.BURN, 1, 1))
    path = run.covariance_path(white @ root.T, [covariance] * 2)
    np.testing.assert_allclose(path, run.KERNELS["RAW_LR_JS"](white), rtol=1e-8, atol=1e-8)
    assert path.max() > 1.0


def test_neutral_zero_direction_gives_a_zero_increment():
    """Zero past means, or means fully shrunk by the JS factor, score zero whatever the day's row."""
    rows = np.random.default_rng(9).standard_normal((100, K))
    covariance, _ = run.past_covariance(rows)
    for level in (0.0, 1e-3):
        means = np.full((len(covariance), len(run.WINDOWS), K), level)
        theta, tilt = run.direction(means, covariance)
        assert not theta.any() and not tilt.any()
        assert not run.working_increments(1e6 * rows[run.BURN:], theta, tilt).any()


def test_oracle_is_privileged_and_alone_reads_the_law(inputs):
    """Its covariance reproduces the R0 conditional variances; changing the law moves no deployable path."""
    assert {arm for arm in run.ARMS if run.labels(arm)["privileged"]} == {run.ORACLE}
    assert not run.labels(run.ORACLE)["deployable"] and run.labels(run.VARIANCE)["deployable"]
    for stratum in ("QUARTER_X2", "GARCH_T7_CLEAN"):
        operators, raw, law = delivered(inputs, stratum, "HOLD")
        _, divisors = transformed(operators, raw)
        theta = np.random.default_rng(1).standard_normal(raw.shape)
        variance = linear_moments(theta, operators, divisors, law)[2]
        for path in BASES:
            a, covariance = theta[path, run.BURN:], run.conditional_covariance(operators, divisors, law, path)
            own = np.einsum("dk,dkl,dl->d", a, covariance, a)
            np.testing.assert_allclose(own, variance[path, run.BURN:], rtol=1e-9)
        paths, _ = run.score(operators, raw, law, "HOLD", [])
        other, _ = run.score(operators, raw, replace(law, scale=2.0 * law.scale), "HOLD", [])
        for arm in (run.ANCHOR, run.VARIANCE):
            np.testing.assert_array_equal(other[arm], paths[arm])
        assert np.abs(other[run.ORACLE] - paths[run.ORACLE]).max() > 1e-6


def key_names(item):
    """Every key of a nested JSON object."""
    if isinstance(item, dict):
        return set(item).union(*map(key_names, item.values()))
    return set().union(*map(key_names, item)) if isinstance(item, list) else set()


def test_run_writes_composite_cutoffs_and_paired_aggregates(outputs):
    """The tables have one cutoff per arm and alpha, mean paired differences and no evidence-guarantee field."""
    output, tables = outputs
    expected = dict(PROFILE=1, CALIBRATION=9, HOLD=27, OUTCOMES=27, PAIRED=162, STATE=48, COST=9)
    assert {name: len(table) for name, table in tables.items()} == expected
    cal = tables["CALIBRATION"]
    strata = cal[[f"cutoff_{stratum.lower()}" for stratum in run.STRATA]]
    np.testing.assert_array_equal(cal["cutoff"], strata.max(axis=1))
    assert cal.loc[cal["nominal_alpha"] == 0.05, "attainable"].all()
    for name in ("CALIBRATION", "HOLD", "OUTCOMES"):
        table = tables[name]
        assert (table["privileged"] == (table["arm"] == run.ORACLE)).all()
        assert (table["deployable"] != table["privileged"]).all()
    counts = tables["OUTCOMES"][["count_early", "count_useful", "count_late", "count_absent"]]
    assert (counts.sum(axis=1) == 8).all()
    index = ["stratum", "nominal_alpha", "arm"]
    loss = tables["OUTCOMES"].set_index(index)["capped_loss_estimate"]
    paired = tables["PAIRED"]
    assert (paired["privileged"] == paired["edge"].str.contains("ORACLE")).all()
    for row in paired.query("outcome == 'CAPPED_LOSS'").to_dict("records"):
        key = row["stratum"], row["nominal_alpha"]
        assert row["estimate"] == pytest.approx(loss[(*key, row["arm"])] - loss[(*key, row["reference_arm"])])
    names = key_names(json.loads((output / "DESIGN.json").read_text())).union(*tables.values())
    assert not [name for name in names if BANNED & set(name.lower().split("_"))]
    with pytest.raises(SystemExit):
        run.main(["--output", str(output)])


def test_design_is_written_before_any_draw(tmp_path, monkeypatch):
    """The plan carries the exact formula before the FIT is drawn, and the time gate stops before any cohort."""
    output = tmp_path / "gate"
    assert run.main(["--output", str(output), "--max-seconds", "1e-9"]) == 1
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", "PROFILE.csv"}

    def refuse(*_):
        raise RuntimeError("draw")

    monkeypatch.setattr(run, "make_worlds", refuse)
    with pytest.raises(RuntimeError, match="draw"):
        run.main(["--output", str(tmp_path / "plan")])
    record = json.loads((tmp_path / "plan" / "DESIGN.json").read_text())
    assert record["formula"] == dict(run.FORMULA) and record["seed"] == run.SEED
    assert record["data"]["source"] == "SYNTHETIC_ONLY" and record["covariance"]["memory"] == 64
    assert record["clock"]["score_start"] == 65 and record["clock"]["onset"] == 126


def test_the_root_seed_is_new():
    """No other experiment module names this root seed."""
    own = Path(run.__file__)
    others = [path for path in own.parent.glob("*.py") if path.name != own.name]
    assert not [path.name for path in others if str(run.SEED) in path.read_text(encoding="utf-8")]
