"""Focused L14 checks on a bounded CPU fixture; run `python -m pytest` from the root."""
import hashlib
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import dec26_l4_l14 as l14
from experiments import masked_night_data as d0
from experiments import masked_night_jepa as j0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_tokens as m0
from experiments import masked_night_train as j1

WORLD, RECIPE = 990014, replace(e0.SMOKE.recipe, epochs=3)
MASKS = j1.fixed_masks(RECIPE, l14.SEED, WORLD)
SOURCE = d0.make_world(l14.SEED, WORLD)
PRETRAIN_ROWS = d0.sample_rows(SOURCE, d0.PRETRAIN, RECIPE.n_pretrain)
SELECTION_ROWS, ASSESSMENT_ROWS = (
    d0.sample_rows(SOURCE, d0.PRE_DEV, RECIPE.n_pre_dev, replicate=i) for i in (1, 2))
INPUTS = [torch.from_numpy(array) for array in m0.fit_normalizer(
    PRETRAIN_ROWS, d0.PRETRAIN).normalize(SELECTION_ROWS)]
OPTIONS = {"pretrain_role": d0.PRETRAIN, "pre_dev_role": d0.PRE_DEV, "seed": l14.SEED,
           "world_id": WORLD, "recipe": RECIPE, "architecture": e0.ARCHITECTURE}
VIABLE = {"mse": 0.5, "target_variance": 1.0, "prediction_variance": 1.0}
FIT_EVENTS = [(d0.PRETRAIN, 0), (d0.PRE_DEV, 1), "FIT"]


def _fit(**hooks):
    return j1.fit_jepa(PRETRAIN_ROWS, SELECTION_ROWS, **OPTIONS, **hooks)


def _digest(model):
    return a0.state_sha256(model.state_dict())


def _script(patch, change):
    """Replace score fields by change(epoch), which may raise."""
    score_checkpoint = j1.score_checkpoint

    def scripted(*inputs, epoch, **options):
        score = score_checkpoint(*inputs, epoch=epoch, **options)
        return replace(score, **change(epoch))

    patch.setattr(j1, "score_checkpoint", scripted)


def _log_events(patch):
    """Record every row draw, finished fit and state digest of the L14 module in order."""
    events, draw, fit, seal = [], d0._draw_source, j1.fit_jepa, l14.state_sha256

    def logged_draw(world, role, n, replicate):
        events.append((role, replicate))
        return draw(world, role, n, replicate)

    def logged_fit(*args, **options):
        result = fit(*args, **options)
        events.append("FIT")
        return result

    def logged_seal(state):
        events.append("SEAL")
        return seal(state)

    patch.setattr(d0, "_draw_source", logged_draw)
    patch.setattr(j1, "fit_jepa", logged_fit)
    patch.setattr(l14, "state_sha256", logged_seal)
    return events


@pytest.fixture(scope="module")
def run():
    with pytest.MonkeyPatch.context() as patch:
        # A few updates may leave a variance under the floor; lift it in this fixture only.
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        events = _log_events(patch)
        return l14.compare(WORLD, RECIPE, device="cpu"), events


def test_observation_preserves_the_legacy_fit(monkeypatch):
    monkeypatch.setattr(j1, "VARIANCE_FLOOR", 0.0)
    seen, finals, rng = [], [], torch.get_rng_state()
    plain = _fit(on_final=lambda model: finals.append(_digest(model)))
    hooked = _fit(
        on_final=lambda model: finals.append(_digest(model)),
        on_score=lambda score, model, updates: seen.append((score, updates, _digest(model))))
    assert torch.equal(rng, torch.get_rng_state())
    scores, updates, digests = zip(*seen)
    assert plain.scores == hooked.scores == scores and updates == (4, 8, 12)
    assert finals == [digests[-1]] * 2
    best = min(scores, key=lambda score: score.mse).epoch
    for fit in (plain, hooked):
        assert (fit.status, fit.updates, fit.budget) == (j1.COMPLETE, 12, 12)
        assert (fit.checkpoint.epoch, fit.checkpoint.update) == (best, 4 * best)
        assert a0.state_sha256(fit.checkpoint.state) == digests[best - 1]


