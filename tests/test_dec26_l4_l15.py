"""Focused L15 checks on small synthetic splits; run `python -m pytest` from the root."""
import contextlib
import io
from dataclasses import replace
from itertools import product
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l15 as l15
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_data as d0
from experiments import masked_night_information as i0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import PCA, RAW
from experiments.masked_night_reconstruction import JEPA, array_sha256

PROFILE, N_TRAIN, N_EVAL = r0.SMOKE.profile, 192, 160
STUDY = l15.Study(replace(l12.PRIMARY, screen=r0.SMOKE, device="cpu"), N_TRAIN, N_EVAL)
SHRUNK = 1.0 / (1.0 + l15.RIDGE)
WEIGHTS = np.random.default_rng(3).standard_normal((d0.OBS_DIM, l12.TOKEN_DIM))


def stub_families(encode=None):
    """Random linear tokens of the four encoders; encode replaces the centered JEPA tokens."""
    rng, families = np.random.default_rng(7), []
    pretrain = a1._fit_rows(l12.CELL, PROFILE)[d0.PRETRAIN]
    for arm in l12.ENCODERS:
        weights = rng.standard_normal((d0.OBS_DIM, l12.TOKEN_DIM))
        family = l12.token_family(
            arm, lambda rows, weights=weights: rows @ weights, pretrain, {})
        if encode is not None and arm == JEPA:
            family = family._replace(encode=encode)
        families.append(family)
    return [*families, l12.linear_family(pretrain)]


def run_stub(monkeypatch, encode=None):
    """Table of one small run on stub families, without any file."""
    families = stub_families(encode)
    monkeypatch.setattr(l12, "freeze_families", lambda *args: (families, {}))
    return l15.run(STUDY, None, None, device="cpu")[0]


def known(y, p0, h):
    """Split with a declared label law, score direction and labels."""
    return i0.Diag(np.zeros((len(y), d0.OBS_DIM)), np.asarray(y, dtype=np.int64), p0, h)


def factorial(sign=1.0):
    """Balanced labels and two +-1 columns; the score direction is sign times their product."""
    grid = np.tile(np.array(list(product((0, 1), (-1.0, 1.0), (-1.0, 1.0)))), (16, 1))
    return known(grid[:, 0], np.full(len(grid), 0.5), sign * grid[:, 1] * grid[:, 2]), grid[:, 1:]


def noise(seed, n):
    """Features that are independent of the labels and scores."""
    rng = np.random.default_rng(seed)
    y, h = rng.integers(0, 2, n), rng.choice([-1.0, 1.0], n)
    return known(y, np.full(n, 0.5), h), rng.standard_normal((n, 8))


def measure(train, z, held, z_held):
    """{(record, rung or control): row} of one view whose probes are fitted on train only."""
    key = l15.VIEWS[0]
    sealed = l15.fit_views({key: z}, train.y, train.score)
    rows = l15.report(held, sealed, {key: z_held}, {key: {}})
    return {(row["record"], row.get("rung", row.get("arm"))): row for row in rows}


@pytest.fixture(scope="module")
def concept():
    """Y0 concept of the smoke world."""
    return y0.make_concept(d0.make_world(e0.SEED, PROFILE.world_id), l15.KL_TARGET)


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    """Paths, freeze calls, printed text and table of one CLI run on stub families."""
    root, printed, calls = tmp_path_factory.mktemp("l15"), io.StringIO(), []
    output, families = root / "l15.csv", stub_families()
    argv = ["--checkpoint-dir", str(root / "private"), "--source-csv", str(root / "l05.csv"),
            "--device", "cpu", "--output", str(output)]

    def freeze(*args):
        """Stand-in for the L12 verification, which has its own tests."""
        calls.append(args)
        return families, {}

    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(l15, "PRIMARY", STUDY)
        patch.setattr(l12, "freeze_families", freeze)
        assert l15.main(argv) == 0
        with pytest.raises(FileExistsError):
            l15.main(argv)
    return SimpleNamespace(root=root, output=output, calls=calls, printed=printed.getvalue(),
                           table=pd.read_csv(output, float_precision="round_trip"))


