"""Focused L16 checks on small synthetic splits; run `python -m pytest` from the root."""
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
from experiments import dec26_l4_l16 as l16
from experiments import masked_night_data as d0
from experiments import masked_night_information as i0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import PCA, RAW
from experiments.masked_night_reconstruction import JEPA, array_sha256

PROFILE, N_FIT, N_ASSESS = r0.SMOKE.profile, 192, 160
STUDY = l16.Study(replace(l12.PRIMARY, screen=r0.SMOKE, device="cpu"), N_FIT, N_ASSESS)
WORLD = d0.make_world(e0.SEED, PROFILE.world_id)
WEIGHTS = np.random.default_rng(3).standard_normal((d0.OBS_DIM, l12.TOKEN_DIM))
KEY, MEANS = l16.VIEWS[0], ("SHARED_MEAN", "PRIVATE_MEAN")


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
    return l16.run(STUDY, None, None, device="cpu")[0]


def normal(seed, n, width):
    """Independent standard normal columns."""
    return np.random.default_rng(seed).standard_normal((n, width))


def measure(z, targets, z_held, held):
    """{(record, rung, target): row} of one view whose probes are fitted on the first pair."""
    sealed = l16.fit_views({KEY: z}, targets)
    rows = l16.report(held, sealed, {KEY: z_held}, {KEY: {}})
    return {(row["record"], row["rung"], row["target"]): row for row in rows}


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    """Paths, freeze calls, printed text and table of one CLI run on stub families."""
    root, printed, calls = tmp_path_factory.mktemp("l16"), io.StringIO(), []
    output, families = root / "l16.csv", stub_families()
    argv = ["--checkpoint-dir", str(root / "private"), "--source-csv", str(root / "l05.csv"),
            "--device", "cpu", "--output", str(output)]

    def freeze(*args):
        """Stand-in for the L12 verification, which has its own tests."""
        calls.append(args)
        return families, {}

    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(l16, "PRIMARY", STUDY)
        patch.setattr(l12, "freeze_families", freeze)
        assert l16.main(argv) == 0
        with pytest.raises(FileExistsError):
            l16.main(argv)
    return SimpleNamespace(root=root, output=output, calls=calls, printed=printed.getvalue(),
                           table=pd.read_csv(output, float_precision="round_trip"))


def test_production_study_is_fixed():
    """One L12 source, two 8192-row DIAG replicates, six views, two rungs and one ridge."""
    source = l16.PRIMARY.source
    assert source is l12.PRIMARY and (source.init_id, source.device) == (0, "cuda:0")
    assert source.screen.profile.world_id == 101 and l12.CELL == d0.LINEAR_SHARED
    assert (l16.PRIMARY.n_fit, l16.PRIMARY.n_assess) == (8192, 8192)
    assert (l16.FIT_REPLICATE, l16.ASSESS_REPLICATE) == (81000, 81001)
    assert (l16.RIDGE, i0.DEFF, l16.RUNGS) == (0.001, 1.0, ("LINEAR", "SQUARES"))
    assert l16.VIEWS == (*((l12.TOKEN, arm, 8) for arm in l12.ENCODERS),
                         (l12.DIRECT, PCA, 8), (l12.DIRECT, RAW, 64))
    assert l16.FAMILIES == {"SHARED": 4, "PRIVATE": 16} and len(l16.TARGETS) == 22


def test_splits_follow_the_d0_draw_of_their_role_and_replicate():
    """Rows equal sample_rows, targets are the unit innovations, and no split shares a value."""
    splits = [l16.draw_split(WORLD, replicate, 300) for replicate in (81000, 81001)]
    for replicate, split in zip((81000, 81001), splits):
        np.testing.assert_array_equal(
            split.x, d0.sample_rows(WORLD, d0.DIAG, 300, replicate=replicate))
        rng = d0._rng(e0.SEED, d0._ROWS_KEY, WORLD.world_id, d0.ROLES.index(d0.DIAG), replicate)
        draws = rng.standard_normal((300, d0.N_FACTORS + d0.OBS_DIM))
        expected = np.hstack([draws[:, :d0.N_FACTORS], draws[:, -d0.PRIVATE_DIM:]])
        np.testing.assert_allclose(split.targets, expected, rtol=0.0, atol=1e-12)
        other = d0.sample_rows(WORLD, d0.HEAD_TRAIN, 300, replicate=replicate)
        assert not np.intersect1d(split.x, other).size
    assert not np.intersect1d(splits[0].targets, splits[1].targets).size
    with pytest.raises(ValueError, match="linear source"):
        l16.draw_split(replace(WORLD, nonlinear=True), 81000, 10)
    with pytest.raises(ValueError, match="n must lie"):
        l16.draw_split(WORLD, 81000, 1)


