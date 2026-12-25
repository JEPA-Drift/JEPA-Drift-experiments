"""Focused A1 checks; run `python -m pytest` from the repository root."""
import contextlib
import dataclasses
import hashlib
import io
import json

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments import masked_night_tokens as m0
from experiments import masked_night_train as j1

SEED, WORLD = e0.SEED, e0.SMOKE.world_id
RECIPES = a1.matched_recipes(e0.SMOKE.recipe)
WHOLE, RANDOM = RECIPES[m0.WHOLE_GROUPS], RECIPES[m0.RANDOM_COLUMNS]


def _targets(masks):
    return [mask.target.tolist() for mask in masks]


@pytest.fixture(scope="module")
def ablation():
    roles = []

    def logged(world, role, n, **options):
        roles.append((world.world_id, role, n))
        return d0.sample_rows(world, role, n, **options)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(a1, "sample_rows", logged)
        table, fits = a1.run_ablation(d0.LINEAR_SHARED, e0.SMOKE, device="cpu")
    return table.set_index(["mode", "arm"]), fits, roles


def test_recipes_differ_only_in_mask_mode():
    whole, random = a1.matched_recipes(e0.PRIMARY.recipe).values()
    assert whole == e0.PRIMARY.recipe and whole.updates == random.updates == 1280
    assert random.mask.mode == m0.RANDOM_COLUMNS
    assert dataclasses.replace(random, mask=whole.mask) == whole
    assert dataclasses.replace(random.mask, mode=m0.WHOLE_GROUPS) == whole.mask


def test_every_mask_pair_has_matched_geometry():
    batches = [list(j1.training_batches(recipe, SEED, WORLD)) for recipe in (WHOLE, RANDOM)]
    assert len(batches[0]) == len(batches[1]) == WHOLE.updates
    for (rows, whole), (same_rows, random) in zip(*batches):
        np.testing.assert_array_equal(rows, same_rows)
        for mask in (whole, random):
            assert (mask.context.size, mask.target.size) == (44, 20)
            assert sorted([*mask.context, *mask.target]) == list(range(d0.OBS_DIM))
            assert np.isin(mask.target, d0.PRIVATE_COLUMNS).sum() == 4
        counts = [[np.isin(group, mask.target).sum() for group in d0.GROUPS]
                  for mask in (whole, random)]
        assert sorted(counts[0]) == [0, 0, 0, 0, 8, 8]
        assert sum(counts[1]) == 16 and not np.isin(counts[1], (0, 8)).all()


def test_mask_streams_are_local_and_independent():
    torch_state, numpy_state = torch.get_rng_state(), np.random.get_state()
    alone = [[mask for _, mask in j1.training_batches(recipe, SEED, WORLD)]
             for recipe in (WHOLE, RANDOM)]
    interleaved = []
    for pair in zip(*(j1.training_batches(recipe, SEED, WORLD) for recipe in (WHOLE, RANDOM))):
        a1.ridge_groups(RANDOM.mask, SEED, WORLD)
        interleaved.append([mask for _, mask in pair])
    for recipe, masks, mixed in zip((WHOLE, RANDOM), alone, zip(*interleaved)):
        assert _targets(masks) == _targets(mixed)
        held_out = j1.fixed_masks(recipe, SEED, WORLD)
        assert _targets(held_out) != _targets(masks[:len(held_out)])
    assert torch.equal(torch_state, torch.get_rng_state())
    np.testing.assert_equal(np.random.get_state(), numpy_state)


def test_ridge_blocks_use_the_same_columns_and_sizes():
    assert a1.ridge_groups(WHOLE.mask, SEED, WORLD) == d0.GROUPS
    blocks = a1.ridge_groups(RANDOM.mask, SEED, WORLD)
    assert [len(block) for block in blocks] == [len(group) for group in d0.GROUPS]
    assert sorted(sum(blocks, ())) == list(range(d0.SHARED_DIM))
    assert not set(blocks) & set(d0.GROUPS)
    assert blocks == a1.ridge_groups(RANDOM.mask, SEED, WORLD)
    assert blocks != a1.ridge_groups(RANDOM.mask, SEED, WORLD + 1)


