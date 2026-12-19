import numpy as np

from experiments.pca_ia_jepa_finance import ARMS, DIMENSION, LAG, SOURCES, draw_source, scorer
from experiments.pca_ia_matched_transfer import LENGTH, _checked_adapter


def test_finance_roles_and_deployed_scorer():
    fit = np.random.default_rng(np.random.SeedSequence(11)).normal(size=(80, 4))
    for source in SOURCES:
        draw = draw_source(source, fit, np.eye(4), np.ones(4))
        observed = draw("CAL", 3)
        np.testing.assert_array_equal(draw("CAL", 3), observed)
        assert not np.array_equal(draw("HOLD", 3), observed)
        assert observed.shape == (3, LENGTH, 4)
    frame = (np.zeros(4), np.ones(4), np.eye(4))
    transforms = {(name, DIMENSION): lambda x: x[:, -1, :DIMENSION] for name in ARMS}
    result = _checked_adapter(scorer(frame, transforms, np.eye(4), np.ones(4)), observed)
    assert len(result) == 2 * (len(ARMS) + 1)
    for score in result.values():
        assert np.isneginf(score[:, :LAG - 1]).all()
        assert np.isfinite(score[:, LAG - 1:]).all()
