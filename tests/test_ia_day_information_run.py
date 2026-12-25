"""Information ladder runner: identity on mixture draws, estimate labels, common prior exposure, null independence."""
import json

import numpy as np
import pytest

from experiments import ia_day_information_run as run
from experiments import ia_day_prior_lr as kernel
from experiments.ia_day_design import K20, K97, STRONG_J, WEAK_J

SIZES = dict(n_cal=40, n_hold=16, n_alt=16)
PAIR = {"K20_WEAK": (K20, WEAK_J), "K20_STRONG": (K20, STRONG_J)}


@pytest.fixture(scope="module")
def prior():
    """The fixed 64-direction prior at K20 and strong J."""
    return kernel.make_prior(K20, STRONG_J)


@pytest.fixture(scope="module")
def tables():
    """Saved tables, in order, of one tiny two-cell run."""
    saved = {}
    run.run_ladder(run.SEED, PAIR, saved.__setitem__, **SIZES)
    return saved


def draw(prior, role, bases):
    """(rows, index) of keyed bases."""
    index = run.draw_index(run.SEED, prior, role, bases)
    return run.draw_rows(run.SEED, prior, role, index, bases), index


def alt_terms(prior, n):
    """The three per-sample log ratios of n ALT bases, without the online arms."""
    rows, index = draw(prior, "ALT", range(n))
    terms = {arm: run.score(arm, rows, prior.shifts[index, None], prior).T for arm in run.FIXED}
    return {**terms, run.DENSITY: run.information_density(rows, index, prior).T}


def test_information_identity(prior):
    """Both terms sum to the component log LR per draw and to n J within the paired Monte Carlo error."""
    alt = alt_terms(prior, 400)
    rows = run.information_rows("CELL", prior, alt)
    assert [row["horizon"] for row in rows] == [1, 17, 33, 65, 125]
    for row, component in zip(rows, alt[run.ORACLE]):
        assert row["n_j"] == pytest.approx(row["horizon"] * STRONG_J)
        assert row["max_sample_residual"] < 1e-9 and abs(row["z"]) < 4.0
        assert row["total"] == pytest.approx(component.mean())
        assert row["total_se"] == pytest.approx(component.std(ddof=1) / 20.0)
        assert row["index_information"] <= row["index_entropy"] + 1e-9
    broken = {**alt, run.DENSITY: alt[run.DENSITY] + 1e-3}
    with pytest.raises(ValueError, match="score failure"):
        run.information_rows("CELL", prior, broken)


def test_one_direction_has_no_index_information(prior):
    """With a single known direction the mixture is the component and the index carries nothing."""
    single = kernel.FinitePrior(prior.shifts[:1], [1.0])
    alt = alt_terms(single, 8)
    np.testing.assert_allclose(alt[run.DENSITY], 0.0, atol=1e-12)
    np.testing.assert_allclose(alt[run.REFERENCE], alt[run.ORACLE], atol=1e-10)


def test_reference_is_an_estimate_not_a_bound(tables):
    """The reference carries its label, its attained HOLD risk and intervals, and never a bound or envelope column."""
    assert list(tables) == ["CALIBRATION", "INFORMATION", "OUTCOMES", "CONTRASTS", "COST"]
    rows = [row for row in tables["OUTCOMES"] if row["arm"] == run.REFERENCE]
    assert len(rows) == len(PAIR) * len(run.HORIZONS) * len(run.ALPHAS)
    for row in rows:
        assert "NOT A CONFIDENCE BOUND" in row["reading"] and "EMPIRICAL" in row["reading"]
        assert not any("bound" in name or "envelope" in name for name in row)
        for name, size in (("hold_risk", SIZES["n_hold"]), ("detection", SIZES["n_alt"])):
            assert row[f"{name}_n"] == size and row[f"{name}_lower"] <= row[name] <= row[f"{name}_upper"]
            assert row[f"{name}_lower"] < row[f"{name}_upper"]
    for row in tables["OUTCOMES"]:
        assert row["attainable"] == (row["nominal_alpha"] > 0.01)
        if not row["attainable"]:
            assert row["cutoff"] == np.inf and row["hold_risk"] == row["detection"] == 0.0
        assert ("ONE LOOK" in row["exposure"]) == (row["arm"] in run.FIXED)
    assert {row["uncertainty"] for row in tables["CONTRASTS"]} == {"PAIRED_BASES"}


