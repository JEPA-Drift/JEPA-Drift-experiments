import copy
import math
from itertools import permutations

import numpy as np
import pytest
import torch

from experiments import jr_gaussian_data as data
from experiments import jr_gaussian_diagnostics as diag
from jepadrift.jepa import gaussian_adapter as legacy
from jepadrift.jepa import jr_gaussian as jr


ROOT = 2026121001
CONFIG = {
    "model": {"d_model": 64, "heads": 4, "layers": 3, "ffn": 256, "d": 8, "pred_hidden": 128},
    "neutralization": {"factors": 1, "weights": "identity", "lambda_f": .001},
    "mask": {"kind": "random", "ratio": [.30, .50], "min_present": 4},
    "loss": {"lambda_var": 1.0, "lambda_cov": .04, "lambda_market": 0.0, "var_eps": .0001},
    "ema": {"m0": .996, "m1": .9995},
    "train": {"lr": .001, "weight_decay": .01, "batch_days": 64, "max_epochs": 2, "patience": 10},
}


def fixture_words(purpose, recipe="L0"):
    stage = "QUAL"
    if purpose == "init":
        stage = "QUAL:L0_T1" if recipe in ("L0", "T1") else f"QUAL:{recipe}"
    return data.seed_words(["jepa-gaussian-repair/1", ROOT, stage, "QUAL_TRAIN", 900, 901, "NONE", 0, purpose])


def fixture_seeds(recipe):
    return {name: fixture_words(purpose, recipe) for name, purpose in
            (("init", "init"), ("batches", "batches"), ("train_masks", "mask_train"), ("eval_masks", "mask_eval"))}


def panel(days, seed):
    rng = np.random.default_rng(np.random.SeedSequence([ROOT, 900, seed]))
    market = rng.standard_normal((days, 1))
    return .01 * (rng.standard_normal((days, 32)) + market * np.linspace(.2, 1.3, 32))


def bank(days):
    masks = data.mask_bank(32, fixture_words("mask_bank"))
    return jr.Bank(masks, np.arange(days) % len(masks))


@pytest.mark.parametrize("recipe", ("T1", "G1", "G2"))
def test_jr_anchors_are_train_only(recipe):
    train, check = panel(24, 31), panel(8, 32)
    prep = legacy.fit_preprocessor(train)
    model = jr.build(recipe, 32, fixture_words("init", recipe), device="cpu")
    masks = bank(len(train))
    anchors = jr.fit_anchors(model, train, masks, prep)
    assert len(anchors.digest) == 64
    target = anchors.spaces["target"]
    assert not target.a.flags.writeable
    assert target.floor >= 1e-6
    assert np.isfinite(target.a).all() and (target.a >= target.floor).all()
    mask = masks.masks[3]
    original = jr.extract(model, check, prep, mode="context", mask=mask, batch_days=4)
    poisoned = check.copy()
    poisoned[:, mask] += 1e6
    result = jr.extract(model, poisoned, prep, mode="context", mask=mask, batch_days=4)
    np.testing.assert_array_equal(result["z"], original["z"])
    np.testing.assert_array_equal(result["f_v"], original["f_v"])
    assert jr.fit_anchors(model, train, masks, prep).digest == anchors.digest
    changed = train.copy()
    changed[0] += .2 * np.linspace(-1, 1, 32)
    assert jr.fit_anchors(model, changed, masks, prep).digest != anchors.digest


