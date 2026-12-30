"""Focused ML05 checks on toy rows of an old world; run `python -m pytest`."""
import dataclasses

import numpy as np
import pytest
import torch
from torch.distributions import Normal, kl_divergence

from experiments import dec29_l4_ml02 as ml02
from experiments import dec29_l4_ml05 as ml05
from experiments import masked_night_data as d0
from experiments import masked_night_train as j1
from experiments.masked_night_reconstruction import JEPA, initial_generator

SEED, WORLD = 20261225, 3
ARCHITECTURE = {"width": 16, "latent": 8, "depth": 1, "heads": 2, "predictor_width": 8}
RECIPE = j1.Recipe(n_pretrain=32, n_pre_dev=24, batch_size=8, epochs=3, n_dev_masks=2)
SOURCE = d0.make_world(SEED, WORLD)
ROWS = {role: d0.sample_rows(SOURCE, role, n) for role, n in (
    (d0.PRETRAIN, RECIPE.n_pretrain), (d0.PRE_DEV, RECIPE.n_pre_dev))}
ARMS = (*ml05.KL_WEIGHT, JEPA)


def fit(arm, recipe=RECIPE, **changes):
    """One toy fit."""
    options = {"pretrain": ROWS[d0.PRETRAIN], "pre_dev": ROWS[d0.PRE_DEV],
               "pretrain_role": d0.PRETRAIN, "pre_dev_role": d0.PRE_DEV, "seed": SEED,
               "world_id": WORLD, "architecture": ARCHITECTURE, **changes}
    return ml05.fit_matched(arm, recipe=recipe, **options)


@pytest.fixture(scope="module")
def fits():
    """Every arm on the same toy rows."""
    return {arm: fit(arm) for arm in ARMS}


def test_objective_is_the_gaussian_likelihood_and_the_exact_kl():
    """Both terms agree with torch.distributions, and the arms differ by the KL weight alone."""
    generator = torch.Generator().manual_seed(1)
    values, prediction, mean, log_variance = (
        torch.randn(5, n, generator=generator, dtype=torch.float64) for n in (64, 64, 8, 8))
    reconstruction, kl = ml05.objective_terms(prediction, values, mean, log_variance)
    likelihood = Normal(prediction, 1.0).log_prob(values).sum(dim=1)
    torch.testing.assert_close(reconstruction + ml05.GAUSSIAN_CONSTANT, -likelihood)
    posterior = Normal(mean, (0.5 * log_variance).exp())
    torch.testing.assert_close(kl, kl_divergence(posterior, Normal(torch.zeros_like(mean), 1.0)))
    model = ml05.Autoencoder(
        initial_generator(SEED, WORLD), stochastic=True, **ARCHITECTURE)
    inputs = values.float(), torch.zeros(5, 64, dtype=torch.bool)
    noise = ml05.posterior_noise(SEED, WORLD, d0.PRETRAIN, 0, (5, 8))
    losses = [ml05.batch_loss(arm, model, *inputs, noise)
              for arm in (ml05.VAE, ml05.STOCHASTIC_AE)]
    own = ml05.objective_terms(inputs[0], inputs[0], *model.posterior(*inputs))[1]
    torch.testing.assert_close(
        losses[0] - losses[1], own.sum(dim=1).mean(), rtol=1e-4, atol=1e-4)


def test_arms_share_batches_noise_budget_and_initial_weights(monkeypatch):
    """A zero learning rate shows the initial states, and a log shows every training input."""
    calls, batch_loss = {arm: [] for arm in ml05.KL_WEIGHT}, ml05.batch_loss

    def logged(arm, model, values, missing, noise):
        """Note the inputs of one update."""
        calls[arm].append((values.clone(), noise))
        return batch_loss(arm, model, values, missing, noise)

    monkeypatch.setattr(ml05, "batch_loss", logged)
    found = {arm: fit(arm, dataclasses.replace(RECIPE, learning_rate=0.0)) for arm in ARMS}
    assert {part.fit.updates for part in found.values()} == {RECIPE.updates}
    assert len({part.digests["initial_encoder"] for part in found.values()}) == 1
    states = {arm: part.fit.checkpoint.state for arm, part in found.items()}
    for name, tensor in states[ml05.AE].items():
        assert torch.equal(tensor, states[ml05.VAE][name])
        assert torch.equal(tensor, states[ml05.STOCHASTIC_AE][name])
        assert not name.startswith("online.") or torch.equal(tensor, states[JEPA][name])
    assert set(states[ml05.VAE]) - set(states[ml05.AE]) == {
        "log_variance.weight", "log_variance.bias"}
    normalizer = found[ml05.AE].fit.checkpoint.normalizer
    values = torch.from_numpy(normalizer.normalize(ROWS[d0.PRETRAIN])[0])
    batches = [rows for rows, _ in j1.training_batches(RECIPE, SEED, WORLD)]
    for arm in ml05.KL_WEIGHT:
        assert len(calls[arm]) == len(batches)
        assert all(torch.equal(call[0], values[rows]) for call, rows in zip(calls[arm], batches))
    draws = [[call[1] for call in calls[arm]] for arm in (ml05.VAE, ml05.STOCHASTIC_AE)]
    assert all(torch.equal(*pair) for pair in zip(*draws))
    assert not torch.equal(draws[0][0], draws[0][1])
    assert all(call[1] is None for call in calls[ml05.AE])


def test_a_fit_repeats_exactly_without_global_randomness(fits):
    """The same keys give the same state and records, and global generators stay untouched."""
    torch_state, numpy_state = torch.get_rng_state(), np.random.get_state()
    again = fit(ml05.VAE)
    assert again.digests == fits[ml05.VAE].digests and again.log == fits[ml05.VAE].log
    assert torch.equal(torch_state, torch.get_rng_state())
    np.testing.assert_equal(np.random.get_state(), numpy_state)


