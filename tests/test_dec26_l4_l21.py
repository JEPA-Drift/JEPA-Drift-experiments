"""Focused L21-R checks on bounded CPU fixtures; run `python -m pytest` from the root."""
import math
import shutil
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l13 as l13
from experiments import dec26_l4_l17 as l17
from experiments import dec26_l4_l19 as l19
from experiments import dec26_l4_l20 as l20
from experiments import dec26_l4_l21 as l21
from experiments import dec26_l4_risk as risk
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor as m0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_linear import PCA

SCREEN, BASE = r0.SMOKE, r0.SMOKE.profile
RECIPE, ROWS = BASE.recipe, a1._fit_rows(l12.CELL, BASE)
STUDY = l12.Study(SCREEN, 0, "cpu", 0, "")
PLAN = risk.Plan(l03.SMOKE_ONLY, BASE.world_id,
                 {d0.NORM: 64, d0.CAL: 19, d0.HOLD: 4, d0.ALT: 3}, l21.FINAL.first)
SIGREG, ORIGINAL, REBUILT = l21.VIEWS
SEAL, READ = "SEAL", "READ"


def initial_model():
    """The fixture model before any update."""
    return j1.MaskedJEPA(a0.initial_generator(e0.SEED, BASE.world_id, 0), **e0.ARCHITECTURE)


def fit(weight=l21.WEIGHT, initial=None):
    """The bounded regularized fit and its objective."""
    initial = initial or a0.state_sha256(initial_model().online.state_dict())
    return l21.fit_regularized(STUDY, RECIPE, ROWS, initial, "cpu", weight=weight)


def digest(result):
    """State digest of the retained checkpoint."""
    return a0.state_sha256(result.fit.checkpoint.state)


def of(table, record):
    """Rows of one record type."""
    return table[table["record"] == record]


def spy(patch, owner, name, events, describe):
    """Log describe(args, options) of every call of one function."""
    real = getattr(owner, name)

    def logged(*args, **options):
        events.append(describe(args, options))
        return real(*args, **options)

    patch.setattr(owner, name, logged)


@pytest.fixture(scope="module")
def fitted():
    """The bounded regularized fit at the production weight."""
    return fit()


@pytest.fixture(scope="module")
def anchor(tmp_path_factory):
    """Four bounded L13-like states with their manifest and matching L05-like table."""
    root, results, fits, readouts = tmp_path_factory.mktemp("l21"), {}, {}, {}
    sets = {role: {"n": len(x), "sha256": a0.array_sha256(x)} for role, x in ROWS.items()}
    identity = {"profile": BASE.name, "cell": l12.CELL, "seed": e0.SEED,
                "world_id": BASE.world_id, "init_id": 0, "device": "cpu",
                "recipe_sha256": l19.recipe_sha256(BASE)}
    for arm in l12.ENCODERS:
        results[arm] = a0.fit_arm(
            arm, ROWS[d0.PRETRAIN], ROWS[d0.PRE_DEV], pretrain_role=d0.PRETRAIN,
            pre_dev_role=d0.PRE_DEV, seed=e0.SEED, world_id=BASE.world_id, recipe=RECIPE,
            architecture=e0.ARCHITECTURE, final=True)
        found, digests = results[arm].fit, results[arm].digests
        tokens = a3.column_latents(
            a0.restore_arm(arm, found.checkpoint), found.checkpoint.normalizer,
            ROWS[d0.PRETRAIN], "cpu")
        readouts[arm] = l13.pair_sha256(*a3.fit_token_pca(tokens))
        fits[arm] = {
            "readout": l12.TOKEN, "checkpoint_epoch": found.checkpoint.epoch,
            "updates": found.updates, "budget_updates": found.budget,
            "state_sha256": digests["checkpoint"], "readout_sha256": readouts[arm],
            "fitted_pretrain_sha256": digests["fitted_pretrain"],
            "initial_encoder_sha256": digests["initial_encoder"]}
        if found.scores:
            fits[arm]["last_mse"] = found.scores[-1].mse
    for arm in PROTOCOL.arms:
        if not arm.readouts:
            fields = e0._linear(arm.name, ROWS[d0.PRETRAIN])[0]
            fits[arm.name] = {"readout": l12.DIRECT, **fields}
    shared = {**identity, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
              "record": l03.FIT, "role": d0.PRETRAIN, "status": j1.COMPLETE,
              "pretrain_sha256": sets[d0.PRETRAIN]["sha256"],
              "pre_dev_sha256": sets[d0.PRE_DEV]["sha256"]}
    table = pd.DataFrame([{**shared, "arm": arm.name, **fits[arm.name]} for arm in PROTOCOL.arms],
                         columns=list(l03.COLUMNS))
    e0._save_checkpoints(root / "states", results, {
        **identity, **e0.recipe_payload(BASE), "checkpoint_rule": PROTOCOL.checkpoint_rule,
        "sets": sets, "token_pca_sha256": readouts})
    data = table.to_csv(index=False).encode()
    (root / "l05.csv").write_bytes(data)
    study = l12.Study(SCREEN, 0, "cpu", len(table), e0._sha256(data))
    return SimpleNamespace(study=study, csv=root / "l05.csv", directory=root / "states",
                           results=results)