@pytest.mark.parametrize("recipe", ("T1", "G1", "G2"))
def test_jr_gradient_paths(recipe):
    train = panel(24, 33)
    prep, masks = legacy.fit_preprocessor(train), bank(len(train))
    model = jr.build(recipe, 32, fixture_words("init", recipe), device="cpu")
    anchors = jr.fit_anchors(model, train, masks, prep)
    before = torch.get_rng_state()
    terms = jr.step_losses(model, train[:8], prep, masks.masks[masks.train_slots[:8]], anchors, step=0)
    assert terms["pretext"].shape == (8,)
    head = model.head if recipe == "T1" else tuple(model.online.parameters())[-1]
    weight = head.weight if recipe == "T1" else head
    gradient, = torch.autograd.grad(terms["pretext"].mean(), (weight,), retain_graph=True, allow_unused=True)
    assert gradient is not None and torch.linalg.vector_norm(gradient).item() > 0
    predictor = tuple(model.predictor.parameters()) if recipe == "T1" else (model.A, model.B)
    for term in ("variance", "covariance"):
        gradients = torch.autograd.grad(terms[term], predictor, retain_graph=True, allow_unused=True)
        assert all(g is None or torch.count_nonzero(g).item() == 0 for g in gradients)
    assert all(not p.requires_grad and p.grad is None for p in model.target.parameters())
    assert all(p.grad is None for p in model.parameters())
    assert torch.equal(before, torch.get_rng_state())


def gate_metrics():
    risk = {name: np.full(64, value) for name, value in
            (("model", .6), ("constant", 1.4), ("id", 1.0), ("latent_zero", 1.1), ("shuffle", 1.2))}
    return {
        "integrity": True,
        "target_var": np.ones(8),
        "target_var_init": np.ones(8),
        "target_floor": .05,
        "target_group_sd": np.ones(8),
        "risk": risk,
        "geometry": {"odd": "PASS", "z_v": ["PASS"] * 8},
    }


def test_jr_latent_bypass_and_collapse():
    constant = torch.full((16, 8), .375, dtype=torch.float64, requires_grad=True)
    variance, covariance = jr._var_cov(constant)
    assert variance.item() == pytest.approx(.99) and covariance.item() == 0
    assert torch.count_nonzero(torch.autograd.grad(variance, constant)[0]).item() == 0
    rows = torch.from_numpy(panel(16, 23)[:, :8].copy())
    covariance_expected = np.cov(rows.numpy(), rowvar=False)
    np.fill_diagonal(covariance_expected, 0)
    assert jr._var_cov(rows)[1].item() == pytest.approx((covariance_expected ** 2).sum() / 8, rel=1e-12)
    torch.testing.assert_close(jr._var_cov(rows / .37)[1] * .37**4, jr._var_cov(rows)[1], rtol=1e-10, atol=1e-30)
    good = gate_metrics()
    assert diag.epoch_gates(good, {})["admissible"]
    good["risk"]["latent_zero"] = good["risk"]["model"].copy()
    assert diag.epoch_gates(good, {})["G2"] == "FAIL"
    good["target_var"] *= 1e-12
    assert diag.epoch_gates(good, {})["G1"] == "FAIL"


def test_jr_epoch_selection_and_gate_failure():
    pending = jr.Selection()
    for epoch in range(1, 13):
        pending, stop = jr.select_step(pending, epoch, False, None)
        assert not stop and pending.first is None
    selected, stop = jr.select_step(pending, 13, True, .2)
    assert selected.best_epoch == 13 and selected.first == 13 and not stop
    selected, stop = jr.select_step(selected, 14, True, .2 + 1e-13)
    assert selected.best_epoch == 13 and not stop
    for epoch in range(15, 23):
        selected, stop = jr.select_step(selected, epoch, False, None)
        assert not stop
    _, stop = jr.select_step(selected, 23, False, None)
    assert stop
    metrics = gate_metrics()
    metrics["risk"]["id"] = np.zeros(64)
    assert diag.epoch_gates(metrics, {})["G2"] == "NOT_EVALUABLE"
    metrics["integrity"] = False
    result = diag.epoch_gates(metrics, {})
    assert result["G0"] == "FAIL" and result["G1"] == "NOT_EVALUABLE" and not result["admissible"]


