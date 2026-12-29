"""Focused synthetic checks of the 26-column matched encoders."""
import numpy as np
import pytest
import torch

from experiments import ecb29_l01_columns as c0
from experiments import masked_night_jepa as j0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_tokens as m0

SEED, BATCH, N_COLUMNS, N_TARGET = 20261229, 5, 26, 7
ENCODER = {"width": 16, "latent": 4, "depth": 1, "heads": 2}
ARCHITECTURE = {**ENCODER, "predictor_width": 8}
LATENT = ENCODER["latent"]
MASK = c0.sample_input_mask(N_COLUMNS, N_TARGET, np.random.default_rng(SEED))
CONTEXT, TARGET = MASK.context.tolist(), MASK.target.tolist()
both_models = pytest.mark.parametrize("model_class", [c0.InputJEPA, c0.InputReconstruction])


def _generator(seed=SEED):
    return torch.Generator().manual_seed(seed)


def _inputs(n_columns=N_COLUMNS):
    generator = _generator(1)
    values = torch.randn(BATCH, n_columns, generator=generator)
    return values, torch.rand(BATCH, n_columns, generator=generator) < 0.2


def _model(model_class):
    return model_class(_generator(), n_columns=N_COLUMNS, **ARCHITECTURE)


def _frozen_random():
    encoder = c0.InputEncoder(_generator(), n_columns=N_COLUMNS, **ENCODER)
    return encoder.requires_grad_(False).eval()


def _same_state(first, second):
    first, second = first.state_dict(), second.state_dict()
    return first.keys() == second.keys() and all(
        torch.equal(first[name], second[name]) for name in first)


def test_every_path_maps_26_columns_to_the_declared_shapes():
    inputs, frozen = _inputs(), _frozen_random()
    jepa, reconstruction = _model(c0.InputJEPA), _model(c0.InputReconstruction)
    prediction, latents = jepa(*inputs, MASK)
    assert prediction.shape == latents.shape == (BATCH, N_TARGET, LATENT)
    assert prediction.requires_grad and not latents.requires_grad
    outputs = reconstruction(*inputs, MASK)
    assert all(output.shape == (BATCH, N_TARGET) for output in outputs)
    assert torch.equal(outputs[1], inputs[0][:, TARGET])
    assert torch.equal(outputs[2], ~inputs[1][:, TARGET])
    assert jepa.online.tokenizer.identity.weight.shape == (N_COLUMNS, ENCODER["width"])
    assert jepa.online(*inputs, CONTEXT).shape == (BATCH, N_COLUMNS - N_TARGET, LATENT)
    embedding = frozen.encode(*inputs)
    assert embedding.shape == (BATCH, LATENT)
    for model in (jepa, reconstruction):
        torch.testing.assert_close(model.encode(*inputs).detach(), embedding)


@both_models
def test_context_encoding_and_prediction_ignore_excluded_columns(model_class):
    model, (values, missing) = _model(model_class), _inputs()
    encoded = model.online(values, missing, MASK.context)
    prediction = model(values, missing, MASK)[0]
    hidden, flipped = values.clone(), ~missing
    hidden[:, TARGET] += 3.0
    flipped[:, CONTEXT] = missing[:, CONTEXT]
    for changed in ((hidden, missing), (values, flipped), (hidden, flipped)):
        assert torch.equal(encoded, model.online(*changed, MASK.context))
        assert torch.equal(prediction, model(*changed, MASK)[0])
    hidden[:, CONTEXT] += 1.0
    assert not torch.allclose(encoded, model.online(hidden, missing, MASK.context))


def test_missing_entries_are_value_neutral_and_explicit():
    encoder, (values, missing) = _frozen_random(), _inputs()
    embedding = encoder.encode(values, missing)
    assert missing.any()
    assert torch.equal(embedding, encoder.encode(values.masked_fill(missing, 9.0), missing))
    assert not torch.allclose(embedding, encoder.encode(values, torch.zeros_like(missing)))