def test_production_study_is_fixed():
    """One L12 source, two 8192-row splits, six views, three rungs and one ridge."""
    source = l15.PRIMARY.source
    assert source is l12.PRIMARY and (source.init_id, source.device) == (0, "cuda:0")
    assert source.screen.profile.world_id == 101 and l12.CELL == d0.LINEAR_SHARED
    assert source.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    assert (l15.PRIMARY.n_train, l15.PRIMARY.n_eval) == (8192, 8192)
    assert (l15.TRAIN_REPLICATE, l15.EVAL_REPLICATE) == (80000, 80001)
    assert (l15.RIDGE, l15.KL_TARGET, i0.DEFF) == (0.01, y0.KL_TARGETS[0], 1.0)
    assert l15.RUNGS == ("INTERCEPT", "LINEAR", "QUADRATIC")
    assert l15.VIEWS == (*((l12.TOKEN, arm, 8) for arm in l12.ENCODERS),
                         (l12.DIRECT, PCA, 8), (l12.DIRECT, RAW, 64))


@pytest.mark.parametrize("dim, widths", ((8, (0, 8, 44)), (64, (0, 64, 2144))))
def test_widths_and_coefficient_counts_match_the_basis(dim, widths):
    """Declared widths equal the columns that the basis builds, with one intercept per label."""
    z = np.random.default_rng(0).standard_normal((5, dim))
    for rung, width in zip(l15.RUNGS, widths):
        fields = l15.Probe(rung, dim, l15.SOLVE_FAILED).fields
        assert (fields["feature_width"], fields["n_coefficients"]) == (width, 2 * width + 2)
        assert l15._design(z, rung)[0].shape == (5, width) and "probe_sha256" not in fields


def test_splits_use_their_own_rows_and_role_label_stream(concept):
    """Each replicate has its Y0 label stream, and the two splits share no row."""
    splits = [l15.draw_split(concept, replicate, 300) for replicate in (80000, 80001)]
    for replicate, split in zip((80000, 80001), splits):
        rows = d0.sample_rows(concept.world, d0.DIAG, 300, replicate=replicate)
        p0 = y0.oracle_probabilities(concept, rows)[0]
        uniforms = y0._uniforms(concept.world, d0.DIAG, 300, replicate)
        np.testing.assert_array_equal(split.x, rows)
        np.testing.assert_array_equal(split.y, uniforms < p0)
        np.testing.assert_array_equal(split.score, (split.y - p0) * split.h)
    assert not np.intersect1d(splits[0].x[:, 0], splits[1].x[:, 0]).size
    with pytest.raises(ValueError, match="n must lie"):
        l15.draw_split(concept, 80000, 1)


def test_quadratic_rung_matches_i0_and_linear_rung_solves_the_ridge_problem():
    """A sealed probe predicts new rows like an I0 fit that holds those rows out."""
    (train, z), (held, z_held) = noise(4, 300), noise(5, 100)
    y, s = np.append(train.y, held.y), np.append(train.score, held.score)
    expected = i0._predict(np.vstack([z, z_held]), y, s, np.arange(300), np.arange(300, 400),
                           (l15.RIDGE,))[0]
    probe = l15.fit_probe(z, train.y, train.score, l15.QUADRATIC)
    status, found = l15.predict(probe, z_held, held.y)
    assert status == e0.COMPLETE
    np.testing.assert_allclose(found, expected, rtol=1e-7, atol=1e-9)
    probe = l15.fit_probe(z, train.y, train.score, l15.LINEAR)
    design = (z - z.mean(axis=0)) / z.std(axis=0)
    for label, (bias, weights) in enumerate(probe.coefficients):
        own = design[train.y == label]
        matrix = np.vstack([np.column_stack([np.ones(len(own)), own]) / np.sqrt(len(own)),
                            np.sqrt(l15.RIDGE) * np.eye(9)[1:]])
        target = np.append(train.score[train.y == label] / np.sqrt(len(own)), np.zeros(8))
        solution = np.linalg.lstsq(matrix, target, rcond=None)[0]
        np.testing.assert_allclose(np.append(bias, weights), solution, atol=1e-9)