@pytest.fixture(scope="module")
def outcome(anchor):
    """Table of one complete bounded run and its ordered fit, draw, seal and read events."""
    events = []

    def replicate(args, options):
        return args[1], options["replicate"]

    with pytest.MonkeyPatch.context() as patch:
        # A few updates may leave a variance under the floor; lift it in this fixture only.
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        patch.setattr(a0, "fit_arm", lambda *args, **options: pytest.fail("refitted an anchor"))
        spy(patch, j1, "fit_jepa", events, lambda args, options: options["recipe"].epochs)
        spy(patch, l21, "sample_rows", events, replicate)
        spy(patch, risk, "sample_rows", events, replicate)
        spy(patch, risk, "sample_pair", events, lambda args, kw: (d0.ALT, kw["replicate"]))
        spy(patch, risk, "calibrate", events, lambda args, kw: SEAL)
        spy(patch, l21, "first_alarms", events, lambda args, kw: READ)
        table = l21.run(anchor.study, PLAN, RECIPE.epochs, anchor.csv, anchor.directory,
                        device="cpu")[0]
    return SimpleNamespace(table=table, events=events)


def linear_state(key):
    """A usable stub state of one view, read through the fixture PCA."""
    family = l19.narrow([l12.linear_family(ROWS[d0.PRETRAIN])], PCA)
    (view,) = family.views.values()
    return l19.State({"arm": key[1], "checkpoint_status": j1.COMPLETE},
                     family._replace(views={key: view}))


def quadrature(x, directions):
    """Direct SIGReg value and gradient, one direction and one knot at a time."""
    value, gradient, step = 0.0, np.zeros_like(x), 3.0 / 16
    for direction in directions.T:
        projected = x @ direction
        for knot in range(17):
            t = knot * step
            normal = math.exp(-t * t / 2)
            weight = step * (1 if knot in (0, 16) else 2) * normal
            real = np.cos(t * projected).mean() - normal
            imaginary = np.sin(t * projected).mean()
            value += len(x) * weight * (real ** 2 + imaginary ** 2)
            slope = imaginary * np.cos(t * projected) - real * np.sin(t * projected)
            gradient += np.outer(2 * weight * t * slope, direction)
    return value / directions.shape[1], gradient / directions.shape[1]


def test_production_contract_is_fixed():
    """The source, fit budget, weight, target, cohorts and disjoint smoke are the declared ones."""
    profile = l21.STUDY.screen.profile
    recipe = profile.recipe
    assert l21.STUDY is l12.PRIMARY and l21.STUDY.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    assert (profile.world_id, l21.STUDY.init_id, l21.STUDY.device) == (101, 0, "cuda:0")
    assert (recipe.n_pretrain, recipe.n_pre_dev, recipe.updates, l21.EPOCHS) == (
        8192, 2048, 1280, 40)
    assert (l21.WEIGHT, l21.PROJECTIONS, l21.KNOTS, l21.LAST_KNOT) == (0.02, 256, 17, 3.0)
    assert e0.ARCHITECTURE["use_reg"] is True and l21.ALPHA == 0.05
    assert l21.COHORTS == ((d0.HOLD, None, None), (d0.ALT, d0.MEAN, d0.KL_LEVELS[1]))
    assert [(left[1], right[1]) for left, right in l21.PAIRS] == [
        ("SIGREG_JEPA", a0.JEPA), ("SIGREG_JEPA", a0.RECONSTRUCTION)]
    final, smoke = l21.FINAL, l21.SMOKE
    assert (final.scope, final.world_id) == (l03.PILOT_MECHANISTIC, 101)
    assert final.n == {d0.NORM: 4096, d0.CAL: 2048, d0.HOLD: 4096, d0.ALT: 256}
    assert final.first == {d0.NORM: 10, d0.CAL: 280000, d0.HOLD: 285000, d0.ALT: 290000}
    assert (smoke.scope, smoke.world_id) == (l03.SMOKE_ONLY, 990001)
    assert min(smoke.first.values()) >= max(final.first.values()) + max(final.n.values())
    assert len(set(l21.COLUMNS)) == len(l21.COLUMNS)


