import numpy as np
import pytest
import torch

from experiments.jepa_cond.robust_latent_stress import CONTEXT as BURN, FIRST, WINDOW, _scan
from experiments.pca_ia_continuous import _block
from experiments.robust_ema_jepa import CONTEXT, HORIZONS, MODES, TARGET, fit_jepa, pair_indices

STEPS = 5
DIM = 2


def _cohort():
    rng = np.random.default_rng(np.random.SeedSequence(41))
    return [np.sin(np.arange(n)[:, None] / (3. + np.arange(3))) + .3 * rng.standard_normal((n, 3)) for n in (80, 60)]


@pytest.fixture(scope="module")
def fitted():
    segments = _cohort()
    return segments, {mode: fit_jepa(segments, DIM, mode=mode, steps=STEPS) for mode in MODES}


def test_pairs_keep_every_horizon_target_inside_the_context_segment():
    lengths = (30, 3, 12, 40, 25)
    contexts, targets = pair_indices(lengths, HORIZONS)
    starts = np.cumsum([0] + [max(n - CONTEXT + 1, 0) for n in lengths])
    assert len(contexts) == sum(max(n - 2 * CONTEXT + 2 - max(HORIZONS), 0) for n in lengths) == 23
    last = {}
    for c, row in zip(contexts, targets, strict=True):
        segment = np.searchsorted(starts, c, side="right") - 1
        end = c - starts[segment] + CONTEXT - 1
        for h, j in zip(HORIZONS, row, strict=True):
            assert np.searchsorted(starts, j, side="right") - 1 == segment and j - starts[segment] == end + h
        last[int(segment)] = int(end) + max(HORIZONS) + TARGET - 1
    assert last == {0: 29, 3: 39, 4: 24}


@pytest.mark.parametrize("mode", MODES)
def test_embeddings_and_residual_prefixes_ignore_future_rows(fitted, mode):
    segments, models = fitted
    model, x, k = models[mode], segments[0], 50
    changed = x.copy()
    changed[k:] += 2.
    before, after = model.encode(x), model.encode(changed)
    for full, perturbed in zip(before, after, strict=True):
        np.testing.assert_array_equal(perturbed[:k], full[:k])
    assert not np.array_equal(after[0][k:], before[0][k:])
    rows = np.arange(len(x))
    np.testing.assert_array_equal(np.isfinite(before[0]).all(axis=1), rows >= CONTEXT - 1)
    teacher_rows = (rows >= CONTEXT - 1) & (model.teacher is not None)
    np.testing.assert_array_equal(np.isfinite(before[1]).all(axis=1), teacher_rows)
    now = len(x) - 1
    for head, h in enumerate(HORIZONS):
        residual = model.residual(x, h)
        np.testing.assert_array_equal(model.residual(changed, h)[:k], residual[:k])
        np.testing.assert_array_equal(np.isfinite(residual).all(axis=1), rows >= h + CONTEXT + TARGET - 2)
        with torch.no_grad():
            state = torch.as_tensor(before[0][now - h - TARGET + 1], dtype=torch.float32)[None]
            prediction = model.predictor(state).view(len(HORIZONS), DIM)[head].double().numpy()
        current = before[1][now] if model.teacher is not None else model.moment(x[now - TARGET + 1:][None])[0]
        np.testing.assert_allclose(residual[now] + prediction, current, rtol=1e-5, atol=1e-6)


def test_short_inference_windows_keep_shapes_and_nan_warm_up(fitted):
    segments, models = fitted
    model, x, h = models["EMA_ALIGNED"], segments[1], 4
    for n in (0, 1, CONTEXT - 1, CONTEXT, h + CONTEXT + TARGET - 2, h + CONTEXT + TARGET - 1):
        online, target = model.encode(x[:n])
        residual = model.residual(x[:n], h)
        assert online.shape == target.shape == residual.shape == (n, DIM)
        finite = [int(np.isfinite(z).all(axis=1).sum()) for z in (online, target, residual)]
        assert finite == [max(n - CONTEXT + 1, 0)] * 2 + [max(n - h - CONTEXT - TARGET + 2, 0)]
    for segment, horizon in ((x, 2), (x, True), (x, 4.), (x[:, :2], h), (x[:, 0], h), (np.full_like(x, np.nan), h)):
        with pytest.raises(ValueError):
            model.residual(segment, horizon)


