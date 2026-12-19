import numpy as np

from experiments.jepa_cond import night_run as night
from experiments.jepa_cond.next_l3_nuisance import CLEAN, LOCAL, ANY, NUISANCES, CORRELATION, SCALE, _thresholds
from experiments.jepa_cond.next_l3_nuisance import bounded_score, nuisance, scores
from experiments.jepa_cond.night_source import signed_alternatives


def test_nuisance_preserves_prefix_and_combined_signed_location_pair():
    rng = np.random.default_rng(np.random.SeedSequence(67))
    raw = rng.standard_normal((4, night.T, 20))
    delta = rng.normal(size=20)
    for case in NUISANCES:
        shifted = nuisance(raw, case, np.eye(20))
        pair = signed_alternatives(shifted, night.ONSET, delta)
        np.testing.assert_array_equal(shifted[:, :night.ONSET - 1], raw[:, :night.ONSET - 1])
        np.testing.assert_allclose(pair.mean(axis=1), shifted, atol=1e-14)
        np.testing.assert_allclose(pair[:, 1, night.ONSET - 1] - pair[:, 0, night.ONSET - 1],
                                   np.broadcast_to(2 * delta, (len(raw), len(delta))))


def test_score_prefix_and_sign_scale_invariance():
    rng = np.random.default_rng(np.random.SeedSequence(68))
    x = rng.normal(size=(2, 52, 4))
    changed = x.copy()
    changed[:, 42:] *= 10
    static = np.eye(4)

    def forecast(e):
        return np.broadcast_to(static, (*e.shape, 4)).copy()

    a = scores(x, static, forecast, static[:, :2], 'cpu')
    b = scores(changed, static, forecast, static[:, :2], 'cpu')
    for arm in a:
        np.testing.assert_array_equal(a[arm][:, :10], b[arm][:, :10])
    np.testing.assert_array_equal(bounded_score(x, signs=True), bounded_score(changed, signs=True))


def test_composite_thresholds_apply_to_location_only():
    arms = (*LOCAL, *ANY, CORRELATION, SCALE)
    base = np.arange(64)[:, None].astype(float)
    cal = {case: {arm: base + i for arm in arms} for i, case in enumerate((CLEAN, *NUISANCES))}
    thresholds, rows = _thresholds(cal)
    for arm in LOCAL:
        assert thresholds[arm, 'COMPOSITE'] == thresholds[arm, CLEAN] + len(NUISANCES)
    assert all((arm, 'COMPOSITE') not in thresholds for arm in ANY)
    assert sum(row['composite_binding'] for row in rows) == len(LOCAL)
