import numpy as np

from experiments.jepa_cond.next_stress import GENERATORS, P, StressSource, _loading


def test_stress_roles_and_unit_covariance_under_both_iid_laws():
    for generator in GENERATORS:
        source = StressSource(generator)
        draws = source.draw('TRAIN', 64, 512).reshape(-1, P)
        expected = _loading() @ _loading().T
        error = np.linalg.norm(np.cov(draws, rowvar=False) - expected) / np.linalg.norm(expected)
        n = len(draws) // 2
        lag = np.linalg.norm(draws[1:2 * n:2].T @ draws[:2 * n:2] / n) / np.linalg.norm(expected)
        assert error < .1 and lag < .08, (generator, error, lag)
        assert not np.array_equal(source.draw('TRAIN', 1, 20), source.draw('HOLD', 1, 20))
        assert np.isfinite(source.delta(.125, 'TAIL')).all()
