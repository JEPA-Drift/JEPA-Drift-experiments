"""Focused B05 checks on small synthetic codes; run `python -m pytest` from the root."""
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
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b05 as b05
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0

BANK, DIAG, FULL = b05.ARMS
SCALE, ONSET = np.arange(1.0, 9.0), 125


def codes_of(z):
    """Codes with another center and scale in every column."""
    return 3.0 + SCALE * z


@pytest.fixture(scope="module")
def norm():
    """Independent NORM rows of eight columns."""
    return codes_of(np.random.default_rng(20261227).standard_normal((4000, 8)))


@pytest.fixture(scope="module")
def fits(norm):
    """Lifted maps of the NORM rows."""
    return b05.fit_lifts(norm, role=d0.NORM)


@pytest.fixture(scope="module")
def codes():
    """Two bases with two signs and a change of the correlation alone after the onset tick."""
    rng = np.random.default_rng(5)
    z, shared = rng.standard_normal((2, 2, 375, 8)), rng.standard_normal((2, 2, 250, 1))
    z[:, :, ONSET:] = 0.1 ** 0.5 * z[:, :, ONSET:] + 0.9 ** 0.5 * shared
    return codes_of(z)


def test_products_are_exact_and_keep_the_frobenius_product():
    """Order, weights and widths are fixed, and the full lift squares the dot product."""
    root, row = np.sqrt(2.0), np.array([[1.0, -2.0, 3.0]])
    assert b05.products(DIAG, row).tolist() == [[1.0, 4.0, 9.0]]
    assert b05.products(FULL, row).tolist() == [[1.0, -2 * root, 3 * root, 4.0, -6 * root, 9.0]]
    x, y = np.random.default_rng(1).standard_normal((2, 50, 8))
    assert [b05.products(lift, x).shape[1] for lift in b05.LIFTS] == [8, 36]
    full = b05.products(FULL, x) @ b05.products(FULL, y).T
    np.testing.assert_allclose(full, (x @ y.T) ** 2, atol=1e-10)
    with pytest.raises(ValueError, match="lift is"):
        b05.products("OTHER", x)


def test_lifts_are_fitted_on_norm_alone(norm, fits):
    """NORM products have mean 0 and scale 1, and a shifted window keeps its shift."""
    for lift, width in ((DIAG, 8), (FULL, 36)):
        mapped = b05.map_lift(fits, lift, norm[None, None])[0]
        assert mapped.shape == (4000, width)
        np.testing.assert_allclose(mapped.mean(axis=0), 0.0, atol=1e-12)
        np.testing.assert_allclose(mapped.std(axis=0), 1.0)
        assert b05.arm_fields(lift, fits)["lift_rank"] == width
    shifted = norm + 2.0 * fits.codes.reference.scale
    mapped = b05.map_lift(fits, DIAG, shifted[None, None])[0]
    np.testing.assert_allclose(mapped.mean(axis=0) * fits.lifts[DIAG].reference.scale, 4.0)
    fixed = norm.copy()
    fixed[:, 7] = 5.0
    found = b05.arm_fields(FULL, b05.fit_lifts(fixed, role=d0.NORM))
    assert [found[name] for name in ("input_dim", "input_active", "lift_dim")] == [8, 7, 28]
    for role in (b01.DEV, d0.CAL, d0.HOLD, d0.ALT):
        with pytest.raises(ValueError, match="expected role"):
            b05.fit_lifts(norm, role=role)


def test_the_historical_bank_is_unchanged(norm, fits, codes):
    """The arm is the accepted score of the raw codes, the Frobenius distance of FULL products."""
    paths = codes.reshape(-1, 375, 8)
    expected = monitor.score_paths(monitor.fit_reference(norm, d0.NORM), paths)[0][BANK]
    found = b05.score(BANK, fits, codes)
    np.testing.assert_array_equal(found, expected)
    rows = b05.products(FULL, b03.map_paths(fits.codes, codes))[0]
    for tick in (65, 128, 375):
        scores = []
        for width in monitor.WIDTHS:
            if tick >= 2 * width:
                recent, past = rows[tick - width:tick], rows[tick - 2 * width:tick - width]
                gap = recent.mean(axis=0) - past.mean(axis=0)
                scores.append(width * gap @ gap / (2 * 8 * 9))
        assert found[0, tick - 1] == pytest.approx(max(scores))


