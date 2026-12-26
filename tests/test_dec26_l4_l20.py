"""Focused L20 checks on bounded CPU fixtures; run `python -m pytest` from the root."""
import shutil
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l13 as l13
from experiments import dec26_l4_l19 as l19
from experiments import dec26_l4_l20 as l20
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_linear import PCA

SCREEN, BASE = r0.SMOKE, r0.SMOKE.profile
WORLD = d0.make_world(e0.SEED, BASE.world_id)
ROWS = {role: d0.sample_rows(WORLD, role, n) for role, n in (
    (d0.PRETRAIN, BASE.recipe.n_pretrain), (d0.PRE_DEV, BASE.recipe.n_pre_dev))}
PARTITION = ["n_prealarm", "n_useful", "n_late", "n_no_alarm", "n_invalid"]


def fit(arm, architecture=e0.ARCHITECTURE):
    """One direct last-epoch A0 fit on the fixture rows."""
    return a0.fit_arm(
        arm, ROWS[d0.PRETRAIN], ROWS[d0.PRE_DEV], pretrain_role=d0.PRETRAIN,
        pre_dev_role=d0.PRE_DEV, seed=e0.SEED, world_id=BASE.world_id, recipe=BASE.recipe,
        architecture=architecture, final=True)


def of(table, record):
    """Rows of one record type."""
    return table[table["record"] == record]


def run(anchor):
    """L20 table of the fixture inputs."""
    return l20.run(anchor.study, anchor.csv, anchor.directory, device="cpu")[0]


@pytest.fixture(scope="module")
def anchor(tmp_path_factory):
    """Four bounded L13-like states with their manifest and matching L05-like table."""
    root, payload = tmp_path_factory.mktemp("l20"), e0.recipe_payload(BASE)
    sets = {role: {"n": len(x), "sha256": a0.array_sha256(x)} for role, x in ROWS.items()}
    identity = {"profile": BASE.name, "cell": l12.CELL, "seed": e0.SEED,
                "world_id": BASE.world_id, "init_id": 0, "device": "cpu",
                "recipe_sha256": l19.recipe_sha256(BASE)}
    results, fits, readouts = {}, {}, {}
    for arm in l12.ENCODERS:
        results[arm] = fit(arm)
        found, digests = results[arm].fit, results[arm].digests
        model = a0.restore_arm(arm, found.checkpoint)
        tokens = a3.column_latents(model, found.checkpoint.normalizer, ROWS[d0.PRETRAIN], "cpu")
        readouts[arm] = l13.pair_sha256(*a3.fit_token_pca(tokens))
        fits[arm] = {
            "readout": l12.TOKEN, "checkpoint_epoch": found.checkpoint.epoch,
            "updates": found.updates, "budget_updates": found.budget,
            "state_sha256": digests["checkpoint"], "readout_sha256": readouts[arm],
            "fitted_pretrain_sha256": digests["fitted_pretrain"],
            "initial_encoder_sha256": digests["initial_encoder"]}
        if found.scores:
            last = found.scores[-1]
            fits[arm].update(last_mse=last.mse, last_target_variance=last.target_variance)
    for arm in PROTOCOL.arms:
        if not arm.readouts:
            linear = e0._linear(arm.name, ROWS[d0.PRETRAIN])[0]
            fits[arm.name] = {"readout": l12.DIRECT, **linear}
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
def outcome(anchor):
    """Full table, the options of every fit and the ordered role draws around them."""
    fits, events = [], []
    original, draw, pair = a0.fit_arm, l20.sample_rows, l20.sample_pair

    def log_fit(arm, *args, **options):
        fits.append((arm, options["architecture"], options["final"], options["init_id"]))
        events.append(l03.FIT)
        return original(arm, *args, **options)

    def log_rows(world, role, n, *, replicate=0):
        events.append(role)
        return draw(world, role, n, replicate=replicate)

    def log_pair(*args, **options):
        events.append(d0.ALT)
        return pair(*args, **options)

    with pytest.MonkeyPatch.context() as patch:
        # A few updates may leave a variance under the floor; lift it in this fixture only.
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        patch.setattr(a0, "fit_arm", log_fit)
        patch.setattr(l20, "sample_rows", log_rows)
        patch.setattr(l20, "sample_pair", log_pair)
        table = run(anchor)
    return SimpleNamespace(table=table, fits=fits, events=events)


