"""Focused L11 checks; run `python -m pytest` from the repository root."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from scipy.special import expit

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l11 as l11
from experiments import masked_night_data as d0
from experiments import masked_night_heads as h1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_train as j1
from experiments.masked_night_reconstruction import array_sha256

N_SMOKE_ROWS, PRIVATE = 53, list(d0.PRIVATE_COLUMNS)
SIZES = {d0.HEAD_TRAIN: 8192, d0.HEAD_DEV: 2048, d0.DIAG: l11.SMOKE.n_diag}


def stub(broken=None, seen=None):
    """A freeze_arms with fixed linear encoders; broken maps an arm to (status, encode)."""
    def freeze(cell, profile, init_id, *, device):
        """Encoders and FIT rows in the L03 layout."""
        rng, encoders, records = np.random.default_rng(3), {}, []
        for owner in l11.OWNERS:
            dim = 64 if owner[1] == l11.RAW else 8
            basis = np.linalg.qr(rng.standard_normal((64, 64)))[0][:, :dim]

            def encode(x, basis=basis):
                """Linear features of observed rows."""
                if seen is not None:
                    seen.append(array_sha256(x))
                return x @ basis

            status, encode = (broken or {}).get(owner[1], (h1.COMPLETE, encode))
            state = {"dim": dim, "state_sha256": owner[1]}
            encoders[owner] = status, state, encode
            records.append({"record": l03.FIT, "readout": owner[0], "arm": owner[1], **state,
                            "status": status, "pretrain_sha256": "x", "pre_dev_sha256": "x"})
        return encoders, records
    return freeze


def task_rows(table):
    """HEAD rows of single tasks, without the family averages."""
    return table[(table["record"] == l11.HEAD) & (table["task"].astype(str) != l11.AVERAGE)]


@pytest.fixture(scope="module")
def world():
    """Linear pilot world of the production design."""
    return d0.make_world(l11.PROTOCOL.seed, 101)


def test_production_design_and_directions_are_fixed(world):
    """Two seeded unit directions per family, and the smoke task is the first of each."""
    assert l11.PRIMARY == l11.Study(l11.Unit(101, 0), 2, (512, 2048, 8192), 8192)
    assert (l11.SLOPE, l11.INTERCEPT, l11.REPLICATE) == (1.5, 0.0, 60_000)
    tasks = l11.make_tasks(world, 2)
    assert [(task.family, task.number) for task in tasks] == [
        (family, number) for family in (l11.SHARED, l11.PRIVATE) for number in range(2)]
    assert l11.make_tasks(world, 1) == tasks[::2]
    for position, (task, dim) in enumerate(zip(tasks, (4, 4, 16, 16))):
        key = 16, 101, position // 2, task.number
        sequence = np.random.SeedSequence(world.seed, spawn_key=key)
        expected = np.random.Generator(np.random.PCG64(sequence)).standard_normal(dim)
        np.testing.assert_allclose(task.direction, expected / np.linalg.norm(expected), atol=1e-15)
    assert l11.make_tasks(d0.make_world(world.seed, 102), 2)[0] != tasks[0]


def test_labels_are_keyed_by_task_and_role_and_nested(world):
    """Labels follow their domain 17 uniforms, and a smaller draw is an exact prefix."""
    tasks, first = l11.make_tasks(world, 2), set()
    for role, code in ((d0.HEAD_TRAIN, 2), (d0.HEAD_DEV, 3)):
        x, y = l11.draw_labeled(world, tasks, role, 2048)
        assert np.array_equal(l11.draw_labeled(world, tasks, role, 512)[1], y[:, :512])
        latent = l11.true_factors(world, role, 2048)
        for position, task in enumerate(tasks):
            key = 17, 101, position // 2, task.number, code, 60_000
            sequence = np.random.SeedSequence(world.seed, spawn_key=key)
            uniforms = np.random.Generator(np.random.PCG64(sequence)).random(2048)
            inputs = latent if task.family == l11.SHARED else x[:, PRIVATE]
            p = expit(1.5 * inputs @ np.array(task.direction))
            assert np.array_equal(y[position], uniforms < p)
            first.add(uniforms[0])
    assert len(first) == 8


def test_shared_bayes_integrates_the_posterior_and_private_is_known(world):
    """Shared rules match dense conditioning, private rules are the label law itself."""
    x = d0.sample_rows(world, d0.DIAG, 512, replicate=60_000)
    latent, grid = l11.true_factors(world, d0.DIAG, 512), np.linspace(-12.0, 12.0, 4001)
    gain = np.linalg.solve(d0.source_covariance(world), world.loadings)
    density = np.exp(-0.5 * grid ** 2)
    for task in l11.make_tasks(world, 2):
        direction, changed = np.array(task.direction), x.copy()
        observed, fields = l11.observed_log_proba(world, task, x)
        p, law = np.exp(observed[1]), np.exp(l11.label_log_proba(task, x, latent)[1])
        if task.family == l11.PRIVATE:
            changed[:, :d0.SHARED_DIM] += 1.0
            expected = expit(1.5 * x[:, PRIVATE] @ direction)
            assert fields == {"quadrature_order": 0} and np.array_equal(p, law)
        else:
            changed[:, PRIVATE] += 1.0
            variance = 1.0 - direction @ world.loadings.T @ gain @ direction
            logits = 1.5 * (x @ gain @ direction[:, None] + np.sqrt(variance) * grid)
            expected = expit(logits) @ density / density.sum()
            assert fields["quadrature_order"] == 64 and variance == pytest.approx(1.0 / 49.0)
            gap = law - p
            assert np.abs(gap).max() > 0.01
            assert abs(gap.mean()) < 5.0 * gap.std(ddof=1) / np.sqrt(len(gap))
        np.testing.assert_allclose(p, expected, rtol=0, atol=1e-10)
        np.testing.assert_allclose(
            np.exp(l11.observed_log_proba(world, task, changed)[0][1]), p, rtol=0, atol=1e-12)


def test_observed_rule_rejects_a_nonlinear_world():
    """The Gaussian posterior holds in the linear cell only, so every task raises as in L10."""
    world = d0.make_world(l11.PROTOCOL.seed, 101, nonlinear=True)
    x = d0.sample_rows(world, d0.DIAG, 8, replicate=60_000)
    for task in l11.make_tasks(world, 1):
        with pytest.raises(ValueError, match=f"needs a {d0.LINEAR_SHARED} world"):
            l11.observed_log_proba(world, task, x)


def test_tasks_then_encoders_then_heads_then_diag(monkeypatch):
    """Encoders freeze before labels, heads before DIAG, and features see observed rows only."""
    events, seen = [], []

    def logged(name, function):
        """Record the name, or the drawn role, of each call."""
        def call(*args, **kwargs):
            """Log and forward one call."""
            events.append(args[1] if name == "sample_rows" else name)
            return function(*args, **kwargs)
        return call

    monkeypatch.setattr(l03, "freeze_arms", logged("freeze_arms", stub(seen=seen)))
    for name in ("make_tasks", "sample_rows", "fit_head"):
        monkeypatch.setattr(l11, name, logged(name, getattr(l11, name)))
    l11.run(l11.SMOKE, device="cpu")
    assert events == ["make_tasks", "freeze_arms", d0.HEAD_TRAIN, d0.HEAD_DEV,
                      *["fit_head"] * 2 * len(l11.OWNERS), d0.DIAG]
    world = d0.make_world(l11.PROTOCOL.seed, l11.PROTOCOL.smoke_world_id)
    assert set(seen) == {array_sha256(d0.sample_rows(world, role, n, replicate=60_000))
                         for role, n in SIZES.items()}


def test_budgets_labels_and_parameters_match_across_arms(monkeypatch):
    """Every arm shares nested labels, and contrasts are paired differences of HEAD rows."""
    fits = []

    def kept(*args, **kwargs):
        """Keep each fitted head."""
        fits.append(h1.fit_head(*args, **kwargs))
        return fits[-1]

    monkeypatch.setattr(l03, "freeze_arms", stub())
    monkeypatch.setattr(l11, "fit_head", kept)
    table = l11.run(replace(l11.SMOKE, budgets=h1.BUDGETS), device="cpu")
    heads, contrasts = task_rows(table), table[table["record"] == r0.CONTRAST]
    assert len(heads) == 5 * 3 * 2 and set(heads["status"]) == {h1.COMPLETE}
    assert set(heads["train_labels"]) == {512, 2048, 8192} and set(heads["dev_labels"]) == {2048}
    labels = heads.groupby(["family", "train_labels"])[["labels_sha256", "train_labels_sha256"]]
    assert (labels.nunique() == 1).to_numpy().all()
    assert heads["dev_labels_sha256"].nunique() == 2
    sizes = {(fit.input_dim, sum(map(np.size, fit.head.parameters))) for fit in fits}
    assert sizes == set(zip(heads["input_dim"], heads["n_coefficients"])) == {(8, 9), (64, 65)}
    bayes = table[(table["record"] == l11.BAYES_RISK) & (table["access"] == l11.OBSERVED_X)]
    bayes = bayes.set_index("family").loc[heads["family"]]
    for name in l11.METRICS:
        excess = heads[f"excess_{name}"].to_numpy()
        assert (excess >= 0.0).all()
        np.testing.assert_allclose(excess, heads[name].to_numpy() - bayes[name], atol=1e-12)
    assert set(table.loc[table["access"] == l11.PRIVILEGED_LATENT, "family"]) == {l11.SHARED}
    keys = ["arm", "family", "task", "train_labels"]
    scores = table[table["record"] == l11.HEAD].set_index(keys)[list(l11.METRICS)].to_dict()
    assert len(contrasts) == 3 * 3 * 4 * 2 and set(contrasts["status"]) == {h1.COMPLETE}
    assert set(contrasts["deff"]) == {1.0}
    for row in contrasts.to_dict("records"):
        found, group = scores[row["metric"]], [row[name] for name in keys[1:]]
        expected = found[(row["arm"], *group)] - found[(row["reference_arm"], *group)]
        assert row["delta"] == pytest.approx(expected, abs=1e-12)
        assert row["lo95"] < row["delta"] < row["hi95"] and row["n_pairs"] == 256


def test_design_effect_scales_errors_but_not_means_or_degenerate_rows(monkeypatch):
    """A deff of 4 doubles the SEM and half-widths of base-level differences."""
    monkeypatch.setattr(r0, "DEFF", 4.0)
    tasks, terms = [l11.Task(l11.SHARED, number, ()) for number in range(2)], {}
    draws = np.random.default_rng(5).standard_normal((4, 2, 4, 16))
    draws[3] = draws[0]
    for owner, parts in zip(l11.OWNERS, draws):
        for task, values in zip((0, 1, l11.AVERAGE), (*parts, parts.mean(axis=0))):
            terms[owner, 512, l11.SHARED, task] = values
    rows = l11.contrast_rows(tasks, (512,), terms)
    assert len(rows) == 3 * 4 * 2
    for row in rows:
        if row["family"] == l11.PRIVATE:
            assert row["status"] == r0.PAIR_UNUSABLE and "deff" not in row
            continue
        left, right = (
            terms[owner, 512, l11.SHARED, row["task"]][l11.MEASURES.index(row["metric"])]
            for owner in ((row["readout"], row["arm"]),
                          (row["reference_readout"], row["reference_arm"])))
        difference = left - right
        assert (row["status"], row["deff"], row["n_pairs"]) == (h1.COMPLETE, 4.0, 16)
        assert row["delta"] == pytest.approx(difference.mean(), abs=1e-12)
        if row["reference_arm"] == l11.FROZEN_RANDOM:
            assert row["se"] is row["lo95"] is row["hi95"] is None
            assert row["interval"] == "DEGENERATE_NO_INTERVAL"
            continue
        se = 2.0 * difference.std(ddof=1) / np.sqrt(16)
        bounds = row["delta"] - 1.959963984540054 * se, row["delta"] + 1.959963984540054 * se
        assert (row["se"], row["lo95"], row["hi95"]) == pytest.approx((se, *bounds), abs=1e-12)
        assert row["interval"] == l11.INTERVAL


def test_unusable_arms_and_heads_keep_their_rows(monkeypatch):
    """A missing encoder, nonfinite features and a failed solver keep labels without scores."""
    def missing(x):
        """Nonfinite features on every role."""
        return np.full((len(x), 8), np.nan)

    def late(x):
        """Nonfinite features on DIAG only."""
        return missing(x) if len(x) == l11.SMOKE.n_diag else x[:, :8]

    expected = {l11.JEPA: "INCOMPLETE", l11.RECONSTRUCTION: l11.HEAD_NONFINITE,
                l11.FROZEN_RANDOM: l11.DIAG_NONFINITE, l11.SHUFFLED_JEPA: h1.COMPLETE,
                l11.RAW: h1.COMPLETE}
    monkeypatch.setattr(l03, "freeze_arms", stub({
        l11.JEPA: ("INCOMPLETE", None), l11.RECONSTRUCTION: (h1.COMPLETE, missing),
        l11.FROZEN_RANDOM: (h1.COMPLETE, late)}))
    table = l11.run(l11.SMOKE, device="cpu")
    heads, contrasts = task_rows(table), table[table["record"] == r0.CONTRAST]
    assert len(table) == N_SMOKE_ROWS and len(heads) == 10
    assert list(heads["status"]) == [expected[arm] for arm in heads["arm"]]
    assert (heads["log_loss"].notna() == (heads["status"] == h1.COMPLETE)).all()
    assert heads["train_labels_sha256"].notna().all() and set(heads["train_labels"]) == {512}
    assert heads.loc[heads["arm"] == l11.FROZEN_RANDOM, "selected_l2"].notna().all()
    assert set(contrasts["status"]) == {r0.PAIR_UNUSABLE} and contrasts["delta"].isna().all()
    *finished, last = h1.CANDIDATES[h1.LOGISTIC]
    monkeypatch.setitem(h1.CANDIDATES, h1.LOGISTIC, (*finished, replace(last, iterations=1)))
    monkeypatch.setattr(l03, "freeze_arms", stub())
    table = l11.run(l11.SMOKE, device="cpu")
    heads = task_rows(table)
    assert len(table) == N_SMOKE_ROWS and set(heads["status"]) == {h1.INCOMPLETE_SOLVER}
    assert heads["candidate_status"].str.endswith(h1.INCOMPLETE_SOLVER).all()
    assert heads["n_coefficients"].notna().all() and table["delta"].isna().all()
    assert heads[["log_loss", "selected_l2"]].isna().to_numpy().all()


def test_smoke_recreates_and_publishes_the_l03_fits(tmp_path, monkeypatch):
    """The real L03 smoke fits give every row once, with digests and no overwrite."""
    monkeypatch.setattr(j1, "VARIANCE_FLOOR", 0.0)
    argv = ["--smoke", "--device", "cpu", "--output", str(tmp_path / "l11.csv")]
    assert l11.main(argv) == 0
    table = pd.read_csv(tmp_path / "l11.csv", float_precision="round_trip")
    assert len(table) == N_SMOKE_ROWS
    assert set(table["scope"]) == {l03.SMOKE_ONLY} and set(table["world_id"]) == {990001}
    fits, heads = table[table["record"] == l03.FIT], task_rows(table)
    assert set(zip(fits["readout"], fits["arm"])) == set(l11.OWNERS) and len(fits) == 5
    assert fits["initial_encoder_sha256"].nunique() == 1
    done = fits[fits["status"] == h1.COMPLETE]
    assert l11.RAW in set(done["arm"]) and done["state_sha256"].notna().all()
    assert (done["readout_sha256"].notna() == (done["arm"] != l11.RAW)).all()
    assert (heads["log_loss"].notna() == (heads["status"] == h1.COMPLETE)).all()
    with pytest.raises(FileExistsError):
        l11.main(argv)
