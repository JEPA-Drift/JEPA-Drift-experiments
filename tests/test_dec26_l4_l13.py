"""Focused L13 checks; run `python -m pytest` from the repository root."""
import contextlib
import io
import json
import stat
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l11 as l11
from experiments import dec26_l4_l13 as l13
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_run as e0
from experiments.masked_night_reconstruction import state_sha256

N_ROWS, N_HEADS, INCOMPLETE = 40, 16, "INCOMPLETE"


def stub(broken=None):
    """A freeze_encoders with linear tokens; broken maps an arm to its encode, None if unfitted."""
    def freeze(rows, profile, init_id, device):
        """FIT rows and token states in the L13 layout, without any ArmResult."""
        rng, encoders, changed = np.random.default_rng(7), {}, broken or {}
        for arm in l13.ENCODERS:
            weights = rng.standard_normal((d0.OBS_DIM, l13.TOKEN_DIM))

            def encode(x, weights=weights):
                """Linear tokens of observed rows."""
                return x @ weights

            pretrain = encode(rows[d0.PRETRAIN])
            frozen = l13.Frozen(encode, pretrain, *a3.fit_token_pca(pretrain))
            frozen = frozen._replace(encode=changed.get(arm, encode))
            status = INCOMPLETE if frozen.encode is None else e0.COMPLETE
            row = {"record": l03.FIT, "arm": arm, "readout": l13.UNSUPERVISED, "status": status,
                   "state_sha256": arm}
            encoders[arm] = row, (None if frozen.encode is None else frozen)
        return {}, encoders
    return freeze


def of(table, record):
    """Rows of one record type."""
    return table[table["record"] == record]


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """Published L13 smoke with checkpoints and the L11 smoke at its budget, both read as text."""
    root, printed, arms = tmp_path_factory.mktemp("l13"), io.StringIO(), []
    fit_arm, options = l13.fit_arm, ["--smoke", "--device", "cpu", "--output"]

    def counted(arm, *args, **kwargs):
        """Record and forward one training call."""
        arms.append(arm)
        return fit_arm(arm, *args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l13, "fit_arm", counted)
        patch.setattr(l11, "SMOKE", replace(l11.SMOKE, budgets=(l13.BUDGET,)))
        with contextlib.redirect_stdout(printed):
            assert l13.main([*options, str(root / "l13.csv"),
                             "--checkpoint-dir", str(root / "states")]) == 0
        assert l11.main([*options, str(root / "l11.csv")]) == 0
    tables = [pd.read_csv(root / name, dtype=str) for name in ("l13.csv", "l11.csv")]
    return root, printed.getvalue(), arms, *tables


def test_design_is_task_zero_and_the_middle_budget_of_l11():
    """The study reuses the L11 unit, DIAG size, first tasks and second budget."""
    assert l13.PRIMARY == l11.Study(l11.Unit(101, 0), 1, (2048,), 8192)
    assert l13.BUDGET == l11.PRIMARY.budgets[1] and l13.SMOKE.n_diag == 256
    assert set(l13.ENCODERS) == set(l11.ENCODER_ARMS) and len(l13.ENCODERS) == 4
    world = d0.make_world(l11.PROTOCOL.seed, 101)
    assert l11.make_tasks(world, l13.PRIMARY.n_tasks) == l11.make_tasks(world, 2)[::2]


def test_supervised_direction_finds_a_label_token_that_pca_misses():
    """The first column is the label covariance, the rest are PCs of its complement."""
    rng, scales = np.random.default_rng(11), np.full(l13.TOKEN_DIM, 0.01)
    scales[:10], scales[-1] = 3.0, 1.0
    pretrain, tokens = (
        rng.standard_normal((n, l13.TOKEN_DIM)) * scales for n in (1024, l13.BUDGET))
    labels = (tokens[:, -1] > 0.0).astype(np.int64)
    status, basis = l13.supervised_projection(tokens, labels, pretrain)
    assert status == e0.COMPLETE and basis.shape == (512, 8) and basis[-1, 0] > 0.9
    assert np.abs(a3.fit_token_pca(pretrain)[1][-1]).max() < 0.1
    expected = ((tokens - tokens.mean(axis=0)) * (labels - labels.mean())[:, None]).mean(axis=0)
    np.testing.assert_allclose(basis[:, 0], expected / np.linalg.norm(expected), atol=1e-12)
    np.testing.assert_allclose(basis.T @ basis, np.eye(8), atol=1e-9)
    centered = pretrain - pretrain.mean(axis=0)
    residual = centered - np.outer(centered @ basis[:, 0], basis[:, 0])
    top = np.linalg.svd(residual, compute_uv=False)[:7]
    np.testing.assert_allclose(np.linalg.norm(centered @ basis[:, 1:], axis=0), top, rtol=1e-8)


