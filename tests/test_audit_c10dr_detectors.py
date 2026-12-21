"""Deterministic tests for the C10d-R detector bank, oracles, calibration and paired bootstrap."""
import inspect

import numpy as np

from experiments import audit_angular_kernel as K
from experiments import audit_c10dr_detectors as D
from experiments import audit_c10dr_sim as S

SHIFTS = (-.5, .25, 1.)
CLEAN, SCALE = S.STRATA


def _paths(seed, bases=2):
    return np.random.default_rng(seed).standard_normal((bases, D.DAYS, D.WIDTH))


def _standardizer(seed=0):
    return D.fit_standardizer(np.random.default_rng(seed).standard_normal((200, D.WIDTH)))


def test_every_residual_pair_channel_is_scored():
    assert D.PAIRS == S.RESIDUAL_PAIRS and len(D.PAIRS) == 171 and min(min(p) for p in D.PAIRS) == 1
    x = np.zeros((len(D.PAIRS), D.DAYS, D.WIDTH))
    for base, (i, j) in enumerate(D.PAIRS):
        x[base][:, [i, j]] = 1.
    bank = D.bank_maxima(x, D.Standardizer(np.zeros(171), np.ones(171)), SHIFTS)
    assert np.allclose(bank['ANGULAR_ROLL32'][:, -1], np.sqrt(32))
    assert all((bank[name][:, -1] > 0).all() for name in D.PROCEDURES)


def test_prefix_causality():
    x, std = _paths(1), _standardizer()
    y = x.copy()
    y[:, 200:] = _paths(2)[:, 200:]
    a, b = D.bank_maxima(x, std, SHIFTS), D.bank_maxima(y, std, SHIFTS)
    for name in D.PROCEDURES:
        assert np.array_equal(a[name][:, :200], b[name][:, :200])
        assert not np.array_equal(a[name][:, 200:], b[name][:, 200:])


def test_truncated_roll_and_shared_frozen_grid_match_kernel_reference():
    x, std = _paths(3, 1), _standardizer(4)
    bank = D.bank_maxima(x, std, SHIFTS, base_batch=1, pair_block=7)
    a = D.angular_values(x)[0]
    z = (a - std.mean) / std.sd
    shifts, grid = np.array(SHIFTS), np.array(D.LR_RHOS)
    roll = np.full(D.DAYS, -np.inf)
    for day in range(65, D.DAYS + 1):
        window = z[max(65, day - 31) - 1:day]
        roll[day - 1] = np.abs(window.sum(axis=0)).max() / np.sqrt(len(window))
    increments = dict(
        ANGULAR_GAUSS_CUSUM=shifts * z[..., None] - shifts ** 2 / 2,
        ANGULAR_LR_CUSUM=K.angular_log_ratio(a[..., None], grid),
        SIGN_LR_CUSUM=K.sign_log_ratio(np.sign(a)[..., None], grid))
    assert np.isclose(roll[64], np.abs(z[64]).max()) and np.isinf(bank['ANGULAR_ROLL32'][0, :64]).all()
    assert np.allclose(bank['ANGULAR_ROLL32'][0], roll)
    for name, inc in increments.items():
        cusum = K.cusum_from_increments(inc.transpose(1, 0, 2))
        assert np.allclose(bank[name][0], cusum.max(axis=(0, 2)))


def test_frozen_lr_grid_and_bank_signature_are_scenario_free():
    assert len(D.LR_RHOS) == 8 and np.allclose(D.LR_RHOS, -np.array(D.LR_RHOS)[::-1])
    assert all(r in D.LR_RHOS and -r in D.LR_RHOS for r in D.SPARSE_RHOS)
    equal = [r for r in D.LR_RHOS if r > 0 and r not in D.SPARSE_RHOS]
    assert len(equal) == 2
    for r, rho in zip(equal, D.SPARSE_RHOS):
        assert np.isclose(-4 * np.log1p(-r * r), -.5 * np.log1p(-rho * rho))
    assert not {'support', 'onset', 'onset_day', 'rho', 'labels', 'target'} & set(inspect.signature(D.bank_maxima).parameters)