def test_observer_keeps_interruption_and_nonfinite_rules(monkeypatch):
    def interrupt(*_):
        raise KeyboardInterrupt

    seen, stopped = [], _fit(on_score=interrupt)
    assert (stopped.status, stopped.updates) == (j1.INCOMPLETE_INTERRUPTED, 4)
    assert stopped.checkpoint is None and len(stopped.scores) == 1
    _script(monkeypatch, lambda epoch: {"mse": np.nan} if epoch == 2 else {})
    failed = _fit(on_score=lambda score, model, updates: seen.append(score.epoch))
    assert (failed.status, seen) == (j1.INCOMPLETE_NONFINITE, [1])


@pytest.mark.parametrize("candidates, raw, normalized", [
    ([(0.1, 0.2, 1.0), (0.4, 1.0, 1.0)], 1, 2),
    ([(0.25, 0.5, 1.0), (0.5, 1.0, 1.0)], 1, 1),
    ([(3.0, 1.0, 1.0), (2.0, 1.0, 1.0)], 2, 2),
    ([(0.1, 0.0, 1.0), (0.1, 1.0, 0.0), (np.nan, 1.0, 1.0), (0.9, 1.0, 1.0)], 4, 4),
    ([(1e308, 1e-5, 1.0)], 1, None),
    ([(0.1, 0.0, 1.0)], None, None)])
def test_selector_ranks_by_skill(candidates, raw, normalized):
    selector, model = l14.NormalizedSelector(None), torch.nn.Linear(1, 1, bias=False)
    scores = [j1.Score(i, *fields, 1, 1.0) for i, fields in enumerate(candidates, start=1)]
    for score in scores:
        torch.nn.init.constant_(model.weight, score.epoch)
        selector(score, model, 10 * score.epoch)
    viable = [score for score in scores if score.viable]
    assert raw == (min(viable, key=lambda s: s.mse).epoch if viable else None)
    kept = selector.checkpoint
    assert (kept and kept.epoch) == normalized
    if kept:
        assert kept.update == 10 * normalized and kept.state["weight"].item() == normalized
        assert not kept.state["weight"].requires_grad


def _scaled(scale):
    """Score and anisotropy with teacher targets and predictions multiplied by one factor."""
    model = j0.MaskedJEPA(a0.initial_generator(l14.SEED, WORLD), **e0.ARCHITECTURE)
    with torch.no_grad():
        for layer in (model.teacher.projection, model.predictor.output):
            layer.weight.mul_(scale)
            layer.bias.mul_(scale)
    score = j1.score_checkpoint(model, *INPUTS, MASKS, epoch=1, batch_size=16)
    covariance = l14.teacher_covariance(model, *INPUTS, MASKS, batch_size=16)
    return score, l14.anisotropy(covariance)


def test_common_scale_cancels_only_in_the_viable_range(monkeypatch):
    ratios = "teacher_participation_ratio", "teacher_top_share"
    with monkeypatch.context() as patch:
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        (base, shape), (scaled, scaled_shape) = _scaled(1.0), _scaled(4.0)
    assert scaled.mse == pytest.approx(16.0 * base.mse) and l14.eligible(scaled)
    assert scaled.skill == pytest.approx(base.skill)
    for name in ratios:
        assert scaled_shape[name] == pytest.approx(shape[name])
    tiny, tiny_shape = _scaled(1e-6)
    assert l14._status(tiny) == l14.DEGENERATE_TARGET and tiny.skill is None
    assert not set(ratios) & set(tiny_shape) and l14.EIGENVALUES[0] in tiny_shape