def test_production_contract_is_fixed():
    """The world, recipe, budget, cohorts, source digest and single flag are the declared ones."""
    screen, recipe = l20.STUDY.screen, l20.STUDY.screen.profile.recipe
    assert (screen.n_norm, screen.n_cal, screen.n_hold, screen.n_alt) == (4096, 128, 256, 64)
    assert (screen.profile.world_id, l20.STUDY.init_id) == (101, 0)
    assert (recipe.n_pretrain, recipe.n_pre_dev, recipe.epochs) == (8192, 2048, 40)
    assert (recipe.updates, l20.WIDTH) == (1280, 8) and screen.alphas == PROTOCOL.alphas
    assert (l20.NORM_REPLICATE, l20.FIRST_REPLICATE) == (8, 86000)
    assert (l12.TARGET_KIND, l12.KL) == (d0.MEAN, d0.KL_LEVELS[1])
    assert l20.STUDY.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    on, off = (l20.ARCHITECTURES[variant] for variant in (l20.REG_ON, l20.REG_OFF))
    assert on == e0.ARCHITECTURE and on["use_reg"] is True
    assert off == {**on, "use_reg": False}


def test_common_initialization_is_bit_identical(monkeypatch):
    """At the production key only REG differs, and any other change is rejected."""
    common, initial = l20.common_initialization(l20.STUDY)
    generator = a0.initial_generator(e0.SEED, 101, 0)
    model = l20.MaskedJEPA(generator, **l20.ARCHITECTURES[l20.REG_ON])
    shared = {name: tensor for name, tensor in model.state_dict().items()
              if name not in l20.REG_PARAMETERS}
    assert common == {"common_init_sha256": a0.state_sha256(shared), "n_common_init": len(shared)}
    assert len(shared) == len(model.state_dict()) - 2
    assert initial[l20.REG_OFF]["initial_state_sha256"] == common["common_init_sha256"]
    assert initial[l20.REG_ON] != initial[l20.REG_OFF]
    changed = {**l20.ARCHITECTURES[l20.REG_OFF], "latent": 4}
    monkeypatch.setitem(l20.ARCHITECTURES, l20.REG_OFF, changed)
    with pytest.raises(ValueError, match="REG_OFF initial"):
        l20.common_initialization(l20.STUDY)


def test_one_fixed_budget_fit_sees_only_fit_roles(outcome):
    """One REG-off fit runs after PRETRAIN and PRE_DEV and before any monitoring role."""
    off = l20.ARCHITECTURES[l20.REG_OFF]
    assert outcome.fits == [(a0.JEPA, off, True, 0)]
    assert list(dict.fromkeys(outcome.events)) == [
        d0.PRETRAIN, d0.PRE_DEV, l03.FIT, d0.NORM, d0.CAL, d0.HOLD, d0.ALT]
    rows = of(outcome.table, l03.FIT).set_index("variant")
    alone = fit(a0.JEPA, off)
    assert rows.loc[l20.REG_OFF, "state_sha256"] == alone.digests["checkpoint"]
    assert rows.loc[l20.REG_OFF, "initial_encoder_sha256"] == alone.digests["initial_encoder"]
    assert set(rows["checkpoint_epoch"]) == {2} and set(rows["updates"]) == {8}
    assert outcome.table["common_init_sha256"].nunique() == 1
    assert outcome.table["schedule_sha256"].nunique() == 1