def test_records_follow_the_final_state(fits):
    """Each epoch has a record, and the last one is recomputed from the exported state."""
    for arm in ml05.KL_WEIGHT:
        found = fits[arm]
        assert found.fit.status == j1.COMPLETE and found.fit.checkpoint.epoch == RECIPE.epochs
        assert [record["epoch"] for record in found.log] == [1, 2, 3]
        view, last = ml05.frozen_view(arm, found.fit.checkpoint), found.log[-1]
        code = view(ROWS[d0.PRE_DEV])
        np.testing.assert_allclose(last["code_variance"], code.var(axis=0), rtol=1e-3, atol=1e-7)
        assert last["active_units"] == (np.array(last["code_variance"]) > 0.01).sum()
        mse = 2.0 * last["reconstruction"] / d0.OBS_DIM
        assert found.fit.scores[-1].mse == pytest.approx(mse)
        assert (last["kl"] is None) == (arm == ml05.AE)
        if arm != ml05.AE:
            assert len(last["kl"]) == 8 and min(last["kl"]) > -1e-6


def test_views_are_frozen_matched_and_survive_a_reload(fits, tmp_path):
    """Views have width eight, a stored state gives equal codes, and other rows are refused."""
    rows = ROWS[d0.PRETRAIN]
    usable, spent = (dataclasses.replace(fits[ml05.STOCHASTIC_AE], log=(
        {"noise_fraction": [low] + [0.5] * 7},)) for low in (0.01, 0.009))
    names = ["AE8", "VAE8", "JEPA_POOLED8", "PCA8"]
    views = ml05.frozen_views({**fits, ml05.STOCHASTIC_AE: spent}, rows)
    assert list(views) == names
    assert list(ml05.frozen_views({**fits, ml05.STOCHASTIC_AE: usable}, rows)) == [
        *names, "STOCHASTIC_AE8"]
    assert all(view(rows).shape == (32, 8) for view in views.values())
    checkpoint = fits[ml05.VAE].fit.checkpoint
    j1.save_checkpoint(checkpoint, tmp_path / "VAE.pt")
    loaded = ml05.frozen_view(ml05.VAE, j1.load_checkpoint(tmp_path / "VAE.pt"))
    assert loaded.state_sha256 == fits[ml05.VAE].digests["checkpoint"]
    np.testing.assert_array_equal(loaded(rows), views["VAE8"](rows))
    with pytest.raises(ValueError, match="share the PRETRAIN rows"):
        ml05.frozen_views(fits, rows[::-1])


def test_odd_codes_use_the_declared_center():
    """A linear view gives x - center, and the size covers both x and its reflection."""
    paths = np.random.default_rng(0).standard_normal((2, 5, 64))
    center, view = np.linspace(-1.0, 1.0, 64), ml05.View("TOY", "", lambda rows: rows[:, :8])
    codes, size = ml05.encode_paths(view, paths, center)
    np.testing.assert_array_equal(codes[ml05.RAW], paths[..., :8])
    np.testing.assert_allclose(codes[ml05.ODD], (paths - center)[..., :8], atol=1e-12)
    both = np.abs(np.stack([paths, 2.0 * center - paths]))[..., :8]
    np.testing.assert_array_equal(size, both.max(axis=(0, 1, 2)))


def test_custom_clock_changes_ticks_81_to_144_alone():
    """The twin differs in the episode only, X2 starts at tick 81 and L64 counts from one."""
    target = d0.make_target(SOURCE, d0.MEAN, d0.KL_LEVELS[1])
    alt, twin = (ml05.draw_paths(SOURCE, d0.ALT, d0.CLEAN, range(2), target, twin=twin)
                 for twin in (False, True))
    assert alt.shape == (2, 180, 64)
    changed = (alt != twin).any(axis=(0, 2))
    np.testing.assert_array_equal(np.flatnonzero(changed) + 1, np.arange(81, 145))
    clean, scaled = (ml05.draw_paths(SOURCE, d0.NORM, condition, range(2))
                     for condition in (d0.CLEAN, d0.PRIVATE_SCALE_X2))
    ratio = scaled / clean
    assert (ratio[:, 80:, 48:] == 2.0).all()
    assert (ratio[:, :80] == 1.0).all() and (ratio[..., :48] == 1.0).all()
    np.testing.assert_array_equal(
        ml05.useful_loss([80, 81, 144, 145, -1, 0]), [64, 1, 64, 64, 64, np.nan])


def test_streams_are_disjoint_and_inputs_are_checked():
    """The AIM counts fit outside ML02, and undeclared or incomplete inputs raise."""
    n_cal, n_hold, n_alt = ml02.COUNTS["AIM"]
    counts = {d0.NORM: 32, d0.CAL: n_cal, d0.HOLD: n_hold, d0.ALT: n_alt}
    used = [base for role in ml05.OFFSETS for base in ml05.bases_of(role, counts.get(role, 1))]
    assert len(set(used)) == len(used) and not set(used) & set(ml02.BAND)
    assert ml05.WORLD_ID not in (151, 152)
    with pytest.raises(ValueError, match="n_base"):
        ml05.bases_of(d0.CAL, 9001)
    missing = ROWS[d0.PRETRAIN].copy()
    missing[0, 5] = np.nan
    for changes in ({"pretrain_role": d0.HOLD}, {"pre_dev_role": d0.ALT}, {"pretrain": missing}):
        with pytest.raises(ValueError):
            fit(ml05.AE, **changes)
