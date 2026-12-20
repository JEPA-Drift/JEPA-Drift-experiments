import numpy as np

from experiments.pca_ia_continuous import ScoredStream
from experiments.pca_ia_policy_frontier import timing_alarms


def test_timing_reference_keeps_counts_and_circular_spacing_inside_runs():
    times = np.r_[np.arange(6), np.arange(20, 26)]
    supported = np.tile([False, True, True, True, True, True], 2)
    stream = ScoredStream(times, np.zeros(12), supported, np.repeat([0, 1], 6), np.tile(np.arange(6), 2))
    alarms = np.array([1, 3, 21])
    rng = np.random.default_rng(np.random.SeedSequence(801))
    for _ in range(10):
        uniform, circular = timing_alarms(stream, alarms, rng)
        for sample in (uniform, circular):
            assert np.isin(sample, times[supported]).all()
            assert ((sample < 20).sum(), (sample >= 20).sum()) == (2, 1)
        assert np.diff(circular[:2]).item() in (2, 3)
