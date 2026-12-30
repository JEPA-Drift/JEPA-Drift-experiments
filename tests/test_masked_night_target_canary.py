"""Focused checks of the excluded target-control canary on a toy recipe and a toy registry."""
import hashlib
import json
import signal
from types import SimpleNamespace

import pytest
import torch

from experiments import masked_night_target_canary as canary
from experiments import masked_night_target_control as c0
from experiments import masked_night_train as j1
from experiments.masked_night_data import OBS_DIM

SEED, SPAN = 7, [50, 52]
TOY = j1.Recipe(n_pretrain=32, n_pre_dev=16, batch_size=16, epochs=2, n_dev_masks=2)
ARCHITECTURE = {"width": 16, "latent": 4, "depth": 1, "heads": 2, "predictor_width": 8}


@pytest.fixture
def cell(tmp_path, monkeypatch):
    """Toy cell with a sealed registry; call runs the command line on its current contents."""
    monkeypatch.setattr(canary, "RECIPE", TOY)
    monkeypatch.setattr(canary, "ARCHITECTURE", ARCHITECTURE)
    private, record, path = (tmp_path / name for name in ("private", "record.json", "registry"))
    private.mkdir(mode=0o700)
    registry = {
        "schema": canary.REGISTRY_SCHEMA, "status": canary.APPROVED, **canary.design(),
        "canary": {"seed": SEED, "world_id": 3, "init_id": 0, "nonlinear": True,
                   "replicates": list(SPAN)},
        "reserved_replicates": [{"name": "OLD", "replicates": [0, 50]}],
        "reserved_streams": [[SEED, 4]]}

    def call(span=SPAN, device="cpu", text=None, digest=None):
        data = (text or json.dumps(registry)).encode()
        path.write_bytes(data)
        return canary.main([
            "--seed", str(SEED), "--replicate-start", str(span[0]),
            "--replicate-stop", str(span[1]), "--registry", str(path), "--registry-sha256",
            digest or hashlib.sha256(data).hexdigest(), "--device", device,
            "--private-dir", str(private), "--record", str(record), "--limit-seconds", "600"])

    return SimpleNamespace(
        registry=registry, call=call, record=record, private=private,
        read=lambda: json.loads(record.read_text()))


def test_the_command_line_uses_the_released_recipe():
    assert canary.RECIPE == j1.Recipe()
    assert canary.RECIPE.updates == 1280
    assert (canary.ARCHITECTURE["width"], canary.ARCHITECTURE["latent"]) == (64, 8)


def test_a_complete_cell_records_usage_and_keeps_no_state(cell):
    assert cell.call() == 0
    body, text = cell.read(), cell.record.read_text()
    full, only = (body["arms"][arm] for arm in c0.ARMS)
    assert body["status"] == body["pair_status"] == j1.COMPLETE
    assert {role: drawn["replicate"] for role, drawn in body["rows"].items()} == {
        "PRETRAIN": 50, "PRE_DEV": 51}
    for name in ("initial_sha256", "schedule_sha256"):
        assert full[name] == only[name] is not None
    for arm, columns in ((full, OBS_DIM), (only, TOY.mask.n_target)):
        passes = arm["passes_per_update_from_code"]
        assert arm["updates"] == arm["budget"] == TOY.updates
        assert passes["stock_auxiliary_forward"]["teacher_columns"] == OBS_DIM
        assert passes["effective_target_branch"]["teacher_columns"] == columns
        assert arm["state"]["serialized_bytes"] > arm["state"]["tensor_bytes"] > 0
    assert body["scratch_removed"] and not list(cell.private.iterdir())
    assert not any(name in text for name in ('"mse"', '"scores"', '"selection_status"'))
    with pytest.raises(FileExistsError):
        cell.call()


CHANGES = {
    "overlap": lambda body: body["reserved_replicates"][0].update(replicates=[0, 51]),
    "absent": lambda body: body["reserved_replicates"].clear(),
    "repeated name": lambda body: body["reserved_replicates"].append(
        {"name": "OLD", "replicates": [60, 70]}),
    "reversed": lambda body: body["reserved_replicates"][0].update(replicates=[50, 0]),
    "used stream": lambda body: body["reserved_streams"].append([SEED, 3]),
    "float seed": lambda body: body["canary"].update(seed=float(SEED)),
    "no interval": lambda body: body["canary"].pop("replicates"),
    "other recipe": lambda body: body["recipe"].update(epochs=1),
    "not approved": lambda body: body.update(status="DRAFT")}


def _assert_refused(cell, error=ValueError, **options):
    with pytest.raises(error):
        cell.call(**options)
    assert not cell.record.exists() and not list(cell.private.iterdir())


@pytest.mark.parametrize("change", list(CHANGES.values()), ids=list(CHANGES))
def test_a_wrong_registry_is_refused(cell, change):
    change(cell.registry)
    _assert_refused(cell)


@pytest.mark.parametrize("band", list(canary.KNOWN_BANDS.values()), ids=list(canary.KNOWN_BANDS))
def test_a_known_band_is_refused_even_if_unlisted(cell, band):
    span = [band[1] - 1, band[1] + 1]
    cell.registry["canary"]["replicates"] = span
    _assert_refused(cell, span=span)


def test_a_wrong_interval_seal_key_or_device_is_refused(cell, monkeypatch):
    _assert_refused(cell, span=[50, 53])
    _assert_refused(cell, digest="0" * 64)
    _assert_refused(cell, text=json.dumps(cell.registry).replace('"seed"', '"seed": 7, "seed"'))
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    _assert_refused(cell, RuntimeError, device="cuda:0")


def test_a_signal_in_the_fit_leaves_an_incomplete_record(cell, monkeypatch):
    real = c0.teacher_targets

    def interrupted(*args):
        signal.raise_signal(signal.SIGTERM)
        return real(*args)

    monkeypatch.setattr(c0, "teacher_targets", interrupted)
    assert cell.call() == 1
    body = cell.read()
    assert (body["status"], body["stop_signal"]) == (j1.INCOMPLETE_INTERRUPTED, "SIGTERM")
    assert body["arms"][c0.TARGET_ONLY] == {"status": c0.NOT_STARTED}
    assert body["scratch_removed"] and not list(cell.private.iterdir())


def test_the_deadline_in_a_state_removes_it_and_keeps_the_fit_record(cell, monkeypatch):
    def partial(_checkpoint, path):
        path.write_bytes(b"partial")
        signal.raise_signal(signal.SIGALRM)

    monkeypatch.setattr(j1, "save_checkpoint", partial)
    assert cell.call() == 1
    body = cell.read()
    assert (body["status"], body["stop_signal"]) == (canary.STOPPED, "SIGALRM")
    assert body["pair_status"] == j1.COMPLETE
    assert all("state" not in body["arms"][arm] for arm in c0.ARMS)
    assert body["scratch_removed"] and not list(cell.private.iterdir())
