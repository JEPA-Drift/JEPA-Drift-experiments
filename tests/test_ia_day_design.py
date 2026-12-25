"""Design adapter: generator-only equal J, method access, signed pairing, role streams and nuisance draws."""
import json
from dataclasses import fields, replace
from itertools import product

import numpy as np
import pytest

from experiments import ia_day_design as run
from experiments import pca_info_direction_transfer as m2
from experiments import pca_scale_invariant_run as c1
from experiments import pca_scale_invariant_stress as c5

SEED, LATE = 7, run.ONSET - 1
RAW, EQUAL = (cell for cell in run.MATRIX if cell.width == run.K20)


@pytest.fixture(scope="module")
def source():
    """Small-width source."""
    return run.make_source(SEED, run.K20)


def test_matrix_declares_the_initial_cell():
    """The first cell is K97, strong J, a quarter of the coordinates x2 from the target onset."""
    assert (run.INITIAL.width, run.INITIAL.j, run.INITIAL.target) == (97, run.STRONG_J, run.RAW_FIXED)
    assert run.INITIAL.nuisance == run.Nuisance("QUARTER", 2.0, 126, "STEP")
    meta = json.loads(json.dumps(run.describe()))
    names = [cell["name"] for cell in meta["cells"]]
    assert len(set(names)) == len(names) == 12 and meta["initial"] == names[0]
    assert meta["clock"] == dict(base="ONE_BASED_DAYS, INDEX = DAY - 1", length=375, score_start=65, onset=126,
                                 useful_last=250, loss_cap=125)
    assert meta["calibration"]["alphas"] == [0.01, 0.025, 0.05] and meta["roles"]["norm"] == "NORM"
    for nuisance in (run.Nuisance(day=run.RANDOM_DAY), run.Nuisance(shape="RAMP"), run.Nuisance(day=127)):
        with pytest.raises(ValueError):
            replace(EQUAL, nuisance=nuisance)


def test_equal_j_uses_generator_access_only(source):
    """Equal J holds under the true D Sigma D, ignores the FIT and differs from the raw-fixed alternative."""
    raw, equal = (run.realize(source, cell, "ALT", range(3))[1] for cell in (RAW, EQUAL))
    for truth, base in product((raw, equal), range(3)):
        scale = truth.scale[base, LATE]
        sigma = scale[:, None] * source.population.sigma * scale
        expected = m2.retained_kl(np.eye(run.K20), sigma, truth.delta[base][:, None])[0]
        np.testing.assert_allclose(truth.daily_j[base, LATE:], expected, rtol=1e-8)
        assert not truth.daily_j[base, :LATE].any()
    np.testing.assert_allclose(equal.daily_j[:, LATE:], EQUAL.j, rtol=1e-8)
    assert np.abs(raw.daily_j[:, LATE] / RAW.j - 1.0).max() > 1e-3
    other = run.CanonicalFit(source.fit.rows, source.fit.center + 1.0, 3.0 * source.fit.scale)
    refit = run.realize(replace(source, fit=other), EQUAL, "ALT", range(3))[1]
    np.testing.assert_array_equal(refit.delta, equal.delta)


def test_methods_receive_rows_and_fit_only(source):
    """A method is called with canonical rows and the FIT, both read-only and without any design field."""
    calls = []

    def method(*args, **options):
        calls.append((args, options))
        return np.zeros(args[0].shape[:2])

    observed, _ = run.realize(source, RAW, "ALT", range(2))
    assert run.apply_method(method, observed).shape == (4, run.LENGTH)
    args, options = calls[0]
    assert len(args) == 2 and args[0] is observed.rows and args[1] is source.fit and not options
    assert [field.name for field in fields(run.Observed)] == ["rows", "fit"]
    assert [field.name for field in fields(run.CanonicalFit)] == ["rows", "center", "scale"]
    assert not any(array.flags.writeable for array in (observed.rows, *vars(source.fit).values()))
    np.testing.assert_allclose(source.fit.rows.mean(axis=0), 0.0, atol=1e-10)
    np.testing.assert_allclose(source.fit.rows.std(axis=0), 1.0, rtol=1e-10)
    with pytest.raises(ValueError):
        run.apply_method(lambda rows, fit: rows, observed)