def test_teacher_covariance_reproduces_the_target_variance():
    model = j0.MaskedJEPA(a0.initial_generator(l14.SEED, WORLD), **e0.ARCHITECTURE).eval()
    with torch.no_grad():
        targets = [model(*INPUTS, mask)[1].double().numpy() for mask in MASKS]
    expected = np.mean([[np.cov(column, rowvar=False, bias=True)
                         for column in target.swapaxes(0, 1)] for target in targets], axis=(0, 1))
    covariance = l14.teacher_covariance(model, *INPUTS, MASKS, batch_size=RECIPE.n_pre_dev)
    np.testing.assert_allclose(covariance, expected, rtol=1e-9, atol=1e-12)
    score = j1.score_checkpoint(model, *INPUTS, MASKS, epoch=1, batch_size=RECIPE.n_pre_dev)
    assert l14.anisotropy(covariance)["teacher_variance"] == pytest.approx(
        score.target_variance, rel=1e-9)


def test_anisotropy_of_known_covariances():
    isotropic, line = l14.anisotropy(np.eye(8)), l14.anisotropy(np.diag([2.0] + [0.0] * 7))
    assert isotropic["teacher_participation_ratio"] == pytest.approx(8.0)
    assert isotropic["teacher_top_share"] == pytest.approx(0.125)
    assert line["teacher_participation_ratio"] == pytest.approx(1.0)
    assert line["teacher_top_share"] == pytest.approx(1.0) and line["teacher_variance"] == 0.25
    assert set(l14.anisotropy(np.full((8, 8), np.nan))) == {"teacher_variance"}


def test_complete_run_exports_matched_rules(run):
    table = run[0]
    epochs, rules = (table[table["record"] == name] for name in (l14.EPOCH, l14.RULE))
    fixed, normalized = (rules[rules["rule"] == rule] for rule in l14.RULES)
    assert tuple(table.columns) == l14.COLUMNS and set(table["status"]) == {j1.COMPLETE}
    assert epochs["epoch"].tolist() == [1, 2, 3] and epochs["update"].tolist() == [4, 8, 12]
    assert set(epochs["split"]) == {l14.SELECTION} and len(rules) == 4
    for rows in (fixed, normalized):
        assert rows["split"].tolist() == [l14.SELECTION, l14.ASSESSMENT]
        assert rows["replay_mse_gap"].iloc[0] == 0.0 and rows["state_sha256"].nunique() == 1
    final = a0.fit_arm(a0.JEPA, PRETRAIN_ROWS, SELECTION_ROWS, final=True, **OPTIONS)
    assert set(fixed["epoch"]) == {RECIPE.epochs}
    assert set(fixed["state_sha256"]) == {final.digests["checkpoint"]}
    assert set(normalized["epoch"]) == {epochs.loc[epochs["skill"].idxmax(), "epoch"]}
    spectrum = rules[list(l14.EIGENVALUES)].to_numpy(dtype=float)
    for variance in (rules["teacher_variance"], spectrum.mean(axis=1)):
        np.testing.assert_allclose(variance, rules["target_variance"], rtol=1e-9)


def test_splits_are_isolated_and_assessed_last(run):
    table, events = run
    assert events == [*FIT_EVENTS, "SEAL", "SEAL", (d0.PRE_DEV, 2)]
    assert set(table["pretrain_sha256"]) == {a0.array_sha256(PRETRAIN_ROWS)}
    splits = (l14.SELECTION, 1, SELECTION_ROWS), (l14.ASSESSMENT, 2, ASSESSMENT_ROWS)
    for split, replicate, x in splits:
        rows = table[table["split"] == split]
        assert set(rows["rows_sha256"]) == {a0.array_sha256(x)}
        assert set(rows["replicate"]) == {replicate} and set(rows["role"]) == {d0.PRE_DEV}
    assert not np.isin(SELECTION_ROWS, ASSESSMENT_ROWS).any()
    masks = a0.array_sha256(np.stack([mask.target for mask in MASKS]))
    assert set(table["masks_sha256"]) == {masks} and table["recipe_sha256"].nunique() == 1