def test_degenerate_and_nonfinite_directions_are_not_replaced():
    """Constant tokens, one label class and a missing token each keep a fixed status."""
    tokens, labels = np.random.default_rng(3).standard_normal((64, 512)), np.arange(64) % 2
    missing = tokens.copy()
    missing[0, 0] = np.nan
    cases = ((np.full_like(tokens, 0.1), labels, l13.DIRECTION_DEGENERATE),
             (tokens, np.ones(64, dtype=int), l13.DIRECTION_DEGENERATE),
             (missing, labels, l13.DIRECTION_NONFINITE))
    for changed, y, status in cases:
        assert l13.supervised_projection(changed, y, tokens) == (status, None)


def test_each_role_is_drawn_after_the_fits_that_must_not_read_it(monkeypatch):
    """Supervised projections precede HEAD_DEV, and every head precedes DIAG."""
    events = []

    def logged(module, name, role=None):
        """Log the function name, or its role argument, of each call."""
        function = getattr(module, name)

        def call(*args, **kwargs):
            """Log and forward one call."""
            events.append(name if role is None else args[role])
            return function(*args, **kwargs)
        monkeypatch.setattr(module, name, call)

    monkeypatch.setattr(l13, "freeze_encoders", stub())
    for target in ((l11, "make_tasks"), (l13, "freeze_encoders"), (l11, "draw_labeled", 2),
                   (l13, "fit_projections"), (l11, "fit_head"), (l13, "sample_rows", 1)):
        logged(*target)
    l13.run(l13.SMOKE, device="cpu")
    assert events == ["make_tasks", "freeze_encoders", d0.HEAD_TRAIN, "fit_projections",
                      d0.HEAD_DEV, *["fit_head"] * N_HEADS, d0.DIAG]


def test_projections_depend_on_the_train_budget_only(monkeypatch):
    """Other HEAD_DEV, DIAG and later HEAD_TRAIN rows move no projection, TRAIN labels do."""
    draw = l11.draw_labeled

    def later(world, tasks, role, n):
        """Change HEAD_DEV, and HEAD_TRAIN after the budget."""
        x, y = draw(world, tasks, role, n)
        start = 0 if role == d0.HEAD_DEV else l13.BUDGET
        x[start:], y[:, start:] = 1.0 - 2.0 * x[start:], 1 - y[:, start:]
        return x, y

    def flipped(world, tasks, role, n):
        """Swap the two label classes."""
        x, y = draw(world, tasks, role, n)
        return x, 1 - y

    def negated(*args, **kwargs):
        """DIAG draw with other rows."""
        return -d0.sample_rows(*args, **kwargs)

    monkeypatch.setattr(l13, "freeze_encoders", stub())
    tables = [of(l13.run(l13.SMOKE, device="cpu")[0], l11.HEAD)]
    monkeypatch.setattr(l13, "sample_rows", negated)
    for changed in (later, flipped):
        monkeypatch.setattr(l11, "draw_labeled", changed)
        tables.append(of(l13.run(l13.SMOKE, device="cpu")[0], l11.HEAD))
    first, other, swapped = (table["readout_sha256"].to_numpy() for table in tables)
    supervised = (tables[0]["readout"] == l13.SUPERVISED).to_numpy()
    assert (first == other).all() and (tables[0]["log_loss"] != tables[1]["log_loss"]).all()
    assert ((first != swapped) == supervised).all()


