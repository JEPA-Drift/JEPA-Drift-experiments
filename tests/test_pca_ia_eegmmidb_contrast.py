import numpy as np

from experiments.pca_ia_eegmmidb_contrast import WINDOW, fit_contrast, score_arms, triplet_indices


def test_triplets_and_matched_scores_stay_inside_causal_runs():
    anchor, targets = triplet_indices([20, 25])
    np.testing.assert_array_equal(anchor, [0, 17, 18, 19, 20, 21, 22])
    np.testing.assert_array_equal(targets, anchor[:, None] + [4, 16])
    assert targets[0, 1] < 17 and np.all(targets[1:, 0] >= 17)
    light = np.random.default_rng(np.random.SeedSequence(28))
    x = light.normal(size=(40, 4))
    times = np.arange(len(x)) * .5
    model, _ = fit_contrast([x], steps=1)
    complete, prefix = score_arms(times, x, model), score_arms(times[:20], x[:20], model)
    for arm, stream in complete.items():
        np.testing.assert_array_equal(stream.supported, np.arange(len(times)) >= 2 * WINDOW - 1)
        np.testing.assert_allclose(stream.score[:20], prefix[arm].score, atol=1e-6, rtol=1e-6)
