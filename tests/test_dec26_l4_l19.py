"""Focused L19 checks on bounded CPU fixtures; run `python -m pytest` from the root."""
import json
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l13 as l13
from experiments import dec26_l4_l14 as l14
from experiments import dec26_l4_l19 as l19
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_linear import PCA

SCREEN, BASE, SIZES = r0.SMOKE, r0.SMOKE.profile, (64, 128)
WORLD = d0.make_world(e0.SEED, BASE.world_id)
PARTITION = ["n_prealarm", "n_useful", "n_late", "n_no_alarm", "n_invalid"]


def fit(arm, size=128, epochs=2, **options):
    """One direct A0 fit on the nested rows of a fixture size."""
    recipe = replace(BASE.recipe, n_pretrain=size, epochs=epochs)
    rows = l19.fit_rows(WORLD, recipe, SIZES)
    return a0.fit_arm(
        arm, rows[d0.PRETRAIN], rows[d0.PRE_DEV], pretrain_role=d0.PRETRAIN,
        pre_dev_role=d0.PRE_DEV, seed=e0.SEED, world_id=BASE.world_id, recipe=recipe,
        architecture=e0.ARCHITECTURE, **options)


def run(anchor, size):
    """Table of one fixture size; only the anchor gets the checkpoint directory."""
    directory = anchor.directory if size == SIZES[0] else None
    return l19.run(anchor.study, size, anchor.csv, directory, device="cpu", sizes=SIZES)[0]


def of(table, record, **fields):
    """Rows of one record type with the given field values."""
    keep = table["record"] == record
    for name, value in fields.items():
        keep &= table[name] == value
    return table[keep]


@pytest.fixture(scope="module")
def anchor(tmp_path_factory):
    """Four bounded L13-like states with their manifest and matching L05-like table."""
    root, payload = tmp_path_factory.mktemp("l19"), e0.recipe_payload(BASE)
    rows = l19.fit_rows(WORLD, BASE.recipe, SIZES)
    pretrain = rows[d0.PRETRAIN]
    sets = {role: {"n": len(x), "sha256": a0.array_sha256(x)} for role, x in rows.items()}
    identity = {"profile": BASE.name, "cell": l12.CELL, "seed": e0.SEED,
                "world_id": BASE.world_id, "init_id": 0, "device": "cpu",
                "recipe_sha256": l19.recipe_sha256(BASE)}
    results, fits, readouts = {}, {}, {}
    for arm in l12.ENCODERS:
        results[arm] = fit(arm, SIZES[0], final=True)
        found, digests = results[arm].fit, results[arm].digests
        model = a0.restore_arm(arm, found.checkpoint)
        tokens = a3.column_latents(model, found.checkpoint.normalizer, pretrain, "cpu")
        readouts[arm] = l13.pair_sha256(*a3.fit_token_pca(tokens))
        fits[arm] = {
            "readout": l12.TOKEN, "checkpoint_epoch": found.checkpoint.epoch,
            "updates": found.updates, "budget_updates": found.budget,
            "state_sha256": digests["checkpoint"], "readout_sha256": readouts[arm],
            "fitted_pretrain_sha256": digests["fitted_pretrain"],
            "initial_encoder_sha256": digests["initial_encoder"]}
    for arm in PROTOCOL.arms:
        if not arm.readouts:
            fits[arm.name] = {"readout": l12.DIRECT, **e0._linear(arm.name, pretrain)[0]}
    shared = {**identity, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
              "record": l03.FIT, "role": d0.PRETRAIN, "status": j1.COMPLETE,
              "pretrain_sha256": sets[d0.PRETRAIN]["sha256"],
              "pre_dev_sha256": sets[d0.PRE_DEV]["sha256"]}
    table = pd.DataFrame([{**shared, "arm": arm.name, **fits[arm.name]} for arm in PROTOCOL.arms],
                         columns=list(l03.COLUMNS))
    e0._save_checkpoints(root / "states", results, {
        **identity, **payload, "checkpoint_rule": PROTOCOL.checkpoint_rule, "sets": sets,
        "token_pca_sha256": readouts})
    data = table.to_csv(index=False).encode()
    (root / "l05.csv").write_bytes(data)
    study = l12.Study(SCREEN, 0, "cpu", len(table), e0._sha256(data))
    return SimpleNamespace(study=study, csv=root / "l05.csv", directory=root / "states")


