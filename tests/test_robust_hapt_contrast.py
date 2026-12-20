import numpy as np
import pytest
import torch

from experiments.pca_ia_hapt_bridge import BATCH, lag_windows
from experiments.robust_hapt_contrast import ARMS, DISTANT, WINDOW, fit_contrast, triplet_indices

STEPS = 5
DIM = 4


def _cohort():
    rng = np.random.default_rng(np.random.SeedSequence(43))
    return [np.sin(np.arange(n)[:, None] / (4. + np.arange(3))) + .3 * rng.standard_normal((n, 3))
            for n in (200, 150, 40)]


@pytest.fixture(scope="module")
def fitted():
    segments = _cohort()
    return segments, fit_contrast(segments, DIM, steps=STEPS)


@pytest.mark.parametrize("window", (1, 3, WINDOW))
def test_triplets_are_unpadded_crops_inside_one_segment(window):
    lengths = (5 * window - 1, 5 * window, 1, 12 * window, 0, 7 * window + 3)
    segments = [np.c_[np.full(n, s), np.arange(n)].astype(float) for s, n in enumerate(lengths)]
    crops = np.concatenate([lag_windows(x, window) for x in segments])
    anchors, targets = triplet_indices(lengths, window)
    assert len(anchors) == sum(max(n - 5 * window + 1, 0) for n in lengths) == 9 * window + 6
    seen = {}
    for a, (adjacent, distant) in zip(anchors, targets, strict=True):
        segment, start = crops[a, 0]
        np.testing.assert_array_equal(crops[a, :, 1], start + np.arange(window))
        for j, lead in ((adjacent, window), (distant, DISTANT * window)):
            np.testing.assert_array_equal(crops[j, :, 0], segment)
            np.testing.assert_array_equal(crops[j, :, 1], start + lead + np.arange(window))
        seen.setdefault(int(segment), []).append(int(start))
    assert seen == {s: list(range(n - 5 * window + 1)) for s, n in enumerate(lengths) if n >= 5 * window}


def test_unit_embeddings_keep_warm_up_and_ignore_future_rows(fitted):
    segments, model = fitted
    x, k = segments[0], 120
    changed = x.copy()
    changed[k:] += 2.
    before, after = model.encode(x), model.encode(changed)
    assert set(before) == set(after) == set(ARMS)
    rows = np.arange(len(x))
    for arm in ARMS:
        z = before[arm]
        assert z.shape == (len(x), DIM)
        np.testing.assert_array_equal(np.isfinite(z).all(axis=1), rows >= WINDOW - 1)
        np.testing.assert_array_equal(np.isnan(z).all(axis=1), rows < WINDOW - 1)
        np.testing.assert_allclose(np.linalg.norm(z[WINDOW - 1:], axis=1), 1, rtol=1e-6)
        np.testing.assert_array_equal(after[arm][:k], z[:k])
        assert not np.array_equal(after[arm][k:], z[k:])
    for n in (0, 1, WINDOW - 1, WINDOW, 5 * WINDOW - 1):
        for arm, z in model.encode(x[:n]).items():
            assert z.shape == (n, DIM) and np.isfinite(z).all(axis=1).sum() == max(n - WINDOW + 1, 0)
            np.testing.assert_allclose(z, before[arm][:n], rtol=0, atol=1e-5)


def test_matched_arms_share_one_balanced_schedule_and_keep_finite_rank(fitted):
    segments, model = fitted
    torch_state, numpy_state = torch.get_rng_state(), np.random.get_state()[1].copy()
    again, start = fit_contrast(segments, DIM, steps=STEPS), fit_contrast(segments, DIM, steps=0)
    torch.testing.assert_close(torch.get_rng_state(), torch_state)
    np.testing.assert_array_equal(np.random.get_state()[1], numpy_state)
    pairs = sum(max(len(x) - 5 * WINDOW + 1, 0) for x in segments)
    assert pairs == len(model.anchors) == 252 and model.schedule.shape == (STEPS, BATCH)
    counts = np.bincount(model.schedule.ravel(), minlength=pairs)
    assert len(counts) == pairs and counts.max() - counts.min() <= 1
    np.testing.assert_array_equal(again.schedule, model.schedule)
    assert [row["arm"] for row in model.diagnostics] == list(ARMS)
    for row in model.diagnostics:
        assert row["steps"] == STEPS and row["fit_pairs"] == pairs and row["training_seconds"] >= 0
        assert np.isfinite(row["last_loss"]) and 0 <= row["fit_ranking_accuracy"] <= 1
        assert 1 <= row["numerical_rank"] <= DIM and 0 < row["effective_rank"] <= DIM + 1e-9
    for arm in ARMS:
        assert model.encoders[arm][1].in_features == WINDOW * segments[0].shape[1]
        trained, initial, repeat = (m.encoders[arm].state_dict() for m in (model, start, again))
        assert any(not torch.equal(trained[key], initial[key]) for key in trained)
        for key in trained:
            torch.testing.assert_close(trained[key], repeat[key])
    linear = model.encoders["CONTRAST_LINEAR"][1]
    flat = lag_windows(segments[1], WINDOW).reshape(-1, WINDOW * segments[1].shape[1])
    raw = flat @ linear.weight.double().numpy().T + linear.bias.double().numpy()
    np.testing.assert_allclose(model.encode(segments[1])["CONTRAST_LINEAR"][WINDOW - 1:],
                               raw / np.linalg.norm(raw, axis=1, keepdims=True), atol=1e-5)


def test_pooled_training_preserves_triplet_schedule_and_uses_crop_means(fitted):
    segments, flat_model = fitted
    pooled = fit_contrast(segments, DIM, steps=STEPS, arms=("CONTRAST_LINEAR",), pool_lags=True)
    np.testing.assert_array_equal(pooled.anchors, flat_model.anchors)
    np.testing.assert_array_equal(pooled.targets, flat_model.targets)
    np.testing.assert_array_equal(pooled.schedule, flat_model.schedule)
    x = segments[0]
    embedded = pooled.encode(x)["CONTRAST_LINEAR"][WINDOW - 1:]
    layer = pooled.encoders["CONTRAST_LINEAR"][-1]
    projected = lag_windows(x, WINDOW).mean(axis=1) @ layer.weight.double().numpy().T + layer.bias.double().numpy()
    np.testing.assert_allclose(embedded, projected / np.linalg.norm(projected, axis=1, keepdims=True), atol=1e-6)


def test_invalid_fits_and_segments_are_rejected(fitted):
    segments, model = fitted
    with pytest.raises(ValueError, match="no FIT segment"):
        fit_contrast([x[:5 * WINDOW - 1] for x in segments], DIM, steps=1)
    bad = segments[0].copy()
    bad[7, 1] = np.inf
    base = dict(segments=segments, dimension=DIM, steps=1)
    for change in (dict(segments=[]), dict(segments=[segments[0], bad]), dict(segments=[np.full((80, 3), np.nan)]),
                   dict(segments=[segments[0], segments[1][:, :2]]), dict(segments=[segments[0][:, 0]]),
                   dict(dimension=1), dict(dimension=2.), dict(window=0), dict(steps=-1), dict(seed=-1)):
        with pytest.raises(ValueError):
            fit_contrast(**(base | change))
    for segment in (bad, segments[0][:, :2], segments[0][:, 0]):
        with pytest.raises(ValueError):
            model.encode(segment)
