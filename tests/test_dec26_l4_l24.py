"""Focused L24 checks on untrained synthetic states; run `python -m pytest` from the root."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l11 as l11
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import masked_night_data as d0
from experiments import masked_night_information as i0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_run as e0
from experiments.masked_night_linear import PCA, fit_pca
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, SHUFFLED_JEPA

# The L12 test module owns the synthetic states; load it by path, whatever the test layout is.
SPEC = importlib.util.spec_from_file_location(
    "l24_synthetic_states", Path(__file__).with_name("test_dec26_l4_l12.py"))
STATES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STATES)
case, states = STATES.case, STATES.states

ARMS, PCA_VIEW = (JEPA, RECONSTRUCTION, SHUFFLED_JEPA, PCA), (l12.DIRECT, PCA, 8)
FAULTS = {
    "history": (lambda rows: np.cumsum(rows, axis=0),
                "FAILED:other_rows_change+row_alone_change"),
    "lookahead": (lambda rows: rows + np.vstack([rows[1:], rows[-1:]]),
                  "FAILED:future_change+other_rows_change+row_alone_change"),
    "constant": (np.zeros_like, "FAILED:current_response")}
BAD_ROWS = {
    "columns": lambda x: x[:, :63], "vector": lambda x: x[0], "empty": lambda x: x[:0],
    "float32": lambda x: x.astype(np.float32), "complex": lambda x: x + 0j,
    "nan": lambda x: np.where(x == x[0, 0], np.nan, x),
    "inf": lambda x: np.where(x == x[0, 0], np.inf, x),
    "list": lambda x: x.tolist(), "masked": np.ma.masked_array}


@pytest.fixture
def study(case, monkeypatch):
    """Point the interface at the synthetic study."""
    monkeypatch.setattr(l24, "PRIMARY", case.study)


@pytest.fixture(scope="module")
def views(case):
    """The four views of the synthetic states, from the public entry point."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l24, "PRIMARY", case.study)
        return l24.load_views(case.csv, case.directory, device="cpu")


def draw(n, replicate):
    """Raw DIAG rows of the synthetic world."""
    world = d0.make_world(e0.SEED, STATES.PROFILE.world_id)
    return d0.sample_rows(world, d0.DIAG, n, replicate=replicate)


def argv(case, output):
    """Command line of one CPU run on the synthetic states."""
    return ["--source-csv", str(case.csv), "--checkpoint-dir", str(case.directory),
            "--device", "cpu", "--output", str(output)]


def tamper(patch, change):
    """Verify the real lineage, then pass every family through change."""
    real = l12.freeze_families

    def changed(*args):
        """Families after the change, with their real provenance."""
        families, provenance = real(*args)
        return [change(family) for family in families], provenance

    patch.setattr(l12, "freeze_families", changed)


def swap_encode(patch, key, encode):
    """Replace the encode of the family that owns one view."""
    tamper(patch, lambda family: family._replace(encode=encode)
           if key in family.views else family)


def test_production_choices_are_fixed():
    """The exact L05 table, the pilot unit, the four L4-RISK views and unused counters."""
    study = l24.PRIMARY
    assert study is l12.PRIMARY and study.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    assert (study.screen.profile.world_id, study.init_id, study.device) == (101, 0, "cuda:0")
    assert risk.VIEWS == (*((l12.TOKEN, arm, 8) for arm in ARMS[:3]), PCA_VIEW)
    assert not {l11.REPLICATE, i0.DIAG_REPLICATE} & set(l24.PROBE_REPLICATES)
    assert 1 < l24.PROBE_CUT < l24.PROBE_ROWS