@pytest.fixture(scope="module")
def runs(anchor):
    """Tables by size and the (size, arm) fits that the two runs requested."""
    calls, original = [], a0.fit_arm

    def logged(arm, *args, **options):
        calls.append((options["recipe"].n_pretrain, arm))
        return original(arm, *args, **options)

    with pytest.MonkeyPatch.context() as patch:
        # A few updates may leave a variance under the floor; lift it in this fixture only.
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        patch.setattr(a0, "fit_arm", logged)
        tables = {size: run(anchor, size) for size in SIZES}
    return tables, calls


def test_production_contract_and_schedules_are_fixed():
    """The sizes, epochs, updates, cohorts and source digest are the declared ones."""
    screen, recipe = l19.STUDY.screen, l19.STUDY.screen.profile.recipe
    assert (screen.n_norm, screen.n_cal, screen.n_hold, screen.n_alt) == (4096, 128, 256, 64)
    assert screen.alphas == (0.01, 0.025, 0.05) and screen.profile.world_id == 101
    assert (l19.STUDY.init_id, l19.NORM_REPLICATE, l19.FIRST_REPLICATE) == (0, 7, 85000)
    assert l19.STUDY.source_sha256.startswith("d185e9bb12703d0d") and l19.WIDTH == 8
    assert (l12.TARGET_KIND, l12.KL) == (d0.MEAN, d0.KL_LEVELS[1])
    planned = []
    for size in l19.SIZES:
        sized = replace(recipe, n_pretrain=size)
        epochs = l19.planned_epochs(sized, recipe)
        per_epoch = sized.updates // sized.epochs
        planned.append((size, *((epochs[b], epochs[b] * per_epoch) for b in l19.BUDGETS)))
        assert (sized.batch_size, sized.n_pre_dev) == (256, 2048)
    assert planned == [(8192, (40, 1280), (40, 1280)), (32768, (10, 1280), (40, 5120)),
                       (65536, (5, 1280), (40, 10240))]
    with pytest.raises(ValueError, match="whole epoch"):
        l19.planned_epochs(replace(recipe, n_pretrain=3 * 8192), recipe)


def test_production_pretrain_sizes_are_exact_prefixes():
    """Smaller cohorts are bitwise prefixes, and PRE_DEV does not depend on the size."""
    recipe = l19.STUDY.screen.profile.recipe
    drawn = [l19.fit_rows(WORLD, replace(recipe, n_pretrain=n), l19.SIZES) for n in l19.SIZES]
    largest = drawn[-1][d0.PRETRAIN]
    for n, rows in zip(l19.SIZES, drawn):
        np.testing.assert_array_equal(rows[d0.PRETRAIN], largest[:n])
        np.testing.assert_array_equal(rows[d0.PRE_DEV], drawn[0][d0.PRE_DEV])
    direct = d0.sample_rows(WORLD, d0.PRETRAIN, len(largest))
    np.testing.assert_allclose(largest, direct, rtol=0, atol=1e-12)


def test_cohorts_are_nested_and_common_across_sizes(runs):
    """The larger table repeats every cohort digest of the smaller one and adds its PRETRAIN."""
    digests = []
    for table in runs[0].values():
        rows = of(table, l19.COHORT)
        counts = rows["n_rows"].fillna(rows["n_base"])
        digests.append(dict(zip(zip(rows["role"], counts), rows["rows_sha256"])))
    small, large = digests
    assert small.items() <= large.items() and len(small) == 6
    assert set(large) - set(small) == {(d0.PRETRAIN, 128)}
    setups, recipes = (
        {table[name].iloc[0] for table in runs[0].values()}
        for name in ("setup_sha256", "recipe_sha256"))
    assert (len(setups), len(recipes)) == (1, 2)


def test_anchor_state_belongs_to_both_budgets(anchor, runs):
    """The anchor fits nothing, and its two budget labels carry identical rows."""
    table = runs[0][SIZES[0]]
    assert all(size != SIZES[0] for size, _ in runs[1])
    left, right = (
        table[table["budget"] == budget].drop(columns="budget").reset_index(drop=True)
        for budget in l19.BUDGETS)
    pd.testing.assert_frame_equal(left, right)
    assert left["shared_state"].all()
    learned = json.loads((anchor.directory / e0.MANIFEST).read_text())["learned"]
    fits = of(left, l03.FIT).set_index("arm")
    for arm in l19.TRAINED:
        assert fits.loc[arm, "state_sha256"] == learned[arm]["digests"]["checkpoint"]
        assert fits.loc[arm, ["planned_epoch", "updates", "fit_updates"]].tolist() == [2, 8, 8]


