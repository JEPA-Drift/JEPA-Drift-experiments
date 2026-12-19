import numpy as np
import pytest

from experiments.pca_ia_matched_transfer import LENGTH, ONSET, evaluate, paired_paths, pca_scores


def test_injection_preserves_the_base_and_prefix():
    base = np.ones((3, 10, 4))
    variance = np.array([4.0, 3.0, 2.0, 1.0])
    basis = np.eye(4)
    alternatives = list(paired_paths(base, basis, variance, onset=5))
    assert len(alternatives) == 17
    for kind, support, strength, _, paths in alternatives:
        np.testing.assert_array_equal(paths[:, :, :4], np.broadcast_to(base[:, :4], paths[:, :, :4].shape))
        if kind == "MEAN":
            np.testing.assert_allclose(paths.mean(axis=0), base)
            delta = (paths[0, 0, 4] - base[0, 4]) / np.sqrt(variance)
            np.testing.assert_allclose(0.5 * (delta @ delta), strength)
        if kind == "TARGET_VOL":
            assert support == "TAIL"
            np.testing.assert_array_equal(paths[0, :, 4:, :2], base[:, 4:, :2])
    np.testing.assert_array_equal(base, 1)


def test_financial_alarm_clock_and_capped_loss():
    def draw(role, n):
        x = np.zeros((n, LENGTH, 4))
        if role == "ALT":
            x[0, ONSET - 2, 0] = 100
            x[1, ONSET - 1, 0] = 100
        else:
            x[:, 0, 0] = 8
        return x

    def score(paths):
        return {"FULL": paths[:, :, 0]}

    results = evaluate("UNIT_TEST", draw, score, np.eye(4), np.ones(4), 20, 20, 2)
    row = results.query("scenario == 'MEAN' and support == 'HEAD' and horizon_days == 60").iloc[0]
    assert (row["n_base"], row["n_signs"], row["early_rate"], row["post_onset_alarm_rate"],
            row["mean_lag_days"], row["capped_mean_loss_days"]) == (2, 2, 0.5, 0.5, 0, 30)


def test_pca_score_is_causal_at_the_fixed_deployment_length():
    rng = np.random.default_rng(np.random.SeedSequence(11))
    y = rng.normal(size=(1, 30, 4))
    changed = y.copy()
    changed[:, 20:] *= 10
    for arm, scores in pca_scores(y, np.eye(4), np.ones(4)).items():
        np.testing.assert_allclose(scores[:, :20], pca_scores(changed, np.eye(4), np.ones(4))[arm][:, :20])
        np.testing.assert_allclose(scores[:, :20], pca_scores(y[:, :20], np.eye(4), np.ones(4))[arm])


def test_bridge_rejects_noncausal_or_cross_trajectory_scorer():
    def draw(role, n):
        return np.random.default_rng(np.random.SeedSequence(13)).normal(size=(n, LENGTH, 4))

    def bad_scorer(axis):
        def score(paths):
            x = paths[:, :, 0]
            return {"FULL": x - x.mean(axis=axis, keepdims=True)}
        return score

    for axis in (0, 1):
        with pytest.raises(ValueError, match="not causal"):
            evaluate("UNIT_TEST", draw, bad_scorer(axis), np.eye(4), np.ones(4), 8, 8, 1)