def test_worlds_are_labelled():
    assert a1.world_scope(e0.PRIMARY.world_id) == a1.E0_SOURCE_WORLD
    assert a1.world_scope(WORLD) == a1.SMOKE_WORLD
    assert a1.world_scope(1) == a1.FRESH_WORLD


def test_smoke_comparison_is_matched_end_to_end(ablation):
    table, fits, roles = ablation
    assert roles == [(WORLD, d0.PRETRAIN, 64), (WORLD, d0.PRE_DEV, 32)]
    assert list(table.index) == list(fits) == [(m, a) for m in a1.MODES for a in a1.ARMS]
    assert set(table["fit_status"]) == {j1.COMPLETE} and set(table["scope"]) == {a1.SMOKE_WORLD}
    for arm in a1.ARMS:
        whole, random = (table.loc[(mode, arm)] for mode in a1.MODES)
        for name in ("updates", "budget_updates", "n_target", "n_context", "pretrain_sha256"):
            assert whole[name] == random[name]
        assert whole["updates"] == whole["budget_updates"] == (0 if arm == a1.MASKED_RIDGE else 8)
        assert whole["state_sha256"] != random["state_sha256"]
    learned = table["initial_encoder_sha256"].dropna()
    assert len(learned) == 6 and learned.nunique() == 1


def test_whole_group_arms_reproduce_e0(ablation):
    table, _, _ = ablation
    world = d0.make_world(SEED, WORLD)
    rows = {role: d0.sample_rows(world, role, n)
            for role, n in ((d0.PRETRAIN, 64), (d0.PRE_DEV, 32))}
    jepa, shuffled = (e0._learned(arm, rows, e0.SMOKE, torch.device("cpu"))[1]
                      for arm in (a1.JEPA, a1.SHUFFLED_JEPA))
    ridge = e0._linear(a1.MASKED_RIDGE, rows[d0.PRETRAIN])[0]
    for arm, fields in (
            (a1.JEPA, jepa), (a1.SHUFFLED_JEPA, shuffled), (a1.MASKED_RIDGE, ridge)):
        assert table.loc[(m0.WHOLE_GROUPS, arm), "state_sha256"] == fields["state_sha256"]


def test_bad_cells_and_interrupts_raise(monkeypatch):
    with pytest.raises(ValueError, match="unknown cell"):
        a1.run_ablation("OTHER", e0.SMOKE, device="cpu")
    fields = {"fit_status": j1.INCOMPLETE_INTERRUPTED}
    monkeypatch.setattr(e0, "_learned", lambda *args: (None, fields, None))
    with pytest.raises(KeyboardInterrupt):
        a1.run_ablation(d0.LINEAR_SHARED, e0.SMOKE, device="cpu")


def _main(root, device="cpu", heldout="heldout.csv"):
    return a1.main(["--cell", d0.LINEAR_SHARED, "--device", device, "--smoke",
                    "--output", str(root / "a1.csv"), "--heldout", str(root / heldout),
                    "--checkpoint-dir", str(root / "private")])


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    root, events, printed = tmp_path_factory.mktemp("a1"), [], io.StringIO()

    def logged(function, label=None):
        def call(*args, **options):
            events.append(label or args[1])
            return function(*args, **options)
        return call

    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(d0, "_draw_source", logged(d0._draw_source))
        for module, name in ((e0, "fit_arm"), (e0, "fit_pca"), (e0, "fit_raw"),
                             (a1, "fit_masked_ridge")):
            patch.setattr(module, name, logged(getattr(module, name), "FIT"))
        patch.setattr(a1, "run_heldout", logged(a1.run_heldout, "HELDOUT"))
        assert _main(root) == 0
    tables = [pd.read_csv(root / name, float_precision="round_trip")
              for name in ("a1.csv", "heldout.csv")]
    return root, events, printed.getvalue(), *tables


