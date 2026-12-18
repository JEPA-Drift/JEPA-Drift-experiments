from importlib.util import find_spec

import numpy as np
import pytest
import torch

from experiments.jepa_fast import train


def _module():
    assert find_spec('experiments.jepa_cond.mask_repair'), 'The bounded P2 mask repair module is missing'
    from experiments.jepa_cond import mask_repair

    return mask_repair


def test_training_masks_preserve_visible_context_and_heldout_cardinality():
    repair = _module()
    original, fixed, held = repair.mask_banks('F1_SYNTH_PARAM', 0)
    assert original.shape == fixed.shape == (80, 20)
    assert set(original.sum(axis=1)) <= {6, 7, 8, 9, 10}
    assert set(held.sum(axis=1)) == {6, 7, 8, 9, 10}
    assert np.all(fixed.sum(axis=1) == 10)
    assert np.all(fixed >= original) and len({row.tobytes() for row in fixed}) == 80
    assert not {row.tobytes() for row in held} & {row.tobytes() for row in np.vstack((original, fixed))}
    with pytest.raises(ValueError):
        repair.check_masks(np.zeros((1, 20), dtype=bool))
    with pytest.raises(ValueError):
        repair.check_masks(np.ones((1, 20), dtype=bool))
    model = train.make_model(train.FitSpec('F1_SYNTH_PARAM', 0, 'RMLP_GATE', 20, 512))
    x = torch.linspace(-1, 1, 20).expand(4, -1)
    h = torch.as_tensor(original[0])
    loading = torch.ones(20) / 20**.5
    before = train.neutralize(x, loading, h)
    after = train.neutralize(x + h * 42, loading, h)
    torch.testing.assert_close(model.context(before, h), model.context(after, h), rtol=0, atol=0)


@pytest.mark.parametrize('k', [6, 8, 10])
def test_restricted_linear_targets_have_finite_rank(k):
    repair = _module()
    rng = np.random.default_rng(np.random.SeedSequence(11))
    hidden = torch.arange(20) < k
    x = torch.as_tensor(rng.standard_normal((1024, 20)), dtype=torch.float64)
    model = train.make_model(train.FitSpec('F1_SYNTH_PARAM', 0, 'L_ADD', 20, 1024)).double()
    spectrum = repair.spectrum(model.targets(x, hidden).detach())
    assert spectrum['rank'] == min(k, 8)
    assert len(spectrum['singular_values']) == 8


def test_fullreg_removes_only_the_two_masked_penalties():
    repair = _module()
    rng = np.random.default_rng(np.random.SeedSequence(2))
    x = torch.as_tensor(rng.standard_normal((512, 20)), dtype=torch.float32)
    loading = torch.ones(20) / 20**.5
    _, fixed, _ = repair.mask_banks('F1_SYNTH_PARAM', 0)
    bank = torch.as_tensor(fixed)
    model = train.make_model(train.FitSpec('F1_SYNTH_PARAM', 0, 'L_ADD', 20, 512))
    anchors = train.fit_anchors(model, x, loading, bank, False)
    loss, prediction, regularizer, _ = train.one_update(model, x[:128], bank[:4], loading, anchors, None, False, False)
    actual, own, penalty = repair.objective(model, x[:128], bank[:4], loading, anchors, full_only=False)
    torch.testing.assert_close(actual, loss)
    torch.testing.assert_close(own, prediction)
    torch.testing.assert_close(penalty, regularizer)
    _, own_full, penalty_full = repair.objective(model, x[:128], bank[:4], loading, anchors, full_only=True)
    full = model.encode_full(train.neutralize(x[:128], loading)) / anchors['full']
    torch.testing.assert_close(own_full, prediction)
    torch.testing.assert_close(penalty_full, train.vicreg(full) / 3)