def test_one_fit_supplies_both_sparse_checkpoints(runs):
    """Each captured state is that of a separate fit with exactly its number of epochs."""
    table, calls = runs[0][128], runs[1]
    assert calls == [(128, arm) for arm in (*l19.TRAINED, a0.FROZEN_RANDOM)]
    for arm in l19.TRAINED:
        for epochs, budget in enumerate(l19.BUDGETS, start=1):
            row = of(table, l03.FIT, arm=arm, budget=budget).iloc[0]
            alone = fit(arm, epochs=epochs, final=True)
            assert row["state_sha256"] == alone.digests["checkpoint"]
            assert (row["checkpoint_epoch"], row["updates"]) == (epochs, 8 * epochs)
            assert (row["fit_updates"], row["budget_updates"]) == (16, 16)


def test_capture_is_sparse_and_detached():
    """Only the declared epochs are kept, and later updates do not reach the copies."""
    model = torch.nn.Linear(1, 1, bias=False)
    capture = l19.SparseCapture((5, 40), None)
    for epoch in range(1, 41):
        torch.nn.init.constant_(model.weight, epoch)
        capture(j1.Score(epoch, 1.0 / epoch, 1.0, 1.0, 1, 1.0), model, 256 * epoch)
    torch.nn.init.zeros_(model.weight)
    found = {epoch: (kept.update, kept.state["weight"].item())
             for epoch, (_, kept) in capture.kept.items()}
    assert found == {5: (1280, 5.0), 40: (10240, 40.0)}
    assert not any(kept.state["weight"].requires_grad for _, kept in capture.kept.values())


@pytest.mark.parametrize("final", (False, True))
def test_reconstruction_observer_preserves_the_default_fit(monkeypatch, final):
    """Observation changes neither the scores nor the selected or final checkpoint."""
    monkeypatch.setattr(j1, "VARIANCE_FLOOR", 0.0)
    seen, plain = [], fit(a0.RECONSTRUCTION, final=final)
    hooked = fit(a0.RECONSTRUCTION, final=final, on_score=lambda score, model, updates: (
        seen.append((score, updates, a0.state_sha256(model.state_dict())))))
    scores, updates, digests = zip(*seen)
    assert plain.fit.scores == hooked.fit.scores == scores and updates == (8, 16)
    epoch = 2 if final else min(scores, key=lambda score: score.mse).epoch
    assert plain.selected_epoch == hooked.selected_epoch == epoch
    assert plain.digests == hooked.digests
    assert hooked.digests["checkpoint"] == digests[epoch - 1]


def test_reconstruction_observer_keeps_interruption_rules():
    """An interrupt in the observer ends the fit, and an unscored arm refuses an observer."""
    def interrupt(*_):
        raise KeyboardInterrupt

    stopped = fit(a0.RECONSTRUCTION, on_score=interrupt).fit
    assert (stopped.status, stopped.updates) == (j1.INCOMPLETE_INTERRUPTED, 8)
    assert stopped.checkpoint is None and len(stopped.scores) == 1
    with pytest.raises(ValueError, match="trained arm"):
        fit(a0.FROZEN_RANDOM, on_score=interrupt)


def test_controls_are_matched_and_shared(runs):
    """Both controls use the PRETRAIN rows of their size and one state for both budgets."""
    for size, table in runs[0].items():
        fits = of(table, l03.FIT)
        assert len(fits) == 8 and set(fits["status"]) == {j1.COMPLETE}
        assert set(fits["width"]) == set(fits["rank"]) == {8}
        rows = l19.fit_rows(WORLD, replace(BASE.recipe, n_pretrain=size), SIZES)
        linear = e0._linear(PCA, rows[d0.PRETRAIN])[0]
        assert set(fits["fitted_pretrain_sha256"]) == {linear["fitted_pretrain_sha256"]}
        controls = fits[fits["arm"].isin(l19.CONTROLS)]
        assert controls["shared_state"].all() and len(controls) == 4
        states = controls.groupby("arm")["state_sha256"].unique().map(list).to_dict()
        initial = fits["initial_encoder_sha256"].dropna().unique().tolist()
        assert states == {a0.FROZEN_RANDOM: initial, PCA: [linear["state_sha256"]]}