def test_readouts_match_in_capacity_and_labels_and_pair_on_diag(monkeypatch):
    """Both readouts share size, head and labels, and contrasts are paired score differences."""
    monkeypatch.setattr(l13, "freeze_encoders", stub())
    table = l13.run(l13.SMOKE, device="cpu")[0]
    heads, contrasts = of(table, l11.HEAD), of(table, r0.CONTRAST)
    assert len(table) == N_ROWS and len(heads) == len(contrasts) == N_HEADS
    assert set(heads["status"]) == set(contrasts["status"]) == {e0.COMPLETE}
    shared = {"dim": 8, "input_dim": 8, "n_coefficients": 9, "token_dim": 512,
              "n_loadings": 4096, "train_labels": 2048, "dev_labels": 2048,
              "unique_labels": 4096}
    assert all(set(heads[name]) == {value} for name, value in shared.items())
    names = ["readout", "readout_fit_role", "projection_labels", "label_directions",
             "pretrain_directions", "label_dof"]
    assert set(heads[names].itertuples(index=False, name=None)) == {
        (l13.SUPERVISED, "HEAD_TRAIN_AND_PRETRAIN", 2048, 1, 7, 511),
        (l13.UNSUPERVISED, d0.PRETRAIN, 0, 0, 8, 0)}
    assert (heads.groupby("family")["labels_sha256"].nunique() == 1).all()
    digests = heads.groupby(["readout", "arm"])["readout_sha256"].nunique()
    assert (digests[l13.SUPERVISED] == 2).all() and (digests[l13.UNSUPERVISED] == 1).all()
    bayes = of(table, l11.BAYES_RISK)
    bayes = bayes[bayes["access"] == l11.OBSERVED_X].set_index("family").loc[heads["family"]]
    scores = heads.set_index(["readout", "arm", "family"])
    for name in l11.METRICS:
        expected = heads[name].to_numpy() - bayes[name].to_numpy()
        np.testing.assert_allclose(heads[f"excess_{name}"], expected, atol=1e-12)
    for row in contrasts.to_dict("records"):
        left, right = (scores.loc[(readout, row["arm"], row["family"]), row["metric"]]
                       for readout in l13.READOUTS)
        assert row["delta"] == pytest.approx(left - right, abs=1e-12)
        assert (row["reference_arm"], row["n_pairs"], row["deff"]) == (row["arm"], 256, 1.0)
    monkeypatch.setattr(r0, "DEFF", 4.0)
    wide = of(l13.run(l13.SMOKE, device="cpu")[0], r0.CONTRAST)
    assert np.array_equal(wide["delta"], contrasts["delta"])
    np.testing.assert_allclose(wide["se"], 2.0 * contrasts["se"], rtol=1e-12)
    np.testing.assert_allclose(
        wide["hi95"] - wide["lo95"], 2.0 * (contrasts["hi95"] - contrasts["lo95"]), rtol=1e-9)


def test_unusable_projections_keep_their_rows(monkeypatch):
    """Failed arms and directions keep labels and a status, and their contrasts are withheld."""
    def constant(x):
        """Tokens without any variance."""
        return np.zeros((len(x), l13.TOKEN_DIM))

    def missing(x):
        """Nonfinite tokens."""
        return np.full((len(x), l13.TOKEN_DIM), np.nan)

    monkeypatch.setattr(l13, "freeze_encoders", stub({
        l11.JEPA: None, l11.RECONSTRUCTION: constant, l11.SHUFFLED_JEPA: missing}))
    table = l13.run(l13.SMOKE, device="cpu")[0]
    heads, contrasts = of(table, l11.HEAD), of(table, r0.CONTRAST)
    assert len(table) == N_ROWS and (heads["train_labels"] == l13.BUDGET).all()
    status = heads.groupby(["readout", "arm"])["status"].agg(set)
    assert status[l13.SUPERVISED].to_dict() == {
        l11.JEPA: {INCOMPLETE}, l11.RECONSTRUCTION: {l13.DIRECTION_DEGENERATE},
        l11.SHUFFLED_JEPA: {l13.DIRECTION_NONFINITE}, l11.FROZEN_RANDOM: {e0.COMPLETE}}
    assert status[l13.UNSUPERVISED, l11.JEPA] == {INCOMPLETE}
    assert status[l13.UNSUPERVISED, l11.SHUFFLED_JEPA] == {l11.HEAD_NONFINITE}
    assert (heads["log_loss"].notna() == (heads["status"] == e0.COMPLETE)).all()
    usable = contrasts["arm"] == l11.FROZEN_RANDOM
    assert set(contrasts.loc[usable, "status"]) == {e0.COMPLETE}
    assert set(contrasts.loc[~usable, "status"]) == {r0.PAIR_UNUSABLE}
    assert contrasts.loc[~usable, "delta"].isna().all()


