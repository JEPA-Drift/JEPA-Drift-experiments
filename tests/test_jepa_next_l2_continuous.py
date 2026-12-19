import numpy as np
import pytest

from experiments.jepa_cond import night_train as nt
from experiments.jepa_cond.next_l2_continuous import (
    CLOCK, CONTEXT, CORRELATION, EQUAL, LAW, LEARNED, LOADINGS, LOCATION, NAMESPACE, ONSET, P, PILOT_NAMESPACE,
    RIDGE, SCALE, T, _geometry, _rotate, alternative, draw, fit_har, fit_learned, monitor, runner_data,
)


def test_continuous_draws_and_interventions_preserve_pairs():
    raw = draw('ALT', 4, T)
    np.testing.assert_array_equal(raw, draw('ALT', 4, T))
    assert not np.array_equal(raw, draw('HOLD', 4, T))
    ratios = draw('ALT', 4, T, 't7') / raw
    np.testing.assert_allclose(ratios, np.broadcast_to(ratios[..., :1], raw.shape))
    rng = np.random.default_rng(np.random.SeedSequence(13))
    variance, angle = _geometry(rng, 1, 4)
    root = _rotate(np.eye(P) * np.sqrt(variance[0, 0]), angle[0, 0]) @ LOADINGS.T
    assert np.linalg.eigvalsh(root.T @ root + RIDGE * np.eye(P)).min() > RIDGE
    delta = np.linspace(-.1, .1, P)
    location, signs = alternative(raw, LOCATION, delta)
    assert signs == 2
    np.testing.assert_allclose(location.reshape(4, 2, T, P).mean(axis=1), raw, atol=1e-15)
    for target in (CORRELATION, SCALE):
        changed, signs = alternative(raw, target, delta)
        assert signs == 1
        np.testing.assert_array_equal(raw[:, :ONSET - 1], changed[:, :ONSET - 1])
        assert not np.array_equal(raw[:, ONSET:], changed[:, ONSET:])


def test_har_and_scores_use_only_the_available_prefix():
    train = draw('TRAIN', 8, 64)
    static = np.cov(train.reshape(-1, P), rowvar=False)
    forecast = fit_har(train, static)
    x = draw('HOLD', 3, 64)
    changed = x.copy()
    changed[:, 45:] *= 4
    cov = forecast(x)
    other = forecast(changed)
    np.testing.assert_array_equal(cov[:, :46], other[:, :46])
    assert (np.linalg.eigvalsh(cov) > 0).all()
    axes = np.eye(P)[:, :4]
    scores, altered = monitor(x, cov, axes, 'cpu'), monitor(changed, other, axes, 'cpu')
    assert set(scores) == {LOCATION, SCALE, CORRELATION}
    for target in scores:
        np.testing.assert_allclose(scores[target][:, :45], altered[target][:, :45], atol=1e-13)


def test_learned_pilot_redraws_only_eval_roles_and_forecasts_from_the_prefix(tmp_path):
    for role in ('CAL', 'HOLD', 'ALT'):
        np.testing.assert_array_equal(draw(role, 2, 40), draw(role, 2, 40, namespace=NAMESPACE))
        assert not np.array_equal(draw(role, 2, 40), draw(role, 2, 40, namespace=PILOT_NAMESPACE))
    for role in ('TRAIN', 'DEV', 'REF'):
        with pytest.raises(ValueError):
            draw(role, 2, 40, namespace=PILOT_NAMESPACE)
    old = {nt.F1: 0, nt.F2: 1, nt.F3: 2, nt.GAUSSIAN_IID: 3, nt.STUDENT_IID: 4}
    assert nt.GENERATOR_KEYS == {**old, LAW: 5}
    train, dev = draw('TRAIN', 8, 64), draw('DEV', 4, 64)
    center = train.mean(axis=(0, 1))
    train -= center
    dev -= center
    static = np.cov(train.reshape(-1, P), rowvar=False)
    scale = np.sqrt(np.diag(static))
    x, innovation, baseline = (value.numpy() for value in runner_data(train, static, 'cpu').batch_tensors(dev))
    np.testing.assert_array_equal(x, dev / scale)
    np.testing.assert_array_equal(innovation, x)
    np.testing.assert_array_equal(baseline, np.broadcast_to(static / np.outer(scale, scale), (*dev.shape, P)))
    forecasts, fits, rows = fit_learned(train, dev, static, tmp_path / 'fit', 'cpu', steps=2, batch_size=4)
    assert tuple(forecasts) == LEARNED
    assert {name: (fit['qml_updates'], fit['pretext_updates']) for name, fit in fits.items() if name != CLOCK} == {
        'TEMP': (2, 0), 'ALIGNED': (2, 2), 'SHUFFLED': (2, 2), 'MOMENT_CROSS': (2, 2), EQUAL: (4, 0)}
    assert fits[CLOCK]['fit_budget_seconds'] == fits['ALIGNED']['end_to_end_fit_seconds']
    assert fits[CLOCK]['qml_updates'] > 0 and fits[CLOCK]['pretext_updates'] == 0
    assert {row['method'] for row in rows} == set(LEARNED) and not any('checkpoint' in row for row in rows)
    with pytest.raises(FileExistsError):
        fit_learned(train, dev, static, tmp_path / 'fit', 'cpu', steps=2, batch_size=4)
    values = draw('HOLD', 2, 64, namespace=PILOT_NAMESPACE) - center
    changed = values.copy()
    changed[:, 45:] *= 4
    for forecast in forecasts.values():
        cov, other = forecast(values), forecast(changed)
        np.testing.assert_array_equal(cov[:, :CONTEXT], np.broadcast_to(static, (2, CONTEXT, P, P)))
        np.testing.assert_allclose(cov[:, :46], other[:, :46], rtol=0, atol=1e-12)
        assert not np.allclose(cov[:, 46:], other[:, 46:], rtol=0, atol=1e-12)
        assert (np.linalg.eigvalsh(cov) > 0).all()
