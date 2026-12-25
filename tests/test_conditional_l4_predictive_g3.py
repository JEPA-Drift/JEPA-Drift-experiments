"""Focused contracts of the L4-G3 predictive scale-nuisance runner."""
import numpy as np
import pytest

from experiments import audit_c10dr_detectors as D
from experiments import audit_c10dr_sim as S
from experiments import conditional_l4_factor as F
from experiments import conditional_l4_factor_precondition as P
from experiments import conditional_l4_predictive_g3 as N


@pytest.fixture(scope='module')
def data():
    rng, mix = np.random.default_rng(11), F.mixing('predictive-g3-test')
    fit = rng.standard_normal((300, S.WIDTH)) @ mix
    return rng.standard_normal((2, S.DAYS, S.WIDTH)) @ mix, N.fit_arms(fit)


def test_nuisance_scales_only_the_last_coordinate_from_its_start_day(data):
    paths, _ = data
    for stratum, first in zip(N.STRATA, (S.DAYS, 0, 125)):
        expected = paths.copy()
        expected[:, first:, -1] *= 1.5
        np.testing.assert_array_equal(N.apply_nuisance(paths, stratum), expected)


def test_after_projection_uses_the_frozen_map_and_strictly_earlier_rows(data):
    paths, arms = data
    t, changed, pre = 150, paths.copy(), arms[N.AFTER].pre
    changed[:, t:] *= -3.
    y = N.project(arms, paths)[0]
    rms = np.sqrt(((y[t - P.LOOKBACK:t] - pre.centre) ** 2).mean(axis=0))
    np.testing.assert_allclose(P.precondition(pre, y)[t], (y[t] - pre.centre) / rms)
    before, after = N.score(arms, paths), N.score(arms, changed)
    assert tuple(before) == N.ARMS
    for name in N.ARMS:
        np.testing.assert_allclose(before[name][:, :t], after[name][:, :t], rtol=1e-9)
        assert np.abs(before[name][:, t:] - after[name][:, t:]).max() > 1e-3


def test_calibration_is_the_strict_maximum_over_three_strata():
    null = {st: np.full((40, S.DAYS), 1e6) for st in N.STRATA}
    for shift, st in zip((0., 2., 1.), N.STRATA):
        null[st][:, D.FIRST_INDEX:] = shift + np.arange(40.)[:, None]
    cut = N.calibrate(null, .05)
    assert list(cut['boundaries'].values()) == [38., 40., 39.]
    assert cut['threshold'] == 40. and cut['binding'] == (N.STRATA[1],)
    hits = [int((null[st][:, D.FIRST_INDEX:].max(axis=1) > cut['threshold']).sum()) for st in N.STRATA]
    assert hits == [0, 1, 0]
    with pytest.raises(ValueError):
        N.calibrate({st: null[st] for st in N.STRATA[:2]}, .05)


def test_run_reports_every_stratum_and_family_at_equal_kl():
    rows = N.run(dict(fit=80, cal=20, hold=2, alt=2), 'predictive-g3-smoke')
    assert all(tuple(r) == N.FIELDS for r in rows)
    risk, alt = ([r for r in rows if r['table'] == t] for t in ('RISK', 'ALT'))
    assert {(r['arm'], r['stratum']) for r in risk} == {(n, st) for n in N.ARMS for st in N.STRATA}
    assert {(r['family'], r['stratum']) for r in alt} == {(f, st) for f, _ in F.CELLS for st in N.STRATA}
    assert all((r['n_base'], r['n_paths']) == (2, 4) for r in alt)
    kl = {r['family']: r['joint_kl_nats'] for r in alt}
    assert kl['ONE'] == pytest.approx(kl['EIGHT'], rel=1e-9)