def test_matched_positive_controls_are_recovered_exactly():
    """A label-only score needs the intercept, and a product score needs the quadratic rung."""
    _, z = factorial()
    y = np.tile([0, 0, 0, 0, 1, 1, 1, 1], 16)
    split = known(y, np.full(128, 0.5), np.ones(128))
    rows = measure(split, z, split, z)
    for key in (*((l15.PROBE, rung) for rung in l15.RUNGS), (i0.CONTROL, i0.XY_IDENTITY),
                (i0.CONTROL, i0.CONSTANT_Z)):
        assert rows[key]["explained_score"] == pytest.approx(0.25, abs=1e-12)
        assert rows[key]["normalized"] == pytest.approx(1.0, abs=1e-12)
    split, z = factorial()
    rows = measure(split, z, split, z)
    for rung, value in zip(l15.RUNGS, (0.0, 0.0, 0.25 * (2.0 * SHRUNK - SHRUNK ** 2))):
        row = rows[l15.PROBE, rung]
        assert row["explained_score"] == pytest.approx(value, abs=1e-12)
        assert row["train_explained_score"] == pytest.approx(value, abs=1e-12)
    assert row["active_width"] == 3 and row["feature_width"] == 5
    assert rows[i0.CONTROL, i0.XY_IDENTITY]["explained_score"] == 0.25
    assert rows[i0.CONTROL, i0.CONSTANT_Z]["explained_score"] == 0.0


def test_negative_scores_and_ratios_above_one_are_kept():
    """A reversed score is worse than zero, and a rare-label sample can exceed the mean law."""
    (train, z), (held, _) = factorial(), factorial(-1.0)
    row = measure(train, z, held, z)[l15.PROBE, l15.QUADRATIC]
    assert row["explained_score"] == pytest.approx(-0.25 * (2.0 * SHRUNK + SHRUNK ** 2))
    assert row["normalized"] == row["explained_score"] / 0.25 < -2.0
    split = known(train.y, np.full(128, 0.2), np.ones(128))
    rows = measure(split, z, split, z)
    for key in ((l15.PROBE, l15.INTERCEPT), (i0.CONTROL, i0.XY_IDENTITY)):
        assert rows[key]["normalized"] == pytest.approx(0.34 / 0.16)


def test_null_features_and_zero_information():
    """Noise features gain nothing out of sample, and a zero score has no ratio."""
    rows = measure(*noise(1, 400), *noise(2, 4000))
    row = rows[l15.PROBE, l15.QUADRATIC]
    assert row["explained_score"] < 0.0 < row["train_explained_score"]
    assert rows[i0.CONTRAST, l15.QUADRATIC]["delta"] < 0.0
    y = np.random.default_rng(3).integers(0, 2, 100)
    silent, z = known(y, np.full(100, 0.4), np.zeros(100)), noise(6, 100)[1]
    for row in measure(silent, z, silent, z).values():
        assert row["status"] == e0.COMPLETE and row["full_information"] == 0.0
        assert row["normalization_status"] == i0.ZERO_FULL_INFORMATION
        assert row.get("explained_score", row.get("delta")) == 0.0
        assert row.get("normalized") is None and row.get("delta_normalized") is None


def test_sem_uses_independent_rows_and_paired_terms():
    """Standard errors are sample SEMs of row terms, and of their paired differences."""
    (train, z), (held, z_held) = noise(1, 400), noise(2, 500)
    rows, terms = measure(train, z, held, z_held), {}
    for rung in l15.RUNGS:
        probe = l15.fit_probe(z, train.y, train.score, rung)
        terms[rung] = i0.explained_terms(held.score, l15.predict(probe, z_held, held.y)[1])
        row = rows[l15.PROBE, rung]
        assert row["explained_score"] == pytest.approx(terms[rung].mean())
        sem = terms[rung].std(ddof=1) / np.sqrt(500)
        assert row["explained_score_se"] == pytest.approx(sem) and row["deff"] == 1.0
    for left, right in l15.RUNG_PAIRS:
        paired, row = terms[left] - terms[right], rows[i0.CONTRAST, left]
        assert row["delta"] == pytest.approx(paired.mean())
        assert row["delta_se"] == pytest.approx(paired.std(ddof=1) / np.sqrt(500))
    assert "explained_score_se" not in rows[i0.CONTROL, i0.CONSTANT_Z]