def test_views_equal_the_existing_readouts(case, views):
    """Every view returns finite codes (n, 8) in row order, equal to the fit it came from."""
    pretrain = a1._fit_rows(l12.CELL, STATES.PROFILE)[d0.PRETRAIN]
    expected = {arm: a3._token_pca(arm, case.directory, pretrain, "cpu") for arm in ARMS[:3]}
    expected[PCA] = fit_pca(pretrain, d0.PRETRAIN, 8).transform
    assert tuple(views) == ARMS
    for arm, n in ((arm, n) for arm in ARMS for n in (1, 5)):
        rows = draw(n, 1)
        kept = rows.copy()
        codes = views[arm](rows)
        assert codes.shape == (n, 8) and codes.dtype == np.float64 and np.isfinite(codes).all()
        np.testing.assert_allclose(codes, expected[arm](kept), rtol=0.0, atol=1e-9)
        np.testing.assert_array_equal(rows, kept)


@pytest.mark.parametrize("name", BAD_ROWS)
def test_bad_rows_are_rejected(views, name):
    """Every view refuses another type, shape or a nonfinite entry, NaN included."""
    rows = BAD_ROWS[name](draw(4, 1))
    for view in views.values():
        with pytest.raises(ValueError, match="rows must"):
            view(rows)


@pytest.mark.parametrize("encode, message", (
    (lambda rows: np.full((len(rows), l12.TOKEN_DIM), np.nan), "codes must be finite"),
    (lambda rows: np.ones((len(rows) - 1, l12.TOKEN_DIM)), "number of codes")))
def test_bad_codes_are_rejected(case, study, monkeypatch, encode, message):
    """Nonfinite codes and lost rows raise in the exposed call."""
    swap_encode(monkeypatch, risk.VIEWS[0], encode)
    view = l24.load_views(case.csv, case.directory, device="cpu")[JEPA]
    with pytest.raises(ValueError, match=message):
        view(draw(4, 1))


@pytest.mark.parametrize("arm", ARMS)
def test_codes_read_the_current_row_only(views, arm):
    """Later and other rows change no code, a row alone agrees, and a new row changes its code."""
    view, rows, other = views[arm], draw(6, 1), draw(6, 2)
    codes, replaced = view(rows), view(other)
    tolerance = l24.CROSS_SHAPE_RTOL * np.abs(codes).max()
    for at in range(6):
        future, mixed = rows.copy(), other.copy()
        future[at + 1:], mixed[at] = other[at + 1:], rows[at]
        np.testing.assert_array_equal(view(future)[:at + 1], codes[:at + 1])
        np.testing.assert_array_equal(view(mixed)[at], codes[at])
        assert np.abs(view(rows[at:at + 1])[0] - codes[at]).max() <= tolerance
        assert np.abs(replaced[at] - codes[at]).max() > tolerance


@pytest.mark.parametrize("name", FAULTS)
def test_faulty_transforms_are_detected_and_not_published(
        case, study, monkeypatch, tmp_path, name):
    """History, lookahead and constant codes each fail their own probes and publish nothing."""
    encode, status = FAULTS[name]
    swap_encode(monkeypatch, PCA_VIEW, encode)
    view = l24.load_views(case.csv, case.directory, device="cpu")[PCA]
    world = d0.make_world(e0.SEED, STATES.PROFILE.world_id)
    assert l24.probe(view, l24.draw_probe(world))["probe_status"] == status
    output = tmp_path / "views.csv"
    with pytest.raises(ValueError, match="PCA failed its causal probe"):
        l24.main(argv(case, output))
    assert not output.exists()


@pytest.mark.parametrize("keys, value, message", (
    (("world_id",), 0, "manifest world_id"),
    (("learned", JEPA, "digests", "checkpoint"), "x", "JEPA manifest digests"),
    (("token_pca_sha256", RECONSTRUCTION), "x", "RECONSTRUCTION TOKEN_PCA digests"),
    (None, None, "source CSV sha256")))