def test_rules_can_disagree_with_raw_mse(monkeypatch):
    scripted, digests = {1: (0.1, 0.2), 2: (0.4, 1.0), 3: (0.5, 1.0)}, []
    _script(monkeypatch, lambda epoch: {
        **VIABLE, "mse": scripted[epoch][0], "target_variance": scripted[epoch][1]})
    legacy = _fit(on_score=lambda score, model, updates: digests.append(_digest(model)))
    table = l14.compare(WORLD, RECIPE, device="cpu")
    assert legacy.checkpoint.epoch == 1
    for rule, epoch in ((l14.NORMALIZED_SKILL, 2), (l14.FINAL_EPOCH, 3)):
        rows = table[table["rule"] == rule]
        assert set(rows["epoch"]) == {epoch}
        assert set(rows["state_sha256"]) == {digests[epoch - 1]}


@pytest.mark.parametrize("field, status", [
    ("target_variance", l14.DEGENERATE_TARGET),
    ("prediction_variance", l14.COLLAPSED_PREDICTION)])
def test_missing_candidate_is_explicit(monkeypatch, field, status):
    _script(monkeypatch, lambda epoch: {**VIABLE, field: 0.0})
    table = l14.compare(WORLD, RECIPE, device="cpu")
    fixed, normalized = (table[table["rule"] == rule] for rule in l14.RULES)
    assert set(table["fit_status"]) == {j1.NO_VIABLE_CHECKPOINT}
    assert set(table.loc[table["record"] == l14.EPOCH, "status"]) == {status}
    assert set(fixed["status"]) == {status} and fixed["state_sha256"].notna().all()
    assert set(normalized["status"]) == {l14.NO_NORMALIZED_CANDIDATE}
    assert normalized[["epoch", "mse", "state_sha256"]].isna().all(axis=None)


@pytest.mark.parametrize("mse, status, scored", [
    (None, j1.INCOMPLETE_INTERRUPTED, [j1.COMPLETE]),
    (np.nan, j1.INCOMPLETE_NONFINITE, [j1.COMPLETE, l14.NONFINITE_MEASUREMENT])])
def test_incomplete_budget_retains_no_rule(monkeypatch, mse, status, scored):
    def change(epoch):
        if epoch == 2 and mse is None:
            raise KeyboardInterrupt
        return {**VIABLE, "mse": mse} if epoch == 2 else VIABLE

    _script(monkeypatch, change)
    events = _log_events(monkeypatch)
    table = l14.compare(WORLD, RECIPE, device="cpu")
    rules = table[table["record"] == l14.RULE]
    assert events == FIT_EVENTS and set(table["updates"]) == {8}
    assert table.loc[table["record"] == l14.EPOCH, "status"].tolist() == scored
    assert set(rules["status"]) == {status} and len(rules) == 4
    assert rules[["epoch", "mse", "state_sha256"]].isna().all(axis=None)
    assert rules.loc[rules["split"] == l14.ASSESSMENT, "rows_sha256"].isna().all()


def _main(output, *, world_id=104, device="cuda:0"):
    return l14.main(
        ["--world-id", str(world_id), "--device", device, "--output", str(output)])


def test_cli_runs_the_production_contract(run, tmp_path, monkeypatch, capsys):
    calls, output = [], tmp_path / "l14.csv"

    def recorded(world_id, recipe, *, device):
        calls.append((world_id, recipe, device))
        return run[0]

    monkeypatch.setattr(j1, "resolve_device", torch.device)
    monkeypatch.setattr(l14, "compare", recorded)
    assert _main(output) == 0
    assert calls == [(104, j1.Recipe(epochs=40), torch.device("cuda:0"))]
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    assert f"csv_sha256={digest}" in capsys.readouterr().out
    assert pd.read_csv(output)["status"].tolist() == run[0]["status"].tolist()


def test_cli_refuses_other_inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(l14, "compare", lambda *args, **options: pytest.fail("fitted"))
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    kept, new = tmp_path / "kept.csv", tmp_path / "new.csv"
    kept.write_bytes(b"kept")
    for options in ({"world_id": 101}, {"device": "cpu"}):
        with pytest.raises(SystemExit):
            _main(new, **options)
    with pytest.raises(RuntimeError, match="CUDA"):
        _main(new)
    with pytest.raises(FileExistsError):
        _main(kept)
    assert kept.read_bytes() == b"kept" and not new.exists()
