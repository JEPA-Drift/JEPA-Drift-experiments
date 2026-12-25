"""Focused A2 checks; run `python -m pytest` from the repository root."""
import contextlib
import hashlib
import io
import json

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import masked_night_data as d0
from experiments import masked_night_jepa as j0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_predictor_ablation as a2
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_tokens as m0
from experiments import masked_night_train as j1

SEED, WORLD = e0.SEED, e0.SMOKE.world_id
MASK = m0.sample_mask(e0.SMOKE.recipe.mask, np.random.default_rng(SEED))


def _model(predictor):
    return j0.MaskedJEPA(a0.initial_generator(SEED, WORLD), **a2.ARCHITECTURES[predictor])


@pytest.fixture
def inputs():
    generator = torch.Generator().manual_seed(1)
    values = torch.randn(4, d0.OBS_DIM, generator=generator)
    return values, torch.rand(4, d0.OBS_DIM, generator=generator) < 0.2


def _attention(model, inputs):
    calls, attention = [], model.predictor.blocks.layers[0].self_attn
    handle = attention.register_forward_pre_hook(
        lambda module, args, options: calls.append((args, options)), with_kwargs=True)
    model(*inputs, MASK)
    handle.remove()
    (args, options), = calls
    return attention(*args, **{**options, "need_weights": True})[1]


def test_variants_share_initial_parameters_and_encode(inputs):
    base, biased = _model(a2.BASE), _model(a2.IDENTITY_BIAS)
    first, second = base.state_dict(), biased.state_dict()
    assert list(first) == list(second)
    assert all(torch.equal(first[name], second[name]) for name in first)
    assert len(list(base.parameters())) == len(list(biased.parameters()))
    assert (base.predictor.identity_bias, biased.predictor.identity_bias) == (0.0, a2.BETA)
    assert torch.equal(base.encode(*inputs), biased.encode(*inputs))


def test_default_forward_and_published_architecture_are_unchanged(inputs):
    assert set(e0.ARCHITECTURE) == {
        "width", "latent", "depth", "heads", "predictor_width", "use_reg"}
    model, (values, missing) = _model(a2.BASE), inputs
    predictor, latents = model.predictor, model.online(values, missing, MASK.context)
    identities = model.online.tokenizer.column_identity(MASK.target)
    queries = predictor.query(identities).expand(len(values), -1, -1)
    tokens = torch.cat([predictor.context(latents), queries], dim=1)
    expected = predictor.output(predictor.blocks(tokens)[:, -len(MASK.target):])
    assert torch.equal(model(values, missing, MASK)[0], expected)


def test_biased_attention_starts_near_identity(inputs):
    base, biased = (_attention(_model(name), inputs) for name in (a2.BASE, a2.IDENTITY_BIAS))
    assert base.shape == biased.shape == (4, d0.OBS_DIM, d0.OBS_DIM)
    assert base.diagonal(dim1=1, dim2=2).max() < 0.5
    assert biased.diagonal(dim1=1, dim2=2).min() > 0.99


def test_scoring_mode_applies_the_same_bias(inputs):
    base, biased = _model(a2.BASE), _model(a2.IDENTITY_BIAS)
    trained = biased(*inputs, MASK)[0].detach()
    with torch.no_grad():
        scored = biased.eval()(*inputs, MASK)[0]
    torch.testing.assert_close(trained, scored, rtol=1e-4, atol=1e-4)
    assert not torch.allclose(scored, base(*inputs, MASK)[0], atol=1e-3)


@pytest.mark.parametrize("predictor", [a2.BASE, a2.IDENTITY_BIAS])
def test_teacher_is_a_frozen_ema_copy(predictor, inputs):
    model = _model(predictor)
    teacher = [p.detach().clone() for p in model.teacher.parameters()]
    assert all(map(torch.equal, teacher, model.online.parameters()))
    assert not any(p.requires_grad for p in model.teacher.parameters())
    prediction, target = model(*inputs, MASK)
    assert prediction.requires_grad and not target.requires_grad
    (prediction - target).square().mean().backward()
    trainable = [p for p in model.parameters() if p.requires_grad]
    torch.optim.SGD(trainable, lr=0.1).step()
    assert all(map(torch.equal, teacher, model.teacher.parameters()))
    model.ema_step(0.75)
    for old, new, online in zip(teacher, model.teacher.parameters(), model.online.parameters()):
        torch.testing.assert_close(new, 0.75 * old + 0.25 * online.detach())


def test_restored_checkpoint_keeps_its_beta(inputs, tmp_path):
    model = _model(a2.IDENTITY_BIAS).eval()
    normalizer = m0.Normalizer(np.zeros(d0.OBS_DIM), np.ones(d0.OBS_DIM))
    checkpoint = j1.Checkpoint(
        1, 1, a2.ARCHITECTURES[a2.IDENTITY_BIAS], normalizer, model.state_dict())
    j1.save_checkpoint(checkpoint, tmp_path / "JEPA.pt")
    restored = a0.restore_arm(a0.JEPA, j1.load_checkpoint(tmp_path / "JEPA.pt"))
    assert restored.predictor.identity_bias == a2.BETA
    with torch.no_grad():
        torch.testing.assert_close(restored(*inputs, MASK)[0], model(*inputs, MASK)[0])