def test_each_rung_solves_its_declared_ridge_problem():
    """Sealed coefficients match an augmented least squares fit with an unpenalized bias."""
    z, targets = 3.0 * normal(1, 200, 8) + 5.0, normal(2, 200, 20)
    linear = (z - z.mean(axis=0)) / z.std(axis=0)
    squares = np.hstack([linear, linear ** 2])
    squares = (squares - squares.mean(axis=0)) / squares.std(axis=0)
    for rung, design in ((l16.LINEAR, linear), (l16.SQUARES, squares)):
        width = design.shape[1]
        matrix = np.vstack([np.column_stack([np.ones(200), design]) / np.sqrt(200),
                            np.sqrt(l16.RIDGE) * np.eye(width + 1)[1:]])
        padded = np.vstack([targets / np.sqrt(200), np.zeros((width, 20))])
        solution = np.linalg.lstsq(matrix, padded, rcond=None)[0]
        probe = l16.fit_probe(z, targets, rung)
        np.testing.assert_allclose(np.vstack(probe.coefficients), solution, atol=1e-9)
        assert not any(part.flags.writeable for pair in (*probe.scalers, probe.coefficients)
                       for part in pair)
        fields = probe.fields
        assert (fields["feature_width"], fields["active_width"]) == (width, width)
        assert fields["n_coefficients"] == 20 * (width + 1)


def test_synthetic_exact_controls_are_recovered_by_the_matching_rung():
    """Linear targets need LINEAR, squares need SQUARES, and products are out of reach."""
    z, held = normal(3, 400, 20), normal(4, 500, 20)
    laws = (lambda x: x, lambda x: (x ** 2 - 1.0) / np.sqrt(2.0),
            lambda x: x * np.roll(x, 1, axis=1))
    for law, reached in zip(laws, ((True, True), (False, True), (False, False))):
        rows = measure(z, law(z), held, law(held))
        for (rung, exact), target in product(zip(l16.RUNGS, reached), MEANS):
            recovery = rows[l15.PROBE, rung, target]["recovery"]
            assert recovery > 0.99 if exact else recovery < 0.5


def test_null_features_have_negative_recovery():
    """An overfitted probe of independent targets is worse than the generator mean of 0."""
    rows = measure(normal(5, 40, 8), normal(6, 40, 20), normal(7, 500, 8), normal(8, 500, 20))
    for rung, target in product(l16.RUNGS, MEANS):
        row = rows[l15.PROBE, rung, target]
        assert row["status"] == e0.COMPLETE and row["recovery"] < 0.0
        assert row["recovery"] == 1.0 - row["squared_error"]


def test_constant_columns_are_inactive():
    """A constant view predicts the FIT target mean, and a constant column is never read."""
    z, targets = normal(9, 60, 8), normal(10, 60, 20)
    mixed, held = z.copy(), normal(11, 30, 8)
    mixed[:, 0] = 2.0
    moved = held.copy()
    moved[:, 0] += 100.0
    for position, rung in enumerate(l16.RUNGS, start=1):
        probe = l16.fit_probe(np.ones_like(z), targets, rung)
        status, found = l16.predict(probe, held)
        assert (probe.fields["active_width"], status) == (0, e0.COMPLETE)
        np.testing.assert_allclose(found, np.tile(targets.mean(axis=0), (30, 1)), atol=1e-12)
        probe = l16.fit_probe(mixed, targets, rung)
        assert probe.fields["active_width"] == 7 * position
        np.testing.assert_array_equal(
            l16.predict(probe, held)[1], l16.predict(probe, moved)[1])


def test_invalid_inputs_raise_and_unusable_features_get_a_status():
    """Malformed arrays are errors, and numerical failures are explicit statuses."""
    z, targets = normal(12, 60, 8), normal(13, 60, 20)
    missing, broken = targets.copy(), z.copy()
    missing[0, 0], broken[3, 2] = np.nan, np.inf
    for bad in ((z[:, 0], targets), (z[:, :0], targets), (z[:-1], targets),
                (z, targets[:, :19]), (z, missing)):
        with pytest.raises(ValueError):
            l16.fit_probe(*bad, l16.LINEAR)
    with pytest.raises(ValueError, match="unknown rung"):
        l16.fit_probe(z, targets, "CUBIC")
    for rung in l16.RUNGS:
        assert l16.fit_probe(broken, targets, rung).status == i0.FEATURES_NONFINITE
        assert l16.fit_probe(1e200 * z, targets, rung).status == l15.SCALING_NONFINITE
        probe = l16.fit_probe(z, targets, rung)
        assert l16.predict(probe, broken) == (l16.ASSESS_FEATURES_NONFINITE, None)
        assert l16.predict(probe, 1e300 * z) == (i0.PREDICTIONS_NONFINITE, None)
        with pytest.raises(ValueError, match="feature columns"):
            l16.predict(probe, z[:, :7])