def test_cli_writes_both_tables_and_private_checkpoints(smoke):
    root, _, printed, table, heldout = smoke
    private = root / "private"
    assert list(zip(table["mode"], table["arm"])) == [(m, a) for m in a1.MODES for a in a1.ARMS]
    assert set(table["role"]) == {d0.PRE_DEV} and list(heldout) == list(a1.HELDOUT_COLUMNS)
    manifest = json.loads((private / e0.MANIFEST).read_text())
    for name, key in (("a1.csv", "output_sha256"), ("heldout.csv", "heldout_sha256")):
        digest = hashlib.sha256((root / name).read_bytes()).hexdigest()
        assert manifest[key] == digest and f"csv_sha256={digest}" in printed
    assert private.stat().st_mode & 0o777 == 0o700 and len(list(private.rglob("*.pt"))) == 7
    states = table.set_index(["mode", "arm"])["state_sha256"]
    for mode in a1.MODES:
        for arm in (a1.JEPA, a1.RECONSTRUCTION, a1.SHUFFLED_JEPA):
            identity = e0.load_private_arm(private / mode, arm)[0]
            assert identity["mode"] == identity["recipe"]["mask"]["mode"] == mode
            assert identity["digests"]["checkpoint"] == states[mode, arm]


def test_heldout_rows_and_contrasts_are_complete(smoke):
    heldout, key = smoke[-1], ["bank", "target_kind", "kl_alt_null", "stratum"]
    arms, contrasts = (heldout[heldout["record"] == name] for name in (r0.ARM, r0.CONTRAST))
    assert (len(arms), len(contrasts)) == (264, 416) and r0.PRIMARY.alphas == (0.01, 0.025, 0.05)
    assert set(heldout["status"]) == {j1.COMPLETE} and (contrasts["deff"] == 1.0).all()
    assert set(arms.loc[arms["mode"] == a1.MASK_FREE, "arm"]) == {
        a1.RAW, a1.PCA, a1.FROZEN_RANDOM}
    names = ["mode", "arm", "reference_mode", "reference_arm"]
    pairs = contrasts[names].drop_duplicates().itertuples(index=False, name=None)
    assert list(pairs) == [(*left, *right) for left, right in a1.PAIRS]
    hold, alt = (arms[arms["role"] == role] for role in (d0.HOLD, d0.ALT))
    assert (hold["hold_risk"] == hold["n_alarm"] / r0.SMOKE.n_hold).all()
    counts = alt[["n_useful", "n_prealarm", "n_late", "n_no_alarm"]].sum(axis=1)
    assert (counts == r0.SMOKE.n_alt).all()
    recall = alt.set_index(["mode", "arm", *key])["useful_recall"]
    for row in contrasts[contrasts["metric"] == r0.USEFUL].itertuples():
        cell = tuple(getattr(row, name) for name in key)
        expected = (recall[(row.mode, row.arm, *cell)]
                    - recall[(row.reference_mode, row.reference_arm, *cell)])
        assert row.delta == pytest.approx(expected)


def test_modes_share_the_r0_cohorts(smoke):
    heldout = smoke[-1]
    norm, cohorts = r0._draw(d0.make_world(SEED, WORLD), r0.SMOKE)
    expected = [a1.array_sha256(paths) for paths in cohorts.values()]
    assert set(heldout["norm_sha256"]) == {a1.array_sha256(norm)}
    for mode in (*a1.MODES, a1.MASK_FREE):
        rows = heldout[(heldout["mode"] == mode) & (heldout["record"] == r0.ARM)]
        assert rows["rows_sha256"].drop_duplicates().tolist() == expected


def test_no_heldout_draw_or_refit_crosses_the_freeze(smoke):
    events = smoke[1]
    start = events.index("HELDOUT")
    assert set(events[:start]) == {"FIT", d0.PRETRAIN, d0.PRE_DEV}
    assert events[:start].count("FIT") == 11
    assert set(events[start + 1:]) == {d0.NORM, d0.CAL, d0.HOLD, d0.ALT}


@pytest.mark.parametrize("name", ["a1.csv", "heldout.csv", "private"])
def test_existing_outputs_are_refused(name, tmp_path, monkeypatch):
    (tmp_path / name).write_bytes(b"kept")
    monkeypatch.setattr(a1, "run_ablation", lambda *args, **options: pytest.fail("fitted"))
    with pytest.raises(FileExistsError):
        _main(tmp_path)
    assert [path.name for path in tmp_path.iterdir()] == [name]
    assert (tmp_path / name).read_bytes() == b"kept"


def test_missing_cuda_and_shared_paths_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(RuntimeError, match="CUDA"):
        _main(tmp_path, device="cuda")
    with pytest.raises(SystemExit):
        _main(tmp_path, heldout="a1.csv")
    assert not list(tmp_path.iterdir())