@pytest.mark.parametrize("arm", b05.ARMS)
def test_scores_read_no_later_row(fits, codes, arm):
    """Other later rows change no earlier bit, and a shorter path has the same scores."""
    changed, path = codes.copy(), b05.score(arm, fits, codes)
    changed[:, :, ONSET:] *= -3.0
    np.testing.assert_array_equal(b05.score(arm, fits, changed)[:, :ONSET], path[:, :ONSET])
    short = b05.score(arm, fits, codes[:, :, :ONSET])
    # The Gram product of the bank may round differently at another length.
    np.testing.assert_allclose(short, path[:, :ONSET], rtol=1e-9 if arm == BANK else 0.0)
    assert not (path[:, :64] > 0.0).any() and np.isfinite(path[:, 64:]).all()


@pytest.mark.parametrize("arm", b05.ARMS)
@pytest.mark.parametrize("value", [np.nan, 1e200, 1e80])
def test_a_failed_path_never_restarts(fits, codes, arm, value):
    """A bad code or an overflow stops its own path for good, and the check reports it."""
    broken, path = codes.copy(), b05.score(arm, fits, codes)
    broken[0, 0, 200, 3] = value
    # The lift of 1e80 is finite, so its Page score first overflows in the next direction.
    first = 201 if value == 1e80 and arm != BANK else 200
    scores = b05.score(arm, fits, broken)
    assert np.isnan(scores[0, first:]).all() and np.isfinite(scores[0, 64:first]).all()
    np.testing.assert_array_equal(scores[0, :200], path[0, :200])
    np.testing.assert_array_equal(scores[1:], path[1:])
    found = b05.check(arm, fits, broken)
    assert (found["status"], found["n_finite_path"]) == (b02.CHECK_FAILED, 3)
    assert found["causal_prefix"] and found["failure_persists"] and not found["finite"]


def test_a_correlation_change_gives_finite_rising_scores(fits, codes):
    """A change without any mean or variance change passes the smoke checks of every arm."""
    for arm in b05.ARMS:
        found = b05.check(arm, fits, codes)
        assert (found["status"], found["n_finite_path"]) == (l24.PASS, 4)
    for arm in (BANK, FULL):
        scores = b05.score(arm, fits, codes)
        assert (scores[:, ONSET:250].max(axis=1) > scores[:, 64:ONSET].max(axis=1)).all()


def toy_codes(index, rows):
    """Codes of one toy view, which read shared and private columns."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]


def toy_views():
    """Four distinct toy views with the fields that B01 checks."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": e0.SEED, "world_id": 101,
              "init_id": 0, "cell": d0.LINEAR_SHARED}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        role = d0.PRETRAIN if readout == l12.TOKEN else l24.l03.NOT_FITTED
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN, "readout_fit_role": role,
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


def test_smoke_reads_norm_and_dev_only(tmp_path, monkeypatch):
    """The table is complete, and a foreign role is refused before an array is opened."""
    world, load, opened = d0.make_world(e0.SEED, 101), b01.load_arrays, []
    for name, count in ((d0.NORM, 4), (b01.DEV, 2), (b01.DEV_POSITIVE, 2)):
        monkeypatch.setitem(b01.KEYS, name, b01.KEYS[name]._replace(n_base=count))
    for name in ("norm", *b05.DEV_COHORTS):
        b01.write_cohort(toy_views(), b03.COHORTS[name], tmp_path / name, world=world,
                         code_commit="0123456789" * 4)
    monkeypatch.setattr(b01, "load_arrays", lambda path: opened.append(path.name) or load(path))
    output = tmp_path / "smoke.csv"
    argv = ["--cache-root", str(tmp_path), "--output", str(output)]
    assert b05.main(argv) == 0 and opened == ["norm", "dev-null", "dev-mean"]
    table = pd.read_csv(output)
    assert list(table) == list(b05.COLUMNS) and len(table) == 24
    assert set(table["status"]) == {l24.PASS} and set(table["dev_role"]) == {b01.DEV}
    for arm, width in ((DIAG, 8), (FULL, 36)):
        rows = table[table["arm"] == arm]
        assert set(rows["lift_dim"]) == set(rows["lift_active"]) == {width}
    assert table.loc[table["arm"] == BANK, "lift_dim"].isna().all()
    manifest = json.loads((tmp_path / "norm" / b01.READY_FILE).read_text())
    expected = b02.fit_views(b02.Cache(manifest, load(tmp_path / "norm")))
    for view, fit in expected.items():
        digests = table.loc[table["view"] == view, "input_transform_sha256"]
        assert set(digests) == {b02.transform_sha256(fit, b02.DIAGONAL)}
    with pytest.raises(FileExistsError):
        b05.main(argv)
    path = tmp_path / "dev-mean" / b01.READY_FILE
    path.write_text(json.dumps({**json.loads(path.read_text()), "role": d0.ALT}))
    opened.clear()
    with pytest.raises(ValueError, match="dev-mean role is"):
        b05.main([*argv[:3], str(tmp_path / "other.csv")])
    assert not opened and not (tmp_path / "other.csv").exists()
