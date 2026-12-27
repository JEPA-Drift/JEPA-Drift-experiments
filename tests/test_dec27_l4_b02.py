"""Focused B02 checks on toy codes; run `python -m pytest` from the root."""
import json
from functools import partial
from types import MappingProxyType

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as m0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import PCA
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import COMPLETE

KEYS, COMMIT, N_BASE = dict(b01.KEYS), "0123456789" * 4, 3
ARMS = tuple(arm for _, arm, _ in risk.VIEWS)
WORLD = d0.make_world(e0.SEED, b01.UNIT.world_id)
NOISE = np.random.default_rng(20261227).normal(size=(400, 4))
MIX = np.eye(4) + 0.9 * np.tril(np.ones((4, 4)), -1)
ROWS = (NOISE @ MIX.T) * [1.0, 2.0, 0.5, 10.0] + [0.0, 3.0, -1.0, 50.0]
BAD_MANIFEST = {
    "cache role is": lambda found: found.update(role=d0.CAL),
    "cache target is": lambda found: found.update(target=d0.MEAN),
    "cache status is": lambda found: found.update(status="PARTIAL"),
    "cache shape is": lambda found: found.update(shape=[N_BASE, 2, 375, 7]),
    "cache generator is": lambda found: found["generator"].update(first=3300000),
    "code commit": lambda found: found.pop("code_commit"),
    "source world": lambda found: found["source"].update(world_id=0),
    "missing source lineage": lambda found: found["source"].pop("manifest_sha256"),
    "cache views is": lambda found: found["views"].pop(PCA),
    "JEPA missing digests": lambda found: found["views"][JEPA].update(state_sha256=None),
    "JEPA codes_sha256": lambda found: found["views"][JEPA].update(codes_sha256="0" * 64)}


@pytest.fixture(autouse=True)
def small(monkeypatch):
    """Three bases per cohort at the reserved keys."""
    for name, key in KEYS.items():
        monkeypatch.setitem(b01.KEYS, name, key._replace(n_base=N_BASE))


def toy_codes(index, rows):
    """Correlated toy codes; view 1 has a constant column and view 3 only constant columns."""
    codes = rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]
    if index == 1:
        codes[:, 3] = 1.5
    if index == 3:
        codes[:] = 0.0
    return codes