def test_ema_teacher_moves_without_gradients_and_keeps_finite_rank():
    segments = _cohort()
    torch_state, numpy_state = torch.get_rng_state(), np.random.get_state()[1].copy()
    model, again = (fit_jepa(segments, DIM, mode="EMA_ALIGNED", steps=STEPS) for _ in range(2))
    torch.testing.assert_close(torch.get_rng_state(), torch_state)
    np.testing.assert_array_equal(np.random.get_state()[1], numpy_state)
    info = model.diagnostics
    assert info["steps"] == STEPS and info["fit_pairs"] == len(model.contexts) == 92
    assert info["teacher_movement"] > 0 and info["elapsed_s"] >= 0 and np.isfinite(info["last_loss"])
    for side in ("online", "teacher"):
        assert 0 < info[f"{side}_effective_rank"] <= DIM + 1e-9 and 1 <= info[f"{side}_numerical_rank"] <= DIM
    assert all(not p.requires_grad and p.grad is None for p in model.teacher.parameters())
    assert any(not torch.equal(a, b) for a, b in zip(model.teacher.parameters(), model.online.parameters()))
    for a, b in zip(model.teacher.parameters(), again.teacher.parameters(), strict=True):
        torch.testing.assert_close(a, b)


def test_controls_share_initialization_and_preserve_target_geometry(fitted):
    segments, models = fitted
    start = fit_jepa(segments, DIM, mode="EMA_ALIGNED", steps=0).online.state_dict()
    for mode in MODES:
        for key, value in fit_jepa(segments, DIM, mode=mode, steps=0).online.state_dict().items():
            assert torch.equal(value, start[key])
        np.testing.assert_array_equal(models[mode].contexts, models["EMA_ALIGNED"].contexts)
    frozen = models["FROZEN_RANDOM"]
    assert all(torch.equal(value, start[key]) for key, value in frozen.teacher.state_dict().items())
    assert frozen.diagnostics["teacher_movement"] == 0
    aligned, shuffled = models["EMA_ALIGNED"].targets, models["EMA_SHUFFLED"].targets
    for mode in ("FROZEN_RANDOM", "MOMENT_CROSS"):
        np.testing.assert_array_equal(models[mode].targets, aligned)
    np.testing.assert_array_equal(shuffled - shuffled[:, :1], aligned - aligned[:, :1])
    assert sorted(map(tuple, shuffled)) == sorted(map(tuple, aligned)) and not np.array_equal(shuffled, aligned)
    moment = models["MOMENT_CROSS"]
    assert moment.teacher is None and np.isnan(moment.encode(segments[0])[1]).all()
    assert all(np.isnan(moment.diagnostics[key]) for key in ("teacher_movement", "teacher_effective_rank", "decay"))
    assert len({model.diagnostics["target"] for model in models.values()}) == len(MODES)


def test_invalid_fits_are_rejected():
    good = _cohort()
    with pytest.raises(ValueError, match="no FIT segment"):
        fit_jepa([x[:2 * CONTEXT - 2 + max(HORIZONS)] for x in good], DIM, mode="EMA_ALIGNED", steps=1)
    base = dict(segments=good, dimension=DIM, mode="EMA_ALIGNED", steps=1)
    for change in (dict(segments=[]), dict(segments=[np.full((40, 3), np.nan)]),
                   dict(segments=[good[0], good[1][:, :2]]), dict(dimension=0), dict(dimension=2 * 3 + 1),
                   dict(mode="EMA_RANDOM"), dict(steps=-1), dict(horizons=()), dict(horizons=(0, 4)),
                   dict(horizons=(4, 4))):
        with pytest.raises(ValueError):
            fit_jepa(**(base | change))


def test_synthetic_monitor_matches_hapt_score_after_common_burn():
    rng = np.random.default_rng(np.random.SeedSequence(13))
    features = rng.standard_normal((2, 70, DIM))
    expected = np.stack([_block(x, "TWO_WINDOW_MEAN", WINDOW, None, 1.) for x in features])
    expected = np.pad(expected, ((0, 0), (FIRST, 0)), constant_values=-np.inf)
    expected[:, :BURN] = -np.inf
    np.testing.assert_array_equal(_scan(features), expected)
