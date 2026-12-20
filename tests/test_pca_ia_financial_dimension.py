import numpy as np

from experiments.pca_ia_financial_dimension import SHAPE, location_shape_scores, masks
from experiments.pca_ia_matched_transfer import LENGTH, _checked_adapter
from experiments.pca_ia_risk_transport import fit_geometry


def test_dimension_masks_and_angular_scale_on_common_causal_paths():
    rng = np.random.default_rng(np.random.SeedSequence(215))
    fit = rng.normal(size=(180, 20))
    center, basis, variance = fit_geometry(fit)
    score = location_shape_scores(basis, variance, fit - center)
    assert masks(20)["HEAD4_PC2_5"].tolist() == [1, 2, 3, 4]
    assert masks(20)["SPREAD4"][[0, -1]].tolist() == [0, 19]
    assert masks(97)["TAIL4"].tolist() == [93, 94, 95, 96]
    paths = rng.normal(size=(2, LENGTH, 20))
    out = _checked_adapter(score, paths)
    scaled = score(paths * np.r_[np.ones(126), np.full(LENGTH - 126, 2.)][None, :, None])
    np.testing.assert_allclose(scaled[SHAPE], out[SHAPE], atol=1e-10)