def test_failed_rung_stays_visible_beside_a_usable_one(monkeypatch):
    """A failed SQUARES solve keeps its rows and counts, and only withholds its contrast."""
    solve = np.linalg.solve

    def fail_squares(gram, moment):
        """A singular system at the wider rung."""
        if len(gram) == 16:
            raise np.linalg.LinAlgError("singular")
        return solve(gram, moment)

    monkeypatch.setattr(np.linalg, "solve", fail_squares)
    z, targets = normal(14, 60, 8), normal(15, 60, 20)
    rows = measure(z, targets, z, targets)
    for target in MEANS:
        assert rows[l15.PROBE, l16.LINEAR, target]["status"] == e0.COMPLETE
        failed = rows[l15.PROBE, l16.SQUARES, target]
        assert (failed["status"], failed["n_coefficients"]) == (l15.SOLVE_FAILED, 340)
        assert "squared_error" not in failed
        assert rows[i0.CONTRAST, l16.SQUARES, target]["status"] == r0.PAIR_UNUSABLE


def test_family_sem_uses_rows_and_not_coordinates_as_replicates():
    """Families average within a row first, and contrasts are paired row differences."""
    left, right = np.random.default_rng(16).exponential(size=(2, 50, 20))
    rows = {row["target"]: row for row in l16.target_rows({}, left)}
    assert len(rows) == 22
    for target, terms in (("SHARED_3", left[:, 3]), ("PRIVATE_0", left[:, 4]),
                          ("SHARED_MEAN", left[:, :4].mean(axis=1)),
                          ("PRIVATE_MEAN", left[:, 4:].mean(axis=1))):
        assert rows[target]["squared_error"] == pytest.approx(terms.mean())
        sem = terms.std(ddof=1) / np.sqrt(50)
        assert rows[target]["squared_error_se"] == pytest.approx(sem)
    tied = l16.target_rows({}, np.repeat(left[:, :1], 20, axis=1))
    assert [row["squared_error_se"] for row in tied] == pytest.approx(
        [tied[0]["squared_error_se"]] * 22)
    contrasts = l16.contrast_rows({}, {l16.LINEAR: left, l16.SQUARES: right})
    for row, columns in zip(contrasts, (slice(0, 4), slice(4, 20))):
        paired = (left - right)[:, columns].mean(axis=1)
        assert row["delta_recovery"] == pytest.approx(paired.mean())
        sem = paired.std(ddof=1) / np.sqrt(50)
        assert row["delta_recovery_se"] == pytest.approx(sem)


def test_conditional_mean_matches_its_closed_form_and_expected_risk():
    """The loadings satisfy L'L = 12 I, so the shared posterior variance is 1 / 49."""
    split = l16.draw_split(WORLD, 5, 2000)
    predictions, risk = l16.conditional_mean(WORLD, split.x)
    np.testing.assert_allclose(
        predictions[:, :4], split.x @ WORLD.loadings * 4.0 / 49.0, atol=1e-10)
    np.testing.assert_allclose(risk, np.repeat([1.0 / 49.0, 0.0], [4, 16]), atol=1e-12)
    rows = {row["target"]: row for row in l16.control_rows(WORLD, split)}
    shared, private = (rows[target] for target in MEANS)
    assert shared["squared_error"] == pytest.approx(1.0 / 49.0, rel=0.1)
    assert shared["squared_error"] != shared["population_squared_error"]
    assert shared["population_recovery"] == pytest.approx(48.0 / 49.0)
    assert (private["squared_error"], private["squared_error_se"]) == (0.0, 0.0)
    assert (private["recovery"], private["population_recovery"]) == (1.0, 1.0)
    null = {row["target"]: row for row in l16.target_rows({}, split.targets ** 2)}
    assert [null[target]["recovery"] for target in MEANS] == pytest.approx([0.0, 0.0], abs=0.1)


def test_probes_are_sealed_with_one_solve_before_assessment_is_drawn(monkeypatch):
    """Each view and rung solves all targets once on FIT rows, and encoders read only X."""
    events, encoded, splits = [], [], {}
    draw, solve = l16.draw_split, np.linalg.solve

    def log_draw(world, replicate, n):
        """Log one split."""
        events.append((replicate, n))
        splits[replicate] = draw(world, replicate, n)
        return splits[replicate]

    def log_solve(gram, moment):
        """Log the shape of one right-hand side."""
        events.append(moment.shape)
        return solve(gram, moment)

    def log_encode(rows):
        """Log the only input of one encoder."""
        encoded.append(array_sha256(rows))
        return rows @ WEIGHTS

    monkeypatch.setattr(l16, "draw_split", log_draw)
    monkeypatch.setattr(np.linalg, "solve", log_solve)
    run_stub(monkeypatch, log_encode)
    assert events == [(81000, N_FIT), *[(8, 20), (16, 20)] * 5, (64, 20), (128, 20),
                      (81001, N_ASSESS), (64, 4)]
    assert encoded == [array_sha256(splits[replicate].x) for replicate in (81000, 81001)]


