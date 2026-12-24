import json
import math

import numpy as np
import pytest

from experiments import audit_angular_kernel as K
from experiments import conditional_l4_context as C

NS, RHO = C.FAMILY + '-test', math.sqrt(C.STRENGTHS[0] / (C.STRENGTHS[0] + 2))
AXES = C.directions(NS)


@pytest.mark.parametrize('law', C.LAWS)
@pytest.mark.parametrize('strength', C.STRENGTHS)
def test_analytic_law_and_flip_ratio(law, strength):
    rho = math.sqrt(strength / (strength + 2))
    np.testing.assert_allclose(AXES @ AXES.T, np.eye(2), atol=1e-14)
    checks = C.law_checks(law, strength, rho, AXES)
    assert checks['kl_flip'] == pytest.approx([strength] * 2, abs=1e-10)
    assert checks['prob_h_positive'] == pytest.approx(.5, abs=1e-12)
    y = np.array([[.7, -1.3], [1.1, .4]])
    plus, minus = C.qml(y, np.full(2, rho)), C.qml(y, np.full(2, -rho))
    np.testing.assert_allclose(plus - minus, -2 * rho * y.prod(-1) / (1 - rho * rho))
    inverse = np.linalg.inv([[1, rho], [rho, 1]])
    direct = .5 * (np.log(1 - rho * rho) + np.einsum('ni,ij,nj->n', y, inverse, y))
    np.testing.assert_allclose(plus, direct)


def test_pairing_intervention_and_disjoint_roles():
    args = ('nonlinear', RHO, AXES)
    x, y, r = C.cohort(NS, 'ALT', 2, *args, flip=True)
    x0, y0, r0 = C.cohort(NS, 'ALT', 2, *args)
    np.testing.assert_array_equal(x, x0)
    np.testing.assert_array_equal(r, r0)
    np.testing.assert_array_equal(y[:, :C.ONSET], y0[:, :C.ONSET])
    np.testing.assert_array_equal(y[..., 0], y0[..., 0])
    np.testing.assert_allclose((y0 - y)[:, C.ONSET:, 1], (2 * r * y[..., 0])[:, C.ONSET:], atol=1e-12)
    observed = C.stream(NS, 'ALT', 1, 'CONTEXT').standard_normal((C.DAYS + 1, C.WIDTH))
    for day in (1, C.ONSET + 1, C.DAYS):
        np.testing.assert_array_equal(x[1, day - 1], observed[day - 1])
    np.testing.assert_array_equal(C.draw(NS, 'TRAIN', 0, 200)[0][:50], C.draw(NS, 'TRAIN', 0, 50)[0])
    draws = [C.draw(NS, role, base, 5) for role in C.ROLES[1:] for base in range(2)]
    assert len({v.tobytes() for pair in draws for v in pair}) == 2 * len(draws)
    with pytest.raises(ValueError):
        C.cohort(NS, 'HOLD', 2, *args, flip=True)


def test_forecasts_and_detectors_are_prefix_causal():
    args, cut = ('nonlinear', RHO, AXES), 200
    train_x, train_y, _ = C.cohort(NS, 'TRAIN', 1, *args, days=256)
    models, _ = C.fit_forecasters(train_x[0], train_y[0])
    x, y, _ = C.cohort(NS, 'DEV', 2, *args)
    x2, y2 = x.copy(), y.copy()
    y2[:, cut:] = 3 - y2[:, cut:]
    x2[:, cut + 1:] *= -2
    for name, model in models.items():
        r, changed = model(x, y), model(x2, y2)
        np.testing.assert_allclose(changed[:, :cut + 1], r[:, :cut + 1], atol=1e-12)
        assert name == 'STATIC' or not np.allclose(changed[:, cut + 1:], r[:, cut + 1:])
        for score in C.READOUTS.values():
            np.testing.assert_allclose(score(y2, changed)[:, :cut], score(y, r)[:, :cut], atol=1e-9)
    products = y.prod(-1)
    lagged = models['EWMA'](x, y)
    np.testing.assert_allclose(lagged[:, 0], train_y[0].prod(-1).mean())
    np.testing.assert_allclose(lagged[:, 1], C.DECAY * lagged[:, 0] + (1 - C.DECAY) * products[:, 0])
    bank = C.channels(train_y[0])
    first, second = (C.marginal_bank(v, bank.mean(1), bank.std(1)) for v in (y, y2))
    np.testing.assert_allclose(first[:, :cut], second[:, :cut])


