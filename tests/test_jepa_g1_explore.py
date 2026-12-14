import copy
from pathlib import Path

import numpy as np
import pytest
import torch

from experiments import jepa_g1_explore as explore
from experiments import jepa_g1_explore_metrics as metrics
from experiments import jr04_training as historical
from jepadrift.jepa import ca_tjepa, jr_gaussian as model


@pytest.fixture(autouse=True)
def deterministic_runtime():
    ca_tjepa.configure()


class MemoryCheckpoint:
    def __init__(self):
        self.payload = None

    def load(self):
        return self.payload

    def save(self, payload):
        self.payload = copy.deepcopy(payload)


def test_historical_updates_and_resume(tmp_path):
    train, valid = historical.fixture_rows(32, 32, 16, 0)
    options = historical.fixture_spec("G1", 0, epochs=2)
    witness = MemoryCheckpoint()
    historical._fit(train, valid, options, witness)
    config = explore.read_json(explore.CONFIG)
    config["epochs"] = 2
    checks = iter((True, False))
    assert not explore.fit_run(tmp_path, config, "E1", 0, 101, "XG1_C004", train, valid, options,
                               check=lambda _: next(checks)), "interruption did not preserve the first epoch"
    assert explore.load_state(tmp_path / "resume.pt")["epoch"] == 1, "wrong interrupted epoch"
    assert explore.fit_run(tmp_path, config, "E1", 0, 101, "XG1_C004", train, valid, options,
                           check=None), "resume did not finish"
    result = explore.load_state(tmp_path / "resume.pt")
    for key, tensor in witness.payload["model"].items():
        torch.testing.assert_close(result["model"][key], tensor, rtol=0, atol=0)
    for epoch, expected in enumerate(witness.payload["history"], 1):
        actual = explore.read_json(tmp_path / f"epoch-{epoch:03}.json")
        np.testing.assert_equal(actual["train_loss"]["objective"], expected["objective"])
    for key, state in result["rng"].items():
        assert state == witness.payload["rng"][key], key
    assert explore.sha(tmp_path / "epoch-002.json") == result["journal_sha256"], result["journal_sha256"]
    assert sorted(p.name for p in tmp_path.glob("epoch-*.json")) == ["epoch-001.json", "epoch-002.json"]


def test_seed_and_geometry_contract():
    config = explore.read_json(explore.CONFIG)
    addresses = explore.address_book(config)
    assert len(addresses) == len({tuple(a["uint32_words"]) for a in addresses}), addresses
    train, valid = historical.fixture_rows(32, 32, 16, 1)
    options = historical.fixture_spec("G1", 1, epochs=1)
    net, prep, anchors, _, _ = explore.context(train, options)
    np.testing.assert_array_equal(anchors.bank.masks, historical.bank(32, 32, options).masks)
    batch = model._inputs(net, valid, prep)
    views = metrics.nine_views(net, batch, anchors.bank.masks)
    assert tuple(row["view"] for row in views) == metrics.VIEWS, views
    previous = model._epoch_geometry(net, batch, anchors.bank.masks)
    assert [row["view_status"] for row in views] == [previous["odd"], *previous["z_v"]], previous
    assert views[0]["C_eig"] != views[0]["R_eig"], views[0]
    metrics.checked_map(net, valid, prep, config["information"])
    metrics.reference_maps(train, valid, prep, explore.rng(config, "FIXTURE", 1), config["information"])
    low = np.eye(8).repeat(2, axis=0) * 1e-10
    detail = metrics.geometry_details(low, np.full(8, 1e-8))
    assert not detail["raw_guard_pass"] and "RAW_SCALE_GUARD" in detail["reasons"], detail
    assert detail["R_eig"] is not None, detail
    with pytest.raises(model.BlockedIntegrity):
        metrics.geometry_details(low + np.nan, np.full(8, 1e-8))


def test_kl_against_projected_covariance():
    config = explore.read_json(explore.CONFIG)
    generator = explore.rng(config, "FIXTURE", 2)
    frame, _ = np.linalg.qr(generator.normal(size=(6, 6)))
    eigen = np.array([4., 3., 2., 1., .5, .25])
    covariance = (frame * eigen) @ frame.T
    changes = generator.normal(size=(7, 6))
    weight = generator.normal(size=(3, 6))
    projected = changes @ weight.T
    operator = weight @ covariance @ weight.T
    reference = .5 * np.sum(projected * np.linalg.solve(operator, projected.T).T, axis=1)
    raw, result, _, ranks, _, _ = metrics.retained_kl(weight, (frame, eigen), changes)
    np.testing.assert_allclose(result[0], reference, atol=1e-12, rtol=1e-12)
    np.testing.assert_allclose(metrics.retained_kl(np.eye(6), (frame, eigen), changes)[1][0], raw)
    np.testing.assert_equal(metrics.retained_kl(np.zeros((3, 6)), (frame, eigen), changes)[1][0], 0.)
    np.testing.assert_allclose(metrics.retained_kl(np.vstack((weight, weight[0])), (frame, eigen), changes)[1][0],
                               reference)
    change_basis = np.array([[1., 2., 0.], [0., 1., 2.], [0., 0., 1.]])
    np.testing.assert_allclose(metrics.retained_kl(change_basis @ weight, (frame, eigen), changes)[1][0], reference)
    ix = generator.permutation(6)
    np.testing.assert_allclose(metrics.retained_kl(weight[:, ix], (frame[ix], eigen), changes[:, ix])[1][0], reference)
    assert ranks == [3, 3, 3] and np.all(result[0] <= raw + 1e-8), ranks
    near = np.diag([1., 1e-11, 0., 0., 0., 0.])
    assert metrics.retained_kl(near, (np.eye(6), eigen), changes)[5].all(), "SVD sensitivity unreported"


def test_paired_streams_and_raw_kl_breach():
    config = explore.read_json(explore.CONFIG)
    train, valid = historical.fixture_rows(32, 32, 16, 2)
    preparations = []
    for variant in config["variants"]:
        options = explore.options(config, "E1", 0, 101)
        net, prep, anchors, _, _ = explore.context(train, options)
        mask_stream = historical.rng(options["seeds"]["train_masks"])
        batches = historical.rng(options["seeds"]["batches"])
        preparations.append((variant, model._digest(model._state_sha(net), anchors.bank.masks, *prep,
                             *(batches.permutation(len(train)) for _ in range(3)),
                             *(explore.legacy.draw_masks(32, len(train), mask_stream).numpy() for _ in range(3)))))
    assert preparations[0][1] == preparations[1][1], preparations
    declared = [explore.seed_entry(config, "E1", data, role)["uint32_words"]
                for data in (0, 1) for role in ("TRAIN", "VALID", "TEST")]
    assert len({tuple(words) for words in declared}) == 6, declared
    replacement = np.linspace(-1, 2, 32)
    metrics.checked_map(net, valid, (prep[0], replacement / np.linalg.norm(replacement)), config["information"])
    result = list(metrics.information_rows(np.eye(2), (np.eye(2), np.ones(2)),
                  [("fixture", np.array([[1., 0.]]))], config["information"]))
    assert result[0]["I_X"] == .5 and result[0]["numeric_status"] == "RAW_KL_BREACH", result


def test_source_and_execution_isolation():
    assert Path(explore.__file__).resolve().is_relative_to(explore.ROOT), explore.__file__
    assert Path(model.__file__).resolve().is_relative_to(explore.ROOT), model.__file__
    assert explore.git("status", "--porcelain", "-uno") == b"", "tracked sources changed"
    assert not any((explore.ROOT / name).exists() for name in ("data", "external", "incoming")), explore.ROOT