def test_every_arm_shares_one_prior(prior):
    """Indices follow the exact weights in every role, and only direction oracles react to the realized shift."""
    uneven = kernel.FinitePrior(prior.shifts[:2], [0.9, 0.1])
    for role in run.ROLES:
        index = run.draw_index(run.SEED, uneven, role, range(400))
        assert abs((index == 0).mean() - 0.9) < 0.075
    rows, index = draw(prior, "ALT", range(3))
    noise = np.stack([run.generator(run.SEED, K20, "ALT", "NOISE", base).standard_normal((run.LENGTH, K20))
                      for base in range(3)])
    first, realized, other = run.ONSET - 1, prior.shifts[index, None], prior.shifts[index - 1, None]
    np.testing.assert_array_equal(rows[:, :first], noise[:, :first])
    np.testing.assert_allclose(rows[:, first:] - noise[:, first:] - realized, 0.0, atol=1e-12)
    for arm, access in run.LADDER.items():
        same = np.allclose(run.score(arm, rows, realized, prior), run.score(arm, rows, other, prior), atol=1e-9)
        assert same == (access["direction"] == "PRIOR")


def test_nulls_are_independent(prior):
    """Roles and bases have separate noise, dummy labels never touch null rows, and equal widths are paired."""
    (cal, index), (hold, _) = (draw(prior, role, range(4)) for role in ("CAL", "HOLD"))
    for a, b in ((cal, hold), (cal[0], cal[1]), (hold[0], hold[1])):
        assert abs(np.corrcoef(a.ravel(), b.ravel())[0, 1]) < 5.0 / np.sqrt(a.size)
    np.testing.assert_array_equal(run.draw_rows(run.SEED, prior, "CAL", index[::-1], range(4)), cal)
    tail, tail_index = draw(prior, "CAL", range(2, 4))
    np.testing.assert_array_equal(tail, cal[2:])
    np.testing.assert_array_equal(tail_index, index[2:])
    weak, weak_index = draw(kernel.make_prior(K20, WEAK_J), "CAL", range(4))
    np.testing.assert_array_equal(weak, cal)
    np.testing.assert_array_equal(weak_index, index)
    labels = [run.draw_index(run.SEED, prior, role, range(64)) for role in run.ROLES]
    assert not any(np.array_equal(a, b) for a, b in zip(labels, labels[1:]))


def test_scan_is_bounded_and_causal(prior):
    """The scan equals direct maximization over its starts, ignores later rows and covers the true onset."""
    rows, _ = draw(prior, "ALT", range(2))
    path = run.scan_path(rows, prior)
    assert path.shape == (2, run.LENGTH) and not path[:, :run.SCORE_START - 1].any()
    for day in (65, 70, 126, 250, 375):
        starts = range(max(run.SCORE_START, day - run.LOOKBACK + 1), day + 1)
        direct = [kernel.mixture_log_lr(rows[:, start - 1:day].sum(axis=1), day - start + 1, prior) for start in starts]
        np.testing.assert_allclose(path[:, day - 1], np.max(direct, axis=0), atol=1e-9)
    changed = rows.copy()
    changed[:, 199:] += 1.0
    np.testing.assert_allclose(run.scan_path(changed, prior)[:, :199], path[:, :199], atol=1e-10)
    known = run.score(run.REFERENCE, rows, None, prior)
    days = np.add(run.HORIZONS, run.ONSET - 1)
    assert (path[:, days - 1] >= known - 1e-9).all()


def test_design_names_the_declared_cells(tmp_path):
    """The plan is JSON-ready, names every privilege and an existing output directory is refused."""
    assert dict(run.CELLS) == {"K97_WEAK": (K97, WEAK_J), "K97_STRONG": (K97, STRONG_J), "K20_WEAK": (K20, WEAK_J)}
    record = json.loads(json.dumps(run.design_record(run.SEED, run.CELLS, run.SIZES)))
    assert set(record["ladder"]) == set(run.FIXED + run.ONLINE) and run.NAMESPACE != kernel.NAMESPACE
    with pytest.raises(SystemExit):
        run.main(["--output", str(tmp_path)])