def write(output, role, **changed):
    """Directory of one toy B01 cohort, with some changed source fields."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": WORLD.seed, "world_id": WORLD.world_id,
              "init_id": b01.UNIT.init_id, "cell": WORLD.kind, **changed}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        fit_role = d0.PRETRAIN if readout == l12.TOKEN else l24.l03.NOT_FITTED
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN, "readout_fit_role": fit_role,
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    cohort = b01.Cohort(role, d0.CLEAN, b01.NO_TARGET)
    b01.write_cohort(views, cohort, output, world=WORLD, code_commit=COMMIT)
    return output


@pytest.fixture
def caches(tmp_path):
    """NORM and DEV directories of the same toy views."""
    return write(tmp_path / "norm", d0.NORM), write(tmp_path / "dev", b01.DEV)


def test_constants_are_fixed():
    """Shrinkage, floor and the label of each geometry."""
    assert (b02.SHRINKAGE, b02.EIGENVALUE_FLOOR) == (0.05, 1e-8)
    assert b02.LABELS == {"DIAGONAL": "PRIMARY", "FULL": "ABLATION"}
    assert tuple(b02.TRANSFORMS) == tuple(b02.LABELS)


def test_diagonal_is_the_historical_preprocessor():
    """Same reference, same codes and same accepted scores, also for a nonfinite dropped column."""
    rows = np.insert(ROWS, 2, 7.0, axis=1)
    fit, reference = b02.fit_geometry(rows, role=d0.NORM), m0.fit_reference(rows, d0.NORM)
    assert fit.reference.active.tolist() == [True, True, False, True, True]
    for name in ("center", "scale", "active"):
        found = getattr(fit.reference, name)
        np.testing.assert_array_equal(found, getattr(reference, name))
        assert not found.flags.writeable
    paths = rows[:260].reshape(2, 130, 5).copy()
    expected = (paths[..., reference.active] - reference.center) / reference.scale
    np.testing.assert_array_equal(b02.diagonal(fit, paths), expected)
    paths[1, 100, 2] = np.nan
    scores, status = m0.score_paths(reference, paths)
    found, found_status = m0.score_paths(b02.unit_reference(fit), b02.diagonal(fit, paths))
    assert status.tolist() == found_status.tolist() == [m0.OK, m0.NONFINITE]
    for bank in m0.BANKS:
        np.testing.assert_allclose(found[bank], scores[bank], rtol=1e-9)


def test_full_whitens_the_regularized_correlation():
    """W S W = I on correlated rows, the map inverts, and shrinkage leaves W R W apart from I."""
    fit, identity = b02.fit_geometry(ROWS, role=d0.NORM), np.eye(4)
    raw = np.corrcoef(ROWS, rowvar=False)
    regularized, whitener = 0.95 * raw + 0.05 * identity, fit.whitener
    np.testing.assert_array_equal(whitener, whitener.T)
    np.testing.assert_allclose(whitener @ regularized @ whitener, identity, atol=1e-10)
    z, mapped = b02.diagonal(fit, ROWS), b02.full(fit, ROWS)
    np.testing.assert_allclose(mapped, z @ whitener, atol=1e-10)
    empirical = np.cov(mapped, rowvar=False, bias=True)
    np.testing.assert_allclose(empirical, whitener @ raw @ whitener, atol=1e-10)
    assert np.abs(empirical - identity).max() > 1e-3
    back = mapped @ np.linalg.inv(whitener) * fit.reference.scale + fit.reference.center
    np.testing.assert_allclose(back, ROWS, atol=1e-9)
    np.testing.assert_array_equal(b02.full(fit, ROWS[0]), mapped[0])
    values, spectrum = np.linalg.eigvalsh(raw), fit.spectrum
    found = [spectrum[name] for name in ("raw_min", "raw_max", "shrunk_min", "shrunk_max")]
    ends = values[[0, -1]]
    np.testing.assert_allclose(found, [*ends, *(0.95 * ends + 0.05)], atol=1e-10)
    assert spectrum["shrunk_condition"] < spectrum["raw_condition"]
    assert (spectrum["raw_rank"], spectrum["floor_count"]) == (4, 0)
    assert (fit.role, fit.n_rows, fit.rows_sha256) == (d0.NORM, 400, array_sha256(ROWS))
    assert b02.transform_sha256(fit, b02.DIAGONAL) != b02.transform_sha256(fit, b02.FULL)


def test_singular_rows_stay_finite():
    """A repeated direction is reported as singular, and the fixed shrinkage bounds the map."""
    first, second = NOISE[:, 0], NOISE[:, 1]
    rows = np.column_stack([first, 2.0 * first + 1.0, second])
    fit = b02.fit_geometry(rows, role=d0.NORM)
    spectrum = fit.spectrum
    assert fit.status == COMPLETE and spectrum["raw_rank"] == 2
    assert spectrum["raw_condition"] is None and spectrum["floor_count"] == 0
    np.testing.assert_allclose(spectrum["shrunk_min"], 0.05, atol=1e-10)
    assert spectrum["identity_error"] < 1e-10 and np.isfinite(b02.full(fit, rows)).all()


def test_constant_rows_are_withheld():
    """Without an active column there is a status and no transform, digest or reference."""
    rows = np.full((50, 3), 2.5)
    fit = b02.fit_geometry(rows, role=d0.NORM)
    assert fit.status == r0.NORM_CONSTANT and fit.whitener is None and not fit.spectrum
    for use in (partial(b02.diagonal, fit, rows), partial(b02.full, fit, rows),
                partial(b02.unit_reference, fit), partial(b02.transform_sha256, fit, b02.FULL)):
        with pytest.raises(ValueError, match="withheld"):
            use()


@pytest.mark.parametrize("role", (d0.CAL, d0.HOLD, d0.ALT, d0.DIAG, b01.DEV, None))
def test_only_norm_is_fitted(role):
    """The role is required, and any other than NORM raises."""
    with pytest.raises(ValueError, match="expected role"):
        b02.fit_geometry(ROWS, role=role)
    with pytest.raises(TypeError):
        b02.fit_geometry(ROWS)


def test_malformed_rows_are_rejected():
    """Nonfinite or misshaped NORM rows, and codes of another width."""
    with pytest.raises(ValueError, match="finite"):
        b02.fit_geometry(np.where(ROWS == ROWS[0, 0], np.nan, ROWS), role=d0.NORM)
    with pytest.raises(ValueError, match="2 axes"):
        b02.fit_geometry(ROWS[0], role=d0.NORM)
    fit = b02.fit_geometry(ROWS, role=d0.NORM)
    for transform in b02.TRANSFORMS.values():
        with pytest.raises(ValueError, match="4 columns"):
            transform(fit, ROWS[:, :3])


@pytest.mark.parametrize("geometry", (b02.DIAGONAL, b02.FULL))
def test_future_rows_never_reach_the_prefix(geometry):
    """Changed or missing later rows leave every earlier code and the transform bitwise equal."""
    fit, transform = b02.fit_geometry(ROWS, role=d0.NORM), b02.TRANSFORMS[geometry]
    digest, paths = b02.transform_sha256(fit, geometry), ROWS.reshape(2, 200, 4)
    codes, changed = transform(fit, paths), paths.copy()
    changed[:, 77:] = 1e3 - 5.0 * changed[:, 77:]
    found = transform(fit, changed)
    np.testing.assert_array_equal(found[:, :77], codes[:, :77])
    np.testing.assert_array_equal(transform(fit, paths[:, :77]), codes[:, :77])
    assert (found[:, 77:] != codes[:, 77:]).all()
    assert b02.transform_sha256(fit, geometry) == digest


def test_cli_publishes_one_row_per_view_and_geometry(tmp_path, caches):
    """Complete, partial and withheld views stay traceable, and nothing is overwritten."""
    (norm, dev), output = caches, tmp_path / "table.csv"
    argv = ["--norm-cache", str(norm), "--dev-cache", str(dev), "--output", str(output)]
    assert b02.main(argv) == 0
    table = pd.read_csv(output)
    assert tuple(table.columns) == b02.COLUMNS
    assert table["view"].tolist() == [arm for arm in ARMS for _ in b02.LABELS]
    assert table["geometry"].tolist() == list(b02.LABELS) * 4
    assert table["status"].tolist() == [COMPLETE] * 6 + [r0.NORM_CONSTANT] * 2
    assert table["n_active"].tolist() == [8, 8, 7, 7, 8, 8, 0, 0]
    assert set(table["n_rows"]) == {N_BASE * 2 * 375} and set(table["norm_n_base"]) == {N_BASE}
    partial_view = table[table["view"] == RECONSTRUCTION]
    assert set(partial_view["active_columns"]) == {"0 1 2 4 5 6 7"}
    usable, withheld = table[:6], table[6:]
    assert (usable["prefix_discrepancy"] == 0.0).all()
    assert (usable["finite"].astype(str) == "True").all()
    assert usable["transform_sha256"].nunique() == 6 and withheld["transform_sha256"].isna().all()
    assert usable["shrunk_min"].notna().tolist() == [False, True] * 3
    manifest, arrays = json.loads((norm / b01.READY_FILE).read_text()), b01.load_arrays(norm)
    assert table["norm_codes_sha256"][0] == manifest["views"][JEPA]["codes_sha256"]
    reference = m0.fit_reference(arrays[JEPA].reshape(-1, 8), d0.NORM)
    assert table["transform_sha256"][0] == risk._reference_sha256(reference)
    text = output.read_text()
    with pytest.raises(FileExistsError):
        b02.main(argv)
    assert output.read_text() == text and str(tmp_path) not in text


@pytest.mark.parametrize("side", (0, 1))
@pytest.mark.parametrize("message", BAD_MANIFEST)
def test_malformed_cache_is_never_fitted(caches, monkeypatch, message, side):
    """A wrong role, shape, lineage or digest in either cache raises before the fit."""
    monkeypatch.setattr(b02, "fit_geometry", lambda *args, **kwargs: pytest.fail("fitted"))
    path = caches[side] / b01.READY_FILE
    manifest = json.loads(path.read_text())
    BAD_MANIFEST[message](manifest)
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match=message):
        b02.run(*caches)


def test_changed_arrays_and_foreign_sources_are_rejected(tmp_path, caches):
    """Content must match its digest, and both caches must come from the same frozen source."""
    norm, dev = caches
    with pytest.raises(ValueError, match="DEV source"):
        b02.run(norm, write(tmp_path / "other", b01.DEV, manifest_sha256="other"))
    codes = np.load(norm / f"{JEPA}.npy")
    codes[0, 0, 0, 0] += 1.0
    np.save(norm / f"{JEPA}.npy", codes)
    with pytest.raises(ValueError, match="JEPA codes_sha256"):
        b02.run(norm, dev)