def test_alarm_boundaries_are_strict_and_inclusive():
    days = (64, 65, 125, 126, 250, 251)
    scores = np.zeros((len(days) + 1, D.DAYS))
    for row, day in enumerate(days):
        scores[row, day - 1] = 6.
    scores[-1, 125] = 5.
    out = D.alarm_outcomes(scores, 5.)
    assert out['alarm_day'].tolist() == [-1, 65, 125, 126, 250, 251, -1]
    assert out['prealarm'].tolist() == [False, True, True, False, False, False, False]
    assert out['useful'].tolist() == [False, False, False, True, True, False, False]
    assert out['late'].tolist() == [False] * 5 + [True, False]
    assert out['loss'].tolist() == [125, 125, 125, 1, 125, 125, 125]
    assert D.conditional_delay(out) == (2, 63.0)


def test_composite_calibration_is_whole_trajectory_with_binding_stratum():
    def nulls(scale):
        scores = np.zeros((39, D.DAYS))
        scores[:, 10] = 1e6
        scores[:, 100] = scale * np.arange(39)
        return scores

    clean, scaled = nulls(1.), nulls(2.)
    out = D.calibrate_composite({CLEAN: clean, SCALE: scaled})
    assert out['threshold'] == 74. and out['boundaries'] == {CLEAN: 37., SCALE: 74.}
    assert out['binding'] == (SCALE,) and out['rank_bound'] == 2 / 40
    assert D.calibrate_composite({CLEAN: scaled, SCALE: scaled})['binding'] == (CLEAN, SCALE)
    assert D.alarm_outcomes(scaled[37:], 74.)['alarm_day'].tolist() == [-1, 101]


def test_gaussian_raw_oracle_diagnostic_and_support_only_angular_oracle():
    support, rho = ((1, 2), (5, 9)), .6
    assert not {'onset', 'onset_day'} & set(inspect.signature(D.oracle_support_scores).parameters)
    target = S.covariance_target(support, rho)
    null = _paths(5, 16)
    alt = null @ np.linalg.cholesky(target).T
    excess = np.linalg.inv(target) - np.eye(D.WIDTH)
    reference = -.5 * np.linalg.slogdet(target)[1] - .5 * np.einsum('btk,kl,btl->bt', alt, excess, alt)
    raw = D.raw_gaussian_log_ratio(alt, support, rho)
    assert np.allclose(raw, reference) and abs(raw.mean() - S.target_kl(support, rho)) < .06
    assert D.raw_gaussian_log_ratio(null, support, rho).mean() < -.15
    scores = D.oracle_support_scores(alt, support, rho)
    assert np.allclose(scores['ORACLE_SUPPORT_RAW_GAUSSIAN_LR'], K.cusum_from_increments(raw[..., None])[..., 0])
    factors = sum(K.angular_log_ratio(K.angular_pair(alt[..., i], alt[..., j]).value, target[i, j]) for i, j in support)
    moved = alt.copy()
    moved[..., 10] += 100.
    assert np.allclose(scores['ORACLE_SUPPORT_ANGULAR_LR'], K.cusum_from_increments(factors[..., None])[..., 0])
    assert np.array_equal(scores['ORACLE_SUPPORT_ANGULAR_LR'],
                          D.oracle_support_scores(moved, support, rho)['ORACLE_SUPPORT_ANGULAR_LR'])


def test_paired_bootstrap_groups_signs_and_returns_signed_difference():
    opposed = D.paired_bootstrap(np.array([[1., -1.]] * 6), np.zeros((6, 2)), np.random.default_rng(1), D.RISK_LEVEL)
    assert opposed['effect'] == opposed['lo'] == opposed['hi'] == 0.
    right = np.ones((4, 2))
    delta = np.array([[2., 4.], [0., 2.], [1., 1.], [-1., 3.]])
    base = delta.mean(axis=1)
    out = D.paired_bootstrap(right + delta, right, np.random.default_rng(9), D.RISK_LEVEL, draws=500)
    flipped = D.paired_bootstrap(right, right + delta, np.random.default_rng(9), D.RISK_LEVEL, draws=500)
    boot = base[np.random.default_rng(9).integers(0, 4, size=(500, 4))].mean(axis=1)
    assert np.isclose(out['effect'], base.mean()) and np.isclose(flipped['effect'], -base.mean())
    assert np.allclose([out['lo'], out['hi']], np.quantile(boot, [.05, .95]))