@pytest.mark.parametrize('law', C.LAWS)
def test_moment_guides_recover_ideal_axes(law):
    (a, b), x, fresh = AXES, C.draw(NS, 'TRAIN', 0, 4096)[0], C.draw(NS, 'DEV', 0, 4096)[0]
    h = C.null_correlation(x, law, 1., AXES)
    models, fit = C.fit_moments(x, np.stack([np.ones_like(h), h], -1))
    found, ideal, arm, other = dict(
        linear=([fit['linear_moment']], [a], 'MOMENT_LINEAR', 'MOMENT_PRODUCT'),
        nonlinear=(fit['eigenvectors'], [a + b, a - b], 'MOMENT_PRODUCT', 'MOMENT_LINEAR'))[law]
    for u, v in zip(found, ideal):
        assert abs(np.dot(u, v)) > .98 * np.linalg.norm(u) * np.linalg.norm(v)
    assert fit['amplitudes'][arm] > .8 and abs(fit['amplitudes'][other]) < .2
    assert (np.sign(models[arm](fresh)) * C.null_correlation(fresh, law, 1., AXES)).mean() > .8


def test_moment_split_clipping_and_information_access():
    args, cut = ('nonlinear', RHO, AXES), 200
    (x,), (y,), _ = C.cohort(NS, 'TRAIN', 1, *args, days=512)
    models, fit = C.fit_moments(x, y)
    y2 = y.copy()
    y2[384:, 1] *= -1
    changed = C.fit_moments(x, y2)[1]
    assert all(changed[k] == fit[k] for k in ('linear_moment', 'eigenvalues', 'eigenvectors'))
    assert changed['amplitudes'] == pytest.approx({arm: -v for arm, v in fit['amplitudes'].items()})
    h = C.null_correlation(x, 'nonlinear', 1., AXES)
    clipped, extreme = C.fit_moments(x, 1e3 * np.stack([np.ones_like(h), h], -1))
    assert extreme['amplitudes']['MOMENT_PRODUCT'] == C.R_MAX
    q, z, _ = C.cohort(NS, 'DEV', 2, *args)
    for model in clipped.values():
        r = model(q, z)
        assert (np.abs(r) <= C.R_MAX).all()
        assert all(np.isfinite(score(z, r)[:, K.FIRST_INDEX:]).all() for score in C.READOUTS.values())
    q2 = q.copy()
    q2[:, cut + 1:] = q[:, :cut:-1]
    for model in models.values():
        r, later = model(q, z), model(q2, -z)
        np.testing.assert_array_equal(later[:, :cut + 1], r[:, :cut + 1])
        assert not np.array_equal(later[:, cut + 1:], r[:, cut + 1:])


def test_cutoff_is_strict_and_cal_only():
    def paths(values, day):
        out = np.zeros((len(values), C.DAYS))
        out[:, 63], out[:, day - 1] = 1e9, values
        return out
    scores = dict(CAL=paths(np.arange(39.), 100), HOLD=paths([37., 37.5], 300),
                  ALT=paths([38., 37.], K.ONSET_DAY), TWIN=paths([0., 0.], 126))
    row, = C.policy_rows(scores, [.05])
    assert (row['cutoff'], row['rank_size'], row['hold_risk'], row['hold_risk_to_day250']) == (37., .05, .5, 0.)
    assert (row['recall'], row['delay'], row['capped_loss'], row['n_miss']) == (.5, 1., 63., 1)


@pytest.mark.parametrize('moments', (False, True))
def test_tiny_end_to_end(tmp_path, moments):
    saved = {}
    argv = '--train 128 256 --dev 128 --cal 39 --hold 4 --alt 8 --alpha .05 .025 --output'.split()
    argv = ['--moments'] * moments + argv
    assert C.main([*argv, str(tmp_path / 'out.csv')], saver=lambda path, rows: saved.update(rows=rows)) == 0
    rows = saved['rows']
    policies = [row for row in rows if row['table'] == 'POLICY']
    assert len(policies) == 2 * (2 + 2 * ((5 + 2 * moments) * 2 + 1))
    assert {row['label'] for row in policies} == {C.LABEL}
    assert {row['namespace'] for row in rows} == {C.FAMILY + '-moments' * moments + '-override'}
    assert all(math.isfinite(row['dev_qml']) for row in rows if row['table'] == 'FORECAST')
    oracle = [r for r in policies if r['arm'] == 'ORACLE' and r['readout'] == 'FLIP_LR_CUSUM']
    assert min(row['recall'] for row in oracle) >= .5
    design = {row['item']: json.loads(row['value']) for row in rows if row['table'] == 'DESIGN'}
    assert design['counts']['train'] == [128, 256] and design['clock']['cap'] == 125
    assert ('variant' in design) == moments
    if moments:
        assert design['variant']['name'] == 'moments'
        assert design['variant']['fits']['128']['amplitude_rows'] == [96, 128]
