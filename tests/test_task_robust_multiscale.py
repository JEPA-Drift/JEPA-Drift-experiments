import numpy as np
import pytest

from experiments.pca_ia_continuous import ScoredStream
from experiments.pca_ia_pamap2_coverage import common_support
from experiments.task_robust_multiscale import normalized_bank


def test_normalized_bank_uses_only_shared_times_and_frozen_scales():
    def stream(times, scores):
        return ScoredStream(np.array(times), np.array(scores), np.ones(len(times), dtype=bool),
                            np.zeros(len(times), dtype=int), np.arange(len(times)))

    streams = {5: stream([0., .2, .4, .6], [99., 4., 1., 8.]), 10: stream([.2, .4, .6], [1., 6., 2.])}
    with pytest.raises(ValueError, match='common clock'):
        normalized_bank(streams, {5: 2., 10: 3.})
    common = common_support(streams, .2)
    bank = normalized_bank(common, {5: 2., 10: 3.})
    np.testing.assert_array_equal(bank.times, [.2, .4, .6])
    np.testing.assert_array_equal(bank.score, [2., 2., 4.])