def test_foreign_lineage_fails_before_any_probe(
        case, states, study, monkeypatch, tmp_path, keys, value, message):
    """A changed manifest or L05 table raises before a DIAG row is drawn."""
    monkeypatch.setattr(l24, "sample_rows", lambda *args, **options: pytest.fail("drew a row"))
    source, output = tmp_path / "l05.csv", tmp_path / "views.csv"
    source.write_bytes(case.csv.read_bytes() + (b"\n" if keys is None else b""))
    if keys is not None:
        STATES.edit_manifest(states, keys, value)
    with pytest.raises(ValueError, match=message):
        l24.main(["--source-csv", str(source), "--checkpoint-dir", str(states),
                  "--device", "cpu", "--output", str(output)])
    assert not output.exists()


@pytest.mark.parametrize("key, name, value, message", (
    (PCA_VIEW, "encoder_fit_role", d0.DIAG, "PCA fit roles"),
    (risk.VIEWS[0], "readout_fit_role", d0.HEAD_TRAIN, "JEPA fit roles"),
    (risk.VIEWS[1], "normalizer_sha256", None, "RECONSTRUCTION missing digests"),
    (risk.VIEWS[2], "rank", 7, "SHUFFLED_JEPA view")))
def test_fit_guard_rejects_a_changed_view(case, study, monkeypatch, key, name, value, message):
    """A view fitted on another role, without a digest or of lower rank is not returned."""
    def change(family):
        """Change one field of one view."""
        return family._replace(views={
            owner: view._replace(fields={**view.fields, name: value}) if owner == key else view
            for owner, view in family.views.items()})

    tamper(monkeypatch, change)
    with pytest.raises(ValueError, match=message):
        l24.load_views(case.csv, case.directory, device="cpu")


def test_published_metadata_is_complete_and_private(case, study, tmp_path, capsys):
    """Four rows hold the fit, checkpoint, digests and probes, without any private name."""
    output = tmp_path / "views.csv"
    assert l24.main(argv(case, output)) == 0
    text, printed = output.read_text(), capsys.readouterr().out
    assert e0._sha256(output.read_bytes()) in printed
    for private in (str(case.directory), ".pt", e0.MANIFEST):
        assert private not in text + printed
    with pytest.raises(FileExistsError):
        l24.main(argv(case, output))
    table = pd.read_csv(output, float_precision="round_trip")
    assert list(table) == list(l24.COLUMNS) and tuple(table["arm"]) == ARMS
    for name, value in (("use", "SYNTHETIC_LOCAL_ONLY"), ("width", 8), ("rank", 8),
                        ("encoder_fit_role", d0.PRETRAIN), ("probe_role", d0.DIAG),
                        ("n_pretrain", STATES.PROFILE.recipe.n_pretrain),
                        ("source_csv_sha256", case.study.source_sha256),
                        ("manifest_sha256", e0._sha256(
                            (case.directory / e0.MANIFEST).read_bytes())),
                        ("future_change", 0.0), ("other_rows_change", 0.0),
                        ("probe_status", l24.PASS)):
        assert set(table[name]) == {value}
    assert (table["row_alone_change"] <= l24.CROSS_SHAPE_RTOL).all()
    assert (table["current_response"] > l24.CROSS_SHAPE_RTOL).all()
    rows, source = table.set_index("arm"), case.table.set_index("arm")
    for arm in ARMS:
        assert rows.loc[arm, "state_sha256"] == source.loc[arm, "state_sha256"]
    neural = list(ARMS[:3])
    assert (rows.loc[neural, "readout_sha256"] == source.loc[neural, "readout_sha256"]).all()
    assert (rows.loc[neural, "checkpoint_epoch"] == STATES.PROFILE.recipe.epochs).all()
    assert rows["needs_checkpoint"].tolist() == [True] * 3 + [False]
    assert rows["needs_readout_fit"].tolist() == [True] * 3 + [False]
    assert rows.loc[PCA, "checkpoint_rule"] == l24.NOT_APPLICABLE
    assert rows.loc[PCA, ["checkpoint_epoch", "readout_sha256"]].isna().all()