def test_statistic_and_gradient_match_direct_quadrature():
    """Value and gradient repeat an independent double loop in double precision."""
    x = np.random.default_rng(3).standard_normal((12, 3)) * [0.5, 1.0, 2.0] + 0.3
    generator = torch.Generator().manual_seed(5)
    directions = l21.unit_projections(3, generator)[:, :6].double()
    rows = torch.from_numpy(x).requires_grad_()
    value = l21.sigreg(rows, directions)
    value.backward()
    expected, gradient = quadrature(x, directions.numpy())
    assert value.item() == pytest.approx(expected, rel=1e-12)
    np.testing.assert_allclose(rows.grad.numpy(), gradient, rtol=1e-10, atol=1e-12)


def test_statistic_handles_collapse_nonfinite_rows_and_bad_shapes():
    """Collapse is finite and large, nonfinite rows stay nonfinite, and shapes must agree."""
    directions = l21.unit_projections(8, torch.Generator().manual_seed(5))
    normal = torch.randn(256, 8, generator=torch.Generator().manual_seed(6))
    collapsed = l21.sigreg(torch.zeros(256, 8), directions)
    assert collapsed.isfinite() and collapsed > 10 * l21.sigreg(normal, directions)
    for bad in (math.nan, math.inf):
        rows = normal.clone()
        rows[3, 2] = bad
        assert not l21.sigreg(rows, directions).isfinite()
    for rows in (normal[0], normal[:0], normal[:, :7]):
        with pytest.raises(ValueError):
            l21.sigreg(rows, directions)


def test_projection_streams_are_local_seeded_and_separate():
    """Equal identities repeat their directions, others differ, and global state is untouched."""
    before = torch.get_rng_state()
    first, again, *others = (
        l21.unit_projections(8, l21.projection_generator(*identity)) for identity in (
            (l21.FIT_STREAM, 101, 0), (l21.FIT_STREAM, 101, 0), (l21.FIT_STREAM, 101, 1),
            (l21.FIT_STREAM, 102, 0), (l21.DIAGNOSTIC_STREAM, 101, 0)))
    assert torch.equal(torch.get_rng_state(), before)
    assert first.shape == (8, 256) and torch.equal(first, again)
    assert torch.allclose(first.norm(dim=0), torch.ones(256))
    assert not any(torch.equal(first, other) for other in others)
    generator = l21.projection_generator(l21.FIT_STREAM, 101, 0)
    draws = [l21.unit_projections(8, generator) for _ in range(2)]
    assert torch.equal(draws[0], first) and not torch.equal(*draws)


def test_terms_come_from_the_scheduled_batch_and_mask(fitted):
    """The first terms repeat the scheduled rows and mask, and each objective is the fixed mix."""
    rows, mask = next(j1.training_batches(RECIPE, e0.SEED, BASE.world_id))
    normalizer = fitted[0].fit.checkpoint.normalizer
    inputs = j1._inputs(normalizer, ROWS[d0.PRETRAIN], "cpu")
    batch, model = [part[torch.from_numpy(rows)] for part in inputs], initial_model()
    prediction, target = model(*batch, mask)
    pooled = model.online(*batch, mask.context).mean(dim=1)
    directions = l21.unit_projections(
        8, l21.projection_generator(l21.FIT_STREAM, BASE.world_id, 0))
    expected = [(prediction - target).square().mean(), l21.sigreg(pooled, directions)]
    terms = torch.stack(fitted[1].terms)
    assert terms.shape == (RECIPE.updates, 3)
    assert torch.allclose(terms[0, :2], torch.stack(expected), rtol=1e-5)
    assert torch.allclose(terms[:, 2], 0.98 * terms[:, 0] + 0.02 * terms[:, 1])