def test_probes_are_sealed_on_train_rows_before_evaluation_is_drawn(monkeypatch):
    """No fit follows the EVAL draw, fits see TRAIN labels and scores, and encoders see X."""
    events, fitted, encoded, splits = [], [], [], {}
    draw, fit = l15.draw_split, l15.fit_probe

    def log_draw(concept, replicate, n):
        """Log one split."""
        events.append((replicate, n))
        splits[replicate] = draw(concept, replicate, n)
        return splits[replicate]

    def log_fit(z, y, s, rung):
        """Log one fit and check that its state is read-only."""
        events.append(rung)
        fitted.append((y, s))
        probe = fit(z, y, s, rung)
        assert not any(part.flags.writeable for pair in (*probe.scalers, *probe.coefficients)
                       for part in pair)
        return probe

    def log_encode(rows):
        """Log the only input of one encoder."""
        encoded.append(array_sha256(rows))
        return rows @ WEIGHTS

    monkeypatch.setattr(l15, "draw_split", log_draw)
    monkeypatch.setattr(l15, "fit_probe", log_fit)
    run_stub(monkeypatch, log_encode)
    assert events == [(80000, N_TRAIN), *(l15.RUNGS * 6), (80001, N_EVAL)]
    for y, s in fitted:
        np.testing.assert_array_equal(y, splits[80000].y)
        np.testing.assert_array_equal(s, splits[80000].score)
    assert encoded == [array_sha256(splits[replicate].x) for replicate in (80000, 80001)]


def test_invalid_inputs_raise_and_unusable_features_get_a_status():
    """Malformed arrays are errors, and numerical failures are explicit statuses."""
    split, z = noise(7, 60)
    y, s = split.y, split.score
    missing, broken = s.copy(), z.copy()
    missing[0], broken[3, 2] = np.nan, np.inf
    for bad in ((z[:, 0], y, s), (z[:, :0], y, s), (z[:-1], y, s), (z, y + 1, s),
                (z, y, s[:-1]), (z, y, missing)):
        with pytest.raises(ValueError):
            l15.fit_probe(*bad, l15.LINEAR)
    with pytest.raises(ValueError, match="unknown rung"):
        l15.fit_probe(z, y, s, "CUBIC")
    for features, labels, expected in (
            (broken, y, (i0.FEATURES_NONFINITE,) * 3),
            (z, np.zeros_like(y), (i0.INCOMPLETE_LABELS,) * 3),
            (1e200 * z, y, (e0.COMPLETE, l15.SCALING_NONFINITE, l15.SCALING_NONFINITE)),
            (np.ones_like(z), y, (e0.COMPLETE,) * 3)):
        probes = l15.fit_views({"view": features}, labels, s)["view"]
        assert tuple(probe.status for probe in probes.values()) == expected
    assert probes[l15.QUADRATIC].fields["active_width"] == 0
    probes = l15.fit_views({"view": z}, y, s)["view"]
    for rung in l15.RUNGS:
        assert l15.predict(probes[rung], broken, y) == (l15.EVAL_FEATURES_NONFINITE, None)
    for rung in (l15.LINEAR, l15.QUADRATIC):
        assert l15.predict(probes[rung], 1e300 * z, y) == (i0.PREDICTIONS_NONFINITE, None)
    with pytest.raises(ValueError, match="feature columns"):
        l15.predict(probes[l15.LINEAR], z[:, :7], y)


def test_each_label_is_solved_once_and_a_failed_solve_stays_visible(monkeypatch):
    """The ridge rungs solve two systems each, and a failed rung keeps its row and counts."""
    split, z = noise(8, 60)
    sizes, solve = [], np.linalg.solve

    def count(gram, moment):
        """Log one solve."""
        sizes.append(len(gram))
        return solve(gram, moment)

    def fail(gram, moment):
        """A singular system."""
        raise np.linalg.LinAlgError("singular")

    monkeypatch.setattr(np.linalg, "solve", count)
    measure(split, z, split, z)
    assert sizes == [8, 8, 44, 44]
    monkeypatch.setattr(np.linalg, "solve", fail)
    rows = measure(split, z, split, z)
    assert rows[l15.PROBE, l15.INTERCEPT]["status"] == e0.COMPLETE
    for rung, declared in ((l15.LINEAR, 18), (l15.QUADRATIC, 90)):
        row = rows[l15.PROBE, rung]
        assert (row["status"], row["n_coefficients"]) == (l15.SOLVE_FAILED, declared)
        assert "explained_score" not in row
        assert rows[i0.CONTRAST, rung]["status"] == r0.PAIR_UNUSABLE


def missing_always(rows):
    """Nonfinite tokens on both splits."""
    return np.full((len(rows), l12.TOKEN_DIM), np.nan)