def test_tables_partition_first_hits_and_match_budgets(runs):
    """ALT hits partition the paths, and contrasts are differences within one budget."""
    columns = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
               r0.PREALARM: "prealarm_rate"}
    for table in runs[0].values():
        arms, contrasts = of(table, r0.ARM), of(table, r0.CONTRAST)
        assert tuple(table) == l19.COLUMNS and (len(arms), len(contrasts)) == (24, 16)
        alt = arms[arms["role"] == d0.ALT]
        assert (alt[PARTITION].sum(axis=1) == SCREEN.n_alt).all()
        measured = {(row["budget"], row["arm"], row["role"]): row
                    for row in arms.to_dict("records")}
        assert set(contrasts["reference_arm"]) == set(l19.REFERENCES)
        for row in contrasts.to_dict("records"):
            left, right = (measured[row["budget"], row[side], row["role"]]
                           for side in ("arm", "reference_arm"))
            name = columns[row["metric"]]
            assert row["arm"] == a0.JEPA
            assert row["delta"] == pytest.approx(left[name] - right[name])
            assert (row["hold_risk"], row["reference_hold_risk"]) == (
                left["hold_risk"], right["hold_risk"])


def test_every_prealarm_is_a_first_hit_with_full_loss():
    """Known hits at both window edges give the exact partition, loss and paired deltas."""
    mixed, silent = np.array([100, 126, 250, 251, -1]), np.full(5, -1)
    hits = {a0.JEPA: mixed, a0.RECONSTRUCTION: silent, a0.FROZEN_RANDOM: mixed, PCA: silent}
    threshold = SimpleNamespace(rank_level=0.05, boundary=1.0)
    detectors = {(budget, arm): l12.Detector(
        j1.COMPLETE, thresholds={0.05: threshold},
        hits={(role, 0.05): hits[arm] for role in (d0.HOLD, d0.ALT)})
                 for budget in l19.BUDGETS for arm in l19.ARMS}
    views = {key: {"budget": key[0], "arm": key[1]} for key in detectors}
    sets = {role: {"role": role} for role in (d0.HOLD, d0.ALT)}
    row = next(row for row in l12.view_rows(views, detectors, sets, (0.05,))
               if row["role"] == d0.ALT)
    assert [row[name] for name in PARTITION] == [1, 2, 1, 1, 0]
    assert (row["useful_recall"], row["hold_risk"]) == (0.4, 0.8)
    assert row["mean_loss"] == pytest.approx(100.2)
    deltas = {(row["budget"], row["reference_arm"], row["metric"]): row["delta"]
              for row in l19.contrast_rows(views, detectors, sets, (0.05,))}
    expected = {r0.ALARM: 0.8, r0.LOSS: -24.8, r0.USEFUL: 0.4, r0.PREALARM: 0.2}
    assert len(deltas) == 16
    for (_, reference, metric), delta in deltas.items():
        matched = reference == a0.RECONSTRUCTION
        assert delta == pytest.approx(expected[metric] if matched else 0.0)


def test_thresholds_are_frozen_before_hold_and_alt(monkeypatch):
    """Fresh replicates are drawn in order, with the CAL cutoff before HOLD and ALT."""
    events, cutoff = [], "CUTOFF"
    draw, pair, calibrate = l19.sample_rows, l19.sample_pair, l12.calibrate_scores
    pretrain = l19.fit_rows(WORLD, BASE.recipe, SIZES)[d0.PRETRAIN]
    state = l19.view_state(l19.narrow([l12.linear_family(pretrain)], PCA))

    def log_rows(world, role, n, *, replicate):
        events.append((role, replicate))
        return draw(world, role, n, replicate=replicate)

    def log_pair(world, target, *, replicate):
        events.append((d0.ALT, replicate))
        return pair(world, target, replicate=replicate)

    def log_cutoff(*args, **options):
        events.append(cutoff)
        return calibrate(*args, **options)

    monkeypatch.setattr(l19, "sample_rows", log_rows)
    monkeypatch.setattr(l19, "sample_pair", log_pair)
    monkeypatch.setattr(l12, "calibrate_scores", log_cutoff)
    l19.screen_states({(PCA, 0): state}, WORLD, SCREEN)
    assert events == [
        (d0.NORM, 7), *((d0.CAL, 85000 + base) for base in range(SCREEN.n_cal)), cutoff,
        *((d0.HOLD, 85000 + base) for base in range(SCREEN.n_hold)),
        *((d0.ALT, 85000 + base) for base in range(SCREEN.n_alt))]