def test_anchor_is_reused_and_only_reg_off_has_a_trajectory(anchor, outcome):
    """REG-on is the L13 state at its L05 score, and the trajectory is that of the new fit."""
    rows = of(outcome.table, l03.FIT).set_index("variant")
    retained = e0.load_private_arm(anchor.directory, a0.JEPA)[0]
    on = rows.loc[l20.REG_ON]
    assert on["state_sha256"] == retained["digests"]["checkpoint"]
    assert on["readout_sha256"] == retained["token_pca_sha256"][a0.JEPA]
    assert on["mse"] == pytest.approx(on["source_mse"], rel=1e-5)
    diagnostics = ["mse", "target_variance", "prediction_variance", "embedding_rank",
                   "effective_rank", "token_rank", "token_effective_rank"]
    assert np.isfinite(rows[diagnostics].to_numpy(dtype=float)).all()
    logged = of(outcome.table, l20.TRAJECTORY)
    assert set(logged["variant"]) == {l20.REG_OFF}
    assert list(zip(logged["scored_epoch"], logged["scored_updates"])) == [(1, 4), (2, 8)]
    last = logged["mse"].iloc[-1]
    assert last == pytest.approx(rows.loc[l20.REG_OFF, "mse"], rel=1e-5)


@pytest.mark.parametrize("changed, message", (
    ("source", "source CSV sha256"), ("state", "manifest digest"), ("device", "device is")))
def test_wrong_provenance_stops_before_the_fit(anchor, tmp_path, monkeypatch, changed, message):
    """A changed source table, retained state or device is rejected before any training."""
    monkeypatch.setattr(a0, "fit_arm", lambda *args, **options: pytest.fail("fitted"))
    study, source, directory = anchor.study, tmp_path / "l05.csv", tmp_path / "states"
    shutil.copy(anchor.csv, source)
    shutil.copytree(anchor.directory, directory)
    if changed == "device":
        study = replace(study, device="cuda:0")
    else:
        path = source if changed == "source" else directory / f"{a0.JEPA}.pt"
        path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match=message):
        l20.run(study, source, directory, device="cpu")


@pytest.mark.parametrize("change, status, retained", (
    ({"mse": np.nan}, j1.INCOMPLETE_NONFINITE, False),
    ({"target_variance": 0.0}, l20.COLLAPSED_TARGET, True),
    ({"prediction_variance": 0.0}, l20.COLLAPSED_PREDICTION, True)))
def test_failed_reg_off_state_is_reported_and_never_paired(
        anchor, monkeypatch, change, status, retained):
    """An unusable REG-off state keeps its status, and REG-on keeps its own measurements."""
    score_checkpoint = j1.score_checkpoint

    def scripted(model, *inputs, epoch, **options):
        score = score_checkpoint(model, *inputs, epoch=epoch, **options)
        failed = model.online.reg is None and epoch == BASE.recipe.epochs
        return replace(score, **change) if failed else score

    monkeypatch.setattr(j1, "VARIANCE_FLOOR", 0.0)
    monkeypatch.setattr(j1, "score_checkpoint", scripted)
    table = run(anchor)
    off = of(table, l03.FIT).set_index("variant").loc[l20.REG_OFF]
    assert off["status"] == status and pd.notna(off["state_sha256"]) == retained
    assert off["fit_status"] == (j1.COMPLETE if retained else status)
    logged = of(table, l20.TRAJECTORY)["status"].tolist()
    assert logged == [j1.COMPLETE, status if retained else l20.SCORE_NONFINITE]
    arms, pairs = of(table, r0.ARM), of(table, r0.CONTRAST)
    measured = arms.groupby("variant")["status"].unique().map(list).to_dict()
    assert measured == {l20.REG_ON: [j1.COMPLETE], l20.REG_OFF: [status]}
    assert set(pairs["status"]) == {r0.PAIR_UNUSABLE} and pairs["delta"].isna().all()
    assert pairs["hold_risk"].isna().all()
    assert pairs["reference_hold_risk"].notna().all()