def test_zero_weight_reproduces_the_native_fit(anchor, fitted):
    """Weight 0 gives the exact native states and scores, and the fixed weight does not."""
    native = anchor.results[a0.JEPA]
    result, objective = fit(weight=0.0)
    assert digest(result) == native.digests["checkpoint"]
    assert result.fit.scores == native.fit.scores
    assert all(torch.equal(term[0], term[2]) for term in objective.terms)
    assert digest(fitted[0]) != digest(result)


def test_foreign_start_stops_before_the_first_update(monkeypatch):
    """An online encoder that is not the expected initial one raises inside the first batch."""
    monkeypatch.setattr(j1.MaskedJEPA, "ema_step", lambda *args: pytest.fail("updated"))
    with pytest.raises(ValueError, match="starting online state"):
        fit(initial="another state")


def test_last_epoch_is_kept_whatever_its_scores(fitted, monkeypatch):
    """Scores that favor the first epoch do not move the state off the whole budget."""
    score_checkpoint = j1.score_checkpoint

    def worsening(*args, epoch, **options):
        return replace(score_checkpoint(*args, epoch=epoch, **options), mse=float(epoch))

    monkeypatch.setattr(j1, "score_checkpoint", worsening)
    result = fit()[0]
    found = result.fit.checkpoint.epoch, result.fit.checkpoint.update, result.fit.updates
    assert found == (RECIPE.epochs, RECIPE.updates, RECIPE.updates) == (2, 8, 8)
    assert [score.mse for score in result.fit.scores] == [1.0, 2.0]
    assert digest(result) == digest(fitted[0])


@pytest.mark.parametrize("changed, message", (
    ("source", "source CSV sha256"), ("state", "manifest digest"), ("device", "device is")))
def test_wrong_provenance_stops_before_the_fit(anchor, tmp_path, monkeypatch, changed, message):
    """A changed source table, retained state or device is rejected before any training."""
    monkeypatch.setattr(j1, "fit_jepa", lambda *args, **options: pytest.fail("fitted"))
    study, source, directory = anchor.study, tmp_path / "l05.csv", tmp_path / "states"
    shutil.copy(anchor.csv, source)
    shutil.copytree(anchor.directory, directory)
    if changed == "device":
        study = replace(study, device="cuda:0")
    else:
        path = source if changed == "source" else directory / f"{a0.JEPA}.pt"
        path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match=message):
        l21.run(study, PLAN, RECIPE.epochs, source, directory, device="cpu")


def test_one_fit_then_seals_then_final_paths(outcome):
    """One fixed-budget fit precedes NORM and CAL, and three cutoffs precede HOLD and ALT."""
    first, n = PLAN.first, PLAN.n
    drawn = {role: [(role, first[role] + base) for base in range(n[role])]
             for role in (d0.CAL, d0.HOLD, d0.ALT)}
    assert outcome.events == [
        RECIPE.epochs, (d0.NORM, 10), *drawn[d0.CAL], *[SEAL] * 3,
        *drawn[d0.HOLD], *[READ] * 6, *drawn[d0.ALT], *[READ] * 6]