@pytest.mark.parametrize("failing, change, failed, status", (
    (2, {"mse": np.nan}, l19.EQUAL_EPOCHS, j1.INCOMPLETE_NONFINITE),
    (1, {"target_variance": 0.0}, l19.EQUAL_UPDATES, l14.DEGENERATE_TARGET)))
def test_unusable_checkpoint_is_reported_and_never_paired(
        anchor, monkeypatch, capsys, failing, change, failed, status):
    """A failed JEPA state keeps its status and withholds the pairs of its own budget only."""
    score_checkpoint = j1.score_checkpoint

    def scripted(*inputs, epoch, **options):
        score = score_checkpoint(*inputs, epoch=epoch, **options)
        return replace(score, **change) if epoch == failing else score

    monkeypatch.setattr(j1, "VARIANCE_FLOOR", 0.0)
    monkeypatch.setattr(j1, "score_checkpoint", scripted)
    table = run(anchor, 128)
    printed = capsys.readouterr().out.splitlines()
    gate = json.loads(next(line for line in printed if line.startswith("gate="))[5:])
    assert set(gate) == {"n_pretrain", "fit_seconds", "checkpoints"}
    assert gate["checkpoints"][f"JEPA@{failing}"][1] == status
    arms, contrasts = of(table, r0.ARM), of(table, r0.CONTRAST)
    assert set(arms.loc[arms["arm"] != a0.JEPA, "status"]) == {j1.COMPLETE}
    for budget in l19.BUDGETS:
        usable = budget != failed
        jepa = arms[(arms["arm"] == a0.JEPA) & (arms["budget"] == budget)]
        pairs = contrasts[contrasts["budget"] == budget]
        assert set(jepa["status"]) == {j1.COMPLETE if usable else status}
        assert set(pairs["status"]) == {j1.COMPLETE if usable else r0.PAIR_UNUSABLE}
        assert set(pairs["delta"].notna()) == {usable}


def test_source_mismatch_stops_before_any_fit(anchor, monkeypatch):
    """Every size checks the exact L05 table before it fits or loads a state."""
    monkeypatch.setattr(a0, "fit_arm", lambda *args, **options: pytest.fail("fitted"))
    study = replace(anchor.study, source_sha256="x")
    changed = SimpleNamespace(**{**vars(anchor), "study": study})
    for size in SIZES:
        with pytest.raises(ValueError, match="source CSV sha256"):
            run(changed, size)


def arguments(output, size, *extra):
    """Command line of one production size."""
    return ["--n-pretrain", str(size), "--source-csv", "l05.csv", "--device", "cuda:0",
            "--output", str(output), *extra]


def test_cli_publishes_one_new_table(runs, tmp_path, monkeypatch, capsys):
    """The CLI prints the output digest, never overwrites and ties the directory to 8192."""
    calls, output = [], tmp_path / "l19.csv"

    def recorded(study, size, source_csv, directory, *, device):
        calls.append((study, size, directory, device))
        return runs[0][128], {}

    monkeypatch.setattr(l19, "run", recorded)
    assert l19.main(arguments(output, 32768)) == 0
    assert calls == [(l12.PRIMARY, 32768, None, "cuda:0")]
    assert f"csv_sha256={e0._sha256(output.read_bytes())}" in capsys.readouterr().out
    with pytest.raises(FileExistsError):
        l19.main(arguments(output, 32768))
    new = tmp_path / "new.csv"
    for size, *extra in ((8192,), (16384,), (32768, "--checkpoint-dir", "states")):
        with pytest.raises(SystemExit):
            l19.main(arguments(new, size, *extra))
    assert len(calls) == 1 and not new.exists()