def missing_always(rows):
    """Nonfinite tokens on both splits."""
    return np.full((len(rows), l12.TOKEN_DIM), np.nan)


def missing_on_assess(rows):
    """Finite FIT tokens and nonfinite ASSESS tokens."""
    return missing_always(rows) if len(rows) == N_ASSESS else rows @ WEIGHTS


@pytest.mark.parametrize("encode, status", (
    (missing_always, i0.FEATURES_NONFINITE),
    (missing_on_assess, l16.ASSESS_FEATURES_NONFINITE)))
def test_failed_view_keeps_its_rows_without_metrics(monkeypatch, encode, status):
    """A failed encoder keeps every declared row and leaves the other views measured."""
    table = run_stub(monkeypatch, encode)
    failed = table["arm"] == JEPA
    probes, contrasts = (table["record"] == name for name in (l15.PROBE, i0.CONTRAST))
    assert table.loc[failed & probes, "status"].tolist() == [status] * 44
    assert table.loc[failed & probes, "n_coefficients"].tolist() == [180] * 22 + [340] * 22
    assert table.loc[failed & contrasts, "status"].tolist() == [r0.PAIR_UNUSABLE] * 2
    metrics = ["squared_error", "squared_error_se", "recovery", "delta_recovery"]
    assert table.loc[failed, metrics].isna().all().all()
    assert set(table.loc[~failed, "status"]) == {e0.COMPLETE}


def test_published_table_is_complete_and_aggregate(published):
    """The CLI table has every view, rung and target with shared split digests."""
    table, private = published.table, published.root / "private"
    assert published.calls == [
        (STUDY.source, published.root / "l05.csv", private, torch.device("cpu"))]
    assert list(table) == list(l16.COLUMNS) and set(table["status"]) == {e0.COMPLETE}
    assert e0._sha256(published.output.read_bytes()) in published.printed
    assert str(private) not in published.printed + published.output.read_text()
    counts = {i0.CONTROL: 22, l15.PROBE: 264, i0.CONTRAST: 12}
    assert table["record"].value_counts().to_dict() == counts
    for name, replicate, n in (("fit", 81000, N_FIT), ("assess", 81001, N_ASSESS)):
        split = l16.draw_split(WORLD, replicate, n)
        for column, value in l16.split_fields(name, replicate, split).items():
            assert set(table[column]) == {value}
    control = table["record"] == i0.CONTROL
    assert table.loc[control, "population_recovery"].notna().all()
    assert table.loc[~control, "population_recovery"].isna().all()
    probes = table[table["record"] == l15.PROBE]
    assert set(probes.groupby(["arm", "rung"]).size()) == {22} and set(table["deff"]) == {1.0}
    assert probes["squared_error_se"].notna().all()
    raw = probes[probes["arm"] == RAW]
    assert raw["n_coefficients"].tolist() == [1300] * 22 + [2580] * 22
    found = probes.set_index(["arm", "rung", "target"])["recovery"]
    assert found[RAW, l16.LINEAR, "PRIVATE_MEAN"] > 0.9
    for row in table[table["record"] == i0.CONTRAST].to_dict("records"):
        left, right = (found[row["arm"], row[name], row["target"]]
                       for name in ("rung", "reference_rung"))
        assert row["delta_recovery"] == pytest.approx(left - right)


def test_wrong_source_or_device_is_rejected_before_a_diagnostic_row(monkeypatch, tmp_path):
    """The real L12 verification runs first, and nothing is published after a mismatch."""
    def refuse(*args, **options):
        """Stand-in for both DIAG samplers."""
        pytest.fail("drew a DIAG row")

    for name in ("sample_rows", "_draw_source"):
        monkeypatch.setattr(l16, name, refuse)
    with pytest.raises(ValueError, match="device"):
        l16.run(l16.PRIMARY, None, None, device="cpu")
    study = replace(l16.PRIMARY, source=replace(l12.PRIMARY, device="cpu"))
    monkeypatch.setattr(l16, "PRIMARY", study)
    source, output = tmp_path / "l05.csv", tmp_path / "l16.csv"
    source.write_text("record\n")
    with pytest.raises(ValueError, match="source CSV sha256"):
        l16.main(["--checkpoint-dir", str(tmp_path), "--source-csv", str(source),
                  "--device", "cpu", "--output", str(output)])
    assert not output.exists()