def missing_on_eval(rows):
    """Finite TRAIN tokens and nonfinite EVAL tokens."""
    return missing_always(rows) if len(rows) == N_EVAL else rows @ WEIGHTS


@pytest.mark.parametrize("encode, status", (
    (missing_always, i0.FEATURES_NONFINITE), (missing_on_eval, l15.EVAL_FEATURES_NONFINITE)))
def test_failed_view_keeps_its_rows_without_measurements(monkeypatch, encode, status):
    """A failed encoder keeps three statuses and leaves the other views measured."""
    table = run_stub(monkeypatch, encode)
    failed = table["arm"] == JEPA
    probes, contrasts = (table["record"] == name for name in (l15.PROBE, i0.CONTRAST))
    assert table.loc[failed & probes, "status"].tolist() == [status] * 3
    assert table.loc[failed & probes, "n_coefficients"].tolist() == [2, 18, 90]
    assert table.loc[failed & contrasts, "status"].tolist() == [r0.PAIR_UNUSABLE] * 2
    assert table.loc[failed, ["explained_score", "normalized", "delta"]].isna().all().all()
    assert set(table.loc[~failed, "status"]) == {e0.COMPLETE}


def test_published_table_is_complete_and_aggregate(published, concept):
    """The CLI table has every view and rung, shared split digests and paired differences."""
    table, private = published.table, published.root / "private"
    assert published.calls == [
        (STUDY.source, published.root / "l05.csv", private, torch.device("cpu"))]
    assert list(table) == list(l15.COLUMNS) and set(table["status"]) == {e0.COMPLETE}
    assert e0._sha256(published.output.read_bytes()) in published.printed
    assert str(private) not in published.printed + published.output.read_text()
    counts = {i0.CONTROL: 2, l15.PROBE: 18, i0.CONTRAST: 12}
    assert table["record"].value_counts().to_dict() == counts
    for name, replicate, n in (("train", 80000, N_TRAIN), ("eval", 80001, N_EVAL)):
        split = l15.draw_split(concept, replicate, n)
        for column, value in l15.split_fields(name, replicate, split).items():
            assert set(table[column]) == {value}
        assert (table[f"{name}_n_label0"] + table[f"{name}_n_label1"] == n).all()
    probes = table[table["record"] == l15.PROBE]
    for arm, widths in ((JEPA, (0, 8, 44)), (PCA, (0, 8, 44)), (RAW, (0, 64, 2144))):
        own = probes[probes["arm"] == arm]
        assert tuple(own["feature_width"]) == widths
        assert tuple(own["n_coefficients"]) == tuple(2 * width + 2 for width in widths)
    assert set(own["dim_matched"].astype(str)) == {"False"}
    intercepts = probes[probes["rung"] == l15.INTERCEPT]
    assert intercepts["probe_sha256"].nunique() == 1 and len(intercepts) == 6
    assert probes["explained_score_se"].notna().all() and set(table["deff"]) == {1.0}
    scores = dict(zip(zip(probes["arm"], probes["rung"]), probes["explained_score"]))
    for row in table[table["record"] == i0.CONTRAST].to_dict("records"):
        left, right = (scores[row["arm"], row[name]]
                       for name in ("rung", "reference_rung"))
        assert row["delta"] == pytest.approx(left - right)


def test_wrong_source_or_device_is_rejected_before_a_diagnostic_row(monkeypatch, tmp_path):
    """The real L12 verification runs first, and nothing is published after a mismatch."""
    def refuse(*args, **options):
        """Stand-in for the DIAG sampler."""
        pytest.fail("drew a DIAG row")

    monkeypatch.setattr(l15, "sample_rows", refuse)
    with pytest.raises(ValueError, match="device"):
        l15.run(l15.PRIMARY, None, None, device="cpu")
    study = replace(l15.PRIMARY, source=replace(l12.PRIMARY, device="cpu"))
    monkeypatch.setattr(l15, "PRIMARY", study)
    source, output = tmp_path / "l05.csv", tmp_path / "l15.csv"
    source.write_text("record\n")
    with pytest.raises(ValueError, match="source CSV sha256"):
        l15.main(["--checkpoint-dir", str(tmp_path), "--source-csv", str(source),
                  "--device", "cpu", "--output", str(output)])
    assert not output.exists()