def test_collapse_diagnostics_have_a_positive_control(anchor, monkeypatch):
    """Constant latents are found collapsed, while the same state unchanged is usable."""
    checkpoint = e0.load_private_arm(anchor.directory, a0.JEPA)[1]
    flat = {name: torch.zeros_like(part) if ".projection." in name else part
            for name, part in checkpoint.state.items()}
    found = l20.freeze_state(replace(checkpoint, state=flat), {}, ROWS, BASE, "cpu")
    assert found.family is None and found.fields["checkpoint_status"] == l20.COLLAPSED_TARGET
    assert found.fields["state_sha256"] == a0.state_sha256(flat)
    assert (found.fields["embedding_rank"], found.fields["token_rank"]) == (0, 0)
    monkeypatch.setattr(j1, "VARIANCE_FLOOR", 0.0)
    usable = l20.freeze_state(checkpoint, {}, ROWS, BASE, "cpu")
    assert usable.family is not None and usable.fields["rank"] == l20.WIDTH
    assert usable.fields["checkpoint_status"] == j1.COMPLETE


@pytest.mark.parametrize("value, status", (
    (1.0, l19.RANK_DEFICIENT), (np.nan, l03.READOUT_NONFINITE)))
def test_unusable_readout_withholds_a_viable_state(anchor, monkeypatch, value, status):
    """A TOKEN_PCA rank below 8 or nonfinite tokens keep the state but give no family."""
    def tokens(model, normalizer, rows, device):
        return np.pad(value * rows[:, :3], ((0, 0), (0, l12.TOKEN_DIM - 3)))

    monkeypatch.setattr(j1, "VARIANCE_FLOOR", 0.0)
    monkeypatch.setattr(l20, "column_latents", tokens)
    checkpoint = e0.load_private_arm(anchor.directory, a0.JEPA)[1]
    found = l20.freeze_state(checkpoint, {}, ROWS, BASE, "cpu")
    assert found.family is None and found.fields["checkpoint_status"] == status
    assert found.fields["viable"] and found.fields["state_sha256"]
    assert found.fields["rank"] == (3 if status == l19.RANK_DEFICIENT else None)


def pca_states():
    """Both arms under one fabricated width-8 linear family."""
    family = l19.narrow([l12.linear_family(ROWS[d0.PRETRAIN])], PCA)
    return {variant: l19.State({"checkpoint_status": j1.COMPLETE}, family)
            for variant in l20.VARIANTS}


def test_thresholds_are_frozen_before_hold_and_alt(monkeypatch):
    """Fresh replicates are drawn in order, with one CAL cutoff per arm before HOLD and ALT."""
    events, cutoff = [], "CUTOFF"
    draw, pair, calibrate = l20.sample_rows, l20.sample_pair, l12.calibrate_scores

    def log_rows(world, role, n, *, replicate):
        events.append((role, replicate))
        return draw(world, role, n, replicate=replicate)

    def log_pair(world, target, *, replicate):
        events.append((d0.ALT, replicate))
        return pair(world, target, replicate=replicate)

    def log_cutoff(*args, **options):
        events.append(cutoff)
        return calibrate(*args, **options)

    monkeypatch.setattr(l20, "sample_rows", log_rows)
    monkeypatch.setattr(l20, "sample_pair", log_pair)
    monkeypatch.setattr(l12, "calibrate_scores", log_cutoff)
    l20.screen_states(pca_states(), WORLD, SCREEN)
    assert events == [
        (d0.NORM, 8), *((d0.CAL, 86000 + base) for base in range(SCREEN.n_cal)),
        cutoff, cutoff, *((d0.HOLD, 86000 + base) for base in range(SCREEN.n_hold)),
        *((d0.ALT, 86000 + base) for base in range(SCREEN.n_alt))]


def test_monitor_has_a_positive_control(monkeypatch):
    """A large shift alarms on every path, and equal arms give paired deltas of zero."""
    pair = l20.sample_pair

    def shifted(world, target, *, replicate):
        null, alt = pair(world, target, replicate=replicate)
        alt[d0.ONSET:] += 5.0
        return null, alt

    monkeypatch.setattr(l20, "sample_pair", shifted)
    states = pca_states()
    _, sets, detectors = l20.screen_states(states, WORLD, SCREEN)
    for detector in detectors.values():
        hits = detector.hits[d0.ALT, 0.05]
        assert ((hits > 0) & (hits <= PROTOCOL.useful_last_tick)).all()
    views = {variant: {"variant": variant} for variant in states}
    rows = list(l20.contrast_rows(views, detectors, sets, SCREEN.alphas))
    assert [row["status"] for row in rows] == [j1.COMPLETE] * 4
    assert [row["delta"] for row in rows] == [0.0] * 4