def test_fit_rows_identify_the_new_state_and_both_anchors(anchor, fitted, outcome):
    """The new fit ends at the last update, and the anchors keep their verified digests."""
    table, arms = outcome.table, [key[1] for key in l21.VIEWS]
    fits = of(table, l03.FIT).set_index("arm")
    assert tuple(table) == l21.COLUMNS and list(fits.index) == arms
    assert set(fits["status"]) == {j1.COMPLETE} and set(table["scope"]) == {l03.SMOKE_ONLY}
    assert set(fits["checkpoint_epoch"]) == {2} and set(fits["updates"]) == {8}
    assert fits["initial_encoder_sha256"].nunique() == 1
    assert fits["readout_sha256"].nunique() == 3
    assert fits.loc[arms[0], "state_sha256"] == digest(fitted[0])
    for arm in arms[1:]:
        assert fits.loc[arm, "state_sha256"] == anchor.results[arm].digests["checkpoint"]
        assert fits.loc[arm, "mse"] == pytest.approx(fits.loc[arm, "source_mse"], rel=1e-5)
    assert fits["loss_units"].tolist() == [
        "EMA_TEACHER_LATENT", "EMA_TEACHER_LATENT", "STANDARDIZED_RAW_VALUE"]
    context = fits[list(l21.CONTEXT)].astype(float)
    assert np.isfinite(context.loc[arms[:2]].to_numpy()).all()
    assert context.loc[arms[2]].isna().all()
    training = of(table, l21.TRAINING)
    assert training["n_objective_updates"].tolist() == [4, 4]
    assert np.isfinite(training[[*l21.TERMS, "mse", "embedding_rank"]].astype(float)).all().all()
    assert (table["fit_projection_seed"] != table["diagnostic_projection_seed"]).all()


def test_table_cutoffs_and_contrasts_follow_the_arms(outcome):
    """Each composite is its larger component, and deltas are signed differences of arms."""
    table = outcome.table
    assert table["record"].value_counts().to_dict() == {
        l03.FIT: 3, l21.TRAINING: 2, l17.CUT: 6, r0.ARM: 12, r0.CONTRAST: 16}
    cuts, arms, pairs = (of(table, name) for name in (l17.CUT, r0.ARM, r0.CONTRAST))
    assert set(arms["status"]) == set(pairs["status"]) == {j1.COMPLETE}
    assert set(arms["bank"]) == {m0.MEAN_BANK} and set(arms["alpha"]) == {0.05}
    largest = cuts.groupby("arm")["stratum_boundary"].max()
    assert (arms["boundary"] == arms["arm"].map(largest)).all()
    assert arms.groupby("role")["base_sha256"].nunique().to_dict() == {d0.ALT: 1, d0.HOLD: 1}
    columns = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
               r0.PREALARM: "prealarm_rate"}
    measured = {(row["arm"], row["role"], row["condition"]): row
                for row in arms.to_dict("records")}
    for row in pairs.to_dict("records"):
        left, right = (measured[arm, row["role"], row["condition"]]
                       for arm in (row["arm"], row["reference_arm"]))
        name = columns[row["metric"]]
        assert row["delta"] == pytest.approx(left[name] - right[name])
        assert (row["hold_risk"], row["reference_hold_risk"]) == (
            left["hold_risk"], right["hold_risk"])


@pytest.mark.parametrize("change, status, failure", (
    ({"mse": np.nan}, j1.INCOMPLETE_NONFINITE, l21.SCORE_NONFINITE),
    ({"target_variance": 0.0}, l20.COLLAPSED_TARGET, None),
    (None, j1.INCOMPLETE_NONFINITE, l21.SIGREG_NONFINITE)))
def test_unusable_fit_keeps_its_status_and_is_never_screened(
        monkeypatch, change, status, failure):
    """A nonfinite or collapsed fit withholds its own performance and both of its pairs."""
    score_checkpoint = j1.score_checkpoint

    def scripted(*args, epoch, **options):
        score = score_checkpoint(*args, epoch=epoch, **options)
        return replace(score, **change) if change and epoch == RECIPE.epochs else score

    monkeypatch.setattr(j1, "VARIANCE_FLOOR", 0.0)
    monkeypatch.setattr(j1, "score_checkpoint", scripted)
    if change is None:
        monkeypatch.setattr(l21, "sigreg", lambda rows, directions: math.nan * rows.sum())
    result, objective = fit()
    state = l21.freeze_regularized(STUDY, result, objective, ROWS, "cpu")
    found = [state.fields[name] for name in ("arm", "checkpoint_status", "fit_failure")]
    assert state.family is None and found == ["SIGREG_JEPA", status, failure]
    states = {SIGREG: state, ORIGINAL: linear_state(ORIGINAL), REBUILT: linear_state(REBUILT)}
    sealed, rows = l21.screen(states, PLAN)[1:]
    assert set(sealed.references) == {ORIGINAL, REBUILT}
    table = pd.DataFrame(rows, columns=list(l21.COLUMNS))
    arms, pairs = of(table, r0.ARM), of(table, r0.CONTRAST)
    own = arms["arm"] == "SIGREG_JEPA"
    assert set(arms[own]["status"]) == {status}
    assert set(arms[~own]["status"]) == {j1.COMPLETE}
    withheld = ["boundary", "hold_risk", "useful_recall", "mean_loss"]
    assert arms.loc[own, withheld].isna().all().all()
    assert set(pairs["status"]) == {r0.PAIR_UNUSABLE} and pairs["delta"].isna().all()
    assert pairs["hold_risk"].isna().all() and pairs["reference_hold_risk"].notna().all()


