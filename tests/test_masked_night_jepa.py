"""Focused J0 model checks; run `python -m pytest` from the repository root."""
import numpy as np
import pytest
import torch

from experiments import masked_night_jepa as j0
from experiments import masked_night_tokens as m0

SEED, BATCH, LATENT = 20261225, 5, 4
ENCODER = {"width": 16, "latent": LATENT, "depth": 1, "heads": 2}
MASK = m0.sample_mask(m0.MaskConfig(m0.WHOLE_GROUPS, 16, 4), np.random.default_rng(SEED))
CONTEXT, TARGET = MASK.context.tolist(), MASK.target.tolist()
both_regs = pytest.mark.parametrize("use_reg", [True, False], ids=["reg", "no_reg"])


@pytest.fixture
def inputs():
    generator = _generator(1)
    values = torch.randn(BATCH, m0.OBS_DIM, generator=generator)
    return values, torch.rand(BATCH, m0.OBS_DIM, generator=generator) < 0.2


def _generator(seed=SEED):
    return torch.Generator().manual_seed(seed)


def _model(seed=SEED, **changes):
    return j0.MaskedJEPA(_generator(seed), **{**ENCODER, "predictor_width": 8, **changes})


def _copies(module):
    return [parameter.detach().clone() for parameter in module.parameters()]


def _same(first, second):
    return len(first) == len(second) and all(map(torch.equal, first, second))


def _online_step(model, inputs):
    trainable = [p for p in model.parameters() if p.requires_grad]
    prediction, target = model(*inputs, MASK)
    assert prediction.requires_grad and not target.requires_grad
    (prediction - target).square().mean().backward()
    torch.optim.SGD(trainable, lr=0.1).step()
    return trainable


@both_regs
def test_teacher_encodes_the_full_row_before_selecting(inputs, use_reg):
    model = _model(use_reg=use_reg)
    values, missing = inputs
    target = model(values, missing, MASK)[1]
    full_row = model.teacher(values, missing, j0.ALL_COLUMNS)
    torch.testing.assert_close(target, full_row[:, TARGET])
    assert not torch.allclose(target, model.teacher(values, missing, TARGET), atol=1e-3)
    shifted = values.clone()
    shifted[:, CONTEXT] += 1.0
    assert not torch.allclose(target, model(shifted, missing, MASK)[1], atol=1e-3)


@both_regs
def test_hidden_targets_never_reach_the_prediction(inputs, use_reg):
    model = _model(use_reg=use_reg)
    values, missing = inputs
    prediction, target = model(values, missing, MASK)
    hidden, flipped = values.clone(), missing.clone()
    hidden[:, TARGET] += 3.0
    flipped[:, TARGET] = ~missing[:, TARGET]
    for changed in ((hidden, missing), (values, flipped), (hidden, flipped)):
        again, moved = model(*changed, MASK)
        assert torch.equal(prediction, again) and not torch.equal(target, moved)
    flipped[:, CONTEXT[0]] = ~missing[:, CONTEXT[0]]
    assert not torch.equal(prediction, model(values, flipped, MASK)[0])


@both_regs
def test_outputs_are_feature_latents_without_reg(inputs, use_reg):
    model = _model(use_reg=use_reg)
    lengths = []
    for encoder in (model.online, model.teacher):
        encoder.blocks.register_forward_pre_hook(
            lambda module, args: lengths.append(args[0].shape[1]))
    prediction, target = model(*inputs, MASK)
    assert lengths == [len(CONTEXT) + use_reg, m0.OBS_DIM + use_reg]
    assert prediction.shape == target.shape == (BATCH, len(TARGET), LATENT)
    latents = model.online(*inputs, j0.ALL_COLUMNS)
    assert latents.shape == (BATCH, m0.OBS_DIM, LATENT)
    torch.testing.assert_close(model.encode(*inputs), latents.mean(dim=1))


def test_reg_switch_changes_only_reg(inputs):
    on, off = _model(), _model(use_reg=False)
    shared, full = dict(off.named_parameters()), dict(on.named_parameters())
    assert full.keys() - shared.keys() == {"online.reg", "teacher.reg"}
    assert all(torch.equal(full[name], shared[name]) for name in shared)
    assert not torch.allclose(on.encode(*inputs), off.encode(*inputs))


def test_default_sizes(inputs):
    model = j0.MaskedJEPA(_generator())
    prediction, target = model(*inputs, MASK)
    assert prediction.shape == target.shape == (BATCH, len(TARGET), 8)
    assert len(model.online.blocks.layers) == 2 and model.encode(*inputs).shape == (BATCH, 8)


def test_online_optimization_alone_leaves_the_teacher(inputs):
    model = _model()
    online, teacher = _copies(model.online), _copies(model.teacher)
    pointers = {p.data_ptr() for p in model.online.parameters()}
    assert _same(online, teacher)
    assert pointers.isdisjoint(p.data_ptr() for p in model.teacher.parameters())
    trainable = _online_step(model, inputs)
    assert len(trainable) == len([*model.online.parameters(), *model.predictor.parameters()])
    assert all(p.grad.isfinite().all() and p.grad.any() for p in trainable)
    assert all(p.grad is None for p in model.teacher.parameters())
    assert not _same(online, _copies(model.online))
    model.eval()
    model(*inputs, MASK)
    model.train()
    assert _same(teacher, _copies(model.teacher))


def test_ema_step_is_exact_and_explicit(inputs):
    model = _model()
    _online_step(model, inputs)
    online, teacher = _copies(model.online), _copies(model.teacher)
    assert not _same(online, teacher)
    expected = [0.75 * old + 0.25 * new for old, new in zip(teacher, online)]
    for momentum, result in ((0.75, expected), (1.0, expected), (0.0, online)):
        model.ema_step(momentum)
        assert _same(result, _copies(model.teacher)) and _same(online, _copies(model.online))
    for momentum in (-0.1, 1.1, float("nan")):
        with pytest.raises(ValueError, match="momentum"):
            model.ema_step(momentum)


def test_initialization_replays_without_the_process_rng(inputs):
    before = torch.get_rng_state()
    first, second = _model(), _model()
    first(*inputs, MASK)
    assert torch.equal(before, torch.get_rng_state())
    assert _same(_copies(first), _copies(second))
    assert not _same(_copies(first), _copies(_model(SEED + 1)))
    encoder = j0.FeatureEncoder(_generator(), **ENCODER)
    assert _same(_copies(encoder), _copies(first.online))


@pytest.mark.parametrize("context, target", [
    ([0, 1], [1, 2]), ([], [1]), ([0], []), ([0], [64]), ([-1], [1]), ([0, 0], [1])])
def test_invalid_columns_are_rejected(inputs, context, target):
    columns = [np.array(side, dtype=np.int64) for side in (context, target)]
    with pytest.raises(ValueError):
        _model()(*inputs, m0.ColumnMask(*columns, MASK.config))


def test_invalid_construction_and_batches_are_rejected(inputs):
    for changes in ({"depth": 0}, {"heads": 3}, {"latent": 0}, {"predictor_width": 9}):
        with pytest.raises(ValueError):
            _model(**changes)
    with pytest.raises(ValueError, match="generator"):
        j0.MaskedJEPA(None)
    with pytest.raises(ValueError, match="batch"):
        _model()(*[array[0] for array in inputs], MASK)