def test_jr_l0_cpu_parity():
    train, valid = panel(24, 51), panel(16, 52)
    seeds = fixture_seeds("L0")
    expected, ref = legacy.train_gaussian(np.vstack((train, valid)), np.arange(24), np.arange(24, 40),
                                         config=CONFIG, seeds=seeds)
    before = torch.get_rng_state()
    actual, record = jr.fit(train, valid, recipe="L0", anchors=None, cfg=CONFIG, seeds=seeds,
                            device="cpu", checkpoint=None)
    assert record["best_epoch"] == ref["best_epoch"]
    assert record["training_metrics"] == ref["training_metrics"]
    assert list(actual.state_dict()) == list(expected.state_dict())
    for name, value in actual.state_dict().items():
        assert torch.equal(value, expected.state_dict()[name]), name
    assert torch.equal(before, torch.get_rng_state())


class MemoryCheckpoint:
    def __init__(self, *, interrupt=False):
        self.payload = None
        self.interrupt = interrupt

    def load(self):
        return copy.deepcopy(self.payload)

    def save(self, payload):
        self.payload = copy.deepcopy(payload)
        if self.interrupt:
            self.interrupt = False
            raise InterruptedError("fixture stop after complete epoch")


def test_jr_checkpoint_restore():
    train, valid = panel(64, 71), panel(64, 72)
    seeds = fixture_seeds("G1")
    initial = jr.build("G1", 32, seeds["init"], device="cpu")
    anchors = jr.fit_anchors(initial, train, bank(len(train)), legacy.fit_preprocessor(train))
    options = dict(recipe="G1", anchors=anchors, cfg=CONFIG, seeds=seeds, device="cpu")
    full, replay = MemoryCheckpoint(), MemoryCheckpoint(interrupt=True)
    _, ref = jr.fit(train, valid, **options, checkpoint=full)
    with pytest.raises(InterruptedError, match="complete epoch"):
        jr.fit(train, valid, **options, checkpoint=replay)
    _, restored = jr.fit(train, valid, **options, checkpoint=replay)
    assert ref["status"] == restored["status"]
    assert full.payload["epoch"] == replay.payload["epoch"] == 2
    assert full.payload["step"] == replay.payload["step"] == 2
    assert full.payload["rng"] == replay.payload["rng"]
    assert list(full.payload["model"]) == list(replay.payload["model"])
    for name, value in full.payload["model"].items():
        assert torch.equal(value, replay.payload["model"][name]), name
    changed = valid.copy()
    changed[0, 0] += .25
    with pytest.raises(jr.BlockedIntegrity):
        jr.fit(train, changed, **options, checkpoint=replay)


def test_jr_central_moments_large_offset():
    center, scale = 2.0**10, 2.0**-6
    rows = center + scale * np.tile([-1., -1., -1., 3.], 250)
    edges = np.cumsum([0, 1, 3, 246, 250, 500])
    blocks = [diag.central_block(rows[a:b]) for a, b in zip(edges, edges[1:])]
    mean = math.fsum(rows) / len(rows)
    variance = math.fsum((rows - mean)**2) / len(rows)
    for ordered in permutations(blocks):
        total, *rest = ordered
        for block in rest:
            total = diag.merge_moments(total, block)
        g1, g2, na = diag.shape_stats(total)
        np.testing.assert_allclose([total.mu[0], total.M2[0] / total.n, g1[0], g2[0]],
                                   [mean, variance, 2 / math.sqrt(3), -2 / 3], atol=1e-9, rtol=0)
        assert not na.any()
    assert diag.shape_stats(diag.central_block(np.tile([-1., 1.], 4)))[1][0] == pytest.approx(-2)
    for case in (np.full(8, center), rows[:3], 2.0**40 + rows[:16] - center):
        assert diag.shape_stats(diag.central_block(case))[2].all()