def test_prealarm_hold_and_paired_loss_are_preserved():
    """Known hits at both window edges give the exact partition, loss, risks and deltas."""
    hits = {l20.REG_OFF: np.array([100, 126, 250, 251, -1]),
            l20.REG_ON: np.array([-1, 131, -1, -1, -1])}
    threshold = SimpleNamespace(rank_level=0.05, boundary=1.0)
    detectors = {variant: l12.Detector(
        j1.COMPLETE, thresholds={0.05: threshold},
        hits={(role, 0.05): found for role in (d0.HOLD, d0.ALT)})
                 for variant, found in hits.items()}
    views = {variant: {"variant": variant} for variant in hits}
    sets = {role: {"role": role} for role in (d0.HOLD, d0.ALT)}
    row = next(row for row in l12.view_rows(views, detectors, sets, (0.05,))
               if row["role"] == d0.ALT)
    assert [row[name] for name in PARTITION] == [1, 2, 1, 1, 0]
    assert row["mean_loss"] == pytest.approx(100.2)
    rows = list(l20.contrast_rows(views, detectors, sets, (0.05,)))
    assert {(row["variant"], row["reference_variant"]) for row in rows} == {
        (l20.REG_OFF, l20.REG_ON)}
    assert {(row["hold_risk"], row["reference_hold_risk"]) for row in rows} == {(0.8, 0.2)}
    assert {row["metric"]: row["delta"] for row in rows} == pytest.approx(
        {r0.ALARM: 0.6, r0.LOSS: -1.0, r0.USEFUL: 0.2, r0.PREALARM: 0.2})


def test_table_contrasts_match_both_arms(outcome):
    """Contrasts are differences of the ARM rows, and ALT first hits partition the paths."""
    columns = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
               r0.PREALARM: "prealarm_rate"}
    table = outcome.table
    arms, pairs = of(table, r0.ARM), of(table, r0.CONTRAST)
    assert tuple(table) == l20.COLUMNS and len(table) == 14
    assert (len(arms), len(pairs)) == (6, 4) and set(arms["status"]) == {j1.COMPLETE}
    alt = arms[arms["role"] == d0.ALT]
    assert (alt[PARTITION].sum(axis=1) == SCREEN.n_alt).all()
    measured = {(row["variant"], row["role"]): row for row in arms.to_dict("records")}
    for row in pairs.to_dict("records"):
        off, on = (measured[variant, row["role"]] for variant in l20.PAIR)
        name = columns[row["metric"]]
        assert row["delta"] == pytest.approx(off[name] - on[name])
        assert (row["hold_risk"], row["reference_hold_risk"]) == (
            off["hold_risk"], on["hold_risk"])


def test_cli_publishes_one_new_table(outcome, tmp_path, monkeypatch, capsys):
    """The CLI passes its four inputs, prints the output digest and never overwrites."""
    calls, output = [], tmp_path / "l20.csv"

    def recorded(study, source_csv, directory, *, device):
        calls.append((study, source_csv.name, directory.name, device))
        return outcome.table, {}

    monkeypatch.setattr(l20, "run", recorded)
    arguments = ["--source-csv", "l05.csv", "--checkpoint-dir", "states", "--device", "cuda:0",
                 "--output", str(output)]
    assert l20.main(arguments) == 0
    assert calls == [(l12.PRIMARY, "l05.csv", "states", "cuda:0")]
    assert f"csv_sha256={e0._sha256(output.read_bytes())}" in capsys.readouterr().out
    with pytest.raises(FileExistsError):
        l20.main(arguments)
    assert len(calls) == 1