def test_caller_column_order_is_preserved():
    encoder, (values, missing) = _frozen_random(), _inputs()
    columns = [20, 3, 11]
    tokens = encoder.tokenizer(values, missing, np.arange(N_COLUMNS))
    torch.testing.assert_close(encoder.tokenizer(values, missing, columns), tokens[:, columns])
    torch.testing.assert_close(
        encoder(values, missing, columns)[:, [1, 2, 0]],
        encoder(values, missing, [3, 11, 20]), rtol=0.0, atol=1e-5)
    reversed_inputs = values.flip(1), missing.flip(1)
    assert not torch.allclose(encoder.encode(values, missing), encoder.encode(*reversed_inputs))


def test_masks_and_weights_replay_from_local_generators():
    torch_state, numpy_state = torch.get_rng_state(), np.random.get_state()
    first, second = np.random.default_rng(SEED), np.random.default_rng(SEED)
    drawn = set()
    for _ in range(50):
        mask, again = (c0.sample_input_mask(N_COLUMNS, N_TARGET, rng) for rng in (first, second))
        assert np.array_equal(mask.context, again.context)
        assert np.array_equal(mask.target, again.target)
        assert sorted([*mask.context, *mask.target]) == list(range(N_COLUMNS))
        assert mask.target.size == N_TARGET and mask.config is None
        assert (np.diff(mask.context) > 0).all() and (np.diff(mask.target) > 0).all()
        drawn.add(tuple(mask.target.tolist()))
    assert len(drawn) > 1
    for model_class in (c0.InputJEPA, c0.InputReconstruction):
        assert _same_state(_model(model_class), _model(model_class))
    assert torch.equal(torch_state, torch.get_rng_state())
    np.testing.assert_equal(np.random.get_state(), numpy_state)


@pytest.mark.parametrize("model_class, historical_class", [
    (c0.InputJEPA, j0.MaskedJEPA), (c0.InputReconstruction, a0.MaskedReconstruction)])
def test_historical_width_replays_historical_weights_and_outputs(model_class, historical_class):
    model = model_class(_generator(), n_columns=m0.OBS_DIM, **ARCHITECTURE)
    historical = historical_class(_generator(), **ARCHITECTURE)
    assert _same_state(model, historical)
    inputs = _inputs(m0.OBS_DIM)
    mask = c0.sample_input_mask(m0.OBS_DIM, 20, np.random.default_rng(SEED))
    assert all(map(torch.equal, model(*inputs, mask), historical(*inputs, mask)))
    assert torch.equal(model.encode(*inputs), historical.encode(*inputs))


@both_models
def test_64_inputs_and_malformed_batches_are_rejected(model_class):
    model, (values, missing), wide = _model(model_class), _inputs(), _inputs(64)
    batches = [
        wide, (wide[0], missing), (values, missing.float()), (values, missing[:, :-1]),
        (values[:, :-1], missing[:, :-1]), (values[0], missing[0])]
    for batch in batches:
        with pytest.raises(ValueError):
            model(*batch, MASK)
        with pytest.raises(ValueError):
            model.encode(*batch)


@both_models
@pytest.mark.parametrize("context, target", [
    ([0, 1], [1, 2]), ([], [1]), ([0], []), ([0], [26]), ([63], [1]), ([-1], [1]),
    ([0, 0], [1]), ([0], [1, 1]), ([0.5], [1]), ([[0, 2]], [1])])
def test_malformed_masks_are_rejected(model_class, context, target):
    mask = m0.ColumnMask(np.array(context), np.array(target), None)
    with pytest.raises(ValueError):
        _model(model_class)(*_inputs(), mask)


def test_invalid_construction_is_rejected():
    for changes in ({"n_columns": 1}, {"n_columns": 65}, {"n_columns": True},
                    {"n_columns": 26.0}, {"latent": 0}, {"heads": 3}):
        with pytest.raises(ValueError):
            c0.InputEncoder(_generator(), **{"n_columns": N_COLUMNS, **ENCODER, **changes})
    with pytest.raises(ValueError, match="generator"):
        c0.InputEncoder(None, n_columns=N_COLUMNS, **ENCODER)
    for n_target in (0, N_COLUMNS):
        with pytest.raises(ValueError, match="n_target"):
            c0.sample_input_mask(N_COLUMNS, n_target, np.random.default_rng(SEED))
    with pytest.raises(ValueError, match="rng"):
        c0.sample_input_mask(N_COLUMNS, N_TARGET, SEED)