def test_signs_and_target_rules_share_bases(source):
    """Plus and minus differ by the shift only, cells share noise and supports, and a base is batch invariant."""
    (raw, truth), (equal, other) = (run.realize(source, cell, "ALT", range(3)) for cell in (RAW, EQUAL))
    plus, minus = raw.rows[:3], raw.rows[3:]
    np.testing.assert_array_equal(plus[:, :LATE], minus[:, :LATE])
    gap = np.broadcast_to(2.0 * truth.delta[:, None] / source.fit.scale, plus[:, LATE:].shape)
    np.testing.assert_allclose(plus[:, LATE:] - minus[:, LATE:], gap, atol=1e-10)
    np.testing.assert_array_equal(raw.rows[:, :LATE], equal.rows[:, :LATE])
    np.testing.assert_allclose(plus + minus, equal.rows[:3] + equal.rows[3:], atol=1e-10)
    np.testing.assert_array_equal(truth.scale, other.scale)
    single, _ = run.realize(source, RAW, "ALT", (1,))
    np.testing.assert_allclose(single.rows, raw.rows[[1, 4]], atol=1e-10)


def test_role_streams_are_isolated(source):
    """No role, stream, base or width repeats a draw, and the namespace is new."""
    assert run.NAMESPACE not in (m2.NAMESPACE, c1.NAMESPACE, c1.ANGULAR_NAMESPACE, c5.NAMESPACE)
    assert run.ROLES == ("FRAME", "FIT", "DEV_NULL", "CAL", "HOLD", "DEV_ALT", "ALT", "NORM")
    keys = tuple(product((run.K20, run.K97), run.ROLES, run.STREAMS, range(2)))
    assert len({run.generator(SEED, *key).random() for key in keys}) == len(keys) == 128
    drawn = {role: run.realize(source, RAW, role, range(2)) for role in run.ROLES[2:]}
    assert len({observed.rows[0, 0, 0] for observed, _ in drawn.values()}) == len(drawn)
    assert np.abs(drawn["ALT"][1].delta - drawn["DEV_ALT"][1].delta).max() > 0.0
    for role in (*run.NULL_ROLES, run.NORM_ROLE):
        observed, truth = drawn[role]
        assert len(observed.rows) == 2 and not truth.delta.any() and not truth.daily_j.any()
        np.testing.assert_array_equal(observed.rows, run.realize(source, EQUAL, role, range(2))[0].rows)


def test_nuisance_supports_days_and_shapes(source):
    """Supports are random per base and nested, days are one-based and a ramp is monotone up to the factor."""
    def truth(**options):
        return run.realize(source, replace(RAW, nuisance=run.Nuisance(**options)), "CAL", range(8))[1]

    one, quarter, every = (truth(support=name) for name in ("ONE", "QUARTER", "ALL"))
    assert [set(t.nuisance_support.sum(axis=1)) for t in (one, quarter, every)] == [{1}, {5}, {20}]
    assert (one.nuisance_support <= quarter.nuisance_support).all()
    assert len({tuple(row) for row in quarter.nuisance_support}) > 1
    scale = np.where(quarter.nuisance_support, 2.0, 1.0)
    assert (quarter.scale[:, :LATE] == 1.0).all() and (quarter.scale[:, LATE:] == scale[:, None]).all()
    assert (truth(day=1).scale == scale[:, None]).all()
    random, ramp = truth(day=run.RANDOM_DAY), truth(shape="RAMP").scale.max(axis=2)
    low, high = run.RANDOM_RANGE
    assert ((random.nuisance_day >= low) & (random.nuisance_day <= high)).all()
    assert len(set(random.nuisance_day)) > 1
    for scales, day in zip(random.scale.max(axis=2), random.nuisance_day):
        assert (scales[:day - 1] == 1.0).all() and (scales[day - 1:] == 2.0).all()
    assert (np.diff(ramp, axis=1) >= 0.0).all() and (ramp[:, :LATE] == 1.0).all()
    assert (ramp[:, LATE + run.RAMP_DAYS - 1:] == 2.0).all()
    np.testing.assert_array_equal(run.realize(source, run.clean(RAW), "CAL", (0,))[1].scale, 1.0)


def test_hits_are_strict_and_one_based():
    """The largest cutoff binds, a tie is not a hit, index 129 is day 130 and 39 maxima cannot attain alpha 0.01."""
    maxima = {"CLEAN": np.linspace(0.0, 1.0, 39), "NUISANCE": np.linspace(1.0, 2.0, 39)}
    path = np.zeros((2, run.LENGTH))
    _, cutoffs, binding = run.strict_hits(maxima, path, 0.05)
    assert binding == "NUISANCE" and cutoffs["CLEAN"] < cutoffs["NUISANCE"] < np.inf
    path[:, 129] = cutoffs[binding] + 1.0, cutoffs[binding]
    assert run.strict_hits(maxima, path, 0.05)[0].tolist() == [130, -1]
    for alpha, attainable in zip(run.ALPHAS, (False, True, True)):
        hits, cutoffs, _ = run.strict_hits(maxima, path + 10.0, alpha)
        assert np.isfinite([*cutoffs.values()]).tolist() == (hits > 0).tolist() == [attainable] * 2
