"""Focused Y2 runner checks; run `python -m pytest` from the repository root."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_run as k0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_data as d0
from experiments import masked_night_heads as h1
from experiments import masked_night_linear as c0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0

CELL, BROKEN, TARGETS = d0.NONLINEAR_SHARED, "NO_VIABLE_CHECKPOINT", y0.KL_TARGETS
WORLD_ID, SMALL = e0.SMOKE.world_id, 4096


@pytest.fixture(scope="module", autouse=True)
def short_heads():
    with pytest.MonkeyPatch.context() as patch:
        short = replace(h1.CANDIDATES[h1.NONLINEAR][0], iterations=20)
        patch.setitem(h1.CANDIDATES, h1.NONLINEAR, (short,))
        patch.setitem(h1.CANDIDATES, h1.LOGISTIC, h1.CANDIDATES[h1.LOGISTIC][:1])
        yield


@pytest.fixture(scope="module")
def synthetic():
    world = d0.make_world(e0.SEED, WORLD_ID)
    concepts = [y0.make_concept(world, kl, n_fit=SMALL, n_audit=SMALL) for kl in TARGETS]
    cohorts = y2.draw(concepts, y2.SMOKE.screen)
    features = {}
    for i, arm in enumerate(e0.ARMS):
        columns = slice(None) if arm == c0.RAW else slice(i, i + 8)
        values = {key: x[..., columns] for key, (x, _) in cohorts.items()}
        features[arm] = y2.Features(y2.COMPLETE, f"state-{arm}", values)
    features[c0.MASKED_RIDGE] = y2.Features(BROKEN)
    return concepts, cohorts, features


@pytest.fixture(scope="module")
def rows(synthetic):
    table, gate = y2.evaluate(*synthetic, y2.SMOKE, WORLD_ID)
    assert gate.valid and set().union(*table) <= set(y2.COLUMNS)
    return table


def _select(rows, record, **fields):
    return [row for row in rows if row["record"] == record
            and all(row.get(name) == value for name, value in fields.items())]


def _key(row, prefix=""):
    return (*(row[prefix + name] for name in y2.Arm._fields), row["kl_target"])


def test_roles_are_separate_and_bases_are_independent_replicates(synthetic):
    (concept, other), cohorts, _ = synthetic
    assert cohorts[y2.TRAIN_KEY][0].shape == (8192, 64)
    assert cohorts[y2.DEV_KEY][0].shape == (2048, 64)
    norm = y0.sample_labeled(concept, d0.NORM, y2.SMOKE.screen.n_norm, replicate=1)
    assert all(map(np.array_equal, cohorts[y2.NORM_KEY], norm))
    for key, base in ((y2.CAL_KEY, 18), (y2.HOLD_KEY, 3)):
        path = y0.sample_labeled(other, key[0], d0.TICKS, replicate=base)
        assert all(np.array_equal(part[base], one) for part, one in zip(cohorts[key], path))
    first, second = ((d0.ALT, kl) for kl in TARGETS)
    keys = (y2.TRAIN_KEY, y2.DEV_KEY, y2.NORM_KEY, y2.CAL_KEY, y2.HOLD_KEY, first)
    draws = np.concatenate([cohorts[key][0][..., 0].ravel() for key in keys])
    assert len(np.unique(draws)) == len(draws)
    assert np.array_equal(cohorts[first][0], cohorts[second][0])
    for kl in TARGETS:
        (x_null, y_null), (x, y) = cohorts[y2.ALT_NULL, kl], cohorts[d0.ALT, kl]
        assert np.array_equal(x_null, x) and not np.shares_memory(x_null, x)
        assert np.array_equal(y_null[:, :d0.ONSET], y[:, :d0.ONSET]) and (y_null != y).any()


def test_shared_and_joint_predictors_reach_their_declared_arms(synthetic, rows, monkeypatch):
    _, cohorts, features = synthetic
    labels, calls, boundaries = {key: y for key, (_, y) in cohorts.items()}, [], []

    def spy(kind, train, *args, **settings):
        calls.append((kind, settings["budget"], train.shape[1], train[0, 0]))
        return h1.fit_head(kind, train, *args, **settings)

    monkeypatch.setattr(y2, "fit_head", spy)
    heads = y2.fit_heads(features, labels, y2.SMOKE.budgets, WORLD_ID)
    assert len(calls) == len(set(calls)) == len(heads) == 18
    for wiring, predictor in ((y2.FIXED_SHARED, c0.RAW), (y2.JOINT, a0.JEPA)):
        head, inputs = heads[predictor, h1.NONLINEAR, 512].head, []
        for key in (y2.NORM_KEY, y2.CAL_KEY):
            x = features[predictor].values[key]
            p = h1.predict_proba(head, x.reshape(-1, x.shape[-1])).reshape(x.shape[:-1])
            inputs.append({"representation": features[a0.JEPA].values[key],
                           "labels": labels[key],
                           "probabilities": k0.NullProbabilities("direct", p)})
        kernel = k0.fit_kernel(k0.VECTOR, d0.NORM, **inputs[0])
        scores, _ = k0.conditional_scores(kernel, **inputs[1])
        boundaries.append(scores.max())
        row, = _select(rows, y2.ARM, wiring=wiring, head=h1.NONLINEAR, form=k0.VECTOR,
                       feature=a0.JEPA, role=d0.CAL)
        assert row["source"] == f"{predictor}/NONLINEAR/512"
        assert row["boundary"] == pytest.approx(boundaries[-1])
    assert boundaries[0] != pytest.approx(boundaries[1])
    shared = [row for row in rows if row["wiring"] == y2.FIXED_SHARED]
    assert {row["predictor"] for row in shared} == {c0.RAW}


def test_head_rows_report_selection_and_matched_labels(rows):
    heads = _select(rows, y2.HEAD)
    fitted = [row for row in heads if row["status"] == y2.COMPLETE]
    assert (len(heads), len(fitted)) == (24, 14)
    assert len({row["head_labels_sha256"] for row in fitted}) == 1
    for row in fitted:
        assert row["selected_l2"] > 0 and (row["budget"], row["dev_n_rows"]) == (512, 2048)
        assert np.isfinite([row["dev_log_loss"], row["dev_brier"]]).all()
    raw = _select(heads, y2.HEAD, predictor=c0.RAW, head=h1.NONLINEAR)
    assert [row["wiring"] for row in raw] == [y2.FIXED_SHARED, y2.JOINT]
    assert raw[0]["head_sha256"] == raw[1]["head_sha256"]


def test_unavailable_and_unusable_states_stay_explicit(rows):
    arms, contrasts = _select(rows, y2.ARM), _select(rows, y2.CONTRAST)
    assert (len(arms), len(contrasts)) == (346, 570)
    for row in arms:
        expected = h1.UNAVAILABLE if row["head"] == h1.TREE else y2.COMPLETE
        if c0.MASKED_RIDGE in (row["feature"], row["predictor"]):
            expected = BROKEN
        assert row["status"] == expected
        assert ("boundary" in row) == (expected == y2.COMPLETE)
    for row in contrasts:
        usable = row["head"] != h1.TREE and row["reference_feature"] != c0.MASKED_RIDGE
        assert row["status"] == (y2.COMPLETE if usable else y2.r0.PAIR_UNUSABLE)
        assert ("delta" in row) == usable


def test_cal_hold_and_alt_exports_agree_with_aligned_contrasts(rows):
    usable = _select(rows, y2.ARM, status=y2.COMPLETE)
    alt = {_key(row): row for row in usable if row["role"] == d0.ALT}
    for row in usable:
        assert np.isfinite(row["boundary"]) and row["rank_level"] == 0.05
        if row["role"] != d0.CAL:
            assert row["hold_risk"] == row["hold_n_alarm"] / y2.SMOKE.screen.n_hold
    for row in alt.values():
        parts = [row[name] for name in ("useful", "prealarm", "late", "no_alarm")]
        assert sum(parts) == pytest.approx(1.0) and 1 <= row["loss"] <= 125
        assert (row["delay"] is None) == (row["useful"] == 0)
        assert 0 < abs(row["kl_audit"] - row["kl_target"]) < 6 * row["kl_audit_se"]
    for row in _select(rows, y2.CONTRAST, status=y2.COMPLETE):
        left, right = alt[_key(row)], alt[_key(row, "reference_")]
        name = row["endpoint"]
        assert row["delta"] == pytest.approx(left[name] - right[name]) and row["deff"] == 1.0
        assert row["reference_hold_risk"] == right["hold_risk"]
        if right["wiring"] != y2.NO_HEAD:
            assert [left[n] for n in y2.ARM_FIELDS[:3]] == [right[n] for n in y2.ARM_FIELDS[:3]]


def test_oracle_accumulates_from_the_first_tick(synthetic, rows):
    concepts, cohorts, _ = synthetic
    x, y = cohorts[y2.CAL_KEY]
    for concept in concepts:
        p = y0.oracle_probabilities(concept, x.reshape(-1, d0.OBS_DIM))
        steps = k0.oracle_increments(y, *(part.reshape(y.shape) for part in p))
        total, best = np.zeros(len(y)), 0.0
        for tick in range(1, d0.TICKS + 1):
            total = np.maximum(0.0, total + steps[:, tick - 1])
            best = max(best, total.max()) if tick >= 65 else best
        row, = _select(rows, y2.ARM, form=y2.ORACLE, role=d0.CAL, kl_target=concept.kl_target)
        assert row["boundary"] == pytest.approx(best)


def test_one_unequal_twin_withholds_the_whole_cell(synthetic):
    concepts, cohorts, features = synthetic
    x, y = cohorts[d0.ALT, TARGETS[1]]
    moved = x.copy()
    moved[1, 300, 5] = np.nextafter(moved[1, 300, 5], np.inf)
    changed = {**cohorts, (d0.ALT, TARGETS[1]): (moved, y)}
    rows, gate = y2.evaluate(concepts, changed, features, y2.SMOKE, WORLD_ID)
    assert gate.x_failed == (1,) and not gate.valid
    for row in rows:
        if row["record"] != y2.HEAD and row["role"] == d0.ALT:
            assert row["status"] != y2.COMPLETE
            assert row.get("loss") is None and row.get("delta") is None
    oracle = _select(rows, y2.ARM, form=y2.ORACLE)
    assert {row["status"] for row in oracle if row["role"] == d0.ALT} == {k0.WITHHELD}
    assert {row["status"] for row in oracle if row["role"] == d0.HOLD} == {y2.COMPLETE}


def test_score_differences_alone_fail_the_cell_gate():
    keys = [(role, kl) for role in (y2.ALT_NULL, d0.ALT) for kl in TARGETS]
    raw = {key: np.zeros((2, d0.TICKS, 1)) for key in keys}
    scores = {key: np.zeros((2, d0.TICKS)) for key in keys}
    for part in scores.values():
        part[:, :64] = -np.inf
    assert y2.cell_gate(raw, scores, TARGETS).valid
    scores[d0.ALT, TARGETS[0]][0, 200] = 1.0
    gate = y2.cell_gate(raw, scores, TARGETS)
    assert (gate.x_failed, gate.score_failed) == ((), (0,))


def test_smoke_cli_publishes_one_hashed_table_without_overwriting(tmp_path, monkeypatch, capsys):
    csv, private, output = (tmp_path / name for name in ("e0.csv", "private", "y2.csv"))
    common = ["--cell", CELL, "--device", "cpu", "--smoke"]
    assert e0.main([*common, "--output", str(csv), "--checkpoint-dir", str(private)]) == 0
    arguments = [*common, "--e0-csv", str(csv), "--e0-checkpoint-dir", str(private),
                 "--output", str(output)]
    assert y2.main(arguments) == 0
    digest = e0._sha256(output.read_bytes())
    assert f"rows=940 csv_sha256={digest}" in capsys.readouterr().out
    table = pd.read_csv(output, float_precision="round_trip")
    assert list(table) == list(y2.COLUMNS) and set(table["gate"]) == {y2.GATE_VALID}
    states = pd.read_csv(csv).drop_duplicates("arm").set_index("arm")["state_sha256"]
    heads = table[table["record"] == y2.HEAD]
    assert set(heads["predictor"]) == set(e0.ARMS)
    assert (heads["predictor_state_sha256"] == heads["predictor"].map(states)).all()
    monkeypatch.setattr(y2.r0, "load_e0", lambda *args: pytest.fail("loaded"))
    with pytest.raises(FileExistsError):
        y2.main(arguments)
    assert e0._sha256(output.read_bytes()) == digest