def test_known_first_hits_give_known_paired_outcomes():
    """Partitions and signed deltas follow from four bases, and one failed path withholds."""
    own = {d0.HOLD: [-1, -1, 200, -1], d0.ALT: [100, 130, -1, 251]}
    other = {d0.HOLD: [100, -1, 200, 130], d0.ALT: [100, 126, 150, -1]}
    threshold = m0.Threshold(1.0, 0.05, 0.05, (), {}, 19, d0.TICKS)
    places = [(cohort, name) for cohort in l21.COHORTS for name in m0.STRATA]
    monitors = {key: r0.Monitor(j1.COMPLETE, threshold, {
        place: np.array((own if key == SIGREG else other)[place[0][0]]) for place in places})
                for key in l21.VIEWS}
    views, sets = {key: {"arm": key[1]} for key in l21.VIEWS}, {place: {} for place in places}
    expected = {r0.ALARM: -0.5, r0.LOSS: 26.0, r0.USEFUL: -0.25, r0.PREALARM: 0.0}
    rows = list(l21.contrast_rows(views, monitors, sets))
    assert len(rows) == 16
    for row in rows:
        assert row["delta"] == pytest.approx(expected[row["metric"]])
        assert (row["status"], row["n_pairs"], row["deff"]) == (j1.COMPLETE, 4, 1.0)
        assert (row["hold_risk"], row["reference_hold_risk"]) == (0.25, 0.75)
    arm = next(row for row in l21.arm_rows(views, monitors, sets, {}) if row["role"] == d0.ALT)
    counts = [arm[f"n_{name}"] for name in ("prealarm", "useful", "late", "no_alarm", "invalid")]
    assert counts == [1, 1, 1, 1, 0] and (arm["mean_loss"], arm["mean_delay"]) == (95.0, 5.0)
    monitors[ORIGINAL].hits[l21.COHORTS[1], d0.PRIVATE_SCALE_X2][3] = m0.INVALID
    failed = [row for row in l21.contrast_rows(views, monitors, sets)
              if row["status"] == r0.PAIR_INVALID]
    assert [(row["reference_arm"], row["n_pairs"]) for row in failed] == [(a0.JEPA, 3)] * 3
    withheld = [row["arm"] for row in l21.arm_rows(views, monitors, sets, {})
                if row["status"] == l21.WITHHELD]
    assert withheld == [a0.JEPA]


@pytest.mark.parametrize("flags, plan, epochs", (
    ([], l21.FINAL, 40), (["--smoke"], l21.SMOKE, 2)))
def test_cli_publishes_one_new_table(outcome, tmp_path, monkeypatch, capsys, flags, plan, epochs):
    """The CLI passes its fixed plan, prints the digest and usage, and never overwrites."""
    calls, output = [], tmp_path / "l21.csv"

    def recorded(study, *args, device):
        calls.append((study, *args, device))
        return outcome.table, {}, 1.5

    monkeypatch.setattr(l21, "run", recorded)
    arguments = ["--source-csv", "l05.csv", "--checkpoint-dir", "states", "--device", "cpu",
                 "--output", str(output), *flags]
    assert l21.main(arguments) == 0
    assert calls == [(l12.PRIMARY, plan, epochs, Path("l05.csv"), Path("states"), "cpu")]
    printed = capsys.readouterr().out
    assert f"csv_sha256={e0._sha256(output.read_bytes())}" in printed
    assert '"fit_seconds": 1.5' in printed and "peak_rss_kib" in printed
    with pytest.raises(FileExistsError):
        l21.main(arguments)
    assert len(calls) == 1
