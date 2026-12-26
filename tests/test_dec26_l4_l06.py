"""Focused L06 pilot checks; run `python -m pytest` from the repository root."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l06 as l06
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_run as k0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_data as d0
from experiments import masked_night_heads as h1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL

CELL, SCREEN = d0.NONLINEAR_SHARED, r0.SMOKE
COMMAND = ["--smoke", "--cell", CELL, "--device", "cpu", "--output"]


@pytest.fixture(scope="module", autouse=True)
def short_heads():
    with pytest.MonkeyPatch.context() as patch:
        short = replace(h1.CANDIDATES[h1.NONLINEAR][0], iterations=20)
        patch.setitem(h1.CANDIDATES, h1.NONLINEAR, (short,))
        patch.setitem(h1.CANDIDATES, h1.LOGISTIC, h1.CANDIDATES[h1.LOGISTIC][:1])
        yield


@pytest.fixture(scope="module")
def synthetic():
    world = d0.make_world(e0.SEED, PROTOCOL.smoke_world_id, nonlinear=True)
    concept = y0.make_concept(world, l06.KL_TARGET)
    return concept, l06.draw(concept, SCREEN)


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    output = tmp_path_factory.mktemp("l06") / "l06.csv"
    assert l06.main([*COMMAND, str(output)]) == 0
    return pd.read_csv(output, float_precision="round_trip")


def test_pilot_is_the_frozen_l01_screen_at_one_target_and_budget():
    study = l06.pilot_study()
    screen, recipe = study.screen, study.screen.profile.recipe
    assert (study.budgets, l06.KL_TARGET, screen.alphas) == ((8192,), 0.02, PROTOCOL.alphas)
    assert (screen.profile.world_id, recipe.epochs, recipe.updates) == (101, 40, 1280)
    assert (screen.n_norm, screen.n_cal, screen.n_hold, screen.n_alt) == (4096, 128, 256, 64)


def test_roles_and_replicates_are_separate_from_each_other_and_from_l03(synthetic):
    concept, cohorts = synthetic
    train, dev = h1.sample_head_rows(concept)
    norm = y0.sample_labeled(concept, d0.NORM, SCREEN.n_norm, replicate=2)
    for key, rows in ((y2.TRAIN_KEY, train), (y2.DEV_KEY, dev), (y2.NORM_KEY, norm)):
        assert all(map(np.array_equal, cohorts[key], rows))
    null, alt = y0.sample_pair(concept, replicate=10_001)
    paths = [(l06.NULL_KEY, 1, null), (l06.ALT_KEY, 1, alt)]
    for key, base in ((y2.CAL_KEY, 18), (y2.HOLD_KEY, 3)):
        path = y0.sample_labeled(concept, key[0], d0.TICKS, replicate=10_000 + base)
        paths.append((key, base, path))
    for key, base, path in paths:
        assert all(np.array_equal(part[base], one) for part, one in zip(cohorts[key], path))
    fresh = np.concatenate([x[..., 0].ravel() for key, (x, _) in cohorts.items()
                            if key != l06.NULL_KEY])
    assert len(np.unique(fresh)) == len(fresh)
    l03_norm, l03_paths = r0._draw(concept.world, SCREEN)
    used = [l03_norm[:, 0], *(x[..., 0].ravel() for x in l03_paths.values())]
    assert not np.intersect1d(fresh, np.concatenate(used)).size


def test_twins_share_x_bits_and_the_causal_prefix(synthetic):
    concept, cohorts = synthetic
    keys = l06.NULL_KEY, l06.ALT_KEY
    (x_null, y_null), (x, y) = (cohorts[key] for key in keys)
    assert x_null.tobytes() == x.tobytes() and not np.shares_memory(x_null, x)
    assert np.array_equal(y_null[:, :d0.ONSET], y[:, :d0.ONSET])
    labels = {key: cohorts[key][1] for key in (y2.NORM_KEY, *keys)}
    half = {key: k0.NullProbabilities("HALF", np.full(part.shape, 0.5))
            for key, part in labels.items()}
    p = y0.oracle_probabilities(concept, x.reshape(-1, d0.OBS_DIM))
    p0, p1 = (part.reshape(y.shape) for part in p)
    oracle = {key: k0.oracle_scores(labels[key], p0, p1)[0] for key in keys}
    for scores in (y2._scores(k0.SCALAR, None, labels, half, keys), oracle):
        null, alt = (scores[key] for key in keys)
        assert np.array_equal(null[:, :d0.ONSET], alt[:, :d0.ONSET])
        assert (null[:, d0.ONSET:] != alt[:, d0.ONSET:]).any()


def test_audit_rejects_unequal_x_bits_and_early_labels(synthetic):
    _, cohorts = synthetic
    passed = y2.PairGate(2, (), ())
    assert l06.audit_twins(cohorts, passed)["gate"] == y2.GATE_VALID
    keys = l06.NULL_KEY, l06.ALT_KEY
    moved = {key: tuple(part.copy() for part in cohorts[key]) for key in keys}
    (x_null, _), (x, y) = moved.values()
    x_null[0, 5, 3], x[0, 5, 3] = 0.0, -0.0
    y[1, 3] ^= 1
    assert np.array_equal(x_null, x)
    assert l06.audit_twins(moved, passed) == {
        "gate": y2.WITHHELD, "gate_x_failed": 1, "gate_score_failed": 0,
        "gate_prefix_failed": 1, "gate_failed_replicates": "10000 10001"}


@pytest.mark.parametrize("status, value, expected", [
    ("NO_VIABLE_CHECKPOINT", 0.0, "NO_VIABLE_CHECKPOINT"),
    (y2.COMPLETE, np.nan, y2.FIT_NONFINITE), (y2.COMPLETE, 1.0, r0.NORM_CONSTANT)])
def test_unusable_arms_keep_their_status_without_features(synthetic, status, value, expected):
    found = l06.represent(status, {"state_sha256": "state"},
                          lambda x: np.full((len(x), 8), value), synthetic[1])
    assert (found.status, found.state_sha256, found.values) == (expected, "state", {})


def test_invalid_requests_stop_before_any_fit(tmp_path, monkeypatch):
    monkeypatch.setattr(l03, "freeze_arms", lambda *args, **options: pytest.fail("fitted"))
    for cell, device in (("OTHER", "cpu"), (CELL, "meta")):
        with pytest.raises(ValueError):
            l06.run_cell(cell, device=device, smoke=True)
    taken = tmp_path / "taken.csv"
    taken.touch()
    with pytest.raises(FileExistsError):
        l06.main([*COMMAND, str(taken)])
    with pytest.raises(SystemExit):
        l06.main([*COMMAND, str(tmp_path / "new.csv"), "--world-id", "102"])


def test_fit_rows_reproduce_l03_and_identity_is_auditable(published):
    _, records = l03.freeze_arms(CELL, SCREEN.profile, PROTOCOL.pilot.init_id, device="cpu")
    fits = published[published["record"] == l03.FIT].set_index("arm")
    assert list(published) == list(l06.COLUMNS) and len(fits) == len(records) == 7
    assert len(set(l06.COLUMNS)) == len(l06.COLUMNS)
    for row in records:
        found = fits.loc[row["arm"]]
        for name in ("status", "readout", "updates", "budget_updates", "state_sha256"):
            assert found[name] == row[name]
        assert found["readout_sha256"] == row.get("readout_sha256") or (
            row["readout"] == l03.DIRECT and pd.isna(found["readout_sha256"]))
    for name, value in (("gate", y2.GATE_VALID), ("norm_replicate", 2), ("label_delay_ticks", 0),
                        ("base_replicate_offset", 10_000), ("scope", l03.SMOKE_ONLY)):
        assert set(published[name]) == {value}


def test_shared_and_joint_heads_use_one_label_budget(published):
    heads = published[published["record"] == y2.HEAD]
    fitted = heads[heads["head"] != h1.TREE]
    assert (len(heads), set(heads["budget"])) == (24, {8192})
    assert set(fitted["status"]) == {y2.COMPLETE} and fitted["dev_log_loss"].notna().all()
    assert fitted["head_labels_sha256"].nunique() == 1
    arms = published[published["record"] == y2.ARM]
    shared, joint = (arms[arms["wiring"] == name] for name in (y2.FIXED_SHARED, y2.JOINT))
    assert set(shared["predictor"]) == {"RAW"} and set(joint["predictor"]) == set(e0.ARMS)
    assert set(shared["feature"].dropna()) == set(e0.ARMS)


def test_controls_are_paired_and_the_decision_needs_both_cells(synthetic, published):
    concept, cohorts = synthetic
    x, y = cohorts[y2.CAL_KEY]
    p = y0.oracle_probabilities(concept, x.reshape(-1, d0.OBS_DIM))
    steps = k0.oracle_increments(y, *(part.reshape(y.shape) for part in p))
    total, best = np.zeros(len(y)), 0.0
    for tick in range(1, d0.TICKS + 1):
        total = np.maximum(0.0, total + steps[:, tick - 1])
        best = max(best, total.max()) if tick >= 65 else best
    arms = published[published["record"] == y2.ARM]
    oracle, x_only = (arms[arms["form"] == form].set_index("role")
                      for form in (y2.ORACLE, y2.X_ONLY))
    assert oracle.loc[d0.CAL, "boundary"] == pytest.approx(best)
    assert set(x_only["semantics"]) == {"X_ONLY_NEGATIVE"} and x_only["source"].isna().all()
    contrasts = published[(published["record"] == y2.CONTRAST)
                          & (published["form"] == y2.ORACLE)]
    assert sorted(contrasts["endpoint"]) == sorted(k0.ENDPOINTS)
    for row in contrasts.itertuples():
        left, right = (part.loc[d0.ALT, row.endpoint] for part in (oracle, x_only))
        assert row.delta == pytest.approx(left - right)
        assert row.reference_hold_risk == x_only.loc[d0.HOLD, "hold_risk"]
    other = published.assign(cell=d0.LINEAR_SHARED)
    decision = l06.pilot_decision([published, other])
    assert len(decision) == 4 and set(decision["cell"]) == set(PROTOCOL.cells)
    with pytest.raises(ValueError, match="one table per cell"):
        l06.pilot_decision([published])


def test_gate_failure_publishes_withheld_evidence_and_fails(tmp_path, monkeypatch):
    events, freeze, draw = [], l03.freeze_arms, l06.draw

    def frozen(*args, **options):
        events.append("freeze")
        return freeze(*args, **options)

    def tampered(concept, screen):
        events.append("draw")
        cohorts = draw(concept, screen)
        cohorts[l06.ALT_KEY][1][1, 3] ^= 1
        return cohorts

    monkeypatch.setattr(l03, "freeze_arms", frozen)
    monkeypatch.setattr(l06, "draw", tampered)
    output = tmp_path / "l06.csv"
    assert l06.main([*COMMAND, str(output)]) == 1
    table = pd.read_csv(output, float_precision="round_trip")
    assert events == ["freeze", "draw"] and set(table["gate"]) == {y2.WITHHELD}
    assert set(table["gate_prefix_failed"]) == {1}
    assert set(table["gate_failed_replicates"]) == {10_001}
    alt = table[table["role"] == d0.ALT]
    assert len(alt) and y2.COMPLETE not in set(alt["status"])
    assert alt[["loss", "useful", "delta", "sem"]].isna().all().all()
    hold = table[(table["role"] == d0.HOLD) & (table["form"] == y2.ORACLE)]
    assert set(hold["status"]) == {y2.COMPLETE} and hold["hold_risk"].notna().all()
