import numpy as np

from experiments.jepa_cond.next_l2_continuous import (
    CORRELATION, LOADINGS, LOCATION, ONSET, P, RIDGE, SCALE, T, _geometry, _rotate, alternative, draw, fit_har, monitor,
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
