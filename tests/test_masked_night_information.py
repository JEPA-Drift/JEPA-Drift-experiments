"""Focused I0 score-retention checks; run `python -m pytest` from the repository root."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import masked_night_conditional_data as y0
from experiments import masked_night_data as d0
from experiments import masked_night_information as i0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0

SEED, SMALL = 20261225, 4096


@pytest.fixture(scope="module")
def world():
    return d0.make_world(SEED, 0)


@pytest.fixture(scope="module")
def concept(world):
    return y0.make_concept(world, 0.02, n_fit=SMALL, n_audit=SMALL)


@pytest.fixture(scope="module")
def diag(concept):
    return i0.draw_diag(concept, SMALL)


def known_diag(p0, h):
    y = (np.random.default_rng(0).random(len(p0)) < p0).astype(np.int64)
    return i0.Diag(np.zeros((len(p0), d0.OBS_DIM)), y, p0, h)


def cyclic_folds(n):
    return np.arange(n) % i0.N_FOLDS


def reported(diag, fits):
    rows = i0.report(diag, fits, {arm: {} for arm in fits})
    return {(row["record"], row.get("reference_arm", row["arm"])): row for row in rows}


def test_diag_draw_is_independent_of_every_other_role(world, concept, diag):
    others = [d0.sample_rows(world, role, 500) for role in d0.ROLES
              if role not in (d0.ALT, d0.DIAG)]
    for rows in (*others, y0.sample_pair(concept)[0][0]):
        assert not np.intersect1d(diag.x[:, 0], rows[:, 0]).size
    streams = [y0._uniforms(world, role, SMALL, 0) for role in d0.ROLES]
    streams += [i0._stream(world, key).random(SMALL)
                for key in (i0._DIAG_LABEL_KEY, i0._FOLD_KEY)]
    assert np.abs(np.corrcoef(streams) - np.eye(len(streams))).max() < 0.08
    assert np.array_equal(diag.x, d0.sample_rows(world, d0.DIAG, SMALL))
    uniforms = i0._stream(world, i0._DIAG_LABEL_KEY).random(SMALL)
    assert np.array_equal(diag.y, uniforms < y0.oracle_probabilities(concept, diag.x)[0])


def test_score_is_the_y0_likelihood_slope_at_zero(concept, diag):
    step = 1e-5
    p0, p1 = y0.oracle_probabilities(replace(concept, lam=step), diag.x)
    ratio = np.where(diag.y == 1, np.log(p1 / p0), np.log((1 - p1) / (1 - p0)))
    np.testing.assert_allclose(ratio / step, diag.score, atol=1e-5)
    assert np.abs(diag.h).max() <= 1.0 and np.array_equal(diag.p0, p0)
    variance = p0 * ((1 - p0) * diag.h) ** 2 + (1 - p0) * (p0 * diag.h) ** 2
    np.testing.assert_allclose(diag.information, variance, rtol=1e-9)
    other = i0.draw_diag(replace(concept, lam=0.0), SMALL)
    assert np.array_equal(other.score, diag.score)


def test_identity_and_constant_controls_on_a_fully_observable_score():
    h = np.tile([1.0, -1.0], 500)
    diag = known_diag(np.full(1000, 0.5), h)
    fit = i0.cross_fit(h[:, None], diag.y, diag.score, cyclic_folds(1000))
    rows = reported(diag, dict.fromkeys(e0.ARMS, fit))
    identity = rows[i0.CONTROL, i0.XY_IDENTITY]
    assert identity["explained_score"] == identity["full_information"] == 0.25
    assert identity["normalized"] == 1.0
    assert rows[i0.CONTROL, i0.CONSTANT_Z]["explained_score"] == 0.0
    assert rows[i0.ARM, e0.RAW]["normalized"] == pytest.approx(1.0, abs=1e-3)


def test_constant_z_limit_matches_enumeration_and_a_constant_fit():
    p0, h = np.array([0.2, 0.6]), np.array([1.0, 2.0])
    weight = np.array([1 - p0, p0]) / 2
    mean = (weight * np.array([-p0 * h, (1 - p0) * h])).sum(axis=1) / weight.sum(axis=1)
    exact = (weight.sum(axis=1) * mean ** 2).sum()
    assert exact == pytest.approx(0.32 ** 2 / 0.24)
    assert i0.constant_z_information(p0, h) == pytest.approx(exact)
    diag, folds = known_diag(np.tile(p0, 2000), np.tile(h, 2000)), cyclic_folds(4000)
    fit = i0.cross_fit(np.full((4000, 3), 7.0), diag.y, diag.score, folds)
    assert fit.status == e0.COMPLETE and set(fit.ridges) == {i0.RIDGES[0]}
    for label in (0, 1):
        assert np.unique(fit.predictions[(folds == 0) & (diag.y == label)]).size == 1
    terms = i0.explained_terms(diag.score, fit.predictions)
    assert terms.mean() == pytest.approx(exact, abs=0.04)


def test_controls_and_sufficient_columns_on_the_y0_concept(world, diag):
    z = diag.x[:, list(y0.COLUMNS)]
    fit = i0.cross_fit(z, diag.y, diag.score, i0.assign_folds(world, SMALL))
    rows = reported(diag, dict.fromkeys(e0.ARMS, fit))
    identity, limit = (rows[i0.CONTROL, name] for name in (i0.XY_IDENTITY, i0.CONSTANT_Z))
    gap = identity["explained_score"] - identity["full_information"]
    assert abs(gap) < 5 * identity["explained_score_se"]
    for name, terms in (("explained_score_se", diag.score ** 2),
                        ("full_information_se", diag.information)):
        assert identity[name] == pytest.approx(terms.std(ddof=1) / np.sqrt(SMALL))
    assert "explained_score_se" not in limit
    assert "explained_score_se" not in rows[i0.ARM, e0.RAW]
    setup = i0.setup_payload(i0.PRIMARY)
    assert setup["deff"] == 1.0 and setup["deff_scope"] == i0.DEFF_SCOPE
    assert 0.0 <= limit["normalized"] < 0.6 < rows[i0.ARM, e0.RAW]["normalized"] < 1.1


def test_held_out_scores_and_rows_never_reach_their_own_fit(world, diag):
    folds = i0.assign_folds(world, SMALL)
    assert np.ptp(np.bincount(folds, minlength=i0.N_FOLDS)) <= 1
    z, held = diag.x[:, :6], folds == 0
    base = i0.cross_fit(z, diag.y, diag.score, folds).predictions
    changed = diag.score.copy()
    changed[held] += 100.0
    moved = i0.cross_fit(z, diag.y, changed, folds).predictions
    assert np.array_equal(moved[held], base[held]) and not np.allclose(moved[~held], base[~held])
    shifted, first = z.copy(), np.flatnonzero(held)[0]
    shifted[first] += 50.0
    rest = np.setdiff1d(np.flatnonzero(held), first)
    moved = i0.cross_fit(shifted, diag.y, diag.score, folds).predictions
    np.testing.assert_allclose(moved[rest], base[rest], rtol=1e-9, atol=1e-12)
    assert not np.isclose(moved[first], base[first])


def test_contrasts_use_matched_rows(diag):
    rng = np.random.default_rng(1)
    left, right = (i0.CrossFit(e0.COMPLETE, rng.normal(scale=0.1, size=SMALL)) for _ in "ab")
    fits = {**dict.fromkeys(e0.ARMS, left), e0.RAW: right}
    rows = reported(diag, fits)
    paired = (i0.explained_terms(diag.score, left.predictions)
              - i0.explained_terms(diag.score, right.predictions))
    row = rows[i0.CONTRAST, e0.RAW]
    assert row["delta"] == pytest.approx(paired.mean(), abs=1e-15)
    assert row["delta_normalized"] == row["delta"] / row["full_information"]
    assert "delta_se" not in row
    same = rows[i0.CONTRAST, e0.RECONSTRUCTION]
    assert same["delta"] == 0.0 and "delta_se" not in same
    assert len({row["full_information"] for row in rows.values()}) == 1


def test_negative_estimates_and_zero_information_are_reported(diag):
    worse = i0.CrossFit(e0.COMPLETE, -diag.score)
    row = reported(diag, dict.fromkeys(e0.ARMS, worse))[i0.ARM, e0.JEPA]
    assert row["explained_score"] == pytest.approx(-3.0 * (diag.score ** 2).mean())
    assert row["normalized"] == row["explained_score"] / row["full_information"] < -2.0
    silent = known_diag(np.full(200, 0.4), np.zeros(200))
    z = np.random.default_rng(2).normal(size=(200, 2))
    fit = i0.cross_fit(z, silent.y, silent.score, cyclic_folds(200))
    for row in reported(silent, dict.fromkeys(e0.ARMS, fit)).values():
        assert row["full_information"] == 0.0 and row["status"] == e0.COMPLETE
        assert row["normalization_status"] == i0.ZERO_FULL_INFORMATION
        assert row.get("normalized") is None and row.get("delta_normalized") is None
    assert not fit.predictions.any()


def test_failures_are_explicit_and_unmeasured(diag):
    folds, broken = cyclic_folds(SMALL), diag.x[:, :3].copy()
    broken[5, 1] = np.nan
    ones = np.ones(SMALL, dtype=np.int64)
    nonfinite = i0.cross_fit(broken, diag.y, diag.score, folds)
    unlabeled = i0.cross_fit(diag.x[:, :3], ones, diag.score, folds)
    assert nonfinite.status == i0.FEATURES_NONFINITE
    assert unlabeled.status == i0.INCOMPLETE_LABELS
    usable = i0.CrossFit(e0.COMPLETE, np.zeros(SMALL))
    fits = {**dict.fromkeys(e0.ARMS, usable), e0.JEPA: nonfinite,
            e0.RAW: i0.CrossFit(e0.COLLAPSED_EMBEDDING)}
    rows = reported(diag, fits)
    assert rows[i0.ARM, e0.JEPA]["status"] == i0.FEATURES_NONFINITE
    assert rows[i0.ARM, e0.RAW]["status"] == e0.COLLAPSED_EMBEDDING
    assert "explained_score" not in rows[i0.ARM, e0.RAW]
    for arm in r0.REFERENCES:
        row = rows[i0.CONTRAST, arm]
        assert row["status"] == r0.PAIR_UNUSABLE and "delta" not in row
    for bad in (folds[:-1], np.zeros(SMALL, dtype=int)):
        with pytest.raises(ValueError):
            i0.cross_fit(diag.x[:, :3], diag.y, diag.score, bad)


def test_smoke_cell_reuses_e0_and_publishes_aggregates(tmp_path):
    source, private, output = (tmp_path / name for name in ("e0.csv", "private", "i0.csv"))
    table, results, manifest = e0.run_cell(d0.NONLINEAR_SHARED, e0.SMOKE, device="cpu")
    e0.publish(table, source, checkpoint_dir=private, results=results, manifest=manifest)
    before = {path.name: path.read_bytes() for path in private.iterdir()}
    argv = ["--cell", d0.NONLINEAR_SHARED, "--device", "cpu", "--e0-csv", str(source),
            "--e0-checkpoint-dir", str(private), "--output", str(output), "--smoke"]
    assert i0.main(argv) == 0
    assert before == {path.name: path.read_bytes() for path in private.iterdir()}
    result = pd.read_csv(output)
    assert tuple(result) == i0.COLUMNS and set(result["role"]) == {d0.DIAG}
    counts = {i0.CONTROL: 2, i0.ARM: len(e0.ARMS), i0.CONTRAST: len(r0.REFERENCES)}
    assert result["record"].value_counts().to_dict() == counts
    shared = ["diag_x_sha256", "diag_y_sha256", "folds_sha256", "full_information"]
    assert (result[shared].nunique() == 1).all()
    arms = result[result["record"] == i0.ARM].set_index("arm")
    assert set(arms.index) == set(e0.ARMS) and set(arms["scope"]) == {i0.FITTED}
    expected = table.drop_duplicates("arm").set_index("arm")["state_sha256"]
    assert arms["state_sha256"].dropna().to_dict() == expected.dropna().to_dict()
    assert arms.loc[e0.RAW, "status"] == e0.COMPLETE
    assert np.isfinite(arms.loc[e0.RAW, "normalized"])
    assert arms["explained_score_se"].isna().all() and result["delta_se"].isna().all()
    assert result["full_information_se"].notna().all()
    with pytest.raises(FileExistsError):
        i0.main(argv)