def _main(root, device="cpu"):
    return a2.main(["--cell", d0.LINEAR_SHARED, "--device", device, "--smoke",
                    "--output", str(root / "a2.csv"), "--heldout", str(root / "heldout.csv"),
                    "--checkpoint-dir", str(root / "private")])


def _tables(root):
    return [pd.read_csv(root / name, float_precision="round_trip")
            for name in ("a2.csv", "heldout.csv")]


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    root, printed = tmp_path_factory.mktemp("a2"), io.StringIO()
    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        # ponytail: eight updates may leave biased predictions under the floor; lift it here only.
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        assert _main(root) == 0
    return root, printed.getvalue(), *_tables(root)


def test_smoke_fits_are_matched_and_restorable(smoke):
    root, printed, table, _ = smoke
    private, rows = root / "private", table.set_index(["predictor", "arm"])
    assert set(table["fit_status"]) == {j1.COMPLETE} and len(table) == 9
    assert table["initial_encoder_sha256"].dropna().nunique() == 1
    for arm in a2.BIASED_ARMS:
        base, biased = rows.loc[(a2.BASE, arm)], rows.loc[(a2.IDENTITY_BIAS, arm)]
        assert base["updates"] == biased["updates"] == e0.SMOKE.recipe.updates
        assert base["state_sha256"] != biased["state_sha256"]
        for predictor, beta in ((a2.BASE, 0.0), (a2.IDENTITY_BIAS, a2.BETA)):
            identity, _, model = e0.load_private_arm(private / predictor, arm)
            assert model.predictor.identity_bias == beta
            assert identity["digests"]["checkpoint"] == rows.loc[(predictor, arm), "state_sha256"]
    assert {"selected_epoch", "selected_skill", "embedding_rank", "effective_rank"} <= set(table)
    manifest = json.loads((private / e0.MANIFEST).read_text())
    for name, key in (("a2.csv", "output_sha256"), ("heldout.csv", "heldout_sha256")):
        digest = hashlib.sha256((root / name).read_bytes()).hexdigest()
        assert manifest[key] == digest and f"csv_sha256={digest}" in printed
    assert private.stat().st_mode & 0o777 == 0o700 and len(list(private.rglob("*.pt"))) == 6


def test_smoke_heldout_shares_the_r0_cohorts(smoke):
    heldout = smoke[-1]
    arms, contrasts = (heldout[heldout["record"] == name] for name in (r0.ARM, r0.CONTRAST))
    _, cohorts = r0._draw(d0.make_world(SEED, WORLD), r0.SMOKE)
    expected = [a0.array_sha256(paths) for paths in cohorts.values()]
    groups = arms.groupby(["predictor", "arm"])["rows_sha256"]
    assert len(groups) == 9
    assert all(digests.drop_duplicates().tolist() == expected for _, digests in groups)
    names = ["predictor", "arm", "reference_predictor", "reference_arm"]
    pairs = contrasts[names].drop_duplicates().itertuples(index=False, name=None)
    assert list(pairs) == [(*left, *right) for left, right in a2.PAIRS]
    assert set(contrasts["status"]) == {j1.COMPLETE} and (contrasts["deff"] == 1.0).all()
    assert set(arms["stratum"]) == set(r0.STRATA) and set(arms["bank"]) == set(r0.BANKS)


def test_unviable_biased_fit_is_published_as_unusable(tmp_path, monkeypatch):
    unviable = j1.FitResult(j1.NO_VIABLE_CHECKPOINT, None, (), 8, 8, 0.0)
    monkeypatch.setattr(a2, "fit_jepa", lambda *args, **options: unviable)
    assert _main(tmp_path) == 0
    table, heldout = _tables(tmp_path)
    biased = table["predictor"] == a2.IDENTITY_BIAS
    assert set(table.loc[biased, "status"]) == {j1.NO_VIABLE_CHECKPOINT}
    contrasts = heldout[heldout["record"] == r0.CONTRAST]
    status = contrasts.groupby("predictor")["status"].unique()
    assert list(status[a2.IDENTITY_BIAS]) == [r0.PAIR_UNUSABLE]
    assert list(status[a2.BASE]) == [j1.COMPLETE]


@pytest.mark.parametrize("name", ["a2.csv", "heldout.csv", "private"])
def test_existing_outputs_are_refused(name, tmp_path, monkeypatch):
    (tmp_path / name).write_bytes(b"kept")
    monkeypatch.setattr(a2, "run_ablation", lambda *args, **options: pytest.fail("fitted"))
    with pytest.raises(FileExistsError):
        _main(tmp_path)
    assert [path.name for path in tmp_path.iterdir()] == [name]
    assert (tmp_path / name).read_bytes() == b"kept"


def test_missing_cuda_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(RuntimeError, match="CUDA"):
        _main(tmp_path, device="cuda")
    assert not list(tmp_path.iterdir())