def test_unsupervised_rows_repeat_the_l03_and_l11_smoke(smoke):
    """One fit per arm gives the L03 digests, and TOKEN_PCA heads equal L11 as published text."""
    _, _, arms, *tables = smoke
    assert arms == list(l13.ENCODERS) and len(tables[0]) == N_ROWS
    fits, heads = [], []
    for table in tables:
        table = table[table["readout"] == l13.UNSUPERVISED]
        fits.append(of(table, l03.FIT).set_index("arm").sort_index())
        kept = of(table, l11.HEAD)
        kept = kept[kept["task"] != l11.AVERAGE]
        heads.append(kept.set_index(["arm", "family"]).sort_index())
    names = ["status", "state_sha256", "readout_sha256", "normalizer_sha256",
             "initial_encoder_sha256", "fitted_pretrain_sha256", "pretrain_sha256",
             "recipe_sha256", "checkpoint_rule", "checkpoint_epoch", "updates", "last_mse"]
    assert set(fits[0]["status"]) == {e0.COMPLETE} and len(fits[0]) == 4
    pd.testing.assert_frame_equal(fits[0][names], fits[1][names])
    names = ["status", "state_sha256", "labels_sha256", "diag_x_sha256", "n_coefficients",
             "selected_l2", "dev_log_loss", *l11.MEASURES]
    assert len(heads[0]) == 8
    pd.testing.assert_frame_equal(heads[0][names], heads[1][names])


def test_private_states_reload_without_training(smoke):
    """The four fitted states have local provenance and rebuild their TOKEN_PCA digests."""
    root, printed, _, table, _ = smoke
    directory, first = root / "states", table.iloc[0]
    manifest = json.loads((directory / e0.MANIFEST).read_text())
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert {path.name for path in directory.iterdir()} == {
        e0.MANIFEST, *(f"{arm}.pt" for arm in l13.ENCODERS)}
    assert (manifest["world_id"], manifest["init_id"], manifest["cell"]) == (
        990001, 0, d0.LINEAR_SHARED)
    assert manifest["recipe_sha256"] == first["recipe_sha256"]
    assert {role: part["sha256"] for role, part in manifest["sets"].items()} == {
        d0.PRETRAIN: first["pretrain_sha256"], d0.PRE_DEV: first["pre_dev_sha256"]}
    assert str(root) not in (root / "l13.csv").read_text() and str(directory) not in printed
    pretrain = a1._fit_rows(d0.LINEAR_SHARED, e0.SMOKE)[d0.PRETRAIN]
    for row in of(table, l03.FIT).to_dict("records"):
        identity, checkpoint, model = e0.load_private_arm(directory, row["arm"])
        assert identity["budget_updates"] == (0 if row["arm"] == l11.FROZEN_RANDOM else 8)
        assert state_sha256(checkpoint.state) == row["state_sha256"]
        assert identity["digests"]["checkpoint"] == row["state_sha256"]
        tokens = a3.column_latents(model, checkpoint.normalizer, pretrain, "cpu")
        digest = l13.pair_sha256(*a3.fit_token_pca(tokens))
        assert digest == row["readout_sha256"] == manifest["token_pca_sha256"][row["arm"]]


def test_default_cli_writes_the_table_only(tmp_path, monkeypatch):
    """Without --checkpoint-dir no state is saved, and existing or equal paths are refused."""
    monkeypatch.setattr(l13, "freeze_encoders", stub())
    argv = ["--smoke", "--device", "cpu", "--output", str(tmp_path / "l13.csv")]
    with pytest.raises(SystemExit):
        l13.main([*argv, "--checkpoint-dir", str(tmp_path / "l13.csv")])
    with pytest.raises(FileExistsError):
        l13.main([*argv, "--checkpoint-dir", str(tmp_path)])
    assert l13.main(argv) == 0
    assert [path.name for path in tmp_path.iterdir()] == ["l13.csv"]
    with pytest.raises(FileExistsError):
        l13.main(argv)