def test_jr_readout_spectrum_and_rotation():
    axes = np.diag(np.sqrt(2.5 * np.array([1., 4., 9.])))
    rows = np.vstack([axes, -axes])
    rotate = np.array([[.6, -.8, 0.], [.8, .6, 0.], [0., 0., 1.]])
    got = diag.geometry(rows, 1e-8)
    rotated = diag.geometry(rows @ rotate, 1e-8)
    np.testing.assert_allclose(got["C"]["eig"], [9., 4., 1.], atol=1e-12)
    np.testing.assert_allclose(rotated["C"]["eig"], got["C"]["eig"], atol=1e-12)
    assert got["rank_C"] == 3 and got["C"]["cond"] == pytest.approx(9)
    assert diag.geometry(rows * [1, 1, 1e-12], 1e-8)["reason"] == "RAW_SCALE_GUARD"


def test_jr_probe_and_sensitivity_controls():
    z = panel(64, 81)[:, :2].copy()
    targets = z @ np.array([[1.5, 1.], [.5, -2.]]) + [.25, -.5]
    masks = np.column_stack([np.arange(len(z)) % 2 == 0, np.arange(len(z)) % 2 == 1])
    poisoned = np.where(masks, targets, targets + 1e6)
    got = diag.fit_probe(z, targets, masks)
    kept = diag.fit_probe(z, poisoned, masks)
    np.testing.assert_array_equal(got["coef"], kept["coef"])
    for col in range(2):
        fit = z[masks[:, col]]
        covariance = np.cov(fit, rowvar=False)
        expected = np.linalg.solve(covariance + .001 * covariance.trace() / 2 * np.eye(2),
                                   covariance @ np.array([[1.5, 1.], [.5, -2.]])[:, col])
        np.testing.assert_allclose(got["coef"][:, col], expected, atol=1e-12, rtol=1e-10)
    assert diag.fit_probe(z[:8], targets[:8], masks[:8])["status"] == ("NOT_EVALUABLE",) * 2
    sigma = np.diag([4., 9.])
    map_ = np.array([[1., 2.], [-1., 1.]])
    shifts = np.array([[.4, .8], [.9, 1.8]])
    cross = map_ @ sigma
    covariance = cross @ map_.T
    want = .5 * np.einsum("ni,ni->i", shifts, np.linalg.solve(sigma, shifts))
    a = diag.sensitivity(cross, covariance, sigma, shifts)
    change = np.array([[1.1, .2], [.4, .7]])
    b = diag.sensitivity(change @ cross, change @ covariance @ change.T, sigma, shifts)
    np.testing.assert_allclose(a["information"], want, rtol=1e-10)
    np.testing.assert_allclose(b["information"], want, rtol=1e-10)
    assert np.isnan(diag.sensitivity(cross, np.zeros_like(covariance), sigma, shifts)["information"]).all()


def test_jr_cpu_partition_numeric():
    rows = 1024 + panel(128, 24)[:, :3]
    indices = list(range(8))
    serial = diag.merge_canonical([(i, diag.central_block(rows[16*i:16*(i+1)])) for i in indices])
    np.testing.assert_allclose(serial.mu, rows.mean(axis=0), rtol=0, atol=1e-12)
    for workers in (2, 4, 8):
        groups = [indices[worker::workers] for worker in range(workers)]
        blocks = [(i, diag.central_block(rows[16*i:16*(i+1)])) for group in reversed(groups) for i in group]
        parallel = diag.merge_canonical(blocks)
        for attr in ("mu", "M2", "M3", "M4"):
            np.testing.assert_array_equal(getattr(parallel, attr), getattr(serial, attr))


def test_jr_precision_small_signals():
    plus = torch.tensor([1.0], dtype=torch.float32)
    minus = torch.tensor([1.0 + 2.0**-23], dtype=torch.float32)
    odd, even = jr.odd_even64(plus, minus)
    assert odd.dtype == even.dtype == torch.float64
    assert odd.item() == -2.0**-24 and even.item() == 1 + 2.0**-24
    assert ((plus + minus) / 2).item() == 1


@pytest.mark.parametrize("device", ("cuda", "cuda:0", "meta", None, torch.device("mps")))
def test_jr_device_route_is_explicit(device):
    with pytest.raises(jr.NotGranted):
        jr.build("G1", 32, fixture_words("init", "G1"), device=device)
